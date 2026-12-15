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

import json
from pathlib import Path
import subprocess
import sys
import textwrap
from types import SimpleNamespace

import pytest

from ansys.dynamicreporting.core.utils import report_objects, report_remote_server

_TEST_DATA_DIR = Path(__file__).resolve().parent / "test_data"
_QT_MODULES = ("qtpy", "PyQt4", "PyQt5", "PyQt6", "PySide2", "PySide6", "shiboken6")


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
    """Run *source* in a fresh interpreter while recording any Qt import attempts."""
    wrapper = textwrap.dedent(
        f"""
        import json
        import sys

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


class _FakeSource:
    dataset: report_objects.DatasetREST
    session: report_objects.SessionREST
    item: report_objects.ItemREST

    def __init__(self) -> None:
        self.dataset = report_objects.DatasetREST()
        self.session = report_objects.SessionREST()
        self.item = report_objects.ItemREST()
        self.item.dataset = self.dataset.guid
        self.item.session = self.session.guid

    def get_objects(self, objtype: object = None, query: object = None) -> list[object]:
        return [self.item]

    def get_object_from_guid(self, guid: object, objtype: object = None) -> object:
        if objtype is report_objects.DatasetREST and guid == self.dataset.guid:
            return self.dataset
        if objtype is report_objects.SessionREST and guid == self.session.guid:
            return self.session
        return None


class _FakeProgress:
    labels: list[str]

    def __init__(self) -> None:
        self.labels = []

    def setLabelText(self, text: str) -> None:
        self.labels.append(text)

    def setMaximum(self, value: int) -> None:
        pass

    def setValue(self, value: int) -> None:
        pass

    def wasCanceled(self) -> bool:
        return False


def test_set_payload_image_runtime_skips_qt_for_file_paths_and_bytes() -> None:
    png_path = str(_TEST_DATA_DIR / "aa_00_0_alpha1.png")
    jpg_path = str(_TEST_DATA_DIR / "car_crash.jpg")
    tif_path = str(_TEST_DATA_DIR / "displacement.tiff")
    probe = _run_qt_import_probe(
        f"""
        from ansys.dynamicreporting.core.utils.report_objects import ItemREST

        png_path = {png_path!r}
        jpg_path = {jpg_path!r}
        tif_path = {tif_path!r}
        with open(png_path, "rb") as handle:
            png_bytes = handle.read()

        _result = {{}}
        for label, payload in [
            ("png_path", png_path),
            ("png_bytes", png_bytes),
            ("jpg_path", jpg_path),
            ("enh_tif_path", tif_path),
        ]:
            item = ItemREST()
            item.set_payload_image(payload)
            _result[label] = {{
                "fileurl": item.fileurl,
                "width": item.width,
                "height": item.height,
                "is_png": item.image_data.startswith(b"\\x89PNG\\r\\n\\x1a\\n"),
                "is_tif": item.image_data[:2] in (b"II", b"MM"),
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
        "is_png": True,
        "is_tif": False,
    }
    assert result["png_bytes"] == result["png_path"]
    assert result["jpg_path"]["fileurl"] == "image.png"
    assert result["jpg_path"]["is_png"] is True
    assert result["enh_tif_path"] == {
        "fileurl": "image.tif",
        "width": 300,
        "height": 300,
        "is_png": False,
        "is_tif": True,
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
    assert probe["result"] == {
        "exception_type": "TypeError",
        "message": "QImage payloads require Qt image support to be available.",
    }


def test_copy_items_runtime_skips_qt_with_progress_qt_enabled() -> None:
    probe = _run_qt_import_probe(
        """
        from ansys.dynamicreporting.core.utils import report_objects
        from ansys.dynamicreporting.core.utils.report_remote_server import Server

        class FakeSource:
            def __init__(self):
                self.dataset = report_objects.DatasetREST()
                self.session = report_objects.SessionREST()
                self.item = report_objects.ItemREST()
                self.item.dataset = self.dataset.guid
                self.item.session = self.session.guid

            def get_objects(self, objtype=None, query=None):
                return [self.item]

            def get_object_from_guid(self, guid, objtype=None):
                if objtype is report_objects.DatasetREST and guid == self.dataset.guid:
                    return self.dataset
                if objtype is report_objects.SessionREST and guid == self.session.guid:
                    return self.session
                return None

        class FakeProgress:
            def __init__(self):
                self.labels = []

            def setLabelText(self, text):
                self.labels.append(text)

            def setMaximum(self, value):
                pass

            def setValue(self, value):
                pass

            def wasCanceled(self):
                return False

        server = Server()
        server.put_objects = lambda objects: 200
        progress = FakeProgress()
        success = server.copy_items(
            FakeSource(), obj_type="item", progress=progress, progress_qt=True
        )
        _result = {"success": success, "labels": progress.labels}
        """
    )

    assert probe["qt_import_attempts"] == []
    assert probe["qt_loaded"] == []
    assert probe["result"] == {
        "success": True,
        "labels": ["Scanning datasets...", "Scanning sessions...", "Importing: item"],
    }


def test_export_report_as_pdf_runtime_skips_qt_with_non_qt_parent() -> None:
    probe = _run_qt_import_probe(
        """
        from ansys.dynamicreporting.core.utils import report_remote_server
        from ansys.dynamicreporting.core.utils.report_remote_server import Server

        captured = {}

        def fake_run_nexus_utility(cmd, use_software_gl=False, exec_basis=None, ansys_version=None):
            captured["cmd"] = cmd
            captured["use_software_gl"] = use_software_gl

        report_remote_server.run_nexus_utility = fake_run_nexus_utility

        server = Server(url="http://example.com")
        server.build_url_with_query = lambda report_guid, query, item_filter=None: (
            "http://example.com/reports/report_display/?view=test-guid&print=pdf"
        )
        server.export_report_as_pdf("test-guid", "out.pdf", parent=object())
        _result = captured
        """
    )

    assert probe["qt_import_attempts"] == []
    assert probe["qt_loaded"] == []
    result = probe["result"]
    assert result["cmd"][0] == "report_save_pdf"
    assert result["cmd"][1].startswith("b64:")
    assert result["cmd"][2].endswith("out.pdf")
    assert result["use_software_gl"] is True


def test_set_payload_image_without_qt_in_process_contracts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    png_bytes = (_TEST_DATA_DIR / "aa_00_0_alpha1.png").read_bytes()
    item = report_objects.ItemREST()
    item.set_payload_image(png_bytes)
    assert item.fileurl == "image.png"
    assert (item.width, item.height) == (972, 764)
    assert item.image_data.startswith(b"\x89PNG\r\n\x1a\n")

    with pytest.raises(ValueError, match="Could not decode"):
        report_objects.ItemREST().set_payload_image(b"not-an-image")

    qt_base = type("QImage", (), {"__module__": "PySide6.QtGui"})
    qt_sub = type("CustomImage", (qt_base,), {"__module__": __name__})
    assert report_objects._is_qt_object(None) is False
    assert report_objects._is_qt_object(object()) is False
    assert report_objects._is_qt_object(qt_sub(), "QImage") is True
    assert report_objects._is_qt_object(qt_sub(), "QWidget") is False

    monkeypatch.setitem(sys.modules, "qtpy", None)
    monkeypatch.setattr(report_objects, "QtCore", None)
    monkeypatch.setattr(report_objects, "QtGui", None)
    monkeypatch.setattr(report_objects, "has_qt", False)
    report_objects._load_qt.cache_clear()
    try:
        with pytest.raises(TypeError, match="Qt image support"):
            report_objects.ItemREST().set_payload_image(qt_sub())
    finally:
        report_objects._load_qt.cache_clear()


def test_copy_items_and_export_pdf_without_qt_in_process(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = report_remote_server.Server(url="http://example.com")
    monkeypatch.setattr(server, "put_objects", lambda objects: 200)

    for progress_qt in (True, False):
        progress = _FakeProgress()
        assert (
            server.copy_items(
                _FakeSource(), obj_type="item", progress=progress, progress_qt=progress_qt
            )
            is True
        )
        assert progress.labels == [
            "Scanning datasets...",
            "Scanning sessions...",
            "Importing: item",
        ]

    captured = []
    monkeypatch.setattr(
        report_remote_server,
        "run_nexus_utility",
        lambda cmd, **kwargs: captured.append(cmd),
    )
    monkeypatch.setattr(
        server,
        "build_url_with_query",
        lambda report_guid, query, item_filter=None: (
            "http://example.com/reports/report_display/?view=test-guid&print=pdf"
        ),
    )

    # Non-Qt parent stays out of Qt and uses report_save_pdf.
    server.export_report_as_pdf("test-guid", "out.pdf", parent=object())

    # Real Qt-like parent with no running QGuiApplication falls back to report_save_pdf.
    fake_widget = type("QWidget", (), {"__module__": "PyQt6.QtWidgets"})()
    app_state = {"instance": None}
    fake_qtgui = SimpleNamespace(
        QGuiApplication=SimpleNamespace(instance=staticmethod(lambda: app_state["instance"]))
    )
    fake_qtpy = SimpleNamespace(QtCore=object(), QtGui=fake_qtgui, QtWidgets=object())
    monkeypatch.setitem(sys.modules, "qtpy", fake_qtpy)
    monkeypatch.setattr(report_remote_server, "QtCore", None)
    monkeypatch.setattr(report_remote_server, "QtGui", None)
    monkeypatch.setattr(report_remote_server, "QtWidgets", None)
    monkeypatch.setattr(report_remote_server, "has_qt", False)
    report_remote_server._load_qt.cache_clear()
    from ansys.dynamicreporting.core.utils import report_download_pdf

    monkeypatch.delattr(report_download_pdf, "NexusPDFSave", raising=False)
    monkeypatch.delattr(report_download_pdf, "NexusPDFPage", raising=False)
    monkeypatch.setattr(report_download_pdf, "has_qt", False)
    report_download_pdf._load_qt.cache_clear()
    report_download_pdf._load_qt_pdf_classes.cache_clear()
    try:
        server.export_report_as_pdf("test-guid", "out.pdf", parent=fake_widget)
        # Running QGuiApplication without QtWebEngineWidgets also falls back to report_save_pdf.
        app_state["instance"] = object()
        server.export_report_as_pdf("test-guid", "out.pdf", parent=fake_widget)
    finally:
        report_remote_server._load_qt.cache_clear()
        report_download_pdf._load_qt.cache_clear()
        report_download_pdf._load_qt_pdf_classes.cache_clear()

    assert len(captured) == 3
    assert all(cmd[0] == "report_save_pdf" for cmd in captured)
