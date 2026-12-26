# -*- coding: utf-8 -*-
"""Standalone Arknights: Endfield 1:1 PBR+NPR rendering pipeline (v324).

100% decoupled from ``mmt_shading``, ``mmt_seethrough``, ``mmt_edge``,
``mmt_materials``, ``mmt_face_sdf``, and ``mmt_cycles``.  Creates and manages its
own:
- Material backups (``EFBACKUP_*``)
- Dedicated shader node groups (``EF_Shader_*``)
- Dedicated hair/brow/eye-shadow materials (hardware-multiply ``Transparent BSDF``)
- Dedicated compositor pass (``EF_SeeThrough_Beauty``) with AOVs
  ``EF_BrowLash_Col``, ``EF_BrowLash_Mask``, ``EF_Face_Mask``
- Dedicated inverted-hull outlines (Solidify ``EF_Outline`` + ``EF_Edge.*``)
- Live GPU uniforms on ``world`` (``ef_live_*``)

Zero external textures: every map (``_N``, ``_P``, ``_E``, ``_HN``,
``other tex/*_D.png`` alpha, ``cm_M``, ``hl_M``, ``SDF``,
``femaleskincolor01_lut_D``, ``face_01_RD``, ``body_01_RD``, ``hairline_03_M``,
``hair_07_RS``, ``matcap_10_D``, ``eyeshadow_01_M``, ``hairshadow_01_M``) is
discovered strictly inside the model's own texture directory and sibling
directories containing ``other``.  When any map is missing, clean procedural
math fallbacks keep rendering intact.
"""

import hashlib
import json
import math
import os
import re

import bpy
from mathutils import Vector

from . import mmt_compat
from . import mmt_layout
from . import mmt_util

# --------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------
EF_BUILD_TAG = "Endfield Standalone v324"

BACKUP_PREFIX = "EFBACKUP_"
EDGE_PREFIX = "EF_Edge."
HIDDEN_EDGE_NAME = "EF_Edge.__hidden__"
OUTLINE_MOD_NAME = "EF_Outline"
COMP_GROUP_NAME = "EF_SeeThrough_Beauty"
COMP_HOLDER_NAME = "Endfield SeeThrough"

AOV_BROW_COL = "EF_BrowLash_Col"
AOV_BROW_MASK = "EF_BrowLash_Mask"
AOV_FACE_MASK = "EF_Face_Mask"
AOV_SPECS = (
    (AOV_BROW_COL, "COLOR"),
    (AOV_BROW_MASK, "VALUE"),
    (AOV_FACE_MASK, "VALUE"),
)

# Live GPU uniforms stored on scene.world (zero node-tree rebuild on drag)
EF_LIVE_LIGHT = "ef_live_light"
EF_LIVE_HEAD_FWD = "ef_live_head_fwd"
EF_LIVE_HEAD_RIGHT = "ef_live_head_right"
EF_LIVE_SUN_INFO = "ef_live_sun_info"   # (sun_energy, world_bg_luma, is_eevee)
EF_LIVE_PARAMS = "ef_live_params"       # (shadow_strength, skin_sss, bangs_shadow_strength)
EF_LIVE_ALL = (
    EF_LIVE_LIGHT,
    EF_LIVE_HEAD_FWD,
    EF_LIVE_HEAD_RIGHT,
    EF_LIVE_SUN_INFO,
    EF_LIVE_PARAMS,
)

# Scene state keys for clean restore
_KEY_RESTORE_LIST = "ef_restore_list"
_KEY_PREV_VIEW = "ef_prev_view_transform"
_KEY_PREV_LOOK = "ef_prev_look"
_KEY_PREV_EXPOSURE = "ef_prev_exposure"
_KEY_PREV_PASS_Z = "ef_prev_pass_z"
_KEY_PREV_PASS_TRANSP = "ef_prev_pass_transparent"
_KEY_PREV_SRM = "ef_prev_srm"
_KEY_PREV_OVERLAP = "ef_prev_overlap"
_KEY_BASE_TEX_PATH = "ef_base_tex_path"
_KEY_BASE_IMG_NAME = "ef_base_img_name"
_KEY_BASE_COL = "ef_base_col"
_KEY_ORIG_ALPHA = "ef_orig_alpha"
_KEY_ORIG_EMIT = "ef_orig_emit"
_KEY_BASE_SLOTS = "ef_outline_base_slots"

# Per-session/apply caches (cleared on apply_endfield & restore_endfield)
_DIR_CACHE = {}
_IMG_STAT_CACHE = {}
_LUT_CACHE = {}
_HEAD_CACHE = {}
_CENTER_CACHE = {}


def _clear_caches():
    _DIR_CACHE.clear()
    _IMG_STAT_CACHE.clear()
    _LUT_CACHE.clear()
    _HEAD_CACHE.clear()
    _CENTER_CACHE.clear()

# Defaults for standalone scene properties
DEFAULT_SHADOW_STRENGTH = 0.0
DEFAULT_SKIN_SSS = 1.0
DEFAULT_BANGS_SHADOW = 1.0
DEFAULT_BROW_THROUGH = 0.30
DEFAULT_OUTLINE_ENABLE = True
DEFAULT_OUTLINE_WIDTH = 0.016
OUTLINE_VGROUP_NAME = "EF_Outline_Mask"

# --------------------------------------------------------------------------
# Material classification (12 independent classes, multi-game hardened)
# --------------------------------------------------------------------------
_TIGHTS_HINTS = (
    "丝袜", "絲襪", "黑丝", "黑絲", "白丝", "白絲", "黒スト",
    "tights", "stocking", "pantyhose", "nylon", "タイツ", "ストッキング",
)
_HAIR_ACC_HINTS = (
    "hairpin", "hairclip", "hairband", "hairtie", "hairacc", "hair_acc",
    "发饰", "髮饰", "髪饰", "髮飾", "髪飾", "发夹", "发卡", "发带", "发圈",
    "头饰", "頭飾", "装饰", "装飾",
)
_HAIR_HINTS = (
    "发", "髮", "髪", "hair", "bang", "fringe", "kami",
    "鬓", "鬢", "ahoge", "twintail", "ponytail", "braid",
)
_FACE_HINTS = ("面", "脸", "臉", "顔", "颜", "顏", "face")
_SKIN_HINTS = (
    "肌", "肤", "膚", "skin", "hada", "颈", "頸", "脖", "neck",
    "body", "体", "素体", "身体", "躯干",
)
_NON_EYE_ACC_HINTS = ("神之眼", "vision", "耳饰", "耳飾", "手目", "眼镜", "眼鏡", "眼罩",
                     "eyeglass", "eyepatch", "eye_patch", "eye_mask")
_EYE_HINTS = ("目", "瞳", "眼", "iris", "pupil", "eye", "hitomi", "cornea", "eyeball", "眼球", "眼珠")
_SCLERA_HINTS = ("目白", "白目", "白眼", "眼白", "sclera", "eyewhite", "eye_white", "sirome", "shirome", "eyebase", "eye_base")
_EYE_HL_HINTS = (
    "目hl", "眼hl", "瞳hl", "eyehl", "eye_hl", "irishl", "目光", "眼高光", "目高光",
    "星目", "eyestar", "eyelight", "eye_light", "眼神光", "瞳光",
)
_EYE_SHADOW_HINTS = ("目影", "眼影", "eyeshadow", "eye_shadow")
_HAIR_SHADOW_HINTS = (
    "发影", "髮影", "髪影", "发阴", "hairshadow", "hair_shadow",
    "面具影", "面罩影", "帽影", "刘海影", "瀏海影", "脸影", "顔影",
    "maskshadow", "mask_shadow", "faceshadow", "face_shadow",
)
_BROW_LASH_HINTS = (
    "睫眉", "眉", "睫", "brow", "lash", "eyebrow", "eyelash",
    "二重", "双眼皮", "雙眼皮", "eyelid", "eyeline", "eyeliner", "眼线", "眼線",
    "mayu", "matsuge", "まゆ", "まつげ",
)
_NON_FACE_MASK_HINTS = (
    "面具", "面罩", "面纱", "面紗", "假面", "面甲", "表面", "鞋面",
    "内面", "外面", "侧面", "背面", "正面", "饰面", "頭面", "头面",
    "mask", "visor", "goggle", "眼镜", "眼鏡", "墨镜", "墨鏡", "glasses", "鏡", "镜",
    "necklace", "项链", "項鍊", "项圈", "choker", "体饰", "宝石", "寶石", "水晶", "結晶", "结晶", "jewel", "crystal",
    "披风", "披風", "外套", "肩带", "扣子", "花边", "腿环", "蝴蝶结", "蝴蝶結", "流苏",
    "前摆", "后摆", "衣摆", "领巾", "技能装備", "武器", "watch", "crown", "冠",
    "尾饰", "mbdy", "饰", "飾", "鞋", "靴", "帽", "手套", "裙", "裤", "褲", "pants",
    "金屬", "金属", "紗", "gauze", "shell", "环", "環", "戒", "指甲", "nail",
    "链", "鏈", "甲", "带", "帶", "布", "花", "珠", "包", "徽章", "麦克风", "mic",
    "羽", "翼", "尾", "角", "袖口", "领口", "領口", "胸布", "下身",
    "襪", "袜", "sock", "靴下", "legwear", "fur", "veil", "眼罩",
)
_CLOTH_HINTS = (
    "cloth", "衣", "服", "裙", "裤", "褲", "pants", "袖", "领", "領", "披肩",
    "头带", "頭帶", "丝带", "絲帶", "帽", "手套", "鞋", "靴", "coat",
    "jacket", "skirt", "dress", "cape", "cloak", "mantle", "scarf",
    "armor", "metal", "金屬", "金属", "acc", "prop", "weapon", "bag", "belt", "ribbon",
    "strap", "boot", "glove", "collar", "hood", "hairpin", "clip", "badge",
)
_OTHER_HINTS = (
    "表情", "emotion", "expression", "口内", "口の中", "口舌", "口腔", "口线", "口線",
    "mouth", "teeth", "tongue", "tangue", "齿", "歯", "齒", "牙", "牙齿", "牙齒", "舌", "舌头", "舌頭",
    "blush", "照れ", "脸红", "臉紅", "cheek", "tear", "泪", "涙", "痣",
)
_HEAD_BONE_HINTS = ("頭", "头", "head", "def-spine.006")
_SKIP_HAIR_RE = re.compile(r"(?<![a-z])fur(?![a-z])")
_HEAD_WORD_RE = re.compile(r"(?<![a-z])head(?![a-z])")
_AUX_TEX_NAME_RE = re.compile(
    r"(?:_(?:n|hn|nm|nrm|norm|normal|p|orm|arm|mra|ao|rough|roughness|metal|metallic|spec|specular|gloss|lm|lightmap|emit|emissive|e|rd|rs|st|lut|sdf|cm_m|hl_m|mask)|(?:normal|lightmap|roughness|metallic|specular|occlusion|emissive))$",
    re.IGNORECASE,
)
_AUX_STRIP_RE = re.compile(
    r"_(?:n|hn|nm|nrm|norm|normal|p|orm|arm|mra|ao|rough|roughness|metal|metallic|spec|specular|gloss|lm|lightmap|emit|emissive|e|rd|rs|st|m|r)$",
    re.IGNORECASE,
)


def _is_aux_tex_name(path_or_name):
    if not path_or_name:
        return False
    stem = os.path.splitext(os.path.basename(str(path_or_name)))[0]
    return bool(_AUX_TEX_NAME_RE.search(stem))


def _trace_color_tex(sock, visited=None):
    """Walk upstream from a color socket to find its primary ShaderNodeTexImage."""
    if sock is None or not getattr(sock, "is_linked", False):
        return None
    if visited is None:
        visited = set()
    for lk in sock.links:
        node = lk.from_node
        if node is None or node in visited:
            continue
        visited.add(node)
        if node.bl_idname == "ShaderNodeTexImage":
            if node.image is not None and not str(getattr(node, "name", "") or "").startswith("ef_aux_"):
                return node
            continue
        if node.bl_idname == "ShaderNodeMix" and getattr(node, "data_type", "") == "RGBA":
            for idx in (6, 7):
                if idx < len(node.inputs) and node.inputs[idx].is_linked:
                    hit = _trace_color_tex(node.inputs[idx], visited)
                    if hit is not None:
                        return hit
            continue
        for cname in ("Color", "Base Color", "A", "Color1", "Image", "Input", "Color A", "Diffuse Color"):
            inp = node.inputs.get(cname)
            if inp is not None and inp.is_linked:
                hit = _trace_color_tex(inp, visited)
                if hit is not None:
                    return hit
        for inp in node.inputs:
            if inp.is_linked and inp.type in ("RGBA", "VECTOR"):
                hit = _trace_color_tex(inp, visited)
                if hit is not None:
                    return hit
    return None


def _infer_diffuse_from_aux(path, mat_name=""):
    """Given an aux texture path like *_N.png, locate its sibling diffuse (*_D.png etc.)."""
    if not path:
        return None
    dd = os.path.dirname(path)
    stem, ext = os.path.splitext(os.path.basename(path))
    m = _AUX_STRIP_RE.search(stem)
    base_stem = stem[:m.start()] if m else stem
    cands = [base_stem + s for s in ("_D", "_d", "_BC", "_BaseColor", "_Albedo", "_Diff", "_Diffuse", "_C", "_Color", "")]
    for search_dir in _aux_dirs(path) if os.path.isdir(dd) else [dd]:
        for c in cands:
            for e in (ext or ".png", ".png", ".PNG", ".tga", ".jpg", ".JPG"):
                fp = os.path.join(search_dir, c + e)
                if os.path.isfile(fp) and not _is_aux_tex_name(fp):
                    return fp
    return None


def _material_mmd_tint(material):
    """Return RGB tint multiplier only when mmd_material carries an explicit non-neutral tint."""
    if material is None:
        return None
    mm = getattr(material, "mmd_material", None)
    if mm is None or not hasattr(mm, "diffuse_color"):
        return None
    try:
        dc = (float(mm.diffuse_color[0]), float(mm.diffuse_color[1]), float(mm.diffuse_color[2]))
    except Exception:
        return None
    if max(dc) <= 0.05:
        return None
    # Ignore default white/grey multipliers (1.0, 0.8, 0.64) so PBR albedos stay untouched
    if (max(dc) - min(dc)) > 0.06 and min(dc) < 0.92:
        return dc
    if max(dc) < 0.55:
        return dc
    return None


def _has_hint(lowered, hints):
    for h in hints:
        if h in lowered:
            return True
    return False


def _is_ignored_material(material):
    if material is None:
        return True
    name = str(getattr(material, "name", "") or "")
    if not name:
        return True
    low = name.lower()
    return (
        name.startswith(EDGE_PREFIX)
        or name.startswith(BACKUP_PREFIX)
        or low.startswith("mmd_edge")
        or low.startswith("mmtbackup_")
        or low.startswith("mmd_")
        or ".hidden" in low
        or low.startswith("edge")
    )


def _node_image_abspath(img):
    if img is None:
        return None
    fp = getattr(img, "filepath", "") or ""
    if not fp:
        return None
    try:
        ap = bpy.path.abspath(fp)
    except Exception:
        ap = fp
    return ap if (ap and os.path.exists(ap)) else None


def _material_base_path(material):
    """Find the primary diffuse image path on *material* (works on raw MMD, FBX, or EF trees)."""
    if material is None:
        return None
    stored = ""
    try:
        stored = str(material.get(_KEY_BASE_TEX_PATH, "") or "")
    except Exception:
        stored = ""
    if stored and os.path.exists(stored) and not _is_aux_tex_name(stored):
        return stored
    tree = getattr(material, "node_tree", None)
    if tree is None:
        return None
    preferred = []
    traced = []
    fallback = []
    aux_hits = []
    for n in tree.nodes:
        if n.bl_idname == "ShaderNodeTexImage" and n.image is not None:
            nm = str(getattr(n, "name", "") or "")
            if nm.startswith("ef_aux_") or nm in ("mmd_toon_tex", "mmd_sphere_tex"):
                continue
            ap = _node_image_abspath(n.image)
            if nm in ("ef_base_tex", "mmt_base_tex"):
                preferred.append(n)
            elif ap and _is_aux_tex_name(ap):
                aux_hits.append(ap)
            elif not _is_aux_tex_name(ap or getattr(n.image, "name", "")):
                fallback.append(n)
        elif n.bl_idname in ("ShaderNodeBsdfPrincipled", "ShaderNodeGroup", "ShaderNodeEmission", "ShaderNodeBsdfDiffuse"):
            for cname in ("Base Color", "Base Tex", "Diffuse Color", "Color"):
                inp = n.inputs.get(cname)
                if inp is not None and inp.is_linked:
                    hit = _trace_color_tex(inp)
                    if hit is not None and hit not in traced:
                        traced.append(hit)
    for n in preferred + traced + fallback:
        ap = _node_image_abspath(n.image)
        if ap and not _is_aux_tex_name(ap):
            return ap
    # FBX fallback: infer sibling *_D diffuse from discovered aux texture (*_N, *_HN, *_P, etc.)
    for aux_p in aux_hits:
        inf = _infer_diffuse_from_aux(aux_p, getattr(material, "name", ""))
        if inf:
            return inf
    for n in preferred + traced + fallback:
        ap = _node_image_abspath(n.image)
        if ap:
            inf = _infer_diffuse_from_aux(ap, getattr(material, "name", ""))
            if inf:
                return inf
    return None


def _material_base_image(material):
    """Return the primary diffuse bpy.types.Image on *material* (supports packed images)."""
    if material is None:
        return None
    stored_nm = ""
    try:
        stored_nm = str(material.get(_KEY_BASE_IMG_NAME, "") or "")
    except Exception:
        stored_nm = ""
    if stored_nm and not _is_aux_tex_name(stored_nm):
        img = bpy.data.images.get(stored_nm)
        if img is not None:
            return img
    tree = getattr(material, "node_tree", None)
    if tree is None:
        return None
    preferred = []
    traced = []
    fallback = []
    for n in tree.nodes:
        if n.bl_idname == "ShaderNodeTexImage" and n.image is not None:
            nm = str(getattr(n, "name", "") or "")
            if nm.startswith("ef_aux_") or nm in ("mmd_toon_tex", "mmd_sphere_tex"):
                continue
            if nm in ("ef_base_tex", "mmt_base_tex"):
                preferred.append(n)
            elif not _is_aux_tex_name(getattr(n.image, "filepath", "") or getattr(n.image, "name", "")):
                fallback.append(n)
        elif n.bl_idname in ("ShaderNodeBsdfPrincipled", "ShaderNodeGroup", "ShaderNodeEmission", "ShaderNodeBsdfDiffuse"):
            for cname in ("Base Color", "Base Tex", "Diffuse Color", "Color"):
                inp = n.inputs.get(cname)
                if inp is not None and inp.is_linked:
                    hit = _trace_color_tex(inp)
                    if hit is not None and hit not in traced:
                        traced.append(hit)
    for n in preferred + traced + fallback:
        img = n.image
        if img is not None and not _is_aux_tex_name(getattr(img, "filepath", "") or getattr(img, "name", "")):
            return img
    # Last resort: infer sibling diffuse from an aux image path
    bp = _material_base_path(material)
    if bp:
        return _load_image(bp, non_color=False)
    return None


def _material_base_color(material):
    """Extract original diffuse RGBA fallback color when no image texture exists."""
    if material is None:
        return (0.8, 0.8, 0.8, 1.0)
    try:
        if _KEY_BASE_COL in material:
            c = material[_KEY_BASE_COL]
            return (float(c[0]), float(c[1]), float(c[2]), 1.0)
    except Exception:
        pass
    tree = getattr(material, "node_tree", None)
    if tree is not None:
        for n in tree.nodes:
            if n.bl_idname == "ShaderNodeBsdfPrincipled":
                inp = n.inputs.get("Base Color")
                if inp is not None and not inp.is_linked:
                    c = inp.default_value
                    return (float(c[0]), float(c[1]), float(c[2]), 1.0)
            if n.bl_idname == "ShaderNodeGroup" and n.node_tree is not None:
                inp = n.inputs.get("Diffuse Color") or n.inputs.get("Base Color")
                if inp is not None and not inp.is_linked:
                    c = inp.default_value
                    return (float(c[0]), float(c[1]), float(c[2]), 1.0)
    mm = getattr(material, "mmd_material", None)
    if mm is not None and hasattr(mm, "diffuse_color"):
        c = mm.diffuse_color
        return (float(c[0]), float(c[1]), float(c[2]), 1.0)
    try:
        c = material.diffuse_color
        return (float(c[0]), float(c[1]), float(c[2]), 1.0)
    except Exception:
        return (0.8, 0.8, 0.8, 1.0)


def _material_orig_alpha(material):
    """Extract original material scalar alpha (default 1.0)."""
    if material is None:
        return 1.0
    try:
        if _KEY_ORIG_ALPHA in material:
            return max(0.0, min(1.0, float(material[_KEY_ORIG_ALPHA])))
    except Exception:
        pass
    mm = getattr(material, "mmd_material", None)
    if mm is not None and hasattr(mm, "alpha"):
        try:
            return max(0.0, min(1.0, float(mm.alpha)))
        except Exception:
            pass
    tree = getattr(material, "node_tree", None)
    if tree is not None:
        for n in tree.nodes:
            if n.bl_idname == "ShaderNodeBsdfPrincipled":
                inp = n.inputs.get("Alpha")
                if inp is not None and not inp.is_linked:
                    try:
                        return max(0.0, min(1.0, float(inp.default_value)))
                    except Exception:
                        pass
            if n.bl_idname == "ShaderNodeGroup":
                inp = n.inputs.get("Alpha")
                if inp is not None and not inp.is_linked:
                    try:
                        return max(0.0, min(1.0, float(inp.default_value)))
                    except Exception:
                        pass
    return 1.0


def _material_orig_emission(material):
    """Extract original Principled BSDF emission color*strength before clearing nodes."""
    if material is None:
        return (0.0, 0.0, 0.0)
    try:
        if _KEY_ORIG_EMIT in material:
            v = tuple(float(x) for x in material[_KEY_ORIG_EMIT][:3])
            if len(v) == 3:
                return v
    except Exception:
        pass
    tree = getattr(material, "node_tree", None)
    if tree is not None:
        for n in tree.nodes:
            if n.bl_idname == "ShaderNodeBsdfPrincipled":
                em_inp = n.inputs.get("Emission Color") or n.inputs.get("Emission")
                st_inp = n.inputs.get("Emission Strength")
                if em_inp is not None and not em_inp.is_linked:
                    try:
                        c = em_inp.default_value
                        st = float(st_inp.default_value) if (st_inp is not None and not st_inp.is_linked) else 1.0
                        r, g, b_v = float(c[0]), float(c[1]), float(c[2])
                        # Ignore FBX importer's default unlinked pure-white Emission (1,1,1) * 1.0
                        if r >= 0.98 and g >= 0.98 and b_v >= 0.98 and st <= 1.01:
                            continue
                        if st > 0.01 and max(r, g, b_v) > 0.01:
                            return (r * st, g * st, b_v * st)
                    except Exception:
                        pass
    return (0.0, 0.0, 0.0)


def classify_material(material):
    """Classify *material* into one of 12 standalone Endfield classes or None."""
    if _is_ignored_material(material):
        return None
    name = str(getattr(material, "name", "") or "")
    low = name.lower()
    bp = _material_base_path(material)
    bimg = None if bp else _material_base_image(material)
    tok = os.path.basename(bp).lower() if bp else (str(getattr(bimg, "name", "") or "").lower() if bimg else "")

    if _has_hint(low, _EYE_SHADOW_HINTS) or ("影" in name and ("目" in name or "眼" in name)):
        return "eye_shadow"
    if (
        _has_hint(low, _HAIR_SHADOW_HINTS)
        or ("影" in name and ("发" in name or "髮" in name or "髪" in name or "面具" in name or "帽" in name))
        or (("影" in name or "shadow" in low) and bp is None and bimg is None)
    ):
        return "hair_shadow"
    if _has_hint(low, _BROW_LASH_HINTS):
        return "brow_lash"
    if _has_hint(low, _OTHER_HINTS) or name.strip() == "口":
        return "other"
    if _has_hint(low, _EYE_HL_HINTS) or ("高光" in name and any(k in low for k in ("目", "眼", "瞳", "eye", "iris"))):
        return "eye_hl"
    if _has_hint(low, _SCLERA_HINTS):
        return "sclera"
    if _has_hint(low, _NON_EYE_ACC_HINTS):
        return "cloth"
    if _has_hint(low, _EYE_HINTS) and not any(k in name for k in ("网目", "網目")):
        return "eye"
    if _has_hint(low, _TIGHTS_HINTS):
        return "tights"
    if _has_hint(low, _HAIR_ACC_HINTS):
        return "cloth"
    if _has_hint(low, _HAIR_HINTS) and not _SKIP_HAIR_RE.search(low):
        return "hair"
    if _has_hint(low, _NON_FACE_MASK_HINTS):
        return "cloth"
    if _has_hint(low, _CLOTH_HINTS):
        return "cloth"
    if (_has_hint(low, _FACE_HINTS) or _HEAD_WORD_RE.search(low)) and not (
        tok and any(k in tok for k in ("cloth", "armor", "weapon", "prop", "acc", "hair", "body")) and "face" not in tok and "head" not in tok
    ):
        return "face"
    if _has_hint(low, _SKIN_HINTS):
        if tok and any(k in tok for k in ("cloth", "dress", "coat", "jacket", "披肩", "crystal", "gauze")) and not any(k in tok for k in ("skin", "body", "肌", "体")):
            return "cloth"
        return "skin"

    # Texture-name fallback (works on both disk paths and packed image names)
    if tok:
        if "hair" in tok:
            return "hair"
        if "iris" in tok or "eye" in tok:
            return "eye"
        if "face" in tok or "head" in tok:
            return "face"
        if "cloth" in tok:
            return "cloth"
        if "body" in tok or "skin" in tok:
            return "skin"
    return "cloth"


# --------------------------------------------------------------------------
# Model-owned texture discovery (strictly inside model dir + sibling "other*")
# --------------------------------------------------------------------------
def _aux_dirs(base_path):
    if not base_path:
        return []
    key = ("dirs", os.path.normcase(os.path.dirname(base_path)))
    cached = _DIR_CACHE.get(key)
    if cached is not None:
        return cached
    d = os.path.dirname(base_path)
    parent = os.path.dirname(d)
    dirs = [d]
    for root in (parent, d):
        try:
            for nm in sorted(os.listdir(root)):
                p = os.path.join(root, nm)
                if os.path.isdir(p) and p not in dirs and "other" in nm.lower():
                    dirs.append(p)
        except Exception:
            pass
    _DIR_CACHE[key] = dirs
    return dirs


def _find_aux_textures(base_path, suffixes):
    out = {}
    if not base_path:
        return out
    key = ("aux", os.path.normcase(base_path), tuple(suffixes))
    cached = _DIR_CACHE.get(key)
    if cached is not None:
        return cached
    stem, ext = os.path.splitext(os.path.basename(base_path))
    root = re.sub(r"_(?:d|diffuse|albedo|basecolor)$", "", stem, flags=re.I)
    for suf in suffixes:
        for dd in _aux_dirs(base_path):
            for e in dict.fromkeys((ext or ".png", ".png", ".PNG", ".tga", ".tif", ".exr", ".dds")):
                fp = os.path.join(dd, root + suf + e)
                if os.path.exists(fp):
                    out[suf] = fp
                    break
            if suf in out:
                break
    _DIR_CACHE[key] = out
    return out


def _find_other_tex_diffuse(base_path):
    if not base_path:
        return None
    fn = os.path.basename(base_path)
    d = os.path.dirname(base_path)
    for dd in _aux_dirs(base_path):
        if dd == d:
            continue
        fp = os.path.join(dd, fn)
        if os.path.exists(fp):
            return fp
    return None


def _find_common_texture(base_path, keywords):
    if not base_path:
        return None
    low_kws = tuple(k.lower() for k in keywords)
    # Shared texture folders can hold several T_actor_<id>_* sets. A foreign
    # character's ramp must never win just because its name sorts first.
    actor = _actor_id(base_path)
    key = ("common", os.path.normcase(os.path.dirname(base_path)), actor, low_kws)
    if key in _DIR_CACHE:
        return _DIR_CACHE[key]
    candidates = []
    for dd in _aux_dirs(base_path):
        try:
            files = sorted(os.listdir(dd))
        except Exception:
            continue
        for fn in files:
            low = fn.lower()
            if not low.endswith((".png", ".tga", ".tif", ".exr", ".dds")):
                continue
            if all(kw in low for kw in low_kws):
                owner = _actor_id(fn)
                if actor and owner and owner not in (actor, "common"):
                    continue
                fp = os.path.join(dd, fn)
                if os.path.isfile(fp):
                    priority = 0 if actor and owner == actor else 1 if owner == "common" else 2
                    candidates.append((priority, fp))
    found = min(candidates, key=lambda entry: entry[0])[1] if candidates else None
    _DIR_CACHE[key] = found
    return found


