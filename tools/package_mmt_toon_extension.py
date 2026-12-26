# -*- coding: utf-8 -*-
"""按 **Blender 扩展平台**（extensions.blender.org）的规范打包纯开源 MikuMikuToon（GPL-3.0-or-later）。

和 ``tools\\package_mmt_toon.py`` 的区别（两个包并存，用途不同）：

| | 传统包（dist-clean\\MikuMikuToon-<版本>.zip） | 扩展包（dist-ext\\miku_miku_toon-<版本>.zip） |
|---|---|---|
| 装法 | Blender：附加组件 → 从磁盘安装 | 拖进 Blender 窗口 / 上传到扩展平台 |
| 顶层 | 一个 ``MikuMikuToon/`` 目录 | **没有外层目录**，文件平铺 |
| 元数据 | ``bl_info``（写在 ``__init__.py`` 里） | ``blender_manifest.toml``（``bl_info`` 保留给老 Blender） |
| 里带什么 | 纯源码（22 个 .py） | 纯源码 + ``blender_manifest.toml`` + ``LICENSE`` |

``LICENSE`` 是平台规范要求的（参考扩展 mmd_tools 也带一份）—— 传统包"只放代码"的
规矩在扩展包里让位给平台规范；仓库根那份 ``LICENSE``（标准 GNU GPL-3.0-or-later 全文）是
唯一出处，这里只是复制一份随包走。

用法::

    python -X utf8 tools\\package_mmt_toon_extension.py                 # 打包 + 校验
    python -X utf8 tools\\package_mmt_toon_extension.py --manifest      # 只打印清单文本
    python -X utf8 tools\\package_mmt_toon_extension.py --check [zip]   # 只校验（默认最新包）
    python -X utf8 tools\\package_mmt_toon_extension.py --install-test  # 再装一遍冒烟
    python -X utf8 tools\\package_mmt_toon_extension.py --source <目录> --out <目录>

打包动作交给 Blender 自己的 ``--command extension build``（规范由它认定），
校验交给 ``--command extension validate``，两个 Blender（4.5 / 5.2）都跑一遍。
"""

import argparse
import glob
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile

WORKSPACE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
#: 扩展包输出目录。和 dist-clean 分开：两个包长得完全不一样，混在一起必然拿错。
DIST_EXT = os.path.join(WORKSPACE, "dist-ext")

SOURCE_CANDIDATES = (
    os.path.join(WORKSPACE, "clean-room", "MikuMikuToon"),
    os.path.join(WORKSPACE, "MikuMikuToon"),
)

#: 扩展标识（平台上唯一，装好后模块名是 ``bl_ext.<仓库>.<id>``）。
EXT_ID = "miku_miku_toon"
EXT_NAME = "MikuMikuToon"
#: 一句话简介（平台上显示在标题下面）。平台限制 **不超过 64 个字符**。
TAGLINE = "Open-source toon shading, Face SDF and Endfield 1:1 for MMD"
#: 维护者。
MAINTAINER = "BVan <BVan@users.noreply.github.com>"
#: 项目主页/开源仓库地址。
WEBSITE = "https://github.com/zhouhanjue/MikuMikuToon"
#: 平台允许的标签（标签不合法 validate 会报错并列出合法值）。
TAGS = ("Material", "Render", "Compositing")
#: 与 github\\MikuMikuToon\\README.md 的要求一致（"需要 Blender 4.5+"）。
#: 扩展系统本身最低 4.2，但本插件只在 4.5 / 5.x 上测过。
BLENDER_MIN = "4.5.0"
#: 纯标准 GNU GPL-3.0-or-later（无任何额外限制条款）。
LICENSE_SPDX = "GPL-3.0-or-later"
COPYRIGHT = ("2025-2026 BVan",)
#: 声明会碰文件系统的理由（读取模型贴图、导入外部 SDF 以及导出烘焙面部 SDF 贴图）。
#: ⚠️ 平台规定：不能以标点结尾。
PERMISSION_FILES = ("Read model textures and export "
                    "baked Face SDF images")

MANIFEST_NAME = "blender_manifest.toml"

MANIFEST_TEMPLATE = '''\
schema_version = "1.0.0"

id = "{id}"
version = "{version}"
name = "{name}"
tagline = "{tagline}"
maintainer = "{maintainer}"
type = "add-on"
{website}tags = [{tags}]
blender_version_min = "{blender_min}"

license = ["SPDX:{license}"]
copyright = [{copyright}]

# Pure open-source add-on: reads model textures and imports/exports Face SDF images only.
[permissions]
files = "{permission_files}"

[build]
paths_exclude_pattern = ["__pycache__/", "*.pyc", "*.pyo", ".git*", "*.blend1"]
'''


def read_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def default_source():
    for candidate in SOURCE_CANDIDATES:
        if os.path.isfile(os.path.join(candidate, "__init__.py")):
            return candidate
    return SOURCE_CANDIDATES[0]


