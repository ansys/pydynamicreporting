# Code Review: `codex/adr-metadata-site-packages`

**Commit:** `fix: expose bundled adr_metadata for serverless`
**Branch:** `codex/adr-metadata-site-packages` (to merge into `main`)
**Date:** 2026-06-23
**Reviewer:** AI Code Review Agent

---

## Summary of Changes

This branch adds a scoped resolver that appends the product-bundled Python `site-packages` directory to `sys.path` only when `adr_metadata` is otherwise unavailable. The change is entirely internal (no public API changes) and is invoked during `ADR.setup()`, just before `from ceireports import settings_serverless`.

**Files changed:**
- `src/ansys/dynamicreporting/core/serverless/adr.py` — 3 new private methods + 1 new import + 1 call site
- `tests/serverless/test_adr.py` — 2 helper functions + 2 new tests + 1 new import

**Net lines added:** 120 (41 production, 79 test)

---

## PLAN Compliance

No `PLAN*.md` files were found in the repository root. **No divergence to flag.**

---

> Private product investigation omitted from the public backup.

## Review Verdicts

### 1. Backwards Compatibility — PASS

- **No public API changes.** All three new methods are private (single underscore prefix): `_iter_product_python_site_packages`, `_contains_adr_metadata`, `_ensure_product_adr_metadata_on_path`.
- **Behavior is purely additive.** The method is a no-op when `adr_metadata` is already importable (early return on line 529). When `adr_metadata` is absent and the product directory exists, a single `sys.path.append` is added — exactly the same pattern used elsewhere in `setup()`.
- **No changes to `__init__.py` exports.** The `adr_metadata` module is not exposed as a public symbol.
- **No changes to method signatures, return types, or exceptions** for any existing public or private method.
- **Singleton behavior is preserved.** `setup()` still raises `RuntimeError` on double-call.

### 2. Library/Framework Usage — PASS (minor note)

| Library | Usage | Correct? |
|---------|-------|----------|
| `importlib.util.find_spec("adr_metadata")` | Check if a module is importable without importing it | **Yes** — this is the Python-documented recommended approach (see "Checking if a module can be imported" in `importlib` docs). Returns `None` when not found. |
| `pathlib.Path.glob("Python-*")` | Enumerate product Python directories | **Yes** — standard `pathlib` API. |
| `pathlib.Path.is_dir()` / `.is_file()` | Filesystem checks | **Yes** — standard `pathlib` API. |
| `platform.system()` | Cross-platform OS detection | **Yes** — used identically to 6+ existing call sites in this codebase. |
| `sorted()` | Deterministic ordering of glob results | **Yes** — `Path.glob()` does not guarantee order; `sorted()` ensures reproducible path selection. |

**Note:** `importlib.util.find_spec` does not call `importlib.invalidate_caches()` first. In practice this is fine because the method is called during initial `setup()`, before any dynamic module installation could have occurred. If this method were ever called after a runtime `sys.path` mutation outside of ADR, the finder cache could be stale. This is an edge case that does not apply to the current call site.

### 3. Cross-Platform Correctness — PASS (with concern)

**Platform branching logic:**
```python
machine_name = "win64" if platform.system().lower().startswith("win") else "linux_2.6_64"
```

This is consistent with the existing `setup()` platform checks (line 581) and `pdf_renderer.py:_playwright_machine_arch()`.

**Windows vs Linux `site-packages` paths:**
- Windows: `Python-*/Lib/site-packages` (uppercase `L` — correct for CPython on Windows)
- Linux: `Python-*/lib/python*/site-packages` (lowercase `l` — correct for CPython on Linux)

The code probes **both** locations for **every** Python root:
```python
candidates = [python_root / "Lib" / "site-packages"]      # Windows-style
lib_dir = python_root / "lib"
if lib_dir.is_dir():
    candidates.extend(sorted(lib_dir.glob("python*/site-packages")))  # Linux-style
```

