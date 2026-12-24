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

"""Tests for ``ADR.import_items_from_json``, and parity with service mode."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

from django.db import DatabaseError
import numpy
import pytest

from ansys.dynamicreporting.core.exceptions import JSONImportError
from ansys.dynamicreporting.core.serverless import HTML, Item, String
from ansys.dynamicreporting.core.utils import report_objects

TEST_DATA = Path(__file__).parents[1] / "test_data"
SAMPLE = TEST_DATA / "adr_import" / "canonical_report.json"
TABLE_SETTINGS = ("labels_row", "rowlbls", "collbls", "plot", "format", "xaxis", "yaxis")
CONTENT_TYPES = ("string", "html", "tree")
"""Item types whose content is stored exactly as given."""


@pytest.mark.unit
def test_importing_the_package_does_not_load_the_import_machinery():
    # The entry points import the shared import code inside the method, so users
    # who never import JSON don't load it.
    code = (
        "import sys; "
        "import ansys.dynamicreporting.core; "
        "import ansys.dynamicreporting.core.serverless; "
        "print([n for n in sys.modules if 'json_import' in n])"
    )
    completed = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert completed.stdout.strip() == "[]"


def _sample_document(tmp_path, token):
    """Copy the sample document and its media into tmp_path, with ``token`` in each item name."""
    media = tmp_path / "media"
    media.mkdir()
    shutil.copy(TEST_DATA / "aa_00_0_alpha1.png", media / "contour.png")
    shutil.copy(TEST_DATA / "dam_break.mp4", media / "transient.mp4")
    shutil.copy(TEST_DATA / "flow2d.csf", media / "assembly.csf")
    (media / "solver.log").write_text("Solver finished.\n", encoding="utf-8")
    document = json.loads(SAMPLE.read_text(encoding="utf-8"))
    for item in document["items"]:
        item["name"] = f"{item['name']}-{token}"
    path = tmp_path / "report.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path, document


def _expected(document):
    """What each item should look like after the import, taken from the document."""
    expected = {}
    for item in document["items"]:
        entry = {
            "type": item["type"],
            "tags": item.get("tags", ""),
            "source": item.get("source", "json_import"),
        }
        if item["type"] in CONTENT_TYPES:
            entry["content"] = item["content"]
        if item["type"] == "table":
            entry["content"] = item["content"]["array"]
            entry.update({key: item[key] for key in TABLE_SETTINGS})
        expected[item["name"]] = entry
    return expected


def _read_serverless(token):
    found = {}
    sessions = set()
    for item in Item.filter(name__endswith=token):
        sessions.add(str(item.session.guid))
        entry = {"type": str(item.type), "tags": item.tags, "source": item.source}
        if entry["type"] in CONTENT_TYPES:
            entry["content"] = item.content
        if entry["type"] == "table":
            entry["content"] = item.content.tolist()
            entry.update({key: getattr(item, key) for key in TABLE_SETTINGS})
        found[item.name] = entry
    return sessions, found


def _read_service(server, token):
    items = server.get_objects(objtype=report_objects.ItemREST, query=f"A|i_name|cont|{token};")
    found = {}
    for item in items:
        entry = {"type": item.type, "tags": item.tags, "source": item.source}
        if item.type in CONTENT_TYPES:
            entry["content"] = item.payloaddata
        if item.type == "table":
            entry["content"] = numpy.asarray(item.payloaddata["array"]).tolist()
            entry.update({key: item.payloaddata.get(key) for key in TABLE_SETTINGS})
        found[item.name] = entry
    return {str(item.session) for item in items}, found


@pytest.mark.ado_test
def test_both_modes_import_the_sample_document_the_same_way(
    adr_service_create, adr_serverless, tmp_path
):
    token = f"json-import-{uuid4().hex[:12]}"
    path, document = _sample_document(tmp_path, token)
    expected = _expected(document)
    try:
        assert adr_service_create.import_items_from_json(path) == len(document["items"])
        assert adr_serverless.import_items_from_json(path) == len(document["items"])

        server = adr_service_create.serverobj
        service_sessions, service_items = _read_service(server, token)
        serverless_sessions, serverless_items = _read_serverless(token)

        assert service_items == expected
        assert serverless_items == expected
        # Imported items join the session each mode already uses.
        assert service_sessions == {str(server.get_default_session().guid)}
        assert serverless_sessions == {str(adr_serverless.session_guid)}
    finally:
        Item.filter(name__endswith=token).delete()


@pytest.mark.ado_test
def test_serverless_import_saves_nothing_when_a_later_item_is_invalid(adr_serverless):
    token = f"json-import-{uuid4().hex[:12]}"
    document = {
        "schema_version": "1.0.0",
        "items": [
            {"type": "string", "name": f"kept-{token}", "content": "Done."},
            {"type": "text", "name": "bad", "content": "x"},
        ],
    }
    count_before = adr_serverless.get_item_count()

    with pytest.raises(JSONImportError, match=r"items\[1\]"):
        adr_serverless.import_items_from_json(document)

    assert adr_serverless.get_item_count() == count_before


@pytest.mark.ado_test
def test_serverless_import_removes_saved_items_when_the_save_fails(adr_serverless, monkeypatch):
    token = f"json-import-{uuid4().hex[:12]}"

    def fail_save(self, **kwargs):
        raise DatabaseError("database is locked")

    # The second item fails at the database, after the first item is saved.
    monkeypatch.setattr(HTML, "save", fail_save)
    document = {
        "schema_version": "1.0.0",
        "items": [
            {"type": "string", "name": f"first-{token}", "content": "Done."},
            {"type": "html", "name": f"second-{token}", "content": "<p>Done.</p>"},
        ],
    }

    with pytest.raises(JSONImportError) as excinfo:
        adr_serverless.import_items_from_json(document)

    assert isinstance(excinfo.value.__cause__, DatabaseError)
    assert not String.filter(name=f"first-{token}")


@pytest.mark.ado_test
def test_serverless_import_of_no_items_creates_nothing(adr_serverless, caplog):
    count_before = adr_serverless.get_item_count()

    assert adr_serverless.import_items_from_json({"schema_version": "1.0.0", "items": []}) == 0

    assert adr_serverless.get_item_count() == count_before
    assert "no items" in caplog.text


@pytest.mark.ado_test
def test_serverless_import_rejects_html_without_a_tag(adr_serverless):
    document = {
        "schema_version": "1.0.0",
        "items": [{"type": "html", "name": "Notes", "content": "hello"}],
    }
    with pytest.raises(JSONImportError, match=r"items\[0\] \('Notes'\)"):
        adr_serverless.import_items_from_json(document)
