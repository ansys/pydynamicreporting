# Walkthrough

- Created by: Claude Opus 5.5 (`claude-opus-5-5`), Claude Code, phase 04 review
- Created at: 2026-12-02T16:40:00-05:00
- Updated at: 2026-12-03T17:48:28-05:00
- Code revision: `ae99aef59329221799c962229b03edad6e6750fc` on `fix/serverless-input-and-export-validation`, compared with `main` at `8e9ec3f9193bffb6c37c01730cc5cbb3ea2cbb44`.

This file explains every change on the branch for a reader who has not seen the code before. Each code excerpt is copied from the head revision. The `Line` column gives the line number in that file. Findings from `REVIEW.md` are named where they apply (for example RVW-001).

## Overview

PyDynamicReporting is a Python client for Ansys Dynamic Reporting (ADR). It works in two modes:

- Service mode talks to a running ADR server over HTTP. The public class is `Service` (`src/ansys/dynamicreporting/core/adr_service.py`). It uses the low-level class `Server` (`src/ansys/dynamicreporting/core/utils/report_remote_server.py`) to send objects.
- Serverless mode runs ADR's Django code inside the Python process and writes to a local database. The public class is `ADR` (`src/ansys/dynamicreporting/core/serverless/adr.py`).

A report is described by templates. A template has a name, a report type (for example `Layout:basic`), a parent, and an ordered list of children. A template file is a JSON object whose keys are template IDs such as `Template_0` and whose values describe each template. The root template has `"parent": null`. Every other template names its parent, and the parent lists it under `"children"`.

The branch changes three things:

1. Template import. A new function `validate_template_tree` in `src/ansys/dynamicreporting/core/common_utils.py` checks the whole template JSON before anything is created. Both loaders call it: Serverless `ADR.load_templates` and service-mode `Server.load_templates`. Serverless mode also saves the whole tree inside one database transaction, so a failure part-way through leaves nothing behind. The service-mode loader also fixes a bug that attached grandchildren to the wrong child.
2. Serverless images. `ImageContent.process` in `src/ansys/dynamicreporting/core/serverless/item.py` now accepts ordinary TIFF files. Before, every `.tif`/`.tiff` file had to be an "enhanced" TIFF (a three-frame TIFF with ADR metadata) or validation failed.
3. Serverless browser-PDF export. `ADR.export_report_as_browser_pdf` now creates missing parent folders, opens the output file before rendering, keeps an existing file if rendering fails, and deletes a file it created if rendering fails.

Tests were added or changed in `tests/test_report_remote_server.py`, `tests/serverless/test_adr.py`, and `tests/serverless/test_item.py`.

Dependencies used by the changed code: The standard library (`json`, `pathlib`, `io`), Django (`django.db.transaction`), and Pillow (`PIL.Image`). Shared state touched: The serverless `"default"` database, the remote ADR server, the media folder where serverless images are stored, and the PDF output path on disk.

How the pieces connect:

- `Service.load_templates` reads a JSON file and calls `Server.load_templates`. `Server.load_templates` calls `validate_template_tree`, then creates templates through `populate_template` and sends them with `put_objects`.
- `ADR.load_templates_from_file` reads a JSON file and calls `ADR.load_templates`. `ADR.load_templates` calls `validate_template_tree`, then creates and saves templates through `populate_template` inside `transaction.atomic()`.
- `populate_template` calls `_check_template` again for each template, then builds the template object.
- `Image(...)` and `Image.create(...)` run `ImageContent.process` to validate the file. `Image.save` later reads the `_enhanced` flag that `process` sets.
- `export_report_as_browser_pdf` resolves the template, prepares the output file, then calls `_render_template_as_browser_pdf` to get PDF bytes.

## Background terms

- Template tree: The parent and child links between templates. A valid tree has exactly one root, every non-root template has exactly one parent, and following children from the root reaches every template once.
- Orphan: A template that names a parent, but that parent does not list it as a child.
- Cycle: A chain of child links that returns to a template already on the chain.
- Preflight: Checking all input before changing anything.
- Transaction: A group of database writes that are saved together or not at all.
- Enhanced TIFF: A TIFF with exactly three frames (RGB, RGBA, and a float frame) and a JSON description with `parts` and `variables`. ADR uses it for interactive images.
- `ADRException`: The base exception class of this package (`src/ansys/dynamicreporting/core/exceptions.py:26`).
- `TemplateEditorJSONLoadingError`: An exception for invalid template JSON. It derives from `RuntimeError`, not from `ADRException`.

## 1. Shared template validation (`common_utils.py`)

### 1.1 Definitions used by this section

`src/ansys/dynamicreporting/core/common_utils.py:38-50` (imports):

| Line | Code | What it does |
|------|------|--------------|
| 38 | `import json` | Imports the standard JSON module. The branch adds this line; `_check_template` uses `json.dumps` to test that `params` can be stored as JSON. |
| 48 | `from .constants import JSON_NECESSARY_KEYS, JSON_TEMPLATE_KEYS, REPORT_TYPES` | Imports the lists of required keys, all known keys, and valid report types. |
| 50 | `from .utils.exceptions import TemplateEditorJSONLoadingError` | Imports the exception raised for most invalid template entries. |

`src/ansys/dynamicreporting/core/constants.py:64,74-76`:

| Line | Code | What it does |
|------|------|--------------|
| 64 | `REPORT_TYPES = LAYOUT_TYPES + GENERATOR_TYPES` | Every valid `report_type` string, such as `"Layout:basic"`. |
| 74 | `JSON_NECESSARY_KEYS = ("name", "report_type", "parent", "children")` | Keys every template entry must have. |
| 75 | `JSON_UNNECESSARY_KEYS = ("tags", "params", "sort_selection", "item_filter")` | Keys a template entry may have. |
| 76 | `JSON_TEMPLATE_KEYS = JSON_NECESSARY_KEYS + JSON_UNNECESSARY_KEYS` | All known keys. Any other key causes a warning. |

`src/ansys/dynamicreporting/core/utils/exceptions.py:78-79`:

| Line | Code | What it does |
|------|------|--------------|
| 78 | `class TemplateEditorJSONLoadingError(RuntimeError):` | Declares the template-JSON error as a subclass of the built-in `RuntimeError`. |
| 79 | `"""Raised for errors when loading a JSON file for the template editor"""` | Docstring. |

### 1.2 `_check_template_name_convention`

`common_utils.py:380-386`. This helper says whether a value is an acceptable template ID. `None` counts as acceptable because the root's parent is `None`.

| Line | Code | What it does |
|------|------|--------------|
| 380 | `def _check_template_name_convention(template_name):` | Defines the helper. It has no type hints (RVW-002). |
| 381 | `if template_name is None:` | Checks for `None` first. |
| 382 | `return True` | `None` is allowed, so the function ends here with `True`. |
| 383 | `if not isinstance(template_name, str):` | New on the branch. Checks that the value is a string. |
| 384 | `return False` | A number, list, or other non-string is rejected. Before the branch, `split` on a non-string raised `AttributeError`. |
| 385 | `parts = template_name.split("_")` | Splits the ID at underscores. `"Template_12"` becomes `["Template", "12"]`. |
| 386 | `return len(parts) == 2 and parts[0] == "Template" and parts[1].isdigit()` | Returns `True` only for exactly two parts, the first `"Template"` and the second all digits. `"Template_3"` passes; `"Template_x"`, `"Root"`, and `"Template_1_2"` fail. |

### 1.3 `_check_template`: Entry type and ID

`common_utils.py:389-399`. `_check_template` checks one template entry. It raises an exception at the first problem and returns `None` when everything passes.

| Line | Code | What it does |
|------|------|--------------|
| 389 | `def _check_template(template_id_str, template_attr, logger=None):` | Takes the template ID, its attribute dictionary, and an optional logger for warnings. No type hints (RVW-002). |
| 390 | `if not isinstance(template_attr, dict):` | New. Checks that the entry is a dictionary. |
| 391 | `raise TemplateEditorJSONLoadingError(` | Raises the template-JSON error if it is not. |
| 392 | `f"The entries under '{template_id_str}' must be a dictionary."` | Message naming the bad entry. |
| 393 | `)` | Ends the call. |
| 394 | `# Check template_id_str` | Comment for the next check. |
| 395 | `if template_id_str is None or not _check_template_name_convention(template_id_str):` | Rejects a missing ID or an ID that is not `Template_<digits>`. The `is None` test is new; the helper alone would accept `None`. |
| 396 | `raise TemplateEditorJSONLoadingError(` | Raises the error. |
| 397 | `f"The loaded JSON file has an invalid template name: '{template_id_str}' as the key.\n"` | First line of the message. |
| 398 | `"Please note that the naming convention is 'Template_{NONE_NEGATIVE_NUMBER}'"` | Second line, describing the expected format. |
| 399 | `)` | Ends the call. |

### 1.4 `_check_template`: Required keys and `children` type

`common_utils.py:401-412`. On `main` the required-key loop ran after the code had already read `template_attr["parent"]` and `template_attr["children"]`, so a missing key raised `KeyError` instead of the intended message. The branch moves the loop up.

| Line | Code | What it does |
|------|------|--------------|
| 401 | `# Check missing necessary keys` | Comment. |
| 402 | `for necessary_key in JSON_NECESSARY_KEYS:` | Loops over `name`, `report_type`, `parent`, `children`. The loop ends after the fourth key or at the first missing key. |
| 403 | `if necessary_key not in template_attr:` | Tests whether this key is missing. |
| 404 | `raise TemplateEditorJSONLoadingError(` | Raises if it is. |
| 405 | `f"The loaded JSON file is missing a necessary key: '{necessary_key}'\n"` | Names the missing key. |
| 406 | `f"Please check the entries under '{template_id_str}'."` | Names the template. |
| 407 | `)` | Ends the call. |
| 408 | (blank) | |
| 409 | `if not isinstance(template_attr["children"], list):` | New. Checks that `children` is a list. |
| 410 | `raise TemplateEditorJSONLoadingError(` | Raises if it is not (for example `null` or a string). |
| 411 | `f"The 'children' entry under '{template_id_str}' must be a list."` | Message. |
| 412 | `)` | Ends the call. |

### 1.5 `_check_template`: Parent and child IDs

`common_utils.py:414-428`.

