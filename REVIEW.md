# Review

> Created by: Claude Opus 4.8 (Cursor agent)
> Created at: 2026-08-07 13:58 (UTC-4)
> Updated at: 2026-08-07 13:58 (UTC-4)

Scope of this review: branch `fix/html-export-relative-script-warnings` against `origin/main`.

- Merge base: `4e3804ea413eedbf60b7037bd2af043b414fb680`
- Branch commit under review: `8afbd9f7d fix: avoid reprocessing rewritten HTML export paths`
- Files changed (2, +60 / -0):
  - `src/ansys/dynamicreporting/core/serverless/html_exporter.py` (+12)
  - `tests/serverless/test_html_exporter.py` (+48)

## Verdict

Approve with two minor non-blocking items.

The change is a small, correct, well-targeted bug fix. During the standalone HTML export, the generic `<script ...>` rewrite pass runs after the dedicated `<script src=...>` pass and re-scans script tags whose paths were already rewritten to `./media/...` or `./ansys{ver}/...`. The legacy quote heuristic then treated the leading `.` as an opening quote, extracted a truncated token such as `/media/jquery`, failed to find that file, and logged `Warning: Unable to find local file for path: ...`. The fix detects the already-rewritten relative path (a pattern preceded by `.`) and skips it. Backwards compatibility is preserved, the public API surface is untouched, and a regression test covers both the warning suppression and the rewritten paths.

Evidence gathered:

- Focused test passes on Windows: `1 passed in 0.12s`, `platform win32 -- Python 3.13.14, pytest-9.1.1` (`tests/serverless/test_html_exporter.py::test_script_src_blocks_are_not_reprocessed_after_relative_rewrite`).
- `pre-commit run --files <the two changed files>`: all hooks `Passed` or `Skipped` (ruff format, ruff check, codespell, license headers, and others).

## Plan Compliance

