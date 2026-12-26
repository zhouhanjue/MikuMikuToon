# -*- coding: utf-8 -*-
"""Face SDF Studio — integrated baker, true-linear PNG/EXR exporter, and external SDF importer.

Re-integrates the standalone FaceSDF_Studio-1.1.0 workflow cleanly into
MikuMikuToon while sharing the single accelerated analytical kernel in
``mmt_face_sdf.py``:

  * **Decoupled Dual-Track Output**: Blender's live viewport & Cycles renders
    always use MikuMikuToon's native GPU float32 ``RG + ANGLE`` pipeline
    (``MMT_Sub_FaceSDF`` + real-time head bone tracking), while disk exports
    honor the user's exact ``GRAY / RG``, ``COSINE / ANGLE``, ``dilate (0..32)``,
    and ``PNG (8/16-bit) / EXR (32-bit)`` settings without interfering with
    viewport shading.
  * **True Linear PNG Writer (AgX / Filmic Proof)**: Writes 8-bit and 16-bit
    linear PNG files directly via stdlib ``zlib`` + ``struct`` + NumPy,
    completely bypassing Blender's ``save_render()`` display/view transform so
    exported SDF thresholds remain bit-exact in Unity, Unreal, Genshin shaders,
    and Blender regardless of the scene's AgX/Filmic/Exposure settings.
  * **External Grayscale ``_FaceLightmap`` Importer**: Loads standard single-
    channel grayscale or dual-channel SDF textures as ``Non-Color``, performs
    optional horizontal UV mirroring and cosine-to-angle conversion, and binds
    them directly into MikuMikuToon's live Face SDF pipeline.
"""

import os
import re
import struct
import zlib

import bpy

from . import mmt_compat
from . import mmt_detail
from . import mmt_face_sdf
from . import mmt_i18n
from . import mmt_materials
from . import mmt_shading
from . import mmt_util

try:
    import numpy as _np
except Exception:  # pragma: no cover
    _np = None


EXPORT_IMG_PREFIX = "FaceSDF_Export_"
EXTERNAL_PROP = "mmt_face_sdf_external"


# ------------------------------------------------------------------ path utils
def _safe_filename(name):
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", str(name or "FaceSDF")).strip(" ._")
    return cleaned or "FaceSDF"


def resolve_output_path(obj, props):
    """Build the default local disk path for *obj* from *props*."""
    folder = bpy.path.abspath(props.output_dir).strip() if getattr(props, "output_dir", "") else ""
    if not folder:
        blend_path = getattr(bpy.data, "filepath", "") or ""
        if blend_path:
            folder = os.path.dirname(os.path.abspath(blend_path))
        else:
            desktop = os.path.join(os.path.expanduser("~"), "Desktop")
            folder = desktop if os.path.isdir(desktop) else os.path.expanduser("~")
    ext = ".exr" if getattr(props, "file_format", "PNG") == "OPEN_EXR" else ".png"
    suffix = "_RG" if getattr(props, "channel_mode", "GRAY") == mmt_face_sdf.CHANNEL_RG else ""
    filename = "FaceSDF_%s%s%s" % (_safe_filename(getattr(obj, "name", "Mesh")), suffix, ext)
    return os.path.join(folder, filename)


# ----------------------------------------------------- true linear disk writer
def _png_chunk(tag, payload):
    crc = zlib.crc32(tag)
    crc = zlib.crc32(payload, crc) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)


def write_linear_png(filepath, rgb_bottom_up, bit_depth=16):
    """Write a bit-exact linear RGB PNG (8-bit or 16-bit) directly from float32.

    *rgb_bottom_up* has shape ``(H, W, 3)`` in ``[0, 1]`` with Blender's
    bottom-up row order.  Bypasses Blender's OCIO/AgX/Filmic display pipeline
    so saved non-color SDF values survive round-trip within 0.5 LSB.
    """
    if _np is None:
        raise RuntimeError("numpy is required to export linear PNG")
    arr = _np.clip(_np.asarray(rgb_bottom_up, dtype=_np.float32), 0.0, 1.0)
    if arr.ndim != 3 or arr.shape[2] < 3:
        raise ValueError("expected (H, W, 3+) float array, got %r" % (arr.shape,))
    rgb = _np.ascontiguousarray(arr[::-1, :, :3])  # Blender bottom-up -> PNG top-down
    h, w, _ = rgb.shape
    depth = 16 if str(bit_depth) == "16" else 8

    if depth == 16:
        quant = _np.rint(rgb * _np.float32(65535.0)).astype(">u2")
        row_bytes = quant.view(_np.uint8).reshape(h, w * 6)
    else:
        quant = _np.rint(rgb * _np.float32(255.0)).astype(_np.uint8)
        row_bytes = quant.reshape(h, w * 3)

    # Prepend PNG filter byte 0 (None) to every scanline
    filtered = _np.empty((h, row_bytes.shape[1] + 1), dtype=_np.uint8)
    filtered[:, 0] = 0
    filtered[:, 1:] = row_bytes

    ihdr = struct.pack(">IIBBBBB", w, h, depth, 2, 0, 0, 0)  # color_type=2 (RGB)
    idat = zlib.compress(filtered.tobytes(), level=6)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )
    out_dir = os.path.dirname(os.path.abspath(filepath))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    tmp_path = filepath + ".tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(png_bytes)
    os.replace(tmp_path, filepath)
    return filepath


