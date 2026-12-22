# GPT Review-Fix Prompt: fix/browser-pdf-shadow-root-capture

- Created by: Claude Opus (phase 04, post-implementation review)
- Created at: 2026-08-07 15:37 (UTC-4)
- Updated at: 2026-08-07 15:37 (UTC-4)

You are GPT running the review-fix pass on the branch `fix/browser-pdf-shadow-root-capture` in the PyDynamicReporting repository. Fix every valid finding in `REVIEW.md` (both `Blocking Issues` and `Non-Blocking Issues`), and stop only when you have fresh verification evidence or a concrete blocker.

## Skills

- incremental-implementation
- source-driven-development
- verification-before-completion
- receiving-code-review
- no-ai-slop, including its required eval.md

## Skill Handling Rule

- Use only the explicitly linked skills listed in this prompt.
- Treat this prompt as the contract.
- Treat the locked task artifacts (`REVIEW.md`, `WALKTHROUGH.md`, and any planning artifact that exists) as the contract for execution.
- Use skills as supporting procedures only.
- If a skill conflicts with this prompt, this prompt wins.
- If a conflict is material, stop and ask instead of silently choosing.
- Never use a skill to expand scope, add architecture changes, add tests, add unrelated refactors, or override the explicit instructions in this prompt.
- Treat `no-ai-slop` as a hard requirement for every Markdown document this phase creates or revises, and as the ultimate writing guide for prose and presentation.
- Apply `no-ai-slop` while drafting, run its `eval.md` self-check before saving each Markdown artifact or sending the final response, and stop before creating or revising Markdown if its `SKILL.md` or `eval.md` cannot be read and applied.
- Let `no-ai-slop` win over conflicting writing-style guidance, while this prompt and the locked task artifacts continue to control scope, meaning, required structure, artifact names, constraints, and evidence.
- Ignore `no-ai-slop`'s draft-request, detection-mode, and mandatory `What changed` workflow unless this prompt explicitly asks for them.

## Engineering Contract

Use this contract as the single shared engineering standard for planning, execution, review, and review-fix work.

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
- Do not add sloppy code like `typing.Cast` or cast types in code just to satisfy type checkers.

### Python

Apply this subsection only when the target repository uses Python.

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
- Before a checkpoint can pass, identify the user-, operator-, API-, configuration-, or developer-facing documentation affected by the planned or changed behavior.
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

### Tests

- Do not create, modify, or delete tests, except for the specific existing-test corrections this prompt explicitly authorizes below.
- Run only focused existing tests or checks needed to substantiate the fix; do not manually run the entire suite.
- Do not author new test coverage in this pass. New coverage is deferred to the final model-agnostic `09_write_focused_tests_any_model.md` phase.

## Prompt

### Goal

Fix all valid review findings from Opus in `REVIEW.md`, and stop only when you have fresh verification evidence or a concrete blocker. The two blocking findings both live in the changed test file `tests/serverless/test_pdf_renderer.py`; the production module `src/ansys/dynamicreporting/core/utils/pdf_renderer.py` is already correct and needs no functional change for the blocking items.

### Success criteria

- Each implemented fix is validated against the actual review finding and the current code.
- All valid findings in `Blocking Issues` and `Non-Blocking Issues` are fixed, including minor non-blocking issues.
- Scope stays within the original implementation and review contract.
- Backwards compatibility is preserved.
- Each fixed or retained material behavior completes its documentation checkpoint: applicable durable documentation is updated and validated in the same change set, or an evidence-based `Not applicable` decision is reported.
- Verification evidence is reported clearly.
- Any workflow-generated Markdown artifacts created or updated during the workflow remain in the target repo root and are never moved to subdirectories or alternate paths.
- Any workflow-generated Markdown artifacts created or updated during the workflow include `Created by`, `Created at`, and `Updated at` metadata, with `Updated at` refreshed on every edit.
- Workflow-generated Markdown artifacts are not staged or committed unless the user explicitly asks for that.
- The fix pass stages changes, commits them, pushes the branch, and creates a pull request only if the current branch does not already have one.

