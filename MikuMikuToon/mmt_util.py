import os

import bpy

from . import mmt_compat


BASE_TEX = "mmt_base_tex"
SPHERE_TEX = "mmt_sphere_tex"
TOON_TEX = "mmt_toon_tex"

BASE_TINT = "mmt_base_tint"

SPHERE_GAIN = "mmt_sphere_gain"
SPHERE_LEVEL = "mmt_sphere_level"
UV_NODE = "mmt_uv"
UV_GROUP = "MikuMikuToon_MMDUV"


SPHERE_OFF, SPHERE_MULT, SPHERE_ADD, SPHERE_SUBTEX = 0, 1, 2, 3


EDGE_HINTS = ("mmt_edge", "mmd_edge")


def mesh_targets(obj):
    if obj is None:
        return []
    if obj.type == "MESH" and obj.data is not None:
        return [obj]
    meshes = [child for child in obj.children_recursive
              if child.type == "MESH" and child.data is not None]
    if meshes:
        return meshes
    return [child for child in bpy.data.objects
            if child.type == "MESH" and child.data is not None and child.parent is obj]


def target_objects(context):
    mode = getattr(context.scene, "mmt_mode", "REPLACE_MODEL")
    picked = (list(context.selected_objects) if mode == "REPLACE_MODEL"
              else ([context.object] if context.object is not None else []))
    if not picked and mode == "REPLACE_MODEL" and context.object is not None:
        picked = [context.object]
    meshes = []
    for obj in picked:
        meshes.extend(mesh_targets(obj))
    seen, unique = set(), []
    for obj in meshes:
        if obj.name in seen:
            continue
        seen.add(obj.name)
        unique.append(obj)
    return unique


def target_materials(context):
    materials, seen = [], set()
    for obj in target_objects(context):
        for slot in obj.material_slots:
            mat = slot.material
            if mat is None or mat in seen or mat.node_tree is None:
                continue
            seen.add(mat)
            if is_toonable(mat):
                materials.append(mat)
    return materials


def no_material_reason(context):
    """Say why nothing could be tooned instead of blaming the selection."""
    objects = target_objects(context)
    if not objects:
        mode = getattr(context.scene, "mmt_mode", "REPLACE_MODEL")
        picked = [obj.name for obj in context.selected_objects]
        active = getattr(getattr(context, "object", None), "name", "")
        return ("select a model first (MMD or FBX, object mode), or switch the mode to a single material"
                " [mode=%s, active=%s, selected=%s]" % (mode, active or "-", ",".join(picked) or "-"))
    slots = [slot.material for obj in objects for slot in obj.material_slots]
    known = [mat for mat in slots if mat is not None]
    if not known:
        return "the selected mesh has no material - assign one first"
    if all(mat.node_tree is None for mat in known):
        return "the selected material has no node tree - turn on 'Use Nodes' first"
    return "the selected material is not toonable - it may already be a toon material"


def edge_colour(scene):
    if not getattr(scene, "mmt_edge_use_color", False):
        return None
    value = scene.mmt_edge_color
    try:
        colour = tuple(float(v) for v in value)[:3]
    except Exception:
        return None
    return colour if len(colour) == 3 else None


def mmd(mat):
    return getattr(mat, "mmd_material", None)


def is_mmd(mat):
    if mat is None or mmd(mat) is None:
        return False
    name = mat.name or ""
    return not any(hint in name for hint in EDGE_HINTS)


LEGACY_GROUP_SUPPORT = True

SHADER_GROUP_HINTS = ("MikuMikuToon", "mmd_shader", "MMDShader", "mmd_uv", "MikuMiku")


def shader_group(mat):
    tree = mat.node_tree if (mat is not None and mat.use_nodes) else None
    if tree is None:
        return None
    best = None
    for node in tree.nodes:
        if node.bl_idname != "ShaderNodeGroup" or node.node_tree is None:
            continue
        name = node.node_tree.name or ""
        if not any(name.startswith(hint) for hint in SHADER_GROUP_HINTS):
            continue
        lowered = name.lower()
        if "uv" in lowered:
            continue
        if "shading" in lowered:
            return node
        if best is None:
            best = node
    return best


