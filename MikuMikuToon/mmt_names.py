import os
import re

import bpy
from bpy.props import StringProperty

from . import mmt_compat
from . import mmt_util

TAG = "[MikuMikuToon]"


TRANSPARENT_SOCKETS = ("Transp", "\u900f\u660e", "\u900f\u904e", "Transparent")


EDGE_PREFIXES = ("mmd_edge.", "mmd_edge_", "mmt_edge.", "mmt_edge_")


BASE_NAMES = {
    "face_mat": (
        "颜", "顏", "顔", "脸", "臉", "面", "面1", "面2",
        "颜1", "颜2", "脸1", "脸2", "顔1", "顔2", "面部", "脸部", "臉部",
        "face", "Face", "Face_", "FaceSkin", "Face_Skin",
    ),
    "fohair_mat": (
        "前发", "前髪", "前髮", "前鬓", "前鬢",
        "刘海", "劉海", "浏海", "瀏海",
        "侧发", "侧髪", "側髪", "側髮", "横发", "横髪", "橫髮",
        "鬓角", "鬢角", "前毛", "もみあげ", "サイド",
        "MI_Bangs", "HMI_Bangs", "Hair_Bangs", "Bangs", "Fringe",
    ),
    "hair_mat": (
        "发", "发1", "金发", "头发", "頭髮", "髪", "髪1", "髮", "髮1",
        "鬓", "鬢", "后鬓", "後鬢", "后发", "後髪", "後髮", "後发", "发丝", "髮絲",
        "后毛", "头毛", "毛", "Hair", "hair",
    ),
    "eye_mat": (
        "目", "眼睛", "眼", "瞳", "眸", "瞳孔", "黑目", "黒目", "眼球",
        "眼睛eye", "EYE", "Eye", "eye", "Face_Eye", "Iris", "Pupil",
    ),
    "brow_mat": (
        "眉睫", "眉毛", "眉", "眉目", "まゆ", "マユ",
        "Face_eyebrow", "Face_Eyebrow", "Eyebrow", "Brow",
    ),
    "lash_mat": (
        "睫毛", "睫眉", "睫", "まつげ", "マツゲ", "まつ毛",
        "Face_eyelash", "Face_Eyelash", "Eyelash", "Lash",
    ),
}


EDGE_SOURCES = {
    "hair_edge_mat": "hair_mat",
    "fohair_edge_mat": "fohair_mat",
}

SUFFIXES = ("", ".001", ".002", ".003")

SLOT_ORDER = ("face_mat", "hair_mat", "fohair_mat", "eye_mat", "brow_mat",
              "lash_mat", "hair_edge_mat", "fohair_edge_mat")

# Match more specific front-hair before general hair so "前鬓"/"前髪" is never
# consumed by hair_mat when both front and back/main hair slots exist.
MATCH_ORDER = ("face_mat", "fohair_mat", "hair_mat", "eye_mat", "brow_mat",
               "lash_mat", "fohair_edge_mat", "hair_edge_mat")

SLOT_LABELS = {
    "face_mat": "Face Material",
    "hair_mat": "Hair Material",
    "fohair_mat": "Front Hair Material",
    "eye_mat": "Eye Material",
    "brow_mat": "Eyebrow Material",
    "lash_mat": "Eyelash Material",
    "hair_edge_mat": "Hair Outline",
    "fohair_edge_mat": "Front Hair Outline",
}


BLEND_GROUPS = ("fohair_mat", "hair_mat", "hair_edge_mat", "fohair_edge_mat")


FRONT_HAIR_HINTS = (
    "前髪", "前发", "前髮", "前鬓", "前鬢",
    "刘海", "劉海", "浏海", "瀏海", "前毛",
    "侧发", "侧髪", "側髪", "側髮", "横发", "横髪", "橫髮",
    "鬓角", "鬢角", "前侧发", "前側髪",
    "もみあげ", "サイド", "まえがみ", "前かみ",
    "fringe", "bang", "front hair", "front_hair", "fronthair",
    "forehair", "sidehair", "side_hair", "side hair", "sideburn",
)

BACK_HAIR_HINTS = (
    "后髪", "后发", "後髪", "後发", "後髮",
    "后鬓", "後鬓", "后鬢", "後鬢", "后毛", "後毛",
    "马尾", "馬尾", "双马尾", "雙馬尾", "发辫", "髮辮", "辫子", "辮子",
    "发尾", "髮尾", "长发", "長髪", "後ろ髪", "うしろがみ", "後ろ", "うしろ",
    "back hair", "back_hair", "backhair",
    "rear hair", "rear_hair", "rearhair",
    "ponytail", "twintail", "twin_tail", "braid",
)

