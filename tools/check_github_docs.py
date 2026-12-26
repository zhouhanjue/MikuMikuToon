# -*- coding: utf-8 -*-
r"""检查 github 文件夹里的文档：本地链接有没有断、版本号有没有前后不一致。

    python tools\check_github_docs.py            # 报告
    python tools\check_github_docs.py --strict    # 有问题就 exit 1

查三件事：

1. 每个 ``*.md`` 里指向本仓库文件的 Markdown 链接/图片，目标是否存在
2. 语言切换条：三语文档（README / PUBLISH / MMD-NOTICE / RELEASE-x）三份都要在
3. 版本一致性：当前版本（取插件 ``bl_info``）要出现在 README 三语、PUBLISH 三语、
   最新一份 RELEASE、CHANGELOG；而 README / PUBLISH 里**不能**再指向旧版本
"""
import glob
import hashlib
import os
import re
import subprocess
import sys

WORKSPACE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_MONOREPO_GH = os.path.join(WORKSPACE, "github", "MikuMikuToon")
if os.path.isdir(_MONOREPO_GH):
    GITHUB = _MONOREPO_GH
    PLUGIN_INIT = os.path.join(WORKSPACE, "clean-room", "MikuMikuToon", "__init__.py")
    STANDALONE = False
else:
    GITHUB = WORKSPACE
    PLUGIN_INIT = os.path.join(WORKSPACE, "MikuMikuToon", "__init__.py")
    STANDALONE = True
LINK = re.compile(r"\[[^\]]*\]\(([^)]+)\)")

PROBLEMS = []


def sha256(path):
    """内容摘要，**把 CRLF 归一成 LF**。

    仓库里存 LF，`core.autocrlf=true` 会在 checkout 时把工作区文件变成 CRLF；
    镜像副本因此字节不同、内容相同。不归一就会永远误报"镜像旧了"。
    """
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read().replace(b"\r\n", b"\n")).hexdigest()


def note(text):
    PROBLEMS.append(text)
    print("  [FAIL] %s" % text)


def version():
    text = open(PLUGIN_INIT, encoding="utf-8").read()
    found = re.search(r'"version":\s*\((\d+),\s*(\d+),\s*(\d+)\)', text)
    return ".".join(found.groups()) if found else "?"


def check_links():
    print("== 链接 ==")
    for path in sorted(glob.glob(os.path.join(GITHUB, "**", "*.md"), recursive=True)):
        text = open(path, encoding="utf-8").read()
        for target in LINK.findall(text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            clean = target.split("#")[0].strip()
            if not clean:
                continue
            resolved = os.path.normpath(os.path.join(os.path.dirname(path), clean))
            if not os.path.exists(resolved):
                note("%s -> 链接指不到：%s"
                     % (os.path.relpath(path, GITHUB), target))
    print("  链接检查完成")


def check_trilingual():
    print("== 三语成对 ==")
    stems = set()
    for path in glob.glob(os.path.join(GITHUB, "*.md")):
        name = os.path.basename(path)
        for suffix in (".en.md", ".ja.md"):
            if name.endswith(suffix):
                stems.add(name[:-len(suffix)])
                break
    for stem in sorted(stems):
        for suffix in (".md", ".en.md", ".ja.md"):
            if not os.path.isfile(os.path.join(GITHUB, stem + suffix)):
                note("%s 缺 %s" % (stem, suffix))
    print("  找到 %d 组三语文档：%s" % (len(stems), "、".join(sorted(stems))))


def release_tag(version):
    """预发布标签从打包器现读（单一来源），读不到就是正式版。"""
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(
                os.path.abspath(__file__))), "tools",
                "package_mmt_toon.py"), "r", encoding="utf-8") as handle:
            found = re.search(r'^RELEASE_LABEL\s*=\s*"([^"]*)"',
                              handle.read(), re.M)
    except OSError:
        return version
    label = found.group(1) if found else ""
    return "%s-%s" % (version, label) if label else version


