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

import base64
import os
from pathlib import Path
import re
from typing import Any

from ..adr_utils import get_logger
from ..constants import ANSYS_VIEWER_TAGS

# Import the shared constants and file lists
from ..utils.html_export_constants import (
    CONTEXT_MENU_JS,
    CONTEXT_MENU_PATH,
    DRACO_JS,
    FONTS,
    MATHJAX_2X_FILES,
    MATHJAX_4X_FILES,
    MATHJAX_OPTIONAL_FILES,
    MATHJAX_VERSION_SENTINELS,
    NEXUS_IMAGES,
    THREE_JS,
    VIEWER_IMAGES_OLD,
    VIEWER_JS,
    VIEWER_UTILS,
)
from ..utils.html_export_mathjax import detect_mathjax_version_from_html


def _wrap_html_document(html_fragment_or_doc: str, *, dark_mode: bool, favicon_url: str) -> str:
    """Wrap a rendered report fragment in a complete HTML document.

    The serverless report template renders a fragment without a doctype, which
    browsers would display in quirks mode. HTML export and the local report
    preview both wrap it with this function. Input that already looks like a full
    document is returned unchanged.

    Parameters
    ----------
    html_fragment_or_doc : str
        Rendered report HTML, for example ``'<div class="body-content m-1">...</div>'``.
    dark_mode : bool
        Whether the document uses Bootstrap's dark color mode
        (``data-bs-theme="dark"``) instead of the light one.
    favicon_url : str
        URL of the page icon, for example ``"./media/favicon.ico"``.

    Returns
    -------
    str
        ``<!DOCTYPE html>``, an ``<html>`` element with a head that declares UTF-8,
        and the fragment inside ``<body>``.
    """
    text = html_fragment_or_doc.lstrip()

    # Already a full document? Return as-is.
    # only look at the first ~2KB to avoid scanning huge strings.
    lowered = text[:2000].lower()
    if lowered.startswith("<!doctype") or "<html" in lowered:
        return html_fragment_or_doc

    # Build a minimal, legacy-compatible head. We do NOT move/duplicate the
    # <link>/<script> tags from the fragment; we keep them where they are.
    # The fragment already contains CSS/JS and MathJax config. Here we just
    # add meta, title, and favicon to match legacy expectations.
    head = f"""
            <!DOCTYPE html>\n
            <html data-bs-theme="{"dark" if dark_mode else "light"}" xmlns="http://www.w3.org/1999/html">\n
            <head>\n
                <meta charset="UTF-8"/>\n
                <meta name="viewport" content="width=device-width, initial-scale=1.0">\n
                <title>Report - ADR</title>\n
                <link rel="shortcut icon" href="{favicon_url}"/>\n
            </head>\n
            """

    # Body: include the fragment as-is (it already contains <link>/<script> blocks in correct order)
    body_open = '    <body style="padding: 0;">\n'
    # If the fragment already uses a wrapper like <div class="body-content ..."> keep it; otherwise
    # we could optionally wrap with <main>. To avoid duplication, we just drop it in verbatim.
    body_close = "    </body>\n</html>\n"

    return head + body_open + text + body_close