AMBIGUOUS_SIDE_HAIR_HINTS = ("鬓", "鬢")

STRONG_HAIR_HINTS = (
    "前发", "前髪", "前髮", "前鬓", "前鬢",
    "后发", "后髪", "後髪", "後发", "後髮",
    "后鬓", "後鬓", "后鬢", "後鬢",
    "侧发", "侧髪", "側髪", "側髮", "横发", "横髪", "橫髮",
    "刘海", "劉海", "浏海", "瀏海", "鬓角", "鬢角",
    "头发", "頭髮", "发丝", "髮絲", "头毛", "頭毛", "前毛", "后毛", "後毛",
    "马尾", "馬尾", "双马尾", "雙馬尾", "发辫", "髮辮", "辫子", "辮子", "发尾", "髮尾",
    "もみあげ", "サイド", "後ろ髪", "うしろがみ", "まえがみ", "かみ", "ヘア", "ヘアー",
    "鬓", "鬢", "髪", "髮", "发",
    "hair", "bang", "fringe", "ponytail", "twintail", "braid", "sideburn", "ahoge", "kami",
)

WEAK_HAIR_HINTS = ("毛",)

HAIR_SKIP_HINTS = (
    "饰", "飾", "装", "裝", "宝石", "宝飾", "宝饰", "鑽", "钻", "水钻",
    "发饰", "髮飾", "发带", "髮帶", "发夹", "髮夾", "发卡", "髮卡",
    "发圈", "髮圈", "发冠", "髮冠", "发簪", "髮簪", "发结", "髮結",
    "发光", "發光", "发射", "發射",
    "眉", "睫", "目", "瞳", "眼", "口", "舌", "齿", "歯", "颜", "顏", "顔", "脸", "臉",
    "衣", "服", "裙", "裤", "褲", "鞋", "靴", "袜", "襪", "袖", "领", "領", "披肩",
    "头带", "頭帶", "丝带", "絲帶", "缎带", "緞帶", "帽", "手套", "腿", "手", "体", "體", "首", "脖", "颈", "頸",
    "肌", "肤", "膚", "蝴蝶结", "蝴蝶結", "流苏", "流蘇", "花边", "花邊", "神之眼",
    "羽", "毛衣", "毛领", "毛領", "毛球", "皮毛", "绒", "絨",
    "gem", "jewel", "ornament", "accessory", "ribbon", "hat", "crown",
    "cloth", "dress", "skirt", "shoe", "boot", "glove", "cape", "cloak", "mantle",
    "feather", "brow", "lash", "eye", "iris", "pupil", "face", "skin", "body",
    "bow", "tassel", "lace", "vision",
    "かざり", "飾り", "metal", "armor",
)

FACE_STRONG_HINTS = ("颜", "顏", "顔", "脸", "臉", "面部", "脸部", "臉部", "face", "kao")

FACE_NON_MIAN_HINTS = (
    "地", "平", "镜", "鏡", "水", "背", "正", "反", "侧", "側",
    "鞋", "靴", "裙", "衣", "服", "裤", "褲", "外", "里", "裏",
    "表", "底", "上", "下", "球", "墙", "牆", "壁", "桌", "纸", "紙", "布",
    "切", "截", "断", "斷", "横", "纵", "双", "雙", "单", "單",
    "光", "雾", "霧", "罩", "具", "纱", "紗", "巾", "包", "带", "帶",
)

# Cheek / blush overlays ("照れ" in MMD): alpha 0 expression layers that sit on
# top of the face.  They must never be classified as the face skin itself,
# even when their texture is named 脸红.png / blush.png.
BLUSH_HINTS = (
    "照れ", "てれ", "赤面", "脸红", "臉紅", "腮红", "腮紅", "红晕", "紅暈",
    "颊", "頬", "腮", "blush", "cheek", "ほっぺ",
)

FACE_EXCLUDE_HINTS = (
    "目", "瞳", "眼", "眉", "睫", "口", "舌", "齿", "歯", "唇",
    "髪", "髮", "发", "鬓", "鬢",
    "体", "體", "首", "脖", "颈", "頸", "手", "腿", "脚", "腳", "足",
    "衣", "服", "裙", "裤", "褲", "鞋", "靴", "袜", "襪", "袖", "领", "領", "披肩",
    "头带", "頭帶", "丝带", "絲帶", "帽", "手套",
    "腮红", "腮紅", "红晕", "紅暈", "表情", "泪", "涙", "汗",
    "hair", "bang", "fringe", "eye", "iris", "pupil", "sclera", "brow", "lash",
    "mouth", "tooth", "teeth", "tongue", "lip",
    "body", "neck", "hand", "leg", "foot", "cloth", "dress", "skirt", "shoe", "boot",
    "blush", "tear", "sweat", "expr", "expression", "decal",
    "mmd_edge", "mmt_edge", "mmt_outline",
) + BLUSH_HINTS

