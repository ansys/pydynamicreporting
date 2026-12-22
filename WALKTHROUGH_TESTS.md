# WALKTHROUGH — Tests only

**Branch:** `feat/server-browser-pdf-export-clean` · **HEAD:** `28b99312f` · **Base:** `main` @ `4d10b3578`
**Scope:** every **test** change this branch adds/modifies vs `main`. Source files are covered in the companion `WALKTHROUGH.md`; this document is *only* the tests, line by line, written so you can review them without opening the files.

Test diff (merge-base…HEAD):

| File | Δ | What changed |
|---|---|---|
| `tests/test_report.py` | +91 | 4 tests for the public `Report.export_browser_pdf`, using inline `monkeypatch`-based fakes (no helper factories) |
| `tests/test_report_remote_server.py` | +393 | 14 tests for `Server.export_report_as_browser_pdf`, cookie translation, web-session auth |
| `tests/serverless/test_pdf_renderer.py` | +344 | class rename churn + new renderer tests (offline/live/abstract-base) |
| `tests/serverless/test_adr.py` | ~81 | import-path swaps + chained-cause assertions + 1 new test |
| `tests/serverless/test_pdf_renderer_browser_binary.py` | ~12 | import-path + class rename swaps only |

---

## 0. Primer — the vocabulary these tests use

Read this once; every test below assumes it.

- **`pytest`** runs any function named `test_*`. An `assert` that is false fails the test.
- **`monkeypatch`** (a pytest fixture) temporarily replaces an attribute/function for the duration of one test, then restores it automatically. Used here to swap real Playwright/Django/network work for fakes.
- **`tmp_path`** (a pytest fixture) is a fresh temporary directory unique to each test — used for output files so tests never touch real locations.
- **`unittest.mock.Mock`** is a stand-in object that records how it was called (`.assert_called_once_with(...)`) and returns configurable values.
- **`SimpleNamespace(**kwargs)`** builds a throwaway object with the given attributes — a lightweight fake for `service`, `serverobj`, etc., without constructing the real heavyweight classes.
- **`@pytest.mark.ado_test` / `@pytest.mark.unit`** are *markers* — labels that let CI select a subset. They don't change behavior.
- **The renderer class hierarchy under test** (renamed on this branch):
  - `_BasePlaywrightPDFRenderer` — abstract base holding the shared render pipeline (cannot be instantiated).
  - `_OfflinePlaywrightPDFRenderer` — renders a local `file://` HTML bundle (serverless mode).
  - `_ReportURLPlaywrightPDFRenderer` — renders a live authenticated report URL (remote mode, the new feature).
  - All three are **underscore-private**; so is `_PlaywrightBrowserBinaryInfo` (product-browser metadata).

Two cross-cutting patterns you'll see repeatedly:

1. **Rename churn.** Every `PlaywrightPDFRenderer` → `_OfflinePlaywrightPDFRenderer` and `PlaywrightBrowserBinaryInfo` → `_PlaywrightBrowserBinaryInfo`, and imports move from `...serverless.pdf_renderer` to `...utils.pdf_renderer`. These are mechanical and explained once (§4/§5) rather than repeated per line.
2. **Exception contract.** Browser-PDF failures surface a clean, ADR-owned `ADRException` whose message names no library, **but** the original exception is preserved as the chained cause (`__cause__`). Many tests assert both halves: `match=` on the clean message *and* `isinstance(exc_info.value.__cause__, <OriginalError>)`.

---

## 1. `tests/test_report.py` — public `Report.export_browser_pdf`

### 1.1 New imports

```python
import logging
from types import SimpleNamespace
```
- **`import logging`** — only to hand each fake `service` a real logger object (`logging.getLogger(...)`), so code that does `self.service.logger.error(...)` has something valid to call.
- **`from types import SimpleNamespace`** — to fabricate `service` / `serverobj` / `report_obj` stand-ins without importing the real classes. `SimpleNamespace` is used only for these plain throwaway attribute holders; the callable seam on `serverobj` is attached separately via `monkeypatch` (see below) rather than baked in through constructor kwargs.

*(Revision note: the two `_make_report_for_browser_pdf_tests`/`_make_report_for_export_guard_tests` helper factories that originally lived here were removed in `28b99312f` — each test now builds its own `service`/`serverobj` inline and wires the fake method in with `monkeypatch.setattr(..., raising=False)`, matching the pattern already used for `Server` in `tests/test_report_remote_server.py`.)*

### 1.2 `test_export_browser_pdf_forwards_options` — the happy path

_Behavior locked in: every user option is forwarded to the server verbatim, plus the install metadata, and the call reports success._

```python
def test_export_browser_pdf_forwards_options(tmp_path, monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_export_report_as_browser_pdf(**kwargs):
        captured.update(kwargs)

    serverobj = SimpleNamespace()
    monkeypatch.setattr(
        serverobj, "export_report_as_browser_pdf", fake_export_report_as_browser_pdf, raising=False
    )
    service = SimpleNamespace(
        serverobj=serverobj,
        logger=logging.getLogger("test-report-browser-pdf"),
        # Forwarded as ansys_installation/ansys_version so the remote render uses the packed browser.
        _ansys_installation="/opt/ansys/v271",
        _ansys_version=271,
    )
    my_report = Report(
        service=service, report_name="My Top Report", report_obj=SimpleNamespace(guid="report-guid")
    )
```
- **`captured: dict = {}`** — a scratch dict the fake writes into so assertions can inspect what the server received.
- **`def fake_export_report_as_browser_pdf(**kwargs): captured.update(kwargs)`** — records *all* keyword arguments the production code passes, then returns `None` (i.e., no error → success).
- **`serverobj = SimpleNamespace()`** — a bare, attribute-less stand-in for the real `Server`.
- **`monkeypatch.setattr(serverobj, "export_report_as_browser_pdf", fake_..., raising=False)`** — attaches the fake method onto the bare object. `raising=False` is required here (and is the one difference from the `Server` tests): `monkeypatch.setattr` normally requires the target attribute to already exist, but a fresh `SimpleNamespace()` has none yet, so the check must be relaxed for this one call.
- **`_ansys_installation="/opt/ansys/v271"` / `_ansys_version=271`** — the install metadata the production code is expected to forward so the remote render uses the *product-packed* browser. Pinning them lets the test assert they are threaded through.
- **`my_report = Report(service=service, ...)`** — the real `Report` wrapping the fake service; `report_obj.guid` is what the code forwards as `report_guid`.

