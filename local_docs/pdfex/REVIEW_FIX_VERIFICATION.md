# Review Fix Verification

> **⚠️ Partially superseded (2026-07-03).** This Phase-05 verification predates commit `41a1ab32b`, which **reversed the exception-suppression decision**: browser-PDF handlers now **chain the underlying cause** (`raise … from exc`) instead of suppressing it (`from None`), and tests assert `__cause__` instead of `__suppress_context__`. The *messages/types stay ADR-owned and library-free*, but causes are now preserved for actionable tracebacks. For the **final** contract and the complete finding trail, see the refreshed **`REVIEW.md` §7 and §15** (and `WALKTHROUGH.md` §8). Everything below remained valid as of its Pass-2/Pass-3 dates.

**Branch:** `feat/server-browser-pdf-export-clean` · **Base:** `main` (merge base `4d10b3578`, post main-merge)
**Phase:** 05 — independent verification of review-fix work against the actual code (not against any "fixed" claim)
**Date:** 2026-07-02 · **Pass 2 update:** re-verified after commit `f70c88ec4` ("suppress library-specific browser-PDF exception details"), which resolves the two residual non-blocking items (B1, B2) that Pass 1 had surfaced. All findings now Resolved with zero residual items.
**Location note:** written to gitignored `local_docs/pdfex/` alongside `REVIEW.md`/`WALKTHROUGH.md`; the root copies were intentionally removed by the branch author (`f963baa1`), so this artifact is not re-added at the repo root.

