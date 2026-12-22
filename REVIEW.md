# Review

- Created by: Claude Opus (phase 04, post-implementation review)
- Created at: 2026-08-07 15:37 (UTC-4)
- Updated at: 2026-08-07 15:37 (UTC-4)

Branch reviewed: `fix/browser-pdf-shadow-root-capture`
Compared against: `origin/main` (merge base `4e3804ea4`)
Files changed (2):

- `src/ansys/dynamicreporting/core/utils/pdf_renderer.py`
- `tests/serverless/test_pdf_renderer.py`

Commits in scope:

- `2d00dd0e2` fix browser PDF capture styles for shadow-root panels
- `9d55ab3a9` fix browser PDF fit for titled media panels
- `779560d14` fix browser PDF media viewport budgets

## Verdict

Request changes.

The production logic is sound and backwards compatible. Two issues in the changed test file will fail CI and block the merge, and both are proven with fresh command output:

- `test_wait_for_render_ready_matches_print_pdf_step_set` asserts 8 readiness steps, but the code now runs 9.
- `ruff format --check` reports the test file "would be reformatted" (three over-length assert lines).

Both are corrections to the existing test file, not new test coverage. Fix those two and the branch is ready.

## Plan Compliance

No locked planning artifact is checked into the repo. I searched for `FEATURE_SPEC_AND_PLAN.md`, `SPEC.md`, `IMPLEMENTATION_PLAN.md`, `PLAN*.md`, `DRAFT_PLAN.md`, and `GPT_EXECUTION_PROMPT.md` across the whole tree and found none. Only standard repo docs exist (`AGENTS.md`, `CONTRIBUTING.md`, `README.rst`, etc.).

With no checked-in plan, I assessed against the stated intent in the three commit messages and against `AGENTS.md`. Each commit does what its message claims:

- `2d00dd0e2`: mirrors the capture stylesheet into open shadow roots and adds a panel-body anti-split rule. Matches the code at `pdf_renderer.py:710-779`.
- `9d55ab3a9`: keeps titled image/animation/scene media inside the viewport via `max-height` bound to a custom property. Matches `pdf_renderer.py:715-739`.
- `779560d14`: measures per-item chrome and assigns a viewport-height budget. Matches `_apply_pdf_media_viewport_fit` at `pdf_renderer.py:1327-1399`.

No scope creep in production code. The change stays inside the browser-PDF renderer and its test file. The only compliance gap is that the third commit added a readiness step without updating the test that enumerates the step set (see B1).

## Blocking Issues

### B1. Readiness-step lock-in test is now broken (9 steps vs 8 expected)

`_wait_for_render_ready` calls `_apply_pdf_media_viewport_fit` as its final action:

```1322:1325:src/ansys/dynamicreporting/core/utils/pdf_renderer.py
        self._apply_pdf_media_viewport_fit(page, deadline=deadline)

        self._logger.info("Browser render readiness checks completed.")
```

`_apply_pdf_media_viewport_fit` runs a step named `"Media viewport fit"` through `_evaluate_ready_step`:

```1327:1332:src/ansys/dynamicreporting/core/utils/pdf_renderer.py
    def _apply_pdf_media_viewport_fit(self, page: Any, *, deadline: float) -> None:
        """Measure media-item chrome and assign a per-item viewport-height budget."""
        self._evaluate_ready_step(
            page,
            step_name="Media viewport fit",
            deadline=deadline,
```

The existing test patches `_evaluate_ready_step` and asserts an exact list of 8 names, without `"Media viewport fit"`:

```1309:1318:tests/serverless/test_pdf_renderer.py
    assert step_names == [
        "FOUC gate",
        "FOUC transition",
        "Web fonts",
        "MathJax",
        "Plotly charts",
        "Images",
        "Videos",
        "Double requestAnimationFrame",
    ]
```

Because the patch replaces the instance method, the call inside `_apply_pdf_media_viewport_fit` is also captured, so the list has 9 entries. The assertion fails.

Evidence (runtime reproduction, no files created, no code changed):

