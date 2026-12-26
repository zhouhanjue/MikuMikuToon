# -*- coding: utf-8 -*-
"""把 clean-room 的纯开源 MikuMikuToon 装进本机每个 Blender（幂等）。

    python tools/install_mmt_toon.py                 # 装进找到的每个 MikuMikuToon 副本
    python tools/install_mmt_toon.py --check         # 只报告会改什么，不写盘
    python tools/install_mmt_toon.py --target <dir>  # 只装一个指定目录（不存在就建）
    python tools/install_mmt_toon.py --selftest      # 在临时目录里证明这个脚本本身可信

用任意 Python 3 跑，不需要 Blender。

装的时候做两件事：
1. 把 ``clean-room\\MikuMikuToon`` 的文件同步过去（内容相同就不动，保持幂等）
2. 删掉目标目录里多出来的旧版残留文件（如已移除的旧模块或历史清单文件）
"""

import argparse
import ast
import importlib.util
import os
import re
import shutil
import sys

WORKSPACE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SOURCE_CANDIDATES = (
    os.path.join(WORKSPACE, "clean-room", "MikuMikuToon"),
    os.path.join(WORKSPACE, "MikuMikuToon"),
)

SKIP_DIRS = {"__pycache__", ".git", ".svn", ".idea", ".vscode"}
SKIP_SUFFIX = (".pyc", ".pyo", ".mikumikutoonorig", ".blend1", ".blend2", ".orig", ".bak")
SKIP_NAMES = {"Thumbs.db", "desktop.ini", ".DS_Store"}

#: 目标目录里不该留的顶层文件（旧版本换模块名时留下的）
STALE_CHECK_SUFFIX = ".py"


def default_source():
    for candidate in SOURCE_CANDIDATES:
        if os.path.isfile(os.path.join(candidate, "__init__.py")):
            return candidate
    return SOURCE_CANDIDATES[0]


def payload(source):
    """要同步的文件：{相对路径: 绝对路径}。"""
    files = {}
    for root, dirs, names in os.walk(source):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(names):
            if name in SKIP_NAMES or name.endswith(SKIP_SUFFIX):
                continue
            full = os.path.join(root, name)
            relative = os.path.relpath(full, source).replace("\\", "/")
            files[relative] = full
    return files


#: 这个插件在改名之前叫 BV-Toon。改名的同时换了目录名、模块前缀（bv_* → mmt_*）、
#: 操作符前缀与场景属性前缀，所以旧副本**不会**被覆盖，只会和新副本并存 ——
#: 用户会在偏好设置里看到两个插件、侧栏出现两个面板。装新版的顺手把旧的删掉。
def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def addon_version(root):
    """从某个副本的 __init__.py 读出 bl_info 版本。"""
    init = os.path.join(root, "__init__.py")
    if not os.path.isfile(init):
        return None
    with open(init, "r", encoding="utf-8") as handle:
        found = re.search(r'"version"\s*:\s*\(([^)]*)\)', handle.read())
    if not found:
        return None
    parts = [part.strip() for part in found.group(1).split(",") if part.strip()]
    return ".".join(parts)


LEGACY_ADDON_NAMES = ("BV-Toon",)


def addon_dirs():
    """本机每个 Blender 配置里的 MikuMikuToon 副本。"""
    roaming = os.path.join(os.path.expanduser("~"), "AppData", "Roaming",
                           "Blender Foundation")
    found = []
    if not os.path.isdir(roaming):
        return found
    for product in sorted(os.listdir(roaming)):
        versions = os.path.join(roaming, product)
        if not os.path.isdir(versions):
            continue
        for version in sorted(os.listdir(versions)):
            candidate = os.path.join(versions, version, "scripts", "addons", "MikuMikuToon")
            if os.path.isfile(os.path.join(candidate, "__init__.py")):
                found.append(candidate)
    return found


def legacy_dirs():
    """旧的 BV-Toon 副本（改名前的安装残留）。返回 [(目录, 它属于哪个 Blender)]。"""
    roaming = os.path.join(os.path.expanduser("~"), "AppData", "Roaming",
                           "Blender Foundation")
    found = []
    if not os.path.isdir(roaming):
        return found
    for product in sorted(os.listdir(roaming)):
        versions = os.path.join(roaming, product)
        if not os.path.isdir(versions):
            continue
        for version in sorted(os.listdir(versions)):
            addons = os.path.join(versions, version, "scripts", "addons")
            for name in LEGACY_ADDON_NAMES:
                candidate = os.path.join(addons, name)
                if os.path.isfile(os.path.join(candidate, "__init__.py")):
                    found.append((candidate, "%s %s" % (product, version)))
    return found


