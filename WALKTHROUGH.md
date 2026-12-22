# Walkthrough

- Created by: Claude Opus (phase 04, post-implementation review)
- Created at: 2026-08-07 15:37 (UTC-4)
- Updated at: 2026-08-07 15:37 (UTC-4)

This document explains every change on `fix/browser-pdf-shadow-root-capture` line by line, for a reader with no prior context on this code. Each code block shows the real code; the numbered list under it explains each line in plain English.

## Background you need before reading the code

`pdf_renderer.py` turns an ADR (Ansys Dynamic Reporting) report into a PDF by driving a headless Chromium browser through Playwright. It works in two phases:

- Phase A ("live/screen" pass): open the report in a fixed 1600x900 browser window, wait until everything finished rendering (fonts, plots, images, math), and inject extra CSS so the layout is print-friendly.
- Phase B ("paged" pass): call `page.pdf(...)`, which asks Chromium to slice the rendered page into paper-sized pages.

A common problem: a tall image, 3D viewer, or plot can land across a page boundary and get cut in half, or a section title can end up at the bottom of one page while its content moves to the next. This branch improves that in three ways:

1. It mirrors the print CSS into "shadow roots" (isolated DOM subtrees that ADR uses for panels), because CSS added to the main page does not reach inside them.
2. It caps each media item's height to what fits in the visible window, using a CSS variable.
3. It measures how much vertical space a title and padding take around each media item, then sets that CSS variable so a titled item plus its title fit together on one page.

Key terms:

- Shadow DOM / shadow root: a self-contained DOM subtree attached to an element. Styles from the main document do not cross into an open shadow root, so you must inject styles into each one.
- CSS custom property (variable): a value like `--adr-pdf-media-max-height` you set on an element and read elsewhere with `var(...)`. It inherits to descendants.
- `break-inside: avoid`: asks the browser not to split this box across pages.
- Viewport height (`window.innerHeight`): the visible window height in CSS pixels; here it is 900 because Phase A fixes the window to 1600x900.

The change touches two files:

- `src/ansys/dynamicreporting/core/utils/pdf_renderer.py` (production)
- `tests/serverless/test_pdf_renderer.py` (tests)

---

## File 1: `src/ansys/dynamicreporting/core/utils/pdf_renderer.py`

All production changes live in the method `_apply_pdf_capture_styles` (the CSS injection) and the new method `_apply_pdf_media_viewport_fit` (the measurement pass), plus one call site inside `_wait_for_render_ready`.

### Change 1A: the capture CSS is now stored in a variable

Before, the CSS string was passed straight into `page.add_style_tag(content="...")`. Now it is assigned to a local variable `capture_css` first, so the same string can be reused twice: once for the main page, once for every shadow root.

```python
capture_css = """
        adr-data-item,
        .nexus-plot,
        .nexus-plot > .plot-container,
        .js-plotly-plot,
        .plot-container,
        .svg-container {
            display: block !important;
        }
```

Line by line:

- `capture_css = """`: start a multi-line Python string holding the whole stylesheet. Storing it in a variable is the key refactor; it lets the code inject the identical CSS into shadow roots later.
- `adr-data-item,` ... `.svg-container {`: a list of CSS selectors for ADR item wrappers and plot containers.
- `display: block !important;`: force these to be block-level so they stack vertically and size predictably. `!important` beats the report's own styles during capture.

What changed here versus `main`: `.avz-viewer` and `ansys-nexus-viewer` (the 3D/animation viewers) used to be in this `display: block` group. They were removed from it, because they now get `display: inline-block` in the new media rules (Change 1D). This is the scoping narrowing noted as N3 in `REVIEW.md`.

### Change 1B: split the "overflow/max-height" rule so viewers can be height-capped

```python
        adr-data-item,
        .nexus-plot,
        .plot-container,
        .svg-container,
        .main-svg,
        .table-responsive {
            overflow: visible !important;
            max-height: none !important;
        }

        .avz-viewer,
        ansys-nexus-viewer {
            overflow: visible !important;
        }
```

Line by line:

