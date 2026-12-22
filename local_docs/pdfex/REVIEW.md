# Code Review — `feat/server-browser-pdf-export-clean` vs `main`

**Branch:** `feat/server-browser-pdf-export-clean`
**Merge base:** `4d10b3578` (branch is merged up to date with `main`, incl. `#573`/`#574`)
**HEAD reviewed:** `41a1ab32b` (final)
**Feature:** Browser-fidelity PDF export for the **remote ADR service** — a headless browser renders the *live* authenticated report page and prints it to PDF — plus a refactor that promotes the renderer to a shared `utils` module reused by both the serverless (offline HTML bundle) and remote (live URL) paths.
**Refreshed:** 2026-07-03 — this document reflects the **final code** after the full review/fix loop. Findings fixed during the loop are marked ✅ **Fixed**; the per-round trail is in §15.

> **Most important thing that changed during the loop (read first).** The exception contract went through a deliberate reversal. The middle of the loop *suppressed* the underlying cause (`raise … from None`) so a caller's traceback showed nothing but the ADR error. The **final** decision (`41a1ab32b`, "preserve browser-PDF exception causes through ADR errors") **chains the cause** (`raise … from exc`) so the underlying Playwright/Django/OS exception is preserved in the traceback and tracebacks are *actionable* — while the **raised type stays ADR-owned** (`ADRException` / `ImproperlyConfiguredError`) and the **message stays library-free**. So the final contract is: *ADR-owned type + clean library-free message + chained cause (for debugging) + error-level log.* Sections §3.6, §4, and §7 describe this.

| Metric | Value |
|---|---|
| Source files | 5 (`adr_report.py`, `serverless/adr.py`, `utils/pdf_renderer.py` *(renamed from `serverless/`)*, `utils/report_remote_server.py`, `utils/report_utils.py`) |
| Test files | 6 |
| New public API | `Report.export_browser_pdf(...)`, `Server.export_report_as_browser_pdf(...)`; serverless `ADR.render_report_as_browser_pdf(...)` / `export_report_as_browser_pdf(...)` |
| Renderer classes (all private) | `_BasePlaywrightPDFRenderer(ABC)` → `_OfflinePlaywrightPDFRenderer`, `_ReportURLPlaywrightPDFRenderer` |
| `assert` / `print` / `breakpoint` in new source | **none** ✅ |
| Fresh evidence (this refresh) | `ruff` clean · smoke OK · 18 focused non-Docker tests pass · behavioral checks of packed-binary resolution + chained-cause contract |

---

## 1. Final verdict

**Approve — merge-ready.** The feature is well-architected (one abstract renderer, two concrete siblings), backwards-compatible (the renderer is unreleased and the new public methods are purely additive), grounded in the pinned Playwright `==1.60.0` and `http.cookiejar` APIs, and cross-platform. Every review-loop finding is resolved (§15). The one thing a human should consciously sign off on is the **exception-cause chaining decision** (§3.6 / §7): it is deliberate and the raised type/message stay ADR-owned, but the underlying library exception is now visible in caller tracebacks. Remaining items (§14) are optional/non-blocking.

## 2. Plan compliance

There is no root `*PLAN*.md`; the de-facto plan was `local_docs/pdfex/FOLLOWUP.md` (a working checklist, since removed) plus `BROWSER_PDF_CORE_AUDIT.md` (aspirational core-product hook design, present). **Compliant, no unexpected divergence.** Every checklist item that touches this diff is implemented (context-cleanup hardening, Plotly theme-mismatch loader wait, authority-bearing-URL blocking, per-step readiness debug timing, arbitrary-HTML limitation documented). The audit's "prune speculative selectors / standardize product hooks" items are explicitly **deferred future work** and the renderer still carries the legacy selector lists by design.

## 3. Backwards compatibility — TOP PRIORITY ✅

**Fully preserved.** Every change is additive or behavior-preserving.

