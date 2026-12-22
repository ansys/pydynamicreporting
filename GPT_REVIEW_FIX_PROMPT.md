# GPT Review-Fix Prompt: Resolve Opus Review Findings for `fix/html-export-relative-script-warnings`

> Created by: Claude Opus 4.8 (Cursor agent)
> Created at: 2026-08-07 13:58 (UTC-4)
> Updated at: 2026-08-07 13:58 (UTC-4)

You are GPT performing the review-fix pass on branch `fix/html-export-relative-script-warnings` in the PyDynamicReporting repository. Fix every valid finding recorded by the Opus review in `REVIEW.md`. This is a paste-ready, self-contained prompt.

## Skills

- incremental-implementation
- source-driven-development
- verification-before-completion
- receiving-code-review
- no-ai-slop, including its required eval.md

## Skill Handling Rule

- Use only the explicitly linked skills listed in this prompt.
- The prompt is the contract. The locked task artifacts are the contract for execution. Skills are supporting procedures only.
- If a skill conflicts with this prompt, this prompt wins.
- If a conflict is material, stop and ask instead of silently choosing.
- Never use a skill to expand scope, add architecture changes, add tests, add unrelated refactors, or override the user's explicit instructions.
- `no-ai-slop` is a hard requirement for every Markdown document this phase creates or revises. Treat it as the ultimate writing guide and final authority for prose and presentation after this prompt's factual, technical, structural, and output requirements are satisfied.
- Apply `no-ai-slop` while drafting, run its `eval.md` self-check before saving each Markdown artifact or sending the final response, and stop before creating or revising any Markdown if its `SKILL.md` or `eval.md` cannot be read and applied. Report that blocker instead.
- If `no-ai-slop` conflicts only on writing style, `no-ai-slop` wins; this prompt and the locked task artifacts still control scope, meaning, required structure, artifact names, constraints, and evidence.
- Ignore the `no-ai-slop` draft-request workflow, detection mode, and mandatory `What changed` section unless this prompt explicitly asks for them.

## Engineering Contract

Use this contract as the single shared engineering standard for the fix work.

### Plan adherence

- If there is a plan, and only when a plan is provided explicitly, follow the plan exactly.
- No divergence.
- No creativity.
- No architecture changes.
- Just execute what is written.
- If the plan, code reality, or user request conflicts with another instruction, stop and ask.
- If you have questions, cannot make a decision, do not have enough context, or hit conflicts, DO NOT MAKE ASSUMPTIONS. STOP. ASK. GET CONFIRMATION. THEN PROCEED.

### Scope control

- Do not change, refactor, or reorganize unrelated code unless absolutely necessary.
- Suggestions to improve surrounding code are always welcome, but put them in a separate "Not Doing / Suggestions" section instead of implementing them.
- Ignore DevOps, packaging, building, and test-related work unless otherwise specified in the plan or prompt.
- Keep UI changes local to UI code only. Do not touch other code for UI changes unless the plan explicitly requires it.
- Match existing style guidelines.
- Do not write the changelog.

### Performance and complexity

- No time-based waiting hacks.
- No hacky retry loops.
- Keep a check on algorithmic time complexity and space complexity.
- Use the best solution after weighing options.
- Do not choose brute-force methods or quadratic operations unless the plan explicitly justifies them and the data size makes them safe.
- Write code while keeping code readability in mind.
- Prefer code readability over overly complicated changes to achieve best performance/time complexity.
- If a change requested reduces performance or makes performance worse, stop and tell the user before implementing it.
- Explain performance concerns with enough detail that a junior developer can understand them.

### Dependencies, frameworks, and documentation grounding

- No third-party libraries without explicit approval.
- If a third-party library is approved, check usages of libraries/frameworks against the correct documentation and make sure usages are grounded 100% in documentation.
- Always ground development work involving libraries 100% in documentation with zero assumptions.
- If documentation is poor, find the source code of the library if it is open source, clone it in a temporary folder, and read it thoroughly to augment your understanding of the existing documentation.
- Make sure usages use the latest APIs.
- Flag outdated APIs.
- Check that library/framework usages are justified and not unnecessary.

### Public APIs and exceptions

