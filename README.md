# Golem Pack

One resource pack zip, served from GitHub Pages, that every client version the
server lets in can apply and render (1.21.11 through 26.3), built from the pack
ItemsAdder generates.

## Why this exists

- ItemsAdder 4.0.18 writes `pack.mcmeta` for the server's version: 1.21.11 is
  resource pack format **75.0**. A client on 26.3 reads format **97.1**, marks
  the pack incompatible, and then either fails to apply it ("The resource pack
  could not be applied. It may be incompatible or corrupted.") or bakes the
  custom item models wrong (black and purple).
- `build_pack.py` rewrites `pack.mcmeta` to cover 75.0 .. 97.1 and adds a 26.3
  overlay for the one thing 26.3 actually broke here: trim colour palettes moved
  to `textures/palettes/trim/` and `palette_key`/`permutations` resolve
  differently, so the overlay ships no trim atlas on 26.3 instead of leaving
  untextured trim layers.

## One-time setup on the server

1. Stop ItemsAdder from protecting the zip, or nothing else can open it
   (`[OK] Protected from unzip.` in the log):

   ```yaml
   zip:
     protect-file-from-unzip:
       protection_1: false
       protection_2: false
       protection_3: false
       short_texture_references: false
   ```

2. Run `/iazip` and copy the URL it prints
   (`[Pack] Resourcepack URL is valid (lobfile) ... URL: https://...zip`).
   `plugins/ItemsAdder/output/generated.zip` works too if you upload it to this
   repository instead.

## Build

Two ways, both build and publish the same URL:

- Edit `source-url.txt` to the URL from step 2 and push — the push runs the
  workflow.
- Actions → **Build resource pack** → *Run workflow*, `source_url` = that URL.

The run writes `dist/pack.zip`, uploads it as the `resourcepack` artifact, and
publishes it at:

```
https://funny3d482.github.io/golem-pack/pack.zip
```

If the zip could not be read (ItemsAdder still protecting it, or a stale URL),
the run stays green with a warning naming the reason, and nothing is published.

## Point ItemsAdder at it

```yaml
resource-pack:
  hosting:
    lobfile:
      enabled: false
    external-host:
      enabled: true
      url: 'https://funny3d482.github.io/golem-pack/pack.zip'
      skip_url_file_type_check: false
```

Then `/iareload` and `/iatexture all`. ItemsAdder stops uploading from then on:
it only generates `generated.zip`, so re-run the workflow after every content
change. The URL never changes, so clients just pick up the new hash.

## What is still not perfect on 26.3

- **Armor trims**: the 26.3 overlay ships no trim atlas, so custom trim colours
  do not apply on 26.3 (vanilla trims stay, nothing turns purple). Porting them
  properly needs the new palette format, which is ItemsAdder's 26.3 client
  assets — a repack cannot invent it.
- **Emoji/font shader overrides**: 26.2 replaced `core/rendertype_text*` with
  `core/text`, so ItemsAdder's old shader files are ignored on 26.2/26.3; font
  images keep working through its modern method.
- The honest fix is still to run the server on the version players use (26.3)
  with an ItemsAdder build that ships 26.3 client assets.
