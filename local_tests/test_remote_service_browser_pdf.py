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

"""Minimal local smoke test for the remote browser-PDF APIs.

This script reuses an already-running ADR service at ``SERVICE_URL``
and exercises both public remote browser-PDF entry points:

- ``Report.export_browser_pdf()``
- ``Server.export_report_as_browser_pdf()``

It intentionally avoids pytest and any server start-up so it can be rerun
quickly while iterating on the remote browser-render workflow.
"""

import logging
import os
from pathlib import Path
from time import perf_counter

from ansys.dynamicreporting.core import Service

INSTALL_LOC = r"C:\Program Files\ANSYS Inc\v271"
SERVICE_URL = os.environ.get("ADR_SERVICE_URL", "http://127.0.0.1:20840")
USERNAME = os.environ["ADR_USERNAME"]
PASSWORD = os.environ["ADR_PASSWORD"]
REPORT_NAME = "Parametric Report"
QUERY_PARAMS: dict[str, str | None] = {}
RENDER_TIMEOUT = 120.0
MARGINS = {
    "top": "20mm",
    "bottom": "20mm",
    "left": "15mm",
    "right": "15mm",
}
OUTPUT_DIR = Path.cwd() / "local_tests"
REPORT_API_PDF = OUTPUT_DIR / "ansys-fluent-simulation-report-report-api.pdf"
SERVER_API_PDF = OUTPUT_DIR / "ansys-fluent-simulation-report-server-api.pdf"


def _remove_previous_output(path: Path) -> None:
    """Delete a prior smoke-test PDF so each run reports the current artifact."""
    if path.exists():
        path.unlink()


def _print_result(label: str, output_path: Path, elapsed: float) -> None:
    """Print one concise result block for a generated browser PDF."""
    print(f"{label}: {output_path}")
    print(f"{label} export took {elapsed:.2f} seconds.")
    print(f"{label} size: {output_path.stat().st_size} bytes.")


def _enable_debug_logging() -> None:
    """Raise ADR logging to DEBUG for this local smoke run."""
    adr_logger = logging.getLogger("ansys.dynamicreporting.core")
    adr_logger.setLevel(logging.DEBUG)

    root_logger = logging.getLogger()
    if root_logger.level > logging.DEBUG:
        root_logger.setLevel(logging.DEBUG)

    for logger in (adr_logger, root_logger):
        for handler in logger.handlers:
            handler.setLevel(logging.DEBUG)

    # Keep common unrelated libraries from overwhelming the browser-PDF diagnostics.
    logging.getLogger("asyncio").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def main() -> None:
    """Run the live-service smoke test through both public browser-PDF APIs."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    _remove_previous_output(REPORT_API_PDF)
    _remove_previous_output(SERVER_API_PDF)

    service = Service(ansys_installation=INSTALL_LOC, logfile="stdout")
    _enable_debug_logging()

    connect_start = perf_counter()
    service.connect(url=SERVICE_URL, username=USERNAME, password=PASSWORD)
    connect_elapsed = perf_counter() - connect_start

    report = service.get_report(report_name=REPORT_NAME)

    report_api_start = perf_counter()
    report_api_success = report.export_browser_pdf(
        file_name=str(REPORT_API_PDF),
        query_params=dict(QUERY_PARAMS),
        margins=MARGINS,
        render_timeout=RENDER_TIMEOUT,
    )
    report_api_elapsed = perf_counter() - report_api_start
    if not report_api_success:
        raise RuntimeError("Report.export_browser_pdf() returned False.")

    server_api_start = perf_counter()
    service.serverobj.export_report_as_browser_pdf(
        report_guid=report.report.guid,
        file_name=str(SERVER_API_PDF),
        query=dict(QUERY_PARAMS),
        landscape=False,
        margins=MARGINS,
        render_timeout=RENDER_TIMEOUT,
        # The direct Server API does not auto-forward these from the connected Service.
        ansys_installation=service._ansys_installation,
        ansys_version=service._ansys_version,
    )
    server_api_elapsed = perf_counter() - server_api_start

    print(f"Connected to service in {connect_elapsed:.2f} seconds.")
    print(f"Report: {REPORT_NAME}")
    print(f"Query params: {QUERY_PARAMS}")
    _print_result("Report API PDF", REPORT_API_PDF, report_api_elapsed)
    _print_result("Server API PDF", SERVER_API_PDF, server_api_elapsed)


if __name__ == "__main__":
    main()
