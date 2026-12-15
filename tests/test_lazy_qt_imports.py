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

from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
import logging
from pathlib import Path
import subprocess
import sys
import textwrap
import threading
from types import ModuleType, SimpleNamespace

import pytest

from ansys.dynamicreporting.core.utils import (
    report_download_pdf,
    report_objects,
    report_remote_server,
    report_utils,
)
from tests.lazy_qt_helpers import FakeCopySource, FakeProgress

_TEST_DATA_DIR = Path(__file__).resolve().parent / "test_data"
_REPO_ROOT = Path(__file__).resolve().parent.parent
_QT_MODULES = ("qtpy", "PyQt4", "PyQt5", "PyQt6", "PySide2", "PySide6", "shiboken6")
_COPY_LABELS = {
    "item": ["Scanning datasets...", "Scanning sessions...", "Importing: item"],
    "template": ["Scanning templates...", "Importing: template"],
}
_RENDERER_FALLBACK_MESSAGE = (
    "Could not load the PDF renderer in this session. Trying to export in a separate process."
)
_RUN_NEXUS_UTILITY = report_remote_server.run_nexus_utility
# find_spec locates a top-level package without importing it.
_HAS_QT_BINDING = importlib.util.find_spec("qtpy") is not None and any(
    importlib.util.find_spec(binding) is not None
    for binding in ("PyQt6", "PySide6", "PyQt5", "PySide2")
)


def _run_import_probe(source: str) -> dict[str, object]:
    """
    Execute a small import probe in a fresh interpreter (must use a subprocess to start free from previous runs).
    sys.executable uses the same Python interpreter as the test runner.
    "-c" tells Python to execute the following source string
    textwrap.dedent(source) removes indentation from the triple-quoted embedded script before execution.
    """
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(source)],
        capture_output=True,
        check=True,
        text=True,
    )
    return json.loads(result.stdout)


def test_report_remote_server_import_skips_qt() -> None:
    probe = _run_import_probe(
        """
        import json
        import sys

        from ansys.dynamicreporting.core.utils import report_remote_server

        print(
            json.dumps(
                {
                    "module": report_remote_server.__name__,
                    "qtpy": "qtpy" in sys.modules,
                    "PySide6": "PySide6" in sys.modules,
                    "shiboken6": "shiboken6" in sys.modules,
                }
            )
        )
        """
    )

    assert probe == {
        "module": "ansys.dynamicreporting.core.utils.report_remote_server",
        "qtpy": False,
        "PySide6": False,
        "shiboken6": False,
    }


def test_report_download_pdf_module_import_skips_qt() -> None:
    probe = _run_import_probe(
        """
        import json
        import sys

        import ansys.dynamicreporting.core.utils.report_download_pdf as report_download_pdf

        print(
            json.dumps(
                {
                    "module": report_download_pdf.__name__,
                    "qtpy": "qtpy" in sys.modules,
                    "PySide6": "PySide6" in sys.modules,
                    "shiboken6": "shiboken6" in sys.modules,
                }
            )
        )
        """
    )

    assert probe == {
        "module": "ansys.dynamicreporting.core.utils.report_download_pdf",
        "qtpy": False,
        "PySide6": False,
        "shiboken6": False,
    }


def test_service_import_skips_qt_while_loading_service_modules() -> None:
    probe = _run_import_probe(
        """
        import json
        import sys

        from ansys.dynamicreporting.core import Service

        print(
            json.dumps(
                {
                    "module": Service.__module__,
                    "report_objects_loaded": (
                        "ansys.dynamicreporting.core.utils.report_objects" in sys.modules
                    ),
                    "report_remote_server_loaded": (
                        "ansys.dynamicreporting.core.utils.report_remote_server" in sys.modules
                    ),
                    "qtpy": "qtpy" in sys.modules,
                    "PySide6": "PySide6" in sys.modules,
                    "shiboken6": "shiboken6" in sys.modules,
                }
            )
        )
        """
    )

    assert probe == {
        "module": "ansys.dynamicreporting.core.adr_service",
        "report_objects_loaded": True,
        "report_remote_server_loaded": True,
        "qtpy": False,
        "PySide6": False,
        "shiboken6": False,
    }


