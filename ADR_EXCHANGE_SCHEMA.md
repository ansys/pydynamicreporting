# ADR Exchange Schema (v1.0)

> **Status:** design spec for implementation. This document is the *authoritative
> description* of the single, global JSON schema that any Ansys application uses to
> send data (items **and** report structure) to Ansys Dynamic Reporting (ADR), in
> both **serverless** and **server (REST)** modes.

---

## 1. Design principles

1. **One schema, every app, both backends.** A single versioned JSON document is the
   only contract an application needs. The same document imports identically through
   `ADR.import_from_json` (serverless) and `Service.import_from_json` (server).
2. **A provable subset of ADR's data model — never a copy.** Every field maps to a
   real ADR field (Django item fields, the `table_attr` property vocabulary in
   [`adr_utils.py`](src/ansys/dynamicreporting/core/adr_utils.py), and template
   `report_type`/`params`). A CI **drift guard** test fails the build if a schema
   field has no canonical counterpart. Apps see only the curated subset they care
   about; the hundreds of ADR fields they don't care about are simply absent.
3. **Pydantic v2 is the source of truth.** The schema is defined as Pydantic v2
   models (`utils/exchange/schema.py`). The JSON Schema in §6 is **generated** from
   those models (`ExchangeDocument.model_json_schema()`), so the two cannot drift.
4. **Extensible by construction.** A `schema_version` envelope, `extra="allow"` on
   every model, and an explicit per-item `properties` escape hatch mean apps can add
   fields and ADR can add types **without breaking** older or newer producers.
5. **Curated minimalism.** Item/template *types* are a closed, discriminated set.
   Within a type, only the high-value fields are first-class; everything else in
   `table_attr` stays reachable through `properties` so the schema stays small.

---

## 2. Versioning & compatibility

- `schema_version` is **`"MAJOR.MINOR"`** (semver-ish). v1.0 ships first.
- **MAJOR** bump = breaking change (a field removed/retyped). The importer **rejects**
  a document whose MAJOR exceeds the importer's supported MAJOR with
  `ExchangeVersionError`.
- **MINOR** bump = additive (new optional field/type). Importer accepts any MINOR ≤
  its own; a *newer* MINOR is accepted with unknown fields preserved (`extra="allow"`)
  and a logged info note.
- Missing `schema_version` ⇒ assumed `"1.0"` (with a deprecation warning), so the
  current feature-branch payloads keep working.

```
supported by importer: 1.x
document 1.0  -> OK
document 1.7  -> OK (forward-compatible; unknown fields kept)
document 2.0  -> ExchangeVersionError (major mismatch)
```

---

## 3. Top-level envelope — `ExchangeDocument`

| Field | Type | Req | Maps to | Notes |
| --- | --- | --- | --- | --- |
| `schema_version` | `str` (`"1.0"`) | no* | — | *Defaulted to `"1.0"`; validated for major compat. |
| `app_id` | `str` | **yes** | template `name` / grouping | Names the generated root report + tags imported content. |
| `tags` | `list[TagObject]` | **yes** | item/template `tags` string | Document-level tags applied to the root template and merged into every item. |
| `metadata` | `dict[str, Any]` | no | — | Free-form producer metadata (app version, run id…). Stored on the root template `params`, never interpreted. |
| `sessions` | `list[SessionModel]` | no | `Session` | Optional. If omitted, the backend's default session is used. |
| `datasets` | `list[DatasetModel]` | no | `Dataset` | Optional. If omitted, the backend's default dataset is used. |
| `items` | `list[ItemModel]` | no | `Item` subclasses | Discriminated by `item_type`. Default `[]`. |
| `templates` | `list[TemplateModel]` | no | `Template` subclasses | Discriminated by `template_type`. Recursive `children`. Default `[]`. |

`model_config = ConfigDict(extra="allow")`. At least one of `items`/`templates` should
be non-empty (a validator emits a warning, not an error, when both are empty).

### `TagObject`
A tag is a JSON object of string→scalar pairs, e.g. `{"section": "intro"}`. `tags` is a
list of such objects. A `@model_validator(mode="before")` also accepts a single dict or
a list of `"key=value"` strings and normalizes to the canonical list-of-objects form.
The importer renders them to ADR's space-separated `key=value` tag string (reusing the
normalization logic extracted from the current importer).

---

