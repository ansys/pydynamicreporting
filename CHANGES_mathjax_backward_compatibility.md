# Line-by-Line Change Guide: MathJax Backward Compatibility

**Branch**: `fix/mathjax_backward_compatibility`
**Purpose**: Add support for MathJax 2.x in offline HTML exports and improve
version detection so that both older and newer ADR installations produce working
offline reports with functional math rendering.

This document walks through every change in the branch, explaining the **what**,
**why**, and **how** for each modification. It is written for a beginner
programmer reviewing the code from scratch, without needing to look at the
source files.

---

## Table of Contents

1. [Background: What Problem Does This Solve?](#1-background-what-problem-does-this-solve)
2. [Architecture Overview](#2-architecture-overview)
3. [File 1: `html_export_constants.py` — Shared Constants](#3-file-1-html_export_constantspy--shared-constants)
4. [File 2: `html_export_mathjax.py` — HTML-Based Version Detection (NEW)](#4-file-2-html_export_mathjaxpy--html-based-version-detection-new)
5. [File 3: `html_exporter.py` — Serverless Export Path](#5-file-3-html_exporterpy--serverless-export-path)
6. [File 4: `report_download_html.py` — Server-Based Export Path](#6-file-4-report_download_htmlpy--server-based-export-path)
7. [File 5: `test_html_export_mathjax.py` — HTML Detection Tests (NEW)](#7-file-5-test_html_export_mathjaxpy--html-detection-tests-new)
8. [File 6: `test_download_html.py` — Server-Based Tests](#8-file-6-test_download_htmlpy--server-based-tests)
9. [File 7: `test_html_exporter.py` — Serverless Tests](#9-file-7-test_html_exporterpy--serverless-tests)
10. [Summary of All Changes](#10-summary-of-all-changes)

---

## 1. Background: What Problem Does This Solve?

### What is MathJax?

MathJax is a JavaScript library that renders mathematical notation in web
browsers. When you see nicely formatted equations in a web page (like LaTeX
formulas), MathJax is often responsible.

### What is ADR (Ansys Dynamic Reporting)?

ADR is a reporting system that generates web-based reports. These reports can
include math formulas rendered by MathJax. ADR can export these reports as
standalone HTML files that work offline (without a server).

### The Problem

- **MathJax 4.x** is the current version. Newer ADR installs ship it.
- **MathJax 2.x** is the legacy version. Older ADR installs still ship it.
- The two versions are **completely different** in file structure and loader
  filenames.
- The export code previously **only knew about MathJax 4.x files**. If someone
  ran an export on an older ADR install with MathJax 2.x, the export would:
  - Try to find 4.x files that don't exist, producing error messages
  - Create empty 4.x directory structures that serve no purpose
  - Miss the 2.x files entirely, leaving **math rendering broken** in the
    exported HTML

### The Solution (Three Layers)

1. **HTML-first detection**: Parse the rendered report HTML to find which
   MathJax loader (`tex-mml-chtml.js` for 4.x or `MathJax.js` for 2.x) the
   page actually references. This is the most reliable source of truth.
2. **Installation fallback**: If the HTML doesn't reveal a loader, probe the
   ADR installation for sentinel files (filesystem check for serverless, HTTP
   HEAD for server-based).
3. **Version-selective behavior**: Only copy/download files for the detected
   version; silently skip files for the other version. Only create the
   directory tree matching the detected version.

### Two Export Paths

The codebase has two separate code paths that do the same job:
- **Serverless** (`html_exporter.py`): Works with local files on disk. Used when
  the entire ADR database is available locally.
- **Server-based** (`report_download_html.py`): Downloads files from a running
  ADR server via HTTP. Used when connecting to a remote ADR service.

Both paths needed the same MathJax 2.x support and the same detection logic.

---

## 2. Architecture Overview

The detection follows a layered strategy in both export paths:

```
┌─────────────────────────────────────────────────────────┐
│  1. Parse rendered report HTML for <script src=...>     │ ← Best source
│     ├─ tex-mml-chtml.js found  →  version "4"          │
│     ├─ MathJax.js found        →  version "2"          │
│     └─ nothing found / conflicting  →  continue ↓      │
├─────────────────────────────────────────────────────────┤
│  2. Probe ADR installation for sentinel files           │ ← Fallback
│     ├─ Serverless: check filesystem                     │
│     └─ Server-based: HTTP HEAD request                  │
├─────────────────────────────────────────────────────────┤
│  3. Neither found  →  version "unknown"                 │ ← Best-effort
│     └─ Try both asset trees silently                    │
└─────────────────────────────────────────────────────────┘
```

The resolved version is **cached** per exporter instance so that directory
creation and file copying (which both need the same answer) do not repeat
the detection work.

---

## 3. File 1: `html_export_constants.py` — Shared Constants

**File**: `src/ansys/dynamicreporting/core/utils/html_export_constants.py`

This file centralizes asset lists shared between both export paths. On `main`,
it had a single `MATHJAX_FILES` list with only MathJax 4.x entries.

### 3.1 Split into `MATHJAX_4X_FILES` and `MATHJAX_2X_FILES`

**Before**: One flat list called `MATHJAX_FILES` with 32 entries (4.x only).

**After**: Two separate tuples plus a combined view.

`MATHJAX_4X_FILES` (lines 76–117) is a tuple of 32 strings listing every
MathJax 4.x file needed for offline export. Key entries include:

- `tex-mml-chtml.js`: The top-level loader for MathJax 4.x. This is the file
  the page's `<script>` tag references to start MathJax.
- `a11y/*.js`: Accessibility modules (screen reader support).
- `input/tex/extensions/*.js`: TeX/LaTeX input processing.
- `output/chtml.js`, `output/svg.js`: Output renderers.
- `sre/mathmaps/*.json`: Locale data for the Speech Rule Engine.

`MATHJAX_2X_FILES` (lines 121–146) is a tuple of 23 strings listing every
MathJax 2.x file. Key entries include:

- `MathJax.js`: The top-level loader for MathJax 2.x. Equivalent in role to
  `tex-mml-chtml.js` for 4.x.
- `jax/input/TeX/config.js`: Configures the TeX input processor.
- `extensions/tex2jax.js`: Scans HTML for TeX delimiters (`$...$`).
- `config/TeX-AMS-MML_SVG.js`: Combined configuration for TeX input + SVG
  output.
- `jax/output/SVG/jax.js`: The SVG rendering engine.
- `extensions/HelpDialog.js`: MathJax's help dialog.
- `images/MenuArrow-15.png`, `images/CloseX-31.png`: Context menu UI images.

**Why tuples instead of lists**: Tuples are immutable. Since these are
constants that should never be modified at runtime, tuples express that intent
and provide a minor safety guarantee.

### 3.2 `MATHJAX_FILES` — Combined Backward-Compatible View

```python
MATHJAX_FILES = [*MATHJAX_4X_FILES, *MATHJAX_2X_FILES]
```

This creates a plain list by unpacking both tuples. It exists for any existing
caller that needs a flat view of all MathJax assets. The `[*...]` syntax is
Python's "splat" or "unpacking" operator — it takes every element from each
tuple and puts them into a new list.

### 3.3 `MATHJAX_VERSION_SENTINELS`

```python
MATHJAX_VERSION_SENTINELS = (
    ("4", "tex-mml-chtml.js"),
    ("2", "MathJax.js"),
)
```

A tuple of `(version_string, filename)` pairs. A "sentinel file" is a file
whose presence uniquely identifies a version. This constant is used by:
- The HTML parser (to build a filename-to-version lookup)
- The serverless filesystem detector (to know which files to check)
- The server-based HTTP detector (to know which URLs to probe)

Having this in one place means if MathJax 5.x is ever supported, you only need
to add one entry here.

---

## 4. File 2: `html_export_mathjax.py` — HTML-Based Version Detection (NEW)

**File**: `src/ansys/dynamicreporting/core/utils/html_export_mathjax.py`
**This file is entirely new** (121 lines).

This module provides the primary detection strategy: parsing the rendered HTML
to find which MathJax loader the page actually references.

### 4.1 `_MATHJAX_SCRIPT_BASENAME_TO_VERSION` (lines 42–44)

```python
_MATHJAX_SCRIPT_BASENAME_TO_VERSION = {
    sentinel.lower(): version for version, sentinel in MATHJAX_VERSION_SENTINELS
}
```

This is a **dictionary comprehension**. It reads the sentinel tuples and
creates a dictionary mapping filenames to versions:

```python
{"tex-mml-chtml.js": "4", "mathjax.js": "2"}
```

The `.lower()` call makes matching case-insensitive. The leading underscore
(`_`) in the name indicates this is module-private — not intended for import
by other modules.

### 4.2 `_match_mathjax_script_src()` (lines 47–65)

```python
def _match_mathjax_script_src(script_src: str) -> str | None:
    script_path = urllib.parse.urlsplit(script_src).path
    script_basename = script_path.rsplit("/", 1)[-1].lower()
    return _MATHJAX_SCRIPT_BASENAME_TO_VERSION.get(script_basename)
```

**What it does**: Takes a single script `src` URL and returns the MathJax
version it implies, or `None` if it's not a MathJax loader.

**How it works step by step**:
1. `urllib.parse.urlsplit(script_src).path` extracts the path component from
   the URL. For example:
   - `"/static/website/scripts/mathjax/MathJax.js"` → same string
   - `"https://cdn.example.com/mathjax/tex-mml-chtml.js?v=4"` →
     `"/mathjax/tex-mml-chtml.js"` (strips scheme, host, and query)
2. `.rsplit("/", 1)[-1]` splits the path from the right at the last `/` and
   takes the last part — the filename: `"MathJax.js"` or
   `"tex-mml-chtml.js"`.
3. `.lower()` normalizes case for comparison.
4. `.get(script_basename)` looks up the filename in the dictionary. Returns
   `"2"`, `"4"`, or `None`.

**Why use `urlsplit`**: Raw string splitting (`split("?")`, `split("/")`) is
fragile with edge cases like cache-buster query strings, absolute CDN URLs, or
unusual path encodings. `urlsplit` handles all of these correctly.

### 4.3 `_MathJaxScriptDetector` class (lines 68–93)

```python
class _MathJaxScriptDetector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.versions: set[str] = set()

    def handle_starttag(self, tag, attrs):
        if tag != "script":
            return
        for attr_name, attr_value in attrs:
            if attr_name != "src" or attr_value is None:
                continue
            version = _match_mathjax_script_src(attr_value)
            if version is not None:
                self.versions.add(version)
            return
```

**What it is**: A subclass of Python's built-in `HTMLParser` that scans HTML
for `<script src="...">` tags and collects any MathJax versions they reference.

**How `HTMLParser` works**: You subclass it and override callback methods.
Python calls `handle_starttag(tag, attrs)` for every opening HTML tag it
encounters. The `tag` parameter is the tag name (like `"script"`, `"div"`,
`"img"`), and `attrs` is a list of `(name, value)` tuples for the tag's
attributes.

**What the callback does**:
1. Ignores all tags except `<script>`.
2. Looks for a `src` attribute (inline `<script>` blocks have no `src`).
3. Passes the `src` value to `_match_mathjax_script_src()`.
4. If it matches a MathJax loader, adds the version to the `versions` set.
5. Returns after the first `src` attribute (a tag can only have one `src`).

**Why a set**: If the same version appears in multiple script tags, the set
deduplicates it automatically.

### 4.4 `detect_mathjax_version_from_html()` (lines 96–121)

```python
def detect_mathjax_version_from_html(html: str) -> str:
    detector = _MathJaxScriptDetector()
    detector.feed(html)
    detector.close()

    if len(detector.versions) == 1:
        return next(iter(detector.versions))
    return "unknown"
```

**What it does**: The public entry point. Takes an HTML string, scans it for
MathJax script tags, and returns a version.

**How it works**:
1. Creates a detector instance.
2. Feeds the HTML string into the parser. The parser calls
   `handle_starttag()` for each tag it encounters.
3. Closes the parser (flushes any buffered data).
4. Checks how many unique versions were found:
   - **Exactly 1**: Return that version (`"2"` or `"4"`).
   - **0**: No MathJax loader found → `"unknown"`.
   - **2 or more**: Conflicting loaders (both 2.x and 4.x referenced) →
     `"unknown"`. This is a safety measure: rather than guessing which one
     is correct, the caller falls back to installation-level detection.

**`next(iter(detector.versions))`**: This is the standard Python idiom for
getting the single element from a one-element set. `iter()` creates an
iterator, `next()` gets the first (and only) element.

---

## 5. File 3: `html_exporter.py` — Serverless Export Path

**File**: `src/ansys/dynamicreporting/core/serverless/html_exporter.py`

### 5.1 New Imports (lines 36–45)

```python
from ..utils.html_export_constants import (
    ...
    MATHJAX_2X_FILES,
    MATHJAX_4X_FILES,
    MATHJAX_VERSION_SENTINELS,
    ...
)
from ..utils.html_export_mathjax import detect_mathjax_version_from_html
```

The exporter now imports the split MathJax file lists, the version sentinels,
and the HTML-based detection function. Previously it defined its own inline
file lists (now deleted).

### 5.2 Cached Version Slot (lines 98–102)

```python
self._mathjax_version: str | None = None
```

A new instance variable initialized to `None`. After the first detection call,
the resolved version is stored here. Subsequent calls return the cached value
immediately. This avoids repeating the same HTML parse + filesystem scan during
a single export.

**`str | None` type hint**: The `|` syntax (Python 3.10+) means "this variable
can be either a `str` or `None`". It starts as `None` (not yet resolved) and
becomes `"2"`, `"4"`, or `"unknown"` after the first detection.

### 5.3 `_detect_mathjax_version_from_static_tree()` (lines 239–262)

This method was extracted from the old `_detect_mathjax_version()`. It is
intentionally a **pure filesystem probe** — it reads sentinel files on disk and
returns the answer directly, with no caching of its own. Cache ownership lives
in the higher-level `_detect_mathjax_version()` (section 5.4), which combines
the HTML-first decision with this static-tree fallback.

```python
def _detect_mathjax_version_from_static_tree(self) -> str:
    mathjax_root = self._static_dir / "website/scripts/mathjax"
    for version, sentinel in MATHJAX_VERSION_SENTINELS:
        if (mathjax_root / sentinel).is_file():
            return version
    return "unknown"
```

The `MATHJAX_VERSION_SENTINELS` constant provides the pairs to check.
The loop checks 4.x first (since it's listed first in the tuple), then 2.x.
If neither sentinel exists, returns `"unknown"`.

**Why no internal cache**: Keeping this method stateless (no `if
self._mathjax_version is not None` short-circuit) means its name and behavior
stay aligned — it always answers from the filesystem. This also makes it safe
for future callers that might need a fresh filesystem probe independently of
the cached export-time decision.

### 5.4 `_detect_mathjax_version()` — Two-Tier Detection (lines 270–287)

```python
def _detect_mathjax_version(self) -> str:
    if self._mathjax_version is not None:
        return self._mathjax_version

    html_version = detect_mathjax_version_from_html(self._html_content)
    if html_version != "unknown":
        self._mathjax_version = html_version
        return self._mathjax_version

    self._mathjax_version = self._detect_mathjax_version_from_static_tree()
    return self._mathjax_version
```

**The detection order**:
1. **Cache check**: If already resolved, return immediately.
2. **HTML-first**: Parse `self._html_content` (the rendered report fragment).
   If the HTML contains a recognizable MathJax loader, use that.
3. **Static-tree fallback**: If the HTML didn't reveal a version, check the
   local filesystem for sentinel files.
4. **Cache the result**: Whatever was found (including `"unknown"`) is stored
   on `self._mathjax_version` for future calls.

### 5.5 `_copy_mathjax_files()` Helper (lines 289–301)

```python
def _copy_mathjax_files(self, files: tuple[str, ...], *, silent: bool) -> None:
    for source_rel_path in files:
        relative_path = source_rel_path.split("mathjax/", 1)[1]
        self._copy_static_file(source_rel_path, f"media/{relative_path}", silent=silent)
```

**What it does**: Copies a set of MathJax files from the ADR static directory
into the export's `media/` directory.

**Path rewriting**: Each source path like
`"website/scripts/mathjax/core.js"` is split at `"mathjax/"` to get
`"core.js"`, which becomes `"media/core.js"` in the export.

**The `*` in the parameter list**: In Python, `*, silent` means `silent` is a
**keyword-only argument** — callers must write `silent=True` or `silent=False`
explicitly. This prevents accidentally passing the wrong boolean positionally.

This helper replaced 6 copies of the same 4-line loop that previously appeared
inline.

### 5.6 `_copy_special_files()` — Version-Selective Copying (lines 303–327)

```python
mathjax_version = self._detect_mathjax_version()

if mathjax_version == "4":
    self._copy_mathjax_files(MATHJAX_4X_FILES, silent=False)
    self._copy_mathjax_files(MATHJAX_2X_FILES, silent=True)
elif mathjax_version == "2":
    self._copy_mathjax_files(MATHJAX_2X_FILES, silent=False)
    self._copy_mathjax_files(MATHJAX_4X_FILES, silent=True)
else:
    self._copy_mathjax_files(MATHJAX_4X_FILES + MATHJAX_2X_FILES, silent=True)
```

Three branches handle each detection outcome:

1. **Version "4"**: Copy 4.x files with warnings enabled (a missing file in the
   *installed* version's tree means something is wrong). Copy 2.x files
   silently (they're expected to be absent).
2. **Version "2"**: Mirror — copy 2.x loudly, 4.x silently.
3. **Unknown**: Try everything silently as a best-effort fallback.

### 5.7 `_copy_static_file()` — `silent` Parameter (lines 393–416)

The existing copy helper gained a new `silent: bool = False` parameter. When
`True`, missing source files are skipped without logging. The default `False`
preserves the old warning behavior for all existing callers.

### 5.8 `_make_output_dirs()` — Conditional Directories (lines 637–684)

Directories are created conditionally based on the detected version:

- **Version "4"**: Creates `media/a11y`, `media/input/...`, `media/output`,
  `media/sre/...`, `media/ui`.
- **Version "2"**: Creates `media/config`, `media/extensions/TeX`,
  `media/jax/...`, `media/images`.
- **Unknown**: No MathJax-specific directories. The `_copy_static_file()`
  helper creates them on-demand if any file downloads succeed.
- **Common** (always): `webfonts/`, `ansys{ver}/nexus/images`, etc.

---

## 6. File 4: `report_download_html.py` — Server-Based Export Path

**File**: `src/ansys/dynamicreporting/core/utils/report_download_html.py`

### 6.1 New Imports (lines 32–33)

```python
from .html_export_constants import MATHJAX_2X_FILES, MATHJAX_4X_FILES, MATHJAX_VERSION_SENTINELS
from .html_export_mathjax import detect_mathjax_version_from_html
```

The server-based path now uses the same shared constants and HTML detection
function as the serverless path. Previously it had its own inline MathJax
file list.

### 6.2 New Instance Variables (lines 86–90)

```python
self._report_html: str | None = None
self._mathjax_version: str | None = None
```

- `_report_html`: Caches the downloaded report HTML so it can be used for
  both MathJax detection and the subsequent HTML rewriting pass.
- `_mathjax_version`: Caches the detected version (same pattern as serverless).

### 6.3 `_download_special_files()` — Version-Selective Downloads (lines 158–172)

**Before**: A single flat `files` list with 50+ entries, unconditionally
downloaded via HTTP GET. Missing files printed noisy "Unable to get" messages.

**After**:

```python
mathjax_version = self._detect_mathjax_version()
if mathjax_version == "4":
    self._download_mathjax_files(MATHJAX_4X_FILES, silent=False)
elif mathjax_version == "2":
    self._download_mathjax_files(MATHJAX_2X_FILES, silent=False)
else:
    self._download_mathjax_files(MATHJAX_4X_FILES + MATHJAX_2X_FILES, silent=True)
```

Same pattern as the serverless path. Only the detected version's files are
downloaded. On a MathJax 4.x install, zero 2.x HTTP requests are made and
vice versa. The "unknown" fallback tries everything silently.

### 6.4 `_mathjax_media_path()` Static Method (lines 309–318)

```python
@staticmethod
def _mathjax_media_path(source_rel_path: str) -> str:
    relative_path = source_rel_path.split("mathjax/", 1)[1]
    return os.path.join("media", relative_path)
```

Maps a static asset path to its export location. For example:
`"website/scripts/mathjax/core.js"` → `"media/core.js"`.

**`@staticmethod`**: This method doesn't use `self` (it only transforms a
string), so it's declared as a static method. This communicates that it has
no side effects on the instance.

### 6.5 `_write_binary_file()` Static Method (lines 320–330)

```python
@staticmethod
def _write_binary_file(filename: str, data: bytes) -> None:
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    with open(filename, "wb") as file_handle:
        file_handle.write(data)
```

**What it does**: Writes binary data to a file, creating parent directories
first if they don't exist.

**Why this was extracted**: The original code had multiple places that wrote
files using `open(filename, "wb").write(data)`. This pattern has a subtle
problem: the file handle is never explicitly closed. Python's garbage collector
*usually* closes it eventually, but this is not guaranteed (especially in
alternative Python implementations like PyPy). The `with` statement ensures
deterministic cleanup.

The `os.makedirs(os.path.dirname(filename), exist_ok=True)` call is the
"safety net": when the MathJax version is `"unknown"`, no version-specific
directories are pre-created, but if a file is successfully downloaded, this
creates its directory on the fly.

This method is now used in 4 places: `_download_mathjax_files()`,
`_download_static_files()`, and two sites in `_get_file()`.

### 6.6 `_download_mathjax_files()` (lines 332–356)

```python
def _download_mathjax_files(self, files: tuple[str, ...], *, silent: bool) -> None:
    tmp = urllib.parse.urlsplit(self._url)
    mathjax_root_url = tmp.scheme + "://" + tmp.netloc + "/static/"

    for source_rel_path in files:
        url = mathjax_root_url + source_rel_path
        resp = requests.get(url, allow_redirects=True)
        if resp.status_code == requests.codes.ok:
            filename = os.path.join(self._directory, self._mathjax_media_path(source_rel_path))
            try:
                self._write_binary_file(filename, resp.content)
            except OSError as e:
                print(f"Unable to download MathJax file: {source_rel_path}\nError {e}")
        elif not silent:
            print(f"Unable to get: {url}")
```

**How it works**:
1. Constructs the server base URL from the report URL.
2. For each MathJax file, downloads it via HTTP GET.
3. If the download succeeds (200 OK), writes it to the export directory using
   the media path mapping.
4. If the download fails and `silent` is `False`, prints an error message.
   If `silent` is `True`, silently skips it.

### 6.7 `_detect_mathjax_version_from_installation()` (lines 548–581)

**Before**: Called `_detect_mathjax_version()`.

**After**: Renamed to `_detect_mathjax_version_from_installation()` to clarify
its role as the fallback probe. The implementation is the same: HTTP HEAD
requests to sentinel URLs with exception handling for network errors.

```python
for version, sentinel in MATHJAX_VERSION_SENTINELS:
    try:
        resp = requests.head(base + sentinel, allow_redirects=False)
        if resp.status_code == requests.codes.ok:
            return version
    except (requests.ConnectionError, requests.Timeout, requests.RequestException):
        continue
return "unknown"
```

Now uses `MATHJAX_VERSION_SENTINELS` from the shared constants instead of
hardcoded tuples.

**Why `allow_redirects=False`**: In enterprise deployments, authentication
gates and other middleware commonly redirect missing or forbidden asset
requests to an HTML login page that still returns HTTP `200` after the
redirect chain. If the HEAD probe followed that redirect, it would see a
`200` and incorrectly conclude the sentinel file exists — producing a
false-positive version detection. By treating only the **direct** HEAD
response as authoritative (no redirect following), the probe avoids this
trap: a `302` or `301` response is treated the same as a `404`, falling
through to the next sentinel or returning `"unknown"`.

The method's docstring includes a `Notes` section explaining this rationale
for future maintainers.

### 6.8 `_detect_mathjax_version()` — Two-Tier Detection (lines 575–593)

```python
def _detect_mathjax_version(self) -> str:
    if self._mathjax_version is not None:
        return self._mathjax_version

    if self._report_html is not None:
        html_version = detect_mathjax_version_from_html(self._report_html)
        if html_version != "unknown":
            self._mathjax_version = html_version
            return self._mathjax_version

    self._mathjax_version = self._detect_mathjax_version_from_installation()
    return self._mathjax_version
```

Same layered strategy as the serverless path: cache → HTML → installation.
The extra `self._report_html is not None` guard handles the case where
detection is called before the HTML has been downloaded.

### 6.9 `_make_output_dirs()` — Now Accepts Version Parameter (lines 595–675)

**Before**: Called `_detect_mathjax_version()` internally and created
directories.

**After**: Accepts `mathjax_version: str` as a parameter. This makes it
independently testable — tests can call `_make_output_dirs("4")` without
needing to mock the detection logic.

### 6.10 `_download()` — Reordered to Fetch HTML First (lines 677–759)

**Before**: Created directories first, then fetched the HTML, then downloaded
assets.

**After**: Fetches the HTML first (line 696), caches it on `self._report_html`
(line 699), then detects the MathJax version (line 703), then creates
directories (line 704). This ensures the HTML-based detection has the report
content available before directories are created.

---

## 7. File 5: `test_html_export_mathjax.py` — HTML Detection Tests (NEW)

**File**: `tests/test_html_export_mathjax.py` (40 lines, entirely new)

Four focused tests for the pure HTML parser.

### 7.1 `test_detect_mathjax_version_from_html_detects_mathjax_2_loader`

Feeds a `<script src="...MathJax.js">` tag. Asserts version `"2"`.

### 7.2 `test_detect_mathjax_version_from_html_detects_mathjax_4_loader`

Feeds a `<script src="...tex-mml-chtml.js">` tag (with a CDN URL). Asserts
version `"4"`. This also validates that absolute URLs with different hosts are
handled correctly.

### 7.3 `test_detect_mathjax_version_from_html_ignores_inline_config_scripts`

Feeds a `<script>` tag with inline JavaScript configuration (no `src`
attribute). The parser should ignore inline scripts and return `"unknown"`.

### 7.4 `test_detect_mathjax_version_from_html_returns_unknown_for_conflicting_loaders`

Feeds HTML with BOTH `MathJax.js` and `tex-mml-chtml.js` script tags. The
function should return `"unknown"` because it can't safely pick one version.

---

## 8. File 6: `test_download_html.py` — Server-Based Tests

**File**: `tests/test_download_html.py`

### 8.1 Test Helpers (lines 108–155)

Several reusable helper functions were added:

- **`_make_downloader(tmp_path)`**: Creates a `ReportDownloadHTML` instance
  with a fake URL inside a pytest-managed `tmp_path` directory. Returns only
  the downloader (no separate temp-directory handle). Using `tmp_path` instead
  of `tempfile.TemporaryDirectory` makes cleanup deterministic and
  pytest-managed, avoiding reliance on garbage-collector finalizers.

- **`_build_mathjax_url()`**: Builds the expected server URL for a MathJax
  asset. Used to verify that exactly the right URLs are requested.

- **`_make_response()`** / **`_make_text_response()`**: Create mock HTTP
  response objects with configurable status codes and content.

- **`_assert_paths_exist()`** / **`_assert_paths_missing()`**: Assert that
  directories exist or don't exist under a base path. Used by directory-shape
  tests.

- **`_run_download_until_after_directory_setup()`**: Calls
  `_make_output_dirs()` directly for a given version string, allowing tests
  to inspect the directory tree without any network activity.

### 8.2 Installation-Level Detection Tests (lines 158–250)

Eight tests for `_detect_mathjax_version()` when using the HTTP HEAD fallback:

| Test | Input | Expected |
|------|-------|----------|
| `test_detect_mathjax_version_4x` | HEAD 200 for 4.x sentinel | `"4"`, only 1 HEAD call |
| `test_detect_mathjax_version_2x` | HEAD 404 for 4.x, 200 for 2.x | `"2"` |
| `test_detect_mathjax_version_405_returns_unknown` | HEAD 405 for all | `"unknown"` |
| `test_detect_mathjax_version_403_returns_unknown` | HEAD 403 for all | `"unknown"` |
| `test_detect_mathjax_version_does_not_follow_redirects` | HEAD 302 for all | `"unknown"`, `allow_redirects=False` verified |
| `test_detect_mathjax_version_connection_error_returns_unknown` | `ConnectionError` | `"unknown"` |
| `test_detect_mathjax_version_timeout_returns_unknown` | `Timeout` | `"unknown"` |
| `test_detect_mathjax_version_request_exception_returns_unknown` | `RequestException` | `"unknown"` |

The **redirect test** (`test_detect_mathjax_version_does_not_follow_redirects`)
is particularly important: it simulates a deployment where the server redirects
asset requests to a login page. The test asserts three things:
1. The detected version is `"unknown"` (a redirect is not a positive match).
2. Every call to `requests.head` is made with `allow_redirects=False`.
3. All sentinels are attempted (the probe doesn't short-circuit on a redirect).

### 8.3 HTML-First Detection Tests (lines 231–283)

Three tests for the two-tier detection strategy:

- **`test_detect_mathjax_version_prefers_report_html_when_available`**: Sets
  `_report_html` to HTML containing `MathJax.js`. Patches the installation
  probe to raise `AssertionError` — proving it's never called. Asserts `"2"`.

- **`test_detect_mathjax_version_falls_back_to_installation_when_html_is_unknown`**:
  Sets `_report_html` to HTML with no MathJax script tags. Patches the
  installation probe to return `"4"`. Asserts `"4"`.

- **`test_download_uses_report_html_for_mathjax_directory_selection`**: Full
  integration test. Runs the entire `_download()` flow with a MathJax 2.x
  HTML response, patches the installation probe to raise `AssertionError`,
  and verifies that 2.x directories are created (not 4.x directories).

### 8.4 Version-Selective Download Tests (lines 286–337)

- **`test_download_special_files_only_requests_detected_4x_assets`**: When
  version is `"4"`, only 4.x URLs are requested. No 2.x URLs. No print
  calls. `MathJax.js` is NOT written to disk.

- **`test_download_special_files_writes_2x_loader_and_ui_assets`**: When
  version is `"2"`, only 2.x URLs are requested. Asserts that `MathJax.js`,
  `HelpDialog.js`, and `CloseX-31.png` are all written with correct content.

### 8.5 Directory-Shape Tests (lines 340–470)

Four tests verify the exact directory tree created for each version:

- **Version "4"**: 4.x dirs present, 2.x dirs absent.
- **Version "2"**: 2.x dirs present, 4.x dirs absent.
- **Unknown**: Only common dirs (media, webfonts, ansys viewer dirs).
- **Unknown media**: The `media/` root directory always exists.

Each test asserts both positive (expected dirs exist) and negative (other
version's dirs don't exist) conditions.

---

## 9. File 7: `test_html_exporter.py` — Serverless Tests

**File**: `tests/serverless/test_html_exporter.py`

### 9.1 Test Helper (lines 50–80)

`_make_exporter_for_mathjax_detection()` builds a minimal
`ServerlessReportExporter` against `tmp_path` without needing the heavy ADR
fixture. It accepts optional `html_content` to drive HTML-based detection.

### 9.2 Static-Tree Detection Tests (lines 358–401)

- **`test_detect_mathjax_version_4x_from_static_tree`**: Creates a
  `tex-mml-chtml.js` sentinel file. Asserts `"4"`.
- **`test_detect_mathjax_version_2x_from_static_tree`**: Creates a
  `MathJax.js` sentinel file. Asserts `"2"`.
- **`test_detect_mathjax_version_unknown_when_no_sentinel_exists`**: No
  sentinel files. Asserts `"unknown"`.
- **`test_detect_mathjax_version_falls_back_to_static_tree_when_html_is_unknown`**:
  HTML has no MathJax tags, but `MathJax.js` exists on disk. Asserts `"2"`.
- **`test_detect_mathjax_version_from_static_tree_ignores_outer_cache`**: Sets
  the exporter's `_mathjax_version` cache to `"2"`, then places a 4.x
  sentinel file on disk. Calls `_detect_mathjax_version_from_static_tree()`
  directly and asserts `"4"` — proving the static-tree helper reads the
  filesystem and ignores the cached value. This is a regression guard for
  the cache-boundary cleanup: the public `_detect_mathjax_version()` owns
  the cache, while this lower-level helper must remain a pure probe.

### 9.3 HTML-First Detection Test (lines 366–378)

**`test_detect_mathjax_version_prefers_html_over_static_tree`**: Creates an
exporter with HTML containing the 4.x loader. Patches the static-tree probe
to raise `AssertionError`. Asserts `"4"` — proving HTML wins over filesystem.

### 9.4 Caching Test (lines 404–426)

**`test_detect_mathjax_version_uses_cached_result_after_first_lookup`**:
1. Creates a 4.x sentinel file.
2. Calls `_detect_mathjax_version()` → returns `"4"`.
3. Deletes the 4.x sentinel and creates a 2.x sentinel.
4. Calls `_detect_mathjax_version()` again → still returns `"4"`.

This proves the result is cached per instance and not re-scanned.

### 9.5 Directory-Shape Tests (lines 429–543)

Three tests for `_make_output_dirs()`:

- **Version "4" (from HTML)**: The exporter's `html_content` contains the 4.x
  script tag. 4.x dirs are created, 2.x dirs are absent.
- **Version "2" (from HTML)**: The exporter's `html_content` contains the 2.x
  script tag. 2.x dirs are created, 4.x dirs are absent.
- **Unknown**: No HTML loader, no sentinel files. Only common dirs exist.

---

## 10. Summary of All Changes

| # | File | What Changed | Why |
|---|------|-------------|-----|
| 1 | `html_export_constants.py` | Split `MATHJAX_FILES` into `MATHJAX_4X_FILES` + `MATHJAX_2X_FILES` | Enable version-selective operations |
| 2 | `html_export_constants.py` | Added `MATHJAX_VERSION_SENTINELS` | Centralize version detection filenames |
| 3 | `html_export_mathjax.py` | **New file**: HTML parser for MathJax script tags | Primary detection strategy |
| 4 | `html_exporter.py` | Added two-tier detection: HTML-first, static-tree fallback | Most reliable version resolution |
| 5 | `html_exporter.py` | Instance-level version caching | Avoid repeated detection during one export |
| 6 | `html_exporter.py` | Extracted `_copy_mathjax_files()` helper | Eliminate 6x copy-paste |
| 7 | `html_exporter.py` | Version-selective copying with `silent` flag | Suppress expected "not found" warnings |
| 8 | `html_exporter.py` | Conditional directory creation | Only create dirs for detected version |
| 9 | `report_download_html.py` | Added two-tier detection: HTML-first, installation fallback | Match serverless approach |
| 10 | `report_download_html.py` | Fetch report HTML before creating directories | HTML drives detection before dir setup |
| 11 | `report_download_html.py` | Version-selective downloading via `_download_mathjax_files()` | Eliminate ~22 spurious HTTP 404s |
| 12 | `report_download_html.py` | Extracted `_write_binary_file()` helper | Fix file handle leaks, centralize mkdir |
| 13 | `report_download_html.py` | Extracted `_mathjax_media_path()` helper | Centralize path rewriting |
| 14 | `report_download_html.py` | `_make_output_dirs()` accepts version parameter | Independently testable |
| 15 | `report_download_html.py` | `if`/`elif` for version branches | Defensive, consistent with serverless |
| 16 | `test_html_export_mathjax.py` | **New file**: 4 tests for HTML parser | Covers all detection outcomes |
| 17 | `test_download_html.py` | 8 installation detection tests (inc. redirect) | Covers HTTP errors + redirect false-positive guard |
| 18 | `test_download_html.py` | 3 HTML-first detection tests | Proves HTML > installation precedence |
| 19 | `test_download_html.py` | 2 version-selective download tests | Verifies correct URLs + file writes |
| 20 | `test_download_html.py` | 4 directory-shape tests | Verifies correct dir tree per version |
| 21 | `report_download_html.py` | Sentinel HEAD probes use `allow_redirects=False` | Prevent false positives from auth redirects |
| 22 | `html_exporter.py` | Removed internal cache from `_detect_mathjax_version_from_static_tree()` | Keep helper as pure filesystem probe |
| 23 | `test_download_html.py` | Refactored `_make_downloader()` to use `tmp_path` | Deterministic pytest-managed cleanup |
| 24 | `test_download_html.py` | Added redirect regression test | Verifies `allow_redirects=False` on sentinel probes |
| 25 | `test_download_html.py` | Removed unused `pytest` and `tempfile` imports | Cleanup |
| 26 | `test_html_exporter.py` | 5 static-tree detection tests (added cache-boundary test) | Covers filesystem sentinel checks + cache isolation |
| 27 | `test_html_exporter.py` | 2 HTML-first + caching tests | Proves HTML > static + caching works |
| 28 | `test_html_exporter.py` | 3 directory-shape tests | Verifies correct dir tree per version |