def addon_version(source):
    found = re.search(r'"version"\s*:\s*\(([^)]*)\)', read_text(os.path.join(source, "__init__.py")))
    if not found:
        return None
    parts = [part.strip() for part in found.group(1).split(",") if part.strip()]
    return ".".join(parts)


def manifest_text(version):
    return MANIFEST_TEMPLATE.format(
        id=EXT_ID,
        version=version,
        name=EXT_NAME,
        tagline=TAGLINE,
        maintainer=MAINTAINER,
        website=('website = "%s"\n' % WEBSITE) if WEBSITE else "",
        tags=", ".join('"%s"' % tag for tag in TAGS),
        blender_min=BLENDER_MIN,
        license=LICENSE_SPDX,
        copyright=", ".join('"%s"' % item for item in COPYRIGHT),
        permission_files=PERMISSION_FILES,
    )


def stage(source, version):
    """把纯开源扩展包的内容摊到一个临时目录里。"""
    root = tempfile.mkdtemp(prefix="mmt_ext_stage_")
    names = []
    for name in sorted(os.listdir(source)):
        if name.endswith(".py"):
            shutil.copy2(os.path.join(source, name), os.path.join(root, name))
            names.append(name)

    with open(os.path.join(root, MANIFEST_NAME), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(manifest_text(version))

    license_path = os.path.join(WORKSPACE, "LICENSE")
    if not os.path.isfile(license_path):
        license_path = os.path.join(WORKSPACE, "github", "MikuMikuToon", "LICENSE")
    if os.path.isfile(license_path):
        shutil.copy2(license_path, os.path.join(root, "LICENSE"))
    else:
        print("  !! 仓库根没有 LICENSE —— 扩展包规范要求带许可证，先补上再打包")

    return root, names


def find_blenders():
    """机器上所有 Blender（扩展命令行两个版本都要跑：API 差异是这项目的老坑）。"""
    roots = [os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"),
                          "Blender Foundation"),
             os.environ.get("ProgramFiles", r"C:\Program Files")]
    found = []
    for root in roots:
        if not os.path.isdir(root):
            continue
        for pattern in ("Blender */blender.exe", "XF Blender*/blender.exe"):
            found.extend(glob.glob(os.path.join(root, pattern)))
    seen, unique = set(), []
    for path in sorted(found):
        real = os.path.realpath(path).lower()
        if real not in seen:
            seen.add(real)
            unique.append(path)
    return unique


def run_blender(blender, args, env=None):
    process = subprocess.run([blender] + list(args), capture_output=True, text=True,
                            encoding="utf-8", errors="replace", env=env)
    return process


def build(staging, out_dir, blender):
    os.makedirs(out_dir, exist_ok=True)
    process = run_blender(blender, ["--command", "extension", "build",
                                    "--source-dir", staging,
                                    "--output-dir", out_dir])
    for line in (process.stdout or "").splitlines():
        if line.strip():
            print("    " + line.strip())
    for line in (process.stderr or "").splitlines():
        if line.strip():
            print("    stderr: " + line.strip())
    if process.returncode != 0:
        raise SystemExit("extension build 失败（%s）" % blender)
    return process.stdout or ""


def validate(zip_path, blender):
    process = run_blender(blender, ["--command", "extension", "validate", zip_path])
    text = (process.stdout or "") + (process.stderr or "")
    lines = [line.strip() for line in text.splitlines()
             if line.strip() and "MikuMikuToon" not in line[:20]]
    print("  validate %s → 退出码 %d" % (os.path.basename(blender), process.returncode))
    for line in lines:
        print("    " + line)
    return process.returncode == 0


SMOKE_SCRIPT = r'''
import addon_utils, bpy, sys, traceback

FAIL = []
TARGET = "bl_ext.user_default.__ID__"

def check(name, ok, detail=""):
    print("EXT %s %s%s" % ("ok  " if ok else "FAIL", name,
                           (" ｜ " + detail) if detail else ""))
    if not ok:
        FAIL.append(name)

try:
    found = [module.__name__ for module in addon_utils.modules()
             if getattr(module, "__name__", "").startswith("bl_ext.")]
    check("扩展被 Blender 认出来了", any(name == TARGET for name in found),
          "｜".join(found) or "一个扩展都没有")
    addon_utils.enable(TARGET, default_set=False, persistent=True)
    state = addon_utils.check(TARGET)
    check("扩展能启用", any(state), "check() = %s" % (state,))
    check("面板挂上了（MMT 标签）", hasattr(bpy.types.Scene, "mmt_mode"))
    handlers = [getattr(item, "__name__", "") for item in bpy.app.handlers.render_pre]
    check("渲染前处理器已挂上", any("before_render" in name for name in handlers),
          str(handlers))
except Exception:
    traceback.print_exc()
    check("冒烟脚本跑完", False, "抛异常")
print("EXT_SMOKE failures=%d" % len(FAIL))
sys.exit(1 if FAIL else 0)
'''


