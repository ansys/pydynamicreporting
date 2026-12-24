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

"""Local browser preview for one serverless ADR report."""

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from http import HTTPStatus
import logging
from pathlib import Path
import re
import socket
import sys
import threading
from types import ModuleType
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit
import webbrowser
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

from django.conf import settings
from django.core.wsgi import get_wsgi_application
from django.http import HttpRequest, HttpResponse, HttpResponseBase
from django.urls import clear_url_caches, path, re_path
from django.urls.resolvers import URLPattern
from django.views.static import serve

from ..constants import MAX_TCP_PORT, MIN_TCP_PORT
from ..exceptions import ADRException, ImproperlyConfiguredError, InvalidPath
from .html_exporter import _wrap_html_document
from .template import Template

if TYPE_CHECKING:
    from .adr import ADR

# Page icon inside the collected static files. The product's own report page links the
# same file, so "/static/" serves it as "/static/favicon/favicon.ico".
_FAVICON_STATIC_PATH = "favicon/favicon.ico"

# A server bound to the IPv4 wildcard address listens on every interface, but a browser
# cannot open that address on Windows: connect() fails with WSAEADDRNOTAVAIL. The preview
# opens and logs the loopback address instead. Bandit reports the literal as a hardcoded
# bind address (B104), but it is only compared with the host that the caller chose.
_IPV4_WILDCARD_ADDRESS = "0.0.0.0"  # nosec B104
_IPV4_LOOPBACK_ADDRESS = "127.0.0.1"

# How long each read of a request line or header waits for data. The server handles one
# connection at a time, and browsers open connections in advance that may never carry a
# request. Without a limit, one such connection would hold up every other request until the
# browser closed it. The limit applies to each read, not to the whole request, so a client
# that keeps sending a few bytes at a time can still hold the server. The preview is a
# development server without that hardening, as its guide states.
_REQUEST_TIMEOUT_SECONDS = 1.0


def _validate_host(request: HttpRequest) -> None:
    """Reject a request whose ``Host`` header is not in ``ALLOWED_HOSTS``.

    Django checks ``ALLOWED_HOSTS`` only inside ``HttpRequest.get_host()``, and the ADR
    settings install no middleware that calls it. Without this call, a web page whose
    domain an attacker re-points at this machine (DNS rebinding) could read the report.
    ``get_host()`` raises ``DisallowedHost``, which Django answers with HTTP 400.
    """
    request.get_host()


def _serve_asset(request: HttpRequest, path: str, document_root: str) -> HttpResponseBase:
    """Serve one collected static or media file to an allowed host."""
    _validate_host(request)
    return serve(request, path, document_root=document_root)


def _prefixes_overlap(first: str, second: str) -> bool:
    """Return whether one URL prefix contains the other.

    For example, ``"/assets/"`` and ``"/assets/media/"`` overlap, because a request
    for ``/assets/media/a.png`` would match both routes.
    """
    return first.startswith(second) or second.startswith(first)


@contextmanager
def _server_settings(urlconf: ModuleType, allowed_hosts: list[str]) -> Iterator[None]:
    """Install the preview URL configuration for the lifetime of the server.

    On exit, both settings get their previous values back. ``ROOT_URLCONF`` is deleted
    again when it was not set before, as in the ADR serverless settings.
    """
    # Django's documentation advises against changing settings at runtime. The preview does
    # so because Django's WSGI handler reads ROOT_URLCONF on every request and get_host()
    # checks ALLOWED_HOSTS, while the ADR serverless settings define no URL configuration
    # and allow no host. Two parts rely on behavior that Django does not document:
    # - URLResolver accepts a module object as ROOT_URLCONF, which the documentation
    #   describes as an import path. If a Django release stopped accepting one, every
    #   preview request would fail.
    # - clear_url_caches(), which the django.urls reference omits, drops the resolver cached
    #   for the previous value. If it stopped doing so, each stopped preview would stay in
    #   memory through its cached resolver.
    # Django's own override_settings() clears the same caches when it changes ROOT_URLCONF.
    # pyproject.toml allows Django >=4.2.27,<6.0.0.
    had_urlconf = hasattr(settings, "ROOT_URLCONF")
    original_urlconf = getattr(settings, "ROOT_URLCONF", None)
    original_allowed_hosts = settings.ALLOWED_HOSTS
    settings.ROOT_URLCONF = urlconf
    settings.ALLOWED_HOSTS = allowed_hosts
    clear_url_caches()
    try:
        yield
    finally:
        if had_urlconf:
            settings.ROOT_URLCONF = original_urlconf
        else:
            del settings.ROOT_URLCONF
        settings.ALLOWED_HOSTS = original_allowed_hosts
        clear_url_caches()


