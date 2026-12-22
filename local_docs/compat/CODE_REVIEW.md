# Code Review: `maint/djup` vs `main`

**Branch:** `maint/djup`
**Base:** `main`
**Commits:** 38 commits, 22 files changed, +1771 / -135 lines
**Review Date:** 2026-03-30
**Feature:** ADR product compatibility framework and serverless dependency-drift mitigation

---

## Executive Summary

This branch introduces a formal **client-to-product compatibility framework** for
PyDynamicReporting. It defines a policy that ties the SemVer client major to an
ADR annual product line, adds a serverless settings compatibility shim to
survive dependency drift between client venvs and older product releases, and
overhauls install discovery to support multi-version probing with a configurable
fallback order. The branch also widens the base dependency floors in
`pyproject.toml` to span older Django/guardian versions and introduces
`constraints/` files for release-specific pinning.

---

## 1. New Modules

### 1.1 `src/ansys/dynamicreporting/core/compatibility.py` (204 lines, new)

Centralizes all client-to-product compatibility metadata:

- **Constants:** `DEFAULT_ANSYS_INSTALL_RELEASE`, `DEFAULT_ANSYS_INSTALL_VERSION`,
  `AUTO_DETECT_INSTALL_VERSIONS`, `BUNDLED_PRODUCT_RELEASE`, `SUPPORTED_PRODUCT_LINES`,
  `DEFAULT_STATIC_ASSET_VERSION`, `SUPPORTED_PRODUCT_RELEASE_POLICY`.
- **Epoch mapping:** `_CLIENT_MAJOR_BASE_PRODUCT_LINE = 26` maps client major 0 → product
  line 26, major 1 → 27, etc.
- **Helper functions:** `get_client_major_epoch()`, `product_line_for_client_major()`,
  `bundled_product_release_for_client_major()`, `supported_product_lines_for_client_major()`,
  `parse_product_release()`, `product_release_to_install_version()`,
  `install_version_to_product_release()`, `product_release_to_display_string()`,
  `product_release_to_short_label()`, `product_release_to_product_line()`,
  `is_supported_product_release()`, `get_compatibility_info()`,
  `get_compatibility_warning_for_install_version()`.
- **Dataclass:** `ProductCompatibility` — frozen dataclass aggregating all
  compatibility facts for the installed client.

### 1.2 `src/ansys/dynamicreporting/core/serverless/_compat.py` (180 lines, new)

Settings compatibility shim that translates product settings before
`django.setup()`:

- **Registry pattern:** `COMPAT_REGISTRY` is a list of `(description, condition_fn,
  transform_fn)` tuples.
- **Two shims implemented:**
  1. `GUARDIAN_MONKEY_PATCH` → `GUARDIAN_MONKEY_PATCH_USER` when django-guardian ≥ 2.4.0.
  2. `DEFAULT_FILE_STORAGE` → `STORAGES["default"]` when Django ≥ 5.1.
- **`sanitize_settings(overrides)`**: entry point called from `ADR.setup()`.

---

## 2. Modified Modules

### 2.1 `src/ansys/dynamicreporting/core/__init__.py`

- `DEFAULT_ANSYS_VERSION` changed from hardcoded `"271"` to
  `DEFAULT_ANSYS_INSTALL_VERSION` (currently `"261"`).
- `ansys_version` changed from `"2027R1"` to derived
  `product_release_to_short_label(DEFAULT_ANSYS_INSTALL_RELEASE)` → `"2026R1"`.
- `__ansys_version_str__` changed from inline math to
  `product_release_to_display_string(DEFAULT_ANSYS_INSTALL_RELEASE)` → `"2026 R1"`.
- New public exports: `BUNDLED_PRODUCT_RELEASE`, `DEFAULT_ANSYS_INSTALL_RELEASE`,
  `DEFAULT_ANSYS_INSTALL_VERSION`, `SUPPORTED_PRODUCT_LINES`,
  `SUPPORTED_PRODUCT_RELEASE_POLICY`, `ProductCompatibility`,
  `get_compatibility_info`, `product_release_to_display_string`,
  `product_release_to_short_label`.

### 2.2 `src/ansys/dynamicreporting/core/common_utils.py`

- **`get_install_info()`** refactored from monolithic function into:
  - `_get_install_version_from_layout()` — infers version from `nexus###` directory layout.
  - `InstallResolution` — frozen dataclass carrying install metadata + detection source.
  - `_candidate_dirs_for_install_root()`, `_default_install_root()`, `_append_unique()` —
    candidate-building helpers.
  - `_build_install_candidates()` — builds ordered candidate list with deduplication.
  - `resolve_install_info()` — new primary entry point returning `InstallResolution`.
  - `get_install_info()` — preserved as a thin wrapper for backwards compatibility.
