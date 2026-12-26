# -*- coding: utf-8 -*-
"""把 clean-room 的纯开源 MikuMikuToon 打成 Blender 能直接「从磁盘安装」的 zip（GPL-3.0-or-later）。

    python tools/package_mmt_toon.py                      # -> dist-clean/MikuMikuToon-<版本>.zip
    python tools/package_mmt_toon.py --verify             # 顺便在每个 Blender 里真装一遍验证
    python tools/package_mmt_toon.py --check              # 只检查已经打好的 zip
    python tools/package_mmt_toon.py --tag 5.0.5          # 显式指定 tag（与 bl_info 不一致会拒绝）

打包检查：
* 全部顶层 `.py` 能通过 `ast.parse`
* 不包含任何防改损毁、本机 ID 盲水印或远程锁版模块（纯开源保证）
* zip 内不含文档 / `.pyc` / 临时文件
* `bl_info` 版本 == tag（== zip 名里的版本），且两次打包 SHA-256 完全可复现
"""

import argparse
import ast
import glob
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

WORKSPACE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(WORKSPACE, "dist-clean")
FOLDER = "MikuMikuToon"

SOURCE_CANDIDATES = (
    os.path.join(WORKSPACE, "clean-room", "MikuMikuToon"),
    os.path.join(WORKSPACE, "MikuMikuToon"),
)

DOCS_CANDIDATES = (
    os.path.join(WORKSPACE, "github", "MikuMikuToon"),
    WORKSPACE,
)

SKIP_DIRS = {"__pycache__", ".git", ".svn", ".idea", ".vscode"}
SKIP_SUFFIX = (".pyc", ".pyo", ".mikumikutoonorig", ".blend1", ".blend2", ".orig", ".bak")
SKIP_NAMES = {"Thumbs.db", "desktop.ini", ".DS_Store", "LICENSE"}
DOC_SUFFIX = (".md", ".markdown", ".txt", ".rst", ".html", ".pdf", ".doc", ".docx")
FORBIDDEN_DRM_FILES = ("mmt_integrity.py", "mmt_damage.py", "mmt_watermark.py", "mmt_update.py")
HARDCODED_VERSION = re.compile(r"MikuMikuToon\s+\d+\.\d+\.\d+")
RELEASE_LABEL = ""


def required(source):
    try:
        return sorted(name for name in os.listdir(source) if name.endswith(".py"))
    except OSError:
        return []


def default_source():
    for candidate in SOURCE_CANDIDATES:
        if os.path.isfile(os.path.join(candidate, "__init__.py")):
            return candidate
    return SOURCE_CANDIDATES[0]


def docs_dir():
    for candidate in DOCS_CANDIDATES:
        if os.path.isfile(os.path.join(candidate, "CHANGELOG.md")):
            return candidate
    return None


def read_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def addon_version(source):
    text = read_text(os.path.join(source, "__init__.py"))
    found = re.search(r'"version"\s*:\s*\(([^)]*)\)', text)
    if not found:
        return None
    parts = [part.strip() for part in found.group(1).split(",") if part.strip()]
    return ".".join(parts)


def check_no_watermark(source):
    text = read_text(os.path.join(source, "__init__.py"))
    return [name for name in ("DEFAULT_CREDIT", "apply_watermark_style",
                              "force_watermark", "mount_watermark_handler",
                              "mmt_credit_text", "apply_credit_stamp",
                              "arm_credit_stamp", "_watermark_apply")
            if re.search(r"^\s*(?:def\s+)?%s\b" % name, text, re.M)]


def release_tag(version):
    return "%s-%s" % (version, RELEASE_LABEL) if RELEASE_LABEL else version