class _PreviewWSGIServer(WSGIServer):
    """Single-threaded WSGI server that fails on a busy port and stops on Ctrl+C."""

    # On Windows, SO_REUSEADDR lets a second socket bind a port that another socket already
    # listens on, so a busy port would not raise OSError. Elsewhere, SO_REUSEADDR only allows
    # binding while an earlier socket on the port waits in TIME_WAIT, so a quick restart still
    # works. Windows allows that restart without the option.
    allow_reuse_address: bool = sys.platform != "win32"
    _interrupted: bool = False

    def server_bind(self) -> None:
        """Bind the server socket, with exclusive use of the address on Windows."""
        if sys.platform == "win32":
            # Without SO_EXCLUSIVEADDRUSE, Windows lets a socket on the wildcard address and
            # one on a specific address share a port. For example, a preview on 0.0.0.0:8000
            # could start while another server listens on 127.0.0.1:8000, and that server
            # would keep receiving the local requests. With the option, when the preview and
            # another IPv4 socket would share the port on the same address, or on the
            # wildcard address and a specific address, whichever binds second fails with
            # OSError. The exception is a preview on a specific address, such as 127.0.0.1,
            # with another program's socket on 0.0.0.0 that does not set the option: they
            # share the port in either order, and that program receives the requests sent to
            # the machine's other addresses ("Using SO_REUSEADDR and SO_EXCLUSIVEADDRUSE",
            # Microsoft Learn). The preview listens on IPv4 only, so another program's IPv6
            # socket on the port binds in either order when it is IPv6-only, or dual-stack
            # without the option, as `python -m http.server` creates. That program receives
            # the requests sent to ::1, including localhost requests that resolve there, and
            # a dual-stack socket also receives IPv4 requests to addresses that the preview
            # does not listen on.
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def set_app(self, application: WSGIApplication) -> None:
        """Install the application, recording a Ctrl+C that arrives during a request."""

        def run_application(
            environ: WSGIEnvironment, start_response: StartResponse
        ) -> Iterable[bytes]:
            try:
                return application(environ, start_response)
            except KeyboardInterrupt:
                # wsgiref's handler catches every exception, KeyboardInterrupt included,
                # prints a traceback, and keeps serving. Answer this request instead and
                # let service_actions() stop the server after it. Answer with a Django
                # response so that the request ends like every other one: the server
                # closes the response after sending it, closing it sends Django's
                # request_finished signal, and on that signal Django resets the URL
                # configuration its handler set on this thread. A plain list would leave
                # the preview's URL configuration, and through it the stopped server, on
                # the calling thread. Django does not document this reset; if a release
                # dropped it, only that leftover would return.
                self._interrupted = True
                response = HttpResponse(
                    "The report preview is stopping.",
                    content_type="text/plain; charset=utf-8",
                    status=HTTPStatus.SERVICE_UNAVAILABLE,
                )
                start_response(
                    f"{response.status_code} {response.reason_phrase}",
                    list(response.items()),
                    sys.exc_info(),
                )
                return response

        super().set_app(run_application)

    def service_actions(self) -> None:
        """Stop ``serve_forever()`` after a request that Ctrl+C interrupted."""
        if self._interrupted:
            raise KeyboardInterrupt


class _PreviewRequestHandler(WSGIRequestHandler):
    """Request handler that closes a connection when reading its request stalls."""

    def setup(self) -> None:
        """Limit how long each read of the request line and headers waits for data."""
        self.request.settimeout(_REQUEST_TIMEOUT_SECONDS)
        super().setup()

    def get_environ(self) -> WSGIEnvironment:
        """Clear the request timeout before the application runs."""
        # Building the environment needs the request line and headers, so they have
        # arrived. Without a timeout, a large report or file can take as long as the client
        # needs to receive it.
        self.request.settimeout(None)
        return super().get_environ()

    def handle(self) -> None:
        """Handle one request, or close the connection if reading the request stalls."""
        try:
            super().handle()
        except TimeoutError:
            # A read of the request line or a header got no data in time, for example on a
            # connection that a browser opened in advance. The server then closes the
            # connection without a response and moves on without printing a traceback.
            pass


