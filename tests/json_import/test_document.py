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

"""The shared top level of JSON import documents, in ``json_import.document``.

The item import tests in ``test_service_import.py`` already cover most
document errors through ``Server.import_items_from_json``. These tests cover
what they don't: the folder returned for relative paths, the stricter
``schema_version`` forms, unreadable files, the ``templates`` section, the
combined problem report and writing documents.
"""

import json
import logging
from pathlib import Path
import re

import pytest

from ansys.dynamicreporting.core.exceptions import InvalidPath, JSONImportError
from ansys.dynamicreporting.core.utils.json_import.document import (
    DOCUMENT_KEYS,
    SCHEMA_VERSION,
    get_section,
    problems_error,
    read_document,
    save_document,
)

LOGGER = logging.getLogger("tests.json_import.document")


def _write(path, document):
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


@pytest.mark.unit
@pytest.mark.parametrize("as_type", [str, Path], ids=["str", "Path"])
def test_a_file_reads_with_its_folder_as_base_dir(tmp_path, as_type):
    document = {"schema_version": SCHEMA_VERSION, "templates": []}
    (tmp_path / "run").mkdir()
    path = _write(tmp_path / "run" / "report.json", document)

    raw, base_dir = read_document(as_type(path), LOGGER)

    assert raw == document
    assert base_dir == tmp_path / "run"


@pytest.mark.unit
def test_a_dict_reads_without_a_base_dir():
    document = {"schema_version": SCHEMA_VERSION, "items": []}

    raw, base_dir = read_document(document, LOGGER)

    assert raw == document
    assert base_dir is None


@pytest.mark.unit
@pytest.mark.parametrize(
    ("version", "message"),
    [
        pytest.param(1, "MAJOR.MINOR.PATCH.*got 1$", id="int"),
        pytest.param(1.0, "MAJOR.MINOR.PATCH.*got 1.0$", id="float"),
        pytest.param("01.0.0", "MAJOR.MINOR.PATCH", id="leading-zero"),
        pytest.param("1.0.0-beta.1", "MAJOR.MINOR.PATCH", id="pre-release"),
        pytest.param("1.0.0+build.5", "MAJOR.MINOR.PATCH", id="build-metadata"),
        pytest.param(" 1.0.0", "MAJOR.MINOR.PATCH", id="whitespace"),
        pytest.param("1.0.0.0", "MAJOR.MINOR.PATCH", id="four-parts"),
        pytest.param("0.9.0", "isn't supported", id="older-major"),
    ],
)
def test_schema_versions_outside_the_supported_form_are_rejected(version, message):
    with pytest.raises(JSONImportError, match=message):
        read_document({"schema_version": version, "templates": []}, LOGGER)


@pytest.mark.unit
def test_a_file_that_is_not_utf8_raises_json_import_error(tmp_path):
    path = tmp_path / "report.json"
    path.write_bytes(b'{"schema_version": "1.0.0", "application": "\xff"}')

    with pytest.raises(JSONImportError, match="not valid JSON"):
        read_document(path, LOGGER)


@pytest.mark.unit
def test_a_folder_instead_of_a_file_raises_invalid_path(tmp_path):
    with pytest.raises(InvalidPath, match=re.escape(str(tmp_path))):
        read_document(tmp_path, LOGGER)


@pytest.mark.unit
def test_every_documented_top_level_key_is_read_without_a_warning(caplog):
    document = {
        "schema_version": SCHEMA_VERSION,
        "application": "solver",
        "templates": [],
        "items": [],
    }
    assert set(document) == set(DOCUMENT_KEYS)

    with caplog.at_level(logging.WARNING, logger=LOGGER.name):
        read_document(document, LOGGER)

    assert caplog.records == []


@pytest.mark.unit
def test_get_section_returns_the_list(caplog):
    templates = [{"id": "Template_0"}]

    with caplog.at_level(logging.WARNING, logger=LOGGER.name):
        assert get_section({"templates": templates}, "templates", LOGGER) is templates

    assert caplog.records == []


@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "message"),
    [
        pytest.param({}, "'templates' is required", id="missing"),
        pytest.param({"templates": None}, "'templates' is required", id="null"),
        pytest.param({"templates": {}}, "'templates' must be a list, got dict", id="object"),
        pytest.param({"templates": "Template_0"}, "'templates' must be a list, got str", id="str"),
    ],
)
def test_get_section_rejects_a_missing_or_non_list_section(raw, message):
    with pytest.raises(JSONImportError, match=message):
        get_section(raw, "templates", LOGGER)


@pytest.mark.unit
def test_get_section_warns_about_an_empty_section(caplog):
    with caplog.at_level(logging.WARNING, logger=LOGGER.name):
        assert get_section({"templates": []}, "templates", LOGGER) == []

    assert [record.getMessage() for record in caplog.records] == ["The document has no templates."]


@pytest.mark.unit
def test_problems_error_counts_a_single_problem():
    error = problems_error(["templates[0]: bad"])

    assert isinstance(error, JSONImportError)
    assert error.extra_detail == "1 problem found:\ntemplates[0]: bad"


@pytest.mark.unit
def test_problems_error_lists_several_problems_in_order():
    error = problems_error(["templates[2]: second", "templates[0]: first"])

    assert error.extra_detail == "2 problems found:\ntemplates[2]: second\ntemplates[0]: first"
    assert str(error) == f"{JSONImportError.detail} : {error.extra_detail}"


@pytest.mark.unit
@pytest.mark.parametrize("as_type", [str, Path], ids=["str", "Path"])
def test_save_document_writes_indented_json_that_reads_back(tmp_path, as_type):
    document = {
        "schema_version": SCHEMA_VERSION,
        "templates": [{"id": "Template_0", "name": "Résumé ✓", "parent": None, "children": []}],
    }
    path = tmp_path / "report.json"

    save_document(document, as_type(path))

    assert path.read_text(encoding="utf-8") == json.dumps(document, indent=4)
    assert read_document(path, LOGGER)[0] == document


@pytest.mark.unit
def test_save_document_replaces_a_longer_existing_file(tmp_path):
    path = tmp_path / "report.json"
    path.write_text("x" * 10_000, encoding="utf-8")
    document = {"schema_version": SCHEMA_VERSION, "templates": []}

    save_document(document, path)

    assert json.loads(path.read_text(encoding="utf-8")) == document