def check_source(source, tag):
    problems = []
    if not os.path.isfile(os.path.join(source, "__init__.py")):
        return ["源码目录不像 MikuMikuToon：%s（用 --source 指路）" % source]

    for relative in required(source):
        if not os.path.isfile(os.path.join(source, relative.replace("/", os.sep))):
            problems.append("缺文件 %s" % relative)

    for forbidden in FORBIDDEN_DRM_FILES:
        if os.path.exists(os.path.join(source, forbidden)):
            problems.append("纯开源包不许包含防改/盲水印/锁版模块：%s" % forbidden)

    for name in sorted(os.listdir(source)):
        if not name.endswith(".py"):
            continue
        path = os.path.join(source, name)
        try:
            ast.parse(read_text(path), path)
        except SyntaxError as error:
            problems.append("%s 语法错误：%s" % (name, error))

    version = addon_version(source)
    if version is None:
        problems.append("__init__.py 里读不到 bl_info version")
    elif version != tag and release_tag(version) != tag:
        problems.append("版本对不上：bl_info=%s，tag/zip 名=%s" % (version, tag))

    init = os.path.join(source, "__init__.py")
    if os.path.isfile(init):
        text = read_text(init)
        found = HARDCODED_VERSION.search(text)
        if found:
            problems.append("插件里又出现硬编码版本号 %r；版本只写 bl_info 一处" % found.group(0))
        leftovers = check_no_watermark(source)
        if leftovers:
            problems.append("强烧署名/盲水印功能已彻底移除，源码里却还有 %s" % "、".join(leftovers))

    for name in sorted(os.listdir(source)):
        if name.lower() == "license" or name.lower().endswith(DOC_SUFFIX):
            problems.append("插件目录里有文档 %s —— 包与源码目录只放代码，文档放仓库根目录" % name)
        if name.endswith((".pyc", ".pyo")):
            problems.append("插件目录里有残留的字节码 %s（删掉再打包）" % name)

    docs = docs_dir()
    if docs:
        for suffix in ("", ".en", ".ja"):
            name = "RELEASE-%s%s.md" % (tag, suffix)
            if not os.path.isfile(os.path.join(docs, name)):
                problems.append("仓库文档里没有 %s（三语版本说明要齐）" % name)
    else:
        print("  note: 没找到仓库文档目录，跳过发布说明检查")

    root_license = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(source)), "..", "LICENSE"))
    if not os.path.isfile(root_license):
        root_license = os.path.join(WORKSPACE, "github", "MikuMikuToon", "LICENSE")
    if not os.path.isfile(root_license):
        problems.append("仓库根找不到 LICENSE（标准 GPL-3.0-or-later 许可）")
    return problems


def iter_files(source):
    for root, dirs, files in os.walk(source):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            if name in SKIP_NAMES or name.endswith(SKIP_SUFFIX):
                continue
            if name.lower().endswith(DOC_SUFFIX):
                continue
            full = os.path.join(root, name)
            relative = os.path.relpath(full, source).replace("\\", "/")
            yield full, relative


def zip_stamp():
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch:
        try:
            return time.gmtime(int(epoch))[:6]
        except (TypeError, ValueError):
            pass
    return (1980, 1, 1, 0, 0, 0)


def _write(archive, member, path):
    info = zipfile.ZipInfo(member, date_time=zip_stamp())
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    with open(path, "rb") as handle:
        archive.writestr(info, handle.read())


