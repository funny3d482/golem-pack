#!/usr/bin/env python3
"""One resource pack for every client version the server lets in.

    python3 build_pack.py <generated.zip | https url> [dist/pack.zip]

ItemsAdder builds its pack for the server's version: 1.21.11 is resource pack
format 75.0. A client on 26.3 reads format 97.1, so it marks the pack
incompatible - it fails to apply, or bakes the item models wrong (black and
purple). This rewrites pack.mcmeta to cover 75.0 .. 97.1 and adds a 26.3
overlay for the files whose format changed in 26.3, so one zip serves everyone.

The zip has to be the unprotected one: with zip.protect-file-from-unzip on,
ItemsAdder writes a zip that no other tool can open ("Protected from unzip" in
the log). Set protection_1/2/3 and short_texture_references to false in
plugins/ItemsAdder/config.yml, run /iazip, then point this script at the
generated.zip (or at the lobfile URL it prints) every time the content changes.
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

MIN_FORMAT = 75.0    # 1.21.11
MAX_FORMAT = 97.1    # 26.3
OVERLAY_DIR = "overlay_26_3"
OVERLAY_FORMAT = {"min_inclusive": 97.0, "max_inclusive": 97.1}  # 26.3

OVERLAY_FILES = {
    # 26.3 moved the trim colour palettes to textures/palettes/trim/, needs a
    # palette section with base_palette in their .mcmeta, and stopped resolving
    # palette_key/permutations the way this atlas uses. Ship no trim atlas
    # additions on 26.3 (armor keeps its vanilla trims) instead of leaving the
    # client with untextured trim layers.
    "assets/minecraft/atlases/armor_trims.json": b'{\n  "sources": []\n}\n',
}

# Directories whose format 26.2/26.3 changed: kept for older clients, listed so
# the log says what a 26.3 client will not use.
FORMAT_SPECIFIC = ("assets/minecraft/atlases/", "assets/minecraft/shaders/core/rendertype_text")


def fetch(src: str) -> Path:
    if src.startswith(("http://", "https://")):
        out = Path(tempfile.mkdtemp()) / "generated.zip"
        urllib.request.urlretrieve(src, out)  # noqa: S310 - the server's own URL
        return out
    return Path(src)


def open_pack(path: Path) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        sys.exit(
            f"{path} does not open as a zip: ItemsAdder protected it from unzip.\n"
            "Set zip.protect-file-from-unzip.protection_1/2/3 and "
            "short_texture_references to false in plugins/ItemsAdder/config.yml, "
            "run /iazip, and use that zip."
        )


def patch_meta(meta: dict) -> dict:
    pack = meta.setdefault("pack", {})
    pack["pack_format"] = MIN_FORMAT            # read by 1.20.2 - 1.21.11
    pack["supported_formats"] = {               # read by 1.20.2 and later
        "min_inclusive": MIN_FORMAT,
        "max_inclusive": MAX_FORMAT,
    }
    pack["min_format"] = MIN_FORMAT             # read by 1.21.9 and later
    pack["max_format"] = MAX_FORMAT
    entries = [{"formats": OVERLAY_FORMAT, "directory": OVERLAY_DIR}]
    for entry in (pack.get("overlays") or {}).get("entries", []):
        if entry.get("directory") != OVERLAY_DIR:
            entries.append(entry)
    pack["overlays"] = {"entries": entries}
    return meta


def build(src: str, dst: Path) -> None:
    with open_pack(fetch(src)) as zin:
        names = zin.namelist()
        if "pack.mcmeta" not in names:
            sys.exit("no pack.mcmeta at the root: that is not the generated pack")
        meta = patch_meta(json.loads(zin.read("pack.mcmeta")))
        mcmeta = json.dumps(meta, indent=2).encode()

        dst.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                data = mcmeta if info.filename == "pack.mcmeta" else zin.read(info)
                zout.writestr(info, data)
            for name, data in OVERLAY_FILES.items():
                zout.writestr(f"{OVERLAY_DIR}/{name}", data)

    raw = dst.read_bytes()
    print(mcmeta.decode())
    print(f"wrote {dst}: {len(raw) / 1048576:.1f} MB, sha1 {hashlib.sha1(raw).hexdigest()}")

    kept = [n for n in names if n.startswith(FORMAT_SPECIFIC)]
    if kept:
        print(f"\n{len(kept)} file(s) whose format changed in 26.2/26.3, kept for older clients:")
        for name in kept[:8]:
            print(f"  {name}")
        if len(kept) > 8:
            print(f"  ... and {len(kept) - 8} more")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    build(sys.argv[1], Path(sys.argv[2] if len(sys.argv) == 3 else "dist/pack.zip"))