class _ReportPreviewServer:
    """Serve one report preview and its collected static and media files."""

    _render_report: Callable[[], str]
    _static_directory: Path
    _media_directory: Path
    _static_url: str
    _media_url: str
    _ansys_url: str
    _ansys_directory: Path
    _host: str
    _port: int
    _logger: logging.Logger

    def __init__(
        self,
        *,
        render_report: Callable[[], str],
        static_directory: Path,
        media_directory: Path,
        static_url: str,
        media_url: str,
        ansys_version: int,
        host: str,
        port: int,
        logger: logging.Logger,
    ) -> None:
        self._render_report = render_report
        self._static_directory = self._require_directory(
            static_directory, option="static_directory"
        )
        self._media_directory = self._require_directory(media_directory, option="media_directory")
        self._static_url = self._validate_asset_url(static_url, option="static_url")
        self._media_url = self._validate_asset_url(media_url, option="media_url")
        # ADR's 3D viewer requests some collected files from the site root instead of from
        # static_url. For version 261 it requests "/ansys261/nexus/images/back.png", which
        # the collected "ansys261" folder of static_directory provides.
        self._ansys_url = f"/ansys{ansys_version}/"
        self._ansys_directory = self._static_directory / f"ansys{ansys_version}"
        if _prefixes_overlap(self._static_url, self._media_url):
            raise ImproperlyConfiguredError(
                "The 'static_url' and 'media_url' options must use non-overlapping URL prefixes."
            )
        for option, url in (("static_url", self._static_url), ("media_url", self._media_url)):
            if _prefixes_overlap(url, self._ansys_url):
                raise ImproperlyConfiguredError(
                    f"The '{option}' option and the '{self._ansys_url}' URL of the ADR "
                    "3D viewer must use non-overlapping URL prefixes."
                )
        if not isinstance(host, str) or not host:
            raise ImproperlyConfiguredError("The 'host' option must be a non-empty string.")
        if (
            isinstance(port, bool)
            or not isinstance(port, int)
            or not MIN_TCP_PORT <= port <= MAX_TCP_PORT
        ):
            raise ImproperlyConfiguredError(
                f"The 'port' option must be an integer between {MIN_TCP_PORT} and {MAX_TCP_PORT}."
            )

        self._host = host
        self._port = port
        self._logger = logger

    @staticmethod
    def _require_directory(directory: Path, *, option: str) -> Path:
        """Return an existing asset directory or raise an ADR path error."""
        directory = Path(directory)
        if not directory.is_dir():
            raise InvalidPath(extra_detail=f"The '{option}' directory does not exist: {directory}")
        return directory

    @staticmethod
    def _validate_asset_url(url: str, *, option: str) -> str:
        """Validate a non-root, relative URL prefix used by an asset route."""
        if not isinstance(url, str) or not url.startswith("/") or not url.endswith("/"):
            raise ImproperlyConfiguredError(
                f"The '{option}' option must start and end with a forward slash."
            )
        if url == "/":
            raise ImproperlyConfiguredError(
                f"The '{option}' option cannot use the report preview's root URL."
            )
        parsed_url = urlsplit(url)
        if parsed_url.netloc or parsed_url.query or parsed_url.fragment or "\\" in url:
            raise ImproperlyConfiguredError(
                f"The '{option}' option must be a local URL path without a host, query, or fragment."
            )
        return url

    def _report_view(self, request: HttpRequest) -> HttpResponse:
        """Render the selected report again for each page request."""
        _validate_host(request)
        # The report renders as a fragment without a doctype. Wrap it in the same document
        # shell as HTML export so browsers use standards mode; light mode matches the default
        # of ADR's export methods. The product template starts the fragment with a UTF-8 byte
        # order mark. A browser drops that mark at the start of a document, but inside <body>
        # it adds an empty line above the report, so '\ufeff<div class="body-content m-1">'
        # becomes '<div class="body-content m-1">'.
        document = _wrap_html_document(
            self._render_report().removeprefix("\ufeff"),
            dark_mode=False,
            favicon_url=f"{self._static_url}{_FAVICON_STATIC_PATH}",
        )
        # Django's default content type, "text/html; charset=utf-8", declares the encoding.
        return HttpResponse(document)

    @staticmethod
    def _asset_route(url: str, directory: Path) -> URLPattern:
        r"""Create a development-only route for one collected asset directory.

        The URL prefix becomes an escaped regular expression whose ``path`` group holds the
        file path. For example, ``"/collected.assets/"`` becomes
        ``^collected\.assets/(?P<path>.*)$``, and the request ``/collected.assets/css/site.css``
        serves ``css/site.css`` from ``directory``.

        Django's ``django.conf.urls.static.static()`` builds the same route, but it returns no
        route when ``DEBUG`` is ``False``, which is the default of the ADR settings.
        """
        route = re.escape(url.lstrip("/"))
        return re_path(
            rf"^{route}(?P<path>.*)$",
            _serve_asset,
            {"document_root": str(directory)},
        )

    def _build_urlconf(self) -> ModuleType:
        """Build an isolated URL configuration for the report preview."""
        urlconf = ModuleType("ansys.dynamicreporting.core.serverless.preview_urlconf")
        urlconf.urlpatterns = [
            path("", self._report_view),
            self._asset_route(self._static_url, self._static_directory),
            self._asset_route(self._media_url, self._media_directory),
            self._asset_route(self._ansys_url, self._ansys_directory),
        ]
        return urlconf

    def _open_browser(self, url: str) -> None:
        """Open the report preview in a new browser tab, or log its URL if none opens."""
        message = "Could not open a web browser. Open %s to view the serverless ADR report."
        try:
            opened = webbrowser.open_new_tab(url)
        except (OSError, webbrowser.Error):
            # Most browser launchers return False on failure, but on Linux a browser
            # command that cannot start can raise from subprocess instead. Log the trace for
            # debugging and the URL, then re-raise so that the thread's exception hook
            # prints the error on standard error even when ADR logging is not configured,
            # as by default.
            self._logger.debug("Opening a web browser failed.", exc_info=True)
            self._logger.warning(message, url)
            raise
        if not opened:
            self._logger.warning(message, url)

    def serve_forever(self, *, open_browser: bool) -> None:
        """Run the report preview until interrupted."""
        urlconf = self._build_urlconf()
        allowed_hosts = list(settings.ALLOWED_HOSTS)
        for host in (self._host, "localhost", _IPV4_LOOPBACK_ADDRESS, "[::1]"):
            if host not in allowed_hosts:
                allowed_hosts.append(host)

        with _server_settings(urlconf, allowed_hosts):
            application = get_wsgi_application()
            with make_server(
                self._host,
                self._port,
                application,
                server_class=_PreviewWSGIServer,
                handler_class=_PreviewRequestHandler,
            ) as httpd:
                browser_host = (
                    _IPV4_LOOPBACK_ADDRESS if self._host == _IPV4_WILDCARD_ADDRESS else self._host
                )
                # For example "http://127.0.0.1:8000/".
                url = f"http://{browser_host}:{httpd.server_port}/"
                # For example " (listening on 0.0.0.0:8000)" when the URL uses another address.
                listening = (
                    ""
                    if browser_host == self._host
                    else f" (listening on {self._host}:{httpd.server_port})"
                )
                self._logger.info(
                    "Previewing the serverless ADR report at %s%s. Press Ctrl+C to stop.",
                    url,
                    listening,
                )
                if open_browser:
                    # On Linux without a display, webbrowser picks a console browser and
                    # waits until the user closes it. That browser loads the report from
                    # this server, so open it from another thread while the server runs. A
                    # daemon thread does not keep Python running after the preview stops.
                    threading.Thread(target=self._open_browser, args=(url,), daemon=True).start()
                try:
                    # Keep report renders serialized because the bundled template engine
                    # maintains process-wide render context.
                    httpd.serve_forever()
                except KeyboardInterrupt:
                    self._logger.info("Stopped the serverless ADR report preview.")


