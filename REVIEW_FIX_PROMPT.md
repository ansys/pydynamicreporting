# Review Fix Prompt: PyDynamicReporting PR 638 (`fix/serverless-input-and-export-validation`)

- Created by: Claude Opus 5.5 (`claude-opus-5-5`), Claude Code, phase 04 review
- Created at: 2026-12-03T15:32:00-05:00
- Updated at: 2026-12-03T17:48:28-05:00

## Skills

- [incremental-implementation](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/addyosmani__agent-skills/snapshot/skills/incremental-implementation/SKILL.md)
- [source-driven-development](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/addyosmani__agent-skills/snapshot/skills/source-driven-development/SKILL.md)
- [verification-before-completion](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/obra__Superpowers/snapshot/skills/verification-before-completion/SKILL.md)
- [receiving-code-review](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/obra__Superpowers/snapshot/skills/receiving-code-review/SKILL.md)
- [no-ai-slop](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/petergyang__no-ai-slop/snapshot/skills/no-ai-slop/SKILL.md), including its required [eval.md](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/petergyang__no-ai-slop/snapshot/skills/no-ai-slop/eval.md)
- Required planning and incremental-verification companion: [definition-of-done.md](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/addyosmani__agent-skills/snapshot/skills/incremental-implementation/references/shared/definition-of-done.md). Apply it within this phase's scope, artifact policy, and test-authoring boundary.
- For the security checks and threat-model guidance referenced by the linked procedures: [security-and-hardening](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/addyosmani__agent-skills/snapshot/skills/security-and-hardening/SKILL.md), with [hardening-patterns.md](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/addyosmani__agent-skills/snapshot/skills/security-and-hardening/references/hardening-patterns.md) and [security-checklist.md](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/addyosmani__agent-skills/snapshot/skills/security-and-hardening/references/shared/security-checklist.md). Use only the applicable analysis within this phase's permissions; do not start a separate hardening or incident-response task.
- For the stack-discovery procedure referenced by `incremental-implementation`: [test-driven-development](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/addyosmani__agent-skills/snapshot/skills/test-driven-development/SKILL.md), including [testing-patterns.md](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/addyosmani__agent-skills/snapshot/skills/test-driven-development/references/shared/testing-patterns.md). Use only stack discovery and existing-test verification here; do not author tests or invoke its test-first implementation cycle. Apply JavaScript/TypeScript examples only to a matching stack.

## Skill Handling Rule

- Use only this prompt's explicitly linked skills.
- Fetch and read every required skill and companion completely from its GitHub URL before use, subject to the isolated activation rules in `## UI work only`. This work is backend only, so skip the UI-only links. Do not depend on local skill repositories, installed slash commands, or earlier prompt text.
- Fetch skill procedures and required companions only from `https://github.com/viseshrp/ai-skills-archive`. Resolve relative resource references to the linked archive copies. Do not follow upstream skill URLs, install a skill package, or substitute an official-source copy. If a required archive resource is absent or unreadable, stop and report its exact missing path. Keep optional related-skill mentions and provenance links inactive. On Windows, a sparse clone of the archive can fail with "Filename too long"; run `git config core.longpaths true` in the clone first, or extract each file with `git show HEAD:<path>`.
- The prompt is the contract. Locked task artifacts, when present, are the contract for execution. When prior planning or execution artifacts are absent (they are absent for this branch), proceed from `REVIEW.md`, `WALKTHROUGH.md`, and the current branch diff.
- Skills are supporting procedures only. If a skill conflicts with this prompt, the prompt wins. If a conflict is material, stop and ask instead of silently choosing.
- No linked skill outranks another. Use this prompt and any available locked task artifacts to settle a disagreement between skills. Where those are silent, take the option that stays inside the approved scope and requires the smaller change, and stop and ask if the choice is material.
- A skill's named tools, slash commands, sub-agents, MCP servers, hooks, modes, personas, output templates, file-saving steps, and approval, pause, or stop-turn routines apply only where this prompt adopts them. Otherwise use this prompt's method, outputs, and gates with the tools the environment provides. A skill's instruction to read a companion only in part, or only when needed, does not relax the complete-read rule.
- Run each `incremental-implementation` increment as: implement, run the focused existing checks, verify, complete the documentation checkpoint for the changed behavior, then commit. Never write a test to fill the skill's test step. Read its "run the test suite" and the stack-discovery section's full-suite step as the focused existing checks relevant to the fix.
- Add a feature flag, rollback migration, or optional parameter only when an accepted finding requires it.
- When an existing test fails only because of a behavior change that an accepted finding requires, follow this prompt's rule for that case. `incremental-implementation`'s rule that existing tests must pass after each increment does not authorize editing the test or dropping the fix.
- Read `incremental-implementation`'s "no uncommitted changes remain" check as excluding workflow-generated artifacts.
- Under `verification-before-completion`, read "the full command" as the complete focused command that proves the claim, and skip its write-and-revert regression-test pattern because this pass authors no tests.
- Put documentation sources in the final response. Add a source-citation comment only where the repository already uses that convention, and keep every comment within the Engineering Contract's comment rules.
- Do not ship usage that `source-driven-development` would label `UNVERIFIED`. Read the library source for the installed version as the Engineering Contract describes, and stop and ask if the usage still cannot be grounded.
- Apply `definition-of-done.md` as a completion check inside the Engineering Contract. Where they differ the contract governs: tests wait for phase `09` (apart from the test edits this prompt approves), the contract's comment rules replace the checklist's "no comments needed" item, and architecture decision records, feature flags, rollback work, and observability beyond the contract's logging rules enter only when an accepted finding requires them.
- Use `receiving-code-review` to check each finding against the code before acting. This prompt's per-review-item process and stop-and-ask constraints decide what happens to a finding that is wrong, stale, or unclear. Do not reply in GitHub review threads, and do not remove code under the skill's unused-feature check unless an accepted finding requires it.
- Never use a skill to expand scope, add architecture changes, add tests, add unrelated refactors, or override the human's explicit instructions.
- `no-ai-slop` is required for every Markdown document this phase creates or revises, including the final response. Use it as the final guide for prose and presentation. Apply it while drafting and run its `eval.md` self-check before saving each Markdown artifact or sending the final response. Stop before creating or revising Markdown if its `SKILL.md` or `eval.md` cannot be read and applied.
- `no-ai-slop` wins over conflicting writing-style guidance, while this prompt and any available locked task artifacts continue to control scope, meaning, required structure, artifact names, constraints, and evidence.
- Ignore `no-ai-slop`'s draft-request, detection-mode, and mandatory `What changed` workflow.

## Engineering Contract

Apply this contract during planning, execution, review, and review fixes.

### Plan adherence

