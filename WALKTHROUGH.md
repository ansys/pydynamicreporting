# WALKTHROUGH — `feat/server-browser-pdf-export-clean`

A beginner-oriented, line-by-line tour of the **final** code on this branch (HEAD `41a1ab32b`). You should be able to review the work — and write the PR description — **without opening the source files**. Read top to bottom; each block shows the actual final code with the plain-English meaning directly beneath each line.

> **Refreshed 2026-07-03 to the final code.** Earlier drafts of this doc described interim states (an install-hint message; suppressing exception causes with `from None`) that were later changed. Those are gone from the body below — this walkthrough shows only what the code does *now*. A short "how we got here" history is in the last section for context.
>
> *Supersedes an earlier walkthrough of `4d0e70b94d` (2026-06-18) that previously lived at the repo root and described pre-refactor code — the old class names (`_PlaywrightReportURLPDFRenderer`), the `exec_basis` variable, the install-hint message, and `raise … from None`. All of those are stale; the blocks below show the final `41a1ab32b` code.*
>
> **Update (2026-07-06, Round 4) — read every `self._logger.error(exc_info=True)` below as `self._logger.debug(exc_info=True)`.** The failure traces were briefly logged at **error** level to work around a `get_logger()` bug (it configured the shared **root** logger and clamped it to `ERROR`, so `.debug()` never surfaced). That call-site workaround was **reverted** (`e9f0e0841`: the six browser-PDF handlers went `.error` → `.debug`, keeping `from exc`), and the **root cause is fixed in [PR #575](https://github.com/ansys/pydynamicreporting/pull/575)** (named package logger `ansys.dynamicreporting.core`, never touch root, never force a level, quiet-by-default). Once #575 lands, the `.debug` traces surface whenever a caller enables debug logging. The exception contract (ADR-owned type, library-free message, chained `from exc` cause) is unchanged.

### The feature in three sentences
ADR can already make a PDF two ways: a legacy server-side PDF, and a "browser-fidelity" PDF where a **headless browser** renders the report and prints it (so charts/equations look exactly like the web view). That browser renderer already existed for **serverless** mode (it builds a local `file://` copy first). **This branch adds browser-fidelity PDF for the *remote service* mode** — where a live ADR web server already exists, so the browser opens the live report URL directly — and refactors the renderer into a shared, cleanly-layered class hierarchy that both modes reuse.

### The renderer class hierarchy
```
_BasePlaywrightPDFRenderer(ABC)         # the whole render pipeline; 3 abstract "seam" methods
   ├─ _OfflinePlaywrightPDFRenderer     # opens a local file:// bundle (serverless mode)
   └─ _ReportURLPlaywrightPDFRenderer   # opens a live report URL    (remote mode)  ← the new feature
```
- All three classes start with `_` → **internal**; users never touch them directly.
- The base is **abstract** (`ABC`): it can't be instantiated on its own; the two children fill in three swappable steps.
- **Both** children use the **product-packed** browser binary shipped inside the local Ansys install (not a user-installed browser).

### How the pieces connect (remote path)
```
user code
  └─ Report.export_browser_pdf(...)                 # adr_report.py  (NEW public method)
       └─ Server.export_report_as_browser_pdf(...)  # report_remote_server.py (NEW)
            ├─ Server._get_browser_auth_cookies()   # logs in, converts cookies (NEW)
            │     ├─ report_utils.authenticate_web_session()  # NEW (extracted login)
            │     └─ Server._build_playwright_cookie()         # NEW (requests → browser cookie)
            └─ _ReportURLPlaywrightPDFRenderer(...).render_pdf()  # pdf_renderer.py (NEW class)
                  └─ inherits the whole render pipeline from _BasePlaywrightPDFRenderer
```
(Serverless path: `ADR.export_report_as_browser_pdf` → `_render_template_as_browser_pdf` → `_OfflinePlaywrightPDFRenderer(...).render_pdf()`.)

### The one contract to understand first: how failures are surfaced
Every browser-PDF failure follows **one** shape. Learn it once and the rest of the error handling reads instantly:
```python
except Exception as exc:                                          # something failed (browser, staging, write…)
    self._logger.error("Browser PDF rendering failed.", exc_info=True)  # log the full trace (error level)
    raise ADRException("Browser PDF rendering failed.") from exc   # ADR-owned type, clean message, CHAINED cause
```
- **Raised type is ADR-owned** (`ADRException` / `ImproperlyConfiguredError`) — callers `except ADRException`, never Playwright or Django.
- **Message is clean** — it names no library ("Browser PDF rendering failed.", not the raw driver text).
- **`from exc` chains the cause** — the underlying Playwright/Django/OS exception is preserved as `__cause__` and shown in the traceback ("… was the direct cause of the following exception …"), so failures are *actionable* for whoever is debugging.
- **Also logged** at error level with the full traceback.

> This "clean type + clean message + chained cause + logged trace" is the **final** decision (commit `41a1ab32b`). It replaced an interim approach that *hid* the cause with `from None`; the maintainer reversed that to keep tracebacks actionable.

### Terminology cheat-sheet
*headless browser* = a real browser with no window; *Playwright* = the Python library driving it; *context* = an isolated browser session (own cookies/cache); *ABC* = a class you can't instantiate directly; *seam / template method* = a small overridable step in a fixed recipe; *FOUC* = the brief unstyled flicker before components load; *cookie jar* = where `requests` stores cookies after login; *chained cause* (`raise X from Y`) = attaching the original error `Y` to the new error `X` so a traceback shows both.

---

## 1. `utils/pdf_renderer.py` — the renderer hierarchy

**What this file does:** Drives a headless browser to render an ADR report and print it to PDF. It launches the browser, waits for the report to finish rendering (charts, fonts, images…), measures the content width, then calls the browser's "print to PDF." The file **moved** here from `serverless/` so both serverless and remote code can share it.

### 1a. The abstract base — `_BasePlaywrightPDFRenderer(ABC)`
```python
class _BasePlaywrightPDFRenderer(ABC):
    """Shared Playwright browser-to-PDF render pipeline for ADR reports. ..."""
    def __init__(self, *, landscape=False, margins=None, render_timeout=_DEFAULT_RENDER_TIMEOUT,
                 ansys_installation=None, ansys_version=None, logger=None) -> None:
        self._landscape = landscape
        self._margins = self._validate_margins(margins)
        self._render_timeout = self._validate_render_timeout(render_timeout)
        self._ansys_installation = None if ansys_installation is None else Path(ansys_installation).expanduser()
        self._ansys_version = ansys_version
        self._logger = logger or get_logger()
```
- `class _BasePlaywrightPDFRenderer(ABC):` — abstract base; can't be built directly (`ABC` + the abstract methods below). Owns everything common to both render modes.
- `def __init__(self, *, landscape=…, margins=…, render_timeout=…, ansys_installation=…, ansys_version=…, logger=…):` — options common to both modes. Note there is **no `html_dir`** here — that's offline-only and lives in the offline child. `*` makes everything keyword-only.
- `self._margins = self._validate_margins(margins)` / `self._render_timeout = self._validate_render_timeout(render_timeout)` — validate page margins and the time budget up front.
- `self._ansys_installation = … Path(ansys_installation).expanduser()` — the local Ansys install **root**, normalized to an absolute path. This is how the renderer finds the **product-packed** browser binary.
- `self._ansys_version = ansys_version` — the version (e.g. `271`) used to build the binary path.
- `self._logger = logger or get_logger()` — a logger; falls back to the module accessor.

The base declares three **abstract seams** the children must implement:
```python
    @abstractmethod
    def _get_navigation_target(self) -> str: ...      # what URL does the browser open?
    @abstractmethod
    def _new_browser_context(self, browser): ...      # how is the browser session created?
    @abstractmethod
    def _prepare_context(self, context) -> None: ...  # how is the session finished (block net vs add cookies)?
```
- `@abstractmethod` (×3) — each raises `TypeError` on instantiation if a child forgets it. This is the formal "template method" contract: the recipe (`render_pdf`) is fixed; only these three steps vary.

### 1b. The render pipeline — `render_pdf()`
```python
        navigation_target = self._get_navigation_target()       # ask the child: which URL?
        browser_phase_deadline = monotonic() + self._render_timeout   # one shared clock for the whole browser phase
        current_timeout_phase = "browser launch"
        try:
            with self._playwright_browser_binary_env(), sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True, timeout=…)   # start the browser
                context = None
                try:
                    context = self._new_browser_context(browser)  # child builds the session (offline vs online)
                    self._prepare_context(context)                # child finishes it (block net vs seed cookies)
                    page = context.new_page()
                    page.goto(navigation_target, wait_until="load", timeout=…)   # open the report
                    page.emulate_media(media="screen")            # print the *screen* view, not print CSS
                    self._apply_pdf_capture_styles(page)          # inject capture-only CSS overrides
                    self._wait_for_render_ready(page, deadline=browser_phase_deadline)  # wait for readiness signals
                    pdf_width = self._compute_pdf_width(page)     # measure content width
                    pdf_bytes = page.pdf(width=…, height=…, landscape=…, margin=…, print_background=True)
                    return pdf_bytes
                finally:
                    # cleanup that must never mask the real result (see 1c)
                    ...
```
- `navigation_target = self._get_navigation_target()` — the child decides the URL (a local `file://` for offline, the live URL for remote).
- `browser_phase_deadline = monotonic() + self._render_timeout` — **one** monotonic deadline for the entire browser phase; every later step spends from it (converted to ms just-in-time). This is why there are **no sleeps** — timing is deadline-based.
- `with self._playwright_browser_binary_env(), sync_playwright() as playwright:` — point Playwright at the **product-packed** browser (1e) for the duration, then start Playwright.
- `browser = playwright.chromium.launch(headless=True, timeout=…)` — launch the browser within the budget.
- `context = self._new_browser_context(browser)` / `self._prepare_context(context)` — the two swappable session steps.
- `page.goto(navigation_target, wait_until="load", …)` — open the report and wait for the `load` event.
- `page.emulate_media(media="screen")` — force **screen** media so the PDF matches the on-screen ADR layout (not print CSS).
- `self._apply_pdf_capture_styles(page)` — inject CSS that keeps browser-rendered items intact across page breaks.
- `self._wait_for_render_ready(page, deadline=…)` — wait for product-owned readiness signals (FOUC gate, fonts, MathJax, Plotly `loaded` + hidden loader, images, videos, double-rAF).
- `pdf_width = self._compute_pdf_width(page)` — measure the widest rendered content (1d) so wide legends aren't clipped.
- `pdf_bytes = page.pdf(...)` — generate the paged PDF at the measured width. `print_background=True` keeps colors.

### 1c. Cleanup that can't hide the result (the `finally`)
```python
                finally:
                    if context is not None:
                        try:
                            context.close()
                        except Exception:
                            self._logger.debug("Failed to close Playwright browser context.", exc_info=True)
                    try:
                        browser.close()
                    except Exception:
                        self._logger.debug("Failed to close Playwright browser.", exc_info=True)
```
- `if context is not None: try: context.close()` — close the context, but…
- `except Exception: self._logger.debug(...)` — if closing **fails**, log at **debug** and swallow it. Before this guard, a close error raised out of `finally` and would **replace** the real result (the PDF bytes *or* the original error). Now the real outcome always wins; a close hiccup is only a quiet debug note. (This applies main's `#573` principle.) Note these cleanup logs stay at **debug** — they're best-effort teardown, deliberately quieter than the failure handlers.

### 1d. The failure handlers (the contract from the intro, in place)
```python
        except ADRException:
            raise
        except PlaywrightTimeoutError as exc:
            # Keep Playwright's own timeout wording out of the caller-facing error while preserving
            # the original timeout as the chained cause for debugging.
            self._logger.error("Browser PDF render timed out during %s.", current_timeout_phase, exc_info=True)
            raise ADRException(
                f"Browser PDF rendering failed: {current_timeout_phase} timed out after "
                f"{self._render_timeout:.1f}s"
            ) from exc
        except Exception as exc:
            # Keep the caller-facing error ADR-owned while preserving the original browser/driver
            # failure as the chained cause for debugging.
            self._logger.error("Browser PDF rendering failed.", exc_info=True)
            raise ADRException("Browser PDF rendering failed.") from exc
```
- `except ADRException: raise` — our own errors (e.g. "packed binary missing") already have clean messages; pass them through untouched.
- `except PlaywrightTimeoutError as exc:` — a browser timeout. The message says which **phase** timed out (`current_timeout_phase` is ADR's own label like "page navigation" — no library text) and for how long; `self._logger.error(..., exc_info=True)` logs the full trace; `raise … from exc` **chains** the Playwright timeout as the cause. Caught before the generic clause because `TimeoutError` subclasses `Error`.
- `except Exception as exc:` — any other failure. Generic ADR message, error-logged trace, cause chained. The caller sees `ADRException("Browser PDF rendering failed.")` with the real exception attached as `__cause__`.

### 1e. Using the product-packed browser — `_playwright_browser_binary_env()`
```python
    @contextmanager
    def _playwright_browser_binary_env(self):
        # save + clear ambient overrides, then:
        browser_binary_dir = self._resolve_playwright_browser_binary()   # find the packed binary (or None)
        if browser_binary_dir is not None:
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(browser_binary_dir.path)   # point Playwright at it
        try:
            yield
        finally:
            ...  # restore the caller's original env
```
- `_resolve_playwright_browser_binary()` builds `<install>/apex<ver>/machines/<arch>/playwright-browsers`, validates the packaged layout (metadata JSON, single packaged dir, `INSTALLATION_COMPLETE` marker), and returns it — or raises a clean product `ADRException` if a supported line is missing its binary.
- `os.environ["PLAYWRIGHT_BROWSERS_PATH"] = …` — the documented Playwright way to select a browser cache; scoped to this render and restored in `finally`. This is what makes both paths use the **product-packed** browser rather than an ambient one.

### 1f. `_OfflinePlaywrightPDFRenderer` (serverless) — fills the seams for a local bundle
```python
    def __init__(self, html_dir, filename="index.html", *, …, ansys_installation=None, ansys_version=None, …):
        self._html_dir = None if html_dir is None else Path(html_dir).expanduser().resolve()
        self._filename = filename
        super().__init__(…, ansys_installation=ansys_installation, ansys_version=ansys_version, …)
    def _get_navigation_target(self):  return self._resolve_entrypoint_path().as_uri()   # local file:// URL
    def _new_browser_context(self, browser):  return browser.new_context(viewport=…, service_workers="block",
                                                    accept_downloads=False, offline=True)   # OFFLINE
    def _prepare_context(self, context):  self._block_external_requests(context)            # block all network
```
- Owns `html_dir`/`filename` and `_resolve_entrypoint_path` (finds `index.html`, rejects `..` traversal). Seam #1 returns a `file://` URI (`.as_uri()` is correct on Windows + Linux). Seam #2 builds an **offline** context. Seam #3 installs request filters — the staged bundle is self-contained, so nothing should touch the network.

### 1g. `_ReportURLPlaywrightPDFRenderer` (remote) — fills the seams for a live URL
```python
    def __init__(self, url, *, auth_cookies=None, …, ansys_installation=None, ansys_version=None, …):
        self._url = self._validate_url(url)                       # must be an absolute http(s) URL
        self._auth_cookies = [] if auth_cookies is None else list(auth_cookies)
        super().__init__(…, ansys_installation=ansys_installation, ansys_version=ansys_version, …)
    def _get_navigation_target(self):  return self._url           # the live report URL
    def _new_browser_context(self, browser):  return browser.new_context(viewport=…, service_workers="block",
                                                    accept_downloads=False)                 # ONLINE (no offline=True)
    def _prepare_context(self, context):
        if self._auth_cookies:
            context.add_cookies(self._auth_cookies)               # log the browser into the ADR web session
```
- `self._url = self._validate_url(url)` — reject anything that isn't an absolute `http(s)` URL.
- **Seam #2 omits `offline=True`** — the live path *must* reach the running ADR server for the report + assets. Its docstring notes this also permits egress to any host the report references, but the seeded cookies stay domain-scoped by the browser, so they only return to the ADR service.
- **Seam #3 seeds the login cookies** via `context.add_cookies(...)` instead of blocking the network — that's how the headless browser is recognized as the authenticated user.
- Accepts `ansys_installation`/`ansys_version` and forwards them to the base, so the remote render also uses the **product-packed** browser.

---

## 2. `utils/report_utils.py` — login flow extracted

**What changed:** the Django *web login* steps were pulled out of `run_web_request` into a reusable `authenticate_web_session`, so the browser-PDF cookie code can log in and reuse the same cookies. `run_web_request`'s public behavior is unchanged.

```python
def run_web_request(method, server, relative_url, data=None, headers=None, stream=False):
    session = authenticate_web_session(server)      # do the login; get a logged-in session or None
    response = None
    if session is not None:                         # only send when authenticated (old code crashed if no creds)
        resource_url = server.build_request_url(relative_url)
        req = requests.Request(method, resource_url, data=data, headers=headers)
        prepped_req = session.prepare_request(req)
        response = session.send(prepped_req, stream=stream)   # ride the login cookies
    return response                                 # same return type as before: Response or None
```
- `session = authenticate_web_session(server)` — delegate login to the new helper.
- `if session is not None:` — the key robustness win: the old code blindly unpacked credentials and crashed if none were set; now it returns `None` gracefully (the one caller, `get_file`, already handles `None`).

```python
def authenticate_web_session(server):
    credentials = server.get_auth()                 # (username, password) as bytes, or None
    if credentials is None:
        return None                                 # no creds → unauthenticated, don't crash
    username, passwd = credentials
    login_url = server.build_request_url("/login/")
    session = server._http_session                  # reuse the shared session (cookies persist)
    # … fetch CSRF token, POST username/password/csrf/next …
    if login_response.status_code == requests.codes.ok:
        return session                              # logged in → hand back the session
    return None                                     # login failed → signal "no session"
```
- `credentials = server.get_auth()` then `if credentials is None: return None` — bail cleanly when unauthenticated (avoids the old tuple-unpack crash).
- `return session` on HTTP 200 — the now-logged-in session for the caller to reuse.

---

## 3. `utils/report_remote_server.py` — the remote entry point + cookie bridge

### 3a. New imports
```python
from http.cookiejar import Cookie          # type of items in requests' cookie jar (for the converter)
from ..exceptions import ADRException       # project error type
```

### 3b. `export_report_as_html` split
The old body moved into a private `_download_report_as_html_bundle(...)`; the public `export_report_as_html` stays a thin wrapper that sets `query["print"]="html"` and delegates. **Same public behavior.**

### 3c. `_get_browser_auth_cookies()` — log in and collect cookies
```python
    def _get_browser_auth_cookies(self) -> list[dict[str, object]]:
        if self.get_auth() is None:
            return []                                   # anonymous server → no cookies, no login attempt
        session = report_utils.authenticate_web_session(self)
        if session is None:
            raise ADRException("Unable to authenticate the browser PDF web session for report export.")
        base_url = self.get_URL()
        cookies: list[dict[str, object]] = []
        for cookie in session.cookies:                  # each requests Cookie (csrftoken, sessionid, …)
            cookies.append(self._build_playwright_cookie(cookie, base_url=base_url))
        return cookies
```
- `if self.get_auth() is None: return []` — anonymous: open the report with no login.
- `session = …authenticate_web_session(self)` / `if session is None: raise ADRException(...)` — log in; fail clearly if login fails (don't silently render unauthenticated).
- The loop converts every `requests` cookie into the browser's cookie format via `_build_playwright_cookie`.

### 3d. `_build_playwright_cookie()` — translate one cookie
```python
        playwright_cookie: dict[str, object] = {
            "name": cookie.name,
            "value": cookie.value if cookie.value is not None else "",   # value-less cookie → "" (browser needs a str)
            "secure": bool(cookie.secure),
        }
        if cookie.domain:
            playwright_cookie["domain"] = cookie.domain
            playwright_cookie["path"] = cookie.path or "/"     # preferred: keep server-issued scope
        elif base_url:
            playwright_cookie["url"] = base_url                # fallback: scope to the server URL
        else:
            raise ADRException(f"Browser PDF authentication cookie is missing a domain and base URL: {cookie.name!r}")
        if cookie.expires is not None:
            playwright_cookie["expires"] = float(cookie.expires)
        if cookie.has_nonstandard_attr("HttpOnly") or cookie.has_nonstandard_attr("httponly"):
            playwright_cookie["httpOnly"] = True               # presence-based flag, via the PUBLIC accessor
        # … SameSite via has_nonstandard_attr/get_nonstandard_attr, only if in {Strict,Lax,None} …
        return playwright_cookie
```
- `"value": cookie.value if cookie.value is not None else ""` — a value-less cookie (`http.cookiejar` allows `None`) becomes `""`; the browser's cookie schema requires a string.
- `if cookie.domain: … domain+path elif base_url: … url else: raise` — the browser needs **either** `domain`+`path` **or** `url`; preserve the server-issued scope, fall back to the base URL, or fail clearly.
- `has_nonstandard_attr(...)` / `get_nonstandard_attr(...)` — the **public** `http.cookiejar` accessors for flags like `HttpOnly`/`SameSite` (no reaching into private storage); `SameSite` is only forwarded if it's one of the three values the browser accepts.

### 3e. `export_report_as_browser_pdf()` — the new public Server method (with install threading)
```python
    def export_report_as_browser_pdf(self, report_guid, file_name, query=None, item_filter=None, *,
                                     landscape=False, margins=None, render_timeout=30.0,
                                     ansys_installation=None, ansys_version=None):
        if not file_name:
            raise ADRException("A non-empty file_name must be provided for browser PDF export.")
        browser_query = dict(query or {})           # copy so print='pdf' can't pollute the caller's dict
        browser_query["print"] = "pdf"
        output_path = Path(os.path.abspath(file_name))
        try:
            from .pdf_renderer import _ReportURLPlaywrightPDFRenderer   # lazy: pay Playwright import only here
            report_url = self.build_url_with_query(report_guid, browser_query, item_filter)
            browser_auth_cookies = self._get_browser_auth_cookies()
            renderer = _ReportURLPlaywrightPDFRenderer(
                url=report_url, auth_cookies=browser_auth_cookies,
                landscape=landscape, margins=margins, render_timeout=render_timeout,
                ansys_installation=ansys_installation, ansys_version=ansys_version,   # ← packed-binary threading
                logger=logger,
            )
            pdf_bytes = renderer.render_pdf()
            output_path.write_bytes(pdf_bytes)
        except ADRException:
            raise
        except Exception as exc:
            # Keep the caller-facing error ADR-owned while preserving the underlying setup,
            # renderer, or write-path failure as the chained cause for debugging.
            logger.error("Browser PDF export failed.", exc_info=True)
            raise ADRException("Browser PDF export failed.") from exc
```
- `if not file_name: raise ADRException(...)` — reject an empty output path up front.
- `browser_query = dict(query or {})` then `["print"]="pdf"` — copy so the caller's reusable dict isn't mutated.
- `from .pdf_renderer import _ReportURLPlaywrightPDFRenderer` — **lazy import**; normal server use never pays the Playwright import cost.
- `ansys_installation=ansys_installation, ansys_version=ansys_version` — the install info threaded through so the renderer uses the **product-packed** browser. (These are keyword-only, additive params — BC-safe.)
- The `except` block is the standard contract: `except ADRException: raise` passes our clean errors through; the generic `except Exception as exc:` logs the trace and raises a clean `ADRException("Browser PDF export failed.")` **with the underlying failure chained** as the cause.

---

## 4. `adr_report.py` — the public `Report.export_browser_pdf`

**What this file does:** `Report` is the user-facing handle to one report on a connected `Service`.

### 4a. Signature + Examples docstring
```python
    def export_browser_pdf(self, file_name="", query_params=None, item_filter=None, *,
                           landscape=False, margins=None,
                           # Mirrors _BasePlaywrightPDFRenderer._DEFAULT_RENDER_TIMEOUT; kept as a literal so importing
                           # Report does not eagerly import the Playwright renderer module (and Playwright with it).
                           render_timeout=30.0) -> bool:
        """... Examples block in the sibling ``::`` style, using connect(url,username,password) + export_browser_pdf(..., landscape=True) ..."""
```
- `*,` — browser options are keyword-only (hard to misuse). `-> bool` — `True`/`False` like `export_pdf`/`export_html`.
- The comment on `render_timeout=30.0` documents why it's a literal (avoids forcing an eager Playwright import). The docstring has an `Examples` block matching the siblings and names **no** browser engine.

### 4b. Body — guards + forwarding
```python
        success = False
        if self.service is None:
            LOGGER.error("No connection to any report")   # module LOGGER (self.service is None → can't use its logger)
            return False
        if self.service.serverobj is None:
            self.service.logger.error("No connection to any server")
            return False
        try:
            if query_params is None:
                query_params = {}
            self.service.serverobj.export_report_as_browser_pdf(
                report_guid=self.report.guid, file_name=file_name, query=query_params,
                item_filter=item_filter, landscape=landscape, margins=margins, render_timeout=render_timeout,
                # Forward the connected service's local Ansys install so the remote render
                # uses the product-shipped browser binary.
                ansys_installation=self.service._ansys_installation,
                ansys_version=self.service._ansys_version,
            )
            success = True
        except Exception as e:
            self.service.logger.error(f"Can not export browser pdf report: {str(e)}")
        return success
```
- The two guards return `False` on a disconnected `Report`; the first uses the **module** `LOGGER` because `self.service` is `None` there (fixing a latent `AttributeError` in the sibling methods too).
- `ansys_installation=self.service._ansys_installation, ansys_version=self.service._ansys_version` — the **same install root/version** the service already knows and that `export_pdf` already forwards; this is what makes the remote render use the packed browser.
- `except Exception as e: … return success` — never raise to the user; log and return `False` (the standard "boolean status" pattern of the sibling exporters).

---

## 5. `serverless/adr.py` — offline path + the shared failure handlers

**What changed:** one import follows the renderer move, and the serverless browser-PDF failure handlers follow the same final contract.

### 5a. The offline renderer import
```python
            from ..utils.pdf_renderer import _OfflinePlaywrightPDFRenderer   # new home; still lazy
            renderer = _OfflinePlaywrightPDFRenderer(
                html_dir=tmp_path, landscape=landscape, margins=margins, render_timeout=render_timeout,
                ansys_installation=self._ansys_installation, ansys_version=self._ansys_version, logger=self._logger)
```
- Serverless builds the **offline** renderer against a staged temp bundle and passes its own install info — so serverless also uses the packed browser (it always did; the remote path was brought in line with it).

### 5b. Template-render failure (inside `_render_template_as_browser_pdf`)
```python
                except Exception as exc:
                    # Keep the caller-facing error ADR-owned while preserving the template-render
                    # failure as the chained cause for debugging.
                    self._logger.error("Browser PDF template rendering failed.", exc_info=True)
                    raise ADRException("Report rendering failed.") from exc
```
- If Django's `template.render()` fails, log the trace (error), raise a clean `ADRException("Report rendering failed.")`, and **chain** the render error as the cause. Same contract as the browser handlers.

### 5c. The serverless render wrapper
```python
        except ADRException:
            raise
        except Exception as exc:
            self._logger.error("Browser PDF rendering failed.", exc_info=True)
            raise ADRException("Browser PDF rendering failed.") from exc
        finally:
            self._cleanup_browser_pdf_scratch_root(scratch_root)
```
- Same shape again: pass ADR errors through; wrap everything else in a clean ADR error with the cause chained and the trace error-logged; always clean up the scratch dir.

### 5d. `ADR.get_database_config` — a classmethod, so it uses the module logger
```python
        except ImproperlyConfigured as exc:
            if raise_exception:
                # Surface a clean ADR setup error while preserving Django's exception as the
                # chained cause for debugging.
                # This is a classmethod, so use the module logger accessor, not ``self._logger``.
                get_logger().error("Django settings are not configured; ADR setup() has not run.", exc_info=True)
                raise ImproperlyConfiguredError(...) from exc
            return None
```
- When settings aren't configured (ADR not set up), raise the clean ADR-owned `ImproperlyConfiguredError`, **chain** Django's `ImproperlyConfigured` as the cause, and error-log the trace. Because `get_database_config` is a **classmethod**, there's no `self._logger` — it uses `get_logger()` (the module accessor), consistent with the rest of the module.

> **Why debug level (corrected 2026-07-06).** These failure traces are logged at **debug** level — the natural level for extra detail behind a clean, re-raised exception, since `from exc` already hands the caller the actionable cause. They were briefly bumped to *error* (`667da2a7f`) to force emission past a `get_logger()` bug that clamped the shared root logger to `ERROR` so `.debug(...)` never surfaced. That call-site workaround was **reverted** (`e9f0e0841`), and the bug is fixed at its source in **[PR #575](https://github.com/ansys/pydynamicreporting/pull/575)** (named package logger, no root clamp). Once #575 lands, these `.debug(...)` traces surface whenever a caller enables debug logging. The best-effort *cleanup* logs (1c) are debug too.

---

## 6. Tests — what each area proves (final state)

*(No tests were changed in this refresh; this summarizes what the current tests lock in.)*

- **`test_report.py`** — `Report.export_browser_pdf` forwards every option **including `ansys_installation`/`ansys_version`**, returns `True` on success and `False` on failure / no-service / no-serverobj.
- **`test_report_remote_server.py`** — the live-URL render forwards the right URL (`print=pdf`), converts `csrftoken`+`sessionid` cookies, seeds them, writes the bytes, doesn't stage an offline bundle, doesn't mutate the caller's query; empty filename raises; a value-less cookie → `""`; `_build_playwright_cookie` domain/base-url/raise paths; anonymous vs auth-fails cookie collection. **Failure tests now assert the chained cause** — e.g. `exc_info.value.__cause__` is the `RuntimeError("Simulated renderer failure")` or the write-path `OSError`.
- **`test_report_utils.py`** — the login choreography (CSRF GET then POST with `bytes` credentials) and `run_web_request` session/no-session behavior.
- **`test_pdf_renderer.py`** (Docker-gated → runs in CI) — navigation to the live URL, **online** context (no `offline`), abstract-base `TypeError`, install-metadata forwarding, `ceil`-to-1ms tiny timeout, product-binary resolution, unsupported-line/missing-binary product errors, and **chained-cause** assertions (`__cause__` is `PlaywrightTimeoutError` / `PlaywrightError("Executable doesn't exist")` / `RuntimeError("new context boom")`).
- **`test_adr.py`** (Docker-gated) — `get_database_config` before setup raises `ImproperlyConfiguredError` **with `__cause__` = Django's `ImproperlyConfigured`**; browser-PDF renderer/template failures raise `ADRException` **with the simulated cause chained**.

---

## 7. One-paragraph summary for a busy reviewer / PR description
This branch adds browser-fidelity PDF export for the remote ADR service by (1) moving the Playwright renderer into a shared `utils` module refactored into an **abstract base** (`_BasePlaywrightPDFRenderer`) with **two concrete children** — `_OfflinePlaywrightPDFRenderer` (local `file://` bundle) and the new `_ReportURLPlaywrightPDFRenderer` (live URL, online context, seeded login cookies) — and (2) wiring a clean public path `Report.export_browser_pdf → Server.export_report_as_browser_pdf → _ReportURLPlaywrightPDFRenderer`. Both paths thread the local Ansys install through so they render with the **product-packed** browser binary. The login flow is reused via a new `authenticate_web_session`, and a `requests → browser` cookie translator bridges the two libraries using only public, documented APIs. Every browser-PDF failure raises an **ADR-owned exception with a clean, library-free message**, **chains the underlying cause** so tracebacks stay actionable, and logs the trace at error level. Public docstrings name no browser engine. Everything is additive; the one refactored function keeps its contract and only improves a crash into a graceful `None`. Nothing breaks existing callers.

---

## 8. How we got here (review-loop history, for context only)
The final code is above; this is only so a reviewer understands the commit trail:
1. **Original review fixes** — Examples docstring, value-less cookie guard, network-posture doc, `render_timeout` comment, brittle-assertion/omnibus-test cleanups, RST-revert, `Optional` removal.
2. **Round 2** — thread the packed-binary install info through the remote path; rename `exec_basis` → `ansys_installation`; scrub "Playwright"/"Chromium" from public docstrings and product messages.
3. **Round 3** — merge `main` (`#573`/`#574`); guard the `finally` close calls; make the nav-timeout test CI-stable.
4. **Round 4/5** — clean up the serverless setup/template chains; then raise the failure traces from `.debug` to **`.error`** (proven necessary because `get_logger()` forces the logger to `ERROR`, so debug traces never emitted).
5. **Final reversal (`41a1ab32b`)** — **preserve exception causes**: `raise … from None` → `raise … from exc` everywhere, so the underlying Playwright/Django/OS exception is chained and visible in tracebacks (actionable), while the raised type and message stay ADR-owned and library-free. Tests switched from asserting `__suppress_context__` to asserting `__cause__`.