- First block selectors (`adr-data-item` ... `.table-responsive`): content containers that must never clip their children during capture.
- `overflow: visible !important;`: do not hide anything that sticks out of the box.
- `max-height: none !important;`: remove any height ceiling so these containers grow to fit content.
- `.avz-viewer,` / `ansys-nexus-viewer {`: the viewers are now in their own block.
- `overflow: visible !important;`: viewers still must not clip.
- Note the viewers block deliberately does NOT set `max-height: none`. That is the point: the media rules in Change 1D give them a bounded `max-height`, and keeping `max-height: none` here would cancel that out. On `main`, viewers shared the `max-height: none` line, so they could not be height-capped.

### Change 1C: keep a panel header together with its body

```python
        header + section.adr-panel-body {
            break-inside: avoid !important;
            page-break-inside: avoid !important;
        }
```

Line by line:

- `header + section.adr-panel-body {`: select a `section.adr-panel-body` that directly follows a `header` (the `+` is the "adjacent sibling" combinator). This targets an ADR panel's body that sits right after its heading.
- `break-inside: avoid !important;`: ask the browser not to split the panel body across a page.
- `page-break-inside: avoid !important;`: the older property name for the same request, kept for compatibility with how Chromium applies these during PDF layout.

This complements an existing rule (`header:has(+ section.adr-panel-body) { break-after: avoid }`) that keeps the header from being stranded at the bottom of a page. Together they try to keep header and body on the same page.

### Change 1D: cap media height using a CSS variable

```python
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

        adr-data-item ansys-nexus-viewer {
            display: inline-block !important;
            width: auto !important;
            max-width: 100% !important;
            max-height: var(--adr-pdf-media-max-height, 100vh) !important;
        }
```

Line by line (the three rules share most declarations):

- `adr-data-item img.img-fluid,`: images inside an ADR item.
- `adr-data-item video.img-fluid,`: videos (animation frames) inside an ADR item.
- `.ansys-nexus-proxy {`: the placeholder box shown for a 3D scene proxy.
- `display: inline-block !important;`: lay the media out as an inline-block so it sizes to its content and can be centered by a text-aligned parent.
- `width: auto !important;`: let width follow the natural aspect ratio instead of stretching.
- `max-width: 100% !important;`: never wider than the available column.
- `max-height: var(--adr-pdf-media-max-height, 100vh) !important;`: the important line. Cap height to the CSS variable `--adr-pdf-media-max-height`. If that variable is not set, fall back to `100vh` (the full window height). Change 1G sets this variable per item.
- `margin: 0 auto !important;`: intended to center the media. Note: this does nothing for `inline-block` boxes (see N1 in `REVIEW.md`); auto side margins resolve to 0 for inline-block.
- `object-fit: contain !important;`: for `<img>`/`<video>`, scale to fit the box while preserving aspect ratio. It has no effect on `.ansys-nexus-proxy`, which is not a replaced element (N2 in `REVIEW.md`).
- The `adr-data-item .avz-viewer` rule repeats the same sizing for animation viewers, with `margin: 0 auto` but no `object-fit`.
- The `adr-data-item ansys-nexus-viewer` rule repeats the sizing for 3D viewers, with neither `margin` nor `object-fit`. The three rules are therefore slightly inconsistent, which is the cosmetic N1 finding.

### Change 1E: apply the CSS to the main page, then mirror it into every open shadow root

```python
        page.add_style_tag(content=capture_css)
        # ADR frequently renders panel markup inside open shadow roots. Mirror the same
        # capture stylesheet there so host-document pagination rules also apply to panel
        # headings, body containers, and browser-rendered items nested below them.
        page.evaluate(
            """(cssText) => {
                const styleAttribute = "data-adr-pdf-capture-style";

                const injectIntoShadowRoot = (shadowRoot) => {
                    if (!(shadowRoot instanceof ShadowRoot)) {
                        return;
                    }
                    if (!shadowRoot.querySelector(`style[${styleAttribute}="1"]`)) {
                        const style = document.createElement("style");
                        style.setAttribute(styleAttribute, "1");
                        style.textContent = cssText;
                        shadowRoot.prepend(style);
                    }
                    for (const element of shadowRoot.querySelectorAll("*")) {
                        if (element.shadowRoot) {
                            injectIntoShadowRoot(element.shadowRoot);
                        }
                    }
                };

                for (const element of document.querySelectorAll("*")) {
                    if (element.shadowRoot) {
                        injectIntoShadowRoot(element.shadowRoot);
                    }
                }
            }""",
            capture_css,
        )
```

Line by line:

