# Follow-Up Checklist

This document tracks post-review follow-up items for the compatibility work on
this branch. It separates the original agreed follow-ups from the additional
valid items found during later aggregate reviews against `origin/main`.

## Original Follow-Ups

- [x] Add a runtime dependency auditor in `ADR.setup()`.
  Implemented as a targeted `261` compatibility check for the known upgraded
  libraries in `serverless/_dep_check.py`, enforced before product Django
  settings import so setup fails early with a precise compatibility error.

- [x] Add dependency-range validation and install guidance during setup.
  The serverless dependency checker now validates the monitored libraries
  against the broader branch-supported range, warns for non-261 drift, and
  points v261 mismatches to `constraints/v261.txt` as the compatibility fix.

- [x] Expand `src/ansys/dynamicreporting/core/serverless/_compat.py` into a
  broader compatibility hook system.
  `_compat.py` now builds phased compatibility plans with declarative
  pre-configure, post-configure, and pre-setup hooks, plus reusable
  `INSTALLED_APPS` filtering support, while keeping `ADR.setup()` as a thin
  orchestrator.

- [x] Keep module stubbing, if added under `_compat.py`, as a last-resort
  compatibility mechanism.
  The hook-system expansion used explicit settings rewrites, deferred hooks,
  and app-list filtering support only. No module stubbing was introduced.

## Additional Valid Review Items

- [x] ~~Revisit `DEFAULT_ANSYS_VERSION` and the legacy public version constants
  before merging to `main`.~~
  The branch now exposes `271` / `2027R1` again and the client-major mapping
  anchor is aligned with the intended `0 -> 26`, `1 -> 27` policy.

- [x] ~~Revisit `get_install_info()` fallback behavior before merging to `main`.~~
  The default install version is back on `271`, so no-argument fallback is once
  again aligned with the intended `main`-line default.

## Short-Term Refactors / Fixes

- [ ] Add structured install-resolution metadata behind `resolve_install_info()`
  so callers can distinguish explicit path/version requests from implicit
  auto-detection without changing the public `get_install_info()` signature.

- [ ] Make compatibility warnings source-aware in `adr_service.py` and
  `serverless/adr.py` once install-resolution metadata is available, so warning
  behavior can depend on how the target install version was resolved.

- [ ] Refactor or deprecate the legacy Django bootstrap path in
  `src/ansys/dynamicreporting/core/utils/report_remote_server.py` so it no
  longer bypasses the serverless compatibility pipeline in `_dep_check.py` and
  `_compat.py`.

- [ ] Add release-profile compatibility assets beyond `constraints/v261.txt`,
  plus CI coverage for supported serverless dependency profiles.
  The repo currently has only `constraints/v261.txt` and no workflow matrix
  that exercises per-profile serverless compatibility behavior.

- [ ] Add negative/canary CI coverage for dependency drift, such as oldest
  supported serverless profile plus latest/unconstrained client dependencies,
  so preflight failures or warnings are exercised explicitly instead of being
  masked by the current all-extras environment.

- [ ] Add a small helper/API and documentation for mapping a detected serverless
  product version to the recommended constraints profile (for example
  `constraints/v261.txt`, `constraints/v271.txt`) so setup errors and docs can
  point users at a single supported constraints-selection workflow.

- [ ] Add an explicit preflight policy control for serverless compatibility
  checks, including a documented strict-mode / warning-mode switch and an
  emergency override path if stricter profile enforcement is expanded later.

- [ ] Add optional product-manifest support for serverless compatibility
  metadata if proprietary ADR installs start shipping a machine-readable
  contract or dependency manifest.

## Long-Term / Full-Architecture Work

- [ ] Evaluate a long-term isolated runtime / worker backend for serverless
  mode so mixed client-venv and product-runtime dependency drift can be avoided
  structurally instead of handled only with in-process compatibility layers.

- [ ] If the worker/runtime path is adopted, add an explicit serverless backend
  abstraction and mode selection (`auto`, `inprocess`, `product`) so the
  public API can stay stable while runtime execution moves out of the client
  interpreter.

- [ ] Define the worker protocol and transport contract for serverless mode,
  including NDJSON/JSON-RPC framing over local IPC, a minimal method surface,
  capability negotiation, and structured error propagation.

- [ ] Define worker lifecycle and failure-handling semantics for serverless
  mode, including one-worker-per-`ADR` instance behavior, setup-first
  lifecycle, shutdown, and fast-fail handling for crashes, broken pipes, and
  timeouts without hacky auto-restart loops.

- [ ] Define proxy/object semantics for worker mode, including primary-key-based
  identity, RPC-backed property access, mutable-field update rules, and
  file-path-based transfer for large/binary payloads instead of RPC blob
  transport.

- [ ] Define and stabilize worker discovery and product-side contract fields for
  the worker path, including worker entrypoint location, product Python
  executable selection, manifest field names, and capability metadata.

- [ ] Evaluate a product-owned stable Python SDK / bridge boundary for
  serverless operations so the OSS client stops importing arbitrary proprietary
  Django internals directly and can target a smaller, versioned compatibility
  surface over time.

- [ ] If a worker/runtime split is adopted, revisit the package extras surface
  so serverless dependencies can be separated into clearer modes such as
  service-only, serverless legacy/in-process, and serverless worker/runtime.

- [ ] Inventory the current serverless public/API surface and ORM/queryset usage
  patterns to determine whether a local IPC or worker backend can support the
  existing workflows without an impractically large command/proxy layer.

## Completed / Skipped External Analysis Items

- [x] ~~Revisit the widened dependency floors in `pyproject.toml` before merging
  to `main`.~~
  Decision: keep the current widened dependency range as-is for this merge.

- [x] ~~Add validation to
  `src/ansys/dynamicreporting/core/compatibility.py:install_version_to_product_release()`
  for unsupported multi-digit release indexes.~~
  The helper now only accepts the supported three-digit `YYR` install-version
  shape and rejects ambiguous longer values explicitly, while compatibility
  warnings still fail open on unparsable inputs.

- [x] ~~Add a regression test for ambiguous
  `_get_install_version_from_layout()` results.~~
  The ambiguous-layout case is now covered directly, including the current
  `None` return behavior.

## Additional Triage Items

- [x] ~~Add a CI or automated assertion that the default install version matches
  the expected target for the branch being merged.~~
  Skipped for this merge because `main` is now the `1.0.0` / `27.1` line, so a
  branch-sensitive default-version guard is no longer providing distinct value.

- [x] ~~Add a branch-sensitive guard for dependency floors in `pyproject.toml`.~~
  Skipped by maintainer decision for this merge; the widened dependency floors
  are intentionally staying in place.

- [x] ~~Document the forward-port strategy for compatibility-related branch
  changes.~~
  `CONTRIBUTING.md` now includes a maintainer checklist covering the version
  constants, install defaults, probe-order assumptions, compatibility shims,
  and dependency floors to recheck before moving this work to `main`.

- [x] ~~Add logging when `_get_install_version_from_layout()` finds multiple
  matching `nexus###` directories.~~
  The helper now logs a warning before falling back when layout-based version
  inference is ambiguous.

- [x] ~~Add a negative test for `product_line_for_client_major(-1)`.~~
  The `ValueError` branch is now covered by the compatibility test suite.

- [x] ~~Add a test for `get_compatibility_warning_for_install_version()` with
  an unparsable install version such as `"abc"`.~~
  The compatibility warning tests now pin the fail-open behavior for
  unparsable install versions explicitly.