def _run_qt_import_probe(source: str, *, block_qt: bool = False) -> dict[str, object]:
    """Run *source* in a fresh interpreter while recording any Qt import attempts.

    The repository root goes first on ``sys.path``, as in pytest's default import
    mode, so the child can import the shared doubles from ``tests.lazy_qt_helpers``.
    """
    wrapper = textwrap.dedent(
        f"""
        import json
        import sys

        sys.path.insert(0, {str(_REPO_ROOT)!r})
        _qt_roots = set({_QT_MODULES!r})
        _qt_attempts = []
        _block_qt = {block_qt!r}

        class _QtImportWatcher:
            def find_spec(self, fullname, path, target=None):
                root = fullname.split(".")[0]
                if root in _qt_roots:
                    _qt_attempts.append(fullname)
                    if _block_qt:
                        raise ModuleNotFoundError(f"Blocked Qt import: {{fullname}}")
                return None

        sys.meta_path.insert(0, _QtImportWatcher())
        """
    )
    footer = textwrap.dedent(
        """
        print(
            json.dumps(
                {
                    "qt_import_attempts": _qt_attempts,
                    "qt_loaded": sorted(m for m in _qt_roots if m in sys.modules),
                    "result": _result,
                }
            )
        )
        """
    )
    return _run_import_probe(wrapper + "\n" + textwrap.dedent(source) + "\n" + footer)


def test_set_payload_image_runtime_skips_qt_for_file_paths_and_bytes() -> None:
    png_path = str(_TEST_DATA_DIR / "aa_00_0_alpha1.png")
    jpg_path = str(_TEST_DATA_DIR / "car_crash.jpg")
    tif_path = str(_TEST_DATA_DIR / "displacement.tiff")
    probe = _run_qt_import_probe(
        f"""
        import warnings

        from ansys.dynamicreporting.core.utils.report_objects import ItemREST

        png_path = {png_path!r}
        jpg_path = {jpg_path!r}
        tif_path = {tif_path!r}
        with open(png_path, "rb") as handle:
            png_bytes = handle.read()
        with open(jpg_path, "rb") as handle:
            jpg_bytes = handle.read()

        _result = {{}}
        for label, payload in [
            ("png_path", png_path),
            ("png_bytes", png_bytes),
            ("png_bytearray", bytearray(png_bytes)),
            ("png_memoryview", memoryview(png_bytes)),
            ("jpg_path", jpg_path),
            ("jpg_bytes", jpg_bytes),
            ("enh_tif_path", tif_path),
        ]:
            item = ItemREST()
            # Record with the interpreter's default filters, so only warnings that a
            # caller sees by default are counted.
            with warnings.catch_warnings(record=True) as caught:
                item.set_payload_image(payload)
            _result[label] = {{
                "fileurl": item.fileurl,
                "width": item.width,
                "height": item.height,
                "original_png": item.image_data == png_bytes,
                "is_png": item.image_data.startswith(b"\\x89PNG\\r\\n\\x1a\\n"),
                "is_tif": item.image_data[:2] in (b"II", b"MM"),
                "warnings": [str(w.message) for w in caught if w.category is UserWarning],
            }}
        """
    )

    assert probe["qt_import_attempts"] == []
    assert probe["qt_loaded"] == []
    result = probe["result"]
    assert result["png_path"] == {
        "fileurl": "image.png",
        "width": 972,
        "height": 764,
        "original_png": True,
        "is_png": True,
        "is_tif": False,
        "warnings": [],
    }
    for label in ("png_bytes", "png_bytearray", "png_memoryview"):
        assert result[label] == result["png_path"]
    assert result["jpg_path"]["fileurl"] == "image.png"
    assert result["jpg_path"]["is_png"] is True
    assert len(result["jpg_path"]["warnings"]) == 1
    assert "JPEG" in result["jpg_path"]["warnings"][0]
    assert result["jpg_bytes"] == result["jpg_path"]
    assert result["enh_tif_path"] == {
        "fileurl": "image.tif",
        "width": 300,
        "height": 300,
        "original_png": False,
        "is_png": False,
        "is_tif": True,
        "warnings": [],
    }