- **3.1 — Renderer move + privatization is safe.** `serverless/pdf_renderer.py` → `utils/pdf_renderer.py`, and every renderer class is underscore-private (`_BasePlaywrightPDFRenderer`, `_OfflinePlaywrightPDFRenderer`, `_ReportURLPlaywrightPDFRenderer`, `_PlaywrightBrowserBinaryInfo`). The module was **never in a released tag** and has **no external importers**; nothing is re-exported from an `__init__.py`. Only `resolve_playwright_browser_binary_info` remains module-public (used by ~25 tests; §7).
- **3.2 — New public methods are additive.** `Report.export_browser_pdf`, `Server.export_report_as_browser_pdf`, and the serverless `ADR` browser-PDF methods are new; no existing signature changed.
- **3.3 — `run_web_request` refactor preserves the contract.** The login flow was extracted into `authenticate_web_session()`; `run_web_request` still returns `Response | None`. Its one production caller (`Server.get_file`) already guards `if r is not None:`, so the new graceful `None` (when `get_auth()` is `None`) replaces a latent `TypeError` — a strict improvement.
- **3.4 — `Server.export_report_as_html` unchanged.** Refactored to delegate to the new private `_download_report_as_html_bundle`; signature, `print="html"`, and (pre-existing) caller-dict mutation are identical.
- **3.5 — Drive-by return-value fix.** `Report.export_pdf`/`export_html` disconnected-state guards now return `False` (not `""`) and use a module logger (fixing a latent `AttributeError`). Both falsy; `# pragma: no cover` paths. ✅ **Fixed** the latent crash.
- **3.6 — Exception contract is BC-safe.** The final chaining decision does **not** break BC: callers still catch ADR-owned exceptions; the change only adds a `__cause__` to the raised exception. A caller doing `except ADRException` is unaffected; a caller inspecting the traceback now also sees the underlying cause (the intended, actionable behavior).

## 4. Public API review — intuitive & consistent ✅

`Report.export_browser_pdf(file_name, query_params=None, item_filter=None, *, landscape=False, margins=None, render_timeout=30.0) -> bool`

- **Naming** matches the family: `export_pdf`/`export_html` → `export_report_as_pdf`/`export_report_as_html`; `export_browser_pdf` ↔ `export_report_as_browser_pdf` follows the same convention, aligned with serverless `render_report_as_browser_pdf` / `export_report_as_browser_pdf`.
- **Signature** mirrors the siblings (`file_name`, `query_params`, `item_filter` first) and improves on them by making browser options **keyword-only** (`*`).
- **Return contract** (`bool`, `False` on failure, error logged) matches `export_pdf`/`export_html`.
- **Concrete renderer classes are correctly private** — users only touch `Report`/`Server`/`ADR`.
- **Examples docstring present** — ✅ **Fixed** (was Issue M1). Grounded in the real `connect(url, username, password)` / `export_browser_pdf` signatures.
- **Exceptions raised to callers are ADR-owned** (`ADRException` / `ImproperlyConfiguredError`), with library-free messages. The underlying Playwright/Django exception is only the chained **cause** (visible in the traceback, never the raised type). This is the deliberate final decision (§7) — the public surface stays library-agnostic for `except` clauses while remaining debuggable.

## 5. Performance & complexity ✅

- **Width probe is bounded.** `_measure_content_width_px()` queries a *curated* selector list under `#report_root` and iterates only those matched nodes with a `seen` set — O(number of rendered content nodes), not a full-DOM walk. The JS comment states this intent. No quadratic behavior.
- **Timeouts are deadline-based, not sleep-based.** A single monotonic `browser_phase_deadline` is threaded through launch → navigation → readiness → width → `page.pdf`, converted to ms per operation with `ceil()` (never rounds to `0`, which Playwright treats as "no timeout"). Readiness steps race a JS `setTimeout` against the signal — **no busy-wait, no retry loop**.
- **Lazy imports preserve startup cost.** Playwright is imported only inside the export methods (and the renderer module), so normal `Report`/`Server`/`ADR` use pays nothing. This is why `render_timeout=30.0` is kept as a literal in the public signatures rather than importing the renderer's `_DEFAULT_RENDER_TIMEOUT` (which would force an eager Playwright import) — commented at both sites (§7).
- **Cookie conversion / login** are O(number of cookies) and a single login round-trip. No concerns.

## 6. Source documentation grounding ✅

