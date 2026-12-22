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
import re
import shutil
from time import perf_counter

INSTALL_LOC = r"C:\Program Files\ANSYS Inc\v271"
DB_DIR = Path(os.environ["ADR_DB_DIR"])
STATIC_DIR = Path(os.environ["ADR_STATIC_DIR"])
OUTPUT_DIR = Path.cwd() / "local_tests"
OUTPUT_PDF = OUTPUT_DIR / "deepdbr-serverless-browser.pdf"
OUTPUT_HTML_DIR = OUTPUT_DIR / "deepdbr-serverless-html-export"
OUTPUT_BROWSER_STAGE_DIR = OUTPUT_DIR / "deepdbr-serverless-browser-stage"
REPORT_NAME = os.environ["ADR_REPORT_NAME"]
MEDIA_URL = "/media1/"
STATIC_URL = "/static2/"


def _reset_output_path(path: Path) -> None:
    """Remove a stale local smoke-test output path before regenerating it."""
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


def _ansys_version_from_installation() -> str:
    """Extract the bundled Ansys version token needed by the standalone HTML exporter."""
    match = re.search(r"v(\d+)$", INSTALL_LOC)
    if match is None:
        raise RuntimeError(f"Could not derive an Ansys version token from: {INSTALL_LOC}")
    return match.group(1)


def _enable_debug_logging() -> None:
    """Raise ADR logging to DEBUG for this local deep-image smoke run."""
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG)
    for handler in logger.handlers:
        handler.setLevel(logging.DEBUG)

    logging.getLogger("asyncio").setLevel(logging.WARNING)
    logging.getLogger("tzlocal").setLevel(logging.WARNING)


def _export_browser_pdf_stage_html(adr) -> Path:
    """Preserve the browser-PDF `print='pdf'` HTML bundle for local inspection."""
    from ansys.dynamicreporting.core.serverless.html_exporter import ServerlessReportExporter

    html_content = adr.render_report(context={"print": "pdf"}, name=REPORT_NAME)
    exporter = ServerlessReportExporter(
        html_content=html_content,
        output_dir=OUTPUT_BROWSER_STAGE_DIR,
        media_dir=DB_DIR / "media",
        static_dir=STATIC_DIR,
        media_url=MEDIA_URL,
        static_url=STATIC_URL,
        filename="index.html",
        no_inline_files=True,
        ansys_version=_ansys_version_from_installation(),
        dark_mode=False,
        debug=True,
        logger=logging.getLogger(),
    )
    exporter.export()
    return OUTPUT_BROWSER_STAGE_DIR / "index.html"


def main() -> None:
    from ansys.dynamicreporting.core.serverless import ADR

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    _reset_output_path(OUTPUT_PDF)
    _reset_output_path(OUTPUT_HTML_DIR)
    _reset_output_path(OUTPUT_BROWSER_STAGE_DIR)

    total_start = perf_counter()

    adr = ADR(
        ansys_installation=INSTALL_LOC,
        db_directory=str(DB_DIR),
        media_directory=str(DB_DIR / "media"),
        static_directory=str(STATIC_DIR),
        media_url=MEDIA_URL,
        static_url=STATIC_URL,
        debug=True,
        logfile="stdout",
    )
    _enable_debug_logging()

    setup_start = perf_counter()
    adr.setup(collect_static=True)
    setup_elapsed = perf_counter() - setup_start

    print(f"ADR setup completed in {setup_elapsed:.2f} seconds.")
    print(f"Exporting deep-image serverless browser PDF for report: {REPORT_NAME}")

    html_export_start = perf_counter()
    html_export_path = adr.export_report_as_html(
        OUTPUT_HTML_DIR,
        name=REPORT_NAME,
        dark_mode=False,
    )
    html_export_elapsed = perf_counter() - html_export_start

    browser_stage_start = perf_counter()
    browser_stage_path = _export_browser_pdf_stage_html(adr)
    browser_stage_elapsed = perf_counter() - browser_stage_start

    export_start = perf_counter()
    adr.export_report_as_browser_pdf(
        filename=OUTPUT_PDF,
        name=REPORT_NAME,
        dark_mode=False,
        margins={"top": "20mm", "bottom": "20mm", "left": "15mm", "right": "15mm"},
        render_timeout=120.0,
    )
    export_elapsed = perf_counter() - export_start
    total_elapsed = perf_counter() - total_start

    print(f"Output path: {OUTPUT_PDF}")
    print(f"Standalone HTML export path: {html_export_path}")
    print(f"Browser-PDF staging HTML path: {browser_stage_path}")
    print("Deep-image serverless browser PDF export complete.")
    print(f"Standalone HTML export took {html_export_elapsed:.2f} seconds.")
    print(f"Browser-PDF staging HTML export took {browser_stage_elapsed:.2f} seconds.")
    print(f"Browser PDF export took {export_elapsed:.2f} seconds.")
    print(f"Total script time: {total_elapsed:.2f} seconds.")


if __name__ == "__main__":
    main()