```python
    output_file = tmp_path / "browser-report.pdf"
    margins = {"top": "8mm", "right": "14mm", "bottom": "8mm", "left": "14mm"}
    success = my_report.export_browser_pdf(
        file_name=str(output_file),
        query_params={"colormode": "dark"},
        item_filter="A|i_tags|cont|dp=dp227;",
        landscape=True,
        margins=margins,
        render_timeout=12.5,
    )
```
- **`output_file = tmp_path / "browser-report.pdf"`** — a path inside the per-test temp dir.
- **`margins = {...}`** — a representative custom margin dict.
- **`success = my_report.export_browser_pdf(...)`** — the call under test, exercising every public keyword: `file_name`, `query_params`, `item_filter`, `landscape`, `margins`, `render_timeout`.

```python
    assert success is True
    assert captured["report_guid"] == "report-guid"
    assert captured["file_name"] == str(output_file)
    assert captured["query"] == {"colormode": "dark"}
    assert captured["item_filter"] == "A|i_tags|cont|dp=dp227;"
    assert captured["landscape"] is True
    assert captured["margins"] == margins
    assert captured["render_timeout"] == 12.5
    assert captured["ansys_installation"] == "/opt/ansys/v271"
    assert captured["ansys_version"] == 271
```
- **`assert success is True`** — no exception from the server ⇒ the wrapper returns `True`.
- **`captured["report_guid"] == "report-guid"`** — the report's guid was forwarded (note the public name `query_params` becomes the server's `query`, and `report_obj.guid` becomes `report_guid`).
- The remaining asserts verify each option arrived unchanged, **plus** `ansys_installation`/`ansys_version` — proving the packed-browser metadata is threaded through (the key remote-mode requirement).

### 1.3 `test_export_browser_pdf_returns_false_on_failure`

_Behavior: a server-side exception is swallowed into a `False` return, not propagated._

```python
def test_export_browser_pdf_returns_false_on_failure(tmp_path, monkeypatch) -> None:
    def fake_export_report_as_browser_pdf(**kwargs):
        raise RuntimeError("Simulated browser export failure")

    serverobj = SimpleNamespace()
    monkeypatch.setattr(
        serverobj, "export_report_as_browser_pdf", fake_export_report_as_browser_pdf, raising=False
    )
    service = SimpleNamespace(
        serverobj=serverobj,
        logger=logging.getLogger("test-report-browser-pdf"),
        _ansys_installation="/opt/ansys/v271",
        _ansys_version=271,
    )
    my_report = Report(
        service=service, report_name="My Top Report", report_obj=SimpleNamespace(guid="report-guid")
    )

    success = my_report.export_browser_pdf(file_name=str(tmp_path / "browser-report.pdf"))

    assert success is False
```
- **`raise RuntimeError(...)`** — the injected server method blows up.
- Same `SimpleNamespace()` + `monkeypatch.setattr(..., raising=False)` seam as §1.2, just with a raising fake instead of a recording one.
- **`assert success is False`** — the public method catches it and returns `False` (consistent with sibling `export_pdf`/`export_html`), so an interactive caller gets a boolean, not a traceback.

### 1.4 `test_export_browser_pdf_returns_false_without_service` & `..._without_serverobj`

_Behavior: the two "not connected" guards each return `False` instead of raising `AttributeError`._

```python
def test_export_browser_pdf_returns_false_without_service(tmp_path) -> None:
    my_report = Report(
        service=None, report_name="My Top Report", report_obj=SimpleNamespace(guid="report-guid")
    )

    success = my_report.export_browser_pdf(file_name=str(tmp_path / "browser-report.pdf"))

    assert success is False


def test_export_browser_pdf_returns_false_without_serverobj(tmp_path) -> None:
    service = SimpleNamespace(serverobj=None, logger=logging.getLogger("test-report-export-guards"))
    my_report = Report(
        service=service, report_name="My Top Report", report_obj=SimpleNamespace(guid="report-guid")
    )

    success = my_report.export_browser_pdf(file_name=str(tmp_path / "browser-report.pdf"))

    assert success is False
```
- **`service=None`** (first test) — hits the `if self.service is None:` guard. No fake/monkeypatch needed at all: there's no callable to inject, just a `None` to guard against.
- **`serverobj=None`** (second test) — service exists but isn't connected, hitting the `if self.service.serverobj is None:` guard. Built inline now (the old `_make_report_for_export_guard_tests(serverobj=None)` helper is gone); still no monkeypatch needed for the same reason.
- Both **`assert success is False`** — each guard returns cleanly. Two tests, not one, because they exercise two *different* branches (one behavior per test).

---

## 2. `tests/test_report_remote_server.py` — server-side remote export

### 2.1 New imports

```python
from unittest.mock import Mock
from ansys.dynamicreporting.core.exceptions import ADRException
```
- **`Mock`** — for the web-session auth tests, which fake the `requests` session's `.get`/`.post`.
- **`ADRException`** — the error type these tests expect the server to raise; used in `pytest.raises(ADRException, ...)`.

### 2.2 `test_export_html_sets_html_print_query` — regression guard on an existing method

_Behavior: `export_report_as_html` injects `print=html` into a **copy** of the query and forwards all args, without mutating the caller's dict._

```python
def test_export_html_sets_html_print_query(monkeypatch) -> None:
    server = r.Server()
    captured: dict[str, object] = {}

    def fake_download_report_as_html_bundle(report_guid, directory_name, query=None,
            item_filter=None, filename="index.html", no_inline_files=False, ansys_version=None):
        captured["report_guid"] = report_guid
        ...
        captured["ansys_version"] = ansys_version

    monkeypatch.setattr(server, "_download_report_as_html_bundle", fake_download_report_as_html_bundle)
```
- **`server = r.Server()`** — a real `Server`, but the download worker is about to be replaced.
- **`fake_download_report_as_html_bundle(...)`** — mirrors the private worker's signature and records every argument into `captured`.
- **`monkeypatch.setattr(server, "_download_report_as_html_bundle", fake_...)`** — swaps the real bundle-download for the recorder. *(Reviewer note: this couples the test to a private method name — see the brittleness notes in §6.)*

