.. _ref_json_import_guide:

JSON item import
################

.. warning::

   **Beta.** The format and the Python API may change in a future release. A
   breaking change to the format raises the major number of ``schema_version``.

PyDynamicReporting can create report items from one JSON document. The same
document works with
:func:`Service.import_items_from_json<ansys.dynamicreporting.core.Service.import_items_from_json>`
(service mode) and
:func:`ADR.import_items_from_json<ansys.dynamicreporting.core.serverless.ADR.import_items_from_json>`
(serverless mode).

This import creates items only. To import report templates, use
:func:`Service.load_templates<ansys.dynamicreporting.core.Service.load_templates>`
or
:func:`ADR.load_templates_from_file<ansys.dynamicreporting.core.serverless.ADR.load_templates_from_file>`.

Quick start
-----------

Write a document:

.. code:: json

   {
     "schema_version": "1.0.0",
     "application": "thermal_solver",
     "items": [
       {
         "type": "string",
         "name": "Summary",
         "tags": "section=intro",
         "content": "Simulation completed successfully."
       },
       {
         "type": "image",
         "name": "Contour",
         "content": "contour.png"
       }
     ]
   }

Then import it:

.. code:: python

   import ansys.dynamicreporting.core as adr

   adr_service = adr.Service(ansys_installation=r"C:\Program Files\ANSYS Inc\v261")
   adr_service.connect(url="http://localhost:8010")

   count = adr_service.import_items_from_json(r"D:\runs\42\report.json")
   print(f"Imported {count} items")

In serverless mode, the call is the same:

.. code:: python

   from ansys.dynamicreporting.core.serverless import ADR

   adr_obj = ADR(
       ansys_installation=r"C:\Program Files\ANSYS Inc\v261", db_directory=r"D:\db"
   )
   adr_obj.setup()

   count = adr_obj.import_items_from_json(r"D:\runs\42\report.json")

You can also pass a document that is already in memory as a dictionary. A
dictionary has no folder, so relative file paths are read from the current
working directory. Use absolute paths in that case:

.. code:: python

   count = adr_obj.import_items_from_json(document)

The document
------------

==================  ========  ==================================================
Key                 Required  Description
==================  ========  ==================================================
``schema_version``  yes       Format version, ``"1.0.0"`` for this release. See
                              `Versioning`_.
``application``     no        Name of the program that produced the data. Up to
                              40 characters.
``items``           yes       The items to create. Can be an empty list.
==================  ========  ==================================================

If you set ``application``, all items from the document go into a new session
with that application name. You can then find them in a report with a filter
such as ``A|s_app|cont|thermal_solver;``.

Items
-----

Every item has these keys:

============  ========  ======================================================
Key           Required  Description
============  ========  ======================================================
``type``      yes       One of the item types below.
``name``      yes       Item name.
``content``   yes       The item content. Its form depends on the type.
``source``    no        Where the item came from. Defaults to
                        ``"json_import"``.
``sequence``  no        A number used to order items. Defaults to ``0``.
``tags``      no        ADR tags, such as ``"section=intro run=42"``.
============  ========  ======================================================

==========  ===================================================================
``type``    ``content``
==========  ===================================================================
``string``  Text.
``html``    HTML text.
``table``   The table data. See `Tables`_.
``tree``    A list of tree nodes. See `Trees`_.
``image``   Path to a ``.png``, ``.jpg``, ``.jpeg``, ``.tif``, or ``.tiff`` file.
``anim``    Path to an ``.mp4`` file.
``scene``   Path to a 3D file, such as ``.stl``, ``.ply``, ``.avz``, or ``.glb``.
``file``    Path to any file.
==========  ===================================================================

File paths can be absolute, or relative to the folder that holds the JSON file.
Only import documents you trust: paths can point anywhere on your computer.

Tables
------

A table's ``content`` holds the data in ``array`` and, optionally, its number
format in ``dtype``. Each inner list of ``array`` is one row, and one row is one
series, such as all the ``time`` values. ``dtype`` is ``"f8"`` (the default)
for numbers or ``"S"`` for text.

.. code:: json

   {
     "type": "table",
     "name": "Probe Table",
     "content": {
       "array": [[0.0, 1.0], [300.1, 320.5], [290.0, 295.2]],
       "dtype": "f8"
     },
     "labels_row": ["time", "T_max", "T_min"],
     "xaxis": "time",
     "yaxis": ["T_max", "T_min"],
     "plot": "line"
   }

Tables also accept the ADR table properties as extra keys next to
``content``, such as ``labels_row``, ``labels_column``, ``xaxis``, ``yaxis``,
``plot``, ``format``, and ``title``. Other item types ignore these keys.

Trees
-----

A tree's ``content`` is a list of nodes. Each node has a ``key``, a ``name``,
and a ``value``, and can have ``children``, a list of more nodes.

.. code:: json

   {
     "type": "tree",
     "name": "Mesh",
     "content": [
       {
         "key": "assembly",
         "name": "Assembly",
         "value": null,
         "children": [
           {"key": "part", "name": "Part A", "value": 1204},
           {"key": "part", "name": "Part B", "value": 876}
         ]
       }
     ]
   }

If the import fails
-------------------

If anything in the document is wrong, nothing is imported and
``JSONImportError`` is raised. Its message lists every problem, with the
position and name of each item:

.. code:: text

   The JSON import failed : 2 problems found:
   items[1] ('Notes'): 'type' must be one of ['anim', 'file', ...], got 'text'
   items[3] ('Probe'): 'content' is required

If the items can't be saved, for example because the database or server is
unavailable, the import also raises ``JSONImportError`` and tries to remove
anything it already saved. In rare cases, such as losing the connection during
that cleanup, some items can remain.

A missing or unreadable file raises ``InvalidPath``. In service mode, calling
the import before connecting raises ``ConnectionToServiceError``.

.. code:: python

   from ansys.dynamicreporting.core.exceptions import JSONImportError

Keys that the format doesn't know are ignored, and a warning is logged.

Importing again
---------------

Each import creates new items. Importing the same document twice creates
every item twice.

Differences between modes
-------------------------

Service mode and serverless mode check a few things differently:

- In serverless mode, ``html`` content must contain at least one HTML tag.
- In service mode, the table row and column labels ``rowlbls`` and ``collbls``
  must have one label per row and per column. Serverless mode doesn't check
  this.
- In serverless mode, a table's ``content`` can be a plain list of rows. Service
  mode needs ``{"array": ...}``, so use that form to work in both modes.
- The service limits ``application`` to 40 characters, ``name`` to 255, and
  ``source`` to 80. Serverless mode enforces these limits only when it uses a
  PostgreSQL database.

Versioning
----------

``schema_version`` is required and uses semantic versioning,
``MAJOR.MINOR.PATCH``, such as ``"1.0.0"``. It is separate from the
PyDynamicReporting version.

This release reads ``1.0.x`` versions, such as ``"1.0.0"`` or ``"1.0.2"``. A
different major version, or a newer minor version such as ``"1.1.0"``, is
rejected. To read a newer document, upgrade PyDynamicReporting.
