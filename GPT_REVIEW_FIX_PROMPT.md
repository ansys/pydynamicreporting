# GPT Review-Fix Prompt — Harden ADR Install Resolution (`fix/installer-version`)

_Created by: Claude Opus (post-implementation review phase)_
_Created at: 2026-07-20_
_Updated at: 2026-07-20_

This is the final, paste-ready prompt for the GPT review-fix pass. It is
self-contained. Fix all valid review findings recorded in `REVIEW.md` for the
branch `fix/installer-version` (net diff = commit `eee3cddfa`, "Harden ADR
install resolution for launcher paths").

## Skills

Use these skills as supporting procedures only:

- incremental-implementation
- source-driven-development
- verification-before-completion
- receiving-code-review

## Skill Handling Rule

- Use only the explicitly linked skills listed in this prompt.
- The prompt is the contract. The locked task artifacts (`REVIEW.md`,
  `WALKTHROUGH.md`, and any present spec/plan) are the contract for execution.
- Skills are supporting procedures only.
- If a skill conflicts with this prompt, this prompt wins.
- If a conflict is material, stop and ask instead of silently choosing.
- Do not use any skill to expand scope, add architecture changes, add tests, add
  unrelated refactors, or override the explicit instructions in this prompt.

## Engineering Contract

Use this contract as the single shared engineering standard for planning,
execution, review, and review-fix work.

### Plan adherence

- If there is a plan, and only when a plan is provided explicitly, follow the
  plan exactly.
- No divergence.
- No creativity.
- No architecture changes.
- Just execute what is written.
- If the plan, code reality, or user request conflicts with another instruction,
  stop and ask.
- If you have questions, cannot make a decision, do not have enough context, or
  hit conflicts, DO NOT MAKE ASSUMPTIONS. STOP. ASK. GET CONFIRMATION. THEN
  PROCEED.

### Scope control

- Do not change, refactor, or reorganize unrelated code unless absolutely
  necessary.
- Suggestions to improve surrounding code are always welcome, but put them in a
  separate "Not Doing / Suggestions" section instead of implementing them.
- Ignore DevOps, packaging, building, and test-related work unless otherwise
  specified in the plan or prompt.
- Keep UI changes local to UI code only. Do not touch other code for UI changes
  unless the plan explicitly requires it.
- Match existing style guidelines.
- Do not write the changelog.

### Performance and complexity

- No time-based waiting hacks.
- No hacky retry loops.
- Keep a check on algorithmic time complexity and space complexity.
- Use the best solution after weighing options.
- Do not choose brute-force methods or quadratic operations unless the plan
  explicitly justifies them and the data size makes them safe.
- Write code while keeping code readability in mind.
- Prefer code readability over overly complicated changes to achieve best
  performance/time complexity.
- If a change requested reduces performance or makes performance worse, stop and
  tell me before implementing it.
- Explain performance concerns with enough detail that a junior developer can
  understand them.

### Dependencies, frameworks, and documentation grounding

- No third-party libraries without explicit approval.
- If a third-party library is approved, check usages of libraries/frameworks
  against the correct documentation and make sure usages are grounded 100% in
  documentation.
- Always ground development work involving libraries 100% in documentation with
  zero assumptions.
- If documentation is poor, find the source code of the library if it is open
  source, clone it in a temporary folder, and read it thoroughly to augment your
  understanding of the existing documentation.
- Make sure usages use the latest APIs.
- Flag outdated APIs.
- Check that library/framework usages are justified and not unnecessary.

### Public APIs and exceptions

- Changes in user-facing APIs must be backwards compatible, unless the app
  version is unreleased.
- If a third-party library is used in a public-facing API, the user should never
  see library/framework-specific exceptions raised.
- Use custom errors/exception classes instead. Reuse existing classes in the
  codebase or create custom ones if needed.
- Do not chain exceptions when doing so would expose implementation/library
  details to users.
- If logging is used and available, dump the trace using the logger for
  debugging purposes.
- If changes touch public APIs or add new public APIs, ensure they are
  user-friendly, intuitive, blend well with the existing public API set, and are
  named properly.

### Code quality and maintainability

- Reuse existing code wherever possible.
- Keep code DRY.
- Follow separation of concerns.
- Follow the single responsibility principle.
- Use proper imports.
- Do not load files as blobs and execute the code within another block of code.
- Do not use assert statements in production code. Assert statements are allowed
  only in test files.
- Surface all assumptions.
- If changes reinvent or duplicate something already in the source code, stop and
  flag it.
- Do not hardcode numbers, versions, or other constants. Reuse existing
  constants, or create new constants in the right places and reuse them
  appropriately.

### Types

- Use correct types when adding types to code.
- Do not use filler types.
- Do not use overly generic types just to satisfy a checker.
- Do not use type-ignore comments to pass CI temporarily.
- Do not add sloppy code like `typing.cast` or cast types in code just to satisfy
  type checkers.

### Comments and documentation

- Always add detailed and brief comments for code where comments make the code
  easier to understand.
- Comments must help people understand the code without paying too much attention
  to it.
- Comments must address the code itself, not be meta commentary about the task.
- Cleaning up stale comments is encouraged.
- Make sure there are comments for every change that is not obvious in terms of
  readability.
- Avoid bloated comment blocks. Use just enough comment detail to help junior
  engineers understand easily.
- Always update related documentation.
- Look for the correct docs folder by backtracking from GitHub Actions workflows,
  Makefiles, or other docs-build configuration.
- Append to the appropriate sections, or create new ones if required.
- Do not write the changelog.

### Cross-platform behavior

- All changes must be strictly cross-platform and must work on both Linux and
  Windows.
- Mac is not a concern.

### Git and verification

- Commit often and incrementally in small increments when committing is allowed.
- Split large commits into sensible parts.
- Add detailed commit messages.
- Explain what you are doing in detail in commit descriptions. There is no limit
  on length; be as detailed as needed.
- Do not claim work is complete without fresh verification evidence.
- Run linter and smoke test if any on every commit, unless the prompt explicitly
  forbids command execution.
- If a command fails, paste the exact error/log back. Never paraphrase logs.

### Tests

- DO NOT WRITE TESTS UNTIL EXPLICITLY ASKED.
- Do not create, modify, or delete tests unless explicitly asked for test
  changes.
- Running existing focused tests/checks is allowed when the prompt asks for
  verification.
- Do not manually run the entire test suite unless explicitly asked. Focused
  tests are better.

When explicitly asked to write tests, follow these rules:

```text
Always keep test code in separate files or folders away from production code. No comingling.
Tests must validate the right things: architecture and behavior, not implementation details.
Avoid unnecessary tests that test temporary hacks or changes.
Make sure tests for these changes are meaningful, not duplicated, not testing transient/temporary issues, not flaky, and maintain at least 95% coverage for the new lines.
Do not manually run the entire test suite unless explicitly asked. Focused tests are better.
Tests must strictly test one behavior per test/method.
```

### Repository-specific execution notes (do not weaken the contract above)

- This repo uses **`uv`** with a checked-in `uv.lock`, and **`ruff-format` /
  `ruff-check`** (not Black) at **`line-length = 100`** (see `pyproject.toml` and
  `.pre-commit-config.yaml`). Match that formatter exactly.
- Some files (`adr_item.py`, `adr_utils.py`, `build_info.py`) may be generated;
  do not hand-edit generated outputs.
- After every commit, activate the project virtual environment, run
  `uv sync --upgrade --all-extras` and `uv lock --upgrade`, and commit any
  resulting `uv.lock` update so CI `Security Scan` checks do not fail. (The
  `uv.lock` is production, not a workflow Markdown artifact — committing it is
  expected.)

## Prompt

You are GPT performing the review-fix pass on the branch `fix/installer-version`
in the PyDynamicReporting repository. The net diff versus `main` is the single
commit `eee3cddfa` ("Harden ADR install resolution for launcher paths"). Fix all
valid findings recorded in `REVIEW.md`.

### Goal

Fix all valid review findings from Opus (in `REVIEW.md`) and stop only when you
have fresh verification evidence or a concrete blocker.

### Success criteria

- Each implemented fix is validated against the actual review finding and the
  current code.
- All valid findings in `REVIEW.md` `Blocking Issues` and `Non-Blocking Issues`
  are fixed, including minor non-blocking issues.
- Scope stays within the original implementation and review contract.
- Backwards compatibility is preserved.
- Verification evidence is reported clearly.
- Any workflow-generated Markdown artifacts created or updated during the
  workflow remain in the target repo root and are never moved to subdirectories
  or alternate paths.
- Any workflow-generated Markdown artifacts created or updated during the
  workflow include `Created by`, `Created at`, and `Updated at` metadata, with
  `Updated at` refreshed on every edit.
- Workflow-generated Markdown artifacts are not staged or committed unless I
  explicitly ask for that.
- The fix pass stages changes, commits them, pushes the branch, and creates a
  pull request only if the current branch does not already have one.

### Context to read before acting

- `REVIEW.md` (the authoritative finding list — read first).
- `WALKTHROUGH.md` (line-by-line explanation of every change).
- `FEATURE_SPEC_AND_PLAN.md`, if present. (Not present at review time.)
- `GPT_EXECUTION_PROMPT.md`, if present. (Not present at review time.)
- The current branch diff against `main`: `git diff origin/main...HEAD`.

### Execution posture

- Understand the context of the current PR before editing.
- Inspect the actual code and review artifacts before deciding whether a finding
  is valid.
- Read likely relevant files in parallel before editing when that shortens the
  loop.
- Prefer dedicated repo/search/edit tools over raw shell when available.
- Carry through implementation and focused verification without waiting for
  step-by-step approval unless blocked.

### The findings to fix (authoritative source: `REVIEW.md`)

Blocking:

- **B1 — Formatting violates the repo's `ruff-format` (line-length 100), failing
  pre-commit/CI.** Verified: `uv run ruff format --check` reports "4 files would
  be reformatted" on `common_utils.py`, `compatibility.py`,
  `report_remote_server.py`, `report_utils.py`. Run the repo formatter so these
  match line-length 100; this reverts the unrelated 88-column wrapping introduced
  by the commit. Do not introduce wrapping the configured formatter would undo.
  Keep the diff tight — the genuine logic change is only ~40 lines.

Non-blocking (all must be fixed):

- **N1 — Import-order churn** in `compatibility.py`, `common_utils.py`,
  `report_utils.py` contradicts the declared `force-sort-within-sections = true`
  isort profile and is unrelated churn. Restore the original import ordering so
  the diff is scoped to behavior.
- **N2 — Mixed absolute/relative imports + duplicate `common_utils` import** in
  `report_remote_server.py` (lines ~50-58). Use the file's relative-import
  convention (e.g. `from .. import common_utils`,
  `from ..compatibility import DEFAULT_ANSYS_INSTALL_VERSION`) and avoid importing
  `common_utils` two different ways.
- **N3 — `validate_local_db_version` default ceiling** changed from the installed
  version to the client default. Confirm the semantics are intended; if kept, at
  minimum fix the stale inline comment `# 201 -> 20.1` (the constant is `271` →
  `27.1`). If the semantics are *not* intended, STOP and ASK before altering
  behavior.
- **N4 — No direct test coverage** for the new `resolve_install_paths` /
  `ResolvedInstallPaths`. Per the contract, do **not** add tests unless I
  explicitly ask. Record this gap in the final response under "Review Items Not
  Fixed And Why" (blocked on the no-tests constraint) and ask whether test work
  is approved.
- **N5 — `launch_local_database_server` else-branch ignores in-scope
  `ansys_version`.** Not a regression, but consider passing
  `ansys_version=ansys_version` to `resolve_install_paths` for symmetry. Apply
  only if it does not change existing behavior; otherwise flag and ask.
- **Documentation — `CONTRIBUTING.md`** still lists `DEFAULT_ANSYS_INSTALL_VERSION`
  and `AUTO_DETECT_INSTALL_VERSIONS` as independently maintained. Clarify they are
  now derived from `DEFAULT_ANSYS_INSTALL_RELEASE`, consistent with the
  `doc/source/index.rst` update.

Do **not** implement the `Suggestions` section (S1–S4) unless I explicitly
approve them.

### Constraints

- Do not blindly implement every review comment.
- Address all valid review findings in `Blocking Issues` and `Non-Blocking
  Issues`.
- Do not implement optional suggestions unless explicitly approved.
- Keep all fixes within the original implementation scope.
- Preserve plan scope.
- Preserve backwards compatibility (top priority): keep public constant names and
  values, the `get_install_info` tuple contract, and repo-native exceptions.
- Workflow-generated Markdown artifacts belong only in the target repo root using
  their exact required filenames.
- Workflow-generated Markdown artifacts must include `Created by`, `Created at`,
  and `Updated at` metadata, preserving the creation fields after first write and
  updating `Updated at` on every edit.
- No architecture changes.
- No unrelated refactors.
- No tests unless explicitly asked.
- Stop and ask on ambiguity/conflict/context gaps.

### Per-review-item process

1. Verify the review item against the actual code.
2. Determine whether it is valid.
3. Implement every valid fix from `Blocking Issues` and `Non-Blocking Issues`,
   including minor nits that are still valid issues.
4. Do not implement items from `Suggestions` unless explicitly approved.
5. If a review item is wrong, stale, or conflicts with the plan/code reality,
   stop and ask.
6. If a review item requires a design decision not already made (e.g. N3's
   ceiling semantics), stop and ask.
7. Check off fixes if a checklist exists.

### Focused verification

Run verification relevant to the fixes; do not run the full suite unless I ask:

- `uv run ruff format --check src/ansys/dynamicreporting/core/common_utils.py src/ansys/dynamicreporting/core/compatibility.py src/ansys/dynamicreporting/core/utils/report_remote_server.py src/ansys/dynamicreporting/core/utils/report_utils.py`
  must report no files to reformat.
- `uv run pre-commit run --all-files` must pass.
- `make check` (lockfile consistency + pre-commit).
- `make smoketest` (fast import sanity check).
- A focused import/behavior check, e.g.
  `uv run python -c "import ansys.dynamicreporting.core.utils.report_remote_server; from ansys.dynamicreporting.core.compatibility import AUTO_DETECT_INSTALL_VERSIONS, DEFAULT_ANSYS_INSTALL_VERSION; print(AUTO_DETECT_INSTALL_VERSIONS, DEFAULT_ANSYS_INSTALL_VERSION)"`
  must still print `('271', '261') 271`.
- Any focused test that already exercises the touched code (e.g.
  `uv run pytest tests/serverless/test_common_utils.py -q` if the environment
  allows).

After verification:

- Stage the intended production files with `git add` (the four source files,
  `CONTRIBUTING.md`, and — per repo policy — `uv.lock` if it changed after the
  post-commit `uv sync --upgrade --all-extras` / `uv lock --upgrade` step).
- Do **not** stage or commit workflow-generated Markdown artifacts by default,
  including `DRAFT_PLAN.md`, `INITIAL_OPUS_PLANNING_PROMPT.md`,
  `FEATURE_SPEC_AND_PLAN.md`, `GPT_EXECUTION_PROMPT.md`, `PLAN_CRITIQUE.md`,
  `OPUS_PLAN_REVISION_REQUEST.md`, `PLAN_REVISION_SUMMARY.md`,
  `PLAN_REVISION_VERIFICATION.md`, `REVIEW.md`, `WALKTHROUGH.md`,
  `GPT_REVIEW_FIX_PROMPT.md`, `REVIEW_FIX_VERIFICATION.md`, and `FOLLOWUP.md`,
  unless I explicitly ask for them to be committed.
- Create focused commit(s) with detailed messages (subject + body explaining what
  changed, why, and how it was verified).
- Push the current branch after committing.
- Check whether a pull request already exists for the current branch before
  creating one.
- Create a pull request if and only if the current branch does not already have
  one.
- If you do not know how to check whether a pull request already exists for the
  current branch, use GitHub CLI (`gh`) to determine that, e.g.
  `gh pr list --head fix/installer-version --state open`.
- Do not create a duplicate pull request for the same branch.
- If a command fails, paste the exact error/log back. Never paraphrase logs.

### Required final response

Do not claim completion without fresh verification evidence. Respond using
exactly this structure:

```markdown
# Review Fix Summary

## Review Items Fixed

## Review Items Not Fixed And Why

## Files Changed

## Verification Evidence

## Documentation Updated

## Commits Created

## Push Status

## Pull Request

## Remaining Questions / Blockers
```
