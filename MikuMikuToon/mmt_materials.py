from array import array

import bpy
from mathutils import Vector

from . import mmt_cycles as cycles
from . import mmt_edge
from . import mmt_shading as shading
from . import mmt_util as util
from . import mmt_progress as _progress
from . import mmt_layout


EYE_SHADOW_HINTS = ("目影", "眼睛", "眼影", "アイシャドウ", "eye_shadow",
                    "eye shadow", "eyes_shadow", "eyeshadow")


def find_group_node(mat):
    tree = mat.node_tree if mat.use_nodes else None
    if tree is None:
        return None
    names = {shading.SHADING_GROUP, cycles.GROUP_NAME}
    for node in tree.nodes:
        if node.bl_idname == "ShaderNodeGroup" and node.node_tree is not None \
                and node.node_tree.name in names:
            return node
    return None


def material_output(tree):
    node = next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL"
                 and n.is_active_output), None)
    if node is None:
        node = next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if node is None:
        node = tree.nodes.new("ShaderNodeOutputMaterial")
        node.location = (1700, 0)
    return node


def auto_exposure(scene, trigger=None, stop=None, step=None, floor=None,
                  rounds=None):
    from . import mmt_glow
    trigger = mmt_glow.EXPOSURE_TRIGGER if trigger is None else trigger
    stop = mmt_glow.EXPOSURE_STOP if stop is None else stop
    step = mmt_glow.EXPOSURE_STEP if step is None else step
    floor = mmt_glow.EXPOSURE_FLOOR if floor is None else floor
    rounds = mmt_glow.EXPOSURE_ROUNDS if rounds is None else rounds
    sockets = []
    for mat in bpy.data.materials:
        node = find_group_node(mat)
        if node is None:
            continue
        socket = node.inputs.get("Brightness")
        if socket is not None and not socket.links:
            sockets.append(socket)
    if not sockets:
        return None, "no toon group to adjust (run toon shading first)"
    current = float(sockets[0].default_value)

    targets = set()
    for mat in bpy.data.materials:
        if find_group_node(mat) is None:
            continue
        for obj in bpy.data.objects:
            if obj.type != "MESH":
                continue
            if any(slot.material is mat for slot in obj.material_slots):
                targets.add(obj)
    ordered = sorted(targets, key=lambda o: o.name)
    res, probes = mmt_glow.EXPOSURE_MEASURE_RES, mmt_glow.EXPOSURE_MEASURE_SAMPLES


    stamp = None
    try:
        lights = sorted((round(light.energy, 4), tuple(round(v, 4) for v in light.rotation_euler))
                        for light in bpy.data.lights)
        camera = getattr(getattr(scene, "camera", None), "name", "")
        stamp = "%.3f|%s|%s|%d" % (current, camera, lights, len(ordered))
        cached = scene.get("mmt_exposure_stamp")
        if cached is not None and str(cached).startswith(stamp + "|"):
            blown = float(str(cached).rsplit("|", 1)[-1])
            why = "reused the measurement from this session"
        else:
            blown = None
            why = ""
    except Exception:
        blown, why = None, ""
    if blown is None:
        from . import mmt_progress
        scope = mmt_progress.begin("Auto exposure", 3)
        try:
            mmt_progress.step("probing the blown highlights")
            blown, why = mmt_glow.measure_blown(scene, objects=ordered, resolution=res, samples=probes)
            mmt_progress.step("reading the exposure")
        finally:
            mmt_progress.end()
    if stamp is not None and blown is not None:
        try:
            scene["mmt_exposure_stamp"] = "%s|%.6f" % (stamp, blown)
        except Exception:
            pass
    if blown is None:
        return current, "exposure not measured (%s); keeping brightness %.2f" % (why, current)
    if blown <= trigger:
        return current, "clipped %.1f%% (limit %.0f%%); brightness left alone" % (blown * 100,
                                                             trigger * 100)
    start = current


    for _ in range(max(1, min(2, int(rounds)))):
        if blown is None or blown <= stop or current <= floor + 1e-6:
            break
        ratio = max(0.05, min(1.0, blown / max(stop, 1e-4)))
        guess = round(current * (1.0 / (ratio ** 0.5)), 3)
        guess = max(floor, min(current - step, guess))
        current = guess
        for socket in sockets:
            socket.default_value = current
        blown, why = mmt_glow.measure_blown(scene, objects=ordered, resolution=res, samples=probes)
    print("[MikuMikuToon] auto exposure: brightness %.2f -> %.2f (clipped %s)"
          % (start, current, "%.1f%%" % (blown * 100) if blown is not None else "not measured"))
    return current, "clipped %.1f%% -> brightness %.2f -> %.2f (%s)" % (
        blown * 100 if blown is not None else -1.0, start, current,
        ("brought under %.0f%%" % (stop * 100)) if (blown is not None and blown <= stop)
        else "hit the floor %.2f" % floor)