- **Playwright `==1.60.0` (exact pin).** Every call verified against the installed source: `context.add_cookies(Sequence[SetCookieParam])`, the `SetCookieParam` keys (`name/value/url|domain+path/expires:float/httpOnly/secure/sameSite∈{Lax,None,Strict}`), `page.pdf(width,height,landscape,margin,print_background)`, `PdfMargins`, `new_context(viewport, service_workers, accept_downloads, offline)`, `page.goto(wait_until, timeout)`, `page.emulate_media(media="screen")`, `context.route` / `context.route_web_socket`, and `playwright.sync_api.TimeoutError`/`Error`. All current, non-deprecated. The code honestly notes `page.pdf()` has no timeout param (uses the deadline as a preflight guard).
- **`http.cookiejar.Cookie`** — `_build_playwright_cookie` reads non-standard attributes via the **public** `has_nonstandard_attr` / `get_nonstandard_attr` accessors (not private storage), the documented API.
- **MathJax v2 `Hub.Queue` fallback** in the readiness JS is pre-existing (moved) and self-documented as a removable v1 shim — harmless dead branch, flagged for the deferred backlog only.

## 7. Code quality, readability & the exception-contract decision ✅

- **Reuse / DRY (see also §8).** The live-URL renderer reuses the entire base pipeline via three `@abstractmethod` seams (`_get_navigation_target`, `_new_browser_context`, `_prepare_context`) — no duplicated render logic. The login flow is reused via the extracted `authenticate_web_session` rather than reinvented.
- **Comments** are purposeful and address the code (e.g., the `ceil()` rationale, the offline-vs-online context distinction, the cookie domain/path preservation, the packed-binary env scoping). Density is appropriate; no bloat.
- **Exception contract (the deliberate decision).** All browser-PDF failure handlers follow one consistent shape:
  ```python
  except Exception as exc:
      self._logger.error("Browser PDF rendering failed.", exc_info=True)  # trace -> logs
      raise ADRException("Browser PDF rendering failed.") from exc          # ADR type, clean msg, chained cause
  ```
  - The **raised type** is ADR-owned; the **message** is generic and names no library (no `{exc}` interpolation).
  - `from exc` **chains** the underlying cause so it appears in the traceback ("… was the direct cause …") — the maintainer's explicit choice to keep tracebacks actionable without forcing callers to import/catch Playwright or Django. The same shape is applied to `_validate_render_timeout` (chains the `float()` error) and `ADR.get_database_config` (chains Django's `ImproperlyConfigured`, using the `get_logger()` module accessor because it is a classmethod).
  - **Trade-off (documented, not a defect):** the chained cause exposes the *library exception type* in the traceback. That is intentional and consistent with the engineering contract's "use custom exception classes" (the *raised* type is custom) while overriding the stricter "don't chain" default in favor of debuggability. A human should consciously accept this.
  - **Cleanup logs stay at debug** (`context.close()` / `browser.close()` failures in the `finally`, and the general `_tmp_dirs` cleanup) — best-effort teardown, deliberately quieter than the failure handlers.

## 8. Architecture & reuse — strong ✅

A clean three-class hierarchy:

| Class | Role |
|---|---|
| `_BasePlaywrightPDFRenderer(ABC)` | Owns the whole pipeline (launch, readiness, capture CSS, width measurement, shared-deadline timeouts, product-binary env, exception handling). Declares three abstract seams. |
| `_OfflinePlaywrightPDFRenderer` | Concrete: stages a `file://` bundle; `offline=True` context + request blocking; owns `_resolve_entrypoint_path`. Used by serverless `ADR`. |
| `_ReportURLPlaywrightPDFRenderer` | Concrete: renders a **live URL**; **online** context + `context.add_cookies(auth_cookies)`. Used by remote `Server`. |

Both concrete renderers accept `ansys_installation`/`ansys_version` and forward them to the base, so **both paths use the product-packed Playwright binary** (§ Assumptions). No duplication; the URL renderer is a *sibling* of the offline one (not a child), so it carries no offline-only baggage. Instantiating the ABC raises `TypeError` (guarded; tested).

## 9. Assumptions surfaced

