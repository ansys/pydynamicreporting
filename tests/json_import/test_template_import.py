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

"""JSON template import and export, without a server.

Covers the list-to-mapping conversion in ``json_import.templates`` and the
``Server`` template methods. The ``rest_server`` fixture stubs only the HTTP
calls, so the real ``create_template`` and template checks run. Export tests
also stub ``get_objects`` with real ``TemplateREST`` objects.
"""

from contextlib import contextmanager
import copy
import json
import logging
import os
from pathlib import Path
import stat
from unittest.mock import MagicMock
import warnings

import pytest

from ansys.dynamicreporting.core.exceptions import InvalidPath, JSONImportError
from ansys.dynamicreporting.core.utils import report_objects
from ansys.dynamicreporting.core.utils.json_import import (
    build_template_document,
    load_template_document,
)

PACKAGE_LOGGER = "ansys.dynamicreporting.core"
LOGGER = logging.getLogger("tests.json_import.templates")


def _entry(template_id, name, parent=None, children=(), **extra):
    """One ``templates`` entry with the keys the exporters always write."""
    return {
        "id": template_id,
        "name": name,
        "report_type": "Layout:basic",
        "item_filter": "",
        "parent": parent,
        "children": list(children),
        **extra,
    }


def _document(*templates, **top):
    # Copy, so a test can never change the shared TREE entries.
    return {"schema_version": "1.0.0", "templates": copy.deepcopy(list(templates)), **top}


# Root A with children B and C; B has child D. Two levels of children catch a
# child subtree being attached to the wrong sibling.
TREE = (
    _entry("Template_0", "A", children=["Template_1", "Template_2"]),
    _entry("Template_1", "B", "Template_0", ["Template_3"], report_type="Layout:panel"),
    _entry("Template_3", "D", "Template_1"),
    _entry("Template_2", "C", "Template_0"),
)


def _write(path, document):
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _pushed(server):
    """Return every template sent, in push order."""
    pushed = []
    for call in server.put_objects.call_args_list:
        objects = call.args[0]
        pushed.extend(objects if isinstance(objects, list) else [objects])
    return pushed


def _link_children(templates):
    """List each template under its parent, as the server does when it saves them."""
    by_guid = {template.guid: template for template in templates}
    for template in templates:
        if template.parent in by_guid:
            by_guid[template.parent].children.append(template.guid)
    return templates


def _shape(templates):
    """Map each template name to its parent's name and its children's names."""
    by_guid = {template.guid: template for template in templates}
    return {
        template.name: (
            by_guid[template.parent].name if template.parent else None,
            [by_guid[guid].name for guid in template.children],
        )
        for template in templates
    }


@contextmanager
def _no_deprecation_warning():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        yield
    assert [str(w.message) for w in caught if issubclass(w.category, DeprecationWarning)] == []


@pytest.fixture
def report_tree(rest_server):
    """Serve the ``TREE`` report from ``get_objects`` and return its root template."""
    a = rest_server.create_template(name="A")
    a.set_params({"properties": {"TOCitems": "1"}})
    a.set_sort_selection("first")
    a.set_tags("section=intro")
    a.set_filter("A|i_type|cont|image;")
    b = rest_server.create_template(name="B", parent=a, report_type="Layout:panel")
    c = rest_server.create_template(name="C", parent=a)
    d = rest_server.create_template(name="D", parent=b)
    rest_server.get_objects = MagicMock(return_value=[a, b, c, d])
    return a


# --- load_template_document / build_template_document ------------------------


@pytest.mark.unit
def test_load_maps_each_id_to_its_other_keys_in_document_order():
    templates = load_template_document(_document(*TREE), LOGGER)

    assert list(templates) == ["Template_0", "Template_1", "Template_3", "Template_2"]
    assert templates["Template_1"] == {
        "name": "B",
        "report_type": "Layout:panel",
        "item_filter": "",
        "parent": "Template_0",
        "children": ["Template_3"],
    }


@pytest.mark.unit
@pytest.mark.parametrize("as_type", [str, Path], ids=["str", "Path"])
def test_load_reads_a_file(tmp_path, as_type):
    path = _write(tmp_path / "report.json", _document(*TREE))

    assert list(load_template_document(as_type(path), LOGGER)) == [
        "Template_0",
        "Template_1",
        "Template_3",
        "Template_2",
    ]