def test_qimage_payload_raises_type_error_when_qt_is_unavailable() -> None:
    probe = _run_qt_import_probe(
        """
        from ansys.dynamicreporting.core.utils.report_objects import ItemREST

        QImage = type("QImage", (), {"__module__": "PySide6.QtGui"})
        item = ItemREST()

        try:
            item.set_payload_image(QImage())
        except Exception as exc:
            _result = {"exception_type": type(exc).__name__, "message": str(exc)}
        else:
            raise AssertionError("Expected QImage payload to fail when Qt is unavailable.")
        """,
        block_qt=True,
    )

    assert probe["qt_loaded"] == []
    assert any(name == "qtpy" for name in probe["qt_import_attempts"])
    assert probe["result"]["exception_type"] == "TypeError"
    assert "Qt" in probe["result"]["message"]


@pytest.mark.parametrize("obj_type", ["item", "template"])
def test_copy_items_runtime_skips_qt_with_progress_qt_enabled(obj_type: str) -> None:
    probe = _run_qt_import_probe(
        f"""
        from ansys.dynamicreporting.core.utils.report_remote_server import Server
        from tests.lazy_qt_helpers import FakeCopySource, FakeProgress

        server = Server()
        server.put_objects = lambda objects: 200
        progress = FakeProgress()
        success = server.copy_items(
            FakeCopySource(), obj_type={obj_type!r}, progress=progress, progress_qt=True
        )
        _result = {{"success": success, "labels": progress.labels}}
        """
    )

    assert probe["qt_import_attempts"] == []
    assert probe["qt_loaded"] == []
    assert probe["result"] == {"success": True, "labels": _COPY_LABELS[obj_type]}


@pytest.mark.parametrize("parent_kind", ["none", "plain", "no_module", "integer_module"])
def test_export_report_as_pdf_runtime_skips_qt_with_non_qt_parent(parent_kind: str) -> None:
    probe = _run_qt_import_probe(
        f"""
        from ansys.dynamicreporting.core.utils import report_remote_server

        captured = []

        def record_utility(cmd, use_software_gl=False, exec_basis=None, ansys_version=None):
            captured.append({{"cmd": cmd, "use_software_gl": use_software_gl}})

        # report_save_pdf runs from a local Ansys installation. Record the command instead.
        report_remote_server.run_nexus_utility = record_utility
        # A class can set __module__ to a value that is not a module name.
        parent = {{
            "none": None,
            "plain": object(),
            "no_module": type("NoModule", (), {{"__module__": None}})(),
            "integer_module": type("IntegerModule", (), {{"__module__": 45}})(),
        }}[{parent_kind!r}]
        server = report_remote_server.Server(url="http://example.com")
        server.export_report_as_pdf("test-guid", "out.pdf", parent=parent)
        _result = captured
        """
    )

    assert probe["qt_import_attempts"] == []
    assert probe["qt_loaded"] == []
    [call] = probe["result"]
    assert call["cmd"][0] == "report_save_pdf"
    assert call["cmd"][1].startswith("b64:")
    assert call["cmd"][2].endswith("out.pdf")
    assert call["use_software_gl"] is True


def test_is_qt_object_matches_qt_classes_by_module() -> None:
    qt_image = type("QImage", (), {"__module__": "PySide6.QtGui"})
    custom_image = type("CustomImage", (qt_image,), {"__module__": __name__})

    assert report_objects._is_qt_object(None) is False
    assert report_objects._is_qt_object(object()) is False
    assert report_objects._is_qt_object(custom_image(), "QImage") is True
    assert report_objects._is_qt_object(custom_image(), "QWidget") is False


@pytest.mark.parametrize("module_name", [None, 45])
def test_is_qt_object_skips_classes_without_a_module_name(module_name: object) -> None:
    unusable = type("Unusable", (), {"__module__": module_name})
    qt_image = type("QImage", (), {"__module__": "PySide6.QtGui"})
    custom_image = type("CustomImage", (unusable, qt_image), {"__module__": __name__})

    assert report_objects._is_qt_object(unusable()) is False
    # The search continues past the unusable base to the later Qt base.
    assert report_objects._is_qt_object(custom_image(), "QImage") is True
    assert report_objects._is_qt_object(custom_image(), "QWidget") is False


@pytest.mark.parametrize("module_name", [None, 45])
def test_set_payload_image_loads_bytes_subclass_without_a_module_name(module_name: object) -> None:
    png = (_TEST_DATA_DIR / "aa_00_0_alpha1.png").read_bytes()
    unusable_bytes = type("UnusableBytes", (bytes,), {"__module__": module_name})
    item = report_objects.ItemREST()

    item.set_payload_image(unusable_bytes(png))

    assert item.fileurl == "image.png"
    assert (item.width, item.height) == (972, 764)