def check_versions():
    print("== 版本号 ==")
    current = version()
    if not os.path.isfile(os.path.join(GITHUB,
                                        "RELEASE-%s.md" % current)):
        current = release_tag(current)      # 预发布版：文件名带 -alpha
    print("  插件里的版本：%s" % current)
    must_have = ["README.md", "README.en.md", "README.ja.md",
                 "PUBLISH.md", "PUBLISH.en.md", "PUBLISH.ja.md",
                 "CHANGELOG.md", "RELEASE-%s.md" % current]
    for name in must_have:
        path = os.path.join(GITHUB, name)
        if not os.path.isfile(path):
            note("缺文件：%s" % name)
            continue
        text = open(path, encoding="utf-8").read()
        if current not in text:
            note("%s 里没有当前版本 %s" % (name, current))
    # README / PUBLISH 不该再指向旧版
    stale = re.compile(r"1\.7\.(?:[01])\b")
    for name in ("README.md", "README.en.md", "README.ja.md",
                 "PUBLISH.md", "PUBLISH.en.md", "PUBLISH.ja.md"):
        path = os.path.join(GITHUB, name)
        if not os.path.isfile(path):
            continue
        text = open(path, encoding="utf-8").read()
        for hit in sorted(set(stale.findall(text))):
            where = [line.strip() for line in text.splitlines() if hit in line]
            note("%s 还提到旧版本 %s：%s" % (name, hit, where[0][:70] if where else ""))
    print("  版本检查完成")


def check_tools():
    print("== tools ==")
    src = os.path.join(WORKSPACE, "tools")
    dst = os.path.join(GITHUB, "tools")
    if not os.path.isdir(dst):
        note("github 里没有 tools\\")
        return
    missing = [name for name in ("install_mmt_toon.py", "package_mmt_toon.py",
                                 "audit_mmt_toon.py",
                                 "check_glow_uniform.py")
               if not os.path.isfile(os.path.join(dst, name))]
    if missing:
        note("github\\tools 里缺：%s" % "、".join(missing))
    for name in sorted(os.listdir(dst)):
        if name.endswith(".py") and not os.path.isfile(os.path.join(src, name)):
            note("github\\tools\\%s 在 tools\\ 里已经没有对应（旧脚本？）" % name)
    print("  tools 里 %d 个脚本" % len([n for n in os.listdir(dst) if n.endswith(".py")]))


def check_tracked():
    """git 里跟踪着的文件不能在磁盘上少掉（**整个仓库**，不只 github 目录）。

    为什么加这条（2026-09-20）：工作区里已经**两次**出现"跟踪着的文件被悄悄删掉、
    检查还全绿"的情况 —— 先是 `github\\MikuMikuToon` 下的 15 个旧版发布说明
    （RELEASE-1.5.0/1.6.0/1.7.0/1.7.1/1.7.2 三语），后是 `festivity_genshin_addon\\`
    下的 11 个文件（含几个 .blend）。两次都不是我们删的，原因还没定位到。
    这条检查至少能立刻发现：**报出来 + 提示用 git checkout 还原**。
    """
    print("== 文件完整 ==")
    try:
        result = subprocess.run(["git", "ls-files", "-z"],
                                cwd=WORKSPACE, capture_output=True, check=True)
    except Exception as error:
        print("  跳过（git 没跑成：%s）" % error)
        return
    names = [name for name in result.stdout.decode("utf-8", "replace").split("\0")
             if name.strip()]
    missing = [name for name in names
               if not os.path.exists(os.path.join(WORKSPACE, name))]
    if missing:
        note("git 里有、磁盘上没有（被误删？先 `git checkout -- <路径>` 还原）：%s"
             % "、".join(missing[:6]))
        if len(missing) > 6:
            note("…… 一共缺 %d 个：%s" % (len(missing), "、".join(missing[6:16])))
    print("  跟踪文件 %d 个，缺 %d 个" % (len(names), len(missing)))


