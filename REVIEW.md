# Review

_Created by: Claude Opus (post-implementation review phase)_
_Created at: 2026-07-20_
_Updated at: 2026-07-23 (final refresh against the current code: added commit `ed2b28221`, which removed the formatting-only churn, and commit `9f420ae1e`, which adds an `ADR_VERSION`/`CEI_APEX_SUFFIX` fallback in serverless geo conversion; corrected the line references that shifted when the churn was removed; re-ran focused verification)_

This is the **final refreshed review** for branch `fix/installer-version`,
reflecting the code **after** the GPT review-fix pass, the backward-compatibility
fixes, a formatting-churn cleanup, and a serverless geo-conversion compatibility
fix. The net difference versus `origin/main` (`fe09a75fc`) is:

- `eee3cddfa` — "Harden ADR install resolution for launcher paths" (original work)
- `5e901e727` — "Fix install resolution review findings" (fixes from this review loop)
- `599798156` — "Update uv lock after review fixes" (mandated `uv.lock` refresh)
- `de5db3228` — `run_nexus_utility` `OSError`-contract regression fix (finding **B2**)
- `104dafeeb` — mandated `uv.lock` refresh
- `67fd472e7` — `launch_local_database_server` + `run_nexus_utility` explicit-path
  backward-compat fixes (findings **B3** and **B2** hardening)
- `5b0716e99` — regression tests for the launcher no-install failure contracts
- `6fc1a148f` — rework those tests to fail from the real subprocess boundary
  (mutation-tested for sensitivity)
- `ed2b28221` — remove formatting-only churn, so the source diff is now scoped to
  the seven behavior hunks in `report_remote_server.py` plus docs/tests
- `9f420ae1e` — accept `ADR_VERSION` or `CEI_APEX_SUFFIX` in serverless geo
  conversion (a product-side Django-setting rename)

Final files changed (`git diff origin/main...HEAD --stat`):

| File | Nature |
|------|--------|
| `src/ansys/dynamicreporting/core/compatibility.py` | Derive install-default constants from one release string |
| `src/ansys/dynamicreporting/core/common_utils.py` | New `ResolvedInstallPaths` record + `resolve_install_paths` resolver |
| `src/ansys/dynamicreporting/core/utils/report_remote_server.py` | Route launcher/DB paths through the resolver; drop `ceiversion`/`enve_home` fallbacks |
| `src/ansys/dynamicreporting/core/utils/report_utils.py` | Remove the `ceiversion` shim (import + 3 helpers) |
| `src/ansys/dynamicreporting/core/utils/geofile_processing.py` | Read `ADR_VERSION` with a `CEI_APEX_SUFFIX` fallback for the UDRW→AVZ conversion tool name |
| `doc/source/index.rst` | Document derived install-default constants |
| `CONTRIBUTING.md` | Note the two constants are derived from `DEFAULT_ANSYS_INSTALL_RELEASE` |
| `tests/test_report_remote_server.py` | Outer-wrapper assertion + three launcher no-install regression tests |
| `tests/test_report_utils.py` | Remove tests for the deleted `ceiversion_*` helpers |
| `uv.lock` | Post-commit dependency refresh (per `AGENTS.md`) |

---

## Verdict

**Approve — ready to merge** (after findings **B2** and **B3** below, both now fixed).

All findings from the original review that required a code change (B1, N1, N2,
N3, and the CONTRIBUTING.md documentation item) are **resolved and independently
re-verified against the final code**.

A dedicated second-pass **backward-compatibility audit** (tracing every changed
function to its callers and existing tests) then found two regressions the original
review **missed** — both the same class of bug: the hardening routed launcher paths
through `resolve_install_paths()`, which raises `InvalidAnsysPath` (an
`ADRException`, **not** an `OSError`) when no install is found, silently changing
long-standing public failure modes.

- **B2** — `run_nexus_utility` (drives `export_report_as_pdf`) changed `OSError` →
  `InvalidAnsysPath`. Caught by CI (`test_export_pdf`, `test_export_pdf_with_filter`).
- **B3** — `launch_local_database_server` fallback changed `ServerLaunchError` /
  `return False` → `InvalidAnsysPath`, and leaked a file lock. **Not** caught by any
  test (no coverage of that path).

