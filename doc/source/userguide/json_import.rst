.. _ref_json_import_guide:

JSON import and export
######################

.. warning::

   **Beta.** The item import (``import_items_from_json`` and the ``items``
   section) may change in a future release. The template import and export are
   not Beta. A breaking change to the format raises the major number of
   ``schema_version``.

PyDynamicReporting reads report templates and report items from one JSON
document, and writes report templates to it. The same document works in
service mode, in serverless mode, and with the low-level ``Server`` API:

.. list-table::
   :header-rows: 1

   * - Mode
     - Import templates
     - Import items
     - Export templates
   * - Service
     - :meth:`Service.import_templates_from_json <ansys.dynamicreporting.core.Service.import_templates_from_json>`
     - :meth:`Service.import_items_from_json <ansys.dynamicreporting.core.Service.import_items_from_json>`
     - :meth:`Report.export_templates_to_json <ansys.dynamicreporting.core.Report.export_templates_to_json>`
   * - Serverless
     - :meth:`ADR.import_templates_from_json <ansys.dynamicreporting.core.serverless.adr.ADR.import_templates_from_json>`
     - :meth:`ADR.import_items_from_json <ansys.dynamicreporting.core.serverless.adr.ADR.import_items_from_json>`
     - :meth:`Template.export_templates_to_json <ansys.dynamicreporting.core.serverless.template.Template.export_templates_to_json>`
   * - Low-level
     - ``Server.import_templates_from_json``
     - ``Server.import_items_from_json``
     - ``Server.export_templates_to_json``

Quick start
-----------

Write a document. This one holds a report with one section, and two items:

.. code:: json

   {
     "schema_version": "1.0.0",
     "templates": [
       {
         "guid": "3f2b8c1e-5d47-4a90-9c6b-1e7a2d4f8b03",
         "name": "Thermal Report",
         "report_type": "Layout:basic",
         "parent": null,
         "children": ["a81d6e52-0c3f-4b7e-8f19-6d5c2b9e7a40"],
         "item_filter": "",
         "params": {"HTML": "<h1>Thermal Report</h1>"}
       },
       {
         "guid": "a81d6e52-0c3f-4b7e-8f19-6d5c2b9e7a40",
         "name": "Results",
         "report_type": "Layout:panel",
         "parent": "3f2b8c1e-5d47-4a90-9c6b-1e7a2d4f8b03",
         "children": [],
         "item_filter": "A|i_src|cont|thermal_solver;"
       }
     ],
     "items": [
       {
         "type": "string",
         "name": "Summary",
         "source": "thermal_solver",
         "tags": "section=intro",
         "content": "Simulation completed successfully."
       },
       {
         "type": "image",
         "name": "Contour",
         "source": "thermal_solver",
         "content": "contour.png"
       }
     ]
   }

Then import the templates and the items. Each method reads its own section of
the document and returns the number of objects it created:

.. code:: python

   import ansys.dynamicreporting.core as adr

   adr_service = adr.Service(ansys_installation=r"C:\Program Files\ANSYS Inc\v261")
   adr_service.connect(url="http://localhost:8010")

   template_count = adr_service.import_templates_from_json(r"D:\runs\42\report.json")
   item_count = adr_service.import_items_from_json(r"D:\runs\42\report.json")
   print(f"Imported {template_count} templates and {item_count} items")

   adr_service.get_report(report_name="Thermal Report").visualize()

In serverless mode, the calls are the same:

.. code:: python

   from ansys.dynamicreporting.core.serverless import ADR

   adr_obj = ADR(
       ansys_installation=r"C:\Program Files\ANSYS Inc\v261", db_directory=r"D:\db"
   )
   adr_obj.setup()

   template_count = adr_obj.import_templates_from_json(r"D:\runs\42\report.json")
   item_count = adr_obj.import_items_from_json(r"D:\runs\42\report.json")

You can also pass a document that is already in memory as a dictionary. A
dictionary has no folder, so relative item file paths are read from the current
working directory. Use absolute paths in that case:

.. code:: python

   count = adr_obj.import_items_from_json(document)

The document
------------

==================  ===========================================================
Key                 Description
==================  ===========================================================
``schema_version``  Required. Format version, ``"1.0.0"`` for this release. See
                    `Versioning`_.
``templates``       The report templates. Required by the template import. See
                    `Templates`_.
``items``           The items to create. Required by the item import. See
                    `Items`_.
==================  ===========================================================

Each import reads its own section and ignores the other one, so one document
can hold a report and its items. A section can be an empty list. The import
then creates nothing and logs a warning. Other top-level keys are ignored, and
a warning is logged.

To find the imported items in a report, set the same ``source`` on each item
and use a filter such as ``A|i_src|cont|thermal_solver;``.

Templates
---------

``templates`` lists the templates of one report. Each template names itself
with ``guid``, and refers to its parent and children by their ``guid``:

