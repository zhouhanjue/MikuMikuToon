# -*- coding: utf-8 -*-
r"""模型库批量体兼容性：每个模型渲"原生"与"一键卡渲"两张，自动找出坏在哪。

    blender -b --factory-startup --python tools\check_compat_batch.py -- <zip> <模型…>

每张图算：角色像素、平均亮度、近黑像素占比、丢了贴图的材质数；
两张之间算：平均差 / 最大差 / **"原生不黑、卡渲变黑"的像素数**（发黑是最要命的兼容性问题）。

判读方法（2026-09-20 就是用它抓到"纯色材质整体变白"那个 bug 的）：

* **角色像素暴跌** → 有大块面被吃掉 / 变透明；
* **亮度暴涨（≥ +40%）** → 多半是底色丢了 —— 老 PMD 那种"没有底色贴图、颜色全在材质
  diffuse 里"的模型会拿到卡渲组的默认白（经典初音ミク实测整人变白）；
* **变黑像素多** → 材质被弄坏（blend / alpha / 背面剔除 / 描边壳显形）；
* **丢贴图** → 模型包自己缺文件（PMX 指到不存在的文件或指到文件夹），不是插件的问题；
* **亮度小幅上升（+20% 上下）是正常的**：卡渲是全自发光平涂，而 mmd_tools 原生是带
  渐变查表的受光着色，两者本来就不是一个亮度。
"""
import io
import os
import shutil
import sys
import traceback

import bpy
import numpy as np
from mathutils import Vector

argv = [a for a in sys.argv[sys.argv.index("--") + 1:] if a != "--"]  # run_iso 自己会补一个 --
#: 模型也可以写成 ``@清单文件``（一行一个、UTF-8）；中文路径直接写在命令行里
#: 会被 shell 改码（踩过），走清单文件稳。
ZIP = argv[0]
MODELS = []
for _item in argv[1:]:
    if _item.startswith("@"):
        with io.open(_item[1:], encoding="utf-8") as _handle:
            MODELS += [_line.strip() for _line in _handle
                       if _line.strip() and not _line.startswith("#")]
    else:
        MODELS.append(_item)
SIDE = 480
OUT = os.path.abspath("_scratch/batch")
os.makedirs(OUT, exist_ok=True)

real = os.path.join(os.path.expanduser("~"), "AppData", "Roaming", "Blender Foundation")
if os.path.realpath(bpy.utils.user_resource("SCRIPTS") or "").lower().startswith(
        os.path.realpath(real).lower()):
    print("BM_ABORT 落在真实用户配置里")
    sys.exit(2)
for root in (bpy.utils.user_resource("SCRIPTS"), bpy.utils.user_resource("EXTENSIONS")):
    if root:
        shutil.rmtree(os.path.join(root, "addons", "MikuMikuToon"), ignore_errors=True)
        shutil.rmtree(os.path.join(root, "blender_org", "MikuMikuToon"), ignore_errors=True)
# 装法：**解包 zip 到 <scripts>/addons/MikuMikuToon 再 import + register()**。
# 不用 bpy.ops.preferences.addon_install —— 隔离配置（BLENDER_USER_SCRIPTS 指向工作区）
# 下它在 Blender 自己的 samefile() 判断里就抛 FileNotFoundError: ''（2026-09-26 踩到）。
import io as _io
import zipfile as _zipfile
_scripts = bpy.utils.user_resource("SCRIPTS")
_addon_dir = os.path.join(_scripts, "addons", "MikuMikuToon")
os.makedirs(_addon_dir, exist_ok=True)
with _zipfile.ZipFile(ZIP) as _archive:
    for _name in _archive.namelist():
        if not _name.startswith("MikuMikuToon/") or _name.endswith("/"):
            continue
        _target = os.path.join(_addon_dir, _name[len("MikuMikuToon/"):].replace("/", os.sep))
        os.makedirs(os.path.dirname(_target), exist_ok=True)
        with _archive.open(_name) as _src, open(_target, "wb") as _dst:
            shutil.copyfileobj(_src, _dst)
sys.path.insert(0, os.path.dirname(_addon_dir))
import MikuMikuToon                                                   # noqa: E402
MikuMikuToon.register()
print("BM_INSTALLED %s" % MikuMikuToon.__file__)
import addon_utils


def load(path):
    image = bpy.data.images.load(os.path.abspath(path), check_existing=False)
    buffer = np.empty(len(image.pixels), dtype=np.float32)
    image.pixels.foreach_get(buffer)
    width, height = tuple(image.size)
    bpy.data.images.remove(image)
    return buffer.reshape(height, width, 4)[:, :, :3]