| Line | Code | What it does |
|------|------|--------------|
| 414 | `# Check parent and children template name convention` | Comment. |
| 415 | `if not _check_template_name_convention(template_attr["parent"]):` | The parent must be `None` or a valid ID. |
| 416 | `raise TemplateEditorJSONLoadingError(` | Raises if not. |
| 417 | `f"The loaded JSON file has an invalid template name: '{template_attr['parent']}' "` | Message, part 1. |
| 418 | `f"that does not have the correct name convention under the key: 'parent' of '{template_id_str}'\n"` | Message, part 2. |
| 419 | `"Please note that the naming convention is 'Template_{NONE_NEGATIVE_NUMBER}'"` | Message, part 3. |
| 420 | `)` | Ends the call. |
| 421 | (blank) | |
| 422 | `for child_name in template_attr["children"]:` | Loops over each child ID. Ends after the last child or at the first bad one. |
| 423 | `if child_name is None or not _check_template_name_convention(child_name):` | A child must be a valid ID. The `is None` test is new: `None` is fine for a parent but never for a child. |
| 424 | `raise TemplateEditorJSONLoadingError(` | Raises for a bad child ID. |
| 425 | `f"The loaded JSON file has an invalid template name: '{child_name}' "` | Message, part 1. |
| 426 | `f"that does not have the correct name convention under the key: 'children' of '{template_id_str}'\n"` | Message, part 2. |
| 427 | `"Please note that the naming convention is 'Template_{NONE_NEGATIVE_NUMBER}'"` | Message, part 3. |
| 428 | `)` | Ends the call. |

### 1.6 `_check_template`: Unknown keys and `report_type` (unchanged)

`common_utils.py:430-443`.

| Line | Code | What it does |
|------|------|--------------|
| 430 | `# Add warnings to the logger about the extra keys` | Comment. |
| 431 | `if logger:` | Only runs when a logger was passed. `validate_template_tree` passes none; `populate_template` passes the loader's logger. |
| 432 | `extra_keys = []` | Starts an empty list of unknown keys. |
| 433 | `for key in template_attr.keys():` | Loops over every key in the entry. |
| 434 | `if key not in JSON_TEMPLATE_KEYS:` | Tests whether the key is unknown. |
| 435 | `extra_keys.append(key)` | Records it. |
| 436 | `if extra_keys:` | Only warns when something was found. |
| 437 | `logger.warning(f"There are some extra keys under '{template_id_str}': {extra_keys}")` | Logs a warning. `tests/test_data/sample.json` has a `guid` key on `Template_0`, which triggers this. |
| 438 | (blank) | |
| 439 | `# Check report_type` | Comment. |
| 440 | `if template_attr["report_type"] not in REPORT_TYPES:` | The report type must be one of the known types. |
| 441 | `raise TemplateEditorJSONLoadingError(` | Raises if not. |
| 442 | `f"The loaded JSON file has an invalid 'report_type' value: '{template_attr['report_type']}'"` | Message. |
| 443 | `)` | Ends the call. |

### 1.7 `_check_template`: `item_filter`

`common_utils.py:445-468`. An item filter is a string of stanzas separated by `;`. Each stanza has four parts separated by `|`, for example `A|i_tags|cont|dp=dp227`.

| Line | Code | What it does |
|------|------|--------------|
| 445 | `# Check item_filter` | Comment. |
| 446 | `common_error_str = "The loaded JSON file does not follow the correct item_filter convention!\n"` | Shared message prefix. |
| 447 | `item_filter = template_attr.get("item_filter", "")` | New. Reads the filter, or `""` when the key is absent. On `main` this line indexed the key directly and raised `KeyError` for an entry without `item_filter`, even though the key is optional. |
| 448 | `if not isinstance(item_filter, str):` | New. The filter must be a string. |
| 449 | `raise TemplateEditorJSONLoadingError(common_error_str + "The filter must be a string.")` | Raises for a number or list. On `main`, `.split` on a non-string raised `AttributeError`. |
| 450 | `for query_stanza in item_filter.split(";"):` | Splits at `;`. `"A\|i_tags\|cont\|x;O\|s_name\|eq\|y;"` becomes `["A\|i_tags\|cont\|x", "O\|s_name\|eq\|y", ""]`. The loop ends after the last piece or at the first bad stanza. |
| 451 | `if len(query_stanza) > 0:` | Skips empty pieces, such as the one after a trailing `;`. |
| 452 | `parts = query_stanza.split("\|")` | Splits a stanza at `\|`. `"A\|i_tags\|cont\|x"` becomes `["A", "i_tags", "cont", "x"]`. |
| 453 | `if len(parts) != 4:` | A stanza must have exactly four parts. |
| 454 | `raise TemplateEditorJSONLoadingError(` | Raises if not. |
| 455 | `f"{common_error_str}Each part should be divided by '\|', "` | Message, part 1. |
| 456 | `f"while the input is '{query_stanza}' under '{template_id_str}', which does not have 3 '\|'s"` | Message, part 2. |
| 457 | `)` | Ends the call. |
| 458 | `if parts[0] not in ["A", "O"]:` | The first part must be `A` (and) or `O` (or). |
| 459 | `raise TemplateEditorJSONLoadingError(` | Raises if not. |
| 460 | `f"{common_error_str}The first part of the filter can only be 'A' or 'O', "` | Message, part 1. |
| 461 | `f"while the first part of the input is '{parts[0]}' under '{template_id_str}'"` | Message, part 2. |
| 462 | `)` | Ends the call. |
| 463 | `prefix = ["i_", "s_", "d_", "t_"]` | Allowed field prefixes (item, session, dataset, template). |
| 464 | `if parts[1][0:2] not in prefix:` | The field name must start with one of them. `"i_tags"[0:2]` is `"i_"`. |
| 465 | `raise TemplateEditorJSONLoadingError(` | Raises if not. |
| 466 | `f"{common_error_str}The second part of the filter can only be '{prefix}', "` | Message, part 1. |
| 467 | `f"while the second part of the input is '{parts[1]}' under '{template_id_str}'"` | Message, part 2. |
| 468 | `)` | Ends the call. |

### 1.8 `_check_template`: `params` and `sort_selection` (new)

`common_utils.py:470-485`. These checks replace the old comment `# TODO: check 'sort_selection' and 'params'`. They raise `ValueError`, unlike the checks above (RVW-004). They repeat validation the model setters already do (RVW-005): The `params` type check and `json.dumps` are also in `set_params` (`serverless/template.py:401-408`, `utils/report_objects.py:1578-1586`), and the allowed sort values are a third copy of the lists in `set_sort_selection` (`serverless/template.py:486-489`, `utils/report_objects.py:1646-1649`).

| Line | Code | What it does |
|------|------|--------------|
| 470 | `params = template_attr.get("params")` | Reads `params`, or `None` when absent. |
| 471 | `if params is not None and not isinstance(params, dict):` | `params` may be absent or a dictionary, nothing else. |
| 472 | `raise ValueError(f"The 'params' entry under '{template_id_str}' must be a dictionary.")` | Raises for a list, string, or number. |
| 473 | `try:` | Starts a block that tests JSON serialization. |
| 474 | `json.dumps(params)` | Converts `params` to a JSON string and discards the result. `{"a": 1}` works; `{"a": {1}}` (a set) raises `TypeError`. `json.dumps(None)` returns `"null"`, so absent `params` passes. |
| 475 | `except (TypeError, ValueError) as error:` | Catches the two errors `json.dumps` raises: `TypeError` for unsupported values, `ValueError` for a circular reference. |
| 476 | `raise ValueError(` | Raises a `ValueError` with a clearer message. |
| 477 | `f"The 'params' entry under '{template_id_str}' must be JSON-serializable."` | Message. |
| 478 | `) from error` | Keeps the original error as the cause in the traceback. |
| 479 | (blank) | |
| 480 | `sort_selection = template_attr.get("sort_selection", "")` | Reads `sort_selection`, or `""` when absent. |
| 481 | `if not isinstance(sort_selection, str) or sort_selection not in ("", "all", "first", "last"):` | Accepts only `""`, `"all"`, `"first"`, `"last"`. The setters accept the last three; `populate_template` skips the setter for `""`. |
| 482 | `raise ValueError(` | Raises for any other value. |
| 483 | `f"The 'sort_selection' entry under '{template_id_str}' must be empty, "` | Message, part 1. |
| 484 | `"'all', 'first', or 'last'."` | Message, part 2. |
| 485 | `)` | Ends the call. If no check raised, the function returns `None`. |

### 1.9 `validate_template_tree`: Input type and root

`common_utils.py:488-519`. This new function checks the whole mapping and returns the root ID. It raises at the first problem. It counts roots before it runs the per-entry checks, so a malformed entry can produce the no-root error instead of its own message (RVW-014).

| Line | Code | What it does |
|------|------|--------------|
| 488 | `def validate_template_tree(templates):` | Defines the function. No type hints (RVW-002). |
| 489-507 | (docstring) | Says it validates attributes and links before persistence, returns the root ID, and raises `ValueError` for hierarchy, params, or sort-selection problems and `TemplateEditorJSONLoadingError` for invalid or missing attributes. |
| 508 | `if not isinstance(templates, dict):` | The input must be a dictionary. |
| 509 | `raise ValueError("Templates must be a dictionary.")` | Raises for a list or other value. |
| 510 | `root_ids = [` | Builds a list of root IDs. |
| 511 | `template_id` | Each element is a template ID. |
| 512 | `for template_id, attributes in templates.items()` | Visits every entry. |
| 513 | `if isinstance(attributes, dict) and "parent" in attributes and attributes["parent"] is None` | Keeps entries that are dictionaries, have a `parent` key, and whose parent is `None`. The guards skip malformed entries instead of crashing. `_check_template` reports a malformed entry at line 522 only when another entry is a valid root. If every entry lacks `parent` or is not a dictionary, line 516 raises first and `_check_template` never runs (RVW-014). |
| 514 | `]` | Ends the list. |
| 515 | `if not root_ids:` | No root found. An empty mapping `{}` also lands here, and so does a mapping whose entries all lack `parent` or are not dictionaries. For example, `{"Template_0": {"name": "A", "report_type": "Layout:basic", "children": []}}` gets the no-root message, not "missing a necessary key: 'parent'" (RVW-014). |
| 516 | `raise ValueError("No report or root template found in the provided templates.")` | Raises `ValueError`. On `main`, serverless raised `ADRException` with this text (RVW-001). |
| 517 | `if len(root_ids) != 1:` | More than one root. |
| 518 | `raise ValueError("The provided templates must contain exactly one root template.")` | Raises. On `main` the loaders used the first root and ignored the rest. |
| 519 | `root_id = root_ids[0]` | Stores the single root ID. |