@pytest.mark.unit
def test_load_leaves_the_callers_document_unchanged():
    document = _document(*TREE)
    before = copy.deepcopy(document)

    templates = load_template_document(document, LOGGER)
    assert document == before
    # The returned mapping is a copy: changing an entry leaves the caller's document unchanged.
    templates["Template_0"]["name"] = "A (1)"
    assert document == before


@pytest.mark.unit
def test_load_of_an_empty_list_returns_an_empty_mapping_with_a_warning(caplog):
    with caplog.at_level(logging.WARNING, logger=LOGGER.name):
        assert load_template_document(_document(), LOGGER) == {}

    assert "The document has no templates." in caplog.text


@pytest.mark.unit
def test_load_ignores_the_items_section():
    document = _document(*TREE, items=["not an item"], application="solver")

    assert len(load_template_document(document, LOGGER)) == 4


@pytest.mark.unit
def test_load_reports_every_bad_entry_in_one_error(caplog):
    document = _document(
        _entry("Template_0", "A", children=["Template_1"]),
        "Template_1",
        {"name": "no id", "parent": None, "children": []},
        _entry(1, "int id"),
        _entry(None, "null id"),
        _entry("Template_0", "duplicate"),
        _entry("Template_1", "good", "Template_0"),
    )

    with caplog.at_level(logging.WARNING, logger=LOGGER.name):
        with pytest.raises(JSONImportError) as excinfo:
            load_template_document(document, LOGGER)

    lines = excinfo.value.extra_detail.splitlines()
    assert lines == [
        "5 problems found:",
        "templates[1]: a template must be a JSON object, got str",
        "templates[2]: 'id' is required and must be a string, got None",
        "templates[3]: 'id' is required and must be a string, got 1",
        "templates[4]: 'id' is required and must be a string, got None",
        "templates[5]: 'id' 'Template_0' is used by more than one template",
    ]
    assert len([r for r in caplog.records if "could not be imported" in r.getMessage()]) == 5


@pytest.mark.unit
def test_build_lists_each_template_with_its_id_and_drops_the_root_guid():
    templates = {
        "Template_0": {"name": "A", "parent": None, "children": ["Template_1"], "guid": "x"},
        "Template_1": {"name": "B", "parent": "Template_0", "children": []},
    }
    before = copy.deepcopy(templates)

    document = build_template_document(templates)

    assert document == {
        "schema_version": "1.0.0",
        "templates": [
            {"id": "Template_0", "name": "A", "parent": None, "children": ["Template_1"]},
            {"id": "Template_1", "name": "B", "parent": "Template_0", "children": []},
        ],
    }
    assert templates == before


@pytest.mark.unit
def test_build_of_no_templates_is_a_valid_empty_document():
    document = build_template_document({})

    assert document == {"schema_version": "1.0.0", "templates": []}
    assert load_template_document(document, LOGGER) == {}


@pytest.mark.unit
def test_build_and_load_round_trip():
    templates = load_template_document(_document(*TREE), LOGGER)

    assert load_template_document(build_template_document(templates), LOGGER) == templates


# --- Server.import_templates_from_json -----------------------------------------


@pytest.mark.unit
def test_import_builds_the_tree_with_the_right_parents_and_children(rest_server):
    assert rest_server.import_templates_from_json(_document(*TREE)) == 4

    assert _shape(_link_children(_pushed(rest_server))) == {
        "A": (None, ["B", "C"]),
        "B": ("A", ["D"]),
        "C": ("A", []),
        "D": ("B", []),
    }


@pytest.mark.unit
def test_import_sets_each_templates_attributes(rest_server):
    root = _entry(
        "Template_0",
        "A",
        children=["Template_1"],
        params={"properties": {"TOCitems": "1"}},
        sort_selection="last",
        tags="section=intro",
        item_filter="A|i_type|cont|image;",
    )
    child = _entry("Template_1", "B", "Template_0", report_type="Layout:panel")

    rest_server.import_templates_from_json(_document(root, child))

    a, b = _pushed(rest_server)
    assert a.get_params() == {"properties": {"TOCitems": "1"}, "sort_selection": "last"}
    assert (a.report_type, a.tags, a.item_filter) == (
        "Layout:basic",
        "section=intro",
        "A|i_type|cont|image;",
    )
    assert (b.name, b.report_type, b.get_params(), b.tags, b.item_filter) == (
        "B",
        "Layout:panel",
        {},
        "",
        "",
    )


