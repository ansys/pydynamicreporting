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

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import importlib.util
import json
import logging
from pathlib import Path
import subprocess
import sys
import textwrap
import threading
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, create_autospec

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
    probe = _run_qt_import_probe(
        f"""
        from pathlib import Path
        import warnings

        from ansys.dynamicreporting.core.utils.report_objects import ItemREST

        root = Path({str(_TEST_DATA_DIR)!r})
        png = root / "aa_00_0_alpha1.png"
        jpeg = root / "car_crash.jpg"
        data = png.read_bytes()

        tiff = root / "displacement.tiff"
        for payload in (str(png), data, bytearray(data), memoryview(data), str(tiff)):
            ItemREST().set_payload_image(payload)

        _result = []
        for payload in (str(jpeg), jpeg.read_bytes()):
            # Record each call under the interpreter's default warning filters.
            with warnings.catch_warnings(record=True) as caught:
                ItemREST().set_payload_image(payload)
            _result.append([str(w.message) for w in caught if w.category is UserWarning])
        """
    )
    assert probe["qt_import_attempts"] == []
    assert probe["qt_loaded"] == []
    [path_message], [bytes_message] = probe["result"]
    assert "JPEG" in path_message
    assert bytes_message == path_message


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


@pytest.mark.parametrize("parent_kind", ["none", "no_module"])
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
            "no_module": type("NoModule", (), {{"__module__": None}})(),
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