### 1.10 `validate_template_tree`: Per-entry checks and child map

`common_utils.py:521-531`.

| Line | Code | What it does |
|------|------|--------------|
| 521 | `for template_id, attributes in templates.items():` | Visits every entry. |
| 522 | `_check_template(template_id, attributes)` | Runs every attribute check from sections 1.3 to 1.8, with no logger. It runs only after the root checks at lines 515-518 pass (RVW-014). Its `params` and `sort_selection` checks repeat the model setters, and `populate_template` runs `_check_template` again at line 567 (RVW-005). After this loop, every entry is a dictionary with a list of valid child IDs and a valid parent. |
| 523 | (blank) | |
| 524 | `child_parents = {}` | Starts a map from child ID to the template that lists it. |
| 525 | `for template_id, attributes in templates.items():` | Visits every entry again. |
| 526 | `for child_id in attributes["children"]:` | Visits each listed child. |
| 527 | `if child_id not in templates:` | The child must have its own entry. |
| 528 | `raise ValueError(f"Missing child template '{child_id}' under '{template_id}'.")` | Raises for a child with no entry. |
| 529 | `if child_id in child_parents:` | The child must not be listed twice, under the same parent or under two parents. |
| 530 | `raise ValueError(f"Child template '{child_id}' is listed more than once.")` | Raises. |
| 531 | `child_parents[child_id] = template_id` | Records who lists this child. |

### 1.11 `validate_template_tree`: Parent consistency

`common_utils.py:533-544`.

| Line | Code | What it does |
|------|------|--------------|
| 533 | `if root_id in child_parents:` | The root must not be anyone's child. |
| 534 | `raise ValueError(f"A cycle lists root template '{root_id}' as a child.")` | Raises. |
| 535 | `for template_id, attributes in templates.items():` | Visits every entry. |
| 536 | `if template_id == root_id:` | Skips the root, which has no parent. |
| 537 | `continue` | Moves to the next entry. |
| 538 | `parent_id = attributes["parent"]` | Reads the declared parent. It cannot be `None` here, because a second root was rejected at line 517. |
| 539 | `if parent_id not in templates:` | The parent must have an entry. |
| 540 | `raise ValueError(f"Missing parent template '{parent_id}' for '{template_id}'.")` | Raises. |
| 541 | `if template_id not in child_parents:` | The template must be listed by some parent. |
| 542 | `raise ValueError(f"Orphaned template '{template_id}' is not listed under its parent.")` | Raises for an orphan. On `main` the loaders skipped orphans silently. |
| 543 | `if child_parents[template_id] != parent_id:` | The template that lists it must be the parent it declares. |
| 544 | `raise ValueError(f"The parent of '{template_id}' does not match its listed parent.")` | Raises. |

### 1.12 `validate_template_tree`: Cycle check and return

`common_utils.py:546-563`. After section 1.11, every non-root template has exactly one parent that lists it, and the root has none. A cycle can still exist if it is not connected to the root, for example `Template_1` and `Template_3` listing each other. This block finds such cycles with a depth-first search that uses an explicit stack instead of recursion. The block has no explanatory comment (RVW-007). A simpler alternative is in `REVIEW.md` Suggestions.

| Line | Code | What it does |
|------|------|--------------|
| 546 | `visited = set()` | IDs whose whole subtree has been checked. |
| 547 | `visiting = set()` | IDs on the current search path. Meeting one again means a cycle. |
| 548 | `for template_id in templates:` | Starts a search from every template not yet checked, so detached parts are covered. |
| 549 | `if template_id in visited:` | Skips templates already checked. |
| 550 | `continue` | Moves to the next start. |
| 551 | `pending = [(template_id, False)]` | The stack. Each entry is `(id, finished)`. `False` means "enter this node"; `True` means "all its children are done". |
| 552 | `while pending:` | Runs until the stack is empty. |
| 553 | `current_id, finished = pending.pop()` | Takes the top entry. |
| 554 | `if finished:` | The node's children were all processed. |
| 555 | `visiting.remove(current_id)` | Takes it off the current path. |
| 556 | `visited.add(current_id)` | Marks it fully checked. |
| 557 | `elif current_id in visiting:` | Entering a node that is already on the path. |
| 558 | `raise ValueError(f"A cycle includes template '{current_id}'.")` | Raises with a node in the cycle. |
| 559 | `elif current_id not in visited:` | Entering a new node. A node already in `visited` is skipped. |
| 560 | `visiting.add(current_id)` | Puts it on the path. |
| 561 | `pending.append((current_id, True))` | Schedules its "finished" entry, which runs after its children. |
| 562 | `pending.extend((child_id, False) for child_id in templates[current_id]["children"])` | Pushes each child to be entered. |
| 563 | `return root_id` | All checks passed; returns the root ID for the loader to use. |

### 1.13 `populate_template` (unchanged, called by both loaders)

`common_utils.py:566-577`.

| Line | Code | What it does |
|------|------|--------------|
| 566 | `def populate_template(id_str, attr, parent_template, create_template_func, logger=None, *args):` | Builds one template object. `create_template_func` is the mode-specific factory; `*args` are passed to it first. |
| 567 | `_check_template(id_str, attr, logger)` | Checks the entry again, this time with the logger so unknown keys produce warnings. After preflight this cannot raise. The second pass is part of the duplicated work in RVW-005. |
| 568 | `template = create_template_func(` | Calls the factory. |
| 569 | `*args, name=attr["name"], parent=parent_template, report_type=attr["report_type"]` | Passes name, parent object, and report type. |
| 570 | `)` | Ends the call. |
| 571 | `template.set_params(attr["params"] if "params" in attr else {})` | Stores `params`, or an empty dictionary. |
| 572 | `if "sort_selection" in attr and attr["sort_selection"] != "":` | Only sets a sort selection when one is given and not empty. |
| 573 | `template.set_sort_selection(value=attr["sort_selection"])` | Stores it. |
| 574 | `template.set_tags(attr["tags"] if "tags" in attr else "")` | Stores tags, or `""`. |
| 575 | `template.set_filter(filter_str=attr["item_filter"] if "item_filter" in attr else "")` | Stores the filter, or `""`. |
| 576 | (blank) | |
| 577 | `return template` | Returns the new template. |

## 2. Serverless template import (`serverless/adr.py`)

### 2.1 Imports

`src/ansys/dynamicreporting/core/serverless/adr.py:64,73-78`.

| Line | Code | What it does |
|------|------|--------------|
| 64 | `from django.db import DatabaseError, connections, transaction` | Adds `transaction` to the existing import. `transaction.atomic()` groups database writes. |
| 73 | `from ..common_utils import (` | Starts a multi-line import. The branch reformats the old single-line import to add one name. |
| 74 | `PDFPageSize,` | Unchanged name. |
| 75 | `populate_template,` | Unchanged name. |
| 76 | `resolve_install_info,` | Unchanged name. |
| 77 | `validate_template_tree,` | New name: The preflight from section 1. |
| 78 | `)` | Ends the import. |

### 2.2 Helpers used by `load_templates` (unchanged)

`serverless/adr.py:1189-1196` (`_create_template_with_parent`):

| Line | Code | What it does |
|------|------|--------------|
| 1189 | `def _create_template_with_parent(template_type: type[Template], **kwargs: Any) -> Template:` | Static helper that creates a template of the given class. |
| 1190 | `"""Internal helper to create a template and attach it to its parent."""` | Docstring. |
| 1191 | `template = template_type.create(**kwargs)` | Creates and saves the template in the `"default"` database. |
| 1192 | `parent = kwargs.get("parent")` | Reads the parent, if any. |
| 1193 | `if parent is not None:` | Only for child templates. |
| 1194 | `parent.children.append(template)` | Adds the child to the parent's ordered list. |
| 1195 | `parent.save()` | Saves the parent. |
| 1196 | `return template` | Returns the new template. |

`serverless/adr.py:1243-1268` (`_populate_template`, `_build_templates_from_parent`):

| Line | Code | What it does |
|------|------|--------------|
| 1243 | `def _populate_template(self, id_str, attr, parent_template) -> Template:` | Builds one serverless template from JSON. |
| 1249 | `return populate_template(` | Delegates to the shared builder. |
| 1250 | `id_str,` | Template ID. |
| 1251 | `attr,` | Its attributes. |
| 1252 | `parent_template,` | Parent object, or `None` for the root. |
| 1253 | `ADR._create_template_with_parent,` | The factory above. |
| 1254 | `self._logger,` | Logger for unknown-key warnings. |
| 1255 | `Template,` | Passed through `*args` as the factory's first argument (`template_type`). |
| 1256 | `)` | Ends the call. |
| 1258 | `def _build_templates_from_parent(self, parent_id_str, parent_template, templates_json):` | Recursively creates the children of one template. |
| 1260 | `children_id_strs = templates_json[parent_id_str]["children"]` | Reads the child IDs. |
| 1261 | `if not children_id_strs:` | No children. |
| 1262 | `return` | Recursion stops here. |
| 1264 | `for child_id_str in children_id_strs:` | Visits each child in order. |
| 1265 | `child_attr = templates_json[child_id_str]` | Reads its attributes. Preflight guarantees the entry exists. |
| 1266 | `child_template = self._populate_template(child_id_str, child_attr, parent_template)` | Creates it under the parent. |
| 1267 | `child_template.save()` | Saves it. |
| 1268 | `self._build_templates_from_parent(child_id_str, child_template, templates_json)` | Recurses into its children. |

### 2.3 `load_templates_from_file` (unchanged caller)

`serverless/adr.py:1284-1290`.