def write_linear_exr(filepath, rgba_bottom_up):
    """Write a true 32-bit float linear OpenEXR without touching scene render settings."""
    if _np is None:
        raise RuntimeError("numpy is required to export EXR")
    arr = _np.clip(_np.asarray(rgba_bottom_up, dtype=_np.float32), 0.0, 1.0)
    h, w = arr.shape[:2]
    if arr.shape[2] == 3:
        buf = _np.ones((h, w, 4), dtype=_np.float32)
        buf[:, :, :3] = arr
    else:
        buf = _np.ascontiguousarray(arr[:, :, :4], dtype=_np.float32)
    out_dir = os.path.dirname(os.path.abspath(filepath))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    tmp_name = "__mmt_sdf_exr_export_tmp__"
    old = bpy.data.images.get(tmp_name)
    if old is not None:
        try:
            bpy.data.images.remove(old)
        except Exception:
            pass
    try:
        img = bpy.data.images.new(tmp_name, w, h, alpha=True, float_buffer=True, is_data=True)
    except TypeError:
        img = bpy.data.images.new(tmp_name, w, h, alpha=True, float_buffer=True)
    try:
        try:
            img.colorspace_settings.name = "Non-Color"
        except Exception:
            pass
        img.pixels.foreach_set(buf.ravel())
        img.update()
        img.filepath_raw = os.path.abspath(filepath)
        img.file_format = "OPEN_EXR"
        img.save()
    finally:
        try:
            bpy.data.images.remove(img)
        except Exception:
            pass
    return filepath


def save_rgba_to_disk(rgba_bottom_up, filepath, file_format="PNG", bit_depth="16"):
    """Save linear float32 RGBA ``(H, W, 4)`` to PNG (8/16-bit) or EXR (32-bit)."""
    if str(file_format) == "OPEN_EXR":
        return write_linear_exr(filepath, rgba_bottom_up)
    return write_linear_png(filepath, rgba_bottom_up[:, :, :3], bit_depth=bit_depth)


def _export_rgba_from_layers(layers, sdf_space, channel_mode, dilate):
    """Build export-ready linear RGBA from ``bake_object_arrays`` output."""
    if str(sdf_space) == mmt_face_sdf.SPACE_COSINE:
        red = layers["red_cos_raw"]
        green = layers["green_cos_raw"]
    else:
        red = layers["red_ang_raw"]
        green = layers["green_ang_raw"]
    return mmt_face_sdf.pack_sdf_channels(
        red, green, layers["solid"],
        dilate=max(0, int(dilate)),
        channel_mode=channel_mode,
    )


def _export_rgba_from_image(image, sdf_space, channel_mode):
    """Convert an existing packed MMT angle-space SDF image into export RGBA."""
    w, h = int(image.size[0]), int(image.size[1])
    flat = _np.empty(w * h * 4, dtype=_np.float32)
    image.pixels.foreach_get(flat)
    rgba = flat.reshape(h, w, 4)
    red = rgba[:, :, 0]
    green = rgba[:, :, 1]
    if str(sdf_space) == mmt_face_sdf.SPACE_COSINE:
        red = mmt_face_sdf.angle_to_cosine(red).astype(_np.float32)
        green = mmt_face_sdf.angle_to_cosine(green).astype(_np.float32)
    out = _np.zeros((h, w, 4), dtype=_np.float32)
    if str(channel_mode) == mmt_face_sdf.CHANNEL_GRAY:
        out[:, :, 0] = red
        out[:, :, 1] = red
        out[:, :, 2] = red
    else:
        out[:, :, 0] = red
        out[:, :, 1] = green
        out[:, :, 2] = 0.0
    out[:, :, 3] = 1.0
    return out


def _store_export_preview_image(obj, rgba):
    """Store a non-destructive export preview datablock in Blender's Image Editor."""
    h, w = rgba.shape[:2]
    name = EXPORT_IMG_PREFIX + str(getattr(obj, "name", "Mesh"))
    img = bpy.data.images.get(name)
    if img is not None and (tuple(int(v) for v in img.size) != (w, h)
                            or not getattr(img, "is_float", False)):
        try:
            bpy.data.images.remove(img)
        except Exception:
            pass
        img = None
    if img is None:
        try:
            img = bpy.data.images.new(name, w, h, alpha=True, float_buffer=True, is_data=True)
        except TypeError:
            img = bpy.data.images.new(name, w, h, alpha=True, float_buffer=True)
    try:
        img.colorspace_settings.name = "Non-Color"
    except Exception:
        pass
    img.pixels.foreach_set(_np.ascontiguousarray(rgba, dtype=_np.float32).ravel())
    img.update()
    try:
        img.pack()
    except Exception:
        pass
    return img