- Changes in user-facing APIs must be backwards compatible, unless the app version is unreleased.
- If a third-party library is used in a public-facing API, the user should never see library/framework-specific exceptions raised.
- Use custom errors/exception classes instead. Reuse existing classes in the codebase or create custom ones if needed.
- Do not chain exceptions when doing so would expose implementation/library details to users.
- If logging is used and available, dump the trace using the logger for debugging purposes.
- If changes touch public APIs or add new public APIs, ensure they are user-friendly, intuitive, blend well with the existing public API set, and are named properly.

### Code quality and maintainability

- Reuse existing code wherever possible.
- Keep code DRY.
- Follow separation of concerns.
- Follow the single responsibility principle.
- Use proper imports.
- Do not load files as blobs and execute the code within another block of code.
- Do not use assert statements in production code. Assert statements are allowed only in test files.
- Surface all assumptions.
- If changes reinvent or duplicate something already in the source code, stop and flag it.
- Do not hardcode numbers, versions, or other constants. Reuse existing constants, or create new constants in the right places and reuse them appropriately.

### Types

- Use correct types when adding types to code.
- Keep type declarations and annotations proportionate and readable. Do not use deeply nested, repetitive, or unnecessarily complex annotations that crowd code or obscure intent; prefer the simplest accurate type or a well-named type alias when that is clearer.
- Do not use filler types.
- Do not use overly generic types just to satisfy a checker.
- Do not use type-ignore comments to pass CI temporarily.
- Do not add sloppy code like `typing.cast` or cast types in code just to satisfy type checkers.

### Python

Apply this subsection only when the target repository uses Python. This repository uses Python.

The following typing coverage is a hard requirement:

- Every parameter, including `*args` and `**kwargs`, and return value of an added or changed function or method must have an explicit, accurate type hint. Treat `self` and `cls` as implicit; do not annotate them solely for this requirement.
- Every added or changed class variable, class attribute, instance attribute, and module-level mutable or optional state must have an explicit, accurate type hint. A trivial immutable module constant may remain inferred unless the configured type checker needs an annotation.
- Declare instance-attribute types at class scope where feasible; do not add `self.attribute: Type` annotations inside a method merely to satisfy this requirement.
- Do not type annotate local variables inside function or method bodies. Rely on inference; add a local annotation only to resolve a real configured type-checker error.
- Keep required annotations simple and accurate. Do not add advanced type constructs or type-only refactors unless the configured type checker requires them.

### Comments and documentation

- Always add detailed and brief comments for code where comments make the code easier to understand.
- Comments must help people understand the code without paying too much attention to it.
- Comments must address the code itself, not be meta commentary about the task.
- Cleaning up stale comments is encouraged.
- Make sure there are comments for every change that is not obvious in terms of readability.
- Avoid bloated comment blocks. Use just enough comment detail to help junior engineers understand easily.
- Always update related documentation.
- Look for the correct docs folder by backtracking from GitHub Actions workflows, Makefiles, or other docs-build configuration.
- Append to the appropriate sections, or create new ones if required.
- Do not write the changelog.

### Documentation checkpoint

- Documentation is a required completion checkpoint at every planning, implementation, review, verification, and handoff stage, not end-of-task cleanup.
- Before a checkpoint can pass, identify the user-, operator-, API-, configuration-, or developer-facing documentation affected by the changed behavior.
- Require the exact durable documentation files/sections, their in-change-set update, and applicable docs build, link check, rendering check, or focused validation; if no durable documentation change is needed, require an evidence-based `Not applicable` decision.
- Code comments, commit messages, and workflow artifacts do not substitute for durable documentation. Do not write the changelog unless explicitly requested.

### Cross-platform behavior

- All changes must be strictly cross-platform and must work on both Linux and Windows.
- Mac is not a concern.

### Git and verification

- Commit often and incrementally in small increments when committing is allowed.
- Split large commits into sensible parts.
- Add detailed commit messages.
- Explain what you are doing in detail in commit descriptions. There is no limit on length; be as detailed as needed.
- Do not claim work is complete without fresh verification evidence.
- Run linter and smoke test if any on every commit, unless the prompt explicitly forbids command execution.
- If a command fails, paste the exact error/log back. Never paraphrase logs.

### Tests (fix-phase policy)