```text
STEP_COUNT 9
STEPS ['FOUC gate', 'FOUC transition', 'Web fonts', 'MathJax', 'Plotly charts', 'Images', 'Videos', 'Double requestAnimationFrame', 'Media viewport fit']
MATCHES_8_STEP_ASSERTION False
```

Root cause: commit `779560d14` added a ninth step but did not update this lock-in test. `git show 779560d14 -- tests/serverless/test_pdf_renderer.py` contains no `step_name` or `Media viewport fit` change.

Required fix (existing-test correction, in scope): add `"Media viewport fit"` as the ninth entry in the expected list. Keep the media-fit step routed through `_evaluate_ready_step`; reusing the shared deadline is the author's design and should stand. Do not restructure production code to dodge the test.

### B2. `ruff format --check` fails on the changed test file (CI style gate)

The pre-commit config runs `ruff-format` and `ruff-check` (`.pre-commit-config.yaml:21-25`), and `pyproject.toml` sets `line-length = 100` (`pyproject.toml:196`). Three added assert lines exceed 100 characters and are not wrapped, so `ruff format` would rewrite them.

Evidence:

```text
$ uv run ruff format --check --diff src/.../pdf_renderer.py tests/serverless/test_pdf_renderer.py
--- tests\serverless\test_pdf_renderer.py
+++ tests\serverless\test_pdf_renderer.py
@@ -1071,12 +1071,20 @@
-    assert computed_styles["titledSceneWrap"]["maxHeight"] == computed_styles["titledSceneWrap"]["mediaBudget"]
+    assert (
+        computed_styles["titledSceneWrap"]["maxHeight"]
+        == computed_styles["titledSceneWrap"]["mediaBudget"]
+    )
... (same for titledSceneViewer and titledImage) ...
1 file would be reformatted, 1 file already formatted
```

`ruff check` passes (`All checks passed!`), and `pdf_renderer.py` is already formatted. Only the test file's three long assert lines (`tests/serverless/test_pdf_renderer.py:1074`, `:1076`, `:1079`) need wrapping.

