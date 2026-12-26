[中文](PUBLISH.md) ｜ [English](PUBLISH.en.md) ｜ **日本語**

# 公開・リリース手順（5.0.5 完全オープンソース版）

## 1. GitHub へのプッシュ

```bat
cd github\MikuMikuToon
git init
git add .
git commit -m "MikuMikuToon 5.0.5: full open-source release (GPL-3.0-or-later)"
git branch -M main
git remote add origin https://github.com/zhouhanjue/MikuMikuToon.git
git push -u origin main
```

## 2. GitHub Release 作成（`v5.0.5`）

[`RELEASE-5.0.5.ja.md`](RELEASE-5.0.5.ja.md) を本文に貼り付け、以下の 2 ファイルを添付します：
1. `dist-clean\MikuMikuToon-5.0.5.zip`（従来 ZIP、純 Python 22 ファイル）
   - 再現可能 SHA-256：`6e73969470458cd9be0a9d8bedfbdfb6c2065486f3a83d1ec76a6ac0dc0fcc00`
2. `dist-ext\miku_miku_toon-5.0.5.zip`（Blender Extensions パッケージ、`blender_manifest.toml` + 標準 `LICENSE` 同梱）

## 3. Blender Extensions（extensions.blender.org）へのアップロード

```bat
python -X utf8 tools\package_mmt_toon_extension.py
python -X utf8 tools\package_mmt_toon_extension.py --check --install-test
```

- **ライセンス**：標準 `GPL-3.0-or-later`
- **権限**：`files` のみ（テクスチャ読み込み・Face SDF 書き出し／読み込み；**通信・テレメトリ・透かし・画質改変は一切なし**）
- **対応 Blender**：`4.5.0+`（4.5 LTS / 5.2 LTS / 5.3 検証済み）