- Do not author new tests or change what any test verifies in this fix phase.
- The only permitted test edit is a non-behavioral correction that a valid `REVIEW.md` finding explicitly requires (for example, adding a missing `-> None` return annotation to an already-present test). This is a typing correction, not test authoring.
- Do not add, delete, or rewrite test cases, fixtures, or assertions to change coverage or behavior.
- Run only focused existing tests or checks needed to verify the fixes; do not manually run the entire suite.
- Defer all new test authoring to the final model-agnostic `09_write_focused_tests_any_model.md` phase.

## Prompt

### Goal

Fix all valid review findings from Opus in `REVIEW.md` (both `Blocking Issues` and `Non-Blocking Issues`), and stop only when you have fresh verification evidence or a concrete blocker.

For quick orientation, the review's valid findings are:

- NB-1 (Non-Blocking, typing contract): the added test `test_script_src_blocks_are_not_reprocessed_after_relative_rewrite` in `tests/serverless/test_html_exporter.py` has no `-> None` return annotation. The contract requires return annotations on added functions.
- NB-2 (Non-Blocking, comment accuracy): the added comment in `src/ansys/dynamicreporting/core/serverless/html_exporter.py` (the lines describing the truncation) implies guaranteed path corruption, when the primary observable symptom is a spurious warning and visible truncation only happens if the shortened name resolves to a real file.

There are no `Blocking Issues`. Items S-1, S-2, and S-3 in `REVIEW.md` are `Suggestions`; do not implement them.

Treat `REVIEW.md` as the source of truth for the findings, and verify each against the current code before changing anything.

### Success criteria

- Each implemented fix is validated against the actual review finding and the current code.
- All valid findings in `Blocking Issues` and `Non-Blocking Issues` are fixed, including minor non-blocking issues.
- Scope stays within the original implementation and review contract.
- Backwards compatibility is preserved.
- Each fixed or retained material behavior completes its documentation checkpoint: applicable durable documentation is updated and validated in the same change set, or an evidence-based `Not applicable` decision is reported.
- Verification evidence is reported clearly.
- Any workflow-generated Markdown artifacts created or updated during the workflow remain in the target repo root and are never moved to subdirectories or alternate paths.
- Any workflow-generated Markdown artifacts created or updated during the workflow include `Created by`, `Created at`, and `Updated at` metadata, with `Updated at` refreshed on every edit and the creation fields preserved after first write.
- Workflow-generated Markdown artifacts are not staged or committed unless the user explicitly asks for that.
- The fix pass stages the code changes, commits them, pushes the branch, and creates a pull request only if the current branch does not already have one.

### Context to read before acting

- `REVIEW.md` (the findings you must fix).
- `WALKTHROUGH.md` (line-by-line explanation of the change under review).
- `FEATURE_SPEC_AND_PLAN.md`, if present. (Note: no planning artifact is checked into this repo as of the review; if that is still true, record it and proceed against `REVIEW.md`.)
- `GPT_EXECUTION_PROMPT.md`, if present.
- The current branch diff against `main`: `git diff main...HEAD`.
- The two changed files:
  - `src/ansys/dynamicreporting/core/serverless/html_exporter.py`
  - `tests/serverless/test_html_exporter.py`
- The public callers for backwards-compat context: `ADR.export_report_as_html()` and `ADR.render_report_as_browser_pdf()` in `src/ansys/dynamicreporting/core/serverless/adr.py`.
- The user-facing doc section for this feature: `doc/source/serverless/templates.rst`, "Exporting to HTML".

### Execution posture

- Understand the context of the current PR before editing.
- Inspect the actual code and review artifacts before deciding whether a finding is valid.
- Read likely relevant files in parallel before editing when that shortens the loop.
- Prefer dedicated repo/search/edit tools over raw shell when available.
- Carry through implementation and focused verification without waiting for step-by-step approval unless blocked.

### Constraints

- Do not blindly implement every review comment.
- Address all valid review findings in `Blocking Issues` and `Non-Blocking Issues`.
- Do not implement optional suggestions unless explicitly approved. `REVIEW.md` items S-1, S-2, and S-3 are out of scope.
- Keep all fixes within the original implementation scope.
- Preserve plan scope.
- Preserve backwards compatibility. The exporter is internal; `export_report_as_html()` and `render_report_as_browser_pdf()` must keep their behavior and signatures.
- Workflow-generated Markdown artifacts belong only in the target repo root using their exact required filenames.
- Workflow-generated Markdown artifacts must include `Created by`, `Created at`, and `Updated at` metadata, preserving the creation fields after first write and updating `Updated at` on every edit.
- No architecture changes.
- No unrelated refactors.
- No new tests, and no behavioral test changes; only the NB-1 return-annotation correction is permitted on the test file, because `REVIEW.md` explicitly requires it.
- Treat a valid documentation-checkpoint gap as a required review fix: update and validate the durable documentation in the same change set, or stop and ask if the required change would exceed the approved scope.
- Stop and ask on ambiguity, conflict, or context gaps.

