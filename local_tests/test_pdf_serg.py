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

import logging
import os
from pathlib import Path
from time import perf_counter


def _enable_debug_logging() -> None:
    adr_logger = logging.getLogger("ansys.dynamicreporting.core")
    adr_logger.setLevel(logging.DEBUG)

    root_logger = logging.getLogger()
    if root_logger.level > logging.DEBUG:
        root_logger.setLevel(logging.DEBUG)

    for logger in (adr_logger, root_logger):
        for handler in logger.handlers:
            handler.setLevel(logging.DEBUG)

    logging.getLogger("asyncio").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)


INSTALL_LOC = r"C:\Program Files\ANSYS Inc\v271"
DB_DIR = Path(os.environ["ADR_DB_DIR"])
STATIC_DIR = Path(os.environ["ADR_STATIC_DIR"])
OUTPUT_DIR = Path.cwd() / "local_tests"
OUTPUT_PDF = OUTPUT_DIR / "fluent-report-browser_server_report_api.pdf"
SERVER_API_PDF = OUTPUT_DIR / "fluent-report-browser_server_server_api.pdf"
REPORT_NAME = os.environ["ADR_REPORT_NAME"]


def main() -> None:
    import ansys.dynamicreporting.core as ADR
    from ansys.dynamicreporting.core.utils import report_remote_server

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    if OUTPUT_PDF.exists():
        OUTPUT_PDF.unlink()
    if SERVER_API_PDF.exists():
        SERVER_API_PDF.unlink()

    nexus_server = report_remote_server.Server()
    report_remote_server.launch_local_database_server(
        None,
        directory=str(DB_DIR),
        port=None,
        username=os.environ["ADR_USERNAME"],
        password=os.environ["ADR_PASSWORD"],
        terminate_on_python_exit=True,
        raise_exception=True,
        server_timeout=300.0,
        connect=nexus_server,
    )
    nexus_server.validate()
    service_url = nexus_server.get_URL()

    adr = ADR.Service(ansys_installation=INSTALL_LOC, logfile="stdout")
    _enable_debug_logging()
    adr.connect(
        url=service_url, username=os.environ["ADR_USERNAME"], password=os.environ["ADR_PASSWORD"]
    )
    report = adr.get_report(report_name=REPORT_NAME)
    print(report)

    print(f"Exporting browser PDF smoke output for report: {REPORT_NAME}")

    report.export_browser_pdf(
        file_name=OUTPUT_PDF,
        margins={"top": "20mm", "bottom": "20mm", "left": "15mm", "right": "15mm"},
        render_timeout=120.0,  # Two minutes
    )

    print(f"Report API output path: {OUTPUT_PDF}")

    adr.serverobj.export_report_as_browser_pdf(
        report_guid=report.report.guid,
        file_name=str(SERVER_API_PDF),
        landscape=False,
        margins={"top": "20mm", "bottom": "20mm", "left": "15mm", "right": "15mm"},
        render_timeout=120.0,
        ansys_installation=adr._ansys_installation,
        ansys_version=adr._ansys_version,
    )

    print(f"Server API output path: {SERVER_API_PDF}")
    print("Browser PDF export complete.")

    nexus_server.stop_local_server()


if __name__ == "__main__":
    main()
