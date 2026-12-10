# Copyright (C) 2023 - 2026 ANSYS, Inc. and/or its affiliates.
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

"""
.. _ref_json_item_import:

Import report items from a JSON document
========================================

Build a JSON document, write it to disk, and import it with
:func:`Service.import_items_from_json<ansys.dynamicreporting.core.Service.import_items_from_json>`.

The same document works in serverless mode with
:func:`ADR.import_items_from_json<ansys.dynamicreporting.core.serverless.adr.ADR.import_items_from_json>`.

.. warning::

   **Beta.** The format and the Python API may change in a future release.
   For the format, see :ref:`ref_json_import_guide`.

.. note::

   This import creates items only. The same document can also hold report
   templates, which
   :func:`Service.import_templates_from_json<ansys.dynamicreporting.core.Service.import_templates_from_json>`
   imports, as in :ref:`ref_json`. See :ref:`ref_create_report_templates`
   for creating report templates in Python.

.. note::

   This example assumes that you have a local Ansys installation.

"""

###############################################################################
# Build the document
# ------------------
# ``application`` names the program that produced the data. All items from
# this document go into one session with that name.

import json
from pathlib import Path

import ansys.dynamicreporting.core as adr

document = {
    "schema_version": "1.0.0",
    "application": "thermal_solver",
    "items": [
        {
            "type": "string",
            "name": "Summary",
            "tags": "section=intro",
            "content": "Simulation completed successfully.",
        },
        {
            "type": "html",
            "name": "Notes",
            "tags": "section=intro",
            "content": "<p>All results within range.</p>",
        },
        {
            "type": "table",
            "name": "Probe Table",
            "tags": "section=results",
            "content": {
                "array": [[0.0, 1.0], [300.1, 320.5], [290.0, 295.2]],
                "dtype": "f8",
            },
            "labels_row": ["time", "T_max", "T_min"],
            "xaxis": "time",
            "yaxis": ["T_max", "T_min"],
            "plot": "line",
        },
        {
            "type": "tree",
            "name": "Mesh",
            "tags": "section=results",
            "content": [
                {
                    "key": "assembly",
                    "name": "Assembly",
                    "value": None,
                    "children": [
                        {"key": "part", "name": "Part A", "value": 1204},
                        {"key": "part", "name": "Part B", "value": 876},
                    ],
                }
            ],
        },
    ],
}

###############################################################################
# Write it to a file
# ------------------
# Relative file paths in a document are read from the folder that holds the
# JSON file, so keep the JSON next to any images it uses.

run_directory = Path("thermal_run_42")
run_directory.mkdir(exist_ok=True)

document_path = run_directory / "report.json"
document_path.write_text(json.dumps(document, indent=2), encoding="utf-8")

###############################################################################
# Import it
# ---------
# The import returns the number of items it created.

adr_service = adr.Service(ansys_installation=r"C:\Program Files\ANSYS Inc\v261")
adr_service.connect(url="http://localhost:8010")

count = adr_service.import_items_from_json(document_path)
print(f"Imported {count} items")

###############################################################################
# View the report
# ---------------

adr_service.visualize_report()
