# -*- coding: utf-8 -*-
"""Compile every addon source file, without importing Blender.

Cheap first gate.  A syntax error anywhere in the package makes the whole
add-on fail to register, and the traceback Blender prints for that is easy to
miss among mmd_tools' logging.

    python tools/check_syntax.py
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: 插件源码在仓库里的两种摆法：github 镜像里是 ``<仓库>/MikuMikuToon``，
#: 开发工作区里是 ``<工作区>/clean-room/MikuMikuToon``。同一份脚本两边都要能跑
#: （镜像那两个目录是靠 `check_github_docs` 逐字节比对的）。
CANDIDATES = ("MikuMikuToon", os.path.join("clean-room", "MikuMikuToon"))


def find_root():
    for name in CANDIDATES:
        path = os.path.join(ROOT, name)
        if os.path.isdir(path):
            return path
    return None


def main():
    source = find_root()
    if source is None:
        print("SYNTAX  找不到插件源码目录（找过 %s）"
              % "、".join(os.path.join(ROOT, name) for name in CANDIDATES))
        return 1
    bad = []
    count = 0
    for name in sorted(os.listdir(source)):
        if not name.endswith(".py"):
            continue
        path = os.path.join(source, name)
        count += 1
        try:
            with open(path, encoding="utf-8") as fh:
                compile(fh.read(), path, "exec")
        except Exception as exc:
            bad.append((name, exc))
    for name, exc in bad:
        print("SYNTAX  %-18s %s" % (name, exc))
    print("SYNTAX_SUMMARY root=%s files=%d bad=%d" % (source, count, len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
