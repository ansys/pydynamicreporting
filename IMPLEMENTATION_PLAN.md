# Implementation Plan — Unified ADR Exchange Import/Export

**Companion doc:** [`ADR_EXCHANGE_SCHEMA.md`](ADR_EXCHANGE_SCHEMA.md) (the schema is the contract; read it first).

**Goal (locked design decisions):**
- **Unified core + single entry:** one shared schema + validation + orchestration core; one public `import_from_json` on both backends.
- **Pydantic as canonical front-door:** the exchange models are the source of truth; both backends *map onto* them.
- **Both backends now:** serverless (`ADR`) **and** server/REST (`Service`).
- **Items + templates together:** the schema and importer cover report structure and content; existing import code is **rewritten** to route through the new core.
- **Backwards compatibility is the top constraint:** all *released* public APIs keep working (shims where internals change). The **unreleased** `import_json_items` and its modules are removed/replaced.

---

## 0. Decisions already made (do not re-ask — implement as written)

1. **Public entry point:** `import_from_json(path, *, on_error="collect") -> ImportResult` on `serverless.ADR` and on `Service`. Also `export_to_json(path, *, root=None)` (Phase 5).
2. **Removed (unreleased):** `serverless/json_importer.py`, `utils/json_importer_models.py`, `ADR.import_json_items`, and their tests/docs. Replaced by the exchange package.
3. **Preserved (released, BC):** `Template.to_json`/`to_dict`, `ADR.load_templates_from_file`/`load_templates`, `common_utils.populate_template`, the entire `Service`/`adr_item`/`report_objects` public surface. `load_templates*` is **re-implemented internally** to convert the legacy guid-keyed format into `TemplateModel`s and feed the shared core (one orchestration path, two input formats).
4. **Legacy field aliases:** the exchange schema accepts `src` (→`path`) and top-level table `columns`/`rows` so current feature-branch payloads still validate (deprecation-warned).
5. **Dependency:** `pydantic>=2.13.4,<3` in `[project.dependencies]`; **`uv.lock` regenerated and committed**.
6. **Table dtype:** `np.array(rows, dtype="S")` (auto-sized), never `"|S20"`.
7. **Error policy:** `on_error="collect"` (default) gathers per-item failures into `ImportResult.failures` and continues; `on_error="raise"` fails fast. No silent swallowing — failures are always in the result.
8. **Logging:** reuse `adr_utils.get_logger`. Item-level failure logs use `name`, not `id`.

---

## 1. New package layout

```
src/ansys/dynamicreporting/core/utils/exchange/          # backend-AGNOSTIC (pydantic + stdlib + numpy only)
  __init__.py            # re-exports: ExchangeDocument, ITEM/TEMPLATE models, SCHEMA_VERSION, errors, ImportResult
  version.py             # SCHEMA_VERSION = "1.0"; SUPPORTED_MAJOR = 1; check_version(doc_version)
  enums.py               # ItemType, TemplateType (str enums mirroring backend types)
  errors.py              # ExchangeError, ExchangeValidationError, ExchangeVersionError
  tags.py                # normalize_tags(raw) -> str  (extracted from current importer; single home)
  schema.py              # ALL Pydantic v2 models (envelope, items, templates, session, dataset)
  result.py              # ImportResult, ItemFailure (dataclasses)
  importer.py            # ExchangeImporter + ExchangeBackend Protocol  (orchestration core)
  exporter.py            # ExchangeExporter (Phase 5)
  adr_exchange.schema.json   # GENERATED at build via scripts/gen_exchange_schema.py
  mapping/
    __init__.py
    _common.py           # shared helpers: rows->np.array, tree flatten, property apply, column labels

src/ansys/dynamicreporting/core/serverless/
  exchange_backend.py    # ServerlessExchangeBackend(ExchangeBackend) -> uses ADR.create_item/create_template

src/ansys/dynamicreporting/core/
  _exchange_backend_server.py   # ServerExchangeBackend(ExchangeBackend) -> uses Service/adr_item.Item
```

**Dependency direction (no cycles):**
`utils/exchange/*` imports only pydantic/stdlib/numpy. Each backend module imports
`utils/exchange` (one-way). `ADR.import_from_json` / `Service.import_from_json` import
their backend adapter **lazily inside the method** (as `import_json_items` does today)
to avoid import cycles.

---

## 2. File-by-file specification

### 2.1 `utils/exchange/version.py`
```python
SCHEMA_VERSION = "1.0"
SUPPORTED_MAJOR = 1
def parse_version(v: str) -> tuple[int, int]   # "1.3" -> (1,3); raises ExchangeVersionError on bad form
def check_version(v: str, logger) -> None       # major>SUPPORTED_MAJOR -> raise; minor newer -> log info
```