```python
    query = {"colormode": "dark"}
    server.export_report_as_html(report_guid="report-guid", directory_name="html-output",
        query=query, item_filter="A|i_tags|cont|dp=dp227;", filename="report.html",
        no_inline_files=True, ansys_version=252)

    assert captured["query"] == {"colormode": "dark", "print": "html"}
    ...
    assert query == {"colormode": "dark"}
```
- **`query = {"colormode": "dark"}`** — caller's dict, deliberately *without* `print`.
- **`server.export_report_as_html(...)`** — the call under test.
- **`assert captured["query"] == {"colormode": "dark", "print": "html"}`** — the worker received the query *with* `print=html` added.
- **`assert query == {"colormode": "dark"}`** — the final, most important line: the caller's original dict is **unchanged**, proving the method copied before mutating.

### 2.3 `test_export_browser_pdf_renders_live_report_url` — the flagship remote-path test

_Behavior: the remote export authenticates, builds the live URL with `print=pdf`, forwards the session cookies + options + install metadata to the live renderer, writes the returned bytes, never stages an offline bundle, and never mutates the caller's query._

```python
    from ansys.dynamicreporting.core.utils import pdf_renderer
    server = r.Server()
    server.set_URL("http://127.0.0.1:8000")
    server.set_username("example-user")
    server.set_password("example-password")
    captured: dict[str, object] = {}
```
- **`import ... pdf_renderer`** (local import) — so the test can monkeypatch the renderer class on that module.
- **`server.set_URL/username/password(...)`** — give the server a target and credentials (needed by the auth path).

```python
    def fake_build_url_with_query(report_guid, query, item_filter=None, rest_api=False):
        captured["report_guid"] = report_guid
        captured["query"] = query
        captured["item_filter"] = item_filter
        captured["rest_api"] = rest_api
        return "http://127.0.0.1:8000/reports/report_display/?view=report-guid&print=pdf"
```
- Fake URL builder: records what it was asked to build and returns a canned live URL. Lets the test assert the query carried `print=pdf` and that `rest_api=False` (a browser view, not an API call).

```python
    def fail_if_html_downloaded(**kwargs):
        raise AssertionError("Remote browser-PDF export should not stage an offline HTML bundle.")
```
- A tripwire: if the remote path *ever* calls the offline HTML-bundle download, the test fails loudly. This pins the architectural decision that remote mode renders the **live** URL, not a downloaded copy.

```python
    fake_session = requests.Session()
    fake_session.cookies.set_cookie(requests.cookies.create_cookie(
        name="csrftoken", value="csrf-token", domain="127.0.0.1", path="/",
        expires=1234567890, rest={"SameSite": "Lax"}))
    fake_session.cookies.set_cookie(requests.cookies.create_cookie(
        name="sessionid", value="session-token", domain="127.0.0.1", path="/",
        rest={"HttpOnly": None, "SameSite": "Lax"}))
```
- Builds a real `requests.Session` seeded with two realistic cookies (`csrftoken`, `sessionid`). `create_cookie` is the public `requests` factory; `rest={...}` carries non-standard attributes (`HttpOnly`, `SameSite`) exactly as a real `Set-Cookie` would. This is the input to the cookie-translation logic.

```python
    class FakeRenderer:
        def __init__(self, url, *, auth_cookies=None, landscape=False, margins=None,
                render_timeout=30.0, ansys_installation=None, ansys_version=None, logger=None):
            captured["renderer_url"] = url
            captured["renderer_auth_cookies"] = auth_cookies
            ...
        def render_pdf(self):
            return b"%PDF-browser"
```
- A stand-in for `_ReportURLPlaywrightPDFRenderer` whose constructor **records every argument** it receives and whose `render_pdf()` returns fixed bytes. Its signature mirrors the real renderer exactly, so if the production call site drifts, the test breaks. `render_pdf` returns `b"%PDF-browser"` — the bytes the server should write to disk.

```python
    monkeypatch.setattr(server, "build_url_with_query", fake_build_url_with_query)
    monkeypatch.setattr(server, "_download_report_as_html_bundle", fail_if_html_downloaded)
    monkeypatch.setattr(server, "_authenticate_browser_pdf_web_session", lambda: fake_session)
    monkeypatch.setattr(pdf_renderer, "_ReportURLPlaywrightPDFRenderer", FakeRenderer)
```
- Four swaps: real URL builder → fake; offline download → tripwire; the auth step → returns the pre-seeded session; the real renderer class → `FakeRenderer`. Now the whole path runs without a browser, a server, or the network.

```python
    output_file = tmp_path / "browser-report.pdf"
    query = {"colormode": "dark"}
    margins = {"top": "8mm", "right": "14mm", "bottom": "8mm", "left": "14mm"}
    server.export_report_as_browser_pdf(report_guid="report-guid", file_name=str(output_file),
        query=query, item_filter="A|i_tags|cont|dp=dp227;", landscape=True, margins=margins,
        render_timeout=12.5, ansys_installation="/opt/ansys/v271", ansys_version=271)
```
- The call under test, with a full set of options and explicit install metadata.

```python
    assert output_file.read_bytes() == b"%PDF-browser"
    assert captured["renderer_url"] == ("http://127.0.0.1:8000/reports/report_display/?view=report-guid&print=pdf")
    assert [cookie["name"] for cookie in captured["renderer_auth_cookies"]] == ["csrftoken", "sessionid"]
    assert captured["renderer_landscape"] is True
    assert captured["renderer_margins"] == margins
    assert captured["renderer_render_timeout"] == 12.5
    assert captured["renderer_ansys_installation"] == "/opt/ansys/v271"
    assert captured["renderer_ansys_version"] == 271
    assert captured["report_guid"] == "report-guid"
    assert captured["query"] == {"colormode": "dark", "print": "pdf"}
    assert captured["item_filter"] == "A|i_tags|cont|dp=dp227;"
    assert captured["rest_api"] is False
    assert query == {"colormode": "dark"}
```
- **`output_file.read_bytes() == b"%PDF-browser"`** — the renderer's bytes were actually written to the requested file.
- **`renderer_url == ...print=pdf`** — the live URL (with `print=pdf`) is what the renderer navigates to.
- **`[cookie["name"] ...] == ["csrftoken", "sessionid"]`** — the authenticated session's cookies are forwarded to the renderer **in order**. (The exact translated cookie *shape* is pinned separately in §2.7, keeping this test about wiring, not cookie internals.)
- **`renderer_landscape/margins/render_timeout`** — page options passed straight through.
- **`renderer_ansys_installation/version`** — the connected service's local install is forwarded so the renderer picks the packed browser.
- **`query == {"colormode": "dark", "print": "pdf"}`** received by the builder, but **`query == {"colormode": "dark"}`** at the end — again proving the caller's dict was copied, not mutated.