## 4. Items

### 4.1 Common item fields — `ItemModelBase`

| Field | Type | Req | Maps to (serverless / server) | Notes |
| --- | --- | --- | --- | --- |
| `item_type` | `Literal[...]` | **yes** | discriminator | `text\|html\|table\|tree\|image\|animation\|scene\|file`. |
| `name` | `str` | **yes** | `Item.name` / `obj_name` | |
| `tags` | `list[TagObject]` | **yes** | `Item.tags` | Merged with document tags. |
| `source` | `str` | no | `Item.source` / `source` | Default `""`. |
| `sequence` | `int` | no | `Item.sequence` | Default `0`. |
| `properties` | `list[dict[str, Any]]` | no | per-field `setattr` | **Escape hatch**: any `table_attr` / item field not promoted to first-class. Each entry is a one-key object, e.g. `{"line_width": 2}`. |

`ConfigDict(extra="allow")`. `item_type` values mirror
[`ItemType`](src/ansys/dynamicreporting/core/serverless/item.py) exactly
(`string→text`, `html`, `table`, `tree`, `image`, `anim→animation`, `scene`, `file`).

### 4.2 Per-type item models

| `item_type` | Extra required fields | Content maps to | serverless class | server payload |
| --- | --- | --- | --- | --- |
| `text` | `value: str` | the string body | `String` (`ItemType.STRING`) | `set_payload_string` via `item_text` |
| `html` | `value: str` | HTML fragment | `HTML` (`ItemType.HTML`) | `set_payload_html` via `item_text` |
| `table` | `columns`, `rows` (+ §4.3) | 2-D array + labels | `Table` | `set_payload_table` via `item_table`/`table_dict` |
| `tree` | `nodes: list[TreeNode]` | hierarchical dict | `Tree` | `set_payload_tree` via `item_tree` |
| `image` | `path: str` | image file path | `Image` | `set_payload_image` via `item_image` |
| `animation` | `path: str` | mp4 file path | `Animation` | `set_payload_animation` via `item_animation` |
| `scene` | `path: str` | 3-D file path | `Scene` | `set_payload_scene` via `item_scene` |
| `file` | `path: str` | generic file path | `File` | `set_payload_file` via `item_file` |

> **Note — `path` vs `src`.** v1 uses **`path`** (clearer than the current `src`). A
> `@model_validator(mode="before")` accepts legacy `src` and maps it to `path` so the
> current feature-branch payloads still validate (back-compat, deprecation-warned).

### 4.3 `table` item — columns, rows, and the curated property subset

```
TableItem:
  columns: list[ TableColumn | str ]      # required; [] allowed
  rows:    list[list[ float|int|str|bool|None ]]   # required
  # first-class display fields (each ∈ table_attr):
  plot:    Optional[str]                  # table|bar|line|pie|heatmap|parallel|...
  format:  Optional[str]
  xaxis:   Optional[str]
  yaxis:   Optional[list[str]]
  # everything else (line_width, palette, table_title, stacked, ...) -> properties[]
TableColumn:
  name: str
  type: str                               # informational (float|int|str|...)
```

- **`columns`/`rows` at the item top level** (the current sample form) **and** a
  `data: {columns, rows}` wrapper are both accepted (before-validator normalizes to a
  canonical internal `data`), preserving the current behavior.
- **Numeric vs text arrays:** the mapper builds `np.array(rows, dtype="float")` and
  falls back to **`dtype="S"`** (auto-sized — *not* the current truncating `"|S20"`).
- **Axis derivation:** if `xaxis`/`yaxis` are omitted, they're derived from `columns`
  (col 0 → `xaxis`, cols 1..n → `yaxis`). If **provided**, the explicit values win
  (fixes the current "top-level axes silently ignored" divergence).
- First-class table fields are intentionally few; the full `table_attr` set
  (`line_color`, `palette`, `stacked`, `table_title`, `bar_mode`, …) is reachable via
  `properties` and validated by the drift guard.

### 4.4 `tree` item — nodes

```
TreeNode:
  name: str
  value: Optional[ float|int|str|bool|None | list[...] ]   # default = name
  key: Optional[str]                      # auto-generated if absent
  children: list[TreeNode] = []
```
Maps to ADR's `TreeContent` list-of-dicts (`key`, `name`, `value`, `children`). The
importer fills `key`/`value` defaults exactly as the current `_flatten_tree_node` does.