Both are fixed and verified. Two items (N4, N5) remain intentionally deferred by
the original review's own contract and are optional pre-merge decisions, not defects.

Two later commits are folded into this refresh. `ed2b28221` removed the
formatting-only churn, so the `report_remote_server.py` diff is now seven behavior
hunks with no cosmetic-only hunks. `9f420ae1e` adds an `ADR_VERSION`/`CEI_APEX_SUFFIX`
fallback in `geofile_processing.rebuild_3d_geometry` for a product-side Django-setting
rename. Both are reviewed clean in the sections below; neither is a defect.

Fresh verification evidence (re-run this phase against the final code, 2026-07-23):

| Gate | Command | Result |
|---|---|---|
| Formatter (was the blocking issue) | `uv run ruff format --check` on the 5 changed source files | `5 files already formatted`, exit 0 |
| Lint | `uv run ruff check` on the 5 changed source files | `All checks passed!`, exit 0 |
| Import + backwards-compat | `python -c "import report_remote_server, geofile_processing; print(AUTO_DETECT_INSTALL_VERSIONS, DEFAULT_ANSYS_INSTALL_VERSION)"` | `IMPORT_OK ('271', '261') 271`, exit 0 |
| Regression tests | `uv run pytest tests/test_report_remote_server.py -k no_install` | `3 passed`, exit 0 (0.13s) |
| Smoke test | `uv run python tests/smoketest.py` | exit 0; prints `27.1`, `('26', '27')` |
| Lockfile consistency | `uv lock --locked` | `Resolved 183 packages`, exit 0 |

(Local `ruff` is `0.15.x`; the pinned pre-commit hook is `0.14.14`. The gate is
`line-length = 100` config-driven, so the pass/fail result is version-stable.)

---

## Findings Resolution Log (Review Loop)

The review trail is preserved here. IDs match the original `REVIEW.md` and
`REVIEW_FIX_VERIFICATION.md`.

| ID | Original finding | Final status | Where fixed / evidence |
|----|------------------|--------------|------------------------|
| **B1** (was Blocking) | Committed formatting wrapped lines at ~88 cols, violating the repo's `ruff-format` (line-length 100); pre-commit/CI failed. | **✅ Resolved (fixed in review loop)** | `5e901e727` ran the repo formatter; `ruff format --check` now exits 0. All the 88-col wraps in the original commit were collapsed back to line-length-100 form. |
| **B2** (Blocking, missed by original review; found in CI) | `run_nexus_utility` was refactored to call `resolve_install_paths`, which raises `InvalidAnsysPath` (an `ADRException`, **not** an `OSError`) when no install is found. This broke the documented public contract that `export_report_as_pdf` raises `OSError` with no local install, so `test_export_pdf` and `test_export_pdf_with_filter` failed with an uncaught `InvalidAnsysPath`. | **✅ Resolved (fixed this session)** | `run_nexus_utility` now uses the non-raising `common_utils.resolve_install_info`; when no install is located it falls back to the bare launcher name so `subprocess.call` raises `OSError` (`FileNotFoundError`). It also wraps the resolution in `try/except InvalidAnsysPath` so an *explicit but invalid* `exec_basis` (which makes `resolve_install_info` raise) also degrades to `OSError` (`report_remote_server.py:104-139`). Verified across all input combinations. |
| **B3** (Blocking, missed by original review; **no test coverage**) | `launch_local_database_server`'s no-`exec_basis` fallback called `resolve_install_paths()` **outside** the launch `try/except`. With no install it raised `InvalidAnsysPath`, which is undocumented for this function, escaped even when `raise_exception=False` (documented to return `False`), and skipped releasing the acquired `.nexus_api.lock`. On `main`, `enve_home()` never raised, so the bogus launcher path reached `subprocess.Popen` and failed inside the `try` → `ServerLaunchError` / `return False`. | **✅ Resolved (fixed this session)** | Fallback now uses the non-raising `resolve_install_info()`; when no install is found it uses the bare launcher name so `subprocess.Popen` fails inside the existing `try/except` (`report_remote_server.py:1950-1966`). Verified: `raise_exception=False` → returns `False`; `raise_exception=True` → `ServerLaunchError`; never `InvalidAnsysPath`. |
| **N1** | Import-order churn contradicted the declared `force-sort-within-sections` isort profile. | **✅ Resolved (fixed in review loop)** | `5e901e727` restored the interleaved isort ordering in `compatibility.py`, `common_utils.py`, `report_remote_server.py`, `report_utils.py`. |
| **N2** | Mixed absolute/relative imports + duplicate `common_utils` import in `report_remote_server.py`. | **✅ Resolved (fixed in review loop)** | Now `from .. import common_utils` and `from ..compatibility import DEFAULT_ANSYS_INSTALL_VERSION` (relative, single module import); the one usage is `common_utils.populate_template` (`report_remote_server.py:1337`). Verified no dangling bare `populate_template` reference remains. |
| **N3** | `validate_local_db_version` default ceiling changed to the client default; stale `# 201 -> 20.1` comment. | **✅ Resolved (fixed in review loop)** | Comment corrected to `# 271 -> 27.1` (`report_remote_server.py:1648`). Behavior intentionally retained (see Backwards Compatibility). |
| **Docs** | `CONTRIBUTING.md` listed the derived constants as independently maintained. | **✅ Resolved (fixed in review loop)** | Now states `DEFAULT_ANSYS_INSTALL_VERSION` and `AUTO_DETECT_INSTALL_VERSIONS` "are derived from it and should be rechecked after changing the release default." |
| **N4** | New `resolve_install_paths` / `ResolvedInstallPaths` lack direct test coverage. | **⏸ Deferred (by contract)** | No test added — the original review explicitly said not to add tests without approval. Optional pre-merge decision; see Suggestions. |
| **N5** | `launch_local_database_server` fallback ignores an in-scope `ansys_version`. | **⏸ Deferred (behavior-preserving)** | Fallback resolver still called with no args (`report_remote_server.py:1958`). Applying it would change behavior and it is not a regression (old `enve_home()` branch also ignored it). Optional; see Suggestions. |

