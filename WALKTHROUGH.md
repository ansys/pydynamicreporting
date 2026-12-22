# Code Walkthrough: `codex/adr-metadata-site-packages`

**Commit:** `fix: expose bundled adr_metadata for serverless`
**Purpose:** Make the product-bundled `adr_metadata` Python package importable when running ADR in serverless mode, by appending the correct `site-packages` path to `sys.path` during setup.

This document walks through every changed line in the branch, explaining what it does and why, for a reader with no prior context.

---

## Background

When Ansys Dynamic Reporting (ADR) runs in "serverless" mode, it needs to import Python modules from the Ansys product installation. One such module is `adr_metadata`, which provides metadata about the ADR installation. This module lives inside the product's bundled Python `site-packages` directory — a location that is NOT on the default Python `sys.path`.

Previously, the serverless `setup()` method added the Nexus Django directory to `sys.path` but did not add the path containing `adr_metadata`. If `adr_metadata` was not installed in the user's own Python environment, any product code that does a bare `from adr_metadata import adr_version` would fail with `ModuleNotFoundError`.

> Private product investigation omitted from the public backup.

### What the Fix Does

This fix detects whether `adr_metadata` is importable, and if not, searches the product installation for its bundled copy and adds the containing `site-packages` to `sys.path`. It runs during `setup()`, before any rendering can occur.

---

## File 1: `src/ansys/dynamicreporting/core/serverless/adr.py`

### Change 1: New import (line 46)

```python
import importlib.util
```

**What it does:** Imports the `importlib.util` module from the Python standard library.

**Why:** The `importlib.util.find_spec()` function is used later to check whether `adr_metadata` is already importable (i.e., available on `sys.path` or installed in the environment) without actually importing it. This is the Python-documented recommended way to check module availability without side effects.

**Context:** The existing imports in this file already include `sys`, `platform`, and `pathlib.Path`, all of which are used by the new code. `importlib.util` is the only new import.

---

### Change 2: New method `_iter_product_python_site_packages` (lines 502-518)

```python
    def _iter_product_python_site_packages(self) -> Iterable[Path]:
```

**What it does:** Declares a new instance method on the `ADR` class. The return type annotation `Iterable[Path]` indicates this is a generator that yields `Path` objects. The `Iterable` type is already imported at the top of the file (line 56: `from collections.abc import Iterable`).

**Why:** This method encapsulates the logic for finding product-bundled Python `site-packages` directories. It is separate from the "should we add it?" logic for clean separation of concerns.

```python
        """Yield product-bundled Python ``site-packages`` paths for this install."""
```

**What it does:** NumPy-style docstring describing the method's purpose.

```python
        machine_root = self._ansys_installation / f"apex{self._ansys_version}" / "machines"
```

**What it does:** Constructs the path to the product's machine-specific directory. `self._ansys_installation` is the root of the Ansys installation (e.g., `C:\Program Files\ANSYS Inc\v271\ADR`). `self._ansys_version` is an integer like `271`. The `/` operator on `Path` objects joins path components.

**Why:** Ansys products organize platform-specific binaries under `apex<version>/machines/`. For example: `<install>/apex271/machines/win64/` or `<install>/apex271/machines/linux_2.6_64/`. This is the same layout pattern used elsewhere in `setup()` for `enve` paths (lines 596-624) and in `pdf_renderer.py` for Playwright browser binaries.

**Result example:** `Path("C:/Program Files/ANSYS Inc/v271/ADR/apex271/machines")`

```python
        machine_name = "win64" if platform.system().lower().startswith("win") else "linux_2.6_64"
```

**What it does:** Determines the platform-specific subdirectory name. `platform.system()` returns `"Windows"` on Windows, `"Linux"` on Linux, `"Darwin"` on macOS. The `.lower().startswith("win")` check matches only Windows. Everything else (Linux, macOS) gets `"linux_2.6_64"`.

