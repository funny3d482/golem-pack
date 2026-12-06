#!/usr/bin/env python3
"""One resource pack for every client version the server lets in.

    python3 build_pack.py <generated.zip | https url> [dist/pack.zip]

What breaks a 26.3 client is not the version range: ItemsAdder already claims
1.20.5 up to 9999 there. It is the zip itself. protect-file-from-unzip rewrites
the file name in every local header, which is enough for a client that reads the
download as a stream to call the pack corrupt ("The resource pack could not be
applied. It may be incompatible or corrupted."). This repacks every entry into a
plain zip, keeps the range ItemsAdder claims (spelled one consistent way) and
leaves its overlays as written, so one clean zip serves every version.

ItemsAdder's "protect-file-from-unzip" overwrites the file names in the zip's
local headers with runs of "../\\\\", which breaks every unpacking tool; the
central directory still holds the real names, so an entry that will not read
normally is pulled straight out of its deflate stream instead.
"""
from __future__ import annotations

import hashlib
import copy
import json
import sys
import tempfile
import urllib.request
import zipfile
import zlib
from collections import Counter
from pathlib import Path

MIN_FORMAT = 75.0    # 1.21.11, the floor claimed if ItemsAdder claims none
MAX_FORMAT = 97.1    # 26.3, the newest version ViaVersion lets in

# Directories whose format 26.2/26.3 changed: listed so the log says what the
# pack ships for them.
FORMAT_SPECIFIC = ("assets/minecraft/atlases/", "assets/minecraft/shaders/core/rendertype_text")


def fetch(src: str) -> Path:
    if src.startswith(("http://", "https://")):
        out = Path(tempfile.mkdtemp()) / "generated.zip"
        urllib.request.urlretrieve(src, out)  # noqa: S310 - the server's own URL
        return out
    return Path(src)


def raw_entry(path: Path, info: zipfile.ZipInfo) -> bytes:
    """Read one entry by its central directory info, ignoring the local header."""
    with open(path, "rb") as f:
        f.seek(info.header_offset)
        head = f.read(30)
        if head[:4] != b"PK\x03\x04":
            raise ValueError(f"{info.filename}: no local header at {info.header_offset}")
        name_len = int.from_bytes(head[26:28], "little")
        extra_len = int.from_bytes(head[28:30], "little")
        f.seek(info.header_offset + 30 + name_len + extra_len)
        data = f.read(info.compress_size)

    if info.compress_type == zipfile.ZIP_STORED:
        return data
    if info.compress_type == zipfile.ZIP_DEFLATED:
        return zlib.decompress(data, -15)
    raise ValueError(f"{info.filename}: unsupported compression {info.compress_type}")


def read_entry(path: Path, zf: zipfile.ZipFile, info: zipfile.ZipInfo, scrambled: list[str]) -> bytes:
    try:
        return zf.read(info)
    except zipfile.BadZipFile:
        scrambled.append(info.filename)
        return raw_entry(path, info)


def claimed_floor(pack: dict) -> float:
    """The lowest format ItemsAdder claims for its own pack, so widening keeps
    the floor it already supports instead of dropping it."""
    floor = pack.get("min_format") or pack.get("pack_format") or MIN_FORMAT
    supported = pack.get("supported_formats")
    if isinstance(supported, dict) and "min_inclusive" in supported:
        floor = min(floor, supported["min_inclusive"])
    elif isinstance(supported, list) and supported:
        floor = min(floor, supported[0])
    return min(float(floor), MIN_FORMAT)


def claimed_ceiling(pack: dict) -> float:
    """The highest format ItemsAdder claims, so widening never narrows it."""
    ceiling = pack.get("max_format") or pack.get("pack_format") or MAX_FORMAT
    supported = pack.get("supported_formats")
    if isinstance(supported, dict) and "max_inclusive" in supported:
        ceiling = max(ceiling, supported["max_inclusive"])
    elif isinstance(supported, list) and len(supported) == 2:
        ceiling = max(ceiling, supported[1])
    return max(float(ceiling), MAX_FORMAT)