| Line | Code | What it does |
|------|------|--------------|
| 1284 | `if not Path(file_path).exists():` | Checks that the file exists. |
| 1285 | `raise FileNotFoundError(f"The file '{file_path}' does not exist.")` | Raises if not. |
| 1287 | `with open(file_path, encoding="utf-8") as f:` | Opens the file as UTF-8 text. |
| 1288 | `templates_json = json.load(f)` | Parses it. Invalid JSON raises `json.JSONDecodeError`. |
| 1290 | `self.load_templates(templates_json)` | Hands the dictionary to `load_templates`. |

### 2.4 `load_templates`

`serverless/adr.py:1292-1312`.

| Line | Code | What it does |
|------|------|--------------|
| 1292 | `def load_templates(self, templates: dict) -> None:` | Public method. Signature unchanged. |
| 1301 | `Raises` | Docstring section. |
| 1302 | `------` | Underline. |
| 1303 | `ValueError` | The branch replaces `ADRException` with `ValueError` here (RVW-001). `TemplateEditorJSONLoadingError` is not listed, although it can be raised (RVW-004). |
| 1304 | `If the mapping does not define a single consistent template tree,` | Describes the error. |
| 1305 | `or params or sort selection is invalid.` | Continues the description. |
| 1307 | `root_id_str = validate_template_tree(templates)` | Runs the preflight. Any problem raises here, before the database is touched. |
| 1308 | `with transaction.atomic():` | Opens a transaction on the `"default"` database. If an exception leaves this block, Django rolls back every write made inside it. |
| 1309 | `root_attr = templates[root_id_str]` | Reads the root's attributes. |
| 1310 | `root_template = self._populate_template(root_id_str, root_attr, None)` | Creates the root (no parent). |
| 1311 | `root_template.save()` | Saves it. |
| 1312 | `self._build_templates_from_parent(root_id_str, root_template, templates)` | Creates the rest of the tree. When the block ends without an exception, the transaction commits. |

Control flow and state:

- Invalid input: `validate_template_tree` raises `ValueError` (tree, `params`, `sort_selection`, no root) or `TemplateEditorJSONLoadingError` (entry shape, names, keys, `report_type`, `item_filter`). Nothing is written.
- Valid input, all saves succeed: The transaction commits; the database gains the whole tree.
- Valid input, a save fails part-way (for example a database error): The exception leaves the `with` block, Django rolls back the root and earlier children, and the exception reaches the caller. `test_load_templates_rolls_back_child_save_failure` shows this with a real database.

## 3. Service-mode template import

### 3.1 `Server.load_templates`

`src/ansys/dynamicreporting/core/utils/report_remote_server.py:1405-1418`.

| Line | Code | What it does |
|------|------|--------------|
| 1405 | `def load_templates(self, templates: dict, logger=None):` | Low-level loader. `logger` and the return value have no hints (RVW-002). |
| 1406-1413 | (docstring) | Describes the input. It has no Raises section (RVW-004). |
| 1414 | `root_id_str = common_utils.validate_template_tree(templates)` | Runs the preflight. On `main` this was a loop that looked for a root and, if none existed, left `root_id_str` unset so the next line raised `UnboundLocalError`. |
| 1415 | `root_attr = templates[root_id_str]` | Reads the root's attributes. |
| 1416 | `root_template = self._populate_template(root_id_str, root_attr, None, logger)` | Creates the root object locally. |
| 1417 | `self.put_objects(root_template)` | Sends it to the server. |
| 1418 | `self._build_templates_from_parent(root_id_str, root_template, templates, logger)` | Creates and sends the rest. |

There is no transaction in service mode. A send that fails after earlier sends leaves those templates on the server. Preflight makes that rarer; it does not cover checks that run only inside setters (REVIEW.md S6).

### 3.2 `Server._populate_template` and `_build_templates_from_parent`

`report_remote_server.py:1420-1441`.

| Line | Code | What it does |
|------|------|--------------|
| 1420 | `def _populate_template(self, id_str, attr, parent_template, logger=None):` | Builds one remote template. |
| 1421 | `return populate_template(id_str, attr, parent_template, self.create_template, logger)` | Delegates to the shared builder with the remote factory. |
| 1423 | `def _build_templates_from_parent(` | Starts the recursive builder. No type hints (RVW-002). |
| 1424 | `self, parent_id_str, parent_template, templates_json, logger=None` | Parent ID, parent object, full mapping, optional logger. |
| 1425 | `):` | Ends the signature. |
| 1426 | `children_id_strs = templates_json[parent_id_str]["children"]` | Reads the child IDs. |
| 1427 | `if not children_id_strs:` | No children. |
| 1428 | `return` | Recursion stops. |
| 1430 | `child_templates = []` | Collects the new child objects. |
| 1431 | `for child_id_str in children_id_strs:` | Visits each child in order. |
| 1432 | `child_attr = templates_json[child_id_str]` | Reads its attributes. |
| 1433 | `child_template = self._populate_template(` | Creates it. |
| 1434 | `child_id_str, child_attr, parent_template, logger` | Under this parent. |
| 1435 | `)` | Ends the call. |
| 1436 | `child_templates.append(child_template)` | Adds it to the batch. |
| 1438 | `self.put_objects(child_templates)` | Sends all children of this parent in one call. |
| 1440 | `for child_id_str, child_template in zip(children_id_strs, child_templates):` | Changed. Pairs each child ID with its own object. On `main` this loop read only `child_id_str` and reused the variable `child_template` left over from the previous loop, which was always the last child. Every grandchild was therefore attached to the last child. |
| 1441 | `self._build_templates_from_parent(child_id_str, child_template, templates_json, logger)` | Recurses with the correct parent object. |

Definitions used above:

`report_remote_server.py:539-544` (`put_objects`, start):

| Line | Code | What it does |
|------|------|--------------|
| 539 | `def put_objects(self, in_objects):` | Sends one object or a list to the server. |
| 540 | `if not self.valid_database():` | Checks the connection. |
| 541 | `return requests.codes.service_unavailable` | Returns an HTTP 503 code without sending. |
| 542 | `objects = in_objects` | Starts with the input. |
| 543 | `if not isinstance(in_objects, collections.abc.Iterable):` | A single template is not iterable. |
| 544 | `objects = [in_objects]` | Wraps it in a list. |

`report_remote_server.py:912-923` (`create_template`, start):

| Line | Code | What it does |
|------|------|--------------|
| 912 | `def create_template(self, name="New Template", parent=None, report_type="Layout:basic"):` | The remote factory used by `populate_template`. |
| 920 | `templ = report_objects.TemplateREST.factory({"report_type": report_type})` | Builds a local template object of the right class. |
| 921 | `templ.report_type = report_type` | Sets its type. |
| 922 | `if name:` | Only when a name is given. |
| 923 | `templ.name = name` | Sets its name. |

### 3.3 `Service.load_templates` (unchanged public caller)

`src/ansys/dynamicreporting/core/adr_service.py:1066-1119`. This public method reads the file, renames the root if its name is taken, and calls `Server.load_templates`. If that call raises `TemplateEditorJSONLoadingError`, it logs the error and then deletes every server template named like the JSON's original root, which can be the user's existing report (RVW-013).

| Line | Code | What it does |
|------|------|--------------|
| 1066 | `try:` | Starts JSON loading. |
| 1067 | `with open(json_file_path, encoding="utf-8") as file:` | Opens the file. |
| 1068 | `templates_json = json.load(file)` | Parses it. |
| 1069 | `except json.JSONDecodeError as je:` | Invalid JSON. |
| 1070 | `self.logger.error(` | Logs the parse error. |
| 1071 | `"The loaded JSON file does not have a correct JSON format!\n"` | Message, part 1. |
| 1072 | `f"Please check your JSON file path.\nError details: {je}"` | Message, part 2, with the parser's error text. |
| 1073 | `)` | Ends the call. |
| 1074 | `return` | Ends without importing. |
| 1078 | `for template_attr in templates_json.values():` | Looks for the root before any validation. |
| 1079 | `if template_attr["parent"] is None:` | Finds the first root. If the loop reaches a non-dict entry first, this raises `TypeError`; an entry without `parent` raises `KeyError` (RVW-015). |
| 1080 | `loaded_root_name = template_attr["name"]` | Remembers its name. |
| 1081 | `root_attr = template_attr` | Remembers its entry. |
| 1082 | `break` | Stops at the first root. With no root, `loaded_root_name` is never set and line 1091 raises `UnboundLocalError` (pre-existing, RVW-015). |
| 1085 | `templates = self.serverobj.get_objects(objtype=report_objects.TemplateREST)` | Reads existing templates from the server. |
| 1086 | `existing_root_names = set()` | Starts an empty set of names. |
| 1087 | `for template in templates:` | Visits every template on the server. |
| 1088 | `if template.master:` | `master` is `True` for a template with no parent, that is, a root (`report_objects.py:1522`). |
| 1089 | `existing_root_names.add(template.name)` | Records the root's name. |
| 1091 | `if loaded_root_name in existing_root_names:` | Checks for a name clash. |
| 1092-1105 | (rename) | Appends ` (n)` to the root name and logs a warning. |
| 1107 | `try:` | Starts the import. |
| 1108 | `self.serverobj.load_templates(templates_json, self.logger)` | Calls the low-level loader, which now runs the preflight. |
| 1109 | `except adr_utils_exceptions.TemplateEditorJSONLoadingError as e:` | Catches only this type. A `ValueError` from the preflight is not caught and reaches the caller (RVW-004). |
| 1110 | `self.logger.error(` | Logs the schema error. |
| 1111 | `"The loaded JSON file does not conform to the schema!\nPlease check your JSON file.\n"` | Message, part 1. |
| 1112 | `f"Error details: {e}"` | Message, part 2, with the exception text. |
| 1113 | `)` | Ends the call. The method does not return here; it goes on to the cleanup below. |
| 1114 | (blank) | |
| 1115 | `# Clean up already-put template objects` | Comment. It no longer matches the code: The preflight raises every `TemplateEditorJSONLoadingError` before anything is sent, so no imported template exists to clean up (RVW-013). |
| 1116 | `all_templates = self.serverobj.get_objects(objtype=report_objects.TemplateREST)` | Reads every template on the server again. |
| 1117 | `for template in all_templates:` | Visits each one, root or child. |
| 1118 | `if template.name == loaded_root_name:` | Compares with the JSON's original root name, not the renamed one. After a clash, the import's root was renamed at line 1105, so this matches the user's existing report. Without a clash, it can still match child templates that share the name. |
| 1119 | `self.serverobj.del_objects(template)` | Deletes each match from the server. The method then returns `None`. This is data loss on the user's server, and the branch widens the inputs that reach it (RVW-013). |