# --------------------------------------------------- external grayscale import
def import_external_sdf(obj, filepath, *, source_space="COSINE",
                        channel_layout="AUTO", flip_right_left=False,
                        face_material=None, uv_layer=None, invert_front=False):
    """Import an external Genshin/Unity grayscale or R/G SDF image onto *obj*.

    Reads linear pixel data as ``Non-Color``, mirrors U for the left-lit G
    channel when single-channel grayscale, converts cosine-space thresholds to
    MMT's ``acos/pi`` space, packs into ``mmt_face_sdf_<obj>``, and stores head
    orientation so ``apply_to_face(obj)`` works immediately.
    """
    if _np is None:
        return False, "numpy is missing"
    abs_path = bpy.path.abspath(filepath)
    if not abs_path or not os.path.isfile(abs_path):
        return False, "file not found: %s" % filepath
    src = bpy.data.images.load(abs_path, check_existing=False)
    try:
        try:
            src.colorspace_settings.name = "Non-Color"
        except Exception:
            pass
        w, h = int(src.size[0]), int(src.size[1])
        if w <= 0 or h <= 0:
            return False, "image has invalid dimensions"
        buf = _np.empty(w * h * 4, dtype=_np.float32)
        src.pixels.foreach_get(buf)
        rgba = _np.clip(buf.reshape(h, w, 4), 0.0, 1.0)
    finally:
        try:
            bpy.data.images.remove(src)
        except Exception:
            pass

    r_ch = rgba[:, :, 0]
    g_ch = rgba[:, :, 1]
    b_ch = rgba[:, :, 2]

    layout = str(channel_layout or "AUTO")
    if layout == "AUTO":
        rg_diff = float(_np.abs(r_ch - g_ch).mean())
        b_mean = float(b_ch.mean())
        is_rg = (rg_diff > 0.03) and (b_mean < 0.05)
    else:
        is_rg = (layout == mmt_face_sdf.CHANNEL_RG)

    if is_rg:
        red = r_ch.copy()
        green = g_ch.copy()
    else:
        red = r_ch.copy()
        green = r_ch[:, ::-1].copy()

    if flip_right_left:
        red, green = green, red

    if str(source_space or "COSINE") == mmt_face_sdf.SPACE_COSINE:
        red = mmt_face_sdf.cosine_to_angle(red).astype(_np.float32)
        green = mmt_face_sdf.cosine_to_angle(green).astype(_np.float32)

    red = _np.clip(red, 0.0, 1.0)
    green = _np.clip(green, 0.0, 1.0)

    # Support rectangular or square external images cleanly
    name = mmt_face_sdf.image_name(obj)
    dst = bpy.data.images.get(name)
    if dst is not None and (tuple(int(v) for v in dst.size) != (w, h)
                            or not getattr(dst, "is_float", False)):
        try:
            bpy.data.images.remove(dst)
        except Exception:
            pass
        dst = None
    if dst is None:
        try:
            dst = bpy.data.images.new(name, w, h, alpha=True, float_buffer=True, is_data=True)
        except TypeError:
            dst = bpy.data.images.new(name, w, h, alpha=True, float_buffer=True)
    try:
        dst.colorspace_settings.name = "Non-Color"
    except Exception:
        pass
    out = _np.zeros((h, w, 4), dtype=_np.float32)
    out[:, :, 0] = red
    out[:, :, 1] = green
    out[:, :, 3] = 1.0
    dst.pixels.foreach_set(out.ravel())
    dst.update()
    try:
        dst.pack()
    except Exception:
        pass

    mat_ov = (face_material.name if hasattr(face_material, "name") else str(face_material or "")).strip() or None
    uv_ov = (uv_layer.strip() if isinstance(uv_layer, str) else "") or None
    mmt_face_sdf._store_bake_overrides(obj, mat_override=mat_ov, uv_layer=uv_ov,
                                       invert_front=bool(invert_front))
    local_front = mmt_face_sdf.head_front_local(obj)
    if local_front is not None:
        mmt_face_sdf._store_head_orientation(obj, local_front)
    try:
        obj[EXTERNAL_PROP] = os.path.basename(abs_path)
    except Exception:
        pass
    mmt_face_sdf._FRONT_CACHE.clear()
    return True, ("RG" if is_rg else "GRAY")


# ------------------------------------------------------------ settings helpers
def studio_props(scene):
    return getattr(scene, "mmt_sdf_studio", None) if scene is not None else None


def bake_kwargs(scene):
    """Build keyword arguments for ``mmt_face_sdf.bake_face_sdf`` from scene props."""
    props = studio_props(scene)
    if props is None:
        return {}
    try:
        size = int(props.resolution)
    except Exception:
        size = mmt_face_sdf.SDF_SIZE
    uv_name = str(getattr(props, "uv_layer", "") or "").strip() or None
    return {
        "size": size,
        "dilate": max(0, int(getattr(props, "dilate", 4))),
        "style": mmt_face_sdf.STYLE_GENSHIN,
        "cheek_strength": float(getattr(props, "cheek_strength", 1.0)),
        "nose_strength": float(getattr(props, "nose_strength", 1.0)),
        "face_material": getattr(props, "face_material", None),
        "uv_layer": uv_name,
        "invert_front": bool(getattr(props, "invert_front", False)),
        "adaptive_landmarks": bool(getattr(props, "adaptive_landmarks", False)),
    }