- If there is a plan, and only when a plan is provided by me explicitly, follow the plan exactly.
- No divergence.
- No creativity.
- No architecture changes.
- Just execute what is written.
- Re-read the original requirements and approved changes after long sessions or context handoffs and before sign-off. Compare them with the current plan or implementation to identify drift, omitted behavior, and unintended additions. Use the original artifacts when available; do not infer missing intent from an author's completion summary.
- Derive acceptance criteria and expected results from product requirements, approved clarifications, and public contracts independently of implementation details and agent-written tests. Do not change them merely to make the current code pass.
- If the plan, code reality, or user request conflicts with another instruction, stop and ask.
- If you have questions, cannot make a decision, do not have enough context, or hit conflicts, DO NOT MAKE ASSUMPTIONS. STOP. ASK. GET CONFIRMATION. THEN PROCEED.

### Scope control

- Do not change, refactor, or reorganize unrelated code unless absolutely necessary.
- Put suggestions to improve surrounding code in a separate “Not Doing / Suggestions” section; do not implement them.
- Ignore DevOps, packaging, building, and test-related work unless otherwise specified in the plan or prompt.
- Keep UI changes within UI code unless the plan explicitly requires changes elsewhere.
- Match existing style guidelines.
- Do not write the changelog.

### Performance and complexity

- No time-based waiting hacks.
- No hacky retry loops.
- Check algorithmic time and space complexity.
- Use the best solution after weighing options.
- Do not choose brute-force methods or quadratic operations unless the plan explicitly justifies them and the data size makes them safe.
- Write readable code.
- Prefer readable code over overcomplicated performance or time-complexity optimizations.
- If a change I request reduces performance, stop and tell me before implementing it.
- Explain performance concerns in enough detail for a junior developer to understand.

### Dependencies, frameworks, and documentation grounding

- No third-party libraries without explicit approval.
- If a third-party library is approved, verify library/framework usage against the correct documentation; ground 100% of usage in those docs.
- Always ground development work involving libraries 100% in documentation with zero assumptions.
- Identify the installed or explicitly approved library/framework version and use documentation and source for that version. Do not treat an unapproved version upgrade as an implementation detail.
- If documentation is poor and the library is open source, find its source code, clone it in a temporary folder, and read it thoroughly to supplement the documentation.
- Do not depend on undocumented or private modules, files, formats, or internals of a third-party library unless no documented API or alternative design can meet the requirement. Reading library source to understand documented behavior does not authorize such a dependency. When one is unavoidable, stop and ask unless the approved plan already accepts it, and explain in a code comment why it is needed, what pins it, and what a library upgrade would break. In review-only phases, flag each such dependency and name the documented API or design that avoids it.
- Ensure usage follows the latest APIs.
- Flag outdated APIs, including deprecated or unsupported usage.
- If using the latest API would require an unapproved dependency upgrade, conflict with the approved version, or break backwards compatibility, stop and ask. Do not upgrade the dependency or silently relax the latest-API requirement.
- Check that library/framework usage is necessary and justified.

### Public APIs and exceptions

- Backwards compatibility is top priority.
- Changes in user-facing APIs must be backwards compatible, unless the app version is unreleased.
- If a third-party library is used in a public-facing API, the user should never see library/framework-specific exceptions raised.
- Use custom errors/exception classes instead. Reuse existing classes in the codebase or create custom ones if needed.
- Do not chain exceptions when doing so would expose implementation/library details to users.
- If logging is used and available, log the trace with the logger for debugging.
- For changed failure paths, assess whether incident logs identify the failed operation, relevant request or job context, error cause and trace, and retry or recovery outcome where applicable. Follow existing logging conventions and levels; avoid secrets, sensitive payloads, and duplicate noise. Identify diagnostic gaps within the approved change scope.
- If changes touch public APIs or add new public APIs, ensure they are user-friendly, intuitive, blend well with the existing public API set, and have appropriate names.

### Code quality and maintainability

- Use the target language and its standard library idiomatically.
- Reuse existing code wherever possible.
- Keep code DRY.
- Follow separation of concerns.
- Follow the single responsibility principle.
- Use proper imports.
- Do not load files as blobs and execute the code within another block of code.
- Use assert statements only in test files, never in production code.
- Surface all assumptions.
- If changes reinvent or duplicate something already in the source code, stop and flag it.
- Do not hardcode numbers, versions, or other constants. Reuse existing constants, or create new constants in the right places and reuse them appropriately.

### Simplicity and reuse

Apply this procedure to backend and UI work within this phase's existing permissions. In review-only phases, assess proposed or existing changes without implementing them:

- Before proposing or adding custom code, inspect relevant existing helpers, types, and patterns, then standard-library capabilities, native platform features, and already-installed dependencies. Prefer a compatible existing solution when it preserves behavior and readability; name the concrete alternative when flagging duplication.
- Before adding new behavior, trace how the repository already handles comparable behavior: component responsibilities, dependency direction, shared services, and extension points. Build on those established flows instead of creating a parallel flow, duplicate infrastructure, or a path that bypasses an existing layer. If the approved scope appears to need a parallel path, or the established path cannot support the change without an architecture decision, stop and ask. In review-only phases, flag an unapproved parallel flow with concrete repository evidence and name the established path the code should use.
- Explicitly review duplication, excess abstractions, unused paths, and avoidable complexity across every file and change in scope, not a sample. Check for repeated work; checks already guaranteed elsewhere, such as by a caller or constructor; unreachable branches; assertions that cannot fail; duplicate tests; duplicated or stale text in code, comments, and documentation; leftovers from removed code; and single-use indirection. Justify a new abstraction or dependency by a current requirement, meaningful duplication, or a necessary ownership boundary. A single implementation or caller is not by itself a defect; flag single-use indirection only when it adds no contract, ownership boundary, or test seam. Whenever code is removed or proposed for removal, recheck the code, tests, comments, and documentation that depended on it, because a removal can leave new leftovers. When reporting that no further instances remain, name the files and checks covered; do not claim more. Preserve dependency approval and source-documentation grounding.
- Treat each mechanism that a plan or change adds to choose between behaviors, such as a mode, fallback, comparison, or special case, as a design decision to test, not a settled one. Check whether a path the design already requires can handle every case on its own. When repository evidence shows a simpler design that meets the same requirements, name it, the code it would remove, and its trade-off in the phase's permitted output. In implementation phases, stop and ask before building a mechanism that the approved scope does not need. Record nothing for a mechanism without a supported alternative.
- For a bug fix, trace the relevant callers, data flow, and error flow before choosing the repair location. Before choosing or proposing a repair that adds code, check whether removing or simplifying the faulty path resolves the defect, and prefer that repair when it preserves behavior and contracts. When a defect is found, search throughout the codebase for the same failure pattern and inspect candidate matches. Record the search scope, confirmed occurrences, and unexamined areas in the phase's existing output. For authorized fixes, address the root cause within this phase's permissions and approved scope; report other occurrences without changing them. If a shared fix would exceed scope or alter compatibility, stop and ask.
- Before proposing deletion, inspect direct callers, dynamic or string references, public contracts, configuration, and relevant tests. Fewer lines or files are not acceptance criteria; preserve validation, security, accessibility, error handling, and verification.
- Do not substitute a simpler interpretation for an explicit requirement or locked plan. Put out-of-scope simplifications in the phase's permitted suggestions or chat; implementation still requires its existing authorization. Preserve the test-authoring boundary, native test-framework rules, and coverage gate; do not introduce production assertion demos, one-test quotas, persistent modes, debt markers, or new ledgers.