EXACT_EXPRESSION_DECAL_NAMES = ("bq", "表情")

EXPRESSION_DECAL_HINTS = (
    "腮红", "腮紅", "红晕", "紅暈", "表情", "泪", "涙", "汗", "tear", "sweat",
) + BLUSH_HINTS

SCLERA_HINTS = (
    "白目", "白眼", "眼白", "sclera", "eyewhite", "eye_white", "eye white",
)

EYE_HINTS = (
    "目", "眼睛", "眼", "瞳", "眸", "瞳孔", "眼球", "黑目", "黒目",
    "eye", "iris", "pupil", "eyeball", "ひとみ",
)

EYE_LAYER_SUFFIX_HINTS = (
    "影", "shadow", "high", "星", "光", "cover", "mask", "under",
    "白目", "白眼", "眼白", "sclera", "eyewhite", "eye_white",
    "brow", "lash", "眉", "睫", "镜", "鏡", "glasses", "罩",
)

BROW_HINTS = ("眉睫", "眉毛", "眉", "眉目", "まゆ", "マユ", "eyebrow", "brow")
LASH_HINTS = ("睫毛", "睫眉", "睫", "まつげ", "マツゲ", "まつ毛", "eyelash", "lash")

SKIN_HINTS = ("肌", "肤", "膚", "skin", "hada", "neck", "脖", "颈", "頸", "首")
BODY_SKIN_HINTS = ("体", "體", "body")

CLOTH_EXCLUDE_HINTS = (
    "衣", "服", "裙", "裤", "褲", "袖", "领", "領", "鞋", "靴", "袜", "襪",
    "披肩", "头带", "頭帶", "丝带", "絲帶", "缎带", "緞帶", "帽", "手套",
    "金属", "金屬", "饰", "飾", "装", "裝", "宝石", "宝飾", "宝饰", "钻", "鑽",
    "耳环", "耳環", "项链", "項鍊",
    "cloth", "dress", "skirt", "suit", "armor", "metal", "shoe", "boot",
    "glove", "stocking", "sock", "cape", "cloak", "mantle", "ribbon", "hat",
    "crown", "gem", "jewel", "accessory", "ornament",
)


FUZZY_RULES = {
    "fohair_mat": (
        "前髪", "前发", "前髮", "前鬓", "前鬢", "刘海", "劉海", "浏海", "瀏海",
        "侧发", "侧髪", "側髪", "側髮", "横发", "横髪", "橫髮", "鬓角", "鬢角",
        "前毛", "もみあげ", "サイド", "bangs", "bang", "fringe",
        "fronthair", "forehair", "sidehair", "sideburn",
    ),
    "hair_mat": (
        "头发", "頭髮", "後髪", "后发", "後发", "後髮", "后鬓", "後鬢", "後鬓", "后鬢",
        "髪", "髮", "鬓", "鬢", "发丝", "髮絲", "发",
        "hair", "kami", "かみ", "ヘア", "头毛", "頭毛", "毛",
    ),
    "lash_mat": ("睫毛", "睫眉", "eyelash", "lash", "まつげ", "マツゲ", "まつ毛", "睫"),
    "brow_mat": ("眉毛", "眉睫", "eyebrow", "brow", "まゆ", "マユ", "眉"),
    "eye_mat": ("瞳孔", "瞳", "眼球", "眼睛", "iris", "pupil", "eye", "ひとみ", "眸", "目", "眼"),
    "face_mat": ("颜", "顏", "顔", "脸", "臉", "面部", "脸部", "臉部", "face", "kao", "面"),
}


FUZZY_BLOCK = {
    "eye_mat": EYE_LAYER_SUFFIX_HINTS,
    "fohair_mat": BACK_HAIR_HINTS + HAIR_SKIP_HINTS,
    "hair_mat": HAIR_SKIP_HINTS,
    "face_mat": FACE_EXCLUDE_HINTS,
    "brow_mat": ("影", "shadow", "mmd_edge"),
    "lash_mat": ("影", "shadow", "mmd_edge"),
}


