# Copyright (C) 2023 - 2026 Synopsys, Inc. and ANSYS, Inc. All rights reserved.
# SPDX-License-Identifier: MIT
#
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Shared reading and checking of JSON item import documents.

``Server.import_items_from_json`` (service mode) and
``ADR.import_items_from_json`` (serverless mode) both use these functions.
Each mode passes in its own item types, file types and extra attributes, and
a ``build`` function that turns one checked item into an unsaved model object.
"""

from collections.abc import Callable, Collection, Mapping
import json
import logging
import os
from pathlib import Path
import re

from ...exceptions import InvalidPath, JSONImportError

SCHEMA_VERSION = "1.0.0"
"""Newest format version this release reads. It is separate from the package version."""

_SEMVER = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
"""``MAJOR.MINOR.PATCH`` without leading zeros, pre-release or build parts."""

DEFAULT_SOURCE = "json_import"
"""``source`` of imported items that don't set one."""

DOCUMENT_KEYS = ("schema_version", "application", "items")
"""Keys allowed at the top of a document."""

ITEM_FIELDS = ("name", "source", "sequence", "tags", "content")
"""Item keys passed to the model as fields."""

REQUIRED_ITEM_KEYS = ("type", "name", "content")
"""Item keys that must be present and not null."""

JSON_TYPES = {"name": str, "source": str, "sequence": int, "tags": str}
"""JSON types checked here. The models check everything else."""


def load_document(
    document: str | os.PathLike | dict, logger: logging.Logger
) -> tuple[str | None, list, Path | None]:
    """Read an import document and check its top level.

    Parameters
    ----------
    document : str, os.PathLike, or dict
        Path to the JSON document, or the already-decoded document.
    logger : logging.Logger
        Logger for warnings.

    Returns
    -------
    tuple
        ``(application, items, base_dir)``. ``application`` is ``None`` when the
        document doesn't set it. ``base_dir`` is the folder that holds the JSON
        file, or ``None`` for a dict.

    Raises
    ------
    InvalidPath
        If the file is missing or can't be read.
    JSONImportError
        If the file isn't valid JSON, or the top level of the document is invalid.
    """
    base_dir = None
    if isinstance(document, (str, os.PathLike)):
        try:
            # utf-8-sig also reads plain UTF-8; some Windows editors add a byte-order mark.
            with open(document, encoding="utf-8-sig") as handle:
                raw = json.load(handle)
        except OSError as exc:
            raise InvalidPath(extra_detail=f"{document}: {exc}") from exc
        except ValueError as exc:
            # Invalid UTF-8 or invalid JSON.
            raise JSONImportError(extra_detail=f"{document} is not valid JSON: {exc}") from exc
        base_dir = Path(document).parent
    else:
        raw = document

    if not isinstance(raw, dict):
        raise JSONImportError(
            extra_detail=f"the document must be a JSON object, got {type(raw).__name__}"
        )
    version = raw.get("schema_version")
    match = _SEMVER.fullmatch(version) if isinstance(version, str) else None
    if match is None:
        raise JSONImportError(
            extra_detail=(
                "'schema_version' is required and must be 'MAJOR.MINOR.PATCH', "
                f"for example '{SCHEMA_VERSION}', got {version!r}"
            )
        )
    major, minor, _ = (int(part) for part in match.groups())
    supported_major, supported_minor, _ = (int(part) for part in SCHEMA_VERSION.split("."))
    # Same major, and no newer minor: a newer minor can add keys this release doesn't know.
    if major != supported_major or minor > supported_minor:
        raise JSONImportError(
            extra_detail=(
                f"'schema_version' {version!r} isn't supported. This release reads "
                f"{supported_major}.{supported_minor}.x and older {supported_major}.x "
                "versions; upgrade PyDynamicReporting to read newer ones."
            )
        )
    application = raw.get("application")
    if application is not None and not isinstance(application, str):
        raise JSONImportError(
            extra_detail=f"'application' must be a string, got {type(application).__name__}"
        )
    items = raw.get("items")
    if items is None:
        raise JSONImportError(extra_detail="'items' is required")
    if not isinstance(items, list):
        raise JSONImportError(extra_detail=f"'items' must be a list, got {type(items).__name__}")

    for key in raw:
        if key not in DOCUMENT_KEYS:
            logger.warning("Unknown key %r is ignored.", key)
    if not items:
        logger.warning("The document has no items.")
    return application, items, base_dir


