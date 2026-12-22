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

import hashlib
import os
import uuid

from random import random as r
import numpy as np

install_loc = r"C:\Program Files\ANSYS Inc\ANSYS Student\v271"
doc_ex_dir = os.environ["ADR_DB_DIR"]


def test_init_simple():  # existing directory
    adr = ADR(ansys_installation=install_loc, db_directory=doc_ex_dir, debug=True)
    adr.setup()
    return adr


def test_init_simple_wo_setup():  # existing directory
    adr = ADR(ansys_installation=install_loc, db_directory=doc_ex_dir, debug=True)
    return adr


def test_init_empty():  # non-existent, should error out
    adr = ADR(
        ansys_installation=install_loc,
        db_directory=os.environ["ADR_MISSING_DB_DIR"],
        debug=True,
    )
    adr.setup()
    return adr


def test_init_new():  # creates new directory
    new_db_dir = doc_ex_dir + rf"_{hashlib.md5(uuid.uuid1().bytes).hexdigest()}"
    adr = ADR(
        ansys_installation=install_loc,
        db_directory=new_db_dir,
        static_directory=new_db_dir + r"\static",
        debug=True,
        # disable_python_check=True
    )
    adr.setup(collect_static=True)
    return adr


def test_init_multiple():  # multiple databases
    dest_dir = rf"{doc_ex_dir}_dest"
    database_config = {
        "default": {
            "ENGINE": "sqlite3",
            "NAME": os.path.join(doc_ex_dir, "db.sqlite3"),
            "USER": "",
            "PASSWORD": "",
            "HOST": "",
            "PORT": "",
        },
        "dest": {
            "ENGINE": "sqlite3",
            "NAME": os.path.join(dest_dir, "db.sqlite3"),
            "USER": "",
            "PASSWORD": "",
            "HOST": "",
            "PORT": "",
        },
    }
    adr = ADR(
        ansys_installation=install_loc,
        databases=database_config,
        media_directory=rf"{doc_ex_dir}\media",
        debug=True,
    )
    adr.setup()
    return adr


def test_init_static():
    adr = ADR(
        ansys_installation=install_loc,
        db_directory=doc_ex_dir,
        media_directory=rf"{doc_ex_dir}\media",
        static_directory=os.environ["ADR_STATIC_DIR"],
    )
    adr.setup(collect_static=True)
    return adr


def test_init_default():
    adr = ADR(db_directory=doc_ex_dir)
    adr.setup()
    return adr


def test_init_in_memory():
    # No need for db dir, media dir, static dir // throwaway
    adr = ADR(ansys_installation=install_loc, in_memory=True)
    adr.setup(collect_static=True)
    return adr


def test_init_docker():
    adr = ADR(
        ansys_installation="docker",
        docker_image=os.environ["ADR_DOCKER_IMAGE"],
        db_directory=doc_ex_dir,
        media_directory=rf"{doc_ex_dir}\media",
        static_directory=rf"{doc_ex_dir}\static",
        media_url="/media1/",
        static_url="/static2/",
    )
    adr.setup(collect_static=True)

    return adr


def test_set_default_session(adr):
    from ansys.dynamicreporting.core.serverless import Dataset, Session

    # optional
    session = Session.create(application="serverless test default sesh", tags="dp=dp227")
    adr.set_default_session(session)

    dataset = Dataset.create(filename="serverless test default dataset", tags="dp=dp227")
    adr.set_default_dataset(dataset)