def _preview_report(
    adr: "ADR",
    *,
    host: str,
    port: int,
    open_browser: bool,
    context: dict | None,
    item_filter: str,
    embed_scene_data: bool,
    **kwargs: Any,
) -> None:
    """Run a local browser preview for a report from an ADR instance.

    ``ADR.preview_report`` documents the options and passes all of them, so this
    function declares no defaults of its own.
    """
    adr.ensure_setup()
    if not kwargs:
        raise ADRException("At least one keyword argument must be provided to fetch the report.")
    if adr._static_directory is None:
        raise ImproperlyConfiguredError(
            "The 'static_directory' must be configured to preview a report."
        )

    try:
        Template.get(**kwargs)
    except Exception as e:
        # The lookup can fail inside Django, for example on a database error. Keep that
        # exception out of the error callers receive and record its trace for debugging.
        adr._logger.debug("Report preview setup failed for %s.", kwargs, exc_info=True)
        raise ADRException(f"Report preview setup failed: {e}") from None

    def render_report() -> str:
        # ADR.render_report() looks the report up again on every call, so a page refresh
        # shows saved changes. It renders with ADR's own request, which is None unless ADR
        # is embedded in a web server. Passing the preview's HTTP request instead would make
        # the product templates link items through ADR server routes that the preview lacks.
        try:
            return adr.render_report(
                context=context,
                item_filter=item_filter,
                embed_scene_data=embed_scene_data,
                **kwargs,
            )
        except ADRException:
            # Django answers with a generic 500 page and, with DEBUG off, prints nothing,
            # so this record is the only place that names the report and the cause.
            adr._logger.error("Report preview rendering failed for %s.", kwargs, exc_info=True)
            raise

    server = _ReportPreviewServer(
        render_report=render_report,
        static_directory=adr._static_directory,
        media_directory=adr._media_directory,
        static_url=adr._static_url,
        media_url=adr._media_url,
        ansys_version=adr.ansys_version,
        host=host,
        port=port,
        logger=adr._logger,
    )
    server.serve_forever(open_browser=open_browser)
