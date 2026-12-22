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

INSTALL_LOC = os.environ.get("ADR_INSTALL_LOC", r"C:\Program Files\ANSYS Inc\ANSYS Student\v261")
DB_DIR = Path(os.environ["ADR_DB_DIR"])
STATIC_DIR = Path(os.environ["ADR_STATIC_DIR"])
OUTPUT_DIR = Path.cwd() / "local_tests"
OUTPUT_PDF = OUTPUT_DIR / "ansys-fluent-simulation-report-browser.pdf"
OUTPUT_HTML_DIR = OUTPUT_DIR / "ansys-fluent-simulation-report-serverless-html-export"
OUTPUT_BROWSER_STAGE_DIR = OUTPUT_DIR / "fluent-browser-html-inspect"
REPORT_NAME = "Ansys Fluent Simulation Report"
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
    """Raise the configured ADR/root logger and its handlers to DEBUG for local smoke output.

    ``get_logger(logfile="stdout")`` currently configures the root logger via the public
    ``logging.getLogger()`` API, and it intentionally leaves both the logger and its handler at
    ``ERROR``. This local smoke script lifts those public logging objects to ``DEBUG`` so the
    browser-PDF readiness ``info`` and ``debug`` messages are visible during one representative
    export without reaching into ``ADR`` private attributes.
    """
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG)
    for handler in logger.handlers:
        handler.setLevel(logging.DEBUG)

    # ADR currently uses the root logger, so enabling its debug output would otherwise surface
    # unrelated library chatter that makes the readiness-step smoke output harder to read.
    logging.getLogger("asyncio").setLevel(logging.WARNING)
    logging.getLogger("tzlocal").setLevel(logging.WARNING)


def _export_browser_pdf_stage_html(adr) -> Path:
    """Preserve the browser-PDF `print='pdf'` HTML bundle for local inspection.

    `export_report_as_html()` intentionally renders with `print='html'`, which is a different
    product path from the one Chromium captures for browser-PDF. This helper recreates the
    browser-PDF staging bundle with the same `print='pdf'` render target that the real PDF export
    uses, then writes it to a stable local directory so it can be inspected after the run.
    """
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

    # This local smoke test targets the retained Fluent serverless report database and captures
    # both the standalone HTML export and the browser-PDF staging bundle for local inspection.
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
    print(f"Exporting browser PDF smoke output for report: {REPORT_NAME}")
    print("Browser-PDF readiness debug logging is enabled for this single export.")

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
        render_timeout=120.0,  # Two minutes in the API's documented seconds-based unit.
    )
    export_elapsed = perf_counter() - export_start
    total_elapsed = perf_counter() - total_start

    print(f"Output path: {OUTPUT_PDF}")
    print(f"Standalone HTML export path: {html_export_path}")
    print(f"Browser-PDF staging HTML path: {browser_stage_path}")
    print("Browser PDF export complete.")
    print(f"Standalone HTML export took {html_export_elapsed:.2f} seconds.")
    print(f"Browser-PDF staging HTML export took {browser_stage_elapsed:.2f} seconds.")
    print(f"Browser PDF export took {export_elapsed:.2f} seconds.")
    print(f"Total script time: {total_elapsed:.2f} seconds.")


if __name__ == "__main__":
    main()
