[中文](RELEASE-5.0.5.md) ｜ **English** ｜ [日本語](RELEASE-5.0.5.ja.md)

# MikuMikuToon 5.0.5 (100% Open Source Release)

## Full Open-Source Transition (`GPL-3.0-or-later`)

- Completely removed hash-based anti-tamper verification and render-damage code (`mmt_integrity.py`, `mmt_damage.py`, `integrity.json`).
- Completely removed machine-ID fingerprinting and blind watermarking (`mmt_watermark.py`).
- Completely removed the remote version kill-switch (`mmt_update.py`) and updated `version.json` to `force: false, block: false`.
- Switched `LICENSE` to standard verbatim **GNU GPL-3.0-or-later** (no additional restrictions), while keeping passive cleanup of legacy damage nodes / old render stamps when opening older `.blend` files.

## 5.0 Highlights

- **Classic Cel v10**: Zero-gradient flat cel shadows (default softness `0.0`), HD cast self-shadows, hard secondary crease shadows, 1–2px lit-side cel rim light (`0.55`), comic metallic shine blocks (`0.80`), true HDR Gem & Vision glow (`0.90`), live Hair Angel Ring height slider (`-0.30 .. +0.30`) + white-hair crystal border, and refined `0.55×` face outline weight.
- **Face SDF Studio**: Integrated fast 9-angle Face SDF baking, lossless **16-bit PNG / EXR** export, and external SDF texture import.
- **Standalone Endfield 1:1 Pipeline**: One-click hot-switch to procedural `EF_Shader_*` industrial PBR+NPR materials, bangs cast shadows, and dedicated outlines with improved fur/lace cutout, hair AO, and saturated fabric/metal accuracy.
- **Cycles 1:1 Parity**: Full alignment of exposure, Face SDF, cel rim, comic metal, and gem HDR glow (zero `ShaderToRGB`), plus fixes for engine-switch Face SDF socket binding, EEVEE switch-back, and coplanar `*+` overlay artifacts.
- **Compatibility**: Validated across Blender 4.5 LTS, 5.2 LTS, and 5.3 for both legacy zip and Blender Extensions packages (22 pure Python modules).