**CONCERN [C1]: macOS is not explicitly handled.** `platform.system()` returns `"Darwin"` on macOS, which falls into the `else` branch and uses `"linux_2.6_64"`. This is consistent with the existing codebase pattern (the `enve` search also lumps macOS into the Linux branch), but macOS is not a documented supported platform for this product. If macOS support is ever needed, this would require a separate machine directory name. **Acceptable for now — consistent with existing behavior.**

**CONCERN [C2]: The path `linux_2.6_64` is a legacy naming convention from the Ansys product layout.** It does not imply a Linux kernel 2.6 dependency. This is fine, but a comment would help future maintainers who might be confused by the name. The existing `setup()` method uses this same string without comment.

### 4. Readability and Code Quality — PASS (with suggestions)

**Positives:**
- Clean separation: iterator (`_iter_product_python_site_packages`), predicate (`_contains_adr_metadata`), and orchestrator (`_ensure_product_adr_metadata_on_path`).
- Good docstrings on all three methods.
- `@staticmethod` used correctly for `_contains_adr_metadata` (no instance state needed).
- Early return in `_ensure_product_adr_metadata_on_path` when `adr_metadata` is already importable.
- Duplicate guard (`if site_packages_path not in sys.path`) — better than some existing `sys.path.append` calls in the codebase that lack this check.

**SUGGESTION [S1]:** The `return` at line 508 inside a generator is fine but can be confusing to readers. A bare `return` in a generator is equivalent to `raise StopIteration`. Consider adding a brief comment or using `yield from ()` idiom. This is very minor.

**SUGGESTION [S2]:** `_ensure_product_adr_metadata_on_path` has two exit points: (1) early return when `find_spec` succeeds, and (2) return after the first successful `sys.path.append`. The second `return` (line 539) exits the `for` loop on the first match. This is correct (we want the first suitable `site-packages`), but a comment on the `return` clarifying "stop after first match" would help.

### 5. Performance — PASS

- `find_spec` is a lightweight check (no import, no I/O beyond looking up finder metadata).
- `Path.glob("Python-*")` is a single-directory scan, bounded by the number of Python installations (typically 1-2).
- `Path.is_dir()` and `.is_file()` are cheap stat calls.
- `sys.path.append` is O(1).
- The `in sys.path` check is O(n) on `sys.path` length but `sys.path` is typically small (~50 entries).
- The whole method runs once during `setup()`, so performance is not a concern.

### 6. Reuse of Existing Code — PASS (observation)

- The `apex{version}/machines/{arch}` path pattern is also used in `setup()` (lines 596-624) for `enve` paths and in `pdf_renderer.py` for Playwright browser binaries.
- The platform branching logic (`"win64"` vs `"linux_2.6_64"`) is duplicated across:
  - `adr.py:505` (new code)
  - `adr.py:581-584` (existing `setup()`)
  - `pdf_renderer.py:132-136` (`_playwright_machine_arch()`)

**SUGGESTION [S3]:** Consider extracting the platform-to-machine-name mapping into a shared helper (e.g., `_product_machine_name() -> str`) to avoid the 3-way duplication. The `pdf_renderer.py` already has `_playwright_machine_arch()` which does the same thing but also handles the `None` case for unsupported platforms. This could be a follow-up refactoring — not a blocker for this PR.

- The new code does **not** reinvent anything already present. `common_utils.resolve_install_info` handles install root discovery but has no knowledge of `apex/machines/Python-*/site-packages`. The new code correctly extends the existing pattern.

### 7. Assert Statements — PASS

**No `assert` statements in the production code changes.** The new methods use proper conditional logic and return values instead. The test file uses `assert` statements which is correct pytest idiom.

### 8. Assumptions Surfaced

