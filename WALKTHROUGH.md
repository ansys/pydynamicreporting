# Walkthrough

_Created by: Claude Opus (post-implementation review phase)_
_Created at: 2026-07-20_
_Updated at: 2026-07-23 (refreshed against current code: added the `geofile_processing.py` change from commit `9f420ae1e`; corrected the `report_remote_server.py` line references that shifted by 26 lines when commit `ed2b28221` removed the formatting-only churn; dropped the two now-stale "kept expanded" notes because that churn is gone)_

This document walks through **every change** on branch `fix/installer-version`
versus `origin/main`, reflecting the **final code** after the review-fix loop
and the two follow-up commits (`ed2b28221`, `9f420ae1e`). It is written for a
reader with **no prior context**, and is suitable as source material for the PR
description. Each meaningful line of the final code is quoted and explained in
plain English right below it.

> Note on formatting: earlier drafts of this branch carried a lot of line-wrapping
> (formatting) noise. Commit `ed2b28221` removed it, so the diff below is scoped to
> the real change. That removal shifted `report_remote_server.py` line numbers up by
> 26 from about line 140 onward, so the numbers here are the **current, final** ones.

## The change in one paragraph

Before this change, three "launch an ADR product process" code paths discovered
**where ADR is installed** and **which version it is** using two `report_utils`
helpers: `enve_home()` (install root) and `ceiversion_*_suffix()` (version, read
from the optional `ceiversion` runtime module). That coupled the client to the
`ceiversion` module and could silently produce a bad path (pointing inside the
installed Python package rather than a real ADR tree). This change **removes the
`ceiversion` dependency**, adds **one validated resolver** (`resolve_install_paths`)
that returns fully-formed, existence-checked paths or raises the repo's own
`InvalidAnsysPath`, routes the three launcher paths through it, and **derives** the
install-default version constants from a single hand-maintained release string.

## Reading key

- `NNN → explanation` means "line NNN does this."
- Code shown with a file path + line range is the **current, final** code.
- Code shown as a plain block labelled **REMOVED** no longer exists in the tree;
  it is quoted so you can see what was deleted.

---

# File 1 — `compatibility.py` (derive the install-default constants)

This module holds "which product versions this client targets" metadata.

## 1a. The single source of truth (unchanged constant)

```42:42:src/ansys/dynamicreporting/core/compatibility.py
DEFAULT_ANSYS_INSTALL_RELEASE = "27.1"
```

- `42 →` the one hand-edited install-default constant. `"27.1"` = product year
  line `27`, release `1`. Everything else is now computed from this.

## 1b. REMOVED — the two hardcoded constants

These literals used to sit right below line 42 and were **deleted**:

```python
DEFAULT_ANSYS_INSTALL_VERSION = "271"
AUTO_DETECT_INSTALL_VERSIONS = ("271", "261")
```

- They were duplicated, hand-maintained values. They are re-created below as
  *derived* values so a release bump only touches `DEFAULT_ANSYS_INSTALL_RELEASE`.

## 1c. The derived constants + helper (final code)

```161:183:src/ansys/dynamicreporting/core/compatibility.py
# Derived from the single hand-edited install default above, so a client
# release bump only requires editing DEFAULT_ANSYS_INSTALL_RELEASE.
DEFAULT_ANSYS_INSTALL_VERSION = str(
    product_release_to_install_version(DEFAULT_ANSYS_INSTALL_RELEASE)
)


# Preserve the historical no-argument constructor behavior by probing the
# bundled product line first.  This keeps existing ``Service()`` / ``ADR()``
# callers on the same default install they used on ``main`` while still
# allowing a released install as a lower-priority fallback.
#
# We intentionally do not probe older releases implicitly anymore.  Selecting an
# older unsupported line without an explicit user request changes the meaning
# of the default constructors too aggressively for a compatibility fix.
def _auto_detect_install_versions() -> tuple[str, ...]:
    bundled_line = int(product_release_to_product_line(DEFAULT_ANSYS_INSTALL_RELEASE))
    _, release_index = parse_product_release(DEFAULT_ANSYS_INSTALL_RELEASE)
    previous_install_version = f"{bundled_line - 1}{release_index}"
    return (DEFAULT_ANSYS_INSTALL_VERSION, previous_install_version)


AUTO_DETECT_INSTALL_VERSIONS = _auto_detect_install_versions()
```

- `161-162 →` comment: everything below derives from `DEFAULT_ANSYS_INSTALL_RELEASE`.
- `163-165 →` `DEFAULT_ANSYS_INSTALL_VERSION`: convert `"27.1"` to install form
  `271` via the existing helper, then to a string → `"271"`. **Same value as the
  old literal.**