def _targets_for(context):
    selected = [o for o in (getattr(context, "selected_objects", None) or ())
                if getattr(o, "type", None) == "MESH"]
    if selected:
        return selected
    active = getattr(context, "active_object", None)
    if active is not None and getattr(active, "type", None) == "MESH":
        return [active]
    scene = getattr(context, "scene", None)
    meshes = [o for o in (getattr(scene, "objects", None) or ())
              if getattr(o, "type", None) == "MESH"]
    chars = [o for o in meshes
             if not str(getattr(o, "name", "")).lower().startswith(("rigidbody", "joint", "wgt"))]
    return chars or meshes


def _ensure_toon_and_sync(context, targets, face_material=None, uv_layer=None):
    """Enable Shadow Toon + Shadow on Face, convert face mats if needed, wire & sync."""
    scene = getattr(context, "scene", None)
    if scene is not None:
        for attr in ("mmt_shadow_toon", "mmt_shadow_face"):
            if hasattr(scene, attr) and not bool(getattr(scene, attr, False)):
                try:
                    setattr(scene, attr, True)
                except Exception:
                    pass
        try:
            mmt_shading.shadow_refresh(scene)
        except Exception as error:
            print("[MikuMikuToon] face SDF shadow_refresh: %s" % error)

    applied = 0
    for obj in targets:
        try:
            for mat in mmt_face_sdf._face_materials(obj, context, face_material=face_material):
                if mmt_detail.group_node(mat) is None:
                    mmt_materials.apply_preset(mat, 0)
        except Exception as error:
            print("[MikuMikuToon] face SDF auto-toon on %s: %s" % (obj.name, error))
        try:
            if mmt_face_sdf.apply_to_face(obj, face_material=face_material, uv_layer=uv_layer):
                applied += 1
        except Exception as error:
            print("[MikuMikuToon] face SDF apply failed on %s: %s" % (obj.name, error))

    if scene is not None:
        if hasattr(scene, "mmt_shadow_mask"):
            try:
                scene.mmt_shadow_mask = 1.0
            except Exception:
                pass
        group = bpy.data.node_groups.get(getattr(mmt_shading, "SHADING_GROUP", ""))
        if group is not None:
            try:
                mmt_shading.ensure_shadow_mask(group)
            except Exception:
                pass
        try:
            mmt_shading.apply_face_mask(scene)
            mmt_shading._invalidate_light()
            mmt_shading._write_light(scene)
            mmt_shading.sync_face_sdf_ports()
        except Exception as error:
            print("[MikuMikuToon] face SDF sync: %s" % error)
    return applied