def test_create_items(adr):
    # Items
    from ansys.dynamicreporting.core.serverless import (
        HTML,
        Animation,
        File,
        Image,
        Item,
        Scene,
        String,
        Table,
        Tree,
    )

    # HTML item
    item_html = (
        "<h1>Heading 1</h1>"
        "<h2>Heading 2</h2>"
        "<h3>Heading 3</h3>"
        "<h4>Heading 4</h4>"
        "<h5>Heading 5</h5>"
        "Two breaks below"
        "<br><br />"
        "<h6>Heading 6 (& one break below)</h6>"
        "<br>"
        "The end"
    )
    intro_html = adr.create_item(
        HTML, name="intro_html", content=item_html, tags="dp=dp227 'report section'=intro"
    )
    intro_html.add_tag("pptx_slide_title", "headers and breaks")
    intro_html.source = "sls-test"
    intro_html.save()

    # string
    item_text = "This section describes the settings for the simulation: initial conditions, solver settings, and such."
    intro_text = adr.create_item(
        String,
        name="intro_text",
        content=item_text,
        tags="dp=dp227 section=intro",
        source="sls-test",
    )

    # anim
    anim = adr.create_item(
        Animation,
        name="intro_anim",
        content=r"local_tests\movie.mp4",
        tags="dp=dp227 section=data",
        source="sls-test",
        sequence=1,
    )

    # csf
    intro_csf = adr.create_item(
        File,
        name="intro_csf",
        content=r"local_tests\scene1.csf",
        tags="dp=dp227 section=data",
        source="sls-test",
        sequence=1,
    )

    # ens
    intro_ens = adr.create_item(
        File,
        name="intro_ens",
        content=r"local_tests\scene2.ens",
        tags="dp=dp227 section=data",
        source="sls-test",
        sequence=1,
    )

    # evsn
    intro_evsn = adr.create_item(
        File,
        name="intro_evsn",
        content=r"local_tests\scenario.evsn",
        tags="dp=dp227 section=data",
        source="sls-test",
        sequence=1,
    )

    # image
    intro_image = Image(
        name="intro_image",
        content=r"local_tests\nexus_logo.png",
        tags="dp=dp227 section=data",
        session=adr.session,
        dataset=adr.dataset,
    )
    intro_image.source = "sls-test"
    intro_image.save()

    # enhanced image
    intro_enhanced_image = adr.create_item(
        Image,
        name="intro_enhanced_image",
        content=r"local_tests\case.tif",
        tags="dp=dp227 section=data",
        source="sls-test",
    )

    # scene
    scene = adr.create_item(
        Scene,
        name="intro_scene",
        content=r"local_tests\scene.avz",
        session=adr.session,  # random test
        dataset=adr.dataset,
        tags="dp=dp227 section=data",
        source="sls-test",
    )

    # table
    ics = []
    ips = []
    zet = []
    for i in range(30):
        ics.append(i / 5.0)
        ips.append(np.sin((i + 6 * 0) * np.pi / 10.0) + r() * 0.1)
        zet.append(np.cos((i + 6 * 0) * np.pi / 10.0) + r() * 0.1)

    intro_plot = adr.create_item(
        Table,
        name="intro_plot",
        content=np.array([ics, ips, zet], dtype="|S20"),
        tags="dp=0 type=hex8",
        source="sls-test",
    )

    intro_plot.labels_row = ["X", "Sin", "Cos"]
    intro_plot.set_tags(f"dp=dp227 section=data")
    intro_plot.plot = "line"
    intro_plot.xaxis = "X"
    intro_plot.yaxis = ["Sin", "Cos"]
    intro_plot.xaxis_format = "floatdot0"
    intro_plot.yaxis_format = "floatdot1"
    intro_plot.ytitle = "Values"
    intro_plot.xtitle = "X"

    intro_plot.save()

    # table
    intro_table = adr.create_item(
        Table,
        name="intro_table",
        content=np.array([ics, ips, zet], dtype="|S20"),
        source="sls-test",
    )
    intro_table.rowlbls = ["X", "Sin", "Cos"]
    intro_table.set_tags(f"dp=dp227 section=data")
    intro_table.save()

    # tree
    tree_content = [
        {"key": "root", "name": "Solver", "value": "My Solver"},
        {"key": "root", "name": "Number cells", "value": 10e6},
        {"key": "root", "name": "Mesh Size", "value": "1.0 mm^3"},
        {"key": "root", "name": "Mesh Type", "value": "Hex8"},
    ]
    # alternative way of creation
    tree = Tree.create(
        name="intro_tree",
        content=tree_content,
        tags="dp=dp227 section=data",
        # create_item adds the default session, dataset for you
        session=adr.session,
        dataset=adr.dataset,
        source="sls-test",
    )