HAIR_HINTS = (
    "头发", "頭髮", "前发", "前髪", "前髮", "前鬓", "前鬢",
    "后发", "后髪", "後髪", "後发", "後髮", "后鬓", "後鬢",
    "侧发", "侧髪", "側髪", "側髮", "横发", "横髪", "橫髮",
    "刘海", "劉海", "鬓角", "鬢角", "鬓", "鬢", "发丝", "髮絲",
    "髪", "髮", "发", "hair", "bang", "fringe", "kami", "かみ",
)


HAIR_SPHERE_STRENGTH = 1.0
HAIR_SHEEN_SHAPED = False

EYE_HINTS = (
    "目", "瞳", "眼", "眸", "ひとみ", "eye", "iris", "pupil",
    "eyeball", "sclera", "highlight", "ハイライト",
)


def _is_eye(mat_or_name):
    text = str(mat_or_name.name) if hasattr(mat_or_name, "name") else str(mat_or_name)
    lowered = text.lower()
    if "神之眼" in text or "vision" in lowered:
        return False
    if hasattr(mat_or_name, "name"):
        from . import mmt_names
        if mmt_names.is_eye_material(mat_or_name, allow_texture=True, include_layers=True) \
                or mmt_names.is_sclera_material(mat_or_name, allow_texture=True):
            return True
    return any(hint in lowered or hint in text for hint in EYE_HINTS)


def _flatten_eye(mat, node):
    if not _is_eye(mat):
        return
    from . import mmt_names
    is_sclera = mmt_names.is_sclera_material(mat, allow_texture=True)
    is_hl = shading._is_eye_highlight_material(mat)
    if is_hl:
        contrast, brightness = 0.0, 1.10
    elif is_sclera:
        contrast, brightness = 0.0, 1.03
    else:
        contrast, brightness = 0.10, 1.05
    for socket_name, value in (("Contrast", contrast), ("Brightness", brightness),
                               ("Specular Strength", 0.0),
                               ("Sphere Strength", 0.0)):
        socket = node.inputs.get(socket_name)
        if socket is None:
            continue
        try:
            socket.default_value = float(value)
        except Exception:
            pass


def _unlit_eye(mat, node):
    tree = mat.node_tree
    output = material_output(tree)
    if output is None:
        return
    base = tree.nodes.get(util.BASE_TEX)
    if base is None or base.image is None:
        return
    emission = tree.nodes.get("mmt_eye_emit")
    if emission is None:
        emission = tree.nodes.new("ShaderNodeEmission")
        emission.name = "mmt_eye_emit"
        emission.label = "eye (unlit)"
        emission.location = (620, -140)
    clear = tree.nodes.get("mmt_eye_clear")
    if clear is None:
        clear = tree.nodes.new("ShaderNodeBsdfTransparent")
        clear.name = "mmt_eye_clear"
        clear.location = (620, -320)
    mix = tree.nodes.get("mmt_eye_mix")
    if mix is None:
        mix = tree.nodes.new("ShaderNodeMixShader")
        mix.name = "mmt_eye_mix"
        mix.location = (820, -180)
    for link in list(tree.links):
        if link.to_node in (emission, clear, mix) or (link.to_node == output
                                                     and link.from_node == mix):
            tree.links.remove(link)
    tree.links.new(base.outputs["Color"], emission.inputs["Color"])
    tree.links.new(base.outputs["Alpha"], mix.inputs["Fac"])
    tree.links.new(clear.outputs["BSDF"], mix.inputs[1])
    tree.links.new(emission.outputs["Emission"], mix.inputs[2])
    tree.links.new(mix.outputs["Shader"], output.inputs["Surface"])


HAIR_SKIP_HINTS = ("饰", "飾", "宝石", "宝飾", "宝饰", "鑽", "钻", "水钻", "gem", "jewel",
                   "ornament", "accessory", "かざり", "飾り",
                   "发饰", "髮飾", "发带", "髮帶", "发夹", "髮夾", "发卡", "髮卡",
                   "发光", "發光", "眉", "睫")