Required fix (existing-test correction, in scope): run `uv run ruff format tests/serverless/test_pdf_renderer.py` (or wrap the three asserts by hand to match ruff's output), then confirm with `uv run ruff format --check`.

Note on both B1 and B2: they share one root cause. Focused tests and pre-commit were not run before the commits, which `AGENTS.md` and the engineering contract require on every commit. Running `uv run pre-commit run --all-files` plus the focused `pdf_renderer` tests before committing would have caught both.

## Non-Blocking Issues

### N1. `margin: 0 auto` does nothing on `display: inline-block` media, and is applied inconsistently

The media rules set `display: inline-block` and `margin: 0 auto`:

```715:732:src/ansys/dynamicreporting/core/utils/pdf_renderer.py
                adr-data-item img.img-fluid,
                adr-data-item video.img-fluid,
                .ansys-nexus-proxy {
                    display: inline-block !important;
                    width: auto !important;
                    max-width: 100% !important;
                    max-height: var(--adr-pdf-media-max-height, 100vh) !important;
                    margin: 0 auto !important;
                    object-fit: contain !important;
                }

                adr-data-item .avz-viewer {
                    display: inline-block !important;
                    width: auto !important;
                    max-width: 100% !important;
                    max-height: var(--adr-pdf-media-max-height, 100vh) !important;
                    margin: 0 auto !important;
                }
```

For an inline-block box, `margin-left: auto` and `margin-right: auto` resolve to 0, so `margin: 0 auto` does not center the media. Centering an inline-block needs `text-align: center` on the parent. The `ansys-nexus-viewer` rule (`pdf_renderer.py:734-739`) omits `margin: 0 auto` entirely, so the three media rules are already inconsistent.

Impact: cosmetic only. The height-fit goal (the actual fix) does not depend on centering. Classifying as non-blocking because there is no functional regression and no stated centering requirement.

Suggestion: either drop `margin: 0 auto` from the two rules that carry it, or, if centering is wanted, add `text-align: center` on the item wrapper and keep it in one place. Pick one and apply it consistently across all three media rules.

### N2. `object-fit: contain` on `.ansys-nexus-proxy` is inert

`object-fit` applies to replaced elements such as `<img>` and `<video>`. `.ansys-nexus-proxy` is a container element, not a replaced element, so `object-fit: contain` at `pdf_renderer.py:723` has no effect on it. It does work for the `img.img-fluid` and `video.img-fluid` selectors sharing that rule.

Impact: harmless dead declaration for the proxy selector.

Suggestion: leave it (it is correct for the img/video selectors in the same group) or split the proxy selector into its own rule without `object-fit`. Low priority.

### N3. Viewer display/sizing rules narrowed from global to `adr-data-item`-scoped

Before this change, `.avz-viewer` and `ansys-nexus-viewer` received `display: block` and `max-height: none` from global selectors. Now `display: inline-block` and the bounded `max-height` apply only when the viewer is a descendant of `adr-data-item` (`pdf_renderer.py:726-739`). The global break-inside protection for `.avz-viewer, ansys-nexus-viewer` is retained (`pdf_renderer.py:648-667`), and `overflow: visible` for them is retained (`pdf_renderer.py:679-682`).

Impact: a viewer rendered outside an `adr-data-item` no longer gets an explicit `display` override during capture. In current ADR markup, viewers are nested inside `adr-data-item`, so the risk is low, and the width-probe selector list already assumes `ansys-nexus-viewer` is the interesting node.

Suggestion: confirm ADR never renders `.avz-viewer`/`ansys-nexus-viewer` outside an `adr-data-item` in browser-PDF-eligible reports. If it can, decide whether those cases still need a display override. This is a verification item, not a required change.

## Backwards Compatibility

No break found. Backwards compatibility is preserved:

- No public API changed. The renderer classes (`_BasePlaywrightPDFRenderer`, `_OfflinePlaywrightPDFRenderer`, `_ReportURLPlaywrightPDFRenderer`) and the new method `_apply_pdf_media_viewport_fit` are all underscore-private. Public PDF entry points documented in `doc/source` (`export_report_as_pdf`, template render to PDF) keep the same signatures and semantics.
- The behavior change is intentional and improving: media is now bounded to a viewport-height budget so it does not split across PDF pages, and panel headings stay with their bodies. Previously media had `max-height: none` and could overflow. The new behavior is equal-or-better in every orientation (see N4 for a residual landscape limitation, which is still no worse than before).

## Public API Review

No public API added or changed, so there is nothing new to name, document, or blend into the existing surface. `_apply_pdf_media_viewport_fit` follows the private naming and keyword-only `deadline` convention already used by `_wait_for_render_ready` and `_evaluate_ready_step`, so it fits the module.

## Performance / Complexity Review

Acceptable. The two new browser-side passes each run once per render and are linear in DOM size:

- Shadow-root injection (`pdf_renderer.py:751-779`) walks `document.querySelectorAll("*")` once, then recurses into each open shadow root with another `querySelectorAll("*")`. Total work is O(number of elements across the light DOM and open shadow trees). A `data-adr-pdf-capture-style` marker prevents duplicate `<style>` insertion.
- `_apply_pdf_media_viewport_fit` (`pdf_renderer.py:1382-1395`) iterates `adr-data-item[data-item-type]` once and, per media item, its media descendants. Bounded by the number of rendered items. `getBoundingClientRect` reads may trigger layout, but they run after readiness settles and only for media items, so there is no repeated reflow loop.

No quadratic patterns, no unbounded waits, no busy-loops. The media-fit script returns `Promise.resolve()` after synchronous work, so it adds no extra wall-clock wait to the shared render deadline.

## Source Documentation Grounding

Playwright and MathJax usages remain grounded and current:

- `page.add_style_tag(content=...)`, `page.evaluate(script, arg)`, and `page.emulate_media(media="screen")` are documented Playwright sync APIs, used the same way the surrounding code already used them.
- The browser-side code uses standard DOM APIs (`attachShadow`/`shadowRoot`, `ShadowRoot`, `getBoundingClientRect`, `getComputedStyle`, `CSS custom properties`, `closest`). `element.shadowRoot` returning only open roots is expected and is called out in the code comment.
- No new third-party dependency. No outdated API observed in the diff.

## Code Quality / Readability

Good overall. The capture CSS and the two new browser scripts read clearly, and the added comment block at `pdf_renderer.py:628-632` explains why panel bodies need their own anti-split rule and how the media budget custom property is consumed.

Minor readability notes are covered under N1 and N2. One optional clarity suggestion: `_apply_pdf_media_viewport_fit` measures layout and mutates inline styles, which is a different job from the "wait for a signal" steps around it. The name and its placement inside the readiness loop are acceptable because it reuses the shared deadline, but a one-line comment at the call site explaining that it is a layout-fit pass (not a readiness wait) would help a first-time reader. See Suggestions S1.

## Python Typing Review

Compliant. The only added Python function is:

```1327:1327:src/ansys/dynamicreporting/core/utils/pdf_renderer.py
    def _apply_pdf_media_viewport_fit(self, page: Any, *, deadline: float) -> None:
```

- `page: Any` matches the module-wide convention for Playwright objects (every other method types Playwright handles as `Any`).
- `deadline: float` and `-> None` are accurate.
- No new class attribute, instance attribute, or module-level state was introduced, so nothing else needs annotation.
- No local-variable annotations were added, and none is needed. `ruff check` passes, so no configured type/lint rule is unsatisfied.

No overly complex or crowded annotations. Nothing to flag.

## Reuse / DRY / Duplication

Good reuse. `_apply_pdf_media_viewport_fit` delegates to the existing `_evaluate_ready_step`, so it inherits the shared deadline enforcement and duration logging instead of re-implementing them. The shadow-root injection reuses the exact `capture_css` string that was passed to `add_style_tag`, so the light DOM and shadow DOM get identical rules from one source.

Minor: the three media rules (N1) repeat `display/width/max-width/max-height`. Consolidating is possible but they differ in `margin`/`object-fit`, so the current split is defensible. Not worth a change on its own.

## Assumptions Surfaced

The browser scripts encode these assumptions. All are safe (they degrade to a full-viewport budget or a no-op rather than failing):

- Media items carry `data-item-type` in `{image, anim, scene}` (`pdf_renderer.py:1334`, `:1382-1384`). Other item types are skipped.
- Titled media lives inside an `adr-panel`, or inside a `section.adr-container` preceded by a heading (`pdf_renderer.py:1357-1377`). If neither is present, the budget falls back to full viewport height.
- Shadow roots are open; closed roots are invisible to `element.shadowRoot` and are skipped by design (`pdf_renderer.py:756-758`, comment at `:748-750`).
- A negative computed budget (chrome taller than the viewport) is clamped to at least 1px by `Math.max(1, Math.floor(budgetPx))` (`pdf_renderer.py:1343`).

## Assert Usage

No `assert` in production code. All `assert` statements are in `tests/serverless/test_pdf_renderer.py`, which is correct, and `ruff` allows `S101` in `tests/*` per `pyproject.toml:225-226`.

## Cross-Platform Review

Cross-platform safe (Linux and Windows). The change is CSS, browser-side JavaScript, and one Python method with no OS-specific behavior. It adds no filesystem paths, no shell calls, and no platform branches. Tests use inline `data:` images and existing `tmp_path`/`as_uri()` helpers that already work on both platforms.

## Test Review

Scope: three test functions were touched or added; one untouched test is now broken by the production change.

- `test_apply_pdf_capture_styles_targets_plot_containers` (`tests/serverless/test_pdf_renderer.py:738-775`): asserts the injected CSS and the shadow-root script contain the required selectors and that the CSS is passed as the second `evaluate` argument. It mocks `page` (a collaborator), not the method under test, so it complies with the "do not mock the subject" rule. For a CSS-injection method the stylesheet text is the observable behavior, so these string assertions are an acceptable contract test. The negative assertion `"calc(100vh - 160px)" not in css` (`:765`) is a reasonable guard against the old hardcoded-offset approach returning.
- `test_apply_pdf_capture_styles_take_effect_under_screen_media` (`:778-1087`): a real-browser test extended to cover the panel body, titled scene, and titled image budgets. It checks computed styles (observable behavior). It hardcodes the 900px viewport height in three places, which couples the `"900px"` assertions to the viewport literal; acceptable for a layout test, and it is internally self-consistent. This is where B2's over-length lines live.
- `test_apply_pdf_capture_styles_take_effect_inside_shadow_roots` (`:1090-1170`, new): a real-browser test that builds an open shadow root, runs `_apply_pdf_capture_styles`, then verifies the injected marker style exists and the break rules apply inside the shadow tree. Single clear behavior, observable assertions, uses the existing `_simple_renderer` helper. Good regression coverage for commit `2d00dd0e2`.
- `test_wait_for_render_ready_matches_print_pdf_step_set` (`:1296-1318`, not modified): broken by the production change. See B1.

Coverage gap (non-blocking): no test asserts `"Media viewport fit"` is part of the readiness sequence, and no test exercises `_apply_pdf_media_viewport_fit` against a media item that lives inside a shadow root (see N5). Authoring new coverage is deferred to phase 09; B1 only requires correcting the existing enumerator.

I did not run the real-browser tests. They are gated behind the module-scoped autouse fixture `_use_product_playwright_browser` (`:205-216`), which requires a product-shipped Playwright browser (a live ADR service or a local product install). I substantiated B1 with a direct runtime reproduction of the method logic instead, and B2 with `ruff format --check`, neither of which needs a browser.

## Documentation Review

Documentation checkpoint result: Not applicable, grounded in the branch.

Material changed behaviors:

1. Media items are bounded to a per-item viewport-height budget in browser PDF.
2. Panel headings and bodies are kept together across page breaks.
3. Capture CSS is mirrored into open shadow roots.

I searched `doc/` for `pdf`, `browser`, `Playwright`, and `pdf_renderer`. The only `pdf` mentions are unrelated to this behavior:

- `doc/source/lowlevelapi/ServerObject.rst:186` documents `export_report_as_pdf(...)`, whose signature and "produce a PDF" contract are unchanged.
- `doc/source/api_docs_serverless.rst:95` lists PDF as an output format at a high level.
- `doc/source/lowlevelapi/TemplateObjects.rst:845` and `doc/source/index.rst:150` are unrelated (a div-inclusion property and a cheat-sheet link).

No durable document describes browser-PDF pagination, media fitting, or shadow-root capture, and no public signature or documented contract changed. So there is no durable documentation to update for this change. The added in-code comments are developer-facing and do not substitute for durable docs; none is required here. Per the contract, the changelog is out of scope.

If the maintainers later decide browser-PDF fidelity behavior should be user-documented, that is a new docs task, not a gap introduced by this branch.

## Suggestions

Optional only. None of these is required in the review-fix pass.

- S1. Add a one-line comment at the `_apply_pdf_media_viewport_fit` call site (`pdf_renderer.py:1323`) noting it is a layout-fit pass that reuses the readiness deadline, so a first-time reader does not mistake it for a wait-for-signal step.
- S2 (follow-up, N4). The media budget is derived from the fixed 1600x900 browser viewport (`window.innerHeight` = 900), not the actual PDF page's usable height. In portrait A4 this is conservative and fits. In landscape (page height 210mm, roughly 718px usable) or with large custom margins, tall media capped near 900px could still exceed one page. This is not a regression (media was previously unbounded), so it is a candidate follow-up: derive the budget from the target page height and margins rather than the viewport.
- S3 (follow-up, N5). `_apply_pdf_media_viewport_fit` uses `document.querySelectorAll('adr-data-item[data-item-type]')`, which does not pierce shadow roots, so media items inside open shadow roots keep the `100vh` CSS fallback instead of a chrome-adjusted budget. The shadow-root CSS injection already handles styling there; a follow-up could extend the measurement walk into open shadow roots for parity, and add a short comment recording the current limitation.
