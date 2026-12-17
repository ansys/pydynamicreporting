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

"""Tests for local serverless ADR report previews."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
import errno
import logging
from pathlib import Path
import threading
from types import TracebackType
from typing import NoReturn
from uuid import uuid4
import webbrowser
from wsgiref.types import WSGIApplication
from wsgiref.util import setup_testing_defaults

from django.conf import settings
from django.http import HttpRequest
from django.urls import Resolver404, resolve
import pytest

from ansys.dynamicreporting.core.exceptions import (
    ADRException,
    ImproperlyConfiguredError,
    InvalidPath,
)
from ansys.dynamicreporting.core.serverless import ADR, BasicLayout, String, Template
from ansys.dynamicreporting.core.serverless import preview as preview_module
from ansys.dynamicreporting.core.serverless import template as template_module
from ansys.dynamicreporting.core.serverless.preview import _ReportPreviewServer

# Name of the logger that ADR writes its records to.
_ADR_LOGGER = "ansys.dynamicreporting.core"


def _render_nothing() -> str:
    """Stand in for the report renderer in tests that never request the report."""
    return ""


def _make_preview_server(
    tmp_path: Path,
    *,
    static_url: str = "/static/",
    media_url: str = "/media/",
    port: int = 8000,
) -> _ReportPreviewServer:
    static_directory = tmp_path / "static"
    static_directory.mkdir(exist_ok=True)
    media_directory = tmp_path / "media"
    media_directory.mkdir(exist_ok=True)
    return _ReportPreviewServer(
        render_report=_render_nothing,
        static_directory=static_directory,
        media_directory=media_directory,
        static_url=static_url,
        media_url=media_url,
        ansys_version=261,
        host="127.0.0.1",
        port=port,
        logger=logging.getLogger(__name__),
    )


def _fail_if_a_server_starts(*args: object, **kwargs: object) -> NoReturn:
    """Replace ``make_server`` in tests whose preview must fail before it binds a port."""
    pytest.fail("The preview started a server although it should have failed first.")


def _skip_setup_check(cls: type[ADR]) -> None:
    """Replace ``ADR.ensure_setup`` in tests that build ADR without product setup."""


def _render_report_body(
    template_name: str, context: dict[str, object], request: HttpRequest | None
) -> str:
    """Return the report body in place of the product's report page.

    The ADR image that CI uses lacks the product's page template, so the tests check the
    body that ADR's template engine renders, as ``test_adr.py`` does. The body also shows
    the context values that reach the renderer and whether it received an HTTP request.
    """
    return (
        f'<main data-plotly="{context.get("plotly")}" '
        f'data-embed-scene-data="{context.get("embed_scene_data")}" '
        f'data-with-request="{request is not None}">{context["HTML"]}</main>'
    )


@dataclass
class _Response:
    """Status line, headers, and body of one response from the preview application."""

    status: str
    headers: dict[str, str]
    body: bytes


class _InProcessServer:
    """Stand-in for ``make_server`` that sends requests straight to the WSGI application.

    ``serve_forever()`` runs the steps in order, where a step is either a URL path to
    request or a function to call between requests, and then stops like Ctrl+C. The
    preview uses no socket, and the tests need no thread or wait.
    """

    _steps: list[str | Callable[[], None]]
    _application: WSGIApplication | None
    address: tuple[str, int] | None
    server_port: int
    responses: list[_Response]
    closed: bool

    def __init__(self, steps: list[str | Callable[[], None]]) -> None:
        self._steps = steps
        self._application = None
        self.address = None
        self.server_port = 0
        self.responses = []
        self.closed = False

    def make_server(
        self, host: str, port: int, application: WSGIApplication, **classes: type
    ) -> "_InProcessServer":
        """Record the requested address and accept it, as a bind to a free port would."""
        self.address = (host, port)
        self.server_port = port
        self._application = application
        return self

    def __enter__(self) -> "_InProcessServer":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.closed = True

    def serve_forever(self) -> None:
        """Run the steps, then stop the preview like Ctrl+C."""
        for step in self._steps:
            if isinstance(step, str):
                self.responses.append(self._get(step))
            else:
                step()
        raise KeyboardInterrupt

    def _get(self, path: str) -> _Response:
        """Send one GET request to the application and collect the response."""
        assert self._application is not None
        environ: dict[str, object] = {
            "PATH_INFO": path,
            "HTTP_HOST": f"127.0.0.1:{self.server_port}",
        }
        setup_testing_defaults(environ)
        started: list[tuple[str, list[tuple[str, str]]]] = []

        def write(data: bytes) -> None:
            raise AssertionError("The preview application should return its body.")

        def start_response(
            status: str,
            headers: list[tuple[str, str]],
            exc_info: (
                tuple[type[BaseException], BaseException, TracebackType]
                | tuple[None, None, None]
                | None
            ) = None,
        ) -> Callable[[bytes], None]:
            started.append((status, headers))
            return write

        body_parts = self._application(environ, start_response)
        try:
            body = b"".join(body_parts)
        finally:
            # WSGI servers must call close(); Django uses it to close files and finish the
            # request.
            close = getattr(body_parts, "close", None)
            if close is not None:
                close()
        status, headers = started[-1]
        return _Response(status=status, headers=dict(headers), body=body)


def _bare_adr(static_directory: Path | None) -> ADR:
    """Build an ADR object for checks that fail before the preview reads the database."""
    adr = object.__new__(ADR)
    adr._static_directory = static_directory
    return adr


@pytest.fixture
def preview_template(adr_serverless: ADR, monkeypatch: pytest.MonkeyPatch) -> Iterator[Template]:
    """Create a report for one test, rendered without the product's page template."""
    monkeypatch.setattr(template_module, "render_to_string", _render_report_body)
    template = adr_serverless.create_template(
        BasicLayout, name=f"test_preview_{uuid4().hex}", parent=None
    )
    template.set_params({"HTML": "<h1>Preview test report</h1>"})
    template.save()
    yield template
    template.delete()