def _is_hair(mat_or_name):
    if hasattr(mat_or_name, "name"):
        from . import mmt_names
        if mmt_names.is_hair_material(mat_or_name, allow_texture=True, allow_weak_name=False):
            return True
        text = str(mat_or_name.name)
    else:
        text = str(mat_or_name)
    lowered = text.lower()
    if any(hint in lowered or hint in text for hint in HAIR_SKIP_HINTS):
        return False
    return any(hint in lowered or hint in text for hint in HAIR_HINTS)


def _sphere_strength(data, values, fallback, name=""):
    mode = int(getattr(data, "sphere_texture_type", 0))
    if mode == 2:
        return HAIR_SPHERE_STRENGTH if _is_hair(name) else 1.0
    if mode == 3:


        return 0.0
    return float(values.get("Sphere Strength", fallback))


def missing_images(context):
    """images the toon materials still point at but that have no pixels loaded"""
    found = []
    seen = set()
    for material in bpy.data.materials:
        if not material.use_nodes or not material.node_tree:
            continue
        for node in material.node_tree.nodes:
            if node.type != "TEX_IMAGE":
                continue
            image = node.image
            if image is None or image.name in seen:
                continue
            if image.source not in {"FILE", "SEQUENCE", "MOVIE"}:
                continue
            if image.has_data or tuple(image.size) != (0, 0):
                continue
            seen.add(image.name)
            found.append(image)
    return found


def apply_preset(mat, preset_index=0, sphere_strength=1.0, report=None,
                 issues=None):

    if mat.name.startswith("mmd_edge"):
        return False
    if not util.is_toonable(mat) or not mat.use_nodes or mat.node_tree is None:
        return False
    data = util.info(mat)
    tree = mat.node_tree
    _name, values = shading.preset_values(preset_index)
    values = dict(values)


    textures = util.texture_nodes(mat, report=report)
    base = textures["base"]
    if base is None and issues is not None \
            and util.norm(getattr(data, "texture_rel_path", "")):


        issues.append(mat.name)
    diffuse = tuple(float(value) for value in
                    (getattr(data, "diffuse_color", ()) or ()))[:3]
    base_socket = util.base_tint(
        mat, base.outputs["Color"] if base is not None else None, diffuse)
    if base_socket is not None:
        base_socket = util.sphere_stage(
            mat, base_socket,
            _sphere_strength(data, values, sphere_strength, mat),
            shape=bool(HAIR_SHEEN_SHAPED and _is_hair(mat)
                       and int(getattr(data, "sphere_texture_type", 0)) == 2),
            light=bool(_is_hair(mat)))

    node = find_group_node(mat)
    if node is None:
        node = tree.nodes.new("ShaderNodeGroup")
        node.name = "mmt_shading"
        node.label = "MikuMikuToon Toon"
        node.location = (400, 200)
        node.node_tree = cycles.pick_group(bpy.context.scene)
    else:


        fresh = cycles.pick_group(bpy.context.scene)
        if node.node_tree is not fresh:
            node.node_tree = fresh
    shading.apply_preset(node, values)
    _flatten_eye(mat, node)


    socket = node.inputs.get("Base Color")
    if socket is not None:
        if base_socket is not None:
            for link in list(socket.links):
                tree.links.remove(link)
            tree.links.new(base_socket, socket)
        elif len(diffuse) >= 3:


            for link in list(socket.links):
                tree.links.remove(link)
            socket.default_value = (diffuse[0], diffuse[1], diffuse[2], 1.0)


    util.subtex_specular(mat, node.inputs.get("Specular Color"), sphere_strength,
                         report)

    # Wire Lightmap R / Principled Metallic into Surface PBR for non-MMD models
    sig_kind, sig_val = util.detect_pbr_signal(mat)
    pbr_sock = node.inputs.get(shading.SURFACE_PBR_SOCKET)
    if pbr_sock is not None and sig_kind is not None:
        base_pbr = shading.material_surface_pbr(mat)
        # Skip eye/face/skin (where material_surface_pbr == 0.0 AND eye/face/skin name/slot)
        lowered_m = (mat.name or "").lower()
        is_skin_face_eye = (
            _is_eye(mat)
            or any((h in lowered_m) if h.isascii() else (h in mat.name)
                   for h in shading.FACE_SHADOW_HINTS + shading.SKIN_SHADOW_HINTS)
        )
        if not is_skin_face_eye:
            if sig_kind in ("LIGHTMAP_R", "METALLIC_TEX") and sig_val is not None:
                pbr_tex = util.tex_node(tree, "mmt_pbr_tex", "MikuMikuToon PBR Mask", (-1100, -320))
                pbr_tex.image = sig_val
                try:
                    pbr_tex.image.colorspace_settings.name = "Non-Color"
                except Exception:
                    pass
                uv = util.uv_node(tree)
                if not pbr_tex.inputs["Vector"].is_linked and "Base UV" in uv.outputs:
                    tree.links.new(uv.outputs["Base UV"], pbr_tex.inputs["Vector"])
                for lk in list(pbr_sock.links):
                    tree.links.remove(lk)
                if sig_kind == "LIGHTMAP_R":
                    sep = tree.nodes.get("mmt_pbr_sep")
                    if sep is None:
                        try:
                            sep = tree.nodes.new("ShaderNodeSeparateColor")
                        except Exception:
                            sep = tree.nodes.new("ShaderNodeSeparateRGB")
                        sep.name = "mmt_pbr_sep"
                        sep.label = "PBR R Channel"
                        sep.location = (-820, -320)
                    for lk in list(sep.inputs[0].links):
                        tree.links.remove(lk)
                    tree.links.new(pbr_tex.outputs["Color"], sep.inputs[0])
                    out_r = sep.outputs.get("Red") or sep.outputs[0]
                    tree.links.new(out_r, pbr_sock)
                else:
                    tree.links.new(pbr_tex.outputs["Color"], pbr_sock)
            elif sig_kind == "SCALAR" and not pbr_sock.is_linked:
                pbr_sock.default_value = max(float(sig_val), float(base_pbr))

    _wire_alpha(mat, node)
    _wire_output(tree, node)
    _set_blend_from_mmd(mat, data)
    if report is not None:
        report.append("toon shaded: %s" % mat.name)
    return True


