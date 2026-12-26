# -*- coding: utf-8 -*-
"""Print bl_info of every MikuMikuToon copy on this machine, next to the patch version.

Run with any Python 3 (no Blender needed).
"""

import os
import re

WORKSPACE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: 源码目录的候选：开发工作区里源码在 ``clean-room/MikuMikuToon``，
#: 上架镜像那种摆法在 ``MikuMikuToon``（跟 check_syntax.py 一个路子）
SOURCE_CANDIDATES = [
    ("workspace", os.path.join(WORKSPACE, "MikuMikuToon")),
    ("clean-room", os.path.join(WORKSPACE, "clean-room", "MikuMikuToon")),
]
SOURCES = [item for item in SOURCE_CANDIDATES
           if os.path.isfile(os.path.join(item[1], "__init__.py"))]


def addon_dirs():
    roaming = os.path.join(os.path.expanduser("~"), "AppData", "Roaming",
                           "Blender Foundation")
    found = []
    for product in sorted(os.listdir(roaming)) if os.path.isdir(roaming) else []:
        versions = os.path.join(roaming, product)
        for version in sorted(os.listdir(versions)):
            candidate = os.path.join(versions, version, "scripts", "addons",
                                     "MikuMikuToon")
            if os.path.isfile(os.path.join(candidate, "__init__.py")):
                found.append(("%s %s" % (product, version), candidate))
    return found


def read(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


def main():
    for name, path in SOURCES + addon_dirs():
        init = os.path.join(path, "__init__.py")
        module = os.path.join(path, "MikuMikuToon_Fix.py")
        text = read(init)
        author = re.search(r'"author":\s*"([^"]*)"', text)
        version = re.search(r'"version":\s*\(([^)]*)\)', text)
        doc_url = '"doc_url"' in text
        description = re.search(r'"description":\s*"([^"]*)"', text)
        patch = "-"
        if os.path.isfile(module):
            found = re.search(r'PATCH_VERSION = "([^"]+)"',
                              read(module))
            patch = found.group(1) if found else "?"
        print("%-18s patch=%-4s version=%-9s author=%-16s doc_url=%-4s"
              % (name, patch,
                 (version.group(1).replace(" ", "") if version else "?"),
                 (author.group(1) if author else "?"),
                 "yes" if doc_url else "no"))
        print("%-18s description: %s"
              % ("", description.group(1) if description else "?"))


main()
