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

"""Smoke-test template JSON import and export with a disposable serverless ADR database."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import stat
import tempfile
import warnings

from ansys.dynamicreporting.core.exceptions import JSONImportError
from ansys.dynamicreporting.core.serverless import ADR, Template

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


def _expect_import_error(operation: Callable[[], object]) -> JSONImportError:
    """Return the public import exception or fail if the operation succeeds."""
    try:
        operation()
    except JSONImportError as error:
        return error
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


def _new_root(prior_guids: set[str]) -> Template:
    """Find the single newly imported root named A."""
    roots = [root for root in Template.filter(parent=None) if root.guid not in prior_guids]
    _expect([root.name for root in roots], ["A"])
    return roots[0]


def _tree_guids(root: Template) -> set[str]:
    """Collect the persisted GUIDs of a template and all its descendants."""
    guids = {root.guid}
    for child in root.children:
        guids.update(_tree_guids(child))
    return guids


def _export_tree(root: Template, path: Path) -> dict:
    """Export a root and read back the JSON file it produced."""
    root.to_json(str(path))
    return json.loads(path.read_text(encoding="utf-8"))


def _check_round_trips(adr: ADR, scratch: Path, sample: dict) -> None:
    """Check file and dictionary round trips against the original ordered shape."""
    original_shape = tree_shape(sample)
    export_file = scratch / "export.json"

    with _check("load_templates_from_file creates four templates"):
        adr.load_templates_from_file(SAMPLE_FILE)
        _expect(len(Template.filter()), 4)

    with _check("Template.to_json preserves the sample tree shape"):
        root = adr.get_report(name="A")
        exported = _export_tree(root, export_file)
        _expect(tree_shape(exported), original_shape)

    with _check(
        "re-importing the export creates eight templates with matching shape and new GUIDs"
    ):
        adr.load_templates_from_file(export_file)
        _expect(len(Template.filter()), 8)
        second = _new_root({root.guid})
        reexported = _export_tree(second, scratch / "export-second.json")
        _expect(tree_shape(reexported), original_shape)
        _expect(_tree_guids(root) & _tree_guids(second), set())
        first_guids = {attrs["guid"] for attrs in exported.values()} - {None}
        second_guids = {attrs["guid"] for attrs in reexported.values()} - {None}
        _expect(first_guids & second_guids, set())

    with _check("load_templates accepts Template.to_dict and preserves the tree shape"):
        adr.load_templates(root.to_dict())
        third = _new_root({root.guid, second.guid})
        _expect(tree_shape(third.to_dict()), original_shape)

    with _check("arbitrary template labels round-trip with the original tree shape"):
        adr.load_templates(_relabel_sample(sample))
        fourth = _new_root({root.guid, second.guid, third.guid})
        _expect(
            tree_shape(_export_tree(fourth, scratch / "export-relabelled.json")), original_shape
        )


def _check_invalid_imports(adr: ADR, scratch: Path) -> None:
    """Check malformed files fail without changing the number of templates."""
    with _check("orphaned template file raises JSONImportError and preserves the template count"):
        templates = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))
        templates["Template_0"]["children"].remove("Template_1")
        orphaned_file = scratch / "orphaned.json"
        orphaned_file.write_text(json.dumps(templates), encoding="utf-8")
        before = len(Template.filter())
        _expect_import_error(lambda: adr.load_templates_from_file(orphaned_file))
        _expect(len(Template.filter()), before)

    with _check("invalid sort_selection chains ValueError and preserves the template count"):
        templates = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))
        templates["Template_3"]["sort_selection"] = "invalid"
        invalid_file = scratch / "invalid-value.json"
        invalid_file.write_text(json.dumps(templates), encoding="utf-8")
        before = len(Template.filter())
        error = _expect_import_error(lambda: adr.load_templates_from_file(invalid_file))
        if not isinstance(error.__cause__, ValueError):
            raise RuntimeError(f"Expected ValueError cause; observed {error.__cause__!r}")
        _expect(len(Template.filter()), before)

    with _check("invalid JSON raises JSONImportError and preserves the template count"):
        broken_file = scratch / "broken.json"
        broken_file.write_text('{"broken": ', encoding="utf-8")
        before = len(Template.filter())
        _expect_import_error(lambda: adr.load_templates_from_file(broken_file))
        _expect(len(Template.filter()), before)


def _check_deprecated_alias() -> None:
    """Check the old import error name still resolves, with a warning."""
    with _check("deprecated TemplateEditorJSONLoadingError is JSONImportError and warns"):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", DeprecationWarning)
            from ansys.dynamicreporting.core.utils.exceptions import TemplateEditorJSONLoadingError

        if TemplateEditorJSONLoadingError is not JSONImportError:
            raise RuntimeError(
                f"Expected JSONImportError; observed {TemplateEditorJSONLoadingError!r}"
            )
        categories = [warning.category for warning in caught]
        if DeprecationWarning not in categories:
            raise RuntimeError(f"Expected DeprecationWarning; observed {categories!r}")


def main() -> None:
    """Run the serverless smoke checks and remove the disposable database and files."""
    scratch = Path(tempfile.mkdtemp(prefix="template-serverless-", dir=LOCAL_TESTS))
    try:
        adr = ADR(
            ansys_installation=INSTALL_LOC,
            db_directory=scratch / "db",
            static_directory=scratch / "static",
            media_directory=scratch / "media",
        )
        try:
            adr.setup(collect_static=True)
            sample = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))
            _check_round_trips(adr, scratch, sample)
            _check_invalid_imports(adr, scratch)
            _check_deprecated_alias()
        finally:
            adr.close()
    finally:
        # Exports are read-only, which prevents deletion on Windows.
        for export in scratch.glob("export*.json"):
            export.chmod(stat.S_IWRITE)
        shutil.rmtree(scratch)


if __name__ == "__main__":
    main()