def _parse_item(
    raw: object,
    where: str,
    item_types: Collection[str],
    file_types: Collection[str],
    extra_attrs: Mapping[str, Collection[str]],
    base_dir: Path | None,
    logger: logging.Logger,
) -> tuple[str, dict, dict]:
    """Check one item and split it into model fields and extra attributes.

    Raises ``TypeError`` or ``ValueError`` describing the first problem found.
    """
    if not isinstance(raw, dict):
        raise TypeError(f"an item must be a JSON object, got {type(raw).__name__}")
    for key in REQUIRED_ITEM_KEYS:
        if raw.get(key) is None:
            raise ValueError(f"'{key}' is required")
    item_type = raw["type"]
    if not isinstance(item_type, str) or item_type not in item_types:
        allowed = ", ".join(repr(name) for name in sorted(str(name) for name in item_types))
        raise ValueError(f"'type' must be one of [{allowed}], got {item_type!r}")
    for key, kind in JSON_TYPES.items():
        value = raw.get(key)
        # JSON keeps booleans and numbers apart, but Python's bool is an int.
        if value is not None and (not isinstance(value, kind) or isinstance(value, bool)):
            raise TypeError(f"'{key}' must be of type {kind.__name__}, got {type(value).__name__}")

    attr_names = extra_attrs.get(item_type, ())
    for key in raw:
        if key != "type" and key not in ITEM_FIELDS and key not in attr_names:
            logger.warning("%s: unknown key %r is ignored.", where, key)

    # A null optional key counts as omitted, so the model's default applies.
    fields = {key: raw[key] for key in ITEM_FIELDS if raw.get(key) is not None}
    fields.setdefault("source", DEFAULT_SOURCE)
    content = fields["content"]
    if item_type in file_types and isinstance(content, str) and base_dir is not None:
        # Joining keeps an absolute path unchanged.
        fields["content"] = str(base_dir / content)
    attrs = {key: raw[key] for key in attr_names if raw.get(key) is not None}
    return item_type, fields, attrs


def build_items(
    raw_items: list,
    build: Callable[[str, dict, dict], object],
    *,
    item_types: Collection[str],
    file_types: Collection[str],
    extra_attrs: Mapping[str, Collection[str]],
    base_dir: Path | None,
    logger: logging.Logger,
) -> list:
    """Check and build every item, without saving any.

    Parameters
    ----------
    raw_items : list
        The document's ``items``.
    build : callable
        Called as ``build(item_type, fields, attrs)`` for each checked item, and
        returns the unsaved model object. ``fields`` are the model fields, and
        ``attrs`` are the extra attributes allowed for that item type.
    item_types : collection of str
        Item types the mode accepts.
    file_types : collection of str
        Item types whose ``content`` is a file path.
    extra_attrs : mapping of str to collection of str
        Extra attribute names each item type accepts, such as table settings.
    base_dir : pathlib.Path or None
        Folder that relative file paths resolve against, or ``None``.
    logger : logging.Logger
        Logger for warnings and per-item errors.

    Returns
    -------
    list
        The built objects, in document order.

    Raises
    ------
    JSONImportError
        If any item is invalid. The message lists every problem.
    """
    built = []
    problems = []
    for index, raw in enumerate(raw_items):
        name = raw.get("name") if isinstance(raw, dict) else None
        where = f"items[{index}] ({name!r})"
        try:
            item_type, fields, attrs = _parse_item(
                raw, where, item_types, file_types, extra_attrs, base_dir, logger
            )
            built.append(build(item_type, fields, attrs))
        except Exception as exc:
            # Any failure of one item is collected and reported with the others. The
            # traceback only helps with unexpected errors, so it goes to DEBUG.
            logger.warning("%s could not be imported: %s", where, exc)
            logger.debug("%s could not be imported.", where, exc_info=True)
            problems.append(f"{where}: {exc}")
    if problems:
        count = len(problems)
        summary = f"{count} problem{'' if count == 1 else 's'} found:"
        raise JSONImportError(extra_detail="\n".join([summary, *problems]))
    return built
