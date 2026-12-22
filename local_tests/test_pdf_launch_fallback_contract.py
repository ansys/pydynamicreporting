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

"""Run the metadata-selected browser-launch contract (the filename predates fallback removal).

Use the current contract tests, including their parametrized errors and architectures.
The renderer launches by path once; it no longer inspects Playwright's registry or retries.
"""

import os
from pathlib import Path
import sys

import pytest

TEST_MODULE = Path(__file__).resolve().parents[1] / "tests" / "serverless" / "test_pdf_renderer.py"
INSTALL_LOC = os.environ.get("ADR_INSTALL_LOC", r"C:\Program Files\ANSYS Inc\v271")
TESTS = (
    "test_launch_product_browser_always_launches_metadata_selected_executable",
    "test_launch_product_browser_raises_without_launching_when_packaged_shell_is_missing",
    "test_playwright_pdf_wraps_launch_failure_and_keeps_original_cause",
    "test_playwright_pdf_logs_the_browser_launch_through_its_logger",
)


def main() -> int:
    """Run each launch contract and propagate pytest's process exit code."""
    return int(
        pytest.main(
            [
                *(f"{TEST_MODULE}::{name}" for name in TESTS),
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