# --------------------------------------------------------------- PropertyGroup
class MIKUMIKUTOON_PG_face_sdf_studio(bpy.types.PropertyGroup):
    cheek_strength: bpy.props.FloatProperty(
        name="Cheek Wing Light",
        description="Strength of the under-eye curved cheek highlight island (0 disables it cleanly)",
        default=1.0,
        min=0.0,
        max=1.0,
        subtype="FACTOR",
    )
    nose_strength: bpy.props.FloatProperty(
        name="Nose Shadow Detail",
        description="Strength of the curved nose-wing shadow and lit nose-bridge highlight (0 disables them)",
        default=1.0,
        min=0.0,
        max=1.0,
        subtype="FACTOR",
    )
    adaptive_landmarks: bpy.props.BoolProperty(
        name="Auto-Fit Eye & Face Proportions",
        description="Optional: shift the under-eye cheek light island to match chibi or narrow adult eye heights (off by default for classic 5.0.3 Genshin proportions)",
        default=False,
    )
    resolution: bpy.props.EnumProperty(
        name="SDF Resolution",
        description="Baked Face SDF texture resolution",
        items=(
            ("256", "256 x 256", "Fast low-res preview"),
            ("512", "512 x 512", "Fast balanced resolution"),
            ("1024", "1024 x 1024 (Recommended)", "Crisp HD face shadow map"),
            ("2048", "2048 x 2048 (Ultra HD)", "Ultra-sharp close-up and export resolution"),
        ),
        default="1024",
    )
    face_material: bpy.props.PointerProperty(
        name="Face Material Override",
        description="Optional: leave blank for automatic detection, or pick a specific face material for non-standard models",
        type=bpy.types.Material,
    )
    uv_layer: bpy.props.StringProperty(
        name="UV Layer Override",
        description="Optional: leave blank to use the active UV layer, or specify UV1 / FaceUV",
        default="",
    )
    invert_front: bpy.props.BoolProperty(
        name="Flip Face Front (180 deg)",
        description="Invert detected face forward direction by 180 degrees for models with reversed normals",
        default=False,
    )
    channel_mode: bpy.props.EnumProperty(
        name="Export Channels",
        description="Channel layout for exported disk images (MikuMikuToon viewport always keeps native R/G)",
        items=(
            (mmt_face_sdf.CHANNEL_GRAY, "Grayscale (R=G=B · Genshin/Unity)",
             "Standard single-channel grayscale SDF map with black background outside UV"),
            (mmt_face_sdf.CHANNEL_RG, "Dual R/G (Asymmetric UV · MMT)",
             "R = right-lit, G = left-lit dual channel SDF map"),
        ),
        default=mmt_face_sdf.CHANNEL_GRAY,
    )
    sdf_space: bpy.props.EnumProperty(
        name="Export Value Space",
        description="Mathematical mapping space for exported disk images",
        items=(
            (mmt_face_sdf.SPACE_COSINE, "Cosine ((1-cos)/2 · Genshin/Unity)",
             "Standard Genshin / HoYoverse / Unity Face Lightmap cosine threshold space"),
            (mmt_face_sdf.SPACE_ANGLE, "Linear Angle (acos/pi · MMT)",
             "MikuMikuToon native linear azimuth angle space"),
        ),
        default=mmt_face_sdf.SPACE_COSINE,
    )
    dilate: bpy.props.IntProperty(
        name="Export Edge Dilate (px)",
        description="Outward UV padding in pixels for disk exports (0 = strict UV silhouette on pure black, 2-8 prevents mipmap seams)",
        default=2,
        min=0,
        max=32,
    )
    auto_save: bpy.props.BoolProperty(
        name="Auto-Save After Bake",
        description="Automatically write the baked SDF image to local disk after baking (off by default to keep one-click clean)",
        default=False,
    )
    output_dir: bpy.props.StringProperty(
        name="Export Folder",
        description="Leave blank to save next to the current .blend file (or Desktop if unsaved)",
        subtype="DIR_PATH",
        default="",
    )
    file_format: bpy.props.EnumProperty(
        name="Export Format",
        description="Local image file format for SDF export",
        items=(
            ("PNG", "PNG (True Linear)", "Lossless linear Non-Color PNG (immune to AgX/Filmic view transform)"),
            ("OPEN_EXR", "EXR (32-bit Float)", "Full 32-bit floating-point linear OpenEXR"),
        ),
        default="PNG",
    )
    bit_depth: bpy.props.EnumProperty(
        name="PNG Bit Depth",
        description="Bit depth for exported linear PNG files",
        items=(
            ("8", "8-bit", "Compact file size"),
            ("16", "16-bit (Recommended)", "Zero banding, smooth hard-edge thresholds"),
        ),
        default="16",
    )
    last_saved_path: bpy.props.StringProperty(
        name="Last Saved SDF Path",
        default="",
    )


# ------------------------------------------------------------------- Operators
class MIKUMIKUTOON_OT_sdf_studio_bake(bpy.types.Operator):
    bl_idname = "mikumikutoon.sdf_studio_bake"
    bl_label = "Bake Face SDF (Studio)"
    bl_description = ("Bake Face SDF using Studio settings; can apply directly to MikuMikuToon "
                      "and/or export a true-linear PNG/EXR texture to disk")
    bl_options = {"REGISTER", "UNDO"}

    apply_to_toon: bpy.props.BoolProperty(default=True)
    force_export: bpy.props.BoolProperty(default=False)

    @classmethod
    def poll(cls, context):
        if getattr(context, "mode", "OBJECT") != "OBJECT":
            return False
        return bool(_targets_for(context))

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        scene = getattr(context, "scene", None)
        props = studio_props(scene)
        targets = _targets_for(context)
        if not targets:
            self.report({"WARNING"}, mmt_i18n.text_of(
                "no mesh object to bake: select a face mesh first"))
            return {"CANCELLED"}

        kw = bake_kwargs(scene)
        size = kw.get("size", mmt_face_sdf.SDF_SIZE)
        dilate = kw.get("dilate", 4)
        should_save = bool(self.force_export or (props is not None and props.auto_save))

        baked_objs = []
        saved_paths = []
        errors = []

        for obj in targets:
            layers, reason = mmt_face_sdf.bake_object_arrays(
                obj, context=context,
                size=size,
                dilate=dilate,
                style=kw.get("style", mmt_face_sdf.STYLE_GENSHIN),
                cheek_strength=kw.get("cheek_strength", 1.0),
                nose_strength=kw.get("nose_strength", 1.0),
                face_material=kw.get("face_material"),
                uv_layer=kw.get("uv_layer"),
                invert_front=kw.get("invert_front", False),
                adaptive_landmarks=kw.get("adaptive_landmarks", False),
            )
            if layers is None:
                if reason:
                    errors.append("%s (%s)" % (obj.name, reason))
                continue

            if self.apply_to_toon:
                image = mmt_face_sdf._image_for(obj, size)
                if image is None or not mmt_face_sdf._fill_image(
                        image, layers["red_angle"], layers["green_angle"], size):
                    errors.append("%s (image write failed)" % obj.name)
                    continue
                mmt_face_sdf._store_bake_overrides(
                    obj,
                    mat_override=layers.get("mat_override"),
                    uv_layer=kw.get("uv_layer"),
                    invert_front=kw.get("invert_front", False),
                )
                mmt_face_sdf._store_head_orientation(obj, layers["front"])
                try:
                    if EXTERNAL_PROP in obj.keys():
                        del obj[EXTERNAL_PROP]
                except Exception:
                    pass
                mmt_face_sdf._FRONT_CACHE.clear()
                baked_objs.append(obj)
            else:
                # Bake-only: build export RGBA and store non-destructive preview datablock
                rgba = _export_rgba_from_layers(
                    layers,
                    props.sdf_space if props else mmt_face_sdf.SPACE_COSINE,
                    props.channel_mode if props else mmt_face_sdf.CHANNEL_GRAY,
                    dilate,
                )
                _store_export_preview_image(obj, rgba)
                baked_objs.append(obj)

            if should_save and props is not None:
                rgba_exp = _export_rgba_from_layers(
                    layers, props.sdf_space, props.channel_mode, dilate,
                )
                out_path = resolve_output_path(obj, props)
                try:
                    final_path = save_rgba_to_disk(
                        rgba_exp, out_path, props.file_format, props.bit_depth,
                    )
                    props.last_saved_path = final_path
                    saved_paths.append(final_path)
                except Exception as exc:
                    errors.append("%s export failed: %s" % (obj.name, exc))

        if not baked_objs:
            msg = errors[0] if errors else "no face material detected"
            self.report({"WARNING"}, mmt_i18n.text_of("face SDF bake failed: %s: %s", "Bake", msg))
            return {"CANCELLED"}

        if self.apply_to_toon:
            applied = _ensure_toon_and_sync(
                context, baked_objs,
                face_material=kw.get("face_material"),
                uv_layer=kw.get("uv_layer"),
            )
            msg = mmt_i18n.text_of(
                "baked face SDF on %d mesh(es), applied to %d, Shadow Mask = 1.0",
                len(baked_objs), applied,
            )
        else:
            msg = mmt_i18n.text_of(
                "baked Face SDF preview image for %d mesh(es) (%d px)",
                len(baked_objs), size,
            )

        if saved_paths:
            msg += " | " + mmt_i18n.text_of("saved: %s", os.path.basename(saved_paths[-1]))
        self.report({"INFO"}, msg)
        print("[MikuMikuToon] " + msg)
        if errors:
            self.report({"WARNING"}, "; ".join(errors[:3]))
        return {"FINISHED"}


