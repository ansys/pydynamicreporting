# Copyright (C) 2023 - 2026 Synopsys, Inc. and ANSYS, Inc. All rights reserved.
# SPDX-License-Identifier: MIT
#
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Tests for the JSON import and export methods of ``Service``.

The unit tests need no service. ``Service.__new__`` skips the launcher, and the
offline ``Server`` keeps its templates in a list (see ``_TemplateStore``), so the
real document checks, template loader, root rename and cleanup run. The round
trip at the end runs against a real service.
"""

import copy
import json
import logging
from pathlib import Path
import re
from unittest.mock import MagicMock
from uuid import uuid4
import warnings

import pytest
import requests

from ansys.dynamicreporting.core import Service
from ansys.dynamicreporting.core.exceptions import (
    ConnectionToServiceError,
    InvalidPath,
    JSONImportError,
    MissingReportError,
)
from ansys.dynamicreporting.core.utils import report_objects
from ansys.dynamicreporting.core.utils.report_remote_server import Server

LOGGER_NAME = "test_service_json_import"
LOAD_TEMPLATES_DEPRECATION = (
    "'Service.load_templates' is deprecated since 1.1.0 and will be removed in 2.0. "
    "Use 'Service.import_templates_from_json' instead."
)


class _TemplateStore:
    """The templates of a service, kept in a list.

    Its methods stand in for ``Server.get_objects``, ``put_objects`` and
    ``del_objects``.
    """

    def __init__(self):
        self.templates = []

    def get_objects(self, objtype=None, query=None):
        return list(self.templates)

    def put_objects(self, objects):
        objects = objects if isinstance(objects, list) else [objects]
        for template in objects:
            # A real push serializes the template the same way, which sets ``master``.
            template.get_url_data()
            self.templates.append(template)
        return requests.codes.ok

    def del_objects(self, objects):
        objects = objects if isinstance(objects, list) else [objects]
        for template in objects:
            self.templates.remove(template)
        return requests.codes.ok


def _template(template_id, name, parent=None, children=(), **extra):
    return {
        "id": template_id,
        "name": name,
        "report_type": "Layout:basic",
        "tags": "",
        "item_filter": "",
        "params": {},
        "sort_selection": "",
        "parent": parent,
        "children": list(children),
        **extra,
    }


def _document(*templates, **top):
    return {"schema_version": "1.0.0", "templates": list(templates), **top}


def _report(root_name="Report", **intro):
    """A report with two sections, in the order the exporter numbers them."""
    return _document(
        _template("Template_0", root_name, children=["Template_1", "Template_2"]),
        _template("Template_1", "Intro", parent="Template_0", **intro),
        _template(
            "Template_2",
            "Images",
            parent="Template_0",
            report_type="Layout:panel",
            tags="dp=dp227",
            item_filter="A|i_type|cont|image;",
            params={"colormode": "dark"},
        ),
    )


def _saved_template(name, parent=None):
    """A template as the service returns it."""
    template = report_objects.TemplateREST()
    template.name = name
    template.parent = parent
    template.master = parent is None
    return template


def _deprecations(records):
    return [record for record in records if issubclass(record.category, DeprecationWarning)]


@pytest.fixture
def store():
    return _TemplateStore()


@pytest.fixture
def service(store):
    server = Server()
    server.get_objects = MagicMock(side_effect=store.get_objects)
    server.put_objects = MagicMock(side_effect=store.put_objects)
    server.del_objects = MagicMock(side_effect=store.del_objects)
    service = Service.__new__(Service)
    service.logger = logging.getLogger(LOGGER_NAME)
    service.serverobj = server
    return service


@pytest.mark.unit
def test_import_from_json_requires_a_connection():
    service = Service.__new__(Service)
    service.logger = MagicMock()
    service.serverobj = None
    document = {"items": [{"type": "string", "name": "Summary", "content": "Done."}]}

    with pytest.raises(ConnectionToServiceError):
        service.import_items_from_json(document)


@pytest.mark.unit
def test_import_templates_requires_a_connection():
    service = Service.__new__(Service)
    service.logger = MagicMock()
    service.serverobj = None

    with pytest.raises(ConnectionToServiceError):
        service.import_templates_from_json(_report())


@pytest.mark.unit
def test_import_templates_from_dict_builds_the_tree(service, store):
    count = service.import_templates_from_json(_report())

    assert count == 3
    root, intro, images = store.templates
    assert (root.name, intro.name, images.name) == ("Report", "Intro", "Images")
    assert root.master and root.parent is None
    assert root.children == [intro.guid, images.guid]
    assert intro.parent == root.guid and images.parent == root.guid
    assert images.report_type == "Layout:panel"
    assert images.item_filter == "A|i_type|cont|image;"
    assert images.tags == "dp=dp227"
    assert images.get_params() == {"colormode": "dark"}


@pytest.mark.unit
@pytest.mark.parametrize("as_path", [str, Path], ids=["str", "Path"])
def test_import_templates_from_a_file_ignores_the_items_section(service, store, tmp_path, as_path):
    document = _report()
    document["items"] = [{"type": "string", "name": "Summary", "content": "Done."}]
    path = tmp_path / "report.json"
    path.write_text(json.dumps(document), encoding="utf-8")

    count = service.import_templates_from_json(as_path(path))

    assert count == 3
    assert [template.name for template in store.templates] == ["Report", "Intro", "Images"]
    assert all(isinstance(template, report_objects.TemplateREST) for template in store.templates)


@pytest.mark.unit
@pytest.mark.parametrize(
    "existing, imported_name",
    [
        ([("Report", None)], "Report (2)"),
        ([("Report", None), ("Report (2)", None)], "Report (3)"),
        # The first free number, so the new name never matches an existing report.
        ([("Report", None), ("Report (3)", None)], "Report (2)"),
        # Only a top-level report clashes, not a section with the same name.
        ([("Other", None), ("Report", "parent-guid")], "Report"),
    ],
    ids=["clash", "second-clash", "gap", "section-name"],
)
def test_import_templates_renames_the_root_on_a_name_clash(
    service, store, caplog, existing, imported_name
):
    store.templates = [_saved_template(name, parent) for name, parent in existing]
    saved = list(store.templates)
    document = _report()
    snapshot = copy.deepcopy(document)

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        count = service.import_templates_from_json(document)

    assert count == 3
    root = store.templates[len(saved)]
    assert root.master and root.name == imported_name
    # The existing templates keep their names, and the caller's document is unchanged.
    assert store.templates[: len(saved)] == saved
    assert [template.name for template in saved] == [name for name, _ in existing]
    assert document == snapshot
    renamed = imported_name != "Report"
    assert (f"automatically renamed to: '{imported_name}'" in caplog.text) is renamed


@pytest.mark.unit
def test_import_templates_reports_an_invalid_template_as_json_import_error(service, store):
    with pytest.raises(JSONImportError, match="invalid 'report_type'"):
        service.import_templates_from_json(_report(report_type="Layout:nope"))

    # The root was saved before the invalid section was found, and is removed again.
    assert store.templates == []


@pytest.mark.unit
@pytest.mark.parametrize(
    "intro", [{"sort_selection": "middle"}, {"params": "{}"}], ids=["sort_selection", "params"]
)
def test_import_templates_removes_the_root_after_any_loader_error(service, store, intro):
    # The template setters reject these values with ValueError, not with the
    # template check's own exception, after the root was saved.
    with pytest.raises(JSONImportError) as info:
        service.import_templates_from_json(_report(**intro))

    assert isinstance(info.value.__cause__, ValueError)
    assert store.templates == []


@pytest.mark.unit
@pytest.mark.parametrize(
    "failing, message",
    [("get_objects", "connection lost"), ("del_objects", "permission denied")],
)
def test_a_failed_cleanup_keeps_the_import_error(service, store, caplog, failing, message):
    lookups = []

    def get_objects(objtype=None, query=None):
        # The first lookup is the name check before the load; the second is the cleanup.
        lookups.append(objtype)
        if failing == "get_objects" and len(lookups) > 1:
            raise RuntimeError(message)
        return store.get_objects(objtype, query)

    service.serverobj.get_objects.side_effect = get_objects
    if failing == "del_objects":
        service.serverobj.del_objects.side_effect = RuntimeError(message)

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        with pytest.raises(JSONImportError, match="invalid 'report_type'"):
            service.import_templates_from_json(_report(report_type="Layout:nope"))

    assert message in caplog.text


@pytest.mark.unit
def test_failed_import_after_a_rename_removes_only_the_new_root(service, store):
    # Regression: the cleanup used to delete every template with the original root
    # name, which after a rename is the user's existing report.
    existing_root = _saved_template("Report")
    existing_section = _saved_template("Intro", parent=existing_root.guid)
    # Sections of another report, named like the imported root before and after the rename.
    same_name_section = _saved_template("Report", parent="other-report-guid")
    renamed_name_section = _saved_template("Report (2)", parent="other-report-guid")
    existing = [existing_root, existing_section, same_name_section, renamed_name_section]
    store.templates = list(existing)

    with pytest.raises(JSONImportError):
        service.import_templates_from_json(_report(report_type="Layout:nope"))

    service.serverobj.del_objects.assert_called_once()
    ((removed,),) = service.serverobj.del_objects.call_args.args
    assert removed.name == "Report (2)" and removed.master
    assert all(removed is not template for template in existing)
    assert store.templates == existing


@pytest.mark.unit
def test_import_templates_checks_the_document_before_using_the_service(service):
    document = _document(_template("Template_0", "Report"), _template("Template_0", "Copy"))

    with pytest.raises(JSONImportError, match="'Template_0' is used by more than one template"):
        service.import_templates_from_json(document)

    service.serverobj.get_objects.assert_not_called()
    service.serverobj.put_objects.assert_not_called()


@pytest.mark.unit
def test_import_templates_without_a_root_raises_json_import_error(service, store):
    document = _document(_template("Template_0", "Report", parent="Template_1"))

    with pytest.raises(JSONImportError):
        service.import_templates_from_json(document)

    service.serverobj.put_objects.assert_not_called()
    assert store.templates == []


@pytest.mark.unit
def test_import_templates_from_a_missing_file_raises_invalid_path(service, tmp_path):
    with pytest.raises(InvalidPath):
        service.import_templates_from_json(tmp_path / "missing.json")

    service.serverobj.get_objects.assert_not_called()


@pytest.mark.unit
def test_import_templates_with_an_empty_list_returns_zero(service, caplog):
    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        count = service.import_templates_from_json(_document())

    assert count == 0
    assert "The document has no templates." in caplog.text
    service.serverobj.get_objects.assert_not_called()
    service.serverobj.put_objects.assert_not_called()


@pytest.mark.unit
def test_template_import_and_export_emit_no_deprecation_warning(service, tmp_path):
    with warnings.catch_warnings(record=True) as records:
        warnings.simplefilter("always")
        service.import_templates_from_json(_report())
        service.export_templates_to_dict("Report")
        service.export_templates_to_json("Report", tmp_path / "report.json")

    assert _deprecations(records) == []


@pytest.mark.unit
def test_load_templates_warns_and_still_reads_the_old_format(service, store, tmp_path):
    # The deprecated format maps each id to the template, with no document around it.
    old_format = {entry.pop("id"): entry for entry in copy.deepcopy(_report()["templates"])}
    path = tmp_path / "old.json"
    path.write_text(json.dumps(old_format), encoding="utf-8")

    with pytest.warns(DeprecationWarning, match=re.escape(LOAD_TEMPLATES_DEPRECATION)) as records:
        service.load_templates(str(path))

    # One warning, pointing at the caller: the shared loader doesn't warn again.
    (deprecation,) = _deprecations(records)
    assert deprecation.filename == __file__
    assert [template.name for template in store.templates] == ["Report", "Intro", "Images"]


@pytest.mark.unit
def test_load_templates_logs_invalid_json_and_returns(service, tmp_path, caplog):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        with pytest.warns(DeprecationWarning):
            result = service.load_templates(str(path))

    assert result is None
    assert "does not have a correct JSON format" in caplog.text
    service.serverobj.put_objects.assert_not_called()


@pytest.mark.unit
def test_load_templates_logs_an_invalid_template_instead_of_raising(
    service, store, tmp_path, caplog
):
    old_format = {
        entry.pop("id"): entry
        for entry in copy.deepcopy(_report(report_type="Layout:nope")["templates"])
    }
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(old_format), encoding="utf-8")

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        with pytest.warns(DeprecationWarning):
            service.load_templates(str(path))

    assert "does not conform to the schema" in caplog.text
    assert "invalid 'report_type'" in caplog.text
    assert store.templates == []


@pytest.mark.unit
@pytest.mark.parametrize(
    "export, args",
    [
        ("export_templates_to_dict", ()),
        ("export_templates_to_json", ("report.json",)),
    ],
)
def test_export_templates_requires_a_connection(export, args):
    service = Service.__new__(Service)
    service.logger = MagicMock()
    service.serverobj = None

    with pytest.raises(ConnectionToServiceError):
        getattr(service, export)("Report", *args)


@pytest.mark.unit
def test_export_templates_of_an_unknown_report_raises_missing_report_error(service, tmp_path):
    service.import_templates_from_json(_report())
    path = tmp_path / "report.json"

    with pytest.raises(MissingReportError):
        service.export_templates_to_dict("Intro")
    with pytest.raises(MissingReportError):
        service.export_templates_to_json("Other", path)

    assert not path.exists()


@pytest.mark.unit
def test_export_templates_to_dict_returns_the_imported_document(service):
    document = _report()
    service.import_templates_from_json(document)

    assert service.export_templates_to_dict("Report") == document


@pytest.mark.unit
def test_export_templates_to_json_writes_the_document(service, tmp_path):
    service.import_templates_from_json(_report())
    # The exporter writes to the given name as is: it doesn't add ".json".
    path = tmp_path / "report.out"

    service.export_templates_to_json("Report", path)

    assert [entry.name for entry in tmp_path.iterdir()] == ["report.out"]
    assert json.loads(path.read_text(encoding="utf-8")) == _report()


@pytest.mark.ado_test
def test_import_then_export_templates_round_trip(adr_service_create) -> None:
    root_name = f"JSON round trip {uuid4().hex}"
    document = _report(root_name)

    count = adr_service_create.import_templates_from_json(document)
    try:
        exported = adr_service_create.export_templates_to_dict(root_name)
    finally:
        report = adr_service_create.get_report(root_name)
        adr_service_create.serverobj.del_objects(report.report)

    assert count == 3
    assert exported == document