- `168-175 →` comment explaining intent: probe the bundled line first (so
  no-argument `Service()`/`ADR()` behave as before), and do not implicitly probe
  older lines.
- `176 →` `_auto_detect_install_versions()`: private helper returning a tuple of
  version strings.
- `177 →` `product_release_to_product_line("27.1")` returns `"27"`; `int(...)` →
  `27`. This is `bundled_line`.
- `178 →` `parse_product_release("27.1")` returns `("27", 1)`; keep only
  `release_index = 1` (year discarded with `_`).
- `179 →` build the previous annual line: `27 - 1 = 26`, concatenated with `1` →
  the string `"261"`.
- `180 →` return `("271", "261")` — **same value as the old literal tuple.**
- `183 →` run the helper once at import and store it under the same public name.

**Why it's safe:** the public names and their runtime values are unchanged
(verified at runtime: `DEFAULT_ANSYS_INSTALL_VERSION == '271'`,
`AUTO_DETECT_INSTALL_VERSIONS == ('271', '261')`). Assumption: `release_index` is a
single digit (true for `"27.1"`).

---

# File 2 — `common_utils.py` (the validated resolver)

## 2a. New record `ResolvedInstallPaths`

```117:126:src/ansys/dynamicreporting/core/common_utils.py
@dataclass(frozen=True)
class ResolvedInstallPaths:
    """Validated ADR install layout used to launch product processes."""

    install_dir: str
    version: int
    nexus_dir: str
    django_dir: str
    nexus_utility_path: str
    bin_dir: str
```

- `117 →` immutable data record (frozen), matching the sibling `InstallResolution`.
- `118-119 →` name + docstring: bundles every path a launcher needs.
- `121 →` `install_dir`: validated install root.
- `122 →` `version`: resolved 3-digit product version.
- `123 →` `nexus_dir`: `<install_dir>/nexus<version>`.
- `124 →` `django_dir`: `<nexus_dir>/django` (holds `manage.py`).
- `125 →` `nexus_utility_path`: `<nexus_dir>/nexus_utility.py`.
- `126 →` `bin_dir`: `<install_dir>/bin` (launcher executables).

## 2b. New function `resolve_install_paths` (the core new helper)

```236:272:src/ansys/dynamicreporting/core/common_utils.py
def resolve_install_paths(
    ansys_installation: str | None = None, ansys_version: int | None = None
) -> ResolvedInstallPaths:
    """Resolve and validate the ADR install layout for launcher use.

    Never returns a site-packages-derived path. Raises InvalidAnsysPath when a
    real install root with the required structural files cannot be validated.
    """
    resolution = resolve_install_info(
        ansys_installation=ansys_installation, ansys_version=ansys_version
    )
    if resolution.install_dir is None:
        raise InvalidAnsysPath(
            "Could not locate a valid ADR installation. No candidate install "
            "directory was found. Provide 'ansys_installation' or set a supported "
            "install environment variable."
        )
    install_dir = Path(resolution.install_dir)
    version = resolution.version
    nexus_dir = install_dir / f"nexus{version}"
    django_dir = nexus_dir / "django"
    manage_py = django_dir / "manage.py"
    nexus_utility_path = nexus_dir / "nexus_utility.py"
    for required in (manage_py, nexus_utility_path):
        if not required.exists():
            raise InvalidAnsysPath(
                f"Could not validate an ADR installation under '{install_dir}'. "
                f"Missing required file: '{required}'."
            )
    return ResolvedInstallPaths(
        install_dir=str(install_dir),
        version=version,
        nexus_dir=str(nexus_dir),
        django_dir=str(django_dir),
        nexus_utility_path=str(nexus_utility_path),
        bin_dir=str(install_dir / "bin"),
    )
```

- `236-238 →` signature: same two optional params (and order) as the existing
  `resolve_install_info`/`get_install_info`, so it reads like a sibling API; returns
  the new record.
- `239-243 →` docstring stating the contract: never returns a package-derived path,
  raises `InvalidAnsysPath` if it cannot validate a real install.
- `244-246 →` reuse: delegate discovery to the existing `resolve_install_info`
  (returns an `InstallResolution` with maybe-`None` `install_dir` and a `version`).
- `247-252 →` if nothing was found, raise `InvalidAnsysPath` with an actionable
  message (fail fast, repo-native error).
- `253 →` convert the found directory to a `Path` for cross-platform joins.
- `254 →` keep the resolved version.
- `255 →` compute `nexus<version>` (e.g. `nexus271`).
- `256 →` the Django directory.
- `257 →` `manage.py` — must exist in a real install.
- `258 →` `nexus_utility.py` — must also exist.
- `259-264 →` loop over the two required files; if either is missing, raise
  `InvalidAnsysPath` naming the exact missing file. This distinguishes a real ADR
  tree from a bogus directory.