@pytest.fixture
def asset_files(adr_serverless: ADR) -> Iterator[dict[str, bytes]]:
    """Put one file in the collected static directory and one in the media directory.

    The fixture yields the URL of each file mapped to the file's content.
    """
    name = f"test_preview_{uuid4().hex}"
    static_file = Path(adr_serverless.static_directory) / f"{name}.css"
    media_file = Path(adr_serverless.media_directory) / f"{name}.txt"
    static_file.write_bytes(b"h1 { color: navy; }")
    media_file.write_bytes(b"Media file of the preview test.")
    yield {
        f"{adr_serverless.static_url}{static_file.name}": static_file.read_bytes(),
        f"{adr_serverless.media_url}{media_file.name}": media_file.read_bytes(),
    }
    static_file.unlink()
    media_file.unlink()


@pytest.fixture
def unmatched_item_filter(adr_serverless: ADR) -> Iterator[str]:
    """Return an item filter that excludes an item that exists in the database.

    A preview that dropped the filter would render this item, so its page would differ
    from the report that ``render_report()`` renders with the filter.
    """
    item = adr_serverless.create_item(
        String,
        name=f"test_preview_{uuid4().hex}",
        content="An item outside the preview's item filter.",
    )
    yield f"A|i_tags|cont|test_preview_unmatched_{uuid4().hex};"
    item.delete()


@pytest.mark.unit
def test_preview_server_routes_report_and_configured_asset_directories(tmp_path: Path) -> None:
    """The isolated URL configuration should expose only the report and its assets."""
    server = _make_preview_server(
        tmp_path,
        static_url="/collected.assets/",
        media_url="/report-media/",
    )
    urlconf = server._build_urlconf()

    assert resolve("/", urlconf=urlconf).func == server._report_view

    static_match = resolve("/collected.assets/css/site.css", urlconf=urlconf)
    assert static_match.func is preview_module._serve_asset
    assert static_match.kwargs["path"] == "css/site.css"
    assert Path(static_match.kwargs["document_root"]) == tmp_path / "static"

    media_match = resolve("/report-media/images/result.png", urlconf=urlconf)
    assert media_match.func is preview_module._serve_asset
    assert media_match.kwargs["path"] == "images/result.png"
    assert Path(media_match.kwargs["document_root"]) == tmp_path / "media"

    # The URL prefix is matched literally, so its "." does not stand for any character.
    with pytest.raises(Resolver404):
        resolve("/collectedXassets/css/site.css", urlconf=urlconf)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("static_url", "media_url", "port", "error"),
    [
        ("/assets/", "/assets/", 8000, "must use non-overlapping URL prefixes"),
        ("/assets/", "/assets/media/", 8000, "must use non-overlapping URL prefixes"),
        ("/", "/media/", 8000, "cannot use the report preview's root URL"),
        ("//cdn.example/static/", "/media/", 8000, "must be a local URL path"),
        ("/static/", "/media/", 0, "integer between 1 and 65535"),
    ],
)
def test_preview_server_rejects_ambiguous_or_invalid_routes(
    tmp_path: Path, static_url: str, media_url: str, port: int, error: str
) -> None:
    """Invalid route settings should fail before a socket is opened."""
    with pytest.raises(ImproperlyConfiguredError, match=error):
        _make_preview_server(
            tmp_path,
            static_url=static_url,
            media_url=media_url,
            port=port,
        )


