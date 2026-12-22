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

"""Run: uv run python local_tests/test_sls_conditional_formatting.py

Check the core's conditional-formatting features and export an example report.
Each run creates its own database under local_tests/conditional-formatting-examples.
The units example also checks the renderer's current Unicode-conversion limitation.
"""

from copy import deepcopy
from html import escape
import json
import os
from pathlib import Path
from tempfile import mkdtemp

import numpy as np

from ansys.dynamicreporting.core.serverless import ADR, BasicLayout, Table, Tree


INSTALL_LOC = os.environ.get("ADR_INSTALL_LOC", r"C:\Program Files\ANSYS Inc\v271\ADR")
OUTPUT_DIR = Path(__file__).parent / "conditional-formatting-examples"
ROWS = ["Base DP", "DP1", "DP2"]
COLUMNS = ["outlet_vel-op [m/s]", "Temperature A", "Temperature B"]
NUMBERS = np.arange(1, 10, dtype="f8").reshape(3, 3)
TEXT = np.array(
    [["Pass", "5 m/s", "a,b:c;d&e|f"], ["Fail", "12 m/s", "Fail"], ["Pass", "-", "other"]],
    dtype="S32",
)
WITH_NAN = np.array([[np.nan, 2, 3], [4, 5, 6], [7, 8, 9]], dtype="f8")
ROW0 = [(0, column_index) for column_index in range(3)]
ROW1 = [(1, column_index) for column_index in range(3)]
COL0 = [(row_index, 0) for row_index in range(3)]
COL1 = [(row_index, 1) for row_index in range(3)]
COL2 = [(row_index, 2) for row_index in range(3)]
BOLD = {"bold": True}
RED = {"backcolor": [1.0, 0.0, 0.0]}
BLACK = {"backcolor": [0.0, 0.0, 0.0]}
WHITE = {"backcolor": [1.0, 1.0, 1.0]}
GREYS = {(0, 0): BLACK, (1, 0): {"backcolor": [0.5, 0.5, 0.5]}, (2, 0): WHITE}


def styles(positions, style):
    """Specify the expected style at each selected cell."""
    return {position: style for position in positions}