1. **Both paths depend on the product-packed Playwright binary.** `Report.export_browser_pdf` forwards `self.service._ansys_installation` / `_ansys_version` (the resolved install root/version, same values the serverless path and legacy `export_pdf` use) → `Server.export_report_as_browser_pdf(ansys_installation, ansys_version)` → `_ReportURLPlaywrightPDFRenderer`. The base resolves `<install>/apex<ver>/machines/<arch>/playwright-browsers` and sets `PLAYWRIGHT_BROWSERS_PATH` for the render, restoring it after. If the packed binary is missing on a supported line, a clean product-oriented `ADRException` is raised. *(Verified behaviorally this refresh.)*
2. **The live report page is trusted to reach the network.** The live context deliberately does not install the offline `_block_external_requests`; it needs the running ADR server. Seeded session cookies are domain-scoped by the browser, so they don't leak to third-party hosts. Documented in the URL renderer's `_new_browser_context` docstring.
3. **Single-flight per process.** `_playwright_browser_binary_env` mutates `os.environ`; the synchronous driver renders one report at a time. Documented in that method.
4. **Session cookies carry string values.** `_build_playwright_cookie` normalizes a `None` value to `""` (Playwright requires `value: str`); Django cookies always have values, so this is defensive. ✅ **Fixed** (was Issue L2).
5. **Product line ≥ 27 for browser-PDF.** Older lines raise a clean, product-oriented `ADRException` before launch.

## 10. Assertions / anti-patterns — clean ✅

No `assert`, `print`, or `breakpoint` in the new **source**. Errors are ADR-owned; logging uses module/instance loggers; no credential values are logged. The abstract base uses `abc.abstractmethod` (not `assert`-based stubs).

## 11. Cross-platform (Linux + Windows) ✅

- Paths use `pathlib` / `os.path.abspath`; the offline entry point uses `Path.as_uri()` (correct `file://` on both OSes).
- `output_path.write_bytes(...)` and all new I/O are platform-neutral.
- `_playwright_machine_arch()` maps to `win64` / `linux_2.6_64` (product `machines/<arch>` names), returning `None` on unsupported platforms.
- Readiness/capture logic runs inside the browser (OS-independent). No hardcoded separators, shell-outs, or POSIX-only calls.

## 12. Test review ✅

**Coverage of new lines is thorough**; tests are behavior-level and target the new units. Highlights of the final state:

- **Report/Server/serverless**: option forwarding (incl. `ansys_installation`/`ansys_version`), `False`-on-failure guards, empty-filename rejection, wrapper failures, cookie conversion (domain+path / base-url / raise / expires/httpOnly/sameSite / **value-less → `""`**), auth-session login flow, and `run_web_request` session/no-session.
- **Renderer**: navigation to the live URL, online context (`offline` absent), abstract-base `TypeError`, install-metadata forwarding, tiny-timeout `ceil`-to-1ms, product-binary resolution, unsupported-line/missing-binary product errors.
- **Chained-cause contract (final):** tests now assert `exc_info.value.__cause__` is the underlying exception — e.g. `PlaywrightTimeoutError` / `PlaywrightError` ("Executable doesn't exist") / `RuntimeError("new context boom")` in the renderer, `RuntimeError`/`OSError` at the Server, and `DjangoImproperlyConfigured` / template-render `RuntimeError` in serverless. This replaced the interim `__suppress_context__ is True` assertions when the `from None` suppression was reversed.

**Brittleness notes (classified):**
- The live-URL omnibus test asserts several facets of one orchestration; the cookie-*shape* duplication was trimmed to a name/order check (✅ **Fixed**, was T2), leaving shape verification to the dedicated cookie tests — **acceptable contract test**.
- Tests that assert `__cause__` type + exact underlying message (e.g. `"new context boom"`) are **acceptable contract tests** now that the chained cause *is* the intended user-visible contract; they are slightly coupled to the simulated-error wording but that wording is the test's own fixture, not production text.
- No test mutates env without `monkeypatch`; no packaging-layout assumptions; the product-line/message tests match product-facing prefixes, not incidental wording.
- The renderer test module runs under a `scope="module", autouse=True` **Docker** fixture, so those tests execute in CI; their premises were re-verified locally via source inspection + behavioral scratch runs.

*(No test changes were made in this refresh — tests were read only.)*

## 13. Documentation review ✅