### Simplification limits and improvement claims

- During planning, record each deliberate simplification with a material limit: why it meets current requirements, its known limit, and the evidence that would trigger revisiting it. Do not invent thresholds or weaken explicit requirements. Carry applicable limits and revisit triggers into existing durable documentation during authorized implementation or fixes. In review, verification, and audit phases, check these decisions and route gaps through the existing documentation checkpoint; do not exceed the phase's write permissions. Use existing planning and documentation sections without adding comment markers, a debt ledger, or another artifact.
- In reviews and handoffs, distinguish measured improvements from expectations. Claims of reduced latency, memory use, or cost require comparable before-and-after evidence identifying the baseline, changed version, workload, measurement method, and relevant environment. Without comparable evidence, label the expected improvement `unmeasured`; do not infer savings from fewer lines, an implementation never built, or unrelated benchmarks. Use existing verification facilities within the phase's permissions; this rule does not authorize new benchmark files, dependencies, or configuration changes.

### Types

- When adding types, use correct ones.
- Keep type declarations and annotations proportionate and readable. Do not use deeply nested, repetitive, or unnecessarily complex annotations that crowd code or obscure intent; prefer the simplest accurate type or a well-named type alias when that is clearer.
- Do not use filler types.
- Do not use overly generic types just to satisfy a checker.
- Do not use type-ignore comments to pass CI temporarily.
- Do not use `typing.Cast` or other casts merely to satisfy type checkers.

### Python

Apply this subsection only when the target repository uses Python.

The following typing coverage is a hard requirement:

- Every parameter, including `*args` and `**kwargs`, and return value of an added or changed function or method must have an explicit, accurate type hint. Treat `self` and `cls` as implicit; do not annotate them solely for this requirement.
- Every added or changed class variable, class attribute, instance attribute, and module-level mutable or optional state must have an explicit, accurate type hint. A trivial immutable module constant may remain inferred unless the configured type checker needs an annotation.
- Declare instance-attribute types at class scope where feasible; do not add `self.attribute: Type` annotations inside a method merely to satisfy this requirement.
- Do not type annotate local variables inside function or method bodies. Rely on inference; add a local annotation only to resolve a real configured type-checker error.
- Keep required annotations simple and accurate. Do not add advanced type constructs or type-only refactors unless the configured type checker requires them.

### Comments and documentation

- Document every added or changed string transformation with concrete examples showing representative input and expected output.
- Always add brief, detailed comments where they help readers understand the code with little effort.
- Comments must help readers understand the code with little effort.
- Comments must address the code itself, not be meta commentary about the task.
- Cleaning up stale comments is encouraged.
- Ensure every non-obvious change has an explanatory comment.
- Avoid bloated comment blocks. Include enough detail for junior engineers to understand easily.
- Always update related documentation during authorized implementation and fix passes. Planning, review, and verification phases must identify required updates and require their completion through the documentation checkpoint; they must not edit durable documentation when their scope forbids it.
- Do not mark documentation `Not applicable` merely because the current phase has no permission to edit it.
- Find the correct docs folder by tracing GitHub Actions workflows, Makefiles, or other docs-build configuration.
- Append to the appropriate sections, or create new ones if required.
- Do not write the changelog.

### Documentation checkpoint

- Complete a documentation checkpoint at every planning, implementation, review, verification, and handoff stage.
- Before a checkpoint can pass, identify the user-, operator-, API-, configuration-, or developer-facing documentation affected by the planned or changed behavior.
- Require the exact durable documentation files/sections, their in-change-set update, and applicable docs build, link check, rendering check, or focused validation; if no durable documentation change is needed, require an evidence-based `Not applicable` decision.
- Code comments, commit messages, and workflow artifacts do not substitute for durable documentation. Do not write the changelog unless explicitly requested.

### Cross-platform behavior

- All changes must be strictly cross-platform and must work on both Linux and Windows.
- Mac is not a concern.
- If repository support or an explicitly approved task requirement conflicts with this platform rule, stop and ask. Do not silently waive Linux/Windows support, drop existing required platform support, or expand the platform scope.

### Git and verification

- Commit often in small increments when committing is allowed.
- Split large commits into sensible parts.
- Add detailed commit messages.
- Explain the work in commit descriptions with as much detail as needed; no length limit.
- Do not claim work is complete without fresh verification evidence.
- Run linter and smoke test if any on every commit, unless the prompt explicitly forbids command execution.
- Before pushing, run the repository's existing build, linter, type or static checks, and the focused existing tests that the change affects, and fix every failure the change caused. Do not push a failure that these local checks can reproduce and leave CI or a later review to find it. The one exception is an existing test that fails only because it asserts behavior that a cited locked requirement, accepted finding, or approved follow-up item explicitly replaces; report that failure as this prompt requires. In a phase that does not push, this rule adds no command to run.
- Do not weaken a check so that a change passes. Do not edit, skip, disable, or delete an existing test or assertion; relax a lint, type, or static-analysis rule; add a suppression, retry, or sleep that hides a failure; or change a CI step, coverage threshold or exclusion, or other verification configuration, unless a cited locked requirement, accepted finding, or approved follow-up item explicitly requires that exact change. Correct the code, or stop and ask. In review and verification phases, report a change in the inspected diff that weakens a check for this purpose as a blocking finding that names the weakened check. A test or check updated to assert behavior that the requirements or the reviewed change intend is not a weakened check.
- If a command fails, paste the exact error/log back. Never paraphrase logs.

### Tests

- Do not create, modify, or delete tests in this review-fix phase, with exactly two exceptions that the human approved at the findings approval gate:
  1. RVW-003: delete `test_table_conditional_formatting` from `tests/serverless/test_item.py` (lines 895-937 at `ae99aef`), which reverts the only change of commit `cc78a078be`.
  2. RVW-001: rename references to `TemplateEditorJSONLoadingError` in `tests/serverless/test_adr.py` and `tests/test_report_remote_server.py` to `JSONImportError` (imports and attribute references only). Do not change any assertion, expected type, expected message, parametrization, or test structure.
- Run only focused existing tests or checks needed to verify the fixes; do not manually run the entire suite.
- Defer all other test authoring to the dedicated model-agnostic `09_write_focused_tests_any_model.md` phase. These criteria do not authorize writing test files, scripts, fixtures, or instrumentation.
- Phase `09` owns test authoring, focused integration tests, and the final 85% changed-line coverage gate; phase `10` audits them. Deferred test work does not block this pass, but production defects, failed acceptance behavior, and missing required runtime verification do.

Review-only criteria for the existing tests you run (these permit only focused existing-test verification and do not authorize test authoring before `09`):