@pytest.mark.unit
def test_import_saves_the_root_before_its_children(rest_server):
    rest_server.import_templates_from_json(_document(*TREE))

    first_saved = _pushed(rest_server)[0]
    assert first_saved.name == "A"


@pytest.mark.unit
@pytest.mark.parametrize("as_type", [str, Path], ids=["str", "Path"])
def test_import_reads_a_file(rest_server, tmp_path, as_type):
    path = _write(tmp_path / "report.json", _document(*TREE))

    assert rest_server.import_templates_from_json(as_type(path)) == 4
    assert sorted(template.name for template in _pushed(rest_server)) == ["A", "B", "C", "D"]


@pytest.mark.unit
def test_import_of_an_empty_list_creates_nothing(rest_server, caplog):
    with caplog.at_level(logging.WARNING, logger=PACKAGE_LOGGER):
        assert rest_server.import_templates_from_json(_document(items=[])) == 0

    assert "The document has no templates." in caplog.text
    rest_server.put_objects.assert_not_called()


@pytest.mark.unit
def test_import_ignores_items_and_the_item_import_ignores_templates(rest_server, caplog):
    document = _document(
        *TREE,
        items=[{"type": "string", "name": "Summary", "content": "Done."}],
        application="solver",
    )

    with caplog.at_level(logging.WARNING, logger=PACKAGE_LOGGER):
        assert rest_server.import_templates_from_json(document) == 4
        assert sorted(template.name for template in _pushed(rest_server)) == ["A", "B", "C", "D"]
        rest_server.put_objects.reset_mock()
        assert rest_server.import_items_from_json(document) == 1

    items = [obj for obj in _pushed(rest_server) if isinstance(obj, report_objects.ItemREST)]
    assert [item.name for item in items] == ["Summary"]
    assert "Unknown key" not in caplog.text


@pytest.mark.unit
def test_import_accepts_entries_without_tags_or_params(rest_server):
    # The loader on main still reads item_filter, so the entry keeps it.
    root = {
        "id": "Template_0",
        "name": "A",
        "report_type": "Layout:basic",
        "item_filter": "",
        "parent": None,
        "children": [],
    }

    assert rest_server.import_templates_from_json(_document(root)) == 1

    (template,) = _pushed(rest_server)
    assert (template.get_params(), template.tags, template.item_filter) == ({}, "", "")


@pytest.mark.unit
def test_import_warnings_fall_back_to_the_package_logger(rest_server, caplog):
    document = _document(_entry("Template_0", "A", colour="red"), app_id="old")

    with caplog.at_level(logging.WARNING):
        rest_server.import_templates_from_json(document)

    package_messages = [r.getMessage() for r in caplog.records if r.name == PACKAGE_LOGGER]
    assert any("'app_id'" in message for message in package_messages)
    assert any("'colour'" in message for message in package_messages)


@pytest.mark.unit
def test_import_warnings_go_to_the_given_logger(rest_server, caplog):
    document = _document(_entry("Template_0", "A", colour="red"), app_id="old")

    with caplog.at_level(logging.WARNING):
        rest_server.import_templates_from_json(document, logger=LOGGER)

    assert {r.name for r in caplog.records if r.levelno >= logging.WARNING} == {LOGGER.name}
    assert "'app_id'" in caplog.text
    assert "'colour'" in caplog.text


@pytest.mark.unit
@pytest.mark.parametrize(
    ("root", "message"),
    [
        pytest.param(
            _entry("Template_0", "A", report_type="Layout:nope"),
            "invalid 'report_type' value: 'Layout:nope'",
            id="bad-report-type",
        ),
        pytest.param(
            _entry("Template_0", "A", item_filter="A|i_type|cont"),
            "item_filter convention",
            id="bad-item-filter",
        ),
    ],
)
def test_a_loader_error_is_raised_as_json_import_error(rest_server, root, message):
    with pytest.raises(JSONImportError, match=message):
        rest_server.import_templates_from_json(_document(root))

    rest_server.put_objects.assert_not_called()