- `page.add_style_tag(content=capture_css)`: add the stylesheet to the main document, exactly as before. This alone does not reach into shadow roots.
- The three comment lines: explain why the next block exists: ADR panels live in open shadow roots, and main-document CSS does not cross into them.
- `page.evaluate(`: run a JavaScript function inside the page. Playwright passes the second Python argument (`capture_css`) into the function as `cssText`.
- `"""(cssText) => {`: the JS function receives the CSS text.
- `const styleAttribute = "data-adr-pdf-capture-style";`: a marker attribute name used to tag styles this code injects, so it never injects twice.
- `const injectIntoShadowRoot = (shadowRoot) => {`: define a helper that injects the CSS into one shadow root and recurses into nested ones.
- `if (!(shadowRoot instanceof ShadowRoot)) { return; }`: safety guard: do nothing unless the argument really is a shadow root.
- `if (!shadowRoot.querySelector(`style[${styleAttribute}="1"]`)) {`: only inject if this shadow root does not already carry a marked style (idempotency).
- `const style = document.createElement("style");`: create a new `<style>` element.
- `style.setAttribute(styleAttribute, "1");`: mark it with the attribute so the guard above recognizes it next time.
- `style.textContent = cssText;`: put the full capture CSS inside the style element.
- `shadowRoot.prepend(style);`: insert it at the top of the shadow root so its rules are present for that subtree.
- `for (const element of shadowRoot.querySelectorAll("*")) {`: walk every element inside this shadow root.
- `if (element.shadowRoot) { injectIntoShadowRoot(element.shadowRoot); }`: if any of them hosts its own (open) shadow root, recurse into it. This is needed because `querySelectorAll` does not cross shadow boundaries on its own.
- `for (const element of document.querySelectorAll("*")) {`: back at top level, walk every element in the main document.
- `if (element.shadowRoot) { injectIntoShadowRoot(element.shadowRoot); }`: for each element that hosts an open shadow root, inject into it (which then recurses).
- `capture_css,`: the Python-side argument passed into the JS as `cssText`.

Note: `element.shadowRoot` returns a value only for open shadow roots; closed ones read as `null` and are skipped. ADR uses open roots, and the new test confirms injection there.

### Change 1F: call the new measurement pass at the end of the readiness sequence

Inside `_wait_for_render_ready`, after the eight existing readiness steps (FOUC gate, FOUC transition, Web fonts, MathJax, Plotly charts, Images, Videos, Double requestAnimationFrame):

```python
        self._apply_pdf_media_viewport_fit(page, deadline=deadline)

        self._logger.info("Browser render readiness checks completed.")
```

Line by line:

- `self._apply_pdf_media_viewport_fit(page, deadline=deadline)`: run the new pass that measures each media item and sets its height budget. It shares the same `deadline` so it counts against the one render-time budget.
- `self._logger.info("Browser render readiness checks completed.")`: unchanged log line marking the end of readiness.

Consequence to notice: this adds a ninth call through `_evaluate_ready_step` (the media-fit pass is named "Media viewport fit"). The test `test_wait_for_render_ready_matches_print_pdf_step_set` still lists only eight step names, so it now fails. That is blocking issue B1 in `REVIEW.md`.

### Change 1G: the new method `_apply_pdf_media_viewport_fit`

This is the measurement pass. It runs a JavaScript function that, for each media item, computes how much window height is left after the item's surrounding title and padding ("chrome"), then writes that number into the `--adr-pdf-media-max-height` variable the CSS reads.

```python
    def _apply_pdf_media_viewport_fit(self, page: Any, *, deadline: float) -> None:
        """Measure media-item chrome and assign a per-item viewport-height budget."""
        self._evaluate_ready_step(
            page,
            step_name="Media viewport fit",
            deadline=deadline,
            wait_script="""() => {
                const mediaItemTypes = new Set(['image', 'anim', 'scene']);
                const headingSelector = 'h1, h2, h3, h4, h5, h6';
```

Line by line (Python wrapper):