---

## 5. Templates / report structure

A single `TemplateModel` (not 25 subclasses) keeps the schema lean and extensible.

| Field | Type | Req | Maps to | Notes |
| --- | --- | --- | --- | --- |
| `template_type` | `TemplateType` enum | **yes** | `report_type` | e.g. `basic→"Layout:basic"`, `panel`, `box`, `tabs`, `carousel`, `slider`, `header`, `footer`, `toc`, `iterator`, `tagproperty`, `reportlink`, `pptx`, `pptx_slide`, `datafilter`, `userdefined`, `sqlquery`/`tablemerge`/… (`Generator:*`). |
| `name` | `str` | **yes** | `Template.name` | |
| `tags` | `list[TagObject]` | no | `Template.tags` | |
| `item_filter` | `str` | no | `Template.item_filter` | ADR filter expression, e.g. `"A|i_tags|cont|section=intro;"`. |
| `params` | `dict[str, Any]` | no | `Template.params` | Typed-subset convenience fields below are merged in; unknown keys pass through. |
| `html` | `Optional[str]` | no | `params["HTML"]` | Convenience for layout HTML. |
| `column_count` | `Optional[int]` | no | `params["column_count"]` | |
| `column_widths` | `Optional[list[float]]` | no | `params["column_widths"]` | |
| `sort_selection` | `Optional[str]` | no | `set_sort_selection` | `all\|first\|last`. |
| `sort_fields` | `Optional[list[str]]` | no | `set_sort_fields` | |
| `filter_mode` | `Optional[str]` | no | `set_filter_mode` | `items\|root_replace\|root_append`. |
| `children` | `list[TemplateModel]` | no | child templates | Recursive; built parent-first. |

`template_type` is a closed enum mirroring the registered template classes
([`serverless/template.py`](src/ansys/dynamicreporting/core/serverless/template.py) /
[`report_objects.py`](src/ansys/dynamicreporting/core/utils/report_objects.py)). Adding
a new layout = add one enum member (additive ⇒ MINOR bump). Per-type strongly-typed
`params` models can be layered in later without breaking the envelope.

> If `templates` is empty but `items` is not, the importer creates a default
> `basic` root named `app_id` (current behavior preserved).

---

## 6. Generated JSON Schema (draft 2020-12)