- **Multi-version probing:** implicit discovery now probes `("271", "261")` in order
  (controlled by `AUTO_DETECT_INSTALL_VERSIONS`), instead of only probing
  `DEFAULT_ANSYS_VERSION`.
- **`implicit_default_install_used` flag**: tracks whether the resolved install came
  from the package default, used to suppress compatibility warnings for implicit
  defaults.

### 2.3 `src/ansys/dynamicreporting/core/adr_service.py`

- `Service.__init__()` now calls `resolve_install_info()` instead of `get_install_info()`.
- Emits `UserWarning` via `get_compatibility_warning_for_install_version()` when an
  unsupported product release is detected, unless the install was the implicit default.

### 2.4 `src/ansys/dynamicreporting/core/serverless/adr.py`

- Same `resolve_install_info()` + compatibility warning pattern as service mode.
- Calls `sanitize_settings(overrides)` from `_compat.py` before `django.setup()`.

### 2.5 `src/ansys/dynamicreporting/core/constants.py`

- Docker image URLs pinned from `ghcr.io/example/adr` (latest) to
  `ghcr.io/example/adr:example-tag`.

### 2.6 `src/ansys/dynamicreporting/core/utils/html_export_constants.py` and `report_download_html.py`

- Import changed from `DEFAULT_ANSYS_VERSION` to `DEFAULT_STATIC_ASSET_VERSION`
  (currently `"261"` for 0.x, derived from `BUNDLED_PRODUCT_RELEASE`).

### 2.7 `pyproject.toml`

- `django>=5.2.11,<6.0.0` → `django>=4.2.27,<6.0.0`
- `django-guardian>=3.2.0,<4.0.0` → `django-guardian>=2.4.0,<4.0.0`
- New dependency: `djangorestframework>=3.15.2,<3.17.0`

### 2.8 `scripts/pull_adr_image.sh`

- Docker pull pinned to `$_IMAGE_NAME:271-20260319173920`.

---

## 3. New Files (Non-Source)

- **`constraints/v261.txt`** — Django 4.2.x, django-guardian 2.x, DRF 3.15.x pins
  for ADR 26.1 serverless environments.
- **`FOLLOW_UP_CHECKLIST.md`** — Tracks post-review items and merge prerequisites.
- **`doc/source/index.rst`** — Compatibility policy, install detection defaults,
  serverless guidance.
- **`doc/source/serverless/caveats.rst`** — External venv dependency-drift section.

---

## 4. Tests

### 4.1 `tests/test_compatibility.py` (295 lines, new)

Covers: epoch mapping, version parsing, round-trip conversions, support-window
validation, public surface consistency, Service/ADR compatibility warning
emission and suppression.

### 4.2 `tests/serverless/test_compat.py` (111 lines, new)

Covers: guardian setting rename, storage migration, version-threshold no-ops,
`_normalize_version` edge cases.

### 4.3 `tests/serverless/test_common_utils.py` (expanded)

New tests for: multi-version fallback (271 preferred over 261), implicit
discovery ignoring unsupported versions, explicit version probing isolation,
`nexus###` layout detection.

### 4.4 `tests/test_download_html.py` (expanded)

New test: `test_download_defaults_to_bundled_asset_namespace`.

### 4.5 `tests/smoketest.py` (expanded)

Smoke-tests new public exports: `BUNDLED_PRODUCT_RELEASE`, `SUPPORTED_PRODUCT_LINES`,
`get_compatibility_info()`.

---

## 5. Backwards Compatibility Analysis (TOP PRIORITY)

### 5.1 CRITICAL: Version Constants Regressed from `main`

| Constant | `main` | `maint/djup` | Impact |
|---|---|---|---|
| `DEFAULT_ANSYS_VERSION` | `"271"` | `"261"` | **Breaking** for any consumer that relied on `271` as the default |
| `ansys_version` | `"2027R1"` | `"2026R1"` | **Breaking** for display/logging consumers |
| `__ansys_version_str__` | `"2027 R1"` | `"2026 R1"` | **Breaking** for display/logging consumers |