TEXTURE_HINTS = {
    "face_mat": ("face", "kao", "颜", "顏", "顔", "脸", "臉"),
    "fohair_mat": ("bang", "fringe", "fronthair", "front_hair", "前髪", "前发", "前髮", "前鬓", "前鬢", "刘海", "劉海"),
    "hair_mat": ("hair", "kami", "髪", "髮", "发", "鬓", "鬢", "かみ"),
    "eye_mat": ("pupil", "iris", "eye", "瞳", "目", "眼", "ひとみ"),
    "brow_mat": ("eyebrow", "brow", "眉"),
    "lash_mat": ("eyelash", "lash", "睫"),
    "skin": ("skin", "hada", "face", "body", "肌", "肤", "膚", "体", "體", "颜", "顏", "顔", "脸", "臉"),
    "sclera": ("sclera", "eyewhite", "eye_white", "白目", "白眼", "眼白"),
}

_IGNORED_TEXTURE_PREFIXES = (
    "mmt_face_sdf", "mmt_detail", "mmt_normal", "mmt_baked",
    "toon_defo", "toon0",
)


def log(*parts):
    print(TAG, " ".join(str(part) for part in parts))


def _expand(names, prefix=""):
    return {"%s%s%s" % (prefix, name, suffix)
            for name in names for suffix in SUFFIXES}


def _build_tables():
    tables = {key: _expand(names) for key, names in BASE_NAMES.items()}
    for key, source in EDGE_SOURCES.items():
        tables[key] = _expand(BASE_NAMES[source], prefix="mmd_edge.")
    return tables


TABLES = _build_tables()


_LISTENERS = []


def add_listener(callback):
    if callback not in _LISTENERS:
        _LISTENERS.append(callback)


def _slot_changed(store, context):
    if context is None:
        return
    for callback in list(_LISTENERS):
        try:
            callback(context)
        except Exception as error:
            log("a material-name listener failed: %s" % error)


class MMTMaterialProperties(bpy.types.PropertyGroup):

    face_mat: StringProperty(name=SLOT_LABELS["face_mat"], update=_slot_changed)
    hair_mat: StringProperty(name=SLOT_LABELS["hair_mat"], update=_slot_changed)
    fohair_mat: StringProperty(name=SLOT_LABELS["fohair_mat"], update=_slot_changed)
    eye_mat: StringProperty(name=SLOT_LABELS["eye_mat"], update=_slot_changed)
    brow_mat: StringProperty(name=SLOT_LABELS["brow_mat"], update=_slot_changed)
    lash_mat: StringProperty(name=SLOT_LABELS["lash_mat"], update=_slot_changed)
    hair_edge_mat: StringProperty(name=SLOT_LABELS["hair_edge_mat"], update=_slot_changed)
    fohair_edge_mat: StringProperty(name=SLOT_LABELS["fohair_edge_mat"], update=_slot_changed)


def props(context):
    return getattr(context.scene, "mmt_material_props", None)


SUFFIX_PATTERNS = (r"\s+\(\d+\)$", r"\s+\uff08\d+\uff09$", r"\.\d{3}$")


def stem(name):
    """Drop the suffixes Blender adds to a duplicate name (``目`` -> ``目 (1)`` / ``目.001``)."""
    text = (name or "").strip()
    for _round in range(4):
        changed = False
        for pattern in SUFFIX_PATTERNS:
            trimmed = re.sub(pattern, "", text)
            if trimmed != text:
                text = trimmed.strip()
                changed = True
        if not changed:
            break
    return text


def is_outline(name):
    low = str(name or "").lower()
    return any(low.startswith(prefix) for prefix in EDGE_PREFIXES)


def _is_outline(name):
    return is_outline(name)


def is_hidden_edge(name):
    low = str(name or "").lower()
    return low in ("mmd_edge.__hidden__", "mmt_edge.__hidden__", "mmt_outline")


def strip_edge_prefix(name):
    text = str(name or "")
    low = text.lower()
    for prefix in EDGE_PREFIXES:
        if low.startswith(prefix):
            return text[len(prefix):]
    return text


def material_of(name):
    exact = bpy.data.materials.get(name) if name else None
    if exact is not None or not name:
        return exact
    wanted = stem(name)
    if not wanted:
        return None
    want_outline = _is_outline(name)
    exact_stem = None
    prefix_hit = None
    for material in bpy.data.materials:
        if _is_outline(material.name) != want_outline:
            continue
        current = stem(material.name)
        if current == wanted:
            exact_stem = material
            break
        if prefix_hit is None and current.startswith(wanted):
            prefix_hit = material
    return exact_stem if exact_stem is not None else prefix_hit


def target_meshes(context):
    seen, unique = set(), []
    for obj in mmt_util.target_objects(context):
        if obj.name in seen:
            continue
        seen.add(obj.name)
        unique.append(obj)
    return unique


