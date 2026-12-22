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

import os

import numpy as np

import ansys.dynamicreporting.core.examples as examples
from ansys.dynamicreporting.core.serverless import (
    ADR,
    HTML,
    Animation,
    BasicLayout,
    File,
    Image,
    PanelLayout,
    Scene,
    String,
    Table,
    TOCLayout,
    Tree,
)

install_loc = r"C:\Program Files\ANSYS Inc\v271"
doc_ex_dir = os.environ["ADR_DB_DIR"]

adr = ADR(
    ansys_installation=install_loc,
    db_directory=doc_ex_dir,
    static_directory=rf"{doc_ex_dir}\static",
)

adr.setup(collect_static=True)

# item_html = "Project Name: Multiphysics Solution"
# a = adr.create_item(item_type = HTML, name="introduction", content=item_html, tags = "solution=solverA text=project_details")
# a.save()
# item_html = "[some static content] <p></p>\r\nThe workflow provides calibrarion of the CAD model by high-fidelity 3D physics based solution. \r\nThis workflow ensures model consistency through design cycle - from CAD via Discovery to advanced Electronic-Fluid multi-physics.\r\n"
# b = adr.create_item(HTML, name="Description", content=item_html, tags = "solution=solverA section=intro")
# b.save()
c = adr.create_item(
    Image,
    name="Schema",
    content=examples.download_file("multiphysics_workflow_diagram.PNG", "multi_physics"),
    tags="solution=solverA section=intro",
)
c.save()
d = adr.create_item(
    Image,
    name="Schema",
    content=examples.download_file("summary.png", "multi_physics"),
    tags="solution=solverA section=cad_summary",
)
d.save()
e = adr.create_item(
    Image,
    name="Schema",
    content=examples.download_file("preliminary.png", "multi_physics"),
    tags="solution=solverA section=preliminar_summary",
)
e.save()
f = adr.create_item(
    Image,
    name="Details",
    content=examples.download_file("detailed.png", "multi_physics"),
    tags="solution=solverA section=detailed_summary",
)
f.save()

g = adr.create_item(
    Table,
    name="param_input",
    content=np.array([["67"], ["1.25"], ["4.2"], ["67"], ["4.2"]], dtype="|S20"),
    tags="solution=solverA section=cad_summary",
)
g.rowlbls = [
    "Inlet Temperature",
    "Total Losses",
    "Inlet Flow Rate",
    "Shaft Temperature",
    "Shaft Flow Rate",
]
g.save()

h = adr.create_item(
    Table,
    name="preliminary_table",
    content=np.array([["177"], ["400"], ["67"]], dtype="|S20"),
    tags="solution=solverA section=preliminar_summary",
)
h.rowlbls = [
    "Max Domain Temp [Celsius]",
    "Water Pressure [Pa]",
    "Water Outlet Temp [Celsius]",
]
h.save()

i = adr.create_item(
    Table,
    name="detailed_mesh_table",
    content=np.array([["626037"], ["0.2"], ["17.59"], ["0.4"]], dtype="|S20"),
    tags="solution=solverA section=detailed_summary table=meshsummary",
)
i.rowlbls = ["Total Cell Count", "Min Orthogal Quality", "Max aspect ratio", "Wrap"]
i.save()

table = adr.create_item(
    Table,
    name="detailed_res_table",
    content=np.array([["177"], ["500"], ["67"]], dtype="|S20"),
    tags="show=table table=results section=detailed_summary solution=solverA",
)
table.rowlbls = [
    "Max Domain Temp [Celsius]",
    "Water Pressure Drop [Pa]",
    "Water Outlet Temperature [Celsius]",
]
table.save()

m_table = np.array(
    [
        ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"],
        ["100", "90", "93", "88", "76", "71", "66", "60", "55", "53", "52"],
    ],
    dtype="|S20",
)
m = adr.create_item(
    Table,
    name="monitors",
    content=m_table,
    tags="show=plot table=results section=detailed_summary solution=solverA",
)
m.rowlbls = ["Iteration", "Monitor Parameter"]
m.save()

n_table = np.array(
    [
        ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"],
        ["100", "90", "70", "60", "30", "20", "15", "15", "14", "13", "15"],
        ["87", "85", "81", "80", "73", "60", "46", "20", "18", "17", "10"],
        ["77", "73", "55", "53", "51", "47", "44", "30", "32", "20", "18"],
    ],
    dtype="|S20",
)
n = adr.create_item(
    Table,
    name="Convergence",
    content=n_table,
    tags="show=plot table=results section=detailed_summary solution=solverA",
)
n.rowlbls = ["Iteration", "Val 1", "Val 2", "Val 3"]
n.save()