- Require the fewest tests that cover distinct changed behavior and material regression risks. Flag duplicate, transient, temporary-hack, or coverage-only tests.
- Require observable behavior tied to an independent acceptance criterion and its requirement source, one clear behavior per test, and small linear test functions, fixtures, and helpers. Flag tests that validate an implementation assumption instead of the product requirement.
- For material component or API interactions, require focused integration proof through the actual public entry point and relevant components. Use existing integration checks and authorized running-application and real-API checks to verify current behavior; mocked unit tests alone do not prove those interactions. Record missing required automated integration tests as `Deferred to 09`; that does not defer current runtime verification or permit a passing claim without the required proof.
- Check that tests follow the existing test framework's configuration and conventions and prefer existing fixtures, native APIs, and installed extensions over hand-rolled test infrastructure.
- Flag any test that patches or mocks the function, method, or callable under test. Replacing the behavior being tested defeats the purpose of the test; only collaborators outside the subject may be patched.
- Limit mocks to impractical external boundaries; flag internal call choreography and implementation-detail mocks.
- Treat an existing test that fails only because it asserts behavior that a cited locked requirement or approved scope change explicitly replaces as a test-only finding with status `Deferred to 09`. Treat a failure caused by unintended behavior as a regression assigned to `Review fix`.
- Flag flakes and brittleness from global state, private helpers or constants, incidental error wording, layout assumptions, real time or uncontrolled network access, and expected values that mirror production logic.
- Require deterministic isolation and at least 85% coverage for new or changed lines using existing tooling. Run focused tests only, including every existing test that a reported intended behavior change affects. Record the measured coverage and its scope when available; missing test authoring or final coverage proof remains explicitly `Deferred to 09`, never passed or waived. The complete coverage gate must pass in `09` and be independently verified in `10`.
- When relevant tests use pytest, check that they follow the existing pytest configuration and prefer existing fixtures and native APIs such as `monkeypatch`, `tmp_path`, capture fixtures, `pytest.raises`, `pytest.warns`, parametrization, and an installed mock fixture over hand-rolled Python or standard-library mechanisms.
- Classify each concern as a real flake risk, an acceptable contract test, or a maintainability concern, and suggest a behavior-level alternative when practical.

## UI work only

Enable this section only when the approved task or reviewed change includes UI behavior, layout, presentation, or interaction. A backend service having UI consumers does not by itself enable this section. For backend-only work, skip this entire section and its skill downloads, questions, checks, and reporting.

Fetch and completely read only the applicable skills and companions explicitly linked in this section from GitHub before using them. These conditional links are exempt from unconditional skill-fetch instructions elsewhere in the prompt. If an applicable required file cannot be read completely, stop and report the blocker. Apply web-specific guidance only to web UI; do not impose CSS, React, browser, or mobile-web conventions on another UI stack.

### Conditional UI skills