def material_names(meshes):
    names = set()
    for obj in meshes:
        for slot in obj.material_slots:
            if slot.material is not None:
                names.add(slot.material.name)
    return names


def mesh_materials(meshes):
    seen, found = set(), []
    for obj in meshes:
        for slot in obj.material_slots:
            mat = slot.material
            if mat is None or mat.name in seen:
                continue
            seen.add(mat.name)
            found.append(mat)
    return found


def _normalised(name):
    text = re.sub(r"[\(\uff08]\d+[\)\uff09]", "", str(name or "").lower())
    text = re.sub(r"\.\d{3}$", "", text)
    text = strip_edge_prefix(text)
    for token in ("_", "-", " ", ".", "+", "　"):
        text = text.replace(token, "")
    return text


def _contains_any(text, hints):
    if not text:
        return False
    low = text.lower()
    return any((hint in low) if hint.isascii() else (hint in text) for hint in hints)


def _clean_tex_token(raw):
    text = str(raw or "").strip()
    if not text:
        return ""
    text = re.sub(r"\.\d{3}$", "", text)
    base, _ext = os.path.splitext(text)
    return (base or text).strip()


def texture_names(material, primary_only=False):
    """Return meaningful texture stems bound to *material* (image name + file basename)."""
    if material is None or not getattr(material, "use_nodes", False):
        return ()
    tree = getattr(material, "node_tree", None)
    if tree is None:
        return ()
    primary = []
    secondary = []
    seen = set()
    base_node_name = getattr(mmt_util, "BASE_TEX", "mmd_base_tex")
    for node in tree.nodes:
        if getattr(node, "type", "") != "TEX_IMAGE":
            continue
        image = getattr(node, "image", None)
        if image is None:
            continue
        candidates = []
        iname = _clean_tex_token(getattr(image, "name", ""))
        if iname:
            candidates.append(iname)
        fpath = str(getattr(image, "filepath", "") or "").replace("\\", "/")
        if fpath:
            bname = _clean_tex_token(os.path.basename(fpath))
            if bname and bname not in candidates:
                candidates.append(bname)
        nname = str(getattr(node, "name", "") or "").lower()
        is_aux = nname in ("mmd_toon_tex", "mmd_sphere_tex", "mmd_sub_tex")
        is_primary = (getattr(node, "name", "") == base_node_name) or (not is_aux)
        for token in candidates:
            low = token.lower()
            if not low or any(low.startswith(pref) for pref in _IGNORED_TEXTURE_PREFIXES):
                continue
            if low in seen:
                continue
            seen.add(low)
            (primary if is_primary else secondary).append(token)
    if primary_only:
        return tuple(primary or secondary)
    return tuple(primary + secondary)


_FACE_TEX_SKIP_HINTS = (
    "eye", "pupil", "iris", "brow", "lash", "hair", "body", "瞳", "目", "眉", "睫", "髪",
) + BLUSH_HINTS


def texture_matches(material, role, primary_only=False):
    hints = TEXTURE_HINTS.get(role, ())
    if not hints:
        return False
    tokens = texture_names(material, primary_only=primary_only)
    if not tokens:
        return False
    for token in tokens:
        if _contains_any(token, hints):
            if role == "eye_mat" and _contains_any(token, ("eyebrow", "eyelash", "sclera", "eyewhite", "shadow", "白目", "眉", "睫", "影")):
                continue
            if role == "face_mat" and _contains_any(token, _FACE_TEX_SKIP_HINTS):
                continue
            return True
    return False


def is_expression_decal_name(name):
    bare = stem(strip_edge_prefix(name)).strip()
    low = bare.lower()
    if low in EXACT_EXPRESSION_DECAL_NAMES:
        return True
    return _contains_any(bare, EXPRESSION_DECAL_HINTS)


def is_hair_skip_name(name):
    bare = strip_edge_prefix(name)
    if not bare or is_hidden_edge(name) or str(name or "").startswith("MMTBACKUP_"):
        return True
    if is_expression_decal_name(bare):
        return True
    if _contains_any(bare, HAIR_SKIP_HINTS):
        return True
    return bool(re.search(r"(?<![a-z])fur(?![a-z])", bare.lower()))


def is_front_hair_name(name):
    bare = strip_edge_prefix(name)
    if not bare or is_hair_skip_name(bare) or is_back_hair_name(bare):
        return False
    norm = _normalised(bare)
    return _contains_any(bare, FRONT_HAIR_HINTS) or _contains_any(norm, FRONT_HAIR_HINTS)