@pytest.mark.parametrize("module_name", [None, 45])
def test_set_payload_image_skips_bases_without_a_module_name(
    module_name: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A class can set __module__ to a value that is not a module name.
    unusable = type("Unusable", (), {"__module__": module_name})
    qt_image = type("QImage", (), {"__module__": "PySide6.QtGui"})
    qt_widget = type("QWidget", (), {"__module__": "PySide6.QtWidgets"})
    # The two payload classes differ only in their later Qt base.
    image = type("Payload", (unusable, qt_image), {})()
    widget = type("Payload", (unusable, qt_widget), {})()
    # Stand in for an environment where the image module cannot import a Qt binding.
    monkeypatch.setattr(report_objects, "_load_qt", lambda: False)
    item = report_objects.ItemREST()

    with pytest.raises(TypeError, match="Qt") as qt_error:
        item.set_payload_image(image)
    for payload in (widget, unusable()):
        with pytest.raises(TypeError) as error:
            item.set_payload_image(payload)
        # Only QImage payloads require Qt image support.
        assert str(error.value) != str(qt_error.value)

    # A bytes subclass with the same unusable module still loads as bytes.
    png = (_TEST_DATA_DIR / "aa_00_0_alpha1.png").read_bytes()
    unusable_bytes = type("UnusableBytes", (bytes,), {"__module__": module_name})
    item.set_payload_image(unusable_bytes(png))
    assert item.image_data == png
    assert (item.width, item.height) == (972, 764)


@pytest.mark.parametrize("progress_qt", [True, False])
@pytest.mark.parametrize("obj_type", ["item", "template"])
def test_copy_items_reports_progress_without_qt(obj_type: str, progress_qt: bool) -> None:
    server = report_remote_server.Server(url="http://example.com")
    server.put_objects = create_autospec(server.put_objects, return_value=200)
    source = FakeCopySource()
    progress = FakeProgress()

    success = server.copy_items(
        source, obj_type=obj_type, progress=progress, progress_qt=progress_qt
    )

    assert success is True
    assert progress.labels == _COPY_LABELS[obj_type]
    # Only progress_qt=True asks whether the user canceled.
    assert (progress.cancel_checks > 0) is progress_qt
    target = source.item if obj_type == "item" else source.template
    assert any(target in call.args[0] for call in server.put_objects.call_args_list)


@pytest.mark.parametrize("obj_type", ["item", "template"])
def test_copy_items_stops_when_progress_is_canceled(obj_type: str) -> None:
    server = report_remote_server.Server(url="http://example.com")
    server.put_objects = create_autospec(server.put_objects, return_value=200)
    progress = FakeProgress(canceled=True)
    # Templates can upload during the initial scan, before the common import loop.
    assert server.copy_items(FakeCopySource(), obj_type=obj_type, progress=progress) is False
    server.put_objects.assert_not_called()


class _FakeApplication:
    """Stand in for QApplication, which belongs to the thread that created it."""

    def __init__(self, has_screen: bool = True) -> None:
        self.owner = threading.current_thread()
        self.screen = object() if has_screen else None

    def thread(self) -> threading.Thread:
        return self.owner

    def primaryScreen(self) -> object | None:
        return self.screen


# Neither stand-in is a QApplication, so neither can create widgets. Each treats the
# calling thread as its own, and only QGuiApplication has a primaryScreen().
_CORE_APPLICATION = SimpleNamespace(thread=threading.current_thread)
_GUI_APPLICATION = SimpleNamespace(thread=threading.current_thread, primaryScreen=object)


# _is_qt_object recognizes Qt classes by module name even without a binding.
_QT_OBJECT = type("QObject", (), {"__module__": "PyQt6.QtCore"})
_QT_WIDGET = type("QWidget", (_QT_OBJECT,), {"__module__": "PyQt6.QtWidgets"})


@dataclass
class _PdfExport:
    """Provide a fresh session and record in-process and utility calls separately."""

    app: object | None = field(default_factory=_FakeApplication)
    worker: Mock = field(default_factory=Mock)
    utility: Mock = field(default_factory=lambda: create_autospec(_RUN_NEXUS_UTILITY))
    server: report_remote_server.Server = field(
        default_factory=lambda: report_remote_server.Server(url="http://example.com")
    )


@pytest.fixture
def pdf_export(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> _PdfExport:
    caplog.set_level(logging.DEBUG, logger=report_remote_server.logger.name)
    export = _PdfExport()
    # Both instance() accessors can return a core-only application.
    accessor = SimpleNamespace(instance=lambda: export.app)
    thread = SimpleNamespace(currentThread=threading.current_thread)
    core = SimpleNamespace(QCoreApplication=accessor, QThread=thread)
    monkeypatch.setattr(report_remote_server, "_load_qt", lambda: True)
    monkeypatch.setattr(report_remote_server, "QtCore", core)
    monkeypatch.setattr(report_remote_server, "QtGui", SimpleNamespace(QGuiApplication=accessor))
    monkeypatch.setattr(
        report_remote_server, "QtWidgets", SimpleNamespace(QApplication=_FakeApplication)
    )
    renderer = ModuleType(report_download_pdf.__name__)
    renderer.NexusPDFSave = export.worker
    monkeypatch.setitem(sys.modules, renderer.__name__, renderer)
    monkeypatch.setattr(report_remote_server, "run_nexus_utility", export.utility)
    return export


@pytest.mark.parametrize("parent_class", [_QT_WIDGET, _QT_OBJECT], ids=["widget", "qobject"])
def test_export_report_as_pdf_renders_in_process_for_a_widget_application(
    parent_class: type, pdf_export: _PdfExport, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    pdf_export.server.export_report_as_pdf("test-guid", tmp_path / "out.pdf", parent=parent_class())
    pdf_export.worker.assert_called_once_with(pdf_export.app)
    save = pdf_export.worker.return_value.save_page_pdf
    save.assert_called_once()
    url = save.call_args.args[0]
    assert "view=test-guid" in url
    assert "print=pdf" in url
    pdf_export.utility.assert_not_called()
    assert _RENDERER_FALLBACK_MESSAGE not in caplog.messages


@pytest.mark.parametrize(
    ("app", "parent"),
    [
        pytest.param(None, _QT_WIDGET(), id="no-application"),
        pytest.param(_CORE_APPLICATION, _QT_WIDGET(), id="core-application"),
        pytest.param(_GUI_APPLICATION, _QT_WIDGET(), id="gui-application"),
        pytest.param(_FakeApplication(has_screen=False), _QT_WIDGET(), id="no-primary-screen"),
        pytest.param(_FakeApplication(), None, id="none"),
        pytest.param(_FakeApplication(), object(), id="plain-object"),
    ],
)
def test_export_report_as_pdf_uses_utility_without_a_qt_parent_or_usable_application(
    app: object | None,
    parent: object,
    pdf_export: _PdfExport,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    pdf_export.app = app
    path = tmp_path / "out.pdf"
    pdf_export.server.export_report_as_pdf("test-guid", path, parent=parent)
    pdf_export.worker.assert_not_called()
    pdf_export.utility.assert_called_once()
    command = pdf_export.utility.call_args.args[0]
    assert command[0] == "report_save_pdf"
    # The utility receives the report URL base64-encoded.
    url = report_utils.decode_url(command[1])
    assert "view=test-guid" in url
    assert "print=pdf" in url
    assert command[2] == str(path)
    assert _RENDERER_FALLBACK_MESSAGE not in caplog.messages


def test_export_report_as_pdf_uses_utility_from_a_background_thread(
    pdf_export: _PdfExport, tmp_path: Path
) -> None:
    with ThreadPoolExecutor(max_workers=1) as executor:
        executor.submit(
            pdf_export.server.export_report_as_pdf,
            "test-guid",
            tmp_path / "out.pdf",
            parent=_QT_WIDGET(),
        ).result()
    pdf_export.worker.assert_not_called()
    pdf_export.utility.assert_called_once()


def test_export_report_as_pdf_falls_back_without_renderer_and_needs_an_installation(
    pdf_export: _PdfExport,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Without Qt WebEngine the module cannot provide NexusPDFSave.
    monkeypatch.delattr(sys.modules[report_download_pdf.__name__], "NexusPDFSave")
    # A missing installation fails before the real launcher starts another process.
    pdf_export.utility.side_effect = _RUN_NEXUS_UTILITY
    with pytest.raises(OSError):
        pdf_export.server.export_report_as_pdf(
            "test-guid",
            tmp_path / "out.pdf",
            parent=_QT_WIDGET(),
            exec_basis=str(tmp_path / "missing_install"),
        )
    pdf_export.worker.assert_not_called()
    pdf_export.utility.assert_called_once()
    assert caplog.messages.count(_RENDERER_FALLBACK_MESSAGE) == 1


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
        from concurrent.futures import ThreadPoolExecutor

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
                assert filename == os.path.abspath("out.pdf")
                used.append("worker")

        report_download_pdf.NexusPDFSave = RecordingPDFSave
        report_remote_server.run_nexus_utility = lambda cmd, **kwargs: used.append("utility")
        app = {create_app}
        parent = QtCore.QObject()
        server = report_remote_server.Server(url="http://127.0.0.1:1")

        def export():
            server.export_report_as_pdf("test-guid", "out.pdf", parent=parent)

        if {in_background!r}:
            with ThreadPoolExecutor(max_workers=1) as executor:
                executor.submit(export).result()
        else:
            export()
        _result = used
        """
    )

    assert probe["result"] == [expected]
