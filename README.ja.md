[中文](README.md) ｜ [English](README.en.md) ｜ **日本語**

# MikuMikuToon

> 100% オープンソース・無料の Blender セルルック（トゥーン）アドオン（`GPL-3.0-or-later`）—— ワンクリック定番アニメ調 · 9角度 Face SDF ベイク＆16-bit 書き出し · エンドフィールド 1:1 独立レンダリング · EEVEE & Cycles 1:1 完全互換

**完全オープンソース・制限なし**：全コードとプロシージャルノード構成を独自 Python で実装しており、**サードパーティ製アセット・改変検知による画質劣化・不可視透かし・テレメトリ・強制バージョン制限を一切含みません**。フォーク・改変・PR を歓迎します。

- マニュアル：[`MANUAL.ja.md`](MANUAL.ja.md)（[中文](MANUAL.md) ｜ [EN](MANUAL.en.md)）
- 変更履歴：[`CHANGELOG.md`](CHANGELOG.md) ｜ 最新リリースノート：[`RELEASE-5.0.5.ja.md`](RELEASE-5.0.5.ja.md)
- コントリビュート：[`CONTRIBUTING.md`](CONTRIBUTING.md) ｜ モデル利用ガイド：[`MMD-NOTICE.ja.md`](MMD-NOTICE.ja.md)
- ライセンス：[`LICENSE`](LICENSE)（標準 GNU GPL-3.0-or-later）

---

## クイックスタート

**Blender 4.5 LTS – 5.3**（EEVEE Next / Cycles 両対応）。

### 方法 1：Blender Extensions からオンラインインストール（推奨）
1. Blender で `編集 → プリファレンス → エクステンションを入手` を開く
2. **`MikuMikuToon`** を検索してインストール
3. キャラクターを選択 → 3D ビューで `N` → **`MMT`** タブ → **ワンクリック・トゥーン**

### 方法 2：ZIP からオフラインインストール
- GitHub Releases から `MikuMikuToon-5.0.5.zip`（従来アドオン形式）または `miku_miku_toon-5.0.5.zip`（エクステンション形式）をダウンロード。
- エクステンション ZIP は Blender ウィンドウへドラッグ＆ドロップするだけで導入できます。

> MMD（`.pmx`）モデルの読み込みにはオープンソース拡張 [mmd_tools](https://extensions.blender.org/add-ons/mmd-tools/) と併用してください。本アドオン自体は他拡張への必須依存がなく、通常のメッシュや FBX キャラクターにも適用できます。

---

## 5.0 の主な新機能

- **クラシック・トゥーン刷新**：グラデーションなしの純粋なセル影（デフォルト柔らかさ `0.0`）＋高精度セルフシャドウ（帽子・顎・襟）＋プラスチック感のある髪のテカリを完全除去。
- **質感ディテール強化**：光側 1–2px ハードリムライト、金属・金装飾コミック調ハイライト、**宝石・神の目の真 HDR 発光**。
- **髪の天使の輪アップデート**：リアルタイム「天使の輪の高さ」スライダー（`-0.30 ～ +0.30`、帽子キャラ対応）と白髪・銀髪向けアイスクリスタル縁取り。
- **Face SDF Studio 内蔵**：約 1 秒の 9 角度高速 Face SDF ベイク、外部エンジン向けのロスレス **16-bit PNG / EXR** 書き出し、外部 SDF 読み込みに対応。
- **エンドフィールド 1:1 独立パイプライン**：`コアスイッチ → レンダリングスタイル` からワンクリック切り替え。外部テクスチャ不要で `EF_Shader_*` 工業 PBR+NPR 質感と前髪影を再現。
- **EEVEE ↔ Cycles 1:1 統一**：`ShaderToRGB` 非依存の Cycles トゥーンノード群を完全同期し、露出・影・SDF・発光を 1:1 で一致。
- **目透け・グロウ・自動配色アウトライン**：クリアな前髪目透け、2 種類のグロウプリセット、部位別の自動配色アウトライン（顔輪郭は `0.55×` に細線化）。

---

## リポジトリ構成

| パス | 内容 |
|---|---|
| `MikuMikuToon/` | アドオン本体（純粋な Python モジュール 22 ファイル） |
| `tools/` | 公開ビルド・検証スクリプト（`package_mmt_toon.py`、`package_mmt_toon_extension.py`、`install_mmt_toon.py` など） |
| `LICENSE` | 標準 GNU GPL-3.0-or-later |
| `CONTRIBUTING.md` | 開発・テスト・PR ガイド |

---

## ライセンスとクレジット

標準の **GNU GPL-3.0-or-later** のもとで完全オープンソース公開されています。本アドオンでレンダリングした画像・動画には一切の透かしや制限は付きません。作品概要欄に `Render: MikuMikuToon - BVan` と記載いただけると開発の励みになります。