def test_create_templates(adr):
    # Templates/reports
    from ansys.dynamicreporting.core.serverless import BasicLayout

    top_parent = adr.create_template(
        BasicLayout, name="Serverless Simulation Report", parent=None, tags="dp=dp227"
    )
    top_parent.params = '{"HTML": "<h1>Serverless Simulation Report</h1>"}'
    top_parent.set_filter("A|i_tags|cont|dp=dp227;")
    top_parent.save()

    from ansys.dynamicreporting.core.serverless import TOCLayout

    toc_layout = adr.create_template(TOCLayout, name="TOC", parent=top_parent, tags="dp=dp227")
    toc_layout.params = '{"TOCitems": 1, "HTML": "<h2>Table of Content</h2>"}'
    toc_layout.set_filter("A|i_name|eq|__NonexistentName__;")
    toc_layout.save()

    from ansys.dynamicreporting.core.serverless import PanelLayout

    intro_panel = adr.create_template(
        PanelLayout, name="Introduction", parent=top_parent, tags="dp=dp227"
    )
    intro_panel.params = '{"HTML": "<h2>Introduction</h2>", "properties": {"TOCItem": "1"}}'
    intro_panel.set_filter("A|i_tags|cont|section=intro;")
    intro_panel.save()

    from ansys.dynamicreporting.core.serverless import PanelLayout

    # alternate way of creation
    results_panel = PanelLayout.create(name="Results", parent=top_parent, tags="dp=dp227")
    results_panel.params = (
        '{"HTML": "<h2>Results</h2>\\nYour simulation results.", "properties": {"TOCItem": "1"}}'
    )
    results_panel.set_filter("A|i_tags|cont|section=data;")
    results_panel.save()
    # create_template() does this for you
    top_parent.children.append(results_panel)
    top_parent.save()


def test_query_items(adr):
    from ansys.dynamicreporting.core.serverless import Item, File

    objs = adr.query(query_type=File, query="A|i_name|cont|as a;")

    objs2 = adr.query(query_type=Item, query="A|i_type|cont|file;A|i_name|cont|as a;")
    print(f"{objs=}")
    print(f"{objs2=}")


def test_query_templates(adr):
    from ansys.dynamicreporting.core.serverless import Template, PPTXLayout

    temps = adr.query(query_type=PPTXLayout, query="A|t_name|eq|pptx-select;")
    temps2 = adr.query(
        query_type=Template, query="A|t_types|cont|Layout:pptx;A|t_name|eq|pptx-select;"
    )
    print(f"{temps=}")
    print(f"{temps2=}")
    print(adr.get_report(name="Serverless Simulation Report"))
    print(adr.get_list_reports(r_type="name"))


def test_copy_objects(adr):
    count_sessions = adr.copy_objects(Session, "dest", query="A|s_tags|cont|dp=;")
    print(f"{count_sessions} sessions copied")
    count_datasets = adr.copy_objects(Dataset, "dest", query="A|d_tags|cont|dp=;")
    print(f"{count_datasets} datasets copied")

    count_items = adr.copy_objects(Item, "dest", query="A|i_tags|cont|dp=dp227;")
    print(f"{count_items} items copied")

    # count_templates = adr.copy_objects(Template, "dest", query="A|t_tags|cont|dp=dp227;")
    count_templates = adr.copy_objects(
        Template, "dest", query="A|t_name|eq|Serverless Simulation Report;"
    )
    print(f"{count_templates} templates copied")


def test_render_report(adr):
    rep = adr.get_report(name="Serverless Simulation Report")
    print(rep.as_dict(recursive=True))
    # render now
    ctx = {}
    html_content = rep.render(context=ctx, item_filter="A|i_tags|cont|dp=dp227;")
    #
    # try:
    #     with open("top.html", "w", encoding="utf-8") as file:
    #         file.write(html_content)
    # except Exception as e:
    #     raise Exception(f"An error occurred while saving the HTML: {e}")

    # using the adr object
    html_content = adr.render_report(
        name="Serverless Simulation Report", context=ctx, item_filter="A|i_tags|cont|dp=dp227;"
    )