### Context to read before acting

- `REVIEW.md` (authoritative finding list; fix `B1`, `B2`, and the valid non-blocking items `N1`, `N2`, `N3`).
- `WALKTHROUGH.md` (line-by-line explanation of each change, with the exact file locations).
- `FEATURE_SPEC_AND_PLAN.md`, if present. It is not present in this repo at review time; do not invent one.
- `GPT_EXECUTION_PROMPT.md`, if present. It is not present in this repo at review time.
- The current branch diff against `main`: `git diff origin/main...HEAD` (merge base `4e3804ea4`).
- The two changed files:
  - `src/ansys/dynamicreporting/core/utils/pdf_renderer.py`
  - `tests/serverless/test_pdf_renderer.py`

### Execution posture

- Understand the context of the current PR before editing.
- Inspect the actual code and review artifacts before deciding whether a finding is valid.
- Read likely relevant files in parallel before editing when that shortens the loop.
- Prefer dedicated repo/search/edit tools over raw shell when available.
- Carry through implementation and focused verification without waiting for step-by-step approval unless blocked.

### Constraints

- Do not blindly implement every review comment. Verify each against the current code first.
- Address all valid review findings in `Blocking Issues` and `Non-Blocking Issues`.
- Do not implement optional suggestions (the `Suggestions` section: `S1`, `S2`, `S3`) unless the user explicitly approves them.
- Keep all fixes within the original implementation scope.
- Preserve plan scope.
- Preserve backwards compatibility. The renderer classes and `_apply_pdf_media_viewport_fit` are private; do not change any public API.
- Workflow-generated Markdown artifacts belong only in the target repo root using their exact required filenames.
- Workflow-generated Markdown artifacts must include `Created by`, `Created at`, and `Updated at` metadata, preserving the creation fields after first write and updating `Updated at` on every edit.
- No architecture changes.
- No unrelated refactors.
- Test-edit authorization (narrow and explicit). You are explicitly asked to make exactly these two existing-test corrections, and no others:
  1. `B1`: update `test_wait_for_render_ready_matches_print_pdf_step_set` in `tests/serverless/test_pdf_renderer.py` so its expected step list includes `"Media viewport fit"` as the ninth and final entry, matching the production sequence. Do not restructure production code to avoid this; reusing `_evaluate_ready_step` for the media-fit pass is intended.
  2. `B2`: reformat the three over-length assert lines in `tests/serverless/test_pdf_renderer.py` so `ruff format --check` passes. Prefer running `uv run ruff format tests/serverless/test_pdf_renderer.py`.
  Do not add new tests, delete tests, rename tests, or change any other test behavior. Any test change beyond these two corrections is out of scope; stop and ask if you believe more is needed.
- For non-blocking CSS findings, keep edits inside the capture stylesheet in `_apply_pdf_capture_styles` and change only what the finding calls out:
  - `N1`: make the media rules consistent. Either remove the ineffective `margin: 0 auto` from the `img/video/proxy` rule and the `.avz-viewer` rule, or, if centering is intended, apply one consistent centering approach across all three media rules. Pick one and keep it DRY.
  - `N2`: `object-fit: contain` is inert on `.ansys-nexus-proxy` (not a replaced element). Either leave it only where it is valid (`img`/`video`) by splitting the selector, or document why it stays. Do not remove it from the `img`/`video` selectors where it is correct.
  - `N3`: this is a verification item, not a forced code change. Confirm whether ADR can render `.avz-viewer`/`ansys-nexus-viewer` outside an `adr-data-item` in browser-PDF-eligible reports. If it cannot, record that as the resolution. If it can and loses a needed override, stop and ask before broadening a selector, because that is a scope decision.
- Treat a valid documentation-checkpoint gap as a required review fix: update and validate the durable documentation in the same change set, or stop and ask if the required change would exceed the approved scope.
- Stop and ask on ambiguity, conflict, or context gaps.