### 2.2 `utils/exchange/enums.py`
```python
class ItemType(str, Enum):  TEXT="text"; HTML="html"; TABLE="table"; TREE="tree"
                            IMAGE="image"; ANIMATION="animation"; SCENE="scene"; FILE="file"
class TemplateType(str, Enum):  BASIC="basic"; PANEL="panel"; BOX="box"; TABS="tabs"; ...  # all §5 values
# report_type strings: TEMPLATE_REPORT_TYPE = {TemplateType.BASIC: "Layout:basic", ...}
```
Mirror exactly the serverless `ItemType` and template `report_type` strings. A
drift-guard test asserts these maps stay in sync with the backend registries.

### 2.3 `utils/exchange/tags.py`
Move the current `_normalize_tags`/`_build_tags` logic here as free functions
`normalize_tags(raw)` and `combine_tags(*parts)`. Single home, reused by both backends
and the schema's tag validator. Add the missing test for the scalar branch.

### 2.4 `utils/exchange/schema.py` (the front-door — see schema doc §3–§5)
- `TagsField = Annotated[list[dict[str, Any]], BeforeValidator(_coerce_tags)]`
- `ItemModelBase(BaseModel)` + `TextItem/HTMLItem/TableItem/TreeItem/ImageItem/AnimationItem/SceneItem/FileItem`
- `ItemModel = Annotated[Union[...8...], Field(discriminator="item_type")]`
- `TableColumn`, `TableContent` (internal), `TreeNode` (recursive, `model_rebuild()`)
- `TemplateModel` (single, recursive `children`)
- `SessionModel`, `DatasetModel`
- `ExchangeDocument` with `from_json_file(cls, path)` and `from_dict(cls, data)` classmethods
- Legacy before-validators: `src→path`, top-level `columns/rows→data`, missing `schema_version→"1.0"`
- `ConfigDict(extra="allow")` everywhere; NumPy-style docstrings on every public model

### 2.5 `utils/exchange/result.py`
```python
@dataclass
class ItemFailure:  index:int; name:str; item_type:str; error:str
@dataclass
class ImportResult:
    schema_version:str; app_id:str
    templates_created:int; items_saved:int
    failures:list[ItemFailure]
    root_guids:list[str]
    @property
    def ok(self)->bool: return not self.failures
```

### 2.6 `utils/exchange/importer.py` (orchestration core — shared by both backends)
```python
class ExchangeBackend(Protocol):
    def ensure_ready(self) -> None: ...
    def ensure_session_dataset(self, doc: ExchangeDocument) -> None: ...
    def create_template(self, model: TemplateModel, parent: Any) -> Any: ...
    def save_item(self, model: ItemModel, doc_tags: str) -> Any: ...   # create+populate+persist
    @property
    def logger(self): ...

class ExchangeImporter:
    def __init__(self, backend: ExchangeBackend): ...
    def import_document(self, doc: ExchangeDocument, *, on_error="collect") -> ImportResult:
        # 1) check_version; 2) backend.ensure_ready/session_dataset
        # 3) doc_tags = combine document tags; build root template(s) from doc.templates
        #    (default basic root named app_id if none); recurse children parent-first
        # 4) for each item: try backend.save_item(item, doc_tags); on error -> collect/raise
        # 5) return ImportResult
    def import_file(self, path, *, on_error="collect") -> ImportResult:
        return self.import_document(ExchangeDocument.from_json_file(path), on_error=on_error)
```
**All envelope handling, version checks, template-tree building, tag merging, item
iteration, and error collection live here once.** This is the answer to concern 1.

### 2.7 `utils/exchange/mapping/_common.py`
Backend-neutral helpers reused by both adapters:
- `rows_to_array(rows) -> np.ndarray`  (float then `dtype="S"` fallback)
- `column_labels(columns) -> list[str]`, `derive_axes(columns, xaxis, yaxis)`
- `flatten_tree(nodes) -> list[dict]`  (the current `_flatten_tree_node`, hardened)
- `apply_properties(setter, properties)`  (method-guard, `_`-key guard, name-vs-id logging)