def _wire_alpha(mat, node):
    tree = mat.node_tree
    data = util.info(mat)
    alpha = node.inputs.get("Alpha")
    base_alpha = node.inputs.get("Base Alpha")
    for socket in (alpha, base_alpha):
        if socket is None:
            continue
        for link in list(socket.links):
            tree.links.remove(link)
    if alpha is not None:
        alpha.default_value = float(getattr(data, "alpha", 1.0))
    base = tree.nodes.get(util.BASE_TEX)
    use_alpha = getattr(data, "is_mmd", True) or getattr(data, "use_base_alpha", True)
    if base_alpha is not None:
        if use_alpha and base is not None and base.image is not None \
                and base.image.depth in {32, 64}:
            for link in list(base_alpha.links):
                tree.links.remove(link)
            tree.links.new(base.outputs["Alpha"], base_alpha)
        else:
            base_alpha.default_value = 1.0


def _wire_output(tree, node):
    output = material_output(tree)
    socket = output.inputs.get("Surface")
    if socket is None:
        return
    for link in list(socket.links):
        tree.links.remove(link)
    tree.links.new(node.outputs["Shading"], socket)
    mmt_layout.arrange_material(tree)


def base_has_alpha(mat):
    if mat.node_tree is None:
        return False
    base = mat.node_tree.nodes.get(util.BASE_TEX)
    if base is None:
        base = next((n for n in mat.node_tree.nodes
                     if n.type == "TEX_IMAGE" and n.image is not None), None)
    return (base is not None and base.image is not None
            and base.image.depth in {32, 64})


def _set_blend_from_mmd(mat, data):
    alpha = float(getattr(data, "alpha", 1.0))
    use_alpha = getattr(data, "is_mmd", True) or getattr(data, "use_base_alpha", True)
    try:
        if alpha < 1.0 or (use_alpha and base_has_alpha(mat)):
            mat.blend_method = "BLEND"
            mat.show_transparent_back = False
        else:
            mat.blend_method = "HASHED"
            mat.show_transparent_back = True
        mat.use_backface_culling = not bool(getattr(data, "is_double_sided", 1))
    except Exception:

        pass