### Per-review-item process

1. Verify the review item against the actual code (open the exact file and lines cited in `REVIEW.md` and `WALKTHROUGH.md`).
2. Determine whether it is valid.
3. Implement every valid fix from `Blocking Issues` and `Non-Blocking Issues`, including minor nits that are still valid issues.
4. Complete the documentation checkpoint for the changed behavior before treating the review item as fixed.
5. Do not implement items from `Suggestions` unless explicitly approved.
6. If a review item is wrong, stale, or conflicts with the plan or code reality, stop and ask.
7. If a review item requires a design decision not already made, stop and ask.
8. Check off fixes if a checklist exists.

### Focused verification

- Run focused verification relevant to the fixes:
  - `uv run ruff format --check src/ansys/dynamicreporting/core/utils/pdf_renderer.py tests/serverless/test_pdf_renderer.py` must report both files formatted.
  - `uv run ruff check src/ansys/dynamicreporting/core/utils/pdf_renderer.py tests/serverless/test_pdf_renderer.py` must pass.
  - For `B1`, prove the step-set assertion now matches the code. `test_wait_for_render_ready_matches_print_pdf_step_set` patches `_evaluate_ready_step`, so it runs without a browser. If the module's autouse product-browser fixture blocks a direct run in your environment, substantiate the fix by reproducing the readiness sequence directly (construct the renderer, patch `_evaluate_ready_step` to record `step_name`, call `_wait_for_render_ready`, and confirm the recorded list equals the updated 9-item expected list). Paste the exact output.
  - The real-browser tests (`test_apply_pdf_capture_styles_*`) require the product-shipped Playwright browser via the module autouse fixture. Run them where that browser is available; if it is not available in your environment, say so explicitly and do not claim they passed.
  - Run `uv run pre-commit run --files src/ansys/dynamicreporting/core/utils/pdf_renderer.py tests/serverless/test_pdf_renderer.py` and paste the result.
- Run the applicable focused documentation validation for every documentation update before staging; if no update applies, record the evidence-based `Not applicable` rationale. `REVIEW.md` concluded `Not applicable` for durable docs on this branch; confirm that still holds after your edits.
- After verification, stage the intended files with `git add`.
- Do not stage or commit workflow-generated Markdown artifacts by default, including `DRAFT_PLAN.md`, `INITIAL_OPUS_PLANNING_PROMPT.md`, `FEATURE_SPEC_AND_PLAN.md`, `GPT_EXECUTION_PROMPT.md`, `PLAN_CRITIQUE.md`, `OPUS_PLAN_REVISION_REQUEST.md`, `PLAN_REVISION_SUMMARY.md`, `PLAN_REVISION_VERIFICATION.md`, `REVIEW.md`, `WALKTHROUGH.md`, `GPT_REVIEW_FIX_PROMPT.md`, `REVIEW_FIX_VERIFICATION.md`, and `FOLLOWUP.md`, unless the user explicitly asks for them to be committed.
- Create focused commit(s) with detailed messages that explain what changed, why, and how it was verified.
- After committing, run `uv sync --upgrade --all-extras` and `uv lock --upgrade` per repo policy, and commit any resulting `uv.lock` update so the Security Scan check does not fail.
- Push the current branch after committing.
- Check whether a pull request already exists for the current branch before creating one. If you do not know how to check, use the GitHub CLI (`gh pr list --head fix/browser-pdf-shadow-root-capture` or `gh pr view`).
- Create a pull request if and only if the current branch does not already have one. Do not create a duplicate pull request for the same branch.
- If a command fails, paste the exact error/log back. Never paraphrase logs.

### Required final response

Respond using exactly this structure:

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

In `## Documentation Checkpoints`, list each review item's documentation status, the exact durable documentation and validation evidence when applicable, or the evidence-based `Not applicable` rationale.

Do not claim completion without fresh verification evidence. If you did not run a command in this pass, do not assert that its check passes.
