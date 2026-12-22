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

"""Call every mocked product-browser render test directly, without the pytest runner.

Selects the tests in ``tests/serverless/test_pdf_renderer.py`` that are built on
``_arrange_product_browser_renderer`` and need only ``tmp_path`` and ``monkeypatch``.
"""

import inspect
from pathlib import Path
import sys
import traceback
from tempfile import TemporaryDirectory

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.serverless import test_pdf_renderer as contract  # noqa: E402

SIMPLE_FIXTURES = {"tmp_path", "monkeypatch"}


def selected_tests():
    """Yield the mocked product-browser render tests that need only simple fixtures."""
    for name, function in inspect.getmembers(contract, inspect.isfunction):
        if not name.startswith("test_") or function.__module__ != contract.__name__:
            continue
        if not set(inspect.signature(function).parameters) <= SIMPLE_FIXTURES:
            continue
        if "_arrange_product_browser_renderer(" in inspect.getsource(function):
            yield name, function


def main() -> int:
    """Run every selected test and return a process exit code."""
    failures = 0
    total = 0
    for name, function in selected_tests():
        total += 1
        wanted = inspect.signature(function).parameters
        try:
            with (
                TemporaryDirectory(dir=Path(__file__).parent) as directory,
                pytest.MonkeyPatch.context() as monkeypatch,
            ):
                available = {"tmp_path": Path(directory), "monkeypatch": monkeypatch}
                function(**{param: available[param] for param in wanted})
        except Exception:  # noqa: BLE001 - report every failing case
            failures += 1
            print(f"FAIL  {name}")
            traceback.print_exc(limit=3)
        else:
            print(f"PASS  {name}")
    print(f"{total - failures} passed, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