item_html = "<ul>\r\n  <li>Author, A. B. C., Author D. E., ... , Publication Year, Book, title, Publisher.</li>\r\n  <li>Author, F. G. H., Author I. J., ... , Publication Year, Book, title, Publisher.</li>\r\n</ul>"
o = adr.create_item(
    HTML, name="references", content=item_html, tags="solution=solverA section=references"
)
o.save()


template_003 = adr.create_template(
    BasicLayout, name="Solution Analysis from Multiphysics simulation", parent=None
)
template_003.params = '{"HTML": "<h1>Solution Report</h1>"}'
template_003.set_filter("A|i_tags|cont|solution=solverA;")
template_003.save()

template_011 = adr.create_template(BasicLayout, name="Project Details", parent=template_003)
template_011.params = (
    '{"TOCitems": 1, "HTML": "<h2>Project Details</h2>", "properties": {"justification": "left"}}'
)
template_011.set_filter("A|i_type|cont|html,string;A|i_tags|cont|text=project_details;")
template_011.save()

template_000 = adr.create_template(
    TOCLayout,
    parent=template_003,
)
template_000.params = '{"TOCitems": 1, "HTML": "<h2>Table of Contents</h2>"}'
template_000.set_filter("A|i_name|eq|__NonexistantName__;")
template_000.save()

template_004 = adr.create_template(TOCLayout, name="TOC Figures", parent=template_003)
template_004.params = (
    '{"TOCitems": 0, "TOCfigures": 1, "HTML": "<h2>List of Figures</h2>", "TOCtables": 0}'
)
template_004.set_filter("A|i_name|eq|__NonexistantName__;")
template_004.save()

template_014 = adr.create_template(PanelLayout, name="Introduction", parent=template_003)
template_014.params = '{"TOCitems": 1, "HTML": "<h2>Introduction</h2>", "properties": {"TOCItem": "1", "TOCLevel": "0"}}'
template_014.set_filter("A|i_tags|cont|section=intro;")
template_014.save()

template_015 = adr.create_template(BasicLayout, name="text", parent=template_014)
template_015.params = '{"properties": {"TOCItem": "0", "justification": "left"}}'
template_015.set_filter("A|i_type|cont|html,string;")
template_015.save()

template_016 = adr.create_template(BasicLayout, name="img", parent=template_014)
template_016.params = (
    '{"properties": {"TOCName": "Multiphysics Workflow", "TOCItem": "", "TOCFigure": "1"}}'
)
template_016.set_filter("A|i_type|cont|image;")
template_016.save()

template_005 = adr.create_template(PanelLayout, name="CAD Model Summary", parent=template_003)
template_005.params = '{"TOCitems": 1, "HTML": "<h2>CAD Model Summary</h2>", "properties": {"TOCItem": "1", "TOCLevel": "0"}}'
template_005.set_filter("A|i_tags|cont|section=cad_summary;")
template_005.save()

template_010 = adr.create_template(
    BasicLayout, name="Summary of the Design Analysis", parent=template_005
)
template_010.params = (
    '{"HTML": "<h3>Summary of the Design Analysis</h3>", "properties": {"TOCLevel": "1"}}'
)
template_010.save()

template_018 = adr.create_template(BasicLayout, name="table_params", parent=template_010)
template_018.params = '{"properties": {"TOCItem": "2"}}'
template_018.set_filter("A|i_type|cont|table;")
template_018.save()

template_017 = adr.create_template(BasicLayout, name="img", parent=template_010)
template_017.params = (
    '{"properties": {"TOCItem": "0", "TOCName": "CAD Configuration", "TOCFigure": "1"}}'
)
template_017.set_filter("A|i_type|cont|image;")
template_017.save()

template_006 = adr.create_template(
    PanelLayout, name="Preliminary Analysis Summary", parent=template_003
)
template_006.params = '{"TOCitems": 1, "HTML": "<h2>Preliminary Analysis Summary</h2>", "properties": {"TOCItem": "1", "TOCLevel": "0"}}'
template_006.set_filter("A|i_tags|cont|section=preliminar_summary;")
template_006.save()

