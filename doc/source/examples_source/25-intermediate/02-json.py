"""
.. _ref_json:

Import or export report template using JSON
===========================================

Ansys Dynamic Reporting provides a seamless solution for serializing and
deserializing report templates. It allows you to export templates as local
JSON files and rebuild them through JSON imports. This section describes
the process of converting a report template and loading it back in.

.. warning::

   **Beta.** The JSON document format and the Python API may change in a future
   release. For the format, see :ref:`ref_json_import_guide`.

.. note::

   This example assumes that you have a local Ansys installation.

"""

##########################################################################################
# Start a new Ansys Dynamic Reporting service
# -------------------------------------------
#
# Start a new ADR service. Make sure the database directory is empty. Use the get_list_report
# method to check that there are no reports in the database.

import ansys.dynamicreporting.core as adr
import ansys.dynamicreporting.core.examples as examples

adr_service = adr.Service(
    ansys_installation=r"C:\Program Files\ANSYS Inc\v261", db_directory=r"C:\tmp\new_template"
)
adr_service.start(create_db=True)
adr_service.get_list_reports()

##########################################################################################
#
# Create a new report template from the JSON file
# ------------------------------------------------
#
# Download a JSON sample file for the report templates. Load it into the ADR service.
# Check that the ADR service now contains a report. Visualize it.
#
# The sample file uses the older template format, which ``import_templates_from_json``
# doesn't read, so load it with the ``load_templates`` method. That method and the older
# format are deprecated since 1.1.0 and will be removed in 2.0, so this call issues a
# ``DeprecationWarning``. Loading a file in the older format and exporting it again, as
# this example does next, is also how you convert your own files to the new format.

template_path = examples.download_file("report_template.json", "multi_physics")
adr_service.load_templates(template_path)
adr_service.get_list_reports()
new_report = adr_service.get_report("Solution Analysis from Multiphysics simulation")
new_report.visualize()

##########################################################################################
#
# .. image:: /_static/report_json_vis.png
#    :scale: 50%
#
# Modify and export the report template
# -------------------------------------
#
# Add a new chapter to the report template using the low level API, and visualize the
# changed report. Note the extra chapter in the Table Of Contents, corresponding to the
# change you just made. Then export the changed report to a JSON import document with
# the ``export_templates_to_json`` method.

server = adr_service.serverobj
new_chapter = server.create_template(
    name="Appendix", parent=new_report.report, report_type="Layout:basic"
)
new_chapter.params = '{"TOCitems": 1, "HTML": "<h3>Appendix</h3>", "properties": {"TOCItem": "1", "TOCLevel": "0", "justification": "left"}}'
new_chapter.set_filter("A|i_tags|cont|section=appendix;")
server.put_objects(new_chapter)
server.put_objects(new_report.report)
new_report.visualize()

new_report.export_templates_to_json("modified_report.json")

##########################################################################################
#
# .. image:: /_static/export_json_vis.png
#    :scale: 50%
#
# Import the exported report template
# -----------------------------------
#
# Import the exported file with the ``import_templates_from_json`` method, which returns
# the number of templates that it created. Check that the ADR service now contains two
# reports.
#
# .. note::
#
#    If the name of the imported report conflicts with an existing name in the service,
#    as it does here, Ansys Dynamic Reporting automatically renames the imported report
#    and logs a warning. In this case, the report is renamed to
#    "Solution Analysis from Multiphysics simulation (2)".

count = adr_service.import_templates_from_json("modified_report.json")
print(f"Imported {count} templates")
adr_service.get_list_reports()

###############################################################################
# Close the service
# -----------------
#
# Close the Ansys Dynamic Reporting service. The database with the report
# template that was created remains on disk.

# sphinx_gallery_thumbnail_path = '_static/default_thumb.png'
adr_service.stop()