def test_pytest(adr_serverless):
    from ansys.dynamicreporting.core.serverless import HTML, String

    kwargs = {
        "session": adr_serverless.session,
        "dataset": adr_serverless.dataset,
        "tags": "dp=dp227",
    }
    objs = [
        HTML(name="test_create_objects_html", content="<h1>Heading 1</h1>", **kwargs),
        String(name="test_create_objects_string", content="This is a test string.", **kwargs),
    ]
    count = adr_serverless.create_objects(objs)
    assert count == 2, "No objects created"


def test_full_pptx_report_generation_integration(adr_serverless):
    import datetime
    import io
    from pathlib import Path
    import random

    import numpy as np
    from pptx import Presentation

    from ansys.dynamicreporting.core.serverless import (
        File,
        Image,
        Item,
        PPTXLayout,
        PPTXSlideLayout,
        Scene,
        String,
        Table,
        Tree,
    )

    source_tag = "pptx-test-sls dp=dp227"  # A common tag to filter all items for this report

    # --- Source PPTX as a File item ---
    input_pptx_item_name = "input.pptx"
    adr_serverless.create_item(
        File,
        name=input_pptx_item_name,
        content=str(Path(__file__).parent / "test_data" / "input.pptx"),
        tags=source_tag,
    )

    # --- String items for various titles ---
    adr_serverless.create_item(
        String, name="title_text", content="My presentation", tags=source_tag
    )
    adr_serverless.create_item(
        String, name="toc_title", content="Table of contents", tags=source_tag
    )
    adr_serverless.create_item(String, name="toc_link_text", content="Go back", tags=source_tag)
    adr_serverless.create_item(String, name="table_title", content="My table", tags=source_tag)
    adr_serverless.create_item(String, name="tree_title", content="My tree", tags=source_tag)
    adr_serverless.create_item(
        String, name="line_plot_title", content="My line plot", tags=source_tag
    )

    # --- Image item ---
    image_item = adr_serverless.create_item(
        Image,
        name="logo",
        content=str(Path(__file__).parent / "test_data" / "nexus_logo.png"),
        tags=source_tag,
    )

    # --- Table items ---
    random.seed(12345)
    array1 = np.array(
        [
            [
                i,
                i * 200 - 1003,
                1.2 * i**3.4 + 3.5 * i + 123.0,
                (10 - i) ** 2.3,
                random.uniform(-2000, 6000),
            ]
            for i in range(10)
        ],
        dtype="f",
    )
    t = adr_serverless.create_item(
        Table,
        name="table",
        content=array1,
        tags=source_tag,
    )
    t.collbls = ["Linear", "Shift", "Polynomial", "Invert Poly", "Random"]
    t.title = "Numeric table1"
    t.add_tag("pptx_slide_title", "Numeric Table 1")
    t.save()

    random.seed(54321)
    array2 = np.array(
        [
            [
                i,
                i * 500 - 900,
                2.5 * i**3.4 + 5.5 * i + 65.0,
                (10 - i) ** 9.4,
                random.uniform(-5000, 3000),
            ]
            for i in range(10)
        ],
        dtype="f",
    )
    t2 = adr_serverless.create_item(
        Table,
        name="table",
        content=array2,
        tags=f'{source_tag} pptx_slide_title="Location-Viscosity"',
    )
    t2.title = "numeric table2"
    t2.collbls = ["ID", "Location[X]", "Location[Y]", "Location[Z]", "turbViscosity[X]"]
    t2.save()

    array3 = np.array(
        [["A", "B \u4e14".encode(), "C"], [b"1", b"2", b"3"]],
        dtype="S50",
    )
    t3 = adr_serverless.create_item(
        Table,
        name="table",
        content=array3,
        tags=source_tag,
    )
    t3.title = "Simple ASCII table"
    t3.rowlbls = ["Row 1", "Row 2"]
    t3.collbls = ["Column A", "Column B", "Column C"]
    t3.save()

    # --- Tree item ---
    tree_content = [
        {
            "key": "root",
            "name": "Top Level",
            "value": None,
            "state": "collapsed",
            "tree_global_toggle": "1",
            "children": [
                {"key": "child", "name": "Boolean example", "value": True},
                {
                    "key": "child",
                    "name": "Simple string",
                    "value": "Hello world!!!",
                },
                {"key": "child", "name": "Integer example", "value": 10},
                {"key": "child", "name": "Float example", "value": 99.99},
                {"key": "child", "name": "multi-valued child", "value": ["val1", "val2"]},
                {"key": "child", "name": "Simple \u4e14 string", "value": "Hello \u4e14 world!!"},
                {"key": "child", "name": "Integer string 3", "value": "20200102"},
                {"key": "child", "name": "The current date", "value": datetime.datetime.now()},
                {"key": "child", "name": "A data item guid", "value": image_item.guid},
                {
                    "key": "child_parent",
                    "name": "A child parent",
                    "value": "Parents can have values",
                    "state": "expanded",
                    "children": [
                        {"key": "leaves", "name": "Leaf 0", "value": 0},
                        {"key": "leaves", "name": "Leaf 1", "value": 1},
                    ],
                },
            ],
        }
    ]
    adr_serverless.create_item(Tree, name="tree", content=tree_content, tags=source_tag)

    # --- Line Plot (as a Table item) ---
    line_plot_array = np.array(
        [
            [3.98, 4.41, 4.85, 5.29, 5.72, 6.16, 6.59, 7.03, 7.47, 7.90],
            [-5.08, -14.84, -24.19, -34.11, -45.64, -49.59, -52.44, -52.22, -50.30, -45.44],
        ],
        dtype="f",
    )
    p = adr_serverless.create_item(
        Table,
        name="line_plot",
        content=line_plot_array,
        tags=source_tag,
    )
    p.title = "Cumulative Total Lift"
    p.labels_row = ["X", "Lift"]
    p.plot = "line"
    p.save()

    # --- ENS Session File Item---
    adr_serverless.create_item(
        File,
        name="session",
        content=str(Path(__file__).parent / "test_data" / "session.ens"),
        tags=f'{source_tag} pptx_slide_title="session-tag-title"',
    )

    # 2. Create the full template structure.
    report_name = "pptx-select"
    pptx_template = adr_serverless.create_template(PPTXLayout, name=report_name, parent=None)
    pptx_template.input_pptx = input_pptx_item_name
    pptx_template.output_pptx = "output-select.pptx"
    pptx_template.item_filter = "A|i_tags|cont|pptx-test-sls;"
    pptx_template.use_all_slides = "0"
    pptx_template.save()

    objs = adr_serverless.query(query_type=Item, query=pptx_template.item_filter)
    assert len(objs) == 14, "Expected 14 items to match the filter, but found a different number."

    # --- Define the slide children ---
    slides_to_create = [
        {"name": "start", "source_slide": "1"},
        {"name": "toc", "source_slide": "2"},
        {
            "name": "table",
            "source_slide": "3",
            "properties": {"show_tag_title_only": "1"},
        },
        {"name": "tree", "source_slide": "4"},
        {"name": "line", "source_slide": "5"},
        {
            "name": "session",
            "source_slide": "6",
        },
    ]

    for slide_data in slides_to_create:
        slide = adr_serverless.create_template(
            PPTXSlideLayout, name=slide_data["name"], parent=pptx_template
        )
        slide.source_slide = slide_data["source_slide"]
        slide.item_filter = ""
        if "properties" in slide_data:
            slide.add_properties(slide_data["properties"])
        slide.save()

    # 3.  Render the report.
    pptx_bytes = adr_serverless.render_report_as_pptx(name=report_name)

    # 4. Validate the output.
    assert isinstance(pptx_bytes, bytes)
    assert len(pptx_bytes) > 1000, "Generated PPTX file seems too small."

    # Define the output file path
    output_filename = "my_generated_report.pptx"

    # Open the file in binary write mode ('wb') and write the bytes to it
    with open(output_filename, "wb") as f:
        f.write(pptx_bytes)

    print(f"Report saved to {output_filename}")

    from pptx.enum.shapes import MSO_SHAPE_TYPE

    pptx_file = io.BytesIO(pptx_bytes)
    prs = Presentation(pptx_file)

    # Helper to get all text from a slide
    def get_slide_text(sld):
        return "".join(shape.text for shape in sld.shapes if shape.has_text_frame)

    assert len(prs.slides) == 11, f"Expected 11 slides, but found {len(prs.slides)}"

    assert "My presentation" in get_slide_text(prs.slides[0])

    toc_text = get_slide_text(prs.slides[1])
    assert "Table of contents" in toc_text
    # Check that titles from other slides appear in the TOC
    assert "My tree" in toc_text
    assert "My line plot" in toc_text

    table_slide_text = get_slide_text(prs.slides[3])
    assert "Numeric Table 1" in table_slide_text
    table_found = any(shape.shape_type == MSO_SHAPE_TYPE.TABLE for shape in prs.slides[3].shapes)
    assert table_found, "No table shape found on the table slide."

    tree_slide_text = get_slide_text(prs.slides[8])
    assert "My tree" in tree_slide_text

    line_slide_text = get_slide_text(prs.slides[9])
    assert "My line plot" in line_slide_text
    chart_found = any(shape.shape_type == MSO_SHAPE_TYPE.CHART for shape in prs.slides[9].shapes)
    assert chart_found, "No chart shape found on the line plot slide."

    image_found = any(hasattr(shape, "image") for shape in prs.slides[10].shapes)
    assert image_found, "No image shape found on the session/logo slide."


