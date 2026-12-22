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

from ansys.dynamicreporting.core import PDFPageSize
from ansys.dynamicreporting.core.utils.pdf_renderer import _BasePlaywrightPDFRenderer

INSTALL_LOC = os.environ.get("ADR_INSTALL_LOC", r"C:\Program Files\ANSYS Inc\v271")
DB_DIR = Path(os.environ["ADR_DB_DIR"])
STATIC_DIR = Path(os.environ["ADR_STATIC_DIR"])
OUTPUT_DIR = Path.cwd() / "local_tests"
REPORT_NAMES = {
    "1365720": "Ansys Fluent Simulation Report",
    "1508631": "Ansys Fluent Simulation Report",
}
REPORT_NAME = os.environ.get("ADR_REPORT_NAME", REPORT_NAMES.get(DB_DIR.name, ""))
EXPORT_MODE = os.environ.get(
    "ADR_EXPORT_MODE", "service" if DB_DIR.name == "1487908" else "serverless"
)
OUTPUT_STEM = (
    "ansys-fluent-simulation-report-browser"
    if DB_DIR.name == "1365720"
    else f"{DB_DIR.name}-browser"
)
OUTPUT_PDFS = {
    False: OUTPUT_DIR / f"{OUTPUT_STEM}.pdf",
    True: OUTPUT_DIR / f"{OUTPUT_STEM}-ls.pdf",
}
OUTPUT_HTML_DIR = OUTPUT_DIR / f"{DB_DIR.name}-serverless-html-export"
OUTPUT_BROWSER_STAGE_DIR = OUTPUT_DIR / f"{DB_DIR.name}-browser-html-inspect"
MEDIA_URL = "/media1/"
STATIC_URL = "/static2/"
PDF_PAGE_PATTERN = re.compile(rb"/Type\s*/Page(?!s)")
PDF_MEDIA_BOX_PATTERN = re.compile(
    rb"/MediaBox\s*\[\s*([-+]?\d*\.?\d+)\s+([-+]?\d*\.?\d+)\s+"
    rb"([-+]?\d*\.?\d+)\s+([-+]?\d*\.?\d+)\s*\]"
)
POINTS_PER_INCH = 72.0
MM_PER_INCH = 25.4
PAGE_SIZE_TOLERANCE_MM = 0.5
# Keep A4 as the routine multi-database smoke-test default. To exercise another fixed format,
# change this to LETTER, LEGAL, TABLOID, LEDGER, A0, A1, A2, A3, A5, or A6.
PDF_PAGE_SIZE = PDFPageSize.A3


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


def _pdf_page_geometry(pdf_path: Path) -> tuple[int, set[tuple[float, float]]]:
    """Return the page count and distinct MediaBox sizes in millimetres."""
    pdf_bytes = pdf_path.read_bytes()
    page_count = len(PDF_PAGE_PATTERN.findall(pdf_bytes))
    media_boxes = PDF_MEDIA_BOX_PATTERN.findall(pdf_bytes)
    if page_count == 0 or not media_boxes:
        raise RuntimeError(f"Could not read page geometry from {pdf_path}.")

    page_sizes = set()
    for x_min, y_min, x_max, y_max in media_boxes:
        width_points = float(x_max) - float(x_min)
        height_points = float(y_max) - float(y_min)
        page_sizes.add(
            (
                round(width_points * MM_PER_INCH / POINTS_PER_INCH, 3),
                round(height_points * MM_PER_INCH / POINTS_PER_INCH, 3),
            )
        )
    return page_count, page_sizes


def _expected_page_geometry_mm(*, landscape: bool) -> tuple[float, float]:
    """Return the selected format's expected dimensions in millimetres."""
    width, height = _BasePlaywrightPDFRenderer._PAGE_DIMENSIONS[PDF_PAGE_SIZE]
    width_mm = float(width.removesuffix("in")) * MM_PER_INCH
    height_mm = float(height.removesuffix("in")) * MM_PER_INCH
    return (height_mm, width_mm) if landscape else (width_mm, height_mm)


def _verify_page_geometry(pdf_path: Path, *, landscape: bool) -> None:
    """Verify the selected page axis and orientation while permitting genuine width overflow."""
    page_count, page_sizes = _pdf_page_geometry(pdf_path)
    minimum_width_mm, expected_height_mm = _expected_page_geometry_mm(landscape=landscape)
    for width_mm, height_mm in page_sizes:
        if abs(height_mm - expected_height_mm) > PAGE_SIZE_TOLERANCE_MM:
            raise RuntimeError(
                f"Expected a {expected_height_mm:.0f} mm page height for "
                f"{'landscape' if landscape else 'portrait'} output, but "
                f"{pdf_path.name} contains {sorted(page_sizes)} mm."
            )
        if width_mm + PAGE_SIZE_TOLERANCE_MM < minimum_width_mm:
            raise RuntimeError(
                f"Expected a page width of at least {minimum_width_mm:.0f} mm, but "
                f"{pdf_path.name} contains {sorted(page_sizes)} mm."
            )
        if landscape and width_mm <= height_mm:
            raise RuntimeError(
                f"Expected landscape pages wider than they are tall, but "
                f"{pdf_path.name} contains {sorted(page_sizes)} mm."
            )
    print(f"{pdf_path.name}: {page_count} pages, {sorted(page_sizes)} mm")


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


