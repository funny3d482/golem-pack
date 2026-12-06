#!/usr/bin/env python3
"""The same pack as a Bedrock resource pack (.mcpack), for clients on Geyser.

    python3 build_bedrock.py <pack.zip | generated.zip | https url> [dist/pack.mcpack]

ItemsAdder has no Bedrock output. Its pack is Java's: pack.mcmeta, overlays,
models, blockstates, atlases, shaders and font pages, none of which a Bedrock
client reads. What a Bedrock client can still use is every file that lands on a
path it already looks at, so this reads the zip build_pack.py cleaned (or the
source directly) and keeps exactly that, renamed to where Bedrock looks:

  armor      assets/*/textures/entity/equipment/humanoid/<set>.png      (1.21.2+)
             assets/*/textures/entity/equipment/humanoid_leggings/<set>.png
             assets/*/textures/models/armor/<set>_layer_1.png           (before)
          -> textures/models/armor/<set>_1.png, and _2.png for leggings,
             which is the same pixel layout (checked against the vanilla
             textures: leather_layer_1 is byte-identical to humanoid/leather)
  textures   assets/*/textures/... -> textures/..., Java's item and block
             renamed to Bedrock's items and blocks
  sounds     assets/*/sounds/...  -> sounds/...

Everything else is dropped, and every reason is counted in the report. The pack
itself is drawn by a manifest.json written here, with UUIDs derived from one fixed
id so a client keeps the pack across rebuilds, and a version from the workflow run.

Honest limit: a resource pack cannot add items or blocks to Bedrock (that needs a
behavior pack and something server-side that gives the item), so ItemsAdder's
custom items stay vanilla on Bedrock. What carries over is the art that replaces
vanilla art, which is what this keeps.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import sys
import uuid
import zipfile
import zlib
from collections import Counter
from pathlib import Path

from build_pack import fetch, read_entry   # the source, and entries read past its headers

PACK_NAME = "Golem Pack"
PACK_DESCRIPTION = "ItemsAdder art on vanilla paths, for Bedrock clients joining through Geyser."
MIN_ENGINE = [1, 21, 0]                     # the oldest Bedrock engine this pack is written for

# The one id both manifest UUIDs are derived from: a rebuild must keep the same
# UUIDs, or every client treats the pack as a new one and downloads it again.
PACK_UUID = uuid.UUID("3f0d6c1e-9a4b-4c2d-8e7f-5b6a1c0d2e3f")

# Java's armor set names against Bedrock's, for the sets the two name differently.
ARMOR_NAMES = {"leather": "cloth", "chainmail": "chain", "golden": "gold",
               "turtle_scute": "turtle"}
VANILLA_SETS = {"chain", "cloth", "copper", "diamond", "elytra", "gold", "iron",
                "leather", "netherite", "turtle"}

# Custom armor ItemsAdder draws itself, through its own equipment texture and a
# shader swap, which a Bedrock client cannot do. Such a set stands in for a vanilla
# armor set instead, so its art replaces that set's armor layer everywhere.
# golem_armor is worn on netherite (the pack overrides the netherite item models),
# so it replaces netherite. Name another set here, or drop the line to leave it out.
ARMOR_FALLBACK = {"golem_armor": "netherite"}

# assets/*/textures/<area>/: Java's folder names against Bedrock's.
TEXTURE_AREA = {"block": "blocks", "item": "items"}
# The equipment slot in the path against the armor layer number it becomes.
ARMOR_SLOT = {"humanoid": "1", "humanoid_leggings": "2"}
# <set>_layer_1.png, the armor path before 1.21.2.
ARMOR_LAYER = re.compile(r"^(?P<set>.+)_layer_(?P<layer>[12])(?P<overlay>_overlay)?\.png$", re.I)

# Other plugins that write their own art into the same zip: not this pack's, and
# nothing a Bedrock client can use either (BetterModel's letter grid is a Java
# glyph font, which Bedrock cannot read).
OTHER_PLUGINS = {
    "_iainternal": "ItemsAdder's own bookkeeping",
    "bettermodel": "BetterModel's font glyphs and model art",
}

# Areas of a Java pack a Bedrock client has no part of, and why.
DROPPED = {
    "models": "models/ (Bedrock draws geometry, not Java models)",
    "blockstates": "blockstates/ (Java blockstates)",
    "atlases": "atlases/ (Bedrock loads textures by path)",
    "shaders": "shaders/ (Bedrock's renderer is not programmable)",
    "font": "font/ (Bedrock reads font/glyph_E*.png)",
    "lang": "lang/ (Bedrock reads texts/<locale>.lang)",
    "optifine": "optifine/ (OptiFine's own files)",
    "items": "items/ (Java item definitions, 1.21.4+)",
    "equipment": "equipment/ (Java equipment assets)",
    "particles": "particles/ (Java particle definitions)",
}


def bedrock_set(java_set: str) -> str | None:
    """The Bedrock armor set a Java one becomes, or None when it has none."""
    name = ARMOR_NAMES.get(java_set, java_set)
    if name in VANILLA_SETS:
        return name
    return ARMOR_FALLBACK.get(java_set)


def armor_layer(java_set: str, layer: str) -> tuple[str | None, str]:
    """textures/models/armor/<bedrock set>_<layer>.png for a Java armor set."""
    if java_set.endswith("_overlay"):
        return None, "_overlay.png (Bedrock tints leather by its dye, not a texture)"
    name = bedrock_set(java_set)
    if name is None:
        return None, "custom armor with no stand-in (see ARMOR_FALLBACK)"
    return f"textures/models/armor/{name}_{layer}.png", ""


def bedrock_path(name: str) -> tuple[str | None, str]:
    """Where an entry of the Java pack goes in the Bedrock pack, or why it stays out."""
    if name == "pack.mcmeta":
        return None, "pack.mcmeta (Bedrock reads manifest.json)"
    if name == "pack.png":
        return "pack_icon.png", ""

    parts = name.split("/")
    while parts and parts[0].startswith("ia_overlay"):
        parts = parts[1:]            # one flat pack: overlays are how Java ships versions
    if not parts or parts[0] != "assets":
        return None, "outside assets/ (nothing a Bedrock client reads)"
    if len(parts) < 4:
        return None, "assets/<namespace>/<area>/ with no file"
    if parts[1] in OTHER_PLUGINS:
        return None, f"assets/{parts[1]}/ ({OTHER_PLUGINS[parts[1]]})"
    area, rest = parts[2], parts[3:]

    if area == "sounds":
        if not rest[-1].lower().endswith((".ogg", ".fsb")):
            return None, "sounds/ that are not .ogg"
        target = "/".join(["sounds", *rest])
    elif area == "textures":
        if rest[:2] == ["entity", "equipment"]:
            if len(rest) != 4 or not rest[3].endswith(".png"):
                return None, "equipment textures with a longer path"
            layer = ARMOR_SLOT.get(rest[2])
            if layer is None:
                return None, f"equipment/{rest[2]}/ (no Bedrock armor layer)"
            return armor_layer(rest[3][:-4], layer)
        if rest[:2] == ["models", "armor"]:
            found = ARMOR_LAYER.match("/".join(rest[2:]))
            if found is None:
                return None, "models/armor/ names this does not read"
            if found["overlay"]:
                return None, "_overlay.png (Bedrock tints leather by its dye, not a texture)"
            return armor_layer(found["set"], found["layer"])
        if not rest[-1].lower().endswith(".png"):
            return None, "textures/ that are not .png (animated .mcmeta, .tga)"
        if rest[0] == "char":
            return None, "textures/char/ (ItemsAdder's character sheet)"
        target = "/".join(["textures", TEXTURE_AREA.get(rest[0], rest[0]), *rest[1:]])
    else:
        return None, DROPPED.get(area, f"{area}/ with no Bedrock equivalent")

    if target != target.lower() or " " in target:
        return None, "paths Bedrock cannot open (upper case or a space)"
    return target, ""


def overlay_order(path: Path, zin: zipfile.ZipFile) -> list[str]:
    """The overlays oldest first, so the newest version of a file is the one kept.

    Each overlay's own min_format says where it stacks; a Bedrock client has no
    overlays at all, so one Z that a version needs wins over the one it replaces.
    """
    directories = sorted({n.split("/")[0] for n in zin.namelist() if n.startswith("ia_overlay")})
    try:
        meta = json.loads(read_entry(path, zin, zin.getinfo("pack.mcmeta"), []))
    except (KeyError, zipfile.BadZipFile, ValueError):
        return directories
    floor: dict[str, float] = {}
    for entry in meta.get("overlays", {}).get("entries", []):
        directory = entry.get("directory")
        minimum = entry.get("min_format")
        if minimum is None:
            formats = entry.get("formats") or [0]
            minimum = formats[0]
        floor[directory] = float(minimum)
    return sorted(directories, key=lambda d: (floor.get(d, 0.0), d))


def stacked(names: list[str], overlays: list[str]) -> list[str]:
    """Every entry, base first and then each overlay in the order it stacks."""
    out = [n for n in names if not n.startswith("ia_overlay")]
    for directory in overlays:
        out.extend(n for n in names if n.startswith(directory + "/"))
    seen = set(out)
    out.extend(sorted(n for n in names if n not in seen))   # an overlay nobody listed
    return out


def pack_version() -> list[int]:
    """A version new on every build, so clients take the new pack instead of the
    copy they cached; the workflow's run number makes it rise."""
    run = os.environ.get("GITHUB_RUN_NUMBER", "")
    return [1, 0, int(run)] if run.isdigit() else [1, 0, 0]


