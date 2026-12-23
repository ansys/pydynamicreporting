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

"""Converting the ``templates`` section of a JSON import document.

A document lists templates, and each one names itself with ``guid``. The
template loaders work on a mapping of each ``guid`` to the template's other
keys. The template keys themselves, and the tree they describe, are checked by
the loaders, so this module only converts between the list and the mapping.
"""

import logging
import os
import uuid

from .document import SCHEMA_VERSION, get_section, problems_error, read_document


def _is_guid(value: object) -> bool:
    """Return whether ``value`` is a string that holds a GUID."""
    if not isinstance(value, str):
        return False
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def load_template_document(
    document: str | os.PathLike | dict, logger: logging.Logger
) -> dict[str, dict]:
    """Read an import document and return its templates, keyed by ``guid``.

    Parameters
    ----------
    document : str, os.PathLike, or dict
        Path to the JSON document, or the already-decoded document.
    logger : logging.Logger
        Logger for warnings.

    Returns
    -------
    dict
        Each template's ``guid`` mapped to its other keys, in document order.
        Empty when the document lists no templates.

    Raises
    ------
    InvalidPath
        If the file is missing or can't be read.
    JSONImportError
        If the file isn't valid JSON, the top level of the document is invalid,
        or a template isn't a JSON object with a unique ``guid``. The
        message lists every such problem.
    """
    raw, _ = read_document(document, logger)
    templates = {}
    problems = []
    for index, entry in enumerate(get_section(raw, "templates", logger)):
        where = f"templates[{index}]"
        if not isinstance(entry, dict):
            problem = f"a template must be a JSON object, got {type(entry).__name__}"
        elif not _is_guid(entry.get("guid")):
            problem = f"'guid' is required and must be a GUID, got {entry.get('guid')!r}"
        elif entry["guid"] in templates:
            problem = f"'guid' {entry['guid']!r} is used by more than one template"
        else:
            # Copy, so the loaders never change the caller's document.
            templates[entry["guid"]] = {key: value for key, value in entry.items() if key != "guid"}
            continue
        logger.warning("%s could not be imported: %s", where, problem)
        problems.append(f"{where}: {problem}")
    if problems:
        raise problems_error(problems)
    return templates


def build_template_document(templates: dict[str, dict], guid_ids: dict[str, int]) -> dict:
    """Build an import document from an exported template tree.

    Parameters
    ----------
    templates : dict
        Each template's ``Template_N`` label mapped to its other keys, as the
        template tree exporters build it for the deprecated format.
    guid_ids : dict
        Each template's GUID mapped to the ``N`` in its label.

    Returns
    -------
    dict
        The document, ready for :func:`json.dump` or a template import.
    """
    guids = {f"Template_{number}": str(guid) for guid, number in guid_ids.items()}
    return {
        "schema_version": SCHEMA_VERSION,
        "templates": [
            {
                "guid": guids[label],
                # Leaves out the "guid" of the deprecated format, which is random or None.
                **{key: value for key, value in attrs.items() if key != "guid"},
                "parent": None if attrs["parent"] is None else guids[attrs["parent"]],
                "children": [guids[child] for child in attrs["children"]],
            }
            for label, attrs in templates.items()
        ],
    }
