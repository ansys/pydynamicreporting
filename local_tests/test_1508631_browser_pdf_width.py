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

"""Verify browser-PDF A4 sizing against the already-running 1508631 service."""

import logging
import os
from pathlib import Path
import re
from time import perf_counter

from ansys.dynamicreporting.core import PDFPageSize, Service

INSTALL_LOC = r"C:\Program Files\ANSYS Inc\v271"
SERVICE_URL = os.environ.get("ADR_SERVICE_URL", "http://127.0.0.1:55644")
USERNAME = os.environ["ADR_USERNAME"]
PASSWORD = os.environ["ADR_PASSWORD"]
REPORT_GUID = os.environ["ADR_REPORT_GUID"]
QUERY_PARAMS = {"pwidth": "10.5", "dpi": "96"}
RENDER_TIMEOUT = 120.0
OUTPUT_DIR = Path.cwd() / "local_tests"
MEDIA_BOX_PATTERN = re.compile(
    rb"/MediaBox\s*\[\s*([-+]?\d*\.?\d+)\s+([-+]?\d*\.?\d+)\s+"
    rb"([-+]?\d*\.?\d+)\s+([-+]?\d*\.?\d+)\s*\]"
)
POINTS_PER_INCH = 72.0
MM_PER_INCH = 25.4
PAGE_SIZE_TOLERANCE_MM = 0.5


def _enable_debug_logging() -> None:
    """Enable renderer diagnostics while keeping unrelated libraries quiet."""
    adr_logger = logging.getLogger("ansys.dynamicreporting.core")
    root_logger = logging.getLogger()
    adr_logger.setLevel(logging.DEBUG)
    root_logger.setLevel(logging.DEBUG)
    for logger in (adr_logger, root_logger):
        for handler in logger.handlers:
            handler.setLevel(logging.DEBUG)
    logging.getLogger("asyncio").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def _media_box_sizes_mm(pdf_path: Path) -> set[tuple[float, float]]:
    """Return the distinct page-box sizes encoded in a Chromium PDF."""
    pdf_bytes = pdf_path.read_bytes()
    boxes = MEDIA_BOX_PATTERN.findall(pdf_bytes)
    if not boxes:
        raise RuntimeError(f"No PDF MediaBox was found in {pdf_path}.")

    sizes = set()
    for x_min, y_min, x_max, y_max in boxes:
        width_points = float(x_max) - float(x_min)
        height_points = float(y_max) - float(y_min)
        sizes.add(
            (
                round(width_points * MM_PER_INCH / POINTS_PER_INCH, 3),
                round(height_points * MM_PER_INCH / POINTS_PER_INCH, 3),
            )
        )
    return sizes


def _verify_a4_page_boxes(pdf_path: Path, *, landscape: bool) -> None:
    """Require every page box to have the requested A4 orientation."""
    expected_width_mm, expected_height_mm = (297.0, 210.0) if landscape else (210.0, 297.0)
    page_sizes = _media_box_sizes_mm(pdf_path)
    for width_mm, height_mm in page_sizes:
        if (
            abs(width_mm - expected_width_mm) > PAGE_SIZE_TOLERANCE_MM
            or abs(height_mm - expected_height_mm) > PAGE_SIZE_TOLERANCE_MM
        ):
            orientation = "landscape" if landscape else "portrait"
            raise RuntimeError(
                f"Expected A4 {orientation} page boxes near "
                f"{expected_width_mm:.0f} x {expected_height_mm:.0f} mm, "
                f"but {pdf_path.name} contains {sorted(page_sizes)} mm."
            )
    print(f"{pdf_path.name}: {sorted(page_sizes)} mm")


def _export_and_verify(server, service: Service, *, landscape: bool) -> None:
    """Export one orientation and verify its physical PDF page size."""
    orientation = "landscape" if landscape else "portrait"
    output_path = OUTPUT_DIR / f"1508631-browser-pdf-{orientation}.pdf"
    if output_path.exists():
        output_path.unlink()

    started = perf_counter()
    server.export_report_as_browser_pdf(
        report_guid=REPORT_GUID,
        file_name=str(output_path),
        query=dict(QUERY_PARAMS),
        landscape=landscape,
        page_size=PDFPageSize.A4,
        render_timeout=RENDER_TIMEOUT,
        ansys_installation=service._ansys_installation,
        ansys_version=service._ansys_version,
    )
    elapsed = perf_counter() - started
    if not output_path.is_file():
        raise RuntimeError(f"Browser-PDF export did not create {output_path}.")
    _verify_a4_page_boxes(output_path, landscape=landscape)
    print(f"{orientation} export: {output_path.stat().st_size} bytes in {elapsed:.2f} seconds")


def main() -> None:
    """Exercise portrait and landscape browser-PDF exports against database 1508631."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    service = Service(ansys_installation=INSTALL_LOC, log_output="stdout")
    _enable_debug_logging()
    service.connect(url=SERVICE_URL, username=USERNAME, password=PASSWORD)
    if service.serverobj is None:
        raise RuntimeError("The connected ADR service did not provide a server object.")

    _export_and_verify(service.serverobj, service, landscape=False)
    _export_and_verify(service.serverobj, service, landscape=True)


if __name__ == "__main__":
    main()