def manifest(version: list[int]) -> dict:
    return {
        "format_version": 2,
        "header": {
            "name": PACK_NAME,
            "description": PACK_DESCRIPTION,
            "uuid": str(uuid.uuid5(PACK_UUID, "header")),
            "version": version,
            "min_engine_version": MIN_ENGINE,
        },
        "modules": [{
            "description": "Textures and sounds.",
            "type": "resources",
            "uuid": str(uuid.uuid5(PACK_UUID, "resources")),
            "version": version,
        }],
    }


def zip_entry(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    return info


def solid_png(width: int, height: int, rgb: tuple[int, int, int]) -> bytes:
    """A plain icon, for a source pack that ships no pack.png."""
    def chunk(tag: bytes, body: bytes) -> bytes:
        return (struct.pack(">I", len(body)) + tag + body
                + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF))

    row = b"\x00" + bytes(rgb) * width
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * height, 9))
            + chunk(b"IEND", b""))


def build(src: str, dst: Path) -> None:
    path = fetch(src)
    try:
        zin = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        sys.exit(f"{path} is not a zip at all - is the URL still the one /iazip printed?")

    with zin:
        names = zin.namelist()
        plan: dict[str, str] = {}          # Bedrock path -> Java entry it came from
        replaced: list[tuple[str, str]] = []
        skipped: Counter[str] = Counter()
        scrambled: list[str] = []

        for name in stacked(names, overlay_order(path, zin)):
            if name.endswith("/"):
                continue
            target, reason = bedrock_path(name)
            if target is None:
                skipped[reason] += 1
                continue
            if target in plan and plan[target] != name:
                replaced.append((plan[target], name))
            plan[target] = name

        version = pack_version()
        written = manifest(version)
        text = report(plan, skipped, replaced)

        dst.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
            zout.writestr(zip_entry("manifest.json"), json.dumps(written, indent=2))
            if "pack_icon.png" not in plan:
                zout.writestr(zip_entry("pack_icon.png"), solid_png(128, 128, (0x2E, 0x1B, 0x3D)))
            for target in sorted(plan):
                data = read_entry(path, zin, zin.getinfo(plan[target]), scrambled)
                zout.writestr(zip_entry(target), data)

    raw = dst.read_bytes()
    print(json.dumps(written, indent=2))
    print(f"wrote {dst}: {len(raw) / 1024:.1f} KB, {len(plan)} files, "
          f"sha1 {hashlib.sha1(raw).hexdigest()}")
    if scrambled:
        print(f"read {len(scrambled)} entries past a scrambled local header "
              "(ItemsAdder's protect-file-from-unzip): the pack is fine")
    print()
    print(text)
    (dst.parent / "bedrock-report.txt").write_text(
        "manifest.json:\n" + json.dumps(written, indent=2) + "\n\n" + text + "\n")