def restore(mat):
    if mat is None or mat.node_tree is None:
        return False
    tree = mat.node_tree
    for node in list(tree.nodes):
        if node.bl_idname == "ShaderNodeGroup" and node.node_tree is not None \
                and node.node_tree.name == shading.SHADING_GROUP:
            tree.nodes.remove(node)
    stage = tree.nodes.get("mmt_sphere_stage")
    if stage is not None:
        tree.nodes.remove(stage)

    principled = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if principled is None:
        principled = tree.nodes.new("ShaderNodeBsdfPrincipled")
        principled.location = (600, 900)
    base = tree.nodes.get(util.BASE_TEX)
    if base is None:
        base = next((n for n in tree.nodes
                     if n.type == "TEX_IMAGE" and n.image is not None), None)
    if base is not None:
        for link in list(principled.inputs["Base Color"].links):
            tree.links.remove(link)
        tree.links.new(base.outputs["Color"], principled.inputs["Base Color"])
        if "Alpha" in principled.inputs and base.image is not None \
                and base.image.depth in {32, 64}:
            for link in list(principled.inputs["Alpha"].links):
                tree.links.remove(link)
            tree.links.new(base.outputs["Alpha"], principled.inputs["Alpha"])
    output = material_output(tree)
    for link in list(output.inputs["Surface"].links):
        tree.links.remove(link)
    tree.links.new(principled.outputs["BSDF"], output.inputs["Surface"])
    return True


def _hit(text, hints):
    low = (text or "").lower()
    return any(hint in low for hint in hints)