@pytest.mark.unit
def test_a_document_error_is_raised_before_any_template_is_saved(rest_server):
    document = _document(*TREE, _entry("Template_0", "duplicate"))

    with pytest.raises(JSONImportError, match="'Template_0' is used by more than one template"):
        rest_server.import_templates_from_json(document)

    rest_server.put_objects.assert_not_called()


@pytest.mark.unit
def test_a_missing_file_raises_invalid_path(rest_server, tmp_path):
    with pytest.raises(InvalidPath):
        rest_server.import_templates_from_json(tmp_path / "missing.json")


@pytest.mark.unit
def test_a_document_without_a_root_is_rejected(rest_server):
    document = _document(_entry("Template_0", "A", "Template_1"))

    with pytest.raises(JSONImportError):
        rest_server.import_templates_from_json(document)

    rest_server.put_objects.assert_not_called()


# --- Server.export_templates_to_dict / export_templates_to_json ----------------


EXPORTED_TREE = {
    "schema_version": "1.0.0",
    "templates": [
        {
            "id": "Template_0",
            "name": "A",
            "report_type": "Layout:basic",
            "tags": "section=intro",
            "item_filter": "A|i_type|cont|image;",
            "params": {"properties": {"TOCitems": "1"}, "sort_selection": "first"},
            "sort_selection": "first",
            "parent": None,
            "children": ["Template_1", "Template_2"],
        },
        {
            "id": "Template_1",
            "name": "B",
            "report_type": "Layout:panel",
            "tags": "",
            "item_filter": "",
            "params": {},
            "sort_selection": "",
            "parent": "Template_0",
            "children": ["Template_3"],
        },
        {
            "id": "Template_3",
            "name": "D",
            "report_type": "Layout:basic",
            "tags": "",
            "item_filter": "",
            "params": {},
            "sort_selection": "",
            "parent": "Template_1",
            "children": [],
        },
        {
            "id": "Template_2",
            "name": "C",
            "report_type": "Layout:basic",
            "tags": "",
            "item_filter": "",
            "params": {},
            "sort_selection": "",
            "parent": "Template_0",
            "children": [],
        },
    ],
}


@pytest.mark.unit
def test_export_to_dict_builds_the_import_document(rest_server, report_tree):
    assert rest_server.export_templates_to_dict(report_tree.guid) == EXPORTED_TREE


@pytest.mark.unit
@pytest.mark.parametrize("as_type", [str, Path], ids=["str", "Path"])
def test_export_to_json_writes_the_document_to_a_writable_file(
    rest_server, report_tree, tmp_path, as_type
):
    path = tmp_path / "report"
    path.write_text("previous export, longer than nothing", encoding="utf-8")

    rest_server.export_templates_to_json(report_tree.guid, as_type(path))

    # The name is used as given: no ".json" is added, and the file stays writable.
    assert [child.name for child in tmp_path.iterdir()] == ["report"]
    assert json.loads(path.read_text(encoding="utf-8")) == EXPORTED_TREE
    assert stat.S_IMODE(os.stat(path).st_mode) & stat.S_IWRITE


@pytest.mark.unit
def test_export_then_import_round_trips(rest_server, report_tree):
    exported = rest_server.export_templates_to_dict(report_tree.guid)
    rest_server.put_objects.reset_mock()

    assert rest_server.import_templates_from_json(exported) == 4

    imported = _link_children(_pushed(rest_server))
    rest_server.get_objects.return_value = imported
    (root,) = [template for template in imported if template.parent is None]
    assert rest_server.export_templates_to_dict(root.guid) == exported


@pytest.mark.unit
def test_the_new_methods_emit_no_deprecation_warning(rest_server, report_tree, tmp_path):
    with _no_deprecation_warning():
        exported = rest_server.export_templates_to_dict(report_tree.guid)
        rest_server.export_templates_to_json(report_tree.guid, tmp_path / "report.json")
        rest_server.import_templates_from_json(exported)
        rest_server.import_templates_from_json(tmp_path / "report.json")
