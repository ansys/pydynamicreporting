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

from pathlib import Path
import struct
import zlib

from ansys.dynamicreporting.core.utils import report_objects

# Samples per pixel for each PNG color type (PNG specification, section 11.2.1).
_PNG_CHANNELS = {0: 1, 2: 3, 4: 2, 6: 4}


class FakeCopySource:
    """Source server for ``Server.copy_items`` that holds one item and one template."""

    dataset: report_objects.DatasetREST
    session: report_objects.SessionREST
    item: report_objects.ItemREST
    template: report_objects.TemplateREST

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


class FakeProgress:
    """Progress object with the ``QProgressDialog`` methods copy_items calls, without Qt."""

    labels: list[str]
    canceled: bool
    cancel_checks: int

    def __init__(self, canceled: bool = False) -> None:
        self.labels = []
        self.canceled = canceled
        self.cancel_checks = 0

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


def make_png(width: int, height: int, bit_depth: int, color_type: int, samples: list[int]) -> bytes:
    """Encode *samples* as a non-interlaced PNG with 8- or 16-bit samples.

    *samples* lists each channel of each pixel, row by row. For example, a 2 x 1 RGB
    image takes ``[r0, g0, b0, r1, g1, b1]``. Pillow cannot write 16-bit color PNGs,
    so the tests build them with the standard library.
    """
    row_length = width * _PNG_CHANNELS[color_type]
    sample_code = "H" if bit_depth == 16 else "B"
    # Each row starts with filter type 0 (None), followed by big-endian samples.
    raw = b"".join(
        b"\x00" + struct.pack(f">{row_length}{sample_code}", *samples[start : start + row_length])
        for start in range(0, height * row_length, row_length)
    )
    header = struct.pack(">IIBBBBB", width, height, bit_depth, color_type, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(raw))
        + _png_chunk(b"IEND", b"")
    )