def set_eye_shadow(mat):
    if mat is None:
        return False
    if not mat.use_nodes:
        mat.use_nodes = True
    tree = mat.node_tree
    # Keep the base texture: its alpha is the shadow's silhouette.  Dropping it
    # turned the whole material into one translucent rectangle over the eye.
    image = None
    for node in list(tree.nodes):
        if node.bl_idname == "ShaderNodeTexImage" and node.image is not None:
            image = node
            break
    keep = image.name if image is not None else ""
    for node in list(tree.nodes):
        # Compare by name: bpy structs hand out fresh wrappers, so `is` never
        # matches and the texture we want to keep got deleted as well.
        if not keep or node.name != keep:
            tree.nodes.remove(node)
    principled = tree.nodes.new("ShaderNodeBsdfPrincipled")
    principled.location = (-300, 0)
    principled.inputs["Base Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    if "Alpha" in principled.inputs:
        principled.inputs["Alpha"].default_value = 0.5
        if image is not None:
            image.location = (-700, 0)
            # Math keeps the shape: Alpha is a float socket, so the usual
            # "colour through a Math node turns grey" trap does not apply.
            half = tree.nodes.new("ShaderNodeMath")
            half.operation = "MULTIPLY"
            half.name = "mmt_eye_shadow_alpha"
            half.location = (-460, -120)
            half.inputs[1].default_value = 0.5
            alpha_out = None
            for socket in image.outputs:
                if socket.name == "Alpha":
                    alpha_out = socket
                    break
            if alpha_out is not None:
                tree.links.new(alpha_out, half.inputs[0])
                tree.links.new(half.outputs[0], principled.inputs["Alpha"])
            else:
                # No alpha channel on this image: fall back to a flat 0.5.
                tree.nodes.remove(half)
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    output.location = (0, 0)
    tree.links.new(principled.outputs["BSDF"], output.inputs["Surface"])
    try:
        mat.blend_method = "BLEND"
    except Exception:

        pass
    return True


def is_eye_shadow(mat):
    if mat is None:
        return False
    return _hit(mat.name, EYE_SHADOW_HINTS)


NO_EDGE_NAME_HINTS = (
    "瞳", "目", "眉", "睫", "白目", "白眼", "眼白", "眼球", "瞳孔",
    "iris", "pupil", "eyebrow", "eyelash", "sclera",
)


def _edge_flag_map(obj):
    flags = []
    for slot in obj.material_slots:
        if slot.material is None:
            flags.append(True)
            continue
        name = slot.material.name or ""
        if _hit(name, NO_EDGE_NAME_HINTS):
            flags.append(False)
            continue
        data = util.mmd(slot.material)
        flags.append(bool(getattr(data, "enabled_toon_edge", True))
                     if data is not None else True)
    return flags


def _zero_edge_weight(mesh, victims):
    """Zero the GN hull width over these vertices (see mmt_edge.ADAPTIVE_WEIGHT)."""
    attributes = getattr(mesh, "attributes", None)
    name = mmt_edge.ADAPTIVE_WEIGHT_ATTR
    attr = attributes.get(name) if attributes is not None else None
    if attr is None or attr.data_type != "FLOAT" or attr.domain != "POINT":
        return 0
    count = len(mesh.vertices)
    try:
        values = array("f", bytes(4 * count))
        attr.data.foreach_get("value", values)
    except Exception:
        return 0
    for index in victims:
        values[index] = 0.0
    try:
        attr.data.foreach_set("value", values)
    except Exception:
        return 0
    return len(victims)


def _edge_base_slots(obj, modifier):
    slots = getattr(getattr(obj, "data", None), "materials", None)
    if not slots:
        return 0
    total = len(slots)
    try:
        base = int(obj.get(mmt_edge.SLOT_KEY, 0))
    except (TypeError, ValueError):
        base = 0
    if 0 < base < total:
        return base
    if modifier is not None and getattr(modifier, "type", "") == "SOLIDIFY":
        try:
            offset = int(getattr(modifier, "material_offset", 0) or 0)
        except (TypeError, ValueError):
            offset = 0
        if 0 < offset < total:
            return offset
    return 0


def _hide_disabled_slots(obj, modifier, flags=None):
    """Point every disabled hull slot at ``mmd_edge.__hidden__``.

    Zeroing the vertex weight alone leaves Solidify generating a coplanar
    0-thickness flipped-normal copy that still carries an opaque
    ``mmd_edge.*`` material; on inner linings and overlay layers those flipped
    faces point toward the camera and cover the clothes.
    """
    mesh = getattr(obj, "data", None)
    slots = getattr(mesh, "materials", None)
    base = _edge_base_slots(obj, modifier)
    if not slots or base <= 0:
        return 0
    hidden = mmt_edge.hidden_edge_material()
    changed = 0
    limit = min(base, len(slots) - base)
    for index in range(limit):
        if flags is not None and index < len(flags) and flags[index]:
            continue
        target = base + index
        current = slots[target]
        if current is hidden:
            continue
        if current is not None and not str(getattr(current, "name", "") or "").startswith(mmt_edge.EDGE_PREFIX):
            continue
        slots[target] = hidden
        changed += 1
    return changed


def drop_disabled_edges(objects=()):
    dropped = 0
    try:
        import numpy as np
    except Exception:
        np = None
    for obj in (objects or list(bpy.data.objects)):
        if getattr(obj, "type", "") != "MESH" or obj.data is None:
            continue
        modifier = obj.modifiers.get("mmd_edge_preview")
        if modifier is None or modifier.type not in ("SOLIDIFY", "NODES"):
            continue
        mesh = obj.data
        group = obj.vertex_groups.get("mmd_edge_preview")
        attributes = getattr(mesh, "attributes", None)
        if group is None and (attributes is None
                              or attributes.get(mmt_edge.ADAPTIVE_WEIGHT_ATTR) is None):
            continue
        base_count = _edge_base_slots(obj, modifier)
        base_mats = [obj.material_slots[i].material for i in range(base_count)] if base_count > 0 else None
        if mmt_edge.thin_sheet(mesh, base_mats):
            # a zero-thickness double-sided sheet (skirt panel, glove) has no
            # inside for the liner to hide in: the hull copy sits on the front
            # face and renders the whole part as one flat colour, so its width
            # is pinned to zero for SOLIDIFY and NODES alike
            _hide_disabled_slots(obj, modifier, None)
            sheet = list(range(len(mesh.vertices)))
            if group is not None:
                group.add(sheet, 0.0, "REPLACE")
            _zero_edge_weight(mesh, sheet)
            dropped += len(sheet)
            continue
        flags = _edge_flag_map(obj)
        if not flags or all(flags):
            continue
        _hide_disabled_slots(obj, modifier, flags)
        loops = array("i", bytes(4 * len(mesh.loops)))
        mesh.loops.foreach_get("vertex_index", loops)
        totals = array("i", bytes(4 * len(mesh.polygons)))
        mesh.polygons.foreach_get("loop_total", totals)
        materials = array("i", bytes(4 * len(mesh.polygons)))
        mesh.polygons.foreach_get("material_index", materials)
        count = len(mesh.vertices)

        if np is not None:
            loop_index = np.frombuffer(loops, dtype=np.int32)
            loop_total = np.frombuffer(totals, dtype=np.int32)
            poly_material = np.frombuffer(materials, dtype=np.int32)
            flag_array = np.ones(max(len(flags), 1), dtype=bool)
            flag_array[:len(flags)] = flags
            wanted = flag_array[np.clip(poly_material, 0, len(flag_array) - 1)]
            loop_wanted = np.repeat(wanted, loop_total)
            state = np.zeros(count, dtype=np.uint8)
            state[loop_index[loop_wanted]] = 2
            rest_index = loop_index[~loop_wanted]
            state[rest_index] = np.maximum(state[rest_index], 1)
            victims = np.nonzero(state == 1)[0]
            if victims.size == 0:
                continue
            if group is not None:
                group.add([int(i) for i in victims], 0.0, "REPLACE")
            _zero_edge_weight(mesh, victims)
            dropped += int(victims.size)
            continue


        state = bytearray(count)
        cursor = 0
        for poly in range(len(materials)):
            index = materials[poly]
            want = flags[index] if 0 <= index < len(flags) else True
            for slot in range(cursor, cursor + totals[poly]):
                vertex = loops[slot]
                if want:
                    state[vertex] = 2
                elif not state[vertex]:
                    state[vertex] = 1
            cursor += totals[poly]
        victims = [vertex for vertex, value in enumerate(state) if value == 1]
        if not victims:
            continue
        if group is not None:
            group.add(victims, 0.0, "REPLACE")
        _zero_edge_weight(mesh, victims)
        dropped += len(victims)

    return dropped

def _edge_objects(materials, objects=()):
    wanted = {mat.name for mat in materials if mat is not None}
    found = []
    for obj in (objects or list(bpy.data.objects)):
        if getattr(obj, "type", "") != "MESH":
            continue
        modifier = obj.modifiers.get("mmd_edge_preview")
        if modifier is None or modifier.type not in ("SOLIDIFY", "NODES"):
            continue
        if not wanted:
            found.append(obj)
            continue

        if any(slot.material is not None and slot.material.name in wanted
               for slot in obj.material_slots):
            found.append(obj)
    return found


def apply_edge_preview(materials, thickness=0.08, colour=None, objects=()):
    touched = 0
    for mat in materials:


        data = util.mmd(mat)
        if data is None:
            continue
        own = tuple(float(x) for x in getattr(data, "edge_color", (0.0, 0.0, 0.0)))[:3]
        use = own if colour is None else tuple(colour)[:3]


        write = use if colour is None else tuple(
            min(1.0, max(0.0, value)) ** 2.2 for value in use)


        candidates = []
        stamped = mat.get("mmt_edge_mat")
        if isinstance(stamped, str) and stamped:
            candidates.append(stamped)
        candidates.append(mmt_edge.EDGE_PREFIX + mat.name)
        for name in candidates:
            if name == mmt_edge.HIDDEN_EDGE:
                continue
            edge = bpy.data.materials.get(name)
            if edge is None or not edge.use_nodes or edge.node_tree is None:
                continue

            mmt_edge.colourise(edge, use, write)
            touched += 1
    thickness = max(0.001, float(thickness))
    targets = _edge_objects(materials, objects)
    for obj in targets:
        _progress.step(getattr(obj, "name", ""))
        # a NODES hull keeps its width on the group input, not on .thickness
        mmt_edge.set_thickness(obj, thickness)
        touched += 1

    drop_disabled_edges(targets)
    print("[MikuMikuToon] outline: applied to %d places (%d objects), width %.3f (MMD default 0.08) | colour %s"
          % (touched, len(targets), thickness,
             "uniform %s" % (tuple(round(float(v), 3) for v in colour),)
             if colour is not None else "the model's own"))
    return touched


def drop_other_nodes(mat):
    if not mat.use_nodes or mat.node_tree is None:
        return 0
    tree = mat.node_tree
    if tree.nodes.get("mmt_shading") is None:
        return 0


    base = tree.nodes.get(util.BASE_TEX)
    if base is None or base.image is None:
        rel = getattr(util.info(mat), "texture_rel_path", "")
        if util.norm(rel):
            return 0


        if any(node.type == "TEX_IMAGE" and node.image is not None
               and not node.name.startswith("mmt_") for node in tree.nodes):
            return 0
    removed = 0
    for node in list(tree.nodes):
        if node.name.startswith("mmt_"):
            continue
        if node.bl_idname == "ShaderNodeOutputMaterial":
            continue
        if node.bl_idname == "ShaderNodeOutputAOV":
            # the glow / see-through passes are written by AOV nodes; dropping
            # them here kills the glow source on every material but one
            continue
        tree.nodes.remove(node)
        removed += 1
    return removed