### 2.4 `test_export_browser_pdf_requires_file_name`

_Behavior: an empty `file_name` is rejected early with a clear message._

```python
def test_export_browser_pdf_requires_file_name() -> None:
    server = r.Server()
    with pytest.raises(ADRException, match="non-empty file_name"):
        server.export_report_as_browser_pdf(report_guid="report-guid", file_name="")
```
- **`pytest.raises(ADRException, match="non-empty file_name")`** — asserts the call raises `ADRException` whose message contains the substring `non-empty file_name`. Validation happens before any render work.

### 2.5 `test_export_browser_pdf_requires_install_metadata`

_Behavior: the remote path refuses to run without `ansys_installation` + `ansys_version` (so it can't accidentally fall back to a user-installed browser)._

```python
    server = r.Server()
    server.set_URL("http://127.0.0.1:8000")
    monkeypatch.setattr(server, "build_url_with_query",
        lambda report_guid, query, item_filter=None, rest_api=False: ("http://127.0.0.1:8000/.../?...&print=pdf"))

    with pytest.raises(ADRException, match="requires ansys_installation and ansys_version"):
        server.export_report_as_browser_pdf(report_guid="report-guid", file_name=str(tmp_path / "browser-report.pdf"))
```
- URL building is stubbed so we get past it to the metadata check.
- **`match="requires ansys_installation and ansys_version"`** — the call (deliberately omitting both) raises the packed-browser-required error.

### 2.6 `test_export_browser_pdf_wraps_renderer_failures`

_Behavior: a renderer exception is re-raised as a clean `ADRException` ("Browser PDF export failed.") with the original error preserved as `__cause__`._

```python
    class FakeRenderer:
        def __init__(self, url, *, auth_cookies=None, landscape=False, margins=None,
                render_timeout=30.0, ansys_installation=None, ansys_version=None, logger=None):
            return None
        def render_pdf(self):
            raise RuntimeError("Simulated renderer failure")
    ...
    with pytest.raises(ADRException, match=r"Browser PDF export failed\.$") as exc_info:
        server.export_report_as_browser_pdf(..., ansys_installation="/opt/ansys/v271", ansys_version=271)
    assert isinstance(exc_info.value.__cause__, RuntimeError)
    assert str(exc_info.value.__cause__) == "Simulated renderer failure"
```
- **`render_pdf` raises `RuntimeError`** — simulates a rendering failure.
- **`match=r"Browser PDF export failed\.$"`** — a regex anchored with `\.$` so it matches the *exact clean* message and would fail if the raw `RuntimeError` text leaked in.
- **`as exc_info`** — captures the raised exception for further inspection.
- **`isinstance(exc_info.value.__cause__, RuntimeError)`** + **`str(...) == "Simulated renderer failure"`** — the two-part exception contract: clean outer message, original error chained as the cause (so tracebacks stay actionable).

### 2.7 Cookie translation — four `_build_playwright_cookie` unit tests

These call the **private static** `Server._build_playwright_cookie` directly. It's a pure function (cookie in → Playwright dict out), so direct testing is acceptable and keeps the mapping precise.

```python
def test_build_playwright_cookie_uses_base_url_when_cookie_has_no_domain() -> None:
    cookie = requests.cookies.create_cookie(name="sessionid", value="session-token", domain="", path="/", secure=False)
    assert r.Server._build_playwright_cookie(cookie, base_url="http://127.0.0.1:8000") == {
        "name": "sessionid", "value": "session-token", "url": "http://127.0.0.1:8000",
        "secure": False, "httpOnly": True}
```
- A **domain-less** cookie (`domain=""`) plus a `base_url` ⇒ Playwright cookie keyed by **`url`** (Playwright accepts *either* `url` *or* `domain`+`path`). `httpOnly` is `True` because `requests.create_cookie` defaults the non-standard `HttpOnly` attribute to *present* — the code treats **presence** (not value) as the flag.

```python
def test_build_playwright_cookie_requires_domain_or_base_url() -> None:
    cookie = requests.cookies.create_cookie(name="sessionid", value="session-token", domain="", path="/", secure=False)
    with pytest.raises(ADRException, match="missing a domain and base URL"):
        r.Server._build_playwright_cookie(cookie)
```
- Same domain-less cookie, but **no** `base_url` ⇒ there's nothing to scope the cookie to, so it raises. One behavior: the "neither domain nor base_url" error path.

```python
def test_build_playwright_cookie_normalizes_value_less_cookie_to_empty_string() -> None:
    cookie = requests.cookies.create_cookie(name="sessionid", value=None, domain="127.0.0.1", path="/", secure=False)
    assert r.Server._build_playwright_cookie(cookie)["value"] == ""
```
- A cookie with `value=None` ⇒ translated `value` becomes `""` (Playwright requires a string, not `None`).

```python
def test_build_playwright_cookie_passes_through_present_same_site_value() -> None:
    cookie = requests.cookies.create_cookie(name="sessionid", value="session-token", domain="127.0.0.1",
        path="/", secure=False, rest={"httponly": None, "samesite": "Experimental"})
    playwright_cookie = r.Server._build_playwright_cookie(cookie)
    assert playwright_cookie["httpOnly"] is True
    assert playwright_cookie["sameSite"] == "Experimental"
```
- Non-standard attrs given in **lowercase** (`httponly`, `samesite`) with an unusual `SameSite` value ⇒ `httpOnly` is detected case-insensitively, and `sameSite` is **passed through verbatim** rather than validated/dropped. Pins the "forward what the server sent" policy.

### 2.8 Web-session authentication — two tests

_Behavior: `_authenticate_browser_pdf_web_session` performs the Django login on the server's shared `requests` session and returns it on success, `None` on failure._

```python
def test_authenticate_browser_pdf_web_session_reuses_shared_session() -> None:
    session = Mock()
    init_response = Mock(); init_response.cookies.get.return_value = "csrf-token"
    login_response = Mock(status_code=requests.codes.ok)
    session.get.return_value = init_response
    session.post.return_value = login_response
    server = r.Server(url="http://127.0.0.1:8000", username="example-user", password="example-password")
    server._http_session = session

    assert server._authenticate_browser_pdf_web_session() is session
    session.get.assert_called_once_with("http://127.0.0.1:8000/login/")
    session.post.assert_called_once_with("http://127.0.0.1:8000/login/", data={
        "username": b"example-user", "password": b"example-password", "csrfmiddlewaretoken": "csrf-token", "next": "/"})
```
- **`session = Mock()`** — a fake `requests` session. `session.get(...)` returns a fake GET whose `.cookies.get(...)` yields the CSRF token; `session.post(...)` returns a 200.
- **`server._http_session = session`** — inject the fake as the server's shared session (the point of the test: it *reuses* that session, doesn't create a new one).
- **`... is session`** — success returns the *same* session object.
- **`session.get.assert_called_once_with(".../login/")`** — the login page was fetched once to obtain the CSRF cookie.
- **`session.post.assert_called_once_with(..., data={...})`** — the exact Django login form: `username`/`password` as **bytes** (because `Server.get_auth()` returns encoded bytes), plus `csrfmiddlewaretoken` and `next="/"`. This is an intentional contract with Django's `/login/`, so asserting the exact payload is appropriate.