- `265-272 →` build and return the record, converting `Path`s to `str` (downstream
  uses string `os.path.join`) and deriving `bin_dir`.

**Reuse note:** no discovery logic is duplicated — it only adds validation + path
bundling on top of `resolve_install_info`.

---

# File 3 — `report_remote_server.py` (route launcher paths through the resolver)

Seven change hunks (sections 3a–3g): the import block, `run_nexus_utility`,
`_populate_template`, the two resolver sites in `create_new_local_database`,
`validate_local_db_version`, and the `launch_local_database_server` fallback.
After `ed2b28221` removed the formatting churn, these are the only hunks in the
file — all imports are relative and consistent.

## 3a. Imports (final)

```50:56:src/ansys/dynamicreporting/core/utils/report_remote_server.py
from .. import common_utils
from ..adr_utils import build_query_url
from ..compatibility import DEFAULT_ANSYS_INSTALL_VERSION
from ..constants import JSON_ATTR_KEYS
from ..exceptions import ADRException, InvalidAnsysPath
from . import exceptions, filelock, report_objects, report_utils
```

- `50 →` import the `common_utils` **module** (relative) so the file can call
  `common_utils.resolve_install_info(...)`, `common_utils.resolve_install_paths(...)`
  and `common_utils.populate_template(...)`.
- `52 →` import the derived default version used by `validate_local_db_version`
  and as the `run_nexus_utility` fallback version.
- `54 →` `InvalidAnsysPath` is now imported so `run_nexus_utility` can catch it and
  convert it back to the historical `OSError` failure mode (see 3b).
- `51, 53, 55-56 →` pre-existing relative imports, unchanged.

(During the review loop this block was changed from a mix of absolute imports plus
a duplicate `common_utils` import to the single relative style shown here.)

## 3b. `run_nexus_utility` — resolve when args are missing, preserve the `OSError` contract

```104:139:src/ansys/dynamicreporting/core/utils/report_remote_server.py
    if exec_basis is None or not ansys_version:
        # Resolve the install dir/version without failing hard.  An explicit but
        # invalid exec_basis makes resolve_install_info raise InvalidAnsysPath, but
        # this launcher path must preserve its historical "no local install ->
        # OSError" contract (callers such as export_report_as_pdf depend on it).
        # On any resolution failure, keep whatever the caller supplied, default the
        # version, and let subprocess.call raise OSError below.
        try:
            resolution = common_utils.resolve_install_info(
                ansys_installation=exec_basis, ansys_version=ansys_version
            )
            if exec_basis is None:
                exec_basis = resolution.install_dir
            if not ansys_version:
                ansys_version = resolution.version
        except InvalidAnsysPath:
            if not ansys_version:
                ansys_version = int(DEFAULT_ANSYS_INSTALL_VERSION)
    report_ver = str(ansys_version)
    # run any DB migrations using Python 3...
    app_file = "cpython" + report_ver
    if exec_basis is None:
        # No installation could be located.  Use the bare launcher name so that
        # subprocess.call raises OSError instead of building a bogus path.
        rptdir = None
        nexus_utility = "nexus_utility.py"
        app = app_file
    else:
        rptdir = os.path.join(exec_basis, "nexus" + report_ver, "django")
        nexus_utility = os.path.join(exec_basis, "nexus" + report_ver, "nexus_utility.py")
        app = os.path.join(exec_basis, "bin", app_file)
        if is_windows:
            app += ".bat"
        # try the absolute name and if failing, assume it is in the PATH
        if not os.path.exists(app):
            app = app_file
```

- `104 →` only do resolution work if the install root **or** the version is
  missing. If the caller supplied both, this whole block is skipped (the explicit
  fast path is preserved).
- `111-114 →` call **`resolve_install_info`** (the *non-raising* discovery resolver,
  not `resolve_install_paths`) with whatever the caller gave. It returns
  `install_dir=None` when nothing is found instead of raising.
- `115-116 →` if no install root was given, adopt the resolved one (may be `None`).
- `117-118 →` if no version was given, adopt the resolved one (always a real
  integer — defaults to `271` when nothing is found).
- `119-121 →` **the crucial backward-compat guard.** `resolve_install_info` still
  raises `InvalidAnsysPath` if an *explicit but invalid* `exec_basis` is passed
  (its explicit-path validation). Catch it here and just default the version, so
  the launcher invocation below still fails as `OSError` rather than surfacing
  `InvalidAnsysPath`. Net effect: this function **never** raises `InvalidAnsysPath`
  for any input combination — matching `main`.
