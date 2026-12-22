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

import logging
import os
import shutil
import stat
import sys
from pathlib import Path

install_loc = os.environ.get("ADR_INSTALL_LOC", r"C:\Program Files\ANSYS Inc\v271")
db_dir = os.environ["ADR_DB_DIR"]
static_dir = Path(os.environ["ADR_STATIC_DIR"])


if __name__ == "__main__":
    from ansys.dynamicreporting.core.serverless import *

    adr = ADR(
        ansys_installation=install_loc,
        db_directory=db_dir,
        media_directory=rf"{db_dir}\media",
        static_directory=str(static_dir),
        media_url="/media1/",
        static_url="/static2/",
        debug=True,
        logfile="stdout",
    )
    adr.setup(collect_static=True)

    # rep_name = "Ansys Fluent Simulation Report"
    rep_name = "Ansys Fluent Simulation Report"
    rep = adr.get_report(name=rep_name)
    # render now
    ctx = {}
    html_content = rep.render(context=ctx, item_filter="", embed_scene_data=True)
    output_dir = Path.cwd() / "local_tests" / "htmlex-fluent"
    output_dir.unlink(missing_ok=True)

    # debug step: optionally save the HTML to a file
    try:
        with open(Path.cwd() / "local_tests" / "top.html", "w", encoding="utf-8") as file:
            file.write(html_content)
    except Exception as e:
        raise Exception(f"An error occurred while saving the HTML: {e}")

    html_export_path = adr.export_report_as_html(
        name=rep_name, output_directory=output_dir, context={}, item_filter="", dark_mode=False
    )