def is_back_hair_name(name):
    bare = strip_edge_prefix(name)
    if not bare or is_hidden_edge(name):
        return False
    norm = _normalised(bare)
    return _contains_any(bare, BACK_HAIR_HINTS) or _contains_any(norm, BACK_HAIR_HINTS)


def is_ambiguous_side_hair_name(name):
    bare = strip_edge_prefix(name)
    if not bare or is_hair_skip_name(bare):
        return False
    if is_front_hair_name(bare) or is_back_hair_name(bare):
        return False
    return _contains_any(bare, AMBIGUOUS_SIDE_HAIR_HINTS)


def is_strong_hair_name(name):
    bare = strip_edge_prefix(name)
    if not bare or is_hair_skip_name(bare):
        return False
    return _contains_any(bare, STRONG_HAIR_HINTS)


def is_weak_hair_name(name):
    bare = strip_edge_prefix(name)
    if not bare or is_hair_skip_name(bare):
        return False
    return _contains_any(bare, WEAK_HAIR_HINTS)


def is_face_name(name):
    bare = strip_edge_prefix(name)
    if not bare or is_hidden_edge(name) or str(name or "").startswith("MMTBACKUP_"):
        return False
    if is_expression_decal_name(bare):
        return False
    if _contains_any(bare, FACE_EXCLUDE_HINTS):
        return False
    if _contains_any(bare, FACE_STRONG_HINTS):
        return True
    if "面" in bare:
        if _contains_any(bare, FACE_NON_MIAN_HINTS):
            return False
        norm = _normalised(bare)
        if norm == "面" or re.fullmatch(r"面(?:\d+|饰|飾|部|庞|龐|颊|頰)?", norm):
            return True
    return False


def is_sclera_name(name):
    bare = strip_edge_prefix(name)
    if not bare or is_hidden_edge(name):
        return False
    return _contains_any(bare, SCLERA_HINTS)


def is_brow_name(name):
    bare = strip_edge_prefix(name)
    if not bare or is_hidden_edge(name):
        return False
    return _contains_any(bare, BROW_HINTS)


def is_lash_name(name):
    bare = strip_edge_prefix(name)
    if not bare or is_hidden_edge(name):
        return False
    return _contains_any(bare, LASH_HINTS)


def is_eye_name(name, include_layers=False):
    bare = strip_edge_prefix(name)
    if not bare or is_hidden_edge(name) or str(name or "").startswith("MMTBACKUP_"):
        return False
    if not include_layers and _contains_any(bare, EYE_LAYER_SUFFIX_HINTS):
        return False
    if is_brow_name(bare) or is_lash_name(bare):
        return False
    if _contains_any(bare, ("镜", "鏡", "glasses", "罩")):
        return False
    return _contains_any(bare, EYE_HINTS)


def _has_other_semantic_role(name, target):
    """True when *name* explicitly names a different anatomical/garment part,
    preventing shared texture atlases (e.g. Face_Diffuse on 眉/口/bq, or
    Hair_Diffuse on 装饰/毛领) from misclassifying it."""
    bare = strip_edge_prefix(name)
    if not bare:
        return False
    if target != "hair_mat" and target != "fohair_mat":
        if is_strong_hair_name(bare):
            return True
    if target != "face_mat":
        if is_face_name(bare):
            return True
    if target != "eye_mat":
        if is_eye_name(bare, include_layers=True) or is_sclera_name(bare):
            return True
    if target != "brow_mat" and is_brow_name(bare):
        return True
    if target != "lash_mat" and is_lash_name(bare):
        return True
    if target in ("hair_mat", "fohair_mat"):
        if is_hair_skip_name(bare) or is_weak_hair_name(bare):
            return True
    if target == "face_mat":
        if _contains_any(bare, FACE_EXCLUDE_HINTS) or is_expression_decal_name(bare):
            return True
        if _contains_any(bare, CLOTH_EXCLUDE_HINTS):
            return True
    if target in ("eye_mat", "brow_mat", "lash_mat"):
        if _contains_any(bare, CLOTH_EXCLUDE_HINTS) or is_expression_decal_name(bare):
            return True
        if _contains_any(bare, ("口", "舌", "齿", "歯", "体", "體", "首", "手", "腿", "脚")):
            return True
    return False


def is_face_material(material, allow_texture=True):
    if material is None:
        return False
    name = str(getattr(material, "name", "") or "")
    if not name or is_outline(name) or name.startswith("MMTBACKUP_"):
        return False
    if is_face_name(name):
        return True
    if allow_texture and not _has_other_semantic_role(name, "face_mat"):
        return texture_matches(material, "face_mat", primary_only=True)
    return False