==================  ========  =================================================
Key                 Required  Description
==================  ========  =================================================
``guid``            yes       GUID of the template. Each template needs its
                              own. The export writes the GUID that the
                              template has in the database.
``name``            yes       Template name. The name of the top-level template
                              is the report name.
``report_type``     yes       Template type, such as ``"Layout:basic"``. See
                              the list after this table.
``parent``          yes       ``guid`` of the parent template, or ``null`` for
                              the top-level template.
``children``        yes       ``guid`` of each child template, in order. Can
                              be an empty list.
``item_filter``     no        Item filter, such as
                              ``"A|i_tags|cont|section=intro;"``. Leave it out
                              or use ``""`` for no filter.
``params``          no        Template parameters and properties, as an
                              object, such as ``{"HTML": "<h1>Results</h1>"}``.
``sort_selection``  no        ``"all"``, ``"first"``, ``"last"``, or ``""`` for
                              none.
``tags``            no        Template tags, such as ``"section=results"``.
==================  ========  =================================================

``report_type`` is ``Layout:`` followed by one of ``basic``, ``panel``,
``box``, ``tabs``, ``carousel``, ``slider``, ``footer``, ``header``,
``iterator``, ``tagprops``, ``toc``, ``reportlink``, ``userdefined``,
``datafilter``, ``pptx``, or ``pptxslide``, or ``Generator:`` followed by one
of ``tablemerge``, ``tablereduce``, ``tablemap``, ``tablerowcolumnfilter``,
``tablevaluefilter``, ``tablesortfilter``, ``sqlquery``, ``treemerge``,
``itemscomparison``, or ``statistical``.

The templates must form one report: exactly one template has ``parent`` set to
``null``, and every other template is listed in the ``children`` of its parent.
The import starts at the top-level template and follows ``children``, so the
order of the list doesn't matter. Keys that the format doesn't know are
ignored, and a warning is logged.

The import creates new templates with new GUIDs, so you can import a document
into the database it came from. It updates ``parent``, ``children``, and the
child positions of a ``Layout:box`` template (``params["boxes"]``) to match. A
``Layout:reportlink`` template keeps linking to the same report.

To write a document yourself, create each GUID with ``str(uuid.uuid4())``.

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
~~~~~~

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
~~~~~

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

Exporting templates
-------------------

The export writes the template tree of one report as a document that holds
``schema_version`` and ``templates``. Every mode can import it. You can call
the export on the report, or let the export find the report:

.. list-table::
   :header-rows: 1

   * - Mode
     - On the report
     - Find the report
   * - Service
     - ``Report.export_templates_to_json(filename)``
     - ``Service.export_templates_to_json(report_name, filename)``
   * - Serverless
     - ``Template.export_templates_to_json(filename)``
     - ``ADR.export_templates_to_json(filename, **kwargs)``
   * - Low-level
     - Not available
     - ``Server.export_templates_to_json(report_guid, filename)``

Each of these methods has an ``export_templates_to_dict`` counterpart with the
same arguments except ``filename``. It returns the document as a dictionary,
which you can pass straight to ``import_templates_from_json``.

.. code:: python

   # Service mode
   report = adr_service.get_report(report_name="Thermal Report")
   report.export_templates_to_json(r"D:\templates\thermal_report.json")

   # Serverless mode
   adr_obj.export_templates_to_json(
       r"D:\templates\thermal_report.json", name="Thermal Report"
   )

The export:

- Replaces an existing file, and uses the file name as given.
- Exports a whole report only. In serverless mode,
  ``Template.export_templates_to_json`` raises ``ADRException`` for a template
  that has a parent.
- Doesn't include items. To keep a report and its items in one document, add
  an ``items`` section to the exported dictionary and write it to a file in the
  folder that holds the item files:

.. code:: python

   import json

   document = report.export_templates_to_dict()
   document["items"] = [
       {"type": "image", "name": "Contour", "content": "contour.png"},
   ]
   with open(r"D:\runs\42\report.json", "w", encoding="utf-8") as handle:
       json.dump(document, handle, indent=4)

If the import fails
-------------------

Both imports raise these errors:

- ``InvalidPath`` if the file is missing or can't be read.
- ``JSONImportError`` if the file isn't valid JSON, the top level of the
  document is invalid, for example because ``schema_version`` or the import's
  section is missing, or anything in the section is wrong.
- In service mode, ``ConnectionToServiceError`` if you call the import before
  connecting. In serverless mode, ``RuntimeError`` if you call it before
  ``ADR.setup()``.

.. code:: python

   from ansys.dynamicreporting.core.exceptions import JSONImportError

Invalid items
~~~~~~~~~~~~~

If any item in the document is wrong, nothing is imported. The
``JSONImportError`` message lists every problem, with the position and name of
each item:

.. code:: text

   The JSON import failed : 2 problems found:
   items[1] ('Notes'): 'type' must be one of ['anim', 'file', ...], got 'text'
   items[3] ('Probe'): 'content' is required