def remove_legacy():
    """删掉旧的 BV-Toon 副本。返回删掉的目录列表。"""
    removed = []
    for path, owner in legacy_dirs():
        try:
            shutil.rmtree(path)
            removed.append(path)
            print("  removed  旧副本 %s（%s）" % (path, owner))
        except OSError as error:
            print("  [!] 删不掉旧副本 %s：%s" % (path, error))
    return removed


def install_targets():
    """要往哪些目录装：已有的 MikuMikuToon 副本 + 旧 BV-Toon 副本所在的同级目录。

    改名之后第一次装时，机器上**一个 MikuMikuToon 副本都没有**（只有旧的 BV-Toon），
    所以要拿旧副本的同级路径当目标，否则会报"没找到副本"。
    """
    targets = list(addon_dirs())
    for path, _owner in legacy_dirs():
        sibling = os.path.join(os.path.dirname(path), "MikuMikuToon")
        if sibling not in targets:
            targets.append(sibling)
    return targets


#: 目标目录里不该留的文件/目录（旧版本换模块名、旧版本多带的资产留下的）
SKIP_TARGET_NAMES = {"__pycache__", ".git", ".svn"}
SKIP_TARGET_SUFFIX = (".pyc", ".pyo", ".blend1", ".blend2", ".orig", ".bak",
                      ".mikumikutoonorig")
#: 清单自己由安装脚本现算，不算"残留"
MANIFEST_REL = "MikuMikuToonData/integrity.json"


def stale_top_level(target, files):
    """目标目录里多出来的顶层 .py（不在这次要装的清单里）。"""
    if not os.path.isdir(target):
        return []
    known = set(files)
    found = []
    for name in sorted(os.listdir(target)):
        path = os.path.join(target, name)
        if name.endswith(STALE_CHECK_SUFFIX) and os.path.isfile(path) \
                and name not in known:
            found.append(name)
    return found


def stale_assets(target, files):
    """目标目录里多出来的旧版残留文件（如历史 MikuMikuToonData/integrity.json 或已移除模块）。"""
    if not os.path.isdir(target):
        return []
    known = {name.replace("/", os.sep) for name in files}
    found = []
    for base, dirs, names in os.walk(target):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_TARGET_NAMES)
        for name in sorted(names):
            if name.endswith(SKIP_TARGET_SUFFIX):
                continue
            full = os.path.join(base, name)
            relative = os.path.relpath(full, target)
            if relative in known:
                continue
            found.append(relative)
    return found


def plan(target, source):
    """(要复制的文件, 要删的残留)；不写盘。"""
    files = payload(source)
    todo = []
    for relative in sorted(files):
        dst = os.path.join(target, relative.replace("/", os.sep))
        if not os.path.isfile(dst) or read_bytes(files[relative]) != read_bytes(dst):
            todo.append(relative)
    stale = list(dict.fromkeys(stale_top_level(target, files)
                              + stale_assets(target, files)))
    return todo, stale


def verify_copy(target, source):
    """验证目标目录与源码逐字节一致且无残留。返回 "ok" 或一句原因。"""
    if not os.path.isdir(target):
        return "目标目录不存在"
    todo, stale = plan(target, source)
    if todo or stale:
        return "不同步：todo=%d stale=%d" % (len(todo), len(stale))
    return "ok"


