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
real document checks and template loader run. The round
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
from tests.json_document_helpers import GUID_0, GUID_1, GUID_2, number_guids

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
            # Like the server, list each saved child under its parent.
            for parent in self.templates:
                if parent.guid == template.parent and template.guid not in parent.children:
                    parent.children.append(template.guid)
        return requests.codes.ok

    def del_objects(self, objects):
        objects = objects if isinstance(objects, list) else [objects]
        for template in objects:
            self.templates.remove(template)
        return requests.codes.ok


def _template(guid, name, parent=None, children=(), **extra):
    return {
        "guid": guid,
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
        _template(GUID_0, root_name, children=[GUID_1, GUID_2]),
        _template(GUID_1, "Intro", parent=GUID_0, **intro),
        _template(
            GUID_2,
            "Images",
            parent=GUID_0,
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
def test_import_templates_reports_an_invalid_template_as_json_import_error(service, store):
    with pytest.raises(JSONImportError, match="invalid 'report_type'"):
        service.import_templates_from_json(_report(report_type="Layout:nope"))

    # The tree is checked before anything is uploaded.
    assert store.templates == []


@pytest.mark.unit
@pytest.mark.parametrize(
    "intro", [{"sort_selection": "middle"}, {"params": "{}"}], ids=["sort_selection", "params"]
)
def test_import_templates_uploads_nothing_after_any_loader_error(service, store, intro):
    # The template setters reject these values with ValueError while the tree is
    # built locally, before anything is uploaded.
    with pytest.raises(JSONImportError) as info:
        service.import_templates_from_json(_report(**intro))

    assert isinstance(info.value.__cause__, ValueError)
    assert store.templates == []


@pytest.mark.unit
def test_import_templates_checks_the_document_before_using_the_service(service):
    document = _document(_template(GUID_0, "Report"), _template(GUID_0, "Copy"))

    with pytest.raises(JSONImportError, match=f"'{GUID_0}' is used by more than one template"):
        service.import_templates_from_json(document)

    service.serverobj.get_objects.assert_not_called()
    service.serverobj.put_objects.assert_not_called()


@pytest.mark.unit
def test_import_templates_without_a_root_raises_json_import_error(service, store):
    document = _document(_template(GUID_0, "Report", parent=GUID_1))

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
    old_format = {entry.pop("guid"): entry for entry in copy.deepcopy(_report()["templates"])}
    path = tmp_path / "old.json"
    path.write_text(json.dumps(old_format), encoding="utf-8")

    with pytest.warns(DeprecationWarning, match=re.escape(LOAD_TEMPLATES_DEPRECATION)) as records:
        service.load_templates(str(path))

    # One warning, pointing at the caller: the shared loader doesn't warn again.
    (deprecation,) = _deprecations(records)
    assert deprecation.filename == __file__
    assert [template.name for template in store.templates] == ["Report", "Intro", "Images"]


@pytest.mark.unit
def test_load_templates_logs_and_raises_on_invalid_json(service, tmp_path, caplog):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        with pytest.warns(DeprecationWarning):
            with pytest.raises(JSONImportError, match="is not valid JSON"):
                service.load_templates(str(path))

    assert "does not have a correct JSON format" in caplog.text
    service.serverobj.put_objects.assert_not_called()


@pytest.mark.unit
def test_load_templates_logs_and_raises_on_an_invalid_template(service, store, tmp_path, caplog):
    old_format = {
        entry.pop("guid"): entry
        for entry in copy.deepcopy(_report(report_type="Layout:nope")["templates"])
    }
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(old_format), encoding="utf-8")

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        with pytest.warns(DeprecationWarning):
            with pytest.raises(JSONImportError, match="invalid 'report_type'"):
                service.load_templates(str(path))

    assert "does not conform to the schema" in caplog.text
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

    assert number_guids(service.export_templates_to_dict("Report")) == number_guids(document)


@pytest.mark.unit
def test_export_templates_to_json_writes_the_document(service, tmp_path):
    service.import_templates_from_json(_report())
    # The exporter writes to the given name as is: it doesn't add ".json".
    path = tmp_path / "report.out"

    service.export_templates_to_json("Report", path)

    assert [entry.name for entry in tmp_path.iterdir()] == ["report.out"]
    written = json.loads(path.read_text(encoding="utf-8"))
    assert number_guids(written) == number_guids(_report())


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
    assert number_guids(exported) == number_guids(document)
