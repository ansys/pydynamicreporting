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

"""Reading and writing JSON import documents.

The template and item imports share one document format. Its top level holds
``schema_version`` and the optional ``application``, ``templates`` and
``items`` sections. Each import reads its own section and ignores the others,
so one document can hold both.
"""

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

DOCUMENT_KEYS = ("schema_version", "application", "templates", "items")
"""Keys allowed at the top of a document."""


def read_document(
    document: str | os.PathLike | dict, logger: logging.Logger
) -> tuple[dict, Path | None]:
    """Read an import document and check the top level both imports share.

    Parameters
    ----------
    document : str, os.PathLike, or dict
        Path to the JSON document, or the already-decoded document.
    logger : logging.Logger
        Logger for warnings.

    Returns
    -------
    tuple
        ``(document, base_dir)``. ``document`` is the decoded document.
        ``base_dir`` is the folder that holds the JSON file, or ``None`` for a
        dict.

    Raises
    ------
    InvalidPath
        If the file is missing or can't be read.
    JSONImportError
        If the file isn't valid JSON, the document isn't a JSON object, or its
        ``schema_version`` is missing or not supported.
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
    for key in raw:
        if key not in DOCUMENT_KEYS:
            logger.warning("Unknown key %r is ignored.", key)
    return raw, base_dir


def get_section(raw: dict, key: str, logger: logging.Logger) -> list:
    """Return the ``templates`` or ``items`` section of a document.

    Parameters
    ----------
    raw : dict
        A document checked by :func:`read_document`.
    key : str
        ``"templates"`` or ``"items"``.
    logger : logging.Logger
        Logger for warnings.

    Returns
    -------
    list
        The section. A warning is logged when it is empty.

    Raises
    ------
    JSONImportError
        If the section is missing or isn't a list.
    """
    section = raw.get(key)
    if section is None:
        raise JSONImportError(extra_detail=f"'{key}' is required")
    if not isinstance(section, list):
        raise JSONImportError(extra_detail=f"'{key}' must be a list, got {type(section).__name__}")
    if not section:
        logger.warning("The document has no %s.", key)
    return section


def problems_error(problems: list[str]) -> JSONImportError:
    """Return the error that reports every problem found in a section.

    Parameters
    ----------
    problems : list of str
        One line per problem, each starting with where it was found.

    Returns
    -------
    JSONImportError
        The error to raise. Its message counts the problems and lists them.
    """
    count = len(problems)
    summary = f"{count} problem{'' if count == 1 else 's'} found:"
    return JSONImportError(extra_detail="\n".join([summary, *problems]))


def save_document(document: dict, filename: str | os.PathLike) -> None:
    """Write a document as indented UTF-8 JSON, replacing any existing file.

    Parameters
    ----------
    document : dict
        The document to write.
    filename : str or os.PathLike
        Path of the JSON file.
    """
    with open(filename, "w", encoding="utf-8") as handle:
        json.dump(document, handle, indent=4)
