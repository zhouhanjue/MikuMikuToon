import os

import bpy

from . import mmt_compat
from . import mmt_layout
from . import mmt_materials
from . import mmt_names
from . import mmt_fringe

TAG = "[MikuMikuToon]"


GROUP_NAME = "MMT_SeeThrough_Beauty"
HOLDER_NAME = "MikuMikuToon See Through"


AOV_FACE = "MMT_FaceMask"
AOV_EYES = "MMT_EyeColour"
AOV_MASK = "MMT_EyeMask"
AOV_NAMES = (AOV_FACE, AOV_EYES, AOV_MASK)
AOV_SPECS = ((AOV_FACE, "COLOR"), (AOV_EYES, "COLOR"), (AOV_MASK, "VALUE"))


SOCKET_IMAGE = "Image"
SOCKET_DEPTH = "Depth"
SOCKET_TRANSP = "Transp"
SOCKET_FACE = "Face Mask"
SOCKET_EYES = "Eye Colour"
SOCKET_MASK = "Eye Mask"
SOCKET_X = "X Offset"
SOCKET_Y = "Y Offset"
SOCKET_STRENGTH = "See Through"
SOCKET_FRINGE = "Fringe Shadow"
SOCKET_TINT = "Hair Tint"
SOCKET_SOFT = "Softness"


INPUT_AOVS = ((SOCKET_FACE, AOV_FACE), (SOCKET_EYES, AOV_EYES), (SOCKET_MASK, AOV_MASK))


STRENGTH_PROP = "mmt_see_through"
FRINGE_PROP = "mmt_see_fringe"
XOFFSET_PROP = "mmt_see_offset_x"
YOFFSET_PROP = "mmt_see_offset_y"
TINT_PROP = "mmt_see_tint"
PREVIEW_PROP = "mmt_see_preview"
SOFT_PROP = "mmt_see_soft"


FORCE_PROP = "mmt_see_force_dither"
STRENGTH = 0.48
FRINGE = 1.0
XOFFSET = 3.2
YOFFSET = -9.5
SAFE_DEPTH_MIN = 0.85
TINT = (0.77, 0.58, 0.56, 1.0)

SOFT = 0.12
SOFT_RADIUS = 1.1
FRINGE_BLUR_RADIUS = 0.8


def _blur_size(node, radius=SOFT_RADIUS):
    r_int = int(round(radius))
    r_flt = float(radius)
    for name in ("size_x", "size_y"):
        if hasattr(node, name):
            try:
                setattr(node, name, r_int)
            except Exception:
                pass
    for socket in getattr(node, "inputs", ()):
        if socket.name not in ("Size", "Size X", "Size Y"):
            continue
        try:
            cur = getattr(socket, "default_value", None)
            if cur is None:
                continue
            if hasattr(cur, "__len__"):
                socket.default_value = tuple(r_flt for _ in range(len(cur)))
            else:
                socket.default_value = r_flt
        except Exception:
            pass


SOCKET_RANGES = {
    SOCKET_X: (-60.0, 60.0),
    SOCKET_Y: (-60.0, 60.0),
    SOCKET_STRENGTH: (0.0, 1.0),
    SOCKET_FRINGE: (0.0, 1.0),
    SOCKET_SOFT: (0.0, 1.0),
}


PREV_PASS_Z = "mmt_see_pass_z"
PREV_TRANSPASS = "mmt_see_pass_transparent"
PREV_BLEND = "mmt_see_blend"
PREV_OVERLAP = "mmt_see_overlap"
PREV_MATS = "mmt_see_mats"


def log(*parts):
    print(TAG, " ".join(str(part) for part in parts))


def _is_overlay_name(name):
    """Layered expression overlays (颜+, 照れ ...): alpha 0 slots drawn on top of
    the face.  EEVEE Next renders a DITHERED overlay as an opaque black film."""
    text = str(name or "")
    return text.endswith(("+", "＋")) or mmt_names.is_expression_decal_name(text)


def _restore_method(name, method):
    """Never hand a layered overlay back as DITHERED (black film over the face)."""
    text = str(method or "")
    if text == "DITHERED" and _is_overlay_name(name):
        return "BLENDED"
    return text


def _strip_mask_nodes(material):
    """Remove the face/eye mask AOV and front-facing gate nodes of this module."""
    tree = getattr(material, "node_tree", None)
    if tree is None:
        return
    for node in [node for node in tree.nodes
                 if (node.bl_idname == "ShaderNodeOutputAOV" and node.aov_name in AOV_NAMES)
                 or node.name in ("MMT_Front_Geo", "MMT_Front_Gate")]:
        try:
            tree.nodes.remove(node)
        except Exception:
            pass


def _socket(node, name, outputs=False):
    if node is None:
        return None
    collection = node.outputs if outputs else node.inputs
    return next((socket for socket in collection if socket.name == name), None)


def materials_for(context, keys):
    store = mmt_names.props(context)
    found = []
    seen = set()
    if store is None:
        return found
    for key in keys:
        name = getattr(store, key, "")
        if not name:
            continue
        material = mmt_names.material_of(name)
        if material is None or material.name in seen:
            continue
        seen.add(material.name)
        found.append(material)
    return found


EYE_LAYER_HINTS = ()


def eye_layer_materials(context):
    """Eye materials plus the layers drawn on top of them.

    Models paint highlights, sparkles and the eye white as separate materials
    next to the iris (``目2``, ``目光``, ``星目``, ``白目``).  Only the iris used
    to reach the eye AOV, so the hair that was cut away revealed a flat iris
    with no highlight at all.  Anything whose name starts with one of the eye
    material names is treated as a layer of the same eye.
    """
    base = eye_materials(context)
    if not EYE_LAYER_HINTS:
        return base
    stems = tuple(material.name for material in base if material.name)
    if not stems:
        return base
    from . import mmt_util

    allowed = set()
    for obj in mmt_util.target_objects(context):
        for slot_material in getattr(getattr(obj, "data", None), "materials", []) or []:
            if slot_material is not None and slot_material.name:
                allowed.add(slot_material.name)
    extras = []
    for material in bpy.data.materials:
        name = material.name or ""
        if allowed and name not in allowed:
            continue
        if name.startswith(HAIR_PREFIX) or name.startswith("MMTBACKUP_"):
            continue
        if any(name == stem for stem in stems):
            continue
        if not any(name.startswith(stem) for stem in stems):
            if not any(hint in name for hint in EYE_LAYER_HINTS):
                continue
        if mmt_materials.is_eye_shadow(material):
            continue
        extras.append(material)
    return base + extras


def face_materials(context):
    found = list(materials_for(context, ("face_mat",)))
    seen = {material.name for material in found}
    meshes = mmt_names.target_meshes(context)
    for material in mmt_names.mesh_materials(meshes):
        name = material.name
        if name in seen or mmt_names.is_outline(name) or name.startswith("MMTBACKUP_"):
            continue
        if material.use_nodes and material.node_tree is not None \
                and material.node_tree.nodes.get("MMT Expression Hide") is not None:
            continue
        if mmt_names.is_face_material(material, allow_texture=True):
            seen.add(name)
            found.append(material)
    return found