---

## Plan Compliance

**No locked planning artifacts exist** (`FEATURE_SPEC_AND_PLAN.md`, `SPEC.md`,
`IMPLEMENTATION_PLAN.md`, `PLAN*.md`, `GPT_EXECUTION_PROMPT.md` are absent), so
compliance is judged against the commit's stated intent and `AGENTS.md`.

Commit intent vs. final code — all satisfied:

| Stated intent | Final status | Evidence |
|---------------|--------------|----------|
| Derive install defaults from `DEFAULT_ANSYS_INSTALL_RELEASE` | ✅ | `compatibility.py:161-183`; runtime values unchanged (`271`, `('271','261')`) |
| Add a validated `resolve_install_paths` helper | ✅ | `common_utils.py:236-272` |
| Route fallback launcher/DB paths through a resolver | ✅ | `report_remote_server.py:104-139` (`run_nexus_utility`, non-raising `resolve_install_info` — see B2), `1466-1471`, `1528-1533`, `1950-1966` (`launch_local_database_server`, non-raising — see B3) |
| Remove the client `ceiversion` runtime dependency | ✅ | `report_utils.py` import + 3 helpers removed; repo-wide grep for `ceiversion` is clean |
| Update authorized tests and docs | ✅ | `doc/source/index.rst`, `CONTRIBUTING.md`, both test files updated |
| Keep explicit `exec_basis`/`ansys_version` branches + cpython PATH fallback | ✅ | `report_remote_server.py:104` (explicit fast-path guard), `131` (install branch), `138-139` (cpython PATH fallback) |
| Serverless geo conversion tolerates the product `CEI_APEX_SUFFIX`→`ADR_VERSION` rename (`9f420ae1e`) | ✅ | `geofile_processing.py:133-135` reads `ADR_VERSION`, falls back to `CEI_APEX_SUFFIX` |

**`AGENTS.md` gate compliance:** `ruff-format`/`ruff-check` pass; `uv.lock` was
refreshed and committed per the post-commit workflow and is consistent
(`uv lock --locked` exit 0). The prior divergence (failing pre-commit) is resolved.

---

## Backwards Compatibility

Top priority; fully preserved.

- **Public constants unchanged in name, value, and type.**
  `DEFAULT_ANSYS_INSTALL_VERSION == '271'` and
  `AUTO_DETECT_INSTALL_VERSIONS == ('271', '261')` — verified at runtime, identical
  to the previous literals, still `str` / `tuple[str, ...]`. Both are re-exported
  through `core/__init__.py` and documented in `CONTRIBUTING.md`.