def _actor_id(path):
    match = re.match(r"t_actor_(.+?)_(?:body|face|hair|iris|cloth|skill|matcap|female|male)",
                     os.path.basename(path).lower())
    return match.group(1) if match else None


def _actor_face_map(material_name, actor_dirs):
    """Resolve unlinked FBX eye/brow slots using only this selection's actor maps."""
    hit = re.fullmatch(r"m_actor_(?:lod_)?(\w+?)_(iris|brow|lash)_(\d+)(?:\.\d+)?",
                       material_name.lower())
    if not hit:
        return None
    owner, part, index = hit.groups()
    roots = actor_dirs.get(owner, ())
    if len(roots) != 1:
        return None  # ambiguous copies of the same character in separate folders
    folder = next(iter(roots))
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return None
    # Many exports put the brows on the face atlas and omit a dedicated map.
    for role in ((part,) if part == "iris" else (part, "face")):
        pattern = re.compile(r"t_actor_" + re.escape(owner) + "_" + role +
                             r"_(\d+)_d\.(?:png|tga|tiff?|dds|exr|jpe?g)", re.I)
        matches = []
        for name in names:
            found = pattern.fullmatch(name)
            if found and os.path.isfile(os.path.join(folder, name)):
                path = os.path.join(folder, name)
                if found.group(1) == index:
                    return path
                matches.append(path)
        if len(matches) == 1:
            return matches[0]
    return None


def _hair_cards(actor, stats, aux):
    # Layered fur and lace share a cutout atlas. Main hair has an HN
    # direction map and/or a strand ramp, even with grey scatter alpha.
    return (actor and stats[1] >= 0.005 and "_N" in aux
            and not any(k in aux for k in ("_HN", "_ST", "_RS")))


def _is_actor_map(image, part):
    if image is None:
        return False
    name = os.path.basename(image.filepath or image.name).lower()
    return bool(re.search(r"(?:^|_)t_actor_.+_" + part + r"_\d+_d\.", name))


def _load_image(path, non_color=True, alpha_mode="STRAIGHT"):
    if not path or not os.path.exists(path):
        return None
    want_cs = "Non-Color" if non_color else "sRGB"
    norm = os.path.normcase(os.path.abspath(path))
    h8 = hashlib.blake2b(norm.encode("utf-8", "replace"), digest_size=4).hexdigest()
    # Do not change the alpha interpretation of another material's image.
    role = "NC" if non_color else "SRGB"
    if alpha_mode != "STRAIGHT":
        role += "_" + alpha_mode
    prefix = "EF_%s_%s_" % (role, h8)
    tag = prefix + os.path.basename(path)[:38].encode("utf8")[:63-len(prefix)].decode("utf8", "ignore")
    img = bpy.data.images.get(tag)
    if img is None:
        try:
            img = bpy.data.images.load(path, check_existing=False)
            img.name = tag
        except Exception:
            return None
    try:
        img.colorspace_settings.name = want_cs
    except Exception:
        pass
    try:
        img.alpha_mode = alpha_mode
    except Exception:
        pass
    return img


def _file_stem_tag(path):
    if not path:
        return "default"
    if hasattr(path, "name"):
        raw = str(path.name)
        stem = os.path.splitext(os.path.basename(raw))[0]
    else:
        raw = os.path.normcase(os.path.abspath(str(path)))
        stem = os.path.splitext(os.path.basename(str(path)))[0]
    h6 = hashlib.blake2b(raw.encode("utf-8", "replace"), digest_size=3).hexdigest()
    clean = re.sub(r"[^A-Za-z0-9_]+", "_", stem)[:24] or "tex"
    return "%s_%s" % (clean, h6)


# --------------------------------------------------------------------------
# Fast cached NumPy image analyzers (foreach_get, <1 ms per image)
# --------------------------------------------------------------------------
def _read_pixels_np(img):
    """Read image pixels as float32 (H, W, 4) using fast C foreach_get."""
    import numpy as _np
    w, h = int(img.size[0]), int(img.size[1])
    if w <= 0 or h <= 0:
        return None
    buf = _np.empty(w * h * 4, dtype=_np.float32)
    img.pixels.foreach_get(buf)
    return buf.reshape(h, w, 4)