```python
def test_authenticate_browser_pdf_web_session_returns_none_when_web_login_fails() -> None:
    ...
    login_response = Mock(status_code=requests.codes.forbidden)
    ...
    assert server._authenticate_browser_pdf_web_session() is None
```
- Same setup but the login POST returns **403** ⇒ the method returns `None`. One behavior: the failure branch.

### 2.9 `_get_browser_auth_cookies` — two tests

```python
def test_get_browser_auth_cookies_returns_empty_list_without_configured_auth(monkeypatch) -> None:
    server = r.Server()
    def fail_if_called():
        raise AssertionError("auth helper should not run")
    monkeypatch.setattr(server, "_authenticate_browser_pdf_web_session", fail_if_called)
    assert server._get_browser_auth_cookies() == []
```
- With **no credentials configured**, the method must short-circuit to `[]` and must **not** attempt a login — enforced by making the auth helper raise if called. (Reviewer note: `fail_if_called` is a small named function used instead of an inline `lambda` that raises, which is fine and readable.)

```python
def test_get_browser_auth_cookies_requires_authenticated_session(monkeypatch) -> None:
    server = r.Server(); server.set_URL(...); server.set_username("example-user"); server.set_password("example-password")
    monkeypatch.setattr(server, "_authenticate_browser_pdf_web_session", lambda: None)
    with pytest.raises(ADRException, match="Unable to authenticate the browser PDF web session"):
        server._get_browser_auth_cookies()
```
- With credentials **present** but authentication **returning `None`**, the method raises a clear `ADRException`. One behavior: the "creds set but login failed" path (distinct from the empty-list path above).

### 2.10 `test_export_browser_pdf_wraps_output_write_failures`

_Behavior: a filesystem write failure is wrapped in the same clean `ADRException` with the `OSError` chained as the cause._

```python
    class FakeRenderer:
        def __init__(self, url, **kwargs):
            self.url = url
        def render_pdf(self):
            return b"%PDF-browser"
    ...
    output_directory = tmp_path / "browser-report.pdf"
    output_directory.mkdir()

    with pytest.raises(ADRException, match=r"Browser PDF export failed\.$") as exc_info:
        server.export_report_as_browser_pdf(..., file_name=str(output_directory), ansys_installation="/opt/ansys/v271", ansys_version=271)
    assert isinstance(exc_info.value.__cause__, OSError)
```
- **`output_directory.mkdir()`** — the trick: `file_name` points at a **directory**, so writing bytes to it fails with `OSError`.
- Rendering *succeeds* (bytes returned), so the failure is purely in the write step.
- **Same clean message + `__cause__` is `OSError`** — write-path errors get the identical contract as render errors, so callers never have to distinguish them.

---

## 3. `tests/serverless/test_pdf_renderer.py` — the renderer unit tests

### 3.1 New imports & module-level constants

```python
from playwright.sync_api import Error as PlaywrightError
import ansys.dynamicreporting.core.utils.pdf_renderer as pdf_renderer_module
from ansys.dynamicreporting.core.utils.pdf_renderer import _ReportURLPlaywrightPDFRenderer
from ansys.dynamicreporting.core.utils.pdf_renderer import _OfflinePlaywrightPDFRenderer
_STUBBED_BROWSER_DIR = Path("mock-product-browser")
```
- **`PlaywrightError`** — the generic Playwright error type, used by the launch-failure test.
- **Module import path moved** from `...serverless.pdf_renderer` to `...utils.pdf_renderer` (the renderer moved to `utils`).
- **`_ReportURLPlaywrightPDFRenderer` / `_OfflinePlaywrightPDFRenderer`** — the two concrete renderers now imported by their new private names.
- **`_STUBBED_BROWSER_DIR`** — a fake product-browser path used when stubbing the resolver.

### 3.2 Helper: `_browser_metadata_kwargs`