def _is_opaque_eye_layer(material):
    """True when an eye/sclera/highlight material carries a solid opaque texture
    (e.g. 32-bit PNG saved with alpha==1.0 everywhere) rather than soft-alpha
    sparkle decals, so it can safely stay DITHERED and write clean eye AOVs."""
    if material is None:
        return False
    mmd = getattr(material, "mmd_material", None)
    if mmd is not None:
        try:
            if float(getattr(mmd, "alpha", 1.0)) < 0.98:
                return False
        except Exception:
            pass
    tex = first_texture(material)
    if tex is None or getattr(tex, "image", None) is None:
        return True
    img = tex.image
    try:
        if getattr(img, "depth", 24) not in (32, 64):
            return True
        w, h = int(img.size[0]), int(img.size[1])
        if w <= 0 or h <= 0 or not getattr(img, "has_data", False):
            return False
        import numpy as _np
        buf = _np.empty(w * h * 4, dtype=_np.float32)
        img.pixels.foreach_get(buf)
        step = max(1, (w * h) // 4096)
        alpha = buf[3::4 * step]
        return bool(float(alpha.min()) >= 0.95)
    except Exception:
        return False


def eye_materials(context):
    found = list(materials_for(context, ("eye_mat", "brow_mat", "lash_mat")))
    seen = {material.name for material in found}
    meshes = mmt_names.target_meshes(context)
    for material in mmt_names.mesh_materials(meshes):
        name = material.name
        if name in seen or mmt_names.is_outline(name) or name.startswith("MMTBACKUP_"):
            continue
        if mmt_materials.is_eye_shadow(material) or _is_overlay_name(name):
            continue
        if "神之眼" in name or "vision" in name.lower():
            continue
        if (mmt_names.is_brow_material(material, allow_texture=True)
                or mmt_names.is_lash_material(material, allow_texture=True)):
            seen.add(name)
            found.append(material)
            continue
        # Include solid sclera (白目) so it stays DITHERED (never leaks into the
        # Transp pass to cast fake under-eye shadow crescents!) and renders
        # complete luminous eyes behind dark or white bangs.
        if mmt_names.is_sclera_material(material, allow_texture=True):
            seen.add(name)
            found.append(material)
            continue
        if mmt_names.is_eye_material(material, allow_texture=True, include_layers=True):
            # Keep genuinely semi-transparent eye decals (e.g. soft-alpha 目光)
            # BLENDED, while including opaque primary eyes and solid star-eye
            # meshes (e.g. 目 / 星目 / Eye_L / Eye_R).
            if (str(getattr(material, "surface_render_method", "") or "") == "BLENDED"
                    and not _is_opaque_eye_layer(material)):
                continue
            seen.add(name)
            found.append(material)
    return found


HAIR_PREFIX = "mmd_edge."


def _hair_stems():
    stems = set()
    for key in ("hair_mat", "fohair_mat"):
        stems |= set(mmt_names.BASE_NAMES.get(key, ()))
    return tuple(sorted(stems))


FRONT_HAIR_HINTS = mmt_names.FRONT_HAIR_HINTS
BACK_HAIR_HINTS = mmt_names.BACK_HAIR_HINTS


def _hair_slot_front_stats(context, material):
    """Return True/False if 3D geometry clearly places *material* in front of the
    eyes (side bangs) vs wrapping the back of the skull, or None if unavailable."""
    meshes = mmt_names.target_meshes(context)
    if not meshes or material is None:
        return None
    eye_names = {m.name for m in eye_materials(context)}
    face_names = {m.name for m in face_materials(context)}
    for obj in meshes:
        mesh = getattr(obj, "data", None)
        if mesh is None or not getattr(mesh, "polygons", None):
            continue
        target_slots = {i for i, s in enumerate(obj.material_slots) if s.material is material}
        if not target_slots:
            continue
        eye_slots = {i for i, s in enumerate(obj.material_slots)
                     if s.material is not None and s.material.name in eye_names}
        face_slots = {i for i, s in enumerate(obj.material_slots)
                      if s.material is not None and s.material.name in face_names}
        if not face_slots and not eye_slots:
            continue
        # Estimate outward face direction in object space from face polygon normals
        fx = fy = area_sum = 0.0
        face_centers = []
        eye_centers = []
        hair_centers = []
        for poly in mesh.polygons:
            mi = poly.material_index
            if mi in face_slots:
                a = poly.area
                fx += poly.normal.x * a
                fy += poly.normal.y * a
                area_sum += a
                face_centers.append(poly.center)
            if mi in eye_slots:
                eye_centers.append(poly.center)
            if mi in target_slots:
                hair_centers.append(poly.center)
        if not hair_centers or not (eye_centers or face_centers):
            continue
        norm_len = (fx * fx + fy * fy) ** 0.5
        if norm_len > 1e-6 * max(1.0, area_sum):
            dx, dy = fx / norm_len, fy / norm_len
        else:
            dx, dy = 0.0, -1.0
        ref_pts = eye_centers or face_centers
        ref_proj = sorted(p.x * dx + p.y * dy for p in ref_pts)
        eye_fwd = ref_proj[len(ref_proj) // 2]
        face_proj = [p.x * dx + p.y * dy for p in (face_centers or ref_pts)]
        head_back_cut = min(face_proj)
        hair_proj = [p.x * dx + p.y * dy for p in hair_centers]
        behind_head = sum(1 for v in hair_proj if v < head_back_cut) / float(len(hair_proj))
        in_front_of_eye = sum(1 for v in hair_proj if v >= eye_fwd - 0.005) / float(len(hair_proj))
        # Covers the back of the head (e.g. main hair named "鬓" behind the face): keep DITHERED.
        if behind_head > 0.25 or in_front_of_eye < 0.05:
            return False
        return True
    return None


def _shared_outline_materials(context, non_front_base):
    """Outline materials shared by at least one non-front base slot (e.g.
    ``mmd_edge.鬓`` shared by both ``鬓`` and ``前鬓`` before splitting)."""
    shared = set()
    for obj in mmt_names.target_meshes(context):
        slots = obj.material_slots
        total = len(slots)
        base = int(obj.get("mmt_edge_base_slots", 0) or 0)
        if base <= 0 or base * 2 > total:
            half = total // 2
            if half > 0 and any(
                slots[half + k].material is not None
                and mmt_names.is_outline(slots[half + k].material.name)
                for k in range(half)
            ):
                base = half
            else:
                continue
        for i in range(base):
            if base + i >= total:
                continue
            base_mat = slots[i].material
            edge_mat = slots[base + i].material
            if base_mat is not None and base_mat in non_front_base and edge_mat is not None:
                shared.add(edge_mat)
    return shared


def front_hair_materials(context):
    """Hair hanging in front of the eyes.

    Only this part is blended by the eye-through: blending every hair material
    lets the eyes show through the back of the head.
    """
    hairs = hair_materials(context)
    base_hairs = [m for m in hairs if not mmt_names.is_outline(m.name)]
    edge_hairs = [m for m in hairs if mmt_names.is_outline(m.name)]
    store = mmt_names.props(context)
    explicit_front = set()
    if store is not None:
        fo = mmt_names.material_of(getattr(store, "fohair_mat", ""))
        if fo is not None and not mmt_names.is_back_hair_name(fo.name):
            explicit_front.add(fo)

    picked_base = []
    ambiguous_base = []
    has_back_base = False
    for material in base_hairs:
        name = str(material.name or "")
        if mmt_names.is_back_hair_name(name):
            has_back_base = True
            continue
        if (material in explicit_front
                or mmt_names.is_front_hair_name(name)
                or mmt_names.texture_matches(material, "fohair_mat", primary_only=True)):
            picked_base.append(material)
        elif mmt_names.is_ambiguous_side_hair_name(name):
            ambiguous_base.append(material)

    # Resolve ambiguous "鬓"/"鬢" slots: use 3D geometry first so back-of-head
    # hair named "鬓" stays DITHERED while genuine sideburns in front of the
    # eyes join front_hairs; fall back to naming topology when no mesh exists.
    for material in ambiguous_base:
        geom = _hair_slot_front_stats(context, material)
        if geom is True:
            picked_base.append(material)
        elif geom is False:
            has_back_base = True
        elif not picked_base and has_back_base:
            picked_base.append(material)

    if not picked_base:
        non_back = [m for m in base_hairs if not mmt_names.is_back_hair_name(m.name)]
        picked_base = non_back or list(base_hairs)

    picked_base_set = set(picked_base)
    non_front_base = {m for m in base_hairs if m not in picked_base_set}
    shared_edges = _shared_outline_materials(context, non_front_base)
    picked_base_names = {m.name for m in picked_base}

    picked = list(picked_base)
    seen = set(picked_base)
    for edge_mat in edge_hairs:
        if edge_mat in seen or edge_mat in shared_edges:
            continue
        bare = mmt_names.strip_edge_prefix(edge_mat.name)
        if mmt_names.is_back_hair_name(bare):
            continue
        if bare in picked_base_names or mmt_names.is_front_hair_name(bare):
            seen.add(edge_mat)
            picked.append(edge_mat)
    return picked or hairs


def hair_materials(context):
    found = list(materials_for(context, mmt_names.BLEND_GROUPS))
    seen = {material.name for material in found}
    meshes = mmt_names.target_meshes(context)
    all_mats = mmt_names.mesh_materials(meshes)
    has_strong_hair = any(
        not mmt_names.is_outline(m.name) and mmt_names.is_strong_hair_name(m.name)
        for m in all_mats
    )
    for material in all_mats:
        name = material.name
        if name in seen or mmt_names.is_hidden_edge(name) or name.startswith("MMTBACKUP_"):
            continue
        if mmt_names.is_hair_material(
            material,
            allow_texture=True,
            allow_weak_name=not has_strong_hair,
        ):
            seen.add(name)
            found.append(material)
    # Also include each hair material's Solidify outline hull (mmd_edge.<hair>):
    # if left DITHERED, the back of the bangs' hull writes opaque depth right in
    # front of the eyebrows/eyes and blocks MMT_EyeMask behind the bangs.
    for material in list(found):
        if mmt_names.is_outline(material.name):
            continue
        edge_name = HAIR_PREFIX + material.name
        if edge_name in seen:
            continue
        edge_mat = bpy.data.materials.get(edge_name)
        if edge_mat is not None and not mmt_names.is_hidden_edge(edge_mat.name):
            seen.add(edge_name)
            found.append(edge_mat)
    # Also include Solidify outline slots directly paired with any found hair slot
    # (e.g. 前鬓 sharing mmd_edge.鬓 before _split_front_hair_edges splits it).
    hair_set = set(found)
    for obj in meshes:
        slots = obj.material_slots
        total = len(slots)
        base = int(obj.get("mmt_edge_base_slots", 0) or 0)
        if base <= 0 or base * 2 > total:
            half = total // 2
            if half > 0 and any(
                slots[half + k].material is not None
                and mmt_names.is_outline(slots[half + k].material.name)
                for k in range(half)
            ):
                base = half
            else:
                continue
        for i in range(base):
            if base + i >= total:
                continue
            if slots[i].material in hair_set:
                edge_mat = slots[base + i].material
                if (edge_mat is not None and edge_mat.name not in seen
                        and mmt_names.is_outline(edge_mat.name)
                        and not mmt_names.is_hidden_edge(edge_mat.name)):
                    seen.add(edge_mat.name)
                    found.append(edge_mat)
    return found


def receive_masks(context):
    return bool(eye_materials(context)) and bool(face_materials(context))


def _usable_texture(node):
    if node is None or node.bl_idname != "ShaderNodeTexImage" or node.image is None or node.mute:
        return False
    image = node.image
    try:
        if image.has_data and image.size[0] > 0 and image.size[1] > 0:
            return True
    except Exception:
        pass
    try:
        if image.packed_file is not None:
            return True
        path = bpy.path.abspath(image.filepath)
        return bool(path) and os.path.exists(path)
    except Exception:
        return False


def first_texture(material):
    if material is None or not material.use_nodes or material.node_tree is None:
        return None
    tree = material.node_tree
    base = tree.nodes.get("mmt_base_tex")
    if _usable_texture(base):
        return base
    return next((node for node in tree.nodes if _usable_texture(node)), None)


def _has_alpha_input(material):
    if not material.use_nodes or material.node_tree is None:
        return False
    tree = material.node_tree
    output = next((n for n in tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial"), None)
    if output is None:
        return False
    seen, queue = set(), [link.from_node for link in tree.links if link.to_node == output]
    while queue:
        node = queue.pop()
        if node.name in seen:
            continue
        seen.add(node.name)
        for socket in node.inputs:
            if socket.name in ("Alpha", "Fac", "Factor") and socket.is_linked:
                return True
            if socket.is_linked:
                queue.append(socket.links[0].from_node)
    return False

def _gate_front_facing(material, aov_node, socket_index):
    """Feed ``1 - Geometry.Backfacing`` into an AOV input so back sides of
    double-sided face/eye meshes never write MMT_FaceMask or MMT_EyeMask
    when viewed from behind the head."""
    if material is None or aov_node is None or not material.use_nodes or material.node_tree is None:
        return
    tree = material.node_tree
    nodes, links = tree.nodes, tree.links
    geo = nodes.get("MMT_Front_Geo")
    if geo is None:
        geo = nodes.new("ShaderNodeNewGeometry")
        geo.name = "MMT_Front_Geo"
        geo.label = "MMT Front Geo"
        geo.location = (aov_node.location[0] - 360.0, aov_node.location[1])
    gate = nodes.get("MMT_Front_Gate")
    if gate is None:
        gate = nodes.new("ShaderNodeMath")
        gate.name = "MMT_Front_Gate"
        gate.label = "MMT Front Only"
        gate.operation = "SUBTRACT"
        gate.use_clamp = True
        gate.location = (aov_node.location[0] - 180.0, aov_node.location[1])
        gate.inputs[0].default_value = 1.0
        links.new(geo.outputs["Backfacing"], gate.inputs[1])
    try:
        links.new(gate.outputs["Value"], aov_node.inputs[socket_index])
    except Exception:
        pass
    mmt_layout.arrange_material(tree)


def _split_front_hair_edges(context, front_set):
    """Give each front-hair slot its own BLENDED outline material when its
    Solidify outline slot shares a material with back hair (e.g. mmd_edge.髮),
    so keeping back hair DITHERED never blocks front eye-through."""
    created = []
    scene = getattr(context, "scene", None)
    pool = [o for o in getattr(scene, "objects", ()) if o.type == "MESH"] if scene is not None else []
    if not pool:
        pool = list(mmt_names.target_meshes(context))
    for obj in pool:
        slots = obj.material_slots
        total = len(slots)
        if total < 2:
            continue
        base = int(obj.get("mmt_edge_base_slots", 0) or 0)
        if base <= 0 or base * 2 > total:
            half = total // 2
            if half > 0 and any(
                slots[half + k].material is not None
                and str(slots[half + k].material.name).startswith(HAIR_PREFIX)
                for k in range(half)
            ):
                base = half
            else:
                continue
        non_front_edges = {
            slots[base + j].material
            for j in range(base)
            if base + j < total
            and slots[j].material not in front_set
            and slots[base + j].material is not None
        }
        for i in range(base):
            base_mat = slots[i].material
            if base_mat not in front_set or base + i >= total:
                continue
            edge_mat = slots[base + i].material
            if edge_mat is None:
                continue
            ename = str(getattr(edge_mat, "name", "") or "")
            if not ename.startswith(HAIR_PREFIX) or ename == "mmd_edge.__hidden__":
                continue
            if edge_mat in non_front_edges:
                target_name = HAIR_PREFIX + base_mat.name
                dedicated = bpy.data.materials.get(target_name)
                if dedicated is None or dedicated in non_front_edges:
                    try:
                        dedicated = edge_mat.copy()
                        dedicated.name = target_name
                    except Exception:
                        continue
                slots[base + i].material = dedicated
                edge_mat = dedicated
            created.append(edge_mat)
    return created


def write_masks(context):
    store = mmt_names.props(context)
    if store is not None and not (getattr(store, "face_mat", "")
                                  and getattr(store, "eye_mat", "")):

        try:
            mmt_names.match_materials(context)
        except Exception as error:
            log("failed to recognise materials by name: %s" % error)
    layer = context.view_layer
    for name, kind in AOV_SPECS:
        try:
            mmt_names.ensure_aov(layer, name, kind)
        except Exception as error:
            log("cannot add the AOV '%s' to this view layer: %s" % (name, error))

    faces = face_materials(context)
    eyes = eye_materials(context)
    hairs = hair_materials(context)
    front_hairs = list(front_hair_materials(context))
    front_set = set(front_hairs)
    for edge_mat in _split_front_hair_edges(context, front_set):
        if edge_mat not in front_set:
            front_set.add(edge_mat)
            front_hairs.append(edge_mat)
        if edge_mat not in hairs:
            hairs.append(edge_mat)
    back_hairs = [material for material in hairs if material not in front_set]

    for material in faces:
        node = mmt_names.write_aov(material, AOV_FACE, colour=(1.0, 1.0, 1.0, 1.0), row=0)
        _gate_front_facing(material, node, 0)
    maskable = materials_for(context, ("eye_mat",))
    for material in eyes:
        node = mmt_names.write_aov(material, AOV_EYES, colour=(0.0, 0.0, 0.0, 1.0), row=0)
        mask_node = mmt_names.write_aov(material, AOV_MASK, value=1.0, row=1)
        _gate_front_facing(material, mask_node, 1)
        # Eyebrows sit flush on the forehead: let them also write MMT_FaceMask so
        # bangs crossing the eyebrows cast a continuous, unbroken fringe shadow
        # instead of leaving a bright horizontal slit under the brow.
        if mmt_names.is_brow_material(material, allow_texture=True):
            brow_face = mmt_names.write_aov(material, AOV_FACE, colour=(1.0, 1.0, 1.0, 1.0), row=2)
            _gate_front_facing(material, brow_face, 0)
        texture = first_texture(material)
        if node is not None and texture is not None:
            try:
                material.node_tree.links.new(texture.outputs["Color"], node.inputs[0])
            except Exception as error:
                log("cannot feed the eye texture into '%s': %s" % (material.name, error))


    scene = context.scene
    remembered = scene.get(PREV_BLEND)
    methods = dict(remembered) if remembered else {}
    overlaps = dict(scene.get(PREV_OVERLAP) or {})
    # Self-heal archives written before a slot was reclassified (for example a
    # blush layer such as 照れ that used to be taken for a face slot): anything
    # this module still remembers but no longer owns is put back, and its mask
    # nodes are stripped, so re-applying Eyes repairs old files in place.
    owned = {material.name for material in faces + eyes}
    keep = owned | {material.name for material in front_hairs + back_hairs}
    for name in [key for key in methods if key not in keep]:
        material = bpy.data.materials.get(name)
        method = _restore_method(name, methods.pop(name))
        overlap = overlaps.pop(name, None)
        if material is None:
            continue
        try:
            if method:
                material.surface_render_method = str(method)
            if overlap is not None:
                material.use_transparency_overlap = bool(overlap)
        except Exception as error:
            log("cannot restore the stale slot '%s': %s" % (name, error))
    for name in [key for key in overlaps if key not in keep]:
        overlaps.pop(name, None)
    for material in bpy.data.materials:
        if material.name not in owned:
            _strip_mask_nodes(material)
    # Only front bangs (front_hairs) are set to BLENDED so back hair keeps
    # opaque depth and never lets the eyes show through the back of the head.
    for material in front_hairs:
        key = material.name
        if key not in methods:
            methods[key] = str(getattr(material, "surface_render_method", "") or "")
        if key not in overlaps:
            overlaps[key] = bool(getattr(material, "use_transparency_overlap", True))
        try:
            material.surface_render_method = "BLENDED"
            material.use_transparency_overlap = False
        except Exception as error:
            log("cannot make '%s' transparent: %s" % (material.name, error))

    # Opaque back hair (excluding translucent highlight overlays like 髮+)
    # stays DITHERED when front bangs exist separately so rear camera angles
    # never see eyes or face masks through the back of the head.
    for material in back_hairs:
        name = str(getattr(material, "name", "") or "")
        if "+" in name:
            continue
        key = material.name
        if key not in methods:
            methods[key] = str(getattr(material, "surface_render_method", "") or "")
        if key not in overlaps:
            overlaps[key] = bool(getattr(material, "use_transparency_overlap", True))
        if hasattr(material, "surface_render_method") and material.surface_render_method != "DITHERED":
            try:
                material.surface_render_method = "DITHERED"
            except Exception as error:
                log("cannot keep back hair '%s' DITHERED: %s" % (material.name, error))

    # In EEVEE Next (4.2+), BLENDED materials do not write to ShaderNodeOutputAOV,
    # so any model imported with BLENDED face/eye slots produced empty MMT_FaceMask,
    # MMT_EyeMask and MMT_EyeColour passes.  Switch AOV-writing face and eye slots
    # to DITHERED (while saving their original render method in PREV_BLEND so
    # restore_masks() puts them back verbatim).
    for material in faces + eyes:
        if material in front_set:
            continue
        name = str(getattr(material, "name", "") or "")
        if _is_overlay_name(name):
            # Overlay slots such as 颜+ or 照れ carry alpha 0 and are layered on
            # top of the face: EEVEE Next draws a DITHERED overlay as an opaque
            # black film that swallows the whole face, so overlays stay BLENDED.
            key = material.name
            if key not in methods:
                methods[key] = str(getattr(material, "surface_render_method", "") or "")
            if key not in overlaps:
                overlaps[key] = bool(getattr(material, "use_transparency_overlap", True))
            try:
                material.surface_render_method = "BLENDED"
                material.use_transparency_overlap = True
            except Exception as error:
                log("cannot keep the overlay '%s' transparent: %s" % (material.name, error))
            continue
        key = material.name
        if key not in methods:
            methods[key] = str(getattr(material, "surface_render_method", "") or "")
        if key not in overlaps:
            overlaps[key] = bool(getattr(material, "use_transparency_overlap", True))
        if hasattr(material, "surface_render_method") and material.surface_render_method != "DITHERED":
            try:
                material.surface_render_method = "DITHERED"
            except Exception as error:
                log("cannot set '%s' to DITHERED for AOV masks: %s" % (material.name, error))

    try:
        mmt_fringe.clear(context)
    except Exception as error:
        log("cannot clear the front hair gate: %s" % error)

    scene[PREV_BLEND] = methods
    scene[PREV_OVERLAP] = overlaps
    scene[PREV_MATS] = [material.name for material in faces + eyes + hairs]
    return len(eyes), len(front_hairs)


def restore_masks(context):
    scene = getattr(context, "scene", None)
    if scene is not None and "mmt_cycles_eye_warned" in scene.keys():
        del scene["mmt_cycles_eye_warned"]
    scene = context.scene
    try:
        mmt_fringe.clear(context)
    except Exception as error:
        log("cannot clear the front hair gate: %s" % error)
    methods = scene.get(PREV_BLEND) or {}
    overlaps = scene.get(PREV_OVERLAP) or {}
    for name, method in methods.items():
        material = bpy.data.materials.get(name)
        if material is None:
            continue
        method = _restore_method(name, method)
        try:
            if method:
                material.surface_render_method = str(method)
            if name in overlaps:
                material.use_transparency_overlap = bool(overlaps[name])
        except Exception as error:
            log("cannot restore '%s': %s" % (name, error))
    for material in bpy.data.materials:
        _strip_mask_nodes(material)
    layer = context.view_layer
    for name, _kind in AOV_SPECS:
        try:
            item = layer.aovs.get(name)
            if item is not None:
                layer.aovs.remove(item)
        except Exception:
            pass
    for key in (PREV_BLEND, PREV_OVERLAP, PREV_MATS, PREV_PASS_Z):
        if key in scene:
            del scene[key]
    if "mmt_see_preview" in scene:
        del scene["mmt_see_preview"]
    if hasattr(context.view_layer, "use_pass_z"):
        context.view_layer.use_pass_z = bool(scene.get(PREV_PASS_Z, False))


def _math(nodes, operation, label, clamp=False):
    node = nodes.new("ShaderNodeMath")
    node.operation = operation
    node.use_clamp = clamp
    node.label = label
    return node


def _mix(tree, blend_type, label):
    node, socket_a, socket_b, socket_out = mmt_compat.mix_node(tree, blend_type, 1.0)
    node.label = label
    if hasattr(node, "clamp_factor"):
        node.clamp_factor = False
    return node, socket_a, socket_b, socket_out


def _blur(nodes, label, radius=SOFT_RADIUS, relative=True):
    node = nodes.new("CompositorNodeBlur")
    node.label = label
    if hasattr(node, "filter_type"):
        for name in ("GAUSS", "GAUSSIAN", "FAST_GAUSS"):
            try:
                node.filter_type = name
                break
            except Exception:
                continue
    if hasattr(node, "use_relative"):
        node.use_relative = bool(relative)
    _blur_size(node, radius=radius)
    return node


def apply_socket_ranges(group):
    interface = getattr(group, "interface", None)
    if interface is None:
        return
    for item in interface.items_tree:
        if getattr(item, "in_out", "") != "INPUT":
            continue
        span = SOCKET_RANGES.get(item.name)
        if span is None:
            continue
        for attribute, value in (("min_value", span[0]), ("max_value", span[1])):
            if not hasattr(item, attribute):
                continue
            try:
                if getattr(item, attribute) != value:
                    setattr(item, attribute, value)
            except Exception as error:
                log("cannot set %s of '%s': %s" % (attribute, item.name, error))


def build_group():
    group = bpy.data.node_groups.new(GROUP_NAME, "CompositorNodeTree")
    inputs = ((SOCKET_IMAGE, "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
              (SOCKET_DEPTH, "NodeSocketFloat", 0.0),
              (SOCKET_TRANSP, "NodeSocketColor", (1.0, 1.0, 1.0, 1.0)),
              (SOCKET_FACE, "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
              (SOCKET_EYES, "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
              (SOCKET_MASK, "NodeSocketFloat", 0.0),
              (SOCKET_X, "NodeSocketFloat", XOFFSET),
              (SOCKET_Y, "NodeSocketFloat", YOFFSET),
              (SOCKET_STRENGTH, "NodeSocketFloat", STRENGTH),
              (SOCKET_FRINGE, "NodeSocketFloat", FRINGE),
              (SOCKET_SOFT, "NodeSocketFloat", SOFT),
              (SOCKET_TINT, "NodeSocketColor", TINT))
    for name, kind, default in inputs:
        socket = mmt_compat.add_group_socket(group, name, "INPUT", kind)
        if socket is not None and default is not None:
            try:
                socket.default_value = default
            except Exception:
                pass


    apply_socket_ranges(group)
    mmt_compat.add_group_socket(group, SOCKET_IMAGE, "OUTPUT", "NodeSocketColor")

    nodes = group.nodes
    links = group.links
    source = nodes.new("NodeGroupInput")
    source.location = (-1200.0, 0.0)
    sink = nodes.new("NodeGroupOutput")
    sink.location = (600.0, 0.0)


    # Separate the transparent-layer pass first so both eye see-through and
    # fringe shadow are strictly gated to solid hair (Alpha > 0.5), never
    # double-darkening uncovered eyes or projecting semi-transparent shadow cards.
    grid = nodes.new("CompositorNodeSeparateColor")
    grid.label = "Transparency Split"
    grid.location = (-1000.0, 0.0)
    try:
        grid.mode = "RGB"
    except Exception:
        pass
    links.new(source.outputs[SOCKET_TRANSP], grid.inputs[0])

    hair_sub = _math(nodes, "SUBTRACT", "Hair Alpha Bias")
    hair_sub.name = "Hair Alpha Bias"
    hair_sub.location = (-880.0, -40.0)
    links.new(grid.outputs["Alpha"], hair_sub.inputs[0])
    try:
        hair_sub.inputs[1].default_value = 0.5
    except Exception:
        pass

    hair_only = _math(nodes, "MULTIPLY", "Hair Only Gate", clamp=True)
    hair_only.name = "Hair Only Gate"
    hair_only.location = (-780.0, -40.0)
    links.new(hair_sub.outputs[0], hair_only.inputs[0])
    try:
        hair_only.inputs[1].default_value = 4.0
    except Exception:
        pass

    hair_eye = _math(nodes, "MULTIPLY", "Hair Eye Gate", clamp=True)
    hair_eye.name = "Hair Eye Gate"
    hair_eye.location = (-860.0, 320.0)
    links.new(source.outputs[SOCKET_MASK], hair_eye.inputs[0])
    links.new(hair_only.outputs[0], hair_eye.inputs[1])

    # Enhance eye color vibrancy & compensate linear-to-sRGB washout on dark
    # lashes/brows so translucent eye-through stays jewel-vivid and ink-crisp
    # over both pale white bangs (Furina/Nahida) and dark hair (HuTao/Raiden).
    eye_pop = nodes.new("CompositorNodeHueSat")
    eye_pop.name = "Eye See-Through Enhance"
    eye_pop.label = "Eye Jewel Enhance"
    eye_pop.location = (-900.0, 480.0)
    if "Saturation" in eye_pop.inputs:
        eye_pop.inputs["Saturation"].default_value = 1.24
    if "Value" in eye_pop.inputs:
        eye_pop.inputs["Value"].default_value = 1.06
    if "Fac" in eye_pop.inputs:
        eye_pop.inputs["Fac"].default_value = 1.0
    links.new(source.outputs[SOCKET_EYES], eye_pop.inputs["Image"])

    eye_luma = mmt_compat.new_node(nodes, "CompositorNodeRGBToBW", "ShaderNodeRGBToBW")
    eye_luma.name = "Eye See-Through Luma"
    eye_luma.label = "Eye Luma"
    eye_luma.location = (-900.0, 620.0)
    links.new(eye_pop.outputs["Image"], eye_luma.inputs[0])

    dark_scale = _math(nodes, "MULTIPLY", "Eye Dark Scale")
    dark_scale.location = (-780.0, 620.0)
    links.new(eye_luma.outputs[0], dark_scale.inputs[0])
    dark_scale.inputs[1].default_value = 2.2

    dark_eye = _math(nodes, "SUBTRACT", "Eye Dark Linework", clamp=True)
    dark_eye.location = (-660.0, 620.0)
    dark_eye.inputs[0].default_value = 1.0
    links.new(dark_scale.outputs[0], dark_eye.inputs[1])

    dark_boost = _math(nodes, "MULTIPLY_ADD", "Lash Crisp Boost")
    dark_boost.location = (-540.0, 620.0)
    links.new(dark_eye.outputs[0], dark_boost.inputs[0])
    dark_boost.inputs[1].default_value = 0.50
    dark_boost.inputs[2].default_value = 1.0

    eff_strength = _math(nodes, "MULTIPLY", "Effective Eye Strength", clamp=True)
    eff_strength.location = (-420.0, 620.0)
    links.new(source.outputs[SOCKET_STRENGTH], eff_strength.inputs[0])
    links.new(dark_boost.outputs[0], eff_strength.inputs[1])

    eff_cap = _math(nodes, "MINIMUM", "Eye Strength Cap", clamp=True)
    eff_cap.location = (-300.0, 620.0)
    links.new(eff_strength.outputs[0], eff_cap.inputs[0])
    eff_cap.inputs[1].default_value = 0.82

    factor = _math(nodes, "MULTIPLY", "Eye Factor", clamp=True)
    factor.location = (-700.0, 380.0)
    links.new(hair_eye.outputs[0], factor.inputs[0])
    links.new(eff_cap.outputs[0], factor.inputs[1])

    eye_mix, eye_a, eye_b, eye_out = _mix(group, "MIX", "Eye Mix")

    links.new(source.outputs[SOCKET_IMAGE], eye_a)
    links.new(eye_pop.outputs["Image"], eye_b)
    links.new(factor.outputs[0], mmt_compat.factor_socket(eye_mix) or eye_mix.inputs[0])


    # Use RGBA Mix Multiply / Divide (not scalar ShaderNodeMath) so softened
    # eye-through preserves 100% vivid jewel iris color instead of turning grey.
    premul, _pm_a, _pm_b, premul_out = _mix(group, "MULTIPLY", "Soft Premultiply")
    premul.location = (-700.0, 220.0)
    links.new(eye_pop.outputs["Image"], _pm_a)
    links.new(hair_eye.outputs[0], _pm_b)

    blur_colour = _blur(nodes, "Soft Colour Blur", radius=SOFT_RADIUS, relative=False)
    blur_colour.location = (-520.0, 220.0)
    links.new(premul_out, blur_colour.inputs[0])

    blur_mask = _blur(nodes, "Soft Mask Blur", radius=SOFT_RADIUS, relative=False)
    blur_mask.location = (-520.0, 80.0)
    links.new(hair_eye.outputs[0], blur_mask.inputs[0])

    safe = _math(nodes, "MAXIMUM", "Soft Safe Mask")
    safe.location = (-360.0, 80.0)
    links.new(blur_mask.outputs[0], safe.inputs[0])
    try:
        safe.inputs[1].default_value = 0.001
    except Exception:
        pass

    soft_colour, _sc_a, _sc_b, soft_col_out = _mix(group, "DIVIDE", "Soft Normalise")
    soft_colour.location = (-200.0, 220.0)
    links.new(blur_colour.outputs[0], _sc_a)
    links.new(safe.outputs[0], _sc_b)


    soft_factor = _math(nodes, "MULTIPLY", "Soft Factor", clamp=True)
    soft_factor.location = (-200.0, 120.0)
    links.new(blur_mask.outputs[0], soft_factor.inputs[0])
    links.new(eff_cap.outputs[0], soft_factor.inputs[1])

    soft_mix, soft_a, soft_b, soft_out = _mix(group, "MIX", "Soft Eye Mix")
    links.new(source.outputs[SOCKET_IMAGE], soft_a)
    links.new(soft_col_out, soft_b)
    links.new(soft_factor.outputs[0], mmt_compat.factor_socket(soft_mix) or soft_mix.inputs[0])

    softness, softness_a, softness_b, softness_out = _mix(group, "MIX", "Soft Mix")
    links.new(eye_out, softness_a)
    links.new(soft_out, softness_b)
    links.new(source.outputs[SOCKET_SOFT], mmt_compat.factor_socket(softness)
              or softness.inputs[0])
    eye_out = softness_out

    # Floor Depth so close-up face views (0.2..0.6 m) never blow up X/Depth
    # into a detached fringe shadow floating across the eyes and cheeks.
    safe_depth = _math(nodes, "MAXIMUM", "Safe Depth")
    safe_depth.name = "Safe Depth"
    safe_depth.location = (-960.0, 40.0)
    links.new(source.outputs[SOCKET_DEPTH], safe_depth.inputs[0])
    try:
        safe_depth.inputs[1].default_value = SAFE_DEPTH_MIN
    except Exception:
        pass

    step_x = _math(nodes, "DIVIDE", "Offset X")
    step_x.location = (-800.0, 120.0)
    links.new(source.outputs[SOCKET_X], step_x.inputs[0])
    links.new(safe_depth.outputs[0], step_x.inputs[1])

    step_y = _math(nodes, "DIVIDE", "Offset Y")
    step_y.location = (-800.0, -40.0)
    links.new(source.outputs[SOCKET_Y], step_y.inputs[0])
    links.new(safe_depth.outputs[0], step_y.inputs[1])

    # Only hair overlapping the face (Face Mask == 1) may cast a displaced fringe
    # shadow; BLENDED eye highlights/overlays (e.g. 目2/目光/目光2) sit over the
    # eyeball where Face Mask == 0 and would otherwise project pink dots around
    # the eyes onto the surrounding skin.
    face_hair = _math(nodes, "MULTIPLY", "Face Hair Gate", clamp=True)
    face_hair.name = "Face Hair Gate"
    face_hair.location = (-780.0, 20.0)
    links.new(hair_only.outputs[0], face_hair.inputs[0])
    links.new(source.outputs[SOCKET_FACE], face_hair.inputs[1])

    displace = nodes.new("CompositorNodeDisplace")
    displace.label = "Displace"
    displace.location = (-560.0, 0.0)
    links.new(face_hair.outputs[0], displace.inputs[0])
    disp_vec = displace.inputs.get("Displacement")
    disp_combine = None
    if disp_vec is not None:
        # Blender 5.x refactored CompositorNodeDisplace to take a single 2D
        # Displacement vector instead of separate X Scale / Y Scale sockets.
        disp_combine = mmt_compat.gn_node(nodes, "ShaderNodeCombineXYZ", "CompositorNodeCombineXYZ")
        if disp_combine is not None:
            disp_combine.name = "Fringe Displacement Vec"
            disp_combine.label = "Fringe Displacement"
            disp_combine.location = (-660.0, -360.0)
            links.new(step_x.outputs[0], disp_combine.inputs[0])
            links.new(step_y.outputs[0], disp_combine.inputs[1])
            links.new(disp_combine.outputs[0], disp_vec)
    else:
        if len(displace.inputs) > 1 and hasattr(displace.inputs[1], "default_value"):
            try:
                val = displace.inputs[1].default_value
                if len(val) == 3:
                    displace.inputs[1].default_value = (1.0, 1.0, 0.0)
                elif len(val) == 2:
                    displace.inputs[1].default_value = (1.0, 1.0)
            except Exception:
                pass
        if len(displace.inputs) > 3:
            links.new(step_x.outputs[0], displace.inputs[2])
            links.new(step_y.outputs[0], displace.inputs[3])

    # Clamp Delta to [0, 1] BEFORE blurring: otherwise negative (-1) pixels
    # inside the bangs bleed across the boundary and cancel the shadow right
    # at the contact edge, leaving a washed-out bright gap under the fringe.
    delta = _math(nodes, "SUBTRACT", "Delta", clamp=True)
    delta.location = (-360.0, 40.0)
    links.new(displace.outputs["Image"], delta.inputs[0])
    links.new(hair_only.outputs[0], delta.inputs[1])

    fringe_blur = _blur(nodes, "Fringe Shadow Blur", radius=FRINGE_BLUR_RADIUS, relative=False)
    fringe_blur.name = "Fringe Shadow Blur"
    fringe_blur.location = (-120.0, 40.0)
    links.new(delta.outputs[0], fringe_blur.inputs[0])

    gate = _math(nodes, "MULTIPLY", "Gate", clamp=True)
    gate.location = (20.0, 40.0)
    links.new(fringe_blur.outputs[0], gate.inputs[0])
    links.new(source.outputs[SOCKET_FACE], gate.inputs[1])

    fringe = _math(nodes, "MULTIPLY", "Fringe")
    fringe.location = (180.0, 40.0)
    links.new(gate.outputs[0], fringe.inputs[0])
    links.new(source.outputs[SOCKET_FRINGE], fringe.inputs[1])

    shadow_mix, shadow_a, shadow_b, shadow_out = _mix(group, "MULTIPLY", "Hair Shadow Mix")
    shadow_mix.location = (520.0, 140.0)
    links.new(eye_out, shadow_a)
    links.new(source.outputs[SOCKET_TINT], shadow_b)
    links.new(fringe.outputs[0], mmt_compat.factor_socket(shadow_mix) or shadow_mix.inputs[0])

    links.new(shadow_out, sink.inputs[0])

    # Clean, framed 2-lane layout: Eye See-Through on top, Fringe Shadow below.
    source.location = (-1040.0, 120.0)
    sink.location = (760.0, 140.0)
    factor.location = (-740.0, 500.0)
    eye_mix.location = (-200.0, 500.0)
    premul.location = (-740.0, 320.0)
    blur_colour.location = (-540.0, 320.0)
    blur_mask.location = (-540.0, 140.0)
    safe.location = (-360.0, 140.0)
    soft_colour.location = (-200.0, 320.0)
    soft_factor.location = (-200.0, 140.0)
    soft_mix.location = (20.0, 280.0)
    softness.location = (240.0, 380.0)
    mmt_layout.frame(
        group, "1. 透眼融合 Eye See-Through",
        [hair_eye, eye_pop, eye_luma, dark_scale, dark_eye, dark_boost,
         eff_strength, eff_cap, factor, eye_mix, premul, blur_colour,
         blur_mask, safe, soft_colour, soft_factor, soft_mix, softness],
        mmt_layout.FRAME_COLOR_BASE,
    )

    grid.location = (-740.0, -140.0)
    hair_sub.location = (-640.0, -140.0)
    hair_only.location = (-560.0, -140.0)
    safe_depth.location = (-740.0, -340.0)
    face_hair.location = (-520.0, -140.0)
    step_x.location = (-520.0, -300.0)
    step_y.location = (-520.0, -460.0)
    displace.location = (-300.0, -240.0)
    delta.location = (-100.0, -240.0)
    fringe_blur.location = (40.0, -240.0)
    gate.location = (180.0, -240.0)
    fringe.location = (320.0, -240.0)
    fringe_nodes = [grid, hair_sub, hair_only, safe_depth, face_hair, step_x, step_y,
                    displace, delta, fringe_blur, gate, fringe]
    if disp_combine is not None:
        fringe_nodes.append(disp_combine)
    mmt_layout.frame(
        group, "2. 刘海距离投影 Fringe Shadow",
        fringe_nodes,
        mmt_layout.FRAME_COLOR_SHADOW,
    )
    return group


def _find_node(group, name):
    node = group.nodes.get(name)
    if node is not None:
        return node
    for item in group.nodes:
        if getattr(item, "label", "") == name or getattr(item, "name", "") == name:
            return item
    return None


def stale_reason(group):
    if group is None:
        return "the see-through node group is missing"
    names = {item.name for item in mmt_compat.group_sockets(group)}
    missing = [name for name in (SOCKET_FACE, SOCKET_EYES, SOCKET_MASK, SOCKET_STRENGTH)
               if name not in names]
    if missing:
        return "the see-through group has no %s input" % ", ".join(missing)
    if _find_node(group, "Hair Shadow Mix") is None:
        return "the see-through group is an older layout"
    eye_mix = _find_node(group, "Eye Mix")
    if eye_mix is None or getattr(eye_mix, "blend_type", "") != "MIX":
        return "the eye mix node is not MIX (an older layout)"
    if any(node.bl_idname == "CompositorNodeGlare" for node in group.nodes):
        return "the group still has the glow node (it was removed on request)"
    if _find_node(group, "Soft Mix") is None:
        return "the group has no softness chain (an older layout)"
    if _find_node(group, "Soft Halo") is not None:
        return "the group still adds the halo ring (it was removed: only the eyes themselves are blurred)"
    if _find_node(group, "Face Hair Gate") is None:
        return "the see-through group lacks the Face Hair Gate (eye overlays leak pink dots)"
    if _find_node(group, "Safe Depth") is None:
        return "the see-through group lacks the Safe Depth floor (close-up fringe offset explodes)"
    if _find_node(group, "Hair Eye Gate") is None:
        return "the see-through group lacks the Hair Eye Gate (uncovered eyes get double-darkened)"
    if _find_node(group, "Fringe Shadow Blur") is None:
        return "the see-through group lacks soft fringe shadow feathering"
    if _find_node(group, "Eye See-Through Enhance") is None:
        return "the see-through group lacks jewel eye-through color & lash crispness enhancement"
    delta_node = _find_node(group, "Delta")
    if delta_node is not None and not bool(getattr(delta_node, "use_clamp", False)):
        return "the see-through Delta node is unclamped (cancels fringe shadow contact edge)"
    for node in group.nodes:
        if node.bl_idname == "CompositorNodeDisplace":
            disp_vec = node.inputs.get("Displacement")
            if disp_vec is not None and not disp_vec.is_linked:
                return "the Displace node's Displacement socket is unlinked (Blender 5.x port layout)"
    return None


def fringe_socket_range(group):
    interface = getattr(group, "interface", None)
    if interface is None:
        return SOCKET_RANGES[SOCKET_FRINGE][1]
    for item in interface.items_tree:
        if getattr(item, "in_out", "") != "INPUT" or item.name != SOCKET_FRINGE:
            continue
        return float(getattr(item, "max_value", SOCKET_RANGES[SOCKET_FRINGE][1]))
    return SOCKET_RANGES[SOCKET_FRINGE][1]


def ensure_group():
    group = bpy.data.node_groups.get(GROUP_NAME)
    reason = stale_reason(group)
    if reason is None:
        apply_socket_ranges(group)
        return group
    if group is not None:
        log("rebuilding the see-through group: %s" % reason)
        for node in list(group.nodes):
            group.nodes.remove(node)
        bpy.data.node_groups.remove(group)
    return build_group()


def holders(tree):
    if tree is None:
        return []
    return [node for node in tree.nodes
            if node.bl_idname == "CompositorNodeGroup"
            and (node.node_tree is None or node.node_tree.name == GROUP_NAME)]


def _layers_node(tree):
    for node in tree.nodes:
        if node.bl_idname == "CompositorNodeRLayers":
            return node
    return None


def rewire_plain(tree):
    """Point the composite at the raw render again (used when Eyes is turned off).

    drop_nodes() removes the see-through holder together with every link that touched
    it, which also cuts Composite/Viewer loose: the frame then renders black until the
    tree is wired by hand.  This restores Render Layers -> (glow ->) Composite/Viewer.
    """
    if tree is None:
        return 0
    layers = _layers_node(tree)
    source = mmt_compat.socket_out(layers, "Image", kind=None) if layers is not None else None
    if source is None:
        return 0
    wired = 0
    glow = _glow_nodes(tree)
    entry_node, entry_socket = _glow_entry(glow)
    if entry_socket is not None and not entry_socket.is_linked:
        _link(tree, source, entry_socket)
        wired += 1
    for node in glow:
        for socket in node.inputs:
            name = getattr(socket, "name", "")
            if name == "Tint":
                # an older build fed the render into every colour socket; unhook those again
                for link in [item for item in socket.links
                             if item.from_node.bl_idname == "CompositorNodeRLayers"]:
                    tree.links.remove(link)
                continue
            if name not in ("Image", "Emission") or socket.is_linked:
                continue
            if name == "Emission" and node.bl_idname == "CompositorNodeGroup":
                continue          # never feed the beauty pass into the glow's emission input
            _link(tree, source, socket)
    _unfeed_glow_emission(tree, glow)
    exit_socket = _glow_exit(glow) if glow else source
    for sink in tree.nodes:
        if sink.bl_idname not in ("CompositorNodeComposite", "CompositorNodeViewer",
                                  "NodeGroupOutput"):
            continue
        socket = next((item for item in sink.inputs if item.name == "Image"), None)
        if socket is None or socket.is_linked:
            continue
        _link(tree, exit_socket if exit_socket is not None else source, socket)
        wired += 1
    return wired


def drop_nodes(tree):
    dropped = 0
    for node in holders(tree):
        for link in list(tree.links):
            if link.from_node == node or link.to_node == node:
                tree.links.remove(link)
        tree.nodes.remove(node)
        dropped += 1
    return dropped


def scene_value(scene, name, default):

    try:
        return getattr(scene, name, default)
    except Exception:
        return default


def clamp(value, socket_name):
    span = SOCKET_RANGES.get(socket_name)
    number = float(value)
    if span is None:
        return number
    return min(max(number, span[0]), span[1])


def apply_settings(scene, holder):
    wanted = {SOCKET_STRENGTH: clamp(scene_value(scene, STRENGTH_PROP, STRENGTH), SOCKET_STRENGTH),
              SOCKET_FRINGE: clamp(scene_value(scene, FRINGE_PROP, FRINGE), SOCKET_FRINGE),
              SOCKET_SOFT: clamp(scene_value(scene, SOFT_PROP, SOFT), SOCKET_SOFT),
              SOCKET_X: clamp(scene_value(scene, XOFFSET_PROP, XOFFSET), SOCKET_X),
              SOCKET_Y: clamp(scene_value(scene, YOFFSET_PROP, YOFFSET), SOCKET_Y),
              SOCKET_TINT: tuple(scene_value(scene, TINT_PROP, TINT))}
    for name, value in wanted.items():
        socket = _socket(holder, name)
        if socket is not None:
            try:
                socket.default_value = value
            except Exception as error:
                log("cannot write '%s' on the see-through node: %s" % (name, error))


        group = getattr(holder, "node_tree", None)
        interface = getattr(group, "interface", None)
        if interface is None:
            continue
        for item in interface.items_tree:
            if (getattr(item, "item_type", "") == "SOCKET" and getattr(item, "in_out", "") == "INPUT"
                    and item.name == name):
                try:
                    item.default_value = value
                except Exception as error:
                    log("cannot write the interface default of '%s': %s" % (name, error))
                break


def setting_changed(self, context):
    scene = getattr(context, "scene", None) if context is not None else None
    if scene is None:
        return
    tree = mmt_compat.existing_tree(scene)
    for holder in holders(tree):
        apply_settings(scene, holder)


def preview_on(scene):
    try:
        return bool(getattr(scene, PREVIEW_PROP, False))
    except Exception:
        return False


def apply_live_preview(context, enabled):
    changed = 0
    for window in bpy.context.window_manager.windows:
        screen = getattr(window, "screen", None)
        if screen is None:
            continue
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            for space in area.spaces:
                if space.type != "VIEW_3D":
                    continue
                shading = getattr(space, "shading", None)
                if shading is None or not hasattr(shading, "use_compositor"):
                    continue
                try:
                    shading.use_compositor = "ALWAYS" if enabled else "DISABLED"
                    changed += 1
                except Exception as error:
                    log("cannot switch the compositor on the 3D view: %s" % error)
    return changed


def preview_changed(self, context):
    scene = getattr(context, "scene", None) if context is not None else None
    if scene is None:
        return
    apply_live_preview(context, preview_on(scene))
    try:
        from . import mmt_compat
        mmt_compat.ensure_effects(scene)
    except Exception as error:
        log("cannot refresh the compositor effect: %s" % error)


GLOW_PREFIX = "MMT_GLOW"


def _glow_nodes(tree):
    found = []
    for node in tree.nodes:
        name = getattr(node, "name", "") or ""
        inner = getattr(getattr(node, "node_tree", None), "name", "") or ""
        if name.startswith(GLOW_PREFIX) or inner.startswith(("MikuMikuToon_Glow", "MMT_Glow")):
            found.append(node)
    return found


def _glow_entry(nodes):
    """the socket the glow chain reads the render from"""
    for node in nodes:
        if node.bl_idname == "CompositorNodeGroup":
            socket = mmt_compat.socket_in(node, "Image", "RGBA")
            if socket is not None:
                return node, socket
    for node in nodes:
        if node.name == "%s_keep" % GLOW_PREFIX:
            socket = mmt_compat.socket_in(node, "Color1", "RGBA")
            if socket is None and len(node.inputs) > 1:
                socket = node.inputs[1]
            if socket is not None:
                return node, socket
    return None, None


def _glow_exit(nodes):
    for node in nodes:
        if node.name == "%s_keep" % GLOW_PREFIX:
            return mmt_compat.socket_out(node, None, None) or node.outputs[0]
    for node in nodes:
        socket = mmt_compat.socket_out(node, "Glow", None)
        if socket is None:
            socket = mmt_compat.socket_out(node, "Image", None)
        if socket is not None:
            return socket
    return None


def _link(tree, source, socket):
    if source is None or socket is None:
        return False
    for link in [item for item in tree.links if item.to_socket == socket]:
        tree.links.remove(link)
    try:
        tree.links.new(source, socket)
    except Exception as error:
        log("cannot link '%s': %s" % (socket.name, error))
        return False
    return True


def _output_sink(tree):
    for node in tree.nodes:
        if node.bl_idname in ("CompositorNodeComposite", "CompositorNodeViewer",
                              "NodeGroupOutput"):
            return node
    return None


def _unfeed_glow_emission(tree, glow):
    """Keep the beauty image out of the glow group's Emission input.

    insert_glow() leaves Emission black on purpose: the full beauty pass would
    bypass the soft-knee threshold inside MikuMikuToon_Glow and wash out skin
    and shadows.  Only an explicit glow source may drive that socket, so links
    coming from the render layer or the see-through holder are removed again.
    """
    removed = 0
    for node in glow:
        if node.bl_idname != "CompositorNodeGroup":
            continue
        emission = mmt_compat.socket_in(node, "Emission", "RGBA")
        if emission is None:
            continue
        dropped = 0
        for link in list(emission.links):
            source = link.from_node
            if source.bl_idname == "CompositorNodeRLayers" or (
                    source.bl_idname == "CompositorNodeGroup"
                    and getattr(getattr(source, "node_tree", None), "name", "") == GROUP_NAME):
                tree.links.remove(link)
                dropped += 1
        if dropped:
            removed += dropped
            if not emission.is_linked:
                try:
                    emission.default_value = (0.0, 0.0, 0.0, 1.0)
                except Exception:
                    pass
    return removed


def tidy_output(tree, holder):
    if tree is None or holder is None:
        return 0
    output = mmt_compat.socket_out(holder, "Image", kind=None)
    if output is not None and _output_sink(tree) is None:
        # Blender 5.3 exposes the compositing tree as a SceneCompositorEffect and
        # has no Composite/Viewer node to inherit: without a Group Output the
        # tree is evaluated but nothing is handed back, so the pass drew nothing.
        mmt_compat.find_sink(tree, True)
    glow = _glow_nodes(tree)
    entry_node, entry_socket = _glow_entry(glow)
    if output is not None and entry_socket is not None:
        # The glow chain owns the composite.  Feed it the see-through result
        # instead of bypassing it: the old order removed the glow's only input
        # and then deleted the orphaned glow nodes, so a second click of Eyes
        # left a black frame with the glow gone.
        _link(tree, output, entry_socket)
        for node in glow:
            if node is entry_node:
                continue
            socket = mmt_compat.socket_in(node, "Image", "RGBA")
            if socket is not None and not socket.is_linked:
                _link(tree, output, socket)
        # The beauty pass must stay out of the glow group's Emission input: it
        # would bypass the soft-knee threshold and wash out skin and shadows
        # (insert_glow() leaves Emission black for the same reason).
        _unfeed_glow_emission(tree, glow)
        exit_socket = _glow_exit(glow)
        for sink in tree.nodes:
            if sink.bl_idname not in ("CompositorNodeComposite", "CompositorNodeViewer",
                                      "NodeGroupOutput"):
                continue
            socket = next((item for item in sink.inputs if item.name == "Image"), None)
            if socket is None or socket.is_linked:
                continue
            _link(tree, exit_socket, socket)
    elif output is not None:
        for sink in tree.nodes:
            if sink.bl_idname not in ("CompositorNodeComposite", "CompositorNodeViewer",
                                      "NodeGroupOutput"):
                continue
            socket = next((item for item in sink.inputs if item.name == "Image"), None)
            _link(tree, output, socket)
    keep = ("CompositorNodeComposite", "CompositorNodeViewer", "CompositorNodeRLayers",
            "NodeGroupOutput")
    removed = 0
    for node in list(tree.nodes):
        if node == holder or node.bl_idname in keep:
            continue
        if (getattr(node, "name", "") or "").startswith(GLOW_PREFIX):
            continue          # never drop the glow chain
        if any(link.from_node == node or link.to_node == node for link in tree.links):
            continue
        tree.nodes.remove(node)
        removed += 1
    return removed


def feed(holder, layers):
    wanted = []
    if holder is None or layers is None:
        return wanted
    for socket_name, aov in INPUT_AOVS:
        socket = _socket(holder, socket_name)
        upstream = mmt_compat.socket_out(layers, aov, kind=None)
        if socket is not None and upstream is not None:
            wanted.append((upstream, socket))
    return wanted


def connect(context, group=None):
    scene = context.scene
    layer = context.view_layer
    from . import mmt_progress
    scope = mmt_progress.begin("Eye-through", 4)
    try:
        mmt_progress.step("writing the eye and hair masks")
        eyes, hairs = write_masks(context)
    except Exception:
        mmt_progress.end()
        raise
    mmt_progress.step("collecting the render layers")
    if not eyes:
        try:
            mmt_names.match_materials(context)
            eyes, hairs = write_masks(context)
            log("material names were stale - re-matched them for the eye-through")
        except Exception as error:
            log("re-matching the material names failed:", error)
    if not eyes:
        faces = materials_for(context, ("face_mat",))
        if not (faces and hairs):
            raise RuntimeError("no eye material recognised: select the model and press 'Match Materials' in section 3 (the eye slot must not be empty), then press Eyes again")
        log("no eye material found - continuing with fringe shadow only")

    if hasattr(layer, "use_pass_z") and PREV_PASS_Z not in scene:
        scene[PREV_PASS_Z] = layer.use_pass_z
    if hasattr(layer, "use_pass_z"):
        layer.use_pass_z = True
    eevee = getattr(layer, "eevee", None)
    if eevee is not None and hasattr(eevee, "use_pass_transparent") and PREV_TRANSPASS not in scene:
        scene[PREV_TRANSPASS] = eevee.use_pass_transparent
        eevee.use_pass_transparent = True

    tree, _api = mmt_compat.scene_tree(scene)
    for node in [item for item in tree.nodes if item.bl_idname == "CompositorNodeRLayers"]:
        for link in list(tree.links):
            if link.from_node == node or link.to_node == node:
                tree.links.remove(link)
        tree.nodes.remove(node)
    layers = mmt_compat.find_layers(tree, True)
    drop_nodes(tree)

    missing = [aov for _name, aov in INPUT_AOVS
               if mmt_compat.socket_out(layers, aov, kind=None) is None]
    if missing:
        for link in list(tree.links):
            if link.from_node == layers or link.to_node == layers:
                tree.links.remove(link)
        tree.nodes.remove(layers)
        layers = mmt_compat.find_layers(tree, True)
        missing = [aov for _name, aov in INPUT_AOVS
                   if mmt_compat.socket_out(layers, aov, kind=None) is None]
        if missing:
            log("the render layer has no AOV socket for %s" % ", ".join(missing))

    group = group or ensure_group()
    mmt_progress.step("building the see-through group")
    holder = tree.nodes.new("CompositorNodeGroup")
    holder.node_tree = group
    holder.name = HOLDER_NAME
    holder.label = "See Through"

    linked = 0
    for socket in holder.inputs:
        upstream = None
        if socket.name == SOCKET_TRANSP:
            for cand in mmt_names.TRANSPARENT_SOCKETS:
                upstream = mmt_compat.socket_out(layers, cand, kind=None)
                if upstream is not None:
                    break
        if upstream is None:
            upstream = mmt_compat.socket_out(layers, socket.name, kind=None)
        if upstream is not None:
            tree.links.new(upstream, socket)
            linked += 1
    for upstream, socket in feed(holder, layers):
        tree.links.new(upstream, socket)
        linked += 1
    for socket_name, aov in INPUT_AOVS:
        if mmt_compat.socket_out(layers, aov, kind=None) is None:
            log("the render layer has no '%s' socket - the eye mask will stay empty" % aov)
    masked = len(materials_for(context, ("eye_mat",)))
    log("eye mask: %d of %d eye material(s) marked visible" % (masked, eyes))
    if eyes and not masked:
        log("no eye material got mask 1.0 - set the 'Eye Material' slot to the eyes (not the brows)")
    apply_settings(scene, holder)

    holder.location = (-500.0, -260.0)
    scene.render.use_compositing = True
    tidy_output(tree, holder)

    try:
        if hasattr(scene, PREVIEW_PROP):
            setattr(scene, PREVIEW_PROP, True)
        else:
            scene[PREVIEW_PROP] = True
    except Exception as error:
        log("cannot switch the live preview on (%s)" % error)
    apply_live_preview(context, preview_on(scene))
    mmt_progress.step("wiring the compositor")
    mmt_progress.end()
    return linked


def disconnect(context):
    scene = context.scene
    tree = mmt_compat.existing_tree(scene)
    dropped = drop_nodes(tree)
    restore_masks(context)
    if dropped:
        rewired = rewire_plain(tree)
        if rewired:
            log("composite handed back to the render (%d link(s))" % rewired)
    if PREV_TRANSPASS in scene:
        eevee = getattr(context.view_layer, "eevee", None)
        if eevee is not None and hasattr(eevee, "use_pass_transparent"):
            eevee.use_pass_transparent = bool(scene[PREV_TRANSPASS])
        del scene[PREV_TRANSPASS]
    return dropped


def state(context):
    tree = mmt_compat.existing_tree(context.scene)
    nodes = holders(tree)
    return (bool(nodes), bpy.data.node_groups.get(GROUP_NAME) is not None,
            len(eye_materials(context)), len(hair_materials(context)), len(nodes))


_PROP_WARNED = set()


def _prop(layout, holder, name, **kwargs):
    try:
        return layout.prop(holder, name, **kwargs)
    except Exception as error:
        key = "%s:%s" % (getattr(holder, "name", ""), name)
        if key not in _PROP_WARNED:
            _PROP_WARNED.add(key)
            log("panel control '%s' is missing on %s - the registration is gone (%s)"
                % (name, type(holder).__name__, error))
        return None


def draw_section(layout, context, flat=False):
    box = layout if flat else layout.box()
    if not flat:
        box.label(text="4. \u773c\u900f (see through the fringe, optional)", icon='HIDE_OFF')
    on, _group, eyes, hairs, nodes = state(context)
    row = box.row(align=True)
    row.scale_y = 1.2
    row.operator("mikumikutoon.see_through", text="\u773c\u900f", icon="HIDE_OFF")
    row.operator("mikumikutoon.see_through_off", text="Turn Off", icon='TRASH')
    if on:
        row = box.row(align=True)
        _prop(row, context.scene, STRENGTH_PROP, text="See Through (0 = off, 1 = fully visible)")
        row = box.row(align=True)
        _prop(row, context.scene, FRINGE_PROP, text="Fringe Shadow")
        row = box.row(align=True)
        _prop(row, context.scene, SOFT_PROP, text="Softness (blur around the eyes, 0 = sharp)")
        row = box.row(align=True)
        _prop(row, context.scene, XOFFSET_PROP, text="X Offset")
        _prop(row, context.scene, YOFFSET_PROP, text="Y Offset")
        row = box.row(align=True)
        _prop(row, context.scene, TINT_PROP, text="Hair Shadow")
        _prop(box.row(align=True), context.scene, PREVIEW_PROP,
              text="Live Preview (show it in the 3D view)")
        if eyes == 0:
            box.row(align=True).label(text="no eye material recognised yet - press Eyes again",
                                      icon="INFO")
        elif hairs == 0:
            box.row(align=True).label(text="no hair material recognised: the fringe shadow will be empty",
                                      icon="INFO")
        else:
            box.row(align=True).label(text="%d eye materials, %d hair materials" % (eyes, hairs),
                                      icon="CHECKMARK")
        row = box.row(align=True)
        _prop(row, context.scene, FORCE_PROP,
              text="Force opaque eyes (switch this on if the eye-through does nothing)")
        row = box.row(align=True)
        row.operator("mikumikutoon.see_through", text="Re-apply Eyes", icon="FILE_REFRESH")
        box.row(align=True).label(
            text="some packs keep the eye materials blended; EEVEE writes no mask for those, so the effect looks dead - this option fixes that",
            icon="INFO")
        _names_section(box, context)
    else:
        box.row(align=True).label(
            text="the eyes and brows can show through the fringe, with a shadow band",
            icon="INFO")


def _names_section(box, context):
    store = mmt_names.props(context)
    if store is None:
        return
    opened = bool(getattr(context.scene, "mmt_material_slots_open", False))
    row = box.row(align=True)
    _prop(row, context.scene, "mmt_material_slots_open",
          text="Material Names (fix them here if the detection is wrong)",
          icon="TRIA_DOWN" if opened else "TRIA_RIGHT", emboss=False)
    row.operator("mikumikutoon.material_match", text="", icon="FILE_REFRESH")
    if not opened:
        return
    for key in mmt_names.SLOT_ORDER:
        row = box.row(align=True)
        _prop(row, store, key, text=mmt_names.SLOT_LABELS.get(key, key))


class MIKUMIKUTOON_OT_see_through(bpy.types.Operator):
    bl_idname = "mikumikutoon.see_through"
    bl_label = "Eyes (see through the fringe)"
    bl_description = ("make the eyes and brows show through the hair: writes the three masks, "
                      "builds the compositor group and wires it in")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(mmt_names.target_meshes(context))

    def execute(self, context):
        group = ensure_group()
        try:
            mmt_compat.ensure_effects(context.scene)
        except Exception as error:
            log("compositor effect sync skipped:", error)
        try:
            linked = connect(context, group)
        except Exception as error:
            log("failed to wire the see-through: %s" % error)
            self.report({"ERROR"}, "failed to wire the see-through: %s" % error)
            return {"CANCELLED"}
        eyes, hairs = len(eye_materials(context)), len(hair_materials(context))
        engine = str(getattr(context.scene.render, "engine", "") or "")
        if eyes == 0:
            message = ("eyes are wired, but no eye material was recognised - fix the names below "
                       "and press Eyes again")
            self.report({"WARNING"}, message)
        elif not engine.upper().startswith("BLENDER_EEVEE"):
            message = ("eyes linked (%d inputs): %d eye materials, %d hair materials - %s keeps the "
                       "hair opaque and has no layered alpha, so the render will look unchanged; "
                       "switch the engine to EEVEE for the eye-through" % (
                           linked, eyes, hairs, engine or "this engine"))
            log(message)
            self.report({"WARNING"}, message)
        else:
            message = "eyes linked (%d inputs): %d eye materials, %d hair materials" % (
                linked, eyes, hairs)
            self.report({"INFO"}, message)
        return {"FINISHED"}


class MIKUMIKUTOON_OT_see_through_off(bpy.types.Operator):
    bl_idname = "mikumikutoon.see_through_off"
    bl_label = "Turn Off Eyes"
    bl_description = "remove the see-through nodes and restore the hair and the view layer"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return True

    def execute(self, context):
        dropped = disconnect(context)
        self.report({"INFO"}, "eyes turned off (%d nodes removed)" % dropped)
        return {"FINISHED"}


CLASSES = (MIKUMIKUTOON_OT_see_through, MIKUMIKUTOON_OT_see_through_off)



def draw_controls(layout, context):
    engine = str(getattr(context.scene.render, "engine", "") or "")
    if not engine.upper().startswith("BLENDER_EEVEE"):
        row = layout.row()
        row.alert = True
        row.label(text="Eye-through needs EEVEE - %s hides the eyes" % (engine or "this engine"),
                  icon="INFO")
    draw_section(layout, context, flat=True)


def dither_changed(self, context):
    """re-write the eye masks so the opaque-eye switch takes effect at once"""
    scene = getattr(context, "scene", None) if context is not None else None
    if scene is None:
        return
    if not scene.get("mmt_see_mats"):
        return
    try:
        write_masks(context)
    except Exception as error:
        print("[MikuMikuToon] eye mask refresh failed: %s" % error)
