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

"""Tests for the template export of ``Report``.

No service is needed. The template exports run through an offline ``Server``
whose ``get_objects`` returns a fixed template tree, so the real exporter and
document builder run.
"""

import json
import logging
import os
from pathlib import Path
import re
import stat
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from ansys.dynamicreporting.core import Report
from ansys.dynamicreporting.core.exceptions import ConnectionToServiceError
from ansys.dynamicreporting.core.utils.report_remote_server import Server
from tests.json_document_helpers import number_guids

LOGGER_NAME = "test_report_json_export"
EXPORT_JSON_DEPRECATION = (
    "'Report.export_json' is deprecated since 1.1.0 and will be removed in 2.0. "
    "Use 'Report.export_templates_to_json' instead."
)

# The export, with each GUID replaced by its position (see number_guids).
EXPECTED_DOCUMENT = {
    "schema_version": "1.0.0",
    "templates": [
        {
            "guid": "guid-0",
            "name": "Report",
            "report_type": "Layout:basic",
            "tags": "",
            "item_filter": "",
            "params": {},
            "sort_selection": "",
            "parent": None,
            "children": ["guid-1"],
        },
        {
            "guid": "guid-1",
            "name": "Images",
            "report_type": "Layout:panel",
            "tags": "dp=dp227",
            "item_filter": "A|i_type|cont|image;",
            "params": {"colormode": "dark"},
            "sort_selection": "",
            "parent": "guid-0",
            "children": [],
        },
    ],
}


def _report_with_templates():
    """A report whose server holds a root template with one section."""
    server = Server()
    root = server.create_template(name="Report")
    images = server.create_template(name="Images", parent=root, report_type="Layout:panel")
    images.set_tags("dp=dp227")
    images.set_filter("A|i_type|cont|image;")
    images.set_params({"colormode": "dark"})
    server.get_objects = MagicMock(return_value=[root, images])
    service = SimpleNamespace(serverobj=server, logger=logging.getLogger(LOGGER_NAME))
    return Report(service=service, report_name="Report", report_obj=root)


def _deprecations(records):
    return [record for record in records if issubclass(record.category, DeprecationWarning)]


def _is_writable(path):
    return bool(os.stat(path).st_mode & stat.S_IWRITE)


@pytest.mark.unit
@pytest.mark.parametrize(
    "service",
    [None, SimpleNamespace(serverobj=None, logger=logging.getLogger(LOGGER_NAME))],
    ids=["no-service", "no-server"],
)
def test_template_export_requires_a_connection(service, tmp_path):
    report = Report(service=service, report_name="Report", report_obj=SimpleNamespace(guid="guid"))
    path = tmp_path / "report.json"

    with pytest.raises(ConnectionToServiceError):
        report.export_templates_to_dict()
    with pytest.raises(ConnectionToServiceError):
        report.export_templates_to_json(path)

    assert not path.exists()


@pytest.mark.unit
def test_export_templates_to_dict_returns_the_import_document():
    report = _report_with_templates()

    document = report.export_templates_to_dict()

    # The deprecated exporter gives the root a random "guid"; the document has the real one.
    assert document["templates"][0]["guid"] == report.report.guid
    assert number_guids(document) == EXPECTED_DOCUMENT


@pytest.mark.unit
@pytest.mark.parametrize("as_path", [str, Path], ids=["str", "Path"])
def test_export_templates_to_json_writes_an_indented_writable_file(tmp_path, as_path):
    # The exporter writes to the given name as is, and replaces an existing file.
    path = tmp_path / "report.out"
    path.write_text("old content", encoding="utf-8")

    report = _report_with_templates()
    report.export_templates_to_json(as_path(path))

    expected = json.dumps(report.export_templates_to_dict(), indent=4)
    assert path.read_text(encoding="utf-8") == expected
    assert [entry.name for entry in tmp_path.iterdir()] == ["report.out"]
    assert _is_writable(path)


@pytest.mark.unit
def test_export_json_warns_and_still_writes_the_old_format(tmp_path):
    path = tmp_path / "old.json"

    with pytest.warns(DeprecationWarning, match=re.escape(EXPORT_JSON_DEPRECATION)) as records:
        _report_with_templates().export_json(str(path))

    try:
        # One warning, pointing at the caller: the shared exporter doesn't warn again.
        (deprecation,) = _deprecations(records)
        assert deprecation.filename == __file__
        templates = json.loads(path.read_text(encoding="utf-8"))
        assert list(templates) == ["Template_0", "Template_1"]
        assert "guid" in templates["Template_0"]
        assert templates["Template_1"]["parent"] == "Template_0"
        assert not _is_writable(path)
    finally:
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)


@pytest.mark.unit
def test_export_json_logs_a_failure_instead_of_raising(tmp_path, caplog):
    report = _report_with_templates()
    # The report's root is not on the server, so the export fails.
    report.service.serverobj.get_objects.return_value = []

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        with pytest.warns(DeprecationWarning):
            report.export_json(str(tmp_path / "old.json"))

    assert "Exporting to JSON terminated for report: Report" in caplog.text