@pytest.mark.unit
def test_preview_report_requires_a_report_lookup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Starting a preview without selecting a report should fail before binding."""
    adr = _bare_adr(tmp_path)
    monkeypatch.setattr(ADR, "ensure_setup", classmethod(_skip_setup_check))
    monkeypatch.setattr(preview_module, "make_server", _fail_if_a_server_starts)

    with pytest.raises(ADRException, match="At least one keyword argument"):
        adr.preview_report(open_browser=False)


@pytest.mark.unit
def test_preview_report_requires_a_static_directory(monkeypatch: pytest.MonkeyPatch) -> None:
    """The preview cannot load ADR assets when no static root was configured."""
    adr = _bare_adr(None)
    monkeypatch.setattr(ADR, "ensure_setup", classmethod(_skip_setup_check))
    monkeypatch.setattr(preview_module, "make_server", _fail_if_a_server_starts)

    with pytest.raises(ImproperlyConfiguredError, match="must be configured to preview a report"):
        adr.preview_report(name="Preview Report", open_browser=False)


@pytest.mark.unit
def test_preview_report_requires_setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Previewing before ``setup()`` should raise the documented ``RuntimeError``."""
    adr = _bare_adr(tmp_path)
    monkeypatch.setattr(ADR, "_is_setup", False)
    monkeypatch.setattr(preview_module, "make_server", _fail_if_a_server_starts)

    with pytest.raises(RuntimeError, match="has not been set up"):
        adr.preview_report(name="Preview Report", open_browser=False)