- `122 →` there is now always a version string; the old `ceiversion_nexus_suffix()`
  branch is gone.
- `124 →` the launcher's Python executable base name, e.g. `cpython271`.
- `125-130 →` **no-install branch**: when the install root could not be located,
  do **not** build install-relative paths. Use the bare launcher name (`cpython271`)
  and `cwd=None`, so `subprocess.call` fails with `FileNotFoundError` (a subclass of
  `OSError`). This preserves the long-standing public contract that
  `export_report_as_pdf` raises `OSError` when there is no local installation.
- `131-139 →` **install branch**: when a root exists, build the Django dir,
  `nexus_utility.py` path, and the absolute `cpython###` launcher; on Windows add
  `.bat`; if the absolute launcher is not present, fall back to the bare name (in
  PATH). This matches the original per-install logic.

**REMOVED** (what this replaced):

```python
if ansys_version:
    report_ver = str(ansys_version)
else:
    report_ver = report_utils.ceiversion_nexus_suffix()
if exec_basis is None:
    exec_basis = report_utils.enve_home()
```

> Review-loop note: the very first refresh of this file routed this function
> through `resolve_install_paths` (which raises `InvalidAnsysPath`). That broke the
> `OSError` contract exercised by `test_export_pdf` / `test_export_pdf_with_filter`
> and was corrected to the non-raising `resolve_install_info` + bare-launcher
> fallback shown above. See `REVIEW.md` finding **B2**.

## 3c. `_populate_template` now calls via the module

```1336:1339:src/ansys/dynamicreporting/core/utils/report_remote_server.py
    def _populate_template(self, id_str, attr, parent_template, logger=None):
        return common_utils.populate_template(
            id_str, attr, parent_template, self.create_template, logger
        )
```

- `1337 →` the sole `populate_template` call, now qualified as
  `common_utils.populate_template` (because the direct `from ..common_utils import
  populate_template` was removed in favor of the single module import). Verified:
  no other bare `populate_template` reference remains, so no `NameError`. The call
  wraps across lines only because the qualified name pushes it past 100 columns.

## 3d. `create_new_local_database` — resolve `srcdir`

```1466:1471:src/ansys/dynamicreporting/core/utils/report_remote_server.py
            if exec_basis and ansys_version:
                srcdir = os.path.join(exec_basis, f"nexus{int(ansys_version)}", "django")
            else:
                srcdir = common_utils.resolve_install_paths(
                    ansys_installation=exec_basis, ansys_version=ansys_version
                ).django_dir
```

- `1466-1467 →` if the caller supplied both install root and version, build the
  Django dir directly (fast path, no filesystem validation) — same shape as before.
- `1468-1471 →` otherwise, ask the resolver and take its validated `.django_dir`.
  This replaced the old `enve_home() + ceiversion_nexus_suffix()` construction. Here
  `resolve_install_paths` may raise `InvalidAnsysPath`, but that is fine: this code
  runs inside the big `try` in `create_new_local_database`, whose broad
  `except Exception` wraps it in `DBCreationFailedError` (or returns `False`).

## 3e. `create_new_local_database` — resolve `report_ver`

```1528:1533:src/ansys/dynamicreporting/core/utils/report_remote_server.py
            if ansys_version:
                report_ver = int(ansys_version)
            else:
                report_ver = common_utils.resolve_install_info(
                    ansys_installation=exec_basis, ansys_version=ansys_version
                ).version
```

- `1528-1529 →` if the caller gave a version, use it.
- `1530-1533 →` otherwise take the version from `resolve_install_info` (note:
  `resolve_install_info`, **not** `resolve_install_paths` — only the numeric version
  is needed here, and `resolve_install_info` returns a version even when no
  directory validated). Replaced `int(ceiversion_nexus_suffix())`.
- `report_ver` is then used only to decide whether to URL-encode the DB path
  (`if report_ver > 240`, line 1534), so a default like `271` behaves correctly.

## 3f. `validate_local_db_version` — default ceiling comment

```1645:1648:src/ansys/dynamicreporting/core/utils/report_remote_server.py
    if version_min is None:
        version_min = -1.0
    if version_max is None:
        version_max = float(DEFAULT_ANSYS_INSTALL_VERSION) / 10.0  # 271 -> 27.1
```

- `1645-1646 →` unchanged: default minimum accepts any low version.
- `1647-1648 →` when no maximum is passed, the ceiling is
  `float(DEFAULT_ANSYS_INSTALL_VERSION) / 10.0` = `271 / 10 = 27.1`. Previously this
  read the **installed** product version via `ceiversion_nexus_suffix()`. The
  comment now correctly reads `# 271 -> 27.1` (it wrongly said `# 201 -> 20.1`
  before the review-loop fix).