class MIKUMIKUTOON_OT_sdf_studio_export(bpy.types.Operator):
    bl_idname = "mikumikutoon.sdf_studio_export"
    bl_label = "Save Face SDF As..."
    bl_description = "Choose a file path and export the Face SDF map as true-linear PNG (8/16-bit) or EXR (32-bit)"
    bl_options = {"REGISTER"}

    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default="*.png;*.exr", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        if getattr(context, "mode", "OBJECT") != "OBJECT":
            return False
        return bool(_targets_for(context))

    def invoke(self, context, event):
        targets = _targets_for(context)
        props = studio_props(getattr(context, "scene", None))
        if targets and props is not None:
            self.filepath = resolve_output_path(targets[0], props)
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        targets = _targets_for(context)
        if not targets:
            self.report({"WARNING"}, mmt_i18n.text_of(
                "no mesh object to bake: select a face mesh first"))
            return {"CANCELLED"}
        obj = targets[0]
        scene = getattr(context, "scene", None)
        props = studio_props(scene)
        ext = os.path.splitext(self.filepath)[1].lower()
        fmt = "OPEN_EXR" if ext == ".exr" else "PNG"
        bit_depth = props.bit_depth if props is not None else "16"
        sdf_space = props.sdf_space if props is not None else mmt_face_sdf.SPACE_COSINE
        channel_mode = props.channel_mode if props is not None else mmt_face_sdf.CHANNEL_GRAY

        # If an external SDF was imported onto obj, export from its packed image;
        # otherwise perform a fresh exact bake matching current export resolution/dilate.
        rgba = None
        if obj.get(EXTERNAL_PROP) and mmt_face_sdf.has_bake(obj):
            img = bpy.data.images.get(mmt_face_sdf.image_name(obj))
            if img is not None:
                rgba = _export_rgba_from_image(img, sdf_space, channel_mode)
        if rgba is None:
            kw = bake_kwargs(scene)
            layers, reason = mmt_face_sdf.bake_object_arrays(
                obj, context=context,
                size=kw.get("size", mmt_face_sdf.SDF_SIZE),
                dilate=kw.get("dilate", 2),
                style=kw.get("style", mmt_face_sdf.STYLE_GENSHIN),
                cheek_strength=kw.get("cheek_strength", 1.0),
                nose_strength=kw.get("nose_strength", 1.0),
                face_material=kw.get("face_material"),
                uv_layer=kw.get("uv_layer"),
                invert_front=kw.get("invert_front", False),
                adaptive_landmarks=kw.get("adaptive_landmarks", False),
            )
            if layers is None:
                if mmt_face_sdf.has_bake(obj):
                    img = bpy.data.images.get(mmt_face_sdf.image_name(obj))
                    rgba = _export_rgba_from_image(img, sdf_space, channel_mode)
                else:
                    self.report({"WARNING"}, mmt_i18n.text_of(
                        "face SDF bake failed: %s: %s", "Export", reason or "no face found"))
                    return {"CANCELLED"}
            else:
                rgba = _export_rgba_from_layers(layers, sdf_space, channel_mode, kw.get("dilate", 2))

        try:
            final_path = save_rgba_to_disk(rgba, self.filepath, fmt, bit_depth)
        except Exception as error:
            self.report({"ERROR"}, mmt_i18n.text_of("Face SDF export failed: %s", error))
            return {"CANCELLED"}

        if props is not None:
            props.last_saved_path = final_path
        self.report({"INFO"}, mmt_i18n.text_of("Face SDF saved: %s", final_path))
        return {"FINISHED"}


