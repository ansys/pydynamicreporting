# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Import report items and report templates from one versioned JSON document
  (`schema_version` `"1.0.0"`), and export report templates to it. The document holds an
  `items` list and a `templates` list, and each import reads only its own section, so one
  document can hold a report and its items. `Service`, serverless `ADR`, and the low-level
  `Server` provide `import_items_from_json()` and `import_templates_from_json()`, which take a
  file path or a dictionary and return the number of objects created. Invalid documents raise
  `JSONImportError`.
- `export_templates_to_dict()` and `export_templates_to_json()` on service-mode `Report`
  and serverless root `Template` objects, and on `Service` (by report name), serverless `ADR`
  (by template fields such as `name`), and the low-level `Server` (by report GUID). The result
  is the JSON document that `import_templates_from_json()` reads. Templates are identified by
  their GUID, and get new GUIDs when imported. Box layouts keep the positions of their children.

### Changed

- Require `statsmodels>=0.15.0,<0.16.0` for SciPy 2.0 compatibility
  (drops `statsmodels` 0.14's import of the removed `scipy.interpolate.interp2d`).
- Document ADR's return to multiple releases per year while retaining the
  annual product-line compatibility policy.
- Exclude development marker tags (`v*.dev*`) from the CI-CD and
  Create Draft Release workflows.
- Browser-PDF export no longer changes the `PLAYWRIGHT_BROWSERS_PATH` and
  `PLAYWRIGHT_HOST_PLATFORM_OVERRIDE` environment variables while it runs.
- The default ADR install version is now 27.2 (`272`). When no installation or
  version is given, install discovery probes 27.2, then 27.1, then 26.1.
- Template imports (`ADR.load_templates`, `ADR.load_templates_from_file`,
  `Server.load_templates`, `Server.load_templates_from_file` and
  `Service.load_templates`) raise `JSONImportError`, an `ADRException`, for every
  failure: invalid JSON, an invalid template tree, an invalid template value or a
  failed upload. The original error is chained as `__cause__`. Before, they
  raised `TemplateEditorJSONLoadingError` (a `RuntimeError`), `ValueError`,
  `TypeError` or other errors depending on the problem.
- `Service.load_templates` raises `JSONImportError` when an import fails, in
  addition to logging it. Before, invalid JSON and invalid files were only logged.
- `Service.load_templates` no longer renames the root template when a report with
  the same name exists. The root keeps the name from the file.
- Template JSON files are checked as a whole before anything is created: exactly
  one root, every parent and child present, each template listed once under its
  parent, and no cycles.
- Template labels such as `Template_0` can be any string. They only link parents
  and children within the file.
- Serverless `Image` accepts ordinary (non-enhanced) TIFF files and stores them as
  PNG. Images in a mode PNG cannot store, such as `F`, `CMYK` or `YCbCr`, raise
  `ADRException` when the `Image` is created.
- Serverless browser-PDF export creates missing parent folders and raises
  `IsADirectoryError` before rendering when `filename` is a folder. An existing PDF
  is replaced only by a complete new one.
- Serverless `ADR` sets `CEI_NEXUS_SECRET_KEY` to a random key for the process when
  the variable is not set or is empty, for every setup (`db_directory`, `databases`
  and `in_memory`). Before, a new `db_directory` got a random key and every other
  setup used the built-in key that all ADR installations share. The key is not saved,
  so every process gets a different one. Web applications that embed serverless `ADR`
  must set `CEI_NEXUS_SECRET_KEY` themselves: otherwise restarting signs users out,
  and sessions and CSRF tokens fail between worker processes.
- Serverless `ADR` raises `InvalidPath` when it cannot create the database, media
  or static directory, for example because a file has the same name. Before,
  creating the database, `media_directory` or `static_directory` folder raised
  `FileExistsError` or another `OSError`.
- Template imports raise `JSONImportError` when a template `name` is not a string.
- `ItemREST.set_payload_image` now raises `ValueError` for empty, invalid or truncated
  image data and `TypeError` for unsupported input types. Update handlers that caught
  `AttributeError` or `OSError` for these inputs. Errors accessing the input file still
  raise the original exceptions.
- `ItemREST.set_payload_image` now raises `OSError` if it cannot save or read the
  temporary file for an `enve.image`. With Qt available, this failure previously
  returned silently.

### Deprecated

- `ansys.dynamicreporting.core.utils.exceptions.TemplateEditorJSONLoadingError`.
  Importing it returns `JSONImportError` and emits a `DeprecationWarning`.
- The template JSON methods `Service.load_templates()`, `Report.export_json()`, serverless
  `ADR.load_templates()`, `ADR.load_templates_from_file()`, `Template.to_dict()`, and
  `Template.to_json()`, and the low-level `Server.load_templates()`,
  `Server.load_templates_from_file()`, `Server.get_templates_as_dict()`, and
  `Server.store_json()` are deprecated since 1.1.0 and will be removed in 2.0, along with the
  template JSON format they read and write. They still work and issue a `DeprecationWarning`
  that names the replacement: `import_templates_from_json()`, `export_templates_to_dict()`, or
  `export_templates_to_json()`. To convert a file, load it with the deprecated method and
  export the report with `export_templates_to_json()`. The deprecated export methods
  (`Report.export_json()`, `Server.store_json()` and `Template.to_json()`) still make the file
  read-only. The new `export_templates_to_json()` methods don't, so exporting to the same file
  again replaces it. Unlike `Template.to_json()`, they also don't add `.json` to the file name.
- The `file_name` parameter of `Report.export_pdf()`, `Report.export_browser_pdf()`,
  `Server.export_report_as_pdf()`, `Server.export_report_as_browser_pdf()`,
  `Server.export_report_as_pptx()`, and `examples.download_file()`, and the `output_file_name`
  parameter of `generate_enhanced_image_as_tiff()`, are renamed to `filename`. The old names
  are deprecated since 1.1.0 and will be removed in 2.0. Passing one by keyword still works
  and issues a `DeprecationWarning`; passing it together with `filename` raises `TypeError`.
- `<db_directory>/view_report.nexdb` in serverless mode. Serverless `ADR` no longer
  reads or writes it, and leaves existing files in place. Service mode still writes
  it for new databases, and the ADR launcher still reads it.

### Fixed

- Serverless templates loaded from the database list their `children` in the saved order, as
  the rendered report does. Before, they came in database order, so saving a loaded template
  reset the order of its sections.
- Browser-PDF export wraps tree labels and values, including long identifiers,
  within the available column width instead of clipping them on narrow pages.
- Browser-PDF export no longer squeezes a visual into the space left by a long
  preceding text block. If grouping would reduce it below half its per-item
  page-fitted height, it is fitted separately instead. This applies to single
  columns and to each first-row column in nested layouts.
- Browser-PDF export now keeps a panel title on the same page as the panel's
  first content, including panels that contain tabs. This removes blank pages
  and stranded panel titles on shorter pages such as A4 landscape. Long panels
  still continue across pages.
- Browser-PDF export now keeps a section heading and any introductory text on
  the same page as the section's content when they fit. This applies to basic,
  box, header, tagprops, and footer layouts.
- Browser-PDF export now starts the browser in the ADR installation directly,
  avoiding an unnecessary failed first attempt and the empty temporary folders
  that attempt can leave behind. It no longer logs a warning when the ADR
  installation ships a different browser build than this release expects.
  A failed start, for example because of missing system libraries, is reported
  once with its original cause.
- Browser-PDF export no longer fails when the ADR installation's browser folder
  contains extra browser builds, for example after copying a newer ADR package
  over an older installation.
- Browser-PDF warnings about a missing or damaged browser package now go to the
  logger used by the export instead of the package's default logger.
- A serverless template import that fails no longer leaves part of the template
  tree in the database.
- A remote template import checks every template value before uploading, and
  removes the templates it uploaded if the upload fails.
- `Service.load_templates` no longer deletes an existing report whose name matches
  the root of a file that fails to import.
- `Service.load_templates` no longer crashes with `UnboundLocalError`, `KeyError`
  or `AttributeError` on a file without a usable root template.
- Remote template imports attached every grandchild to the last child of its
  parent (#650).
- Orphaned templates in a JSON file are reported instead of being silently
  skipped.
- Retrying `Image.save` after a failed PNG conversion no longer stores the
  original image bytes under a `.png` name.
- `is_enhanced` returns the image to its first page, so a plain multi-page TIFF is
  stored from its first page instead of a later one.
- Serverless browser-PDF export keeps normal file permissions on Linux: a new PDF
  gets the default permissions and a replaced PDF keeps its own.
- Loading a template file written by `Template.to_json` no longer logs an
  "extra keys" warning for the `guid` key it contains.
- Serverless `ADR(db_directory=...)` works with an existing empty directory. It
  creates `<db_directory>/media` when media falls back to it, instead of raising
  `InvalidPath`, and no longer creates an unused `<db_directory>/media` when media
  is configured elsewhere.

## [1.0.0rc4] - 2026-11-02

### Changed

- Raise the minimum runtime dependency versions to the versions bundled with
  ADR 26.1: requests 2.32.4, Pillow 11.1.0, python-dateutil 2.9.0.post0,
  pytz 2024.2, psutil 7.2.1, psycopg 3.2.12, and bleach 6.3.0.
- When the normal browser launch fails for browser-PDF export, for example because
  the ADR installation ships a different browser build than this release expects,
  PyDynamicReporting retries once with the browser executable packaged in the ADR
  installation and logs a warning. It never uses a browser from outside the ADR
  installation. If the packaged executable is missing, the export raises an
  `ADRException` that names the incomplete browser build.

### Removed

- Python 3.10 support. The package now requires Python 3.11 through 3.14. Python
  3.10 is end-of-life, has no upstream fix for the eMudhra certificate incident,
  and is not supported by Pillow 13.

### Fixed

- Require statsmodels 0.14.5 or later. Earlier statsmodels releases cannot be
  imported with SciPy 1.16 or later, which made Serverless ADR setup fail.

### Security

- Allow djangorestframework 3.18, which fixes CVE-2026-114136 and CVE-2026-114137.
- Lock Pillow 13.0.0 and Django 5.2.18 for development installs, and support
  Pillow 13. 32-bit integer images are still stored as 16-bit PNGs, as they were
  with earlier Pillow releases.
- Update Playwright to 1.64.1. Its bundled Node.js 24.22.1 distrusts the
  compromised eMudhra intermediates, and it uses Chromium 156
  (`chromium_headless_shell-1248`).

## [1.0.0rc3] - 2026-09-21

### Added

- Serverless items and templates now provide `visualize()` for inline display in
  Jupyter and other IPython frontends, plus `get_iframe()` for retrieving the same
  escaped, sandboxed iframe as a string-like object. IPython remains optional, and
  the existing `render()` methods continue to return raw HTML.
- Service-mode and serverless browser-PDF exports now accept a public `PDFPageSize`
  with Letter, Legal, Tabloid, Ledger, and A0 through A6 formats. A3 is the default;
  setting `page_size=None` enables paired custom `width` and `height` values in
  pixels, inches, centimeters, or millimeters.

### Fixed

- Browser-PDF layout, pagination, and output now use the selected page's printable
  dimensions. Wide content is clipped instead of shrinking the whole report,
  over-height visuals are fitted to the page, headings stay with content that fits,
  and only genuinely oversized tables, sliders, and report items split across pages.
- Landscape browser-PDF exports no longer produce a blank first page from a leading
  layout break.
- Browser-PDF and standalone HTML export now handle both the `ansys-adr-viewer` tag
  and its `ansys-nexus-viewer` compatibility alias, while retaining support for
  legacy viewer classes and correctly inlining scene sources and proxy images.

## [1.0.0rc2] - 2026-09-11

### Added

- Python 3.14 support on Windows and Linux for connected service mode and for
  Serverless ADR with ADR 27.1. Serverless ADR with ADR 26.1 continues to require
  Python 3.12.
- Support for setting up and using Serverless ADR in Jupyter notebooks. Wait for
  each Serverless ADR operation to finish before starting another from a different
  cell or background task.

### Fixed

- When `Report.export_pdf()`, `Report.export_browser_pdf()`, or `Report.export_html()`
  fails, it now reports the specific reason in a `UserWarning` and configured logs
  while continuing to return `False`.

## [1.0.0rc1] - 2026-08-27

### Added

- Browser-fidelity PDF export for both serverless and connected services. Serverless ADR now
  provides `render_report_as_browser_pdf()` (bytes) and `export_report_as_browser_pdf()`
  (file output), while service-mode reports provide `Report.export_browser_pdf()`. Serverless
  exports stage an offline bundle; connected exports render an authenticated live report page
  without changing the shared REST session. Offline exports block external requests; connected live
  exports retain the report page's normal network access. The renderer supports serverless report
  context and dark mode, report query parameters and item filters, landscape output, unit-aware
  margins, and one bounded browser-render timeout covering launch, navigation, readiness, and print
  preparation. It waits for ADR web components, fonts, MathJax, Plotly, images, and videos. Print
  styling keeps headings with their following content; keeps plots, viewers, tables, sliders, images,
  videos, canvases, and responsive charts visible across pages; hides empty headers on collapsed
  tables; improves border contrast; and prevents right-edge clipping by measuring the rendered page
  width, with A4 as the fallback when a wider page is unnecessary. Raw custom asynchronous HTML has
  no separate readiness hook. Browser-PDF export requires
  a configured ADR 27.1 installation and its validated local Chromium bundle rather than a
  machine-wide Playwright cache, restores a caller-provided `PLAYWRIGHT_BROWSERS_PATH` afterward,
  and reports missing or incomplete product browser packages without exposing renderer
  implementation details. Because it temporarily changes that process-wide setting, do not run
  browser-PDF exports concurrently within one process. Cleanup failures do not mask a successful
  export.
- A public `get_compatibility_info()` helper for inspecting the client version, bundled ADR
  release, supported annual product lines, and support policy.
- Serverless `ADR.get_item_count()` and `ADR.get_report_count()` helpers. Report counts include
  only top-level templates, not child templates.
- Serverless `ADR.render_report()` and `Template.render()` now accept `embed_scene_data` to include
  full 3D scene data in rendered HTML when requested. It remains disabled by default because it can
  substantially increase the output size.
- Serverless table items now accept nested numeric sequences, or dictionaries with `array` and an
  optional `dtype`, in addition to existing NumPy arrays. Non-NumPy inputs without a dtype
  normalize to `float64`; existing NumPy inputs retain their prior dtype-validation behavior.
- Service-mode table items now support `table_wrap_word`, enabling smart wrapping at spaces or
  hyphens.
- `log_output` and `log_level` controls on `get_logger()`, `Service`, and serverless `ADR`.
  `log_output` accepts a file path or `"stdout"`; omitting `log_level` leaves the caller's logger
  configuration intact.
- Python 3.13 support.

### Changed

- Established the 1.x client-to-product compatibility policy: version 1.x is bundled with ADR
  27.1 and supports ADR 26.* and 27.*. Install discovery probes 27.1 before 26.1, and
  unsupported local installs emit a clear compatibility warning.
- Expanded the serverless runtime envelope for the two supported ADR product lines: Django
  4.2.27 through 5.x, django-guardian 2.4 through 3.x, Django REST Framework 3.15.2 through
  3.17.x, and NumPy 1.26.4 through 1.x on Python below 3.13 or NumPy 2.x on Python 3.13+.
  Added the ADR 26.1 constraint profile and pinned Playwright to 1.60.0 to match the browser
  package supplied by ADR. External serverless environments targeting ADR 26.1 should install
  with the repository's `constraints/v261.txt` (copy it from GitHub for PyPI installs); the
  compatibility shim is not a substitute for that profile.
- Core, utility, service, and remote-server imports now defer optional Qt/PySide loading until a
  GUI path actually needs it, keeping existing `Item`, `Report`, and `Service` imports available
  to headless and serverless callers.
- Default Docker image references and the pull helper now use the ADR development image instead of
  the legacy Nexus repositories. Serverless Docker setup requires an explicit `docker_image`, tries
  the `/Nexus/ADR` layout before falling back to `/Nexus/CEI`, and documents how to build a local
  Linux image. Service-mode Docker launch reads the product version discovered in the container and
  emits a compatibility warning when it is outside the supported `26.*` and `27.*` lines.

### Deprecated

- `logfile` is deprecated in favor of `log_output`. Existing positional `logfile` calls continue
  to work and issue a `DeprecationWarning`; passing both arguments raises `ValueError`.

### Removed

- The legacy serverless `ADR.render_report_as_pdf()`, `ADR.export_report_as_pdf()`, and
  `Template.render_pdf()` APIs, along with their `django-weasyprint`/`weasyprint` backend.
  Browser-PDF export requires a configured ADR 27.1 installation; serverless PDF rendering is no
  longer available for ADR 26.1. For serverless browser-PDF export, configure `static_directory`
  with the report's static assets.
- VNC-dependent geometry handling, including EVSN and ENS proxy-image extraction and their
  associated calls and test data. AVZ, UDRW, SCDOC/SCDOCX, and DSCO geometry paths remain.
- Qt translation calls for UI messages as part of the language-support removal; UI text is now
  supplied directly in English.

### Fixed

- Distribution artifacts now use Core Metadata 2.4 so Poetry/pkginfo-based environments that do
  not yet support 2.5 can inspect and install the wheel correctly.
- Static HTML export now handles legacy Latin-1 responses, detects and copies the MathJax 4.x asset
  tree referenced by the report while retaining legacy MathJax 2.x layouts, creates required output
  directories on demand, preserves print styles, and avoids reprocessing already rewritten relative
  paths. Remote HTML
  export derives the static-asset version from the connected server when no override is supplied.
  Explicit asset-version overrides remain authoritative, continue if the best-effort server-version
  probe fails, and warn on a mismatch. Exports retain viewer, context-menu, and Draco assets,
  rewrite both quote styles of offline Draco decoder paths, and issue diagnostics for incomplete
  remote legacy assets. Connected static HTML export no longer mutates the caller-provided query
  dictionary while adding `print=html`.
- Product-settings initialization failures now restore partial compatibility shims and import-path
  additions. Later serverless setup failures reset ADR session/setup state and restore shims while
  preserving the original exception. Setup warns about embedded-Python version mismatches,
  cleans up failed `enve` imports between candidate installations, restores the ADR 26.1 NumPy 2
  compatibility state on teardown, handles inaccessible embedded-Python runtime directories, and
  initializes in-memory `collectstatic` correctly on Django 5.1+.
- Connected-server validation now raises `UnsupportedServerVersionError` for missing, malformed,
  or unsupported product versions and caches neither API nor product version until both validate.
  Local database version ceilings follow the resolved product installation. Install, launcher, and
  geometry-converter resolution consistently use supported paths and `exec_basis`, including clear
  handling for missing version settings and retriable geometry rebuilds. Local launch suppresses a
  Windows garbage-collection handle race when its monitor is intentionally left running, and a
  permission failure releases the launch lock.
- `get_logger()` now uses the `ansys.dynamicreporting.core` logger, no longer forces it or the
  application root logger to `ERROR`, and avoids duplicate ADR-owned output handlers.
- Disconnected report helpers no longer crash while logging: `get_guid()` still returns an empty
  string, while `export_pdf()` and `export_html()` now return `False` rather than `""`.
- Object-copy upload fallback now returns a valid response object when `requests` or `urllib3`
  raises during an upload. Best-effort cleanup of ADR-created temporary directories, copied Docker
  tar files and launcher resources, and serverless image handles no longer masks a successful
  result or the primary operation error.

### Security

- HTML, static-asset, MathJax, and report/PPTX download paths now use 300-second request timeouts.
  Static-asset, MathJax, and report/PPTX payloads are read through streamed response iteration in
  64 KiB chunks.

### Maintenance

- Updated developer/test dependencies to PyVista 0.48.4, VTK 9.6.2, and ansys-dpf-core 0.16.1;
  replaced the Black, isort, Flake8, and pyupgrade hooks with Ruff; added license-header enforcement;
  set Python 3.13 as the pre-commit default; configured `uv` to use copy link mode; and added a
  10-day Dependabot cooldown.
- Development install and test targets now rely on `uv sync` instead of a second `pip install -e`,
  avoiding stale distribution metadata.
- Updated CI and release tooling: `docker/login-action` 3 to 4.5.2,
  `actions/download-artifact` 6 to 8, `actions/upload-artifact` 5 to 7,
  `actions/checkout` 5 to 7.0.1, `codecov-action` 5 to 6, `anchore/sbom-action` 0.20.9 to 0.24.0,
  and `pypa/gh-action-pypi-publish` 1.13.0 to 1.14.0.
  `ansys/actions` is now 10.3.2 generally and 10.3.6 in the SBOM workflow. The new
  linked-work-item workflow uses `actions/github-script@v9`. Release workflows use one full tag
  checkout, and the release helper resolves the Hatch version through `uv run`. The
  linked-work-item workflow supports the current Azure DevOps URL. New pull requests must link a
  TFS or Azure DevOps work item with a closing keyword, and CI uses the ADR-supplied browser instead
  of installing Playwright separately.
- Refreshed package and project metadata: the package now uses the SPDX `MIT` license expression
  and explicitly includes `LICENSE`; contributor guidance, author/copyright records, and the
  security reporting contact were updated.

## [0.10.7] - 2026-03-12

### Changed

- Raised the minimum supported `urllib3` version to `2.6.3`.

## [0.10.6] - 2025-12-16

### Added
- PPTX export improvements: added export_report_as_pptx and font control properties for PPTX exports.
- Add Support for Predictor Variable List Length for Template Editor Compatibility
- Add API docs for serverless ADR functions.
- [BETA] PDF export utilities: added render_pdf, render_report_as_pdf and export_report_as_pdf to enable programmatic PDF rendering and exporting of reports through serverless ADR.

### Changed
- HTML exporter: multiple updates and fixes to the HTML exporter and documentation; improved handling of static/media URLs and MathJax.
- Update django to 4.2.27

### Fixed
- Tree validation: fixed several issues in tree validation logic.
- Export defaults and filenames: fixed default filename behavior for PPTX/PDF exports.
- Fix copying of template subtrees in serverless mode.
- Suppress warnings coming from urllib3
- Improve error messages in template parameter validation.

## [0.10.4] - 2025-10-31

### Added
- Added missing template methods and attributes for serverless workflows.
- Added validation for the `params` dictionary to ensure safer API usage.

### Changed
- Improved HTML export to correctly handle custom URLs and avoid unsafe path resolution.
- Moved `docutils` to documentation-only dependencies.
- Downgraded certain error logs to warnings when safe to continue.
- Replaced print statements with structured logger warnings.
- Replaced unsafe `os.getlogin()` calls with `getpass.getuser()` for broader environment compatibility.
- Updated `vtk` → 9.5.2
- Updated `ansys-dpf-core` → 0.14.2
- General dependency pinning and cleanup

### Fixed
- Corrected item reordering inconsistencies.
- Fixed validation issues for tree structures in serverless mode.

### Security
- Implemented Bleach sanitization to prevent XSS injection in Trees and Tables.
- Strengthened tree structure validation and fixed related logic errors.