**Behavioral note:** identical for the bundled line and older databases; only a
hypothetical newer-than-default DB would newly be rejected. This is the intended
consequence of removing `ceiversion`.

## 3g. `launch_local_database_server` — resolve the launcher executable (preserve `raise_exception` contract)

```1950:1966:src/ansys/dynamicreporting/core/utils/report_remote_server.py
    if exec_basis:
        exename = os.path.join(exec_basis, "bin", "nexus_launcher" + str(ansys_version))
    else:
        # Use the non-raising resolver so a missing installation flows into the
        # launch failure handling below (ServerLaunchError when raise_exception,
        # otherwise return False) instead of raising InvalidAnsysPath out of this
        # function -- which would bypass the raise_exception contract and skip
        # releasing the acquired file lock.
        resolution = common_utils.resolve_install_info()
        if resolution.install_dir is None:
            # No install located: use the bare launcher name so the subprocess
            # launch below fails and is handled like any other launch error.
            exename = f"nexus_launcher{resolution.version}"
        else:
            exename = os.path.join(
                resolution.install_dir, "bin", f"nexus_launcher{resolution.version}"
            )
```

- `1950-1951 →` if the caller supplied an install root, build the launcher path
  from it (unchanged).
- `1952-1958 →` otherwise use the **non-raising** `resolve_install_info()` (not
  `resolve_install_paths()`). This is the fix for finding **B3**: the resolver call
  sits *outside* the `subprocess.Popen` try/except further down, so a raising call
  here would (a) throw the undocumented `InvalidAnsysPath`, (b) do so even when the
  caller passed `raise_exception=False` (the function is documented to *return
  `False`* on failure), and (c) skip releasing the file lock acquired earlier.
- `1959-1962 →` if no install is found, use the bare launcher name so the
  `subprocess.Popen` below fails and is caught by the existing launch error
  handler → `ServerLaunchError` (when `raise_exception=True`) or `return False`.
- `1963-1966 →` if an install is found, build the launcher path from its
  directory + version, matching the old `enve_home() + ceiversion_nexus_suffix()`
  construction.

**Note:** the fallback (`resolve_install_info()`) is called with no arguments, so a
caller-provided `ansys_version` is not used to *pick* the fallback install. This
matches the previous behavior (the old `enve_home()` branch also ignored it), so it
is not a regression; it remains a minor pre-existing inconsistency (see `REVIEW.md`
S-N5).

---

# File 4 — `report_utils.py` (remove the `ceiversion` shim)

## 4a. REMOVED — the optional `ceiversion` import

This block (previously between the `enve` and `numpy` imports) was **deleted**:

```python
# Some CEI runtimes register ``ceiversion`` as a side effect of importing
# ``enve``, so load ``enve`` first and then treat ``ceiversion`` as optional.
try:
    import ceiversion
except (ImportError, SystemError):
    ceiversion = None
```

- The client no longer imports `ceiversion` at all.

## 4b. REMOVED — the three suffix helpers

These three module-level functions were **deleted** (repo-wide grep confirms no
remaining callers):

```python
def ceiversion_nexus_suffix():
    ...
def ceiversion_apex_suffix():
    ...
def ceiversion_ensight_suffix():
    ...
```

- They returned Nexus/Apex/EnSight version suffixes from `ceiversion` (or a
  layout-based guess). All install/version resolution now goes through
  `common_utils.resolve_install_paths` / `resolve_install_info` instead.

## 4c. Updated module docstring (final)

```55:57:src/ansys/dynamicreporting/core/utils/report_utils.py
"""@package report_utils
Methods that serve as a shim to the enve module that may not be present
"""
```

