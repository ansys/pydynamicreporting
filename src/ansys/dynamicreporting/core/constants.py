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

DOCKER_REPO_URL = "ghcr.io/ansys/adr_dev:latest"
DOCKER_DEV_REPO_URL = "ghcr.io/ansys/adr_dev:latest"
DOCKER_DEFAULT_PORT = 8000

# Default address and port of the local server that ``ADR.preview_report`` starts.
PREVIEW_DEFAULT_HOST = "127.0.0.1"
PREVIEW_DEFAULT_PORT = 8000
# Range of fixed TCP port numbers that a server can listen on. Port 0 is excluded
# because it asks the operating system for any free port.
MIN_TCP_PORT = 1
MAX_TCP_PORT = 65535

# The product registers the ADR tag as the canonical 3D viewer and retains the
# Nexus tag as a compatibility alias backed by the same web component.
ANSYS_VIEWER_TAGS = ("ansys-adr-viewer", "ansys-nexus-viewer")

LAYOUT_TYPES = (
    "Layout:basic",
    "Layout:panel",
    "Layout:box",
    "Layout:tabs",
    "Layout:carousel",
    "Layout:slider",
    "Layout:footer",
    "Layout:header",
    "Layout:iterator",
    "Layout:tagprops",
    "Layout:toc",
    "Layout:reportlink",
    "Layout:userdefined",
    "Layout:datafilter",
    "Layout:pptx",
    "Layout:pptxslide",
)

GENERATOR_TYPES = (
    "Generator:tablemerge",
    "Generator:tablereduce",
    "Generator:tablemap",
    "Generator:tablerowcolumnfilter",
    "Generator:tablevaluefilter",
    "Generator:tablesortfilter",
    "Generator:sqlquery",
    "Generator:treemerge",
    "Generator:itemscomparison",
    "Generator:statistical",
    # "Generator:iterator",
)

REPORT_TYPES = LAYOUT_TYPES + GENERATOR_TYPES

# Lowercase file extensions accepted for media item payloads, shared by the
# serverless validators, the REST payload setters, and the JSON item import.
ENHANCED_IMAGE_EXTENSIONS = ("tif", "tiff")
IMAGE_EXTENSIONS = ("png", "jpg", "jpeg") + ENHANCED_IMAGE_EXTENSIONS
ANIMATION_EXTENSIONS = ("mp4",)
SCENE_EXTENSIONS = ("stl", "ply", "csf", "avz", "scdoc", "scdocx", "dsco", "glb", "obj")

JSON_ATTR_KEYS = ("name", "report_type", "tags", "item_filter")
# Keys every template entry in a JSON file must have; a missing one fails the load.
JSON_REQUIRED_KEYS = ("name", "report_type", "parent", "children")
# Keys a template entry may have. Template.to_dict/to_json write "guid" on every entry (a
# fresh value on the root, None on children). The loader ignores it, but accepting it lets
# a saved file load back without an "extra keys" warning.
JSON_OPTIONAL_KEYS = ("tags", "params", "sort_selection", "item_filter", "guid")
# Every key the loader accepts; any other key logs an "extra keys" warning.
JSON_TEMPLATE_KEYS = JSON_REQUIRED_KEYS + JSON_OPTIONAL_KEYS