def principled(mat):
    tree = mat.node_tree if (mat is not None and mat.use_nodes) else None
    if tree is None:
        return None
    found = next((n for n in tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"),
                 None)
    outputs = [n for n in tree.nodes if n.type == "OUTPUT_MATERIAL"]
    active = next((n for n in outputs if n.is_active_output),
                  outputs[0] if outputs else None)
    if active is not None:
        socket = active.inputs.get("Surface")
        if socket is not None and socket.links:
            node = socket.links[0].from_node
            if node.bl_idname == "ShaderNodeBsdfPrincipled":
                return node
    return found


def upstream_image(socket, depth=0):
    if socket is None or depth > 8:
        return None
    for link in socket.links:
        node = link.from_node
        if node.type == "TEX_IMAGE" and node.image is not None:
            return node.image
        found = upstream_image(link.from_socket, depth + 1)
        if found is not None:
            return found
    return None


_NON_DIFFUSE_HINTS = (
    "lightmap", "normal", "nrm", "bump", "metal", "rough", "gloss", "ao",
    "occlusion", "shadow", "ramp", "sdf", "mask", "alpha", "opacity",
    "emission", "emissive", "ilm", "sph", "spa", "matcap", "toon", "specular",
)
_DIFFUSE_HINTS = ("diffuse", "base", "albedo", "color", "col", "main")


def _is_outline_material(mat):
    if mat is None:
        return True
    name = mat.name or ""
    if any(hint in name for hint in EDGE_HINTS):
        return True
    lowered = name.lower().strip()
    return (lowered.endswith("outline") or lowered.endswith("outlines")
            or " outlines" in lowered or "_outlines" in lowered)


def pick_diffuse_image(mat):
    """Score loaded images in *mat* to pick the true diffuse/albedo map over lightmap/normal/mask."""
    tree = mat.node_tree if (mat is not None and mat.use_nodes) else None
    if tree is None:
        return None
    best_img, best_score = None, -999
    for node in tree.nodes:
        if node.bl_idname != "ShaderNodeTexImage" or not image_ready(node.image):
            continue
        text = ((node.label or "") + " " + (node.name or "") + " " + (node.image.name or "")).lower()
        score = 0
        if any(h in text for h in _NON_DIFFUSE_HINTS):
            score -= 100
        if any(h in text for h in _DIFFUSE_HINTS):
            score += 50
        try:
            if getattr(node.image.colorspace_settings, "name", "") == "sRGB":
                score += 20
        except Exception:
            pass
        if "uv1" in text:
            score -= 10
        if score > best_score:
            best_score = score
            best_img = node.image
    return best_img if best_score > -50 else None


def detect_pbr_signal(mat):
    """Detect Lightmap R or Principled Metallic mask/scalar for non-MMD models."""
    tree = mat.node_tree if (mat is not None and mat.use_nodes) else None
    if tree is None:
        return None, None
    best_lm, best_lm_score = None, -999
    for node in tree.nodes:
        if node.bl_idname != "ShaderNodeTexImage" or not image_ready(node.image):
            continue
        text = ((node.label or "") + " " + (node.name or "") + " " + (node.image.name or "")).lower()
        if "lightmap" in text:
            score = 0 if "uv1" in text else 10
            if score > best_lm_score:
                best_lm_score = score
                best_lm = node.image
    if best_lm is not None:
        return "LIGHTMAP_R", best_lm
    bsdf = principled(mat)
    if bsdf is not None:
        met = bsdf.inputs.get("Metallic")
        if met is not None:
            if met.is_linked:
                img = upstream_image(met)
                if image_ready(img):
                    return "METALLIC_TEX", img
            else:
                try:
                    val = float(met.default_value)
                    if val > 0.15:
                        return "SCALAR", min(1.0, val)
                except Exception:
                    pass
    return None, None


class GenericMaterial(object):

    is_mmd = False

    def __init__(self, mat):
        bsdf = principled(mat)
        base = bsdf.inputs.get("Base Color") if bsdf is not None else None
        self.base_image = pick_diffuse_image(mat)
        if self.base_image is None:
            self.base_image = upstream_image(base)
        if self.base_image is None:
            self.base_image = surface_base_image(mat)
        legacy = shader_group(mat)
        if self.base_image is None and legacy is not None:
            for name in ("Base Color", "底色", "Color", "Diffuse", "UvColor"):
                socket = legacy.inputs.get(name)
                if socket is not None and socket.is_linked:
                    self.base_image = upstream_image(socket)
                    if self.base_image is not None:
                        break
        if self.base_image is None:
            self.base_image = base_image(mat)
        if base is None or self.base_image is not None:
            self.diffuse_color = (1.0, 1.0, 1.0, 1.0)
        else:
            self.diffuse_color = tuple(float(v) for v in base.default_value)
        alpha = bsdf.inputs.get("Alpha") if bsdf is not None else None
        self.alpha = 1.0 if (alpha is None or alpha.links) else float(alpha.default_value)

        # Channel-packed game textures (e.g. HoYoverse Diffuse) store emission/mask in Alpha:
        # keep normal PNG/TGA alpha enabled by default, and disable only for channel-packed game shaders.
        use_alpha = True
        if not (alpha is not None and alpha.links) and getattr(mat, "blend_method", "") != "BLEND":
            mat_low = (getattr(mat, "name", "") or "").lower()
            is_packed = any(h in mat_low for h in ("hoyoverse", "mihoyo", "genshin", "star rail", "honkai", "zenless"))
            if not is_packed and self.base_image is not None and getattr(mat, "node_tree", None) is not None:
                for node in mat.node_tree.nodes:
                    if node.bl_idname == "ShaderNodeTexImage" and node.image is self.base_image:
                        ltxt = ((node.label or "") + " " + (node.name or "")).lower()
                        if "channel packed" in ltxt:
                            is_packed = True
                            break
            if is_packed:
                use_alpha = False
        self.use_base_alpha = use_alpha

        self.texture_rel_path = ""
        self.sphere_texture_type = SPHERE_OFF
        self.sphere_texture_rel_path = ""
        self.toon_texture = ""
        self.toon_texture_rel_path = ""
        self.is_shared_toon_texture = False
        self.ambient_color = (0.0, 0.0, 0.0)
        mat_name = getattr(mat, "name", "") or ""
        mat_low = mat_name.lower()
        no_edge_hints = ("颜+", "顔+", "颜饰", "顔飾", "照れ", "blush", "lash", "睫", "目", "瞳", "eye", "brow", "眉")
        has_no_edge_hint = any((h in mat_low) if h.isascii() else (h in mat_name) for h in no_edge_hints)
        self.enabled_toon_edge = not (
            self.alpha < 0.99
            or getattr(mat, "blend_method", "") == "BLEND"
            or has_no_edge_hint
        )
        self.edge_color = (0.12, 0.10, 0.14, 1.0)
        self.edge_weight = 1.0



def image_ready(image):
    if image is None:
        return False
    try:
        if not image.has_data:
            return False
        return image.size[0] > 0 and image.size[1] > 0
    except Exception:
        return False


def _sphere_node_usable(node):
    """True when a sphere-map image texture can contribute real pixels.

    A muted node renders plain white from its Color socket and a missing file
    keeps the image at 0x0, so neither may feed the ADD sphere stage (it would
    wash the base colour out instead of adding a highlight).  File existence is
    checked as well because a background session may not have loaded the image.
    """
    if node is None or node.image is None or node.mute:
        return False
    image = node.image
    if image_ready(image):
        return True
    try:
        if image.packed_file is not None:
            return True
        path = bpy.path.abspath(image.filepath)
        return bool(path) and os.path.exists(path)
    except Exception:
        return False


def linked_image(socket, depth=0, blocked=("spa", "toon", "eye_s", "hair_s", "matcap", "mc1", "mc2", "mc3")):
    if socket is None or depth > 5 or not socket.is_linked:
        return None
    node = socket.links[0].from_node
    if node.bl_idname == "ShaderNodeTexImage" and image_ready(node.image):
        name = (node.image.name or "").lower()
        if any(hint in name for hint in blocked):
            return None
        return node.image
    for name in ("Color1", "A", "Color", "Base Color", "Vector", "Fac", "Color2", "B"):
        inner = node.inputs.get(name)
        if inner is not None and inner.is_linked:
            found = linked_image(inner, depth + 1, blocked)
            if found is not None:
                return found
    return None


def surface_base_image(mat):
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return None
    picked = pick_diffuse_image(mat)
    if picked is not None:
        return picked
    output = next((n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial"), None)
    if output is None or not output.inputs["Surface"].is_linked:
        return None
    source = output.inputs["Surface"].links[0].from_node
    if source.bl_idname == "ShaderNodeGroup":
        base = source.inputs.get("Base Color") or source.inputs.get("底色")
        if base is not None:
            return linked_image(base)
    for node in mat.node_tree.nodes:
        if node.bl_idname == "ShaderNodeTexImage" and image_ready(node.image):
            name = (node.image.name or "").lower()
            if not any(hint in name for hint in ("spa", "toon", "matcap", "eye_s", "hair_s")):
                return node.image
    return None

TEXTURE_ROOTS = ("", "spa", "tex", "textures", "texture", "sph", "toon")
REPAIR_KINDS = ("sphere", "toon", "base", "other")


def _model_roots(path):
    roots = []
    if path:
        start = os.path.dirname(os.path.abspath(bpy.path.abspath(path)))
        current = start
        for _step in range(4):
            roots.append(current)
            parent = os.path.dirname(current)
            if parent == current:
                break
            current = parent
    if bpy.data.filepath:
        roots.append(os.path.dirname(bpy.path.abspath(bpy.data.filepath)))
    unique = []
    for item in roots:
        if item and item not in unique:
            unique.append(item)
    return unique


def _kind_of(node_name, image_name, material):
    lowered = (node_name + " " + image_name + " " + (material.name if material else "")).lower()
    for hint, kind in (("sphere", "sphere"), ("sph", "sphere"), ("spa", "sphere"),
                       ("toon", "toon"), ("ramp", "toon"), ("gradient", "toon")):
        if hint in lowered:
            return kind
    for hint in ("base", "tex", "body", "skin", "hair", "face", "eye"):
        if hint in lowered:
            return "base"
    return "other"


def _skipped(image):
    if image is None:
        return True
    try:
        return image.size[0] == 0 or image.size[1] == 0
    except Exception:
        return True


def _fallback_image(kind, name):
    cached = bpy.data.images.get("MMT_FALLBACK_" + kind)
    if cached is not None:
        return cached
    size = 64
    image = bpy.data.images.new("MMT_FALLBACK_" + kind, width=size, height=size, alpha=False)
    if kind == "toon":
        pixels = []
        for row in range(size):
            value = 0.55 + 0.45 * (row / (size - 1))
            pixels.extend([value, value, value, 1.0] * size)
    elif kind == "sphere":
        pixels = [0.5, 0.5, 0.5, 1.0] * (size * size)
    else:
        pixels = [1.0, 1.0, 1.0, 1.0] * (size * size)
    image.pixels = pixels
    image.colorspace_settings.name = "Non-Color" if kind in ("sphere", "toon") else "sRGB"
    image.pack()
    image["mmt_fallback"] = kind
    return image


def find_texture(image, roots=None):
    if image is None:
        return None
    basename = os.path.basename(bpy.path.abspath(image.filepath) or image.name)
    if not basename:
        return None
    for root in (_model_roots(getattr(image, "filepath", "")) if roots is None else roots):
        for sub in TEXTURE_ROOTS:
            candidate = os.path.join(root, sub, basename) if sub else os.path.join(root, basename)
            if os.path.isfile(candidate):
                return candidate
    return None


def repair_textures(materials, report=None):
    fixed = 0
    substituted = 0
    seen = set()
    for material in materials or ():
        if material is None or not material.use_nodes or material.node_tree is None:
            continue
        trees = [material.node_tree]
        for node in material.node_tree.nodes:
            if node.bl_idname == "ShaderNodeGroup" and node.node_tree is not None:
                trees.append(node.node_tree)
        for tree in trees:
            for node in tree.nodes:
                if node.bl_idname != "ShaderNodeTexImage":
                    continue
                image = node.image
                if image is not None and not _skipped(image):
                    continue
                key = (material.name, node.name)
                if key in seen:
                    continue
                seen.add(key)
                if image is not None:
                    found = find_texture(image)
                    if found:
                        image.filepath = found
                        try:
                            image.reload()
                        except Exception:
                            pass
                        if not _skipped(image):
                            fixed += 1
                            if report is not None:
                                report.append("%s: found %s" % (material.name, os.path.basename(found)))
                            continue
                kind = _kind_of(node.name, image.name if image is not None else "", material)
                if kind in ("toon", "sphere"):
                    for link in list(node.outputs["Color"].links):
                        tree.links.remove(link)
                    node.mute = True
                    substituted += 1
                    if report is not None:
                        report.append("%s: %s missing, stage skipped" % (material.name, node.name))
                    continue
                node.image = _fallback_image(kind, node.name)
                substituted += 1
                if report is not None:
                    report.append("%s: %s missing, %s fallback used" % (material.name, node.name, kind))
    return fixed, substituted


def is_toonable(mat):
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    if _is_outline_material(mat):
        return False
    if mmd(mat) is not None or principled(mat) is not None:
        return True
    if LEGACY_GROUP_SUPPORT and shader_group(mat) is not None:
        return True
    # Universal fallback: any shader tree with a wired Surface output or loaded image texture
    # (HoYoverse/Genshin/HSR/ZZZ, VRM MToon, Emission/Diffuse/Glossy, custom node groups).
    for n in mat.node_tree.nodes:
        if n.type == "OUTPUT_MATERIAL":
            surf = n.inputs.get("Surface")
            if surf is not None and surf.is_linked:
                return True
        if n.bl_idname == "ShaderNodeTexImage" and image_ready(n.image):
            return True
    return False


def info(mat):
    data = mmd(mat)
    if data is not None:
        return data
    return GenericMaterial(mat) if is_toonable(mat) else None


def norm(path):
    return (path or "").replace("\\", "/")


def base_image(mat):
    tree = mat.node_tree if mat.use_nodes else None
    if tree is None:
        return None
    node = tree.nodes.get(BASE_TEX)
    if node is not None and node.type == "TEX_IMAGE" and node.image is not None:
        return node.image
    for candidate in tree.nodes:
        if candidate.type == "TEX_IMAGE" and candidate.image is not None:
            return candidate.image
    return None


def model_root(mat):
    data = info(mat)
    if data is None:
        return None
    rel = norm(getattr(data, "texture_rel_path", ""))
    image = base_image(mat)
    if image is not None and image.filepath:
        absolute = norm(os.path.normpath(bpy.path.abspath(image.filepath)))
        if rel and absolute.endswith(rel):
            return absolute[: len(absolute) - len(rel)].rstrip("/")
        return os.path.dirname(absolute)
    return None


def resolve(mat, rel):
    rel = norm(rel)
    if not rel:
        return None
    if os.path.isabs(rel) and os.path.isfile(rel):
        return rel
    root = model_root(mat)
    candidates = []
    if root:
        candidates.append(os.path.join(root, *rel.split("/")))
        candidates.append(os.path.join(root, os.path.basename(rel)))
    image = base_image(mat)
    if image is not None and image.filepath:
        candidates.append(os.path.join(
            os.path.dirname(bpy.path.abspath(image.filepath)),
            os.path.basename(rel)))
    for path in candidates:
        if path and os.path.isfile(path):
            return os.path.normpath(path)
    return None


def shared_toon(mat):
    data = info(mat)
    if data is None or not data.is_shared_toon_texture:
        return None
    index = int(data.shared_toon_texture)
    if not 0 <= index <= 9:
        return None
    name = "toon%02d.bmp" % (index + 1)
    folders = []
    root = model_root(mat)
    if root:
        folders.append(root)
    folders.append(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "MikuMikuToonData"))
    for folder in folders:
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            return path
    return None


def toon_path(mat):
    data = info(mat)
    if data is None:
        return None
    if data.is_shared_toon_texture:
        return shared_toon(mat)
    if data.toon_texture:
        path = os.path.normpath(bpy.path.abspath(data.toon_texture))
        if os.path.isfile(path):
            return path
    rel = getattr(data, "toon_texture_rel_path", "")
    return resolve(mat, rel) if rel else None


def sphere_path(mat):
    data = info(mat)
    if data is None or int(data.sphere_texture_type) == SPHERE_OFF:
        return None
    rel = getattr(data, "sphere_texture_rel_path", "")
    if rel:
        found = resolve(mat, rel)
        if found:
            return found
    root = model_root(mat)
    name = os.path.basename(norm(rel)) if rel else ""
    if root and name:
        for sub in ("", "sph", "spa", "sphere", "Sphere", "textures", "tex"):
            path = os.path.join(root, sub, name)
            if os.path.isfile(path):
                return os.path.normpath(path)
    return None


def load_image(path, add_mode):
    if not path or not os.path.isfile(path):
        return None
    target = os.path.normpath(path)
    for existing in bpy.data.images:
        if not existing.filepath or os.path.normpath(
                bpy.path.abspath(existing.filepath)) != target:
            continue
        if not existing.has_data:


            try:
                existing.reload()
            except Exception:
                pass
        return existing
    try:
        image = bpy.data.images.load(path, check_existing=True)
    except Exception:
        return None
    try:
        image.colorspace_settings.name = ("Linear Rec.709" if add_mode
                                          else "sRGB")
    except Exception:
        try:
            image.colorspace_settings.name = "Non-Color" if add_mode else "sRGB"
        except Exception:
            pass
    return image


def image_key(image):
    if image is None:
        return ""
    name = os.path.basename(norm(image.filepath or "")) or (image.name or "")
    name = name.lower()
    stem, ext = os.path.splitext(name)
    if len(ext) > 1 and ext[1:].isdigit():
        name = stem
    return name


def image_matches(image, rel):
    want = os.path.basename(norm(rel)).lower()
    if not want or image is None:
        return False
    have = image_key(image)
    if not have:
        return False
    return have == want or os.path.splitext(have)[0] == os.path.splitext(want)[0]


def loaded_image(mat, rel):
    tree = mat.node_tree if (mat.use_nodes and mat.node_tree is not None) else None
    if tree is None:
        return None, ""

    for node in tree.nodes:
        if node.type == "TEX_IMAGE" and image_matches(node.image, rel):
            return node.image, "reused from the material tree: %s" % node.name

    for image in bpy.data.images:
        if image_matches(image, rel):
            return image, "reused from the image library: %s" % image.name

    for node in tree.nodes:
        if node.type == "TEX_IMAGE" and node.image is not None \
                and node.name != BASE_TEX and "base" in node.name.lower():
            return node.image, "fell back to the material tree: %s" % node.name
    return None, ""


UV_VERSION = 2


def uv_group():
    group = bpy.data.node_groups.get(UV_GROUP)
    if group is not None and len(group.nodes):
        if group.get("mmt_uv_version") == UV_VERSION:
            return group

        for node in list(group.nodes):
            group.nodes.remove(node)
        print("[MikuMikuToon] rebuilding the UV group (the old sphere UV maths was wrong)")
    if group is None:
        group = bpy.data.node_groups.new(UV_GROUP, "ShaderNodeTree")


    mmt_compat.clear_group_sockets(group, "OUTPUT")
    for name in ("Base UV", "Gradient UV", "Sphere UV", "Subtex UV"):
        mmt_compat.add_group_socket(group, name, "OUTPUT", "NodeSocketVector")
    out = group.nodes.new("NodeGroupOutput")
    out.location = (600, 0)
    coords = group.nodes.new("ShaderNodeTexCoord")
    coords.location = (-200, 0)
    xform = group.nodes.new("ShaderNodeVectorTransform")
    xform.location = (60, -180)
    xform.vector_type = "NORMAL"
    xform.convert_from = "OBJECT"
    xform.convert_to = "CAMERA"
    mapping = group.nodes.new("ShaderNodeMapping")
    mapping.location = (300, -180)
    mapping.vector_type = "POINT"
    mapping.inputs["Location"].default_value = (0.5, 0.5, 0.0)
    mapping.inputs["Scale"].default_value = (0.5, 0.5, 1.0)
    subtex = group.nodes.new("ShaderNodeUVMap")
    subtex.location = (300, -380)
    subtex.uv_map = "UV1"
    links = group.links
    links.new(coords.outputs["Normal"], xform.inputs["Vector"])
    links.new(xform.outputs["Vector"], mapping.inputs["Vector"])
    links.new(coords.outputs["UV"], out.inputs["Base UV"])
    links.new(mapping.outputs["Vector"], out.inputs["Gradient UV"])
    links.new(mapping.outputs["Vector"], out.inputs["Sphere UV"])
    links.new(subtex.outputs["UV"], out.inputs["Subtex UV"])

    group["mmt_uv_version"] = UV_VERSION
    return group


def uv_node(tree):
    node = tree.nodes.get(UV_NODE)
    if node is None or node.type != "GROUP" or node.node_tree is None:
        if node is not None:
            tree.nodes.remove(node)
        node = tree.nodes.new("ShaderNodeGroup")
        node.name = UV_NODE
        node.label = "MikuMikuToon MMD UV"
        node.node_tree = uv_group()
        node.location = (-1700, -300)
    return node


def tex_node(tree, name, label, location):
    node = tree.nodes.get(name)
    if node is None or node.type != "TEX_IMAGE":
        if node is not None:
            tree.nodes.remove(node)
        node = tree.nodes.new("ShaderNodeTexImage")
    node.name = name
    node.label = label
    node.location = location
    node.extension = "REPEAT"
    return node


def _pick_image(mat, tree, name, path, rel, add_mode, refresh=False, reuse=True):
    node = tree.nodes.get(name)
    image = node.image if (node is not None and node.type == "TEX_IMAGE") else None
    if image_ready(image) and not (refresh and not image.has_data):
        if path is None or image_matches(image, rel):
            return image, ""
    if path is not None and (image is None or refresh):
        loaded = load_image(path, add_mode=add_mode)
        if image_ready(loaded):
            return loaded, "disk"
    if image_ready(image):
        return image, ""
    if rel and reuse:
        cached = loaded_image(mat, rel)
        if image_ready(cached):
            return cached, ""
    return None, ""


def _tex_with_image(tree, uv, name, label, location, image, *socket_names):
    node = tex_node(tree, name, label, location)
    node.image = image
    if not node.inputs["Vector"].is_linked:
        for socket_name in socket_names:
            socket = uv.outputs.get(socket_name)
            if socket is not None:
                tree.links.new(socket, node.inputs["Vector"])
                break
    return node


def _packed_base_image(mat, tree, data, rel):
    """Fall back to the texture image that already lives inside the .blend.

    Packs, broken library paths and MMD assets copied between machines all
    leave `texture_rel_path` pointing at a file that no longer exists, while
    the image itself is still in the file (mmd_tools names its node
    `mmd_base_tex`).  Matching it by file name keeps the model textured instead
    of silently collapsing it to one flat colour.
    """
    stem = rel.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if not stem:
        return None, ""
    lookups = []
    for node in tree.nodes:
        if node.bl_idname == "ShaderNodeTexImage" and node.image is not None:
            lookups.append(node.image)
    existing = getattr(data, "base_image", None)
    if existing is not None:
        lookups.append(existing)
    for image in bpy.data.images:
        lookups.append(image)
    for image in lookups:
        name = (image.name or "").lower()
        path = (image.filepath or "").replace("\\", "/").lower()
        if name == stem or path.endswith("/" + stem):
            return image, "matched the image packed in the file"
    return None, ""


def _base_texture(mat, tree, uv, data, report):
    rel = getattr(data, "texture_rel_path", "")
    image, how = _pick_image(mat, tree, BASE_TEX, resolve(mat, rel), rel, False)
    if image is None and rel:
        image, how = _packed_base_image(mat, tree, data, rel)
    if image is None and not rel:


        image = getattr(data, "base_image", None)
        if image is not None:
            how = "using the base texture from the node tree"
    if image is None and not rel:


        image, how = loaded_image(mat, "")
    if image is None:
        if rel and report is not None:
            report.append("%s: no base texture found at all (%s); falling back to the material base colour, the model may be untextured"
                          % (mat.name, rel))
        return None
    if how and how != "disk" and report is not None:
        report.append("%s: base texture not found on disk, %s" % (mat.name, how))
    return _tex_with_image(tree, uv, BASE_TEX, "MikuMikuToon Base", (-1700, 120),
                           image, "Base UV")


def _sphere_texture(mat, tree, uv, data, report):
    mode = int(data.sphere_texture_type)
    if mode == SPHERE_OFF:
        node = tree.nodes.get(SPHERE_TEX)
        if node is not None:
            tree.nodes.remove(node)
        return None
    rel = getattr(data, "sphere_texture_rel_path", "")
    image, how = _pick_image(mat, tree, SPHERE_TEX, sphere_path(mat), rel,
                             mode == SPHERE_ADD)
    if not image_ready(image):
        node = tree.nodes.get(SPHERE_TEX)
        if node is not None:
            tree.nodes.remove(node)
        if report is not None:
            report.append("%s: no sphere map (the file is missing), skipped" % mat.name)
        return None
    if how and how != "disk" and report is not None:
        report.append("%s: sphere map not found on disk, %s" % (mat.name, how))
    return _tex_with_image(tree, uv, SPHERE_TEX, "MikuMikuToon Sphere", (-1700, -60),
                           image, "Subtex UV" if mode == SPHERE_SUBTEX else "Sphere UV",
                           "Sphere UV")


def _toon_texture(mat, tree, uv, data, report):
    rel = getattr(data, "toon_texture_rel_path", "")
    shared = bool(getattr(data, "is_shared_toon_texture", False))
    image, how = _pick_image(mat, tree, TOON_TEX, toon_path(mat), rel, False,
                             refresh=True, reuse=not shared)
    if not image_ready(image):
        node = tree.nodes.get(TOON_TEX)
        if node is not None:
            tree.nodes.remove(node)
        return None
    if how and how != "disk" and report is not None:
        report.append("%s: gradient map not found on disk, %s" % (mat.name, how))
    return _tex_with_image(tree, uv, TOON_TEX, "MikuMikuToon Gradient", (-1700, -240),
                           image, "Gradient UV")


def texture_nodes(mat, report=None):
    tree = mat.node_tree
    uv = uv_node(tree)


    data = info(mat)
    return {
        "base": _base_texture(mat, tree, uv, data, report),
        "sphere": _sphere_texture(mat, tree, uv, data, report),
        "toon": _toon_texture(mat, tree, uv, data, report),
    }


SPHERE_STAGE = "mmt_sphere_stage"


SPHERE_SHAPE = "mmt_sphere_shape"


def clear_sphere_stage(tree):
    stale = [node for node in tree.nodes
             if node.name.startswith(SPHERE_STAGE) or node.name.startswith(SPHERE_SHAPE)]
    for node in stale:
        tree.nodes.remove(node)
    return len(stale)


def live_sphere_stage(mat):
    tree = mat.node_tree if mat is not None else None
    if tree is None:
        return None
    marker = mat.node_tree.nodes.get("mmt_shading")
    if marker is None:
        marker = next((node for node in tree.nodes
                       if node.bl_idname == "ShaderNodeGroup"
                       and node.node_tree is not None
                       and "Shading" in node.node_tree.name), None)
    for node in tree.nodes:
        if not node.name.startswith(SPHERE_STAGE):
            continue
        for socket in node.outputs:
            if any(link.to_node == marker for link in socket.links):
                return node
    return None


def _sphere_source(tree, node):
    shape = tree.nodes.get(SPHERE_SHAPE)
    if shape is not None and shape.bl_idname == "ShaderNodeMix" \
            and mmt_compat.color_sockets(shape)[0].links:
        return mmt_compat.socket_out(shape)
    return node.outputs["Color"]


def _sphere_light(tree):
    diffuse = tree.nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.name = SPHERE_STAGE + "_light"
    diffuse.label = "sphere light"
    diffuse.location = (-1600, 420)
    to_rgb = tree.nodes.new("ShaderNodeShaderToRGB")
    to_rgb.name = SPHERE_STAGE + "_light_rgb"
    to_rgb.label = "sphere light to RGB"
    to_rgb.location = (-1420, 420)
    luma = tree.nodes.new("ShaderNodeRGBToBW")
    luma.name = SPHERE_STAGE + "_light_luma"
    luma.label = "sphere light luma"
    luma.location = (-1240, 420)
    tree.links.new(diffuse.outputs[0], to_rgb.inputs[0])
    tree.links.new(to_rgb.outputs["Color"], luma.inputs[0])
    return luma.outputs[0]


def sphere_stage(mat, base_socket, strength=1.0, shape=False, light=False):
    tree = mat.node_tree
    data = info(mat)
    node = tree.nodes.get(SPHERE_TEX)
    if node is None:
        rel = norm(getattr(data, "sphere_texture_rel_path", ""))
        wanted = (rel.rsplit("/", 1)[-1] or "").lower()
        for candidate in tree.nodes:
            if candidate.bl_idname != "ShaderNodeTexImage" or candidate.image is None:
                continue
            if not _sphere_node_usable(candidate):
                continue
            name = (candidate.image.name or "").lower()
            if (wanted and name == wanted) or ("spa" in name or "sph" in name):
                candidate.name = SPHERE_TEX
                candidate.label = "sphere texture"
                node = candidate
                break
    mode = int(data.sphere_texture_type)
    usable = _sphere_node_usable(node)
    if not usable or mode == SPHERE_OFF or strength <= 0:

        clear_sphere_stage(tree)
        return base_socket


    clear_sphere_stage(tree)


    if shape and mode == SPHERE_ADD:
        square = tree.nodes.new("ShaderNodeMix")
        square.data_type = "RGBA"
        square.blend_type = "MULTIPLY"
        square.name = SPHERE_SHAPE
        square.label = "hair sheen (squared)"
        square.location = (-1450, 320)
        square_factor = mmt_compat.factor_socket(square)
        if square_factor is not None:
            square_factor.default_value = 1.0
        square_a, square_b = mmt_compat.color_sockets(square)
        tree.links.new(node.outputs["Color"], square_a)
        tree.links.new(node.outputs["Color"], square_b)

    blend = "ADD" if mode == SPHERE_ADD else "MULTIPLY"
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = blend
    mix.name = "mmt_sphere_stage"
    mix.label = "sphere layer (%s)" % ("additive" if mode == SPHERE_ADD else "multiplicative")
    mix.location = (-1200, 260)
    factor = mmt_compat.factor_socket(mix)
    if factor is not None:
        factor.default_value = max(0.0, min(1.0, float(strength)))
    a, b = mmt_compat.color_sockets(mix)
    if base_socket is not None:
        tree.links.new(base_socket, a)
    else:
        a.default_value = (1.0, 1.0, 1.0, 1.0)

    if strength > 1.0:
        gain = tree.nodes.new("ShaderNodeMix")
        gain.data_type = "RGBA"
        gain.blend_type = "MULTIPLY"
        gain.name = SPHERE_GAIN
        gain.label = "sphere strength x%.2f" % float(strength)
        gain.location = (-1350, 200)
        gain_factor = mmt_compat.factor_socket(gain)
        if gain_factor is not None:
            gain_factor.default_value = 1.0
        gain_a, gain_b = mmt_compat.color_sockets(gain)
        tree.links.new(_sphere_source(tree, node), gain_a)
        level = tree.nodes.new("ShaderNodeCombineXYZ")
        level.name = SPHERE_LEVEL
        level.location = (-1450, 140)
        for channel in ("X", "Y", "Z"):
            level.inputs[channel].default_value = float(strength)
        tree.links.new(level.outputs["Vector"], gain_b)
        tree.links.new(mmt_compat.socket_out(gain), b)
    else:
        tree.links.new(_sphere_source(tree, node), b)
    if mode == SPHERE_ADD and light:
        gate = tree.nodes.new("ShaderNodeMath")
        gate.operation = "MULTIPLY"
        gate.name = SPHERE_STAGE + "_gate"
        gate.label = "sphere light gate"
        gate.location = (-1050, 320)
        gate.inputs[0].default_value = max(0.0, float(strength))
        tree.links.new(_sphere_light(tree), gate.inputs[1])
        factor_socket = mmt_compat.factor_socket(mix)
        if factor_socket is not None:
            for link in list(factor_socket.links):
                tree.links.remove(link)
            tree.links.new(gate.outputs[0], factor_socket)
    return mmt_compat.socket_out(mix)


def _sphere_gain_on(tree, node, mix, value):
    gain = tree.nodes.get(SPHERE_GAIN)
    level = tree.nodes.get(SPHERE_LEVEL)
    if gain is None or gain.type != "MIX":
        gain = tree.nodes.new("ShaderNodeMix")
        gain.data_type = "RGBA"
        gain.blend_type = "MULTIPLY"
        gain.name = SPHERE_GAIN
        gain.location = (-1350, 200)
        gain_factor = mmt_compat.factor_socket(gain)
        if gain_factor is not None:
            gain_factor.default_value = 1.0


    if level is None or level.bl_idname != "ShaderNodeCombineXYZ":
        level = tree.nodes.new("ShaderNodeCombineXYZ")
        level.name = SPHERE_LEVEL
        level.location = (-1450, 140)
        tree.links.new(level.outputs["Vector"], mmt_compat.color_sockets(gain)[1])
    gain_a, _gain_b = mmt_compat.color_sockets(gain)
    _mix_a, mix_b = mmt_compat.color_sockets(mix)
    for link in list(mix_b.links):
        tree.links.remove(link)
    tree.links.new(_sphere_source(tree, node), gain_a)
    tree.links.new(mmt_compat.socket_out(gain), mix_b)
    for channel in "XYZ":
        level.inputs[channel].default_value = value
    gain.label = "sphere strength x%.2f" % value


def _sphere_gain_off(tree, node, mix):
    gain = tree.nodes.get(SPHERE_GAIN)
    level = tree.nodes.get(SPHERE_LEVEL)
    if gain is not None:
        for link in list(mmt_compat.socket_out(gain).links):
            tree.links.remove(link)
        tree.nodes.remove(gain)
    if level is not None:
        tree.nodes.remove(level)
    _mix_a, mix_b = mmt_compat.color_sockets(mix)
    for link in list(mix_b.links):
        tree.links.remove(link)
    tree.links.new(_sphere_source(tree, node), mix_b)


def set_sphere_strength(mat, strength):
    if not is_mmd(mat) or mat.node_tree is None:
        return False
    tree = mat.node_tree

    mix = live_sphere_stage(mat)
    node = tree.nodes.get(SPHERE_TEX)
    if node is None or node.image is None:
        return False
    if mix is None:

        spec = tree.nodes.get(SPEC_STAGE)
        factor = mmt_compat.factor_socket(spec) if spec is not None else None
        if factor is None:
            return False
        factor.default_value = max(0.0, min(1.0, max(0.0, float(strength))))
        return True
    value = max(0.0, float(strength))
    factor = mmt_compat.factor_socket(mix)
    if factor is not None:
        factor.default_value = max(0.0, min(1.0, value))
    if value > 1.0:
        _sphere_gain_on(tree, node, mix, value)
    else:
        _sphere_gain_off(tree, node, mix)
    gate = tree.nodes.get(SPHERE_STAGE + "_gate")
    if gate is not None:
        gate.inputs[0].default_value = max(0.0, value)
    return True


SPEC_STAGE = "mmt_subtex_spec"


def clear_spec_stage(tree):
    stale = [node for node in tree.nodes if node.name.startswith(SPEC_STAGE)]
    for node in stale:
        tree.nodes.remove(node)
    return len(stale)


def subtex_specular(mat, socket, strength=1.0, report=None):
    if socket is None or mat is None or mat.node_tree is None:
        return False
    tree = mat.node_tree
    clear_spec_stage(tree)
    for link in list(socket.links):
        tree.links.remove(link)
    if strength <= 0.0:
        return False
    if int(getattr(info(mat), "sphere_texture_type", 0)) != SPHERE_SUBTEX:
        return False
    pattern = tree.nodes.get(SPHERE_TEX)
    if pattern is None or pattern.image is None:
        if report is not None:
            report.append("%s: subtexture map missing, specular pattern skipped"
                          % mat.name)
        return False
    colour = tuple(socket.default_value)[:3]
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.name = SPEC_STAGE
    mix.label = "subtexture -> specular"
    mix.location = (150, 40)
    factor = mmt_compat.factor_socket(mix)
    if factor is not None:
        factor.default_value = max(0.0, min(1.0, float(strength)))
    tint, pattern_socket = mmt_compat.color_sockets(mix)
    if len(colour) >= 3:
        tint.default_value = (colour[0], colour[1], colour[2], 1.0)
    tree.links.new(pattern.outputs["Color"], pattern_socket)
    tree.links.new(mmt_compat.socket_out(mix), socket)
    return True


def tint_from_diffuse(colour):
    colour = tuple(float(value) for value in (colour or ()))[:3]
    if len(colour) < 3:
        return None
    if all(abs(value - 1.0) <= 0.002 for value in colour):
        return None
    high, low = max(colour), min(colour)
    if (high - low) <= 0.05 and (high + low) * 0.5 >= 0.6:
        return None
    return colour


def base_tint(mat, base_socket, colour):
    colour = tint_from_diffuse(colour)
    if not colour:
        return base_socket
    if base_socket is None:
        return None
    tree = mat.node_tree
    mix = tree.nodes.get(BASE_TINT)
    if mix is None:
        mix = tree.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.name = BASE_TINT
        mix.label = "base x material base"
        mix.location = (-1500, 120)
    factor = mmt_compat.factor_socket(mix)
    if factor is not None:
        factor.default_value = 1.0
    first, second = mmt_compat.color_sockets(mix)
    if first is None or second is None:
        return base_socket
    for link in list(first.links):
        tree.links.remove(link)
    tree.links.new(base_socket, first)
    second.default_value = (colour[0], colour[1], colour[2], 1.0)
    return mmt_compat.socket_out(mix)


def settle_object_mode(context):
    """Leave Edit / Weight Paint mode so vertex groups and modifiers can be written."""
    active = getattr(context, "object", None)
    mode = getattr(active, "mode", "OBJECT")
    if active is None or not mode.startswith("EDIT"):
        return False
    try:
        bpy.ops.object.mode_set(mode="OBJECT")
    except Exception as error:
        print("[MikuMikuToon] could not leave %s mode: %s" % (mode, error))
        return False
    print("[MikuMikuToon] left %s mode - vertex groups can only be edited in Object Mode" % mode)
    return True