> **Workflow-artifact reality check (read first).** The phase-05 template assumes a "GPT fixed the branch" trail: `GPT_REVIEW_FIX_PROMPT.md`, `FEATURE_SPEC_AND_PLAN.md`, and a separate GPT fix summary. **None of those files exist** anywhere in the tree. In this branch the fixes were driven by direct maintainer feedback and applied incrementally across commits (`0aff4e8d`, `cf676d75`, `d8e0de1d`, `7ae2c6a1`, `b33fc377`, `02edaaf0`, plus the maintainer's `da953e8b` merge, `862132ce`, `c327d1aaa`, `f963baa1`). The de-facto plan was `local_docs/pdfex/FOLLOWUP.md` (now removed) + `BROWSER_PDF_CORE_AUDIT.md`. This is flagged, not compensated for — see *Workflow Artifact & Process Notes*.

## Verdict
- **All valid blocking and non-blocking review findings resolved: Yes**
- **Ready to finalize review/walkthrough docs: Yes**

Every finding below was checked against the current source/tests and re-verified with fresh execution evidence (ruff, smoke, 18 focused non-Docker tests, and a behavioral scratch run for the two Docker-gated behaviors). No finding was accepted on the basis of a "fixed" claim.

## Finding-by-Finding Verification

Legacy findings use the original `REVIEW.md` §11 IDs. `R2-*` = maintainer's Round-2 mandates (§14). `R3-*` = post-merge Round-3 (§15).

| Original Finding | Status | Evidence (file:line, current code) | Remaining Action |
|---|---|---|---|
| **M1** Add `Examples` to `Report.export_browser_pdf` | Resolved | `adr_report.py` docstring has an `Examples` block with `connect(url=, username=, password=)` and `export_browser_pdf(..., landscape=True)`. | none |
| **M2** (orig.) actionable "playwright install" launch hint | Resolved (reversed → R2) | Hint removed; superseded by R2-packed-binary + R2-no-leak. No "playwright install" text remains anywhere. | none |
| **M3** CHANGELOG "Fixed" entry for `export_pdf`/`export_html` return change | Invalid / out-of-scope | Maintainer reverted it (`c327d1aaa`); `### Fixed` is empty. This phase's contract states *do not write the changelog*, and the original review offered it as optional ("or leave a code comment"). Correctly not done. | none |
| **L1** Document live-path network egress posture | Resolved | `pdf_renderer.py:1427-1428` — `_ReportURLPlaywrightPDFRenderer._new_browser_context` docstring: "permits network egress to any host the report references; the seeded auth cookies stay domain-scoped…". | none |
| **L2** Guard `cookie.value is None` | Resolved | `report_remote_server.py:967` — `"value": cookie.value if cookie.value is not None else ""`. Behavior confirmed earlier (`None`→`""`, real values preserved) and by the L2 unit test (passing). | none |
| **L3** Comment the duplicated `render_timeout=30.0` literal | Resolved | Comment present at both sites: `adr_report.py:777` and `report_remote_server.py:1036` (mirrors `_DEFAULT_RENDER_TIMEOUT`, kept literal to preserve the lazy Playwright import). | none |
| **T1** Loosen brittle `new_context` assertion | Resolved | `test_pdf_renderer.py:458` — `assert "offline" not in browser.new_context.call_args.kwargs` (behavior-level "stays online"). | none |
| **T2** Trim omnibus cookie-shape duplication | Resolved | `test_report_remote_server.py:432` — asserts `[cookie["name"] …] == ["csrftoken", "sessionid"]`; exact shape left to the dedicated `_build_playwright_cookie` tests. | none |
| **T3** Drop misleading unused `_ansys_version` stub | Resolved (re-purposed) | The stub is now *used* by the threading path: `test_report.py:172` seeds `_ansys_installation`/`_ansys_version` and `:256` asserts they are forwarded (`captured["ansys_installation"] == "/opt/ansys/v271"`). No longer misleading. | none |
| **T4** Byte credentials matching `get_auth()` | Resolved | `test_report_utils.py:157` `get_auth=lambda: (b"example-user", b"example-password")` and `:167` asserts POST data `"username": b"example-user"`. | none |
| **T5** Abstract-base `TypeError` test | Resolved | `test_pdf_renderer.py:1744` `test_base_renderer_cannot_be_instantiated_directly` (`pytest.raises(TypeError)`); premise re-confirmed via scratch (`_BasePlaywrightPDFRenderer()` → `TypeError`). | none |
| **H1** Revert unrelated RST-underline edits | Resolved | `git diff main...HEAD` for `00-tagging.py` + `caveats.rst` is **empty** (reverts held through the main merge). | none |
| **H2** Remove now-unused `Optional` import | Resolved | 0 occurrences of `Optional` in `adr_report.py`. | none |
| **H3** Keep `resolve_playwright_browser_binary_info` public | Resolved (intentional) | `pdf_renderer.py:242` still module-public; referenced by ~25 test call sites. Privatizing would force mass test edits for no behavior gain. | none |
| **R2-packed-binary** Remote path must use the product-packed binary | Resolved | Threading in place: `adr_report.py:80-81` forwards `self.service._ansys_installation`/`_ansys_version`; `Server.export_report_as_browser_pdf(ansys_installation=None, ansys_version=None)` forwards them to `_ReportURLPlaywrightPDFRenderer`. **Fresh behavioral proof:** against a real `apex271/machines/<arch>/playwright-browsers` layout the remote renderer resolves that binary and sets `PLAYWRIGHT_BROWSERS_PATH` to it (then restores the env) — no ambient fallback. | none |
| **R2-no-leak** No Playwright info/chaining reaches callers | Resolved | `from None` on every browser-PDF Playwright handler: `pdf_renderer.py:590` (timeout), `:596` (catch-all), `:916` (`_validate_render_timeout`); `report_remote_server.py:1119`; `serverless/adr.py:1491`. Tests assert `__suppress_context__ is True` (3× in `test_pdf_renderer.py`, 2× in `test_report_remote_server.py`). **Fresh proof:** formatted tracebacks for a launch `Error` and a nav `TimeoutError` contain no "playwright" and no "During handling" context chain; `__cause__ is None`, `__suppress_context__ is True`. | none |
| **R2-genericized** No "Playwright" in product error messages | Resolved | No `raise ADRException(...)` message across the three source files contains "Playwright"/"Chromium" (the unsupported-line and missing-binary messages now say "browser binary"). | none |
| **R2-rename** `exec_basis` → `ansys_installation` (new param) | Resolved | Browser-PDF path uses `ansys_installation`; the only `exec_basis` left in scope is `adr_report.py:694` (the **legacy** `export_pdf`) and `run_nexus_utility`/`export_report_as_pdf` — correctly untouched. | none |
| **R2-docstring-scrub** No engine names in public docstrings | Resolved | Fresh `__doc__` scan of all four public methods (`Report.export_browser_pdf`, `Server.export_report_as_browser_pdf`, `ADR.render_report_as_browser_pdf`, `ADR.export_report_as_browser_pdf`) → **CLEAN** (no "Playwright"/"Chromium"). Margins now documented as CSS length strings. | none |
| **R3-cleanup** Cleanup must not mask success (post-merge, #573) | Resolved | `pdf_renderer.py:562-577` — `finally` wraps `context.close()` and `browser.close()` each in `try/except` with debug logging (`:572`, `:577`). | none |
| **R3-test-relax** CI-stable nav-timeout assertion | Resolved | `test_pdf_renderer.py:452` — `assert 0 < goto_kwargs["timeout"] <= int(renderer._render_timeout * 1000)` (real contract, not the brittle exact `12500`). | none |
| **B1** Non-Playwright exception chains in serverless browser-PDF flow (surfaced Pass 1) | Resolved (`f70c88ec4`) | `serverless/adr.py`: the setup path now `except ImproperlyConfigured: … raise ImproperlyConfiguredError(…) from None` (no Django chain); the browser-PDF template-render failure now `self._logger.debug("Browser PDF template rendering failed.", exc_info=True)` then `raise ADRException("Report rendering failed.") from None` (generic, trace logged, no chain, no `{e}`). Surgically scoped: non-browser-PDF render/PPTX/WeasyPrint paths (`:1245`, `:1302`, `:1349`, `:1653`, `:1817`) correctly untouched. | none |
| **B2** CHANGELOG "Added" line named the engine (surfaced Pass 1) | Resolved (`f70c88ec4`) | `CHANGELOG.md` now reads "…through a local **browser render pass**…" (was "Playwright Chromium render pass"). | none |

## New Issues Introduced

**None.** Pass 1's rename / `from None` / cleanup changes introduced nothing (re-verified green). Pass 2's fix (`f70c88ec4`) is surgical and safe: the affected Docker-gated tests assert only exception **type** + message **substring** (`test_get_database_config_before_setup_raise` → `pytest.raises(ImproperlyConfiguredError)`; `test_render_report_as_browser_pdf_render_failure` → `match="Report rendering failed"`), never the chain or `{e}` detail, so the `from None` + generic-message change does not break them, and no test file was touched.

## Pass 3 — B1a logging resolved + logger-level defect found & fixed (`667da2a7f`, pushed)

The Pass-2 "B1a logging asymmetry" observation was addressed on maintainer request ("I want the Django context logged"). Implementing it uncovered a real defect and a decision:

- **Defect found (verification caught it before shipping).** The obvious fix — log via `.debug(exc_info=True)` to match B1b — **never emits**. `get_logger()` calls `logging.getLogger()` and unconditionally `setLevel(logging.ERROR)` on every call (plus a `NullHandler` by default), so DEBUG records are dropped at the logger's ERROR threshold. Proven empirically: capturing root-logger records while hitting the pre-setup path yielded **0** records with `.debug`. So B1b's existing trace and the render_pdf no-leak `.debug` traces were **all dead** too.
- **Decision (maintainer chose "error-level; align all").** Raised the six browser-PDF "log the trace for debugging" no-leak handlers from `.debug(exc_info=True)` → `.error(exc_info=True)` so the traces actually surface when the caller enables logging (they stay silent by default via the NullHandler). Sites: `serverless/adr.py` (get_database_config Django trace, template-render failure, render_pdf wrapper), `pdf_renderer.py` (render_pdf timeout + catch-all), `report_remote_server.py` (export catch-all).
- **Left untouched (correctly out of scope):** best-effort cleanup logs (context/browser close in `finally`; general `_tmp_dirs` cleanup) and the `_evaluate_ready_step` timing debug logs (asserted by existing unit tests).
- **Fresh evidence:** re-running the capture now yields **1 record at ERROR with the Django traceback attached** (was 0); `ruff` clean; smoke OK; `test_get_database_config_before_setup_raise` + the focused browser-PDF/cookie/auth suite pass; the three `_evaluate_ready_step` debug-assertion tests are untouched (their logs weren't changed) and run in CI.

**Status: Resolved.** No residual items.

## Remaining Blocking Issues

**None.** All maintainer-mandated (R2) corrections and all original must-fix items are resolved with fresh evidence.

## Remaining Non-Blocking Issues

**None.** B1 and B2 — the only two residual items from Pass 1 — were resolved in `f70c88ec4`. The B1a logging note above is informational and requires no action.

## Workflow Artifact & Process Notes

- **`GPT_REVIEW_FIX_PROMPT.md` is absent.** No fix-prompt artifact was ever authored, because this was not actually a GPT-fix workflow — fixes came from direct maintainer chat feedback. Per the phase spec, this is called out as an **upstream (phase 04) gap**: the review/request phase did not produce a durable fix-prompt. It did **not** block resolution here (each finding was independently verified against code), but the expected artifact trail is incomplete. Per the spec, this phase does **not** author `GPT_REVIEW_FIX_PROMPT.md`; only phase 04 should.
- **`FEATURE_SPEC_AND_PLAN.md` is absent.** The de-facto plan lived in `local_docs/pdfex/FOLLOWUP.md` (now removed) and `BROWSER_PDF_CORE_AUDIT.md` (present, aspirational).

## Fresh Verification Evidence

**Pass 2 (post `f70c88ec4`):**
- `ruff check` on `serverless/adr.py` + the three other core files → **All checks passed!**
- `tests/smoketest.py` → **smoke OK**.
- Focused non-Docker suite → **18 passed, 86 deselected** (unchanged; the commit touched no test files).
- Fresh sweep: **no** "Playwright"/"Chromium" in any raised `ADRException` message across the source **or** in the `CHANGELOG.md` "Added" entry / render-pass wording.
- Source inspection confirmed the B1 fix and its scope containment; the affected `test_adr.py` tests (`get_database_config_before_setup_raise`, `render_report_as_browser_pdf_render_failure`) assert type/substring only and remain valid — they run under the Docker fixture in CI.

**Pass 1 (carried forward, still valid — those files unchanged in Pass 2):**
- Behavioral scratch: remote renderer resolved the packed binary and set `PLAYWRIGHT_BROWSERS_PATH`; launch `Error` and nav `TimeoutError` produced clean ADR messages with `__cause__ is None`, `__suppress_context__ is True`, and no "playwright" in the formatted traceback.
- `test_pdf_renderer.py` (T1/T5/R3-relax + renderer no-leak/threading) runs under a `scope="module", autouse=True` Docker fixture → executes in CI; premises verified via the scratch run and source inspection.

## Required Next Action

**Proceed to the final `REVIEW.md` / `WALKTHROUGH.md` refresh — zero residual items.** All valid blocking and non-blocking findings, including Pass-1's B1/B2, are resolved with fresh evidence; no return to phase 04 is required and no new fix pass is needed. The `REVIEW.md`/`WALKTHROUGH.md` finalize step only needs to fold in a short Pass-2 note recording the `f70c88ec4` B1/B2 resolution. The B1a logging asymmetry is informational only — mention it to the author if desired, but it is not a required fix.