If the items can't be saved, for example because the database or server is
unavailable, the import also raises ``JSONImportError`` and tries to remove
anything it already saved. In rare cases, such as losing the connection during
that cleanup, some items can remain.

Invalid templates
~~~~~~~~~~~~~~~~~

Before it creates anything, the template import checks that each template is a
JSON object with its own ``guid``. Its ``JSONImportError`` message lists every
such problem:

.. code:: text

   The JSON import failed : 2 problems found:
   templates[1]: 'guid' is required and must be a GUID, got None
   templates[3]: 'guid' 'a81d6e52-0c3f-4b7e-8f19-6d5c2b9e7a40' is used by more than one template

It then checks the other template keys and the tree, and raises
``JSONImportError`` for the first problem. If the templates can't be saved, the
import also raises ``JSONImportError`` and keeps none of them. In service and
low-level mode, some templates can remain if the connection is lost during that
cleanup.

Importing again
---------------

Each import creates new objects. Importing the same document twice creates
every item twice and a second report with the same name.

Differences between modes
-------------------------

For templates:

- In every mode, the imported report keeps the name from the document, so the
  service or database can then hold two reports with the same name.
- To export, service mode finds the report by name; if several reports have
  that name, it uses the first one found. Serverless mode finds it by
  template fields, such as ``name="Thermal Report"`` or ``guid=...``, like
  :meth:`ADR.get_report <ansys.dynamicreporting.core.serverless.adr.ADR.get_report>`.
  If the fields match more than one report, it raises ``ADRException``, so use
  ``guid`` to pick one. Low-level mode finds the report by the GUID of its
  top-level template.

For items, service mode and serverless mode check a few things differently:

- In serverless mode, ``html`` content must contain at least one HTML tag.
- In service mode, the table row and column labels ``rowlbls`` and ``collbls``
  must have one label per row and per column. Serverless mode doesn't check
  this.
- In serverless mode, a table's ``content`` can be a plain list of rows. Service
  mode needs ``{"array": ...}``, so use that form to work in both modes.
- The service limits ``name`` to 255 characters and ``source`` to 80.
  Serverless mode enforces these limits only when it uses a PostgreSQL
  database.

Migrating from the deprecated template methods
----------------------------------------------

Before 1.1.0, PyDynamicReporting imported and exported templates with methods
that use a different JSON format: one object that maps a label for each
template, such as ``Template_0``, to the template's other keys, without ``schema_version``. These methods and that
format are deprecated since 1.1.0 and will be removed in 2.0:

=========================================  ====================================================
Deprecated                                 Replacement
=========================================  ====================================================
``Service.load_templates(path)``           ``Service.import_templates_from_json(path)``
``Report.export_json(path)``               ``Report.export_templates_to_json(path)``
``ADR.load_templates(templates)``          ``ADR.import_templates_from_json(document)``
``ADR.load_templates_from_file(path)``     ``ADR.import_templates_from_json(path)``
``Template.to_dict()``                     ``Template.export_templates_to_dict()``
``Template.to_json(filename)``             ``Template.export_templates_to_json(filename)``
``Server.load_templates(templates)``       ``Server.import_templates_from_json(document)``
``Server.load_templates_from_file(path)``  ``Server.import_templates_from_json(path)``
``Server.get_templates_as_dict(guid)``     ``Server.export_templates_to_dict(guid)``
``Server.store_json(guid, filename)``      ``Server.export_templates_to_json(guid, filename)``
=========================================  ====================================================

The deprecated methods still work and issue a ``DeprecationWarning``. The new
import methods don't read the old format. To convert a file, load it once with
the deprecated method, and export the report with ``export_templates_to_json``:

.. code:: python

   # Service mode
   adr_service.load_templates(r"D:\templates\old_report.json")
   report = adr_service.get_report(report_name="Thermal Report")
   report.export_templates_to_json(r"D:\templates\thermal_report.json")

   # Serverless mode
   adr_obj.load_templates_from_file(r"D:\templates\old_report.json")
   adr_obj.export_templates_to_json(
       r"D:\templates\thermal_report.json", name="Thermal Report"
   )

In service mode, convert the file on a service that doesn't already have a
report with the same name. Otherwise, the loaded report is renamed.

The deprecated export methods make the file read-only. The new
``export_templates_to_json`` methods don't, so exporting to the same file again
replaces it. Unlike ``Template.to_json``, they also don't add ``.json`` to the file
name.

Versioning
----------

``schema_version`` is required and uses semantic versioning,
``MAJOR.MINOR.PATCH``, such as ``"1.0.0"``. It is separate from the
PyDynamicReporting version.

This release reads ``1.0.x`` versions, such as ``"1.0.0"`` or ``"1.0.2"``. A
different major version, or a newer minor version such as ``"1.1.0"``, is
rejected. To read a newer document, upgrade PyDynamicReporting.
