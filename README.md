# Golem Pack

One clean resource pack zip, served as a GitHub release asset, that every client
version the server lets in can download and apply (1.20.5 and later, per the
range ItemsAdder itself declares), built from the pack ItemsAdder generates —
plus the same pack as a Bedrock `.mcpack` for clients coming in through Geyser.

## Why this exists

- ItemsAdder's `pack.mcmeta` already claims everything: formats **32 (1.20.5) up
  to 9999**, with one overlay per band — `ia_overlay_1_21_2_plus` (42–87),
  `ia_overlay_1_21_4_to_5` (46–55), `ia_overlay_1_21_4_plus` (46–87),
  `ia_overlay_1_21_5` (55), `ia_overlay_1_21_6_to_11` (63–75),
  `ia_overlay_1_21_6_plus` (63–87), `ia_overlay_modern_atlas` (75–87),
  `ia_overlay_26_1_plus` (84–87), `ia_overlay_26_2_plus` (88–9999).
- So 26.3 was never blocked by the version range. It was blocked by
  `zip.protect-file-from-unzip`, which overwrites the file name in **every**
  local header of the zip. One player was dropped with "The resource pack could
  not be applied. It may be incompatible or corrupted." — the client's own
  failed-reload status for the pack it had just downloaded — and another saw
  half his items untextured while the armor still drew.
- `build_pack.py` reads past those broken local headers, writes every entry into
  a plain zip again, keeps the range ItemsAdder claims (spelled one consistent
  way) and leaves its overlays as written. The workflow publishes that zip.

## Versions

| Format | Versions |
| ------ | -------- |
| 32 | 1.20.5, 1.20.6 |
| 34 | 1.21, 1.21.1 |
| 42 | 1.21.2, 1.21.3 |
| 46 | 1.21.4 |
| 55 | 1.21.5 |
| 63, 64 | 1.21.6 – 1.21.8 |
| 69 | 1.21.9, 1.21.10 |
| 75 | 1.21.11 |
| 84 | 26.1, 26.1.1, 26.1.2 |
| 88 | 26.2 |
| 97.1 | 26.3 |

Below 1.20.5 is out (ItemsAdder v4 dropped it), and everything above 26.3 is
what `max_format: 9999` leaves open without anyone having tested it.

## One-time setup on the server

Nothing to change in ItemsAdder: run `/iazip` and copy the URL it prints
(`[Pack] Resourcepack URL is valid (lobfile) ... URL: https://...zip`) into
`source-url.txt`. `plugins/ItemsAdder/output/generated.zip` works too if you
upload it to this repository instead.

## Build

Two ways, both build and publish the same URL:

- Edit `source-url.txt` to the URL from `/iazip` and push — the push runs the
  workflow.
- Actions → **Build resource pack** → *Run workflow*, `source_url` = that URL.

The run writes `dist/pack.zip`, checks every entry, uploads it as the
`resourcepack` artifact, and publishes it as the `pack` release. From that zip it
then builds the Bedrock pack, which goes out beside it (`bedrockpack` artifact):

```
https://github.com/funny3d482/golem-pack/releases/download/pack/pack.zip
https://github.com/funny3d482/golem-pack/releases/download/pack/pack.mcpack
```

Pages would do the same job, but it needs a one-time enable in Settings → Pages
and the workflow's token cannot create the site, so the release asset is used
instead: no setup, and the URL never changes.

If the zip could not be read (a stale URL), the run stays green with a warning
naming the reason, and nothing is published.

## Point ItemsAdder at it

```yaml
resource-pack:
  hosting:
    lobfile:
      enabled: false
    external-host:
      enabled: true
      url: 'https://github.com/funny3d482/golem-pack/releases/download/pack/pack.zip'
      skip_url_file_type_check: false
```

Then `/iareload` and `/iatexture all`. ItemsAdder stops uploading from then on:
it only generates `generated.zip`, so re-run the workflow after every content
change. The URL never changes, so clients just pick up the new hash.

## Bedrock clients (Geyser)

A Bedrock client cannot download the Java zip, and Geyser does not convert one,
so `build_bedrock.py` makes a Bedrock pack from the same source. The workflow
builds it from the cleaned zip, after that one passed its checks.

A Bedrock pack is a manifest plus files on paths the client already reads, so the
build keeps what lands on such a path and renames it to Bedrock's layout:

