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

"""Parameters renamed to ``filename``.

These are ``file_name`` on the report exports and ``examples.download_file``,
and ``output_file_name`` on ``generate_enhanced_image_as_tiff``. Each function
must accept its deprecated keyword with one ``DeprecationWarning`` that points
at the caller, and ``filename`` by keyword or position without one. The
``common_utils`` helpers behind the rename are tested directly at the end. No
server or network is needed.
"""

from contextlib import contextmanager
import inspect
import logging
from pathlib import Path
import re
from types import SimpleNamespace
from unittest.mock import MagicMock
import warnings

import pytest

from ansys.dynamicreporting.core import Report
from ansys.dynamicreporting.core.common_utils import renamed_parameter, warn_deprecated
from ansys.dynamicreporting.core.examples import downloads
from ansys.dynamicreporting.core.utils import enhanced_images, pdf_renderer, report_remote_server
from ansys.dynamicreporting.core.utils.report_remote_server import Server

LOGGER_NAME = "tests.filename_parameter"


def _rename_warning(old):
    return (
        f"The '{old}' parameter is deprecated since 1.1.0 and will be removed in 2.0. "
        "Use 'filename' instead."
    )


FILE_NAME_WARNING = _rename_warning("file_name")


def _deprecations(record):
    return [w for w in record if issubclass(w.category, DeprecationWarning)]


@contextmanager
def _warns_once(message):
    """Expect exactly one ``DeprecationWarning`` with ``message``, pointing at this file."""
    with pytest.warns(DeprecationWarning, match=f"^{re.escape(message)}$") as record:
        yield
    (warning,) = _deprecations(record)
    assert Path(warning.filename) == Path(__file__)


@contextmanager
def _no_deprecation_warning():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        yield
    assert [str(w.message) for w in _deprecations(caught)] == []


# --- Server.export_report_as_* ------------------------------------------------

EXPORTS = [
    pytest.param("export_report_as_pptx", id="pptx"),
    pytest.param("export_report_as_pdf", id="pdf"),
    pytest.param("export_report_as_browser_pdf", id="browser-pdf"),
]


@pytest.fixture
def export_server(monkeypatch):
    """A ``Server`` whose report exports run offline and write only the output file.

    Each stub replaces the network or renderer step and writes the file the
    real step would write.
    """
    server = Server()
    server.set_URL("http://adr.test")

    def download(url, filename, directory_name=None):
        Path(filename).write_bytes(b"pptx")

    def run_utility(cmd, **kwargs):
        # cmd is ["report_save_pdf", url, output_path, ...].
        Path(cmd[2]).write_bytes(b"%PDF")

    class FakeRenderer:
        def __init__(self, url, **kwargs):
            self.url = url

        def render_pdf(self):
            return b"%PDF"

    monkeypatch.setattr(server, "_download_report", download)
    monkeypatch.setattr(report_remote_server, "run_nexus_utility", run_utility)
    monkeypatch.setattr(pdf_renderer, "_ReportURLPlaywrightPDFRenderer", FakeRenderer)
    return server


@pytest.mark.unit
@pytest.mark.parametrize("method", EXPORTS)
def test_file_name_still_works_with_a_warning(export_server, tmp_path, method):
    target = tmp_path / "report.out"

    with _warns_once(FILE_NAME_WARNING):
        getattr(export_server, method)(report_guid="guid", file_name=str(target))

    assert [path.name for path in tmp_path.iterdir()] == ["report.out"]


@pytest.mark.unit
@pytest.mark.parametrize("method", EXPORTS)
@pytest.mark.parametrize("by_keyword", [True, False], ids=["keyword", "positional"])
def test_filename_works_without_a_warning(export_server, tmp_path, method, by_keyword):
    target = str(tmp_path / "report.out")
    export = getattr(export_server, method)

    with _no_deprecation_warning():
        if by_keyword:
            export(report_guid="guid", filename=target)
        else:
            export("guid", target)

    assert [path.name for path in tmp_path.iterdir()] == ["report.out"]


@pytest.mark.unit
@pytest.mark.parametrize("method", EXPORTS)
def test_filename_and_file_name_together_raise_type_error(export_server, tmp_path, method):
    export = getattr(export_server, method)

    with pytest.raises(TypeError, match="got both 'filename' and its deprecated alias 'file_name'"):
        export(report_guid="guid", filename=str(tmp_path / "a"), file_name=str(tmp_path / "b"))
    with warnings.catch_warnings():
        # Here Python itself rejects the second value for "filename", after the
        # alias was announced; only the TypeError matters.
        warnings.simplefilter("ignore", DeprecationWarning)
        with pytest.raises(TypeError):
            export("guid", str(tmp_path / "a"), file_name=str(tmp_path / "b"))

    assert list(tmp_path.iterdir()) == []