def is_hair_material(material, allow_texture=True, allow_weak_name=False):
    if material is None:
        return False
    name = str(getattr(material, "name", "") or "")
    if not name or is_hidden_edge(name) or name.startswith("MMTBACKUP_"):
        return False
    bare = strip_edge_prefix(name)
    if is_hair_skip_name(bare):
        return False
    if is_strong_hair_name(bare):
        return True
    if allow_weak_name and is_weak_hair_name(bare):
        return True
    if allow_texture and not is_outline(name) and not _has_other_semantic_role(bare, "hair_mat"):
        return texture_matches(material, "hair_mat", primary_only=True) or texture_matches(material, "fohair_mat", primary_only=True)
    return False


def is_eye_material(material, allow_texture=True, include_layers=False):
    if material is None:
        return False
    name = str(getattr(material, "name", "") or "")
    if not name or is_outline(name) or name.startswith("MMTBACKUP_"):
        return False
    if is_eye_name(name, include_layers=include_layers):
        return True
    if allow_texture and not _has_other_semantic_role(name, "eye_mat"):
        return texture_matches(material, "eye_mat", primary_only=True)
    return False


def is_brow_material(material, allow_texture=True):
    if material is None:
        return False
    name = str(getattr(material, "name", "") or "")
    if not name or is_outline(name) or name.startswith("MMTBACKUP_"):
        return False
    if is_brow_name(name):
        return True
    if allow_texture and not _has_other_semantic_role(name, "brow_mat"):
        return texture_matches(material, "brow_mat", primary_only=True)
    return False


def is_lash_material(material, allow_texture=True):
    if material is None:
        return False
    name = str(getattr(material, "name", "") or "")
    if not name or is_outline(name) or name.startswith("MMTBACKUP_"):
        return False
    if is_lash_name(name):
        return True
    if allow_texture and not _has_other_semantic_role(name, "lash_mat"):
        return texture_matches(material, "lash_mat", primary_only=True)
    return False


def is_sclera_material(material, allow_texture=True):
    if material is None:
        return False
    name = str(getattr(material, "name", "") or "")
    if not name or is_outline(name) or name.startswith("MMTBACKUP_"):
        return False
    if is_sclera_name(name):
        return True
    if allow_texture and not _has_other_semantic_role(name, "eye_mat"):
        return texture_matches(material, "sclera", primary_only=True)
    return False


def _fuzzy_find(names, key, taken=()):
    words = FUZZY_RULES.get(key, ())
    blocked = FUZZY_BLOCK.get(key, ())
    best = ""
    best_score = None
    for name in sorted(names):
        if name in taken or _is_outline(name) or name.startswith("MMTBACKUP_"):
            continue
        if key == "face_mat" and not is_face_name(name):
            continue
        if key in ("hair_mat", "fohair_mat") and is_hair_skip_name(name):
            continue
        text = _normalised(name)
        for order, word in enumerate(words):
            wlow = word.lower()
            if wlow not in text:
                continue
            if any(bad.lower() in text for bad in blocked):
                continue
            if key == "hair_mat" and is_front_hair_name(name):
                continue
            score = (order, 0 if text == wlow else 1, len(text), len(name))
            if best_score is None or score < best_score:
                best, best_score = name, score
            break
    return best


def _texture_find(mats_by_name, key, taken=()):
    if key not in TEXTURE_HINTS:
        return ""
    for name in sorted(mats_by_name):
        if name in taken or _is_outline(name) or name.startswith("MMTBACKUP_"):
            continue
        mat = mats_by_name[name]
        if _has_other_semantic_role(name, key):
            continue
        if key == "hair_mat" and is_front_hair_name(name):
            continue
        if key == "fohair_mat" and is_back_hair_name(name):
            continue
        if texture_matches(mat, key, primary_only=True):
            return name
    return ""


def _edge_candidate_for(source_name, names, meshes):
    if not source_name:
        return ""
    direct = "mmd_edge." + source_name
    if direct in names:
        return direct
    for obj in meshes:
        slots = obj.material_slots
        total = len(slots)
        base = int(obj.get("mmt_edge_base_slots", 0) or 0)
        if base <= 0 or base * 2 > total:
            half = total // 2
            if half > 0 and any(
                slots[half + k].material is not None
                and _is_outline(slots[half + k].material.name)
                for k in range(half)
            ):
                base = half
            else:
                continue
        for i in range(base):
            base_mat = slots[i].material
            if base_mat is None or base_mat.name != source_name or base + i >= total:
                continue
            edge_mat = slots[base + i].material
            if edge_mat is not None and _is_outline(edge_mat.name) and not is_hidden_edge(edge_mat.name):
                return edge_mat.name
    return ""