### 2.8 `serverless/exchange_backend.py`
```python
class ServerlessExchangeBackend:
    def __init__(self, adr): self._adr = adr; self._logger = get_logger()
    def ensure_ready(self): self._adr.ensure_setup()
    def create_template(self, model, parent):
        cls = _SERVERLESS_TEMPLATE_CLASS[model.template_type]
        t = self._adr.create_template(cls, name=model.name, parent=parent, tags=combine_tags(...))
        # set params/html/column_count/filters/sort via model
        t.save(); return t
    def save_item(self, model, doc_tags):
        cls = _SERVERLESS_ITEM_CLASS[model.item_type]   # String/HTML/Table/Tree/Image/Animation/Scene/File
        content = _content_for(model)                   # value | np.array | flattened tree | path
        item = self._adr.create_item(cls, name=model.name, content=content,
                                     tags=combine_tags(doc_tags, model.tags))
        apply_properties(item.__setattr__, model.properties)
        if model.item_type == "table": _set_table_meta(item, model)
        item.source = model.source; item.sequence = model.sequence
        item.save(); return item
```
`_SERVERLESS_ITEM_CLASS` / `_SERVERLESS_TEMPLATE_CLASS` are the only backend-specific
lookup tables. Imports `from .item import String, HTML, Table, ...` and `from .template import BasicLayout, ...`.

### 2.9 `_exchange_backend_server.py`
```python
class ServerExchangeBackend:
    def __init__(self, service): self._service = service; self._logger = service.logger
    def create_template(self, model, parent):
        # use service template-creation API (adr_report / server template objects),
        # set report_type, params (HTML/column_count), item_filter, sort_*; attach to parent
    def save_item(self, model, doc_tags):
        item = self._service.create_item(obj_name=model.name, source=model.source)
        # set item.item_text/item_table/item_image/... = content   (triggers push)
        # set table props via item.<attr> (-> table_dict); item.set_tags(combine_tags(...))
```
Reuses the existing `adr_item.Item.__setattr__` dispatch (lines 489–514). No changes to
`adr_item`/`report_objects` public behavior.

### 2.10 `serverless/adr.py` — public method (replaces `import_json_items`)
```python
def import_from_json(self, json_file_path: str | Path, *, on_error: str = "collect") -> ImportResult:
    """Import an ADR exchange JSON document into this serverless database."""
    from .exchange_backend import ServerlessExchangeBackend
    from ..utils.exchange import ExchangeImporter
    return ExchangeImporter(ServerlessExchangeBackend(self)).import_file(json_file_path, on_error=on_error)
```
Re-implement `load_templates(templates: dict)` to convert the legacy format into
`TemplateModel`s (`_legacy_templates_to_models`) and call the same
`ExchangeImporter`/backend, so there is **one** template-building path. Public signature
and behavior of `load_templates_from_file` unchanged.

### 2.11 `adr_service.py` — public method (server)
```python
def import_from_json(self, json_file_path, *, on_error="collect") -> ImportResult:
    from ._exchange_backend_server import ServerExchangeBackend
    from .utils.exchange import ExchangeImporter
    return ExchangeImporter(ServerExchangeBackend(self)).import_file(json_file_path, on_error=on_error)
```

### 2.12 `scripts/gen_exchange_schema.py` + Makefile target
`uv run python scripts/gen_exchange_schema.py` writes `adr_exchange.schema.json` from
`ExchangeDocument.model_json_schema()`. Add `make schema` and a CI check that the
committed file matches regeneration (drift guard for the JSON artifact).

---

## 3. Backwards-compatibility matrix

| Surface | Status | Action |
| --- | --- | --- |
| `ADR.load_templates_from_file` / `load_templates` | released | **Keep signature+behavior**; reroute internals through core. Regression tests must still pass with legacy fixtures. |
| `Template.to_json` / `to_dict` | released | Unchanged. Round-trip preserved. |
| `common_utils.populate_template` | released | Keep (used by legacy path + server). May gain a sibling, not a replacement. |
| `Service` / `adr_item` / `report_objects` public API | released | Unchanged. Server adapter only *calls* them. |
| `ADR.import_json_items` | **unreleased** | **Remove.** Replaced by `import_from_json`. |
| `utils/json_importer_models`, `serverless/json_importer` | **unreleased** | **Remove.** Replaced by `utils/exchange`. |

A dedicated test module asserts every legacy entry point still imports and behaves
(BC gate). `make smoketest` must pass.

---

## 4. Phasing (each phase ends green: `ruff format` + `ruff check` + focused tests + `make smoketest`; commit per phase; regenerate `uv.lock` in Phase 0)