def _export_serverless_browser_pdf(adr, *, landscape: bool) -> float:
    """Export and validate one serverless browser-PDF orientation."""
    output_path = OUTPUT_PDFS[landscape]
    _reset_output_path(output_path)
    started = perf_counter()
    adr.export_report_as_browser_pdf(
        filename=output_path,
        name=REPORT_NAME,
        dark_mode=False,
        margins={"top": "20mm", "bottom": "20mm", "left": "15mm", "right": "15mm"},
        render_timeout=120.0,
        landscape=landscape,
        page_size=PDF_PAGE_SIZE,
    )
    elapsed = perf_counter() - started
    _verify_page_geometry(output_path, landscape=landscape)
    return elapsed


def _export_service_browser_pdf(service, report_guid: str, *, landscape: bool) -> float:
    """Export and validate one connected-service browser-PDF orientation."""
    output_path = OUTPUT_PDFS[landscape]
    _reset_output_path(output_path)
    started = perf_counter()
    service.serverobj.export_report_as_browser_pdf(
        report_guid=report_guid,
        file_name=str(output_path),
        landscape=landscape,
        margins={"top": "20mm", "bottom": "20mm", "left": "15mm", "right": "15mm"},
        render_timeout=120.0,
        ansys_installation=service._ansys_installation,
        ansys_version=service._ansys_version,
        page_size=PDF_PAGE_SIZE,
    )
    elapsed = perf_counter() - started
    _verify_page_geometry(output_path, landscape=landscape)
    return elapsed


def _run_service_exports() -> None:
    """Run both orientations through a product-backed local database service."""
    from ansys.dynamicreporting.core import Service
    from ansys.dynamicreporting.core.utils import report_remote_server

    nexus_server = report_remote_server.Server()
    try:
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
        service = Service(ansys_installation=INSTALL_LOC, log_output="stdout")
        _enable_debug_logging()
        service.connect(
            url=nexus_server.get_URL(),
            username=os.environ["ADR_USERNAME"],
            password=os.environ["ADR_PASSWORD"],
        )
        report = service.get_report(report_name=REPORT_NAME)

        portrait_elapsed = _export_service_browser_pdf(service, report.report.guid, landscape=False)
        landscape_elapsed = _export_service_browser_pdf(service, report.report.guid, landscape=True)
    finally:
        nexus_server.stop_local_server()

    print(f"Portrait browser PDF export took {portrait_elapsed:.2f} seconds.")
    print(f"Landscape browser PDF export took {landscape_elapsed:.2f} seconds.")


def main() -> None:
    if not REPORT_NAME:
        raise RuntimeError(
            f"No report name is configured for database {DB_DIR.name!r}; set ADR_REPORT_NAME."
        )
    if EXPORT_MODE not in {"serverless", "service"}:
        raise RuntimeError("ADR_EXPORT_MODE must be either 'serverless' or 'service'.")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for output_pdf in OUTPUT_PDFS.values():
        _reset_output_path(output_pdf)
    _reset_output_path(OUTPUT_HTML_DIR)
    _reset_output_path(OUTPUT_BROWSER_STAGE_DIR)

    total_start = perf_counter()
    print(f"Database: {DB_DIR}")
    print(f"Report: {REPORT_NAME}")
    print(f"Export mode: {EXPORT_MODE}")

    if EXPORT_MODE == "service":
        _run_service_exports()
        total_elapsed = perf_counter() - total_start
        print(f"Portrait output path: {OUTPUT_PDFS[False]}")
        print(f"Landscape output path: {OUTPUT_PDFS[True]}")
        print("Portrait and landscape browser PDF exports complete.")
        print(f"Total script time: {total_elapsed:.2f} seconds.")
        return

    from ansys.dynamicreporting.core.serverless import ADR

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
        log_output="stdout",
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

    portrait_elapsed = _export_serverless_browser_pdf(adr, landscape=False)
    landscape_elapsed = _export_serverless_browser_pdf(adr, landscape=True)
    total_elapsed = perf_counter() - total_start

    print(f"Portrait output path: {OUTPUT_PDFS[False]}")
    print(f"Landscape output path: {OUTPUT_PDFS[True]}")
    print(f"Standalone HTML export path: {html_export_path}")
    print(f"Browser-PDF staging HTML path: {browser_stage_path}")
    print("Portrait and landscape browser PDF exports complete.")
    print(f"Standalone HTML export took {html_export_elapsed:.2f} seconds.")
    print(f"Browser-PDF staging HTML export took {browser_stage_elapsed:.2f} seconds.")
    print(f"Portrait browser PDF export took {portrait_elapsed:.2f} seconds.")
    print(f"Landscape browser PDF export took {landscape_elapsed:.2f} seconds.")
    print(f"Total script time: {total_elapsed:.2f} seconds.")


if __name__ == "__main__":
    main()
