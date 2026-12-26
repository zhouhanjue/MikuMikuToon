# MikuMikuToon User Manual

[中文](MANUAL.md) ｜ **English** ｜ [日本語](MANUAL.ja.md)

> 100% Open-Source Blender Toon Shading Add-on (`GPL-3.0-or-later`) · Classic Genshin Cel Look · 9-Angle Face SDF Bake & Export · Endfield 1:1 Pipeline · EEVEE & Cycles 1:1 Parity

**Current version: 5.0.5**

**MikuMikuToon is an independently authored, 100% pure open-source Blender add-on**: every shader node group and algorithm is constructed programmatically in Python, shipping zero `.blend` assets and zero third-party closed-source code. It contains **no anti-tamper damage hooks, no invisible watermarks, no telemetry, and no forced remote update locks**—copying or modifying directly from source works out of the box.

> For importing MMD models (`.pmx` / `.pmd`), pair it with the open-source [mmd_tools](https://extensions.blender.org/add-ons/mmd-tools/) extension. `mmd_tools` is optional; regular meshes, FBX, and game-converted characters also work out of the box.

---

## Core Features

| Feature | Description |
|---|---|
| **One-Click Toon / Restore** | Automatically classifies character materials (skin, face, hair, eyes, metal, gems, clothing) and builds dedicated toon node trees; click **Restore Original Model** anytime to revert cleanly |
| **Classic Cel (Genshin Cel Look)** | Flat zero-gradient shadow bands (default softness `0.0`), crisp geometric self-shadowing (hat brim, chin, collar), two-tier hard-cut deep folds, 1–2px lit-side rim accent, hard-cut comic specular on metals, and true HDR emission on gems / Visions |
| **Hair Angel-Ring & Pale Hair Polish** | Real-time **Angel-Ring Height** slider (`-0.30 ~ +0.30`, hat-friendly) plus cool icy rim highlights for white/light hair |
| **Face SDF Studio** | Built-in ~1-second 9-angle Face SDF baker with one-click lossless **16-bit PNG / EXR** export for external engines, plus custom external SDF map import |
| **Endfield 1:1 Render Pipeline** | Non-destructive hot-switch in **Render Style** to standalone `EF_Shader_*` industrial PBR+NPR shaders with translucent skin, crisp hair, metallic sheen, and bangs shadow—requiring zero external textures |
| **EEVEE ↔ Cycles 1:1 Parity** | Enable **Cycles Toon** to use a dedicated `ShaderToRGB`-free Cycles node tree matching shadow boundaries, Face SDF lighting, lit-side rims, metallic highlights, HDR gem glow, and exposure |
| **See-Through Eyes (Bangs)** | Automatically identifies eyes, brows, lashes, bangs, and outline shells for crisp compositor-based eye-through-hair blending with soft bangs shadow |
| **Bloom (Genshin / Endfield Presets)** | GPU compositor bloom driven by emission and bright highlights with per-character auto-metering and one-click Genshin / Endfield presets |
| **Role-Tinted Outlines** | High-precision Solidify inverted-hull outlines by default, auto-tinted per material role (warm brown on skin, deep tone on hair, `0.55×` thinner on faces), honoring MMD no-edge flags and excluding eyes/brows |

---

## Panel Overview

`3D Viewport → Press N → "MMT" Tab`

```text
▼ MikuMikuToon
  1. One-Click Toon
     [ ▶ One-Click Toon ]             ← Classify materials + apply shading + build outlines
     [ ↩ Restore Original Model ]     ← Revert materials & scene settings cleanly

  Core Switches
     Render Style: [ Classic Toon (Default) ▾ ]  ← Hot-switch to Endfield Render
     [ ] Auto Exposure Clamp (prevent highlight clipping)
     [✓] Shadow Toon (EEVEE Shadows)
     [ ] Cycles Toon   [ Fix Cycles Overlap ]

  Shadow Toon (EEVEE Light & Shadow)
     Shadow Color / Lit Color
     Shadow Threshold (0.56) / Shadow Softness (0.00 flat) / Shadow SSS (warm band)
     [✓] Face Shadow   [✓] Follow Light Intensity & Hue
     [ One-Click Auto Bake & Use Face SDF ]      ← ~1 s 9-angle bake
     Face SDF Studio ▸                           ← Export 16-bit PNG/EXR, import external SDF

  2. Common
     ▸ Eye See-Through               ← Toggle bangs eye-through, opacity, material slots
     ▸ Bloom                         ← Add/remove bloom, Genshin/Endfield presets, strength
     ▸ Outlines (Solidify Default)   ← Width, uniform color, auto role-tint, rebuild/clear

  3. Advanced
     ▸ Hair Highlight / Angel-Ring Height (-0.30 ~ +0.30)
     ▸ Metallic Hard Specular / Gem & Vision HDR Emission
     ▸ Detail Normal (hair/metal) / Additive Sphere Strength / Eye Shadow
     ▸ Manual Material Role Overrides (face / hair / bangs / eyes / brows / lashes, etc.)

  Others
     Version (5.0.5 · GPL-3.0-or-later)
     Self-Check / Optional Credit Copy (purely voluntary, zero render watermarks)
```

---

## Feature Details

### 1. Classic Cel Shading & Material Classification

When clicking **One-Click Toon**, MikuMikuToon inspects MMD material names, texture properties, and `mmd_material` data to assign roles (skin, face, hair, eyes, clothes, metal, gem/Vision):

- **Non-destructive reading**: reads `mmd_tools` diffuse, sphere, sub-texture, alpha, and edge flags directly without mutating original metadata. Automatically skips uniform `0.8` neutral-grey diffuse colors common in converted game models so skin stays vibrant.
- **Flat cel shadows**: shadow softness defaults to `0.0` to prevent muddy plastic gradients across clothing and bodies while keeping geometric self-shadows razor-sharp.
- **Gems & Visions HDR glow**: automatically detects gems, crystals, and Visions to drive genuine HDR emission that blooms naturally.

### 2. Face SDF Studio (Bake & Export)

Standard 3D facial lighting often casts noisy shadows across the nose and eye sockets. **Face SDF Studio** renders 9 azimuth angles and blends them into a clean signed distance field in roughly 1 second:

1. Select your character and click **One-Click Auto Bake & Use Face SDF** under **Shadow Toon**.
2. The baked SDF map wires directly into the face shader so rotating your key light yields clean anime-style shadow transitions.
3. Expand **Face SDF Studio** to export lossless **16-bit PNG** or **EXR** maps for Unity/Unreal/external pipelines, or import your own custom SDF map.

### 3. Endfield 1:1 Render Pipeline

Select **Endfield Render** under **Core Switches → Render Style**:

- Builds dedicated `EF_Shader_*` industrial PBR+NPR node trees with zero external texture dependencies.
- Non-destructive: switching back to **Classic Toon (Default)** restores your classic toon setup instantly.
- Pair with **Bloom → Endfield Preset** for high-contrast cinematic glow.

### 4. EEVEE & Cycles Parity

- **EEVEE Next (Blender 4.5 – 5.3)**: default real-time path supporting Shadow Toon, Eye See-Through, GPU compositor bloom, and Face SDF lighting.
- **Cycles Toon**: toggle **Cycles Toon** to switch to a pure-math `ShaderToRGB`-free node tree matched 1:1 with EEVEE. If overlapping coplanar faces cause dark spots in Cycles, click **Fix Cycles Overlap**.

---

## Installation & Requirements

### Requirements

- **Blender 4.5 LTS – 5.3** (recommended 4.5 LTS or 5.2+; minimum 4.3)
- **(Optional) [mmd_tools](https://extensions.blender.org/add-ons/mmd-tools/)** for importing `.pmx` / `.pmd` models

### How to Install

1. **Blender Extensions Platform (Recommended)**: `Edit → Preferences → Get Extensions` → search **`MikuMikuToon`** → Install.
2. **Offline Packages**:
   - Legacy zip (`MikuMikuToon-5.0.5.zip`): `Edit → Preferences → Add-ons → ▾ → Install from Disk`.
   - Extension zip (`miku_miku_toon-5.0.5.zip`): drag and drop directly into Blender.
3. **From Source**: copy `MikuMikuToon/` into your Blender `scripts/addons/` directory, or run `python tools/install_mmt_toon.py`. No verification manifest is required.

> Restart Blender after upgrading if panels do not refresh immediately. Run `bpy.ops.mikumikutoon.selfcheck()` in Blender's Python Console for a diagnostic report.

---

## Source Layout (22 Pure Python Modules)

| File | Purpose |
|---|---|
| `__init__.py` | Add-on metadata (`bl_info`), N-panel UI, operators, event-driven sync, legacy cleanup |
| `mmt_shading.py` | Classic cel node groups (built in Python), material role parameters & presets |
| `mmt_materials.py` | Material role classification, apply/restore, eye shadow, sphere/sub-texture wiring |
| `mmt_cycles.py` | Dedicated Cycles toon node groups (`ShaderToRGB`-free, 1:1 EEVEE parity) |
| `mmt_endfield.py` | Endfield 1:1 industrial PBR+NPR shader & bangs shadow pipeline |
| `mmt_face_sdf.py` | Face SDF shader wiring, light-direction driver, texture binding |
| `mmt_face_sdf_studio.py` | Face SDF Studio: 9-angle fast baker, lossless 16-bit PNG/EXR export & import |
| `mmt_face_normal.py` | Facial smooth-normal helper |
| `mmt_fringe.py` | Bangs shadow & fringe projection helpers |
| `mmt_seethrough.py` | Compositor eye-through-hair pass (eyes / brows / lashes / bangs AOV blending) |
| `mmt_glow.py` | GPU compositor bloom, per-model auto-metering, Genshin / Endfield presets |
| `mmt_glowsrc.py` | Emission & gem/Vision HDR glow source drivers |
| `mmt_outline.py` | Solidify outline shell generator, role-based auto tinting, face thinning |
| `mmt_edge.py` | MMD edge preview & outline thickness helpers |
| `mmt_detail.py` | In-memory detail normal sheen for hair & metals |
| `mmt_expression.py` | Expression / material state helpers |
| `mmt_util.py` | Non-destructive `mmd_material` reading, UV/sphere layers, shared utilities |
| `mmt_names.py` | Multi-language (ZH/JA/EN) material role classification rules |
| `mmt_compat.py` | Blender 4.3 – 5.3 compatibility layer (node group interface, compositor, render API) |
| `mmt_i18n.py` | Trilingual (ZH / EN / JA) UI translations |
| `mmt_layout.py` | Automatic node-graph layout helpers |
| `mmt_progress.py` | Baking & batch progress indicator helpers |

---

## License & Asset Etiquette

- **License**: Released under the standard **GNU General Public License v3.0 (GPL-3.0-or-later)** (see [`LICENSE`](LICENSE)). Free to use, study, modify, and redistribute (including commercially), with derivative add-ons distributed under GPL-3.0-or-later.
- **Rendered Output**: Images and videos rendered with this add-on belong entirely to you with zero forced watermarks. Voluntary credit (`Render: MikuMikuToon - BVan`) is always appreciated!
- **MMD Assets**: This add-on ships no models, textures, or motions. Always follow each asset creator's terms of use—see [`MMD-NOTICE.en.md`](MMD-NOTICE.en.md).