## 4. Serverless image validation (`serverless/item.py`)

### 4.1 Definitions used by this section

`src/ansys/dynamicreporting/core/constants.py:68-69`:

| Line | Code | What it does |
|------|------|--------------|
| 68 | `ENHANCED_IMAGE_EXTENSIONS = ("tif", "tiff")` | Extensions that may hold an enhanced image. |
| 69 | `IMAGE_EXTENSIONS = ("png", "jpg", "jpeg") + ENHANCED_IMAGE_EXTENSIONS` | All accepted image extensions. `jpeg` was already here on `main`. |

`serverless/item.py:40,42,49,65` (imports):

| Line | Code | What it does |
|------|------|--------------|
| 40 | `from contextlib import suppress` | Used to ignore an `OSError` while closing the image. |
| 42 | `import io` | Used to read image bytes from memory. |
| 49 | `from PIL import Image as PILImage` | Pillow's image module. |
| 65 | `from ..utils.report_utils import is_enhanced` | The enhanced-TIFF detector. |

`serverless/item.py:289-310` (`FileValidator.process`, the parent validator):

| Line | Code | What it does |
|------|------|--------------|
| 289 | `def process(self, value, obj):` | Validates file content for any file-based item. |
| 291 | `file_str = super().process(value, obj)` | `StringContent.process` requires a string path. |
| 292 | `file_path = Path(file_str)` | Makes a path object. |
| 293 | `if not file_path.is_file():` | The path must be an existing file. |
| 294-297 | `raise ValueError(...)` | Raises if not. |
| 298 | `with file_path.open(mode="rb") as f:` | Opens it in binary mode. |
| 299 | `file = DjangoFile(f)` | Wraps it in a Django file object. |
| 301 | `file_ext = Path(file.name).suffix.lower().lstrip(".")` | Gets the lowercase extension without the dot. `"Case.TIF"` becomes `"tif"`. |
| 302 | `if self.ALLOWED_EXT is not None and file_ext not in self.ALLOWED_EXT:` | Checks the extension against the subclass's list. |
| 303 | `raise ValueError(f"File type {file_ext} is not supported by {obj.__class__}")` | Raises for an unsupported type. |
| 305 | `if file.size == 0:` | Rejects empty files. |
| 306 | `raise ValueError("The file specified is empty")` | Raises. |
| 308 | `obj._file = file` | Stores the file object on the item. |
| 309 | `obj._file_ext = file_ext` | Stores the extension on the item. |
| 310 | `return file_str` | Returns the path string. |

`src/ansys/dynamicreporting/core/utils/report_utils.py:130-167` (`is_enhanced`, body):

| Line | Code | What it does |
|------|------|--------------|
| 144 | `if not image.format == "TIFF":` | Only TIFFs can be enhanced. |
| 145 | `return None` | Not a TIFF. |
| 146 | `frames = image.n_frames` | Number of frames. |
| 147 | `if frames != 3:` | Enhanced TIFFs have exactly three. |
| 148 | `return None` | Not enhanced. |
| 149-154 | (seek and band checks) | Frame 0 must be RGB, frame 1 RGBA, frame 2 a single float band. |
| 155-156 | `if not all([...]): return None` | Any mismatch means not enhanced. This early return leaves the image on frame 2, where line 153 moved it. Pillow's `image.size` reports the current frame, so a caller that reads the image after the check sees frame 2. Service mode then stores frame 2 of such a TIFF as its PNG (`report_utils.py:289-296`). `ImageContent.process` avoids this only by reading `image.size` before the call (RVW-016). |
| 157 | `image.seek(0)` | Goes back to frame 0. Only reached when the band checks pass, so the later exits leave the image on frame 0. |
| 158 | `meta_dict = {TAGS[key]: image.tag[key] for key in image.tag_v2}` | Reads TIFF tags by name. |
| 159-160 | `if not meta_dict.get("ImageDescription"): return None` | Needs a description tag. |
| 161-162 | `json_description = ...; description = json.loads(json_description)` | Parses the description as JSON. |
| 163-166 | (`parts`/`variables` checks) | Both keys must be present and non-empty. |
| 167 | `return json_description` | Returns the JSON text, which is truthy. Every other path returns `None`. |

`serverless/item.py:927,980-993` (`Image._enhanced` and its use in `Image.save`):

| Line | Code | What it does |
|------|------|--------------|
| 927 | `_enhanced: bool = field(compare=False, init=False, default=False)` | Per-item flag; starts `False`. |
| 980 | `target_ext = "png" if not self._enhanced else self._file_ext` | Non-enhanced images are stored as PNG; enhanced ones keep their extension. |
| 981 | `self._orm_instance.payloadfile = f"{self.guid}_image.{target_ext}"` | Names the stored file. |
| 983 | `if self._file_ext != target_ext and target_ext == "png":` | The file needs converting to PNG. |
| 985 | `self._file_ext = target_ext` | Records the new extension before the conversion runs. If the conversion fails, the item keeps `"png"` (RVW-011). |
| 987-989 | `report_utils.png_compatible_image(image).save(self.file_path, format=...)` | Writes a PNG. Pillow cannot write `F`, `CMYK` or `YCbCr` images as PNG, and a truncated TIFF fails when Pillow reads its pixels here. All of these raise `OSError`. |
| 990-991 | `except OSError as e: raise ADRException(...) from e` | Wraps the failure in `ADRException`. `_file_ext` is not restored. |
| 992-993 | `else: self._save_file(self.file_path, img_bytes)` | Enhanced or already-PNG images are stored unchanged. A retry after a failed conversion also lands here, because `_file_ext` is already `"png"`: The second `save()` writes the original TIFF bytes to `<guid>_image.png` and saves the database row (RVW-011). |

### 4.2 `ImageContent.process`

`serverless/item.py:313-329`.

| Line | Code | What it does |
|------|------|--------------|
| 313 | `class ImageContent(FileValidator):` | Validator for image items. |
| 314 | `"""Validator for image payloads, including enhanced images."""` | Docstring. |
| 316 | `ENHANCED_EXT = ENHANCED_IMAGE_EXTENSIONS` | `("tif", "tiff")`. |
| 317 | `ALLOWED_EXT = IMAGE_EXTENSIONS` | PNG, JPG, JPEG, TIF, TIFF. |
| 319 | `def process(self, value, obj):` | No type hints (RVW-002). |
| 320 | `"""Validate an image file and record its metadata."""` | Docstring. |
| 321 | `file_str = super().process(value, obj)` | Runs `FileValidator.process`, which sets `obj._file` and `obj._file_ext`. |
| 322 | `with obj._file.open(mode="rb") as f:` | Reopens the stored file. |
| 323 | `img_bytes = f.read()` | Reads all bytes. |
| 324 | `image = PILImage.open(io.BytesIO(img_bytes))` | Opens the image from memory. Pillow reads only the header at this point. |
| 325 | `obj._width, obj._height = image.size` | Stores width and height. On `main` this line came after `is_enhanced`, which can move to frame 2; it now reads frame 0. This order works around the side effect in `is_enhanced` instead of fixing it (RVW-016). |
| 326 | `obj._enhanced = obj._file_ext in self.ENHANCED_EXT and bool(is_enhanced(image))` | New. For `.tif`/`.tiff`, the flag is `True` only when `is_enhanced` returns metadata; for other extensions `is_enhanced` is not called and the flag is `False`. Every non-enhanced TIFF passes, with no check that `Image.save` can store it as PNG (RVW-011). On `main`, a TIFF without metadata raised `ADRException("The enhanced image is empty")`, and the flag was only ever set to `True`, so reusing an item for a new file could leave a stale `True`. |
| 327 | `with suppress(OSError):` | Ignores an `OSError` from closing. |
| 328 | `image.close()` | Closes the Pillow image. |
| 329 | `return file_str` | Returns the path string. |

Flows:

- PNG or JPEG: `_enhanced` is `False`; `Image.save` stores PNG (JPEG is converted).
- Enhanced TIFF: `_enhanced` is `True`; `Image.save` stores the TIFF as is.
- Ordinary TIFF in a PNG-compatible mode (RGB, RGBA, L, I;16, I): `_enhanced` is `False`; `Image.save` converts to PNG.
- Ordinary TIFF in `F`, `CMYK` or `YCbCr` mode, or a truncated TIFF: `process` accepts it, because it only asks whether a TIFF is enhanced and Pillow reads only the header there. `Image.save` then raises `ADRException` during the PNG conversion ("cannot write mode ... as PNG", or "image file is truncated"). On `main`, `process` rejected these files (RVW-011).
- Retry after that failure: The first `save()` already set `_file_ext = "png"` (line 985), and the item keeps it. A second `save()` on the same item takes the "save as is" branch (lines 992-993), writes the original TIFF bytes to `<guid>_image.png`, and adds a database row. `item.render` then points `<img src>` at a file that holds TIFF data (RVW-011). `Image.create` with one failed save leaves no row and no file.
- A three-frame TIFF whose description is not JSON: `json.loads` inside `is_enhanced` raises `json.JSONDecodeError`. This path is the same on `main`.

## 5. Serverless browser-PDF export (`serverless/adr.py`)

### 5.1 Docstring changes

`serverless/adr.py:2058-2060,2100-2106`.

| Line | Code | What it does |
|------|------|--------------|
| 2058 | `filename : str or Path, optional` | Parameter heading (unchanged). |
| 2059 | `Output PDF path. Missing parent directories are created.` | New sentence describing folder creation. |
| 2060 | ``` If omitted, uses ``"<guid>.pdf"``. ``` | The default name is the template GUID plus `.pdf` (unchanged). |
| 2100 | `OSError` | New entry under Raises. |
| 2101 | `If the output directory or file cannot be created or opened.` | Describes when. |
| 2105 | `The destination is opened before rendering. An existing output file is` | New note, part 1. |
| 2106 | `not overwritten unless rendering succeeds.` | New note, part 2. |

### 5.2 The renderer it calls (definition)

`serverless/adr.py:1651-1664`.

