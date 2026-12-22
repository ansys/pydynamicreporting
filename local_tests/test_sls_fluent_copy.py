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

install_loc = r"C:\Program Files\ANSYS Inc\ANSYS Student\v261"

sourceDatabasePath = os.environ["ADR_DB_DIR"]
targetDatabasePath = os.environ["ADR_TARGET_DB_DIR"]

if __name__ == "__main__":
    from ansys.dynamicreporting.core.serverless import *

    database_config = {
        "default": {
            "ENGINE": "sqlite3",
            "NAME": os.path.join(sourceDatabasePath, "db.sqlite3"),
            "USER": "",
            "PASSWORD": "",
            "HOST": "",
            "PORT": "",
        },
        "target": {
            "ENGINE": "sqlite3",
            "NAME": os.path.join(targetDatabasePath, "db.sqlite3"),
            "USER": "",
            "PASSWORD": "",
            "HOST": "",
            "PORT": "",
        },
    }

    adr = ADR(
        databases=database_config,
        ansys_installation=install_loc,
        media_directory=rf"{sourceDatabasePath}\media",
        static_directory=os.environ["ADR_STATIC_DIR"],
    )
    adr.setup()

    print(f"actual session count: {len(adr.query(Session, query=''))}")
    count_sessions = adr.copy_objects(
        Session,
        target_database="target",
    )
    print(f"Copied {count_sessions} sessions.")

    print(f"actual dataset count: {len(adr.query(Dataset, query=''))}")
    count_datasets = adr.copy_objects(
        Dataset,
        target_database="target",
    )
    print(f"Copied {count_datasets} datasets.")

    print(f"actual item count: {len(adr.query(Item, query=''))}")
    count_items = adr.copy_objects(
        Item,
        target_database="target",
    )
    print(f"Copied {count_items} objects.")

    print(f"actual template count: {len(adr.query(Template, query='A|t_mstr_chk|eq|On'))}")
    count_templates = adr.copy_objects(
        Template,
        target_database="target",
        query="A|t_mstr_chk|eq|On",
    )
    print(f"Copied {count_templates} templates.")

    adr.close()