def report(plan: dict[str, str], skipped: Counter[str],
           replaced: list[tuple[str, str]]) -> str:
    """Say what a Bedrock client gets, and what it does not, so nothing has to be
    guessed at from the pack."""
    out = [f"kept {len(plan)} file(s), each where a Bedrock client looks for it:"]
    out.extend(f"  {target}\n      from {plan[target]}" for target in sorted(plan))

    if replaced:
        out.append(f"\n{len(replaced)} file(s) replaced by a newer overlay:")
        out.extend(f"  {old}\n      by {new}" for old, new in replaced[:8])
        if len(replaced) > 8:
            out.append(f"  ... and {len(replaced) - 8} more")

    total = sum(skipped.values())
    out.append(f"\nleft out {total} file(s) no Bedrock client can read, by reason:")
    for reason, count in skipped.most_common():
        out.append(f"  {count:5d}  {reason}")

    out.append(
        "\nnot converted, and not possible from a resource pack alone:\n"
        "  custom items and blocks (Bedrock needs a behavior pack, and something\n"
        "  server-side that gives the item, so ItemsAdder items stay vanilla)\n"
        "  custom armor drawn by ItemsAdder's own equipment texture and shaders\n"
        "  (ARMOR_FALLBACK in build_bedrock.py names the vanilla set it stands in for)")
    return "\n".join(out)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    build(sys.argv[1], Path(sys.argv[2] if len(sys.argv) == 3 else "dist/pack.mcpack"))