**Why:** The Ansys product layout uses `win64` for Windows and `linux_2.6_64` for Linux. The name `linux_2.6_64` is a legacy naming convention from the Ansys product build system — it does not imply a Linux kernel 2.6 requirement.

**Note:** macOS falls into the `else` branch and uses `"linux_2.6_64"`. This is consistent with the existing codebase, where macOS is not a primary supported platform for this product.

```python
        machine_dir = machine_root / machine_name
```

**What it does:** Combines the machine root with the platform-specific name.

**Result example:** `Path("C:/Program Files/ANSYS Inc/v271/ADR/apex271/machines/win64")`

```python
        if not machine_dir.is_dir():
            return
```

**What it does:** If the machine directory doesn't exist on disk, the generator yields nothing and returns. A bare `return` in a generator is equivalent to `raise StopIteration` — it simply means "there are no items to yield."

**Why:** If the Ansys installation doesn't have a machine-specific directory for this platform (e.g., a Docker image that only has Linux binaries), there are no `site-packages` to find. This is a guard clause that makes the method a no-op in this case.

```python
        for python_root in sorted(machine_dir.glob("Python-*")):
```

**What it does:** Lists all directories matching the glob pattern `Python-*` inside the machine directory, and iterates over them in sorted order.

**Why:** The product may bundle one or more Python installations, named like `Python-3.13.11`, `Python-3.12.8`, etc. The `sorted()` call ensures deterministic iteration order — `Path.glob()` does not guarantee any particular order across platforms or filesystems. Sorted order means the method will prefer lower-versioned Python directories first (alphabetical sort), though in practice there is typically only one.

**Example matches:** `Python-3.13.11`, `Python-3.12.8`

```python
            candidates = [python_root / "Lib" / "site-packages"]
```

**What it does:** Creates a list starting with the Windows-style `site-packages` path. On Windows, CPython installs packages under `Lib/site-packages` (uppercase `L`).

**Why:** This is the standard CPython layout on Windows. Even when running on Linux, this path is harmless to probe — it simply won't exist.

```python
            lib_dir = python_root / "lib"
```

**What it does:** Constructs the path to the lowercase `lib` directory.

```python
            if lib_dir.is_dir():
```

**What it does:** Checks if the lowercase `lib` directory exists.

**Why:** On Linux, CPython uses a different layout: `lib/python3.13/site-packages` (lowercase `lib`, versioned subdirectory). We only glob inside `lib/` if it exists to avoid unnecessary I/O.

```python
                candidates.extend(sorted(lib_dir.glob("python*/site-packages")))
```

**What it does:** Finds all Linux-style `site-packages` directories inside `lib/`. The glob `python*/site-packages` matches paths like `python3.13/site-packages`, `python3.12/site-packages`, etc. Results are sorted for deterministic ordering. These are appended to the `candidates` list after the Windows-style path.

**Why:** On Linux, the `site-packages` directory is nested under a version-specific subdirectory (e.g., `lib/python3.13/site-packages`). The glob handles multiple possible Python versions within a single `Python-*` root directory.

```python
            for candidate in candidates:
                if candidate.is_dir():
                    yield candidate
```

**What it does:** For each candidate `site-packages` path, checks if it actually exists as a directory on disk. If it does, the generator yields it to the caller.

**Why:** Only existing directories are useful. The Windows-style path won't exist on Linux, and vice versa. The `yield` keyword makes this a generator — each call to `next()` on the resulting iterator produces one path at a time, which is memory-efficient and allows the caller to stop early.

---

### Change 3: New static method `_contains_adr_metadata` (lines 520-525)

```python
    @staticmethod
    def _contains_adr_metadata(site_packages: Path) -> bool:
```

**What it does:** Declares a static method (no `self` parameter) that takes a `Path` to a `site-packages` directory and returns `True` if it contains the `adr_metadata` module.

**Why `@staticmethod`:** This method does not need access to any instance state — it only inspects the filesystem at the given path. Making it a static method signals this clearly to readers.

