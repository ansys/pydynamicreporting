# Review

- Created by: Claude Opus 5.5 (`claude-opus-5-5`), Claude Code, phase 04 review
- Created at: 2026-12-02T16:25:00-05:00
- Updated at: 2026-12-03T17:48:28-05:00

## Verdict

Not ready to merge. Six blocking findings are open:

- RVW-001: Serverless `load_templates` now raises `ValueError` instead of the released, documented `ADRException` for a template tree with no root.
- RVW-002: Six added or changed functions lack the type hints the engineering contract requires.
- RVW-003: The branch adds an unrelated serverless test that fails CI (`Testing (py 3.12)`: 4 failed, 1114 passed). Review fix by human direction on 2026-12-02: Delete the test.
- RVW-012: PDF export uses open-mode tricks; replace them with a temporary file and `os.replace` (blocking by human direction).
- RVW-005: Import preflight repeats the `params` and `sort_selection` validation that the template model setters already own (blocking by human direction).
- RVW-013: A failed service-mode template import can delete the user's existing report when the root name clashes (blocking by human decision on 2026-12-02).

Nine non-blocking findings are open: RVW-004, RVW-007, RVW-011, RVW-014, RVW-015, and RVW-016 for review fixes, and RVW-008 to RVW-010 deferred to phase `09`. RVW-006 is declined.

