#!/usr/bin/env python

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

r"""
List the 10 most recent GHCR images for a repository
with their creation times and sizes, sorted by date (newest first).

Usage:
    # PowerShell
    # Set CR_PAT to a GitHub token with read:packages permission.
    $env:GHCR_USER = 'your-github-username'
    $env:GHCR_REPO = 'owner/image'

    uv run python .\local_tests\list_nexus_dev_images.py

Requires:
    pip install requests
"""

from __future__ import annotations

import base64
import os
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

import requests


REGISTRY = "https://ghcr.io"
REPO = os.environ["GHCR_REPO"]
TAGS_URL = f"{REGISTRY}/v2/{REPO}/tags/list"
MANIFEST_URL_TEMPLATE = f"{REGISTRY}/v2/{REPO}/manifests/{{tag}}"
TOKEN_URL_TEMPLATE = f"{REGISTRY}/token?service=ghcr.io&scope=repository:{REPO}:pull"


@dataclass
class ImageInfo:
    tag: str
    created: Optional[datetime]
    size_bytes: int


def human_size(num_bytes: int) -> str:
    """Convert bytes to a human-readable string."""
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(num_bytes)
    for unit in units:
        if size < 1024.0:
            return f"{size:0.2f} {unit}"
        size /= 1024.0
    return f"{size:0.2f} PB"


def get_pat_and_user() -> tuple[str, str]:
    pat = os.environ.get("CR_PAT")
    if not pat:
        print("ERROR: Environment variable CR_PAT is not set.", file=sys.stderr)
        sys.exit(1)

    user = os.environ.get("GHCR_USER")
    if not user:
        print(
            "ERROR: Environment variable GHCR_USER (your GitHub username) is not set.",
            file=sys.stderr,
        )
        sys.exit(1)

    return pat, user


def get_registry_token(session: requests.Session, pat: str, user: str) -> str:
    """
    Use GitHub username + PAT (basic auth) to get a short-lived registry token
    for the Docker Registry v2 API.
    """
    print(f"[INFO] Requesting registry token for ghcr.io/{REPO} as {user} ...")
    basic = base64.b64encode(f"{user}:{pat}".encode("utf-8")).decode("ascii")
    headers = {"Authorization": f"Basic {basic}"}

    resp = session.get(TOKEN_URL_TEMPLATE, headers=headers, timeout=30)
    print(f"[DEBUG] Registry token status: {resp.status_code}")

    if not resp.ok:
        print(
            f"ERROR: Failed to obtain registry token (status={resp.status_code}):\n{resp.text}",
            file=sys.stderr,
        )
        sys.exit(1)

    token = resp.json().get("token")
    if not token:
        print("ERROR: Registry token response did not contain 'token' field.", file=sys.stderr)
        sys.exit(1)

    print("[INFO] Registry token acquired successfully.")
    return token


def fetch_tags(session: requests.Session, reg_token: str) -> List[str]:
    print(f"[INFO] Fetching tag list from {TAGS_URL} ...")
    headers = {"Authorization": f"Bearer {reg_token}"}
    resp = session.get(TAGS_URL, headers=headers, timeout=30)
    print(f"[DEBUG] Tag list status: {resp.status_code}")

    if not resp.ok:
        print(
            f"ERROR: Failed to fetch tags (status={resp.status_code}):\n{resp.text}",
            file=sys.stderr,
        )
        sys.exit(1)

    data = resp.json()
    tags = data.get("tags") or []
    print(f"[INFO] Found {len(tags)} tags.")
    return tags