```python
        """Return whether a ``site-packages`` directory exposes ``adr_metadata``."""
```

**What it does:** Docstring.

```python
        return (site_packages / "adr_metadata").is_dir() or (
            site_packages / "adr_metadata.py"
        ).is_file()
```

**What it does:** Checks two possible forms of the `adr_metadata` module:
1. **Package directory:** `site-packages/adr_metadata/` — a directory (which would typically contain `__init__.py`). Detected by `.is_dir()`.
2. **Single module file:** `site-packages/adr_metadata.py` — a standalone Python file. Detected by `.is_file()`.

Returns `True` if either form exists.

**Why:** Python modules can be distributed either as packages (directories with `__init__.py`) or as single `.py` files. The product could bundle `adr_metadata` in either form depending on the version. Checking both ensures compatibility with different packaging approaches.

**Why not just try to import it?** We don't want to import `adr_metadata` at this point — we just want to know if the `site-packages` directory is the right one to add to `sys.path`. Adding the wrong directory could pollute the import namespace.

---

### Change 4: New method `_ensure_product_adr_metadata_on_path` (lines 527-539)

```python
    def _ensure_product_adr_metadata_on_path(self) -> None:
```

**What it does:** Declares an instance method that returns nothing. This is the orchestrator that ties together the iterator and the predicate.

```python
        """Make product-bundled ``adr_metadata`` importable when ADR needs it."""
```

**What it does:** Docstring.

```python
        if importlib.util.find_spec("adr_metadata") is not None:
            return
```

**What it does:** Calls `importlib.util.find_spec("adr_metadata")` to check if the `adr_metadata` module is already importable in the current Python environment. If it IS importable (returns a non-None `ModuleSpec` object), the method returns immediately without doing anything.

**Why:** This is the most important guard. If `adr_metadata` is already available (installed via pip, already on `sys.path`, etc.), we should not modify `sys.path`. This makes the method a complete no-op in the common case where the user has `adr_metadata` installed. The `find_spec` function is the Python-documented way to check module availability without importing it (which could have side effects).

```python
        for site_packages in self._iter_product_python_site_packages():
```

**What it does:** Iterates over all product-bundled `site-packages` directories found by the iterator method.

```python
            if not self._contains_adr_metadata(site_packages):
                continue
```

**What it does:** Skips any `site-packages` directory that does not contain the `adr_metadata` module. The `continue` statement moves to the next iteration of the `for` loop.

**Why:** Not every product-bundled Python `site-packages` will have `adr_metadata`. We only want to add the one that does.

```python
            site_packages_path = str(site_packages)
```

**What it does:** Converts the `Path` object to a string. `sys.path` entries are strings, so we need the string form.

```python
            if site_packages_path not in sys.path:
                sys.path.append(site_packages_path)
```

**What it does:** Checks if the path is already in `sys.path` (to avoid duplicates), and if not, appends it to the end of `sys.path`.