- `def _apply_pdf_media_viewport_fit(self, page: Any, *, deadline: float) -> None:`: private method. `page` is the Playwright page (typed `Any`, matching the module). `deadline` is keyword-only and is the shared render deadline. Returns nothing.
- The docstring states its job: measure chrome, assign a per-item height budget.
- `self._evaluate_ready_step(`: reuse the existing helper that runs a JS script with the shared timeout and logs how long it took. This is why the pass is named as a "step".
- `step_name="Media viewport fit",`: the label used in logs (and the one missing from the step-set test).
- `deadline=deadline,`: enforce the same render budget.
- `wait_script="""() => {`: the JS to run.
- `const mediaItemTypes = new Set(['image', 'anim', 'scene']);`: only these ADR item types are treated as media that needs a height budget.
- `const headingSelector = 'h1, h2, h3, h4, h5, h6';`: used to detect a section title sitting before a media container.

```javascript
                const setBudget = (element, budgetPx) => {
                    if (!(element instanceof HTMLElement)) {
                        return;
                    }
                    element.style.setProperty(
                        '--adr-pdf-media-max-height',
                        `${Math.max(1, Math.floor(budgetPx))}px`
                    );
                };
```

- `const setBudget = (element, budgetPx) => {`: helper that writes the height budget onto one element.
- `if (!(element instanceof HTMLElement)) { return; }`: skip anything that is not a real element.
- `element.style.setProperty('--adr-pdf-media-max-height', ...)`: set the CSS variable inline on the element; the CSS from Change 1D reads it.
- `` `${Math.max(1, Math.floor(budgetPx))}px` ``: round the budget down to whole pixels and clamp to a minimum of 1px, so a negative or zero budget (chrome taller than the window) never produces an invalid `max-height`.

```javascript
                const getItemBudget = (item) => {
                    const viewportHeight = window.innerHeight || 0;
                    if (!(item instanceof HTMLElement) || viewportHeight <= 0) {
                        return viewportHeight;
                    }
                    const itemRect = item.getBoundingClientRect();
                    if (itemRect.width === 0 && itemRect.height === 0) {
                        return viewportHeight;
                    }
```

- `const getItemBudget = (item) => {`: helper that computes the height budget for one media item.
- `const viewportHeight = window.innerHeight || 0;`: the visible window height (900 in Phase A), or 0 if unavailable.
- `if (!(item instanceof HTMLElement) || viewportHeight <= 0) { return viewportHeight; }`: with no real element or no measurable window, return the full window height (a safe default).
- `const itemRect = item.getBoundingClientRect();`: measure where the item sits on screen.
- `if (itemRect.width === 0 && itemRect.height === 0) { return viewportHeight; }`: if the item has no layout box yet (not rendered), fall back to the full window height.

```javascript
                    const panel = item.closest('adr-panel');
                    if (panel instanceof HTMLElement) {
                        const panelRect = panel.getBoundingClientRect();
                        const topChrome = Math.max(0, itemRect.top - panelRect.top);
                        const bottomChrome = Math.max(0, panelRect.bottom - itemRect.bottom);
                        return viewportHeight - topChrome - bottomChrome;
                    }
```

- `const panel = item.closest('adr-panel');`: find the nearest enclosing `adr-panel` (a titled panel), if any.
- `if (panel instanceof HTMLElement) {`: if the item is inside a panel:
- `const panelRect = panel.getBoundingClientRect();`: measure the panel box.
- `const topChrome = Math.max(0, itemRect.top - panelRect.top);`: vertical space above the item but inside the panel (title, padding). `Math.max(0, ...)` avoids negatives.
- `const bottomChrome = Math.max(0, panelRect.bottom - itemRect.bottom);`: vertical space below the item but inside the panel.
- `return viewportHeight - topChrome - bottomChrome;`: the budget: window height minus the panel chrome, so the whole panel (title + item + padding) fits in one window height, which fits on one page.

```javascript
                    const container = item.closest('section.adr-container');
                    if (container instanceof HTMLElement) {
                        const containerRect = container.getBoundingClientRect();
                        const previous = container.previousElementSibling;
                        const titleTop = (
                            previous instanceof HTMLElement && previous.matches(headingSelector)
                        )
                            ? previous.getBoundingClientRect().top
                            : containerRect.top;
                        const topChrome = Math.max(0, itemRect.top - titleTop);
                        const bottomChrome = Math.max(0, containerRect.bottom - itemRect.bottom);
                        return viewportHeight - topChrome - bottomChrome;
                    }

                    return viewportHeight;
                };
```