template_012 = adr.create_template(
    BasicLayout, name="Results Summary for Preliminary Analysis", parent=template_006
)
template_012.params = (
    '{"HTML": "<h3>Result summary for Preliminar Analysis</h3>", "properties": {"TOCLevel": "1"}}'
)
template_012.save()

template_019 = adr.create_template(BasicLayout, name="img", parent=template_012)
template_019.params = (
    '{"properties": {"TOCItem": "0", "TOCName": "Discovery CAD", "TOCFigure": "1"}}'
)
template_019.set_filter("A|i_type|cont|image;")
template_019.save()

template_002 = adr.create_template(BasicLayout, name="table_params", parent=template_012)
template_002.params = '{"properties": {"TOCItem": "2"}}'
template_002.set_filter("A|i_type|cont|table;")
template_002.save()

template_007 = adr.create_template(
    PanelLayout, name="Detailed Analysis Summary", parent=template_003
)
template_007.params = '{"TOCitems": 1, "HTML": "<h2>Detailedy Analysis Summary</h2>\\nDetailed analysis constitutes detailed CFD (Computational Fluid Dynamics) analysis workflow with fluid solver and required data is transferred back to the CAD calibration.", "properties": {"TOCItem": "1", "TOCLevel": "0"}}'
template_007.set_filter("A|i_tags|cont|section=detailed_summary;")
template_007.save()

template_020 = adr.create_template(BasicLayout, name="img", parent=template_007)
template_020.params = '{"properties": {"TOCItem": "0", "TOCName": "Mesh Review", "TOCFigure": "1"}}'
template_020.set_filter("A|i_type|cont|image;")
template_020.save()

template_013 = adr.create_template(BasicLayout, name="Mesh Summary", parent=template_007)
template_013.params = (
    '{"properties": {"TOCItem": "1", "TOCLevel": "1"}, "HTML": "<h3>Mesh Summary</h3>"}'
)
template_013.set_filter("A|i_type|cont|table;A|i_tags|cont|table=meshsummary;")
template_013.save()

template_021 = adr.create_template(
    BasicLayout, name="Results Summary of Detailed Analysis", parent=template_007
)
template_021.params = '{"properties": {"TOCItem": "1", "TOCLevel": "1"}, "HTML": "<h3>Results Summary of Detailed Analysis</h3>", "column_count": 1, "column_widths": [1.0]}'
template_021.set_filter("A|i_type|cont|table;A|i_tags|cont|table=results;")
template_021.save()

template_001 = adr.create_template(BasicLayout, name="table", parent=template_021)
template_001.params = '{"properties": {"TOCItem": ""}}'
template_001.set_filter("A|i_tags|cont|show=table;")
template_001.save()

template_022 = adr.create_template(BasicLayout, name="plots", parent=template_021)
template_022.params = '{"properties": {"TOCItem": "0", "plot": "line", "TOCFigure": "2", "xaxis": "0", "format": "floatdot0"}, "column_count": 2, "column_widths": [1.0, 1.0]}'
template_022.set_filter("A|i_tags|cont|show=plot;")
template_022.save()

template_008 = adr.create_template(PanelLayout, name="Results & Conclusion", parent=template_003)
template_008.params = '{"TOCitems": 1, "HTML": "<h2>Results & Conclusion</h2>", "properties": {"TOCItem": "1", "TOCLevel": "0"}}'
template_008.set_filter("A|i_tags|cont|section=results;")
template_008.save()

template_009 = adr.create_template(BasicLayout, name="Results", parent=template_008)
template_009.params = '{"properties": {"TOCItem": "1", "TOCLevel": "1"}, "HTML": "<h3>Results</h3>\\nResults are feedback for model calibrarion and detailed summary of results as below."}'
template_009.set_filter("A|i_type|cont|image;")
template_009.save()

template_023 = adr.create_template(BasicLayout, name="References", parent=template_003)
template_023.params = '{"TOCitems": 1, "HTML": "<h3>References</h3>", "properties": {"TOCItem": "1", "TOCLevel": "0", "justification": "left"}}'
template_023.set_filter("A|i_tags|cont|section=references;")
template_023.save()


ctx = {}
html_content = template_003.render(context=ctx, item_filter="A|i_tags|ncont|_________;")
with open("top.html", "w", encoding="utf-8") as file:
    file.write(html_content)

adr.render_report(
    name="Solution Analysis from Multiphysics simulation",
    context=ctx,
    item_filter="A|i_tags|ncont|________;",
)