NUMERIC_CASES = [
    (
        "Customer rule",
        '&col("outlet_vel-op *"):value < 10|rgb(0.8,0.1,0.1) + contrast()',
        styles(COL0, {"backcolor": [0.8, 0.1, 0.1], "forecolor": [1.0, 1.0, 1.0]}),
    ),
    ("Column index and threshold", "col(0):value < 4|bold()", styles([(0, 0)], BOLD)),
    ("Column label", 'col("Temperature A"):True|bold()', styles(COL1, BOLD)),
    ("Column wildcard", 'col("Temperature *"):True|bold()', styles(COL1 + COL2, BOLD)),
    ("Row index", "row(0):True|bold()", styles(ROW0, BOLD)),
    ("Row label", 'row("DP1"):True|bold()', styles(ROW1, BOLD)),
    ("Row wildcard", 'row("DP*"):True|bold()', styles(ROW1 + [(2, 0), (2, 1), (2, 2)], BOLD)),
    ("Minimum", "col(0):value == min()|bold()", styles([(0, 0)], BOLD)),
    ("Maximum", "col(0):value == max()|bold()", styles([(2, 0)], BOLD)),
    ("Average", "col(0):value == avg()|bold()", styles([(1, 0)], BOLD)),
    ("Variance", "col(0):var() == 6|bold()", styles(COL0, BOLD)),
    ("Standard deviation", "col(0):std() > 2|bold()", styles(COL0, BOLD)),
    ("Count", "col(0):count() == 3|bold()", styles(COL0, BOLD)),
    ("Named reduction column", 'col(0):value < max("Temperature B")|bold()', styles(COL0, BOLD)),
    ("Named reduction row", 'row(1):value < avg("DP2")|bold()', styles(ROW1, BOLD)),
    ("Reduction over columns", "row(1):value == avg(use_row=False)|bold()", styles(ROW1, BOLD)),
    ("Reduction over rows", "col(1):value == avg(use_row=True)|bold()", styles(COL1, BOLD)),
    ("Neighbor column", 'col(1):value > neighbor("outlet_vel-op *")|bold()', styles(COL1, BOLD)),
    ("Neighbor row", 'row(1):value > neighbor("Base DP")|bold()', styles(ROW1, BOLD)),
    ("Before column", "col(1):value > before()|bold()", styles(COL1, BOLD)),
    ("After column", "col(1):value < after()|bold()", styles(COL1, BOLD)),
    ("Before row", "row(1):value > before()|bold()", styles(ROW1, BOLD)),
    ("After row", "row(1):value < after()|bold()", styles(ROW1, BOLD)),
    ("Math function", "col(0):sqrt(value) > 2|bold()", styles([(2, 0)], BOLD)),
    ("Numeric conversion", "col(0):int(value) == float(4)|bold()", styles([(1, 0)], BOLD)),
    ("Clamp function", "col(0):clamp(value, 2, 5) == 5|bold()", styles([(2, 0)], BOLD)),
    ("Background RGB", "row(0):True|rgb(1,0,0)", styles(ROW0, RED)),
    (
        "Foreground RGB",
        "row(0):True|rgb(0,0,1,forecolor=True)",
        styles(ROW0, {"forecolor": [0, 0, 1]}),
    ),
    ("Clamped RGB", "row(0):True|rgb(-1,2,0.5)", styles(ROW0, {"backcolor": [0, 1, 0.5]})),
    (
        "Light contrast",
        "row(0):True|rgb(1,1,1)+contrast()",
        styles(ROW0, WHITE | {"forecolor": [0, 0, 0]}),
    ),
    (
        "Combined formatting",
        "row(0):True|rgb(1,0,0)+bold()+contrast()",
        styles(ROW0, RED | BOLD | {"forecolor": [1, 1, 1]}),
    ),
    ("Continuous palette", 'col(0):True|pal("greys",min(),max())', GREYS),
    (
        "Reversed palette suffix",
        'col(0):True|pal("greys_r",1,7)',
        GREYS | {(0, 0): WHITE, (2, 0): BLACK},
    ),
    (
        "Reversed palette prefix",
        'col(0):True|pal("-greys",1,7)',
        GREYS | {(0, 0): WHITE, (2, 0): BLACK},
    ),
    ("Quantized palette", 'col(0):True|pal("greys",1,7,num_levels=2)', GREYS | {(1, 0): BLACK}),
    (
        "Foreground palette",
        'col(0):True|pal("greys",1,7,forecolor=True)',
        {
            (0, 0): {"forecolor": [0, 0, 0]},
            (1, 0): {"forecolor": [0.5, 0.5, 0.5]},
            (2, 0): {"forecolor": [1, 1, 1]},
        },
    ),
    ("Equal palette bounds", 'col(0):True|pal("greys",1,1)', styles(COL0, WHITE)),
    ("Reversed palette bounds", 'col(0):True|pal("greys",7,1)', GREYS),
    (
        "First matching stanza wins",
        "col(0):value < 4|rgb(1,0,0);True|bold()",
        styles(COL0, BOLD) | {(0, 0): RED},
    ),
    (
        "First matching rule wins",
        "col(0):value < 4|bold()&row(0):True|rgb(1,0,0)",
        styles(ROW0, RED) | {(0, 0): BOLD},
    ),
    ("False condition", "col(0):value < 0|bold()", {}),
    ("Missing scope label", 'col("missing"):True|bold()', {}),
    ("Out-of-range index", "col(3):True|bold()", {}),
    ("Missing neighbor", 'col(0):value > neighbor("missing")|bold()', {}),
    ("After last column", "col(2):value > after()|bold()", {}),
    ("Unknown palette", 'col(0):True|pal("missing",1,7)', styles(COL0, {})),
    ("Empty comparison (currently ignored)", "col(0):|bold()", {}),
    ("Empty rule", "", {}),
    ("Malformed rule", "not a rule", {}),
    ("Invalid scope", "column(0):True|bold()", {}),
    ("Invalid comparison", "col(0):value <|bold()", {}),
    ("Disallowed function", "col(0):unknown(value)|bold()", {}),
    ("Invalid format", "col(0):True|unknown()", {}),
]
TEXT_CASES = [
    ("String comparison", 'col("Status"):svalue == "Pass"|bold()', styles([(0, 0), (2, 0)], BOLD)),
    (
        "String function",
        'col("Status"):lower(svalue) == "pass"|bold()',
        styles([(0, 0), (2, 0)], BOLD),
    ),
    ("Numeric text with units", 'col("Velocity"):value < 10|bold()', styles([(0, 1)], BOLD)),
    ("Quoted delimiters", 'col("Note"):svalue == "a,b:c;d&e|f"|bold()', styles([(0, 2)], BOLD)),
    ("String neighbor", 'col("Note"):svalue == neighbor("Status")|bold()', styles([(1, 2)], BOLD)),
]