def _image_alpha_stats(img):
    """Return cached (min_a, zero_frac, mid_frac) for *img*."""
    if img is None:
        return (1.0, 0.0, 0.0)
    try:
        w, h = int(img.size[0]), int(img.size[1])
    except Exception:
        return (1.0, 0.0, 0.0)
    key = ("alpha", img.name, w, h)
    if key in _IMG_STAT_CACHE:
        return _IMG_STAT_CACHE[key]
    res = (1.0, 0.0, 0.0)
    try:
        arr = _read_pixels_np(img)
        if arr is not None:
            step = max(1, min(w, h) // 256)
            a = arr[::step, ::step, 3]
            min_a = float(a.min())
            zero_frac = float((a < 0.06).mean())
            mid_frac = float(((a >= 0.06) & (a < 0.94)).mean())
            res = (min_a, zero_frac, mid_frac)
    except Exception:
        res = (1.0, 0.0, 0.0)
    _IMG_STAT_CACHE[key] = res
    return res


def _packed_actor_slot(name, path):
    """Recognize raw actor FBX slots, including slots sharing a numbered atlas."""
    if not path:
        return None
    hit = re.fullmatch(r"m_actor_(?:lod_)?(\w+?)_(body|face|hair|iris|cloth)_\d+(?:\.\d+)?",
                       name.lower())
    if not hit:
        return None
    owner, part = hit.groups()
    if re.fullmatch(r"t_actor_" + re.escape(owner) + "_" + part + r"_\d+_d\.\w+",
                    os.path.basename(path).lower()):
        return part
    return None


def _actor_cloth_record(name, base_path):
    """Only consult the matching material slot in this actor's own export."""
    if not base_path:
        return None
    owner = _actor_id(base_path)
    if not owner or owner == "common" or not re.fullmatch(r"\w+", owner):
        return None
    slot = re.fullmatch(r"(?:m_actor_(?:lod_)?" + re.escape(owner)
                        + r"_)?cloth[_ ]?(\d{1,3})(?:\.\d+)?", name.lower())
    if not slot:
        return None
    folder = os.path.dirname(base_path)
    if os.path.basename(folder).lower() in ("textures", "tex", "texture"):
        folder = os.path.dirname(folder)
    record = os.path.join(folder, "materials", "M_actor_%s_cloth_%02d.json" %
                          (owner, int(slot.group(1))))
    try:
        with open(record, "rb") as f:
            values = json.loads(f.read(1024 * 1024))["m_SavedProperties"]["m_Floats"]
        return values if isinstance(values, dict) else None
    except (ValueError, TypeError, OSError, KeyError, AttributeError, RecursionError, OverflowError):
        return None


def _actor_clip(values):
    if not values:
        return None
    if values.get("_EnableAlphaTest") == 1:
        try:
            threshold = float(values.get("_AlphaClipThreshold", 0.5))
            return threshold if 0.0 < threshold < 1.0 else None
        except (ValueError, TypeError, OverflowError):
            return None
    if values.get("_EnableAlphaTest") == 0 and values.get("_DstBlend") == 0:
        return 0.0
    return None


def _actor_cloth_options(name, base_path):
    return _actor_clip(_actor_cloth_record(name, base_path))


def _skill_slot(name, path):
    return bool(path and re.fullmatch(r"t_actor_\w+_skill_\d+_d\.\w+",
                os.path.basename(path).lower()) and
                re.search(r"skill|技能", name, re.I))


def _packed_cloth_mask(stats):
    # Cutouts have opaque islands. A predominantly dark, graded channel
    # with almost no opaque texels is material data in these raw FBX atlases.
    _, zero, mid = stats
    return zero >= 0.25 and mid >= 0.05 and zero + mid >= 0.98


def _iris_mask_mode(image):
    """An opaque copy of the albedo is not an emission mask."""
    if image is None:
        return None
    key = ("iris", image.name, tuple(image.size))
    if key not in _IMG_STAT_CACHE:
        mode = None
        try:
            pixels = _read_pixels_np(image)
            if pixels is not None:
                alpha = pixels[::max(1, pixels.shape[0] // 256),
                               ::max(1, pixels.shape[1] // 256), 3]
                if float(alpha.max() - alpha.min()) > 0.04:
                    # A sparse dark pattern on a white field is an inverse
                    # mask. A few transparent texels in the margins are not
                    # sufficient evidence to treat the whole iris as luminous.
                    inverse = ("invert" in image.name.lower()
                               or float((alpha > 0.92).mean()) > 0.52)
                    mode = "inverse" if inverse else "direct"
        except (ValueError, RuntimeError, ImportError, ReferenceError):
            pass
        _IMG_STAT_CACHE[key] = mode
    return _IMG_STAT_CACHE[key]


def _image_has_micro_sheen(p_img):
    """True only when P.Alpha carries high-frequency fabric stripe variation."""
    if p_img is None:
        return False
    try:
        w, h = int(p_img.size[0]), int(p_img.size[1])
    except Exception:
        return False
    key = ("sheen", p_img.name, w, h)
    if key in _IMG_STAT_CACHE:
        return _IMG_STAT_CACHE[key]
    has_sheen = False
    try:
        arr = _read_pixels_np(p_img)
        if arr is not None and w >= 16 and h >= 16:
            step = max(1, min(w, h) // 512)
            a = arr[::step, ::step, 3]
            if a.shape[0] >= 4 and a.shape[1] >= 4:
                avg4 = 0.25 * (a[1:-1, :-2] + a[1:-1, 2:] + a[:-2, 1:-1] + a[2:, 1:-1])
                hp = (a[1:-1, 1:-1] - avg4) - 0.008
                energy = float((hp * (hp > 0.0)).mean())
                has_sheen = energy > 0.00045
    except Exception:
        has_sheen = False
    _IMG_STAT_CACHE[key] = has_sheen
    return has_sheen


def _analyze_hair_rs(rs_img):
    """Auto-detect active highlight ramp (u_lo, u_span) from any hair *_RS LUT."""
    default_range = (0.48, 0.16)
    if rs_img is None:
        return default_range
    try:
        w, h = int(rs_img.size[0]), int(rs_img.size[1])
    except Exception:
        return default_range
    key = ("rs", rs_img.name, w, h)
    if key in _IMG_STAT_CACHE:
        return _IMG_STAT_CACHE[key]
    res = default_range
    try:
        import numpy as _np
        arr = _read_pixels_np(rs_img)
        if arr is not None and w >= 16 and h >= 1:
            # Blender row 0 is bottom (V=0); V=0.84 -> row int(0.84*(h-1))
            y = int(_np.clip(round(0.84 * (h - 1)), 0, h - 1))
            row = arr[y, :, :3]
            luma = 0.2126 * row[:, 0] + 0.7152 * row[:, 1] + 0.0722 * row[:, 2]
            i0 = int(0.15 * (w - 1))
            i1 = int(0.96 * (w - 1))
            sub_l = luma[i0:i1 + 1]
            sub_rgb = row[i0:i1 + 1]
            max_l = float(sub_l.max())
            if max_l > 0.05:
                # Pick first strong peak before red-overshoot tail (e.g. 09_RS)
                r_ex = sub_rgb[:, 0] - sub_rgb[:, 1]
                cand = _np.where((sub_l >= 0.85 * max_l) & (r_ex <= 0.15 * max_l))[0]
                if len(cand) > 0:
                    peak_rel = int(cand[0])
                else:
                    cand92 = _np.where(sub_l >= 0.92 * max_l)[0]
                    peak_rel = int(cand92[0]) if len(cand92) > 0 else int(_np.argmax(sub_l))
                # Walk left to find last dark pixel <= 40% max_l (lifts rs_u into bright ramp peak)
                left = _np.where(sub_l[:peak_rel + 1] <= 0.40 * max_l)[0]
                lo_rel = int(left[-1]) if len(left) > 0 else max(0, peak_rel - int(0.14 * (w - 1)))
                u_lo = (i0 + lo_rel) / float(w - 1)
                u_hi = (i0 + peak_rel) / float(w - 1)
                span = max(0.10, min(0.32, u_hi - u_lo))
                res = (float(max(0.0, min(0.85, u_lo))), float(span))
    except Exception:
        res = default_range
    _IMG_STAT_CACHE[key] = res
    return res


# --------------------------------------------------------------------------
# Standalone shader-node builder helpers
# --------------------------------------------------------------------------
def _clear_and_create_group(name, inputs, outputs):
    group = bpy.data.node_groups.get(name)
    if group is not None:
        for n in list(group.nodes):
            group.nodes.remove(n)
    else:
        group = bpy.data.node_groups.new(name, "ShaderNodeTree")
    # Other actors may still use this group during a build-tag upgrade.
    # Reuse public sockets so Blender preserves their identifiers and links.
    existing = {(io, s.name): s for io in ("INPUT", "OUTPUT")
                for s in mmt_compat.group_sockets(group, io)}
    for sname, stype, default in inputs:
        if ("INPUT", sname) in existing:
            continue
        sock = mmt_compat.add_group_socket(group, sname, "INPUT", stype)
        if sock is not None and default is not None:
            try:
                sock.default_value = default
            except Exception:
                pass
    for sname, stype in outputs:
        if ("OUTPUT", sname) not in existing:
            mmt_compat.add_group_socket(group, sname, "OUTPUT", stype)
    return group


class _Builder:
    """Compact node builder for standalone EF shader trees."""

    def __init__(self, tree):
        self.tree = tree
        self.nodes = tree.nodes
        self.links = tree.links
        self._i = 0

    def loc(self, col=None, row=None):
        if col is not None and row is not None:
            return (col, row)
        self._i += 1
        i = self._i
        return (-1900 + (i % 10) * 260, -100 - (i // 10) * 160)

    def math(self, op, label, a=None, b=None, c=None, clamp=False):
        n = self.nodes.new("ShaderNodeMath")
        n.operation = op
        n.use_clamp = clamp
        n.label = label
        n.location = self.loc()
        for idx, val in ((0, a), (1, b), (2, c)):
            if val is None or idx >= len(n.inputs):
                continue
            if hasattr(val, "is_output"):
                self.links.new(val, n.inputs[idx])
            else:
                n.inputs[idx].default_value = float(val)
        return n.outputs[0]

    def vmath(self, op, label, a=None, b=None, c=None):
        n = self.nodes.new("ShaderNodeVectorMath")
        n.operation = op
        n.label = label
        n.location = self.loc()
        for idx, val in ((0, a), (1, b), (2, c)):
            if val is None or idx >= len(n.inputs):
                continue
            if hasattr(val, "is_output"):
                self.links.new(val, n.inputs[idx])
            else:
                try:
                    n.inputs[idx].default_value = val
                except Exception:
                    pass
        return n

    def vdot(self, label, a, b):
        return self.vmath("DOT_PRODUCT", label, a, b).outputs["Value"]

    def vnorm(self, label, a):
        return self.vmath("NORMALIZE", label, a).outputs["Vector"]

    def vlerp(self, label, t_sock, va, vb):
        try:
            mx = self.nodes.new("ShaderNodeMix")
            mx.data_type = "VECTOR"
            mx.clamp_factor = True
            mx.label = label + " Mix"
            mx.location = self.loc()
            if hasattr(t_sock, "is_output"):
                self.links.new(t_sock, mx.inputs[0])
            else:
                mx.inputs[0].default_value = float(t_sock)
            self.links.new(va, mx.inputs[4])
            self.links.new(vb, mx.inputs[5])
            return self.vnorm(label, mx.outputs[1])
        except Exception:
            pass
        ti = self.math("SUBTRACT", label + " Inv", 1.0, t_sock, clamp=True)
        vt = self.nodes.new("ShaderNodeCombineXYZ"); vt.location = self.loc()
        vi = self.nodes.new("ShaderNodeCombineXYZ"); vi.location = self.loc()
        for i in range(3):
            self.links.new(t_sock, vt.inputs[i])
            self.links.new(ti, vi.inputs[i])
        pa = self.vmath("MULTIPLY", label + " A", va, vi.outputs[0]).outputs["Vector"]
        pb = self.vmath("MULTIPLY", label + " B", vb, vt.outputs[0]).outputs["Vector"]
        sm = self.vmath("ADD", label + " Sum", pa, pb).outputs["Vector"]
        return self.vnorm(label, sm)

    def mix(self, mode, label, fac, a_sock=None, a_val=None, b_sock=None, b_val=None, clamp_factor=True):
        # Always use ShaderNodeMix (RGBA) in shader node trees (never CompositorNodeMixRGB!)
        node = self.nodes.new("ShaderNodeMix")
        node.data_type = "RGBA"
        node.blend_type = mode
        node.label = label
        node.location = self.loc()
        if hasattr(node, "clamp_factor"):
            node.clamp_factor = clamp_factor
        f_sock = node.inputs[0]
        a_in = node.inputs[6]
        b_in = node.inputs[7]
        out_s = node.outputs[2]
        if hasattr(fac, "is_output"):
            self.links.new(fac, f_sock)
        else:
            f_sock.default_value = float(fac)
        if a_sock is not None:
            self.links.new(a_sock, a_in)
        elif a_val is not None:
            a_in.default_value = tuple(a_val) + ((1.0,) if len(a_val) == 3 else ())
        if b_sock is not None:
            self.links.new(b_sock, b_in)
        elif b_val is not None:
            b_in.default_value = tuple(b_val) + ((1.0,) if len(b_val) == 3 else ())
        return out_s

    def lerp_rgb(self, label, t_sock, c_a, c_b):
        return self.mix("MIX", label, t_sock, a_sock=c_a, b_sock=c_b)

    def mul(self, label, a, b):
        return self.math("MULTIPLY", label, a, b, clamp=True)

    def sstep(self, sock, lo, hi, label):
        n = self.nodes.new("ShaderNodeMapRange")
        n.label = label
        n.location = self.loc()
        n.clamp = True
        try:
            n.interpolation_type = "SMOOTHSTEP"
        except Exception:
            pass
        if hasattr(sock, "is_output"):
            self.links.new(sock, n.inputs["Value"])
        else:
            n.inputs["Value"].default_value = float(sock)
        if hasattr(lo, "is_output"):
            self.links.new(lo, n.inputs["From Min"])
        else:
            n.inputs["From Min"].default_value = float(lo)
        if hasattr(hi, "is_output"):
            self.links.new(hi, n.inputs["From Max"])
        else:
            n.inputs["From Max"].default_value = float(hi)
        n.inputs["To Min"].default_value = 0.0
        n.inputs["To Max"].default_value = 1.0
        return n.outputs["Result"]

    def rgb3(self, val, label):
        n = self.nodes.new("ShaderNodeCombineColor")
        n.label = label
        n.location = self.loc()
        for i in range(3):
            if hasattr(val, "is_output"):
                self.links.new(val, n.inputs[i])
            else:
                n.inputs[i].default_value = float(val)
        return n.outputs[0]

    def luma(self, col_sock, label="Luma"):
        n = self.nodes.new("ShaderNodeRGBToBW")
        n.label = label
        n.location = self.loc()
        self.links.new(col_sock, n.inputs[0])
        return n.outputs[0]

    def soft_knee(self, col_sock, knee=0.82, roll=0.35, label="Soft Knee"):
        """Luminance-preserving highlight rolloff for bright non-Endfield albedos."""
        lum = self.luma(col_sock, label + " Luma")
        excess = self.math("MAXIMUM", label + " Excess", self.math("SUBTRACT", label + " Sub", lum, knee), 0.0)
        comp = self.math("DIVIDE", label + " Comp", excess, self.math("ADD", label + " Den", excess, roll))
        new_l = self.math("MULTIPLY_ADD", label + " NewL", comp, 1.0 - knee, knee)
        scale = self.math("DIVIDE", label + " Scale", new_l, self.math("MAXIMUM", label + " SafeL", lum, 1e-4))
        over = self.math("GREATER_THAN", label + " Over", lum, knee)
        eff_scale = self.math("MULTIPLY_ADD", label + " EffS", over, self.math("SUBTRACT", label + " SD", scale, 1.0), 1.0)
        return self.mix("MULTIPLY", label + " Apply", 1.0, a_sock=col_sock, b_sock=self.rgb3(eff_scale, label + " RGB"))

    def tex(self, img, name, uv_sock=None, extension="REPEAT"):
        n = self.nodes.new("ShaderNodeTexImage")
        n.name = name
        n.label = name
        n.image = img
        n.location = self.loc()
        try:
            n.extension = extension
        except Exception:
            pass
        if uv_sock is not None:
            self.links.new(uv_sock, n.inputs["Vector"])
        return n

    def pair_normal(self, sx, sy, label, strength=1.0, flip_y=False):
        sy_use = self.math("SUBTRACT", label + " FY", 1.0, sy, clamp=True) if flip_y else sy
        nx = self.math("MULTIPLY_ADD", label + " X", sx, 2.0, -1.0)
        ny = self.math("MULTIPLY_ADD", label + " Y", sy_use, 2.0, -1.0)
        ssum = self.math("ADD", label + " S", self.math("MULTIPLY", label + " X2", nx, nx),
                         self.math("MULTIPLY", label + " Y2", ny, ny))
        nz = self.math("SQRT", label + " Z", self.math("SUBTRACT", label + " 1M", 1.0, ssum, clamp=True))
        nz_b = self.math("MULTIPLY_ADD", label + " ZB", nz, 0.5, 0.5)
        comb = self.nodes.new("ShaderNodeCombineColor")
        comb.label = label + " Comb"
        comb.location = self.loc()
        self.links.new(sx, comb.inputs[0])
        self.links.new(sy_use, comb.inputs[1])
        self.links.new(nz_b, comb.inputs[2])
        nm = self.nodes.new("ShaderNodeNormalMap")
        nm.label = label
        nm.space = "TANGENT"
        nm.location = self.loc()
        nm.inputs["Strength"].default_value = float(strength)
        self.links.new(comb.outputs[0], nm.inputs["Color"])
        return nm.outputs["Normal"]

    def skin_lut(self, lut_img, base_sock, label="Skin LUT"):
        """Fit a smooth C-inf 3x4 linear color matrix directly from the model's 1024x32 skin LUT.

        Eliminates hardware mipmap cyan contour seams at discrete 3D-LUT slice boundaries
        while staying 100% model-owned (zero external data).  Falls back to a fixed peach
        multiply if numpy or lut_img is unavailable.
        """
        W = None
        if lut_img is not None:
            try:
                import numpy as _np
                w_px, h_px = int(lut_img.size[0]), int(lut_img.size[1])
                lkey = (lut_img.name, w_px, h_px)
                if lkey in _LUT_CACHE:
                    W = _LUT_CACHE[lkey]
                elif w_px >= 1024 and h_px >= 32:
                    arr = _read_pixels_np(lut_img)
                    if arr is not None:
                        # Blender pixels[0] is bottom row -> flip vertically to match PIL row 0 (top)
                        lut = arr[::-1, :, :3].astype(_np.float64, copy=False)
                        def _samp(r, g, b):
                            s = b * 31.0
                            s0 = int(_np.clip(_np.floor(s), 0, 31))
                            s1 = min(31, s0 + 1)
                            f = s - s0
                            u = r * 31.0
                            v = (1.0 - g) * 31.0
                            def _sp(si):
                                x0 = int(_np.clip(u, 0, 31)); y0 = int(_np.clip(v, 0, 31))
                                x1 = min(31, x0 + 1); y1 = min(31, y0 + 1)
                                fx = u - x0; fy = v - y0
                                return ((lut[y0, si * 32 + x0] * (1.0 - fx) + lut[y0, si * 32 + x1] * fx) * (1.0 - fy) +
                                        (lut[y1, si * 32 + x0] * (1.0 - fx) + lut[y1, si * 32 + x1] * fx) * fy)
                            return _sp(s0) * (1.0 - f) + _sp(s1) * f
                        xs, ys = [], []
                        for r in _np.linspace(0.50, 0.92, 9):
                            for g in _np.linspace(0.38, 0.84, 9):
                                for b_c in _np.linspace(0.32, 0.80, 9):
                                    if r >= g - 0.05 and g >= b_c - 0.05:
                                        in_lin = _np.array([r, g, b_c], dtype=_np.float64) ** 2.2
                                        out_lin = _np.clip(_samp(r, g, b_c), 0.0, 1.0)
                                        xs.append([in_lin[0], in_lin[1], in_lin[2], 1.0])
                                        ys.append(out_lin)
                        if len(xs) >= 16:
                            X = _np.asarray(xs, dtype=_np.float64)
                            Y = _np.asarray(ys, dtype=_np.float64)
                            W, _, _, _ = _np.linalg.lstsq(X, Y, rcond=None)
                            _LUT_CACHE[lkey] = W
            except Exception:
                W = None

        if W is None:
            return self.mix("MULTIPLY", label + " Fallback", 1.0, a_sock=base_sock, b_val=(0.76, 0.55, 0.52))

        comb = self.nodes.new("ShaderNodeCombineColor")
        comb.label = label + " Matrix Out"
        comb.location = self.loc()
        for ci, ch in enumerate(("R", "G", "B")):
            w_vec = (float(W[0, ci]), float(W[1, ci]), float(W[2, ci]))
            bias = float(W[3, ci])
            dp = self.vdot(f"{label} Dot {ch}", base_sock, w_vec)
            val = self.math("ADD", f"{label} Bias {ch}", dp, bias, clamp=True)
            self.links.new(val, comb.inputs[ci])
        return comb.outputs[0]

    def live_vec(self, attr_name, label, default_val):
        _n, vec_out = mmt_compat.live_vector_node(self.tree, attr_name, label, self.loc())
        if vec_out is not None:
            return vec_out
        c = self.nodes.new("ShaderNodeCombineXYZ")
        c.label = label
        c.location = self.loc()
        for i, v in enumerate(default_val[:3]):
            c.inputs[i].default_value = float(v)
        return c.outputs[0]

    def live_params(self):
        p = self.live_vec(EF_LIVE_PARAMS, "EF Live Params", (DEFAULT_SHADOW_STRENGTH, DEFAULT_SKIN_SSS, DEFAULT_BANGS_SHADOW))
        sep = self.nodes.new("ShaderNodeSeparateXYZ")
        sep.label = "EF Params Split"
        sep.location = self.loc()
        self.links.new(p, sep.inputs["Vector"])
        return sep.outputs["X"], sep.outputs["Y"], sep.outputs["Z"]

    def studio_light(self, shadow):
        # Orthographic turntables need the same upper softbox in every
        # view. Retain real light response and return fully to scene-space
        # illumination as the artist increases the dynamic shadow control.
        key = self.nodes.new("ShaderNodeVectorTransform")
        key.location = self.loc()
        key.label = "Studio Key to World"
        key.vector_type = "VECTOR"
        key.convert_from = "CAMERA"
        key.convert_to = "WORLD"
        mmt_compat.socket_in(key, "Vector", "VECTOR").default_value = (-0.04, 0.86, -0.51)
        scene = self.live_vec(EF_LIVE_LIGHT, "EF Live Light", (-0.04, -0.36, 0.93))
        weight = self.math("MULTIPLY_ADD", "Scene Key Weight", shadow, 0.91, 0.09, clamp=True)
        direction = mmt_compat.socket_out(key, "Vector", "VECTOR")
        return self.vnorm("Studio Key Unit", self.vlerp("Key Direction", weight, direction, scene))

    def live_sun_info(self):
        v = self.live_vec(EF_LIVE_SUN_INFO, "EF Live Sun Info", (3.0, 0.6, 1.0))
        sep = self.nodes.new("ShaderNodeSeparateXYZ")
        sep.label = "EF Sun Info Split"
        sep.location = self.loc()
        self.links.new(v, sep.inputs["Vector"])
        return sep.outputs["X"], sep.outputs["Y"], sep.outputs["Z"]


def _finalize_tree(tree, tag_node=None):
    """Apply clean left-to-right topological layout and park build-tag node above."""
    try:
        mmt_layout.arrange(tree, column=240.0, row=165.0, force=True)
    except Exception:
        pass
    if tag_node is not None:
        try:
            ys = [float(n.location.y) for n in tree.nodes if n != tag_node and n.bl_idname != "NodeFrame"]
            xs = [float(n.location.x) for n in tree.nodes if n != tag_node and n.bl_idname != "NodeFrame"]
            if xs and ys:
                tag_node.location = (min(xs), max(ys) + 210.0)
        except Exception:
            pass


# --------------------------------------------------------------------------
# Dedicated EF_Shader_* node group builders
# --------------------------------------------------------------------------
def _build_face_group(group_name, lut_img, cm_img, sdf_img, rd_img, hl_img, fn_img):
    group = _clear_and_create_group(
        group_name,
        (
            ("Base Color", "NodeSocketColor", (0.8, 0.7, 0.65, 1.0)),
            ("Face Alpha", "NodeSocketFloat", 1.0),
        ),
        (("Color", "NodeSocketColor"),),
    )
    b = _Builder(group)
    src = group.nodes.new("NodeGroupInput"); src.location = (-2500, 0)
    out = group.nodes.new("NodeGroupOutput"); out.location = (2500, 0)
    tag = group.nodes.new("ShaderNodeValue"); tag.label = EF_BUILD_TAG; tag.location = (-2500, 320)

    base = src.outputs["Base Color"]
    face_a = src.outputs["Face Alpha"]
    shadow_s, skin_sss, _bangs_s = b.live_params()

    geo = group.nodes.new("ShaderNodeNewGeometry"); geo.location = (-2500, -320)
    n_geo = geo.outputs["Normal"]
    v_dir = geo.outputs["Incoming"]  # surface -> camera
    tc = group.nodes.new("ShaderNodeTexCoord"); tc.location = (-2500, -560)
    uv = tc.outputs["UV"]
    uv_sep = group.nodes.new("ShaderNodeSeparateXYZ"); uv_sep.location = (-2260, -560)
    group.links.new(uv, uv_sep.inputs["Vector"])

    l_unit = b.vnorm("Face Light Unit", b.live_vec(EF_LIVE_LIGHT, "EF Live Light", (-0.04, -0.36, 0.93)))
    h_fwd = b.vnorm("Head Fwd", b.live_vec(EF_LIVE_HEAD_FWD, "EF Head Fwd", (0.0, -1.0, 0.0)))

    # Project vectors onto horizontal XY plane for view-aligned Fresnel & SDF mirror
    def xy_norm(vec, label):
        s = group.nodes.new("ShaderNodeSeparateXYZ"); s.location = b.loc()
        group.links.new(vec, s.inputs["Vector"])
        c = group.nodes.new("ShaderNodeCombineXYZ"); c.location = b.loc()
        group.links.new(s.outputs["X"], c.inputs["X"])
        group.links.new(s.outputs["Y"], c.inputs["Y"])
        c.inputs["Z"].default_value = 0.0001
        return b.vnorm(label, c.outputs["Vector"])

    v_xy = xy_norm(v_dir, "Face View XY")
    fwd_xy = xy_norm(h_fwd, "Head Fwd XY")

    view_align = b.vdot("Face View Align", v_xy, fwd_xy)
    view_front = b.math("ADD", "Face View Front", view_align, 0.5, clamp=True)
    ndv_geo = b.math("MAXIMUM", "Face N.V", b.vdot("Face NdV Raw", n_geo, v_dir), 0.0, clamp=True)

    # 1. cm_M.RGBA view-aligned Fresnel fake subsurface (zhihu_clean.md)
    if cm_img is not None:
        cm_n = b.tex(cm_img, "ef_aux_cm", uv, extension="EXTEND")
        cm_s = group.nodes.new("ShaderNodeSeparateColor"); cm_s.label = "Face CM Split"; cm_s.location = b.loc()
        group.links.new(cm_n.outputs["Color"], cm_s.inputs[0])
        cm_r, cm_g, cm_b = cm_s.outputs[0], cm_s.outputs[1], cm_s.outputs[2]
        cm_a = cm_n.outputs["Alpha"]
    else:
        u_dist = b.math("ABSOLUTE", "Face U Dist", b.math("SUBTRACT", "Face U Off", uv_sep.outputs["X"], 0.5))
        cm_r = b.sstep(u_dist, 0.10, 0.32, "Face CM R Fallback")
        cm_g = b.math("ADD", "Face CM G Zero", 0.0, 0.0, clamp=True)
        cm_b = b.math("ADD", "Face CM B Zero", 0.0, 0.0, clamp=True)
        cm_a = b.math("ADD", "Face CM A Zero", 0.0, 0.0, clamp=True)

    vf_mix = b.math("MULTIPLY_ADD", "Face View Gate", cm_g, b.math("SUBTRACT", "VF Delta", 1.0, view_front), view_front, clamp=True)
    fres_mask = b.mul("Face Fresnel Mask", cm_r, vf_mix)
    edge_int = b.math("MULTIPLY_ADD", "Face Edge Intensity", cm_b, 0.55, 0.95)  # mix(0.95, 1.50, cm.b)
    fres_pow = b.math("POWER", "Face Fres Pow", b.math("SUBTRACT", "Face 1-NdV", 1.0, ndv_geo, clamp=True), 0.85)
    fres_gain = 1.08 if lut_img is not None else 0.45
    fres_raw = b.math("MULTIPLY", "Face Fres Term", fres_pow, fres_gain)
    fres_w = b.mul("Face Fresnel Weight", b.mul("Face Fres ME", fres_raw, b.math("MULTIPLY", "Face Fres Mask*Int", fres_mask, edge_int)), skin_sss)
    diff_base = b.lerp_rgb("Face Fresnel SSS", fres_w, base, b.mix("MULTIPLY", "Face SSS Tint", 1.0, a_sock=base, b_val=(0.73, 0.52, 0.53)))

    # 2. Dual-channel horizontal-mirrored SDF + ear normal + RD ramp
    if sdf_img is not None:
        h_right = b.vnorm("Head Right", b.live_vec(EF_LIVE_HEAD_RIGHT, "EF Head Right", (1.0, 0.0, 0.0)))
        rgt_xy = xy_norm(h_right, "Head Right XY")
        l_xy = xy_norm(l_unit, "Light XY")
        lx = b.vdot("Face Light X", l_xy, rgt_xy)
        lz = b.vdot("Face Light Z", l_xy, fwd_xy)
        is_right = b.math("GREATER_THAN", "Face Light Right", lx, 0.0)
        bias_center = b.math("MULTIPLY", "Face Bias Center", lz, 0.5)
        bias_range = b.math("MAXIMUM", "Face Bias Range", b.math("SUBTRACT", "Face BR Raw", 0.5, bias_center), 0.001, clamp=True)
        step_lo = b.math("MAXIMUM", "Face SDF Lo", b.math("MULTIPLY_ADD", "Face SDF Lo Raw", bias_range, 2.0, -1.0), 0.0, clamp=True)
        step_hi = b.math("MINIMUM", "Face SDF Hi", b.math("MULTIPLY", "Face SDF Hi Raw", bias_range, 2.0), 1.0, clamp=True)
        u_flip = b.math("SUBTRACT", "Face SDF U Flip", 1.0, uv_sep.outputs["X"], clamp=True)
        u_sdf = b.math("MULTIPLY_ADD", "Face SDF U Pick", is_right, b.math("SUBTRACT", "Face SDF U D", uv_sep.outputs["X"], u_flip), u_flip, clamp=True)
        sdf_uv = group.nodes.new("ShaderNodeCombineXYZ"); sdf_uv.location = b.loc()
        group.links.new(u_sdf, sdf_uv.inputs["X"])
        group.links.new(uv_sep.outputs["Y"], sdf_uv.inputs["Y"])
        sdf_n = b.tex(sdf_img, "ef_aux_sdf", sdf_uv.outputs["Vector"], extension="EXTEND")
        sdf_s = group.nodes.new("ShaderNodeSeparateColor"); sdf_s.label = "Face SDF Split"; sdf_s.location = b.loc()
        group.links.new(sdf_n.outputs["Color"], sdf_s.inputs[0])
        sdf_val = b.math("MULTIPLY", "Face SDF RG Avg", b.math("ADD", "Face SDF R+G", sdf_s.outputs[0], sdf_s.outputs[1]), 0.5, clamp=True)
        toon_sdf = b.math("ADD", "Face SDF Toon", b.sstep(sdf_val, step_lo, step_hi, "Face SDF Smoothstep"),
                          b.math("MAXIMUM", "Face Bias Pos", bias_center, 0.0), clamp=True)
    else:
        toon_sdf = b.math("MULTIPLY_ADD", "Face SDF Fallback", b.vdot("Face Fallback NdL", n_geo, l_unit), 0.5, 0.5, clamp=True)

    # Ear region (cm_M.g = 1) mixes real face_01_N half-Lambert with toon_sdf
    if fn_img is not None:
        fn_n = b.tex(fn_img, "ef_aux_fn", uv, extension="REPEAT")
        fn_s = group.nodes.new("ShaderNodeSeparateColor"); fn_s.location = b.loc()
        group.links.new(fn_n.outputs["Color"], fn_s.inputs[0])
        n_ear = b.pair_normal(fn_s.outputs[0], fn_s.outputs[1], "Face Ear Normal", strength=0.85, flip_y=False)
        hl_ear = b.math("MULTIPLY_ADD", "Face Ear HL", b.vdot("Ear NdL", n_ear, l_unit), 0.5, 0.5, clamp=True)
        toon_sdf = b.math("MULTIPLY_ADD", "Face Ear Blend", cm_g, b.math("SUBTRACT", "Ear Delta", hl_ear, toon_sdf), toon_sdf, clamp=True)

    # Studio mode (ef_shadow_strength=0) keeps face brightly lit; 1.0 gives full dynamic SDF cel-cut
    u_soft = b.math("MULTIPLY_ADD", "Face Soft U", toon_sdf, 0.25, 0.88, clamp=True)
    ramp_u = b.math("MULTIPLY_ADD", "Face Ramp U", shadow_s, b.math("SUBTRACT", "Face Ramp D", toon_sdf, u_soft), u_soft, clamp=True)

    if rd_img is not None:
        rd_uv = group.nodes.new("ShaderNodeCombineXYZ"); rd_uv.location = b.loc()
        group.links.new(ramp_u, rd_uv.inputs["X"])
        rd_uv.inputs["Y"].default_value = 0.5
        rd_n = b.tex(rd_img, "ef_aux_face_rd", rd_uv.outputs["Vector"], extension="EXTEND")
        rd_rgb = rd_n.outputs["Color"]
        rd_a = rd_n.outputs["Alpha"]
    else:
        rd_rgb = b.mix("MIX", "Face RD Fallback", ramp_u, a_val=(0.76, 0.52, 0.44), b_val=(1.0, 1.0, 1.0))
        rd_a = b.sstep(ramp_u, 0.25, 0.82, "Face RD Alpha Fallback")

    # 3. Real face_01_D.a + subtle nose bottom geometry AO + natural LUT shadow
    nose_ao_tex = b.math("DIVIDE", "Face D.a AO", b.math("SUBTRACT", "Face A Bias", face_a, 0.52, clamp=True), 0.48, clamp=True)
    ngeo_s = group.nodes.new("ShaderNodeSeparateXYZ"); ngeo_s.location = b.loc()
    group.links.new(n_geo, ngeo_s.inputs["Vector"])
    neg_nz = b.math("MULTIPLY", "Face Neg Nz", ngeo_s.outputs["Z"], -1.0)
    center_mask = b.math("SUBTRACT", "Face Center Mask", 1.0, cm_r, clamp=True)
    nose_geo = b.math("SUBTRACT", "Face Nose Geo AO", 1.0,
                      b.math("MULTIPLY", "Face Nose Geo W", b.mul("Face Nose Geo M", center_mask, b.sstep(neg_nz, 0.14, 0.58, "Face Nose Down")), 0.22),
                      clamp=True)
    nose_ao = b.math("MINIMUM", "Face Nose AO", nose_ao_tex, nose_geo, clamp=True)
    lit_mask = b.math("MINIMUM", "Face Lit Mask", rd_a, nose_ao, clamp=True)

    lut_dark = b.skin_lut(lut_img, base, label="Face Skin LUT")
    lut_l = b.luma(lut_dark, "Face LUT Luma")
    lut_sat = b.lerp_rgb("Face LUT Sat+20%", 1.15, b.rgb3(lut_l, "Face LUT Grey"), lut_dark)
    diff = b.lerp_rgb("Face Diff Blend", lit_mask, lut_sat, diff_base)

    # Luminance-conserving RD peach tint (subtle to avoid magenta shift)
    rd_s = group.nodes.new("ShaderNodeSeparateColor"); rd_s.location = b.loc()
    group.links.new(rd_rgb, rd_s.inputs[0])
    rd_max = b.math("MAXIMUM", "Face RD Max", b.math("MAXIMUM", "Face RD M1", rd_s.outputs[0], rd_s.outputs[1]), rd_s.outputs[2])
    rd_min = b.math("MINIMUM", "Face RD Min", b.math("MINIMUM", "Face RD m1", rd_s.outputs[0], rd_s.outputs[1]), rd_s.outputs[2])
    rd_chroma = b.math("SUBTRACT", "Face RD Chroma", rd_max, rd_min, clamp=True)
    tinted = b.mix("MULTIPLY", "Face RD Tint Mul", 1.0, a_sock=diff,
                   b_sock=b.mix("MIX", "Face RD Tint Mix", b.math("MULTIPLY", "Face RD Tint W", rd_chroma, 0.35, clamp=True), a_val=(1.0, 1.0, 1.0), b_sock=rd_rgb))
    lum_ratio = b.math("DIVIDE", "Face Lum Ratio", b.luma(diff, "Face Diff Luma"),
                       b.math("MAXIMUM", "Face Tint Luma", b.luma(tinted, "Face Tinted Luma"), 1e-3), clamp=False)
    lum_clamped = b.math("MINIMUM", "Face Lum Hi", b.math("MAXIMUM", "Face Lum Lo", lum_ratio, 0.88), 1.20)
    face_col = b.mix("MULTIPLY", "Face Lum Conserve", 1.0, a_sock=tinted, b_sock=b.rgb3(lum_clamped, "Face Lum RGB"))

    # 4. Porcelain balance matched to target #D6C6C3 + parallax lip specular + soft cheek/jaw rim
    porcelain_val = (1.10, 1.14, 1.25) if lut_img is not None else (1.19, 1.23, 1.44)
    face_col = b.mix("MULTIPLY", "Face Porcelain Grade", 1.0, a_sock=face_col, b_val=porcelain_val)

    if hl_img is not None:
        vcam = group.nodes.new("ShaderNodeVectorTransform")
        vcam.vector_type = "VECTOR"
        vcam.convert_from = "WORLD"
        vcam.convert_to = "CAMERA"
        vcam.location = b.loc()
        group.links.new(v_dir, vcam.inputs["Vector"])
        vc_s = group.nodes.new("ShaderNodeSeparateXYZ"); vc_s.location = b.loc()
        group.links.new(vcam.outputs["Vector"], vc_s.inputs["Vector"])
        pu = b.math("MULTIPLY_ADD", "Lip Parallax U", vc_s.outputs["X"], 0.006, uv_sep.outputs["X"])
        pv = b.math("MULTIPLY_ADD", "Lip Parallax V", vc_s.outputs["Y"], 0.006, uv_sep.outputs["Y"])
        puv = group.nodes.new("ShaderNodeCombineXYZ"); puv.location = b.loc()
        group.links.new(pu, puv.inputs["X"])
        group.links.new(pv, puv.inputs["Y"])
        hl_n = b.tex(hl_img, "ef_aux_hlm", puv.outputs["Vector"], extension="EXTEND")
        hl_s = group.nodes.new("ShaderNodeSeparateColor"); hl_s.location = b.loc()
        group.links.new(hl_n.outputs["Color"], hl_s.inputs[0])
        lip_w = b.math("MULTIPLY", "Lip Spec W", hl_s.outputs[0], 1.65)
        face_col = b.mix("ADD", "Face Lip Spec Add", lip_w, a_sock=face_col, b_val=(1.0, 0.98, 0.98))

    face_up_gate = b.sstep(ngeo_s.outputs["Z"], -0.35, 0.15, "Face Rim Up Gate")
    jaw_fres = b.sstep(b.math("SUBTRACT", "Face Jaw 1-NV", 1.0, ndv_geo, clamp=True), 0.58, 0.92, "Face Jaw Rim Band")
    jaw_cm = b.math("MULTIPLY_ADD", "Face Jaw CM Gate", cm_a, 0.55, 0.45, clamp=True)
    jaw_rim = b.math("MULTIPLY", "Face Jaw Rim W", b.mul("Face Jaw Rim M", b.mul("Face Jaw Rim Up", jaw_fres, face_up_gate), jaw_cm), 0.055)
    face_col = b.mix("ADD", "Face Jaw Rim Add", jaw_rim, a_sock=face_col, b_val=(1.0, 0.97, 0.98))
    if lut_img is None:
        face_col = b.soft_knee(face_col, knee=0.80, roll=0.35, label="Face Soft Knee")

    group.links.new(face_col, out.inputs["Color"])
    _finalize_tree(group, tag)
    return group


def _build_skin_group(group_name, lut_img, rd_img):
    group = _clear_and_create_group(
        group_name,
        (
            ("Base Color", "NodeSocketColor", (0.8, 0.72, 0.68, 1.0)),
            ("Body Alpha", "NodeSocketFloat", 1.0),
            ("Normal", "NodeSocketVector", (0.0, 0.0, 0.0)),
            ("Normal Mix", "NodeSocketFloat", 0.0),
        ),
        (("Color", "NodeSocketColor"),),
    )
    b = _Builder(group)
    src = group.nodes.new("NodeGroupInput"); src.location = (-2500, 0)
    out = group.nodes.new("NodeGroupOutput"); out.location = (2500, 0)
    tag = group.nodes.new("ShaderNodeValue"); tag.label = EF_BUILD_TAG; tag.location = (-2500, 320)

    base = src.outputs["Base Color"]
    body_a = src.outputs["Body Alpha"]
    shadow_s, skin_sss, _bangs_s = b.live_params()
    sun_energy, world_bg_luma, is_eevee = b.live_sun_info()

    geo = group.nodes.new("ShaderNodeNewGeometry"); geo.location = (-2500, -320)
    n_geo = geo.outputs["Normal"]
    v_dir = geo.outputs["Incoming"]
    nmix = b.math("MAXIMUM", "Skin N Mix", src.outputs["Normal Mix"], 0.0, clamp=True)
    n_eff = b.vlerp("Skin Normal Eff", nmix, n_geo, src.outputs["Normal"])

    l_unit = b.studio_light(shadow_s)
    ndl = b.vdot("Skin NdL", n_eff, l_unit)
    ndl_geo = b.vdot("Skin Geo NdL", n_geo, l_unit)
    hl = b.math("MULTIPLY_ADD", "Skin Half Lambert", ndl, 0.5, 0.5, clamp=True)
    ndv_geo = b.math("MAXIMUM", "Skin Geo NdV", b.vdot("Skin Geo NdV Raw", n_geo, v_dir), 0.001, clamp=True)
    fres_geo = b.math("SUBTRACT", "Skin Geo Fres", 1.0, ndv_geo, clamp=True)

    # 1. Sample body_01_RD.png using normal-mapped Half-Lambert
    if lut_img is not None:
        u_soft = b.math("MULTIPLY_ADD", "Skin Soft U", hl, 0.82, 0.16, clamp=True)
    else:
        u_soft = b.math("MULTIPLY_ADD", "Skin Soft U", hl, 0.68, 0.24, clamp=True)
    u_body = b.math("MULTIPLY_ADD", "Skin Ramp U", shadow_s, b.math("SUBTRACT", "Skin U D", hl, u_soft), u_soft, clamp=True)
    if rd_img is not None:
        rd_uv = group.nodes.new("ShaderNodeCombineXYZ"); rd_uv.location = b.loc()
        group.links.new(u_body, rd_uv.inputs["X"])
        rd_uv.inputs["Y"].default_value = 0.5
        rd_n = b.tex(rd_img, "ef_aux_body_rd", rd_uv.outputs["Vector"], extension="EXTEND")
        rd_rgb = rd_n.outputs["Color"]
        rd_a = rd_n.outputs["Alpha"]
    else:
        rd_rgb = b.mix("MIX", "Skin RD Fallback", u_body, a_val=(0.76, 0.52, 0.44), b_val=(1.0, 1.0, 1.0))
        rd_a = b.sstep(u_body, 0.25, 0.82, "Skin RD Alpha Fallback")

    # 2. Real 3D EEVEE chin-cast-to-neck shadow (normalized by sun energy & world bg)
    dif_bsdf = group.nodes.new("ShaderNodeBsdfDiffuse")
    dif_bsdf.label = "Skin Cast Shadow Probe"
    dif_bsdf.location = b.loc()
    dif_bsdf.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    dif_bsdf.inputs["Roughness"].default_value = 1.0
    group.links.new(n_geo, dif_bsdf.inputs["Normal"])

    s2r = group.nodes.new("ShaderNodeShaderToRGB")
    s2r.label = "Skin Shadow To RGB"
    s2r.location = b.loc()
    group.links.new(dif_bsdf.outputs["BSDF"], s2r.inputs["Shader"])
    s2r_l = b.luma(s2r.outputs["Color"], "Skin Cast Raw Luma")

    sun_exp = b.math("MAXIMUM", "Skin Sun Exp",
                     b.math("DIVIDE", "Skin Sun Flux", b.math("MULTIPLY", "Skin Sun NdL", sun_energy, b.math("MAXIMUM", "Skin Pos NdL", ndl_geo, 0.0, clamp=True)), math.pi),
                     0.06)
    cast_raw = b.math("DIVIDE", "Skin Cast Norm", b.math("SUBTRACT", "Skin Cast -BG", s2r_l, world_bg_luma), sun_exp, clamp=True)
    cast_smooth = b.sstep(cast_raw, 0.06, 0.78, "Skin Cast Smooth")
    sun_present = b.sstep(sun_energy, 0.05, 0.25, "Skin Sun Present")
    cast_gate = b.mul("Skin Cast Gate", b.mul("Skin Cast Sun Gate", is_eevee, sun_present), b.sstep(ndl_geo, 0.04, 0.18, "Skin Cast NdL Gate"))
    cast_vis = b.math("MULTIPLY_ADD", "Skin Cast Vis", cast_gate, b.math("SUBTRACT", "Skin Cast D", cast_smooth, 1.0), 1.0, clamp=True)
    cast_w = b.math("MULTIPLY", "Skin Cast Weight", shadow_s, 0.85, clamp=True)
    cast_eff = b.math("MULTIPLY_ADD", "Skin Cast Eff", cast_w, b.math("SUBTRACT", "Skin Cast Eff D", cast_vis, 1.0), 1.0, clamp=True)

    # Combine RD ramp alpha & cast shadow (plus very gentle garment-edge contact AO)
    skin_lit = b.math("MINIMUM", "Skin Lit Factor", rd_a, cast_eff, clamp=True)
    contact_ao_raw = b.math("DIVIDE", "Skin Contact AO Raw", b.math("SUBTRACT", "Skin A Bias", body_a, 0.15, clamp=True), 0.85, clamp=True)
    contact_ao = b.math("MULTIPLY_ADD", "Skin Contact AO", b.math("SUBTRACT", "Skin AO D", contact_ao_raw, 1.0), 0.10, 1.0, clamp=True)

    lut_dark = b.skin_lut(lut_img, base, label="Body Skin LUT")
    lut_l = b.luma(lut_dark, "Body LUT Luma")
    lut_sat = b.lerp_rgb("Body LUT Sat+20%", 1.12, b.rgb3(lut_l, "Body LUT Grey"), lut_dark)
    skin_shd = lut_sat
    diff = b.lerp_rgb("Body Diff Blend", skin_lit, skin_shd, base)

    # Chin/neck cast-shadow depth boost + gentle clothing edge contact AO (preserve warm rosy lut_sat hue)
    cast_dark = b.math("MULTIPLY_ADD", "Skin Cast Dark Scale", cast_eff, 0.14, 0.86, clamp=True)
    dark_mul = b.math("MULTIPLY", "Skin Dark Combined", cast_dark, contact_ao, clamp=True)
    diff = b.mix("MULTIPLY", "Skin Shadow Value Apply", 1.0, a_sock=diff, b_sock=b.rgb3(dark_mul, "Skin Dark RGB"))

    # Subtle luminance-conserving RD warmth (never turns magenta); on non-Endfield atlases gate by HSV skin mask
    skin_px = None
    if lut_img is None:
        sk_hsv = group.nodes.new("ShaderNodeSeparateColor")
        try:
            sk_hsv.mode = "HSV"
        except Exception:
            pass
        sk_hsv.location = b.loc()
        group.links.new(base, sk_hsv.inputs[0])
        h_low = b.math("SUBTRACT", "Skin H Low Inv", 1.0, b.sstep(sk_hsv.outputs[0], 0.12, 0.17, "Skin H Low"), clamp=True)
        h_high = b.sstep(sk_hsv.outputs[0], 0.88, 0.94, "Skin H High")
        h_warm = b.math("MAXIMUM", "Skin H Warm", h_low, h_high, clamp=True)
        s_lo = b.sstep(sk_hsv.outputs[1], 0.05, 0.12, "Skin S Lo")
        s_hi = b.math("SUBTRACT", "Skin S Hi Inv", 1.0, b.sstep(sk_hsv.outputs[1], 0.58, 0.72, "Skin S Hi"), clamp=True)
        v_lo = b.sstep(sk_hsv.outputs[2], 0.18, 0.30, "Skin V Lo")
        skin_px = b.mul("Skin HSV Mask", b.mul("Skin HS", h_warm, b.mul("Skin S Band", s_lo, s_hi)), v_lo)

    rd_s = group.nodes.new("ShaderNodeSeparateColor"); rd_s.location = b.loc()
    group.links.new(rd_rgb, rd_s.inputs[0])
    rd_max = b.math("MAXIMUM", "Skin RD Max", b.math("MAXIMUM", "Skin RD M1", rd_s.outputs[0], rd_s.outputs[1]), rd_s.outputs[2])
    rd_min = b.math("MINIMUM", "Skin RD Min", b.math("MINIMUM", "Skin RD m1", rd_s.outputs[0], rd_s.outputs[1]), rd_s.outputs[2])
    rd_chroma = b.math("SUBTRACT", "Skin RD Chroma", rd_max, rd_min, clamp=True)
    rd_tint_w = b.math("MULTIPLY", "Skin RD Tint W", rd_chroma, 0.25, clamp=True)
    if skin_px is not None:
        rd_tint_w = b.mul("Skin RD Tint Gated", rd_tint_w, skin_px)
    tinted = b.mix("MULTIPLY", "Skin RD Tint Mul", 1.0, a_sock=diff,
                   b_sock=b.mix("MIX", "Skin RD Tint Mix", rd_tint_w, a_val=(1.0, 1.0, 1.0), b_sock=rd_rgb))
    lum_ratio = b.math("DIVIDE", "Skin Lum Ratio", b.luma(diff, "Skin Diff Luma"),
                       b.math("MAXIMUM", "Skin Tint Luma", b.luma(tinted, "Skin Tinted Luma"), 1e-3), clamp=False)
    lum_clamped = b.math("MINIMUM", "Skin Lum Hi", b.math("MAXIMUM", "Skin Lum Lo", lum_ratio, 0.88), 1.20)
    skin_col = b.mix("MULTIPLY", "Skin Lum Conserve", 1.0, a_sock=tinted, b_sock=b.rgb3(lum_clamped, "Skin Lum RGB"))

    # Cool-ivory porcelain balance matched to target #DACAC7 + dual-zone edge SSS & pearl rim
    skin_porc = (1.09, 1.11, 1.19) if lut_img is not None else (1.06, 1.13, 1.22)
    skin_col = b.mix("MULTIPLY", "Skin Porcelain Grade", 1.0, a_sock=skin_col, b_val=skin_porc)
    wrap = b.sstep(ndv_geo, 0.14, 0.80, "Skin Limb Wrap")
    edge = b.math("SUBTRACT", "Skin Limb Edge", 1.0, wrap)
    if skin_px is not None:
        edge = b.mul("Skin Limb Mask", edge, skin_px)
    skin_col = b.mix("MULTIPLY", "Skin Limb Tint", edge, a_sock=skin_col, b_val=(0.84, 0.72, 0.74))
    cyl_fres = b.math("MINIMUM", "Skin Cyl Fres Clamp", b.mul("Skin Cyl Fres W", b.math("MULTIPLY", "Skin Cyl Fres Raw", b.math("POWER", "Skin Cyl Fres P", fres_geo, 1.50), 0.42), skin_sss), 0.62, clamp=True)
    if skin_px is not None:
        cyl_fres = b.mul("Skin Cyl Blush Gated", cyl_fres, skin_px)
    skin_col = b.lerp_rgb("Skin Cyl Blush", cyl_fres, skin_col, b.mix("MULTIPLY", "Skin Cyl Tint", 1.0, a_sock=skin_col, b_val=(0.79, 0.63, 0.62)))
    sgeo_s = group.nodes.new("ShaderNodeSeparateXYZ"); sgeo_s.location = b.loc()
    group.links.new(n_geo, sgeo_s.inputs["Vector"])
    skin_up_gate = b.sstep(sgeo_s.outputs["Z"], -0.10, 0.55, "Skin Rim Up Gate")
    body_rim = b.math("MULTIPLY", "Skin Shoulder Rim", b.mul("Skin Rim Up Mul", b.math("POWER", "Skin Rim P", fres_geo, 2.8), skin_up_gate), 0.085)
    skin_col = b.mix("ADD", "Skin Rim Add", body_rim, a_sock=skin_col, b_val=(1.00, 0.96, 0.97))
    if lut_img is None:
        skin_col = b.soft_knee(skin_col, knee=0.80, roll=0.35, label="Skin Soft Knee")

    group.links.new(skin_col, out.inputs["Color"])
    _finalize_tree(group, tag)
    return group


def _build_hair_group(group_name="EF_Shader_Hair", hair_rs_img=None, hair_rd_img=None):
    group = _clear_and_create_group(
        group_name,
        (
            ("Base Color", "NodeSocketColor", (0.7, 0.65, 0.56, 1.0)),
            ("Detail Normal", "NodeSocketVector", (0.0, 0.0, 0.0)),
            ("Soft Normal", "NodeSocketVector", (0.0, 0.0, 0.0)),
            ("Hair P_G", "NodeSocketFloat", 0.0),
            ("Has Hair P", "NodeSocketFloat", 0.0),
            ("Hair AO", "NodeSocketFloat", 1.0),
            ("Hairline", "NodeSocketFloat", 0.0),
            ("Has Hairline", "NodeSocketFloat", 0.0),
            ("Hair Shift", "NodeSocketFloat", 0.5),
        ),
        (("Color", "NodeSocketColor"),),
    )
    b = _Builder(group)
    src = group.nodes.new("NodeGroupInput"); src.location = (-2500, 0)
    out = group.nodes.new("NodeGroupOutput"); out.location = (2500, 0)
    tag = group.nodes.new("ShaderNodeValue"); tag.label = EF_BUILD_TAG; tag.location = (-2500, 320)

    raw_base = src.outputs["Base Color"]
    base_luma = b.luma(raw_base, "Hair Raw Luma")
    # Continuous dual-scattering lightness factor: 0.0 for dark hair (e.g. Endministrator), 1.0 for light hair (e.g. Perlica)
    light_hair = b.sstep(base_luma, 0.08, 0.28, "Hair Lightness Factor")
    base_calib_col = b.mix("MIX", "Hair Calib Color", light_hair, a_val=(0.99, 0.99, 0.92), b_val=(1.05, 1.03, 0.99))
    base = b.mix("MULTIPLY", "Hair Base Calib", 1.0, a_sock=raw_base, b_sock=base_calib_col)
    # Counter the neutral specular veil only on highly chromatic strands.
    pigment = group.nodes.new("ShaderNodeSeparateColor")
    pigment.mode = "HSV"
    pigment.location = b.loc()
    group.links.new(raw_base, pigment.inputs[0])
    vivid = b.sstep(pigment.outputs[1], 0.54, 0.84, "Hair Chroma Gate")
    sat = group.nodes.new("ShaderNodeHueSaturation")
    sat.location = b.loc()
    sat.inputs["Saturation"].default_value = 1.25
    sat.inputs["Value"].default_value = 1.24
    group.links.new(vivid, sat.inputs["Fac"])
    group.links.new(base, sat.inputs["Color"])
    base = sat.outputs[0]
    shadow_s, _sss, _bs = b.live_params()
    geo = group.nodes.new("ShaderNodeNewGeometry"); geo.location = (-2500, -320)
    n_geo = geo.outputs["Normal"]
    v_dir = geo.outputs["Incoming"]
    n_soft_in = src.outputs["Soft Normal"]
    has_soft = b.math("GREATER_THAN", "Has Hair Soft N", b.vdot("Soft N Len2", n_soft_in, n_soft_in), 0.01)
    n_hair = b.vlerp("Hair Soft Normal Blend", has_soft, n_geo, n_soft_in)

    # Wire Detail Normal (hair_01_HN.RG) into diffuse (0.25) and lightly into specular (0.08) so n_spec stays 92% smooth n_soft
    n_det_in = src.outputs["Detail Normal"]
    has_det = b.math("GREATER_THAN", "Has Hair Det N", b.vdot("Det N Len2", n_det_in, n_det_in), 0.01)
    diff_det_w = b.math("MULTIPLY", "Hair Diff Det Weight", has_det, 0.25, clamp=True)
    n_diff = b.vlerp("Hair Diff Normal", diff_det_w, n_hair, n_det_in)
    det_w = b.math("MULTIPLY", "Hair Det Weight", has_det, 0.08, clamp=True)
    n_spec = b.vlerp("Hair Spec Normal", det_w, n_hair, n_det_in)

    l_unit = b.studio_light(shadow_s)
    hl_hair = b.math("MULTIPLY_ADD", "Hair Half Lambert", b.vdot("Hair NdL", n_diff, l_unit), 0.5, 0.5, clamp=True)
    ndv_geo = b.math("MAXIMUM", "Hair NdV", b.vdot("Hair NdV Raw", n_geo, v_dir), 0.001, clamp=True)
    fres_geo = b.math("SUBTRACT", "Hair Fres", 1.0, ndv_geo, clamp=True)

    soft_slope = b.math("MULTIPLY_ADD", "Hair Soft Slope", light_hair, 0.44 - 0.76, 0.76)
    soft_bias = b.math("MULTIPLY_ADD", "Hair Soft Bias", light_hair, 0.46 - 0.14, 0.14)
    t_soft = b.math("MULTIPLY_ADD", "Hair Soft Ramp", hl_hair, soft_slope, soft_bias, clamp=True)
    t_hard = b.sstep(hl_hair, 0.34, 0.66, "Hair Hard Term")
    t_hair = b.math("MULTIPLY_ADD", "Hair Diff Factor", shadow_s, b.math("SUBTRACT", "Hair Diff D", t_hard, t_soft), t_soft, clamp=True)
    lit_calib = b.mix("MIX", "Hair Lit Calib", light_hair, a_val=(0.86, 0.86, 0.85), b_val=(0.96, 0.97, 0.96))
    shd_calib = b.mix("MIX", "Hair Shd Calib", light_hair, a_val=(0.28, 0.29, 0.29), b_val=(0.60, 0.60, 0.58))
    hair_lit = b.mix("MULTIPLY", "Hair Lit Tint", 1.0, a_sock=base, b_sock=lit_calib)
    hair_shd = b.mix("MULTIPLY", "Hair Shadow Tint", 1.0, a_sock=base, b_sock=shd_calib)
    hair_col = b.lerp_rgb("Hair Shade", t_hair, hair_shd, hair_lit)

    # Subtle warm-peach ramp transition from model-owned hair_01_RD.png (scaled down on dark hair)
    if hair_rd_img is not None:
        rd_uv = group.nodes.new("ShaderNodeCombineXYZ"); rd_uv.location = b.loc()
        group.links.new(t_hair, rd_uv.inputs["X"])
        rd_uv.inputs["Y"].default_value = 0.5
        rd_n = b.tex(hair_rd_img, "ef_aux_hair_rd", rd_uv.outputs["Vector"], extension="EXTEND")
        rd_s = group.nodes.new("ShaderNodeSeparateColor"); rd_s.location = b.loc()
        group.links.new(rd_n.outputs["Color"], rd_s.inputs[0])
        rd_mx = b.math("MAXIMUM", "Hair RD Max", b.math("MAXIMUM", "Hair RD M1", rd_s.outputs[0], rd_s.outputs[1]), rd_s.outputs[2])
        rd_mn = b.math("MINIMUM", "Hair RD Min", b.math("MINIMUM", "Hair RD m1", rd_s.outputs[0], rd_s.outputs[1]), rd_s.outputs[2])
        rd_ch = b.math("SUBTRACT", "Hair RD Chroma", rd_mx, rd_mn, clamp=True)
        rd_scale = b.math("MULTIPLY_ADD", "Hair RD Scale", light_hair, 0.28 - 0.05, 0.05)
        rd_tint_w = b.mul("Hair RD Tint W", rd_ch, rd_scale)
        hair_col = b.mix("MULTIPLY", "Hair RD Tint Apply", rd_tint_w, a_sock=hair_col, b_sock=rd_n.outputs["Color"])

    ao_scale = b.math("MULTIPLY_ADD", "Hair AO Scale", light_hair, 0.30 - 0.44, 0.44)
    hair_ao = b.math("MULTIPLY_ADD", "Hair AO Mul",
                     b.math("SUBTRACT", "Hair AO Diff", src.outputs["Hair AO"], 1.0),
                     ao_scale, 1.0, clamp=True)
    hair_col = b.mix("MULTIPLY", "Hair AO Apply", 1.0, a_sock=hair_col, b_sock=b.rgb3(hair_ao, "Hair AO RGB"))

    ngeo_s = group.nodes.new("ShaderNodeSeparateXYZ"); ngeo_s.location = b.loc()
    group.links.new(n_geo, ngeo_s.inputs["Vector"])
    top_f = b.sstep(ngeo_s.outputs["Z"], 0.22, 0.86, "Hair Top Cone")
    top_calib = b.mix("MIX", "Hair Top Calib", light_hair, a_val=(0.95, 0.95, 0.94), b_val=(1.05, 1.00, 0.86))
    top_col = b.mix("MULTIPLY", "Hair Top Color", 1.0, a_sock=base, b_sock=top_calib)
    top_scale = b.math("MULTIPLY_ADD", "Hair Top Scale", light_hair, 0.19 - 0.06, 0.06)
    hair_col = b.mix("ADD", "Hair Top Fill Add", b.mul("Hair Top W", top_f, top_scale), a_sock=hair_col, b_sock=top_col)

    ncam = group.nodes.new("ShaderNodeVectorTransform")
    ncam.vector_type = "NORMAL"; ncam.convert_from = "WORLD"; ncam.convert_to = "CAMERA"
    ncam.location = b.loc()
    group.links.new(n_spec, ncam.inputs["Vector"])
    nc_s = group.nodes.new("ShaderNodeSeparateXYZ"); nc_s.location = b.loc()
    group.links.new(ncam.outputs["Vector"], nc_s.inputs["Vector"])

    # Dual-lobe Kajiya-Kay silky horizontal angel-ring ribbon over smooth dome normal
    pg = b.math("MAXIMUM", "Hair PG Clamp Hi", b.math("MINIMUM", "Hair PG Clamp Lo", src.outputs["Hair P_G"], 1.0), 0.0, clamp=True)
    has_p = b.math("MAXIMUM", "Has Hair P Clamp", b.math("MINIMUM", "Has Hair P Hi", src.outputs["Has Hair P"], 1.0), 0.0, clamp=True)
    # Without Hair P mask, gently gate highlight to upward-facing crown so lower twintails never blotch
    pg_crown_fb = b.math("MULTIPLY", "Hair Crown Gate FB", b.sstep(ngeo_s.outputs["Z"], -0.05, 0.45, "Hair Crown Up"), 0.38, clamp=True)
    pg_env = b.math("MULTIPLY_ADD", "Hair PG Envelope", has_p, b.math("SUBTRACT", "Hair PG Env D", pg, pg_crown_fb), pg_crown_fb, clamp=True)

    hline = b.math("MAXIMUM", "Hairline Clamp", b.math("MINIMUM", "Hairline Hi", src.outputs["Hairline"], 1.0), 0.0, clamp=True)
    has_hline = b.math("MAXIMUM", "Has Hairline Clamp", b.math("MINIMUM", "Has Hairline Hi", src.outputs["Has Hairline"], 1.0), 0.0, clamp=True)
    hshift = b.math("MAXIMUM", "Hair Shift Clamp", b.math("MINIMUM", "Hair Shift Hi", src.outputs["Hair Shift"], 1.0), 0.0, clamp=True)

    st_off = b.math("MULTIPLY", "Hair Shift Offset", b.math("SUBTRACT", "Hair Shift Center", hshift, 0.5), 0.24)
    hl_off = b.math("MULTIPLY", "Hairline Offset", b.mul("Hairline Gate", b.math("SUBTRACT", "Hairline Center", hline, 0.35), has_hline), 0.085)

    nx2 = b.math("MULTIPLY", "Hair Cam Nx2", nc_s.outputs["X"], nc_s.outputs["X"])
    # A light above the camera centres the reflection above the horizon.
    elevation = b.math("SUBTRACT", "Hair Key Elevation", nc_s.outputs["Y"], 0.145)
    y_arc = b.math("ADD", "Hair Arc", b.math("MULTIPLY_ADD", "Hair Arc Base", nx2, -0.08, elevation), st_off)
    y_needle = b.math("ADD", "Hair Arc Needle", y_arc, hl_off)

    # Lobe 1: Soft satin ribbon
    ring_broad = b.mul("Hair Ring Broad",
                       b.sstep(y_arc, -0.15, 0.03, "Ring Broad Lo"),
                       b.math("SUBTRACT", "Ring Broad Hi", 1.0, b.sstep(y_arc, 0.11, 0.30, "Ring Broad Hi S"), clamp=True))
    # Lobe 2: Razor-fine vertical silk needles (procedural fallback when Has Hairline < 0.5)
    ring_core = b.mul("Hair Ring Core",
                      b.sstep(y_needle, -0.09, 0.03, "Ring Core Lo"),
                      b.math("SUBTRACT", "Ring Core Hi", 1.0, b.sstep(y_needle, 0.09, 0.22, "Ring Core Hi S"), clamp=True))
    tc_h = group.nodes.new("ShaderNodeTexCoord"); tc_h.location = b.loc()
    mp_h = group.nodes.new("ShaderNodeMapping"); mp_h.location = b.loc()
    mp_h.inputs["Scale"].default_value = (42.0, 2.0, 1.0)
    group.links.new(tc_h.outputs["UV"], mp_h.inputs["Vector"])
    ns_h = group.nodes.new("ShaderNodeTexNoise"); ns_h.location = b.loc()
    ns_h.inputs["Scale"].default_value = 1.0
    ns_h.inputs["Detail"].default_value = 2.0
    ns_h.inputs["Roughness"].default_value = 0.45
    group.links.new(mp_h.outputs["Vector"], ns_h.inputs["Vector"])
    needle_fb = b.sstep(ns_h.outputs["Fac"], 0.36, 0.72, "Hair Needle Proc")
    hline_crisp = b.math("POWER", "Hairline Crisp", b.math("MAXIMUM", "Hairline Pos", hline, 0.0, clamp=True), 0.72, clamp=True)
    needle_pat = b.math("MULTIPLY_ADD", "Hair Needle Pat", has_hline, b.math("SUBTRACT", "Hair Needle D", hline_crisp, needle_fb), needle_fb, clamp=True)
    needle_light = b.math("MULTIPLY_ADD", "Hair Needle Light", needle_pat, 0.70, 0.30, clamp=True)
    needle_eff = b.math("MULTIPLY_ADD", "Hair Needle Eff", light_hair, b.math("SUBTRACT", "Hair Needle LD", needle_light, needle_pat), needle_pat, clamp=True)

    broad_w = b.math("MULTIPLY_ADD", "Hair Broad W", light_hair, 0.14 - 0.08, 0.08)
    needle_w = b.math("MULTIPLY_ADD", "Hair Needle W", light_hair, 0.44 - 0.30, 0.30)
    ring_lit = b.math("MULTIPLY_ADD", "Hair Ring NoL", hl_hair, 0.30, 0.70, clamp=True)
    spec_raw = b.math("ADD", "Hair Spec Raw",
                      b.mul("Hair Broad Term", ring_broad, broad_w),
                      b.mul("Hair Needle Term", b.mul("Hair Core Needle", ring_core, needle_eff), needle_w))
    ring_final = b.mul("Hair Ring Final", b.mul("Hair Ring Env", spec_raw, pg_env), ring_lit)

    if hair_rs_img is not None:
        spec_profile = b.math("ADD", "Hair Spec Profile",
                              b.math("MULTIPLY", "Hair Prof Broad", ring_broad, 0.55),
                              b.math("MULTIPLY", "Hair Prof Core", ring_core, 0.45), clamp=True)
        rs_u_lo, rs_u_span_auto = _analyze_hair_rs(hair_rs_img)
        rs_uv = group.nodes.new("ShaderNodeCombineXYZ"); rs_uv.location = b.loc()
        rs_u = b.math("MULTIPLY_ADD", "Hair RS U", spec_profile, rs_u_span_auto, rs_u_lo, clamp=True)
        group.links.new(rs_u, rs_uv.inputs["X"])
        # Traverse the model's spectral ramp across the highlight band.
        # A fixed row discards the secondary hue on multicolour ramps.
        rs_v = b.math("MULTIPLY_ADD", "Hair RS Band V", b.sstep(y_needle, 0.00, 0.135, "Hair RS Slice"), -0.84, 0.92)
        group.links.new(rs_v, rs_uv.inputs["Y"])
        rs_n = b.tex(hair_rs_img, "ef_aux_hair_rs", rs_uv.outputs["Vector"], extension="EXTEND")
        rs_raw_col = rs_n.outputs["Color"]
        ring_sat = b.math("MULTIPLY_ADD", "Hair RS Sat", light_hair, 1.0 - 0.52, 0.52)
        ring_col = b.lerp_rgb("Hair RS Neutralize", ring_sat, b.rgb3(b.luma(rs_raw_col, "Hair RS Luma"), "Hair RS Grey"), rs_raw_col)
    else:
        ring_col = b.mix("MIX", "Hair Spec Tint", 0.55, a_sock=base, b_val=(1.00, 0.97, 0.92))

    ring_tint = b.lerp_rgb("Hair Highlight Balance", 0.35, ring_col, b.rgb3(b.luma(ring_col, "Ring Luma"), "Ring Neutral"))
    hair_col = b.mix("ADD", "Hair Angel Ring Add", b.mul("Hair Chroma Response", ring_final, b.math("MULTIPLY_ADD", "Hair Chroma Weight", vivid, -0.80, 1.0)), a_sock=hair_col, b_sock=ring_tint)
    rim_scale = b.math("MULTIPLY_ADD", "Hair Rim Scale", light_hair, 0.09 - 0.006, 0.006)
    hair_rim = b.mul("Hair Rim W", b.math("POWER", "Hair Rim P", fres_geo, 3.6), rim_scale)
    hair_col = b.mix("ADD", "Hair Rim Add", hair_rim, a_sock=hair_col, b_val=(1.00, 0.99, 0.94))
    if hair_rs_img is None:
        hair_col = b.soft_knee(hair_col, knee=0.82, roll=0.40, label="Hair Soft Knee")

    group.links.new(hair_col, out.inputs["Color"])
    _finalize_tree(group, tag)
    return group


def _build_cloth_group():
    group = _clear_and_create_group(
        "EF_Shader_Cloth",
        (
            ("Base Color", "NodeSocketColor", (0.8, 0.8, 0.8, 1.0)),
            ("Normal", "NodeSocketVector", (0.0, 0.0, 0.0)),
            ("Normal Mix", "NodeSocketFloat", 0.0),
            ("Metallic", "NodeSocketFloat", 0.0),
            ("Reflect", "NodeSocketFloat", 1.0),
            ("AO", "NodeSocketFloat", 1.0),
            ("Roughness", "NodeSocketFloat", 0.55),
            ("Emission", "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
            ("Micro Sheen", "NodeSocketFloat", 0.0),
            ("Clear Coat", "NodeSocketFloat", 0.0),
            ("Satin", "NodeSocketFloat", 0.0),
            ("Hosiery", "NodeSocketFloat", 0.0),
            ("Iridescence", "NodeSocketFloat", 0.0),
            ("Has PBR", "NodeSocketFloat", 0.0),
        ),
        (("Color", "NodeSocketColor"),),
    )
    b = _Builder(group)
    src = group.nodes.new("NodeGroupInput"); src.location = (-2500, 0)
    out = group.nodes.new("NodeGroupOutput"); out.location = (2500, 0)
    tag = group.nodes.new("ShaderNodeValue"); tag.label = EF_BUILD_TAG; tag.location = (-2500, 320)

    has_pbr = b.sstep(src.outputs["Has PBR"], 0.2, 0.8, "Cloth Has PBR Gate")
    base_calib_v = b.mix("MIX", "Cloth Base Calib Vec", has_pbr, a_val=(1.00, 1.00, 1.00), b_val=(1.05, 1.04, 1.02))
    base = b.mix("MULTIPLY", "Cloth Base Calib", 1.0, a_sock=src.outputs["Base Color"], b_sock=base_calib_v)
    # Preserve saturated dyes in the diffuse term. Neutral reflections
    # otherwise desaturate low-luminance cloth, particularly under a rim.
    dye = group.nodes.new("ShaderNodeSeparateColor")
    dye.mode = "HSV"
    dye.location = b.loc()
    group.links.new(base, dye.inputs[0])
    chroma = b.sstep(dye.outputs[1], 0.52, 0.90, "Cloth Dye Chroma")
    val_c = dye.outputs[2]
    shadow_s, _sss, _bs = b.live_params()
    geo = group.nodes.new("ShaderNodeNewGeometry"); geo.location = (-2500, -320)
    n_geo = geo.outputs["Normal"]
    v_dir = geo.outputs["Incoming"]
    nmix = b.math("MAXIMUM", "Cloth N Mix", src.outputs["Normal Mix"], 0.0, clamp=True)
    n_eff = b.vlerp("Cloth Normal Eff", nmix, n_geo, src.outputs["Normal"])

    l_unit = b.studio_light(shadow_s)
    ndl = b.vdot("Cloth NdL", n_eff, l_unit)
    nol = b.math("MAXIMUM", "Cloth NoL Pos", ndl, 0.0, clamp=True)
    hl = b.math("MULTIPLY_ADD", "Cloth HL", ndl, 0.5, 0.5, clamp=True)
    ndv = b.math("MAXIMUM", "Cloth NdV", b.vdot("Cloth NdV Raw", n_eff, v_dir), 0.001, clamp=True)
    ndv_geo = b.math("MAXIMUM", "Cloth NdV Geo", b.vdot("Cloth NdV Geo Raw", n_geo, v_dir), 0.001, clamp=True)
    fres = b.math("SUBTRACT", "Cloth Fres", 1.0, ndv, clamp=True)
    fres_geo = b.math("SUBTRACT", "Cloth Fres Geo", 1.0, ndv_geo, clamp=True)
    h_unit = b.vnorm("Cloth Half", b.vmath("ADD", "Cloth H Raw", l_unit, v_dir).outputs["Vector"])
    ndh = b.math("MAXIMUM", "Cloth NdH", b.vdot("Cloth NdH Raw", n_eff, h_unit), 0.0, clamp=True)
    ndh_geo = b.math("MAXIMUM", "Cloth NdH Geo", b.vdot("Cloth NdH Geo Raw", n_geo, h_unit), 0.0, clamp=True)

    # Procedural 3-point softbox studio IBL
    two_nv = b.math("MULTIPLY", "Refl 2NV", ndv, 2.0)
    kv = group.nodes.new("ShaderNodeCombineXYZ"); kv.location = b.loc()
    for i in range(3):
        group.links.new(two_nv, kv.inputs[i])
    rvec = b.vnorm("Refl Unit", b.vmath("SUBTRACT", "Refl Raw", b.vmath("MULTIPLY", "Refl N2", n_eff, kv.outputs[0]).outputs["Vector"], v_dir).outputs["Vector"])
    rs = group.nodes.new("ShaderNodeSeparateXYZ"); rs.location = b.loc()
    view_reflection = group.nodes.new("ShaderNodeVectorTransform")
    view_reflection.location = b.loc()
    view_reflection.vector_type = "VECTOR"
    view_reflection.convert_from = "WORLD"
    view_reflection.convert_to = "CAMERA"
    group.links.new(rvec, mmt_compat.socket_in(view_reflection, "Vector", "VECTOR"))
    group.links.new(mmt_compat.socket_out(view_reflection, "Vector", "VECTOR"), rs.inputs["Vector"])
    env_mid = b.mix("MIX", "Env Floor-Mid", b.sstep(rs.outputs["Y"], -0.60, 0.05, "Env Lo"), a_val=(0.06, 0.06, 0.08), b_val=(0.58, 0.59, 0.62))
    env_col = b.mix("MIX", "Env Mid-Ceil", b.sstep(rs.outputs["Y"], 0.12, 0.82, "Env Hi"), a_sock=env_mid, b_val=(1.92, 1.94, 2.02))
    sx_d = b.math("SUBTRACT", "Env Side X", b.math("ABSOLUTE", "Env Abs X", rs.outputs["X"]), 0.55)
    sx_g = b.math("POWER", "Env Side Falloff", b.math("SUBTRACT", "Env Side Inv", 1.0, b.sstep(b.math("ABSOLUTE", "Env Side Abs", sx_d), 0.0, 0.45, "Env Side S")), 2.0)
    sy_front = b.math("MAXIMUM", "Env Front", b.math("MULTIPLY", "Env Forward", rs.outputs["Z"], -1.0), 0.0, clamp=True)
    env_col = b.mix("ADD", "Env Softbox Add", b.math("MULTIPLY", "Env Softbox W", b.mul("Env Side Box", sx_g, sy_front), 0.58), a_sock=env_col, b_val=(1.0, 1.0, 1.03))

    metal = b.math("MAXIMUM", "Cloth Metal", src.outputs["Metallic"], 0.0, clamp=True)
    refl = b.math("MAXIMUM", "Cloth Refl", src.outputs["Reflect"], 0.0, clamp=True)
    ao = b.math("MAXIMUM", "Cloth AO", src.outputs["AO"], 0.0, clamp=True)
    rough = b.math("MAXIMUM", "Cloth Rough", src.outputs["Roughness"], 0.05, clamp=True)
    smooth = b.math("SUBTRACT", "Cloth Smooth", 1.0, rough, clamp=True)
    inv_m = b.math("SUBTRACT", "Cloth InvM", 1.0, metal, clamp=True)

    dark_ao = b.math("POWER", "Cloth AO Dark W", ao, 1.40, clamp=True)
    # A broad diffuse shoulder keeps normal-map folds readable even on
    # front-lit fabric. Occlusion is independent of the incidence angle.
    t_soft = b.math("MULTIPLY_ADD", "Cloth Soft Ramp",
                    b.sstep(hl, 0.26, 0.83, "Cloth Fold Response"), 0.84, 0.16)
    t_hard = b.sstep(hl, 0.36, 0.68, "Cloth Hard Term")
    t_c = b.math("MULTIPLY_ADD", "Cloth Diff F", shadow_s, b.math("SUBTRACT", "Cloth D", t_hard, t_soft), t_soft, clamp=True)
    contact = b.math("MINIMUM", "Cloth Contact Shadow", t_c, dark_ao, clamp=True)
    diff_w = b.math("MULTIPLY_ADD", "Cloth Fold AO", 0.30,
                    b.math("SUBTRACT", "Cloth AO Delta", b.mul("Cloth Soft AO", t_c, dark_ao), contact), contact)

    # Dark textiles already carry much of the fold shadow in the albedo.
    # Keep their indirect fill; white weaves need stronger contact shadows.
    base_luma = b.luma(base, "Cloth Base Luma")
    bright = b.sstep(base_luma, 0.145, 0.38, "Cloth Contact Range")
    indirect = b.mix("MIX", "Cloth Dye Bounce", bright,
                     a_val=(0.475, 0.49, 0.54), b_val=(0.18, 0.18, 0.215))
    c_dark_v = b.mix("MIX", "Cloth Dark Vec", has_pbr, a_val=(0.58, 0.58, 0.62), b_sock=indirect)
    c_dark = b.mix("MULTIPLY", "Cloth Dark Tint", 1.0, a_sock=base, b_sock=c_dark_v)
    c_diff = b.lerp_rgb("Cloth Diffuse Blend", diff_w, c_dark, base)
    c_wb_v = b.mix("MIX", "Cloth WB Vec", has_pbr, a_val=(1.00, 1.00, 1.00), b_val=(1.115, 1.110, 1.092))
    c_diff = b.mix("MULTIPLY", "Cloth White Balance", 1.0, a_sock=c_diff, b_sock=c_wb_v)
    c_diff = b.mix("MULTIPLY", "Cloth Diffuse Energy", 1.0, a_sock=c_diff, b_sock=b.rgb3(inv_m, "Cloth E RGB"))

    # Grazing paths traverse more fibres. Apply thickness to the original
    # dye, never as a constant white highlight or actual geometry opacity.
    # Use HSV Value so vivid reds/blues are not misclassified as pitch black.
    pale = b.sstep(val_c, 0.12, 0.44, "Cloth Pale Dye")
    dense = b.mul("Cloth Dark Neutral Dye",
                  b.math("SUBTRACT", "Cloth Dark Dye", 1.0, pale),
                  b.math("SUBTRACT", "Cloth Low Chroma", 1.0, chroma))
    fabric = b.mul("Cloth Dielectric", inv_m, b.math("SUBTRACT", "Cloth Uncoated", 1.0, src.outputs["Clear Coat"]))
    thread_depth = b.math("MULTIPLY_ADD", "Cloth Thread Depth", dense, 0.27, 0.015)
    attenuation = b.math("SUBTRACT", "Cloth Fibre Attenuation", 1.0,
                         b.mul("Cloth Density", b.mul("Cloth View Depth", fres, thread_depth), fabric))
    c_diff = b.mix("MULTIPLY", "Cloth Fibre Color", 1.0, a_sock=c_diff, b_sock=b.rgb3(attenuation, "Cloth Fibre RGB"))
    c_diff = b.mix("MULTIPLY", "Cloth Pale Fill", b.mul("Cloth Pale Mix", fabric,
                   b.mul("Cloth Pale AO", pale, b.sstep(ao, 0.54, 0.91, "Cloth Pale Exposure"))),
                   a_sock=c_diff, b_val=(1.095, 1.095, 1.106))
    # Subtle dye-preserving sheen on dark-to-mid saturated fabric (keeps
    # vivid crimson/indigo cloaks crisp without blowing up bright blue/yellow).
    mid_val = b.mul("Cloth Dye Mid Band",
                    b.sstep(val_c, 0.055, 0.16, "Cloth Dye Lo"),
                    b.math("SUBTRACT", "Cloth Dye Hi Inv", 1.0, b.sstep(val_c, 0.32, 0.46, "Cloth Dye Hi"), clamp=True))
    dyed = b.mul("Cloth Mid Saturated",
                 b.mul("Cloth Dye Fabric", chroma, fabric),
                 b.mul("Cloth Dye Band AO", mid_val, b.sstep(ao, 0.65, 0.98, "Cloth Dye AO")))
    c_diff = b.mix("MULTIPLY", "Cloth Dyed Sheen", dyed, a_sock=c_diff, b_val=(1.24, 1.22, 1.24))
    # Only metals and genuinely polished surfaces need the tight GGX lobe.
    # On regular fabric the broad lobe follows the weave, not the softbox.
    polish = b.sstep(smooth, 0.48, 0.80, "Cloth Polish")
    hard_surface = b.math("MAXIMUM", "Cloth Hard Surface", b.mul("Cloth Polish Weight", polish, 0.54),
                          b.sstep(metal, 0.03, 0.46, "Cloth Metal Coverage"))
    # Low-albedo polished trim gets a wide environment reflection. Suppress
    # that response on diffuse dyed panels in the very same atlas.
    trim = b.math("SUBTRACT", "Cloth Deep Trim", 1.0, b.sstep(base_luma, 0.014, 0.050, "Cloth Trim Dye"))
    trim = b.mul("Cloth Trim Polish", trim, b.sstep(smooth, 0.19, 0.65, "Cloth Trim Smooth"))
    trim_lobe = b.math("MULTIPLY_ADD", "Cloth Trim Width",
                       b.math("POWER", "Cloth Polished Curvature", ndh, 26.0), 0.145, 0.014)
    trim_env = b.mul("Cloth Trim Env", b.mul("Cloth Trim AO", trim, ao), trim_lobe)
    gloss_weight = b.math("MULTIPLY_ADD", "Cloth Gloss Gate", hard_surface, 0.94, 0.06)
    env_weight = b.math("MULTIPLY_ADD", "Cloth Environment Gate", hard_surface, 0.64, 0.36)

    die_f0 = b.rgb3(b.math("MULTIPLY", "Die F0", refl, 0.04), "Die F0 RGB")
    metal_f0 = b.mix("MIX", "Metal F0", b.math("MULTIPLY", "Metal F0 Smooth W", smooth, 0.08), a_sock=base, b_val=(1.0, 1.0, 1.0))
    f0 = b.lerp_rgb("PBR F0", metal, die_f0, metal_f0)

    r2 = b.mul("Rough2", rough, rough)
    a2 = b.math("MAXIMUM", "GGX a2", b.mul("Rough4", r2, r2), 0.002)
    denom = b.math("MULTIPLY_ADD", "GGX Denom", b.mul("NdH2", ndh, ndh), b.math("SUBTRACT", "a2-1", a2, 1.0), 1.0)
    d_ggx = b.math("MINIMUM", "GGX D Clamp", b.math("DIVIDE", "GGX D", a2, b.math("MULTIPLY", "PI*d2", b.math("MAXIMUM", "Den2", b.mul("Den Sq", denom, denom), 1e-4), 3.14159)), 12.0)
    spec_rgb = b.mix("MULTIPLY", "Cloth Spec Col", 1.0, a_sock=f0, b_sock=b.rgb3(b.math("MULTIPLY", "Spec Scale", b.mul("GGX Gate", d_ggx, b.math("MULTIPLY_ADD", "NoL Soft", nol, 0.80, 0.20, clamp=True)), 0.26), "Spec W RGB"))

    b_r = b.math("MAXIMUM", "Broad Rough", rough, 0.44, clamp=True)
    b_r2 = b.mul("Broad R2", b_r, b_r)
    b_a2 = b.math("MAXIMUM", "Broad a2", b.mul("Broad R4", b_r2, b_r2), 0.04)
    ndh_satin = b.math("MULTIPLY_ADD", "Satin NdH Mix", 0.55, b.math("SUBTRACT", "Satin NdH D", ndh, ndh_geo), ndh_geo, clamp=True)
    b_den = b.math("MULTIPLY_ADD", "Broad Denom", b.mul("NdHGeo2", ndh_satin, ndh_satin), b.math("SUBTRACT", "Ba2-1", b_a2, 1.0), 1.0)
    b_d = b.math("MINIMUM", "Broad D", b.math("DIVIDE", "Broad GGX", b_a2, b.math("MULTIPLY", "B PI*d2", b.math("MAXIMUM", "B Den2", b.mul("B DSq", b_den, b_den), 1e-4), 3.14159)), 4.0)
    b_mask = b.mul("Broad NM", b.mul("Broad InvM2", inv_m, inv_m), b.math("MULTIPLY_ADD", "Broad SW", smooth, 0.75, 0.25, clamp=True))
    b_w = b.math("MULTIPLY", "Broad Spec W", b.mul("Broad Gate", b.mul("Broad DM", b_d, b_mask), b.math("MULTIPLY_ADD", "Broad AO", ao, 0.5, 0.5, clamp=True)), 0.010)
    broad_rgb = b.mix("MULTIPLY", "Cloth Broad Spec", 1.0, a_val=(0.96, 0.98, 1.00), b_sock=b.rgb3(b_w, "Broad W RGB"))

    env_eff = b.mix("MIX", "Env Smooth Blend", smooth, a_val=(0.50, 0.51, 0.54), b_sock=env_col)
    smooth_env = b.math("MULTIPLY_ADD", "Env Smooth F", smooth, 0.78, 0.22, clamp=True)
    env_brdf = b.lerp_rgb("Env BRDF", b.mul("Env Fres Amt", b.math("POWER", "Env Fres P", fres, 3.8), smooth_env), f0, b.rgb3(smooth_env, "Env Smooth RGB"))
    env_ao = b.math("MULTIPLY_ADD", "Env Spec AO", b.math("POWER", "Env AO P", ao, 1.45, clamp=True), 0.90, 0.10, clamp=True)
    ibl_metal_w = b.math("MULTIPLY_ADD", "IBL Metal Smooth", smooth, 0.68, 0.22, clamp=True)
    ibl_rgb = b.mix("MULTIPLY", "Cloth IBL", 1.0, a_sock=b.mix("MULTIPLY", "Env Rad", 1.0, a_sock=env_eff, b_sock=env_brdf),
                    b_sock=b.rgb3(b.mul("IBL AO Gate", env_ao, b.math("MULTIPLY_ADD", "IBL Metal", metal, ibl_metal_w, 0.042)), "IBL W RGB"))

    coat_mask = b.mul("Coat Mask", b.mul("Coat Sm2", smooth, smooth),
                      b.mul("Coat Enabled", src.outputs["Clear Coat"], inv_m))
    coat_den = b.math("MULTIPLY_ADD", "Coat Denom", b.mul("Coat NdH2", ndh, ndh), 0.0032 - 1.0, 1.0)
    coat_d = b.math("MINIMUM", "Coat GGX", b.math("DIVIDE", "Coat D", 0.0032, b.math("MULTIPLY", "C PI*d2", b.mul("Coat DSq", coat_den, coat_den), 3.14159)), 12.0)
    coat_spec_w = b.math("MULTIPLY", "Coat Spec W", b.mul("Coat Spec G", coat_d, coat_mask), 0.16)
    coat_env_w = b.mul("Coat Env W", b.mul("Coat Env G", b.math("MULTIPLY_ADD", "Coat Fres", b.math("POWER", "Coat FP", fres, 3.4), 0.14, 0.015), coat_mask), env_ao)
    coat_rgb = b.mix("ADD", "Cloth Coat Add", coat_spec_w, a_sock=b.mix("MULTIPLY", "Coat Env", 1.0, a_sock=env_eff, b_sock=b.rgb3(coat_env_w, "Coat Env RGB")), b_val=(1.0, 1.0, 1.0))

    # 4-tap high-pass wavy satin stripe sheen gated to light fabrics (keeps black leather, straps & sheer hem clean!)
    ms = b.math("MAXIMUM", "Cloth Micro Sheen In", src.outputs["Micro Sheen"], 0.0, clamp=True)
    ms_luma_gate = b.sstep(val_c, 0.115, 0.38, "Cloth Stripe Luma Gate")
    ms_nv = b.math("MULTIPLY_ADD", "Cloth MS NV", b.sstep(ndv, 0.12, 0.88, "Cloth MS NV S"), 0.70, 0.30, clamp=True)
    ms_hl = b.math("MULTIPLY_ADD", "Cloth MS HL", b.sstep(hl, 0.18, 0.88, "Cloth MS HL S"), 0.65, 0.35, clamp=True)
    ms_ao = b.math("MULTIPLY_ADD", "Cloth MS AO", ao, 0.55, 0.45, clamp=True)
    stripe_w = b.math("MULTIPLY", "Cloth Stripe W",
                      b.mul("Cloth Stripe LG", ms_luma_gate, b.mul("Cloth Stripe G1", b.mul("Cloth Stripe M", ms, inv_m), b.mul("Cloth Stripe G2", ms_nv, b.mul("Cloth Stripe G3", ms_hl, ms_ao)))),
                      0.18)

    # Pearlescent crystal/gem/glass iridescence + glassy sparkle (default 0.0 for normal fabrics)
    irid = b.math("MAXIMUM", "Cloth Irid In", src.outputs["Iridescence"], 0.0, clamp=True)
    irid_fres = b.math("POWER", "Cloth Irid Fres", fres_geo, 2.2)
    irid_hue = b.mix("MIX", "Cloth Irid Hue", b.sstep(ndv_geo, 0.15, 0.80, "Cloth Irid Hue S"), a_val=(0.72, 0.90, 1.00), b_val=(1.00, 0.80, 0.96))
    irid_w = b.math("MULTIPLY", "Cloth Irid W", b.mul("Cloth Irid M", irid, irid_fres), 0.42)
    irid_spark = b.math("MULTIPLY", "Cloth Irid Spark", b.mul("Cloth Irid Spec M", irid, b.math("POWER", "Cloth Irid NdH", ndh, 24.0)), 0.85)

    c_rim = b.math("MULTIPLY", "Cloth Rim W", b.mul("Cloth Rim G", b.mul("Cloth Rim M", b.math("POWER", "Cloth Rim P", fres_geo, 3.6), inv_m), b.math("MULTIPLY_ADD", "Cloth Rim AO", ao, 0.5, 0.5, clamp=True)), 0.025)
    # Broad, low energy response from brushed fabric. Keep the base hue.
    # Use the UV tangent of the model rather than a screen-space stripe.
    tangent = group.nodes.new("ShaderNodeTangent")
    tangent.direction_type = "UV_MAP"
    tangent.location = b.loc()
    along = b.vdot("Satin Fibre H", tangent.outputs["Tangent"], h_unit)
    across = b.math("SUBTRACT", "Satin Across", 1.0, b.mul("Satin Along Sq", along, along), clamp=True)
    silk = b.mul("Satin Lobe", b.math("POWER", "Satin Width", across, 9.0), src.outputs["Satin"])
    soft_gain = b.math("MULTIPLY_ADD", "Cloth Satin Gain", silk, 0.60, 0.105)
    satin_light = b.mul("Satin Diffuse", silk, b.mul("Satin Visibility", ao, hl))
    c_diff = b.mix("MULTIPLY", "Satin Dye", satin_light, a_sock=c_diff, b_val=(1.32, 1.32, 1.32))
    broad_w = b.math("ADD", "Cloth Fabric Luster", soft_gain, b.mul("Cloth Light Luster", pale, 0.45), clamp=True)
    col = b.mix("ADD", "Cloth + Spec", gloss_weight, a_sock=c_diff, b_sock=spec_rgb)
    col = b.mix("ADD", "Cloth + Broad", broad_w, a_sock=col, b_sock=broad_rgb)
    col = b.mix("ADD", "Cloth + IBL", env_weight, a_sock=col, b_sock=ibl_rgb)
    col = b.mix("ADD", "Cloth Trim Reflection", b.mul("Cloth Trim Dielectric", trim_env, inv_m), a_sock=col, b_sock=env_eff)
    col = b.mix("ADD", "Cloth + Coat", 1.0, a_sock=col, b_sock=coat_rgb)
    # Scale the dye instead of painting a white stripe over it.
    col = b.mix("MULTIPLY", "Cloth Weave", stripe_w, a_sock=col, b_val=(2.35, 2.38, 2.42))
    col = b.mix("ADD", "Cloth Irid Add", irid_w, a_sock=col, b_sock=irid_hue)
    col = b.mix("ADD", "Cloth Irid Spark Add", irid_spark, a_sock=col, b_val=(0.95, 0.98, 1.00))
    col = b.mix("ADD", "Cloth Rim Add", b.mul("Cloth Rim Gate", c_rim, b.math("ADD", "Cloth Rim Floor", broad_w, 0.36, clamp=True)), a_sock=col, b_val=(0.95, 0.97, 1.0))
    hosiery_col = _hosiery_color(b, src.outputs["Base Color"], ndv, hl, ao, smooth, shadow_s)
    col = b.lerp_rgb("Cloth Stocking Slot", src.outputs["Hosiery"], col, hosiery_col)
    col = b.mix("ADD", "Cloth Emit Add", 1.15, a_sock=col, b_sock=src.outputs["Emission"])
    col_sk = b.soft_knee(col, knee=0.70, roll=0.50, label="Cloth Soft Knee")
    col = b.lerp_rgb("Cloth Soft Knee Gate", b.mul("Cloth HDR Preserve", has_pbr, 0.045), col_sk, col)
    group.links.new(col, out.inputs["Color"])
    _finalize_tree(group, tag)
    return group


def _hosiery_color(b, base, facing, hl, ao, smooth, shadow, knee=None):
    """Coloured transmission through yarn, evaluated in linear light."""
    # The model diffuse already contains the skin/dye mix. A longer path
    # through the mesh at a grazing angle attenuates it; no white specular
    # stripe, added skin colour, or transparent BSDF is needed.
    stretch = b.math("MULTIPLY_ADD", "Hose Stretch", smooth, 0.28, 0.85)
    centre = b.math("POWER", "Hose Path", facing, stretch, clamp=True)
    transmission = b.math("MULTIPLY_ADD", "Hose Transmittance", centre, 0.86, 0.219)
    if knee is not None:
        transmission = b.math("MULTIPLY_ADD", "Hose Knee Stretch",
                              b.mul("Hose Knee Centre", knee, centre), -0.06, transmission)
    soft = b.math("MULTIPLY_ADD", "Hose Soft", hl, 0.26, 0.83)
    hard = b.math("MULTIPLY_ADD", "Hose Hard", b.sstep(hl, 0.32, 0.77, "Hose Shadow"), 0.42, 0.60)
    light = b.math("MULTIPLY_ADD", "Hose Light", shadow, b.math("SUBTRACT", "Hose Delta", hard, soft), soft)
    contact = b.math("MULTIPLY_ADD", "Hose Contact", ao, 0.55, 0.45)
    gain = b.math("MULTIPLY", "Hose Gain", transmission, b.math("MULTIPLY", "Hose AO Light", contact, light))
    return b.mix("MULTIPLY", "Hose Dyed Yarn", 1.0, a_sock=base, b_sock=b.rgb3(gain, "Hose Gain RGB"))


def _build_tights_group():
    group = _clear_and_create_group(
        "EF_Shader_Tights",
        (
            ("Base Color", "NodeSocketColor", (0.2, 0.18, 0.18, 1.0)),
            ("Normal", "NodeSocketVector", (0.0, 0.0, 0.0)),
            ("Normal Mix", "NodeSocketFloat", 0.0),
            ("Knee Mask", "NodeSocketFloat", 0.0),
            ("AO", "NodeSocketFloat", 1.0),
            ("Smoothness", "NodeSocketFloat", 0.35),
        ),
        (("Color", "NodeSocketColor"),),
    )
    b = _Builder(group)
    src = group.nodes.new("NodeGroupInput"); src.location = (-2200, 0)
    out = group.nodes.new("NodeGroupOutput"); out.location = (2000, 0)
    tag = group.nodes.new("ShaderNodeValue"); tag.label = EF_BUILD_TAG; tag.location = (-2200, 260)

    base = b.mix("MULTIPLY", "Tights Base Calib", 1.0, a_sock=src.outputs["Base Color"], b_val=(1.05, 1.04, 1.02))
    shadow_s, _sss, _bs = b.live_params()
    knee_mask = b.math("MAXIMUM", "Tights Knee Mask", src.outputs["Knee Mask"], 0.0, clamp=True)
    ao = b.math("MAXIMUM", "Tights AO", src.outputs["AO"], 0.0, clamp=True)
    smooth = b.math("MAXIMUM", "Tights Smooth", src.outputs["Smoothness"], 0.0, clamp=True)

    geo = group.nodes.new("ShaderNodeNewGeometry"); geo.location = (-2200, -260)
    n_geo = geo.outputs["Normal"]
    v_dir = geo.outputs["Incoming"]
    nmix = b.math("MAXIMUM", "Tights N Mix", src.outputs["Normal Mix"], 0.0, clamp=True)
    n_eff = b.vlerp("Tights N Eff", nmix, n_geo, src.outputs["Normal"])
    l_unit = b.studio_light(shadow_s)
    hl = b.math("MULTIPLY_ADD", "Tights HL", b.vdot("Tights NdL", n_eff, l_unit), 0.5, 0.5, clamp=True)
    facing = b.math("MAXIMUM", "Tights Facing", b.vdot("Tights NdV", n_eff, v_dir), 0.001, clamp=True)
    col = _hosiery_color(b, base, facing, hl, ao, smooth, shadow_s, knee_mask)
    group.links.new(col, out.inputs["Color"])
    _finalize_tree(group, tag)
    return group


def _build_eye_group():
    group = _clear_and_create_group(
        "EF_Shader_Eye",
        (
            ("Base Color", "NodeSocketColor", (0.2, 0.5, 0.9, 1.0)),
            ("Iris Alpha", "NodeSocketFloat", 0.0),
            ("Has Iris Alpha", "NodeSocketFloat", 0.0),
            ("Matcap", "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
        ),
        (("Color", "NodeSocketColor"),),
    )
    b = _Builder(group)
    src = group.nodes.new("NodeGroupInput"); src.location = (-2000, 0)
    out = group.nodes.new("NodeGroupOutput"); out.location = (1800, 0)
    tag = group.nodes.new("ShaderNodeValue"); tag.label = EF_BUILD_TAG; tag.location = (-2000, 260)

    base = src.outputs["Base Color"]
    iris_a_in = src.outputs["Iris Alpha"]
    has_iris_a = b.sstep(src.outputs["Has Iris Alpha"], 0.2, 0.8, "Has Iris Alpha Gate")
    base_luma = b.luma(base, "Eye Luma")
    iris_a_fb = b.math("MULTIPLY", "Iris Alpha Procedural", b.sstep(base_luma, 0.25, 0.72, "Iris Luma Luster"), 0.18)
    iris_a = b.math("MULTIPLY_ADD", "Iris Alpha Eff", has_iris_a, b.math("SUBTRACT", "Iris A Delta", iris_a_in, iris_a_fb), iris_a_fb, clamp=True)
    hsv = group.nodes.new("ShaderNodeSeparateColor")
    try:
        hsv.mode = "HSV"
    except Exception:
        pass
    hsv.location = b.loc()
    group.links.new(base, hsv.inputs[0])
    gold_h = b.mul("Iris Gold Hue", b.sstep(hsv.outputs[0], 0.05, 0.09, "Gold H Lo"),
                   b.math("SUBTRACT", "Gold H Hi", 1.0, b.sstep(hsv.outputs[0], 0.16, 0.21, "Gold H Hi S"), clamp=True))
    gold_m = b.mul("Iris Gold Mask", gold_h, b.sstep(hsv.outputs[1], 0.24, 0.38, "Gold S"))
    blue_h = b.mul("Iris Blue Hue", b.sstep(hsv.outputs[0], 0.50, 0.55, "Blue H Lo"),
                   b.math("SUBTRACT", "Blue H Hi", 1.0, b.sstep(hsv.outputs[0], 0.72, 0.76, "Blue H Hi S"), clamp=True))
    blue_m = b.mul("Iris Blue Mask", blue_h, b.sstep(hsv.outputs[1], 0.18, 0.32, "Blue S"))
    scale_ef = b.math("MULTIPLY_ADD", "Iris Alpha Emission EF", iris_a, 2.40, 1.38)
    scale_fb = b.math("MULTIPLY_ADD", "Iris Alpha Emission FB", iris_a, 0.85, 1.04)
    scale_raw = b.math("MULTIPLY_ADD", "Iris Alpha Emission", has_iris_a, b.math("SUBTRACT", "Iris Scale D", scale_ef, scale_fb), scale_fb)
    scale = b.math("DIVIDE", "Iris Emit Rolloff", scale_raw, b.math("MULTIPLY_ADD", "Iris RD", scale_raw, 0.12, 1.0))
    eye_gain_v = b.mix("MIX", "Eye Neutral Gain Vec", has_iris_a, a_val=(1.03, 1.04, 1.06), b_val=(1.14, 1.14, 1.14))
    eye_neutral = b.mix("MULTIPLY", "Eye Neutral Gain", 1.0,
                        a_sock=b.lerp_rgb("Eye Neutral Sat", 1.18, b.rgb3(base_luma, "Eye Grey"), base),
                        b_sock=eye_gain_v)
    eye_blue = b.mix("MULTIPLY", "Eye Iris Base Tint", 1.0, a_sock=base, b_val=(0.98, 1.16, 1.32))
    eye_gold = b.mix("MULTIPLY", "Eye Gold Pupil Tint", 1.0, a_sock=base, b_val=(1.45, 1.48, 0.65))
    eye_non_gold = b.lerp_rgb("Eye Blue vs Neutral", blue_m, eye_neutral, eye_blue)
    eye_lit = b.mix("MULTIPLY", "Eye Iris Emit Mul", 1.0, a_sock=b.lerp_rgb("Eye Gold Preserve", gold_m, eye_non_gold, eye_gold), b_sock=b.rgb3(scale, "Iris Emit RGB"))
    inv_gold = b.math("SUBTRACT", "Iris Inv Gold", 1.0, gold_m, clamp=True)
    icy_w = b.math("MULTIPLY", "Iris Icy Glow W", b.mul("Iris Icy M", b.math("POWER", "Iris Icy P", iris_a, 1.5, clamp=True), inv_gold), 0.24)
    neutral_glow = b.mix("MIX", "Eye Base Glow", 0.55, a_sock=base, b_val=(1.0, 1.0, 1.0))
    glow_col = b.mix("MIX", "Eye Glow Hue", blue_m, a_sock=neutral_glow, b_val=(0.86, 0.94, 1.00))
    eye_lit = b.mix("ADD", "Iris Icy Glow Add", icy_w, a_sock=eye_lit, b_sock=glow_col)
    eye_col = b.mix("ADD", "Eye Matcap Add", 0.055, a_sock=eye_lit, b_sock=src.outputs["Matcap"])
    # Bound the brightest channel, not luminance. Saturated gold and magenta
    # irises clip long before their average brightness reaches white.
    channels = group.nodes.new("ShaderNodeSeparateColor")
    channels.location = b.loc()
    group.links.new(eye_col, channels.inputs[0])
    peak = b.math("MAXIMUM", "Iris Peak", channels.outputs[2],
                  b.math("MAXIMUM", "Iris RG", channels.outputs[0], channels.outputs[1]))
    excess = b.math("MAXIMUM", "Iris Above Knee", b.math("SUBTRACT", "Iris Knee", peak, 0.78), 0.0)
    loss = b.math("DIVIDE", "Iris Shoulder", b.math("MULTIPLY", "Iris Delta", excess, excess),
                  b.math("ADD", "Iris Range", excess, 0.22))
    gain = b.math("SUBTRACT", "Iris Safe Gain", 1.0,
                  b.math("DIVIDE", "Iris Compression", loss, b.math("MAXIMUM", "Iris Peak Floor", peak, 0.001)))
    eye_col = b.mix("MULTIPLY", "Iris Hue Preserve", 1.0, a_sock=eye_col, b_sock=b.rgb3(gain, "Iris Gain"))
    glint = b.sstep(iris_a, 0.20, 0.76, "Iris Highlight Detail")
    eye_col = b.mix("MIX", "Iris Clear Highlights", b.mul("Iris Detail Mask", glint, 0.65),
                    a_sock=eye_col, b_val=(1.0, 0.97, 1.0))
    group.links.new(eye_col, out.inputs["Color"])
    _finalize_tree(group, tag)
    return group


def _build_simple_group(group_name, tint, light_curve=None):
    group = _clear_and_create_group(
        group_name,
        (("Base Color", "NodeSocketColor", (1.0, 1.0, 1.0, 1.0)),),
        (("Color", "NodeSocketColor"),),
    )
    b = _Builder(group)
    src = group.nodes.new("NodeGroupInput"); src.location = (-1200, 0)
    out = group.nodes.new("NodeGroupOutput"); out.location = (800, 0)
    tag = group.nodes.new("ShaderNodeValue"); tag.label = EF_BUILD_TAG; tag.location = (-1200, 220)
    col = b.mix("MULTIPLY", group_name + " Tint", 1.0, a_sock=src.outputs["Base Color"], b_val=tint)
    if light_curve is not None:
        slope, bias = light_curve
        geo = group.nodes.new("ShaderNodeNewGeometry"); geo.location = (-1200, -200)
        l_unit = b.vnorm(group_name + " L", b.live_vec(EF_LIVE_LIGHT, "EF Live Light", (-0.04, -0.36, 0.93)))
        hl = b.math("MULTIPLY_ADD", group_name + " HL", b.vdot(group_name + " NdL", geo.outputs["Normal"], l_unit), 0.5, 0.5, clamp=True)
        lv = b.math("MULTIPLY_ADD", group_name + " Curve", hl, slope, bias, clamp=True)
        col = b.mix("MULTIPLY", group_name + " Light", 1.0, a_sock=col, b_sock=b.rgb3(lv, group_name + " LRGB"))
    group.links.new(col, out.inputs["Color"])
    _finalize_tree(group, tag)
    return group


def _ensure_static_group(name, builder_fn):
    grp = bpy.data.node_groups.get(name)
    if grp is not None and any(n.label == EF_BUILD_TAG for n in grp.nodes):
        return grp
    return builder_fn()


def _attach_aov(tree, aov_name, source_sock, is_value=False, gate_front=False, loc=(900, -220)):
    aov = tree.nodes.new("ShaderNodeOutputAOV")
    aov.aov_name = aov_name
    aov.location = loc
    if gate_front:
        geo = tree.nodes.new("ShaderNodeNewGeometry"); geo.location = (loc[0] - 380, loc[1])
        sub = tree.nodes.new("ShaderNodeMath"); sub.operation = "SUBTRACT"; sub.use_clamp = True
        sub.inputs[0].default_value = 1.0; sub.location = (loc[0] - 200, loc[1])
        tree.links.new(geo.outputs["Backfacing"], sub.inputs[1])
        if source_sock is not None:
            mul = tree.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.use_clamp = True
            mul.location = (loc[0] - 40, loc[1])
            tree.links.new(sub.outputs[0], mul.inputs[0])
            if hasattr(source_sock, "is_output"):
                tree.links.new(source_sock, mul.inputs[1])
            else:
                mul.inputs[1].default_value = float(source_sock)
            tree.links.new(mul.outputs[0], aov.inputs[1 if is_value else 0])
        else:
            tree.links.new(sub.outputs[0], aov.inputs[1 if is_value else 0])
    elif source_sock is not None:
        idx = 1 if is_value else 0
        if hasattr(source_sock, "is_output"):
            tree.links.new(source_sock, aov.inputs[idx])
        else:
            aov.inputs[idx].default_value = source_sock
    return aov


def _set_srm(material, method, overlap=None):
    if hasattr(material, "surface_render_method"):
        try:
            if _KEY_PREV_SRM not in material:
                material[_KEY_PREV_SRM] = str(material.surface_render_method)
            material.surface_render_method = method
        except Exception:
            pass
    if overlap is not None and hasattr(material, "use_transparency_overlap"):
        try:
            if _KEY_PREV_OVERLAP not in material:
                material[_KEY_PREV_OVERLAP] = bool(material.use_transparency_overlap)
            material.use_transparency_overlap = bool(overlap)
        except Exception:
            pass


def _wire_emission_output(tree, color_sock, alpha_sock=None):
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1100, 0)
    emit = tree.nodes.new("ShaderNodeEmission")
    emit.label = "EF Pure Emission"
    emit.location = (600, 60)
    emit.inputs["Strength"].default_value = 1.0
    if hasattr(color_sock, "is_output"):
        tree.links.new(color_sock, emit.inputs["Color"])
    else:
        emit.inputs["Color"].default_value = tuple(color_sock) + ((1.0,) if len(color_sock) == 3 else ())
    if alpha_sock is not None:
        tr = tree.nodes.new("ShaderNodeBsdfTransparent")
        tr.location = (600, -100)
        mx = tree.nodes.new("ShaderNodeMixShader")
        mx.location = (860, 0)
        tree.links.new(alpha_sock, mx.inputs["Fac"])
        tree.links.new(tr.outputs["BSDF"], mx.inputs[1])
        tree.links.new(emit.outputs["Emission"], mx.inputs[2])
        tree.links.new(mx.outputs["Shader"], out.inputs["Surface"])
    else:
        tree.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    return out


def _build_material_pair_normal(tree, img, label, strength=1.0, flip_y=False, row=-600):
    tn = tree.nodes.new("ShaderNodeTexImage"); tn.name = "ef_aux_n"; tn.image = img; tn.location = (-950, row)
    sep = tree.nodes.new("ShaderNodeSeparateColor"); sep.location = (-680, row)
    tree.links.new(tn.outputs["Color"], sep.inputs[0])
    sx = sep.outputs[0]
    sy = sep.outputs[1]
    if flip_y:
        fy = tree.nodes.new("ShaderNodeMath"); fy.operation = "SUBTRACT"; fy.use_clamp = True
        fy.inputs[0].default_value = 1.0; fy.location = (-500, row - 60)
        tree.links.new(sy, fy.inputs[1])
        sy = fy.outputs[0]
    def _m(op, a, b, clamp=False, x=-420, y=row):
        n = tree.nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp; n.location = (x, y)
        if hasattr(a, "is_output"):
            tree.links.new(a, n.inputs[0])
        else:
            n.inputs[0].default_value = float(a)
        if hasattr(b, "is_output"):
            tree.links.new(b, n.inputs[1])
        else:
            n.inputs[1].default_value = float(b)
        return n.outputs[0]
    nx = _m("SUBTRACT", _m("MULTIPLY", sx, 2.0, x=-460, y=row + 40), 1.0, x=-340, y=row + 40)
    ny = _m("SUBTRACT", _m("MULTIPLY", sy, 2.0, x=-460, y=row - 20), 1.0, x=-340, y=row - 20)
    ss = _m("ADD", _m("MULTIPLY", nx, nx, x=-240, y=row + 40), _m("MULTIPLY", ny, ny, x=-240, y=row - 20), x=-140, y=row)
    nz = tree.nodes.new("ShaderNodeMath"); nz.operation = "SQRT"; nz.location = (-20, row)
    tree.links.new(_m("SUBTRACT", 1.0, ss, clamp=True, x=-80, y=row), nz.inputs[0])
    nzb = _m("ADD", _m("MULTIPLY", nz.outputs[0], 0.5, x=60, y=row), 0.5, x=140, y=row)
    comb = tree.nodes.new("ShaderNodeCombineColor"); comb.location = (220, row)
    tree.links.new(sx, comb.inputs[0]); tree.links.new(sy, comb.inputs[1]); tree.links.new(nzb, comb.inputs[2])
    nm = tree.nodes.new("ShaderNodeNormalMap"); nm.label = label; nm.space = "TANGENT"; nm.location = (360, row)
    nm.inputs["Strength"].default_value = float(strength)
    tree.links.new(comb.outputs[0], nm.inputs["Color"])
    return nm.outputs["Normal"]


def _build_hair_hn_normals(tree, hn_img):
    hn = tree.nodes.new("ShaderNodeTexImage"); hn.name = "ef_aux_hn"; hn.image = hn_img; hn.location = (-950, -900)
    sep = tree.nodes.new("ShaderNodeSeparateColor"); sep.location = (-680, -900)
    tree.links.new(hn.outputs["Color"], sep.inputs[0])

    def _pair(sx, sy, label, strength, row):
        sy_u = sy
        def _m(op, a, b, clamp=False):
            n = tree.nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp; n.location = (-320, row)
            if hasattr(a, "is_output"):
                tree.links.new(a, n.inputs[0])
            else:
                n.inputs[0].default_value = float(a)
            if hasattr(b, "is_output"):
                tree.links.new(b, n.inputs[1])
            else:
                n.inputs[1].default_value = float(b)
            return n.outputs[0]
        nx = _m("SUBTRACT", _m("MULTIPLY", sx, 2.0), 1.0)
        ny = _m("SUBTRACT", _m("MULTIPLY", sy_u, 2.0), 1.0)
        ss = _m("ADD", _m("MULTIPLY", nx, nx), _m("MULTIPLY", ny, ny))
        nz = tree.nodes.new("ShaderNodeMath"); nz.operation = "SQRT"; nz.location = (-160, row)
        tree.links.new(_m("SUBTRACT", 1.0, ss, clamp=True), nz.inputs[0])
        nzb = _m("ADD", _m("MULTIPLY", nz.outputs[0], 0.5), 0.5)
        comb = tree.nodes.new("ShaderNodeCombineColor"); comb.location = (-40, row)
        tree.links.new(sx, comb.inputs[0]); tree.links.new(sy_u, comb.inputs[1]); tree.links.new(nzb, comb.inputs[2])
        nm = tree.nodes.new("ShaderNodeNormalMap"); nm.label = label; nm.space = "TANGENT"; nm.location = (120, row)
        nm.inputs["Strength"].default_value = float(strength)
        tree.links.new(comb.outputs[0], nm.inputs["Color"])
        return nm.outputs["Normal"]

    n_detail = _pair(sep.outputs[0], sep.outputs[1], "EF Hair Detail N", 0.40, -820)
    n_soft = _pair(sep.outputs[2], hn.outputs["Alpha"], "EF Hair Soft N", 1.0, -1040)
    return n_detail, n_soft


# --------------------------------------------------------------------------
# Build standalone material shader tree
# --------------------------------------------------------------------------
def _build_material_tree(material, kind, model_base_path=None, actor_dirs=None, show_skill=False):
    base_path = _material_base_path(material)
    base_img_existing = _material_base_image(material)
    if not base_path and actor_dirs and kind in ("eye", "brow_lash"):
        if base_img_existing is None or not (base_img_existing.packed_file or base_img_existing.size[0]):
            base_path = _actor_face_map(material.name, actor_dirs)
            if base_path:
                base_img_existing = None
    fallback_col = _material_base_color(material)
    orig_alpha = _material_orig_alpha(material)
    orig_emit = _material_orig_emission(material)
    if base_path:
        try:
            material[_KEY_BASE_TEX_PATH] = base_path
        except Exception:
            pass
    if base_img_existing is not None:
        try:
            material[_KEY_BASE_IMG_NAME] = base_img_existing.name
        except Exception:
            pass
    try:
        material[_KEY_BASE_COL] = tuple(fallback_col[:3])
        material[_KEY_ORIG_ALPHA] = float(orig_alpha)
        material[_KEY_ORIG_EMIT] = tuple(orig_emit[:3])
    except Exception:
        pass
    # A textureless mesh must never borrow the first actor in bpy.data.
    any_base = base_path or model_base_path
    packed_slot = _packed_actor_slot(material.name, base_path)
    # A PMX exporter may preserve the original packed alpha while renaming
    # the slots. Respect dedicated alpha slots even on the same atlas.
    record = (_actor_cloth_record(material.name, base_path) or {}) if kind == "cloth" else {}
    cloth_clip = _actor_clip(record)
    # Cloth slots sharing one atlas can have different shaders. Keep the
    # coverage, normal and emission wiring of the source slot in either case.
    hosiery = record.get("_SilkStockings") == 1 or record.get("_Pantyhose") == 1
    if base_path and not packed_slot and not material.name.lower().startswith("m_actor_"):
        match = re.fullmatch(r"t_actor_\w+_(body|face|hair|iris|cloth)_\d+_d\.\w+",
                             os.path.basename(base_path).lower())
        if match and not re.search(r"alpha|cutout|strand|透明|lace|纱|紗", material.name, re.I):
            part = match.group(1)
            if (kind, part) in (("skin", "body"), ("face", "face"), ("hair", "hair"), ("eye", "iris")):
                if not _find_other_tex_diffuse(base_path):
                    packed_slot = part
            elif kind == "cloth" and part == "cloth" and (cloth_clip is not None or
                    not _find_other_tex_diffuse(base_path)):
                packed_slot = part
    base_img = (_load_image(base_path, non_color=False,
                            alpha_mode="CHANNEL_PACKED" if packed_slot else "STRAIGHT")
                if base_path else base_img_existing)
    other_d_path = _find_other_tex_diffuse(base_path) if base_path and kind in ("face", "skin", "hair", "eye") else None
    other_d_img = _load_image(other_d_path, non_color=True) if other_d_path else None
    if other_d_img is None and packed_slot in ("body", "face", "hair"):
        other_d_img = base_img

    mat_name = str(getattr(material, "name", "") or "")
    mat_low = mat_name.lower()
    tok = os.path.basename(base_path).lower() if base_path else (str(getattr(base_img, "name", "") or "").lower() if base_img else "")

    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()

    def _make_transparent():
        _set_srm(material, "BLENDED", overlap=True)
        out = tree.nodes.new("ShaderNodeOutputMaterial"); out.location = (400, 0)
        tr = tree.nodes.new("ShaderNodeBsdfTransparent"); tr.location = (120, 0)
        tr.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        tree.links.new(tr.outputs["BSDF"], out.inputs["Surface"])
        return kind

    def _make_additive_fx(color_sock, alpha_sock=None, strength=1.15):
        _set_srm(material, "BLENDED", overlap=False)
        out = tree.nodes.new("ShaderNodeOutputMaterial"); out.location = (760, 0)
        add = tree.nodes.new("ShaderNodeAddShader"); add.location = (520, 0)
        tr = tree.nodes.new("ShaderNodeBsdfTransparent"); tr.location = (260, -100)
        tr.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        em = tree.nodes.new("ShaderNodeEmission"); em.location = (260, 100)
        if hasattr(color_sock, "is_output"):
            tree.links.new(color_sock, em.inputs["Color"])
        else:
            em.inputs["Color"].default_value = color_sock
        a_eff = _mul_orig_alpha(alpha_sock)
        if a_eff is not None:
            sm = tree.nodes.new("ShaderNodeMath"); sm.operation = "MULTIPLY"; sm.location = (40, 160)
            sm.inputs[1].default_value = float(strength)
            tree.links.new(a_eff, sm.inputs[0])
            tree.links.new(sm.outputs[0], em.inputs["Strength"])
        else:
            em.inputs["Strength"].default_value = float(strength)
        tree.links.new(tr.outputs["BSDF"], add.inputs[0])
        tree.links.new(em.outputs["Emission"], add.inputs[1])
        tree.links.new(add.outputs["Shader"], out.inputs["Surface"])
        _finalize_tree(tree)
        return kind

    def _mul_orig_alpha(alpha_sock):
        if orig_alpha >= 0.99 or kind in ("hair_shadow", "eye_shadow"):
            return alpha_sock
        if alpha_sock is None:
            v = tree.nodes.new("ShaderNodeValue"); v.outputs[0].default_value = float(orig_alpha)
            return v.outputs[0]
        m = tree.nodes.new("ShaderNodeMath"); m.operation = "MULTIPLY"; m.use_clamp = True
        m.inputs[1].default_value = float(orig_alpha)
        tree.links.new(alpha_sock, m.inputs[0])
        return m.outputs[0]

    prev_srm = str(material.get(_KEY_PREV_SRM, getattr(material, "surface_render_method", "DITHERED")))

    def _alpha_blend_mode(st):
        # Use BLENDED (overlap=False) for soft/sheer alpha (mid>0.02), mostly-transparent
        # coplanar decal overlays (zero>=0.25, e.g. Furina coattail metal / Varesa skin overlay),
        # or materials originally authored as BLENDED; keep solid 3D cutouts with tiny holes
        # (e.g. Endmin visor zero=0.014) on DITHERED for rock-solid self-sorting.
        return "BLENDED" if (st[2] > 0.02 or st[1] >= 0.25 or prev_srm == "BLENDED") else "DITHERED"

    def _emit_with_alpha(color_sock, alpha_sock=None, blend_mode="DITHERED", overlap=False):
        a_eff = _mul_orig_alpha(alpha_sock)
        mode = "BLENDED" if (orig_alpha < 0.99 and kind not in ("hair_shadow", "eye_shadow")) else blend_mode
        _set_srm(material, mode, overlap=overlap)
        _wire_emission_output(tree, color_sock, alpha_sock=a_eff)

    # Hardware-multiply shadow cards (发影 / 面具影 / 目影)
    if kind in ("hair_shadow", "eye_shadow"):
        _set_srm(material, "BLENDED", overlap=True)
        out = tree.nodes.new("ShaderNodeOutputMaterial"); out.location = (600, 0)
        tr = tree.nodes.new("ShaderNodeBsdfTransparent"); tr.location = (360, 0)
        tr.label = "EF Shadow Multiply"
        if kind == "hair_shadow":
            is_mask_shadow = ("面具" in mat_name or "mask" in mat_low)
            mask_p = None if is_mask_shadow else (_find_common_texture(any_base, ("hairshadow",)) if any_base else None)
            tint = (0.78, 0.62, 0.57, 1.0)
            fallback_mask = 0.76
            # Live bangs shadow strength from ef_live_params.z (1.0x native gradient)
            _pnode, pvec = mmt_compat.live_vector_node(tree, EF_LIVE_PARAMS, "EF Live Params", (-860, -240))
            if pvec is not None:
                psep = tree.nodes.new("ShaderNodeSeparateXYZ"); psep.location = (-660, -240)
                tree.links.new(pvec, psep.inputs["Vector"])
                smul = tree.nodes.new("ShaderNodeMath"); smul.operation = "MULTIPLY"; smul.location = (-500, -240)
                smul.inputs[1].default_value = 1.0
                tree.links.new(psep.outputs["Z"], smul.inputs[0])
                str_sock = smul.outputs[0]
            else:
                sv = tree.nodes.new("ShaderNodeValue"); sv.outputs[0].default_value = DEFAULT_BANGS_SHADOW
                str_sock = sv.outputs[0]
        else:
            mask_p = _find_common_texture(any_base, ("eyeshadow",)) if any_base else None
            tint = (0.60, 0.60, 0.80, 1.0)
            fallback_mask = 0.50
            sv = tree.nodes.new("ShaderNodeValue"); sv.outputs[0].default_value = 1.0
            str_sock = sv.outputs[0]

        if mask_p:
            m_img = _load_image(mask_p, non_color=True)
            mn = tree.nodes.new("ShaderNodeTexImage"); mn.name = "ef_aux_shdmask"; mn.image = m_img
            mn.location = (-860, 40)
            try:
                mn.extension = "EXTEND"
            except Exception:
                pass
            msep = tree.nodes.new("ShaderNodeSeparateColor"); msep.location = (-600, 40)
            tree.links.new(mn.outputs["Color"], msep.inputs[0])
            r_src = msep.outputs[0]
        elif base_img is not None and _image_alpha_stats(base_img)[0] < 0.95:
            mn = tree.nodes.new("ShaderNodeTexImage"); mn.name = "ef_base_tex"; mn.image = base_img
            mn.location = (-860, 40)
            try:
                mn.extension = "EXTEND"
            except Exception:
                pass
            r_src = mn.outputs["Alpha"]
        else:
            fv = tree.nodes.new("ShaderNodeValue"); fv.outputs[0].default_value = fallback_mask
            r_src = fv.outputs[0]

        mul = tree.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.use_clamp = True
        mul.location = (-360, 0)
        tree.links.new(r_src, mul.inputs[0])
        tree.links.new(str_sock, mul.inputs[1])

        mx = tree.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        mx.blend_type = "MIX"
        mx.location = (80, 0)
        mx.label = "EF Shadow Card Color"
        f_sock, ma, mb, mout = mx.inputs[0], mx.inputs[6], mx.inputs[7], mx.outputs[2]
        tree.links.new(mul.outputs[0], f_sock)
        ma.default_value = (1.0, 1.0, 1.0, 1.0)
        mb.default_value = tint
        tree.links.new(mout, tr.inputs["Color"])
        tree.links.new(tr.outputs["BSDF"], out.inputs["Surface"])
        _finalize_tree(tree)
        return kind

    # Hidden morph/expression overlays (alpha <= 0.01 or expression/blush hints)
    if orig_alpha <= 0.01:
        return _make_transparent()
    if _skill_slot(mat_name, base_path) and not show_skill:
        return _make_transparent()
    if kind == "other" and any(k in mat_low for k in ("表情", "emotion", "照れ", "脸红", "臉紅", "blush")):
        return _make_transparent()
    # MMD Hair '+' SPA overlay shell short-circuit (avoids black shell on Genshin/HSR/ZZZ models)
    if kind == "hair" and ("+" in mat_name or "＋" in mat_name) and tok.startswith(("spa", "sp.", "sp_")):
        return _make_transparent()

    def _apply_emit_add(col_sock, emit_sock, strength=1.15):
        mx = tree.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        mx.blend_type = "ADD"
        mx.label = "EF Emit Add"
        mx.location = (480, 40)
        mx.inputs[0].default_value = float(strength)
        tree.links.new(col_sock, mx.inputs[6])
        if hasattr(emit_sock, "is_output"):
            tree.links.new(emit_sock, mx.inputs[7])
        else:
            mx.inputs[7].default_value = emit_sock
        return mx.outputs[2]

    # Base texture node (or extracted diffuse color fallback)
    base_node = None
    mmd_tint = _material_mmd_tint(material)
    if base_img is not None:
        base_node = tree.nodes.new("ShaderNodeTexImage")
        base_node.name = "ef_base_tex"
        base_node.label = "EF Base Color"
        base_node.image = base_img
        base_node.location = (-950, 120)
        base_col = base_node.outputs["Color"]
        if mmd_tint is not None:
            tmx = tree.nodes.new("ShaderNodeMix")
            tmx.data_type = "RGBA"
            tmx.blend_type = "MULTIPLY"
            tmx.label = "EF MMD Tint"
            tmx.location = (-680, 120)
            tmx.inputs[0].default_value = 1.0
            tree.links.new(base_col, tmx.inputs[6])
            tmx.inputs[7].default_value = (mmd_tint[0], mmd_tint[1], mmd_tint[2], 1.0)
            base_col = tmx.outputs[2]
    else:
        base_col = tuple(fallback_col[:3]) + (1.0,)

    # Additive VFX overlay layers (strict: VFX name hints or real transparent alpha — keeps solid '+' accessories opaque!)
    _vfx_hints = ("light", "glow", "fx", "effect", "aura", "emit", "发光", "発光", "特效", "光")
    is_plus_name = ("+" in mat_name or "＋" in mat_name) and not tok.startswith(("spa", "sp.", "sp_"))
    if is_plus_name and kind in ("cloth", "hair", "eye_hl", "other"):
        a_st_plus = _image_alpha_stats(base_img) if base_node is not None else (1.0, 0.0, 0.0)
        if any(k in mat_low for k in _vfx_hints) or (base_node is not None and (a_st_plus[1] >= 0.15 or a_st_plus[2] >= 0.25)):
            a_fx = base_node.outputs["Alpha"] if (base_node is not None and a_st_plus[0] < 0.95) else None
            return _make_additive_fx(base_col, alpha_sock=a_fx, strength=1.15)

    if kind == "face":
        _set_srm(material, "DITHERED", overlap=False)
        lut_img = _load_image(_find_common_texture(any_base, ("skincolor", "lut")), non_color=False)
        cm_img = _load_image(_find_common_texture(any_base, ("face", "cm_m")), non_color=True)
        sdf_img = _load_image(_find_common_texture(any_base, ("face", "sdf")), non_color=True)
        rd_img = _load_image(_find_common_texture(any_base, ("face", "_rd")), non_color=False)
        hl_img = _load_image(_find_common_texture(any_base, ("face", "hl_m")), non_color=True)
        fn_path = _find_aux_textures(base_path, ["_N"]).get("_N") if base_path else None
        fn_img = _load_image(fn_path, non_color=True) if fn_path else None
        gname = "EF_Shader_Face_%s" % _file_stem_tag(base_path or base_img)
        grp = _ensure_static_group(gname, lambda: _build_face_group(gname, lut_img, cm_img, sdf_img, rd_img, hl_img, fn_img))
        gn = tree.nodes.new("ShaderNodeGroup"); gn.node_tree = grp; gn.location = (180, 60)
        if base_node is not None:
            tree.links.new(base_col, gn.inputs["Base Color"])
        else:
            gn.inputs["Base Color"].default_value = base_col
        if other_d_img is not None:
            od = tree.nodes.new("ShaderNodeTexImage"); od.name = "ef_aux_od"; od.image = other_d_img; od.location = (-950, -240)
            tree.links.new(od.outputs["Alpha"], gn.inputs["Face Alpha"])
        _emit_with_alpha(gn.outputs["Color"], None, blend_mode="DITHERED", overlap=False)
        _attach_aov(tree, AOV_FACE_MASK, None, is_value=True, gate_front=True)

    elif kind == "skin":
        _set_srm(material, "DITHERED", overlap=False)
        lut_img = _load_image(_find_common_texture(any_base, ("skincolor", "lut")), non_color=False)
        rd_img = _load_image(_find_common_texture(any_base, ("body", "_rd")), non_color=False)
        gname = "EF_Shader_Skin_%s" % _file_stem_tag(base_path or base_img)
        grp = _ensure_static_group(gname, lambda: _build_skin_group(gname, lut_img, rd_img))
        gn = tree.nodes.new("ShaderNodeGroup"); gn.node_tree = grp; gn.location = (180, 60)
        if base_node is not None:
            tree.links.new(base_col, gn.inputs["Base Color"])
        else:
            gn.inputs["Base Color"].default_value = base_col
        if other_d_img is not None:
            od = tree.nodes.new("ShaderNodeTexImage"); od.name = "ef_aux_od"; od.image = other_d_img; od.location = (-950, -240)
            tree.links.new(od.outputs["Alpha"], gn.inputs["Body Alpha"])
        bn_path = _find_aux_textures(base_path, ["_N"]).get("_N") if base_path else None
        if bn_path:
            n_out = _build_material_pair_normal(tree, _load_image(bn_path, non_color=True), "EF Skin Normal", strength=0.45, flip_y=False)
            tree.links.new(n_out, gn.inputs["Normal"])
            gn.inputs["Normal Mix"].default_value = 1.0
        skin_out_col = gn.outputs["Color"]
        _sk_aux = _find_aux_textures(base_path, ["_E"]) if base_path else {}
        if "_E" in _sk_aux:
            _sk_en = tree.nodes.new("ShaderNodeTexImage"); _sk_en.name = "ef_aux_e"; _sk_en.image = _load_image(_sk_aux["_E"], non_color=False); _sk_en.location = (-950, -560)
            skin_out_col = _apply_emit_add(skin_out_col, _sk_en.outputs["Color"], strength=1.15)
        a_st = _image_alpha_stats(base_img) if base_node is not None else (1.0, 0.0, 0.0)
        if base_node is not None and packed_slot != "body" and (a_st[0] < 0.95 or a_st[2] >= 0.10):
            _emit_with_alpha(skin_out_col, base_node.outputs["Alpha"], blend_mode=_alpha_blend_mode(a_st), overlap=False)
        else:
            _emit_with_alpha(skin_out_col, None, blend_mode="DITHERED", overlap=False)

    elif kind == "hair":
        aux = _find_aux_textures(base_path, ["_P", "_HN", "_N", "_ST", "_E", "_RS", "_RD"]) if base_path else {}
        hair_stats = _image_alpha_stats(base_img) if base_node is not None else (1.0, 0.0, 0.0)
        actor_hair = _is_actor_map(base_img, "hair")
        cards = _hair_cards(actor_hair, hair_stats, aux)
        hair_rs_p = aux.get("_RS") or (None if cards else _find_common_texture(any_base, ("hair", "_rs")) if any_base else None)
        hair_rs_img = _load_image(hair_rs_p, non_color=False) if hair_rs_p else None
        hair_rd_p = aux.get("_RD") or (None if cards else _find_common_texture(any_base, ("hair", "_rd")) if any_base else None)
        hair_rd_img = _load_image(hair_rd_p, non_color=False) if hair_rd_p else None
        gname = "EF_Shader_Hair_%s" % _file_stem_tag(base_path or base_img)
        grp = _ensure_static_group(gname, lambda: _build_hair_group(gname, hair_rs_img, hair_rd_img))
        gn = tree.nodes.new("ShaderNodeGroup"); gn.node_tree = grp; gn.location = (280, 60)
        if base_node is not None:
            tree.links.new(base_col, gn.inputs["Base Color"])
        else:
            gn.inputs["Base Color"].default_value = base_col
        hair_ao_sock = None
        if "_P" in aux:
            hp = tree.nodes.new("ShaderNodeTexImage"); hp.name = "ef_aux_hp"; hp.image = _load_image(aux["_P"], non_color=True); hp.location = (-950, -320)
            hsep = tree.nodes.new("ShaderNodeSeparateColor"); hsep.location = (-680, -320)
            tree.links.new(hp.outputs["Color"], hsep.inputs[0])
            tree.links.new(hsep.outputs[1], gn.inputs["Hair P_G"])
            gn.inputs["Has Hair P"].default_value = 1.0
            hair_ao_sock = hsep.outputs[2]
        if hair_ao_sock is not None:
            tree.links.new(hair_ao_sock, gn.inputs["Hair AO"])
        if "_HN" in aux:
            nd, ns = _build_hair_hn_normals(tree, _load_image(aux["_HN"], non_color=True))
            tree.links.new(nd, gn.inputs["Detail Normal"])
            tree.links.new(ns, gn.inputs["Soft Normal"])
        elif "_N" in aux:
            detail = _build_material_pair_normal(tree, _load_image(aux["_N"]), "EF Hair Detail", strength=0.65)
            tree.links.new(detail, gn.inputs["Detail Normal"])
        hl_p = _find_common_texture(any_base, ("hairline",)) if any_base else None
        if hl_p:
            tc_hl = tree.nodes.new("ShaderNodeTexCoord"); tc_hl.location = (-1380, -560)
            mp_hl = tree.nodes.new("ShaderNodeMapping"); mp_hl.location = (-1180, -560)
            mp_hl.inputs["Scale"].default_value = (5.5, 1.0, 1.0)
            tree.links.new(tc_hl.outputs["UV"], mp_hl.inputs["Vector"])
            hln = tree.nodes.new("ShaderNodeTexImage"); hln.name = "ef_aux_hairline"; hln.image = _load_image(hl_p, non_color=True); hln.location = (-950, -560)
            tree.links.new(mp_hl.outputs["Vector"], hln.inputs["Vector"])
            hs = tree.nodes.new("ShaderNodeSeparateColor"); hs.location = (-680, -560)
            tree.links.new(hln.outputs["Color"], hs.inputs[0])
            tree.links.new(hs.outputs[0], gn.inputs["Hairline"])
            gn.inputs["Has Hairline"].default_value = 1.0
        hst_p = _find_common_texture(any_base, ("hairst",)) if any_base else None
        if hst_p:
            tc_hst = tree.nodes.new("ShaderNodeTexCoord"); tc_hst.location = (-1380, -720)
            mp_hst = tree.nodes.new("ShaderNodeMapping"); mp_hst.location = (-1180, -720)
            mp_hst.inputs["Scale"].default_value = (3.5, 1.0, 1.0)
            tree.links.new(tc_hst.outputs["UV"], mp_hst.inputs["Vector"])
            hstn = tree.nodes.new("ShaderNodeTexImage"); hstn.name = "ef_aux_hairst"; hstn.image = _load_image(hst_p, non_color=True); hstn.location = (-950, -720)
            tree.links.new(mp_hst.outputs["Vector"], hstn.inputs["Vector"])
            hsts = tree.nodes.new("ShaderNodeSeparateColor"); hsts.location = (-680, -720)
            tree.links.new(hstn.outputs["Color"], hsts.inputs[0])
            tree.links.new(hsts.outputs[0], gn.inputs["Hair Shift"])
        # The auxiliary hair alpha describes bang scatter, not coverage.
        # Only the model's actual diffuse can carve out strands. Keep solid
        # bangs in the transparent pass for the masked brow/iris composite.
        hair_alpha_sock = base_node.outputs["Alpha"] if hair_stats[0] < 0.99 else None
        if actor_hair and hair_alpha_sock is not None and (cards or not any(
                token in mat_low for token in ("alpha", "透明", "cutout", "strand"))):
            # Single-directory exports often contain only the packed game
            # map. Keep real cutouts but never turn grey scatter into skin.
            if hair_stats[1] < 0.005:
                hair_alpha_sock = None
            else:
                coverage = tree.nodes.new("ShaderNodeMapRange")
                coverage.label = "EF Strand Coverage"
                coverage.location = (-360, -800)
                coverage.clamp = True
                coverage.inputs[1].default_value = 0.015
                coverage.inputs[2].default_value = 0.14
                tree.links.new(hair_alpha_sock, coverage.inputs[0])
                hair_alpha_sock = coverage.outputs[0]
        hair_out_col = gn.outputs["Color"]
        if other_d_img is not None and not cards:
            hod = tree.nodes.new("ShaderNodeTexImage"); hod.name = "ef_aux_hair_od"; hod.image = other_d_img; hod.location = (-950, -140)
            inv_a = tree.nodes.new("ShaderNodeMath"); inv_a.operation = "SUBTRACT"; inv_a.use_clamp = True; inv_a.location = (-640, -260)
            inv_a.inputs[0].default_value = 1.0
            tree.links.new(hod.outputs["Alpha"], inv_a.inputs[1])
            bmask = tree.nodes.new("ShaderNodeMath"); bmask.operation = "MULTIPLY"; bmask.use_clamp = True; bmask.location = (-440, -260)
            bmask.inputs[1].default_value = 1.35
            tree.links.new(inv_a.outputs[0], bmask.inputs[0])
            # Gate warm skin-scatter tint to light hair (dark emerald/black bangs stay clean!)
            if base_node is not None:
                bw = tree.nodes.new("ShaderNodeRGBToBW"); bw.location = (-440, -380)
                tree.links.new(base_col, bw.inputs["Color"])
                mr = tree.nodes.new("ShaderNodeMapRange"); mr.clamp = True; mr.location = (-260, -380)
                mr.inputs["From Min"].default_value = 0.08
                mr.inputs["From Max"].default_value = 0.28
                mr.inputs["To Min"].default_value = 0.0
                mr.inputs["To Max"].default_value = 1.0
                tree.links.new(bw.outputs["Val"], mr.inputs["Value"])
                bm_g = tree.nodes.new("ShaderNodeMath"); bm_g.operation = "MULTIPLY"; bm_g.use_clamp = True; bm_g.location = (-60, -300)
                tree.links.new(bmask.outputs[0], bm_g.inputs[0])
                tree.links.new(mr.outputs["Result"], bm_g.inputs[1])
                bmask_out = bm_g.outputs[0]
            else:
                bmask_out = bmask.outputs[0]
            bmx = tree.nodes.new("ShaderNodeMix")
            bmx.data_type = "RGBA"
            bmx.blend_type = "MIX"
            bmx.label = "EF Bangs Skin Scatter"; bmx.location = (440, 120)
            if hasattr(bmx, "clamp_factor"):
                bmx.clamp_factor = True
            tree.links.new(gn.outputs["Color"], bmx.inputs[6])
            # Diffuse forward scattering near bang tips. Tint the hair
            # itself so no skin, facial decals or background are revealed.
            scatter = tree.nodes.new("ShaderNodeMath")
            scatter.operation = "MULTIPLY"
            scatter.inputs[1].default_value = 0.21
            tree.links.new(bmask_out, scatter.inputs[0])
            tree.links.new(scatter.outputs[0], bmx.inputs[0])
            bmx.inputs[7].default_value = (0.68, 0.48, 0.45, 1.0)
            hair_out_col = bmx.outputs[2]
        if "_E" in aux:
            _h_en = tree.nodes.new("ShaderNodeTexImage")
            _h_en.name = "ef_aux_e"
            _h_en.image = _load_image(aux["_E"], non_color=False)
            _h_en.location = (-950, -900)
            hair_out_col = _apply_emit_add(hair_out_col, _h_en.outputs["Color"], strength=1.15)
        if cards:
            # Depth-tested coverage keeps the lower layers visible through holes.
            h_mode = "DITHERED"
        elif other_d_img is not None or actor_hair:
            h_mode = "BLENDED"
        elif hair_alpha_sock is not None:
            h_mode = _alpha_blend_mode(hair_stats)
        else:
            h_mode = "DITHERED"
        _emit_with_alpha(hair_out_col, hair_alpha_sock, blend_mode=h_mode, overlap=False)

    elif kind == "cloth":
        is_cutout = any(k in mat_low for k in ("alpha", "透明", "lace", "纱", "紗", "gauze", "veil", "面纱", "面紗", "眼罩")) or mat_low.endswith("al")
        a_stats = _image_alpha_stats(base_img) if base_node is not None else (1.0, 0.0, 0.0)
        if packed_slot == "cloth" and not is_cutout and (cloth_clip == 0.0 or (cloth_clip is None and _packed_cloth_mask(a_stats))):
            a_stats = (1.0, 0.0, 0.0)
        is_sheer = (base_node is not None) and (a_stats[2] >= 0.10)
        has_holes = (not is_cutout) and (not is_sheer) and (a_stats[1] >= 0.005)
        is_gem = any(k in mat_low for k in ("水晶", "宝石", "寶石", "結晶", "结晶", "crystal", "jewel", "神之眼", "冰冠"))
        is_glass = any(k in mat_low for k in ("glass", "眼镜", "眼鏡", "墨镜", "墨鏡", "镜片", "鏡片", "lens")) or (0.05 < orig_alpha < 0.90)
        is_glow_mat = any(k in mat_low for k in ("発光", "发光", "屏幕", "screen", "neon", "glow", "emissive"))
        grp = _ensure_static_group("EF_Shader_Cloth", _build_cloth_group)
        gn = tree.nodes.new("ShaderNodeGroup"); gn.node_tree = grp; gn.location = (280, 60)
        if base_node is not None:
            tree.links.new(base_col, gn.inputs["Base Color"])
        else:
            gn.inputs["Base Color"].default_value = base_col
        gn.inputs["Clear Coat"].default_value = float(record.get("_ClearCoat") == 1 and not hosiery)
        gn.inputs["Satin"].default_value = float(record.get("_UseAnisotropy") == 1 and not hosiery)
        gn.inputs["Hosiery"].default_value = float(hosiery)
        if is_gem:
            gn.inputs["Iridescence"].default_value = 0.75
        elif is_glass:
            gn.inputs["Iridescence"].default_value = 0.45
        aux = _find_aux_textures(base_path, ["_N", "_P", "_E"]) if base_path else {}
        if "_N" in aux:
            n_out = _build_material_pair_normal(tree, _load_image(aux["_N"], non_color=True), "EF Cloth Normal", strength=0.90, flip_y=False)
            tree.links.new(n_out, gn.inputs["Normal"])
            gn.inputs["Normal Mix"].default_value = 1.0
        if "_P" in aux and record.get("_UseMetallicGlossMap") != 0:
            gn.inputs["Has PBR"].default_value = 1.0
            p_img = _load_image(aux["_P"], non_color=True)
            pn = tree.nodes.new("ShaderNodeTexImage"); pn.name = "ef_aux_p"; pn.image = p_img; pn.location = (-950, -320)
            ps = tree.nodes.new("ShaderNodeSeparateColor"); ps.location = (-680, -320)
            tree.links.new(pn.outputs["Color"], ps.inputs[0])
            tree.links.new(ps.outputs[0], gn.inputs["Metallic"])
            tree.links.new(ps.outputs[1], gn.inputs["Reflect"])
            tree.links.new(ps.outputs[2], gn.inputs["AO"])
            ir = tree.nodes.new("ShaderNodeMath"); ir.operation = "SUBTRACT"; ir.use_clamp = True
            ir.inputs[0].default_value = 1.0; ir.location = (-440, -400)
            tree.links.new(pn.outputs["Alpha"], ir.inputs[1])
            tree.links.new(ir.outputs[0], gn.inputs["Roughness"])

            # 4-tap high-pass on P.A (Smoothness) ONLY when P.Alpha actually carries stripe variation!
            if p_img is not None and _image_has_micro_sheen(p_img):
                tc_p = tree.nodes.new("ShaderNodeTexCoord"); tc_p.location = (-1680, -1350)
                delta = 0.0025
                tap_outs = []
                for idx_t, (dx, dy) in enumerate(((delta, 0.0), (-delta, 0.0), (0.0, delta), (0.0, -delta))):
                    ry = -1200 - idx_t * 210
                    add_v = tree.nodes.new("ShaderNodeVectorMath"); add_v.operation = "ADD"; add_v.location = (-1420, ry)
                    add_v.inputs[1].default_value = (dx, dy, 0.0)
                    tree.links.new(tc_p.outputs["UV"], add_v.inputs[0])
                    tp = tree.nodes.new("ShaderNodeTexImage"); tp.name = "ef_aux_p_hp%d" % idx_t; tp.image = p_img; tp.location = (-1180, ry)
                    try:
                        tp.extension = "EXTEND"
                    except Exception:
                        pass
                    tree.links.new(add_v.outputs["Vector"], tp.inputs["Vector"])
                    tap_outs.append(tp.outputs["Alpha"])
                s01 = tree.nodes.new("ShaderNodeMath"); s01.operation = "ADD"; s01.location = (-820, -1240)
                tree.links.new(tap_outs[0], s01.inputs[0]); tree.links.new(tap_outs[1], s01.inputs[1])
                s23 = tree.nodes.new("ShaderNodeMath"); s23.operation = "ADD"; s23.location = (-820, -1420)
                tree.links.new(tap_outs[2], s23.inputs[0]); tree.links.new(tap_outs[3], s23.inputs[1])
                sall = tree.nodes.new("ShaderNodeMath"); sall.operation = "ADD"; sall.location = (-640, -1320)
                tree.links.new(s01.outputs[0], sall.inputs[0]); tree.links.new(s23.outputs[0], sall.inputs[1])
                avg = tree.nodes.new("ShaderNodeMath"); avg.operation = "MULTIPLY"; avg.inputs[1].default_value = 0.25; avg.location = (-460, -1320)
                tree.links.new(sall.outputs[0], avg.inputs[0])
                hp = tree.nodes.new("ShaderNodeMath"); hp.operation = "SUBTRACT"; hp.use_clamp = True; hp.location = (-280, -1320)
                tree.links.new(pn.outputs["Alpha"], hp.inputs[0]); tree.links.new(avg.outputs[0], hp.inputs[1])
                dz = tree.nodes.new("ShaderNodeMath"); dz.operation = "SUBTRACT"; dz.use_clamp = True; dz.inputs[1].default_value = 0.008; dz.location = (-160, -1320)
                tree.links.new(hp.outputs[0], dz.inputs[0])
                ms_gain = tree.nodes.new("ShaderNodeMath"); ms_gain.operation = "MULTIPLY"; ms_gain.use_clamp = True; ms_gain.inputs[1].default_value = 4.5; ms_gain.location = (-20, -1320)
                tree.links.new(dz.outputs[0], ms_gain.inputs[0])
                tree.links.new(ms_gain.outputs[0], gn.inputs["Micro Sheen"])
        if "_E" in aux and record.get("_UseEmission") != 0:
            en = tree.nodes.new("ShaderNodeTexImage"); en.name = "ef_aux_e"; en.image = _load_image(aux["_E"], non_color=False); en.location = (-950, -900)
            tree.links.new(en.outputs["Color"], gn.inputs["Emission"])
        elif max(orig_emit) > 0.01:
            gn.inputs["Emission"].default_value = (orig_emit[0], orig_emit[1], orig_emit[2], 1.0)
        elif is_glow_mat:
            if base_node is not None:
                tree.links.new(base_col, gn.inputs["Emission"])
            else:
                gn.inputs["Emission"].default_value = (fallback_col[0] * 0.85, fallback_col[1] * 0.85, fallback_col[2] * 0.85, 1.0)
        if cloth_clip and base_node is not None and not is_cutout:
            clip = tree.nodes.new("ShaderNodeMath")
            clip.operation = "GREATER_THAN"
            clip.label = "Actor Alpha Test"
            clip.inputs[1].default_value = cloth_clip
            tree.links.new(base_node.outputs["Alpha"], clip.inputs[0])
            _emit_with_alpha(gn.outputs["Color"], clip.outputs[0])
        elif (is_cutout or is_sheer) and base_node is not None:
            _emit_with_alpha(gn.outputs["Color"], base_node.outputs["Alpha"], blend_mode="BLENDED", overlap=False)
        elif has_holes and base_node is not None:
            _emit_with_alpha(gn.outputs["Color"], base_node.outputs["Alpha"], blend_mode=_alpha_blend_mode(a_stats), overlap=False)
        else:
            _emit_with_alpha(gn.outputs["Color"], None, blend_mode="DITHERED", overlap=False)

    elif kind == "tights":
        grp = _ensure_static_group("EF_Shader_Tights", _build_tights_group)
        gn = tree.nodes.new("ShaderNodeGroup"); gn.node_tree = grp; gn.location = (280, 60)
        if base_node is not None:
            tree.links.new(base_col, gn.inputs["Base Color"])
        else:
            gn.inputs["Base Color"].default_value = base_col
        aux = _find_aux_textures(base_path, ["_N", "_P"]) if base_path else {}
        if "_N" in aux:
            n_out = _build_material_pair_normal(tree, _load_image(aux["_N"], non_color=True), "EF Tights Normal", strength=0.90, flip_y=False)
            tree.links.new(n_out, gn.inputs["Normal"])
            gn.inputs["Normal Mix"].default_value = 1.0
        if "_P" in aux:
            tp = tree.nodes.new("ShaderNodeTexImage"); tp.name = "ef_aux_tights_p"; tp.image = _load_image(aux["_P"], non_color=True); tp.location = (-950, -320)
            tsep = tree.nodes.new("ShaderNodeSeparateColor"); tsep.location = (-680, -320)
            tree.links.new(tp.outputs["Color"], tsep.inputs[0])
            km = tree.nodes.new("ShaderNodeMath"); km.operation = "SUBTRACT"; km.use_clamp = True
            km.inputs[0].default_value = 1.0; km.location = (-440, -280)
            tree.links.new(tsep.outputs[1], km.inputs[1])
            tree.links.new(km.outputs[0], gn.inputs["Knee Mask"])
            tree.links.new(tsep.outputs[2], gn.inputs["AO"])
            tree.links.new(tp.outputs["Alpha"], gn.inputs["Smoothness"])
        _emit_with_alpha(gn.outputs["Color"], None, blend_mode="DITHERED", overlap=False)

    elif kind == "eye":
        grp = _ensure_static_group("EF_Shader_Eye", _build_eye_group)
        gn = tree.nodes.new("ShaderNodeGroup"); gn.node_tree = grp; gn.location = (220, 60)
        if base_node is not None:
            tree.links.new(base_col, gn.inputs["Base Color"])
        else:
            gn.inputs["Base Color"].default_value = base_col
        # Converted PMX atlases may already have the inverse emission
        # mask in their albedo. It must never cut holes into the iris.
        packed_iris = other_d_img is None and (_is_actor_map(base_img, "iris")
                        or "iris_inverted_alpha" in tok)
        mask_image = base_img if packed_iris else other_d_img
        mask_mode = _iris_mask_mode(mask_image)
        if mask_mode:
            od = tree.nodes.new("ShaderNodeTexImage"); od.name = "ef_aux_od"; od.image = mask_image; od.location = (-950, -240)
            try:
                od.extension = "EXTEND"
            except Exception:
                pass
            if mask_mode == "inverse":
                inv_ia = tree.nodes.new("ShaderNodeMath"); inv_ia.operation = "SUBTRACT"; inv_ia.use_clamp = True
                inv_ia.inputs[0].default_value = 1.0; inv_ia.location = (-660, -240)
                tree.links.new(od.outputs["Alpha"], inv_ia.inputs[1])
                tree.links.new(inv_ia.outputs[0], gn.inputs["Iris Alpha"])
            else:
                tree.links.new(od.outputs["Alpha"], gn.inputs["Iris Alpha"])
            gn.inputs["Has Iris Alpha"].default_value = 1.0
        mc_p = _find_common_texture(any_base, ("matcap",)) if any_base else None
        if mc_p:
            ng = tree.nodes.new("ShaderNodeNewGeometry"); ng.location = (-1350, -560)
            vt = tree.nodes.new("ShaderNodeVectorTransform"); vt.vector_type = "NORMAL"; vt.convert_from = "WORLD"; vt.convert_to = "CAMERA"; vt.location = (-1160, -560)
            tree.links.new(ng.outputs["Normal"], vt.inputs["Vector"])
            vm = tree.nodes.new("ShaderNodeVectorMath"); vm.operation = "MULTIPLY_ADD"; vm.inputs[1].default_value = (0.5, 0.5, 0.0); vm.inputs[2].default_value = (0.5, 0.5, 0.0); vm.location = (-960, -560)
            tree.links.new(vt.outputs["Vector"], vm.inputs[0])
            mc = tree.nodes.new("ShaderNodeTexImage"); mc.name = "ef_aux_matcap"; mc.image = _load_image(mc_p, non_color=False); mc.location = (-720, -560)
            try:
                mc.extension = "EXTEND"
            except Exception:
                pass
            tree.links.new(vm.outputs["Vector"], mc.inputs["Vector"])
            tree.links.new(mc.outputs["Color"], gn.inputs["Matcap"])
        a_st = _image_alpha_stats(base_img) if base_node is not None else (1.0, 0.0, 0.0)
        if base_node is not None and not packed_iris and a_st[1] >= 0.01:
            _emit_with_alpha(gn.outputs["Color"], base_node.outputs["Alpha"], blend_mode="BLENDED" if a_st[2] > 0.02 else "DITHERED", overlap=False)
        else:
            _emit_with_alpha(gn.outputs["Color"], None, blend_mode="DITHERED", overlap=False)

        # Reuse the feature pass. Only the visible front of the iris can
        # contribute, at lower contrast than the brow and lash line.
        _attach_aov(tree, AOV_BROW_COL, gn.outputs["Color"], loc=(900, -180))
        _attach_aov(tree, AOV_BROW_MASK, 0.42, is_value=True, gate_front=True, loc=(900, -340))

    elif kind == "eye_hl":
        grp = _ensure_static_group("EF_Shader_EyeHL", lambda: _build_simple_group("EF_Shader_EyeHL", (1.22, 1.18, 1.18)))
        gn = tree.nodes.new("ShaderNodeGroup"); gn.node_tree = grp; gn.location = (220, 60)
        if base_node is not None:
            tree.links.new(base_col, gn.inputs["Base Color"])
        else:
            gn.inputs["Base Color"].default_value = base_col
        a_st = _image_alpha_stats(base_img) if base_node is not None else (1.0, 0.0, 0.0)
        if base_node is not None and a_st[0] < 0.5:
            _emit_with_alpha(gn.outputs["Color"], base_node.outputs["Alpha"], blend_mode=_alpha_blend_mode(a_st), overlap=False)
        else:
            _emit_with_alpha(gn.outputs["Color"], None, blend_mode="DITHERED", overlap=False)

    elif kind == "sclera":
        grp = _ensure_static_group("EF_Shader_Sclera", lambda: _build_simple_group("EF_Shader_Sclera", (1.08, 1.11, 1.19), light_curve=(0.06, 0.98)))
        gn = tree.nodes.new("ShaderNodeGroup"); gn.node_tree = grp; gn.location = (220, 60)
        if base_node is not None:
            tree.links.new(base_col, gn.inputs["Base Color"])
        else:
            gn.inputs["Base Color"].default_value = base_col
        _emit_with_alpha(gn.outputs["Color"], None, blend_mode="DITHERED", overlap=False)

    elif kind == "brow_lash":
        grp = _ensure_static_group("EF_Shader_BrowLash", lambda: _build_simple_group("EF_Shader_BrowLash", (0.88, 0.78, 0.76)))
        gn = tree.nodes.new("ShaderNodeGroup"); gn.node_tree = grp; gn.location = (220, 60)
        if base_node is not None:
            tree.links.new(base_col, gn.inputs["Base Color"])
        else:
            gn.inputs["Base Color"].default_value = base_col
        a_st = _image_alpha_stats(base_img) if base_node is not None else (1.0, 0.0, 0.0)
        if base_node is not None and a_st[0] < 0.5:
            _emit_with_alpha(gn.outputs["Color"], base_node.outputs["Alpha"], blend_mode=_alpha_blend_mode(a_st), overlap=False)
        else:
            _emit_with_alpha(gn.outputs["Color"], None, blend_mode="DITHERED", overlap=False)
        _attach_aov(tree, AOV_BROW_COL, gn.outputs["Color"], is_value=False, loc=(900, -180))
        _attach_aov(tree, AOV_BROW_MASK, 1.0, is_value=True, gate_front=True, loc=(900, -340))

    else:  # other (口内 etc.)
        grp = _ensure_static_group("EF_Shader_Other", lambda: _build_simple_group("EF_Shader_Other", (0.96, 0.88, 0.88)))
        gn = tree.nodes.new("ShaderNodeGroup"); gn.node_tree = grp; gn.location = (220, 60)
        if base_node is not None:
            tree.links.new(base_col, gn.inputs["Base Color"])
        else:
            gn.inputs["Base Color"].default_value = base_col
        oth_out_col = gn.outputs["Color"]
        _oth_aux = _find_aux_textures(base_path, ["_E"]) if base_path else {}
        if "_E" in _oth_aux:
            _oth_en = tree.nodes.new("ShaderNodeTexImage"); _oth_en.name = "ef_aux_e"; _oth_en.image = _load_image(_oth_aux["_E"], non_color=False); _oth_en.location = (-950, -560)
            oth_out_col = _apply_emit_add(oth_out_col, _oth_en.outputs["Color"], strength=1.15)
        a_st = _image_alpha_stats(base_img) if base_node is not None else (1.0, 0.0, 0.0)
        if base_node is not None and (a_st[0] < 0.95 or a_st[2] >= 0.10):
            _emit_with_alpha(oth_out_col, base_node.outputs["Alpha"], blend_mode=_alpha_blend_mode(a_st), overlap=False)
        else:
            _emit_with_alpha(oth_out_col, None, blend_mode="DITHERED", overlap=False)

    _finalize_tree(tree)
    return kind


# --------------------------------------------------------------------------
# Dedicated compositor pass: EF_SeeThrough_Beauty
# --------------------------------------------------------------------------
def _build_compositor_group():
    grp = bpy.data.node_groups.get(COMP_GROUP_NAME)
    if grp is not None:
        for n in list(grp.nodes):
            grp.nodes.remove(n)
    else:
        grp = bpy.data.node_groups.new(COMP_GROUP_NAME, "CompositorNodeTree")
    try:
        for item in list(grp.interface.items_tree):
            grp.interface.remove(item)
    except Exception:
        pass
    inputs = (
        ("Image", "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
        ("Depth", "NodeSocketFloat", 1.0),
        ("Transp", "NodeSocketColor", (1.0, 1.0, 1.0, 1.0)),
        ("BrowLash Col", "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
        ("BrowLash Mask", "NodeSocketFloat", 0.0),
        ("Face Mask", "NodeSocketFloat", 0.0),
        ("Brow Through", "NodeSocketFloat", DEFAULT_BROW_THROUGH),
        ("Fallback Fringe", "NodeSocketFloat", 0.0),
    )
    for nm, ty, dv in inputs:
        s = mmt_compat.add_group_socket(grp, nm, "INPUT", ty)
        if s is not None:
            try:
                s.default_value = dv
            except Exception:
                pass
    mmt_compat.add_group_socket(grp, "Image", "OUTPUT", "NodeSocketColor")

    nodes, links = grp.nodes, grp.links
    src = nodes.new("NodeGroupInput"); src.location = (-1100, 0)
    sink = nodes.new("NodeGroupOutput"); sink.location = (640, 0)

    def _m(op, label, a, b, clamp=False, loc=(0, 0)):
        n = nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp; n.label = label; n.location = loc
        if hasattr(a, "is_output"):
            links.new(a, n.inputs[0])
        else:
            n.inputs[0].default_value = float(a)
        if hasattr(b, "is_output"):
            links.new(b, n.inputs[1])
        else:
            n.inputs[1].default_value = float(b)
        return n.outputs[0]

    # Soft ramp gate for semi-transparent bangs (0.35..0.85), still excluding 发影(~0.24)
    sep = nodes.new("CompositorNodeSeparateColor"); sep.label = "Transp Split"; sep.location = (-880, -80)
    try:
        sep.mode = "RGB"
    except Exception:
        pass
    links.new(src.outputs["Transp"], sep.inputs[0])
    hair_only = _m("MULTIPLY", "EF Hair Only Gate", _m("SUBTRACT", "EF Alpha Bias", sep.outputs["Alpha"], 0.35, loc=(-700, -80)), 2.0, clamp=True, loc=(-520, -80))

    # Crisp MIX brow/lash (and top-eye edge) see-through — never MULTIPLY-darkens uncovered eyes!
    over_m = _m("MULTIPLY", "EF Brow Through Mask", _m("MULTIPLY", "EF Brow Hair Gate", src.outputs["BrowLash Mask"], hair_only, clamp=True, loc=(-340, 180)), src.outputs["Brow Through"], clamp=True, loc=(-160, 180))
    b_mix, ba, bb, b_out = mmt_compat.mix_node(grp, "MIX", 0.0)
    b_mix.label = "EF Brow See-Through Mix"; b_mix.location = (80, 180)
    links.new(over_m, mmt_compat.factor_socket(b_mix) or b_mix.inputs[0])
    links.new(src.outputs["Image"], ba)
    links.new(src.outputs["BrowLash Col"], bb)

    # Fallback displaced fringe shadow (only active when model has NO 发影 mesh)
    safe_d = _m("MAXIMUM", "EF Safe Depth", src.outputs["Depth"], 0.85, loc=(-700, -320))
    step_x = _m("DIVIDE", "EF Fringe X", 0.0, safe_d, loc=(-520, -260))
    step_y = _m("DIVIDE", "EF Fringe Y", -6.0, safe_d, loc=(-520, -400))
    face_hair = _m("MULTIPLY", "EF Face Hair Gate", hair_only, src.outputs["Face Mask"], clamp=True, loc=(-340, -180))
    disp = nodes.new("CompositorNodeDisplace"); disp.label = "EF Fringe Displace"; disp.location = (-160, -220)
    links.new(face_hair, disp.inputs[0])
    disp_vec = disp.inputs.get("Displacement")
    if disp_vec is not None:
        comb = mmt_compat.gn_node(nodes, "ShaderNodeCombineXYZ", "CompositorNodeCombineXYZ")
        if comb is not None:
            comb.location = (-340, -360)
            links.new(step_x, comb.inputs[0])
            links.new(step_y, comb.inputs[1])
            links.new(comb.outputs[0], disp_vec)
    else:
        if len(disp.inputs) > 1 and hasattr(disp.inputs[1], "default_value"):
            try:
                v = disp.inputs[1].default_value
                disp.inputs[1].default_value = (1.0, 1.0, 0.0) if len(v) == 3 else (1.0, 1.0)
            except Exception:
                pass
        if len(disp.inputs) > 3:
            links.new(step_x, disp.inputs[2])
            links.new(step_y, disp.inputs[3])
    delta = _m("SUBTRACT", "EF Fringe Delta", disp.outputs["Image"], hair_only, loc=(20, -220))
    f_gate = _m("MULTIPLY", "EF Fringe Fac", _m("MULTIPLY", "EF Fringe Face", delta, src.outputs["Face Mask"], clamp=True, loc=(180, -220)), src.outputs["Fallback Fringe"], clamp=True, loc=(300, -220))
    s_mix, sa, sb, s_out = mmt_compat.mix_node(grp, "MULTIPLY", 0.0)
    s_mix.label = "EF Fallback Fringe Shadow"; s_mix.location = (440, 0)
    links.new(f_gate, mmt_compat.factor_socket(s_mix) or s_mix.inputs[0])
    links.new(b_out, sa)
    sb.default_value = (0.83, 0.74, 0.70, 1.0)
    links.new(s_out, sink.inputs[0])
    _finalize_tree(grp)
    return grp


def _ensure_aov(view_layer, name, kind):
    item = view_layer.aovs.get(name)
    if item is None:
        item = view_layer.aovs.add()
        item.name = name
    item.type = kind
    return item


def _setup_compositor(context, has_hair_shadow_mesh):
    scene = context.scene
    layer = context.view_layer
    for nm, kind in AOV_SPECS:
        try:
            _ensure_aov(layer, nm, kind)
        except Exception:
            pass
    if hasattr(layer, "use_pass_z") and _KEY_PREV_PASS_Z not in scene:
        scene[_KEY_PREV_PASS_Z] = bool(layer.use_pass_z)
    if hasattr(layer, "use_pass_z"):
        layer.use_pass_z = True
    eevee = getattr(layer, "eevee", None)
    if eevee is not None and hasattr(eevee, "use_pass_transparent"):
        if _KEY_PREV_PASS_TRANSP not in scene:
            scene[_KEY_PREV_PASS_TRANSP] = bool(eevee.use_pass_transparent)
        eevee.use_pass_transparent = True

    tree, _api = mmt_compat.scene_tree(scene)
    for n in [item for item in tree.nodes if item.name == COMP_HOLDER_NAME]:
        for lk in list(tree.links):
            if lk.from_node == n or lk.to_node == n:
                tree.links.remove(lk)
        tree.nodes.remove(n)

    # Reuse Render Layers if required AOV sockets exist; otherwise preserve outgoing non-EF links while recreating
    layers = next((n for n in tree.nodes if n.bl_idname == "CompositorNodeRLayers"), None)
    need_socks = (AOV_BROW_COL, AOV_BROW_MASK, AOV_FACE_MASK)
    if layers is None or any(mmt_compat.socket_out(layers, s, kind=None) is None for s in need_socks):
        saved_links = []
        if layers is not None:
            for lk in list(tree.links):
                if lk.from_node == layers and lk.to_node.name != COMP_HOLDER_NAME:
                    saved_links.append((lk.from_socket.name, lk.to_node, lk.to_socket))
            tree.nodes.remove(layers)
        layers = mmt_compat.find_layers(tree, True)
        for out_nm, to_node, to_sock in saved_links:
            up = mmt_compat.socket_out(layers, out_nm, kind=None)
            if up is not None:
                try:
                    tree.links.new(up, to_sock)
                except Exception:
                    pass
    sink = mmt_compat.find_sink(tree, True)
    grp = _build_compositor_group()
    holder = tree.nodes.new("CompositorNodeGroup")
    holder.node_tree = grp
    holder.name = COMP_HOLDER_NAME
    holder.label = "EF See-Through"
    holder.location = (120, 0)

    def _link_out(out_names, in_name):
        sock_in = holder.inputs.get(in_name)
        if sock_in is None:
            return
        for cand in out_names:
            up = mmt_compat.socket_out(layers, cand, kind=None)
            if up is not None:
                tree.links.new(up, sock_in)
                return

    # Splice inline before sink, preserving any existing upstream post-FX node
    s_in = next((s for s in sink.inputs if s.name == "Image"), None) if sink is not None else None
    if s_in is not None and s_in.is_linked and holder.inputs.get("Image") is not None:
        upstream_sock = s_in.links[0].from_socket
        if upstream_sock.node != layers:
            tree.links.new(upstream_sock, holder.inputs["Image"])
        else:
            _link_out(("Image",), "Image")
    else:
        _link_out(("Image",), "Image")
    _link_out(("Depth", "Z"), "Depth")
    # Scene alpha includes solid skin. Missing transparency pass must fail
    # closed rather than promoting every opaque pixel to a hair pixel.
    holder.inputs["Transp"].default_value = (0.0, 0.0, 0.0, 0.0)
    _link_out(("Transp", "Transparent"), "Transp")
    _link_out((AOV_BROW_COL,), "BrowLash Col")
    _link_out((AOV_BROW_MASK,), "BrowLash Mask")
    _link_out((AOV_FACE_MASK,), "Face Mask")

    if holder.inputs.get("Brow Through") is not None:
        holder.inputs["Brow Through"].default_value = float(getattr(scene, "ef_brow_through", DEFAULT_BROW_THROUGH))
    if holder.inputs.get("Fallback Fringe") is not None:
        holder.inputs["Fallback Fringe"].default_value = 0.0 if has_hair_shadow_mesh else 0.85

    if s_in is not None:
        for lk in list(s_in.links):
            tree.links.remove(lk)
        tree.links.new(holder.outputs["Image"], s_in)


def _remove_compositor(context):
    scene = context.scene
    layer = context.view_layer
    tree = mmt_compat.existing_tree(scene)
    if tree is not None:
        for n in [item for item in tree.nodes if item.name == COMP_HOLDER_NAME]:
            for lk in list(tree.links):
                if lk.from_node == n or lk.to_node == n:
                    tree.links.remove(lk)
            tree.nodes.remove(n)
        layers = next((n for n in tree.nodes if n.bl_idname == "CompositorNodeRLayers"), None)
        sink = next((n for n in tree.nodes if n.bl_idname in ("CompositorNodeComposite", "CompositorNodeViewer", "NodeGroupOutput")), None)
        if layers is not None and sink is not None:
            img_out = mmt_compat.socket_out(layers, "Image", kind=None)
            img_in = next((s for s in sink.inputs if s.name == "Image"), None)
            if img_out is not None and img_in is not None and not img_in.is_linked:
                tree.links.new(img_out, img_in)
    for nm, _k in AOV_SPECS:
        try:
            it = layer.aovs.get(nm)
            if it is not None:
                layer.aovs.remove(it)
        except Exception:
            pass
    if _KEY_PREV_PASS_Z in scene and hasattr(layer, "use_pass_z"):
        layer.use_pass_z = bool(scene[_KEY_PREV_PASS_Z])
        del scene[_KEY_PREV_PASS_Z]
    eevee = getattr(layer, "eevee", None)
    if _KEY_PREV_PASS_TRANSP in scene and eevee is not None and hasattr(eevee, "use_pass_transparent"):
        eevee.use_pass_transparent = bool(scene[_KEY_PREV_PASS_TRANSP])
        del scene[_KEY_PREV_PASS_TRANSP]


# --------------------------------------------------------------------------
# Dedicated standalone inverted-hull outlines: EF_Outline
# --------------------------------------------------------------------------
def _hidden_edge_material():
    mat = bpy.data.materials.get(HIDDEN_EDGE_NAME)
    if mat is None:
        mat = bpy.data.materials.new(HIDDEN_EDGE_NAME)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (300, 0)
    tr = nt.nodes.new("ShaderNodeBsdfTransparent"); tr.location = (40, 0)
    tr.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(tr.outputs["BSDF"], out.inputs["Surface"])
    mat.use_backface_culling = True
    _set_srm(mat, "BLENDED", overlap=False)
    return mat


def _build_edge_material(src_mat, kind):
    if kind != "cloth":
        return _hidden_edge_material()
    nm_low = str(getattr(src_mat, "name", "") or "").lower()
    if any(k in nm_low for k in ("alpha", "透明", "lace", "纱", "紗")):
        return _hidden_edge_material()
    ename = EDGE_PREFIX + src_mat.name
    emat = bpy.data.materials.get(ename)
    if emat is None:
        emat = bpy.data.materials.new(ename)
    emat.use_nodes = True
    nt = emat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (600, 0)
    emit = nt.nodes.new("ShaderNodeEmission"); emit.location = (360, 0)
    emit.inputs["Strength"].default_value = 1.0
    bp = _material_base_path(src_mat)
    if bp:
        tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = _material_base_image(src_mat) or _load_image(bp, non_color=False); tex.location = (-360, 0)
        hsv = mmt_compat.gn_node(nt.nodes, "ShaderNodeHueSaturation")
        if hsv is not None:
            hsv.location = (40, 0)
            if kind in ("face", "skin"):
                hsv.inputs["Hue"].default_value = 0.495
                hsv.inputs["Saturation"].default_value = 0.75
                hsv.inputs["Value"].default_value = 0.55
            elif kind == "hair":
                hsv.inputs["Hue"].default_value = 0.50
                hsv.inputs["Saturation"].default_value = 0.80
                hsv.inputs["Value"].default_value = 0.45
            else:
                hsv.inputs["Hue"].default_value = 0.50
                hsv.inputs["Saturation"].default_value = 0.65
                hsv.inputs["Value"].default_value = 0.30
            nt.links.new(tex.outputs["Color"], hsv.inputs["Color"])
            nt.links.new(hsv.outputs["Color"], emit.inputs["Color"])
        else:
            nt.links.new(tex.outputs["Color"], emit.inputs["Color"])
    else:
        emit.inputs["Color"].default_value = (0.18, 0.16, 0.16, 1.0)
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    emat.use_backface_culling = True
    if kind == "hair":
        _set_srm(emat, "BLENDED", overlap=False)
    else:
        _set_srm(emat, "DITHERED", overlap=False)
    return emat


def _build_outlines(objects, scene):
    if not bool(getattr(scene, "ef_outline_enable", DEFAULT_OUTLINE_ENABLE)):
        _remove_outlines(objects)
        return
    width = float(getattr(scene, "ef_outline_width", DEFAULT_OUTLINE_WIDTH))
    for obj in objects:
        if obj.type != "MESH" or obj.data is None:
            continue
        _remove_outlines([obj])
        base_slots = len(obj.material_slots)
        if base_slots == 0:
            continue
        obj[_KEY_BASE_SLOTS] = base_slots
        edge_mats = []
        outline_slot_indices = set()
        for idx, slot in enumerate(obj.material_slots):
            mat = slot.material
            kind = classify_material(mat) if mat is not None else None
            if kind is None:
                edge_mats.append(_hidden_edge_material())
            else:
                # Reuse the actual coverage decision. A transparent skill,
                # alpha-test, lace or blended slot must not cast a solid shell.
                opaque = (kind == "cloth" and mat.node_tree is not None
                          and not any(n.type == "BSDF_TRANSPARENT" for n in mat.node_tree.nodes))
                if (opaque and "+" not in mat.name and "＋" not in mat.name
                        and _material_orig_alpha(mat) >= 0.99):
                    outline_slot_indices.add(idx)
                    edge_mats.append(_build_edge_material(mat, kind))
                else:
                    edge_mats.append(_hidden_edge_material())
        for em in edge_mats:
            obj.data.materials.append(em)
        # Mask outline strictly to solid body/cloth/hair/tights (keeps mouth slit & eyes clean!)
        vg = obj.vertex_groups.get(OUTLINE_VGROUP_NAME)
        if vg is None:
            vg = obj.vertex_groups.new(name=OUTLINE_VGROUP_NAME)
        verts_on = set()
        for poly in obj.data.polygons:
            if poly.material_index in outline_slot_indices:
                verts_on.update(poly.vertices)
        if verts_on:
            vg.add(sorted(verts_on), 1.0, "REPLACE")
        mod = obj.modifiers.new(OUTLINE_MOD_NAME, "SOLIDIFY")
        mod.thickness = max(0.0, width * 0.022)
        mod.offset = 1.0
        mod.use_flip_normals = True
        mod.use_rim = False
        mod.material_offset = base_slots
        mod.vertex_group = OUTLINE_VGROUP_NAME
        if hasattr(mod, "thickness_factor"):
            mod.thickness_factor = 0.0
        elif hasattr(mod, "thickness_vertex_group"):
            mod.thickness_vertex_group = 0.0


def _remove_outlines(objects=None):
    pool = list(objects) if objects is not None else [o for o in bpy.data.objects if o.type == "MESH"]
    for obj in pool:
        mod = obj.modifiers.get(OUTLINE_MOD_NAME)
        if mod is not None:
            try:
                obj.modifiers.remove(mod)
            except Exception:
                pass
        vg = obj.vertex_groups.get(OUTLINE_VGROUP_NAME)
        if vg is not None:
            try:
                obj.vertex_groups.remove(vg)
            except Exception:
                pass
        base_slots = int(obj.get(_KEY_BASE_SLOTS, 0) or 0)
        if base_slots > 0 and obj.data is not None:
            while len(obj.data.materials) > base_slots:
                try:
                    obj.data.materials.pop(index=len(obj.data.materials) - 1)
                except Exception:
                    break
        if _KEY_BASE_SLOTS in obj:
            del obj[_KEY_BASE_SLOTS]
        elif obj.data is not None:
            for idx in range(len(obj.data.materials) - 1, -1, -1):
                m = obj.data.materials[idx]
                if m is not None and m.name.startswith(EDGE_PREFIX):
                    try:
                        obj.data.materials.pop(index=idx)
                    except Exception:
                        break


def update_outline_width(scene):
    width = float(getattr(scene, "ef_outline_width", DEFAULT_OUTLINE_WIDTH))
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        mod = obj.modifiers.get(OUTLINE_MOD_NAME)
        if mod is not None:
            mod.thickness = max(0.0, width * 0.022)


def update_outline_enable(scene):
    enabled = bool(getattr(scene, "ef_outline_enable", DEFAULT_OUTLINE_ENABLE))
    missing = []
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        mod = obj.modifiers.get(OUTLINE_MOD_NAME)
        if mod is not None:
            mod.show_viewport = enabled
            mod.show_render = enabled
        elif enabled and _is_ef_active():
            if any(s.material is not None and classify_material(s.material) == "cloth" for s in obj.material_slots):
                missing.append(obj)
    if enabled and missing:
        _build_outlines(missing, scene)


# --------------------------------------------------------------------------
# Live rig synchronization (lights, head axes, world bg luma, params)
# --------------------------------------------------------------------------
def _is_ef_active():
    return any(g.name.startswith("EF_Shader_") for g in bpy.data.node_groups)


def _find_head_axes(scene, depsgraph=None):
    # O(1) cached head-bone rig calibration (360-degree safe, never flips >90 deg)
    arm = None
    for obj in bpy.data.objects:
        if obj.type == "ARMATURE" and obj.pose is not None:
            arm = obj
            break
    if arm is not None:
        ckey = arm.name
        cached = _HEAD_CACHE.get(ckey)
        if cached is not None:
            bone_name, local_fwd = cached
            try:
                eval_arm = arm.evaluated_get(depsgraph) if depsgraph is not None else arm
                pb = eval_arm.pose.bones.get(bone_name)
                if pb is not None:
                    w3 = (eval_arm.matrix_world @ pb.matrix).to_3x3()
                    fwd = w3 @ local_fwd
                    fwd_xy = Vector((fwd.x, fwd.y, 0.0))
                    if fwd_xy.length > 1e-4:
                        fwd_xy.normalize()
                        right_xy = Vector((-fwd_xy.y, fwd_xy.x, 0.0)).normalized()
                        return tuple(fwd_xy), tuple(right_xy)
            except Exception:
                pass
            _HEAD_CACHE.pop(ckey, None)

    # One-time rest face forward calibration from face mesh normals
    rest_fwd = Vector((0.0, -1.0, 0.0))
    n_sum = Vector((0.0, 0.0, 0.0))
    n_cnt = 0
    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.data is None:
            continue
        face_slots = {i for i, s in enumerate(obj.material_slots)
                      if s.material is not None and classify_material(s.material) == "face"}
        if not face_slots:
            continue
        rot = obj.matrix_world.to_3x3()
        for poly in obj.data.polygons:
            if poly.material_index in face_slots:
                wn = rot @ poly.normal
                n_sum += Vector((wn.x, wn.y, 0.0))
                n_cnt += 1
    if n_cnt > 0 and n_sum.length > 1e-4:
        rest_fwd = n_sum.normalized()

    fwd = rest_fwd
    right = Vector((-fwd.y, fwd.x, 0.0)).normalized()
    for obj in bpy.data.objects:
        if obj.type != "ARMATURE" or obj.pose is None:
            continue
        for pb in obj.pose.bones:
            nm = pb.name.lower()
            if any(h in nm or h in pb.name for h in _HEAD_BONE_HINTS):
                try:
                    # Calibrate local_fwd in rest bone space so >90 deg turns never flip sign
                    b_rest = obj.data.bones.get(pb.name)
                    if b_rest is not None:
                        rest_w3 = (obj.matrix_world @ b_rest.matrix_local).to_3x3().normalized()
                        local_fwd = (rest_w3.inverted() @ rest_fwd).normalized()
                        _HEAD_CACHE[obj.name] = (pb.name, local_fwd)
                        eval_arm = obj.evaluated_get(depsgraph) if depsgraph is not None else obj
                        epb = eval_arm.pose.bones.get(pb.name) or pb
                        cur_f = (eval_arm.matrix_world @ epb.matrix).to_3x3() @ local_fwd
                        cf = Vector((cur_f.x, cur_f.y, 0.0))
                        if cf.length > 1e-4:
                            cf.normalize()
                            right = Vector((-cf.y, cf.x, 0.0)).normalized()
                            return tuple(cf), tuple(right)
                except Exception:
                    pass
    return tuple(fwd), tuple(right)


def _target_center(scene):
    ckey = scene.name if scene is not None else ""
    if ckey in _CENTER_CACHE:
        return _CENTER_CACHE[ckey]
    pts = []
    for obj in scene.objects:
        if obj.type != "MESH" or obj.data is None:
            continue
        if not any(s.material is not None and classify_material(s.material) in ("face", "skin", "cloth") for s in obj.material_slots):
            continue
        for c in obj.bound_box:
            pts.append(obj.matrix_world @ Vector(c))
    if not pts:
        ctr = Vector((0.0, 0.0, 1.0))
    else:
        mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        ctr = (mn + mx) * 0.5
    _CENTER_CACHE[ckey] = ctr
    return ctr


def _main_light_dir_and_energy(scene, depsgraph=None):
    best = None
    best_score = -1.0
    for obj in scene.objects:
        if obj.type != "LIGHT" or obj.data is None or getattr(obj, "hide_render", False):
            continue
        ld = obj.data
        e = float(getattr(ld, "energy", 0.0))
        if e <= 0.0:
            continue
        score = e * (10.0 if ld.type == "SUN" else 1.0)
        if score > best_score:
            best_score = score
            best = obj
    if best is None:
        return (-0.04, -0.36, 0.93), 0.0
    ld = best.data
    e = float(getattr(ld, "energy", 0.0))
    try:
        ev = best.evaluated_get(depsgraph) if depsgraph is not None else best
        if ld.type == "POINT":
            lpos = ev.matrix_world.to_translation()
            d = (lpos - _target_center(scene))
            d = d.normalized() if d.length > 1e-4 else Vector((-0.04, -0.36, 0.93))
        else:
            # Blender directional/area/spot lights emit along local -Z -> direction TO light is +Z
            d = (ev.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    except Exception:
        d = Vector((-0.04, -0.36, 0.93))
    # Only SUN lights drive EEVEE directional cast-shadow normalization (prevents Point/Area darkening bug!)
    if ld.type == "SUN":
        try:
            lc = ld.color
            lum = 0.2126 * float(lc[0]) + 0.7152 * float(lc[1]) + 0.0722 * float(lc[2])
        except Exception:
            lum = 1.0
        sun_cast_e = max(0.0, e * lum)
    else:
        sun_cast_e = 0.0
    return (float(d.x), float(d.y), float(d.z)), sun_cast_e


def _world_bg_luma(world):
    if world is None or not getattr(world, "use_nodes", False) or world.node_tree is None:
        return 0.0
    # Match by bl_idname, never localized node name ("Background" vs "背景")!
    bg = next((n for n in world.node_tree.nodes if n.bl_idname == "ShaderNodeBackground"), None)
    if bg is None:
        return 0.0
    try:
        col = bg.inputs["Color"].default_value
        strength = float(bg.inputs["Strength"].default_value)
        luma = 0.2126 * float(col[0]) + 0.7152 * float(col[1]) + 0.0722 * float(col[2])
        return max(0.0, luma * strength)
    except Exception:
        return 0.0


def sync_live_rig(scene=None, depsgraph=None):
    """Update world['ef_live_*'] uniforms (no-op if no EF_Shader_* exists)."""
    if mmt_compat.off_main_thread():
        return False
    if not _is_ef_active():
        return False
    scene = scene or getattr(bpy.context, "scene", None)
    if scene is None:
        return False
    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("EF_World")
        scene.world = world

    ldir, sun_e = _main_light_dir_and_energy(scene, depsgraph=depsgraph)
    hfwd, hright = _find_head_axes(scene, depsgraph=depsgraph)
    bg_luma = _world_bg_luma(world)
    eng = str(getattr(getattr(scene, "render", None), "engine", "") or "")
    is_eevee = 1.0 if "EEVEE" in eng.upper() else 0.0

    vals = {
        EF_LIVE_LIGHT: tuple(round(float(x), 5) for x in ldir),
        EF_LIVE_HEAD_FWD: tuple(round(float(x), 5) for x in hfwd),
        EF_LIVE_HEAD_RIGHT: tuple(round(float(x), 5) for x in hright),
        EF_LIVE_SUN_INFO: (round(float(sun_e), 5), round(float(bg_luma), 5), is_eevee),
        EF_LIVE_PARAMS: (
            round(max(0.0, min(1.0, float(getattr(scene, "ef_shadow_strength", DEFAULT_SHADOW_STRENGTH)))), 5),
            round(max(0.0, min(2.0, float(getattr(scene, "ef_skin_sss", DEFAULT_SKIN_SSS)))), 5),
            round(max(0.0, min(2.0, float(getattr(scene, "ef_bangs_shadow_strength", DEFAULT_BANGS_SHADOW)))), 5),
        ),
    }
    changed = False
    for k, v in vals.items():
        cur = world.get(k)
        if cur is None or tuple(round(float(x), 5) for x in cur) != v:
            world[k] = v
            changed = True
    if changed:
        try:
            world.update_tag()
        except Exception:
            pass
    # Also push brow through to compositor node if present
    tree = mmt_compat.existing_tree(scene)
    if tree is not None:
        holder = tree.nodes.get(COMP_HOLDER_NAME)
        if holder is not None and holder.inputs.get("Brow Through") is not None:
            try:
                holder.inputs["Brow Through"].default_value = float(getattr(scene, "ef_brow_through", DEFAULT_BROW_THROUGH))
            except Exception:
                pass
    return True


# --------------------------------------------------------------------------
# Standalone backup, apply, and restore
# --------------------------------------------------------------------------
def _target_meshes(context):
    objs = mmt_util.target_objects(context)
    return [o for o in objs if o.type == "MESH"]


def _backup_material(material, scene):
    bname = BACKUP_PREFIX + material.name
    if bpy.data.materials.get(bname) is not None:
        return bname
    try:
        copy = material.copy()
        copy.name = bname
        copy.use_fake_user = True
        lst = list(scene.get(_KEY_RESTORE_LIST, []))
        if bname not in lst:
            lst.append(bname)
        scene[_KEY_RESTORE_LIST] = lst
        return bname
    except Exception:
        return None


def apply_endfield(context):
    """Apply the 100% standalone Endfield 1:1 pipeline to selected/target meshes."""
    _clear_caches()
    scene = context.scene
    meshes = _target_meshes(context)
    if not meshes:
        return {}

    # Save color management & switch to Standard / None
    if _KEY_PREV_VIEW not in scene:
        scene[_KEY_PREV_VIEW] = str(scene.view_settings.view_transform)
        scene[_KEY_PREV_LOOK] = str(scene.view_settings.look)
        scene[_KEY_PREV_EXPOSURE] = float(scene.view_settings.exposure)
    mmt_compat.set_view_transform(scene, ("Standard",), look="None")
    scene.view_settings.exposure = 0.0

    # Collect unique materials on target meshes with per-object base texture isolation
    mats = []
    seen = set()
    mat_model_base = {}
    actor_dirs = {}
    for obj in meshes:
        obj_base = None
        for slot in obj.material_slots:
            m = slot.material
            if m is None or _is_ignored_material(m):
                continue
            bp = _material_base_path(m)
            owner = _actor_id(bp) if bp else None
            if owner and owner != "common":
                actor_dirs.setdefault(owner, set()).add(os.path.dirname(bp))
            if bp and not obj_base:
                obj_base = bp
        for slot in obj.material_slots:
            m = slot.material
            if m is None or m.name in seen or _is_ignored_material(m):
                continue
            seen.add(m.name)
            mats.append(m)
            if obj_base:
                mat_model_base[m.name] = obj_base

    counts = {}
    has_hair_shadow_mesh = False
    for mat in mats:
        kind = classify_material(mat)
        if kind is None:
            continue
        _backup_material(mat, scene)
        _build_material_tree(mat, kind, model_base_path=mat_model_base.get(mat.name),
                             actor_dirs=actor_dirs, show_skill=getattr(scene, "ef_show_skill", False))
        counts[kind] = counts.get(kind, 0) + 1
        if kind == "hair_shadow" and "面具" not in mat.name and "mask" not in mat.name.lower():
            has_hair_shadow_mesh = True

    _build_outlines(meshes, scene)
    _setup_compositor(context, has_hair_shadow_mesh=has_hair_shadow_mesh)
    sync_live_rig(scene)
    return counts


def restore_endfield(context):
    """Cleanly restore original materials, outlines, compositor, and color management."""
    scene = context.scene
    _remove_outlines()
    _remove_compositor(context)

    backups = [m for m in list(bpy.data.materials) if m.name.startswith(BACKUP_PREFIX)]
    restored = 0
    for bmat in backups:
        orig_name = bmat.name[len(BACKUP_PREFIX):]
        omat = bpy.data.materials.get(orig_name)
        if omat is None:
            continue
        try:
            for obj in bpy.data.objects:
                if obj.type != "MESH":
                    continue
                for slot in obj.material_slots:
                    if slot.material == omat:
                        slot.material = bmat
            omat.name = "EF_OLD_" + orig_name
            bmat.name = orig_name
            bmat.use_fake_user = False
            restored += 1
            if omat.users == 0:
                bpy.data.materials.remove(omat)
        except Exception:
            pass

    if _KEY_PREV_VIEW in scene:
        try:
            scene.view_settings.view_transform = str(scene[_KEY_PREV_VIEW])
            scene.view_settings.look = str(scene.get(_KEY_PREV_LOOK, "None"))
            scene.view_settings.exposure = float(scene.get(_KEY_PREV_EXPOSURE, 0.0))
        except Exception:
            pass
        for k in (_KEY_PREV_VIEW, _KEY_PREV_LOOK, _KEY_PREV_EXPOSURE, _KEY_RESTORE_LIST):
            if k in scene:
                del scene[k]

    world = scene.world
    if world is not None:
        for k in EF_LIVE_ALL:
            if k in world:
                del world[k]

    # Drop unused EF_* datablocks & cached images
    _clear_caches()
    for coll in (bpy.data.node_groups, bpy.data.materials):
        for item in list(coll):
            if item.users == 0 and item.name.startswith(("EF_Shader_", "EF_Edge.", "EF_OLD_", COMP_GROUP_NAME)):
                try:
                    coll.remove(item)
                except Exception:
                    pass
    for img in list(bpy.data.images):
        if img.users == 0 and img.name.startswith(("EF_NC_", "EF_SRGB_")):
            try:
                bpy.data.images.remove(img)
            except Exception:
                pass
    return restored