class MIKUMIKUTOON_OT_sdf_studio_import(bpy.types.Operator):
    bl_idname = "mikumikutoon.sdf_studio_import"
    bl_label = "Import External Grayscale SDF..."
    bl_description = ("Import an external Genshin/HSR/Unity Face Lightmap (PNG/EXR/TGA), "
                      "auto-convert to MikuMikuToon's R/G angle space, and bind it immediately")
    bl_options = {"REGISTER", "UNDO"}

    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(
        default="*.png;*.exr;*.tga;*.jpg;*.jpeg;*.bmp;*.tif;*.tiff",
        options={"HIDDEN"},
    )
    source_space: bpy.props.EnumProperty(
        name="Source Space",
        description="Threshold space of the imported SDF image",
        items=(
            (mmt_face_sdf.SPACE_COSINE, "Cosine (Genshin/Unity)", "Standard (1-cos)/2 grayscale Face Lightmap"),
            (mmt_face_sdf.SPACE_ANGLE, "Linear Angle (MMT)", "Already in acos/pi linear angle space"),
        ),
        default=mmt_face_sdf.SPACE_COSINE,
    )
    channel_layout: bpy.props.EnumProperty(
        name="Channel Layout",
        description="Auto-detect grayscale vs R/G dual-channel layout",
        items=(
            ("AUTO", "Auto Detect", "Detect grayscale (mirror U for left-lit) vs dual-channel R/G automatically"),
            (mmt_face_sdf.CHANNEL_GRAY, "Grayscale (Mirror U)", "Single-channel grayscale map; mirrors horizontally for left-lit"),
            (mmt_face_sdf.CHANNEL_RG, "Dual R/G", "R = right-lit, G = left-lit"),
        ),
        default="AUTO",
    )
    flip_right_left: bpy.props.BoolProperty(
        name="Swap Left / Right",
        description="Swap R and G channels if the imported SDF shadow moves opposite to the light",
        default=False,
    )

    @classmethod
    def poll(cls, context):
        if getattr(context, "mode", "OBJECT") != "OBJECT":
            return False
        return bool(_targets_for(context))

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        targets = _targets_for(context)
        if not targets:
            self.report({"WARNING"}, mmt_i18n.text_of(
                "no mesh object to bake: select a face mesh first"))
            return {"CANCELLED"}
        scene = getattr(context, "scene", None)
        kw = bake_kwargs(scene)
        ok_objs = []
        mode_tag = "GRAY"
        for obj in targets:
            ok, detail = import_external_sdf(
                obj, self.filepath,
                source_space=self.source_space,
                channel_layout=self.channel_layout,
                flip_right_left=self.flip_right_left,
                face_material=kw.get("face_material"),
                uv_layer=kw.get("uv_layer"),
                invert_front=kw.get("invert_front", False),
            )
            if ok:
                ok_objs.append(obj)
                mode_tag = detail
            else:
                self.report({"ERROR"}, str(detail))
                return {"CANCELLED"}

        applied = _ensure_toon_and_sync(
            context, ok_objs,
            face_material=kw.get("face_material"),
            uv_layer=kw.get("uv_layer"),
        )
        msg = mmt_i18n.text_of(
            "imported external Face SDF (%s) onto %d mesh(es), applied to %d",
            mode_tag, len(ok_objs), applied,
        )
        self.report({"INFO"}, msg)
        print("[MikuMikuToon] " + msg)
        return {"FINISHED"}


class MIKUMIKUTOON_OT_sdf_studio_clear(bpy.types.Operator):
    bl_idname = "mikumikutoon.sdf_studio_clear"
    bl_label = "Clear Face SDF"
    bl_description = "Remove baked/imported Face SDF images and node bindings from the target mesh"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        if getattr(context, "mode", "OBJECT") != "OBJECT":
            return False
        return bool(_targets_for(context))

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        targets = _targets_for(context)
        removed = mmt_face_sdf.remove(objects=tuple(targets))
        for obj in targets:
            try:
                if EXTERNAL_PROP in obj.keys():
                    del obj[EXTERNAL_PROP]
            except Exception:
                pass
            exp_img = bpy.data.images.get(EXPORT_IMG_PREFIX + obj.name)
            if exp_img is not None:
                try:
                    bpy.data.images.remove(exp_img)
                except Exception:
                    pass
        scene = getattr(context, "scene", None)
        if scene is not None:
            try:
                mmt_shading.sync_face_sdf_ports()
            except Exception:
                pass
        msg = mmt_i18n.text_of("cleared Face SDF (%d image(s) removed)", removed)
        self.report({"INFO"}, msg)
        return {"FINISHED"}


