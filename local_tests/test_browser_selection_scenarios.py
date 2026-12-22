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

"""Report which product browser PyDR selects and launches, then export a browser PDF.

Run it once per browser layout of the installed ADR ``playwright-browsers`` folder (for example
1223 only, 1248 only, or both folders present). It prints one ``SCENARIO RESULT`` line that records:

- the folders and metadata found in ``playwright-browsers``,
- what ``resolve_playwright_browser_binary_info`` returns for that layout,
- whether the "expected build missing" fallback or a validation warning was logged,
- the Chromium major version that rendered the PDF (read from the PDF ``Producer``),
- the export outcome.

Usage: python local_tests/test_browser_selection_scenarios.py [label]
"""

import json
import logging
import os
from pathlib import Path
import re
import sys
from time import perf_counter

from pypdf import PdfReader

from ansys.dynamicreporting.core.common_utils import resolve_install_info
from ansys.dynamicreporting.core.utils import pdf_renderer

INSTALL_LOC = os.environ.get("ADR_INSTALL_LOC", r"C:\Program Files\ANSYS Inc\v271")
DB_DIR = Path(os.environ["ADR_DB_DIR"])
STATIC_DIR = Path(os.environ["ADR_STATIC_DIR"])
OUTPUT_DIR = Path.cwd() / "local_tests"
REPORT_NAME = "Ansys Fluent Simulation Report"
MEDIA_URL = "/media1/"
STATIC_URL = "/static2/"
LABEL = sys.argv[1] if len(sys.argv) > 1 else "current"
OUTPUT_PDF = OUTPUT_DIR / f"browser-selection-{LABEL}.pdf"
# Chromium stamps its major version into the PDF producer, for example ``Skia/PDF m148``.
PRODUCER_PATTERN = re.compile(r"m(\d+)")


class _RecordCollector(logging.Handler):
    """Keep every log record so the script can report what the renderer said."""

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)

    def messages(self, *needles: str) -> list[str]:
        """Return the unique formatted messages that contain any of the needles."""
        return list(
            dict.fromkeys(
                record.getMessage()
                for record in self.records
                if any(needle in record.getMessage() for needle in needles)
            )
        )


def _browser_folder_report(browsers_dir: Path) -> str:
    """Describe the packaged browser folders and the revision named by the metadata."""
    if not browsers_dir.is_dir():
        return "playwright-browsers folder is missing"
    folders = sorted(path.name for path in browsers_dir.iterdir() if path.is_dir())
    metadata_path = browsers_dir / "playwright_browser_metadata.json"
    metadata_dir = "no metadata"
    if metadata_path.is_file():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata_dir = f"metadata packaged_binary_dir={metadata.get('packaged_binary_dir')}"
    return f"folders={folders}; {metadata_dir}"


def _pdf_chromium_major(pdf_path: Path) -> str:
    """Return the Chromium major version recorded in a generated PDF."""
    producer = (PdfReader(str(pdf_path)).metadata or {}).get("/Producer", "")
    match = PRODUCER_PATTERN.search(str(producer))
    return match.group(1) if match else f"unknown ({producer!r})"


def main() -> None:
    from ansys.dynamicreporting.core.serverless import ADR

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    if OUTPUT_PDF.exists():
        OUTPUT_PDF.unlink()

    collector = _RecordCollector()
    logging.getLogger().addHandler(collector)
    logging.getLogger("ansys.dynamicreporting.core").addHandler(collector)

    resolution = resolve_install_info(ansys_installation=INSTALL_LOC)
    browsers_dir = (
        Path(resolution.install_dir) / f"apex{resolution.version}" / "machines" / "win64"
    ) / "playwright-browsers"
    print(f"[{LABEL}] {_browser_folder_report(browsers_dir)}")

    resolved = pdf_renderer.resolve_playwright_browser_binary_info(
        ansys_installation=resolution.install_dir,
        ansys_version=resolution.version,
        logger=logging.getLogger(__name__),
    )
    resolved_text = (
        "None (validation rejected the folder)"
        if resolved is None
        else resolved.packaged_binary_dir
    )
    print(f"[{LABEL}] resolve_playwright_browser_binary_info -> {resolved_text}")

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
    adr.setup(collect_static=True)
    # ADR configures the root logger at ERROR, so lift it (as the other local scripts do) to
    # capture the INFO line that names the browser launched by the fallback.
    logging.getLogger().setLevel(logging.DEBUG)
    logging.getLogger("ansys.dynamicreporting.core").setLevel(logging.DEBUG)
    logging.getLogger("asyncio").setLevel(logging.WARNING)

    outcome = "PDF exported"
    started = perf_counter()
    try:
        adr.export_report_as_browser_pdf(
            filename=OUTPUT_PDF,
            name=REPORT_NAME,
            dark_mode=False,
            margins={"top": "20mm", "bottom": "20mm", "left": "15mm", "right": "15mm"},
            render_timeout=120.0,
        )
    except Exception as exc:  # noqa: BLE001 - the scenario result must record any failure type
        outcome = f"export FAILED: {type(exc).__name__}: {exc}"
    elapsed = perf_counter() - started

    fallback = collector.messages("does not ship the browser build this PyDynamicReporting")
    rejected = collector.messages("Ignoring product Playwright binary")
    launched = collector.messages("Using Ansys installation browser")
    chromium = _pdf_chromium_major(OUTPUT_PDF) if OUTPUT_PDF.is_file() else "no PDF"

    print(f"[{LABEL}] validation warnings: {rejected or 'none'}")
    print(
        f"[{LABEL}] fallback warning: {'YES' if fallback else 'no'}; fallback browser: {launched or 'n/a'}"
    )
    print(
        f"SCENARIO RESULT [{LABEL}]: resolved={resolved_text} | fallback={'yes' if fallback else 'no'} "
        f"| rendered_by_chromium_major={chromium} | {outcome} | {elapsed:.1f}s"
    )


if __name__ == "__main__":
    main()