| Assumption | Location | Risk |
|------------|----------|------|
| **A1:** The product bundles `adr_metadata` as either a package directory (`adr_metadata/`) or a single file (`adr_metadata.py`). | `_contains_adr_metadata` | Low — covers both distribution styles. If it were a `.pth` file or namespace package, this would miss it. |
| **A2:** The product Python directory is named `Python-*` (glob pattern). | `_iter_product_python_site_packages` | Low — follows Ansys product packaging convention. |
| **A3:** Only one `site-packages` directory per Python root matters (first match wins due to `return` in orchestrator). | `_ensure_product_adr_metadata_on_path` | Low — the iterator yields all candidates, but the orchestrator stops at the first one containing `adr_metadata`. |
| **A4:** `self._ansys_installation` and `self._ansys_version` are set before `setup()` is called. | `_iter_product_python_site_packages` | None — guaranteed by `__init__` which runs before `setup()`. |
| **A5:** `setup()` is called at most once (class-level guard). | Call site | None — enforced by `ADR._is_setup` check at the top of `setup()`. |
| **A6:** `adr_metadata` is not a namespace package spanning multiple `site-packages` directories. | `_contains_adr_metadata` | Low — namespace packages would have `adr_metadata/` directory but possibly no `__init__.py`. `is_dir()` still catches this. |
| **A7:** macOS falls through to the Linux machine name. | `_iter_product_python_site_packages` | Acceptable — consistent with existing codebase behavior. |

### 9. Global State Mutation

The method mutates `sys.path` — a process-global list. This is consistent with 4 other `sys.path.append` calls in the same file and 1 in `report_remote_server.py`. The path is never removed.

**SUGGESTION [S4]:** Consider logging the path addition at `DEBUG` level (using `self._logger.debug(...)`) for diagnostic purposes. The existing `enve` path additions do not log either, so this is consistent, but for a new feature that may need debugging in customer environments, a debug log would be valuable.

---

## Test Review

### Test 1: `test_ensure_product_adr_metadata_adds_linux_site_packages`

**What it tests:** When `adr_metadata` is not importable and a Linux-layout `site-packages` directory contains an `adr_metadata` package directory, the method appends that path to `sys.path`.

**Verdict: MEANINGFUL — tests the happy path.**

### Test 2: `test_ensure_product_adr_metadata_skips_site_packages_without_module`

**What it tests:** When `adr_metadata` is not importable and a Linux-layout `site-packages` directory exists but does NOT contain `adr_metadata`, the method does NOT append that path.

**Verdict: MEANINGFUL — tests the negative/guard case.**

### Brittleness Analysis