@pytest.mark.unit
@pytest.mark.parametrize("method", EXPORTS)
def test_the_exports_keep_their_name_docs_and_new_signature(method):
    export = getattr(Server, method)

    assert export.__name__ == method
    assert export.__doc__ == export.__wrapped__.__doc__
    parameters = list(inspect.signature(export).parameters)
    assert parameters[:3] == ["self", "report_guid", "filename"]
    assert "file_name" not in parameters


# --- Report.export_pdf / export_browser_pdf ------------------------------------


def _report_with_mock_server():
    service = SimpleNamespace(
        serverobj=MagicMock(),
        logger=logging.getLogger(LOGGER_NAME),
        _ansys_installation=None,
        _ansys_version=None,
    )
    return Report(service=service, report_name="Report", report_obj=SimpleNamespace(guid="guid"))


def _pdf_exported_name(report):
    return report.service.serverobj.export_report_as_pdf.call_args.kwargs["filename"]


def _browser_pdf_exported_name(report):
    return report.service.serverobj.export_report_as_browser_pdf.call_args.args[1]


PDF_EXPORTS = pytest.mark.parametrize(
    "export, exported_name",
    [("export_pdf", _pdf_exported_name), ("export_browser_pdf", _browser_pdf_exported_name)],
    ids=["pdf", "browser-pdf"],
)


@pytest.mark.unit
@PDF_EXPORTS
def test_pdf_export_accepts_the_deprecated_file_name_keyword(export, exported_name):
    report = _report_with_mock_server()

    with pytest.warns(DeprecationWarning, match=re.escape(FILE_NAME_WARNING)) as records:
        success = getattr(report, export)(file_name="report.pdf")

    assert success is True
    assert exported_name(report) == "report.pdf"
    (deprecation,) = _deprecations(records)
    assert deprecation.filename == __file__


@pytest.mark.unit
@PDF_EXPORTS
@pytest.mark.parametrize(
    "args, kwargs", [((), {"filename": "report.pdf"}), (("report.pdf",), {})], ids=["kw", "pos"]
)
def test_pdf_export_with_filename_emits_no_deprecation_warning(export, exported_name, args, kwargs):
    report = _report_with_mock_server()

    with warnings.catch_warnings(record=True) as records:
        warnings.simplefilter("always")
        success = getattr(report, export)(*args, **kwargs)

    assert success is True
    assert exported_name(report) == "report.pdf"
    assert _deprecations(records) == []


@pytest.mark.unit
@PDF_EXPORTS
@pytest.mark.parametrize(
    "args, kwargs, message",
    [
        ((), {"filename": "a.pdf", "file_name": "b.pdf"}, "got both 'filename' and its deprecated"),
        (("a.pdf",), {"file_name": "b.pdf"}, "multiple values for argument 'filename'"),
    ],
    ids=["both-keywords", "positional-and-old-keyword"],
)
def test_pdf_export_rejects_filename_given_twice(export, exported_name, args, kwargs, message):
    report = _report_with_mock_server()

    with pytest.raises(TypeError, match=message):
        getattr(report, export)(*args, **kwargs)

    report.service.serverobj.export_report_as_pdf.assert_not_called()
    report.service.serverobj.export_report_as_browser_pdf.assert_not_called()


@pytest.mark.unit
@pytest.mark.parametrize("export", [Report.export_pdf, Report.export_browser_pdf])
def test_pdf_export_signature_shows_the_new_name(export):
    # help() and IDEs read the signature through the decorator.
    parameters = inspect.signature(export).parameters
    assert "filename" in parameters
    assert "file_name" not in parameters


# --- examples.download_file / generate_enhanced_image_as_tiff -------------------

RENAMED_FUNCTIONS = [
    pytest.param(("download_file", "file_name"), id="download_file"),
    pytest.param(
        ("generate_enhanced_image_as_tiff", "output_file_name"),
        id="generate_enhanced_image_as_tiff",
        # The module defines the function only when VTK and DPF import.
        marks=pytest.mark.skipif(
            not (enhanced_images.HAS_VTK and enhanced_images.HAS_DPF),
            reason="needs VTK and DPF",
        ),
    ),
]


@pytest.fixture(params=RENAMED_FUNCTIONS)
def renamed(request, monkeypatch):
    """A renamed function whose work is stubbed out, and the file names it passes on.

    ``leading`` holds the positional arguments that come before ``filename``.
    """
    name, old = request.param
    received = []
    if name == "download_file":

        def retrieve(url, filename, save_path=None):
            received.append(filename)
            return filename

        monkeypatch.setattr(downloads, "check_url_exists", lambda url: True)
        monkeypatch.setattr(downloads, "_retrieve_file", retrieve)
        function, leading = downloads.download_file, ()
    else:

        def generate(model, var_fields, part_name, var_name, output, rotation):
            received.append(output)

        monkeypatch.setattr(enhanced_images, "_generate_enhanced_image", generate)
        function = enhanced_images.generate_enhanced_image_as_tiff
        leading = ("model", "field", "part", "var")
    return SimpleNamespace(
        name=name, old=old, function=function, leading=leading, received=received
    )


