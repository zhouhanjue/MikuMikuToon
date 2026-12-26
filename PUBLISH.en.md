[中文](PUBLISH.md) ｜ **English** ｜ [日本語](PUBLISH.ja.md)

# Publishing Guide (5.0.5 Pure Open-Source Release)

## 1. Push to GitHub

```bat
cd github\MikuMikuToon
git init
git add .
git commit -m "MikuMikuToon 5.0.5: full open-source release (GPL-3.0-or-later)"
git branch -M main
git remote add origin https://github.com/zhouhanjue/MikuMikuToon.git
git push -u origin main
```

## 2. Create GitHub Release (`v5.0.5`)

Paste [`RELEASE-5.0.5.en.md`](RELEASE-5.0.5.en.md) and attach both verified artifacts:
1. `dist-clean\MikuMikuToon-5.0.5.zip` (legacy zip, top-level `MikuMikuToon/`, 22 pure Python files)
   - Reproducible SHA-256: `6e73969470458cd9be0a9d8bedfbdfb6c2065486f3a83d1ec76a6ac0dc0fcc00`
2. `dist-ext\miku_miku_toon-5.0.5.zip` (Blender Extensions package with `blender_manifest.toml` + standard `LICENSE`)

## 3. Blender Extensions Platform (`extensions.blender.org`)

```bat
python -X utf8 tools\package_mmt_toon_extension.py
python -X utf8 tools\package_mmt_toon_extension.py --check --install-test
```

- **License**: Standard `GPL-3.0-or-later`
- **Permissions**: `files` only (read model textures + import/export Face SDF images; **zero network access, zero telemetry, zero watermarks, zero anti-tamper damage**)
- **Blender Version**: `4.5.0+` (validated on 4.5 LTS, 5.2 LTS, and 5.3)
- **Website**: `https://github.com/zhouhanjue/MikuMikuToon`
