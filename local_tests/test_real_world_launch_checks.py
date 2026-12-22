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

"""Check metadata-selected launches with the installed browser, without an old-browser download.

ADR_INSTALL_LOC selects the product installation (defaults to v271). Temporary product layouts
reuse that browser under a different folder name; this does not claim to test an older build.
Playwright temporary files are isolated so leak checks never inspect or delete another run's files.
"""

from contextlib import contextmanager
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace

from playwright.sync_api import Error as PlaywrightError
from pypdf import PdfReader
import pytest

from ansys.dynamicreporting.core.common_utils import resolve_install_info
from ansys.dynamicreporting.core.exceptions import ADRException
from ansys.dynamicreporting.core.utils import pdf_renderer

INSTALL_LOC = os.environ.get("ADR_INSTALL_LOC", r"C:\Program Files\ANSYS Inc\v271")
HTML = "<html><body><h1>Launch check</h1><p>Hello</p></body></html>"
TEMP_PREFIXES = ("playwright-artifacts-", "playwright_chromiumdev_profile-")
NOT_A_BROWSER = (
    Path(os.environ["SystemRoot"]) / "System32" / "where.exe"
    if os.name == "nt"
    else Path("/bin/true")
)


@pytest.fixture(scope="module")
def installed_product():
    """Resolve the actual installed browser and its current metadata."""
    resolution = resolve_install_info(ansys_installation=INSTALL_LOC)
    binary_info = pdf_renderer.resolve_playwright_browser_binary_info(
        ansys_installation=resolution.install_dir,
        ansys_version=resolution.version,
        logger=logging.getLogger(__name__),
    )
    assert binary_info is not None, "Installed ADR must contain valid browser metadata"
    return resolution, binary_info


@pytest.fixture
def launches(tmp_path, monkeypatch):
    """Count real launches and check only this test's Playwright temporary files."""
    browser_temp = tmp_path / "browser-temp"
    browser_temp.mkdir()
    for name in ("TMP", "TEMP", "TMPDIR"):
        monkeypatch.setenv(name, str(browser_temp))
    monkeypatch.setattr(tempfile, "tempdir", str(browser_temp))
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path / "unused-user-cache"))
    original_cache = os.environ["PLAYWRIGHT_BROWSERS_PATH"]
    real_sync_playwright = pdf_renderer.sync_playwright
    calls = []

    @contextmanager
    def counting_sync_playwright():
        with real_sync_playwright() as playwright:

            def launch(**kwargs):
                calls.append(kwargs)
                return playwright.chromium.launch(**kwargs)

            yield SimpleNamespace(chromium=SimpleNamespace(launch=launch))

    monkeypatch.setattr(pdf_renderer, "sync_playwright", counting_sync_playwright)
    yield calls
    assert os.environ["PLAYWRIGHT_BROWSERS_PATH"] == original_cache
    assert not [
        path.name
        for path in browser_temp.iterdir()
        if path.is_dir() and path.name.startswith(TEMP_PREFIXES)
    ], "Playwright left temporary folders after the browser was closed"


def write_product(root, resolution, binary_info, *, executable):
    """Create a metadata-selected fixture, with a browser, non-browser, or missing executable."""
    browsers = root / f"apex{resolution.version}" / "machines" / binary_info.machine_arch
    browsers /= "playwright-browsers"
    selected_name = "chromium_headless_shell-local-check"
    selected = browsers / selected_name
    relative_executable = pdf_renderer._PACKAGED_HEADLESS_SHELL_EXECUTABLES[
        binary_info.machine_arch
    ]
    if executable == "real":
        shutil.copytree(binary_info.path / binary_info.packaged_binary_dir, selected)
    else:
        selected.mkdir(parents=True)
        (selected / "INSTALLATION_COMPLETE").touch()
        if executable == "invalid":
            target = selected / relative_executable
            target.parent.mkdir(parents=True)
            shutil.copy2(NOT_A_BROWSER, target)
            target.chmod(0o755)
        elif executable != "missing":
            raise ValueError(f"Unknown fixture executable: {executable}")
    (browsers / pdf_renderer._PLAYWRIGHT_BROWSER_METADATA_NAME).write_text(
        json.dumps(
            {
                "browser_name": binary_info.browser_name,
                "machine_arch": binary_info.machine_arch,
                "packaged_binary_dir": selected_name,
            }
        ),
        encoding="utf-8",
    )
    return selected / relative_executable


def render(installation, version, directory):
    """Render a one-page PDF using the real browser."""
    directory.mkdir()
    (directory / "index.html").write_text(HTML, encoding="utf-8")
    renderer = pdf_renderer._OfflinePlaywrightPDFRenderer(
        html_dir=directory,
        ansys_installation=installation,
        ansys_version=version,
        logger=logging.getLogger(__name__),
    )
    return renderer.render_pdf()


def assert_pdf(pdf):
    reader = PdfReader(BytesIO(pdf))
    assert len(reader.pages) == 1
    assert "Launch check" in reader.pages[0].extract_text()


def test_installed_browser_launches_by_metadata_path(installed_product, tmp_path, launches):
    resolution, binary_info = installed_product
    expected = binary_info.path / binary_info.packaged_binary_dir
    expected /= pdf_renderer._PACKAGED_HEADLESS_SHELL_EXECUTABLES[binary_info.machine_arch]
    for index in range(3):
        assert_pdf(render(resolution.install_dir, resolution.version, tmp_path / f"html{index}"))
    assert len(launches) == 3
    assert all(call["executable_path"] == str(expected) for call in launches)


def test_metadata_selects_renamed_browser_folder(installed_product, tmp_path, launches):
    resolution, binary_info = installed_product
    root = tmp_path / "product"
    expected = write_product(root, resolution, binary_info, executable="real")
    unused = expected.parents[2] / "chromium_headless_shell-unused"
    unused.mkdir()
    (unused / "INSTALLATION_COMPLETE").touch()
    for index in range(3):
        assert_pdf(render(root, resolution.version, tmp_path / f"html{index}"))
    assert len(launches) == 3
    assert all(call["executable_path"] == str(expected) for call in launches)


def test_missing_executable_does_not_launch(installed_product, tmp_path, launches):
    resolution, binary_info = installed_product
    root = tmp_path / "product"
    write_product(root, resolution, binary_info, executable="missing")
    with pytest.raises(ADRException, match="is incomplete"):
        render(root, resolution.version, tmp_path / "html")
    assert not launches


def test_invalid_executable_is_not_retried(installed_product, tmp_path, launches):
    resolution, binary_info = installed_product
    root = tmp_path / "product"
    expected = write_product(root, resolution, binary_info, executable="invalid")
    with pytest.raises(ADRException) as error:
        render(root, resolution.version, tmp_path / "html")
    assert isinstance(error.value.__cause__, PlaywrightError)
    assert len(launches) == 1
    assert launches[0]["executable_path"] == str(expected)


def test_missing_metadata_does_not_launch(installed_product, tmp_path, launches, caplog):
    resolution, binary_info = installed_product
    root = tmp_path / "product"
    executable = write_product(root, resolution, binary_info, executable="missing")
    (executable.parents[2] / pdf_renderer._PLAYWRIGHT_BROWSER_METADATA_NAME).unlink()
    with pytest.raises(ADRException):
        render(root, resolution.version, tmp_path / "html")
    assert not launches
    assert "metadata file" in caplog.text and "is missing" in caplog.text


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider", "--no-cov"]))
