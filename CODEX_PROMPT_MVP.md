# Codex Implementation Prompt — MVP: JSON Item Import on the ADR Front Door

Paste everything below the line into Codex. It is self-contained and authoritative.

---

You are implementing a feature in the **pydynamicreporting** repository
(`ansys-dynamicreporting-core`). Work autonomously and **do not stop to ask
questions** — every decision is already made in the specification files in the repo
root. If something is ambiguous, follow them; if still ambiguous, choose the option
that best preserves backwards compatibility and keeps the change minimal and additive,
then note it in your final summary.

## Read first (in the repo root)
1. `MVP_PLAN.md` — **the authoritative plan for THIS task.** Build exactly its
   components (§1), grounding (§2), build sequence (§3 = phases M0–M5), and
   Definition of Done (§4).
2. `ADR_EXCHANGE_SCHEMA.md` — the global JSON schema (the contract). **Authoritative.**
3. `AGENTS.md` — repo conventions (tooling, style, testing).

`IMPLEMENTATION_PLAN.md` describes the full end-state; use it only as background.

## Scope of THIS task (MVP only)
Deliver the original PR scope — **import report items from a JSON file** — built on the
**complete, all-encompassing Pydantic front door**, serverless backend only.

**In scope (MVP_PLAN.md §1 components C1–C9, build order M0–M5):**
- The complete exchange schema package `src/ansys/dynamicreporting/core/utils/exchange/`
  (envelope + all 8 item types + templates + sessions/datasets + versioning + tags +
  result + errors). Ship the **whole** front door, not a subset.
- The backend-agnostic importer core (`ExchangeImporter` + `ExchangeBackend` Protocol +
  `mapping/_common.py`).
- ONE backend adapter: `serverless/exchange_backend.py`, implemented **only** via the
  existing public `ADR.create_item` / `ADR.create_template` APIs.
- Public entry `ADR.import_from_json(path, *, on_error="collect") -> ImportResult`,
  replacing the unreleased `import_json_items`.
- Generated `adr_exchange.schema.json` + drift guard, tests, docs, lockfile.

**OUT of scope (do NOT start — this is MVP_PLAN.md §5, a later phase):**
- Rerouting `load_templates_from_file` / `load_templates` through the front door.
- `Service.import_from_json` / any server (REST) backend adapter.
- `export_to_json` / round-trip.
Leave all of those exactly as they are today.

## Non-negotiable guardrails
- **Additive only — do NOT modify existing models or validation pipelines.** Do not
  change `utils/report_objects.py`, `adr_item.py` (REST client) or
  `serverless/base.py`, `serverless/item.py`, `serverless/template.py` (serverless
  client). The front door sits on top and calls their **existing** public creation APIs;
  their validators still run underneath (intentional defense-in-depth).
- **Backwards compatibility is the top priority.** Every *released* public API stays
  byte-for-byte: `ADR.load_templates_from_file`/`load_templates`,
  `Template.to_json`/`to_dict`, `common_utils.populate_template`, and the whole
  `Service`/`adr_item`/`report_objects` surface. Only the **unreleased**
  `ADR.import_json_items`, `serverless/json_importer.py`, and
  `utils/json_importer_models.py` may be removed (MVP_PLAN.md §1 C9).
- **Source of truth = the Pydantic models.** The JSON Schema file is **generated** from
  `ExchangeDocument.model_json_schema()` via `scripts/gen_exchange_schema.py`; never
  hand-edit the generated `.json`.
- **Provable subset / anti-drift.** Add the drift-guard test (MVP_PLAN.md §2/§4):
  every first-class table field ∈ `adr_utils.table_attr`; `ItemType`/`TemplateType`
  maps in sync with backend registries; committed `adr_exchange.schema.json` ==
  regeneration. A stronger guard that imports the real product models
  (`C:\Program Files\ANSYS Inc\v271\ADR\nexus271\django\data\models.py`, `Item` at
  line 460) is gated under `@pytest.mark.ado_test` since that path isn't on CI.
- **Pydantic v2 only:** `ConfigDict`, `model_validator`, `Field(discriminator=...)`,
  `model_rebuild`, `model_validate`. No v1 APIs. Pin `pydantic>=2.13.4,<3`.
- **No hacks:** table arrays via `np.array(rows, dtype="float")` then fall back to
  `np.array(rows, dtype="S")` (auto-sized — never `"|S20"`); surface per-item failures
  in `ImportResult` (never silently swallow); honor explicit `xaxis`/`yaxis` over
  column-derived defaults; lazy-import the adapter inside `import_from_json` to avoid
  cycles.
- **Types:** specific types; no broad `Any` for the ADR handle (use `TYPE_CHECKING`
  forward refs); no `type: ignore`/`cast` to silence checkers.
- **Style/docs:** ruff-format + ruff-check clean; NumPy-style docstrings on public
  classes/methods; concise comments only where intent is non-obvious; no unrelated
  reformatting.
- **Lockfile:** after editing `pyproject.toml`, run `uv sync --upgrade --all-extras`
  and `uv lock`, and commit the updated `uv.lock` (CI runs `uv sync --frozen` + a lock
  check; a stale lock fails the build).

## Execute in phases (MVP_PLAN.md §3; commit at the end of each; keep each green)
**M0** deps + cleanup (regenerate `uv.lock`; delete the unreleased importer, its tests,
`import_json_items`, `json_importer.rst`) → **M1** complete schema package → **M2**
importer core + `mapping/_common.py` with a `FakeBackend` → **M3** serverless adapter +
`ADR.import_from_json` → **M4** schema artifact + drift guard → **M5** docs + migration
note + one runnable example.

At the end of **every** phase, run and make green:
```
uv run ruff format <changed paths>
uv run ruff check <changed paths>
make smoketest
uv run pytest tests/serverless/exchange -q        # plus the touched public-API test file
```
Do **not** run the full suite (`make test`). Use MagicMock for the serverless-adapter
unit tests; gate the real DB import behind `@pytest.mark.ado_test`. Commit per phase
with a clear subject + body (what/why/how verified) and end each commit message with the
repo's `Co-Authored-By` trailer.

## Acceptance criteria (MVP_PLAN.md §4 — Definition of Done)
1. `ADR.import_from_json(path)` validates an exchange document through the complete
   front door and persists items serverlessly via the existing creation/validation
   APIs, returning an `ImportResult` (`templates_created`, `items_saved`, `failures`,
   `root_guids`, `ok`); `on_error` supports `"collect"` (default) and `"raise"`.
2. The complete front door (all 8 item types + template tree + versioned envelope) is in
   place; `adr_exchange.schema.json` is generated, committed, and matches the models.
3. No existing REST/serverless model or validation pipeline was modified; the unreleased
   importer is removed; all released APIs remain green (`make smoketest`).
4. Long table cells (>20 chars) round-trip intact (no truncation); explicit axes are
   honored over column-derived defaults.
5. `uv.lock` committed; `ruff format`/`ruff check`/`make smoketest`/`make check` green;
   ≥95% new-line coverage via focused runs; docs rewritten with a migration note
   (`import_json_items` → `import_from_json`) and one runnable example.
6. Phase 2 work (template-import reroute, server backend, export) is **not** started.

## Final report
Summarize: files added/removed, the public API surface, proof that no existing model/
validation pipeline changed and BC held, focused test results, new-line coverage, and
any decision you had to make that the specs didn't fully cover.
