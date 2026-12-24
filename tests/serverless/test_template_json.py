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

"""Tests for the serverless template JSON import and export.

Covers ``ADR.import_templates_from_json``, ``ADR.export_templates_to_*``,
``Template.export_templates_to_*`` and the deprecated methods they replace.
"""

import copy
import json
import os
from pathlib import Path
import re
import stat
import uuid
import warnings

import pytest

from ansys.dynamicreporting.core.exceptions import ADRException, InvalidPath, JSONImportError
from ansys.dynamicreporting.core.serverless import (
    ADR,
    BasicLayout,
    BoxLayout,
    Item,
    PanelLayout,
    Template,
    TOCLayout,
)
from tests.json_document_helpers import GUID_0, GUID_1, GUID_2, GUID_3, number_guids

SAMPLE_OLD_FORMAT = Path(__file__).parents[1] / "test_data" / "sample.json"
"""A template tree in the deprecated ``Template_N``-keyed format."""


def _unique(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def _deprecation_message(old, new):
    return re.escape(
        f"'{old}' is deprecated since 1.1.0 and will be removed in 2.0. Use '{new}' instead."
    )


def _document(root_name):
    """A four-template report whose root lists its children out of order."""
    return {
        "schema_version": "1.0.0",
        "templates": [
            {
                "guid": GUID_0,
                "name": root_name,
                "report_type": "Layout:basic",
                "parent": None,
                "children": [GUID_2, GUID_1],
                "params": {"HTML": "<h1>Report</h1>"},
                "item_filter": "",
                "sort_selection": "",
                "tags": "dp=json",
            },
            {
                "guid": GUID_1,
                "name": "Panel",
                "report_type": "Layout:panel",
                "parent": GUID_0,
                "children": [],
                "params": {"comments": "Results"},
                "item_filter": "A|i_tags|cont|dp=dp227;",
                "sort_selection": "first",
                "tags": "",
            },
            {
                "guid": GUID_2,
                "name": "Contents",
                "report_type": "Layout:basic",
                "parent": GUID_0,
                "children": [GUID_3],
                "params": {"column_count": 2},
                "item_filter": "",
                "sort_selection": "",
                "tags": "section=1",
            },
            {
                "guid": GUID_3,
                "name": "TOC",
                "report_type": "Layout:toc",
                "parent": GUID_2,
                "children": [],
                "params": {},
                "item_filter": "O|s_app|cont|solver;",
                "sort_selection": "",
                "tags": "",
            },
        ],
    }


def _tree(template):
    """Each template under ``template``, depth first, as it is stored."""
    rows = [
        {
            "name": template.name,
            "report_type": template.report_type,
            "parent": None if template.parent is None else template.parent.name,
            "children": [child.name for child in template.children],
            "params": template.get_params(),
            "item_filter": template.item_filter,
            "sort_selection": template.get_sort_selection(),
            "tags": template.tags,
        }
    ]
    for child in template.children:
        rows.extend(_tree(child))
    return rows


def _create_tree(adr, root_name):
    """Create a report through the template API and return its root and first child."""
    root = adr.create_template(
        BasicLayout,
        name=root_name,
        parent=None,
        tags="dp=dp1",
        params='{"HTML": "<h1>Serverless Simulation Report</h1>"}',
    )
    panel = adr.create_template(
        PanelLayout, name="Panel", parent=root, tags="dp=dp2", item_filter="A|i_tags|cont|dp=dp2;"
    )
    contents = adr.create_template(BasicLayout, name="Contents", parent=root, tags="dp=dp3")
    contents.set_sort_selection("last")
    contents.save()
    adr.create_template(TOCLayout, name="TOC", parent=contents)
    return adr.get_report(guid=root.guid), panel


def _items(token):
    return [
        {"type": "string", "name": f"note-{token}", "content": "Done."},
        {"type": "html", "name": f"summary-{token}", "content": "<p>Done.</p>"},
    ]


def _remove_items(token):
    Item.filter(name__endswith=token).delete()


def _is_writable(path):
    return bool(Path(path).stat().st_mode & stat.S_IWRITE)


@pytest.mark.ado_test
def test_import_from_dict_builds_the_tree(adr_serverless):
    root_name = _unique("json-import-tree")

    created = adr_serverless.import_templates_from_json(_document(root_name))

    assert created == 4
    root = adr_serverless.get_report(name=root_name)
    assert _tree(root) == [
        {
            "name": root_name,
            "report_type": "Layout:basic",
            "parent": None,
            "children": ["Contents", "Panel"],
            "params": {"HTML": "<h1>Report</h1>"},
            "item_filter": "",
            "sort_selection": "",
            "tags": "dp=json",
        },
        {
            "name": "Contents",
            "report_type": "Layout:basic",
            "parent": root_name,
            "children": ["TOC"],
            "params": {"column_count": 2},
            "item_filter": "",
            "sort_selection": "",
            "tags": "section=1",
        },
        {
            "name": "TOC",
            "report_type": "Layout:toc",
            "parent": "Contents",
            "children": [],
            "params": {},
            "item_filter": "O|s_app|cont|solver;",
            "sort_selection": "",
            "tags": "",
        },
        {
            "name": "Panel",
            "report_type": "Layout:panel",
            "parent": root_name,
            "children": [],
            # The sort selection is stored in the params.
            "params": {"comments": "Results", "sort_selection": "first"},
            "item_filter": "A|i_tags|cont|dp=dp227;",
            "sort_selection": "first",
            "tags": "",
        },
    ]


@pytest.mark.ado_test
def test_import_leaves_the_document_unchanged_and_does_not_warn(adr_serverless):
    document = _document(_unique("json-import-unchanged"))
    original = copy.deepcopy(document)

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        adr_serverless.import_templates_from_json(document)

    assert document == original
    assert [w for w in record if issubclass(w.category, DeprecationWarning)] == []


@pytest.mark.ado_test
@pytest.mark.parametrize(
    ("encoding", "as_str"),
    [("utf-8", False), ("utf-8-sig", True)],
    ids=["utf8-path", "utf8-bom-str"],
)
def test_import_from_file(adr_serverless, tmp_path, encoding, as_str):
    root_name = _unique("json-import-file")
    path = tmp_path / "templates.json"
    path.write_text(json.dumps(_document(root_name)), encoding=encoding)

    created = adr_serverless.import_templates_from_json(str(path) if as_str else path)

    assert created == 4
    root = adr_serverless.get_report(name=root_name)
    assert [row["name"] for row in _tree(root)] == [root_name, "Contents", "TOC", "Panel"]


@pytest.mark.ado_test
def test_import_of_an_empty_templates_list_creates_nothing(adr_serverless, caplog):
    reports_before = adr_serverless.get_report_count()

    created = adr_serverless.import_templates_from_json(
        {"schema_version": "1.0.0", "templates": []}
    )

    assert created == 0
    assert adr_serverless.get_report_count() == reports_before
    assert "The document has no templates." in caplog.text


@pytest.mark.ado_test
def test_import_requires_the_templates_section(adr_serverless):
    token = _unique("json-import-items-only")
    items_before = adr_serverless.get_item_count()
    document = {
        "schema_version": "1.0.0",
        "items": _items(token),
    }

    with pytest.raises(JSONImportError, match="'templates' is required"):
        adr_serverless.import_templates_from_json(document)

    assert adr_serverless.get_item_count() == items_before


@pytest.mark.ado_test
def test_each_import_reads_only_its_own_section(adr_serverless):
    root_name = _unique("json-import-combined")
    token = _unique("json-import-combined")
    document = _document(root_name)
    document["items"] = _items(token)
    reports_before = adr_serverless.get_report_count()
    items_before = adr_serverless.get_item_count()
    try:
        assert adr_serverless.import_templates_from_json(document) == 4
        assert adr_serverless.get_item_count() == items_before
        assert adr_serverless.get_report_count() == reports_before + 1

        assert adr_serverless.import_items_from_json(document) == 2
        assert adr_serverless.get_report_count() == reports_before + 1
        assert sorted(item.name for item in Item.filter(name__endswith=token)) == [
            f"note-{token}",
            f"summary-{token}",
        ]
    finally:
        _remove_items(token)


@pytest.mark.ado_test
@pytest.mark.parametrize(
    ("index", "change", "message", "cause"),
    [
        (0, {"item_filter": "A|i_tags|cont"}, "item_filter convention", None),
        (
            0,
            {"report_type": "Layout:bad"},
            "invalid 'report_type' value: 'Layout:bad'",
            None,
        ),
        (1, {"item_filter": "X|i_tags|cont|a"}, f"under '{GUID_1}'", None),
        (0, {"sort_selection": "middle"}, "sort selection not among the acceptable", ValueError),
    ],
    ids=["item-filter", "report-type", "child-item-filter", "sort-selection"],
)
def test_import_reports_an_invalid_template_as_a_json_import_error(
    adr_serverless, index, change, message, cause
):
    document = _document(_unique("json-import-invalid"))
    document["templates"][index].update(change)

    with pytest.raises(JSONImportError, match=re.escape(message)) as excinfo:
        adr_serverless.import_templates_from_json(document)

    # The tree check raises JSONImportError itself; a template setter's error is the cause.
    actual_cause = excinfo.value.__cause__
    assert (None if actual_cause is None else type(actual_cause)) is cause


@pytest.mark.ado_test
def test_import_without_a_root_raises_json_import_error(adr_serverless):
    document = _document(_unique("json-import-no-root"))
    document["templates"][0]["parent"] = GUID_2

    with pytest.raises(JSONImportError, match="No report or root template found"):
        adr_serverless.import_templates_from_json(document)


@pytest.mark.ado_test
def test_import_rejects_duplicate_guids(adr_serverless):
    root_name = _unique("json-import-duplicate")
    document = _document(root_name)
    document["templates"][3]["guid"] = GUID_1

    with pytest.raises(
        JSONImportError, match=rf"templates\[3\]: 'guid' '{GUID_1}' is used by more"
    ):
        adr_serverless.import_templates_from_json(document)

    assert not Template.filter(name=root_name)


@pytest.mark.ado_test
def test_import_lists_every_malformed_entry(adr_serverless):
    root_name = _unique("json-import-malformed")
    document = _document(root_name)
    document["templates"][1] = GUID_1
    del document["templates"][2]["guid"]

    with pytest.raises(JSONImportError) as excinfo:
        adr_serverless.import_templates_from_json(document)

    message = str(excinfo.value)
    assert "2 problems found" in message
    assert "templates[1]: a template must be a JSON object, got str" in message
    assert "templates[2]: 'guid' is required and must be a GUID, got None" in message
    assert not Template.filter(name=root_name)


@pytest.mark.ado_test
def test_import_of_a_missing_file_raises_invalid_path(adr_serverless, tmp_path):
    with pytest.raises(InvalidPath, match="missing.json"):
        adr_serverless.import_templates_from_json(tmp_path / "missing.json")


@pytest.mark.ado_test
def test_import_rejects_the_deprecated_template_format(adr_serverless):
    # The deprecated format has no schema_version; it is read only by the deprecated loaders.
    old_format = json.loads(SAMPLE_OLD_FORMAT.read_text(encoding="utf-8"))

    with pytest.raises(JSONImportError, match="'schema_version' is required"):
        adr_serverless.import_templates_from_json(old_format)


@pytest.mark.ado_test
def test_import_requires_setup(adr_serverless, monkeypatch):
    monkeypatch.setattr(ADR, "_is_setup", False)

    with pytest.raises(RuntimeError, match="ADR has not been set up"):
        adr_serverless.import_templates_from_json(_document(_unique("json-import-no-setup")))


@pytest.mark.ado_test
def test_export_import_round_trip(adr_serverless):
    root, panel = _create_tree(adr_serverless, _unique("json-export-round-trip"))

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        exported = root.export_templates_to_dict()

    assert [w for w in record if issubclass(w.category, DeprecationWarning)] == []
    assert set(exported) == {"schema_version", "templates"}
    assert exported["schema_version"] == "1.0.0"
    templates = exported["templates"]
    guids = [entry["guid"] for entry in templates]
    assert guids[:2] == [str(root.guid), str(panel.guid)]
    assert [entry["name"] for entry in templates] == [root.name, "Panel", "Contents", "TOC"]
    assert templates[0]["parent"] is None
    assert templates[0]["children"] == [guids[1], guids[2]]
    assert templates[1]["item_filter"] == "A|i_tags|cont|dp=dp2;"
    assert templates[2]["sort_selection"] == "last"
    assert templates[3]["parent"] == guids[2]

    copy_name = _unique("json-export-round-trip-copy")
    imported = copy.deepcopy(exported)
    imported["templates"][0]["name"] = copy_name
    assert adr_serverless.import_templates_from_json(imported) == 4

    again = adr_serverless.get_report(name=copy_name).export_templates_to_dict()
    assert number_guids(again) == number_guids(imported)
    assert set(guids).isdisjoint(entry["guid"] for entry in again["templates"])
    # The import leaves the original report alone.
    assert root.export_templates_to_dict() == exported


@pytest.mark.ado_test
def test_a_box_layout_keeps_its_child_positions_through_a_round_trip(adr_serverless):
    name = _unique("json-export-box")
    top = adr_serverless.create_template(BasicLayout, name=name, parent=None)
    box = adr_serverless.create_template(BoxLayout, name="Box", parent=top)
    expected = {}
    for index, child_name in enumerate(("Left", "Right")):
        child = adr_serverless.create_template(PanelLayout, name=child_name, parent=box)
        expected[child_name] = [300 * index, 20, 300, 200, "self"]
        box.set_child_position(str(child.guid), expected[child_name][:4])
    box.save()
    document = adr_serverless.export_templates_to_dict(name=name)
    copy_name = _unique("json-export-box-copy")
    document["templates"][0]["name"] = copy_name

    # Importing twice also shows that a second import doesn't clash with the first.
    for _ in range(2):
        adr_serverless.import_templates_from_json(document)

    copies = Template.filter(name=copy_name, parent=None)
    assert len(copies) == 2
    for imported in copies:
        (imported_box,) = imported.children
        boxes = imported_box.get_children_layout()
        assert {c.name: boxes[str(c.guid)] for c in imported_box.children} == expected


@pytest.mark.ado_test
def test_export_templates_to_json_writes_an_importable_file(adr_serverless, tmp_path):
    root, _ = _create_tree(adr_serverless, _unique("json-export-file"))
    path = tmp_path / "report.txt"
    path.write_text("not json", encoding="utf-8")

    root.export_templates_to_json(path)

    # The file is replaced as named, with no suffix added, and stays writable.
    assert not (tmp_path / "report.txt.json").exists()
    assert _is_writable(path)
    assert json.loads(path.read_text(encoding="utf-8")) == root.export_templates_to_dict()
    assert adr_serverless.import_templates_from_json(path) == 4
    assert len(Template.filter(name=root.name, parent=None)) == 2


@pytest.mark.ado_test
def test_export_of_a_child_template_raises(adr_serverless, tmp_path):
    _, panel = _create_tree(adr_serverless, _unique("json-export-child"))
    path = tmp_path / "child.json"

    with pytest.raises(ADRException, match="Only root templates can be exported."):
        panel.export_templates_to_dict()
    with pytest.raises(ADRException, match="Only root templates can be exported."):
        panel.export_templates_to_json(path)
    # Only root templates are reports, so the ADR lookup doesn't find a child.
    with pytest.raises(ADRException, match="Report not found"):
        adr_serverless.export_templates_to_json(path, guid=panel.guid)

    assert not path.exists()


@pytest.mark.ado_test
def test_adr_export_finds_the_report_by_name_or_guid(adr_serverless, tmp_path):
    root, _ = _create_tree(adr_serverless, _unique("json-export-adr"))
    expected = root.export_templates_to_dict()
    path = tmp_path / "by_name.json"

    assert adr_serverless.export_templates_to_dict(name=root.name) == expected
    assert adr_serverless.export_templates_to_dict(guid=root.guid) == expected
    adr_serverless.export_templates_to_json(str(path), name=root.name)
    assert json.loads(path.read_text(encoding="utf-8")) == expected


@pytest.mark.ado_test
def test_adr_export_keeps_the_saved_order_of_the_sections(adr_serverless):
    root = adr_serverless.create_template(BasicLayout, name=_unique("json-export-order"))
    root.save()
    for name in "ABC":
        adr_serverless.create_template(PanelLayout, name=name, parent=root).save()
    root.reorder_child(root.children[2], 0)
    root.save()

    document = adr_serverless.export_templates_to_dict(name=root.name)

    assert [entry["name"] for entry in document["templates"]] == [root.name, "C", "A", "B"]


@pytest.mark.ado_test
@pytest.mark.parametrize(
    ("lookup", "message"),
    [
        ({}, "At least one keyword argument must be provided"),
        ({"name": "json-export-no-such-report"}, "Report not found"),
    ],
    ids=["no-kwargs", "no-match"],
)
def test_adr_export_reports_a_missing_report(adr_serverless, tmp_path, lookup, message):
    path = tmp_path / "missing.json"

    with pytest.raises(ADRException, match=message):
        adr_serverless.export_templates_to_dict(**lookup)
    with pytest.raises(ADRException, match=message):
        adr_serverless.export_templates_to_json(path, **lookup)

    assert not path.exists()


def _old_format(root_name):
    old_format = json.loads(SAMPLE_OLD_FORMAT.read_text(encoding="utf-8"))
    old_format["Template_0"]["name"] = root_name
    return old_format


@pytest.mark.ado_test
def test_load_templates_is_deprecated_but_still_works(adr_serverless):
    root_name = _unique("json-deprecated-load")

    with pytest.warns(
        DeprecationWarning,
        match=_deprecation_message("ADR.load_templates", "ADR.import_templates_from_json"),
    ) as record:
        adr_serverless.load_templates(_old_format(root_name))

    assert len([w for w in record if issubclass(w.category, DeprecationWarning)]) == 1
    root = adr_serverless.get_report(name=root_name)
    assert [row["name"] for row in _tree(root)] == [root_name, "B", "C", "D"]


@pytest.mark.ado_test
def test_load_templates_from_file_is_deprecated_but_still_works(adr_serverless, tmp_path):
    root_name = _unique("json-deprecated-load-file")
    path = tmp_path / "old_format.json"
    path.write_text(json.dumps(_old_format(root_name)), encoding="utf-8")

    with pytest.warns(
        DeprecationWarning,
        match=_deprecation_message(
            "ADR.load_templates_from_file", "ADR.import_templates_from_json"
        ),
    ) as record:
        adr_serverless.load_templates_from_file(path)

    # Only the method the caller used warns, not the one it used to call.
    assert len([w for w in record if issubclass(w.category, DeprecationWarning)]) == 1
    root = adr_serverless.get_report(name=root_name)
    assert [row["name"] for row in _tree(root)] == [root_name, "B", "C", "D"]


@pytest.mark.ado_test
def test_load_templates_from_file_still_raises_file_not_found(adr_serverless, tmp_path):
    path = tmp_path / "missing.json"

    with pytest.warns(DeprecationWarning, match="'ADR.load_templates_from_file' is deprecated"):
        with pytest.raises(FileNotFoundError, match="does not exist"):
            adr_serverless.load_templates_from_file(path)


@pytest.mark.ado_test
def test_to_dict_is_deprecated_but_returns_the_old_format(adr_serverless):
    root, _ = _create_tree(adr_serverless, _unique("json-deprecated-to-dict"))

    with pytest.warns(
        DeprecationWarning,
        match=_deprecation_message("Template.to_dict", "Template.export_templates_to_dict"),
    ):
        old_format = root.to_dict()

    assert list(old_format) == [f"Template_{i}" for i in range(4)]
    assert old_format["Template_0"]["name"] == root.name
    assert old_format["Template_0"]["children"] == ["Template_1", "Template_2"]
    # The old format gives the root a new guid and its descendants none.
    uuid.UUID(old_format["Template_0"]["guid"])
    assert old_format["Template_0"]["guid"] != str(root.guid)
    assert all(old_format[key]["guid"] is None for key in ("Template_1", "Template_2"))


@pytest.mark.ado_test
def test_to_json_is_deprecated_but_still_appends_json_and_locks_the_file(adr_serverless, tmp_path):
    root, _ = _create_tree(adr_serverless, _unique("json-deprecated-to-json"))
    written = tmp_path / "old_format.json"
    try:
        with pytest.warns(
            DeprecationWarning,
            match=_deprecation_message("Template.to_json", "Template.export_templates_to_json"),
        ) as record:
            root.to_json(str(tmp_path / "old_format"))

        assert len([w for w in record if issubclass(w.category, DeprecationWarning)]) == 1
        assert not _is_writable(written)
        old_format = json.loads(written.read_text(encoding="utf-8"))
        assert old_format["Template_0"]["name"] == root.name
        assert "schema_version" not in old_format
    finally:
        # Let the tmp_path cleanup remove the file on Windows.
        if written.exists():
            os.chmod(written, stat.S_IREAD | stat.S_IWRITE)