def num(value: float) -> int | float:
    """32.0 has to be written as 32: the game reads these as whole numbers."""
    return int(value) if float(value).is_integer() else value


def patch_meta(meta: dict) -> dict:
    """Keep the range ItemsAdder claims, spelled one consistent way.

    Its overlays already cover 1.20.5 upwards (ia_overlay_1_21_2_plus starts at
    42, ia_overlay_26_2_plus runs from 88 to 9999), so nothing here narrows the
    pack; pack_format keeps the value ItemsAdder wrote.
    """
    pack = meta.setdefault("pack", {})
    floor, ceiling = num(claimed_floor(pack)), num(claimed_ceiling(pack))
    shape = pack.get("supported_formats")
    pack["supported_formats"] = ([floor, ceiling] if isinstance(shape, list)
                                 else {"min_inclusive": floor, "max_inclusive": ceiling})
    pack["min_format"] = floor                # read by 1.21.9 and later
    pack["max_format"] = ceiling
    return meta


def build(src: str, dst: Path) -> None:
    path = fetch(src)
    try:
        zin = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        sys.exit(f"{path} is not a zip at all - is the URL still the one /iazip printed?")

    scrambled: list[str] = []
    with zin:
        names = zin.namelist()
        if "pack.mcmeta" not in names:
            sys.exit("no pack.mcmeta in the zip: that is not the pack ItemsAdder generated")
        meta = json.loads(read_entry(path, zin, zin.getinfo("pack.mcmeta"), scrambled))
        mcmeta = json.dumps(patch_meta(copy.deepcopy(meta)), indent=2).encode()

        dst.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                data = mcmeta if info.filename == "pack.mcmeta" else read_entry(path, zin, info, scrambled)
                zout.writestr(info, data)

    raw = dst.read_bytes()
    print(mcmeta.decode())
    print(f"wrote {dst}: {len(raw) / 1048576:.1f} MB, "
          f"{len(names)} entries, sha1 {hashlib.sha1(raw).hexdigest()}")
    if scrambled:
        print(f"read {len(scrambled)} entries past a scrambled local header "
              "(ItemsAdder's protect-file-from-unzip): the pack is fine, it stays protected")

    kept = [n for n in names if n.startswith(FORMAT_SPECIFIC)]
    if kept:
        print(f"\n{len(kept)} file(s) whose format changed in 26.2/26.3, kept for older clients:")
        for name in kept[:8]:
            print(f"  {name}")
        if len(kept) > 8:
            print(f"  ... and {len(kept) - 8} more")

    text = report(names)
    print(text)
    (dst.parent / "build-report.txt").write_text(
        "pack.mcmeta written by ItemsAdder:\n" + json.dumps(meta, indent=2)
        + "\n\npack.mcmeta written by build_pack.py:\n" + mcmeta.decode()
        + "\n\n" + text + "\n"
    )
    print("\npack.mcmeta written by ItemsAdder: " + json.dumps(meta))


def report(names: list[str]) -> str:
    """Say what the pack overrides and what its overlays hold, so how far across
    versions it can honestly go is read off the pack instead of guessed."""
    out: list[str] = []
    counts: Counter[str] = Counter()
    for name in names:
        parts = name.split("/")
        if parts[:2] != ["assets", "minecraft"]:
            continue
        counts["/".join(parts[2:4]) if len(parts) > 3 else parts[2]] += 1
    out.append(f"assets/minecraft overrides ({sum(counts.values())} files), by area:")
    for key, count in counts.most_common(40):
        out.append(f"  {count:5d}  assets/minecraft/{key}")

    for directory in sorted({n.split("/")[0] for n in names if n.startswith("ia_overlay")}):
        files = [n for n in names if n.startswith(directory + "/")]
        out.append(f"\n{directory}: {len(files)} files")
        out.extend(f"  {name}" for name in files)
    return "\n".join(out)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    build(sys.argv[1], Path(sys.argv[2] if len(sys.argv) == 3 else "dist/pack.zip"))