Outside the code: The required `check-issue-link` check fails on this head because the PR body has no TFS work-item line (`.github/workflows/check-linked-issue.yaml` wants a closing keyword plus a `tfs.ansys.com:8443` or `ado.internal.synopsys.com` URL). Only the human can add it. The branch resolves [ansys/pydynamicreporting#650](https://github.com/ansys/pydynamicreporting/issues/650) (the `zip` fix under Backwards Compatibility); at the human's request on 2026-12-03 the PR body now starts with `Fixes #650`. It also covers part of [ansys/pydynamicreporting#596](https://github.com/ansys/pydynamicreporting/issues/596) (atomic import), which is not linked.

Findings approval gate (completed 2026-12-03): Included are RVW-001 (one `JSONImportError` for all template-file errors, old name deprecated), RVW-002, RVW-003 (moved from `09` by human direction), RVW-004 (resolved through RVW-001), RVW-005, RVW-007 (restored comment only), RVW-011 (Option B with `ADRException`, plus a clean failure in `Image.save`; revised 2026-12-03), RVW-012, RVW-013, RVW-014, RVW-015, and RVW-016. RVW-006 is left out except for the `items.rst` sentence carried by RVW-011 and the `browser_pdf.rst` sentence carried by RVW-012.

Coverage check (workflow `wf_2acc147f-e94`): Three independent sweeps (25 diff hunks, every caller of the changed code, and all 9 commits including the merge) plus a skeptic per claim. Three new items were confirmed and recorded (RVW-013, RVW-014, and the interrupt case under RVW-012); 20 claims were refuted as already covered or not part of the branch. The merge commit has no change that is in neither parent, and the lockfile commits net to zero.

Converted TIFFs are readable. In workflow `wf_8d244019-a6a` on local ADR 26.1, 16 of 19 ordinary TIFF variants were stored as PNGs that Pillow and Windows GDI+ decode. Their pixels match the source's first frame, apart from documented losses: 32-bit values are clipped to 16 bits, extra pages are dropped, and an orientation tag is applied to the pixels and then removed. Item rendering, report rendering and HTML export all point at existing, decodable files. `F`, `CMYK` and `YCbCr` TIFFs fail at save (RVW-011).

All valid blocking and non-blocking findings resolved: No.

Readiness for phase `06` and human code review: No, until the review-fix findings approved at the findings approval gate are fixed and verified. Phases `09` and `10` are not implied.

Declined by human: RVW-006 (except the `items.rst` sentence carried by RVW-011 and the `browser_pdf.rst` sentence carried by RVW-012), and location 2 of RVW-007.

Next step: Paste `REVIEW_FIX_PROMPT.md` into a capable repository-aware coding model, then run `05_verify_review_fixes_any_model.md` in a fresh session.

## Review Basis

- Pass: Initial review (no earlier `REVIEW.md` or `REVIEW_FIX_VERIFICATION.md` exists for this branch).
- Comparison: `git diff origin/main...HEAD` (three-dot, merge base to head).
- Base: `origin/main` = merge base = `8e9ec3f9193bffb6c37c01730cc5cbb3ea2cbb44` ("feat: import JSON report items (BETA) (#548)").
- Head: `ae99aef59329221799c962229b03edad6e6750fc` on `fix/serverless-input-and-export-validation`, tree `daa2ad153d24897d04be357e038b9dba5d487cc9`. This matches the head of [ansys/pydynamicreporting#638](https://github.com/ansys/pydynamicreporting/pull/638).
- Working tree: Clean (`git status --porcelain` empty) before and after the review. Test runs left untracked files under `tests/serverless/test_data/` (`auto_delete_*`, `static/`); `git clean -f -d` on exactly those untracked paths removed them, and the tree is clean again. No uncommitted change is part of the reviewed state.
- Changed files (insertions/deletions): `src/.../common_utils.py` (121/12), `src/.../serverless/adr.py` (51/35), `src/.../serverless/item.py` (1/5), `src/.../utils/report_remote_server.py` (2/6), `tests/serverless/test_adr.py` (128/0), `tests/serverless/test_item.py` (70/23), `tests/test_report_remote_server.py` (139/0). Total 512 insertions, 81 deletions.
- Commits: `6ccc782ed9`, `431b404f91`, `95f8bcdba8`, `81ae83b563` (lockfile), `a03227704b`, `04f91fb880`, `155f407a6c` (lockfile), `cc78a078be` (test only), `ae99aef593` (merge of `main`). The lockfile commits leave no net diff against `main`.
- Optional artifacts available: None. No `FEATURE_SPEC_AND_PLAN.md`, `SPEC.md`, `IMPLEMENTATION_PLAN.md`, `PLAN*.md`, or `EXECUTION_PROMPT.md`. The review was performed standalone from the branch diff, the PR description, commit messages, and repository evidence.
- Repository review checklist: None. `AGENTS.md` and `CONTRIBUTING.md` at the base revision name no review checklist.
- Evidence inspected: Every changed hunk; callers `Service.load_templates` (`adr_service.py:1042-1113`), `Server.load_templates_from_file`, serverless `load_templates_from_file`, `ADR._create_template_with_parent`, `Image.save`, `FileValidator.process`, `is_enhanced`, `png_compatible_image`, both `set_params` and `set_sort_selection` implementations, `exceptions.py`, `utils/exceptions.py`, `constants.py`; user docs under `doc/source/serverless/` and `doc/source/userguide/json_import_item.rst`; CHANGELOG release history; PR description; CI runs on this head.
- Skills read from `viseshrp/ai-skills-archive` at `d10877882fe7714d9018408854967a23eefbbfdb`: code-review-and-quality, code-simplification, source-driven-development, verification-before-completion, no-ai-slop (with `eval.md`), security-and-hardening (with `hardening-patterns.md`, `security-checklist.md`), performance-optimization (with `optimization-patterns.md`, `performance-checklist.md`). UI section skipped: The change is backend only.

High-impact areas that got deeper scrutiny:

1. Shared template-import validation (`common_utils.validate_template_tree`, `_check_template`). Consumers: Serverless `ADR.load_templates`/`load_templates_from_file`, low-level `Server.load_templates`/`load_templates_from_file`, public `Service.load_templates`. Failure consequence: Valid exports rejected, or invalid input partly imported. Evidence gathered: All six template JSON files in the repository pass the new validator (scenario S2); per-loader runtime behavior (S1, S3, S5, S6).
2. Persistent data (serverless transaction). Consumer: The serverless default database. Failure consequence: Partial template trees. Evidence: Real-database rollback test on local ADR 26.1 and on CI's ADR image; Django docs for `atomic`.
3. Public exception contract. Consumers: Callers catching `ADRException`. Evidence: Base code, release tags, user docs (RVW-001, RVW-004).
4. File output (`export_report_as_browser_pdf`). Failure consequence: Lost or corrupt existing PDFs, stray files. Evidence: Tests on Windows (local) and Linux (CI), plus an unmocked failure run (S4).

Intent questions (answered by the human on 2026-12-03):

- The `ADRException` to `ValueError` change was not an approved break. Every template-file error now raises `JSONImportError` (an `ADRException`), and the old `TemplateEditorJSONLoadingError` name stays as a deprecated alias (RVW-001).
- `Service.load_templates` logs these errors; log text is not a compatibility contract (RVW-004).

## Plan Compliance

Not assessed - no planning artifacts were provided.

## Blocking Issues

### RVW-001: Rootless serverless template import no longer raises `ADRException`

- Status: Open
- Destination: Review fix
- Severity: High (blocking)
- Category: Backward-incompatible change to a released public exception contract.
- Location: `src/ansys/dynamicreporting/core/common_utils.py:515-516`, `src/ansys/dynamicreporting/core/serverless/adr.py:1301-1307`.
- Contract: On `main`, serverless `ADR.load_templates` raised `ADRException("No report or root template found in the provided templates.")` and its docstring listed `ADRException` under Raises. That code shipped in every release from v0.10.2 (`git tag --contains c7513e171b`). `doc/source/serverless/templates.rst:482` tells serverless users to "Handle exceptions raised as ``ADRException``". `AGENTS.md` requires backward-compatible user-facing APIs unless the API is unreleased or a breaking change is explicitly approved. No approval is recorded in the PR.
- Impact: `ValueError` does not derive from `ADRException` (`exceptions.py:26`), so existing `except ADRException:` handlers around `load_templates` or `load_templates_from_file` stop catching this error, and the call now fails with an unhandled exception.
- Reproduction (run, S1): Prerequisites: The project venv. Input: `object.__new__(ADR)` with `_logger = None`, then `load_templates({"Template_0": {"name": "A", "report_type": "Layout:basic", "parent": "Template_1", "children": []}})`. Expected (released contract): An `ADRException`. Observed: `ValueError`, `isinstance(e, ADRException)` is `False`, message "No report or root template found in the provided templates."
- Correction (human decision 2026-12-03): Every template-file validation failure raises one error, the existing `JSONImportError` (`src/ansys/dynamicreporting/core/exceptions.py:182`, an `ADRException` subclass used by the item import and not yet released). This replaces both the new `ValueError`s and the released `TemplateEditorJSONLoadingError` raises, so it also resolves RVW-004.
  1. In `common_utils.py`, raise `JSONImportError` from `_check_template` and `validate_template_tree` in place of every `TemplateEditorJSONLoadingError` and `ValueError` raise. Add it to the existing `from .exceptions import ...` line in `common_utils.py` and drop the `TemplateEditorJSONLoadingError` import. Keep the messages.
  2. In `utils/exceptions.py`, remove the `TemplateEditorJSONLoadingError(RuntimeError)` class. Keep the old name working for external callers through a module-level `__getattr__` (PEP 562) that emits `DeprecationWarning` and returns `JSONImportError`. Follow the repository's existing deprecation wording (for example `adr_service.py:703-707`: "The 'filter' parameter is deprecated. Use 'item_filter' instead.", `DeprecationWarning`, `stacklevel=2`) and the existing module `__getattr__` shape at `utils/report_download_pdf.py:173-180`. Do not also define the name at module level, or `__getattr__` never runs. Ground the module `__getattr__` behavior in the Python data model documentation.
  3. Update every internal use to `JSONImportError`: The `except` at `adr_service.py:1109` and its imports (add `JSONImportError`, drop an import that becomes unused), the `JSONImportError` class docstring at `exceptions.py:183` ("Exception raised if a JSON import fails.", dropping "item"; added by human decision on 2026-12-03), the docstrings at `common_utils.py:501-506` and serverless `load_templates`/`load_templates_from_file` (`serverless/adr.py:1279-1305`), and the test references in `tests/serverless/test_adr.py` and `tests/test_report_remote_server.py` (import or attribute renames only; no assertion changes). No internal code catches these errors as `RuntimeError` (checked: The only `except RuntimeError` sites, `serverless/base.py:285` and `serverless/_compat.py:80`, are unrelated).
  4. Accepted breaks: Code that catches these errors as `RuntimeError` stops catching them; `Service.load_templates` log text gains the `JSONImportError` prefix "The JSON import failed : ". No durable doc mentions `TemplateEditorJSONLoadingError` (checked `doc/source`), so no doc change and no new doc.
- Approved fix scope: `src/ansys/dynamicreporting/core/common_utils.py`, `src/ansys/dynamicreporting/core/utils/exceptions.py`, `src/ansys/dynamicreporting/core/adr_service.py` (the `except`, its log line and the matching imports), `src/ansys/dynamicreporting/core/exceptions.py` (the `JSONImportError` docstring only), `src/ansys/dynamicreporting/core/serverless/adr.py` (docstrings), and the name references in the two test files above. Public interface change: The raised type becomes `JSONImportError`; the old name is deprecated. No dependency.
- Acceptance check: A rootless file, a tree error (orphan), and an entry error (bad `report_type`) all raise `JSONImportError` from serverless `load_templates`, caught by `except ADRException`. `from ansys.dynamicreporting.core.utils.exceptions import TemplateEditorJSONLoadingError` emits one `DeprecationWarning` and returns `JSONImportError`, so an old `except TemplateEditorJSONLoadingError` still catches all three. `Service.load_templates` logs all three the same way and raises none of them. `rg TemplateEditorJSONLoadingError src` finds only the `__getattr__` shim.

### RVW-003: Unrelated serverless test added by the branch fails CI

- Status: Open
- Destination: Review fix (changed from `09` by human direction on 2026-12-02: "take this out")
- Approved fix scope: Delete `test_table_conditional_formatting` (`tests/serverless/test_item.py:895-937`), which reverts the only change made by commit `cc78a078be`. This removes a test the branch added; it authors no test and changes no existing test from `main`.
- Severity: High (blocking: CI is red on this head)
- Category: Out-of-scope test that depends on report templates missing from the CI ADR image.
- Location: `tests/serverless/test_item.py:895-937` (`test_table_conditional_formatting`), added by `cc78a078be` ("Update test_item.py").
- Contract: The branch's scope is template import, serverless images, and PDF destinations. No production code for table conditional formatting changed. CI must pass before merge.
- Impact: CI run 46971033462, job "Testing / Testing (py 3.12)": `4 failed, 1114 passed`; the other three Python versions were cancelled. All four failures are this test. The traceback ends with `django.template.exceptions.TemplateDoesNotExist: data/item_detail_simple.html` at `tests/serverless/test_item.py:936` (`loaded_table.render(...)`). The test also imports `data.conditional_format`, a module of the ADR installation, not of this package.
- Reproduction (run in CI): `make test` in the CI ADR Docker image. Locally the four cases pass against ADR 26.1 (v261 Student), whose install ships the template.
- Correction (approved): Delete the test (see Approved fix scope). The `Testing` jobs must pass after the fix; `check-issue-link` stays red until the human adds a TFS work-item line to the PR body.

### RVW-005: Import preflight repeats field validation that the template model already owns

- Status: Open
- Destination: Review fix
- Severity: High (blocking; raised from Low by human direction on 2026-12-02, which widened the original "hardcoded sort-selection values" entry to the whole duplication)
- Category: Validation placed in the import layer instead of the model layer; duplicated work.
- Locations:
  1. `src/ansys/dynamicreporting/core/common_utils.py:470-478`: `_check_template` checks that `params` is a dict and passes `json.dumps`. Both model setters already do this: Serverless `Template.set_params` (`serverless/template.py:401-408`, `TypeError` for a non-dict, then `json.dumps`) and `TemplateREST.set_params` (`utils/report_objects.py:1578-1586`, `ValueError` for a non-dict, then `json.dumps`).
  2. `common_utils.py:480-485`: `_check_template` checks `sort_selection` against `("", "all", "first", "last")`. Both `set_sort_selection` methods already enforce `("all", "first", "last")` (`serverless/template.py:486-489`, `utils/report_objects.py:1646-1649`), and `populate_template` already skips the setter for `""` (`common_utils.py:572`). This makes a third copy of the allowed values.
  3. `common_utils.py:521-522` and `567`: Every template goes through `_check_template` twice, once in `validate_template_tree` and again in `populate_template`, so the `params` serialization also runs twice (preflight, then the setter).
- Contract: The user's rule for this branch: Import does the import only; field validation belongs to the model layer, with no duplicated work and no scope creep. The engineering contract also forbids duplicating existing code and hardcoding constants that already exist.
- Not part of this finding: The tree checks in `validate_template_tree` (one root, missing child or parent entries, orphans, duplicate listings, parent mismatch, cycles, `children` being a list). No model owns the shape of a template JSON document, so they belong to the import. The `item_filter` string check at `common_utils.py:447-449` is also out of scope: The stanza parsing that follows it is existing import-layer validation.
- Impact: Two places define what a valid `params` or `sort_selection` is. A new sort mode added to the setters is rejected by import until someone finds the copy in `common_utils.py`. The duplicated checks also raise a different exception type than the setters in serverless mode (`ValueError` in place of `TypeError` for a non-dict `params`), which adds to RVW-004.
- Reproduction (static): Compare `common_utils.py:470-485` with `serverless/template.py:401-408,486-489` and `utils/report_objects.py:1578-1586,1646-1649`; `rg '"first", "last"' src` returns all three sort-selection copies.
- Correction: Remove the `params` and `sort_selection` checks from `_check_template` (`common_utils.py:470-485`) and the `import json` they need (`common_utils.py:38`), so the model setters remain the only field validation. Remove the second `_check_template` pass: Pass the loader's logger into `validate_template_tree` so the unknown-key warnings are still emitted once, and drop the `_check_template` call from `populate_template` (`common_utils.py:567`). `populate_template` has no caller outside the two loaders and tests (`rg "populate_template\(" src tests`). Keep `validate_template_tree`'s structural checks. Serverless stays all-or-nothing because the setters run inside `transaction.atomic()` and their errors roll back the import. Remote mode goes back to failing mid-import on a bad `params` or `sort_selection`, as it does on `main` (no transaction exists there). Do not add a new constant.
- Approved fix scope (human decision 2026-12-02, blocking): `src/ansys/dynamicreporting/core/common_utils.py` only: Remove the `params` and `sort_selection` checks from `_check_template` and the `import json` they need; add an optional `logger` parameter to `validate_template_tree` and pass it to `_check_template`; drop the `_check_template` call from `populate_template`; pass the loader's logger at both `validate_template_tree` call sites (`serverless/adr.py` `load_templates` and `utils/report_remote_server.py` `Server.load_templates`; those two call-site lines are in scope). Keep `populate_template`'s `logger` parameter for compatibility. No dependency.
- Expected test fallout (test-only, phase `09`): Every case of `test_populate_template_validates_fields_before_creation` (`tests/test_report_remote_server.py:61-80`), including `('children', None)`, because `populate_template` no longer runs any entry check. Also the `params` and `sort_selection` cases of `test_load_templates_rejects_malformed_tree_before_creation` (lines 119-120). These failures come from the intended behavior change, not a regression.
- Acceptance check: `_check_template` contains no `params` or `sort_selection` logic; `rg '"first", "last"' src` returns only the two setters; serverless `load_templates` with an invalid `sort_selection` raises the setter's `ValueError` and leaves no templates in the database; the structural fault cases still pass.

### RVW-012: PDF export uses open-mode tricks where a temporary file and a rename would do

- Status: Open
- Destination: Review fix
- Severity: High (blocking by human direction on 2026-12-02: "keep it simple", no hacks)
- Category: Avoidable complexity that also leaves a data-loss gap.
- Location: `src/ansys/dynamicreporting/core/serverless/adr.py:2145-2172`, and the docstring Notes at `adr.py:2105-2106`.
- What the code does: It creates the folders, then opens the output file before rendering. First it tries "create only if the file is new" (`"xb"`). If the file exists, it falls back to append mode (`"ab"`) so the old content survives a failed render. A flag (`created_output`) records which case happened. After rendering it empties the file (`truncate(0)`) and writes the PDF. If rendering fails, it deletes the file only when this call created it.
- Problems:
  1. All of that machinery exists only to catch an unwritable destination before the browser renders, and the human has accepted catching it after the render instead.
  2. The write after emptying the file depends on append-mode writes going to the end of the file. That holds on Linux and Windows, but Python's `open()` documentation guarantees it only "on some Unix systems".
  3. If rendering succeeds but the write fails (a full disk, for example), an existing PDF has already been emptied and is left half-written.
- Simpler design (approved direction):
  1. `output_path.parent.mkdir(parents=True, exist_ok=True)`, as now. If part of the folder path already exists as a regular file (for example `filename="notes.txt/report.pdf"` where `notes.txt` is a file), this still fails at once, before rendering.
  2. If `output_path.is_dir()`, raise `IsADirectoryError` (a built-in `OSError` subclass, so it matches the documented `OSError`) naming the path, before rendering. Added by human decision on 2026-12-02. This is the only destination check before the render.
  3. Render the PDF bytes.
  4. Write the bytes to a temporary file in the same folder (standard-library `tempfile`), then move it over the destination with `os.replace`. If anything fails, delete the temporary file and re-raise.
- Result: The old PDF is never touched until a complete new one replaces it, including when the write fails. No half-written file is left behind. The `"xb"`/`"ab"` fallback, the `created_output` flag, `truncate(0)` and the cleanup branch all go away. Accepted trade-off: A read-only or locked destination file is reported after the render, not before. There is no reliable check for it without opening the file: Python's docs warn that `os.access()` can report success for an open that later fails, and on Windows it ignores ACLs.
- Approved fix scope: `serverless/adr.py` `export_report_as_browser_pdf` body and docstring (drop "The destination is opened before rendering"; state that an existing file is replaced only after the new PDF is fully written; keep "Missing parent directories are created" and the `OSError` entry). Add a short comment explaining the temporary-file-then-replace step. Ground `tempfile` and `os.replace` in the Python documentation, including `os.replace` on Windows. No public signature change, no new dependency. User guide (human decision 2026-12-03): Add one short passage to the "Write a PDF file" section of `doc/source/serverless/browser_pdf.rst` (lines 64-84) saying that missing folders in `filename` are created, that an existing folder name is rejected before rendering, and that an existing PDF is replaced only after the new one is fully written.
- Expected test fallout: None expected. Both cases of `test_export_report_as_browser_pdf_destination_error_precedes_rendering` (`tests/serverless/test_adr.py:2286-2309`) still fail before rendering with an `OSError`.
- Acceptance check: The body has no `"xb"`, `"ab"`, `truncate` or created-file flag. An existing folder as the target raises `IsADirectoryError` before the renderer runs. On Windows and Linux, a successful export writes exactly the new bytes. A failed render or failed write leaves an existing file byte-for-byte unchanged and leaves no new or temporary file behind.
- Interrupts (found by workflow `wf_2acc147f-e94`): The current cleanup catches only `Exception` (`adr.py:2169`). A Ctrl+C (`KeyboardInterrupt`) or `SystemExit` during rendering therefore leaves the 0-byte file created by `open("xb")`; on `main` nothing was written until rendering finished. The replacement must remove its temporary file on these interrupts too (for example a `try`/`finally`, or creating the temporary file only after rendering returns).

### RVW-013: A failed service-mode template import can delete the user's existing report

- Status: Open
- Destination: Review fix
- Severity: High (blocking by human decision on 2026-12-02: Data loss on the user's server)
- Category: An unchanged cleanup block that the branch's preflight makes both useless and reachable by more inputs.
- Location: `src/ansys/dynamicreporting/core/adr_service.py:1091-1105` and `1109-1119` (unchanged), reached through `utils/report_remote_server.py:1414` and `common_utils.py:395-412`, `447-449` (changed). Found by workflow `wf_2acc147f-e94` (hunk sweep, confirmed by its skeptic).
- What happens: `Service.load_templates` first renames the JSON's root if a report with the same name already exists on the server (line 1105). If `Server.load_templates` then raises `TemplateEditorJSONLoadingError`, the cleanup at lines 1115-1119 deletes every server template whose name equals the original root name. That is the user's existing report, not the import. The comparison runs over every template, root or child, so even without a clash it deletes any existing template that shares that name.
- What the branch changed: The preflight now raises every `TemplateEditorJSONLoadingError` before anything is uploaded, so the cleanup never has an imported template to remove; it can only delete templates the user already had. The branch also turned several inputs that used to crash with `TypeError`, `KeyError` or `AttributeError` (which skipped the cleanup) into `TemplateEditorJSONLoadingError` (which runs it): A `null` or missing `children`, a missing required key, a non-string `item_filter`. The deletion on a name clash existed on `main` for errors such as an invalid `report_type`; the branch widens the inputs that reach it.
- Reproduction (run, with the real `Service` and `Server` code and mocked server calls): Input: `tests/test_data/sample.json` with `Template_3.children = null`, and a server that already has a root template named `A` (the JSON root's name). On head `ae99aef`: Zero `put_objects` calls, one `del_objects` call, and that call deletes the existing report `A`. On `main` (`8e9ec3f`, same input): `TypeError: 'NoneType' object is not iterable` after two `put_objects` calls, and zero `del_objects` calls, so the existing report survives.
- Correction: Remove the cleanup block at `adr_service.py:1115-1119`. With the preflight in place, nothing is uploaded before a `TemplateEditorJSONLoadingError`, so the block has nothing legitimate to delete. Keep the error log at lines 1110-1113.
- Approved fix scope (human decision 2026-12-02, blocking): `src/ansys/dynamicreporting/core/adr_service.py` (delete lines 1115-1119). This file is outside the branch diff, so including it widens the PR. No public signature change, no dependency.
- Acceptance check: Re-running the reproduction makes no `del_objects` call, leaves the existing report untouched, and still logs the schema error.

### RVW-002: Added and changed functions lack type hints

- Status: Open
- Destination: Review fix
- Severity: Medium (blocking under the engineering contract's Python typing rule)
- Category: Missing type annotations on added or changed functions.
- Locations:
  1. `src/ansys/dynamicreporting/core/common_utils.py:380`: `_check_template_name_convention(template_name)`, body changed.
  2. `src/ansys/dynamicreporting/core/common_utils.py:389`: `_check_template(template_id_str, template_attr, logger=None)`, body changed.
  3. `src/ansys/dynamicreporting/core/common_utils.py:488`: `validate_template_tree(templates)`, new.
  4. `src/ansys/dynamicreporting/core/utils/report_remote_server.py:1405`: `load_templates(self, templates: dict, logger=None)`, `logger` and the return value are unannotated.
  5. `src/ansys/dynamicreporting/core/utils/report_remote_server.py:1423-1425`: `_build_templates_from_parent(self, parent_id_str, parent_template, templates_json, logger=None)`, body changed.
  6. `src/ansys/dynamicreporting/core/serverless/item.py:319`: `ImageContent.process(self, value, obj)`, body changed.
- Contract: Every parameter and return value of an added or changed function must have an explicit, accurate type hint.
- Impact: Readers and future type checking get no types for the new validation entry point or the changed loaders. No type checker is configured (`mypy` is commented out at `pyproject.toml:98`), so CI does not catch this.
- Reproduction (static): Open each location above; none of the listed parameters or returns carry annotations.
- Correction: Add accurate hints without changing behavior, for example `template_name: str | None -> bool`; `template_id_str: str, template_attr: dict, logger: logging.Logger | None = None -> None`; `templates: dict -> str`; `logger: logging.Logger | None = None -> None` on both remote methods, with `parent_id_str: str`, `parent_template: report_objects.TemplateREST`, `templates_json: dict`; `value: str, obj: "Image" -> str` (`StringContent.process` already rejects non-`str` content).
- Approved fix scope (human decision 2026-12-02): Annotations only, in `common_utils.py`, `utils/report_remote_server.py` and `serverless/item.py`, for the six functions above. Functions that other approved findings add or change (`populate_template`, `is_enhanced`, the `utils/exceptions.py` `__getattr__`, `Image.save`) also get full hints as part of those findings' scopes. Adding hints is not a signature change. No behavior change, no dependency.
- Acceptance check: All six signatures are fully annotated; `uv run pre-commit run --all-files` and the focused tests pass.

## Non-Blocking Issues

### RVW-004: Template validation uses two unrelated exception types, and the loaders' docs do not say which

- Status: Open
- Destination: Review fix
- Severity: Medium
- Category: Inconsistent and undocumented exception contract for invalid template JSON.
- Locations: `src/ansys/dynamicreporting/core/common_utils.py:470-485` (`params` and `sort_selection` raise `ValueError` inside `_check_template`, while every other check at lines 389-468 raises `TemplateEditorJSONLoadingError`); `common_utils.py:508-562` (tree errors raise `ValueError`); `src/ansys/dynamicreporting/core/adr_service.py:1107-1113` (catches only `TemplateEditorJSONLoadingError`); `src/ansys/dynamicreporting/core/serverless/adr.py:1301-1305` (lists only `ValueError`, though `TemplateEditorJSONLoadingError` also escapes, as `tests/serverless/test_adr.py:1738` shows); `adr_service.py:1042-1065` and `report_remote_server.py:1405-1413` (no Raises section).
- Contract: Public APIs should present one predictable error for one kind of failure and document what they raise. `TemplateEditorJSONLoadingError` derives from `RuntimeError` (`utils/exceptions.py:78`), not `ValueError`.
- Impact (run, S3): `Service.load_templates` logs and returns `None` when `children` is not a list, but raises an uncaught `ValueError` for an orphaned template or an invalid `sort_selection`. On `main`, the orphan case imported the root tree and silently dropped the orphan's subtree with no error. Callers cannot catch one type for "invalid template JSON".
- Reproduction (run, S3): Prerequisites: The project venv. Build `Service` with `object.__new__`, a `Mock` logger, and a `Server` whose `put_objects` and `get_objects` are mocks. Load `tests/test_data/sample.json` changed so that (a) `Template_0` no longer lists `Template_1`, (b) `Template_3.sort_selection = "invalid"`, (c) `Template_3.children = None`. Observed: (a) `ValueError: Orphaned template 'Template_1' is not listed under its parent.`, (b) `ValueError` for `sort_selection`, (c) returns `None` with one `logger.error` call and no `put_objects` call.
- Correction (superseded by the RVW-001 decision on 2026-12-03; kept for the record): The smallest change that alters no runtime behavior is to list every raised type (`ValueError` and `TemplateEditorJSONLoadingError`) in the docstrings of serverless `load_templates` and `load_templates_from_file`, `Server.load_templates`, and `Service.load_templates`. Making the types consistent (one exception family for all template-JSON validation, possibly the class from RVW-001) needs a decision first: If that class also derives from `TemplateEditorJSONLoadingError`, `Service.load_templates` starts logging invalid `params` and `sort_selection` instead of raising `ValueError` as it did on `main`.
- Interaction with RVW-005: Fixing RVW-005 removes the `params` and `sort_selection` `ValueError`s from `_check_template`, so S3 case (b) then raises the setter's `ValueError` during import, as on `main`.
- Approved fix scope (human decision 2026-12-03): Fixed by the RVW-001 correction, which makes every error raised by `_check_template` and `validate_template_tree` a `JSONImportError`, so `Service.load_templates` logs them. No separate change; the docstring updates are part of RVW-001's scope, and loaders without a Raises section get none. The human confirmed the log text is not a compatibility contract.
- Acceptance check (replaces the original): Every raise in `_check_template` and `validate_template_tree` is `JSONImportError`; `Service.load_templates` logs S3 cases (a) and (c) and raises neither. S3 case (b), a bad `sort_selection`, raises the setter's `ValueError` as on `main` (RVW-005).

### RVW-011: Retrying `Image.save` after a failed TIFF conversion stores raw TIFF bytes as `.png`

- Status: Open
- Destination: Review fix
- Severity: Medium
- Category: Object state is changed before a fallible conversion and not restored on failure; the branch now lets ordinary TIFFs reach this path.
- Location: `src/ansys/dynamicreporting/core/serverless/item.py:980-991` (unchanged code), reached through `item.py:326` (changed).
- Contract: `Image.save` documents that non-enhanced images are stored as PNG files (`item.py:954-956`). A failed save must not leave the item in a state where the next save writes a file that does not match its name.
- Impact: `Image.save` sets `self._file_ext = "png"` (line 985) and the `payloadfile` name (line 981) before `png_compatible_image(image).save(...)` (lines 987-989). When the conversion fails, the object keeps `_file_ext == "png"`. A second `save()` then takes the "save as is" branch (lines 992-993). It writes the original TIFF bytes to `<guid>_image.png` and creates a database row. `item.render` then points `<img src>` at that file, which holds TIFF data. On `main`, `F`, `CMYK`, `YCbCr` and truncated TIFFs were rejected in `ImageContent.process`, so `save()` never ran for them. The branch accepts them at validation, so this unchanged code path is now reachable.
- Reproduction (run by the workflow `wf_8d244019-a6a` on local ADR 26.1, confirmed independently by its skeptic agent): Prerequisites: A scratch copy of the v261 documentation database. Input: An `F`-mode TIFF. Steps: `img = Image(name=..., content=str(path), session=..., dataset=..., source=...)`, then `img.save()` and `img.save()` again. Expected: Both saves fail, or the second save converts. Observed: Save 1 raised `ADRException: An error occurred : Error converting image to png: cannot write mode F as PNG`. Save 2 returned normally and wrote `<guid>_image.png`, which Pillow opens as `TIFF F (60, 40)` and which is byte-identical to the source. The image row count went from 156 to 157. A `CMYK` TIFF behaves the same way. `Image.create` with one failing save leaves no row and no file.
- Why these TIFFs are accepted: The branch's new check (`item.py:326`) only asks whether a TIFF is enhanced. It accepts every non-enhanced TIFF without asking whether it can be stored as PNG. Nothing in the PR or commits asks for `F`, `CMYK` or `YCbCr` TIFFs to be accepted, and `Image.save` can never store them.
- Other inputs on the same path: A truncated TIFF (valid header, missing pixel data) has a normal mode, passes `ImageContent.process`, and fails at save with "image file is truncated", so it can also reach the retry bug. On `main` it was rejected as "The enhanced image is empty".
- Correction (human decisions 2026-12-02, Option B, and 2026-12-03):
  1. In `ImageContent.process` (the model-layer validator), reject a non-enhanced image whose mode `Image.save` cannot store as PNG. Raise `ADRException` naming the image mode: The type `main` raises for these inputs, so `except ADRException` callers keep working. The decision must match what `png_compatible_image` (`utils/report_utils.py:195-215`) produces, so `I` (converted to `I;16`) stays accepted. Use documented Pillow behavior only. Do not depend on private Pillow internals such as `PngImagePlugin._OUTMODES`; if no documented way exists, stop and ask. Applying the check to every non-enhanced image also covers `CMYK` JPEGs, which reach the same failure at save on `main`.
  2. In `Image.save`, set `self._file_ext = "png"` only after the conversion succeeds (pass the PNG format to the save call directly), so a failed conversion leaves the item unchanged and every retry fails the same way with `ADRException`. This covers inputs the mode check cannot see, such as a truncated TIFF. Do not decode the image at construction: The human ruled out an extra decode for files that real producers do not generate.
- Approved fix scope: `src/ansys/dynamicreporting/core/serverless/item.py` (`ImageContent.process`, the conversion branch of `Image.save`, and, if needed, a module constant); the existing `doc/source/serverless/items.rst:21` image-format sentence (shared with RVW-006 item 1). No public signature change. The exception type stays `ADRException`, as on `main`. No new dependency.
- Acceptance check: `F`, `CMYK` and `YCbCr` TIFFs raise `ADRException` when the `Image` is constructed, before any save, so no file or row is ever created. A TIFF that passes construction but fails conversion (for example a truncated RGB TIFF) raises `ADRException` on the first save and again on a second save, and leaves no `.png` file and no row. RGB, RGBA, L, LA, P, 1, I;16 and I TIFFs and enhanced TIFFs are still accepted and stored as before.

### RVW-015: `Service.load_templates` crashes with `UnboundLocalError` on a file with no root template

- Status: Open
- Destination: Review fix
- Severity: Medium
- Category: Pre-existing crash in the public service-mode entry point, promoted from Suggestions to a finding by human direction on 2026-12-02 ("lets address this").
- Location: `src/ansys/dynamicreporting/core/adr_service.py:1076-1091` (unchanged code).
- Impact: The root-rename step looks for the top-level template before any validation runs. When none exists, `loaded_root_name` is never set, and line 1091 raises `UnboundLocalError: cannot access local variable 'loaded_root_name'`. The user gets an internal Python error instead of the clear "no root" message that `Server.load_templates` now produces. A non-dict entry crashes the same loop with `TypeError`.
- Reproduction (run, S5): `Service.load_templates` on `{"Template_0": {"name": "A", "report_type": "Layout:basic", "parent": "Template_1", "children": []}}` raises `UnboundLocalError`. The same code is on `main` at `8e9ec3f`.
- Correction: Make the rename step tolerate a file without a usable root: Look only at dictionary entries whose `parent` is `None`, and skip the rename when there is none, so `Server.load_templates` reports its normal validation error. Do not call `validate_template_tree` a second time here; the user asked for no duplicated validation (see RVW-005).
- Approved fix scope: `src/ansys/dynamicreporting/core/adr_service.py`, the rename block at lines 1076-1105 only. This file is outside the branch diff. No public signature change, no dependency.
- Acceptance check: The reproduction input no longer raises `UnboundLocalError`; the user gets the validation error from the import. A valid file with a clashing root name is still renamed as before.

### RVW-016: `is_enhanced` leaves the image on another page, so callers must read in a special order

- Status: Open
- Destination: Review fix
- Severity: Medium
- Category: A check with a hidden side effect; the branch works around it instead of fixing it. Included by human decision on 2026-12-03.
- Location: `src/ansys/dynamicreporting/core/utils/report_utils.py:144-167` (unchanged), worked around at `src/ansys/dynamicreporting/core/serverless/item.py:325-326` (changed).
- Impact: `is_enhanced` moves Pillow's current page with `image.seek(1)` and `image.seek(2)` to inspect a three-page TIFF. When the band check fails it returns `None` without moving back to page 1 (lines 155-156). The later exits (lines 159-167) run after `image.seek(0)` at line 157, so only the band-check exit leaves the image on page 3. Pillow's `image.size` reports the current page, so any caller that reads the image after the check sees page 3. The branch avoids this in serverless mode only by reading `image.size` before calling `is_enhanced`. Service mode still saves page 3 of a plain multi-page TIFF (`report_utils.py:289-296`, workflow `wf_8d244019-a6a`, confirmed by its skeptic).
- Correction: In `is_enhanced`, return the image to page 1 (`image.seek(0)`) before every `return`, for example with a `try`/`finally`, so the check has no side effect. Leave the `item.py` order as it is; it becomes harmless.
- Approved fix scope: `src/ansys/dynamicreporting/core/utils/report_utils.py`, `is_enhanced` only. This file is outside the branch diff. No signature change, no dependency.
- Acceptance check: After `is_enhanced(image)` returns, `image.tell() == 0` for enhanced, plain single-page and plain multi-page TIFFs. Service-mode conversion of a plain three-page TIFF stores page 1.

### RVW-014: Root detection runs before entry checks and gives a misleading error

- Status: Open
- Destination: Review fix
- Severity: Low
- Category: Check order in new code produces a less specific message.
- Location: `src/ansys/dynamicreporting/core/common_utils.py:510-519`, which runs before `521-522`. Found by workflow `wf_2acc147f-e94`.
- Impact: If the only top-level entry is missing its `"parent"` key, or is not a dictionary, the user gets `ValueError: No report or root template found in the provided templates.` rather than the specific `missing a necessary key: 'parent'` or `must be a dictionary` message that `_check_template` would give. On `main` both loaders failed with a bare `KeyError` or `TypeError` here, so this is not a regression, but the new message points the user at the wrong problem.
- Reproduction (run by the workflow's skeptic at head): `validate_template_tree({"Template_0": {"name": "A", "report_type": "Layout:basic", "children": []}})` raises the no-root `ValueError`.
- Correction: Run the per-entry `_check_template` loop before counting roots.
- Approved fix scope (human decision 2026-12-02): `src/ansys/dynamicreporting/core/common_utils.py`, `validate_template_tree` only: Move the `_check_template` loop (lines 521-522) above the root counting (lines 510-519), and simplify the root filter to `attributes["parent"] is None` because every entry is then known to be a dict with a `parent` key. No public signature change, no dependency.
- Acceptance check: The input above raises `JSONImportError` naming the missing `parent` key.

### RVW-006: User guide not updated for three changed behaviors

- Status: Declined by human
- Decision: Left out at the findings approval gate (accepted with the rest of the proposed list on 2026-12-02; gate closed 2026-12-03). No reason given. The existing `items.rst` sentence is carried by RVW-011 because the PR makes it wrong. The `browser_pdf.rst` passage is carried by RVW-012 (human decision 2026-12-03). The `templates.rst` item is not being fixed.
- Destination: Review fix
- Severity: Low
- Category: Documentation checkpoint not completed.
- Locations:
  1. `doc/source/serverless/items.rst:21` says `Image` supports "PNG, JPG, and enhanced TIFF formats". Ordinary `.tif`/`.tiff` files are now accepted and stored as PNG (`serverless/item.py:326`, `Image.save` at `item.py:980-991`). TIFFs in modes PNG cannot store (`F`, `CMYK`) still fail, now at save with `ADRException` (S7).
  2. `doc/source/serverless/browser_pdf.rst:64-84` ("Write a PDF file") does not say that missing parent folders are created, that the destination is opened before rendering (so an unwritable path fails with `OSError` before the browser starts), that an existing file is kept when the export fails, or that a file created by a failed export is removed (`serverless/adr.py:2140-2172`).
  3. `doc/source/serverless/templates.rst:291-298` ("Loading Templates from a JSON file") does not say that the whole tree is checked before anything is saved, that a serverless import saves all templates or none (`serverless/adr.py:1307-1312`), or which errors are raised (see RVW-001, RVW-004).
- Contract: Every material user-facing behavior change needs its durable documentation updated in the same change set. The API docstrings for `export_report_as_browser_pdf` and `load_templates` were updated and are published through autosummary (`doc/source/api_docs_serverless.rst:41-45`); the user-guide pages above were not.
- Reproduction (static): Read each page at head; none mentions the new behavior.
- Correction: Update the three sections; build with `make docs`. CHANGELOG is out of scope under the engineering contract.
- Acceptance check: Each page describes the new behavior accurately and the docs build passes.

### RVW-007: Non-obvious new logic has no explanatory comments

- Status: Open
- Destination: Review fix
- Severity: Low
- Category: Missing comments where the contract requires them.
- Locations:
  1. `src/ansys/dynamicreporting/core/serverless/adr.py:2145-2172`: The open-mode logic here is replaced by RVW-012, so its comments are moot. The fix for RVW-012 must comment the temporary-file-then-replace step instead. The branch also deleted the comment explaining that the default filename reuses the already-resolved template (old lines: "Render from the object already resolved above; its GUID remains available for the default filename without a second template lookup."), which still describes the code.
  2. `src/ansys/dynamicreporting/core/common_utils.py:546-562`: An iterative depth-first search with `(id, finished)` stack entries and `visiting`/`visited` sets. Nothing explains the marker protocol or why the check is needed after the parent checks (a cycle detached from the root passes them).
- Contract: Every non-obvious change needs a brief explanatory comment.
- Reproduction (static): Read the two ranges.
- Correction (narrowed by the approved scope below): Restore the deleted comment at location 1. The temporary-file comment is part of RVW-012.
- Acceptance check: The default-filename lines in `export_report_as_browser_pdf` carry the restored comment, reworded for the current code. Location 2 is unchanged.
- Approved fix scope (human decision 2026-12-02): Location 1 only. Restore the deleted comment about reusing the already-resolved template for the default filename, next to the `Template.get` call and default-name lines in `export_report_as_browser_pdf` (`serverless/adr.py:2139-2143`). Location 2 (cycle-check comment) was left out at the gate; no reason given.

### RVW-008: `test_load_templates_rolls_back_invalid_child` no longer tests rollback

- Status: Deferred to 09
- Destination: 09
- Severity: Low
- Category: Test name and intent do not match what it exercises.
- Location: `tests/serverless/test_adr.py:1729-1742`.
- Evidence: The invalid `report_type` is rejected by `validate_template_tree` at `serverless/adr.py:1307`, before `transaction.atomic()` opens at line 1308. No template is created, so the GUID-set assertion holds with or without the transaction. Preflight rejection is already covered in `tests/test_report_remote_server.py:101-174`. Rollback is covered by `test_load_templates_rolls_back_child_save_failure` (`test_adr.py:1745-1764`).
- Classification: Maintainability concern, duplicate coverage.
- Required scenario for phase `09`: Remove or rename the test so its name matches the preflight behavior, and keep one real rollback test.

### RVW-009: New loader tests are larger and more coupled than the behavior needs

- Status: Deferred to 09
- Destination: 09
- Severity: Low
- Category: Duplicate parametrization, private-implementation coupling, and assertions that do not pin the contract.
- Locations: `tests/test_report_remote_server.py:61-78`, `101-174`.
- Evidence: 13 faults times 2 loaders gives 26 cases, while both loaders call the same `validate_template_tree`. The serverless cases sit in the remote-server test module, build the client with `object.__new__(ADR)` (skipping `__init__`), and patch the private `_populate_template`. `pytest.raises((ValueError, e.TemplateEditorJSONLoadingError), match=...)` at lines 77 and 169 accepts either type, so the tests would pass if the exception contract changed (RVW-001, RVW-004), and `match` ties them to message wording.
- Classification: Maintainability concern (no flake risk observed; all 26 cases are deterministic).
- Required scenario for phase `09`: One validator-level test over the fault matrix, one integration case per loader through its public entry point, and assertions on a single documented exception type.

### RVW-010: Material acceptance criteria without tests

- Status: Deferred to 09
- Destination: 09
- Severity: Low
- Category: Missing tests.
- Gaps:
  1. `Service.load_templates` (`adr_service.py:1042-1113`), the public service-mode entry, has no test for the new validation outcome (S3 shows log for some errors, raise for others).
  2. Validator branches with no coverage in the focused run: `common_utils.py:384` (non-string template name), `391` (non-dict entry), `449` (non-string `item_filter`), `509` (non-dict mapping).
  3. Re-validating an `Image` with a different file resets `enhanced` (`item.py:326`); on `main` it stayed `True` after an enhanced TIFF. No test covers the reset.
  4. After RVW-001 is fixed: Rootless serverless import caught as `ADRException`.
- Measured coverage: Focused changed-line coverage is 98/102 = 96.1% (line coverage only; tests listed under Test Review). Codecov reported 91.26% patch coverage on `155f407`. The final 85% gate belongs to phase `09`.

## Backwards Compatibility

- Broken: Rootless serverless import exception type (RVW-001).
- Changed for malformed input, intended by the PR: Orphaned templates, extra roots, duplicate child listings, missing child or parent entries, cycles, non-list `children`, non-string `item_filter`, invalid `params` or `sort_selection` are now rejected before anything is created, in both modes. On `main` some of these imported part of the tree without error (orphans, extra roots), and others failed with `KeyError`, `AttributeError`, or `UnboundLocalError`. Every template JSON shipped in the repository still loads (S2).
- `Service.load_templates` now raises `ValueError` for tree errors where `main` either imported part of the tree or raised `KeyError` (RVW-004).
- Serverless invalid `params` type changed from `TypeError` (raised by `Template.set_params` mid-import) to `ValueError` (raised before import). The remote path raised `ValueError` before and after.
- Images: Ordinary TIFFs that raised `ADRException("The enhanced image is empty")` are now accepted and stored as PNG. Enhanced TIFFs keep their format (`test_item_is_enhanced[case.tif-True]`).
- PDF export: Missing parent folders are now created; an unwritable destination now fails before rendering instead of after; an existing file survives a failed render (it was never touched on `main` either, because `main` rendered first). After RVW-012 only an existing folder name or a path through a file fails before rendering; a read-only or locked file fails after it, as on `main` (trade-off accepted by the human on 2026-12-02). The default filename and single template lookup are unchanged (`test_export_report_as_browser_pdf_default_filename_reuses_template_lookup`).
- Remote loader bug fix: On `main`, `Server._build_templates_from_parent` recursed into every child with the last `child_template`, attaching all grandchildren to the last child. The `zip` at `report_remote_server.py:1440` fixes it (`test_load_templates_preserves_remote_branch_parents`).

## Public API Review

- New public function `common_utils.validate_template_tree(templates)`. The name fits the module's other helpers. It returns the root ID, which both loaders use. Type hints are missing (RVW-002).
- Serverless `ADR.load_templates` docstring now says `ValueError`; it omits `TemplateEditorJSONLoadingError` (RVW-004) and breaks the released `ADRException` contract (RVW-001).
- `ADR.export_report_as_browser_pdf` docstring adds the parent-folder behavior, `OSError`, and the Notes paragraph. These match the code and the S4 run.
- No signature changed.

### JSON import and export API names (requested by the human on 2026-12-02)

| Mode | Class | Method | Input | Released |
|------|-------|--------|-------|----------|
| Service | `Service` | `load_templates(json_file_path: str)` | file path | yes (v0.10.1) |
| Service | `Service` | `import_items_from_json(document: str \| Path \| dict)` | path or dict | no (BETA, in no tag) |
| Service | `Report` | `export_json(json_file_path: str)` | writes templates to a file | yes |
| Serverless | `ADR` | `load_templates(templates: dict)` | dict | yes (v0.10.2) |
| Serverless | `ADR` | `load_templates_from_file(file_path: str \| Path)` | file path | yes |
| Serverless | `ADR` | `import_items_from_json(document: str \| Path \| dict)` | path or dict | no (BETA, in no tag) |
| Serverless | `Template` | `to_dict()` / `to_json(filename: str)` | returns dict / writes a file | yes |
| Low level | `Server` | `load_templates(templates: dict, logger=None)` | dict | yes |
| Low level | `Server` | `load_templates_from_file(file_path: str \| Path)` | file path | yes |
| Low level | `Server` | `import_items_from_json(document, *, logger=None)` | path or dict | no (BETA) |
| Low level | `Server` | `get_templates_as_dict(root_guid)` | returns dict | yes |

Confusing points:

1. Templates are "loaded" and items are "imported", and both read the same kind of input (a JSON file or its dict).
2. `load_templates` means a file path on `Service` and a dict on `ADR` and `Server`.
3. Items accept a path or a dict in one method; templates need two methods (`load_templates` and `load_templates_from_file`) in serverless and low-level mode, and only the path form exists on `Service`.
4. Export names differ in every class: `Report.export_json`, `Template.to_json`/`to_dict`, `Server.get_templates_as_dict`.

Renaming the released `load_templates` methods would break users, so any rename needs the old names kept as aliases. `import_items_from_json` is unreleased BETA, so it can still be renamed freely. This is new public API surface outside this PR's fix scope, so it is not a finding here. By human decision on 2026-12-02 it moved to a separate session and pull request based on `main` (session `json-import-naming`): One consistent naming and usage scheme for template and item JSON import, with the released template methods kept as aliases that emit `DeprecationWarning`.

## Performance / Complexity Review

- `validate_template_tree` is O(N + E) time and O(N) space for N templates and E child links. The cycle check is iterative, so deep trees cannot hit the recursion limit there. The loaders' `_build_templates_from_parent` recursion is unchanged.
- `_check_template` now runs twice per template (preflight and again in `populate_template`), and `params` is serialized twice (preflight `json.dumps` and `set_params`). Both add O(N) work on small inputs; the cost is unmeasured and expected to be negligible. RVW-005 (location 3) removes the second pass.
- PDF export holds the destination file open during rendering. No extra I/O. RVW-012 replaces this with a temporary file written after rendering.
- No N+1 queries: The serverless loader issues the same saves as before, now inside one transaction.

## Source Documentation Grounding

- Installed versions (project venv): Django 5.2.19, Pillow 13.0.0, Python 3.14.10. `pyproject.toml` allows `django>=4.2.27,<6.0.0`.
- Django `transaction.atomic()` (https://docs.djangoproject.com/en/5.2/topics/db/transactions/#django.db.transaction.atomic): "If there is an exception, the changes are rolled back." Without `using`, Django uses the `"default"` database. `Template.save()` and `Template.create()` also default to `"default"` (`serverless/base.py:480`, `680`), so the transaction covers every write. The same API exists in Django 4.2.
- Python `open()` modes (https://docs.python.org/3/library/functions.html#open): `"x"` raises `FileExistsError` if the file exists; append mode forces writes to end of file only "on some Unix systems". Linux `O_APPEND` and the Windows CRT ("If the file is open for appending, the operation begins at the current end of the file", https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/write) both write at end of file, so `truncate(0)` then `write` lands at offset 0 on both supported platforms. Verified on Windows (local) and Linux (CI) by `test_export_report_as_browser_pdf_prepares_destination[True]`.
- `io.IOBase.truncate` (https://docs.python.org/3/library/io.html#io.IOBase.truncate): "The current stream position isn't changed."
- `Path.mkdir(parents=True, exist_ok=True)` raises `FileExistsError` when the path exists as a file; `Path.unlink(missing_ok=True)` exists since Python 3.8 (https://docs.python.org/3/library/pathlib.html#pathlib.Path.mkdir, `#pathlib.Path.unlink`). The `parent_file` test case relies on the first point.
- `json.dumps` (https://docs.python.org/3/library/json.html#json.dumps) raises `TypeError` for non-serializable objects; the circular-reference check raises `ValueError` in CPython. The code catches both.
- Pillow `Image.open` is lazy and `Image.size` is `(width, height)` (https://pillow.readthedocs.io/en/stable/reference/Image.html). The branch now reads `size` before `is_enhanced` seeks to later frames, so width and height come from frame 0.
- No usage was left unverified. No undocumented or private third-party internals are used by production code. The test at `tests/serverless/test_item.py:906` imports `data.conditional_format` from the ADR installation (RVW-003).

## Code Quality / Readability

- Architecture fit: Both loaders keep their existing flow (`load_templates` finds the root, `_populate_template` delegates to `common_utils.populate_template`, `_build_templates_from_parent` recurses). The branch adds one shared preflight, `validate_template_tree`, beside `_check_template` in `common_utils.py`, which is where the shared template-JSON checks already live. No parallel flow. The tree checks fit the import layer; the `params` and `sort_selection` checks duplicate the model setters (RVW-005).
- The serverless transaction wraps only persistence; validation runs first, outside it.
- The PDF export keeps the existing structure (resolve template, compute path, render, write) and moves path preparation before rendering. Directory creation follows the same pattern as `export_report_as_html` (`serverless/adr.py:2000-2001`).
- `ImageContent.process` now computes `_enhanced` on every validation, which also removes a stale-`True` case.
- Missing comments: RVW-007. No meta content (comments or docstrings that describe the branch or the act of changing) was found in the diff.
- String transformations: None added. `_check_template_name_convention` parses `Template_<n>` with `split("_")` as before.

## Python Typing Review

- Missing hints on six added or changed functions: RVW-002.
- No local-variable annotations were added. No `Any`, `cast`, or `type: ignore` was added.
- Serverless `load_templates` and `export_report_as_browser_pdf` were already fully annotated.

## Reuse / DRY / Duplication

- Reuses `JSON_NECESSARY_KEYS`, `REPORT_TYPES`, `ENHANCED_IMAGE_EXTENSIONS`, `is_enhanced`, `png_compatible_image`, and the existing `Image.save` conversion path. The ordinary-TIFF conversion matches service mode (`report_utils.py:289-296`).
- Field validation duplicated from the model setters, including a third copy of the sort-selection values and the double `_check_template` pass: RVW-005.
- Files and checks covered by this search: The four changed production files, `constants.py`, `serverless/template.py`, `utils/report_objects.py`, `utils/report_utils.py`, `adr_service.py`.

## Assumptions Surfaced

- Append-mode writes go to end of file. True on Linux and Windows (see Source Documentation Grounding); not guaranteed on every platform by Python's docs.
- "Ordinary TIFF" means a TIFF in a PNG-compatible mode. `F` (float) and `CMYK` TIFFs pass validation and fail at save with `ADRException("Error converting image to png: cannot write mode ... as PNG")` (S7). On `main` they failed earlier with "The enhanced image is empty". RVW-011 restores the early rejection.
- The preflight covers the checks in `_check_template` and the tree. A check that runs only inside a setter still fails mid-import in remote mode, for example the beta HTML check under `ADR_VALIDATION_BETAFLAG_ANSYS=1` (S6). Serverless mode rolls back. This partial-persist behavior exists on `main` (Suggestions, Pre-existing).
- The default `"default"` database alias is the one that holds templates. `transaction.atomic()` and `Template.save()` both assume it.
- Parent directories created by a failed export are left in place, as `export_report_as_html` does.

## Assert Usage

No `assert` in production code. Tests use `assert` as usual; `tests/serverless/test_adr.py:1755` asserts inside a patched `Template.save` to check that the root was saved before the simulated failure.

## Cross-Platform Review

- Paths use `pathlib`. The append-and-truncate write works on both platforms (Windows locally, Linux in CI).
- On Windows the destination file is closed before `unlink` runs (the `with` block exits before the `except` handler), so cleanup does not hit a sharing violation. Confirmed by the S4 run on Windows.
- No platform conflict with repository requirements.

## Test Review

Focused tests run on this head (Windows, Python 3.14.10, local ADR 26.1 Student install for serverless cases):

- `tests/test_report_remote_server.py -k "populate_template or rejects_malformed_tree or preserves_remote_branch"`: 36 passed.
- `tests/serverless/test_adr.py tests/serverless/test_item.py --use-local-launcher --install-path <v261> -k "load_templates or prepares_destination or destination_error_precedes or render_failure_preserves or default_filename_reuses or is_enhanced or conversion_to_png or non_enhanced_tiff or enhanced_image or table_conditional_formatting"`: 25 passed.
- Combined coverage run: 60 passed; changed-line coverage 98/102 = 96.1%. Missing lines: `common_utils.py` 384, 391, 449, 509.

CI (Linux, ADR Docker image, Python 3.12, run 46971033462): Every new behavior test passed; the 4 failures are RVW-003. The 3.11, 3.13 and 3.14 jobs were cancelled and have not run on this head. `check-issue-link` also fails: The PR body has no TFS work-item line, which only the human can add.

Assessment:

- Good: Rollback test with a real database and a late save failure (`test_load_templates_rolls_back_child_save_failure`); destination tests use `tmp_path` and only stub the renderer, an external boundary; `test_load_templates_preserves_remote_branch_parents` is a regression test for the remote recursion bug; `test_non_enhanced_tiff_converts_to_png` checks stored format and size.
- Findings: RVW-003 (blocking, CI; a review fix by human direction), and RVW-008, RVW-009, RVW-010 (`Deferred to 09`).
- No existing test was weakened. `test_is_enhanced_fails_on_non_enhanced_tiff` was replaced by `test_non_enhanced_tiff_converts_to_png` because the intended behavior changed (ordinary TIFFs are accepted). `test_item_is_enhanced` and `test_image_conversion_to_png` were parametrized; their original cases remain.
- Flake risk: None found. Tests patch `ADR._render_template_as_browser_pdf` and `Template.save` (collaborators of the subject) through `monkeypatch`, which restores them.

## Independent Verification

Acceptance criteria derived from the PR description and public docstrings, independent of the branch's tests:

1. A malformed template tree is rejected before any template is created, in both modes.
2. A serverless import that fails part-way leaves the database as it was.
3. Every valid template export still loads.
4. Ordinary TIFF and JPEG images are accepted; enhanced TIFFs keep their format.
5. PDF export creates missing parent folders, fails before rendering on an unusable destination (an existing folder name or a path through a file; after RVW-012 a read-only or locked file is reported after rendering, as accepted by the human), keeps an existing file when rendering fails, and removes a file it created when rendering fails.
6. Existing public exception contracts are preserved.

Scenarios run on head `ae99aef` (Windows, project venv):

| ID | Criterion | Scenario | Expected | Observed |
|----|-----------|----------|----------|----------|
| S1 | 6 | serverless `load_templates` with no root | `ADRException` (released contract) | `ValueError`, not an `ADRException` (RVW-001) |
| S2 | 3 | `validate_template_tree` on every template JSON in `default_templates/`, `tests/`, `doc/` | all pass | all 6 pass, root `Template_0` |
| S3 | 1, 6 | `Service.load_templates` with orphan, bad `sort_selection`, non-list `children`, valid | one consistent outcome per error kind | orphan and `sort_selection` raise `ValueError`; non-list `children` is logged and returns `None`; valid input makes 3 `put_objects` calls (RVW-004) |
| S4 | 5 | unmocked `export_report_as_browser_pdf` on ADR 26.1, which fails inside the renderer with "Browser PDF export is not supported for Ansys 2026 R1" | new file removed; existing file unchanged | new file removed; parent folders created by the call remain; existing file still `b"OLD-CONTENT"` |
| S5 | 1 | `Service.load_templates` with no root | clear error | `UnboundLocalError` from `adr_service.py` before validation runs (Pre-existing; now RVW-015) |
| S6 | 1 | `Server.load_templates` with `ADR_VALIDATION_BETAFLAG_ANSYS=1` and `<div>` in `Template_3.params` | rejected before persistence | `ValueError` after 2 `put_objects` calls (Pre-existing, Suggestions) |
| S7 | 4 | ordinary TIFFs in modes RGB, RGBA, L, I;16, I, F, CMYK through `is_enhanced` and `png_compatible_image` | convert to PNG | all convert except `F` and `CMYK` (`OSError: cannot write mode ... as PNG`) |

Criteria 2 and 4 were also exercised through real entry points with a real database by the focused tests (local ADR 26.1 and CI's ADR image). A real browser render (criterion 5 success path) needs ADR 27.1 or later, which this machine lacks; that path is covered only by tests that stub the renderer. CI cannot close it either: Its export tests stub the renderer, and the CI ADR image cannot render real report templates. By human decision on 2026-12-03 this path is checked by reading the code, not by running it, and is reported as a code-reading check, not a runtime pass.

Claims challenged: The PR says ".jpeg" support is new, but `main` already lists `jpeg` in `IMAGE_EXTENSIONS` (`constants.py:69`); the branch's net diff only adds a test. The commit message for `a03227704b` says "all template fields" are validated before persistence; S6 shows a setter-only check that still runs after persistence in remote mode.

## Repeated Defect Search

- Exception-type changes on released APIs (RVW-001): Searched the diff for changed `raise` statements and removed exception paths. Other occurrence: `ImageContent.process` no longer raises `ADRException` for ordinary TIFFs, which is the intended feature, not a break. No other confirmed occurrence.
- Mixed exception types for one failure kind (RVW-004): Only `_check_template` and `validate_template_tree`.
- Field validation duplicated from the model layer (RVW-005): Compared every check in `_check_template` with `serverless/template.py` and `utils/report_objects.py` setters. Confirmed duplicates: `params` type and serialization, `sort_selection` values. Not duplicates: Name and tree checks, `report_type` membership (the remote `TemplateREST.factory` path has no equivalent check), `item_filter` stanza parsing. `rg '"first", "last"' src` found three sort-selection sites; one is new.
- Missing hints on changed functions (RVW-002): Every function touched by the diff was checked; six confirmed, two already annotated.
- Post-preflight failures in remote import (S6): `set_params` in `report_objects.py:450-458` and `1578-1586`; serverless `set_params` at `serverless/template.py:406-407` is protected by the transaction.
- Unexamined: Low-level `report_objects.TemplateREST` setters beyond `set_params`, `set_sort_selection`, `set_filter`, `set_tags`.

## Incident Diagnostics

- Template import: Every validation message names the template ID and the bad field or link, which identifies the failing entry. `Service.load_templates` logs `TemplateEditorJSONLoadingError` with details, but `ValueError` escapes with no log entry (RVW-004). Serverless rollback is not logged; the original exception propagates, which identifies the failure, but nothing says the import was rolled back.
- PDF export: `OSError` from `mkdir` or `open` carries the path. Render failures propagate as `ADRException` with the reason (S4). If `unlink` fails during cleanup, its `OSError` becomes the raised exception and the render error survives only as `__context__`. RVW-012 replaces this cleanup path.
- Images: Conversion failures for `F`/`CMYK` TIFFs surface at save as `ADRException` with Pillow's reason. After RVW-011 these modes fail at construction, and any other conversion failure fails every save the same way.
- No secrets or payloads are logged by the changed code.

## Documentation Review

| Changed behavior | Durable documentation | Result |
|------------------|-----------------------|--------|
| Template preflight validation, both modes | serverless `load_templates` docstring (updated); `Server.load_templates` and `Service.load_templates` docstrings (not updated); `doc/source/serverless/templates.rst:291-298` (not updated) | Gap: RVW-004, RVW-006 |
| Serverless all-or-nothing template import | `doc/source/serverless/templates.rst:291-298` | Gap: RVW-006 |
| Rootless error type | serverless `load_templates` docstring (changed to `ValueError`) | Break: RVW-001 |
| Ordinary TIFF accepted, stored as PNG | `doc/source/serverless/items.rst:21`; `Image.save` docstring already says non-enhanced images are stored as PNG | Gap: RVW-006 (the `items.rst` sentence is fixed under RVW-011) |
| PDF destination preparation and cleanup | `export_report_as_browser_pdf` docstring (updated, published via autosummary; RVW-012 updates it again); `doc/source/serverless/browser_pdf.rst:64-84` (not updated) | Gap: RVW-006 (the `browser_pdf.rst` passage is added under RVW-012) |
| Remote branch-parent fix | none needed; restores documented intent of a tree import | Not applicable: No doc described the wrong behavior |

Validation: CI "Build docs" passed on `ae99aef`; it must pass again after the RVW-001, RVW-011 and RVW-012 doc and docstring updates. CHANGELOG is excluded by the engineering contract.

## Suggestions

- Simpler cycle check (related to RVW-007): After the parent checks pass, every non-root template has exactly one listed parent and the root is nobody's child, so any cycle is unreachable from the root. One traversal from the root that compares the visited count with `len(templates)` would replace the `visiting`/`visited` search at `common_utils.py:546-562` (about 17 lines down to about 8). Trade-off: The message would say a template is unreachable rather than naming a node in a cycle, and the `detached_cycle` test would need a new expected message.
- Update the PR description: `.jpeg` acceptance is already on `main`.
- Pre-existing: `PIL_image_to_data` reports `format='tif'` for the PNG bytes it returns for a plain TIFF (`utils/report_utils.py:284-296`). Same code at `8e9ec3f`. The wrong-page part of this path is now RVW-016.
- Pre-existing: A three-frame RGB/RGBA/F TIFF whose `ImageDescription` is not JSON fails validation with a raw `json.decoder.JSONDecodeError` raised from `is_enhanced` (`utils/report_utils.py:162`). Same call path at `8e9ec3f`.
- Pre-existing: Remote `Server.load_templates` persists earlier templates when a later template fails a setter-only check, such as the beta HTML check in `TemplateREST.set_params` (`utils/report_objects.py:1583-1584`). Same behavior at `8e9ec3f`. Impact: Partial remote imports under `ADR_VALIDATION_BETAFLAG_ANSYS=1` (S6).