class ServerlessReportExporter:
    """
    Handles the serverless exportation of an ADR report to a standalone HTML file or directory.

    This class is a serverless adaptation of the original ReportDownloadHTML class. It
    takes a rendered HTML string and local paths to assets, then processes the HTML to
    produce a self-contained report. It achieves this by either embedding assets as
    Base64 data URIs or by copying them to a structured output directory and rewriting
    paths to be relative.
    """

    def __init__(
        self,
        html_content: str,
        output_dir: Path,
        media_dir: Path,
        static_dir: Path,
        media_url: str,
        static_url: str,
        *,
        filename: str = "index.html",
        no_inline_files: bool = False,
        ansys_version: str = None,
        dark_mode: bool = True,
        debug: bool = False,
        logger: Any = None,
    ):
        """
        Initializes the serverless exporter.
        """
        self._html_content = html_content
        self._output_dir = output_dir
        self._media_dir = media_dir
        self._static_dir = static_dir
        self._media_url = media_url
        self._static_url = static_url
        self._filename = filename
        self._debug = debug
        self._logger = logger or get_logger()
        self._no_inline = no_inline_files
        self._ansys_version = ansys_version
        self._dark_mode = dark_mode

        # State tracking properties
        self._filemap: dict[str, str] = {}
        self._replaced_file_ext: str | None = None
        self._collision_count = 0
        self._total_data_uri_size = 0
        self._max_inline_size = 1024 * 1024 * 500  # 500MB
        self._inline_size_exception = False
        # Cache the resolved MathJax version for the lifetime of one export.
        # Directory creation and asset-copy logic both ask the same question;
        # caching keeps the answer stable and avoids repeated HTML/static-tree
        # scans during the same export.
        self._mathjax_version: str | None = None

    def _should_use_data_uri(self, size: int) -> bool:
        """Determines if an asset should be inlined based on settings and size limits."""
        self._inline_size_exception = False
        if self._no_inline:
            return False
        # Base64 adds ~33% overhead; `size` should already include that estimate from caller.
        if self._total_data_uri_size + size > self._max_inline_size:
            self._inline_size_exception = True
            return False
        self._total_data_uri_size += size
        return True

    def export(self) -> None:
        """Main method to start the export process."""
        self._filemap = {}
        if os.path.isfile(os.path.join(self._output_dir, "db.sqlite3")):
            raise ValueError("Cannot export into a Nexus database directory")

        self._make_output_dirs()

        if self._debug:
            (self._output_dir / "index.raw.html").write_text(self._html_content, encoding="utf8")

        # Always copy special files (parity with legacy so offline references never break)
        self._copy_special_files()

        html = self._html_content
        html = self._replace_blocks(html, "<link", "/>")
        html = self._replace_blocks(html, "<img id='guiicon", ">")
        html = self._replace_blocks(html, "e.src = '", "';")
        html = self._replace_blocks(html, "<script src=", "</script>")  # src-first scripts
        html = self._replace_blocks(html, "<script", "</script>")  # any-order scripts (MathJax)
        html = self._replace_blocks(html, "<a href=", ">")
        html = self._replace_blocks(html, "<img src=", ">")
        html = self._replace_blocks(html, "<source src=", ">")
        html = self._replace_blocks(html, ".key_images = {", ".update();")
        # Always inline viewer/fetch payloads for portability
        html = self._replace_blocks(html, "GLTFViewer", ");", inline=True)
        html = self._inline_ansys_viewer(html)
        html = self._replace_blocks(html, "await fetch(", ");", inline=True)

        # If the template rendered a fragment (a <div>), wrap it into a full document
        final_html = self._wrap_full_document(html)

        (self._output_dir / self._filename).write_text(final_html, encoding="utf8")

    def _wrap_full_document(self, html_fragment_or_doc: str) -> str:
        """
        If `html_fragment_or_doc` already looks like a full HTML document, return it unchanged.
        Otherwise, wrap it in a legacy-compatible shell (doctype, html/head/body) including title & favicon.
        """
        # _copy_special_files() copies the page icon to media/favicon.ico in the output.
        return _wrap_html_document(
            html_fragment_or_doc, dark_mode=self._dark_mode, favicon_url="./media/favicon.ico"
        )

    def _replace_files(self, text: str, inline: bool = False, size_check: bool = False) -> str:
        """
        Finds, processes, and replaces all asset references within a given block of text.

        IMPORTANT: This mirrors the legacy behavior exactly:
          - Only these prefixes are recognized, in this strict priority order:
              /static/ansys{ver}/, /static/, /media/, /ansys{ver}/
          - It picks the FIRST pattern in that list that occurs anywhere at/after `current`
            (it does NOT choose the earliest occurrence across all patterns).
          - No './' variants, no generic normalization.
        """
        self._replaced_file_ext = None
        current = 0
        ver = str(self._ansys_version) if self._ansys_version is not None else ""

        patterns = []
        if ver:
            patterns.append(f"{self._static_url}ansys{ver}/")
        patterns.extend([self._static_url, self._media_url])
        if ver:
            patterns.append(f"/ansys{ver}/")

        while True:
            # Find the next match using the legacy priority order
            idx1 = -1
            matched_pattern = ""
            for pat in patterns:
                pos = text.find(pat, current)
                if pos != -1:
                    idx1 = pos
                    matched_pattern = pat
                    break
            if idx1 == -1:
                return text  # nothing more to replace

            # The generic ``<script ...>`` pass runs after the dedicated
            # ``<script src=...>`` pass, so already-rewritten relative paths can
            # appear here as ``./media/...`` or ``./ansys...``.  Those are
            # already export-safe and should not be re-processed with the legacy
            # quote heuristic, which would otherwise truncate them at the next
            # ``.`` (for example ``./media/jquery.min.js`` -> ``/media/jquery``).
            if idx1 > 0 and text[idx1 - 1] == ".":
                current = idx1 + len(matched_pattern)
                continue

            # Legacy heuristic: assume we're inside an attribute quoted by the char before the path
            quote = text[idx1 - 1]
            idx2 = text.find(quote, idx1)
            if idx2 == -1:
                return text  # no closing quote -> stop processing this block safely

            path_in_html = text[idx1:idx2]  # includes any query string
            # Strip query/cache-buster for filesystem lookups (legacy parity)
            simple_path = path_in_html.split("?", 1)[0]

            _, ext = os.path.splitext(simple_path)
            self._replaced_file_ext = ext

            new_path = self._process_file(path_in_html, simple_path, inline=inline)
            if size_check and self._inline_size_exception:
                new_path = "__SIZE_EXCEPTION__"

            text = text[:idx1] + new_path + text[idx2:]
            current = idx1 + len(new_path)

    def _detect_mathjax_version_from_static_tree(self) -> str:
        """Probe the static tree for the installed MathJax major version.

        Checks for each version's top-level sentinel file:

        * MathJax 4.x: ``website/scripts/mathjax/tex-mml-chtml.js``
        * MathJax 2.x: ``website/scripts/mathjax/MathJax.js``

        This helper intentionally inspects only the filesystem.  Cache ownership
        lives in :meth:`_detect_mathjax_version`, which combines the HTML-first
        decision with this static-tree fallback.

        Returns
        -------
        str
            ``"4"`` when MathJax 4.x is detected, ``"2"`` when MathJax 2.x is
            detected, or ``"unknown"`` when neither sentinel file is found.
        """
        mathjax_root = self._static_dir / "website/scripts/mathjax"
        # Only the version sentinel files need to be checked here.  That keeps
        # detection constant-time and avoids probing the larger asset trees.
        for version, sentinel in MATHJAX_VERSION_SENTINELS:
            if (mathjax_root / sentinel).is_file():
                return version
        return "unknown"

    def _detect_mathjax_version(self) -> str:
        """Resolve the MathJax major version for this export.

        The rendered HTML is the best source of truth because it names the
        loader the exported page actually references.  If the fragment does not
        expose a recognizable MathJax script tag, fall back to the static
        directory sentinel files so older templates still export correctly.
        """
        if self._mathjax_version is not None:
            return self._mathjax_version

        html_version = detect_mathjax_version_from_html(self._html_content)
        if html_version != "unknown":
            self._mathjax_version = html_version
            return self._mathjax_version

        self._mathjax_version = self._detect_mathjax_version_from_static_tree()
        return self._mathjax_version

    def _copy_mathjax_files(self, files: tuple[str, ...], *, silent: bool) -> None:
        """Copy a version-specific MathJax asset set into the legacy media layout.

        The exported report expects MathJax files under ``./media`` regardless
        of how they are stored under ``website/scripts/mathjax`` in the ADR
        installation.  This helper keeps that path rewrite in one place so the
        version branches below stay small and readable.
        """
        for source_rel_path in files:
            # Every MathJax asset keeps the same relative path below the
            # ``mathjax/`` folder; only the export root changes to ``media/``.
            relative_path = source_rel_path.split("mathjax/", 1)[1]
            self._copy_static_file(
                source_rel_path,
                f"media/{relative_path}",
                silent=(silent or source_rel_path in MATHJAX_OPTIONAL_FILES),
            )

    def _copy_special_files(self):
        """
        Copies static assets that are referenced indirectly (inside JS) or expected
        by the legacy layout into the output directory.
        """
        # --- MathJax (core + fonts) ---
        # Detect which MathJax loader the exported page expects.  HTML decides
        # first; the static tree only acts as a fallback.  Files for the other
        # major version are skipped quietly.
        mathjax_version = self._detect_mathjax_version()

        if mathjax_version == "4":
            # Copy the installed tree with warnings so a partial install is
            # visible, then skip legacy-only files quietly.
            self._copy_mathjax_files(MATHJAX_4X_FILES, silent=False)
            self._copy_mathjax_files(MATHJAX_2X_FILES, silent=True)
        elif mathjax_version == "2":
            # The legacy tree still needs to export cleanly for older ADR
            # installs, but newer-only files should not spam warnings.
            self._copy_mathjax_files(MATHJAX_2X_FILES, silent=False)
            self._copy_mathjax_files(MATHJAX_4X_FILES, silent=True)
        else:
            # If detection fails, best-effort both trees silently so offline
            # export still succeeds on unusual installations.
            self._copy_mathjax_files(MATHJAX_4X_FILES + MATHJAX_2X_FILES, silent=True)

        # --- Favicon ---
        # Legacy HTML links to favicon.ico, but only favicon.png exists in static.
        # Copy favicon.png and duplicate it as favicon.ico.
        self._copy_static_file("website/images/favicon.png", "media/favicon.png")
        self._copy_static_file("website/images/favicon.png", "media/favicon.ico")

        # --- Nexus + old viewer images ---
        # 1) Keep a copy in ./media (some templates refer there)
        for img in NEXUS_IMAGES + VIEWER_IMAGES_OLD:
            self._copy_static_file(f"website/images/{img}", f"media/{img}")

        # 2) Ensure they also exist under ./ansys{ver}/nexus/images (viewer expects this path)
        # primary -> ansys{ver}/nexus/images/<img>, fallback -> website/images/<img>
        def _copy_ansys_image_with_fallback(img_name: str):
            primary_src = f"ansys{self._ansys_version}/nexus/images/{img_name}"
            primary_src_file = self._static_dir / primary_src
            target = f"ansys{self._ansys_version}/nexus/images/{img_name}"

            if primary_src_file.is_file():
                self._copy_static_file(primary_src, target)
            else:
                # Fallback: copy from website/images into the ansys images target
                fallback_src = f"website/images/{img_name}"
                self._copy_static_file(fallback_src, target)

        for img in set(NEXUS_IMAGES + VIEWER_IMAGES_OLD + ["proxy_viewer.png", "play.png"]):
            _copy_ansys_image_with_fallback(img)

        # --- Modern viewer payload kept under ./ansys{ver}/... ---
        self._copy_static_files(
            VIEWER_UTILS,
            f"ansys{self._ansys_version}/nexus/utils/",
            f"ansys{self._ansys_version}/nexus/utils/",
        )
        self._copy_static_files(
            VIEWER_JS, f"ansys{self._ansys_version}/nexus/", f"ansys{self._ansys_version}/nexus/"
        )
        self._copy_legacy_context_menu_assets()
        self._copy_static_files(
            THREE_JS,
            f"ansys{self._ansys_version}/nexus/threejs/",
            f"ansys{self._ansys_version}/nexus/threejs/",
        )
        self._copy_static_files(
            DRACO_JS,
            f"ansys{self._ansys_version}/nexus/threejs/libs/draco/",
            f"ansys{self._ansys_version}/nexus/threejs/libs/draco/",
        )
        self._copy_static_files(
            DRACO_JS,
            f"ansys{self._ansys_version}/nexus/threejs/libs/draco/gltf/",
            f"ansys{self._ansys_version}/nexus/threejs/libs/draco/gltf/",
        )

        # --- Webfonts (kept in ./webfonts like legacy) ---
        self._copy_static_files(FONTS, "website/webfonts/", "webfonts/")

        # --- Legacy parity: copy jquery.min.js into ansys{ver}/nexus/utils ---
        self._copy_static_file(
            "website/scripts/jquery.min.js", f"ansys{self._ansys_version}/nexus/utils/jquery.min.js"
        )

    def _copy_static_file(self, source_rel_path: str, target_rel_path: str, silent: bool = False):
        """Helper to copy a single file from the static source to the output directory.

        Parameters
        ----------
        source_rel_path : str
            Path relative to the static root.
        target_rel_path : str
            Path relative to the output directory.
        silent : bool, optional
            When True, missing source files are silently skipped instead of
            emitting a warning.  Use this for optional/backward-compat assets
            (e.g. MathJax 2.x files that may not exist on newer ADR installs).
        """
        source_file = self._static_dir / source_rel_path
        target_file = self._output_dir / target_rel_path
        if source_file.is_file():
            target_file.parent.mkdir(parents=True, exist_ok=True)
            content = source_file.read_bytes()
            # Patch some viewer JS internals (loader/paths) if needed
            content = self._fix_viewer_component_paths(str(target_file), content)
            target_file.write_bytes(content)
        elif not silent:
            self._logger.warning(f"Warning: Static source file not found: {source_file}")

    def _copy_legacy_context_menu_assets(self) -> None:
        """Copy context-menu files required by older viewer loaders when available."""
        context_menu_path = f"ansys{self._ansys_version}/{CONTEXT_MENU_PATH}/"
        context_menu_dir = self._static_dir / context_menu_path
        # ADR 26.1's viewer loader still requests these noVNC-era files. ADR
        # 27.1 may not ship the directory, so skip it only when the whole
        # dependency set is inapplicable. A partial v261 tree must still
        # report each missing asset.
        if not context_menu_dir.is_dir() and str(self._ansys_version) != "261":
            return

        self._copy_static_files(
            CONTEXT_MENU_JS,
            context_menu_path,
            context_menu_path,
        )

    def _copy_static_files(self, files: list[str], source_prefix: str, target_prefix: str):
        """Helper to copy a list of files using prefixes."""
        for f in files:
            self._copy_static_file(source_prefix.lstrip("/") + f, target_prefix + f)

    def _make_unique_basename(self, name: str) -> str:
        """Ensures a unique filename in the target media directory to avoid collisions (legacy)."""
        if not self._no_inline:
            return name
        target_path = self._output_dir / "media" / name
        if not target_path.exists():
            return name
        self._collision_count += 1
        return f"{self._collision_count}_{name}"

    @staticmethod
    def is_scene_file(name: str) -> bool:
        return name.upper().endswith((".AVZ", ".SCDOC", ".SCDOCX", ".GLB"))

    def _process_file(self, path_in_html: str, pathname: str, inline: bool = False) -> str:
        """
        Reads a file from local disk and either inlines it or copies it.
        - Source resolution by prefix:
            /media/  -> self._media_dir
            /static/ -> self._static_dir
            /ansys{ver}/ -> self._static_dir
        - Output path rule:
            if pathname startswith /static/ansys{ver}/ :
                keep ansys tree (remove '/static/' -> './...'), else
                write to ./media/<basename>
        - Handles scene.js renaming & inlining of its binary blocks.
        """
        # Extract query string to preserve it in the result (e.g., MathJax config)
        query_string = ""
        if "?" in path_in_html:
            query_string = path_in_html[path_in_html.index("?") :]

        if pathname in self._filemap:
            cached_result = self._filemap[pathname]
            # Don't append query string to data URIs
            if cached_result.startswith("data:"):
                return cached_result
            return cached_result + query_string

        # Resolve source file location based on the raw pathname (no normalization)
        ver = str(self._ansys_version) if self._ansys_version is not None else ""

        if pathname.startswith(self._media_url):
            source_file = self._media_dir / pathname.replace(self._media_url, "", 1)
        elif pathname.startswith(self._static_url):
            source_file = self._static_dir / pathname.replace(self._static_url, "", 1)
        elif ver and pathname.startswith(f"/ansys{ver}/"):
            source_file = self._static_dir / pathname.lstrip("/")
        else:
            source_file = None

        if source_file is None or not source_file.is_file():
            self._logger.warning(f"Warning: Unable to find local file for path: {pathname}")
            self._filemap[pathname] = path_in_html
            return path_in_html

        try:
            content = source_file.read_bytes()
        except OSError as e:
            self._logger.warning(f"Warning: Unable to read file {source_file}: {e}")
            self._filemap[pathname] = path_in_html
            return path_in_html

        basename = self._make_unique_basename(source_file.name)

        # 4/3 is roughly the expansion factor of base64 encoding (3 bytes -> 4 chars)
        estimated_inline_size = int(len(content) * (4.0 / 3.0))

        if (inline or self.is_scene_file(pathname)) and self._should_use_data_uri(
            estimated_inline_size
        ):
            # Inline as data URI
            encoded = base64.b64encode(content).decode("utf-8")
            result = f"data:application/octet-stream;base64,{encoded}"

            if "NEXUS_REPORT_DOWNLOAD_SAVE_DATAURI_SOURCE" in os.environ:
                fn = self._output_dir / "media" / basename
                fn.parent.mkdir(parents=True, exist_ok=True)
                fn.write_bytes(content)

            self._filemap[pathname] = result
            return result

        # Not inlined: special case for Babylon scene.js to inline its binary blocks & rename
        if basename.endswith("scene.js"):
            text = content.decode("utf-8")
            text = self._replace_blocks(text, "load_binary_block(", ");", inline=True)
            content = text.encode("utf-8")
            # prefix with parent folder (GUID) like legacy
            basename = f"{source_file.parent.name}_{basename}"
        else:
            content = self._fix_viewer_component_paths(basename, content)

        # Output path (exact legacy behavior):
        # - If /static/ansys{ver}/ -> keep ansys tree, remove '/static/' -> './ansys{ver}/.../<basename>'
        # - Else -> './media/<basename>'
        if ver and pathname.startswith(f"{self._static_url}ansys{ver}/"):
            local_pathname = os.path.dirname(pathname).replace(self._static_url, "./", 1)
            result = f"{local_pathname}/{basename}"
            target_file = self._output_dir / local_pathname.lstrip("./") / basename
        else:
            result = f"./media/{basename}"
            target_file = self._output_dir / "media" / basename

        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_bytes(content)

        self._filemap[pathname] = result
        return result + query_string

    def _find_block(self, text: str, start: int, prefix: str, suffix: str) -> tuple[int, int, str]:
        """
        Legacy-compatible: return the next [prefix ... suffix] block that contains at least
        one asset-like reference. Accept the configured custom prefixes and the dynamic
        /ansys<ver>/ root. No hard-coded legacy literals.
        """
        custom_static = (self._static_url or "").strip()
        custom_media = (self._media_url or "").strip()
        ver = str(self._ansys_version) if self._ansys_version is not None else ""

        while True:
            try:
                idx1 = text.index(prefix, start)
            except ValueError:
                return -1, -1, ""
            try:
                idx2 = text.index(suffix, idx1 + len(prefix))
            except ValueError:
                return -1, -1, ""
            idx2 += len(suffix)

            block = text[idx1:idx2]

            if (
                (custom_static and custom_static in block)
                or (custom_media and custom_media in block)
                or (ver and f"/ansys{ver}/" in block)
            ):
                return idx1, idx2, block

            start = idx2

    def _replace_blocks(
        self, html: str, prefix: str, suffix: str, inline: bool = False, size_check: bool = False
    ) -> str:
        """Iteratively finds and replaces all asset references within matching blocks."""
        current_pos = 0
        while True:
            start, end, text_block = self._find_block(html, current_pos, prefix, suffix)
            if start < 0:
                break
            processed_text = self._replace_files(text_block, inline=inline, size_check=size_check)
            html = html[:start] + processed_text + html[end:]
            current_pos = start + len(processed_text)
        return html

    def _fix_viewer_component_paths(self, filename: str, data: bytes) -> bytes:
        """
        Adjust hard-coded viewer paths for offline export, honoring custom self._static_url.
        Mirrors legacy behavior but replaces the '/static/' prefix with self._static_url.
        """
        ver = str(self._ansys_version) if self._ansys_version is not None else ""
        if filename.endswith("ANSYSViewer_min.js"):
            try:
                s = data.decode("utf-8")
            except UnicodeDecodeError:
                s = data.decode("latin-1")
            # Replace "<static>/website/images/" with dynamic base to ./media/
            s = s.replace(
                f'"{self._static_url}website/images/"',
                r'document.URL.replace(/\\/g, "/").replace("index.html", "media/")',
            )
            # Point ansys images to local ./ansys{ver}//nexus/images/
            if ver:
                s = s.replace(f'"/ansys{ver}/nexus/images/', f'"./ansys{ver}//nexus/images/')
            # Allow file:// loads in offline mode (legacy behavior)
            s = s.replace('"FILE",delegate', '"arraybuffer",delegate')
            return s.encode("utf-8")

        if filename.endswith("viewer-loader.js"):
            try:
                s = data.decode("utf-8")
            except UnicodeDecodeError:
                s = data.decode("latin-1")
            if ver:
                s = s.replace(f'"/ansys{ver}/nexus/images/', f'"./ansys{ver}//nexus/images/')
                # Example: "/ansys271/nexus/threejs/libs/draco/" becomes
                # "./ansys271//nexus/threejs/libs/draco/"; // is intentional and browser-collapsed.
                s = s.replace(
                    f"'/ansys{ver}/nexus/threejs/libs/draco/'",
                    f"'./ansys{ver}//nexus/threejs/libs/draco/'",
                )
                s = s.replace(
                    f'"/ansys{ver}/nexus/threejs/libs/draco/"',
                    f'"./ansys{ver}//nexus/threejs/libs/draco/"',
                )
            return s.encode("utf-8")

        return data

    def _inline_ansys_viewer(self, html: str) -> str:
        """Inline assets for every registered Ansys 3D viewer component tag."""
        # Scan each tag independently because transitional reports can contain
        # both the ADR name and its Nexus compatibility alias.
        for viewer_tag in ANSYS_VIEWER_TAGS:
            opening_tag = f"<{viewer_tag}"
            current_pos = 0
            while True:
                start, end, text_block = self._find_block(
                    html, current_pos, opening_tag, f"</{viewer_tag}>"
                )
                if start < 0:
                    break
                # Legacy parity: always inline viewer attributes
                text = self._replace_blocks(text_block, 'proxy_img="', '"', inline=True)
                text = self._replace_blocks(text, 'src="', '"', inline=True, size_check=True)
                if "__SIZE_EXCEPTION__" in text:
                    msg = "3D geometry too large for stand-alone HTML file"
                    text = text.replace('src="__SIZE_EXCEPTION__"', f'src="" proxy_only="{msg}"')
                if self._replaced_file_ext:
                    ext = self._replaced_file_ext.replace(".", "").upper()
                    # Limit the format hint to this component's opening tag;
                    # embedded payload text can contain tag-like strings.
                    text = text.replace(opening_tag, f'{opening_tag} src_ext="{ext}"', 1)
                html = html[:start] + text + html[end:]
                current_pos = start + len(text)
        return html

    def _make_output_dirs(self):
        """Creates the necessary directory structure in the output location.

        MathJax directory trees are created conditionally from the resolved
        export-time MathJax version.  HTML script references decide first so the
        directory layout matches the page being exported; static-tree sentinels
        only act as a fallback when the HTML is inconclusive.
        """
        self._output_dir.mkdir(parents=True, exist_ok=True)

        # Create only the version-specific tree the exported page actually
        # needs.  The two major-version layouts are mutually exclusive.
        mathjax_version = self._detect_mathjax_version()
        if mathjax_version == "4":
            for d in [
                "media/a11y",
                "media/input/mml/extensions",
                "media/input/tex/extensions",
                "media/output",
                "media/sre/mathmaps",
                "media/ui",
            ]:
                (self._output_dir / d).mkdir(parents=True, exist_ok=True)
        elif mathjax_version == "2":
            # Kept for backward compatibility with ADR installs that still ship MathJax 2.x
            for d in [
                "media/config",
                "media/extensions/TeX",
                "media/jax/output/SVG/fonts/TeX/Main/Regular",
                "media/jax/output/SVG/fonts/TeX/Size1/Regular",
                "media/jax/element/mml",
                "media/jax/input/TeX",
                "media/jax/input/MathML",
                "media/jax/input/AsciiMath",
                "media/images",
            ]:
                (self._output_dir / d).mkdir(parents=True, exist_ok=True)

        # Common directories (always created regardless of MathJax version)
        common_directories = [
            "webfonts",
            # Viewer
            f"ansys{self._ansys_version}/nexus/images",
            f"ansys{self._ansys_version}/nexus/utils",
            f"ansys{self._ansys_version}/nexus/threejs/libs/draco/gltf",
        ]
        if str(self._ansys_version) == "261":
            # Preserve the pre-vnc-removal export layout even if the source
            # installation has an incomplete legacy context-menu tree.
            common_directories.append(f"ansys{self._ansys_version}/{CONTEXT_MENU_PATH}")

        for d in common_directories:
            (self._output_dir / d).mkdir(parents=True, exist_ok=True)
