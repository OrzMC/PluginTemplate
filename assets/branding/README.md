# PluginTemplate Branding Assets

## Project icon

- `icon.png`: 1254 × 1254, the single canonical artwork at full resolution. Chunks: `IHDR`, `IDAT`, `IEND`.
- The supplied file's content-provenance chunk (`caBX` / Content Credentials, including the `trainedAlgorithmicMedia` marker) was removed; **the pixel data was not modified**. This is metadata cleanup only: it does not remove a badge or watermark drawn into the image pixels.
- Visual concept: four isometric plugin blocks (three blue, one gold) converging on a pale hexagonal connector — a
  reusable plugin core that adapts to each platform.
- **No derived sizes are committed.** Platforms that want a smaller raster can resize this file on upload; keeping one
  high-resolution asset avoids redundant copies drifting apart.
- **There is no vector master.** The repository has no hand-authored SVG for this artwork, so the raster is the source of
  truth. If a vector version is authored later it becomes the canonical source and `icon.png` becomes its export — the
  same rule as `OrzMC/RealTime`'s `assets/branding` folder.

## Visual verification status

- The repository history confirms metadata removal, but does not establish that the artwork was visually inspected after that change.
- Therefore, do not claim that the artwork is free of visible AI badges, watermarks, or attribution overlays until the actual PNG has been opened and visually checked at full resolution.
- Removing metadata does not change the artwork's origin or make AI-generated artwork eligible under a platform's non-AI-artwork rules.

## Maintenance rules

1. `icon.png` is the single source of truth. Do not add derived copies (no `-512`, no `-master`) to this directory.
2. When the artwork is replaced, strip provenance metadata (`caBX`, `eXIf`, `tEXt`, `iTXt`, `zTXt`) before committing.
   Generation badges and content-credential manifests must not be committed.
3. Platform icons are uploaded by a maintainer through the web UI — Hangar and Modrinth expose no icon API. Upload this
   file; the canonical expectations live in [`../../docs/platform-listings.md`](../../docs/platform-listings.md).
4. Keep the artwork free of generation badges, watermarks and attribution overlays. Verify the actual pixels before recording this requirement as satisfied.