# ------------------------------------------------------------------ UI Drawer
def draw_controls(layout, context):
    """Draw the collapsible Face SDF Studio controls inside ``2. Common``."""
    scene = getattr(context, "scene", None)
    props = studio_props(scene)
    if props is None:
        layout.label(text=mmt_i18n.text_of("Face SDF Studio properties not registered"), icon="ERROR")
        return

    # 1. Detail & Proportions (Genshin Classic 4-layer analytical SDF)
    detail_box = layout.box()
    detail_box.label(text=mmt_i18n.text_of("Detail & Auto-Fit"), icon="SHADING_RENDERED")
    row_s = detail_box.row(align=True)
    row_s.prop(props, "cheek_strength", text=mmt_i18n.text_of("Cheek Wing Light"), slider=True)
    row_s.prop(props, "nose_strength", text=mmt_i18n.text_of("Nose Shadow Detail"), slider=True)
    detail_box.prop(props, "adaptive_landmarks",
                    text=mmt_i18n.text_of("Auto-Fit Eye & Face Proportions"))

    # 2. Bake Target & Overrides
    bake_box = layout.box()
    bake_box.label(text=mmt_i18n.text_of("Bake Settings"), icon="RENDER_STILL")
    bake_box.prop(props, "resolution", text=mmt_i18n.text_of("SDF Resolution"))
    bake_box.prop(props, "face_material", text=mmt_i18n.text_of("Face Material Override"))

    active_obj = getattr(context, "active_object", None)
    active_mesh = getattr(active_obj, "data", None) if getattr(active_obj, "type", None) == "MESH" else None
    if active_mesh is not None and getattr(active_mesh, "uv_layers", None):
        bake_box.prop_search(props, "uv_layer", active_mesh, "uv_layers",
                             text=mmt_i18n.text_of("UV Layer Override"))
    else:
        bake_box.prop(props, "uv_layer", text=mmt_i18n.text_of("UV Layer Override"))
    bake_box.prop(props, "invert_front", text=mmt_i18n.text_of("Flip Face Front (180 deg)"))

    # 3. Local Disk Export (decoupled from MMT viewport RG shader)
    exp_box = layout.box()
    exp_box.label(text=mmt_i18n.text_of("Export & Local Save"), icon="FILE_FOLDER")
    exp_box.prop(props, "channel_mode", text=mmt_i18n.text_of("Export Channels"))
    exp_box.prop(props, "sdf_space", text=mmt_i18n.text_of("Export Value Space"))
    exp_box.prop(props, "dilate", text=mmt_i18n.text_of("Export Edge Dilate (px)"))
    exp_box.prop(props, "auto_save", text=mmt_i18n.text_of("Auto-Save After Bake"))
    exp_box.prop(props, "output_dir", text=mmt_i18n.text_of("Export Folder"))
    row_fmt = exp_box.row(align=True)
    row_fmt.prop(props, "file_format", text="")
    if props.file_format == "PNG":
        row_fmt.prop(props, "bit_depth", text="")

    # 4. Actions
    act_main = layout.row(align=True)
    act_main.scale_y = 1.4
    op_apply = act_main.operator(
        "mikumikutoon.sdf_studio_bake",
        text=mmt_i18n.text_of("Bake & Apply"),
        icon="MOD_REMESH",
    )
    op_apply.apply_to_toon = True
    op_apply.force_export = False

    act_sub = layout.row(align=True)
    op_only = act_sub.operator(
        "mikumikutoon.sdf_studio_bake",
        text=mmt_i18n.text_of("Bake & Export Only"),
        icon="IMAGE_DATA",
    )
    op_only.apply_to_toon = False
    op_only.force_export = True
    act_sub.operator(
        "mikumikutoon.sdf_studio_export",
        text=mmt_i18n.text_of("Save As..."),
        icon="FILE_TICK",
    )

    act_io = layout.row(align=True)
    act_io.operator(
        "mikumikutoon.sdf_studio_import",
        text=mmt_i18n.text_of("Import Grayscale SDF..."),
        icon="IMPORT",
    )
    act_io.operator(
        "mikumikutoon.sdf_studio_clear",
        text=mmt_i18n.text_of("Clear Face SDF"),
        icon="LOOP_BACK",
    )

    if props.last_saved_path:
        layout.label(
            text=mmt_i18n.text_of("Saved: %s", os.path.basename(props.last_saved_path)),
            icon="CHECKMARK",
        )


CLASSES = (
    MIKUMIKUTOON_PG_face_sdf_studio,
    MIKUMIKUTOON_OT_sdf_studio_bake,
    MIKUMIKUTOON_OT_sdf_studio_export,
    MIKUMIKUTOON_OT_sdf_studio_import,
    MIKUMIKUTOON_OT_sdf_studio_clear,
)