def build(source=None, out_dir=DIST, tag=None, quiet=False):
    source = source or default_source()
    tag = tag or release_tag(addon_version(source) or "unknown")
    problems = check_source(source, tag)
    if problems:
        if not quiet:
            for problem in problems:
                print("  REFUSING: %s" % problem)
        return None, tag, problems

    version = addon_version(source)
    os.makedirs(out_dir, exist_ok=True)
    target = os.path.join(out_dir, "%s-%s.zip" % (FOLDER, tag))
    files = list(iter_files(source))

    staged = target + ".part"
    with zipfile.ZipFile(staged, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for full, relative in files:
            _write(archive, "%s/%s" % (FOLDER, relative), full)
    try:
        os.replace(staged, target)
    except OSError as error:
        fallback = os.path.join(out_dir, "%s-%s.new.zip" % (FOLDER, tag))
        try:
            os.replace(staged, fallback)
        except OSError:
            try:
                os.remove(staged)
            except OSError:
                pass
            raise SystemExit("打包失败：%s（也换不到备用名）" % error)
        print("!! 换不上去：%s 正被别的程序占用，已放到备用名 %s" % (target, fallback))
        target = fallback

    if not quiet:
        print("built %s" % target)
        print("  bl_info version : %s" % version)
        print("  top level folder: %s/  （Blender 就是拿这个目录名当模块名）" % FOLDER)
        print("  %d pure open-source .py files, %.2f MB packed"
              % (len(files), os.path.getsize(target) / 1e6))
    return target, tag, []


def check_zip(path, source=None):
    source = source or default_source()
    problems = []
    if not os.path.isfile(path):
        return ["没有这个文件：%s" % path]
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        tops = {name.split("/", 1)[0] for name in names}
        if tops != {FOLDER}:
            problems.append("顶层必须只有一个目录 %r，实际是 %s" % (FOLDER, sorted(tops)))
        for name in names:
            base = name.rstrip("/").split("/")[-1]
            if base in SKIP_NAMES or base.endswith(SKIP_SUFFIX) or "__pycache__" in name:
                problems.append("zip 里有垃圾文件：%s" % name)
            if base in FORBIDDEN_DRM_FILES or base == "integrity.json":
                problems.append("纯开源 zip 里不该有防改/盲水印/锁版文件：%s" % name)
            if base.lower().endswith(DOC_SUFFIX) or base.lower() == "license":
                problems.append("zip 里有文档：%s —— 传统包只许有代码" % name)
        for relative in required(source):
            member = "%s/%s" % (FOLDER, relative)
            if member not in names:
                problems.append("zip 里缺 %s" % relative)
        corrupt = archive.testzip()
        if corrupt:
            problems.append("压缩包损坏：%s" % corrupt)
    return problems


VERIFY_SCRIPT = r'''
import os, sys
import bpy

zip_path = sys.argv[sys.argv.index("--") + 1]
EXPECT_VERSION = "__VERSION__"

print("INSTALL_START", bpy.app.version_string, os.path.basename(zip_path))
print("INSTALL addon_install ->", bpy.ops.preferences.addon_install(filepath=zip_path, overwrite=True))
print("INSTALL addon_enable  ->", bpy.ops.preferences.addon_enable(module="MikuMikuToon"))
module = sys.modules.get("MikuMikuToon")
addon_dir = os.path.dirname(getattr(module, "__file__", "") or "")
print("INSTALL module:", addon_dir)

FAIL = []


def chk(name, ok, detail=""):
    print("INSTALL [%s] %s%s" % ("ok  " if ok else "FAIL", name, ("  (%s)" % detail) if detail else ""))
    if not ok:
        FAIL.append(name)


version = ".".join(str(p) for p in module.bl_info["version"])
chk("版本 = %s" % EXPECT_VERSION, version == EXPECT_VERSION, version)
for mod_name in ("mmt_integrity", "mmt_damage", "mmt_watermark", "mmt_update"):
    chk("无防改/盲水印/锁版模块 %s" % mod_name, not os.path.exists(os.path.join(addon_dir, mod_name + ".py")))


class Recorder:
    def __init__(self):
        object.__setattr__(self, "labels", [])
        object.__setattr__(self, "ops", [])
        object.__setattr__(self, "props", [])
        object.__setattr__(self, "alert", False)

    def __setattr__(self, name, value):
        if name == "alert" and value:
            object.__setattr__(self, "alert", True)
        else:
            object.__setattr__(self, name, value)

    def box(self, **kw): return self
    def row(self, **kw): return self
    def column(self, **kw): return self
    def label(self, **kw): self.labels.append(kw.get("text", "")); return None
    def prop(self, data, name, **kw): self.props.append(name); return None
    def operator(self, idname, **kw): self.ops.append(idname); return type("Op", (), {})()


rec = Recorder()
module.MIKUMIKUTOON_PT_panel.draw(type("Panel", (), {"layout": rec})(), bpy.context)
chk("主面板能正常绘制且无告警", (not rec.alert) and "mikumikutoon.start_all" in rec.ops, "ops=%d" % len(rec.ops))
rec_o = Recorder()
module.MIKUMIKUTOON_PT_others.draw(type("Panel", (), {"layout": rec_o})(), bpy.context)
chk("其它面板能正常绘制且无锁版告警", not rec_o.alert)

sc = bpy.context.scene
sc.render.stamp_note_text = module.LEGACY_CREDIT
sc.render.use_stamp_note = True
sc.render.use_stamp = True
module.before_render(sc)
chk("渲染前自动清理老版本遗留署名且不强烧新水印",
    sc.render.stamp_note_text == "" and sc.render.use_stamp is False,
    "use_stamp=%s note=%r" % (sc.render.use_stamp, sc.render.stamp_note_text))

print("INSTALL_SUMMARY failures=%d" % len(FAIL))
for item in FAIL:
    print("INSTALL_FAIL", item)
print("INSTALL_END")
sys.exit(1 if FAIL else 0)
'''


def find_blenders():
    roots = [os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Blender Foundation"),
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


def verify(zip_path, blender, source):
    scratch = tempfile.mkdtemp(prefix="mikumikutoon_pkg_")
    script = os.path.join(scratch, "verify_zip.py")
    with open(script, "w", encoding="utf-8") as handle:
        handle.write(VERIFY_SCRIPT.replace("__VERSION__", addon_version(source) or ""))
    env = dict(os.environ,
               BLENDER_USER_CONFIG=os.path.join(scratch, "config"),
               BLENDER_USER_SCRIPTS=os.path.join(scratch, "scripts"),
               BLENDER_USER_EXTENSIONS=os.path.join(scratch, "extensions"))
    for folder in ("config", "scripts", "extensions"):
        os.makedirs(os.path.join(scratch, folder), exist_ok=True)
    print("  verifying with %s（一次性配置）" % blender)
    process = subprocess.run([blender, "-b", "--factory-startup",
                              "--python", script, "--", zip_path],
                             env=env, capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
    for line in (process.stdout or "").splitlines():
        if line.startswith("INSTALL"):
            print("    " + line)
    for line in (process.stderr or "").splitlines():
        if "Error" in line or "Traceback" in line:
            print("    stderr:", line)
    shutil.rmtree(scratch, ignore_errors=True)
    if process.returncode != 0:
        tail = "\n".join((process.stdout or "").splitlines()[-6:])
        print("    verify FAILED (%s)\n%s" % (blender, tail))
    return process.returncode == 0


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=None, help="插件源码目录（默认 clean-room\\MikuMikuToon）")
    parser.add_argument("--out", default=DIST)
    parser.add_argument("--tag", default=None, help="版本 tag，默认取 bl_info；与 bl_info 不一致会拒绝")
    parser.add_argument("--check", action="store_true", help="只检查已打好的 zip")
    parser.add_argument("--zip", default=None, help="--check 要检查的 zip")
    parser.add_argument("--verify", action="store_true", help="在每个 Blender 里真装一遍验证")
    parser.add_argument("--blender", default=None, help="只用一个 Blender 验证（默认全都用）")
    args = parser.parse_args()

    source = args.source or default_source()
    print("source:", source)

    if args.check:
        candidates = [args.zip] if args.zip else sorted(glob.glob(os.path.join(args.out, "*.zip")), key=os.path.getmtime)
        if not candidates:
            print("no zip in %s" % args.out)
            return 1
        path = candidates[-1]
        print("checking %s" % path)
        problems = check_zip(path, source)
        for problem in problems:
            print("  BAD:", problem)
        print("check: %s" % ("ok" if not problems else "%d 个问题" % len(problems)))
        return 1 if problems else 0

    zip_path, tag, problems = build(source, args.out, args.tag)
    if zip_path is None:
        return 1
    problems = check_zip(zip_path, source)
    for problem in problems:
        print("  BAD:", problem)
    if problems:
        return 1

    with open(zip_path, "rb") as handle:
        digest = hashlib.sha256(handle.read()).hexdigest()
    print("  sha256          : %s" % digest)
    print("  安装            : Blender > 编辑 > 偏好设置 > 附加组件 > 右上角 v > 从磁盘安装")

    with tempfile.TemporaryDirectory(prefix="mikumikutoon_repro_") as scratch:
        again, _again_tag, _again_problems = build(source, scratch, tag, quiet=True)
        if again is None:
            print("  REFUSING: 复现性自检时第二次打包失败")
            return 1
        with open(again, "rb") as handle:
            second = hashlib.sha256(handle.read()).hexdigest()
    if second != digest:
        print("  REFUSING: 同样的源码打出了不同的 zip（%s != %s）" % (digest[:12], second[:12]))
        return 1
    print("  可复现          : 两次打包 sha 一致 ok")

    if not args.verify:
        return 0
    blenders = [args.blender] if args.blender else find_blenders()
    if not blenders:
        print("  没找到 Blender，跳过真装验证")
        return 0
    failed = [path for path in blenders if not verify(zip_path, path, source)]
    if failed:
        print("install test FAILED: %s" % failed)
        return 1
    print("  真装验证通过：%d 个 Blender" % len(blenders))
    return 0


if __name__ == "__main__":
    sys.exit(main())