- `const container = item.closest('section.adr-container');`: if the item is not in a panel, find the nearest section container.
- `if (container instanceof HTMLElement) {`: if such a container exists:
- `const containerRect = container.getBoundingClientRect();`: measure the container.
- `const previous = container.previousElementSibling;`: look at the element right before the container, because ADR emits a section title as the container's previous sibling.
- `const titleTop = (previous ... matches(headingSelector)) ? previous...top : containerRect.top;`: if that previous element is a heading, start measuring from the top of the heading; otherwise start from the top of the container.
- `const topChrome = Math.max(0, itemRect.top - titleTop);`: space above the item, counting the title if present.
- `const bottomChrome = Math.max(0, containerRect.bottom - itemRect.bottom);`: space below the item inside the container.
- `return viewportHeight - topChrome - bottomChrome;`: the budget, so title plus item fit in one window height.
- `return viewportHeight;`: if the item is in neither a panel nor a container, use the full window height.

```javascript
                for (const item of document.querySelectorAll('adr-data-item[data-item-type]')) {
                    const itemType = item.getAttribute('data-item-type');
                    if (!mediaItemTypes.has(itemType || '')) {
                        continue;
                    }

                    const budgetPx = getItemBudget(item);
                    setBudget(item, budgetPx);
                    for (const node of item.querySelectorAll(
                        'img.img-fluid, video.img-fluid, .avz-viewer, ansys-nexus-viewer'
                    )) {
                        setBudget(node, budgetPx);
                    }
                }

                return Promise.resolve();
            }""",
        )
```

- `for (const item of document.querySelectorAll('adr-data-item[data-item-type]')) {`: loop over ADR items that declare a type. Note this does not descend into shadow roots (limitation N5 in `REVIEW.md`).
- `const itemType = item.getAttribute('data-item-type');`: read the item's declared type.
- `if (!mediaItemTypes.has(itemType || '')) { continue; }`: skip items that are not image/anim/scene.
- `const budgetPx = getItemBudget(item);`: compute the height budget for this item.
- `setBudget(item, budgetPx);`: set the CSS variable on the item itself (so descendants inherit it).
- `for (const node of item.querySelectorAll('img.img-fluid, video.img-fluid, .avz-viewer, ansys-nexus-viewer')) {`: find the actual media nodes inside the item.
- `setBudget(node, budgetPx);`: set the same budget directly on each media node, so the `max-height: var(...)` rule from Change 1D resolves to a real pixel value.
- `return Promise.resolve();`: the mutations are synchronous; return an already-resolved promise so `_evaluate_ready_step` (which awaits a promise) completes immediately.

---

## File 2: `tests/serverless/test_pdf_renderer.py`

Three test functions were touched or added. A fourth existing test is now broken by the production change and was not updated (that is B1).

### Change 2A: assert the new selectors and shadow-root injection exist

In `test_apply_pdf_capture_styles_targets_plot_containers`, which calls `_apply_pdf_capture_styles` with a mocked `page` and inspects the strings passed to it:

```python
    css = page.add_style_tag.call_args.kwargs["content"]
    shadow_root_injection = page.evaluate.call_args.args[0]
    ...
    assert "header + section.adr-panel-body" in css
    assert "adr-data-item img.img-fluid" in css
    assert "adr-data-item video.img-fluid" in css
    assert "adr-data-item .avz-viewer" in css
    assert "adr-data-item ansys-nexus-viewer" in css
    assert "max-height: var(--adr-pdf-media-max-height, 100vh) !important;" in css
    assert "calc(100vh - 160px)" not in css
    ...
    assert "injectIntoShadowRoot" in shadow_root_injection
    assert page.evaluate.call_args.args[1] == css
```

Line by line (the new assertions):

- `css = page.add_style_tag.call_args.kwargs["content"]`: capture the CSS string the method passed to `add_style_tag`.
- `shadow_root_injection = page.evaluate.call_args.args[0]`: capture the JS string the method passed to `evaluate`.
- `assert "header + section.adr-panel-body" in css`: confirm the panel-body anti-split rule (Change 1C) is present.
- `assert "adr-data-item img.img-fluid" in css` (and the video/avz/nexus lines): confirm the media rules (Change 1D) are present.
- `assert "max-height: var(--adr-pdf-media-max-height, 100vh) !important;" in css`: confirm the CSS variable with its `100vh` fallback is used.
- `assert "calc(100vh - 160px)" not in css`: guard against a previous hardcoded-offset approach coming back. This documents that the fix moved from a fixed pixel offset to a measured budget.
- `assert "injectIntoShadowRoot" in shadow_root_injection`: confirm the shadow-root injection script (Change 1E) is what was passed to `evaluate`.
- `assert page.evaluate.call_args.args[1] == css`: confirm the exact same CSS string is passed as the second argument to `evaluate`, so shadow roots get identical rules.