def fetch_image_info_for_tag(
    session: requests.Session,
    reg_token: str,
    tag: str,
    idx: int,
    total: int,
) -> Optional[ImageInfo]:
    """
    Fetch manifest + config for a tag and compute created + total size.

    Returns None if something is off (e.g., missing fields or permissions).
    """
    print(f"[INFO] [{idx}/{total}] Processing tag: {tag}")

    headers = {
        "Authorization": f"Bearer {reg_token}",
        "Accept": (
            "application/vnd.oci.image.manifest.v1+json, "
            "application/vnd.docker.distribution.manifest.v2+json"
        ),
    }
    url = MANIFEST_URL_TEMPLATE.format(tag=tag)

    # Fetch manifest
    print(f"[DEBUG]   Fetching manifest for {tag} ...")
    t0 = time.time()
    manifest_resp = session.get(url, headers=headers, timeout=30)
    print(f"[DEBUG]   Manifest status: {manifest_resp.status_code} (t={time.time() - t0:.2f}s)")

    if not manifest_resp.ok:
        print(f"[WARN]   Skipping {tag}: cannot fetch manifest.")
        return None

    manifest = manifest_resp.json()

    # Compute size from config + layers
    try:
        config = manifest["config"]
        layers = manifest["layers"]
        config_size = int(config.get("size", 0))
        layers_size = sum(int(layer["size"]) for layer in layers)
        total_size = config_size + layers_size
        print(f"[DEBUG]   Size computed for {tag}: {human_size(total_size)}")
    except Exception as e:
        print(f"[WARN]   Bad manifest format for {tag}: {e}")
        return None

    # Fetch config blob for created timestamp
    created_dt: Optional[datetime] = None
    try:
        config_digest = config["digest"]
        config_url = f"{REGISTRY}/v2/{REPO}/blobs/{config_digest}"

        print(f"[DEBUG]   Fetching config blob for {tag} ...")
        t1 = time.time()
        cfg_resp = session.get(
            config_url,
            headers={"Authorization": f"Bearer {reg_token}"},
            timeout=30,
        )
        print(f"[DEBUG]   Config status: {cfg_resp.status_code} (t={time.time() - t1:.2f}s)")

        if cfg_resp.ok:
            cfg_json = cfg_resp.json()
            created_raw = cfg_json.get("created")
            if created_raw:
                created_str = created_raw.rstrip("Z")
                if "." in created_str:
                    date_part, frac = created_str.split(".", 1)
                    frac = frac[:6]  # microseconds
                    created_str = f"{date_part}.{frac}"
                created_dt = datetime.fromisoformat(created_str)
                print(f"[DEBUG]   Created at: {created_dt.isoformat()}")
            else:
                print(f"[WARN]   No 'created' field in config for {tag}.")
        else:
            print(f"[WARN]   Cannot fetch config blob for {tag}, skipping timestamp.")
    except Exception as e:
        print(f"[WARN]   Failed to parse created timestamp for {tag}: {e}")
        created_dt = None

    print(f"[INFO]   Completed tag: {tag}")
    return ImageInfo(tag=tag, created=created_dt, size_bytes=total_size)


def main() -> None:
    pat, user = get_pat_and_user()
    session = requests.Session()

    # 1) Get registry token
    reg_token = get_registry_token(session, pat, user)

    # 2) Get tags
    tags = fetch_tags(session, reg_token)
    if not tags:
        print("No tags found or insufficient permissions.")
        sys.exit(0)

    # 3) Get metadata for each tag
    print("[INFO] Fetching metadata for each tag ...")
    images: List[ImageInfo] = []
    for idx, tag in enumerate(tags, 1):
        info = fetch_image_info_for_tag(session, reg_token, tag, idx, len(tags))
        if info is not None:
            images.append(info)

    if not images:
        print("No image metadata could be resolved (check permissions / token scopes).")
        sys.exit(0)

    # 4) Split into with/without created date
    images_with_date = [img for img in images if img.created is not None]
    images_without_date = [img for img in images if img.created is None]

    print(f"[INFO] Images with created date   : {len(images_with_date)}")
    print(f"[INFO] Images WITHOUT created date: {len(images_without_date)}")

    if not images_with_date:
        print("No images have a 'created' timestamp; cannot sort by date.")
        sys.exit(0)

    # 5) Sort by date descending (newest first)
    images_sorted = sorted(
        images_with_date,
        key=lambda img: img.created,
        reverse=True,
    )

    # 6) Print top 10
    top_n = 10
    print()
    print("==============================================")
    print(f" Most Recent {top_n} Images for nexus_dev (sorted by date)")
    print("==============================================\n")
    print(f"{'TAG':35} {'CREATED (UTC)':25} {'SIZE':15}")
    print("-" * 90)

    for img in images_sorted[:top_n]:
        created_str = img.created.strftime("%Y-%m-%d %H:%M:%S")
        size_str = human_size(img.size_bytes)
        print(f"{img.tag:35} {created_str:25} {size_str:15}")

    # Optional: brief info on undated images
    if images_without_date:
        print("\n[INFO] Example tags skipped (no 'created' timestamp):")
        for img in images_without_date[:10]:
            print(f"  - {img.tag}")
        if len(images_without_date) > 10:
            print(f"  ... and {len(images_without_date) - 10} more")


if __name__ == "__main__":
    main()