> Authoritative artifact is emitted at build time via
> `ExchangeDocument.model_json_schema()` and written to
> `src/ansys/dynamicreporting/core/utils/exchange/adr_exchange.schema.json`.
> The version below is the hand-authored reference; the generated file supersedes it.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://schemas.ansys.com/adr/exchange/1.0/adr-exchange.schema.json",
  "title": "ADR Exchange Document",
  "type": "object",
  "additionalProperties": true,
  "required": ["app_id", "tags"],
  "properties": {
    "schema_version": { "type": "string", "pattern": "^[0-9]+\\.[0-9]+$", "default": "1.0" },
    "app_id": { "type": "string", "minLength": 1 },
    "tags": { "$ref": "#/$defs/tagsArray" },
    "metadata": { "type": "object", "additionalProperties": true },
    "sessions": { "type": "array", "items": { "$ref": "#/$defs/session" } },
    "datasets": { "type": "array", "items": { "$ref": "#/$defs/dataset" } },
    "items": { "type": "array", "items": { "$ref": "#/$defs/item" } },
    "templates": { "type": "array", "items": { "$ref": "#/$defs/template" } }
  },
  "$defs": {
    "tagObject": {
      "type": "object", "minProperties": 1,
      "additionalProperties": { "type": ["string", "number", "boolean"] }
    },
    "tagsArray": { "type": "array", "items": { "$ref": "#/$defs/tagObject" } },
    "propertyObject": {
      "type": "object", "minProperties": 1,
      "additionalProperties": { "type": ["string", "number", "boolean", "null", "array", "object"] }
    },
    "session": {
      "type": "object", "additionalProperties": true,
      "properties": { "name": {"type":"string"}, "tags": {"$ref":"#/$defs/tagsArray"},
                      "application": {"type":"string"}, "hostname": {"type":"string"} }
    },
    "dataset": {
      "type": "object", "additionalProperties": true,
      "properties": { "name": {"type":"string"}, "tags": {"$ref":"#/$defs/tagsArray"},
                      "filename": {"type":"string"}, "format": {"type":"string"} }
    },
    "itemBase": {
      "type": "object",
      "required": ["item_type", "name", "tags"],
      "properties": {
        "item_type": { "type": "string" },
        "name": { "type": "string" },
        "tags": { "$ref": "#/$defs/tagsArray" },
        "source": { "type": "string" },
        "sequence": { "type": "integer" },
        "properties": { "type": "array", "items": { "$ref": "#/$defs/propertyObject" } }
      }
    },
    "textItem": { "allOf": [ {"$ref":"#/$defs/itemBase"},
      { "properties": { "item_type": {"const":"text"}, "value": {"type":"string"} },
        "required": ["value"] } ] },
    "htmlItem": { "allOf": [ {"$ref":"#/$defs/itemBase"},
      { "properties": { "item_type": {"const":"html"}, "value": {"type":"string"} },
        "required": ["value"] } ] },
    "imageItem": { "allOf": [ {"$ref":"#/$defs/itemBase"},
      { "properties": { "item_type": {"const":"image"}, "path": {"type":"string"} },
        "required": ["path"] } ] },
    "animationItem": { "allOf": [ {"$ref":"#/$defs/itemBase"},
      { "properties": { "item_type": {"const":"animation"}, "path": {"type":"string"} },
        "required": ["path"] } ] },
    "sceneItem": { "allOf": [ {"$ref":"#/$defs/itemBase"},
      { "properties": { "item_type": {"const":"scene"}, "path": {"type":"string"} },
        "required": ["path"] } ] },
    "fileItem": { "allOf": [ {"$ref":"#/$defs/itemBase"},
      { "properties": { "item_type": {"const":"file"}, "path": {"type":"string"} },
        "required": ["path"] } ] },
    "tableColumn": {
      "oneOf": [ {"type":"string"},
                 {"type":"object","required":["name","type"],
                  "properties":{"name":{"type":"string"},"type":{"type":"string"}}} ]
    },
    "tableItem": { "allOf": [ {"$ref":"#/$defs/itemBase"},
      { "required": ["item_type", "columns", "rows"],
        "properties": {
          "item_type": {"const":"table"},
          "columns": { "type":"array", "items": {"$ref":"#/$defs/tableColumn"} },
          "rows": { "type":"array", "items": { "type":"array",
                    "items": {"type":["string","number","boolean","null"]} } },
          "plot": {"type":"string"}, "format": {"type":"string"},
          "xaxis": {"type":"string"}, "yaxis": {"type":"array","items":{"type":"string"}}
      } } ] },
    "treeNode": {
      "type":"object", "required":["name"], "additionalProperties": true,
      "properties": {
        "name": {"type":"string"},
        "key": {"type":"string"},
        "value": {},
        "children": { "type":"array", "items": {"$ref":"#/$defs/treeNode"} }
      }
    },
    "treeItem": { "allOf": [ {"$ref":"#/$defs/itemBase"},
      { "required": ["item_type", "nodes"],
        "properties": { "item_type": {"const":"tree"},
          "nodes": { "type":"array", "items": {"$ref":"#/$defs/treeNode"} } } } ] },
    "item": {
      "oneOf": [
        {"$ref":"#/$defs/textItem"}, {"$ref":"#/$defs/htmlItem"},
        {"$ref":"#/$defs/tableItem"}, {"$ref":"#/$defs/treeItem"},
        {"$ref":"#/$defs/imageItem"}, {"$ref":"#/$defs/animationItem"},
        {"$ref":"#/$defs/sceneItem"}, {"$ref":"#/$defs/fileItem"}
      ]
    },
    "template": {
      "type": "object",
      "required": ["template_type", "name"],
      "additionalProperties": true,
      "properties": {
        "template_type": { "type": "string",
          "enum": ["basic","panel","box","tabs","carousel","slider","header","footer",
                   "toc","iterator","tagproperty","reportlink","pptx","pptx_slide",
                   "datafilter","userdefined","sqlquery","tablemerge","tablereduce",
                   "tablemergercfilter","tablemergevaluefilter","tablemap",
                   "tablesortfilter","treemerge","statistical","itemscomparison"] },
        "name": { "type": "string" },
        "tags": { "$ref": "#/$defs/tagsArray" },
        "item_filter": { "type": "string" },
        "params": { "type": "object", "additionalProperties": true },
        "html": { "type": "string" },
        "column_count": { "type": "integer" },
        "column_widths": { "type": "array", "items": { "type": "number" } },
        "sort_selection": { "type": "string", "enum": ["all","first","last"] },
        "sort_fields": { "type": "array", "items": { "type": "string" } },
        "filter_mode": { "type": "string", "enum": ["items","root_replace","root_append"] },
        "children": { "type": "array", "items": { "$ref": "#/$defs/template" } }
      }
    }
  }
}
```

---

## 7. Canonical sample document

```json
{
  "schema_version": "1.0",
  "app_id": "adr-mechanical",
  "tags": [{ "report": "thermal_run_42" }],
  "metadata": { "producer": "adr-mechanical", "producer_version": "2026R1" },
  "templates": [
    {
      "template_type": "basic",
      "name": "Thermal Summary",
      "html": "<h1>Thermal Summary</h1>",
      "children": [
        { "template_type": "panel", "name": "Results", "item_filter": "A|i_tags|cont|section=results;" }
      ]
    }
  ],
  "items": [
    { "item_type": "text", "name": "Summary", "tags": [{ "section": "intro" }],
      "value": "Simulation completed successfully." },
    { "item_type": "html", "name": "Notes", "tags": [{ "section": "intro" }],
      "value": "<p>All results within range.</p>" },
    { "item_type": "image", "name": "Contour", "tags": [{ "section": "results" }],
      "path": "C:/runs/42/contour.png" },
    { "item_type": "table", "name": "Probe Table", "tags": [{ "section": "results" }],
      "columns": ["time", "T_max", "T_min"],
      "rows": [[0.0, 300.1, 290.0], [1.0, 320.5, 295.2]],
      "plot": "line", "xaxis": "time", "yaxis": ["T_max", "T_min"],
      "properties": [{ "line_width": 2 }, { "table_title": "Probe temperatures" }] },
    { "item_type": "tree", "name": "Mesh", "tags": [{ "section": "results" }],
      "nodes": [{ "name": "Assembly", "children": [{ "name": "Part A" }, { "name": "Part B" }] }] }
  ]
}
```

---

## 8. How to extend the schema (for ADR maintainers)

| You want to… | Do this | Version impact |
| --- | --- | --- |
| Expose another existing ADR field to apps | Add an optional first-class field to the relevant model **and** an entry in the drift-guard's allow-set (it must exist in `table_attr` / item fields) | MINOR |
| Add a new item type | Add a model with a new `item_type` Literal + add to the `ItemModel` union + a mapper case in both backends | MINOR |
| Add a new template/layout type | Add an enum member to `TemplateType` + map its `report_type` string | MINOR |
| Let apps pass a field ADR hasn't promoted | Already possible via `properties[]` — no code change | none |
| Remove/retype a field | Breaking | **MAJOR** |

**For app authors:** put anything ADR doesn't model yet in `properties[]` (items) or
`params`/`metadata` (templates/document). It round-trips and is honored where ADR
recognizes it, ignored otherwise — never rejected.

---

## 9. Mapping summary (schema → backends)

| Schema concept | Serverless (`ADR`) | Server (`Service`) |
| --- | --- | --- |
| document `app_id`/`tags` | root `BasicLayout` + tag string | root layout template + tag string |
| `TemplateModel` | `adr.create_template(<cls>, name=, parent=, tags=)` → set `params`/filters → `save()` | `service` template create → `set_params`/`set_filter` → push |
| `text`/`html` item | `create_item(String/HTML, content=value)` | `item.item_text = value` |
| `table` item | `create_item(Table, content=np.array)` → set `labels_row`/`xaxis`/`yaxis`/props → `save()` | `item.item_table = np.array`; props via `item.<attr>` → `table_dict` |
| `tree` item | `create_item(Tree, content=flattened)` | `item.item_tree = flattened` |
| `image/animation/scene/file` | `create_item(Image/Animation/Scene/File, content=path)` | `item.item_<type> = path` |
| common fields | `name/source/sequence/tags` on the ORM item | `obj_name/source/sequence` + `set_tags` |

Both backends are driven by the **same** `ExchangeImporter` core; only the
`ExchangeBackend` adapter differs. See `IMPLEMENTATION_PLAN.md`.