def test_qimage_payload_raises_type_error_without_qt_image_support(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    qt_image = type("QImage", (), {"__module__": "PySide6.QtGui"})
    custom_image = type("CustomImage", (qt_image,), {"__module__": __name__})
    # Stand in for an environment where the image module cannot import a Qt binding.
    monkeypatch.setattr(report_objects, "_load_qt", lambda: False)

    with pytest.raises(TypeError, match="Qt"):
        report_objects.ItemREST().set_payload_image(custom_image())


@pytest.fixture
def copy_destination(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[report_remote_server.Server, list[report_objects.BaseRESTObject]]:
    """Return a destination server and the objects it receives instead of uploading."""
    server = report_remote_server.Server(url="http://example.com")
    uploaded = []

    def record_upload(objects: list[report_objects.BaseRESTObject]) -> int:
        uploaded.extend(objects)
        return 200

    # put_objects sends the objects to the destination over HTTP.
    monkeypatch.setattr(server, "put_objects", record_upload)
    return server, uploaded


@pytest.mark.parametrize("progress_qt", [True, False])
@pytest.mark.parametrize("obj_type", ["item", "template"])
def test_copy_items_reports_progress_without_qt(
    obj_type: str,
    progress_qt: bool,
    copy_destination: tuple[report_remote_server.Server, list[report_objects.BaseRESTObject]],
) -> None:
    server, uploaded = copy_destination
    source = FakeCopySource()
    progress = FakeProgress()

    success = server.copy_items(
        source, obj_type=obj_type, progress=progress, progress_qt=progress_qt
    )

    assert success is True
    assert progress.labels == _COPY_LABELS[obj_type]
    # Only progress_qt=True asks the progress object whether the user canceled.
    assert (progress.cancel_checks > 0) is progress_qt
    assert (source.item if obj_type == "item" else source.template) in uploaded


@pytest.mark.parametrize("obj_type", ["item", "template"])
def test_copy_items_stops_when_progress_is_canceled(
    obj_type: str,
    copy_destination: tuple[report_remote_server.Server, list[report_objects.BaseRESTObject]],
) -> None:
    server, uploaded = copy_destination
    progress = FakeProgress(canceled=True)

    assert server.copy_items(FakeCopySource(), obj_type=obj_type, progress=progress) is False

    assert uploaded == []


class _FakeCoreApplication:
    """Stand-in for QCoreApplication, which belongs to the thread that created it."""

    created_in: threading.Thread

    def __init__(self) -> None:
        self.created_in = threading.current_thread()

    def thread(self) -> threading.Thread:
        return self.created_in


class _FakeGuiApplication(_FakeCoreApplication):
    """Stand-in for QGuiApplication, whose primaryScreen() is None without screens."""

    screen: object | None

    def __init__(self, has_screen: bool = True) -> None:
        super().__init__()
        self.screen = object() if has_screen else None

    def primaryScreen(self) -> object | None:
        return self.screen


class _FakeApplication(_FakeGuiApplication):
    """Stand-in for QApplication, the only application type that can create widgets."""


# _is_qt_object recognizes Qt classes by module name, so these need no Qt binding.
_QT_OBJECT = type("QObject", (), {"__module__": "PyQt6.QtCore"})
_QT_WIDGET = type("QWidget", (_QT_OBJECT,), {"__module__": "PyQt6.QtWidgets"})


class _PdfExport:
    """Fake Qt session for export_report_as_pdf that records which exporter ran."""

    app: _FakeCoreApplication | None
    worker_apps: list[_FakeCoreApplication]
    worker_urls: list[str]
    utility_commands: list[list[str]]

    def __init__(self) -> None:
        self.app = None
        self.worker_apps = []
        self.worker_urls = []
        self.utility_commands = []

    def instance(self) -> _FakeCoreApplication | None:
        return self.app

    def create_worker(self, app: _FakeCoreApplication) -> "_PdfExport":
        # Replaces NexusPDFSave(app), whose renderer creates a QWebEngineView widget.
        self.worker_apps.append(app)
        return self

    def save_page_pdf(
        self, url: str, filename: str, page: Sequence[int] | None = None, delay: int | None = None
    ) -> str:
        self.worker_urls.append(url)
        return "ok"

    def run_nexus_utility(self, cmd: list[str], **kwargs: object) -> None:
        self.utility_commands.append(cmd)


@pytest.fixture
def pdf_export(monkeypatch: pytest.MonkeyPatch) -> _PdfExport:
    export = _PdfExport()
    # Simulate the Qt application and thread checks even on systems without a binding.
    monkeypatch.setattr(report_remote_server, "_load_qt", lambda: True)
    monkeypatch.setattr(
        report_remote_server,
        "QtCore",
        SimpleNamespace(
            QCoreApplication=SimpleNamespace(instance=export.instance),
            QThread=SimpleNamespace(currentThread=threading.current_thread),
        ),
    )
    # Qt exposes the same application through QGuiApplication.instance(), even
    # for a core-only process. A non-null result alone cannot authorize widgets.
    monkeypatch.setattr(
        report_remote_server,
        "QtGui",
        SimpleNamespace(QGuiApplication=SimpleNamespace(instance=export.instance)),
    )
    monkeypatch.setattr(
        report_remote_server, "QtWidgets", SimpleNamespace(QApplication=_FakeApplication)
    )
    # Replace the Qt WebEngine renderer module and the external report_save_pdf launcher.
    renderer = ModuleType(report_download_pdf.__name__)
    renderer.NexusPDFSave = export.create_worker
    monkeypatch.setitem(sys.modules, report_download_pdf.__name__, renderer)
    monkeypatch.setattr(report_remote_server, "run_nexus_utility", export.run_nexus_utility)
    return export


@pytest.mark.parametrize("parent_class", [_QT_WIDGET, _QT_OBJECT], ids=["widget", "qobject"])
def test_export_report_as_pdf_renders_in_process_for_a_widget_application(
    parent_class: type,
    pdf_export: _PdfExport,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    pdf_export.app = _FakeApplication()
    server = report_remote_server.Server(url="http://example.com")

    with caplog.at_level(logging.DEBUG, logger=report_remote_server.logger.name):
        server.export_report_as_pdf("test-guid", tmp_path / "out.pdf", parent=parent_class())

    assert pdf_export.worker_apps == [pdf_export.app]
    [url] = pdf_export.worker_urls
    assert "view=test-guid" in url
    assert "print=pdf" in url
    assert pdf_export.utility_commands == []
    assert _RENDERER_FALLBACK_MESSAGE not in caplog.messages


@pytest.mark.parametrize(
    "create_app",
    [
        pytest.param(lambda: None, id="no-application"),
        pytest.param(_FakeCoreApplication, id="core-application"),
        pytest.param(_FakeGuiApplication, id="gui-application"),
        pytest.param(lambda: _FakeApplication(has_screen=False), id="no-primary-screen"),
    ],
)
def test_export_report_as_pdf_uses_utility_when_qt_cannot_create_widgets(
    create_app: Callable[[], _FakeCoreApplication | None],
    pdf_export: _PdfExport,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    pdf_export.app = create_app()
    server = report_remote_server.Server(url="http://example.com")

    with caplog.at_level(logging.DEBUG, logger=report_remote_server.logger.name):
        server.export_report_as_pdf("test-guid", tmp_path / "out.pdf", parent=_QT_WIDGET())

    assert pdf_export.worker_apps == []
    assert len(pdf_export.utility_commands) == 1
    assert _RENDERER_FALLBACK_MESSAGE not in caplog.messages


def test_export_report_as_pdf_uses_utility_from_a_background_thread(
    pdf_export: _PdfExport, tmp_path: Path
) -> None:
    pdf_export.app = _FakeApplication()
    server = report_remote_server.Server(url="http://example.com")

    # result() re-raises any exception from the worker thread.
    with ThreadPoolExecutor(max_workers=1) as executor:
        executor.submit(
            server.export_report_as_pdf, "test-guid", tmp_path / "out.pdf", parent=_QT_WIDGET()
        ).result()

    assert pdf_export.worker_apps == []
    assert len(pdf_export.utility_commands) == 1


@pytest.mark.parametrize("parent", [None, object()], ids=["none", "plain-object"])
def test_export_report_as_pdf_uses_utility_for_a_non_qt_parent(
    parent: object,
    pdf_export: _PdfExport,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    pdf_export.app = _FakeApplication()
    server = report_remote_server.Server(url="http://example.com")
    pdf_path = tmp_path / "out.pdf"

    with caplog.at_level(logging.DEBUG, logger=report_remote_server.logger.name):
        server.export_report_as_pdf("test-guid", pdf_path, parent=parent)

    assert pdf_export.worker_apps == []
    [command] = pdf_export.utility_commands
    assert command[0] == "report_save_pdf"
    # The utility receives the report URL base64-encoded.
    url = report_utils.decode_url(command[1])
    assert "view=test-guid" in url
    assert "print=pdf" in url
    assert command[2] == str(pdf_path)
    assert _RENDERER_FALLBACK_MESSAGE not in caplog.messages


def test_export_report_as_pdf_logs_when_the_renderer_is_missing(
    pdf_export: _PdfExport,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    pdf_export.app = _FakeApplication()
    # Without Qt WebEngine the renderer module cannot provide NexusPDFSave.
    monkeypatch.setitem(
        sys.modules, report_download_pdf.__name__, ModuleType(report_download_pdf.__name__)
    )
    server = report_remote_server.Server(url="http://example.com")

    with caplog.at_level(logging.DEBUG, logger=report_remote_server.logger.name):
        server.export_report_as_pdf("test-guid", tmp_path / "out.pdf", parent=_QT_WIDGET())

    assert caplog.messages.count(_RENDERER_FALLBACK_MESSAGE) == 1
    assert pdf_export.worker_apps == []
    assert len(pdf_export.utility_commands) == 1


def test_export_report_as_pdf_without_renderer_or_installation_raises_os_error(
    pdf_export: _PdfExport, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pdf_export.app = _FakeApplication()
    monkeypatch.setitem(
        sys.modules, report_download_pdf.__name__, ModuleType(report_download_pdf.__name__)
    )
    # Use the real launcher. A missing installation fails before any process starts.
    monkeypatch.setattr(report_remote_server, "run_nexus_utility", _RUN_NEXUS_UTILITY)
    server = report_remote_server.Server(url="http://example.com")

    with pytest.raises(OSError):
        server.export_report_as_pdf(
            "test-guid",
            tmp_path / "out.pdf",
            parent=_QT_WIDGET(),
            exec_basis=str(tmp_path / "missing_install"),
        )


@pytest.mark.skipif(not _HAS_QT_BINDING, reason="requires QtPy and a Qt binding")
@pytest.mark.parametrize(
    ("create_app", "in_background", "expected"),
    [
        pytest.param("None", False, "utility", id="no-application"),
        pytest.param("QtCore.QCoreApplication(['probe'])", False, "utility", id="core"),
        pytest.param("QtGui.QGuiApplication(['probe'])", False, "utility", id="gui"),
        pytest.param("QtWidgets.QApplication(['probe'])", False, "worker", id="widget"),
        pytest.param("QtWidgets.QApplication(['probe'])", True, "utility", id="widget-thread"),
    ],
)
def test_export_report_as_pdf_dispatch_with_real_qt_application(
    create_app: str, in_background: bool, expected: str
) -> None:
    # Each Qt application state runs in its own interpreter. The recording worker
    # replaces the renderer, so no widget is created in any state.
    probe = _run_qt_import_probe(
        f"""
        import os
        import sys
        import threading

        # Linux hosts without a display need Qt's offscreen platform plugin.
        if sys.platform != "win32":
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

        from qtpy import QtCore, QtGui, QtWidgets

        from ansys.dynamicreporting.core.utils import report_download_pdf, report_remote_server

        used = []

        class RecordingPDFSave:
            def __init__(self, app):
                pass

            def save_page_pdf(self, url, filename, page=None, delay=None):
                used.append("worker")

        report_download_pdf.NexusPDFSave = RecordingPDFSave
        report_remote_server.run_nexus_utility = lambda cmd, **kwargs: used.append("utility")
        app = {create_app}
        parent = QtCore.QObject()
        server = report_remote_server.Server(url="http://127.0.0.1:1")

        def export():
            server.export_report_as_pdf("test-guid", "out.pdf", parent=parent)

        if {in_background!r}:
            thread = threading.Thread(target=export)
            thread.start()
            thread.join()
        else:
            export()
        _result = used
        """
    )

    assert probe["result"] == [expected]
