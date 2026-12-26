**中文** ｜ [English](README.en.md) ｜ [日本語](README.ja.md)

# MikuMikuToon

> 100% 开源免费的 Blender 三渲二卡渲插件（`GPL-3.0-or-later`）—— 一键原神经典赛璐珞 · 9角度面部 SDF 烘焙与导出 · 终末地 1:1 独立工业渲染 · EEVEE & Cycles 1:1 对齐

**完全开源、零闭源限制**：全部代码、节点图与算法均为独立原创 Python 实现，**不含任何第三方插件资产、不含防改损毁代码、不含隐形盲水印、不含遥测或强制联网锁版**，欢迎自由学习、修改、二次开发与提交 PR。

- 使用手册：[`MANUAL.md`](MANUAL.md)（[EN](MANUAL.en.md) ｜ [日本語](MANUAL.ja.md)）
- 完整更新记录：[`CHANGELOG.md`](CHANGELOG.md) ｜ 最新版说明：[`RELEASE-5.0.5.md`](RELEASE-5.0.5.md)
- 参与贡献：[`CONTRIBUTING.md`](CONTRIBUTING.md) ｜ 模型使用规范：[`MMD-NOTICE.md`](MMD-NOTICE.md)
- 开源协议：[`LICENSE`](LICENSE)（标准 GNU GPL v3）

---

## 快速安装

支持 **Blender 4.5 LTS – 5.3**（EEVEE Next 与 Cycles 双引擎）。

### 方式一：Blender 扩展平台在线安装（推荐）
1. 打开 Blender：`编辑 → 偏好设置 → 获取扩展`
2. 搜索 **`MikuMikuToon`** 并点击安装
3. 选中导入好的模型 → 3D 视图按 `N` → 切换到 **`MMT`** 标签页 → 点击 **一键卡渲**

### 方式二：离线包安装
- 下载 GitHub Releases 中的 `MikuMikuToon-5.0.5.zip`（传统包）或 `miku_miku_toon-5.0.5.zip`（扩展包）
- 传统包：`编辑 → 偏好设置 → 插件 → 右上角下拉菜单 → 从磁盘安装`
- 扩展包：直接把 zip 拖入 Blender 窗口即可安装

> 导入 MMD 模型（`.pmx`）可搭配开源扩展 [mmd_tools](https://extensions.blender.org/add-ons/mmd-tools/)；本插件不强依赖任何第三方扩展，也可直接对普通网格 / FBX 角色应用卡渲。

---

## 5.0 核心特性

- **经典卡渲重构（原神经典赛璐珞）**：纯平无渐变阴影（默认柔化 `0.0`）+ 高清真实几何自投影（帽檐/下巴/衣领）+ 二阶硬切深褶皱，彻底消除塑料反光与发油感。
- **硬切细节增强**：受光面 1–2px 赛璐珞逆光细边、金属/金饰漫画硬切反光块、**宝石与神之眼真 HDR 发光**（自动触发柔和泛光）。
- **头发天使环升级**：新增实时「天使环高度」微调滑条（`-0.30 ~ +0.30`，宽帽角色友好）与白发/浅发冰晶边。
- **面部 SDF 制作器（Face SDF Studio）**：内置约 1 秒 9 角度高速面部 SDF 烘焙，支持一键导出无损 **16-bit PNG / EXR** 贴图供外部引擎复用，也支持导入自定义外部 SDF 贴图。
- **终末地 1:1 实时复刻管线**：在面板「核心总开关 → 渲染风格」一键无损热切，零外部贴图构建独立 `EF_Shader_*` 工业 PBR+NPR 着色器、面部刘海阴影与专属描边。
- **EEVEE ↔ Cycles 1:1 对齐**：Cycles 卡渲节点组零 `ShaderToRGB` 依赖，全面同步阴影分界、面光 SDF、逆光细边、金属反光、宝石 HDR 发光与曝光系数。
- **眼透、泛光与自动染色描边**：清透刘海眼透、原神/终末地双泛光预设、按材质角色自动配色的可控描边（脸部自动收细为 `0.55×`）。

---

## 仓库目录

| 路径 | 说明 |
|---|---|
| `MikuMikuToon/` | 插件全部源码（22 个纯 Python 模块，无闭源资产或防改脚本） |
| `tools/` | 公开构建与校验工具：`package_mmt_toon.py`（传统包）、`package_mmt_toon_extension.py`（扩展包）、`install_mmt_toon.py`（本地热装）、`audit_mmt_toon.py`、`check_github_docs.py` 等 |
| `LICENSE` | 标准 GNU General Public License v3.0（GPL-3.0-or-later） |
| `CONTRIBUTING.md` | 开源开发、本地调试与 PR 提交流程说明 |

---

## 开源许可与致谢

本项目采用标准 **GNU GPL-3.0-or-later** 协议完全开源：

- ✅ 自由使用、学习、修改与再分发（含个人及商业项目）
- ✅ 自由二开与提交 PR，无任何代码哈希校验限制、无隐形水印、无联网锁版
- ✅ 再分发或修改后的衍生插件需同样以 GPL-3.0-or-later 开源并保留源码版权声明

使用本插件渲染的图片或视频归创作者本人所有，不附加任何强制水印；如果您愿意在作品简介中顺手注明 `渲染：MikuMikuToon - BVan`，将是对开源维护者最大的鼓励！