- Only for eligible visual web surfaces under the frontend design gate: [design-taste-frontend](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/Leonxlnx__taste-skill/snapshot/skills/taste-skill/SKILL.md).
- For web UI design decisions: [emil-design-eng](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/emilkowalski__skills/snapshot/skills/emil-design-eng/SKILL.md).
- For web UI built with HTML, CSS, or client-side JavaScript: [modern-web-guidance](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/googlechrome__modern-web-guidance/snapshot/skills/modern-web-guidance/SKILL.md) and the applicable guides in its archived [guides](https://github.com/viseshrp/ai-skills-archive/tree/main/archives/googlechrome__modern-web-guidance/snapshot/skills/modern-web-guidance/guides) directory. Use the guides as reference only, subject to the limits below.
- For applicable UI data and state cases: [break-ui](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/emilkowalski__skills/snapshot/skills/break-ui/SKILL.md) and its required [CATALOG.md](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/emilkowalski__skills/snapshot/skills/break-ui/CATALOG.md). Use the analysis and catalog only, subject to the limits below.
- When implementing web motion: [animate](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/emilkowalski__skills/snapshot/skills/animate/SKILL.md) and its required [RECIPES.md](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/emilkowalski__skills/snapshot/skills/animate/RECIPES.md).
- Only when motion work requires choosing a web UI primitive: [pick-ui-library](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/emilkowalski__skills/snapshot/skills/pick-ui-library/SKILL.md), the procedure referenced by `animate`. Use it to evaluate existing options; new dependencies still require explicit approval.
- When mobile-web behavior is in scope: [mobile-native](https://github.com/viseshrp/ai-skills-archive/blob/main/archives/emilkowalski__skills/snapshot/skills/mobile-native/SKILL.md). Use it for planning or review only in phases that prohibit implementation.

### Frontend design gate

Apply `design-taste-frontend` only to landing or marketing pages, portfolios, editorial or brand pages, and explicitly approved visual redesigns of those surfaces. Exclude backend-only work, dashboards, admin or dense product interfaces, data tables, multi-step forms, native mobile UI, and general refactors. For mixed work, apply it only to the eligible surface; other UI skills keep their own activation rules.

The user request, locked planning artifacts, existing brand and design system, repository conventions, accessibility, SEO, analytics, and approved dependencies override every skill default. The skill cannot authorize new dependencies, framework or design-system changes, generated assets, added motion or color modes, route or slug changes, primary-navigation or form-field changes, analytics-event changes, content or information-architecture rewrites, or architecture or scope expansion.

Use the skill as design criteria only. Treat its house rules, page plans, checklist, and never-list, including any dials, font and palette bans, layout recipes, fixed section heights, required hover motion and dealt moments, photograph and word counts, and content or motion preferences, as suggestions unless the approved contract requires them. Use only relevant objective preflight or checklist items, checked with existing repository tooling. A preference alone is not a blocking or non-blocking defect that requires a fix.

Do not run the skill's build pipeline or fetch its `references/`, `assets/`, `scripts/`, or `library/` files. Do not copy its kit into the repository, run its dealers, checkers, finish gate, or photo and icon search, obey its Stop hook or `GATE:` lines, let a random deal choose a palette, typeface, hero, or layout, or create its `.taste-skill/`, `shots/`, `names.json`, or `share.jpg` files. Do not invent a brand name, hours, prices, or other facts, and do not add stand-in photographs. Kit use requires explicit task-specific authorization in the approved contract and explicit archive links to the companions it needs.

Do not activate `gpt-taste`. Specialized sibling skills such as `image-to-code`, `brandkit`, or `redesign-existing-projects` require explicit task-specific authorization and their own archive links; do not load them through this skill.

For ineligible UI work, skip this skill's download and procedures and record `Frontend design: Not applicable` in the existing artifact or chat. Backend-only work skips this entire UI section, including that reporting.

### UI skill limits

- Preserve the approved scope, existing design system, component conventions, platform support, and dependency-approval rules. These skills do not authorize new UI features, animations, dependencies, framework changes, or redesigns.
- Ignore skill greeting and pause routines. Do not invoke unlisted skills or create prototype pages, development toggles, separate plans or reports, or retained fixtures through `break-ui`. Test-local fixtures may be authored only in phase `09` under its test contract. All other writes remain subject to this phase's permissions and named outputs.
- Treat recipe values and aesthetic preferences as defaults, not automatic defects. Existing tokens and approved behavior take precedence. Verify version-sensitive APIs and performance claims against the target stack's documentation and evidence. Resolve material conflicts before changing behavior; do not enforce blanket duration, easing, pure-fade, or keyboard-animation bans from a skill.
- The UI skills disagree with each other on points such as hover and looping motion, scroll reveals, stagger, reduced-motion behavior, durations and easing, and library choice. Approved UI decisions and existing tokens and components decide. Where they are silent, do not add or remove motion or add a dependency because one skill says so: in planning phases, record the choice as a decision for me; in implementation phases, stop and ask; in every other phase, treat a disagreement between skills as a suggestion at most. A skill's own gate or make-the-call rule does not cancel approved behavior or replace stop-and-ask, and a skill's report table, severity words, or `Block` or `Approve` verdict does not replace this phase's output format.
- Do not run `modern-web-guidance`'s `npx` or `pnpx` commands (`search`, `retrieve`, `list`, `legacy-scan`), install its package, or request permissions for it. Instead, list the linked archived `guides` directory, select the guides whose file names match a web platform capability or UI pattern in scope, and read each selected guide completely, together with its directory's general guide when one exists, such as `css/css.md` or `forms/forms.md`. The complete-read rule covers the selected guides, not the whole directory. When no guide matches, continue without one. A guide is skill material, not documentation of the target stack: the repository's supported browsers, existing components, tokens, and conventions decide whether a guide's pattern applies. Where the supported browsers are not established and a pattern depends on them, record the question as a decision for me in planning phases, stop and ask in implementation phases, and treat the pattern as a suggestion at most in every other phase. A guide cannot authorize a polyfill or other dependency, an `as any` cast, or the modernization of code outside the approved scope; the skill's codebase-modernization flow stays off. Omit the skill's `### Modern Web Guidance` response section and its suggestion to record a browser-support policy in repository instruction files.
- Distinguish observed UI behavior, conclusions inferred from code, and checks awaiting a browser or real device. Use available running UI and existing tooling within the phase's permissions; do not claim visual or device verification from static inspection. Record an unavailable required check as pending or blocked in the existing artifact or chat handoff, not as passed. Do not add a new artifact or override `no-ai-slop` and its evaluator.

### Phase requirements

- Use `design-taste-frontend` only for accepted findings about eligible surfaces already recorded in `REVIEW.md`. The exact finding, existing brand/design system, and any locked `Frontend Design Contract` bound the fix; do not implement optional aesthetic suggestions or redesign adjacent sections.
- For eligible fixes, recheck the affected rendered desktop/mobile viewports with existing tooling. In the final response's `## Frontend Design Verification`, record the accepted finding or contract, viewports, tooling, rendered results, responsive and accessibility checks, protected behavior, and pending checks alongside the documentation checkpoint.
- Implement only the approved UI behavior using existing components and tokens. Complete applicable loading, error, and empty states, keyboard, focus, and touch behavior, and realistic data handling from the plan or accepted finding.
- For approved motion, implement its purpose and frequency decision, interruption and exit behavior, reduced-motion alternative, and hover capability gating where relevant. Use the simplest compatible existing tool; no library is required merely for a fade.
- Verify the changed UI with applicable realistic data, container widths, zoom, supported locale/direction, keyboard/touch interaction, and rapid interruption. Verify mobile viewport, safe-area, scrolling, and input behavior when in scope. Use existing preview/data facilities; do not create tests or a dev toggle. Report observed results and any required device checks still pending in the existing handoff, alongside the documentation checkpoint.
- Apply these requirements only to valid accepted review findings. Do not implement optional aesthetic suggestions without approval.

## Prompt

### Goal

Fix every finding this prompt lists as approved for this pass, each within its approved fix scope, and stop only when you have fresh verification evidence or a concrete blocker. Repository: `ansys/pydynamicreporting`, branch `fix/serverless-input-and-export-validation`, reviewed head `ae99aef59329221799c962229b03edad6e6750fc`, base `main` at `8e9ec3f9193bffb6c37c01730cc5cbb3ea2cbb44`. The pull request already exists: [ansys/pydynamicreporting#638](https://github.com/ansys/pydynamicreporting/pull/638). `REVIEW.md` holds the full evidence, reproduction steps, and acceptance check for each finding; read the entry before fixing it.

Approved findings (copied from `REVIEW.md`; line numbers are at `ae99aef`):

1. RVW-001 (blocking). Every template-file validation failure raises the existing `JSONImportError` (`src/ansys/dynamicreporting/core/exceptions.py:182`, an `ADRException` subclass, unreleased, used by the item import).
   - In `common_utils.py`, raise `JSONImportError` from `_check_template` and `validate_template_tree` in place of every `TemplateEditorJSONLoadingError` and `ValueError` raise. Add it to the existing `from .exceptions import ...` line in `common_utils.py` and drop the `TemplateEditorJSONLoadingError` import. Keep the messages. (`utils/exceptions.py` imports it as `from ..exceptions import JSONImportError`.)
   - In `utils/exceptions.py`, remove the `TemplateEditorJSONLoadingError(RuntimeError)` class. Keep the old name for external callers through a module-level `__getattr__` (PEP 562) that emits `DeprecationWarning` and returns `JSONImportError`. Follow the existing wording at `adr_service.py:703-707` ("The 'filter' parameter is deprecated. Use 'item_filter' instead.", `DeprecationWarning`, `stacklevel=2`) and the existing module `__getattr__` shape at `utils/report_download_pdf.py:173-180`. Do not also bind the name at module level.
   - Update internal uses: The `except` at `adr_service.py:1109` and its imports (add `JSONImportError`, drop an import that becomes unused); the `JSONImportError` class docstring at `exceptions.py:183`, which becomes "Exception raised if a JSON import fails." (drop "item"; class name, base and `detail` unchanged); the docstrings at `common_utils.py:501-506` and serverless `load_templates`/`load_templates_from_file` (`serverless/adr.py:1279-1305`); test name references as described under Tests.
   - Accepted breaks: `except RuntimeError` callers stop catching these errors; the `Service.load_templates` log text gains the prefix "The JSON import failed : ". No durable doc mentions the old name, so add no doc.
   - Scope: `common_utils.py`, `utils/exceptions.py`, `adr_service.py` (the `except`, its log line and the matching imports), `exceptions.py` (the `JSONImportError` docstring only), `serverless/adr.py` (docstrings), the two test files (name references only). Public interface change: Raised type becomes `JSONImportError`; old name deprecated. No dependency.
2. RVW-002 (blocking). Add accurate type hints to every parameter and return of each added or changed function in the final diff. At `ae99aef` these are `_check_template_name_convention`, `_check_template`, `validate_template_tree` (`common_utils.py:380`, `389`, `488`), `Server.load_templates` (`logger` and return, `report_remote_server.py:1405`), `Server._build_templates_from_parent` (`report_remote_server.py:1423-1425`), and `ImageContent.process` (`serverless/item.py:319`). Functions that other approved findings add or change (`populate_template`, `is_enhanced`, the `utils/exceptions.py` `__getattr__`, `Image.save`) also get full hints, inside those findings' scopes. Adding hints is not a signature change. Scope: Annotations only; no behavior change.
3. RVW-003 (blocking). Delete `test_table_conditional_formatting` (`tests/serverless/test_item.py:895-937`). It is unrelated to this PR and fails CI with `django.template.exceptions.TemplateDoesNotExist: data/item_detail_simple.html`. Scope: That test only.
4. RVW-004 (non-blocking). Resolved by the RVW-001 change: Every error raised by `_check_template` and `validate_template_tree` becomes `JSONImportError`, so `Service.load_templates` logs them. After RVW-005 a bad `params` or `sort_selection` raises the setter's own error, as on `main`. No separate change; add no Raises section to loaders that have none. Use the replacement acceptance check in `REVIEW.md` RVW-004.
5. RVW-005 (blocking). Field validation belongs to the template model setters, not the import.
   - Remove the `params` and `sort_selection` checks from `_check_template` (`common_utils.py:470-485`) and the `import json` they need (`common_utils.py:38`), if nothing else uses it.
   - Remove the second `_check_template` pass: Pass the loader's logger into `validate_template_tree` so unknown-key warnings are still emitted once, and drop the `_check_template` call from `populate_template` (`common_utils.py:567`). Update both loader call sites (`serverless/adr.py:1307`, `report_remote_server.py:1414`) to pass their logger.
   - Keep `validate_template_tree`'s structural checks. Do not add a new constant. Keep `populate_template`'s `logger` parameter for compatibility, even though it becomes unused.
   - Scope: `common_utils.py`, plus the two call sites. No public signature change beyond the unreleased `validate_template_tree` gaining a logger parameter. No dependency.
6. RVW-007 (non-blocking). Location 1 only: Restore the deleted comment explaining that the default filename reuses the already-resolved template, next to the `Template.get` call and default-name lines in `export_report_as_browser_pdf` (`serverless/adr.py:2139-2143`). The old text was "Render from the object already resolved above; its GUID remains available for the default filename without a second template lookup." Reword it to fit the new order of the code. Location 2 (cycle-check comment) is declined.
7. RVW-011 (non-blocking, Option B, revised by the human on 2026-12-03).
   - In `ImageContent.process` (`serverless/item.py:319-329`), reject a non-enhanced image whose mode `Image.save` cannot store as PNG. Raise `ADRException` naming the image mode: `main` raises `ADRException` for these inputs, so `except ADRException` callers keep working. The decision must match what `report_utils.png_compatible_image` (`utils/report_utils.py:195-215`) produces, so `I` (converted to `I;16`) stays accepted. Use documented Pillow behavior only; do not depend on private Pillow internals such as `PngImagePlugin._OUTMODES`; if no documented way exists, stop and ask.
   - In `Image.save` (`serverless/item.py:980-991`), set `self._file_ext = "png"` only after the conversion succeeds (pass the PNG format to the save call directly), so a failed conversion leaves the item unchanged and every retry fails the same way with `ADRException`. This covers inputs the mode check cannot see, such as a truncated TIFF. Do not decode the image at construction.
   - Update the existing image-format sentence at `doc/source/serverless/items.rst:21`.
   - Scope: `serverless/item.py` (`ImageContent.process`, the conversion branch of `Image.save`, and a module constant if needed), that doc sentence. No signature change, no dependency. The exception type stays `ADRException`, as on `main`.
8. RVW-012 (blocking). Replace the open-mode logic in `export_report_as_browser_pdf` (`serverless/adr.py:2145-2172`):
   1. `output_path.parent.mkdir(parents=True, exist_ok=True)`, as now.
   2. If `output_path.is_dir()`, raise `IsADirectoryError` naming the path, before rendering.
   3. Render the PDF bytes.
   4. Write them to a temporary file in the same folder (standard-library `tempfile`), then move it over the destination with `os.replace`. If anything fails, including `KeyboardInterrupt` or `SystemExit`, delete the temporary file and re-raise.
   - Remove the `"xb"`/`"ab"` fallback, the `created_output` flag, and `truncate(0)`. Add a short comment explaining the temporary-file-then-replace step.
   - Docstring: Drop "The destination is opened before rendering"; state that an existing file is replaced only after the new PDF is fully written; keep "Missing parent directories are created" and the `OSError` entry.
   - In the "Write a PDF file" section of `doc/source/serverless/browser_pdf.rst` (lines 64-84), add one short passage after the example: Missing folders in `filename` are created, an existing folder name is rejected before rendering, and an existing PDF is replaced only after the new one is fully written (human decision 2026-12-03). Match the page's style; build the docs to validate it.
   - Ground `tempfile` and `os.replace` in the Python documentation, including `os.replace` behavior on Windows.
   - Accepted trade-off: A read-only or locked destination file is reported after the render.
   - Scope: `serverless/adr.py` (that method and its docstring), `doc/source/serverless/browser_pdf.rst` (that passage). No signature change, no dependency.
9. RVW-013 (blocking). Delete the cleanup block at `adr_service.py:1115-1119` in `Service.load_templates`. After the preflight, nothing is uploaded before a template-file validation error, so the block can only delete the user's existing report when the root name clashes. Keep the error log. Scope: `adr_service.py`, those lines. This file is outside the original branch diff. No signature change.
10. RVW-014 (non-blocking). In `validate_template_tree`, move the `_check_template` loop (`common_utils.py:521-522`) above the root counting (`common_utils.py:510-519`), and simplify the root filter to `attributes["parent"] is None`, because every entry is then a dict with a `parent` key. Scope: `common_utils.py`, `validate_template_tree` only.
11. RVW-015 (non-blocking). In `Service.load_templates` (`adr_service.py:1076-1105`), make the root-rename step tolerate a file without a usable root: Look only at dictionary entries whose `parent` is `None`, and skip the rename when there is none, so the import reports its normal validation error instead of `UnboundLocalError`. Do not call `validate_template_tree` a second time there. Scope: `adr_service.py`, the rename block only. No signature change.
12. RVW-016 (non-blocking). In `report_utils.is_enhanced` (`utils/report_utils.py:144-167`), return the image to page 1 (`image.seek(0)`) before every return, for example with `try`/`finally`, so the check has no side effect. Leave the `serverless/item.py` order as it is. Scope: `utils/report_utils.py`, `is_enhanced` only. No signature change.

Not approved for this pass (do not implement): RVW-006 (`Declined by human`, apart from the `items.rst` sentence carried by RVW-011 and the `browser_pdf.rst` passage carried by RVW-012), RVW-007 location 2 (`Declined by human`), RVW-008, RVW-009, RVW-010 (`Deferred to 09`), every entry under `REVIEW.md` `## Suggestions`, and any renaming of the template or item import APIs (that work runs in a separate pull request based on `main`).

### Success criteria

- Each implemented fix is validated against the actual review finding and the current code.
- Every finding approved for this pass is fixed within its approved fix scope, including approved minor non-blocking issues, except a non-blocking finding whose correction needs more than its scope, which is left unfixed and reported. Findings marked `Declined by human` or `Deferred to human` stay unfixed, and findings marked `Deferred to 09` remain tracked for that phase.
- Scope stays within the review contract and, when available, the original implementation contract.
- Backwards compatibility is preserved, apart from the breaks the human accepted in RVW-001.
- Each fixed or retained material behavior completes its documentation checkpoint: applicable durable documentation is updated and validated in the same change set, or an evidence-based `Not applicable` decision is reported.
- Verification evidence is reported clearly.
- Any workflow-generated Markdown artifacts created or updated during the workflow remain in the target repo root and are never moved to subdirectories or alternate paths.
- Any workflow-generated Markdown artifacts created or updated during the workflow include `Created by`, `Created at`, and `Updated at` metadata, with `Updated at` refreshed on every edit.
- Workflow-generated artifacts are not staged or committed unless the human explicitly asks for that.
- The fix pass stages changes, commits them, pushes the branch, and creates a pull request only if the current branch does not already have one. This branch already has [ansys/pydynamicreporting#638](https://github.com/ansys/pydynamicreporting/pull/638); do not create another.

### Context to read before acting

- `REVIEW.md` (findings, evidence, reproduction steps, acceptance checks, and the findings approval gate record).
- `WALKTHROUGH.md` (line-by-line explanation of the branch code).
- `REVIEW_FIX_VERIFICATION.md`, if present, for finding statuses and remaining occurrences.
- `FEATURE_SPEC_AND_PLAN.md`, if present.
- `EXECUTION_PROMPT.md`, if present.
- The current branch diff against `main` (`git diff origin/main...HEAD`).
- `AGENTS.md` (repository rules, including the post-commit lockfile workflow).

Planning and execution artifacts are optional. When present, treat them as authoritative under this prompt. Their absence must not block work or trigger a request for them. None existed at review time.

Environment facts observed during the review (Windows 11, PowerShell 5.1):

- Use the project venv's `uv` (`.venv\Scripts\uv.exe`), not the older `uv` on `PATH`, which rewrites `uv.lock` in an old format. `make` is not installed; run the Makefile commands directly: `uv lock --locked`, `uv run pre-commit run --all-files`, `uv run python tests/smoketest.py`.
- The `add-license-headers` pre-commit hook fails locally with `WinError 1314` (symlink privilege); CI runs it. Paste its exact output; do not skip hooks.
- `uv sync --upgrade` can fail with "Access is denied" on `.venv\Scripts\ruff.exe` while an editor's ruff server runs; report it rather than killing the process.
- On PowerShell 5.1, write commit messages that contain double quotes to a file and use `git commit -F <file>`.
- Serverless tests run locally against the ADR 26.1 Student install: Add `--use-local-launcher --install-path "E:\Program Files\ANSYS Inc\ANSYS Student\v261"`. They leave untracked files under `tests/serverless/test_data/` (`auto_delete_*`, `static/`); remove only those untracked paths afterwards with `git clean -f -d -- <path>`.
- A sample database for runtime checks is at `E:\Program Files\ANSYS Inc\ANSYS Student\v261\CEI\nexus261\examples\documentation_database\documentation_examples`. Copy it to a scratch folder first; never modify the install.
- A real browser-PDF render needs ADR 27.1 or later, which this machine lacks. On ADR 26.1 the renderer fails with "Browser PDF export is not supported for Ansys 2026 R1", which exercises the failure path without mocks. CI cannot prove the success path: Its export tests stub the renderer, and the CI ADR image cannot render real report templates. The human asked for this path to be checked by reading the code: Trace a successful `_render_template_as_browser_pdf` return through the temporary-file write and `os.replace`, and confirm the destination ends up with exactly the rendered bytes and no temporary file is left. Report it as a code-reading check, not a runtime pass. Do not set up a stand-in browser.
- The required `check-issue-link` check fails because the PR body has no TFS work-item line (`.github/workflows/check-linked-issue.yaml`). Only the human can add it. Do not edit that workflow, do not invent a work-item URL, and do not count that check against your fixes. If you edit the PR body, keep its first line, `Fixes #650`. After pushing, report `gh pr checks 638`, including all four `Testing` jobs.

### Execution posture

- Understand the context of the current branch and PR before editing.
- Inspect the actual code and review artifacts before deciding whether a finding is valid.
- Read likely relevant files in parallel before editing when that shortens the loop.
- Prefer dedicated repo, search, and edit tools over raw shell when available.
- Carry through implementation and focused verification without waiting for step-by-step approval unless blocked.
- Several findings touch the same functions; plan the order so later fixes do not undo earlier ones: RVW-001, RVW-005, RVW-014 and RVW-002 all touch `common_utils.py`; RVW-001, RVW-013 and RVW-015 all touch `adr_service.py`; RVW-007 and RVW-012 touch the same method.

### Constraints

- Do not blindly implement every review comment.
- Address every finding approved for this pass. Do not implement a finding marked `Declined by human`, `Deferred to human`, or `Deferred to 09`, or any other finding that this prompt does not list as approved.
- Keep each fix inside its approved fix scope. A fix goes beyond its scope when it changes a file outside that scope, changes a public interface that the scope does not name (such as a function signature, schema, configuration key, command-line option, or API response), adds a dependency, or makes a different kind of change than the scope describes. Undoing a change that phase `05` recorded as outside a scope counts as inside it.
- When the fix for a non-blocking finding needs to go beyond its scope, do not stop to ask. Leave that finding unfixed, undo any partial change you made for it, and report under `## Review Items Not Fixed And Why` what the correction would need and why.
- When the fix for a blocking finding needs to go beyond its scope, stop and ask. Describe the change you need and why. When the human approves a wider scope, record the finding identifier and the approved scope in the pull-request description and under `## Review Items Fixed`, so that phase `05` can check the fix against it.
- Report other problems you notice under `## Suggestions Not Implemented Because Out Of Scope` instead of fixing them.
- If a valid fix makes an existing test fail only because the test asserts the behavior the finding requires changing, do not modify the test. Keep the fix, report the test name, exact failure output, cause, and finding identifier in the final response and in the pull-request description as test-only work for phase `09`, and do not claim the suite passes. If the failure shows a regression or an incorrect fix, correct the fix instead. Expected cases: `test_load_templates_from_file_requires_root` expects `ValueError` (RVW-001 changes the type to `JSONImportError`; for its `templates1` case RVW-014 also changes the message); every case of `test_populate_template_validates_fields_before_creation`, including `('children', None)`, expects `populate_template` to reject the entry (RVW-005 removes that check from `populate_template`); the `params` and `sort_selection` cases of `test_load_templates_rejects_malformed_tree_before_creation` assert rejection before creation (RVW-005 moves it to the setters).
- If no unresolved finding is assigned to this pass, report that no review-fix changes are needed; do not create an empty commit or change branch or pull-request state.
- Do not implement optional suggestions unless explicitly approved.
- Keep all fixes within the scope established by `REVIEW.md` and the current branch diff; when the original implementation scope can be established from available planning artifacts, preserve it too.
- Preserve plan scope when a plan is available.
- Preserve backwards compatibility.
- Fix valid architectural mismatches by using the established components and extension points identified in the review. Do not create a replacement architecture or broaden the redesign; stop and ask if a compliant fix requires a new architecture decision.
- Before adding new code in any fix, trace how the repository already handles comparable behavior and build on those established components, shared services, and extension points. Do not create a parallel flow, duplicate infrastructure, or a path that bypasses an existing layer; stop and ask if a fix appears to require one.
- Workflow-generated Markdown artifacts belong only in the target repo root, using their exact required filenames.
- Workflow-generated Markdown artifacts must include `Created by`, `Created at`, and `Updated at` metadata, preserving the creation fields after first write and updating `Updated at` on every edit.
- No architecture changes.
- No unrelated refactors.
- No tests unless explicitly asked; the only approved test edits are the two listed under `### Tests`.
- Treat a valid documentation-checkpoint gap as a required review fix: update and validate the durable documentation in the same change set, or stop and ask if the required change would exceed the approved scope.
- Stop and ask on ambiguity, conflict, or context gaps.
- The human's standing preferences for this repository: Keep it simple with no hacks, keep validation in the model layer with no duplicated work, no scope creep, and keep chat replies short. Ask design questions in chat, one at a time, not in files.

### Per-review-item process

1. Verify the review item against the actual code.
2. Determine whether it is valid.
3. Fix each approved defect category, including approved minor issues. Confirm its root cause, inspect the existing occurrence inventory in `REVIEW.md`, and correct every confirmed occurrence within the finding's approved fix scope. Use the smallest coherent correction; avoid broad mechanical replacements, unrelated refactors, or abstractions without a current need. Preserve finding identifiers in the fix summary, including deferred test work, and do not redo resolved fixes whose behavior is unchanged.
4. Complete the documentation checkpoint for the changed behavior before treating the review item as fixed.
5. Do not implement items from `Suggestions` unless explicitly approved.
6. If a review item is wrong, stale, or conflicts with an available plan or code reality, stop and ask.
7. If a review item requires a design decision not already made, stop and ask.
8. Check off fixes if a checklist exists.

### Focused verification

- Before completion, check the full diff of this implementation pass against the Engineering Contract and the approved scopes.
- Inspect all changes made by this fix pass for possible regressions, including indirect effects on existing callers, behavior, compatibility, and error paths. Fix regressions within the approved review-fix scope; stop and ask if a fix would exceed it.
- Inspect the changes made by this pass for added or changed meta content wherever it appears, including comments, docstrings, durable documentation, and user-facing text: descriptions of the branch, task, implementation process, or the fact that a change was made instead of the resulting code or behavior. Remove or rewrite it within the approved scope.
- Run focused verification relevant to the fixes.
- Judge test and runtime results against the independent acceptance criteria. Investigate any disagreement between passing tests and failed real API checks; do not weaken expectations or claim completion until the required behavior is verified.
- Derive verification scenarios from each accepted finding and the acceptance checks in `REVIEW.md`, grounded in public contracts, then replay the reviewer's independent scenarios (S1-S7 in `REVIEW.md` `## Independent Verification`, the RVW-011 and RVW-013 reproductions, and the RVW-014 input) against the changed behavior. Give fixes in high-impact areas deeper verification: Template import in both modes (`ADR.load_templates`, `Server.load_templates`, `Service.load_templates`), the serverless transaction rollback, and PDF file output. For runtime changes, verify the running application and relevant real APIs in an authorized environment using existing tools; keep remote requests read-only unless side effects are authorized. Record the finding identifier, requirement or claim, scenario, exact command or interaction, expected and observed results, environment and revision, and pending checks. Do not claim completion from author-written tests alone.
- Verify that each accepted defect category is resolved across every confirmed in-scope occurrence, not only the originally reported example. Update the existing search evidence for new or affected matches and assess incident diagnostics for changed failure paths. Report other supported occurrences and gaps by the existing finding identifier for the appropriate approval path; preserve the test-authoring boundary.
- Run the applicable focused documentation validation for every documentation update before staging (the docs build used by CI, or the repository's documented docs command); if no update applies, record the evidence-based `Not applicable` rationale.
- Before pushing, run the repository's existing build, linter, type or static checks, and the focused existing tests that the change affects, and fix every failure the change caused. Do not push a failure that these local checks can reproduce, apart from an existing-test failure reported under the intended-behavior-change rule above.
- Do not weaken a check so that the change passes: do not edit, skip, disable, or delete an existing test or assertion, relax a lint, type, or static-analysis rule, add a suppression, retry, or sleep that hides a failure, or change a CI step, coverage threshold or exclusion, or other verification configuration, unless a cited accepted finding explicitly requires that exact change. Correct the code, or stop and ask.
- After verification, stage the intended files with `git add`.
- Do not stage or commit workflow-generated artifacts by default, including `DRAFT_PLAN.md`, `INITIAL_PLANNING_PROMPT.md`, `FEATURE_SPEC_AND_PLAN.md`, `EXECUTION_PROMPT.md`, `PLAN_CRITIQUE.md`, `PLAN_REVISION_REQUEST.md`, `PLAN_REVISION_SUMMARY.md`, `PLAN_REVISION_VERIFICATION.md`, `REVIEW.md`, `WALKTHROUGH.md`, `REVIEW_FIX_PROMPT.md`, `REVIEW_FIX_VERIFICATION.md`, `FOLLOWUP.md`, `TEST_AUDIT.md`, `UI_PROTOTYPE.md`, and files under `.ui-prototypes/` or `.security-audit/`, unless the human explicitly asks for them to be committed.
- Create focused commits with detailed messages. After every commit, follow `AGENTS.md`: run the focused quality gates again, then `uv sync --upgrade --all-extras` and `uv lock --upgrade` with the venv's `uv`, and commit any resulting `uv.lock` change separately.
- Push the current branch after committing.
- Check whether the current branch already has a pull request before creating one; it does ([ansys/pydynamicreporting#638](https://github.com/ansys/pydynamicreporting/pull/638)). Create a pull request if and only if the current branch does not already have one. If unsure, use GitHub CLI (`gh pr list --head fix/serverless-input-and-export-validation --state all`). Do not create a duplicate pull request for the same branch.
- If a command fails, paste the exact error/log back. Never paraphrase logs.
- Do not claim completion without fresh verification evidence.

### Required final response

Use this structure. This work is backend only, so do not add `## Frontend Design Verification`.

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

## Suggestions Not Implemented Because Out Of Scope

## Remaining Questions / Blockers
```

In `## Documentation Checkpoints`, list each review item's documentation status: the exact durable documentation and validation evidence when applicable, or the evidence-based `Not applicable` rationale.

Do not claim completion without fresh verification evidence.

End the final response by stating that the next step is `05_verify_review_fixes_any_model.md`, run in a fresh session or agent without the implementation or review-fix context.