@pytest.mark.unit
def test_old_keyword_still_works_with_a_warning(renamed):
    with _warns_once(_rename_warning(renamed.old)):
        renamed.function(*renamed.leading, **{renamed.old: "out.file"})

    assert renamed.received == ["out.file"]


@pytest.mark.unit
@pytest.mark.parametrize("by_keyword", [True, False], ids=["keyword", "positional"])
def test_renamed_function_takes_filename_without_a_warning(renamed, by_keyword):
    with _no_deprecation_warning():
        if by_keyword:
            renamed.function(*renamed.leading, filename="out.file")
        else:
            renamed.function(*renamed.leading, "out.file")

    assert renamed.received == ["out.file"]


@pytest.mark.unit
def test_filename_and_the_old_keyword_together_raise_type_error(renamed):
    with pytest.raises(
        TypeError, match=f"got both 'filename' and its deprecated alias '{renamed.old}'"
    ):
        renamed.function(*renamed.leading, filename="a.file", **{renamed.old: "b.file"})

    assert renamed.received == []


@pytest.mark.unit
def test_the_renamed_functions_keep_their_name_and_new_signature(renamed):
    assert renamed.function.__name__ == renamed.name
    parameters = list(inspect.signature(renamed.function).parameters)
    assert parameters[len(renamed.leading)] == "filename"
    assert renamed.old not in parameters


# --- common_utils.warn_deprecated / renamed_parameter --------------------------


@pytest.mark.unit
def test_warn_deprecated_names_the_replacement_and_points_at_the_caller():
    def old_api():
        warn_deprecated("'Thing.old'", "'Thing.new'", since="1.1.0", removed_in="2.0")

    with pytest.warns(DeprecationWarning) as record:
        line = inspect.currentframe().f_lineno + 1
        old_api()

    (warning,) = _deprecations(record)
    assert str(warning.message) == (
        "'Thing.old' is deprecated since 1.1.0 and will be removed in 2.0. Use 'Thing.new' instead."
    )
    assert Path(warning.filename) == Path(__file__)
    assert warning.lineno == line


@pytest.mark.unit
def test_warn_deprecated_passes_the_stacklevel_on():
    def old_api():
        line = inspect.currentframe().f_lineno + 1
        warn_deprecated("'old'", "'new'", since="1.1.0", removed_in="2.0", stacklevel=2)
        return line

    with pytest.warns(DeprecationWarning) as record:
        line = old_api()

    (warning,) = _deprecations(record)
    assert warning.lineno == line


@renamed_parameter("old", "new", since="9.0", removed_in="10.0")
def _renamed(first, new=None, *, other="default"):
    """Return the arguments it received."""
    return first, new, other


@pytest.mark.unit
def test_renamed_parameter_passes_the_old_keyword_on_as_the_new_one():
    with pytest.warns(DeprecationWarning) as record:
        line = inspect.currentframe().f_lineno + 1
        result = _renamed(1, old=2, other="given")

    assert result == (1, 2, "given")
    (warning,) = _deprecations(record)
    assert str(warning.message) == (
        "The 'old' parameter is deprecated since 9.0 and will be removed in 10.0. "
        "Use 'new' instead."
    )
    assert Path(warning.filename) == Path(__file__)
    assert warning.lineno == line


@pytest.mark.unit
@pytest.mark.parametrize(
    ("args", "kwargs"),
    [
        pytest.param((1,), {}, id="omitted"),
        pytest.param((1, 2), {}, id="positional"),
        pytest.param((1,), {"new": 2}, id="keyword"),
    ],
)
def test_renamed_parameter_does_not_warn_without_the_old_keyword(args, kwargs):
    with _no_deprecation_warning():
        assert _renamed(*args, **kwargs)[0] == 1


@pytest.mark.unit
def test_renamed_parameter_rejects_both_names():
    with pytest.raises(
        TypeError,
        match=re.escape(
            "_renamed() got both 'new' and its deprecated alias 'old'. Pass 'new' only."
        ),
    ):
        _renamed(1, new=2, old=3)


@pytest.mark.unit
def test_renamed_parameter_keeps_the_function_identity():
    assert _renamed.__name__ == "_renamed"
    assert _renamed.__doc__ == "Return the arguments it received."
    assert list(inspect.signature(_renamed).parameters) == ["first", "new", "other"]
