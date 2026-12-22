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

from ansys.dynamicreporting.core.serverless import ADR

install_loc = r"C:\Program Files\ANSYS Inc\v261"
doc_ex_dir = os.environ["ADR_DB_DIR"]

adr = ADR(
    ansys_installation=install_loc,
    db_directory=doc_ex_dir,
    media_directory=rf"{doc_ex_dir}\media",
    static_directory=os.environ["ADR_STATIC_DIR"],
)

adr.setup(collect_static=True)


# Generate PowerPoint presentation
print("Generating PowerPoint presentation...")
# pptx_bytes = adr.render_report_as_pptx(name="Parametric Report_ppt")
# assert isinstance(pptx_bytes, bytes)
# assert len(pptx_bytes) > 1000, "Generated PPTX file seems too small."
#
# Define the output file path
# output_filename = "my_generated_report.pptx"

# Open the file in binary write mode ('wb') and write the bytes to it
# with open(output_filename, "wb") as f:
#     f.write(pptx_bytes)


adr.export_report_as_pptx(name="Parametric Report_ppt")

print(f"Report saved")
