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

"""Typed doubles and image builders shared by the Qt-free and image payload tests.

The lazy Qt tests import this module both in the pytest process and in fresh
interpreters that watch for Qt imports, so it must not import Qt.
"""

from dataclasses import dataclass, field
from pathlib import Path
import struct
import zlib

from ansys.dynamicreporting.core.utils import report_objects


class FakeCopySource:
    """Expose one item, its related objects and a template."""

    def __init__(self) -> None:
        self.dataset = report_objects.DatasetREST()
        self.session = report_objects.SessionREST()
        self.item = report_objects.ItemREST()
        self.item.dataset = self.dataset.guid
        self.item.session = self.session.guid
        self.template = report_objects.TemplateREST()

    def get_objects(
        self,
        objtype: type[report_objects.BaseRESTObject] | None = None,
        query: str | None = None,
    ) -> list[report_objects.BaseRESTObject]:
        if objtype is report_objects.TemplateREST:
            return [self.template]
        return [self.item]

    def get_object_from_guid(
        self, guid: str, objtype: type[report_objects.BaseRESTObject] | None = None
    ) -> report_objects.BaseRESTObject | None:
        if objtype is report_objects.DatasetREST and guid == self.dataset.guid:
            return self.dataset
        if objtype is report_objects.SessionREST and guid == self.session.guid:
            return self.session
        return None


@dataclass
class FakeProgress:
    """Implement the QProgressDialog methods used for progress and cancellation."""

    canceled: bool = False
    labels: list[str] = field(default_factory=list)
    cancel_checks: int = 0

    def setLabelText(self, text: str) -> None:
        self.labels.append(text)

    def setMaximum(self, value: int) -> None:
        pass

    def setValue(self, value: int) -> None:
        pass

    def wasCanceled(self) -> bool:
        self.cancel_checks += 1
        return self.canceled


def image_payload(source: str, data: bytes, tmp_path: Path, suffix: str) -> str | bytes:
    """Pass the same encoded image to the setter by path or as bytes."""
    if source == "bytes":
        return data
    path = tmp_path / f"image{suffix}"
    path.write_bytes(data)
    return str(path)


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    # Length, type, data and a CRC-32 of the type and data (PNG specification, 5.3).
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))


def make_png_row(width: int, bit_depth: int, color_type: int, samples: list[int]) -> bytes:
    """Encode one row, including 16-bit color values that Pillow cannot write."""
    # PNG filter 0 stores unfiltered samples in big-endian order.
    code = "H" if bit_depth == 16 else "B"
    raw = b"\x00" + struct.pack(f">{len(samples)}{code}", *samples)
    header = struct.pack(">IIBBBBB", width, 1, bit_depth, color_type, 0, 0, 0)

    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(raw))
        + _png_chunk(b"IEND", b"")
    )