- `56 →` now says just "the enve module" (previously "the enve and ceiversion
  modules"), matching the removal.

---

# File 5 — `geofile_processing.py` (tolerate the product setting rename)

This module converts 3D geometry files for reports. In **serverless mode** the
client loads the installed product's `ceireports.settings_serverless`, so
`django.conf.settings` exposes whatever settings that product build defines. The
product renamed the Django setting `CEI_APEX_SUFFIX` to `ADR_VERSION`; this change
reads the new name and falls back to the old one.

## 5a. Context: where `settings` comes from

```37:37:src/ansys/dynamicreporting/core/utils/geofile_processing.py
from django.conf import settings
```

- `37 →` `settings` is Django's global settings object. In serverless mode it is
  populated from the installed product, so which attributes exist depends on the
  product build the client runs against.

## 5b. Read `ADR_VERSION`, fall back to `CEI_APEX_SUFFIX`

```131:135:src/ansys/dynamicreporting/core/utils/geofile_processing.py
    if csf_ext.lower() != ".avz":  # pragma: no cover
        # convert the udrw file into a .avz file using the cei_apexXXX_udrw2avz command
        # Accept either ADR_VERSION (current) or CEI_APEX_SUFFIX (pre-rename install).
        version = getattr(settings, "ADR_VERSION", None) or getattr(settings, "CEI_APEX_SUFFIX", "")
        app = f"cei_apex{version}_udrw2avz"
```

- `131 →` only the non-AVZ branch needs the conversion tool. It is marked
  `# pragma: no cover` because exercising it requires the real product tool, so
  these lines are excluded from coverage (no unit test is expected — see
  `REVIEW.md` Test Review).
- `132 →` unchanged comment naming the `cei_apexXXX_udrw2avz` conversion tool.
- `133 →` new comment stating the intent: accept either setting name.
- `134 →` **the fix.** Read `ADR_VERSION` first; if it is missing or falsy, fall
  back to `CEI_APEX_SUFFIX`; if both are absent, default to `""`. Because the
  product renamed the setting, the old direct read `settings.CEI_APEX_SUFFIX` raised
  `AttributeError` against a post-rename install. `getattr(obj, name, default)`
  returns `default` instead of raising when the attribute is absent, so this works
  against both the current and the previous product build, in any merge/release order.
- `135 →` build the tool name, e.g. `cei_apex271_udrw2avz` — unchanged shape, now
  fed by the resolved `version`.

**REMOVED** (what line 134-135 replaced):

```python
app = f"cei_apex{settings.CEI_APEX_SUFFIX}_udrw2avz"
```

**Why it's safe:** the only behavior change is *which* setting name is read and
tolerating its absence. When `ADR_VERSION` is present its value matches the old
`CEI_APEX_SUFFIX` value, so the built tool name is identical. No client-facing API
changed.

---

# File 6 — `doc/source/index.rst` (document derived constants)

```109:118:doc/source/index.rst
- The install-facing default search order is independent from the public
  compatibility contract.
- ``DEFAULT_ANSYS_INSTALL_RELEASE`` is the single hand-maintained
  install-default policy constant. ``DEFAULT_ANSYS_INSTALL_VERSION`` and
  ``AUTO_DETECT_INSTALL_VERSIONS`` are derived from it, while the client-major
  compatibility window remains unchanged.
- Implicit install discovery probes the default install line first, then the
  previous annual line when the default line is unavailable.
- Older layouts remain available when you request them explicitly, but they
  are not part of the implicit default search path.
```

- `109-110 →` unchanged: install search is separate from the public compatibility
  contract.
- `111-114 →` new text stating `DEFAULT_ANSYS_INSTALL_RELEASE` is the one
  hand-maintained constant and the other two are derived — matches File 1.
- `115-116 →` replaces old wording; states "default install line first, then the
  previous annual line", matching `AUTO_DETECT_INSTALL_VERSIONS == ('271', '261')`.
- `117-118 →` unchanged note that older layouts require explicit opt-in.

---

# File 7 — `CONTRIBUTING.md` (forward-porting note)

```52:55:CONTRIBUTING.md
- `src/ansys/dynamicreporting/core/compatibility.py`:
  `DEFAULT_ANSYS_INSTALL_RELEASE`; `DEFAULT_ANSYS_INSTALL_VERSION` and
  `AUTO_DETECT_INSTALL_VERSIONS` are derived from it and should be rechecked
  after changing the release default
```

- `52-55 →` the forward-porting checklist now clarifies that only
  `DEFAULT_ANSYS_INSTALL_RELEASE` is hand-maintained and the other two are derived
  (previously it listed all three as if independently maintained). Consistent with
  `index.rst`.

---

# File 8 — `tests/test_report_remote_server.py`

```158:160:tests/test_report_remote_server.py
    except DBCreationFailedError as e:
        succ = "The creation of a new, local database failed" in str(e)
    assert succ
```

- `158 →` the test catches the expected `DBCreationFailedError`.
- `159 →` asserts the **outer wrapper** message. Previously it asserted the inner
  migration message (`"Unable to generate a new database by migration"`). The new
  code can now fail via `InvalidAnsysPath` (from the resolver) *or* the migration
  error, so the test targets the stable wrapper text present in both cases.
- `160 →` pass if the substring was found.

Reviewer note: this makes the assertion close to a type check on
`DBCreationFailedError`; acceptable as a contract test (see `REVIEW.md` Test Review).

## 8b. New regression tests for the launcher failure contracts (B2/B3)

Three unit tests were **added** to lock the backward-compatible failure modes.

**Design principle (important):** the functions under test run their *real* code. The
only stub that changes behavior is `resolve_install_info`, and it is stubbed *only* to
force the "no local install" case deterministically (this dev/CI box may otherwise have
a real install). The asserted outcomes — `OSError`, `ServerLaunchError`, and `False` —
are produced by the **real** subprocess launch failing on a bare launcher name that is
not on `PATH`. No `subprocess` stub injects the asserted error, so the tests cannot
pass vacuously.

First, two small helper stubs:

```767:778:tests/test_report_remote_server.py
def _no_local_install(*args, **kwargs):
    # Simulate "no local ADR installation found": install_dir is None. Version
    # defaults to the client default so no version literal is hardcoded here.
    return common_utils.InstallResolution(
        install_dir=None, version=int(DEFAULT_ANSYS_INSTALL_VERSION)
    )


def _raise_no_running_server(self, *args, **kwargs):
    # Make the "is a server already running?" probe conclude "no" so the launch
    # proceeds to the real launcher step without a network call.
    raise ConnectionError("no server running")
```

- `767-772 →` `_no_local_install` returns an `InstallResolution` with
  `install_dir=None` (the "nothing found" signal) and the client-default version
  (no hardcoded literal). Used to replace `resolve_install_info` so the no-install
  path is deterministic regardless of the machine.
- `775-778 →` `_raise_no_running_server` replaces `Server.validate` so the
  "is a server already on this port?" probe concludes "no" without a real network
  call, letting the launch proceed to the real launcher step.

```781:792:tests/test_report_remote_server.py
@pytest.mark.ado_test
def test_run_nexus_utility_no_install_raises_oserror(monkeypatch) -> None:
    # With no install, run_nexus_utility builds a bare launcher name ("cpython271")
    # and runs it via subprocess.call. That name is not on PATH, so the real
    # subprocess.call raises FileNotFoundError (an OSError). Before the fix the
    # function raised InvalidAnsysPath at the resolver step -- never reaching
    # subprocess -- which broke export_report_as_pdf's "no local install -> OSError"
    # contract. Only resolve_install_info is stubbed, and only to force the
    # no-install case on machines that may have a real install.
    monkeypatch.setattr(common_utils, "resolve_install_info", _no_local_install)
    with pytest.raises(OSError):
        r.run_nexus_utility(["report_save_pdf", "http://127.0.0.1:0", "out.pdf"])
```

- `790 →` force "no install found" (the only behavior-changing stub).
- `791-792 →` call `run_nexus_utility` and assert it raises `OSError`. With no install
  the function builds the bare command `["cpython271", "nexus_utility.py", ...]` and
  calls the **real** `subprocess.call`, which raises `FileNotFoundError` (an `OSError`)
  because `cpython271` is not on `PATH`. Since `InvalidAnsysPath` is **not** an
  `OSError`, the pre-fix behavior is not caught here — this pins the B2 contract.

```795:812:tests/test_report_remote_server.py
@pytest.mark.ado_test
def test_launch_no_install_returns_false(monkeypatch, tmp_path) -> None:
    # No install + raise_exception=False: launch builds a bare launcher name whose
    # real subprocess.Popen fails (not on PATH); the existing except handler returns
    # False (its documented contract) rather than raising InvalidAnsysPath.
    monkeypatch.setattr(common_utils, "resolve_install_info", _no_local_install)
    # Stub only enough to reach the real launcher step: skip the DB-layout check and
    # the "already running?" probe. The launch failure itself is real.
    monkeypatch.setattr(r, "validate_local_db", lambda *a, **k: True)
    monkeypatch.setattr(r.Server, "validate", _raise_no_running_server)
    result = r.launch_local_database_server(
        parent=None,
        directory=str(tmp_path),
        port=8000 + randint(0, 3999),
        raise_exception=False,
        verbose=False,
    )
    assert result is False
```

- `800 →` force "no install found" (the only behavior-changing stub).
- `803 →` bypass DB-layout validation (return `True`) so the outcome comes from the
  launcher step, not an unrelated DB check that would also return `False`.
- `804 →` make the "already running?" probe conclude "no" so the launch proceeds.
- `805-811 →` call `launch_local_database_server` with a temp directory, a random
  port, and `raise_exception=False`. Launch builds the bare `nexus_launcher271`
  command and the **real** `subprocess.Popen` fails (not on `PATH`); the existing
  `except` handler releases the lock and returns `False`.
- `812 →` assert it returns `False` (its documented failure contract). The pre-fix
  code raised `InvalidAnsysPath` here, so this assertion would not be reached.

```815:829:tests/test_report_remote_server.py
@pytest.mark.ado_test
def test_launch_no_install_raises_server_launch_error(monkeypatch, tmp_path) -> None:
    # Same no-install scenario with raise_exception=True: the real launch failure
    # surfaces as the documented ServerLaunchError, never InvalidAnsysPath.
    monkeypatch.setattr(common_utils, "resolve_install_info", _no_local_install)
    monkeypatch.setattr(r, "validate_local_db", lambda *a, **k: True)
    monkeypatch.setattr(r.Server, "validate", _raise_no_running_server)
    with pytest.raises(e.ServerLaunchError):
        r.launch_local_database_server(
            parent=None,
            directory=str(tmp_path),
            port=8000 + randint(0, 3999),
            raise_exception=True,
            verbose=False,
        )
```

- `819-821 →` same three stubs as the previous test (force no-install; reach the
  launcher step).
- `822-829 →` with `raise_exception=True`, assert the **real** launch failure surfaces
  as the documented `ServerLaunchError` (a `RuntimeError`), **not** `InvalidAnsysPath`.

**Why these are provably meaningful (mutation-tested):** `InvalidAnsysPath` subclasses
`ADRException` (→ `Exception`), so it is neither an `OSError` nor a `RuntimeError`. To
confirm the tests are not vacuous, the fix was temporarily reverted in both functions
(swapping the non-raising `resolve_install_info` back to the strict
`resolve_install_paths`). With the fix reverted, **all three tests fail** —
`test_run_nexus…` and `test_launch…returns_false` surface `InvalidAnsysPath`, and
`test_launch…raises_server_launch_error` fails in 0.06s with a raw `InvalidAnsysPath`
escaping instead of `ServerLaunchError`. Restoring the fix returns all three to green
(~0.07s). This proves the assertions exercise the real launcher code paths rather than
a stubbed error.

> **Test-isolation note.** `launch_local_database_server` acquires a machine-global
> lock file (`%LOCALAPPDATA%/.nexus_api.lock`, or `~/.nexus_api.lock`). These tests do
> not mock it, matching the existing launch tests in this file; under the fixed code the
> lock is always released on the failure path, so the tests stay fast and isolated. (A
> leaked lock is in fact one of the harms the B3 fix prevents — observed directly during
> mutation testing, where the reverted code leaked the lock and deadlocked the next test.)

---

# File 9 — `tests/test_report_utils.py`

Three tests were **removed**: `test_ceiversion_nexus_suffix`,
`test_ceiversion_apex_suffix`, `test_ceiversion_ensight_suffix`. Each called one of
the deleted `ceiversion_*_suffix()` helpers, so they must go — keeping them would
raise `AttributeError`. Correct, required cleanup.

---

# File 10 — `uv.lock` (mandated dependency refresh)

Commit `599798156` regenerated `uv.lock` via `uv sync --upgrade --all-extras` and
`uv lock --upgrade`, as `AGENTS.md` requires after every commit so CI `Security
Scan` stays green. This is a broad transitive refresh (183 packages); it does not
touch `pyproject.toml`. Verified consistent: `uv lock --locked` exits 0. Reviewers
should confirm the PR's CI matrix stays green.

---

# Summary for a first-time reviewer

1. **Install resolution**: the launcher/DB code paths now resolve the install
   through the `common_utils` resolvers instead of `enve_home()` +
   `ceiversion_*_suffix()`. DB creation uses the validating `resolve_install_paths`
   (raises the repo's `InvalidAnsysPath` on failure); the two launcher paths
   (`run_nexus_utility`, `launch_local_database_server`) use the **non-raising**
   `resolve_install_info`, so a missing install still fails as `OSError` /
   `ServerLaunchError` / `False` (findings B2/B3). The client no longer depends on
   `ceiversion`, and the install-default constants derive from one release string
   (values unchanged: `271`, `('271', '261')`).
2. **Serverless geo fix**: `rebuild_3d_geometry` reads the renamed `ADR_VERSION`
   Django setting with a `CEI_APEX_SUFFIX` fallback, so the client works against
   both the current and previous product installs.
3. **No public API break**: constant names/values are identical; imports resolve;
   the smoke test passes.
4. **Errors are repo-native** (`InvalidAnsysPath`), never raw library exceptions,
   and the launcher paths preserve their historical `OSError` / `ServerLaunchError`
   / `return False` failure modes.
5. **Two optional, deferred items** remain for your decision (a focused test for
   the new resolver; optional `ansys_version` symmetry in one fallback) — see
   `REVIEW.md` Suggestions. Neither blocks merge.