| Line | Code | What it does |
|------|------|--------------|
| 1651 | `def _render_template_as_browser_pdf(` | Private renderer. |
| 1652 | `self,` | The ADR instance. |
| 1653 | `template: Template,` | An already-resolved template object. |
| 1654 | `*,` | Remaining arguments are keyword-only. |
| 1655-1663 | `context`, `item_filter`, `dark_mode`, `landscape`, `margins`, `page_size`, `width`, `height`, `render_timeout` | Rendering options, passed through unchanged. |
| 1664 | `) -> bytes:` | Returns the PDF as bytes, or raises (for example `ADRException` on ADR 26.1, which has no browser package). |

### 5.3 Body of `export_report_as_browser_pdf`

`serverless/adr.py:2134-2173`. The block from 2145 to 2172 has no explanatory comments (RVW-007).

| Line | Code | What it does |
|------|------|--------------|
| 2134 | `if not kwargs:` | At least one lookup argument (such as `name` or `guid`) is required. |
| 2135 | `raise ADRException(` | Raises if none was given. |
| 2136 | `"At least one keyword argument must be provided to fetch the report."` | Message. |
| 2137 | `)` | Ends the call. |
| 2139 | `template = Template.get(**kwargs)` | Looks up the template once. |
| 2140 | `if filename is not None:` | The caller chose a path. |
| 2141 | `output_path = Path(filename)` | Uses it. |
| 2142 | `else:` | No path given. |
| 2143 | `output_path = Path(f"{template.guid}.pdf")` | Uses `<guid>.pdf` in the current folder. On `main` this was computed after rendering; it now comes first. |
| 2145 | `output_path.parent.mkdir(parents=True, exist_ok=True)` | New. Creates missing parent folders. If a parent path exists as a file, this raises `FileExistsError` (an `OSError`) before rendering. |
| 2146 | `try:` | First attempt to open the output. |
| 2147 | `pdf_file = output_path.open("xb")` | Exclusive create in binary mode: Succeeds only if the file does not exist. |
| 2148 | `except FileExistsError:` | The path already exists (a file, or a directory). |
| 2149 | `pdf_file = output_path.open("ab")` | Opens the existing file for appending, which does not erase it. For a directory this raises `IsADirectoryError` (Linux) or `PermissionError` (Windows), both `OSError`, before rendering. |
| 2150 | `created_output = False` | Remembers that this call did not create the file. |
| 2151 | `else:` | The exclusive create worked. |
| 2152 | `created_output = True` | Remembers that this call created the file. |
| 2153 | `try:` | Starts the render-and-write block. |
| 2154 | `with pdf_file:` | Closes the file when the block ends, whether it succeeds or fails. |
| 2155 | `pdf_stream = self._render_template_as_browser_pdf(` | Renders the PDF. |
| 2156 | `template,` | Reuses the template from line 2139, so there is no second lookup. |
| 2157-2165 | `context=context, ... render_timeout=render_timeout,` | Passes every option through. |
| 2166 | `)` | Ends the call. |
| 2167 | `pdf_file.truncate(0)` | Empties the file. For a new file this does nothing; for an existing file this is the first change made to it. |
| 2168 | `pdf_file.write(pdf_stream)` | Writes the PDF. In append mode, Linux and Windows write at the end of the file, which is offset 0 after the truncate. |
| 2169 | `except Exception:` | Any failure in rendering or writing. The `with` block has already closed the file. |
| 2170 | `if created_output:` | Only for a file this call created. |
| 2171 | `output_path.unlink(missing_ok=True)` | Deletes it. Folders created at line 2145 are kept. |
| 2172 | `raise` | Re-raises the original exception. |
| 2173 | `self._logger.info(f"Successfully exported browser PDF to: {output_path}")` | Logs success. Reached only when nothing raised. |

Flows:

- New file, render succeeds: Folders created, file created, PDF written, success logged.
- Existing file, render succeeds: File opened in append mode, emptied, PDF written. A longer old file is fully replaced (`test_export_report_as_browser_pdf_prepares_destination[True]`).
- New file, render fails: The file is deleted; folders created by the call remain; the render error propagates (REVIEW.md S4).
- Existing file, render fails: The file is untouched, because truncation only happens after a successful render; the render error propagates.
- Render succeeds but the write fails part-way (for example a full disk): An existing file has already been emptied and is left partly written; a new file is deleted. The same partial-write risk existed on `main`.
- Parent path is a file, or the target is a directory: `OSError` before rendering; nothing is created.
- No lookup arguments: `ADRException` before any file work.

## 6. Tests

### 6.1 `tests/test_report_remote_server.py`

`test_populate_template_validates_fields_before_creation` (lines 61-80):

| Line | Code | What it does |
|------|------|--------------|
| 61 | `@pytest.mark.unit` | Marks it as a unit test (no server needed). |
| 62 | `@pytest.mark.parametrize(` | Runs the test once per row below. |
| 63 | `"field, value",` | Each row gives a field name and a bad value. |
| 64 | `[` | Starts the rows. |
| 65 | `("children", None),` | `children` is not a list. |
| 66 | `("params", []),` | `params` is a list, not a dictionary. |
| 67 | `("params", {"unsupported": {1}}),` | `params` holds a set, which JSON cannot store. |
| 68 | `("sort_selection", ["all"]),` | `sort_selection` is a list. |
| 69 | `("sort_selection", "invalid"),` | `sort_selection` is an unknown string. |
| 70 | `],` | Ends the rows. |
| 71 | `)` | Ends the decorator. |
| 72 | `def test_populate_template_validates_fields_before_creation(field, value):` | Test function. |
| 73 | `attributes = {"name": "Root", "report_type": "Layout:basic", "parent": None, "children": []}` | A valid root entry. |
| 74 | `attributes[field] = value` | Breaks one field. |
| 75 | `factory = Mock()` | A fake factory that records calls. |
| 77 | `with pytest.raises((ValueError, e.TemplateEditorJSONLoadingError), match=field):` | Expects either exception type, with the field name in the message (RVW-009). |
| 78 | `common_utils.populate_template("Template_0", attributes, None, factory)` | Calls the builder. |
| 80 | `factory.assert_not_called()` | Checks that no template was created. |

`test_populate_template_accepts_optional_fields` (lines 83-100):

| Line | Code | What it does |
|------|------|--------------|
| 83 | `@pytest.mark.unit` | Unit test. |
| 84 | `@pytest.mark.parametrize("sort_selection", ["", "all", "first", "last"])` | Runs once per allowed value. |
| 85 | `def test_populate_template_accepts_optional_fields(sort_selection):` | Test function. |
| 86 | `attributes = {` | Starts a valid root entry. |
| 87 | `"name": "Root",` | Its name. |
| 88 | `"report_type": "Layout:basic",` | A valid report type. |
| 89 | `"parent": None,` | No parent, so it is a root. |
| 90 | `"children": [],` | No children. |
| 91 | `"sort_selection": sort_selection,` | The value under test. The entry has no `item_filter` key. |
| 92 | `}` | Ends the dictionary. |
| 93 | `server = r.Server()` | A `Server` with no connection. |
| 95-97 | `template = common_utils.populate_template("Template_0", attributes, None, server.create_template)` | Builds a real `TemplateREST` object locally. |
| 99 | `assert template.get_sort_selection() == sort_selection` | The value was stored (or left empty for `""`). |
| 100 | `assert template.get_filter() == ""` | A missing `item_filter` becomes `""` instead of `KeyError`. |

`test_load_templates_rejects_malformed_tree_before_creation` (lines 103-174):