**Risk:** If this branch is merged to `main`, the default version regresses from
271 to 261. The `FOLLOW_UP_CHECKLIST.md` acknowledges this ("Revisit
`DEFAULT_ANSYS_VERSION`..."), but there is no gate preventing accidental merge.

**Recommendation:** This is the #1 backwards compatibility concern. Before any
merge to `main`, `DEFAULT_ANSYS_INSTALL_RELEASE` and
`DEFAULT_ANSYS_INSTALL_VERSION` must be updated to `"27.1"` / `"271"`, and
`AUTO_DETECT_INSTALL_VERSIONS` reordered accordingly. If this branch is only
intended for the `maint/djup` line (not `main`), it should be clearly documented
that `main` gets a forward-port with version constants restored. Consider
adding a CI assertion that catches mismatched default versions when merging
to `main`.

### 5.2 HIGH: Dependency Floor Widening

| Dependency | `main` | `maint/djup` |
|---|---|---|
| `django` | `>=5.2.11,<6.0.0` | `>=4.2.27,<6.0.0` |
| `django-guardian` | `>=3.2.0,<4.0.0` | `>=2.4.0,<4.0.0` |
| `djangorestframework` | not present | `>=3.15.2,<3.17.0` |

**Risk:** The widened floors are intentional for the maintenance line, but if
merged to `main` they allow resolving Django 4.2 on the 27.x product line where
only Django 5.x is tested. The new `djangorestframework` dependency is also
additive.

**Recommendation:** If merging to `main`, tighten the floors back to `main`'s
current levels and keep the wide floors only on the maintenance branch.

### 5.3 MEDIUM: `get_install_info()` Preserved But Changed Semantics

The old `get_install_info()` is preserved as a wrapper around
`resolve_install_info()`, so the return type `tuple[str | None, int]` is
unchanged. However:

- It now probes **two** version directories (`271`, then `261`) instead of just
  one.
- This means a machine with both v271 and v261 installed will still get v271
  (good), but a machine with *only* v261 will now find it where before it
  would not.

This is an **intentional** expansion of fallback behavior and is documented, but
consumers that expected `get_install_info()` to return `None` when only v261 is
present will see changed behavior.

### 5.4 MEDIUM: Docker Image Pin

`DOCKER_REPO_URL` and `DOCKER_DEV_REPO_URL` are pinned to a specific tag
(`271-20260319173920`) instead of `latest`. This is good for reproducibility but
means the docker tests will not automatically pick up newer images.

### 5.5 LOW: HTML Export Asset Fallback

`ANSYS_VERSION_FALLBACK` is now `"261"` (from `DEFAULT_STATIC_ASSET_VERSION`)
instead of `"271"`. This means standalone `ReportDownloadHTML` usage will look
for `nexus261/` assets instead of `nexus271/`. This is correct for the
maintenance line but would break on `main`.

### 5.6 LOW: New Public API Surface

New public exports from `ansys.dynamicreporting.core`:
`BUNDLED_PRODUCT_RELEASE`, `DEFAULT_ANSYS_INSTALL_RELEASE`,
`DEFAULT_ANSYS_INSTALL_VERSION`, `SUPPORTED_PRODUCT_LINES`,
`SUPPORTED_PRODUCT_RELEASE_POLICY`, `ProductCompatibility`,
`get_compatibility_info`, `product_release_to_display_string`,
`product_release_to_short_label`.

These are additive and backwards compatible. No existing names are removed.

---

## 6. Quality Review

### 6.1 Code Quality: Good

- Clean separation of concerns: compatibility policy → `compatibility.py`,
  settings shim → `_compat.py`, install resolution → `common_utils.py`.
- Frozen dataclasses for both `ProductCompatibility` and `InstallResolution`.
- Registry-based shim pattern is extensible without modifying existing code.
- Thorough inline documentation explaining *why*, not just *what*.

### 6.2 Code Quality Issues

1. **`install_version_to_product_release()` assumes single-digit release index**
   (`compatibility.py:130-132`). The last character is taken as the release
   index, so `2712` would be parsed as `271.2` instead of rejecting the input.
   The `FOLLOW_UP_CHECKLIST.md` already flags this.

2. **`_get_install_version_from_layout()` silently returns `None` on ambiguity**
   (`common_utils.py:76-78`). When multiple `nexus###` dirs exist, it returns
   `None` without logging. Consider at least a `logger.warning()` so users know
   why version inference failed.

3. **`_normalize_version()` returns empty tuple for garbage input**
   (`_compat.py:62-69`). If the version string is entirely non-numeric (e.g.
   `"abc"`), it returns `()`. The comparison `() >= (2, 4, 0)` is `False`, so
   the shim correctly skips, but this is fragile. Consider an explicit guard.

4. **Module-level computation in `compatibility.py:93-97`**. The
   `_CURRENT_CLIENT_MAJOR_EPOCH`, `BUNDLED_PRODUCT_RELEASE`, and
   `SUPPORTED_PRODUCT_LINES` are computed at import time. This is fine for
   normal use, but makes it harder to test version-dependent behavior without
   monkeypatching module globals. Already mitigated by `get_compatibility_info()`
   accepting a version parameter.

### 6.3 Performance: No Concerns

- `_get_installed_versions()` calls `importlib.metadata.version()` for 3
  packages. This is very fast and only called once per `ADR.setup()`.
- `_build_install_candidates()` iterates a small fixed set of env vars /
  filesystem paths with a dedup set. No performance concern.
- The `re.compile` patterns are module-level (compiled once).

### 6.4 Reuse of Existing Code

- `get_install_info()` is preserved as a thin wrapper — good reuse.
- `ANSYS_VERSION_FALLBACK` in the two HTML export files still uses the same
  aliasing pattern (just from a different source) — minimal churn.
- The test helpers `_current_supported_lines()` and
  `_unsupported_newer_install_version()` are well-designed to be
  release-agnostic.

---

## 7. Suggestions

### 7.1 Backwards Compatibility (Must-Fix Before Main Merge)

1. **Add a version-constant assertion in CI** that verifies
   `DEFAULT_ANSYS_INSTALL_VERSION` matches the expected value for the target
   branch. This prevents accidental version regression when merging between
   branches.

2. **Gate the `pyproject.toml` floors** per branch. Consider a CI check or
   `conftest.py` assertion that validates the minimum dependency version is
   appropriate for the branch's target product line.

3. **Document the forward-port strategy** explicitly in `FOLLOW_UP_CHECKLIST.md`:
   which specific constants and floor values must be restored when cherry-picking
   to `main`.

### 7.2 Code Quality (Recommended)

4. **Add logging to `_get_install_version_from_layout()` when ambiguous.** A
   `logger.debug()` or `logger.warning()` when `len(detected_versions) > 1`
   would help diagnose install resolution failures.

5. **Validate the release index range in `install_version_to_product_release()`.**
   Add a check that `release_index >= 1 and release_index <= 9` (or whatever the
   valid range is) to catch multi-digit indexes early.

6. **Consider making `_normalize_version()` return a sentinel or raise on empty
   input** instead of returning `()`.

7. **Add a negative test for `product_line_for_client_major(-1)`** to cover the
   `ValueError` branch. The test `test_product_epoch_helpers_follow_major_mapping`
   tests 0, 1, 2 but not the error case.

### 7.3 Architecture (Nice-to-Have)

8. **Consider a `CompatibilityPolicy` dataclass** that bundles
   `DEFAULT_ANSYS_INSTALL_VERSION`, `AUTO_DETECT_INSTALL_VERSIONS`, and the
   dependency floors in one place. This would make it easier to swap the
   policy per branch without touching multiple files.

9. **The `_compat.py` shim could log at `DEBUG` level by default** instead of
   `INFO` for the individual transformations, and reserve `INFO` for the summary.
   This avoids noise in normal operation while keeping the summary visible.

10. **The `sanitize_settings()` shim mutates the input dict.** While the current
    callers always pass a freshly built dict, consider making a shallow copy at the
    top of `sanitize_settings()` to avoid surprising side effects if the calling
    pattern changes.

### 7.4 Testing (Recommended)

11. **Add a test for `get_compatibility_warning_for_install_version` with an
    unparsable version** (e.g., `"abc"`) to cover the `except ValueError: return
    None` branch in `compatibility.py:192-194`.

12. **Add a test for ambiguous `_get_install_version_from_layout()` results**
    (multiple `nexus###` directories), as flagged in the checklist.

13. **Add a round-trip test for `install_version_to_product_release` with 4-digit
    input** (e.g., `2712`) to document the current behavior (accepted but
    produces `271.2`).

### 7.5 Documentation

14. **The `doc/source/index.rst` line 706-710** ("For eg:" block) has inconsistent
    formatting — no RST directive wrapping the example paths, and the indentation
    doesn't match surrounding list items. This may render poorly in Sphinx.

15. **Line 658 in `doc/source/index.rst`** references "Synopsys" — verify this is
    the intended company name (Ansys was acquired by Synopsys, but the product
    branding may still use "Ansys").

---

## 8. Overall Assessment

This is a well-structured, well-documented feature branch that introduces a
necessary compatibility layer. The code quality is high, the test coverage is
good, and the architecture is extensible.

**The primary risk is backwards compatibility when merging to `main`**: the version
constants, dependency floors, and asset fallbacks are all tuned for the 26.1
product line. The `FOLLOW_UP_CHECKLIST.md` acknowledges most of these items, but
there is no automated enforcement to prevent a direct merge from introducing
regressions on `main`.

**Verdict:** Approve with conditions — the must-fix items (7.1.1–7.1.3) should
be addressed before any merge to `main`. If this branch stays isolated as a
maintenance branch, the current state is shippable.
