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

"""Deprecated ``Server`` template methods, without a server.

The deprecated methods must warn once, point the warning at the caller and
otherwise behave as before.
"""

from contextlib import contextmanager
import json
import logging
import os
from pathlib import Path
import re
import stat
from unittest.mock import MagicMock

import pytest

LOGGER = logging.getLogger("tests.json_import.deprecations")


def _method_warning(old, new):
    return (
        f"'Server.{old}' is deprecated since 1.1.0 and will be removed in 2.0. "
        f"Use 'Server.{new}' instead."
    )


# The deprecated template format: a mapping keyed by the template id.
OLD_TEMPLATES = {
    "Template_0": {
        "name": "A",
        "report_type": "Layout:basic",
        "tags": "",
        "params": {},
        "sort_selection": "",
        "item_filter": "",
        "parent": None,
        "children": ["Template_1"],
    },
    "Template_1": {
        "name": "B",
        "report_type": "Layout:basic",
        "tags": "",
        "params": {},
        "sort_selection": "",
        "item_filter": "",
        "parent": "Template_0",
        "children": [],
    },
}


def _deprecations(record):
    return [w for w in record if issubclass(w.category, DeprecationWarning)]


@contextmanager
def _warns_once(message):
    """Expect exactly one ``DeprecationWarning`` with ``message``, pointing at this file."""
    with pytest.warns(DeprecationWarning, match=f"^{re.escape(message)}$") as record:
        yield
    (warning,) = _deprecations(record)
    assert Path(warning.filename) == Path(__file__)


def _pushed_names(server):
    names = []
    for call in server.put_objects.call_args_list:
        objects = call.args[0]
        names.extend(obj.name for obj in (objects if isinstance(objects, list) else [objects]))
    return names


@pytest.fixture
def report_root(rest_server):
    """Serve a report A with one child B from ``get_objects`` and return A."""
    a = rest_server.create_template(name="A")
    b = rest_server.create_template(name="B", parent=a)
    rest_server.get_objects = MagicMock(return_value=[a, b])
    return a


# --- Deprecated Server template methods ----------------------------------------


@pytest.mark.unit
def test_load_templates_warns_and_still_loads(rest_server, caplog):
    templates = {
        key: {**attrs, "colour": "red"} if key == "Template_1" else attrs
        for key, attrs in OLD_TEMPLATES.items()
    }

    with caplog.at_level(logging.WARNING, logger=LOGGER.name):
        with _warns_once(_method_warning("load_templates", "import_templates_from_json")):
            assert rest_server.load_templates(templates, LOGGER) is None

    assert _pushed_names(rest_server) == ["A", "B"]
    # The logger is still passed to the template checks.
    assert "extra keys under 'Template_1'" in caplog.text


@pytest.mark.unit
def test_load_templates_from_file_warns_and_still_loads(rest_server, tmp_path):
    path = tmp_path / "templates.json"
    path.write_text(json.dumps(OLD_TEMPLATES), encoding="utf-8")

    with _warns_once(_method_warning("load_templates_from_file", "import_templates_from_json")):
        rest_server.load_templates_from_file(path)

    assert _pushed_names(rest_server) == ["A", "B"]


@pytest.mark.unit
def test_load_templates_from_file_still_raises_file_not_found(rest_server, tmp_path):
    missing = tmp_path / "missing.json"

    with _warns_once(_method_warning("load_templates_from_file", "import_templates_from_json")):
        with pytest.raises(FileNotFoundError, match="does not exist"):
            rest_server.load_templates_from_file(missing)

    rest_server.put_objects.assert_not_called()


@pytest.mark.unit
def test_get_templates_as_dict_warns_and_returns_the_old_format(rest_server, report_root):
    with _warns_once(_method_warning("get_templates_as_dict", "export_templates_to_dict")):
        templates = rest_server.get_templates_as_dict(report_root.guid)

    assert list(templates) == ["Template_0", "Template_1"]
    # The old format gives the root a throwaway guid; the new document leaves it out.
    root = dict(templates["Template_0"])
    assert isinstance(root.pop("guid"), str)
    assert root == OLD_TEMPLATES["Template_0"]
    assert templates["Template_1"] == OLD_TEMPLATES["Template_1"]


@pytest.mark.unit
def test_store_json_warns_once_and_still_writes_a_read_only_file(
    rest_server, report_root, tmp_path
):
    path = tmp_path / "templates.json"

    with _warns_once(_method_warning("store_json", "export_templates_to_json")):
        rest_server.store_json(report_root.guid, path)

    try:
        written = json.loads(path.read_text(encoding="utf-8"))
        assert list(written) == ["Template_0", "Template_1"]
        assert "guid" in written["Template_0"]
        assert stat.S_IMODE(os.stat(path).st_mode) & 0o222 == 0
    finally:
        # Let pytest remove the temporary folder.
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
