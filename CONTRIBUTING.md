# Contributing to MikuMikuToon / 开源贡献指南

感谢关注并参与 **MikuMikuToon** 开源项目！本项目以纯标准 **GNU GPL-3.0-or-later** 完全开源，欢迎任何 Bug 修复、渲染算法改进、Blender 新版本适配与多语言翻译 PR。

Thank you for your interest in contributing to **MikuMikuToon**! This project is 100% open source under **GNU GPL-3.0-or-later**. Bug fixes, shader improvements, Blender compatibility updates, and translations are all welcome.

---

## 本地开发环境 / Local Setup

1. 克隆仓库 / Clone the repository:
   ```bash
   git clone https://github.com/zhouhanjue/MikuMikuToon.git
   cd MikuMikuToon
   ```

2. 热安装到本机 Blender / Install into local Blender add-ons:
   ```bash
   python -X utf8 tools/install_mmt_toon.py --source MikuMikuToon
   ```

3. 打包与验证 / Build & Validate Packages:
   ```bash
   # 语法检查 / Syntax check
   python -X utf8 tools/check_syntax.py

   # 构建传统 zip 并真机验证 / Build & verify legacy zip
   python -X utf8 tools/package_mmt_toon.py --source MikuMikuToon --verify

   # 构建 Blender Extensions 扩展包并验证 / Build & validate Blender Extension
   python -X utf8 tools/package_mmt_toon_extension.py --source MikuMikuToon --install-test
   ```

---

## 提交规范 / Guidelines

- **保持纯净开源**：插件本体 `MikuMikuToon/` 仅包含原创 Python 代码，不引入闭源/第三方受版权保护的模型、贴图、节点资产，也不引入遥测、水印或防改限制。
- **双版本兼容**：改动着色器、合成器或 UI 时，请确保在 **Blender 4.5 LTS** 与最新 **Blender 5.x**（EEVEE Next 与 Cycles）下均可正常注册与渲染。
- **许可一致**：提交的代码将按本仓库 [`LICENSE`](LICENSE)（`GPL-3.0-or-later`）开源分发。