```python
def _browser_metadata_kwargs(ansys_version: int | None = None) -> dict[str, object]:
    """Return synthetic product-browser metadata for renderer tests."""
    resolved_version = int(DEFAULT_ANSYS_VERSION) if ansys_version is None else ansys_version
    return {"ansys_installation": _fake_ansys_installation(resolved_version), "ansys_version": resolved_version}
```
- Because the renderer constructor now **requires** install metadata (see §3.8), nearly every renderer construction needs a valid `ansys_installation`/`ansys_version` pair. This helper produces one (defaulting to the product's default version) so each test doesn't repeat the boilerplate. `**_browser_metadata_kwargs()` is spread into constructors throughout the file.

### 3.3 The rename churn (mechanical, no behavior change)

Across the file, every occurrence of the following was renamed. These are pure identifier swaps — the assertions are unchanged:

- `PlaywrightPDFRenderer(...)` → `_OfflinePlaywrightPDFRenderer(...)`
- `PlaywrightPDFRenderer._DEFAULT_RENDER_TIMEOUT / _DEFAULT_PAGE_WIDTH / _DEFAULT_PAGE_HEIGHT / _TRANSIENT_PLAYWRIGHT_OVERRIDE_ENV_VARS` → same on `_OfflinePlaywrightPDFRenderer`
- `pdf_renderer_module.PlaywrightBrowserBinaryInfo` → `pdf_renderer_module._PlaywrightBrowserBinaryInfo`
- Type hints on helpers (`_simple_renderer`, `_arrange_product_browser_renderer`, `_capture_ready_step_scripts`, `_stub_playwright_render`) updated to `_OfflinePlaywrightPDFRenderer`.

The `_simple_renderer` helper additionally now **fills in** default install metadata (resolving version/installation when the caller passes `None`) so it produces a constructible renderer under the new required-metadata rule.

### 3.4 `_stub_playwright_stack` now also stubs the resolver

```python
    monkeypatch.setattr(pdf_renderer_module, "resolve_playwright_browser_binary_info",
        lambda ansys_installation=None, ansys_version=None: _browser_binary_info(_STUBBED_BROWSER_DIR))
    monkeypatch.setattr(pdf_renderer_module, "sync_playwright", flow.sync_playwright)
```
- Previously this only faked `sync_playwright`. Now it also fakes `resolve_playwright_browser_binary_info` so mocked render tests don't walk the real product-browser discovery path — they get a canned `_browser_binary_info(_STUBBED_BROWSER_DIR)`. This keeps those tests focused on render behavior, not binary discovery (which has its own dedicated file, §5).

### 3.5 `_stub_playwright_render` now returns three objects

```python
def _stub_playwright_render(...) -> tuple[Mock, Mock, Mock]:
    ...
    return stack.page, stack.context, stack.browser
```
- Was `return stack.page`; now returns `(page, context, browser)`. Call sites that only need the page use `page, _, _ = _stub_playwright_render(...)`; the new live-URL test uses all three (to assert on `context`/`browser`).

### 3.6 `test_offline_renderer_adds_offline_context_delta`

_Behavior: the offline renderer's context differs from the shared base config by exactly one thing — `offline=True`._

```python
    renderer = _OfflinePlaywrightPDFRenderer(html_dir=_write_html(...), **_browser_metadata_kwargs())
    browser = Mock()
    renderer._new_browser_context(browser)
    expected_context_kwargs = renderer._shared_browser_context_kwargs()
    expected_context_kwargs["offline"] = True
    browser.new_context.assert_called_once_with(**expected_context_kwargs)
```
- **`renderer._new_browser_context(browser)`** — invoke the offline seam directly with a `Mock` browser.
- **`expected = renderer._shared_browser_context_kwargs(); expected["offline"] = True`** — build the expectation from the *shared* base kwargs plus the single offline delta, rather than hardcoding the whole dict (so the test won't break when unrelated shared options change).
- **`browser.new_context.assert_called_once_with(**expected)`** — the offline context is the shared config + `offline=True`. This is the template-method contract: subclass adds a small delta.

### 3.7 `test_playwright_pdf_rounds_tiny_browser_timeouts_up_to_one_millisecond`

_Behavior: a tiny positive render budget becomes `timeout=1` ms (never `0`, which Playwright treats as "no timeout")._

```python
    renderer = _OfflinePlaywrightPDFRenderer(html_dir=html_dir, render_timeout=0.0001, **_browser_metadata_kwargs())
    stack = _stub_playwright_stack(monkeypatch)
    monotonic_values = iter([100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0])
    monkeypatch.setattr(pdf_renderer_module, "monotonic", lambda: next(monotonic_values))
    ...
    renderer.render_pdf()
    stack.playwright.chromium.launch.assert_called_once_with(headless=True, timeout=1)
    stack.page.goto.assert_called_once_with((html_dir / "index.html").resolve().as_uri(), wait_until="load", timeout=1)
```
- **`render_timeout=0.0001`** — a sub-millisecond budget.
- **`monotonic` patched to a constant `100.0`** — a *deterministic* fake clock (no real time elapses), so the test is not a timing flake. The list of identical values feeds each internal `monotonic()` read.
- **`launch.assert_called_once_with(headless=True, timeout=1)`** and **`goto(..., timeout=1)`** — the ceil-to-1ms rule is applied at both the launch and navigation steps. Pins the "never round down to 0" guard.

### 3.8 `test_renderer_constructor_requires_product_browser_metadata` (parametrized)

_Behavior: constructing a renderer without complete install metadata fails fast._

```python
@pytest.mark.parametrize("ansys_installation, ansys_version",
    [(None, int(DEFAULT_ANSYS_VERSION)), (_fake_ansys_installation(int(DEFAULT_ANSYS_VERSION)), None), (None, None)])
def test_renderer_constructor_requires_product_browser_metadata(tmp_path, ansys_installation, ansys_version):
    with pytest.raises(ADRException, match="requires ansys_installation and ansys_version"):
        _OfflinePlaywrightPDFRenderer(html_dir=..., ansys_installation=ansys_installation, ansys_version=ansys_version)
```
- **Three parameter rows** cover each incomplete combination: version-only, installation-only, and neither. Each must raise. (One behavior — "incomplete metadata rejected" — across three equivalence-class inputs, which is the correct use of `parametrize`.)

### 3.9 `test_renderer_constructor_chains_render_timeout_conversion_errors` (parametrized)

_Behavior: a bad `render_timeout` raises a clean `ADRException` with the underlying conversion error chained._

```python
@pytest.mark.parametrize("render_timeout, expected_cause_type", [("abc", ValueError), (None, TypeError)])
def test_renderer_constructor_chains_render_timeout_conversion_errors(tmp_path, render_timeout, expected_cause_type):
    with pytest.raises(ADRException, match="render_timeout must be a positive number") as exc_info:
        _OfflinePlaywrightPDFRenderer(html_dir=..., render_timeout=render_timeout, **_browser_metadata_kwargs())
    assert isinstance(exc_info.value.__cause__, expected_cause_type)
```
- **`"abc"` → `ValueError`** (float parse fails) and **`None` → `TypeError`** (`float(None)`), each mapped to its expected cause type. Clean outer message + chained cause, same contract as the render path.

### 3.10 `test_live_report_url_renderer_navigates_to_report_url` — live renderer wiring

_Behavior: the live renderer navigates to the given URL, applies the shared context, seeds the auth cookies, and — because it's online — does **not** install the offline network blocks._

```python
    renderer = _ReportURLPlaywrightPDFRenderer(url="http://127.0.0.1:8000/.../?...&print=pdf",
        auth_cookies=[{"name": "sessionid", "value": "abc123", "domain": "127.0.0.1", "path": "/",
                       "httpOnly": True, "sameSite": "Lax"}], render_timeout=12.5, **_browser_metadata_kwargs())
    page, context, browser = _stub_playwright_render(monkeypatch, renderer)

    assert renderer.render_pdf() == b"%PDF-mock"
    page.goto.assert_called_once()
    goto_args, goto_kwargs = page.goto.call_args
    assert goto_args == ("http://127.0.0.1:8000/.../?...&print=pdf",)
    assert goto_kwargs["wait_until"] == "load"
    assert 0 < goto_kwargs["timeout"] <= int(renderer._render_timeout * 1000)
    expected_context_kwargs = renderer._shared_browser_context_kwargs()
    browser.new_context.assert_called_once_with(**expected_context_kwargs)
    context.add_cookies.assert_called_once_with([{...same cookie...}])
    context.route.assert_not_called()
    context.route_web_socket.assert_not_called()
```
- **Constructed with a pre-built Playwright cookie list** (`auth_cookies`) — the live renderer takes already-translated cookies.
- **`render_pdf() == b"%PDF-mock"`** — the stubbed page produces mock bytes.
- **`page.goto` called once**, with the URL as the sole positional arg and `wait_until="load"`.
- **`0 < goto_kwargs["timeout"] <= render_timeout*1000`** — a *range* assertion, not an exact value: setup work may consume a slice of the shared deadline before `goto`, so the test asserts the timeout is positive and within budget (robust, not brittle to microsecond drift).
- **`new_context` uses the shared kwargs** (no offline delta — the live path is online).
- **`add_cookies` called once with the exact cookie list** — the auth cookies are seeded into the context.
- **`context.route` / `route_web_socket` NOT called** — the crucial online-vs-offline assertion: the live path must not block external requests/websockets the way the offline path does.

### 3.11 `test_live_report_url_renderer_validates_absolute_urls`

```python
def test_live_report_url_renderer_validates_absolute_urls():
    with pytest.raises(ADRException, match="report URL is not valid"):
        _ReportURLPlaywrightPDFRenderer(url="/reports/report_display/?view=report-guid")
```
- A **relative** URL (no scheme/host) is rejected at construction — the renderer needs an absolute URL to navigate to.

### 3.12 `test_live_report_url_renderer_forwards_product_browser_install_metadata`

```python
    renderer = _ReportURLPlaywrightPDFRenderer(url="http://127.0.0.1:8000/.../print=pdf",
        ansys_installation="/opt/ansys/v271", ansys_version=271)
    assert renderer._ansys_installation == Path("/opt/ansys/v271").expanduser()
    assert renderer._ansys_version == 271
```
- Confirms the live renderer **stores** the install metadata (normalized via `Path(...).expanduser()`) that it later uses to locate the packed browser. Note the live renderer does *not* require metadata at construction (unlike the offline one) — here it's supplied and simply retained.

### 3.13 `test_renderer_requires_html_dir_for_offline_entrypoint_resolution` (replaces a path-traversal test)

```python
def test_renderer_requires_html_dir_for_offline_entrypoint_resolution():
    renderer = _OfflinePlaywrightPDFRenderer(html_dir=None, **_browser_metadata_kwargs())
    with pytest.raises(ADRException, match="HTML directory is not configured"):
        renderer._resolve_entrypoint_path()
```
- The old test asserted a `filename="../../etc/passwd"` traversal was rejected. That `filename` parameter was **removed** from the renderer (the entry point is now a fixed `_ENTRYPOINT_FILENAME`), so the traversal test no longer applies. The replacement pins the new precondition: resolving the entry point with **no** `html_dir` raises "HTML directory is not configured." (This is why the `_ENTRYPOINT_FILENAME` constant now appears in `test_apply_pdf_capture_styles_...` in place of `renderer._filename`.)

### 3.14 `test_base_renderer_cannot_be_instantiated_directly`

```python
def test_base_renderer_cannot_be_instantiated_directly():
    with pytest.raises(TypeError):
        pdf_renderer_module._BasePlaywrightPDFRenderer()
```
- The base class is abstract (`ABC` with abstract seam methods); instantiating it raises `TypeError`. Pins the "must use a concrete subclass" design.

### 3.15 Chained-cause upgrades to existing renderer tests

Three existing tests gained `__cause__` assertions (clean message + preserved cause):

- **`test_playwright_pdf_normalizes_playwright_navigation_timeout`** — now also `assert isinstance(exc_info.value.__cause__, PlaywrightTimeoutError)` and `"12500ms exceeded" in str(cause)`.
- **`test_playwright_pdf_closes_browser_when_new_context_creation_fails`** — message tightened to the exact clean `r"Browser PDF rendering failed\.$"` and `__cause__` is the original `RuntimeError("new context boom")`.
- **`test_playwright_pdf_launch_failure_raises_clean_error_without_leaking_playwright`** (renamed from `..._surfaces_playwright_launch_error...`) — the launch now fails with a real `PlaywrightError`; the test asserts the outer message is the clean `r"Browser PDF rendering failed\.$"`, `__cause__` is a `PlaywrightError`, **and `"playwright" not in str(exc_info.value).lower()`** (the message must not leak the engine name), while still verifying the packed-browser env was selected and restored afterward.

Also, one message-substring assertion was updated to match the source: `"requires a valid product-shipped Playwright browser binary"` → `"requires a valid product-shipped browser binary"` (engine name dropped from the user-facing message).

---

## 4. `tests/serverless/test_adr.py` — serverless render/export

### 4.1 Import-path swaps (mechanical)

Every local import of the form:

```python
from ansys.dynamicreporting.core.serverless.pdf_renderer import PlaywrightPDFRenderer
```
became:
```python
from ansys.dynamicreporting.core.utils.pdf_renderer import _OfflinePlaywrightPDFRenderer
```
and the corresponding `monkeypatch.setattr(PlaywrightPDFRenderer, ...)` calls now target `_OfflinePlaywrightPDFRenderer`. Pure relocation/rename; behavior unchanged.

### 4.2 Removal of the `filename` parameter from the fake renderer `__init__`s

Several tests fake the renderer constructor. The real constructor **dropped** its `filename="index.html"` parameter (fixed entry point now), so the fakes were updated to match:

```python
    def fake_init(self, html_dir, *, landscape=False, margins=None, render_timeout=..., ...):
        captured["html_dir"] = html_dir
        captured["landscape"] = landscape
        ...
```
- The `filename="index.html"` positional param and its `captured["filename"]` line were removed from `fake_init` in the three scratch-root/page-option tests, and the trailing `assert captured["filename"] == "index.html"` was deleted. This keeps the fakes' signatures identical to the production constructor (so a real signature drift is still caught).

### 4.3 `test_get_database_config_before_setup_raise` — chained cause added

```python
    with pytest.raises(ImproperlyConfiguredError) as exc_info:
        ADR.get_database_config(raise_exception=True)
    assert isinstance(exc_info.value.__cause__, DjangoImproperlyConfigured)
```
- New import: `from django.core.exceptions import ImproperlyConfigured as DjangoImproperlyConfigured`.
- Now asserts the ADR-owned `ImproperlyConfiguredError` **chains** Django's underlying `ImproperlyConfigured` as its cause — the same clean-type-plus-preserved-cause contract, applied to the Django setup path.

### 4.4 `test_render_report_as_browser_pdf_renderer_failure` — chained cause added

```python
    with pytest.raises(ADRException, match="Browser PDF rendering failed") as exc_info:
        adr_serverless.render_report_as_browser_pdf(name="FailingBrowserPDFRenderer")
    assert type(exc_info.value.__cause__) is Exception
    assert str(exc_info.value.__cause__) == "Simulated browser PDF renderer failure"
```
- Adds the `__cause__` assertions to the existing renderer-failure test: the wrapped `ADRException` preserves the original exception (`type(...) is Exception`, exact message) as its cause.

### 4.5 `test_render_report_as_browser_pdf_template_render_failure_chains_cause` — new test

_Behavior: if template rendering (not the browser) fails, the serverless path raises `ADRException("Report rendering failed")` with the template error chained._

```python
    def fake_render(self, *, context=None, item_filter="", embed_scene_data=False, request=None):
        raise RuntimeError("Simulated template render failure")
    monkeypatch.setattr(BasicLayout, "render", fake_render)

    with pytest.raises(ADRException, match="Report rendering failed") as exc_info:
        adr_serverless.render_report_as_browser_pdf(name="FailingBrowserPDFTemplate")
    assert isinstance(exc_info.value.__cause__, RuntimeError)
    assert str(exc_info.value.__cause__) == "Simulated template render failure"
```
- **`fake_render` raises** — simulates a Django template failure *before* any browser work.
- **`match="Report rendering failed"`** — a distinct clean message for the template stage (vs "Browser PDF rendering failed" for the render stage), so the two failure sources are distinguishable to a caller.
- **`__cause__` is the `RuntimeError`** — cause preserved. This is a genuinely new behavior guard, not churn.

---

## 5. `tests/serverless/test_pdf_renderer_browser_binary.py` — metadata resolution

Entirely mechanical rename/relocation (12 lines):

- Import module path `...serverless.pdf_renderer` → `...utils.pdf_renderer`.
- `PlaywrightBrowserBinaryInfo` → `_PlaywrightBrowserBinaryInfo` at three sites: the `_packaged_browser_metadata` factory (two references, including `.EXPECTED_BROWSER_NAME`) and one assertion in `test_resolve_playwright_browser_binary_info_accepts_metadata_matching_packaged_binary`.

No test logic or assertion values changed — this file only tracks the class rename and the module move.

---

## 6. Reviewer notes — brittleness / coverage (per the review checklist)

Classifying the test-design concerns you asked to surface:

| Concern | Where | Classification | Note |
|---|---|---|---|
| Monkeypatches the **private** `_download_report_as_html_bundle` and asserts its kwargs | `test_export_html_sets_html_print_query` | **Maintainability** (couples to an internal seam) | Behaviour-level alternative: patch the real HTML worker/`build_url_with_query` and assert the URL carried `print=html`; keep the valuable "caller dict not mutated" check. |
| Calls **private** `Server._build_playwright_cookie` directly (×4) | §2.7 | **Acceptable** (pure function; clear in/out) | Could be exercised via `_get_browser_auth_cookies`, but direct unit tests keep the mapping precise. |
| Asserts **exact** Playwright `new_context(...)` kwargs and cookie dicts | §2.3, §3.10 | **Acceptable contract test** | The cookie/context shape *is* the Playwright contract; asserted via `_shared_browser_context_kwargs()` rather than hardcoding, which limits brittleness. |
| Asserts exact Django login POST payload (bytes creds) | §2.8 | **Acceptable contract test** | Mirrors Django's `/login/` form; those fields are the external contract. |
| `match=` on `ADRException` message substrings / anchored `\.$` | throughout | **Acceptable** | These are intentional user-facing messages; anchoring `\.$` specifically guards against library text leaking in. |
| Deterministic fake `monotonic` clock | §3.7, timeout tests | **Not a flake** | Time is injected via `monkeypatch`, so there is no real-clock dependency. |
| Range assertion on `goto` timeout (`0 < t <= budget`) | §3.10 | **Good** | Avoids microsecond brittleness while still pinning the "positive, within budget" rule. |

**Cross-platform:** all paths use `tmp_path` / `pathlib` and `.as_uri()`; no OS-specific separators or hard-coded `/tmp`. Windows + Linux safe.

**Coverage read:** the new tests cover both renderer subclasses (offline context delta, live navigation, abstract-base guard), the full remote export path (success, empty-name, missing-metadata, renderer failure, write failure), cookie translation branches (domain vs base_url, value-less, present SameSite, missing both), and both auth outcomes (success/`None`) plus both cookie-collection outcomes (`[]` vs raise). One behaviour per test is respected (e.g., the two connection guards and the two auth outcomes are separate tests rather than combined).

**No tests for temporary hacks / transient state** were found — every new test pins shipping behavior of the feature.