| Line | Code | What it does |
|------|------|--------------|
| 103 | `@pytest.mark.unit` | Unit test. |
| 104 | `@pytest.mark.parametrize("loader", ["remote", "serverless"])` | Runs each fault against both loaders. |
| 105-106 | `@pytest.mark.parametrize("fault, message",` | Each row names a fault and a word expected in the message. |
| 108 | `("no_root", "root template"),` | No template has `parent: null`. |
| 109 | `("extra_root", "exactly one root"),` | Two roots. |
| 110 | `("orphan", "Orphaned"),` | A template its parent does not list. |
| 111 | `("two_parents", "listed more than once"),` | One child listed by two parents. |
| 112 | `("duplicate_child", "listed more than once"),` | One child listed twice by the same parent. |
| 113 | `("missing_child", "Missing child"),` | A listed child with no entry. |
| 114 | `("missing_children", "children"),` | An entry without `children`. |
| 115 | `("missing_parent", "Missing parent"),` | A parent ID with no entry. |
| 116 | `("parent_mismatch", "does not match"),` | Declared parent differs from the listing parent. |
| 117 | `("root_cycle", "cycle"),` | The root is listed as a child. |
| 118 | `("detached_cycle", "cycle"),` | A cycle not connected to the root. |
| 119 | `("params", "params"),` | Invalid `params`. |
| 120 | `("sort_selection", "sort_selection"),` | Invalid `sort_selection`. |
| 121-122 | `],` / `)` | End the rows and the decorator. |
| 123 | `def test_load_templates_rejects_malformed_tree_before_creation(monkeypatch, loader, fault, message):` | Test function. |
| 124 | `sample_file = Path(__file__).parent / "test_data" / "sample.json"` | The four-template fixture: `Template_0` (A) has children `Template_1` (B) and `Template_2` (C); `Template_2` has child `Template_3` (D). |
| 125 | `templates = json.loads(sample_file.read_text(encoding="utf-8"))` | Loads a fresh copy. |
| 126 | `if fault == "no_root":` | First fault. Exactly one branch of this `if`/`elif` chain runs. |
| 127 | `templates["Template_0"]["parent"] = "Template_3"` | Gives the root a parent, so no entry has `parent: null`. |
| 128 | `elif fault == "extra_root":` | Next fault. |
| 129 | `templates["Template_1"]["parent"] = None` | Makes B a second root. |
| 130 | `elif fault == "orphan":` | Next fault. |
| 131 | `templates["Template_0"]["children"].remove("Template_1")` | A stops listing B, but B still names A as its parent. |
| 132 | `elif fault == "two_parents":` | Next fault. |
| 133 | `templates["Template_1"]["children"].append("Template_3")` | B also lists D, which C already lists. |
| 134 | `elif fault == "duplicate_child":` | Next fault. |
| 135 | `templates["Template_0"]["children"].append("Template_1")` | A lists B twice. |
| 136 | `elif fault == "missing_child":` | Next fault. |
| 137 | `del templates["Template_3"]` | Removes D's entry, while C still lists D. |
| 138 | `elif fault == "missing_children":` | Next fault. |
| 139 | `del templates["Template_3"]["children"]` | Removes D's `children` key. |
| 140 | `elif fault == "missing_parent":` | Next fault. |
| 141 | `templates["Template_3"]["parent"] = "Template_99"` | D names a parent that does not exist. |
| 142 | `elif fault == "parent_mismatch":` | Next fault. |
| 143 | `templates["Template_3"]["parent"] = "Template_1"` | D says B is its parent, but C lists it. |
| 144 | `elif fault == "root_cycle":` | Next fault. |
| 145 | `templates["Template_3"]["children"].append("Template_0")` | D lists A, so the root becomes a child. |
| 146 | `elif fault == "detached_cycle":` | Next fault. Lines 147-151 build a loop that is not connected to A. |
| 147 | `templates["Template_0"]["children"] = []` | A, the root, no longer lists any children. |
| 148 | `templates["Template_1"]["parent"] = "Template_3"` | B now names D as its parent. |
| 149 | `templates["Template_1"]["children"] = ["Template_2"]` | B lists C. |
| 150 | `templates["Template_2"]["parent"] = "Template_1"` | C now names B as its parent. C still lists D, and D still names C as its parent. |
| 151 | `templates["Template_3"]["children"] = ["Template_1"]` | D lists B. Now B lists C, C lists D, and D lists B: A loop. Every parent link matches its listing, so only the cycle check catches it. |
| 152 | `elif fault == "params":` | Next fault. |
| 153 | `templates["Template_3"]["params"] = []` | D's `params` is a list. |
| 154 | `else:` | The last fault, `sort_selection`. |
| 155 | `templates["Template_3"]["sort_selection"] = "invalid"` | D's `sort_selection` is an unknown string. |
| 157 | `if loader == "remote":` | Remote case. |
| 158 | `client = r.Server()` | An unconnected `Server`. |
| 159 | `writer = Mock(side_effect=AssertionError("Invalid templates must not be persisted"))` | A fake sender that fails the test if called. |
| 160 | `monkeypatch.setattr(client, "put_objects", writer)` | Replaces `put_objects` on this instance. |
| 161 | `else:` | Serverless case. |
| 162 | `from ansys.dynamicreporting.core.serverless import ADR` | Imports the class. |
| 164 | `client = object.__new__(ADR)` | Creates an instance without running `__init__` (RVW-009). |
| 165 | `client._logger = None` | Sets the one attribute the loader reads. |
| 166 | `factory = Mock(side_effect=AssertionError("Invalid templates must not be created"))` | A fake builder that fails if called. |
| 167 | `monkeypatch.setattr(client, "_populate_template", factory)` | Replaces the private builder (RVW-009). |
| 169 | `with pytest.raises((ValueError, e.TemplateEditorJSONLoadingError), match=message):` | Expects either type, with the expected word. |
| 170 | `client.load_templates(templates)` | Runs the loader. |
| 172 | `factory.assert_not_called()` | Nothing was created. |
| 173 | `if loader == "remote":` | Remote only. |
| 174 | `writer.assert_not_called()` | Nothing was sent. |

`test_load_templates_preserves_remote_branch_parents` (lines 177-196):

| Line | Code | What it does |
|------|------|--------------|
| 177 | `@pytest.mark.unit` | Unit test. |
| 178 | `def test_load_templates_preserves_remote_branch_parents(monkeypatch):` | Regression test for the `zip` fix. |
| 179-180 | `sample_file = ...; templates = json.loads(...)` | Loads the fixture. |
| 181 | `templates["Template_1"]["children"] = ["Template_4"]` | B gets a child. |
| 182 | `templates["Template_4"] = dict(templates["Template_3"], name="E", parent="Template_1")` | Adds E under B. Now both B and C have a child. |
| 183 | `saved_templates = []` | Collects every sent object. |
| 184 | `server = r.Server()` | Unconnected `Server`. |
| 186 | `def save_templates(objects):` | Fake `put_objects`. |
| 187 | `saved_templates.extend(objects if isinstance(objects, list) else [objects])` | Records one object or a list. |
| 189 | `monkeypatch.setattr(server, "put_objects", save_templates)` | Installs the fake. |
| 191 | `server.load_templates(templates)` | Runs the real loader. |
| 193 | `by_name = {template.name: template for template in saved_templates}` | Indexes by name. |
| 194 | `assert set(by_name) == {"A", "B", "C", "D", "E"}` | All five were sent. |
| 195 | `assert by_name["E"].parent == by_name["B"].guid` | E's parent is B. On `main` it was C (the last child of A). |
| 196 | `assert by_name["D"].parent == by_name["C"].guid` | D's parent is C. |

### 6.2 `tests/serverless/test_adr.py`

These tests use the `adr_serverless` fixture, which sets up serverless ADR with a real database (`tests/serverless/conftest.py:33-90`).

Imports added at lines 24 and 41: `import json` and `from ansys.dynamicreporting.core.utils.exceptions import TemplateEditorJSONLoadingError`.

`test_load_templates_from_file_requires_root` (lines 1719-1726):

| Line | Code | What it does |
|------|------|--------------|
| 1719 | `@pytest.mark.ado_test` | Marks a test that needs ADR. |
| 1720 | `@pytest.mark.parametrize("templates", [{}, {"Template_0": {"parent": "Template_1"}}])` | An empty mapping, and a mapping whose only entry has a parent. |
| 1721 | `def test_load_templates_from_file_requires_root(adr_serverless, tmp_path, templates):` | Test function. |
| 1722 | `template_file = tmp_path / "rootless.json"` | A file in pytest's temporary folder. |
| 1723 | `template_file.write_text(json.dumps(templates), encoding="utf-8")` | Writes the mapping. |
| 1725 | `with pytest.raises(ValueError, match="No report or root template"):` | Expects `ValueError` (RVW-001). |
| 1726 | `adr_serverless.load_templates_from_file(template_file)` | Loads through the file entry point. |

`test_load_templates_rolls_back_invalid_child` (lines 1729-1741). The invalid `report_type` is caught by preflight, so this test does not reach the transaction (RVW-008).

| Line | Code | What it does |
|------|------|--------------|
| 1729 | `@pytest.mark.ado_test` | Needs ADR. |
| 1730 | `def test_load_templates_rolls_back_invalid_child(adr_serverless):` | Test function. |
| 1731 | `from ansys.dynamicreporting.core.serverless import Template` | Imports `Template`. |
| 1733-1734 | `sample_file = ...; templates = json.loads(...)` | Loads the fixture. |
| 1735 | `templates["Template_3"]["report_type"] = "Layout:invalid"` | Breaks D's type. |
| 1736 | `existing_guids = set(Template.filter().values_list("guid", flat=True))` | Records the GUIDs already in the database. |
| 1738 | `with pytest.raises(TemplateEditorJSONLoadingError, match="invalid 'report_type'"):` | Expects the template-JSON error. |
| 1739 | `adr_serverless.load_templates(templates)` | Runs the loader. |
| 1741 | `assert set(Template.filter().values_list("guid", flat=True)) == existing_guids` | No new template remains. |

`test_load_templates_rolls_back_child_save_failure` (lines 1744-1764):

| Line | Code | What it does |
|------|------|--------------|
| 1744 | `@pytest.mark.ado_test` | Needs ADR. |
| 1745 | `def test_load_templates_rolls_back_child_save_failure(adr_serverless, monkeypatch):` | Test function. |
| 1746 | `from ansys.dynamicreporting.core.serverless import Template` | Imports `Template`. |
| 1748-1749 | `sample_file = ...; templates = json.loads(...)` | Loads a valid fixture. |
| 1750 | `existing_guids = set(Template.filter().values_list("guid", flat=True))` | Records existing GUIDs. |
| 1751 | `real_save = Template.save` | Keeps the real method. |
| 1753 | `def fail_child_save(template, *args, **kwargs):` | Replacement for `Template.save`. |
| 1754 | `if template.name == templates["Template_3"]["name"]:` | Only for D, the last template saved. |
| 1755 | `assert existing_guids < set(Template.filter().values_list("guid", flat=True))` | Checks that A, B, and C are already in the database at this moment. |
| 1756 | `raise ADRException("Child save failed")` | Simulates a failure. |
| 1757 | `return real_save(template, *args, **kwargs)` | Every other save works normally. |
| 1759 | `monkeypatch.setattr(Template, "save", fail_child_save)` | Installs the replacement for this test only. |
| 1761 | `with pytest.raises(ADRException, match="Child save failed"):` | Expects the simulated error. |
| 1762 | `adr_serverless.load_templates(templates)` | Runs the loader. |
| 1764 | `assert set(Template.filter().values_list("guid", flat=True)) == existing_guids` | A, B, and C were rolled back. |

`test_export_report_as_browser_pdf_prepares_destination` (lines 2260-2283):

| Line | Code | What it does |
|------|------|--------------|
| 2260 | `@pytest.mark.ado_test` | Needs ADR. |
| 2261 | `@pytest.mark.parametrize("existing", [False, True])` | Runs without and with an existing file. |
| 2262-2264 | `def test_export_report_as_browser_pdf_prepares_destination(adr_serverless, tmp_path, monkeypatch, existing):` | Test function. |
| 2265 | `from ansys.dynamicreporting.core.serverless import BasicLayout` | A concrete template class. |
| 2267-2269 | `template = adr_serverless.create_template(BasicLayout, name="PreparedPDFDestination", parent=None)` | Creates a root template. |
| 2270 | `output_path = tmp_path / "new" / "nested" / "report.pdf"` | A path whose folders do not exist yet. |
| 2271 | `if existing:` | For the existing-file case. |
| 2272 | `output_path.parent.mkdir(parents=True)` | Creates the folders. |
| 2273 | `output_path.write_bytes(b"Previous PDF contents longer than the replacement")` | Writes an old file longer than the new PDF. |
| 2275 | `def render_pdf(self, template, **kwargs):` | Fake renderer. |
| 2276 | `assert output_path.parent.is_dir()` | Checks that folders exist before rendering. |
| 2277 | `return b"%PDF-prepared"` | Returns short PDF bytes. |
| 2279 | `monkeypatch.setattr(ADR, "_render_template_as_browser_pdf", render_pdf)` | Replaces the renderer, which needs a browser. |
| 2281 | `adr_serverless.export_report_as_browser_pdf(filename=output_path, guid=template.guid)` | Runs the export. |
| 2283 | `assert output_path.read_bytes() == b"%PDF-prepared"` | The file holds exactly the new bytes; no tail of the old file is left. |

