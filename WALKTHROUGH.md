# Walkthrough — JSON Report‑Item Importer

A from‑scratch tour of every change on `feat/import-report-items-as-json`, written for a reviewer
who has **not** seen this codebase. Read top to bottom; you should be able to review the change
without opening the source. Line numbers are clickable links.

---

## 0. The big picture

**Goal:** let a user hand ADR a single JSON file that describes a bunch of “report items”
(paragraphs of text, tables, images, files, 3‑D scenes, trees), and have ADR validate it, build a
report container, and store every item in the database.

**The data flow:**

```
report_items.json
      │
      ▼
ReportItemsModel.from_json_file()        ← json_importer_models.py  (VALIDATE with Pydantic)
      │  (a clean, type-checked Python object)
      ▼
ADR.import_json_items(path)              ← adr.py  (the public entry point a user calls)
      │  delegates to
      ▼
ServerlessReportItemImporter             ← json_importer.py  (TRANSLATE + SAVE)
      │  - make a default report template
      │  - for each item: convert it to the matching ADR object and .save() it
      ▼
ADR serverless database (Django ORM)
```

Two new source files do the work, one existing file gets a small public method, one dependency is
added, plus docs and tests. Think of it as **two layers**:

1. **Validation layer** (`json_importer_models.py`) — “is this JSON well‑formed?” Uses **Pydantic**.
2. **Translation layer** (`json_importer.py`) — “turn the validated JSON into ADR objects and save them.”

The layers are split on purpose: the validation models live in `utils/` so a *future* server‑side
importer can reuse the exact same schema.

---

## 1. A 60‑second Pydantic primer (needed for file #1)