def install_test(zip_path, blender, version):
    """在一次性扩展目录里真装一遍 —— 这是"能不能从平台装"的最小复现。"""
    scratch = tempfile.mkdtemp(prefix="mmt_ext_install_")
    extensions = os.path.join(scratch, "extensions")
    config = os.path.join(scratch, "config")
    for folder in (extensions, config):
        os.makedirs(folder, exist_ok=True)
    env = dict(os.environ, BLENDER_USER_EXTENSIONS=extensions, BLENDER_USER_CONFIG=config)

    process = run_blender(blender, ["--command", "extension", "install-file",
                                    "--repo", "user_default", "--enable", zip_path], env=env)
    text = (process.stdout or "") + (process.stderr or "")
    print("  install-file → 退出码 %d" % process.returncode)
    for line in text.splitlines():
        if line.strip():
            print("    " + line.strip())

    script = os.path.join(scratch, "smoke.py")
    with open(script, "w", encoding="utf-8") as handle:
        handle.write(SMOKE_SCRIPT.replace("__ID__", EXT_ID))
    process = run_blender(blender, ["-b", "--factory-startup", "--python", script], env=env)
    ok = False
    for line in (process.stdout or "").splitlines():
        if line.startswith("EXT") or line.startswith("EXT_SMOKE"):
            print("    " + line)
            if line.startswith("EXT_SMOKE failures=0"):
                ok = True
    for line in (process.stderr or "").splitlines():
        if "Error" in line or "Traceback" in line:
            print("    stderr: " + line)
    return ok and process.returncode == 0


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=None, help="插件源码目录（默认 clean-room\\MikuMikuToon）")
    parser.add_argument("--out", default=DIST_EXT, help="扩展包输出目录（默认 dist-ext）")
    parser.add_argument("--manifest", action="store_true", help="只打印 blender_manifest.toml")
    parser.add_argument("--check", action="store_true", help="只校验（不重新打包）")
    parser.add_argument("--zip", default=None, help="--check / --install-test 用的包")
    parser.add_argument("--install-test", action="store_true",
                        help="在每个 Blender 的临时扩展目录里真装一遍并冒烟")
    parser.add_argument("--blender", nargs="*", default=None,
                        help="指定用哪个 Blender（默认机器上全部）")
    args = parser.parse_args()

    source = args.source or default_source()
    version = addon_version(source)
    if version is None:
        raise SystemExit("读不到 __init__.py 里的 bl_info version：%s" % source)

    if args.manifest:
        print(manifest_text(version))
        return 0

    blenders = args.blender or find_blenders()
    if not blenders:
        raise SystemExit("机器上找不到 blender.exe，没法用扩展命令行打包")
    print("EXT 源码        : %s" % source)
    print("EXT 版本        : %s" % version)
    print("EXT 扩展 id     : %s" % EXT_ID)
    print("EXT Blender     : %s" % "、".join(os.path.basename(os.path.dirname(item))
                                             for item in blenders))

    if args.check:
        target = args.zip
        if not target:
            found = sorted(glob.glob(os.path.join(args.out, "%s-*.zip" % EXT_ID)))
            if not found:
                raise SystemExit("--check 没找到包，也没给 --zip")
            target = found[-1]
        print("EXT 检查        : %s" % target)
        size = os.path.getsize(target)
        print("EXT 体积        : %d 字节（%.2f MB）" % (size, size / 1e6))
        print("EXT sha256      : %s" % sha256(target))
        good = all(validate(target, blender) for blender in blenders)
        print("EXT 校验        : %s" % ("通过" if good else "没过"))
        if args.install_test:
            for blender in blenders:
                print("EXT 装机冒烟    : %s" % blender)
                ok = install_test(target, blender, version)
                print("EXT 装机结果    : %s %s"
                      % (os.path.basename(os.path.dirname(blender)), "通过" if ok else "失败"))
                good = good and ok
        return 0 if good else 1

    staging, names = stage(source, version)
    print("EXT 摊平        : %d 个 .py + blender_manifest.toml + LICENSE" % len(names))
    try:
        build(staging, args.out, blenders[0])
    finally:
        shutil.rmtree(staging, ignore_errors=True)

    target = os.path.join(args.out, "%s-%s.zip" % (EXT_ID, version))
    if not os.path.isfile(target):
        found = sorted(glob.glob(os.path.join(args.out, "%s-*.zip" % EXT_ID)))
        if not found:
            raise SystemExit("打包命令没报错，但 %s 里没有包" % args.out)
        target = found[-1]
    size = os.path.getsize(target)
    print("EXT 产出        : %s" % target)
    print("EXT 体积        : %d 字节（%.2f MB）" % (size, size / 1e6))
    print("EXT sha256      : %s" % sha256(target))

    good = all(validate(target, blender) for blender in blenders)
    print("EXT 校验        : %s" % ("通过" if good else "没过"))

    if args.install_test:
        for blender in blenders:
            print("EXT 装机冒烟    : %s" % blender)
            ok = install_test(target, blender, version)
            print("EXT 装机结果    : %s %s" % (os.path.basename(os.path.dirname(blender)),
                                              "通过" if ok else "失败"))
            good = good and ok
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