**Why the duplicate check:** `sys.path` is a global list. If this method were somehow called twice (it shouldn't be, since `setup()` runs once, but defensive coding is good), we don't want duplicate entries. This check is O(n) on the length of `sys.path` but `sys.path` is typically small.

**Why `append` not `insert(0, ...)`:** Adding to the end of `sys.path` gives lower priority to the product-bundled path. If the user has their own version of `adr_metadata` installed, it will be found first (since it's earlier in `sys.path`). This is the correct behavior — user packages should take precedence over product-bundled ones.

```python
            return
```

**What it does:** Returns immediately after processing the first `site-packages` directory that contains `adr_metadata`.

**Why:** We only need one `site-packages` path on `sys.path` to make `adr_metadata` importable. Adding multiple would be unnecessary and could cause confusing import behavior if different versions exist in different locations. "First match wins" is the right strategy.

---

### Change 5: Call site in `setup()` (line 655)

```python
            sys.path.append(str(adr_path))
            self._ensure_product_adr_metadata_on_path()
            from ceireports import settings_serverless
```

**What it does:** Calls the new method immediately after adding the Nexus Django directory to `sys.path`, and immediately before importing `ceireports.settings_serverless`.

**Context (surrounding code):**
```python
        try:
            adr_path = (
                self._ansys_installation / f"nexus{self._ansys_version}" / "django"
            ).resolve(strict=True)
            sys.path.append(str(adr_path))        # Existing: add Django dir to sys.path
            self._ensure_product_adr_metadata_on_path()  # NEW: add adr_metadata site-packages
            from ceireports import settings_serverless    # Existing: import settings
        except (ImportError, OSError) as e:
            raise ImportError(f"Failed to import ADR from the Ansys installation: {e}")
```

**Why this location:** The `from ceireports import settings_serverless` import (or its dependencies) may need `adr_metadata` to be importable. By adding the `site-packages` path AFTER the Django directory (which provides `ceireports`) but BEFORE the import statement, we ensure both `ceireports` and `adr_metadata` are available when the import executes.

**Why inside the `try` block:** If `_ensure_product_adr_metadata_on_path` raises an unexpected exception, it will be caught by the `except (ImportError, OSError)` handler and wrapped in a clear error message. However, the method is designed to be fault-tolerant — it silently does nothing if the product directory doesn't exist.

---

## File 2: `tests/serverless/test_adr.py`

### Change 6: New import (line 23)

```python
import importlib.util
```

**What it does:** Imports `importlib.util` for use in the test helper `_mock_missing_adr_metadata`.

**Why:** The test needs to monkeypatch `importlib.util.find_spec` to simulate the case where `adr_metadata` is not importable. To do this, it needs a reference to the original `find_spec` function, which requires importing the module.

---

### Change 7: Test helper `_adr_with_installation` (lines 126-130)

```python
def _adr_with_installation(install_dir: Path) -> ADR:
```

**What it does:** Declares a test helper function (not a test itself — it doesn't start with `test_`). It takes a `Path` to a fake installation directory and returns an `ADR` instance.

```python
    adr = object.__new__(ADR)
```

**What it does:** Creates a new `ADR` instance by calling `object.__new__(ADR)`, which allocates memory for an `ADR` object but does **NOT** call `ADR.__init__()`.

**Why bypass `__init__`:** The `ADR.__init__()` constructor is extremely heavyweight — it resolves Ansys installations (potentially pulling Docker images), configures databases, creates directories, etc. For a unit test of `_ensure_product_adr_metadata_on_path`, we only need the two attributes that the method accesses: `_ansys_installation` and `_ansys_version`. Using `object.__new__` gives us a bare object that we can set up with just what we need.

**Why not use a mock?** `unittest.mock.Mock` could work, but using `object.__new__` gives us a real `ADR` instance, which means the method call goes through the actual method resolution order. This is closer to real behavior.

**Why not `ADR.__new__`?** `ADR.__new__` implements the singleton pattern and would interfere with the test isolation by potentially returning an existing instance.

```python
    adr._ansys_installation = install_dir
```

**What it does:** Sets the private `_ansys_installation` attribute to the fake installation directory path.

**Why:** `_iter_product_python_site_packages` accesses `self._ansys_installation` to build the `apex{version}/machines/` path.

```python
    adr._ansys_version = 271
```

**What it does:** Sets the private `_ansys_version` attribute to `271` (representing Ansys version 2025 R1, where `271` is the internal version number).

**Why:** `_iter_product_python_site_packages` accesses `self._ansys_version` to build the `apex271` path component.

```python
    return adr
```

**What it does:** Returns the minimally-configured `ADR` instance.

---

### Change 8: Test helper `_mock_missing_adr_metadata` (lines 133-141)

```python
def _mock_missing_adr_metadata(monkeypatch):
```

**What it does:** Declares a test helper that patches `importlib.util.find_spec` to simulate the case where `adr_metadata` is NOT installed in the environment.

**Why a separate helper:** Both test functions need this same setup. Extracting it avoids duplication.

```python
    original_find_spec = importlib.util.find_spec
```

**What it does:** Saves a reference to the real `find_spec` function before it gets patched.

**Why:** We want to fake `find_spec` only for `"adr_metadata"` — all other module lookups should use the real implementation. We need the original function reference to delegate to.

```python
    def fake_find_spec(name, *args, **kwargs):
```

**What it does:** Defines a replacement function with the same signature as `find_spec`. The `*args, **kwargs` capture any additional arguments that `find_spec` might receive (like `package` for relative imports).

```python
        if name == "adr_metadata":
            return None
```

**What it does:** If the caller is looking for `"adr_metadata"`, returns `None` — which `find_spec` normally returns when a module is NOT found. This simulates an environment where `adr_metadata` is not installed.

**Why:** In the test environment, `adr_metadata` might or might not be available depending on what's installed. We need to guarantee it's "missing" for the test to be meaningful.

```python
        return original_find_spec(name, *args, **kwargs)
```

**What it does:** For any other module name, delegates to the real `find_spec` implementation.

**Why:** We don't want to break imports of other modules. Only `adr_metadata` should appear missing.

```python
    monkeypatch.setattr(importlib.util, "find_spec", fake_find_spec)
```

**What it does:** Uses pytest's `monkeypatch` fixture to replace `importlib.util.find_spec` with our fake. `monkeypatch.setattr` automatically restores the original after the test function completes.

**Why `monkeypatch`:** This ensures cleanup. Without it, the fake would persist for the entire test session, potentially breaking other tests.

---

### Change 9: Test function `test_ensure_product_adr_metadata_adds_linux_site_packages` (lines 144-171)

```python
@pytest.mark.ado_test
```

**What it does:** Marks this test with the `ado_test` marker, indicating it's an ADR integration test. This marker is used by the CI system and test runner to categorize and selectively run tests.

```python
def test_ensure_product_adr_metadata_adds_linux_site_packages(tmp_path, monkeypatch):
```

**What it does:** Declares a test function. `tmp_path` is a pytest built-in fixture that provides a unique temporary directory (automatically cleaned up). `monkeypatch` is a pytest built-in fixture for safely patching.

**Test name:** Clearly describes what is being tested — on Linux, the method should add the `site-packages` path.

```python
    from ansys.dynamicreporting.core.serverless import adr as adr_module
```

**What it does:** Imports the `adr` module (not the `ADR` class) so we can monkeypatch module-level attributes like `adr_module.platform` and `adr_module.sys`.

**Why import the module?** When `adr.py` does `import platform`, it gets a reference to the `platform` module. When we do `monkeypatch.setattr(adr_module.platform, "system", ...)`, we're patching `platform.system` through the same module object that `adr.py` uses. This ensures the patch is visible to the code under test.

```python
    site_packages = (
        tmp_path
        / "ADR"
        / "apex271"
        / "machines"
        / "linux_2.6_64"
        / "Python-3.13.11"
        / "lib"
        / "python3.13"
        / "site-packages"
    )
```

**What it does:** Constructs the expected path to a Linux-style `site-packages` directory inside the temporary directory. The path components match what `_iter_product_python_site_packages` would look for:
- `ADR` — the installation root (matches `_adr_with_installation(tmp_path / "ADR")` below)
- `apex271` — matches `f"apex{self._ansys_version}"` with version `271`
- `machines` — literal path component
- `linux_2.6_64` — the Linux machine name
- `Python-3.13.11` — a Python root matching the `Python-*` glob
- `lib/python3.13/site-packages` — Linux-style `site-packages` layout

```python
    (site_packages / "adr_metadata").mkdir(parents=True)
```

**What it does:** Creates the entire directory tree including an `adr_metadata` subdirectory inside `site-packages`. `parents=True` creates all intermediate directories. After this call, the filesystem looks like:
```
<tmp_path>/ADR/apex271/machines/linux_2.6_64/Python-3.13.11/lib/python3.13/site-packages/adr_metadata/
```

**Why:** `_contains_adr_metadata` checks `(site_packages / "adr_metadata").is_dir()`. By creating this directory, we make the predicate return `True`.

```python
    monkeypatch.setattr(adr_module.platform, "system", lambda: "Linux")
```

**What it does:** Patches `platform.system()` (as seen by the `adr` module) to always return `"Linux"`.

**Why:** This ensures the code takes the `"linux_2.6_64"` branch regardless of what OS the tests actually run on (could be Windows CI).

```python
    monkeypatch.setattr(
        adr_module.sys,
        "path",
        [entry for entry in adr_module.sys.path if entry != str(site_packages)],
    )
```

**What it does:** Replaces `sys.path` (as seen by the `adr` module) with a filtered copy that does NOT contain the `site_packages` path. This is a list comprehension that keeps all existing entries except the one we're about to test for.

**Why:** We need to guarantee the path is NOT already in `sys.path` before calling the method. Otherwise, the duplicate check (`if site_packages_path not in sys.path`) would prevent the `append`, and the test wouldn't verify the intended behavior. `monkeypatch` restores the original `sys.path` after the test.

```python
    _mock_missing_adr_metadata(monkeypatch)
```

**What it does:** Calls the helper to make `importlib.util.find_spec("adr_metadata")` return `None`.

**Why:** The method has an early return when `adr_metadata` is already importable. We need to bypass that guard to test the path-searching logic.

```python
    adr = _adr_with_installation(tmp_path / "ADR")
```

**What it does:** Creates a minimal `ADR` instance with `_ansys_installation` pointing to our fake installation directory.

```python
    adr._ensure_product_adr_metadata_on_path()
```

**What it does:** Calls the method under test. Given the setup:
1. `find_spec("adr_metadata")` returns `None` → doesn't early-return
2. `_iter_product_python_site_packages()` finds `tmp_path/ADR/apex271/machines/linux_2.6_64/Python-3.13.11/lib/python3.13/site-packages/`
3. `_contains_adr_metadata()` returns `True` (the `adr_metadata` directory exists)
4. The path is not in `sys.path` → `sys.path.append()` is called

```python
    assert str(site_packages) in adr_module.sys.path
```

**What it does:** Asserts that the `site_packages` path (as a string) is now present in `sys.path`.

**Why this assertion:** This is a **behavioral** assertion — it checks the observable side-effect of the method (the path was added to `sys.path`), not an implementation detail. This is the correct way to test the method's contract: "when `adr_metadata` is missing and the product has it, add the path."

---

### Change 10: Test function `test_ensure_product_adr_metadata_skips_site_packages_without_module` (lines 174-201)

```python
@pytest.mark.ado_test
def test_ensure_product_adr_metadata_skips_site_packages_without_module(tmp_path, monkeypatch):
```

**What it does:** Declares the negative/guard test case. This test verifies that when a `site-packages` directory exists but does NOT contain `adr_metadata`, the method does NOT add it to `sys.path`.

```python
    from ansys.dynamicreporting.core.serverless import adr as adr_module
```

**What it does:** Same module import as the previous test.

```python
    site_packages = (
        tmp_path
        / "ADR"
        / "apex271"
        / "machines"
        / "linux_2.6_64"
        / "Python-3.13.11"
        / "lib"
        / "python3.13"
        / "site-packages"
    )
```

**What it does:** Same path structure as the previous test.

```python
    site_packages.mkdir(parents=True)
```

**What it does:** Creates the `site-packages` directory but does **NOT** create an `adr_metadata` subdirectory inside it.

**Critical difference from previous test:** The previous test did `(site_packages / "adr_metadata").mkdir(parents=True)`, which created both `site-packages/` and `site-packages/adr_metadata/`. This test only creates `site-packages/`. So `_contains_adr_metadata` will return `False` because neither `adr_metadata/` directory nor `adr_metadata.py` file exists.

```python
    monkeypatch.setattr(adr_module.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        adr_module.sys,
        "path",
        [entry for entry in adr_module.sys.path if entry != str(site_packages)],
    )
    _mock_missing_adr_metadata(monkeypatch)
```

**What it does:** Same setup as the previous test — patches platform to Linux, removes the path from `sys.path`, and makes `adr_metadata` appear unimportable.

```python
    adr = _adr_with_installation(tmp_path / "ADR")
    adr._ensure_product_adr_metadata_on_path()
```

**What it does:** Creates the minimal ADR instance and calls the method. This time:
1. `find_spec("adr_metadata")` returns `None` → doesn't early-return
2. `_iter_product_python_site_packages()` finds the `site-packages` directory
3. `_contains_adr_metadata()` returns `False` (no `adr_metadata` inside)
4. The `continue` statement skips this directory
5. No more directories to check → method returns without modifying `sys.path`

```python
    assert str(site_packages) not in adr_module.sys.path
```

**What it does:** Asserts that the `site_packages` path is NOT in `sys.path`. This confirms the guard logic works: the method correctly refuses to add a `site-packages` directory that doesn't contain `adr_metadata`.

**Why this is important:** Without this guard, the method could pollute `sys.path` with irrelevant directories, potentially causing import conflicts or performance degradation (every import checks every `sys.path` entry).

---

## Summary of All Changes

| Location | Type | Purpose |
|----------|------|---------|
| `adr.py` line 46 | Import | Add `importlib.util` for module availability checking |
| `adr.py` lines 502-518 | New method | `_iter_product_python_site_packages`: Find product Python `site-packages` dirs |
| `adr.py` lines 520-525 | New method | `_contains_adr_metadata`: Check if a dir has `adr_metadata` |
| `adr.py` lines 527-539 | New method | `_ensure_product_adr_metadata_on_path`: Orchestrate path addition |
| `adr.py` line 655 | Call site | Invoke the resolver before importing `ceireports.settings_serverless` |
| `test_adr.py` line 23 | Import | Add `importlib.util` for test mocking |
| `test_adr.py` lines 126-130 | Test helper | `_adr_with_installation`: Create minimal ADR for unit testing |
| `test_adr.py` lines 133-141 | Test helper | `_mock_missing_adr_metadata`: Fake module unavailability |
| `test_adr.py` lines 144-171 | Test | Verify path is added when `adr_metadata` package exists |
| `test_adr.py` lines 174-201 | Test | Verify path is NOT added when `adr_metadata` is absent |

## Data Flow

```
ADR.setup()
  |
  v
sys.path.append(nexus_django_path)          # existing: add Django dir
  |
  v
_ensure_product_adr_metadata_on_path()      # NEW
  |
  +-- importlib.util.find_spec("adr_metadata")
  |     |
  |     +-- Already importable? -> return (no-op)
  |     |
  |     +-- Not importable? -> continue below
  |
  +-- _iter_product_python_site_packages()
  |     |
  |     +-- Build: <install>/apex<ver>/machines/<platform>/
  |     +-- Glob: Python-*
  |     +-- For each: probe Lib/site-packages AND lib/python*/site-packages
  |     +-- Yield existing directories
  |
  +-- For each yielded site-packages:
        |
        +-- _contains_adr_metadata(site_packages)
        |     |
        |     +-- Check: adr_metadata/ directory exists?
        |     +-- Check: adr_metadata.py file exists?
        |
        +-- If contains adr_metadata and not already in sys.path:
              |
              +-- sys.path.append(site_packages_path)
              +-- return (first match wins)
  |
  v
from ceireports import settings_serverless  # existing: import now works
```