- **`core/__init__.py` derivations unchanged**: `DEFAULT_ANSYS_VERSION`,
  `ansys_version`, `__ansys_version__`, `__ansys_version_str__` all still resolve
  (verified by import + smoketest, which prints `27.1`).
- **`get_install_info()` tuple contract intact** (`common_utils.py:275-...`).
- **Removed `report_utils.ceiversion_*` helpers**: no internal callers remain
  (grep clean). These were internal `utils` helpers in a Beta (client major `0`)
  package; surfaced as a compatibility consideration for any external importer,
  not a blocker, consistent with the approved intent.
- **`export_report_as_pdf` / `run_nexus_utility` `OSError` contract preserved (B2).**
  `run_nexus_utility` uses the *non-raising* `resolve_install_info` and, when no
  install is found (or an explicit `exec_basis` is invalid), runs the bare launcher
  name so `subprocess.call` raises `OSError` (`FileNotFoundError`), exactly as on
  `main`. It **never** raises `InvalidAnsysPath`.
- **`launch_local_database_server` contract preserved (B3).** Its fallback now uses
  the non-raising `resolve_install_info()`; a missing install produces a bare
  launcher name that fails inside the existing launch `try/except`, so the function
  still returns `False` (`raise_exception=False`) or raises the documented
  `ServerLaunchError` (`raise_exception=True`), and the file lock is released.
- **Fail-fast `InvalidAnsysPath` is now scoped to DB creation only.**
  `create_new_local_database` uses `resolve_install_paths` for its `srcdir`, but
  that call is inside its `try`, and the broad `except Exception` wraps any
  `InvalidAnsysPath` in `DBCreationFailedError` (its test asserts that wrapper) or
  returns `False`. In real `enve` runtimes the `enve.home()` candidate is still
  probed (`common_utils.py:173-178`), so those environments stay compatible. Only
  the `__file__`-relative site-packages fallback in the removed `enve_home()` was
  dropped, which almost never yielded a working launcher path.
- **Serverless geo conversion tolerates the product setting rename (`9f420ae1e`).**
  `rebuild_3d_geometry` built the UDRW→AVZ tool name from `settings.CEI_APEX_SUFFIX`.
  The product renamed that Django setting to `ADR_VERSION`, so a client loading a
  post-rename install's `ceireports.settings_serverless` raised `AttributeError`. It now
  reads `getattr(settings, "ADR_VERSION", None) or getattr(settings, "CEI_APEX_SUFFIX", "")`
  (`geofile_processing.py:133-135`), so the client works against both the current and the
  previous product install, in either merge/release order. Additive; no client-facing API
  changes.
- **N3 nuance (accepted):** `validate_local_db_version`'s default ceiling now
  tracks the client default (`27.1`) instead of the installed runtime. Identical
  for the bundled line and any older DB; only a hypothetical newer-than-default DB
  would newly be rejected. This is a direct, intended consequence of removing the
  `ceiversion` runtime dependency, and one of the two call sites is
  failure-tolerant.

---

## Public API Review

- **`resolve_install_paths(ansys_installation=None, ansys_version=None) ->
  ResolvedInstallPaths`** (`common_utils.py:236-272`) mirrors the existing
  `resolve_install_info` / `get_install_info` signatures and naming — an intuitive
  sibling. Return-record fields (`install_dir`, `version`, `nexus_dir`,
  `django_dir`, `nexus_utility_path`, `bin_dir`) are clear and launcher-oriented.
- **Exceptions are repo-native and user-friendly.** Both failure branches raise
  `InvalidAnsysPath` (subclass of `ADRException`) with actionable messages; no raw
  library exception is surfaced.
- **`ResolvedInstallPaths`** is `@dataclass(frozen=True)`, matching the sibling
  `InstallResolution`. New surface is additive; no breaking signature changes.

---

## Performance / Complexity Review

No concerns. `resolve_install_paths` adds two bounded `Path.exists()` checks after
`resolve_install_info` (which already de-duplicates candidates via an
insertion-ordered dict). `_auto_detect_install_versions()` is O(1) and runs once
at import. No new loops over unbounded input, no repeated filesystem scans.