def main() -> None:
    """Check every example, save the items, and export the report."""
    OUTPUT_DIR.mkdir(exist_ok=True)
    run_dir = Path(mkdtemp(prefix="run-", dir=OUTPUT_DIR))
    adr = ADR(
        ansys_installation=INSTALL_LOC,
        db_directory=str(run_dir / "database"),
        static_directory=str(run_dir / "static"),
        media_url="/media/",
        static_url="/static/",
        log_output="stdout",
    )
    try:
        adr.setup(collect_static=True)
        from data.conditional_format import (
            ConditionalFormatting,
            ConditionalFormattingHTMLStyle,
            TreeConditionalFormattingHTMLStyle,
        )

        report = adr.create_template(BasicLayout, name="Conditional Formatting Examples")
        report.params = json.dumps({"HTML": "<h1>Conditional Formatting Examples</h1>"})
        report.save()
        groups = [
            (NUMBERS, COLUMNS, NUMERIC_CASES),
            (TEXT, ["Status", "Velocity", "Note"], TEXT_CASES),
            (
                NUMBERS.astype("S16"),
                COLUMNS,
                [
                    (
                        "Numeric byte strings",
                        "col(0):value == min() and count() == 3|bold()",
                        styles([(0, 0)], BOLD),
                    )
                ],
            ),
            (
                WITH_NAN,
                COLUMNS,
                [
                    ("NaN comparison", "col(0):isnan(value)|bold()", styles([(0, 0)], BOLD)),
                    ("Minimum ignores NaN", "col(0):value == min()|bold()", styles([(1, 0)], BOLD)),
                    ("Count ignores NaN", "col(0):count() == 2|bold()", styles(COL0, BOLD)),
                ],
            ),
            (NUMBERS, None, [("Default column labels", "col(0):True|bold()", styles(COL0, BOLD))]),
        ]
        count = 0
        for data, columns, cases in groups:
            for name, rule, expected in cases:
                actual = ConditionalFormatting().compute_style_array(
                    data, rule, row_names=ROWS, col_names=columns
                )
                for position, value in np.ndenumerate(actual):
                    assert value == expected.get(position), (
                        name,
                        position,
                        value,
                        expected.get(position),
                    )

                table = adr.create_item(Table, name=name, content=data)
                for prop, value in {
                    "rowlbls": ROWS,
                    "collbls": columns,
                    "table_cond_format": rule,
                    "table_sort": "none",
                    "table_page": 0,
                    "table_search": 0,
                }.items():
                    setattr(table, prop, value)
                table.save()
                table = Table.get(guid=table.guid)
                assert table.table_cond_format == rule
                html = table.render(context={"format": "html"})
                assert "Report item render error" not in html, name
                if name == "Numeric text with units":
                    assert "font-weight: bold" not in html, name
                    print(
                        "NOTE: byte-string units match directly, but not after HTML Unicode conversion."
                    )
                else:
                    for style in expected.values():
                        assert (
                            ConditionalFormattingHTMLStyle.format_dictionary_html_style(style)
                            in html
                        ), name

                layout = adr.create_template(BasicLayout, name=name, parent=report)
                layout.params = json.dumps(
                    {"HTML": f"<h2>{escape(name)}</h2><pre>{escape(rule)}</pre>"}
                )
                layout.item_filter = f"A|i_name|eq|{name};"
                layout.save()
                count += 1
                print(f"PASS: {name}")

        tree = {
            "name": "Root",
            "key": "root",
            "value": 0,
            "state": "collapsed",
            "children": [
                {
                    "name": "Branch",
                    "key": "branch",
                    "value": 1,
                    "state": "collapsed",
                    "children": [
                        {
                            "name": "Group",
                            "key": "group",
                            "value": 2,
                            "state": "collapsed",
                            "children": [{"name": "Leaf", "key": "leaf", "value": [3, "Pass"]}],
                        }
                    ],
                }
            ],
        }
        for name, rule, states in [
            (
                "Tree formatting",
                'row("*Leaf/leaf"):value == 3|bold()',
                ("collapsed", "collapsed", "collapsed"),
            ),
            (
                "Tree openparent",
                'row("*Leaf/leaf"):value == 3|bold()+openparent()',
                ("expanded", "collapsed", "expanded"),
            ),
            (
                "Tree openparents",
                'row("*Leaf/leaf"):value == 3|bold()+openparents()',
                ("expanded", "expanded", "expanded"),
            ),
        ]:
            formatted = TreeConditionalFormattingHTMLStyle().compute_style_array(
                deepcopy(tree), rule
            )
            branch = formatted["children"][0]
            group = branch["children"][0]
            leaf = group["children"][0]
            assert (formatted["state"], branch["state"], group["state"]) == states, name
            assert leaf["htmlstyle"] == ["font-weight: bold !important;", None], name
            adr.create_item(Tree, name=name, content=[formatted])
            layout = adr.create_template(BasicLayout, name=name, parent=report)
            layout.params = json.dumps(
                {"HTML": f"<h2>{escape(name)}</h2><pre>{escape(rule)}</pre>"}
            )
            layout.item_filter = f"A|i_name|eq|{name};"
            layout.save()
            count += 1
            print(f"PASS: {name}")

        output = adr.export_report_as_html(run_dir / "html", guid=report.guid, dark_mode=False)
        print(f"\n{count} examples passed. HTML: {output}")
    finally:
        adr.close()


if __name__ == "__main__":
    main()