@pytest.mark.ado_test
def test_preview_serves_the_report_and_its_files(
    adr_serverless: ADR,
    preview_template: Template,
    asset_files: dict[str, bytes],
    unmatched_item_filter: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The preview should render the report with its options and serve its files."""
    options = {
        "context": {"plotly": 1},
        "item_filter": unmatched_item_filter,
        "embed_scene_data": True,
    }
    server = _InProcessServer(["/", *asset_files])
    monkeypatch.setattr(preview_module, "make_server", server.make_server)
    had_urlconf = hasattr(settings, "ROOT_URLCONF")
    allowed_hosts = list(settings.ALLOWED_HOSTS)

    adr_serverless.preview_report(
        name=preview_template.name, host="localhost", port=8124, open_browser=False, **options
    )

    assert server.address == ("localhost", 8124)
    page, *files = server.responses
    assert page.status == "200 OK"
    assert page.headers["Content-Type"] == "text/html; charset=utf-8"
    assert page.body.lstrip().startswith(b"<!DOCTYPE html>")
    assert b'<meta charset="UTF-8"/>' in page.body
    # The page holds the same report that render_report() returns, which renders without
    # an HTTP request.
    report = adr_serverless.render_report(name=preview_template.name, **options)
    assert report.encode() in page.body
    assert [(file.status, file.body) for file in files] == [
        ("200 OK", content) for content in asset_files.values()
    ]
    assert server.closed
    assert hasattr(settings, "ROOT_URLCONF") == had_urlconf
    assert settings.ALLOWED_HOSTS == allowed_hosts


@pytest.mark.ado_test
def test_preview_shows_report_changes_on_the_next_request(
    adr_serverless: ADR, preview_template: Template, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A change saved while the preview runs should appear on the next page request."""

    def edit_report() -> None:
        preview_template.set_params({"HTML": "<h1>Edited preview test report</h1>"})
        preview_template.save()

    server = _InProcessServer(["/", edit_report, "/"])
    monkeypatch.setattr(preview_module, "make_server", server.make_server)

    adr_serverless.preview_report(name=preview_template.name, port=8124, open_browser=False)

    first_page, second_page = server.responses
    assert b"<h1>Preview test report</h1>" in first_page.body
    assert b"<h1>Edited preview test report</h1>" in second_page.body
    assert b"<h1>Preview test report</h1>" not in second_page.body


@pytest.mark.ado_test
def test_preview_answers_a_failed_render_with_500_and_keeps_serving_files(
    adr_serverless: ADR,
    preview_template: Template,
    asset_files: dict[str, bytes],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A render failure should fail only that request and log its cause."""

    def fail_to_render(
        template_name: str, context: dict[str, object], request: HttpRequest | None
    ) -> str:
        raise RuntimeError("The report page template is broken.")

    def break_rendering() -> None:
        monkeypatch.setattr(template_module, "render_to_string", fail_to_render)

    server = _InProcessServer(["/", break_rendering, "/", *asset_files])
    monkeypatch.setattr(preview_module, "make_server", server.make_server)

    with caplog.at_level(logging.ERROR, logger=_ADR_LOGGER):
        adr_serverless.preview_report(name=preview_template.name, port=8124, open_browser=False)

    assert [response.status for response in server.responses] == [
        "200 OK",
        "500 Internal Server Error",
        "200 OK",
        "200 OK",
    ]
    failures = [record for record in caplog.records if record.name == _ADR_LOGGER]
    assert [record.levelno for record in failures] == [logging.ERROR]
    assert preview_template.name in failures[0].getMessage()
    assert failures[0].exc_info is not None


@pytest.mark.ado_test
@pytest.mark.parametrize(
    ("server_options", "adr_settings", "error"),
    [
        ({"host": ""}, {}, "'host' option"),
        ({"port": 0}, {}, "'port' option"),
        ({"port": 65536}, {}, "'port' option"),
        ({"port": True}, {}, "'port' option"),
        ({"port": "8000"}, {}, "'port' option"),
        ({}, {"_static_url": "static/"}, "'static_url' option must start and end"),
        ({}, {"_media_url": "/media/?version=2/"}, "'media_url' option must be a local URL"),
        ({}, {"_media_url": "/media/#top/"}, "'media_url' option must be a local URL"),
        ({}, {"_static_url": "/static\\files/"}, "'static_url' option must be a local URL"),
        ({}, {"_media_url": "/ansys{version}/"}, "'media_url' option and the '/ansys"),
    ],
)
def test_preview_report_rejects_invalid_options(
    adr_serverless: ADR,
    preview_template: Template,
    monkeypatch: pytest.MonkeyPatch,
    server_options: dict[str, str | int | bool],
    adr_settings: dict[str, str],
    error: str,
) -> None:
    """Invalid server options and asset URLs should fail before the preview binds a port.

    ``adr_settings`` replaces asset URLs that ADR was set up with; ``{version}`` stands for
    the installation's ADR version, whose 3D viewer files the preview serves.
    """
    for name, value in adr_settings.items():
        monkeypatch.setattr(
            adr_serverless, name, value.format(version=adr_serverless.ansys_version)
        )
    monkeypatch.setattr(preview_module, "make_server", _fail_if_a_server_starts)

    with pytest.raises(ImproperlyConfiguredError, match=error):
        adr_serverless.preview_report(
            name=preview_template.name, open_browser=False, **server_options
        )


@pytest.mark.ado_test
def test_preview_report_rejects_a_missing_media_directory(
    adr_serverless: ADR,
    preview_template: Template,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A media directory that no longer exists should fail before the preview binds."""
    monkeypatch.setattr(adr_serverless, "_media_directory", tmp_path / "deleted_media")
    monkeypatch.setattr(preview_module, "make_server", _fail_if_a_server_starts)

    with pytest.raises(InvalidPath, match="'media_directory' directory does not exist"):
        adr_serverless.preview_report(name=preview_template.name, open_browser=False)


@pytest.mark.ado_test
def test_preview_restores_the_url_configuration_of_a_django_project(
    adr_serverless: ADR, preview_template: Template, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Settings that a project set before the preview should have their values again after it."""
    monkeypatch.setattr(settings, "ROOT_URLCONF", "project.urls", raising=False)
    monkeypatch.setattr(settings, "ALLOWED_HOSTS", ["project.example"])
    server = _InProcessServer(["/"])
    monkeypatch.setattr(preview_module, "make_server", server.make_server)

    adr_serverless.preview_report(name=preview_template.name, port=8124, open_browser=False)

    assert server.responses[0].status == "200 OK"
    assert settings.ROOT_URLCONF == "project.urls"
    assert settings.ALLOWED_HOSTS == ["project.example"]


@pytest.mark.ado_test
def test_preview_report_raises_os_error_and_restores_settings_when_the_port_is_busy(
    adr_serverless: ADR, preview_template: Template, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A port that cannot be bound should raise ``OSError`` and leave Django as it was."""

    def bind_busy_port(*args: object, **kwargs: object) -> NoReturn:
        raise OSError(errno.EADDRINUSE, "Address already in use")

    monkeypatch.setattr(preview_module, "make_server", bind_busy_port)
    had_urlconf = hasattr(settings, "ROOT_URLCONF")
    allowed_hosts = list(settings.ALLOWED_HOSTS)

    with pytest.raises(OSError) as exc_info:
        adr_serverless.preview_report(name=preview_template.name, open_browser=False)

    assert exc_info.value.errno == errno.EADDRINUSE
    assert hasattr(settings, "ROOT_URLCONF") == had_urlconf
    assert settings.ALLOWED_HOSTS == allowed_hosts


@pytest.mark.ado_test
def test_preview_report_uses_the_default_address_and_opens_the_browser(
    adr_serverless: ADR,
    preview_template: Template,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """By default the preview listens on 127.0.0.1:8000 and opens that URL in a browser."""
    opened_urls: list[str] = []
    browser_opened = threading.Event()

    def open_new_tab(url: str) -> bool:
        opened_urls.append(url)
        browser_opened.set()
        return True

    def wait_for_the_browser() -> None:
        # The preview opens the browser from another thread while it serves.
        assert browser_opened.wait(timeout=10), "The preview did not open a browser."

    monkeypatch.setattr(webbrowser, "open_new_tab", open_new_tab)
    server = _InProcessServer([wait_for_the_browser])
    monkeypatch.setattr(preview_module, "make_server", server.make_server)

    with caplog.at_level(logging.INFO, logger=_ADR_LOGGER):
        adr_serverless.preview_report(name=preview_template.name)

    assert server.address == ("127.0.0.1", 8000)
    assert opened_urls == ["http://127.0.0.1:8000/"]
    messages = [record.getMessage() for record in caplog.records if record.name == _ADR_LOGGER]
    assert any("http://127.0.0.1:8000/" in message for message in messages)
    assert any("Stopped" in message for message in messages)


@pytest.mark.ado_test
def test_preview_report_in_headless_mode_opens_no_browser(
    adr_serverless: ADR, preview_template: Template, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With ``open_browser=False`` the preview should serve without opening a browser."""
    opened_urls: list[str] = []

    def open_new_tab(url: str) -> bool:
        opened_urls.append(url)
        return True

    monkeypatch.setattr(webbrowser, "open_new_tab", open_new_tab)
    server = _InProcessServer(["/"])
    monkeypatch.setattr(preview_module, "make_server", server.make_server)

    adr_serverless.preview_report(name=preview_template.name, port=8124, open_browser=False)

    assert server.responses[0].status == "200 OK"
    assert opened_urls == []


@pytest.mark.ado_test
def test_preview_report_rejects_a_missing_report_before_binding(
    adr_serverless: ADR, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A report that does not exist should fail with an ADR error before binding."""
    monkeypatch.setattr(preview_module, "make_server", _fail_if_a_server_starts)

    with caplog.at_level(logging.DEBUG, logger=_ADR_LOGGER):
        with pytest.raises(ADRException, match="Report preview setup failed") as exc_info:
            adr_serverless.preview_report(
                name=f"test_preview_missing_{uuid4().hex}", open_browser=False
            )

    # The ADR error does not chain the lookup error; the debug log keeps its trace.
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__suppress_context__ is True
    assert any(
        record.exc_info is not None for record in caplog.records if record.name == _ADR_LOGGER
    )