def build(model):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for key in ("bl_ext.blender_org.mmd_tools", "mmd_tools"):
        try:
            addon_utils.enable(key, default_set=True, persistent=True)
            break
        except Exception:
            pass
    addon_utils.enable("MikuMikuToon", default_set=True, persistent=True)
    scene = bpy.context.scene
    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            scene.render.engine = engine
            break
        except Exception:
            continue
    scene.render.resolution_x = SIDE
    scene.render.resolution_y = int(SIDE * 1.25)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    world = bpy.data.worlds.new("bm") if not bpy.data.worlds else bpy.data.worlds[0]
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    background.inputs[0].default_value = (0.5, 0.5, 0.5, 1.0)
    background.inputs[1].default_value = 1.0
    try:
        scene.eevee.taa_render_samples = 12
    except Exception:
        pass
    bpy.ops.mmd_tools.import_model(filepath=model, scale=0.08, clean_model=True)
    meshes = [obj for obj in scene.objects
              if obj.type == "MESH" and obj.data is not None
              and getattr(obj, "mmd_type", "NONE") == "NONE"]
    if not meshes:
        return None, None, "没有网格"
    bpy.ops.object.select_all(action='DESELECT')
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    points = [obj.matrix_world @ Vector(corner) for obj in meshes for corner in obj.bound_box]
    high = max(point.z for point in points)
    low = min(point.z for point in points)
    width = max(max(point.x for point in points) - min(point.x for point in points),
                max(point.y for point in points) - min(point.y for point in points))
    centre = Vector(((max(p.x for p in points) + min(p.x for p in points)) / 2,
                     (max(p.y for p in points) + min(p.y for p in points)) / 2,
                     low + (high - low) * 0.88))
    size = max(high - low, width) * 0.42
    cam_data = bpy.data.cameras.new("bm_cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = size
    cam = bpy.data.objects.new("bm_cam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = centre + Vector((0.0, -(high - low) * 2.0 - size, 0.0))
    cam.rotation_euler = (1.5707963, 0.0, 0.0)
    scene.camera = cam
    return scene, meshes, ""


def missing_textures():
    names = []
    for image in bpy.data.images:
        if image.name in ("Render Result", "Viewer Node", "Dummy"):
            continue
        if not image.filepath or image.size[0] == 0:
            names.append(image.name)
    return names


def stats(grey):
    body = grey.mean(axis=2) > 0.02
    if body.any():
        values = grey[body].mean(axis=1)          # 每个角色像素的亮度
        return int(body.sum()), float(values.mean()), float((values < 0.03).mean())
    return 0, 0.0, 1.0


def grey_diffuse_count():
    """有几个材质的底色是"纯灰"（MMD 的受光程度，不是颜色）。

    这类底色以前会被当染色乘进底色 —— 0.8 灰就是平白压暗 20%（终末地 Liino 全身 0.8 灰，
    皮肤比官方海报暗 16%）。现在 `mmt_util.tint_from_diffuse` 会跳过它们。这个计数让
    "这批模型里有多少材质受这条规则影响"一眼可见（= 0 说明这条规则这次没起作用）。
    """
    count = 0
    for mat in bpy.data.materials:
        data = getattr(mat, "mmd_material", None)
        if data is None:
            continue
        colour = [float(v) for v in getattr(data, "diffuse_color", ())][:3]
        if len(colour) < 3:
            continue
        high, low = max(colour), min(colour)
        if (high - low) <= 0.05 and (high + low) * 0.5 >= 0.6 \
                and not all(abs(v - 1.0) <= 0.002 for v in colour):
            count += 1
    return count


for model in MODELS:
    tag = os.path.splitext(os.path.basename(model))[0]
    note = ""
    scene, meshes, problem = build(model)
    if scene is None:
        print("BM %-26s 跳过：%s" % (tag, problem))
        continue
    grey_mats = grey_diffuse_count()
    native_path = os.path.join(OUT, "%s-0-原生.png" % tag)
    scene.render.filepath = native_path
    bpy.ops.render.render(write_still=True)
    native = stats(load(native_path))
    # 一键卡渲
    scene.mmt_mode = "REPLACE_MODEL"
    error = ""
    try:
        bpy.ops.mikumikutoon.one_click()
    except Exception:
        error = traceback.format_exc().strip().splitlines()[-1]
    toon_path = os.path.join(OUT, "%s-1-卡渲.png" % tag)
    scene.render.filepath = toon_path
    bpy.ops.render.render(write_still=True)
    toon = stats(load(toon_path))
    missing = missing_textures()
    native_pixels, toon_pixels = load(native_path).mean(axis=2), load(toon_path).mean(axis=2)
    body = native_pixels > 0.02
    darkened = int(((native_pixels > 0.10) & (toon_pixels < 0.03)).sum())
    grown = toon[0] - native[0]
    print("BM %-26s 角色像素 %6d→%6d(%+d) ｜ 亮度 %.3f→%.3f ｜ 近黑 %.0f%%→%.0f%% "
          "｜ 变黑像素 %5d ｜ 丢贴图 %d ｜ 灰底不算染色 %d %s"
          % (tag, native[0], toon[0], grown, native[1], toon[1],
             native[2] * 100, toon[2] * 100, darkened, len(missing),
             grey_mats, ("｜ 报错：" + error) if error else ""))
    if missing:
        print("BM %-26s   丢贴图：%s" % ("", ", ".join(missing[:6])))
print("BM_END")