def install(target, source, check=False, quiet=False):
    """把一个副本装成当前 clean-room 版本。返回 (结果, 明细)。"""
    files = payload(source)
    todo, stale = plan(target, source)
    if check:
        return ("would-install" if (todo or stale) else "ok"), (todo, stale)
    os.makedirs(target, exist_ok=True)
    removed = 0
    for name in stale:
        path = os.path.join(target, name)
        if not os.path.isfile(path):
            continue
        os.remove(path)
        removed += 1
        if not quiet:
            print("  removed   %s/%s（旧版本残留）" % (target, name))
    # Clean empty legacy MikuMikuToonData folder if left behind
    legacy_data = os.path.join(target, "MikuMikuToonData")
    if os.path.isdir(legacy_data) and not os.listdir(legacy_data):
        try:
            os.rmdir(legacy_data)
        except OSError:
            pass
    stale = stale[:removed] if removed else stale
    for relative in todo:
        dst = os.path.join(target, relative.replace("/", os.sep))
        folder = os.path.dirname(dst)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder)
        shutil.copy2(files[relative], dst)
    cache = os.path.join(target, "__pycache__")
    if os.path.isdir(cache):
        shutil.rmtree(cache, ignore_errors=True)
    state = verify_copy(target, source)
    if not quiet:
        print("  %-9s %s（复制 %d 个文件，删残留 %d 个，校验=%s）"
              % ("installed" if todo or stale else "ok", target, len(todo),
                 len(stale), state))
    return ("installed" if todo or stale else "ok"), (todo, stale)


def selftest(source):
    """在临时目录里证明这个脚本可信（装 / 幂等 / 删残留 / 字节自证）。"""
    import tempfile
    scratch = tempfile.mkdtemp(prefix="mikumikutoon_install_")
    target = os.path.join(scratch, "MikuMikuToon")
    checks = []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok)))
        print("  [%s] %s%s" % ("ok  " if ok else "FAIL", name,
                               ("  (%s)" % detail) if detail else ""))

    state, (todo, stale) = install(target, source, quiet=True)
    check("第一次装：文件都过去了", state == "installed" and len(todo) >= 10,
          "%d 个" % len(todo))
    check("第一次装：校验通过", verify_copy(target, source) == "ok")
    check("第一次装：__init__.py 能解析",
          ast.parse(open(os.path.join(target, "__init__.py"),
                         encoding="utf-8").read()) is not None)

    state, (todo, stale) = install(target, source, quiet=True)
    check("第二次装：什么都不用改（幂等）", state == "ok" and not todo and not stale,
          "todo=%d stale=%d" % (len(todo), len(stale)))

    state, (todo, stale) = install(target, source, check=True, quiet=True)
    check("--check：对得上就报告 ok", state == "ok" and not todo)

    leftover = os.path.join(target, "mmt_old_module.py")
    with open(leftover, "w", encoding="utf-8") as handle:
        handle.write("# stale module from an older version\n")
    check("残留能被认出来", stale_top_level(target, payload(source)) == ["mmt_old_module.py"])
    install(target, source, quiet=True)
    check("残留被删掉", not os.path.isfile(leftover))
    check("重装后校验通过", verify_copy(target, source) == "ok")

    shutil.rmtree(scratch, ignore_errors=True)
    failures = [name for name, ok in checks if not ok]
    print("selftest: %d/%d" % (len(checks) - len(failures), len(checks)))
    return 1 if failures else 0


def main():
    # Windows 控制台常常是 GBK：打印不进去的字符会抛 UnicodeEncodeError 打断脚本。
    # 宁可打成 ?，也别崩（package_mmt_toon.py 被这个坑过一次）。
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=None,
                        help="插件源码目录（默认 clean-room\\MikuMikuToon）")
    parser.add_argument("--target", action="append", default=[],
                        help="要装的 addon 目录（可重复；不存在就建）")
    parser.add_argument("--check", action="store_true",
                        help="只报告会改什么，不写盘")
    parser.add_argument("--selftest", action="store_true",
                        help="在临时目录里验证这个脚本本身")
    args = parser.parse_args()

    source = args.source or default_source()
    if args.selftest:
        return selftest(source)

    targets = args.target or install_targets()
    print("source :", source)
    if not targets:
        print("没找到 MikuMikuToon 副本；用 --target 指定一个目录")
        return 1
    if not args.check:
        stale = remove_legacy()
        if stale:
            print("  已清掉 %d 个改名前的旧副本（BV-Toon）" % len(stale))
    results = {}
    for target in targets:
        result, _ = install(target, source, check=args.check)
        results[result] = results.get(result, 0) + 1
    # 装完再逐个自证一遍（清单是不是真的描述了装上去的那些字节）
    for target in targets:
        detail = verify_copy(target, source)
        print("  verify    %s -> %s" % (target, detail))
        if not args.check and detail != "ok":
            print("  FAIL      %s 同步校验没通过：%s" % (target, detail))
            return 1
    print("summary:", ", ".join("%s=%d" % item for item in sorted(results.items())))
    if args.check and results.get("would-install"):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
