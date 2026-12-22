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

"""Run the focused browser-PDF pagination contract with the current product fixtures."""

import os
from pathlib import Path
import sys

import pytest

TEST_MODULE = Path(__file__).resolve().parents[1] / "tests" / "serverless" / "test_pdf_renderer.py"
INSTALL_LOC = os.environ.get("ADR_INSTALL_LOC", r"C:\Program Files\ANSYS Inc\v271")


def main() -> int:
    """Execute the generic pagination contract in portrait and landscape."""
    return int(
        pytest.main(
            [
                f"{TEST_MODULE}::test_prepare_content_for_pagination_handles_core_media_and_fragmentation",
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