def match_materials(context, meshes=None):
    store = props(context)
    if store is None:
        return []
    meshes = target_meshes(context) if meshes is None else meshes
    mats_by_name = {mat.name: mat for mat in mesh_materials(meshes)}
    names = set(mats_by_name.keys())
    has_strong_hair = any(
        not _is_outline(n) and is_strong_hair_name(n) for n in names
    )
    changed = False
    taken = set()
    matched = {}
    for key in MATCH_ORDER:
        found = ""
        if key.endswith("_edge_mat"):
            source = key.replace("_edge_mat", "_mat")
            source_name = matched.get(source, "")
            found = _edge_candidate_for(source_name, names, meshes)
            if not found:
                table = TABLES.get(key, ())
                for name in sorted(names):
                    if name in table and not is_hidden_edge(name):
                        found = name
                        break
        else:
            table = TABLES.get(key, ())
            for name in sorted(names):
                if name in taken or _is_outline(name):
                    continue
                if key == "hair_mat" and has_strong_hair and not is_strong_hair_name(name):
                    continue
                if name in table:
                    found = name
                    break
            if not found and key in FUZZY_RULES:
                candidates = names
                if key == "hair_mat" and has_strong_hair:
                    candidates = {n for n in names if is_strong_hair_name(n)}
                found = _fuzzy_find(candidates, key, taken)
            if not found:
                found = _texture_find(mats_by_name, key, taken)
            if not found and key == "hair_mat":
                # Fallback when a model has only front-hair slot(s) and no separate back hair.
                found = _fuzzy_find(names, key, ())
                if not found and matched.get("fohair_mat"):
                    found = matched["fohair_mat"]
        if found:
            matched[key] = found
            if not key.endswith("_edge_mat"):
                taken.add(found)
    for key in SLOT_ORDER:
        found = matched.get(key, "")
        if getattr(store, key, "") != found:
            setattr(store, key, found)
            changed = True
    if changed:
        log("material names recognised:", [key for key in SLOT_ORDER if getattr(store, key, "")])
    return [key for key in SLOT_ORDER if getattr(store, key, "")]


def ensure_aov(layer, name, data_type):
    for item in layer.aovs:
        if item.name == name:
            if item.type == data_type:
                return item
            layer.aovs.remove(item)
            break
    item = layer.aovs.add()
    item.name = name
    item.type = data_type
    return item


def aov_spot(tree, row=0):
    output = next((node for node in tree.nodes
                   if node.bl_idname == "ShaderNodeOutputMaterial"), None)
    if output is not None:
        return (output.location.x, output.location.y - 240.0 - 110.0 * row)
    others = [node for node in tree.nodes if node.bl_idname != "ShaderNodeOutputAOV"]
    if not others:
        return (120.0, -240.0 - 110.0 * row)
    right = max(node.location.x + node.width for node in others)
    return (right + 60.0, -240.0 - 110.0 * row)


def write_aov(mat, aov_name, colour=None, value=None, row=0):
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return None
    tree = mat.node_tree
    for node in list(tree.nodes):
        if node.bl_idname == "ShaderNodeOutputAOV" and node.aov_name == aov_name:
            tree.nodes.remove(node)
    node = tree.nodes.new("ShaderNodeOutputAOV")
    node.aov_name = aov_name
    node.name = "AOV_%s" % aov_name
    node.location = aov_spot(tree, row)
    if colour is not None and "Color" in node.inputs:
        node.inputs["Color"].default_value = colour
    if value is not None and "Value" in node.inputs:
        node.inputs["Value"].default_value = value
    return node


def transparency_socket(layers):
    for name in TRANSPARENT_SOCKETS:
        socket = mmt_compat.socket_out(layers, name)
        if socket is not None:
            return socket
    return None


class MIKUMIKUTOON_OT_material_match(bpy.types.Operator):

    bl_idname = "mikumikutoon.material_match"
    bl_label = "Re-detect Materials"
    bl_description = "guess the face / hair / eye / brow / lash materials by name on the selected model"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(target_meshes(context))

    def execute(self, context):
        found = match_materials(context)
        if not found:
            self.report({"WARNING"}, "no material recognised (the material names are not the usual MMD ones)")
            return {"CANCELLED"}
        self.report({"INFO"}, "recognised: %s" % ", ".join(found))
        return {"FINISHED"}


CLASSES = (MMTMaterialProperties, MIKUMIKUTOON_OT_material_match)