---

## Source Documentation Grounding

No third-party framework APIs were newly introduced or changed. The change uses
only the standard library (`pathlib`, `os`, `dataclasses`) plus existing internal
helpers, so no external doc citations are required. `requests`/`django`/Qt usage
was untouched functionally. No deprecated/outdated APIs introduced. No new
dependencies added (`pyproject.toml` unchanged); the `uv.lock` refresh is a
mandated maintenance step.

---

## Code Quality / Readability

- The final logic is small, readable, and well-commented: the resolver is
  focused, `run_nexus_utility` collapses the old dual `ceiversion` branches into a
  single resolved `report_ver`, and comments explain intent (e.g.
  `compatibility.py:161-175`).
- The blocking formatting problem is gone, and the earlier magic-trailing-comma
  churn was **removed in `ed2b28221`** (this resolves the old "minor residual" note
  and Suggestion S2). The `report_remote_server.py` diff is now exactly seven behavior
  hunks — imports, `run_nexus_utility`, `_populate_template`, the two
  `create_new_local_database` resolvers, `validate_local_db_version`, and the
  `launch_local_database_server` fallback — with no cosmetic-only hunks. `common_utils.py`
  and `compatibility.py` likewise carry only their real additions.
- No stale comments remain (the `# 271 -> 27.1` comment is now accurate).
- The `geofile_processing.py` fix is a two-line read with a comment naming both
  setting names; the `getattr(..., None) or getattr(..., "")` fallback is idiomatic
  and reads clearly (`geofile_processing.py:133-135`).

---

## Reuse / DRY / Duplication

- **Good reuse:** `resolve_install_paths` delegates to `resolve_install_info`
  (no re-implemented discovery); all launcher/DB call sites funnel through the
  `resolve_install_*` helpers (`run_nexus_utility` uses the non-raising
  `resolve_install_info`; DB setup uses the validating `resolve_install_paths`);
  the duplicate `common_utils` import (N2) is gone.
- **Minor (Suggestion S1):** `_auto_detect_install_versions()` builds the
  previous-line install version with a manual f-string instead of reusing
  `product_release_to_install_version`.

---

## Assumptions Surfaced

1. **Single-digit release index** — `_auto_detect_install_versions()` composes
   `f"{bundled_line - 1}{release_index}"`, assuming the "YYR" 3-char form; holds
   for the hand-maintained `"27.1"`.
2. **`enve.home()` is a valid, complete install** when `enve` is importable
   (the new validation raises `InvalidAnsysPath` otherwise — intended hardening).
3. **Client default is an acceptable DB-version ceiling** (N3, accepted).
4. **`ansys_version` truthiness** treats falsy values (`0`) as "unset", consistent
   with `_resolve_install_version` (`common_utils.py`).

---

## Assert Usage

No `assert` statements in production code. Asserts appear only in test files
(allowed). ✅

---

## Cross-Platform Review

No cross-platform regressions.

- Paths use `os.path.join` / `pathlib.Path`; no hardcoded separators added.
- `_default_install_root` keeps its OS branch (`C:\Program Files\ANSYS Inc\v{v}`
  vs `/ansys_inc/v{v}`).
- Windows `.bat` suffixing and `CREATE_NO_WINDOW` handling preserved in the
  launcher paths (`report_remote_server.py`).
- The resolver returns `str(...)` from `Path`, so separators match the host OS on
  Linux and Windows. ✅

---

## Test Review

Two pre-existing test edits, both re-verified against the final code:

- **`tests/test_report_utils.py`** — removed `test_ceiversion_nexus_suffix`,
  `test_ceiversion_apex_suffix`, `test_ceiversion_ensight_suffix`. These tested
  now-deleted functions; removal is required (no orphaned tests). Appropriate
  cleanup.
- **`tests/test_report_remote_server.py:158-160`** — asserts the outer
  `DBCreationFailedError` wrapper text (`"The creation of a new, local database
  failed"`) instead of the inner migration text. **Classification: acceptable
  contract test / mild maintainability concern** — the new code can fail via
  `InvalidAnsysPath` *or* the migration error, so asserting the stable wrapper is
  reasonable, though it makes the assertion close to a type check. Behavior-level
  alternative: assert `isinstance(e, DBCreationFailedError)` and drop the
  near-tautological substring. Not required.

