[中文](README.md) ｜ **English** ｜ [日本語](README.ja.md)

# MikuMikuToon

> 100% Free & Open-Source Cel-Shading Add-on for Blender (`GPL-3.0-or-later`) — One-Click Classic Anime Toon · 9-Angle Face SDF Studio (Bake / Export / Import) · Standalone Endfield 1:1 Pipeline · EEVEE & Cycles 1:1 Parity

**Fully open source, zero restrictions**: 100% original Python source code and procedural node graphs — **no third-party assets, no anti-tamper image damage, no hidden watermarks, no telemetry, and no forced remote version blocks**. Forks, modifications, and pull requests are welcome.

- User Manual: [`MANUAL.en.md`](MANUAL.en.md) ([中文](MANUAL.md) ｜ [日本語](MANUAL.ja.md))
- Changelog: [`CHANGELOG.md`](CHANGELOG.md) ｜ Latest Release: [`RELEASE-5.0.5.en.md`](RELEASE-5.0.5.en.md)
- Contributing: [`CONTRIBUTING.md`](CONTRIBUTING.md) ｜ Model Guidelines: [`MMD-NOTICE.en.md`](MMD-NOTICE.en.md)
- License: [`LICENSE`](LICENSE) (Standard GNU GPL-3.0-or-later)

---

## Quick Start

Supports **Blender 4.5 LTS – 5.3** (both EEVEE Next and Cycles).

### Option 1: Blender Extensions (Recommended)
1. Open Blender: `Edit → Preferences → Get Extensions`
2. Search for **`MikuMikuToon`** and click **Install**
3. Select your character mesh → press `N` in 3D Viewport → open the **`MMT`** tab → click **One-Click Toon**

### Option 2: Manual Zip Install
- Download `MikuMikuToon-5.0.5.zip` (legacy add-on zip) or `miku_miku_toon-5.0.5.zip` (extension package) from GitHub Releases.
- Legacy zip: `Edit → Preferences → Add-ons → menu (v) → Install from Disk`
- Extension zip: drag and drop directly into the Blender window.

> To import MMD (`.pmx`) models, pair with the open-source [mmd_tools](https://extensions.blender.org/add-ons/mmd-tools/) extension. MikuMikuToon has no hard dependency on any other extension and also shades standard meshes / FBX characters.

---

## What's New in 5.0

- **Classic Cel Shading Overhaul**: Crisp zero-gradient flat cel shadows (default softness `0.0`), high-definition cast self-shadows (hats/chins/collars), secondary hard crease shadows, and matte hair shading free of plastic sheen.
- **Cel Polish Passes**: Hard 1–2px lit-side cel rim light, comic-style metallic shine blocks, and **true HDR Gem & Vision glow** that naturally triggers bloom even in shadow.
- **Upgraded Hair Angel Ring**: Live **Angel Ring Height** slider (`-0.30 .. +0.30`, ideal for wide-brimmed hat characters) plus crystal-ice edge accents for white/silver hair.
- **Built-in Face SDF Studio**: Fast (~1s) 9-angle Face SDF baking, one-click lossless **16-bit PNG / EXR** export for Unity/Unreal/external pipelines, and external SDF import.
- **Standalone Endfield 1:1 Rendering Pipeline**: One-click lossless hot-switch under `Core Switches → Style Preset` to procedural `EF_Shader_*` industrial PBR+NPR materials, bangs cast shadows, and dedicated outlines (zero external textures required).
- **EEVEE ↔ Cycles 1:1 Parity**: Full Cycles toon node group (zero `ShaderToRGB`), aligned exposure, Face SDF, cel rim, metallic shine, and gem HDR glow.
- **Eye-Through, Glow & Auto-Tinted Outlines**: Clean hair eye-through, Genshin / Endfield glow presets, and per-material auto-tinted outlines with refined `0.55×` face line weight.

---

## Repository Layout

| Path | Description |
|---|---|
| `MikuMikuToon/` | Complete add-on source code (22 pure Python modules, zero DRM or closed assets) |
| `tools/` | Public packaging & verification scripts (`package_mmt_toon.py`, `package_mmt_toon_extension.py`, `install_mmt_toon.py`, `audit_mmt_toon.py`, `check_github_docs.py`, etc.) |
| `LICENSE` | Standard GNU General Public License v3.0 (`GPL-3.0-or-later`) |
| `CONTRIBUTING.md` | Development setup, local testing, and pull request guide |

---

## License & Credit

Released under standard **GNU GPL-3.0-or-later**:

- ✅ Free to use, study, modify, and redistribute (personal or commercial)
- ✅ Zero anti-tamper checks, zero hidden watermarks, zero network kill-switches
- ✅ Modified or redistributed add-on versions must also be licensed under GPL-3.0-or-later

Renders (images/videos) you create with MikuMikuToon belong solely to you with no forced watermark. Optional attribution such as `Render: MikuMikuToon - BVan` in your video/art description is always appreciated!