- **Public docstrings are scrubbed of engine names** — ✅ **Fixed** (Round 2). `Report.export_browser_pdf`, `Server.export_report_as_browser_pdf`, and both serverless methods say "a headless browser"; margins are documented as CSS length strings (e.g. `"10mm"`). Verified all four public `__doc__` strings are free of "Playwright"/"Chromium". Internal/private docstrings, comments, and code identifiers keep the names (maintainer-facing).
- **CHANGELOG** carries an `Added` entry for `Report.export_browser_pdf()`, genericized to "a local browser render pass" (no engine name) — ✅ **Fixed** (was B2). *(Not modified in this refresh; the contract forbids changelog edits.)*
- **`WALKTHROUGH.md`** (companion doc) is refreshed alongside this file to the final code state.
- No Sphinx/user-facing `.rst` changes were needed; the two unrelated RST-underline edits were reverted (✅ **Fixed**, was H1).

## 14. Remaining suggestions (optional, non-blocking)

1. **MathJax v2 `Hub.Queue` dead branch** — remove when legacy MathJax-2 offline exports are dropped (deferred backlog item).
2. **Missing-client-browser UX** — on the remote path, if the packed binary can't be resolved *and* no ambient browser exists, the launch error surfaces as a chained cause; consider a first-run hint. (Now less pressing since the message is clean and the cause is chained for diagnosis.)
3. **Core-product PDF hooks** — the renderer still owns hardcoded ADR selector lists; standardizing product-emitted hooks (per `BROWSER_PDF_CORE_AUDIT.md`) is future cross-repo work.

None block merge.

## 15. Review-loop trail — every finding and its resolution

All findings from the original review and the maintainer rounds are **Resolved**. Approach evolved across rounds; the **final** state is what §1–§14 describe.

| Item | Final status | Note |
|---|---|---|
| **M1** Examples docstring | ✅ Fixed | Added, sibling `::` style. |
| **M2** launch-failure UX | ✅ Superseded | Interim "run `playwright install chromium`" hint was **reverted** — browser is product-packed, not user-installed. |
| **M3** changelog `""→False` entry | Withdrawn | Maintainer reverted; contract forbids changelog edits. Out of scope. |
| **L1** live-path network posture | ✅ Fixed | Documented on the URL renderer's context. |
| **L2** value-less cookie guard | ✅ Fixed | `None` → `""`. |
| **L3** duplicated `render_timeout` default | ✅ Fixed | Commented at both public sites (kept literal to preserve lazy Playwright import). |
| **T1–T5, T-nits** | ✅ Fixed | Loosened brittle `new_context` assertion; trimmed omnibus cookie assertion; abstract-base `TypeError` test; byte credentials; `_ansys_version` stub now used by threading. |
| **H1** unrelated RST edits | ✅ Fixed | Reverted to `main`. |
| **H2** unused `Optional` import | ✅ Fixed | Removed. |
| **H3** keep `resolve_playwright_browser_binary_info` public | ✅ Confirmed | Referenced by ~25 tests; privatizing = churn for no gain. |
| **R2 packed binary (remote)** | ✅ Fixed | `ansys_installation`/`ansys_version` threaded; verified it resolves the packed binary + sets `PLAYWRIGHT_BROWSERS_PATH`. |
| **R2 rename** `exec_basis` → `ansys_installation` | ✅ Fixed | New param named clearly; legacy `export_pdf` `exec_basis` untouched. |
| **R2 genericized messages / docstrings** | ✅ Fixed | No "Playwright"/"Chromium" in raised messages or public docstrings. |
| **R3 cleanup hardening + CI-stable test** | ✅ Fixed | `finally` guards each `close()`; nav-timeout test range-checks. |
| **B1** non-Playwright chains (serverless) | ✅ Addressed then folded into the final chaining decision | The setup + template-render handlers were first made generic-with-`from None`, then (final) chain the cause. |
| **B2** changelog engine name | ✅ Fixed | Genericized to "a local browser render pass". |
| **Logging level** | ✅ Fixed | Traces log at **error** level (the `get_logger()` logger forces `ERROR`, so the interim `.debug` traces never emitted; proven empirically). |
| **Exception cause exposure** (final decision, `41a1ab32b`) | ✅ Final | Reversed `from None` → `from exc`: causes are **chained/preserved** for actionable tracebacks; raised type + message stay ADR-owned/clean. Tests assert `__cause__`. |