def test_cleanup(adr):
    if input("cleanup? ") not in ("y", "c"):
        return

    from ansys.dynamicreporting.core.serverless import Item, Dataset, Session, Template

    del_items = adr.query(query_type=Item, query="A|i_tags|cont|dp=dp227;")
    print(f"{del_items.delete()} items deleted")

    del_sesh = adr.query(query_type=Session, query="A|s_tags|cont|dp=dp227;")
    print(f"{del_sesh.delete()} sessions deleted")

    del_dataset = adr.query(query_type=Dataset, query="A|d_tags|cont|dp=dp227;")
    print(f"{del_dataset.delete()} datasets deleted")

    templates = adr.query(query_type=Template, query="A|t_name|eq|Serverless Simulation Report;")
    print(f"{templates.delete()} templates deleted")

    templates = adr.query(query_type=Template, query="A|t_name|eq|pptx-select;")
    print(f"{templates.delete()} pptx templates deleted")


if __name__ == "__main__":
    from ansys.dynamicreporting.core.serverless import *

    # adr_obj = test_init_simple()
    # adr_obj = test_init_simple_wo_setup()
    # adr_obj = test_init_empty()
    # adr_obj = test_init_multiple()
    adr_obj = test_init_new()
    # import sys; sys.exit()
    # adr_obj = test_init_static()
    # adr_obj = test_init_default()
    # adr_obj = test_init_in_memory()
    # adr_obj = test_init_docker()

    # adr_obj.backup_database(compress=False)
    # adr_obj.restore_database("backup_20250415131356.json.gz")
    try:
        test_set_default_session(adr_obj)

        items = adr_obj.query(query_type=Item, query="A|i_tags|cont|dp=dp227;")
        if not items:
            test_create_items(adr_obj)

        if "Serverless Simulation Report" not in adr_obj.get_list_reports():
            test_create_templates(adr_obj)

        test_query_items(adr_obj)

        test_query_templates(adr_obj)

        from pathlib import Path

        html_export_path = adr_obj.export_report_as_html(
            name="Serverless Simulation Report",
            output_directory=Path.cwd() / "local_tests" / "htmlex",
            context={},
            item_filter="A|i_tags|cont|dp=dp227;",
        )
        # test_full_pptx_report_generation_integration(adr_obj)
        # test_copy_objects(adr_obj)
        # test_pytest(adr_obj)

        test_render_report(adr_obj)
    except Exception as e:
        test_cleanup(adr_obj)
        raise e
    else:
        test_cleanup(adr_obj)
    finally:
        adr_obj.close()
