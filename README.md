# Golem Pack

One clean resource pack zip, served as a GitHub release asset, that every client
version the server lets in can download and apply (1.20.5 and later, per the
range ItemsAdder itself declares), built from the pack ItemsAdder generates.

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
`resourcepack` artifact, and publishes it as the `pack` release:

```
https://github.com/funny3d482/golem-pack/releases/download/pack/pack.zip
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

## What is checked, and what is not

- Every run re-opens the built zip with a plain zip reader, CRC-checks every
  entry and asserts the range covers 1.21.4 to 26.3, so a scrambled or
  truncated pack cannot be published.
- Not checked: rendering on a real 26.3 client. Also unused on 26.2+: the
  `core/rendertype_text*` shader files ItemsAdder writes were replaced by
  `core/text` there, so those are only seen by older clients.
