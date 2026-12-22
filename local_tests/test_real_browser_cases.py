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

"""Run the PDF module's real-browser cases against ADR_INSTALL_LOC.

Use pytest to supply current fixtures and expand parametrized cases, instead of manually
constructing the product context or assuming which additional fixtures each case needs.
"""

import ast
import os
from pathlib import Path
import sys

import pytest

TEST_MODULE = Path(__file__).resolve().parents[1] / "tests" / "serverless" / "test_pdf_renderer.py"
INSTALL_LOC = os.environ.get("ADR_INSTALL_LOC", r"C:\Program Files\ANSYS Inc\v271")


def main() -> int:
    """Run every test requiring the real product-browser fixture."""
    module = ast.parse(TEST_MODULE.read_text(encoding="utf-8"))
    selected = [
        f"{TEST_MODULE}::{node.name}"
        for node in module.body
        if isinstance(node, ast.FunctionDef)
        and node.name.startswith("test_")
        and any(arg.arg == "product_playwright_context" for arg in node.args.args)
    ]
    if not selected:
        raise RuntimeError(f"No real-browser tests found in {TEST_MODULE}")
    return int(
        pytest.main(
            [
                *selected,
                "--use-local-launcher",
                "--install-path",
                INSTALL_LOC,
                "-q",
                "-p",
                "no:cacheprovider",
                "--no-cov",
            ]
        )
    )


if __name__ == "__main__":
    sys.exit(main())