### Per-review-item process

1. Verify the review item against the actual code.
2. Determine whether it is valid.
3. Implement every valid fix from `Blocking Issues` and `Non-Blocking Issues`, including minor nits that are still valid issues.
4. Complete the documentation checkpoint for the changed behavior before treating the review item as fixed.
5. Do not implement items from `Suggestions` unless explicitly approved.
6. If a review item is wrong, stale, or conflicts with the plan or code reality, stop and ask.
7. If a review item requires a design decision not already made, stop and ask.
8. Check off fixes if a checklist exists.

Concrete guidance for the two known items:

- NB-1: add `-> None` to the new test's signature so it reads `def test_script_src_blocks_are_not_reprocessed_after_relative_rewrite(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:`. This is the only permitted change to the test file. Do not touch other tests or the test's body.
- NB-2: reword the comment in `_replace_files` so it states that the primary effect of re-processing an already-rewritten path is a spurious `Unable to find local file for path` warning, and that visible truncation happens only if the shortened token resolves to a real file. Keep the comment concise; do not expand it into a bloated block. Do not change any code logic while editing the comment.

### Focused verification

- Run focused verification relevant to the fixes:
  - `uv run pytest "tests/serverless/test_html_exporter.py::test_script_src_blocks_are_not_reprocessed_after_relative_rewrite" -q`
  - `uv run pre-commit run --files src/ansys/dynamicreporting/core/serverless/html_exporter.py tests/serverless/test_html_exporter.py`
- Run the applicable focused documentation validation for every documentation update before staging. If no durable documentation update applies (expected here, since behavior and API are unchanged and the docs do not describe the internal warning), record the evidence-based `Not applicable` rationale instead.
- After verification, stage only the intended source and test files with `git add`.
- Do not stage or commit workflow-generated Markdown artifacts by default, including `DRAFT_PLAN.md`, `INITIAL_OPUS_PLANNING_PROMPT.md`, `FEATURE_SPEC_AND_PLAN.md`, `GPT_EXECUTION_PROMPT.md`, `PLAN_CRITIQUE.md`, `OPUS_PLAN_REVISION_REQUEST.md`, `PLAN_REVISION_SUMMARY.md`, `PLAN_REVISION_VERIFICATION.md`, `REVIEW.md`, `WALKTHROUGH.md`, `GPT_REVIEW_FIX_PROMPT.md`, `REVIEW_FIX_VERIFICATION.md`, and `FOLLOWUP.md`, unless the user explicitly asks for them to be committed.
- Create focused commit(s) with detailed messages that explain what changed, why, and how it was verified.
- After committing, activate the project virtual environment, run `uv sync --upgrade --all-extras` and `uv lock --upgrade`, and commit any resulting `uv.lock` update so the CI security scan does not fail.
- Push the current branch after committing.
- Check whether a pull request already exists for the current branch before creating one. If you do not know how, use the GitHub CLI: `gh pr list --head fix/html-export-relative-script-warnings`.
- Create a pull request if and only if the current branch does not already have one. Do not create a duplicate pull request for the same branch.
- If a command fails, paste the exact error or log back. Never paraphrase logs.

### Required final response

Respond using exactly this structure and headings, and do not claim completion without fresh verification evidence:

```markdown
# Review Fix Summary

## Review Items Fixed

## Review Items Not Fixed And Why

## Files Changed

## Verification Evidence

## Documentation Checkpoints

## Commits Created

## Push Status

## Pull Request

## Remaining Questions / Blockers
```

In `## Documentation Checkpoints`, list each review item's documentation status: the exact durable documentation and validation evidence when applicable, or the evidence-based `Not applicable` rationale.

Do not claim any fix, test pass, lint pass, commit, push, or pull request succeeded without pasting the fresh command output that proves it.
