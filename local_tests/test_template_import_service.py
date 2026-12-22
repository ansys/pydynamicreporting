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

"""Smoke-test template JSON import and export against a disposable local ADR service."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
import json
from pathlib import Path
import random
import shutil
import stat
import tempfile

from ansys.dynamicreporting.core import Service
from ansys.dynamicreporting.core.exceptions import JSONImportError
from ansys.dynamicreporting.core.utils.report_objects import TemplateREST
from ansys.dynamicreporting.core.utils.report_remote_server import Server

INSTALL_LOC = r"C:\Program Files\ANSYS Inc\v271"
LOCAL_TESTS = Path(__file__).resolve().parent
SAMPLE_FILE = LOCAL_TESTS.parent / "tests" / "test_data" / "sample.json"
LABELS = {"Template_0": "root", "Template_1": "b", "Template_2": "c", "Template_3": "d"}


def tree_shape(templates: dict) -> tuple:
    """Return the root's ordered tree shape without template labels or GUIDs."""

    def shape(label: str) -> tuple:
        """Represent one node and its ordered descendants."""
        attrs = templates[label]
        return (
            attrs["name"],
            attrs["report_type"],
            attrs["tags"],
            json.dumps(attrs["params"], sort_keys=True),
            attrs["sort_selection"],
            attrs["item_filter"],
            tuple(shape(child) for child in attrs["children"]),
        )

    roots = [label for label, attrs in templates.items() if attrs["parent"] is None]
    if len(roots) != 1:
        raise RuntimeError(f"Expected one root; observed {roots!r}")
    return shape(roots[0])


@contextmanager
def _check(label: str) -> Iterator[None]:
    """Print one success line or raise a failure including the observed error."""
    try:
        yield
    except Exception as error:
        raise RuntimeError(f"{label}: {error!r}") from error
    print(f"PASS {label}")


def _expect(observed: object, expected: object) -> None:
    """Require the expected result, reporting the actual value otherwise."""
    if observed != expected:
        raise RuntimeError(f"Expected {expected!r}; observed {observed!r}")


def _expect_import_error(operation: Callable[[], object]) -> None:
    """Require the public JSON import exception."""
    try:
        operation()
    except JSONImportError:
        return
    raise RuntimeError("Expected JSONImportError; observed no exception")


def _relabel_sample(templates: dict) -> dict:
    """Replace the fixture labels and all their references with ordinary strings."""
    return {
        LABELS[label]: {
            **attrs,
            "parent": LABELS[attrs["parent"]] if attrs["parent"] is not None else None,
            "children": [LABELS[child] for child in attrs["children"]],
        }
        for label, attrs in templates.items()
    }


def _templates_by_guid(server: Server) -> dict[str, TemplateREST]:
    """Retrieve all persisted templates by GUID."""
    return {template.guid: template for template in server.get_objects(objtype=TemplateREST)}


def _check_round_trips(service: Service, server: Server, scratch: Path, sample: dict) -> None:
    """Check report file round trips and duplicate root names against the sample."""
    original_shape = tree_shape(sample)
    export_file = scratch / "export.json"

    with _check("load_templates makes report A available through get_report"):
        service.load_templates(str(SAMPLE_FILE))
        report = service.get_report("A")
        _expect(report.report.name if report.report is not None else None, "A")

    with _check("Report.export_json preserves the sample tree shape"):
        report.export_json(str(export_file))
        _expect(tree_shape(json.loads(export_file.read_text(encoding="utf-8"))), original_shape)

    with _check("re-importing the export keeps two A roots with the original tree shape"):
        service.load_templates(str(export_file))
        names = service.get_list_reports()
        if names.count("A") != 2 or "A (2)" in names:
            raise RuntimeError(f"Expected two A roots and no A (2); observed {names!r}")
        roots = [
            template
            for template in _templates_by_guid(server).values()
            if template.parent is None and template.name == "A"
        ]
        _expect(len(roots), 2)
        for root in roots:
            _expect(tree_shape(server.get_templates_as_dict(root.guid)), original_shape)

    with _check("Server.load_templates accepts arbitrary labels and preserves ordered tree shape"):
        before = set(_templates_by_guid(server))
        server.load_templates(_relabel_sample(sample))
        roots = [
            template
            for guid, template in _templates_by_guid(server).items()
            if guid not in before and template.parent is None
        ]
        _expect([root.name for root in roots], ["A"])
        _expect(tree_shape(server.get_templates_as_dict(roots[0].guid)), original_shape)


def _check_invalid_imports(service: Service, server: Server, scratch: Path) -> None:
    """Check malformed files fail without changing the server's template GUIDs."""
    with _check("invalid sort_selection raises JSONImportError and preserves template GUIDs"):
        templates = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))
        templates["Template_3"]["sort_selection"] = "invalid"
        invalid_file = scratch / "invalid-value.json"
        invalid_file.write_text(json.dumps(templates), encoding="utf-8")
        before = set(_templates_by_guid(server))
        _expect_import_error(lambda: service.load_templates(str(invalid_file)))
        _expect(set(_templates_by_guid(server)), before)

    with _check("invalid JSON raises JSONImportError and preserves template GUIDs"):
        broken_file = scratch / "broken.json"
        broken_file.write_text('{"broken": ', encoding="utf-8")
        before = set(_templates_by_guid(server))
        _expect_import_error(lambda: service.load_templates(str(broken_file)))
        _expect(set(_templates_by_guid(server)), before)


def main() -> None:
    """Start a local ADR service, run the smoke checks, and clean up the database."""
    scratch = Path(tempfile.mkdtemp(prefix="template-service-", dir=LOCAL_TESTS))
    try:
        service = Service(
            ansys_installation=INSTALL_LOC,
            db_directory=str(scratch / "db"),
            port=8000 + random.randint(0, 3999),
        )
        try:
            service.start(create_db=True, exit_on_close=True, delete_db=True)
            server = service.serverobj
            if server is None:
                raise RuntimeError(f"Expected a connected server; observed {server!r}")
            sample = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))
            _check_round_trips(service, server, scratch, sample)
            _check_invalid_imports(service, server, scratch)
        finally:
            service.stop()
    finally:
        # The exported JSON is read-only, which prevents deletion on Windows.
        export_file = scratch / "export.json"
        if export_file.exists():
            export_file.chmod(stat.S_IWRITE)
        shutil.rmtree(scratch)


if __name__ == "__main__":
    main()