| Java (`assets/*/`) | Bedrock |
| ------------------ | ------- |
| `textures/item/…` | `textures/items/…` |
| `textures/block/…` | `textures/blocks/…` |
| `textures/entity/equipment/humanoid/<set>.png` | `textures/models/armor/<set>_1.png` |
| `textures/entity/equipment/humanoid_leggings/<set>.png` | `textures/models/armor/<set>_2.png` |
| `textures/models/armor/<set>_layer_1.png` (before 1.21.2) | `textures/models/armor/<set>_1.png` |
| `sounds/…` | `sounds/…` |
| `pack.png` | `pack_icon.png` |
| everything else | dropped, each reason counted in `dist/bedrock-report.txt` |

Armor set names are Bedrock's where the two differ: `leather` is `cloth`,
`chainmail` is `chain`, `golden` is `gold` and `turtle_scute` is `turtle`. The
1.21.2+ equipment texture is the same 64x32 layout Bedrock draws — its
`humanoid/leather.png` is the same file as 1.21.1's `leather_layer_1.png` — so the
art carries over untouched, only renamed.

`golem_armor` is the one thing with no Bedrock path at all: a Bedrock client
cannot draw armor ItemsAdder draws itself (that takes its own equipment texture
and a shader swap). So the set stands in for the vanilla armor its items are worn
as, and since the pack overrides the netherite item models, that is netherite:
golem armor then draws on netherite armor for Bedrock players. `ARMOR_FALLBACK`
in `build_bedrock.py` names it; pointing it at another set, or at nothing, is one
line's edit.

Dropped, because no Bedrock client reads it under another name either:
`pack.mcmeta` (the manifest replaces it), `ia_overlay*` (one flat pack instead,
each path keeping its newest overlay's version), models, blockstates, atlases,
shaders, font pages, lang files, OptiFine's, and other plugins' own art
(ItemsAdder's `_iainternal`, BetterModel's glyph grid — `OTHER_PLUGINS` names
them, a line each for another plugin that writes into the same zip).

### Getting it to clients

Geyser takes a remote pack only if the download ends with `Content-Type:
application/zip` and an exact `Content-Length`, and a GitHub release asset is
served as `application/octet-stream` — so `advanced.resource-pack-urls` cannot
point at it (Geyser warns on boot and sends nothing; `curl -I -L` on the URL
shows why). Geyser's `packs` folder takes the file itself instead:

```bash
curl -L -o plugins/Geyser-Spigot/packs/pack.mcpack \
  https://github.com/funny3d482/golem-pack/releases/download/pack/pack.mcpack
```

- Fabric/NeoForge: `config/Geyser-<platform>/packs/`
- Geyser Standalone: `packs/` at its root directory
- Everything else: `plugins/Geyser-<platform>/packs/`

Then restart the server or reload Geyser, and every player who connects gets it.
Packs are only read at boot, so a republished pack needs a restart to be sent.

### What a Bedrock client can and cannot see

- Can: art that replaces vanilla art — armor layers (`golem_armor` on netherite),
  plus any item, block, entity or particle texture whose Bedrock path is the same
  vanilla path, and any sound that replaces a vanilla one.
- Cannot: custom items and blocks, since a resource pack cannot add either (that
  takes a behavior pack and something server-side that hands out the item), so
  ItemsAdder items stay plain on Bedrock. Also animated textures
  (`flipbook_textures.json` is Bedrock's; Java's `.mcmeta` is dropped), custom
  fonts, and Java's models, shaders and overlays.
- Leather's dyed tint: Bedrock tints by the dye on the item, not by the
  `_overlay` texture, so those files are dropped and custom leather art shows as
  the base layer.

## What is checked, and what is not

- Every run re-opens the built zip with a plain zip reader, CRC-checks every
  entry and asserts the range covers 1.21.4 to 26.3, so a scrambled or
  truncated pack cannot be published.
- It also re-opens the Bedrock pack and asserts what a client needs before it
  will load one: `format_version: 2`, two distinct UUIDs that parse, a `resources`
  module, no `pack.mcmeta`, every entry lower case with no space, nothing
  outside `textures/`, `sounds/` and the two files at the root, and at least one
  armor layer, so a mapping that stopped matching cannot publish an empty pack.
- Not checked: rendering on a real 26.3 client. Also unused on 26.2+: the
  `core/rendertype_text*` shader files ItemsAdder writes were replaced by
  `core/text` there, so those are only seen by older clients.
- Not checked either: rendering on a real Bedrock client. The armor layers are
  written to the names Bedrock's own resource pack samples use, and every file
  that is kept but not drawn is still listed in `dist/bedrock-report.txt`.