| Concern | Classification | Details |
|---------|----------------|---------|
| **B1: `object.__new__(ADR)` bypasses `__init__` and singleton pattern.** | **Acceptable contract test.** The helper `_adr_with_installation` creates a minimal ADR instance with only the fields the method needs. This avoids the heavyweight `__init__` (Docker, DB, etc.) but couples tests to the private attribute names `_ansys_installation` and `_ansys_version`. If those attributes are renamed, the tests break. However, since the method under test is itself private and uses these same attributes, this coupling is inherent. |
| **B2: Tests monkeypatch `adr_module.sys.path` with a filtered copy.** | **Maintainability concern (minor).** The tests replace `sys.path` at the module level (`adr_module.sys.path`). This works because `adr.py` references `sys.path` through the imported `sys` module. If `adr.py` ever used `import sys; sys.path` at function call time vs module-level reference, the mock would still work. This is safe. |
| **B3: Tests monkeypatch `importlib.util.find_spec` globally.** | **Maintainability concern (minor).** The `_mock_missing_adr_metadata` helper patches `importlib.util.find_spec` with a selective fake that returns `None` only for `"adr_metadata"` and delegates to the real implementation for everything else. This is well-designed — it avoids breaking other `find_spec` callers within the test. `monkeypatch` auto-restores after the test. |
| **B4: Tests hardcode version `271` and path components like `apex271`, `Python-3.13.11`, `python3.13`.** | **Maintainability concern.** These values are test-internal and don't need to match real versions, but they encode packaging layout assumptions. If the Ansys packaging convention changes (e.g., `apex` prefix changes), both production code and tests would need updating. This is an **acceptable contract test** — it tests the assumed layout. |
| **B5: Tests only cover the Linux path.** | **Coverage gap.** No test verifies the Windows `Lib/site-packages` (uppercase) path. No test verifies the `adr_metadata.py` single-file detection. No test verifies the early return when `adr_metadata` is already importable. No test verifies the behavior when the `machines/` directory doesn't exist. See suggestions below. |
| **B6: Tests assert `str(site_packages) in adr_module.sys.path` / `not in`.** | **Acceptable behavioral assertion.** This checks the observable side-effect (path was/wasn't added) rather than an implementation detail. |
| **B7: Tests do not assert that `adr_metadata` becomes importable after the path is added.** | **Acceptable scope boundary.** The method's contract is to add the path; actual importability depends on the filesystem contents, which is tested indirectly (the `adr_metadata` directory is created in `tmp_path`). A full import test would require an actual Python package with `__init__.py`. |

### Coverage Estimate

The new production code has these branches:
1. `find_spec` returns non-None → early return (**NOT TESTED**)
2. `machine_dir.is_dir()` returns False → return from generator (**NOT TESTED**)
3. `machine_name = "win64"` branch (**NOT TESTED**)
4. `machine_name = "linux_2.6_64"` branch (**TESTED**)
5. `_contains_adr_metadata` returns True (**TESTED**)
6. `_contains_adr_metadata` returns False (**TESTED**)
7. `_contains_adr_metadata` checks `.py` file (**NOT TESTED**)
8. `site_packages_path not in sys.path` True (**TESTED**)
9. `site_packages_path not in sys.path` False (already present) (**NOT TESTED**)

**Estimated branch coverage: ~50%.** **Does not meet the 95% target for new lines.**

---

## Suggestions

### Must Fix (for 95% coverage)

**[S5] Add test for early return when `adr_metadata` is already importable.**
When `find_spec("adr_metadata")` returns non-None, the method should do nothing. This is the most important behavioral contract — "don't touch sys.path when the module is already available." A test should verify no path is appended.

**[S6] Add test for Windows `Lib/site-packages` path.**
Create a `tmp_path` with the Windows layout (`Python-3.13.11/Lib/site-packages/adr_metadata/`) and monkeypatch `platform.system` to return `"Windows"`. Verify the path is appended.

**[S7] Add test for `adr_metadata.py` single-file detection.**
Create a `tmp_path` with `adr_metadata.py` (not a directory) in `site-packages` and verify it is detected.

**[S8] Add test for missing `machines/` directory.**
When the `machines/` directory does not exist at all, verify the method is a no-op.

### Nice to Have

**[S9] Add `self._logger.debug()` call when a path is appended.**
```python
self._logger.debug(f"Added product site-packages to sys.path: {site_packages_path}")
```

**[S10] Add a brief comment on the `return` inside the generator (`_iter_product_python_site_packages` line 508).**
```python
if not machine_dir.is_dir():
    return  # No product-bundled Python for this platform
```

**[S11] Add a brief comment on the `return` at end of the `for` loop in `_ensure_product_adr_metadata_on_path` (line 539).**
```python
            sys.path.append(site_packages_path)
            return  # First matching site-packages wins; stop searching.
```

**[S12] Consider extracting the platform-to-machine-name helper.**
The mapping `"win64" if platform.system().lower().startswith("win") else "linux_2.6_64"` is now used in 3 locations. A shared `_product_machine_name()` method would reduce duplication. This is a separate follow-up PR.

---

## Final Verdict

**The change is well-designed, backwards-compatible, and correctly uses standard library APIs.** The core logic is clean and follows existing codebase patterns. The primary gap is **test coverage** — the tests cover the happy path and one negative case but miss several branches. Adding 3-4 more focused tests would bring coverage to the 95% target.

**Recommendation: Approve with required test coverage additions (S5-S8) and optional improvements (S9-S12).**
