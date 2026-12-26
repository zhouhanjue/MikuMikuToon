**中文** ｜ [English](PUBLISH.en.md) ｜ [日本語](PUBLISH.ja.md)

# 发布与上架步骤（5.0.5 完全开源版）

## 1. 推送 GitHub 开源仓库

```bat
cd github\MikuMikuToon
git init
git add .
git commit -m "MikuMikuToon 5.0.5: full open-source release (GPL-3.0-or-later)"
git branch -M main
git remote add origin https://github.com/zhouhanjue/MikuMikuToon.git
git push -u origin main
```

## 2. 创建 GitHub Release

**Releases → Draft a new release → tag `v5.0.5`** → 正文粘贴 [`RELEASE-5.0.5.md`](RELEASE-5.0.5.md) → 上传两个构建产物：
1. `dist-clean\MikuMikuToon-5.0.5.zip`（传统插件包，顶层 `MikuMikuToon/`，共 **22 个纯 Python 文件**）
   - 可复现 SHA-256：`6e73969470458cd9be0a9d8bedfbdfb6c2065486f3a83d1ec76a6ac0dc0fcc00`
2. `dist-ext\miku_miku_toon-5.0.5.zip`（Blender 扩展包，平铺含 `blender_manifest.toml` 与标准 `LICENSE`）

## 3. 仓库信息建议

- **About**：`100% Open-Source Blender Cel-Shading Add-on (GPL-3.0): One-Click Anime Toon · Face SDF Studio · Endfield 1:1 · EEVEE & Cycles`
- **Topics**：`blender-addon` `blender-extension` `mmd` `toon-shading` `cel-shading` `face-sdf` `eevee` `cycles` `open-source`
- **License**：标准 **GNU GPL-3.0-or-later**（仓库根 [`LICENSE`](LICENSE)）

## 4. 上传至 Blender 扩展平台（extensions.blender.org）

```bat
python -X utf8 tools\package_mmt_toon_extension.py                 :: 出包 -> dist-ext\miku_miku_toon-5.0.5.zip
python -X utf8 tools\package_mmt_toon_extension.py --check         :: 多版本 extension validate
python -X utf8 tools\package_mmt_toon_extension.py --install-test  :: 真装 + 冒烟测试
```

| 表单项 | 填写内容 |
|---|---|
| Name | `MikuMikuToon` |
| Tagline | `Open-source toon shading, Face SDF and Endfield 1:1 for MMD` |
| Tags | `Material` `Render` `Compositing` |
| License | `GPL-3.0-or-later` |
| Website | `https://github.com/zhouhanjue/MikuMikuToon` |
| Blender 版本 | 最低 `4.5.0`（实测 4.5 LTS – 5.3） |
| Permissions | `files`（仅用于读取模型贴图与导入/导出面部 SDF 贴图；**零联网、零遥测、零水印、零画质损毁**） |

## 5. 文档结构

| 文档 | 中文 | English | 日本語 |
|---|---|---|---|
| 首页 | `README.md` | `README.en.md` | `README.ja.md` |
| 使用手册 | `MANUAL.md` | `MANUAL.en.md` | `MANUAL.ja.md` |
| 发布说明 | `RELEASE-5.0.5.md` | `RELEASE-5.0.5.en.md` | `RELEASE-5.0.5.ja.md` |
| MMD 规范 | `MMD-NOTICE.md` | `MMD-NOTICE.en.md` | `MMD-NOTICE.ja.md` |
| 上架步骤 | `PUBLISH.md` | `PUBLISH.en.md` | `PUBLISH.ja.md` |
| 贡献指南 | `CONTRIBUTING.md` | `CONTRIBUTING.md` | `CONTRIBUTING.md` |
| 开源协议 | `LICENSE`（标准 GNU GPL v3） | | |