`test_export_report_as_browser_pdf_destination_error_precedes_rendering` (lines 2286-2309):

| Line | Code | What it does |
|------|------|--------------|
| 2286 | `@pytest.mark.ado_test` | Needs ADR. |
| 2287 | `@pytest.mark.parametrize("destination", ["parent_file", "directory"])` | Two kinds of unusable path. |
| 2288-2290 | `def test_export_report_as_browser_pdf_destination_error_precedes_rendering(...)` | Test function. |
| 2291 | `from ansys.dynamicreporting.core.serverless import BasicLayout` | Template class. |
| 2293-2295 | `template = adr_serverless.create_template(BasicLayout, name="InvalidPDFDestination", parent=None)` | Creates a template. |
| 2296 | `output_path = tmp_path / "blocked"` | Base path. |
| 2297 | `if destination == "parent_file":` | First case. |
| 2298 | `output_path.write_bytes(b"Not a directory")` | Makes `blocked` a file. |
| 2299 | `output_path = output_path / "report.pdf"` | Targets a path under that file, so `mkdir` must fail. |
| 2300 | `else:` | Second case. |
| 2301 | `output_path.mkdir()` | Makes `blocked` a directory and targets it directly. |
| 2303 | `def unexpected_render(self, template, **kwargs):` | Fake renderer. |
| 2304 | `pytest.fail("The browser must not render when the PDF destination is invalid")` | Fails the test if rendering starts. |
| 2306 | `monkeypatch.setattr(ADR, "_render_template_as_browser_pdf", unexpected_render)` | Installs it. |
| 2308 | `with pytest.raises(OSError):` | Expects an `OSError`. |
| 2309 | `adr_serverless.export_report_as_browser_pdf(filename=output_path, guid=template.guid)` | Runs the export. |

`test_export_report_as_browser_pdf_render_failure_preserves_destination` (lines 2312-2335):

| Line | Code | What it does |
|------|------|--------------|
| 2312 | `@pytest.mark.ado_test` | Needs ADR. |
| 2313 | `@pytest.mark.parametrize("existing", [False, True])` | Without and with an existing file. |
| 2314-2316 | `def test_export_report_as_browser_pdf_render_failure_preserves_destination(...)` | Test function. |
| 2317 | `from ansys.dynamicreporting.core.serverless import BasicLayout` | Template class. |
| 2319 | `template = adr_serverless.create_template(BasicLayout, name="FailedPDFDestination", parent=None)` | Creates a template. |
| 2320 | `output_path = tmp_path / "report.pdf"` | Target path. |
| 2321 | `if existing:` | Existing-file case. |
| 2322 | `output_path.write_bytes(b"Existing PDF contents")` | Writes an old file. |
| 2324 | `def render_pdf(self, template, **kwargs):` | Fake renderer. |
| 2325 | `raise ADRException("PDF rendering failed")` | Always fails. |
| 2327 | `monkeypatch.setattr(ADR, "_render_template_as_browser_pdf", render_pdf)` | Installs it. |
| 2329 | `with pytest.raises(ADRException, match="PDF rendering failed"):` | Expects the render error. |
| 2330 | `adr_serverless.export_report_as_browser_pdf(filename=output_path, guid=template.guid)` | Runs the export. |
| 2332 | `if existing:` | Existing-file case. |
| 2333 | `assert output_path.read_bytes() == b"Existing PDF contents"` | The old file is unchanged. |
| 2334 | `else:` | New-file case. |
| 2335 | `assert not output_path.exists()` | The file created by the call was deleted. |

### 6.3 `tests/serverless/test_item.py`

`test_table_conditional_formatting` (lines 895-936) was added by commit `cc78a078be`. It tests table conditional formatting, which no production change on this branch touches, and it fails in CI (RVW-003).

| Line | Code | What it does |
|------|------|--------------|
| 895 | `@pytest.mark.ado_test` | Needs ADR. |
| 896 | `@pytest.mark.parametrize("dtype", ["f8", "S20"])` | Numeric and byte-string table data. |
| 897-903 | `@pytest.mark.parametrize("formatting_rule", [...])` | One rule with and one without a trailing newline: Cells in column `outlet_vel-op *` with value below 10 get a red background and contrasting text. |
| 904 | `def test_table_conditional_formatting(adr_serverless, formatting_rule, dtype):` | Test function. |
| 905 | `import numpy as np` | NumPy. |
| 906 | `from data.conditional_format import ConditionalFormattingHTMLStyle` | Imports a module from the ADR installation, not from this package. |
| 908 | `from ansys.dynamicreporting.core.serverless import Table` | Table item class. |
| 910-916 | `table = Table(name=..., content=np.array([[100, 9], [100, 10]], dtype=dtype), ...)` | A 2x2 table; only cell `[0, 1]` (value 9) is below 10. |
| 917 | `table.rowlbls = ["Base DP", "DP1"]` | Row labels. |
| 918 | `table.collbls = ["inlet_vel [m/s]", "outlet_vel-op [m/s]"]` | Column labels; the second matches the rule. |
| 919 | `table.table_cond_format = formatting_rule` | Sets the rule. |
| 920 | `table.save()` | Saves the table. |
| 922 | `loaded_table = Table.get(guid=table.guid)` | Reloads it. |
| 923 | `assert loaded_table.table_cond_format == formatting_rule` | The rule round-trips. |
| 925-930 | `styles = ConditionalFormattingHTMLStyle().compute_style_array(...)` | Computes per-cell styles with ADR's own code. |
| 931 | `assert "background-color: #cc1919" in styles[0, 1]` | Cell `[0, 1]` is red. |
| 932 | `assert "color: #ffffff" in styles[0, 1]` | With white text. |
| 933-935 | `assert not styles[1, 1]`, `[0, 0]`, `[1, 0]` | Other cells have no style. |
| 936 | `assert styles[0, 1] in loaded_table.render(context={"format": "html"})` | Renders the table as HTML. In CI this raises `TemplateDoesNotExist: data/item_detail_simple.html`. |

`test_item_is_enhanced` (lines 1160-1173), now parametrized:

| Line | Code | What it does |
|------|------|--------------|
| 1160 | `@pytest.mark.ado_test` | Needs ADR. |
| 1161 | `@pytest.mark.parametrize("filename, enhanced", [("nexus_logo.png", False), ("case.tif", True)])` | A PNG (not enhanced) and the enhanced TIFF fixture. |
| 1162 | `def test_item_is_enhanced(adr_serverless, filename, enhanced):` | Test function. |
| 1163 | `from ansys.dynamicreporting.core.serverless import Image` | Image item class. |
| 1166-1171 | `intro_image = Image(name=..., content=str(Path(__file__).parent / "test_data" / filename), ...)` | Builds the item, which runs `ImageContent.process`. |
| 1173 | `assert intro_image.enhanced is enhanced` | The flag matches the file. |

`test_image_conversion_to_png` (lines 1219-1245), now parametrized over the suffix:

| Line | Code | What it does |
|------|------|--------------|
| 1219 | `@pytest.mark.ado_test` | Needs ADR. |
| 1220 | `@pytest.mark.parametrize("suffix", [".jpg", ".jpeg", ".JPEG"])` | Three JPEG spellings, including upper case. |
| 1221 | `def test_image_conversion_to_png(adr_serverless, suffix):` | Test function. |
| 1224 | `with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:` | A temporary file with that suffix. |
| 1225-1227 | `tmp_path = Path(tmp.name); img = PILImage.new(...); img.save(tmp_path, "JPEG")` | Writes a red 10x10 JPEG. |
| 1229-1237 | `image_obj = Image.create(...)` | Creates and saves an image item. |
| 1238 | `file_path = Path(image_obj.file_path)` | Where the item stored its file. |
| 1239-1243 | `assert (Path(image_obj._file.name).suffix == suffix and file_path.is_file() and file_path.suffix == ".png")` | The source kept its suffix; the stored file exists and is PNG. |
| 1244-1245 | `finally: tmp_path.unlink(missing_ok=True)` | Deletes the temporary file. |

`test_non_enhanced_tiff_converts_to_png` (lines 1328-1349), which replaces `test_is_enhanced_fails_on_non_enhanced_tiff`:

| Line | Code | What it does |
|------|------|--------------|
| 1328 | `@pytest.mark.ado_test` | Needs ADR. |
| 1329 | `@pytest.mark.parametrize("suffix", [".tif", ".tiff"])` | Both TIFF spellings. |
| 1330 | `def test_non_enhanced_tiff_converts_to_png(adr_serverless, tmp_path, suffix):` | Test function. |
| 1331 | `from ansys.dynamicreporting.core.serverless import Image` | Image item class. |
| 1333 | `image_path = tmp_path / f"ordinary{suffix}"` | Target path. |
| 1334 | `PILImage.new("RGB", (10, 20), color="blue").save(image_path, format="TIFF")` | Writes a plain one-frame RGB TIFF, 10 wide and 20 tall. |
| 1336-1343 | `image_obj = Image.create(...)` | Creates and saves the item. On `main` this raised `ADRException("The enhanced image is empty")`. |
| 1345 | `assert image_obj.enhanced is False` | Not enhanced. |
| 1346 | `assert (image_obj.width, image_obj.height) == (10, 20)` | Size read correctly. |
| 1347 | `with PILImage.open(image_obj.file_path) as stored_image:` | Opens the stored file. |
| 1348 | `assert stored_image.format == "PNG"` | It was converted to PNG. |
| 1349 | `assert stored_image.size == (10, 20)` | Size unchanged. |

## 7. Paths not verified at runtime

- A successful real browser render through `export_report_as_browser_pdf`. It needs ADR 27.1 or later; this review had ADR 26.1 only. The success path is covered by tests that replace the renderer.
- A write failure after a successful render (for example a full disk). Described from code only.
- Serverless rollback with a database other than SQLite. Described from Django's documentation only.
