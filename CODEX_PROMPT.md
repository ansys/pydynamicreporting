# Codex Implementation Prompt — Unified ADR Exchange Import/Export

Paste everything below the line into Codex. It is self-contained and authoritative.

---

You are implementing a feature in the **pydynamicreporting** repository
(`ansys-dynamicreporting-core`). Work autonomously and **do not stop to ask
questions** — every decision has already been made in the two specification files in
the repo root. If something is ambiguous, follow them; if still ambiguous, pick the
option that best preserves backwards compatibility and keeps the change minimal, then
note it in your final summary.

## Read first (in the repo root)
1. `ADR_EXCHANGE_SCHEMA.md` — the global JSON schema (the contract). **Authoritative.**
2. `IMPLEMENTATION_PLAN.md` — file-by-file plan, phases, tests, BC matrix. **Authoritative.**
3. `AGENTS.md` — repo conventions (tooling, style, testing).

## What to build (summary)
A single, versioned, backend-agnostic **ADR Exchange** schema (Pydantic v2, in
`src/ansys/dynamicreporting/core/utils/exchange/`) that is the one front-door for
importing **items and report templates** into ADR, mapped onto **both** the serverless
(`ADR`) and server/REST (`Service`) backends through one shared `ExchangeImporter`
core. Expose `import_from_json(path, *, on_error="collect") -> ImportResult` on both
backends. Implement export (`export_to_json`) for round-trip. Replace the unreleased
`import_json_items` machinery entirely.

Build it **exactly** per `IMPLEMENTATION_PLAN.md` §1–§2 (package layout and file-by-file
specs) and the schema in `ADR_EXCHANGE_SCHEMA.md` §3–§6.

## Non-negotiable guardrails
- **Backwards compatibility is the top priority.** Keep every *released* public API
  unchanged: `ADR.load_templates_from_file`/`load_templates`, `Template.to_json`/
  `to_dict`, `common_utils.populate_template`, and the whole `Service`/`adr_item`/
  `report_objects` surface. Re-route `load_templates*` internals through the new core
  **without** changing their signatures or behavior. Only the **unreleased**
  `ADR.import_json_items`, `serverless/json_importer.py`, and
  `utils/json_importer_models.py` may be removed/replaced.
- **Source of truth = Pydantic models.** The JSON Schema file is **generated** from
  `ExchangeDocument.model_json_schema()` via `scripts/gen_exchange_schema.py`; never
  hand-edit the generated `.json`.
- **Provable subset / anti-drift.** Add `tests/serverless/exchange/test_schema_drift_guard.py`
  asserting: every first-class table field ∈ `adr_utils.table_attr`; `ItemType` and
  `TemplateType` maps stay in sync with the backend registries; the committed
  `adr_exchange.schema.json` equals a fresh regeneration.
- **Pydantic v2 only.** Use `ConfigDict`, `model_validator`, `Field(discriminator=...)`,
  `model_rebuild`, `model_validate`. No v1 APIs (`class Config`, `@validator`,
  `parse_obj`). Pin `pydantic>=2.13.4,<3` in `pyproject.toml`.
- **NumPy table arrays:** build with `np.array(rows, dtype="float")` and fall back to
  **`np.array(rows, dtype="S")`** (auto-sized). Never use a fixed width like `"|S20"`.
- **Types:** specific types, no broad `Any` for the ADR handle (use `TYPE_CHECKING`
  forward refs). No `type: ignore`/`cast` to silence checkers.
- **Style/docs:** ruff-format + ruff-check clean; NumPy-style docstrings on public
  classes/methods; concise comments only where intent is non-obvious; no unrelated
  reformatting.
- **Avoid import cycles:** `utils/exchange/*` depends only on pydantic/stdlib/numpy;
  backend adapters import the core; public `import_from_json`/`export_to_json` import
  their adapter **lazily inside the method**.
- **Lockfile:** after touching `pyproject.toml`, run `uv sync --upgrade --all-extras`
  and `uv lock`, and commit the updated `uv.lock`. CI runs `uv sync --frozen` and a
  lock check — a stale lock fails the build.

## Execute in phases (commit at the end of each; keep each green)
Follow `IMPLEMENTATION_PLAN.md` §4 exactly: **Phase 0** deps+cleanup (regenerate
`uv.lock`, delete unreleased importer) → **1** schema package → **2** importer core with a
`FakeBackend` → **3** serverless backend + `import_from_json` + reroute `load_templates`
→ **4** server backend + `import_from_json` → **5** export/round-trip → **6** docs +
generated schema artifact → **7** coverage ≥95% on new lines.

At the end of **every** phase, run and make green:
```
uv run ruff format <changed paths>
uv run ruff check <changed paths>
make smoketest
uv run pytest tests/serverless/exchange -q        # plus the touched public-API test files
```
Do **not** run the full suite (`make test`) unless a change is broad enough to require
it. Use MagicMock for backend unit tests; gate real DB/Docker tests behind
`@pytest.mark.ado_test`. Commit per phase with a clear subject + body (what/why/how
verified) and end each commit message with the repo's Co-Authored-By trailer.

## Acceptance criteria (Definition of Done — `IMPLEMENTATION_PLAN.md` §7)
1. `ADR.import_from_json` and `Service.import_from_json` both work and return an
   `ImportResult` (with `templates_created`, `items_saved`, `failures`, `root_guids`,
   `ok`). `on_error` supports `"collect"` (default) and `"raise"`.
2. One schema, one `ExchangeImporter` core, two thin backend adapters. All eight item
   types (`text/html/table/tree/image/animation/scene/file`) and the template tree are
   supported on both backends.
3. Legacy released APIs unchanged and green (`test_exchange_backcompat.py` proves the
   legacy `load_templates_from_file` round-trip still builds the tree); the unreleased
   importer is removed.
4. `adr_exchange.schema.json` is generated, committed, and matches the Pydantic models;
   the drift-guard test passes.
5. Table text cells longer than 20 chars round-trip intact (no truncation); explicit
   `xaxis`/`yaxis` are honored over column-derived defaults.
6. `uv.lock` committed; `ruff format`/`ruff check`/`make smoketest`/`make check` green;
   new-line coverage ≥95% via focused runs; docs rewritten with a migration note from
   `import_json_items` to `import_from_json` and one runnable example.

## Final report
Summarize: files added/removed, the public API surface, how BC was preserved, test
results (focused), coverage of new lines, and any decision you had to make that wasn't
fully specified.