**New regression tests added (with explicit approval), closing the B3 gap.**
Three focused unit tests were added to `tests/test_report_remote_server.py` to
lock the launcher failure contracts that B2/B3 restored:

- `test_run_nexus_utility_no_install_raises_oserror` — no install → `run_nexus_utility`
  raises `OSError` (not `InvalidAnsysPath`).
- `test_launch_no_install_returns_false` — no install + `raise_exception=False` →
  `launch_local_database_server` returns `False`.
- `test_launch_no_install_raises_server_launch_error` — no install +
  `raise_exception=True` → raises the documented `ServerLaunchError`.

**Only `resolve_install_info` is stubbed** — and only to force the no-install case
deterministically on a machine that may have a real install. The functions under test
run their real code, and the asserted `OSError` / `ServerLaunchError` / `False` outcomes
are produced by the **real** subprocess launch failing on a bare launcher name that is
not on `PATH` (matching the existing `test_export_pdf` pattern). No `subprocess` stub
injects the asserted error, so the tests cannot pass vacuously. Because
`resolve_install_paths` delegates to `resolve_install_info`, the tests also guard against
reintroducing the bug via the strict resolver.

**Mutation-tested for sensitivity:** temporarily reverting the fix in both functions
(swapping `resolve_install_info` back to `resolve_install_paths`) makes **all three tests
fail** — `InvalidAnsysPath` (an `ADRException`, neither an `OSError` nor a `RuntimeError`)
escapes instead of the documented failure type; restoring the fix returns them to green
(~0.07s). The revert also reproduced the B3 lock leak (a leaked machine-global
`.nexus_api.lock` deadlocking the next test), confirming the fix's value. These tests
require no service/Docker. **Classification: acceptable behavior/contract tests.**

**Test-isolation note (maintainability):** `launch_local_database_server` acquires a
machine-global lock (`%LOCALAPPDATA%/.nexus_api.lock`); these tests do not mock it,
matching the existing launch tests in this file. Under the fixed code the lock is always
released on the failure path, so the tests stay fast and isolated.

**Coverage gap (N4, deferred):** `resolve_install_paths` / `ResolvedInstallPaths`
still have no direct unit test. See Suggestions.

**`geofile_processing.py` fix (no test expected):** the changed lines sit inside a
branch already marked `# pragma: no cover` (`geofile_processing.py:131`) because the
UDRW→AVZ conversion shells out to the installed product tool. Exercising it needs a
real product install, so it is excluded from coverage by design; no unit test is added
or expected.

---

## Documentation Review

- **`doc/source/index.rst:109-118`** — accurate: describes
  `DEFAULT_ANSYS_INSTALL_RELEASE` as the single hand-maintained constant, the
  other two as derived, and the "default line first, then previous annual line"
  probe order. Matches the code.
- **`CONTRIBUTING.md:52-55`** — now consistent with `index.rst`: the two derived
  constants are documented as derived (the prior inconsistency is fixed).
- New resolver and dataclass carry clear docstrings consistent with neighbors;
  the `report_utils` module docstring correctly no longer mentions `ceiversion`.

---

## Remaining Suggestions

_Optional only — none are required for merge. Listed for the human reviewer._

- **S-N4 (coverage decision):** If desired, add a focused unit test for
  `resolve_install_paths` — `InvalidAnsysPath` when `manage.py`/`nexus_utility.py`
  are missing, and a populated `ResolvedInstallPaths` for a valid layout. Requires
  explicit approval (tests are out of scope by default) and a return to the review
  phase to author a tests-allowed fix prompt.
- **S-N5 (symmetry):** Optionally pass `ansys_version=ansys_version` into the
  `launch_local_database_server` fallback resolver for symmetry with the
  `if exec_basis:` branch. This changes behavior, so only with approval.
- **S1 (DRY):** In `_auto_detect_install_versions()`, reuse
  `product_release_to_install_version(f"{bundled_line - 1}.{release_index}")` for
  the previous line instead of a manual f-string.
- **S2 (tighter diff) — done in `ed2b28221`.** The magic-trailing-comma expansions
  were removed, so the source diff is now minimal versus `main`. No action remains.