No planning artifacts are checked into the repo. Searched the whole tree for `FEATURE_SPEC_AND_PLAN.md`, `SPEC.md`, `IMPLEMENTATION_PLAN.md`, `PLAN*.md`, `DRAFT_PLAN.md`, and `GPT_EXECUTION_PROMPT.md`; none exist. The only Markdown in the root is the standard project set (`README`, `CONTRIBUTING.md`, `CHANGELOG.md`, `AGENTS.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `CONTRIBUTORS.md`).

With no locked plan present, plan compliance is measured against the commit message, which states: "Skip already-relative script asset paths during the generic export rewrite pass so standalone exports stop logging fake missing-file warnings for assets that were already rewritten and copied."

The implementation matches that intent exactly:

- It adds the skip in the generic pass (`_replace_files`), which is where the reprocessing happens.
- It targets already-relative paths (those preceded by `.`).
- It stops the fake warnings, verified by the regression test asserting no `Unable to find local file for path` record.

No divergence from the stated intent. No architecture change, no scope creep.

## Blocking Issues

None.

## Non-Blocking Issues

### NB-1 (typing contract): new test function has no `-> None` return annotation

`tests/serverless/test_html_exporter.py:360`

```python
def test_script_src_blocks_are_not_reprocessed_after_relative_rewrite(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
):
```

The parameters are annotated, but the return type is not. The Python typing contract for this workflow asks every added function to annotate its return value. Every other test in this file (and in `test_pdf_renderer_browser_binary.py`) also omits `-> None`, so the new test matches the repo's pytest convention rather than the contract.

This is a genuine tension between the contract and the existing test convention. It carries no runtime risk. Recommended fix in the next pass: add `-> None` to satisfy the contract. If the maintainer prefers to keep tests convention-consistent instead, that is a defensible call to record and close, not silently ignore.

### NB-2 (comment accuracy): the example arrow overstates the visible effect

`src/ansys/dynamicreporting/core/serverless/html_exporter.py:226-227`

```python
            # quote heuristic, which would otherwise truncate them at the next
            # ``.`` (for example ``./media/jquery.min.js`` -> ``/media/jquery``).
```

The arrow describes the token the heuristic *parses*, not the path the exporter *writes*. Traced end to end, the pre-fix path stays intact in the output because `_process_file` returns the original reference on a miss (`html_exporter.py:483-486`), so `text[:idx1] + new_path + text[idx2:]` reassembles the identical string. The real, observable symptom is the spurious warning; visible truncation only happens in the unlikely case where a file named after the truncated token (for example a file literally named `jquery`) exists on disk.

The comment is not wrong about the parse, but a junior reader can read the arrow as guaranteed path corruption. Recommended fix: adjust the comment to say the primary effect is a fake missing-file warning, with truncation possible only when the shortened name resolves to a real file. Low severity.

## Backwards Compatibility

Preserved. Details:

- `ServerlessReportExporter` is an internal class. Its two callers are the public methods `ADR.export_report_as_html()` (`serverless/adr.py:1782`) and `ADR.render_report_as_browser_pdf()` via `_render_template_as_browser_pdf()` (`serverless/adr.py:1506`). No public signature changed.
- The fix only removes work: it skips a redundant `_process_file` call for already-rewritten paths. For every realistic input, the exported HTML and copied assets are byte-for-byte identical to before; only the spurious `logger.warning` calls disappear.
- Existing tests in `test_html_exporter.py` exercise the un-rewritten (absolute) paths, which still reach the legacy heuristic unchanged, because their patterns are preceded by a quote character, not `.`.

## Public API Review

No new or changed public API. The exporter reports problems through `self._logger.warning(...)`; it does not raise library-specific exceptions to callers, so no framework exception leaks through the public export methods. The fix keeps that contract intact.

## Performance / Complexity Review

Net positive, and no new risk.

- The added branch is O(1) per match: one index read (`text[idx1 - 1]`) and one comparison.
- Loop termination is safe. On the skip path, `current = idx1 + len(matched_pattern)` with `idx1 >= current` and `len(matched_pattern) > 0` (patterns are `/static/...`, `/media/`, `/ansys{ver}/`), so `current` strictly increases. No infinite loop.
- The fix removes redundant filesystem lookups (`source_file.is_file()`) for already-rewritten script paths, so it is slightly faster on pages with many scripts.

## Source Documentation Grounding

- Production change uses only the standard library (`str.find`, indexing, `len`) and the module's existing patterns; nothing needs external documentation.
- The test uses pytest's `caplog` fixture and the `LogCaptureFixture` type. The usage is idiomatic: `caplog.set_level(logging.WARNING, logger=logger.name)` scopes capture to the injected logger, and records are read via `record.getMessage()`. This matches the documented `caplog` API (https://docs.pytest.org/en/stable/how-to/logging.html) and the `pytest.LogCaptureFixture` type (https://docs.pytest.org/en/stable/reference/reference.html#pytest.LogCaptureFixture). The injected logger propagates to the root by default, so caplog's root handler captures its records.

## Code Quality / Readability

Clean and minimal.

- `matched_pattern` is reset to `""` at the top of each iteration (`html_exporter.py:212`) and set only when a pattern is found, then read only after the `idx1 == -1` early return, so it can never be read stale or empty.
- The `idx1 > 0` guard prevents a negative index on `text[idx1 - 1]`. In practice `idx1` is never `0` for a real block, and when `idx1 == 0` the code falls through to the pre-existing legacy line with the same behavior as before, so the guard adds safety without changing behavior.
- The comment block is longer than average (6 lines) but earns its length: the two-pass ordering and the truncation mechanism are not obvious from the code. See NB-2 for a small accuracy tweak.

## Python Typing Review

- `_replace_files(self, text: str, inline: bool = False, size_check: bool = False) -> str` is fully and accurately typed; its signature is unchanged.
- The new local `matched_pattern = ""` is correctly left unannotated. The contract says not to annotate locals, and inference gives it `str`.
- New test parameters are annotated (`tmp_path: Path`, `caplog: pytest.LogCaptureFixture`). The missing return annotation is captured in NB-1.

No advanced, crowded, or type-only annotations were introduced.

## Reuse / DRY / Duplication

No duplication introduced. The `.`-preceded-pattern check is the minimal signal available at this layer:

- `self._filemap` is keyed by the original absolute pathname, so it cannot recognize the rewritten `./media/...` form that appears in the second pass.
- `_find_block` cannot distinguish `./media/` from `/media/` because the former contains the latter, so the block is legitimately re-selected and the skip has to live in `_replace_files`.

No existing helper does this job, so this is not a reinvention.

## Assumptions Surfaced

1. Rewritten asset paths always begin with `./`. Confirmed in `_process_file`: the two output forms are `./media/{basename}` (`html_exporter.py:533`) and a path built by replacing the static URL prefix with `./` (`html_exporter.py:529`). Both start with `./`, so the `.`-prefix check reliably catches every rewritten path and never misses one.
2. A `.` immediately before a recognized pattern means "already rewritten," because original references are absolute (`/static/...`, `/media/...`, `/ansys{ver}/...`) with no `./` variants (documented in the `_replace_files` docstring). Original references are therefore preceded by a quote, not a dot.
3. The rewrite loop relies on non-empty URL patterns. This is guaranteed for the public path: `ADR` validates that `media_url` and `static_url` start and end with `/` (`serverless/adr.py:655-669`). An empty pattern is unreachable through the public API. FYI only, not a defect: if `ServerlessReportExporter` were constructed directly with an empty `media_url`/`static_url`, the skip branch could spin, but that is a pre-existing constraint of the loop, not something this change created for realistic inputs.

## Assert Usage

No `assert` statements in production code. The regression test uses `assert`, which is expected in tests.

## Cross-Platform Review

Safe on Linux and Windows.

- The fix is pure string logic with no path separators or OS calls.
- Rewritten URLs use literal `/` (correct for HTML/URLs on every platform); on-disk targets use `pathlib` (`self._output_dir / "media" / basename`), which is OS-correct.
- Direct evidence: the new test was executed and passed on `win32` with Python 3.13.14. The same string operations behave identically on Linux, and `os.path.dirname` preserves forward slashes on both platforms, so the `./ansys{ver}/...` assertion holds on Linux too.

## Test Review

The new test `test_script_src_blocks_are_not_reprocessed_after_relative_rewrite` is a valid regression test.

- Behavior under test, not implementation: it asserts (a) no `Unable to find local file for path` warning is logged and (b) the two script `src` attributes are rewritten to `./media/jquery.min.js` and `./ansys252/nexus/utils/js-unzip.js`. Both are observable outputs.
- Red/green: without the fix, the generic `<script>` pass re-parses `./media/jquery.min.js` and `./ansys252/...`, extracts `/media/jquery` and `/ansys252/nexus/utils/js-unzip`, and logs the warning for each, so assertion (a) fails. With the fix, both are skipped. (Verified green by execution; the red direction is established by tracing `_replace_files` against `_process_file:483-486` rather than by editing tracked code, which this phase must not do.)
- Fixtures: uses native `tmp_path` and `caplog`, plus the existing `_write` helper. No hand-rolled infrastructure. It injects a named logger and scopes `caplog` to it, which is clean isolation.
- Subject is not mocked: the test drives the real `export()` pipeline. Good.
- Coverage: both skip forms (`./media/...` and `./ansys{ver}/...`) execute the new branch (`html_exporter.py:228-230`), covering the changed lines.

Observations (not defects in this change):

- Marker consistency. The new test is marked `@pytest.mark.ado_test`, matching lightweight unit tests elsewhere (for example the resolver tests in `test_pdf_renderer_browser_binary.py`). The MathJax and directory tests in the same file are unmarked. The new test follows a valid existing pattern; the in-file inconsistency predates it. See Suggestions.
- Message coupling. Assertion (a) depends on the substring `Unable to find local file for path`. That is the specific warning being fixed, so it is an acceptable contract test rather than a brittle wording check; it will only break if the warning text is intentionally changed.

## Documentation Review

Material changed behaviors and their documentation-checkpoint result:

1. Spurious `logger.warning("...Unable to find local file for path...")` calls are no longer emitted for already-rewritten script paths during standalone export.
2. Already-rewritten relative asset paths are skipped by the generic rewrite pass instead of being re-parsed.

Checkpoint result: **Not applicable** (evidence-based).

- The user-facing documentation for this feature is `doc/source/serverless/templates.rst`, section "Exporting to HTML" (lines ~390-427). It describes the output structure (a main HTML file plus `media`/`static` asset directories) and the prerequisites (`static_directory` configured, `setup(collect_static=True)`, at least one identifying kwarg). None of those statements change.
- The public API signature of `export_report_as_html()` is unchanged, and the exported artifacts are unchanged.
- No durable doc mentions the internal warnings or the two-pass rewrite, so there is nothing to correct there.
- Per the engineering contract, the changelog is out of scope and is not required here.

No durable documentation update is required for this change.

## Suggestions

Optional only. Not required in the review-fix pass unless explicitly approved.

- S-1 (architecture, follow-up): the root cause is that the generic `<script ...>` pass overlaps the dedicated `<script src=...>` pass on the same tags. A larger, separate change could make the passes non-overlapping (for example, skip blocks already fully rewritten), which would remove the need for the `.`-prefix heuristic. Out of scope for a bug fix; worth a tracked follow-up.
- S-2 (test hygiene): consider aligning the `ado_test` marker across `test_html_exporter.py` so the MathJax and directory tests carry the same marker policy as the rest of the file. Separate cleanup, not part of this fix.
- S-3 (defensive): if `ServerlessReportExporter` is ever intended to be used directly (outside `ADR`), a guard against empty `media_url`/`static_url` patterns in `_replace_files` would keep the loop safe independent of `ADR` validation.