- **Phase 0 — Deps & cleanup.** Bump pin to `pydantic>=2.13.4,<3`; `uv sync --upgrade --all-extras && uv lock`; commit `uv.lock`. Delete the three unreleased files + their tests + `import_json_items` + the old `json_importer.rst`. Smoketest green.
- **Phase 1 — Schema package.** `version`, `enums`, `errors`, `tags`, `schema`, `result`. Unit tests for validation, discriminators, versioning, legacy aliases, extensibility. Drift-guard test (schema fields ⊆ `table_attr`/item fields; enum maps ⊆ backend registries).
- **Phase 2 — Importer core.** `importer.py` + `mapping/_common.py` with a `FakeBackend` for pure-unit orchestration tests (template tree, tag merge, error collect/raise, result counts). No backend yet.
- **Phase 3 — Serverless backend.** `serverless/exchange_backend.py` + `ADR.import_from_json` + reroute `load_templates`. MagicMock unit tests + `@pytest.mark.ado_test` integration test. Legacy template BC tests still pass.
- **Phase 4 — Server backend.** `_exchange_backend_server.py` + `Service.import_from_json`. MagicMock unit tests + integration test.
- **Phase 5 — Export (round-trip).** `exporter.py` + `export_to_json` on both backends (items+templates → ExchangeDocument). Round-trip test: import → export → re-import equality. *(If time-boxed, Phase 5 may ship in a follow-up; schema is already bidirectional.)*
- **Phase 6 — Docs & schema artifact.** Rewrite `doc/source/serverless/json_importer.rst` → `exchange.rst` (user guide, generated schema reference, migration note from `import_json_items`). `scripts/gen_exchange_schema.py` + `make schema`. One runnable example.
- **Phase 7 — Hardening.** Coverage ≥95% on new lines (focused runs only). Final `make check`.

---

## 5. Test plan (meaningful, non-duplicated, non-flaky; mocks for unit, `ado_test` for integration)

| Module under test | File | Key cases |
| --- | --- | --- |
| `schema.py` | `tests/serverless/exchange/test_schema.py` | each item type valid/invalid; discriminator failure; table top-level vs `data`; `src→path`; tree recursion+defaults; template recursion; version default/major-reject/minor-accept; `extra` preserved; tags coercion (dict/list/str). |
| `tags.py` | `test_tags.py` | all branches incl. **scalar** (closes prior gap). |
| `importer.py` | `test_importer_core.py` | FakeBackend: default root creation; nested templates parent-first; doc+item tag merge; `on_error` collect vs raise; ImportResult counts/`ok`. |
| `mapping/_common.py` | `test_mapping_common.py` | float vs **`dtype="S"`** (long-label round-trip, no truncation); axis derive vs explicit; property method-guard + `_`-key guard; flatten_tree keys/levels. |
| serverless backend | `test_exchange_backend_serverless.py` | class lookup per type; table meta; source/sequence; tags; MagicMock ADR. |
| server backend | `test_exchange_backend_server.py` | `item_*` dispatch per type; table props→`table_dict`; `set_tags`; MagicMock Service. |
| public API | `tests/serverless/test_adr.py`, `tests/test_service.py` | `import_from_json` delegates+returns ImportResult (monkeypatched); `ado_test` end-to-end. |
| BC | `test_exchange_backcompat.py` | `load_templates_from_file` legacy fixture still builds the tree; `Template.to_json` round-trip unaffected. |
| drift guard | `test_schema_drift_guard.py` | every first-class table field ∈ `table_attr`; `ItemType`/`TemplateType` maps ∈ backend registries; committed `adr_exchange.schema.json` == regenerated. |

Run focused: `uv run pytest tests/serverless/exchange -q` (+ the two public-API files). Do **not** run the full suite.

---

## 6. Risks & mitigations

| Risk | Mitigation |
| --- | --- |
| Import cycles (exchange ↔ backends) | exchange core is dependency-free; backends import core; public methods import adapters lazily. |
| `data.models` not in repo | anchor drift guard to in-repo `table_attr` + serverless `Item`/`Template` classes + `adr_item`/`report_objects`, not Django models. |
| Server push side effects in unit tests | MagicMock `Service`/`serverobj`; integration only under `ado_test`. |
| Breaking the legacy template round-trip | BC test module with legacy fixtures; `load_templates*` signatures frozen. |
| Pydantic v3 surprise | pin `<3`; CI lock check. |
| Scope creep (Phase 5 export) | export is isolated; may follow in a second PR without affecting import. |

---

## 7. Definition of done
- `import_from_json` works on both `ADR` and `Service`; returns `ImportResult`.
- One schema (`ADR_EXCHANGE_SCHEMA.md` + generated `.json`), one importer core, two thin backends.
- All legacy released APIs unchanged and green; unreleased importer removed.
- `uv.lock` committed; `ruff format`/`ruff check`/`make smoketest`/`make check` green; new-line coverage ≥95%.
- Docs rewritten; one runnable example; migration note present.