Why this is a reasonable test: `page` is a mock (a collaborator), and the method under test is not mocked. For a CSS-injection method, the injected text is the behavior, so asserting its contents is a fair contract check.

### Change 2B: extend the real-browser screen-media test with titled panels

`test_apply_pdf_capture_styles_take_effect_under_screen_media` gains two titled panels in its HTML so the measurement pass has something to size:

```python
        <adr-panel id="scene-panel">
            <adr-data-item id="scene-panel-item" data-item-type="scene">
                <div class="avz-viewer" id="titled-scene-wrap">
                    <ansys-nexus-viewer id="titled-scene-viewer"></ansys-nexus-viewer>
                </div>
            </adr-data-item>
        </adr-panel>
        <adr-panel id="image-panel">
            <adr-data-item id="image-panel-item" data-item-type="image">
                <img id="titled-image" class="img img-fluid" alt="panel preview" src="data:image/gif;base64,..." />
            </adr-data-item>
        </adr-panel>
```

Line by line:

- `<adr-panel id="scene-panel">`: a titled panel wrapper the budget code recognizes via `closest('adr-panel')`.
- `<adr-data-item id="scene-panel-item" data-item-type="scene">`: a scene-type media item, so the budget loop processes it.
- `<div class="avz-viewer" id="titled-scene-wrap">` and `<ansys-nexus-viewer id="titled-scene-viewer">`: the viewer nodes that should receive the budget.
- The `image-panel` block does the same for an `image`-type item containing an `<img class="img-fluid">`.
- The `data:image/gif;base64,...` value is a tiny inline 1x1 GIF, so the test needs no external files and works on any OS.

The test then calls both passes:

```python
        renderer._apply_pdf_capture_styles(page)
        renderer._apply_pdf_media_viewport_fit(page, deadline=10**12)
```

- `renderer._apply_pdf_capture_styles(page)`: inject the CSS (main page and shadow roots).
- `renderer._apply_pdf_media_viewport_fit(page, deadline=10**12)`: run the measurement pass with a very large deadline so it never times out during the test.

### Change 2C: assert the computed media styles and budgets

The test reads computed styles from the real browser and asserts them:

```python
    assert computed_styles["viewer"]["display"] == "inline-block"
    assert computed_styles["viewer"]["breakInside"] == "avoid"
    assert computed_styles["viewer"]["maxHeight"] == "900px"
    assert computed_styles["image"]["breakInside"] == "avoid"
    assert computed_styles["image"]["pageBreakInside"] == "avoid"
    assert computed_styles["image"]["maxHeight"] == "900px"
    ...
    assert computed_styles["panelBody"]["breakInside"] == "avoid"
    assert computed_styles["panelBody"]["pageBreakInside"] == "avoid"
    assert computed_styles["titledSceneWrap"]["display"] == "inline-block"
    assert computed_styles["titledSceneWrap"]["mediaBudget"].endswith("px")
    assert computed_styles["titledSceneWrap"]["maxHeight"] == computed_styles["titledSceneWrap"]["mediaBudget"]
    assert computed_styles["titledSceneViewer"]["display"] == "inline-block"
    assert computed_styles["titledSceneViewer"]["maxHeight"] == computed_styles["titledSceneWrap"]["mediaBudget"]
    assert computed_styles["titledImage"]["display"] == "inline-block"
    assert computed_styles["titledImage"]["mediaBudget"].endswith("px")
    assert computed_styles["titledImage"]["maxHeight"] == computed_styles["titledImage"]["mediaBudget"]
```

Line by line:

- `viewer.display == "inline-block"`: the untitled viewer now uses inline-block (was `block` before this branch; the assertion was updated to match Change 1D).
- `viewer.maxHeight == "900px"`: the untitled viewer's `#item` has no `data-item-type`, so the budget pass skips it and `max-height: var(--adr-pdf-media-max-height, 100vh)` falls back to `100vh`. With the 900px test window, `100vh` computes to `900px`.
- `image.maxHeight == "900px"`: same reasoning for the untitled image.
- `panelBody.breakInside == "avoid"` / `pageBreakInside == "avoid"`: confirms Change 1C works in a real browser.
- `titledSceneWrap.display == "inline-block"`: the titled viewer wrapper uses inline-block.
- `titledSceneWrap.mediaBudget.endsWith("px")`: the budget pass set a pixel value on the scene item (`mediaBudget` reads the item's `--adr-pdf-media-max-height`).
- `titledSceneWrap.maxHeight == titledSceneWrap.mediaBudget`: the wrapper's resolved `max-height` equals that budget (not the 100vh fallback), proving the measured budget is in effect.
- The `titledSceneViewer` and `titledImage` assertions repeat the same checks for the nested viewer and the titled image.

These three long assertions are the ones `ruff format` wants to wrap (blocking issue B2 in `REVIEW.md`).

### Change 2D: new test for shadow-root style injection

`test_apply_pdf_capture_styles_take_effect_inside_shadow_roots` builds an open shadow root, runs the CSS injection, and checks the styles landed inside it:

```python
        <section id="report_root">
            <div id="panel-host"></div>
            <script>
                const host = document.getElementById('panel-host');
                const shadow = host.attachShadow({mode: 'open'});
                shadow.innerHTML = `
                    <section class="adr-panel" id="panel">
                        <header class="adr-panel-header" id="panel-heading"><h2>System Information</h2></header>
                        <section class="adr-panel-body" id="panel-body">
                            <img id="image" class="img img-fluid" alt="preview" src="data:image/gif;base64,..." />
                        </section>
                    </section>
                `;
            </script>
        </section>
```

- `<div id="panel-host">`: the element that will host a shadow root.
- `host.attachShadow({mode: 'open'})`: create an open shadow root (open so `element.shadowRoot` can see it, matching what the injection code relies on).
- `shadow.innerHTML = ...`: fill the shadow root with an ADR-style panel (header plus body plus image), so the test resembles real ADR markup.

The assertions:

```python
    assert computed_styles["hasInjectedStyle"] is True
    assert computed_styles["panelHeading"]["breakAfter"] == "avoid"
    assert computed_styles["panelHeading"]["pageBreakAfter"] == "avoid"
    assert computed_styles["panelBody"]["breakInside"] == "avoid"
    assert computed_styles["panelBody"]["pageBreakInside"] == "avoid"
    assert computed_styles["image"]["breakInside"] == "avoid"
    assert computed_styles["image"]["pageBreakInside"] == "avoid"
```

- `hasInjectedStyle is True`: the JS confirmed a `style[data-adr-pdf-capture-style="1"]` element exists inside the shadow root, proving injection reached it.
- `panelHeading.breakAfter == "avoid"` (and `pageBreakAfter`): the header-keep rule applies inside the shadow tree.
- `panelBody.breakInside == "avoid"` (and `pageBreakInside`): the panel-body anti-split rule applies inside the shadow tree.
- `image.breakInside == "avoid"` (and `pageBreakInside`): the media anti-split rule applies inside the shadow tree.

This test only checks the break rules, not the media budget, because the budget pass does not walk into shadow roots (N5). That is a known limitation, not a test error.

### The broken test that was not updated

`test_wait_for_render_ready_matches_print_pdf_step_set` was not changed. It patches `_evaluate_ready_step` and asserts the exact list of eight step names. Because `_wait_for_render_ready` now also calls `_apply_pdf_media_viewport_fit` (Change 1F), which runs a ninth step named "Media viewport fit", the captured list has nine entries and the assertion fails. Fixing it means adding `"Media viewport fit"` as the ninth expected name. See B1 in `REVIEW.md` for the runtime evidence.

---

## How to verify after the fix

- Format check: `uv run ruff format --check src/ansys/dynamicreporting/core/utils/pdf_renderer.py tests/serverless/test_pdf_renderer.py` should report both files formatted.
- Lint: `uv run ruff check` on the same two files should pass (it already does).
- Readiness step set: after adding the ninth name, `test_wait_for_render_ready_matches_print_pdf_step_set` should pass. It runs without a browser because it patches `_evaluate_ready_step`.
- Real-browser tests (`test_apply_pdf_capture_styles_*`) need the product-shipped Playwright browser, so run them where that browser is available (a live ADR service or a local product install), as the module's autouse fixture requires.