def check_mirror():
    """GitHub 里那份插件源码必须跟 `clean-room\\MikuMikuToon` **逐字节一致**（独立克隆仓库时只检纯开源纯净度）。"""
    print("== 镜像同步 ==")
    if STANDALONE:
        mirror = os.path.join(GITHUB, "MikuMikuToon")
        bad = []
        for fn in ("mmt_integrity.py", "mmt_damage.py", "mmt_watermark.py", "mmt_update.py"):
            if os.path.exists(os.path.join(mirror, fn)):
                bad.append("存在非纯开源模块 %s" % fn)
        py_files = [n for n in os.listdir(mirror) if n.endswith(".py")]
        if bad:
            note("源码目录检查失败：%s" % "、".join(bad))
        print("  独立仓库模式：%d 个 .py 模块，%s" % (len(py_files), "全部纯净" if not bad else "%d 个问题" % len(bad)))
        return
    source = os.path.join(WORKSPACE, "clean-room", "MikuMikuToon")
    mirror = os.path.join(GITHUB, "MikuMikuToon")
    # 插件源码里只有代码与卡渲资产 —— 文档与 LICENSE 都不跟着插件走。
    # ⚠️ 清单**从源码目录现读**：以前这里写死过一份，新增模块（mmt_outline / mmt_detail）
    # 没加进来，于是"镜像缺文件"永远查不出来（2026-09-26 踩到）。
    # 插件镜像里也不许有节点组资产以外的杂物；2026-09-26 起连资产也没有了（已删）
    files = tuple(sorted(name for name in os.listdir(source) if name.endswith(".py")))
    bad = []
    for relative in files:
        a = os.path.join(source, relative.replace("/", os.sep))
        b = os.path.join(mirror, relative.replace("/", os.sep))
        if not os.path.isfile(a):
            bad.append("源里没有 %s" % relative)
        elif not os.path.isfile(b):
            bad.append("镜像缺 %s" % relative)
        elif sha256(a) != sha256(b):
            bad.append("镜像旧了 %s" % relative)
    # 镜像里也不许残留文档（作者要求：插件目录只放代码）
    for root, _dirs, names in os.walk(mirror):
        for name in names:
            if name.lower().endswith((".md", ".txt", ".rst")) or name.lower() == "license":
                bad.append("镜像里还有文档 %s"
                           % os.path.relpath(os.path.join(root, name), mirror))
    if bad:
        note("插件镜像不一致：%s（跑 _scratch\\sync_github.py 同步）" % "、".join(bad[:5]))
    print("  插件镜像 %d 个文件，%s"
          % (len(files), "全部一致" if not bad else "%d 个有问题" % len(bad)))

    # tools 只放"公开工具集"（打包/装机/审计/验收）——其余是本机调试料
    PUBLIC_TOOLS = ("package_mmt_toon.py", "package_mmt_toon_extension.py",
                    "install_mmt_toon.py", "audit_mmt_toon.py",
                    "check_github_docs.py", "check_compat_batch.py",
                    "check_addon_metadata.py", "check_glow_uniform.py",
                    "check_syntax.py")
    tools_bad = []
    src_tools = os.path.join(WORKSPACE, "tools")
    dst_tools = os.path.join(GITHUB, "tools")   # 在 github\BV-Toon\tools，不在插件镜像里
    for name in PUBLIC_TOOLS:
        a = os.path.join(src_tools, name)
        b = os.path.join(dst_tools, name)
        if not os.path.isfile(a):
            tools_bad.append("源里没有 %s" % name)
        elif not os.path.isfile(b):
            tools_bad.append("缺 %s" % name)
        elif sha256(a) != sha256(b):
            tools_bad.append("旧了 %s" % name)
    if os.path.isdir(dst_tools):
        for name in sorted(os.listdir(dst_tools)):
            if name.endswith(".py") and name not in PUBLIC_TOOLS:
                tools_bad.append("多出 %s（不该上架）" % name)
    if tools_bad:
        note("tools 镜像不一致：%s（跑 _scratch\\sync_github.py 同步）"
             % "、".join(tools_bad[:5]))
    print("  tools 镜像 %d 个公开脚本，%s"
          % (len(PUBLIC_TOOLS), "一致" if not tools_bad else "%d 个有问题" % len(tools_bad)))


def main():
    print("检查 %s" % GITHUB)
    check_links()
    check_trilingual()
    check_versions()
    check_tools()
    check_tracked()
    check_mirror()
    print("=" * 60)
    print("CHECK_GITHUB problems=%d" % len(PROBLEMS))
    if PROBLEMS and "--strict" in sys.argv:
        sys.exit(1)


main()
