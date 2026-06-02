# MVP Plan — Ship the JSON Item Import on the Real Front Door

**Companion docs:** [`ADR_EXCHANGE_SCHEMA.md`](ADR_EXCHANGE_SCHEMA.md) (the contract) ·
[`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) (the full end-state).

This is the **pragmatic, shippable slice** of the full plan. It delivers the original
PR scope — *import report items from a JSON file* — but built on the **complete,
all-encompassing Pydantic front door** instead of the throwaway `json_importer_models`.
No hacks, no shortcuts in the foundation; we simply **defer the consumer rewiring**
(template imports, REST client, serverless client) to a clearly separated second phase.

## Guiding constraints (MVP)
1. **Additive only.** Do **not** modify the existing models or validation pipelines in
   the REST client (`utils/report_objects.py`, `adr_item.py`) or the serverless client
   (`serverless/base.py`, `serverless/item.py`, `serverless/template.py`). The front
   door sits *on top* and maps to their **existing public creation APIs**
   (`ADR.create_item` / `ADR.create_template`). Their validators still run underneath —
   intentional defense-in-depth, not duplication.
2. **Finish the real front door.** The schema package is the complete, versioned,
   all-encompassing front door from `ADR_EXCHANGE_SCHEMA.md` (all 8 item types +
   templates + envelope + versioning). We do **not** ship a partial schema.
3. **Use it in the import-items API.** Replace the unreleased `import_json_items` with
   `ADR.import_from_json` powered by the front door. That is the user-deliverable.
4. **No workarounds.** `dtype="S"` (no truncation), failures surfaced in a result (no
   silent swallow), lazy adapter imports to avoid cycles (a justified pattern, not a
   hack), `uv.lock` regenerated.
5. **Backwards compatibility stays top priority.** Released APIs are untouched in the
   MVP (`load_templates_from_file`, `Template.to_json`, all of `Service`/`adr_item`/
   `report_objects`). Only the **unreleased** importer is removed.

---

## 1. Integral components (the whole architecture, laid out first)

Build these in order; the first three are the foundation, all **new and additive**.

| # | Component | Path | New/Existing | Responsibility | Depends on |
| --- | --- | --- | --- | --- | --- |
| C1 | **Schema package** (the front door) | `utils/exchange/` | NEW | Canonical Pydantic v2 models: envelope, all item types, templates, sessions/datasets, versioning, tag/normalize, errors. Source of truth. | pydantic, stdlib, numpy only |
| C2 | **Importer core** | `utils/exchange/importer.py` + `mapping/_common.py` | NEW | Backend-agnostic orchestration: version check → build template tree → iterate items → collect failures → `ImportResult`. Defines `ExchangeBackend` Protocol. | C1 |
| C3 | **Serverless backend adapter** | `serverless/exchange_backend.py` | NEW | Implements `ExchangeBackend` by calling the **existing** `ADR.create_item`/`create_template`. The only serverless-specific code. | C1, C2, existing `serverless` public API |
| C4 | **Public entry** | `serverless/adr.py::import_from_json` | NEW method | Wires C3 into C2; returns `ImportResult`. Lazy-imports C3. Replaces `import_json_items`. | C2, C3 |
| C5 | **Result & errors** | `utils/exchange/result.py`, `errors.py` | NEW | `ImportResult`, `ItemFailure`; `ExchangeError`/`ExchangeValidationError`/`ExchangeVersionError`. | — |
| C6 | **Schema artifact + drift guard** | `scripts/gen_exchange_schema.py`, `adr_exchange.schema.json`, drift test | NEW | Generate JSON Schema from the models; prove schema ⊆ canonical ADR fields. | C1 |
| C7 | **Dependency + lockfile** | `pyproject.toml`, `uv.lock` | EDIT | `pydantic>=2.13.4,<3`; regenerate lock. | — |
| C8 | **Docs + example** | `doc/source/serverless/exchange.rst` (+ migration note) | NEW/EDIT | User guide for `import_from_json`; generated schema ref; one runnable example. | C4 |
| C9 | **Removals (unreleased)** | `serverless/json_importer.py`, `utils/json_importer_models.py`, their tests + `import_json_items` + `json_importer.rst` | DELETE | Replaced by C1–C4. | — |

**Dependency direction (no cycles):** `utils/exchange/*` (C1, C2, C5, C6) imports only
pydantic/stdlib/numpy. C3 imports the core + the existing serverless public API. C4
imports C3 **lazily inside the method**. Nothing in the existing models imports the
front door.

**`ExchangeBackend` Protocol (C2)** — the seam that keeps the MVP one-backend while the
full plan adds the server backend later without touching the core:
```python
class ExchangeBackend(Protocol):
    @property
    def logger(self): ...
    def ensure_ready(self) -> None: ...
    def build_template(self, model: TemplateModel, parent: Any) -> Any: ...   # uses create_template
    def save_item(self, model: ItemModel, doc_tags: str) -> Any: ...          # uses create_item (+ existing validators)
```

---

## 2. Canonical grounding (provable subset, not a copy)

Schema fields are a strict subset of the real product models — verified against
`nexus271/django/data/models.py`:

| Canonical `data.models.Item` field (models.py:460) | Front-door schema | MVP mapping |
| --- | --- | --- |
| `name` | `ItemModelBase.name` | `create_item(name=)` |
| `source` | `ItemModelBase.source` | item `source` |
| `sequence` | `ItemModelBase.sequence` | item `sequence` |
| `tags` | `ItemModelBase.tags` (objects → string) | `create_item(tags=)` |
| `type` | discriminator `item_type` | item class selection |
| `payloaddata` | per-type `value`/`columns+rows`/`nodes`/`path` | `content=` (existing validators run) |
| `categories` | `ItemModelBase.categories: list[str]` (optional) | existing `add_category` (no model change) |
| `width`/`height` | — (derived by ADR from image) | not user-supplied |
| `date`/`guid`/`session`/`dataset` | — (server/defaults) | backend defaults |

Table display fields are a curated subset of `adr_utils.table_attr`; the rest stay
reachable via `properties[]`. **Drift guard (C6):** assert every first-class table field
∈ `table_attr` and every `ItemType`/`TemplateType` ∈ the backend registries. A stronger
guard that imports the real `data.models` runs only when the install is present (gate
under `ado_test`), since `nexus271` isn't on the CI path.

---

## 3. MVP build sequence (each step ends green; commit per step)

> Green = `uv run ruff format`/`ruff check` on changed paths + `make smoketest` +
> focused `uv run pytest tests/serverless/exchange -q`. Never run the full suite.

- **M0 — Deps & cleanup (C7, C9).** Pin `pydantic>=2.13.4,<3`; `uv sync --upgrade
  --all-extras && uv lock`; commit `uv.lock`. Delete the unreleased importer modules,
  their tests, `import_json_items`, and `json_importer.rst`. Smoketest green.
- **M1 — Schema package (C1, C5).** `version.py`, `enums.py`, `errors.py`, `tags.py`,
  `schema.py` (envelope + all 8 item models + `TemplateModel` + session/dataset +
  legacy aliases `src→path`, top-level `columns/rows`, default `schema_version`),
  `result.py`. Unit tests for every model, discriminators, versioning, tag coercion,
  extensibility (`extra` preserved). This is the **complete** front door.
- **M2 — Importer core (C2).** `ExchangeBackend` Protocol + `ExchangeImporter`
  (`import_document`/`import_file`) + `mapping/_common.py` (`rows_to_array` with
  `dtype="S"`, `column_labels`, `derive_axes` honoring explicit axes, `flatten_tree`,
  `apply_properties` with method-guard + name-based logging). Test with a `FakeBackend`:
  default-root creation, nested templates parent-first, tag merge, `on_error`
  collect/raise, `ImportResult` counts.
- **M3 — Serverless adapter + entry (C3, C4).** `ServerlessExchangeBackend` (class
  lookup tables → `create_item`/`create_template`; table meta; source/sequence/tags;
  optional `categories`). `ADR.import_from_json(path, *, on_error="collect") ->
  ImportResult`. MagicMock unit tests for every item type + one `@pytest.mark.ado_test`
  end-to-end import against a real serverless DB.
- **M4 — Schema artifact + drift guard (C6).** `scripts/gen_exchange_schema.py`,
  commit `adr_exchange.schema.json`, `make schema`, drift-guard test (incl. committed
  artifact == regeneration).
- **M5 — Docs (C8).** `exchange.rst` user guide + generated schema reference + a
  migration note (`import_json_items` → `import_from_json`) + one runnable example;
  wire into the toctrees. Final `make check`.

**MVP done = deliverable:** a user calls
`adr.import_from_json("report.json")` → the complete front door validates an exchange
document (items, optional template tree) → items are persisted serverlessly through the
existing creation/validation APIs → an `ImportResult` reports what was created and any
per-item failures. No existing pipeline was modified.

---

## 4. MVP test plan & Definition of Done

| Target | File | Cases |
| --- | --- | --- |
| schema | `tests/serverless/exchange/test_schema.py` | all 8 item types valid/invalid; discriminator failure; table top-level vs `data`; `src→path`; tree recursion/defaults; template recursion; version default/major-reject/minor-accept; `extra` kept. |
| tags | `test_tags.py` | dict/list/str/scalar/None (closes prior coverage gap). |
| core | `test_importer_core.py` | FakeBackend: default root, nested templates, tag merge, `on_error`, result counts/`ok`. |
| common | `test_mapping_common.py` | float vs **`dtype="S"`** long-label round-trip (no truncation); explicit axes win; property guards; flatten_tree. |
| serverless adapter | `test_exchange_backend_serverless.py` | per-type class lookup; table meta; source/sequence/tags/categories; MagicMock ADR. |
| public API | `tests/serverless/test_adr.py` | `import_from_json` returns `ImportResult` (monkeypatched) + `ado_test` end-to-end. |
| drift guard | `test_schema_drift_guard.py` | table fields ⊆ `table_attr`; enums ⊆ registries; artifact matches. |

**DoD:** `import_from_json` works serverlessly and returns `ImportResult`; the complete
front door is in place; unreleased importer removed; existing REST/serverless
models/validation untouched; `uv.lock` committed; ruff/format/smoketest/check green;
≥95% new-line coverage via focused runs; docs + example shipped; long table cells
round-trip intact; explicit axes honored.

---

## 5. Phase 2 — Rewire the three consumers through the front door (post-MVP)

Only after **all item-import cases are done and shipped (MVP)**. Each step routes an
existing entry point's *validation/parsing* through the front door while **preserving
its public signature and behavior**; the existing creation APIs and validators remain.

1. **Template imports.** Reroute `ADR.load_templates_from_file`/`load_templates`:
   convert the legacy GUID-keyed `Template.to_json` format into `TemplateModel`s
   (`_legacy_templates_to_models`) and feed the **same `ExchangeImporter`/serverless
   adapter**, so template construction has one code path. Signatures frozen; legacy
   fixtures must still pass (`test_exchange_backcompat.py`). `Template.to_json` round-trip
   unaffected.
2. **REST client (`Service`).** Add `Service.import_from_json` via a new
   `ServerExchangeBackend` (`_exchange_backend_server.py`) that implements the same
   `ExchangeBackend` Protocol using the existing `Service.create_item` /
   `adr_item.Item` dispatch (`item_text`/`item_table`/… → `set_payload_*`). No change to
   `report_objects`/`adr_item` internals. Now both backends share one core and one schema.
3. **Serverless client convergence + round-trip.** Add `export_to_json` on both backends
   (`ExchangeExporter`: backend objects → `ExchangeDocument` → JSON) and a round-trip
   test (import → export → re-import equality). This makes the front door bidirectional
   and lets new serverless creation flows standardize on it.

After Phase 2, **all three** import paths (items, templates, REST) enter through the one
Pydantic front door, satisfying the "single common interface and schema" goal — with the
existing models/validators still intact beneath, ready for a later, separate
consolidation if desired.

---

## 6. Risks & mitigations
| Risk | Mitigation |
| --- | --- |
| Double validation (front door + existing) looks redundant | Intentional: front door = app contract; existing validators = storage guarantee. Documented; no perf concern at import scale. |
| Import cycles | Core is dependency-free; adapter imported lazily in the entry method. |
| `nexus271` models not on CI | Drift guard anchors to in-repo `table_attr`/classes; real-model guard gated under `ado_test`. |
| Scope creep into Phase 2 | Protocol seam (C2) makes the second backend purely additive; MVP ships without it. |
| Pydantic v3 | pin `<3` + CI lock check. |

**MVP delivers the original PR scope properly; Phase 2 fulfills the unification — with no existing model or validation pipeline touched until then.**