[Pydantic](https://docs.pydantic.dev/latest/) is a data‑validation library. You declare a class with
typed fields; Pydantic checks incoming data against those types and gives you a normal Python object
(or raises `ValidationError`). Key v2 features used here:

- **`class Foo(BaseModel)`** — declares a validated model. `name: str` means “`name` is required and
  must be a string.” `x: int = 0` means “optional, default 0.”
- **`model_config = ConfigDict(extra="allow")`** — by default Pydantic *rejects* unknown fields;
  `extra="allow"` keeps them instead. Used so JSON can carry extra metadata without breaking.
- **Discriminated union** — when a list can hold several shapes, you can tell Pydantic which field
  decides the type. Here `item_type` is the discriminator: `"text"` → `TextItemModel`,
  `"table"` → `TableItemModel`, etc. This is faster and gives clearer errors than “try each in turn.”
- **`@model_validator(mode="before")`** — a hook that runs **before** normal field validation, so you
  can reshape raw input (used to accept two different table layouts).
- **`model_rebuild()`** — finalizes a model that references itself (a tree node contains tree nodes).
- **`model_validate(data)`** — the v2 way to build a model from a dict (v1 called this `parse_obj`).

That’s everything you need to read file #1.

---

## 2. `src/ansys/dynamicreporting/core/utils/json_importer_models.py` (the schema, +181)

This file defines *what a valid JSON payload looks like*. Nothing here touches the database.

**Module docstring** [json_importer_models.py:23](src/ansys/dynamicreporting/core/utils/json_importer_models.py:23)
states the intent: this is the **single shared place** for JSON import validation, meant for both
server and serverless importers.

**Imports** [:30‑36](src/ansys/dynamicreporting/core/utils/json_importer_models.py:30): standard
library (`json`, `pathlib`, `typing`) plus the Pydantic pieces. `from __future__ import annotations`
[:30] lets annotations be lazy strings (so `str | Path` works on Python 3.10).

### The models, one by one

**`ItemModel`** [:39‑45](src/ansys/dynamicreporting/core/utils/json_importer_models.py:39) — the base
every item shares:
```python
model_config = ConfigDict(extra="allow")   # keep unknown JSON keys
name: str                                   # required
tags: List[Dict[str, Any]]                  # required: a list of {key: value} objects
properties: Optional[List[Dict[str, Any]]] = None   # optional styling list
```
So every item must have a `name` and a `tags` list, and may have a `properties` list. Because
`extra="allow"`, an item can also carry fields not declared here (e.g. a top‑level `plot`) — *Pydantic
keeps them, but the importer may or may not use them* (this is the source of REVIEW Medium‑3).

**`TableColumnModel`** [:48‑52]: a column described as an object — `name` and `type`, both required.

**`TableContentModel`** [:55‑60]: the body of a table — `columns` (list of either a
`TableColumnModel` *or* a plain string; defaults to empty) and `rows` (list of rows, required).
`Union[TableColumnModel, str]` is what makes both `"X"` and `{"name": "X", "type": "float"}` valid
column entries.

**`TableItemModel`** [:63‑89]: a table item. Declares `item_type: Literal["table"] = "table"` (the
discriminator value) and `data: TableContentModel`. The interesting part is the **before‑validator**
[:69‑89]:
```python
@model_validator(mode="before")
@classmethod
def _validate_table_content_shape(cls, values):
    if not isinstance(values, dict): return values   # nothing to do
    if "data" in values:            return values     # already in {data:{columns,rows}} form
    columns = values.get("columns"); rows = values.get("rows")
    if columns is not None and rows is not None:       # top-level form → wrap into data{}
        values = dict(values)
        values["data"] = {"columns": columns, "rows": rows}
    return values
```
**Why it exists:** the sample JSON puts `columns`/`rows` at the *top level* of the table item, but the
model stores them under `data`. This hook accepts **either** shape and normalizes the top‑level shape
into `data` *before* validation. If `data` is already present it’s left untouched (so an explicit
`data` wins over stray top‑level `columns`/`rows` — proven by a test).

**`TextItemModel`** [:92‑96] — `item_type="text"` + required `value: str` (the paragraph/HTML string).
**`ImageItemModel`/`FileItemModel`/`SceneItemModel`** [:99‑117] — identical shape: a discriminator and
a required `src: str` (a path to the file on disk).

**`TreeNodeModel`** [:120‑125] — a recursive node: a `name` plus `children`, where each child is again
a `TreeNodeModel`. `List["TreeNodeModel"]` is a **forward reference** (the class refers to itself by
name because it isn’t finished being defined yet).
**`TreeContentModel`** [:128‑132] — wraps `nodes: List[TreeNodeModel]`.
**`TreeItemModel`** [:135‑139] — `item_type="tree"` + `data: TreeContentModel`.

**`TreeNodeModel.model_rebuild()`** [:142] — required call that resolves the forward reference now that
the class exists. Without it Pydantic can’t finish building the recursive type.

**`ReportItemModel`** [:144‑154] — the union of all six item models, tagged by `item_type`:
```python
ReportItemModel = Annotated[
    Union[TableItemModel, TextItemModel, ImageItemModel,
          FileItemModel, SceneItemModel, TreeItemModel],
    Field(discriminator="item_type"),
]
```
This is the discriminated union: given `{"item_type": "image", ...}` Pydantic immediately knows to
build an `ImageItemModel`.

**`ReportItemsModel`** [:157‑170] — the **top‑level payload**:
```python
app_id: str                      # names the generated report/template
tags: List[Dict[str, Any]]       # report-level tags
items: List[ReportItemModel]     # the items, each validated via the union above

@classmethod
def from_json_file(cls, file_path):
    with Path(file_path).open("r", encoding="utf-8") as stream:
        raw_payload = json.load(stream)
    return cls.model_validate(raw_payload)
```
`from_json_file` is the **one call** the rest of the system uses: open the file (UTF‑8), parse JSON,
validate. A missing file raises `FileNotFoundError`; bad JSON raises `json.JSONDecodeError`; a
schema violation raises `pydantic.ValidationError` — all three are covered by tests and all three are
intentionally allowed to propagate.

**`__all__`** [:173‑181] — the module’s advertised public names. (REVIEW Low‑4: it’s missing a few
public models and isn’t sorted — cosmetic.)

---

## 3. `src/ansys/dynamicreporting/core/serverless/json_importer.py` (the importer, +432)

This file turns a validated `ReportItemsModel` into saved ADR objects. To follow it you need three
facts about the existing ADR API it builds on:

- **`adr.create_template(BasicLayout, name=…, parent=…, tags=…)`** creates a report container
  ([adr.py:999](src/ansys/dynamicreporting/core/serverless/adr.py:999)).
- **`adr.create_item(String|Table|Image|…, name=…, content=…, tags=…)`** creates one item
  ([adr.py:956](src/ansys/dynamicreporting/core/serverless/adr.py:956)); you then call `.save()` on it.
- **Tables** store extra display attributes (`labels_row`, `xaxis`, `yaxis`, `plot`, `format`, `xtitle`,
  …). The full set lives in `table_attr`
  ([adr_utils.py:55](src/ansys/dynamicreporting/core/adr_utils.py:55)). `Table.save()` pickles whatever
  of those attributes are set ([item.py:777](src/ansys/dynamicreporting/core/serverless/item.py:777)).
  The serverless item is a plain (non‑slotted) dataclass, so you can `setattr` any of these names onto
  it and `save()` will pick them up — that’s the mechanism the importer relies on.

### Class and constructor

**`ServerlessReportItemImporter`** [json_importer.py:51‑57](src/ansys/dynamicreporting/core/serverless/json_importer.py:51)
— class docstring explains it reads JSON, makes a `BasicLayout`, and persists items.

**`__init__`** [:59‑77]: stores the ADR client, raises `ValueError` if it’s `None`, initializes
`template_tags = ""`, and grabs the shared logger. (REVIEW Low‑4: `adr: Any` could be typed `"ADR"`.)

### Tag handling

**`_normalize_tags(raw_tags)`** [:79‑103] — turns JSON‑style tags into the single space‑separated
string ADR expects. Rules:
- `None` → `""`; a string → itself unchanged.
- a dict `{"a": "1", "b": "2"}` → `"a=1 b=2"` (skipping `None` values).
- a list → each entry handled (dict → `key=value` pairs; scalar → `str(entry)`), `None` entries skipped,
  joined with spaces.

Because the *validated* `tags` field is always a `List[Dict]`, the list‑of‑dicts branch is the real
path; the string/scalar branches are defensive (REVIEW Low‑1 notes the bare‑scalar branch is untested).

**`_build_tags(item_tags)`** [:142‑145] — concatenates the template‑level tags with this item’s tags:
`" ".join(part for part in [self.template_tags, normalized_item_tags] if part)`. Empty parts drop out,
so you never get stray leading/trailing spaces.

### The orchestration method

**`_import_json_items(json_file_path)`** [:105‑127] — the heart of the importer:
```python
report_items = ReportItemsModel.from_json_file(json_file_path)  # validate
self._logger.info("Loaded report items JSON: app_id=%s, total_items=%d", …)
self.template_tags = self._normalize_tags(report_items.tags)    # remember report-level tags
self._create_default_template(report_items.app_id)              # make the container
self._save_items(report_items)                                  # save every item
return report_items
```
(REVIEW Medium‑1: this is the *de‑facto* public entry, yet it’s named with a leading underscore and is
called from `ADR.import_json_items` — a naming/encapsulation smell.)

**`_create_default_template(app_id)`** [:129‑140] — creates a `BasicLayout` named after `app_id` with
no parent (a root report), then sets its HTML params to a simple `<h1>app_id</h1>` heading and saves.
This is the report items will hang under.

### Setting per‑item display properties

**`_flatten_properties(properties)`** [:147‑172] — the JSON `properties` field is a *list of one‑key
dicts*, e.g. `[{"format": "floatdot0"}, {"ytitle": "Values"}]`. This merges them into one flat dict
`{"format": "floatdot0", "ytitle": "Values"}` so they can be applied in a single loop. Non‑dict
entries are ignored; `None`/empty → `{}`.

**`_apply_properties(adr_item, properties)`** [:174‑215] — sets each flattened property as an attribute
on the ADR item, with two guards:
- skip keys that aren’t strings or start with `_` [:194] (defensive);
- skip a key that would **overwrite a real method** [:201‑208] — it checks the *class* (not the
  instance) for a callable so that test `MagicMock`s, whose every instance attribute is callable, don’t
  trip the guard. If it would clobber a method it logs a warning and skips.

Otherwise it does `setattr(adr_item, key, value)`. For tables those keys (e.g. `plot`, `xtitle`) are in
`table_attr`, so `Table.save()` persists them. For non‑table items only real fields like `source`/
`sequence` matter; other keys are set but ignored at save (harmless). (REVIEW Low‑1: the “would
overwrite a method” path has no test.)

### Creating + saving items

**`_create_and_save_item(item_type, *, name, content, tags, properties=None, save=True)`** [:235‑281] —
the shared factory used by every per‑type saver:
```python
adr_item = self._adr.create_item(item_type, name=name, content=content, tags=self._build_tags(tags))
self._apply_properties(adr_item, properties)
if save: adr_item.save()
return adr_item
```
The `save=False` escape hatch [:279] lets the *table* path set column labels/axes **after** creation
but **before** the single save.

**`_save_item(item)`** [:217‑233] — a dispatcher: `isinstance` checks route each model to its
`_save_*` method; an unknown type logs a warning and returns `None`.

**`_save_text_item`** [:283‑293] → creates a `String` whose `content` is the text `value`.
**`_save_image_item`/`_save_file_item`/`_save_scene_item`** [:335‑369] → create `Image`/`File`/`Scene`
whose `content` is the file path `src`. (These are near‑identical; the small duplication keeps each
type explicit and is fine.)

**`_save_table_item(item)`** [:295‑333] — the most involved:
1. **Rows → NumPy array** [:300‑303]:
   ```python
   try:    data = np.array(item.data.rows, dtype="float")   # all-numeric table
   except (ValueError, TypeError):
           data = np.array(item.data.rows, dtype="|S20")     # fallback: byte strings
   ```
   ADR’s `TableContent` only accepts float or byte‑string arrays
   ([item.py:191](src/ansys/dynamicreporting/core/serverless/item.py:191)), so numeric tables go in as
   floats and anything else falls back to bytes. **⚠ REVIEW High‑1:** `"|S20"` truncates any cell longer
   than 20 bytes (verified). `dtype="S"` would auto‑size and lose nothing.
2. **Create the item without saving yet** [:306‑313] (`save=False`).
3. **Column labels** [:315‑321]: a small helper reads a column’s `name` whether the column is a plain
   string or a `TableColumnModel`, and the names become `labels_row`.
4. **Axes** [:325‑329]: the first column becomes `xaxis`; columns 2..n become `yaxis` (only if there are
   ≥2 columns). **⚠ REVIEW Medium‑3:** because these are *always* derived from columns, a top‑level
   `xaxis`/`yaxis` in the JSON is overwritten.
5. **Save** [:331].

**`_save_tree_item(item)`** [:371‑387] — converts the nested `TreeNodeModel`s into the list‑of‑dicts
shape ADR’s `TreeContent` wants, then creates a `Tree` item from it.

**`_flatten_tree_node(node, parent_key, level)`** [:389‑423] — recursive converter. For each node it
builds a dict with the keys ADR requires — `key` (a unique, lowercased, space‑free id built from the
parent key + node name), `value`, `name`, `level`, and `children` — and recurses into children with an
incremented `level`. ADR’s `TreeContent` validates exactly these keys
([item.py:198‑246](src/ansys/dynamicreporting/core/serverless/item.py:198)), which is why they’re
spelled out here.

**`_save_items(data_items)`** [:425‑432] — loops over every item and calls `_save_item`, but wraps each
in `try/except Exception` so **one bad item doesn’t abort the whole import**; failures are logged and
skipped. **⚠ REVIEW Low‑2/Low‑3:** the log line uses `getattr(item, "id", …)` but the models use
`name`, so it usually prints `<unknown>`; and because the default logger is silent, failures can pass
unnoticed.

---

## 4. `src/ansys/dynamicreporting/core/serverless/adr.py` (+23) — the public entry point

A new method on the existing `ADR` class
[adr.py:1106‑1128](src/ansys/dynamicreporting/core/serverless/adr.py:1106):
```python
def import_json_items(self, json_file_path: str | Path) -> Any:
    """Import report items from a JSON payload into the current ADR database. …"""
    from .json_importer import ServerlessReportItemImporter   # lazy import
    importer = ServerlessReportItemImporter(self)
    return importer._import_json_items(json_file_path)
```
- **This is the only thing a user calls.** It hides the importer behind the `ADR` object they already
  have.
- **The import is inside the method on purpose** [:1124]: `json_importer` imports back from the
  `serverless` package, so importing it at module top would create a circular import. (A one‑line
  comment here would help — REVIEW.)
- **⚠ REVIEW Medium‑1:** it returns `Any` (could be `ReportItemsModel`) and calls the importer’s
  *private* `_import_json_items`.

---

## 5. `pyproject.toml` (+1) — the new dependency

[pyproject.toml:32](pyproject.toml:32) adds `"pydantic>=2.13.4"` to `dependencies`.
**⚠ REVIEW Critical‑1:** `uv.lock` was **not** regenerated, so it has no `pydantic` entry; `uv lock
--check` reports the lock is stale, which breaks CI install (`uv sync --frozen`) and the security scan.
**⚠ REVIEW Medium‑2:** no upper bound — prefer `pydantic>=2.13.4,<3` and confirm the dependency is
approved.

---

## 6. Documentation (+570)

- **`doc/source/serverless/json_importer.rst`** [:1‑553](doc/source/serverless/json_importer.rst:1) —
  the user guide. The usage example [:22‑29] correctly tells users to call `adr.import_json_items(...)`.
  It then embeds a full JSON Schema and a sample payload. **⚠ REVIEW Medium‑3/Medium‑4:** the embedded
  schema is described as “production” but is *narrower* than the real Pydantic validation (string‑only
  columns; top‑level‑only `columns/rows`), advertises top‑level `plot/xaxis/yaxis` that the importer
  ignores, and refers to “jsonschema” exceptions when the runtime actually raises Pydantic errors.
  (The RST heading underlines are all correctly sized — I checked; no docs‑build risk there.)
- **`doc/source/userguide/json_importer_models.rst`** [:1‑15] — autodoc of the shared models module.
- **`doc/source/index.rst` / `serverless/index.rst`** — add the two new pages to the navigation.

---

## 7. Tests (+1211)

**`tests/serverless/test_json_importer_models.py`** (+398) — validation‑layer tests: top‑level vs
`data`‑wrapped tables, the discriminated text item, image/scene extra metadata, a full 8‑item sample,
unknown `item_type` rejection, missing‑file / malformed‑JSON errors, and per‑model required‑field
failures. *(REVIEW: the “unknown item type” test omits the required `tags`, so it doesn’t isolate the
type cause — add `"tags": []`.)*

**`tests/serverless/test_json_importer.py`** (+789) — translation‑layer tests, all driven by
`MagicMock` ADR objects (no DB): constructor guard, `_normalize_tags` (9 parametrized cases),
`_build_tags`, template creation, the `save=True/False` factory, dispatch for all six types + the
unsupported case, numeric **and** byte‑string table conversion, label/axis derivation (string and
object columns, single‑column), tree flattening (keys/spaces/case/levels/fan‑out), property
application, and a mocked end‑to‑end `_import_json_items`. *(REVIEW Low‑1: defensive branches in
`_normalize_tags`/`_apply_properties` aren’t exercised — a few small tests would close the ≥95% new‑line
gap.)*

**`tests/serverless/test_adr.py`** (+24) — one `@pytest.mark.ado_test` test
[test_adr.py:1474](tests/serverless/test_adr.py:1474) that monkeypatches the importer with a fake and
asserts `ADR.import_json_items` constructs it with `self` and forwards the path. It verifies *wiring*
only, which is the right scope for the heavier serverless harness.

**How to run the focused tests (after the lockfile fix):**
```bash
uv run pytest tests/serverless/test_json_importer.py tests/serverless/test_json_importer_models.py -q
```

---

## 8. Reviewer’s checklist (TL;DR)

| # | Severity | Where | Issue |
| --- | --- | --- | --- |
| 1 | 🔴 Critical | `uv.lock` | Stale vs `pyproject.toml` → CI install/security fail. Regenerate & commit. |
| 2 | 🟠 High | `json_importer.py:303` | `dtype="|S20"` truncates >20‑char cells. Use `dtype="S"`. |
| 3 | 🟡 Medium | importer / `adr.py` | No public entry method; public API calls a private one; returns `Any`. |
| 4 | 🟡 Medium | `pyproject.toml` | New dep needs approval + `<3` bound. |
| 5 | 🟡 Medium | docs vs code | Top‑level `plot/xaxis/yaxis` ignored; embedded schema narrower than Pydantic. |
| 6 | 🔵 Low | tests | Untested defensive branches; `id`→`name` log; silent per‑item failure; `Any` typing; `__all__`. |

Everything is **additive and backwards‑compatible at the API level**; the only blocker for merge is the
lockfile. No code has been changed pending your go‑ahead.
