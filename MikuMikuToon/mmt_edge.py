import bpy

from . import mmt_compat, mmt_util
from . import mmt_progress as _progress


EDGE_PREFIX = "mmd_edge."


# one shared, fully transparent material for every hull that must stay invisible
# (eyes / tongue / teeth and the thin-sheet liner).  Never cached by colour: one
# eye material must not repaint the hull of everything that shares its colour.
HIDDEN_EDGE = EDGE_PREFIX + "__hidden__"

_hidden_edge = None
SHELL_HIDE = "mmd_shell_hidden"
EDGE_MODIFIER = "mmd_edge_preview"
EDGE_VERTEX_GROUP = "mmd_edge_preview"


SLOT_KEY = "mmt_edge_slots"


EDGE_COLOUR = (0.02, 0.02, 0.03, 1.0)


EDGE_THICKNESS = 0.08


EDGE_VERTEX_SCALE = 0.02


EDGE_SCALE_VERTEX_GROUP = "mmd_edge_scale"


_BATCH = 4096


# 4.3.1: the flags below are per *material*, and one MMD character mesh carries
# the closed body and every decal in the same object.  A decal (chest lace,
# shoulder feather, hair card) is a zero-thickness sheet: pushing a 1.6 mm hull
# along its normal lands the copy on its own front face and the opaque emission
# paints over the texture.  These three numbers turn that into a skip.
OPEN_EDGE_RATIO = 0.25
TRANSPARENT_ALPHA = 0.99
ZERO_WEIGHT = 1e-4

# 4.3.2: open-edge ratio no longer hides a slot (hair cards, feathers, collars,
# cuffs, gloves and skirt hems are all double-sided sheets that MUST carry an
# outline).  OPEN_EDGE_RATIO / slot_open_ratio() stay as diagnostics only.
#
# A double-sided sheet is still thinner than a body: two opposite 1.6 mm walls
# 1.2 mm apart cannot interpenetrate on a thin card.  The factor multiplies the
# per-vertex hull weight, i.e.
#     shell = EDGE_THICKNESS * EDGE_VERTEX_SCALE * THIN_SHEET_SCALE
#           = 0.08 * 0.02 * 0.75 = 1.2 mm
THIN_SHEET_SCALE = 0.75

# Face slots carry a gentler, thinner outline so chin/jaw lines stay refined in
# close-ups without affecting body or generic-mesh outline width calibration.
FACE_EDGE_SCALE = 0.55


# a see-through material below this alpha is a decal / effect, not a body
DECAL_ALPHA = 0.95


# names that say "painted detail" whatever the alpha says
DECAL_HINTS = ("腮红", "腮紅", "頬", "颊红", "红晕", "紅暈", "目影", "眼影",
               "眉", "睫", "blush", "lash", "brow", "eyelash", "eyebrow",
               "shadow", "decal")


# the weight rules below changed shape in 4.3.2: an object that already carries
# a trusted modifier still holds the 4.3.1 group, so the object remembers which
# rule wrote it and a stale object is rebuilt instead of kept
EDGE_WEIGHT_VERSION = 2
WEIGHT_VERSION_KEY = "mmt_edge_weights"


# the hull is camera-only geometry: it may never cast a shadow nor be culled
# from the shadow pass by a stale flag (EEVEE Next keeps both on the material)
VISIBLE_HULL_FLAGS = (
    ("use_backface_culling", True),
    ("use_backface_culling_shadow", True),
    ("visible_shadow", False),
)


# ------------------------------------------------------------ adaptive outline
# T7: a Geometry Nodes hull replaces Solidify when the build can evaluate one.
# The group offsets a copy of the surface along its normal and joins it back to
# the untouched original, which is exactly the two-wall shell Solidify makes.

ADAPTIVE_GROUP = "MMT_Adaptive_Outline"


ADAPTIVE_PROP = "mmt_edge_adaptive"


# High-FPS instanced Geometry Nodes outline: joins the base mesh and flipped
# hull as two instances (zero mesh-copy / zero topology merge per frame) and
# hides zero-weight points via SetMaterial instead of DeleteGeometry (~5x faster
# than Solidify and ~8x faster than mesh-joined GN on 70k-vert animated rigs).
FAST_GROUP = "MMT_Fast_Outline"
FAST_PROP = "mmt_edge_fast"
FAST_VERSION = 1


# 5: the 4-era tree read its named attributes off hidden/wrong-type ports, so a
# saved 4 tree keeps the 50x width and the flat material colour even after the
# fix; bumping the version forces every old tree to be rewired in place.
ADAPTIVE_VERSION = 6


ADAPTIVE_WIDTH = "Outline Width"


ADAPTIVE_MIN = "Min Scale"


ADAPTIVE_MAX = "Max Scale"


ADAPTIVE_REF = "Ref Distance"


ADAPTIVE_VIEW = "View Factor"


ADAPTIVE_CAMERA = "Camera"


ADAPTIVE_SLOT = "Edge Slot"


ADAPTIVE_WEIGHT = "Edge Weight Attribute"


ADAPTIVE_WEIGHT_ATTR = "mmd_edge_weight"


ADAPTIVE_INPUTS = (
    (ADAPTIVE_WIDTH, "NodeSocketFloat", EDGE_THICKNESS),
    (ADAPTIVE_MIN, "NodeSocketFloat", 0.35),
    (ADAPTIVE_MAX, "NodeSocketFloat", 3.0),
    (ADAPTIVE_REF, "NodeSocketFloat", 4.0),
    (ADAPTIVE_VIEW, "NodeSocketFloat", 0.0),
    (ADAPTIVE_CAMERA, "NodeSocketObject", None),
    (ADAPTIVE_SLOT, "NodeSocketInt", 0),
    (ADAPTIVE_WEIGHT, "NodeSocketString", ADAPTIVE_WEIGHT_ATTR),
)


# spec T7: the adaptive distance term may never scale the shell past three times
# the base width.  This is the strength ceiling of the opt-in adaptation, not an
# absolute width ceiling: the default View Factor 0.0 holds the factor at 1.0, so
# a scene camera 11.6 m away no longer multiplies the outline by 3.
SPEC_MAX_SCALE = 3.0
SPEC_MIN_SCALE = 0.35

# Gentle distance-damped outline presets for real scenes (prevents thick
# close-ups and broken far lines without touching SPEC_* defaults or tests).
SOFT_DISTANCE_KEY = "mmt_edge_soft_dist"
SOFT_ADAPTIVE_VIEW = 0.55
SOFT_ADAPTIVE_MIN = 0.55
SOFT_ADAPTIVE_MAX = 1.65
SOFT_ADAPTIVE_REF = 3.2


# an ortho camera has no distance falloff, so a fixed world width is already
# pixel stable; its clamp is pinned to 1 and the distance term drops out
ORTHO_FIXED = 1.0


CAMERA_MODE_KEY = "mmt_camera_mode"


# deprecated: the view-angle term wanted 1 / N.V at the silhouette (4x the spec
# cap) and is no longer wired; the socket stays so old files keep their layout
VIEW_FLOOR = 0.25


def _festivity_edge_role(material):
    if material is None:
        return "BODY"
    name = getattr(material, "name", "") or ""
    lowered = name.lower()
    from . import mmt_names, mmt_shading
    if (mmt_names.is_hair_material(material, allow_texture=True)
            or any((h in lowered) if h.isascii() else (h in name) for h in mmt_shading.HAIR_SHADOW_HINTS)):
        return "HAIR"
    if (mmt_names.is_face_material(material, allow_texture=True)
            or any((h in lowered) if h.isascii() else (h in name)
                   for h in mmt_shading.FACE_SHADOW_HINTS + mmt_shading.SKIN_SHADOW_HINTS)
            or (any((h in lowered) if h.isascii() else (h in name) for h in mmt_shading._BODY_SKIN_HINTS)
                and not any((h in lowered) if h.isascii() else (h in name) for h in mmt_shading._CLOTH_EXCLUDE_HINTS)
                and mmt_shading._image_looks_like_skin(material))):
        return "SKIN"
    return "BODY"


def _wire_festivity_edge_nodes(edge_mat, base_img, role, classic_colour, use_one_color=False):
    """在 mmd_edge.* 内构建零外部贴图 Festivity 彩色描边链（仅在 GENSHIN_1TO1 激活，经典模式零变化）。"""
    tree = getattr(edge_mat, "node_tree", None)
    if tree is None:
        return False
    emission = next((n for n in tree.nodes if n.bl_idname == "ShaderNodeEmission"), None)
    if emission is None:
        return False
    for node in list(tree.nodes):
        if str(getattr(node, "name", "") or "").startswith("mmt_edge_fest_"):
            tree.nodes.remove(node)
    nodes, links = tree.nodes, tree.links
    rgba = (float(classic_colour[0]), float(classic_colour[1]), float(classic_colour[2]), 1.0)
    classic = nodes.new("ShaderNodeRGB")
    classic.name = "mmt_edge_fest_classic"
    classic.label = "Classic Outline Color"
    classic.location = (-820.0, 200.0)
    classic.outputs[0].default_value = rgba

    from . import mmt_shading
    if base_img is None or not mmt_shading._live_attr_supported():
        for lk in list(emission.inputs["Color"].links):
            links.remove(lk)
        emission.inputs["Color"].default_value = rgba
        links.new(classic.outputs[0], emission.inputs["Color"])
        return True

    uv = nodes.new("ShaderNodeUVMap")
    uv.name = "mmt_edge_fest_uv"
    uv.location = (-1040.0, -40.0)

    tex = nodes.new("ShaderNodeTexImage")
    tex.name = "mmt_edge_fest_tex"
    tex.label = "Festivity Edge Base"
    tex.image = base_img
    tex.location = (-820.0, -40.0)
    links.new(uv.outputs["UV"], tex.inputs["Vector"])

    hsv = mmt_compat.gn_node(nodes, "ShaderNodeHueSaturation")
    if hsv is None:
        for lk in list(emission.inputs["Color"].links):
            links.remove(lk)
        links.new(classic.outputs[0], emission.inputs["Color"])
        return True
    hsv.name = "mmt_edge_fest_hsv"
    hsv.location = (-540.0, -40.0)
    if role == "SKIN":
        h_v, s_v, v_v = 0.486, 1.52, 0.48
        tint_rgb, tint_fac = (0.44, 0.18, 0.15, 1.0), 0.24
    elif role == "HAIR":
        h_v, s_v, v_v = 0.506, 1.40, 0.38
        tint_rgb, tint_fac = (0.16, 0.18, 0.30, 1.0), 0.18
    else:
        h_v, s_v, v_v = 0.50, 1.38, 0.26
        tint_rgb, tint_fac = None, 0.0
    hsv.inputs["Hue"].default_value = h_v
    hsv.inputs["Saturation"].default_value = s_v
    hsv.inputs["Value"].default_value = v_v
    hsv.inputs["Fac"].default_value = 1.0
    links.new(tex.outputs["Color"], hsv.inputs["Color"])
    fest_col = hsv.outputs["Color"]

    if tint_rgb is not None and tint_fac > 0.0:
        t_mix, t_f, t_a, t_b, fest_col = mmt_shading.mix(
            nodes, "MIX", tint_fac, "Festivity Edge Role Tint", (-340.0, -40.0))
        t_mix.name = "mmt_edge_fest_tint"
        links.new(hsv.outputs["Color"], t_a)
        t_b.default_value = tint_rgb

    gate = nodes.new("ShaderNodeValue")
    gate.name = "mmt_edge_fest_gate"
    gate.label = "Auto Colored Edge Gate"
    gate.location = (-440.0, -280.0)
    gate.outputs[0].default_value = 0.0 if use_one_color else 1.0

    out_mix, om_f, om_a, om_b, om_out = mmt_shading.mix(
        nodes, "MIX", 0.0, "Festivity Edge Mix", (-200.0, 120.0))
    out_mix.name = "mmt_edge_fest_mix"
    links.new(gate.outputs[0], om_f)
    links.new(classic.outputs[0], om_a)
    links.new(fest_col, om_b)

    for lk in list(emission.inputs["Color"].links):
        links.remove(lk)
    links.new(om_out, emission.inputs["Color"])
    return True


def upgrade_festivity_edges(scene=None):
    """为当前场景已有的 mmd_edge.* 描边材质原地补齐/刷新 Festivity 彩色描边链。"""
    scene = scene or getattr(bpy.context, "scene", None)
    use_one = bool(getattr(scene, "mmt_edge_use_color", False)) if scene is not None else False
    upgraded = 0
    seen = set()
    for src_mat in list(bpy.data.materials):
        ename = None
        try:
            ename = src_mat.get("mmt_edge_mat")
        except Exception:
            ename = None
        if not ename:
            continue
        emat = bpy.data.materials.get(str(ename))
        if emat is None or emat.name == HIDDEN_EDGE or emat.name in seen:
            continue
        seen.add(emat.name)
        base_img = mmt_util.surface_base_image(src_mat)
        role = _festivity_edge_role(src_mat)
        colour = own_colour(src_mat)
        if _wire_festivity_edge_nodes(emat, base_img, role, colour, use_one_color=use_one):
            upgraded += 1
    return upgraded


def colourise(material, display, write):
    material.diffuse_color = (display[0], display[1], display[2], 1.0)
    tree = material.node_tree
    if tree is None:
        return
    rgba = (display[0], display[1], display[2], 1.0)
    classic = tree.nodes.get("mmt_edge_fest_classic")
    if classic is not None and classic.outputs:
        classic.outputs[0].default_value = rgba
    gate = tree.nodes.get("mmt_edge_fest_gate")
    if gate is not None and gate.outputs:
        scene = getattr(bpy.context, "scene", None)
        use_one = bool(getattr(scene, "mmt_edge_use_color", False)) if scene is not None else False
        gate.outputs[0].default_value = 0.0 if use_one else 1.0
    for node in tree.nodes:
        if node.bl_idname == "ShaderNodeEmission":
            if not node.inputs["Color"].is_linked:
                node.inputs["Color"].default_value = rgba
        elif node.bl_idname == "ShaderNodeGroup" and node.node_tree is not None:
            for socket in node.inputs:
                if socket.type == "RGBA" and not socket.links:
                    socket.default_value = (write[0], write[1], write[2], 1.0)


def own_colour(material):
    data = mmt_util.info(material)
    raw = getattr(data, "edge_color", None) if data is not None else None
    try:
        rgb = tuple(float(value) for value in raw)[:3]
    except (TypeError, ValueError):
        return EDGE_COLOUR
    if len(rgb) < 3:
        return EDGE_COLOUR
    return (rgb[0], rgb[1], rgb[2], 1.0)


CULL_LABEL = "mmt_outline_cull"


def apply_backface_cull(tree, emission, output):
    """Hide the front faces of an inverted-hull outline in the shader.

    Cycles has no `use_backface_culling`, so the hull would swallow the whole
    model and every surface would render as one flat colour.  A Backfacing
    driven mix does what the viewport setting does in EEVEE.

    T7: a Light Path gate makes the hull *camera only*.  Every other ray -
    shadow, diffuse, transmission, glossy - sees a transparent BSDF, so the
    shell can stay enabled under Cycles without shadowing or staining the
    layers it wraps.  EEVEE always reports Is Camera Ray == 1, so the gate is a
    no-op there and the EEVEE look is untouched.
    """
    for name in (CULL_LABEL, CULL_LABEL + "_mix", CULL_LABEL + "_clear",
                 CULL_LABEL + "_path", CULL_LABEL + "_ray", CULL_LABEL + "_gate"):
        stale = tree.nodes.get(name)
        if stale is not None:
            tree.nodes.remove(stale)
    geometry = tree.nodes.new("ShaderNodeNewGeometry")
    geometry.name = CULL_LABEL
    geometry.label = "Outline Culling"
    geometry.location = (-560.0, -240.0)
    clear = tree.nodes.new("ShaderNodeBsdfTransparent")
    clear.name = CULL_LABEL + "_clear"
    clear.label = "Outline Clear"
    clear.location = (-340.0, -240.0)
    mix = tree.nodes.new("ShaderNodeMixShader")
    mix.name = CULL_LABEL + "_mix"
    mix.label = "Outline Faces"
    mix.location = (-120.0, 0.0)
    for link in list(output.inputs["Surface"].links):
        tree.links.remove(link)
    tree.links.new(emission.outputs[0], mix.inputs[1])
    tree.links.new(clear.outputs[0], mix.inputs[2])
    # the hull is flipped: the faces that face the camera are its *inner* side,
    # so keeping the non-backfacing half reproduces backface culling in Cycles
    backfacing = mmt_compat.socket_out(geometry, "Backfacing", "VALUE")
    path = mmt_compat.gn_node(tree.nodes, "ShaderNodeLightPath")
    camera_ray = mmt_compat.socket_out(path, "Is Camera Ray", "VALUE") if path is not None else None
    if backfacing is None:
        tree.links.new(mix.outputs[0], output.inputs["Surface"])
        return mix
    tree.links.new(mix.outputs[0], output.inputs["Surface"])
    if camera_ray is None:
        tree.links.new(backfacing, mix.inputs[0])
        return mix
    try:
        path.name = CULL_LABEL + "_path"
        path.label = "Outline Camera Only"
        path.location = (-780.0, -420.0)
        invert = tree.nodes.new("ShaderNodeMath")
        invert.name = CULL_LABEL + "_ray"
        invert.operation = "SUBTRACT"
        invert.inputs[0].default_value = 1.0
        invert.location = (-560.0, -420.0)
        tree.links.new(camera_ray, invert.inputs[1])
        gate = tree.nodes.new("ShaderNodeMath")
        gate.name = CULL_LABEL + "_gate"
        gate.operation = "MAXIMUM"
        gate.location = (-340.0, -420.0)
        tree.links.new(backfacing, gate.inputs[0])
        tree.links.new(invert.outputs[0], gate.inputs[1])
        tree.links.new(gate.outputs[0], mix.inputs[0])
    except Exception:
        tree.links.new(backfacing, mix.inputs[0])
    return mix


def camera_mode(scene=None):
    """ORTHO when the scene camera has no distance falloff, else PERSP."""
    scene = getattr(scene, "scene", scene) or getattr(bpy.context, "scene", None)
    camera = getattr(scene, "camera", None)
    data = getattr(camera, "data", None)
    return "ORTHO" if str(getattr(data, "type", "") or "").upper() == "ORTHO" else "PERSP"


def sync_camera(modifier, group, scene=None):
    """Feed the camera and the clamp the camera type needs.

    Perspective: offset = width * d / RefDist and the projection is
    f * offset / d = f * width / RefDist, so a constant RefDist keeps the pixel
    width independent of the camera distance.  Orthographic has no 1/d term, so
    distance adaptation can only make the line grow with range; the clamp is
    pinned to 1 and the hull keeps its fixed world width.
    """
    scene = getattr(scene, "scene", scene) or getattr(bpy.context, "scene", None)
    camera = getattr(scene, "camera", None)
    if camera is not None:
        mmt_compat.modifier_value(modifier, group, ADAPTIVE_CAMERA, camera)
    mode = camera_mode(scene)
    try:
        seen = modifier.get(CAMERA_MODE_KEY)
    except Exception:
        seen = None
    if seen == mode:
        return mode
    obj = getattr(modifier, "id_data", None)
    soft_dist = False
    if obj is not None:
        try:
            soft_dist = bool(obj.get(SOFT_DISTANCE_KEY, False))
        except Exception:
            soft_dist = False
    if mode == "ORTHO":
        low = high = ORTHO_FIXED
    elif soft_dist:
        low, high = SOFT_ADAPTIVE_MIN, SOFT_ADAPTIVE_MAX
    else:
        low, high = SPEC_MIN_SCALE, SPEC_MAX_SCALE
    mmt_compat.modifier_value(modifier, group, ADAPTIVE_MIN, low)
    mmt_compat.modifier_value(modifier, group, ADAPTIVE_MAX, high)
    if obj is not None:
        try:
            obj[CAMERA_MODE_KEY] = mode
        except Exception:
            pass
    return mode


def apply_soft_distance(objects, scene=None):
    """Apply gentle distance damping (0.55x close-up .. 1.65x far) on adaptive GN hulls."""
    scene = getattr(scene, "scene", scene) or getattr(bpy.context, "scene", None)
    touched = 0
    for obj in objects or ():
        if getattr(obj, "type", "") != "MESH":
            continue
        modifier = obj.modifiers.get(EDGE_MODIFIER)
        if modifier is None or mmt_compat.modifier_kind(modifier) != "NODES":
            continue
        group = mmt_compat.modifier_group(modifier)
        if group is None or getattr(group, "name", "") != ADAPTIVE_GROUP:
            continue
        try:
            obj[SOFT_DISTANCE_KEY] = True
        except Exception:
            pass
        mmt_compat.modifier_value(modifier, group, ADAPTIVE_VIEW, SOFT_ADAPTIVE_VIEW)
        mmt_compat.modifier_value(modifier, group, ADAPTIVE_REF, SOFT_ADAPTIVE_REF)
        sync_camera(modifier, group, scene)
        touched += 1
    return touched


def sync_hull(scene=None):
    """Keep the inverted-hull outline enabled in every engine.

    The hull used to be switched off under Cycles because a Solidify shell has
    two walls and whichever one survived the shader cull still sat in front of
    every layer with transparency.  T7 closes the hull with a Light Path gate
    (``apply_backface_cull``): only camera rays can see it, so shadows, GI and
    transmission pass straight through and the shell can stay on.  Old files
    still carry ``show_render = False`` from the previous release, so this also
    re-enables them on load.
    """
    scene = getattr(scene, "scene", scene) or getattr(bpy.context, "scene", None)
    if scene is None:
        return 0
    want = True
    touched = 0
    for obj in bpy.data.objects:
        for modifier in getattr(obj, "modifiers", ()):
            if mmt_compat.modifier_kind(modifier) not in ("SOLIDIFY", "NODES"):
                continue
            if not str(getattr(modifier, "name", "") or "").startswith(EDGE_MODIFIER):
                continue
            if mmt_compat.modifier_kind(modifier) == "NODES":
                group = mmt_compat.modifier_group(modifier)
                if group is not None and getattr(group, "name", "") == ADAPTIVE_GROUP:
                    sync_camera(modifier, group, scene)
            if bool(modifier.show_render) == want and bool(modifier.show_viewport) == want:
                continue
            modifier.show_render = want
            modifier.show_viewport = want
            touched += 1
    return touched


def repair_culls():
    """Repair edge materials built by older versions.

    Two things are fixed here, both on the shader: a preview made before the
    cull existed is completely opaque under Cycles, and a preview made before
    T7 only has the Backfacing gate, which leaves the hull shadowing and
    darkening everything it wraps.  The camera-ray gate is the marker of the
    repaired shader, so a material without it is rebuilt.
    """
    fixed = 0
    for material in bpy.data.materials:
        if not (material.name or "").startswith(EDGE_PREFIX):
            continue
        tree = material.node_tree
        if tree is None or tree.nodes.get(CULL_LABEL + "_path") is not None:
            continue
        emission = next((node for node in tree.nodes
                         if node.bl_idname == "ShaderNodeEmission"), None)
        output = next((node for node in tree.nodes
                       if node.bl_idname == "ShaderNodeOutputMaterial"), None)
        if emission is None or output is None:
            continue
        apply_backface_cull(tree, emission, output)
        fixed += 1
    return fixed


def hidden_edge_material():
    """The shared, fully transparent hull material ``mmd_edge.__hidden__``.

    Built once; every part without a visible outline points at this single
    datablock, so no colour-cached material is ever mutated and the hull copy
    keeps a material without painting anything.
    """
    global _hidden_edge
    mat = _hidden_edge
    try:
        if mat is not None and mat.name == HIDDEN_EDGE:
            return mat
    except ReferenceError:
        mat = None
    _hidden_edge = None
    mat = bpy.data.materials.get(HIDDEN_EDGE)
    if mat is None:
        mat = bpy.data.materials.new(HIDDEN_EDGE)
    mat.use_nodes = True
    tree = mat.node_tree
    if tree is not None:
        tree.nodes.clear()
        clear = tree.nodes.new("ShaderNodeBsdfTransparent")
        clear.location = (-200.0, 0.0)
        output = tree.nodes.new("ShaderNodeOutputMaterial")
        output.location = (60.0, 0.0)
        tree.links.new(clear.outputs[0], output.inputs["Surface"])
    try:
        mat.diffuse_color = (0.0, 0.0, 0.0, 0.0)
    except Exception:
        pass
    for name, value in (("use_backface_culling", False), ("blend_method", "BLEND"),
                        ("shadow_method", "NONE"), ("show_transparent_back", False),
                        # EEVEE Next (4.2+) reads its own transparency knob; a
                        # material left in DITHERED shows a dithered film over
                        # the decal it is supposed to hide
                        ("surface_render_method", "BLENDED"),
                        ("use_backface_culling_shadow", True),
                        ("visible_shadow", False)):
        try:
            if mmt_compat.has(mat, name):
                setattr(mat, name, value)
        except Exception:
            pass
    try:
        mat["mmt_edge_hidden"] = True
    except Exception:
        pass
    _hidden_edge = mat
    return mat


def edge_material(material, cache=None):
    # parts whose hull sits inside the head (eyes, tongue, teeth) must not share
    # the colour material of the parts around them: hiding their shell used to
    # rewrite the cached colour material itself, which turned every other part
    # sharing that colour into a flat surface.  They get one dedicated fully
    # transparent material instead, and the colour cache is never touched.
    if skip_outline(material):
        return hidden_edge_material()
    colour = tuple(round(float(value), 4) for value in own_colour(material))
    is_blended = (getattr(material, "surface_render_method", "") == "BLENDED")
    base_img = mmt_util.surface_base_image(material)
    role = _festivity_edge_role(material)
    cache_key = (colour, is_blended, getattr(base_img, "name", "") if base_img is not None else "", role)
    if cache is not None and cache_key in cache:
        shared = cache[cache_key]
        try:
            material["mmt_edge_mat"] = shared.name
        except Exception:
            pass
        return shared
    mat = bpy.data.materials.get(EDGE_PREFIX + (material.name or "material"))
    if mat is None:
        mat = bpy.data.materials.new(EDGE_PREFIX + (material.name or "material"))
        mat.use_nodes = True
        tree = mat.node_tree
        tree.nodes.clear()
        emission = tree.nodes.new("ShaderNodeEmission")
        emission.location = (-200, 0)
        output = tree.nodes.new("ShaderNodeOutputMaterial")
        output.location = (60, 0)
        tree.links.new(emission.outputs["Emission"], output.inputs["Surface"])
    mat.use_backface_culling = True
    for name, value in VISIBLE_HULL_FLAGS:
        try:
            if mmt_compat.has(mat, name):
                setattr(mat, name, value)
        except Exception as error:
            print("[MikuMikuToon] setting %s on the edge material failed: %s" % (name, error))
    if is_blended:
        # Mirror BLENDED bangs/hair onto their outline hull so rebuilding
        # outlines never turns hair hulls DITHERED and blocks eye-through AOVs.
        try:
            if mmt_compat.has(mat, "surface_render_method"):
                mat.surface_render_method = "BLENDED"
            if mmt_compat.has(mat, "use_transparency_overlap"):
                mat.use_transparency_overlap = False
        except Exception:
            pass
    tree = mat.node_tree
    if tree is not None and tree.nodes.get(CULL_LABEL) is None:
        outline = next((node for node in tree.nodes
                        if node.bl_idname == "ShaderNodeEmission"), None)
        socket = next((node for node in tree.nodes
                       if node.bl_idname == "ShaderNodeOutputMaterial"), None)
        if outline is not None and socket is not None:
            apply_backface_cull(tree, outline, socket)
    tree = mat.node_tree

    if mmt_compat.has(mat, "shadow_method"):
        try:
            mat.shadow_method = "NONE"
        except Exception:
            pass
    colour = own_colour(material)
    scene = getattr(bpy.context, "scene", None)
    use_one = bool(getattr(scene, "mmt_edge_use_color", False)) if scene is not None else False
    _wire_festivity_edge_nodes(mat, base_img, role, colour, use_one_color=use_one)
    colourise(mat, colour, colour)
    if cache is not None:
        cache[cache_key] = mat
    try:
        material["mmt_edge_mat"] = mat.name
    except Exception:
        pass
    return mat


def edge_objects(objects=()):
    return [obj for obj in (objects or list(bpy.data.objects))
            if getattr(obj, "type", "") == "MESH"
            and obj.modifiers.get(EDGE_MODIFIER) is not None]


def has_edge(objects=()):
    return bool(edge_objects(objects))


def _scale_values(mesh, group_index, np):
    """Read the optional mmd_edge_scale group straight off vertex.groups.

    Only touched when the group exists: bmesh deform-layer transfer is ~10x
    slower and buys nothing for a plain per-vertex weight.
    """
    values = np.ones(len(mesh.vertices), dtype=np.float32)
    for vertex in mesh.vertices:
        for entry in vertex.groups:
            if entry.group == group_index:
                values[vertex.index] = entry.weight
                break
    return values


def _write_weight_attribute(mesh, weights):
    """Publish the unscaled per-vertex Edge Weight for the GN hull.

    Solidify multiplies the thickness by the group value directly, so the group
    has EDGE_VERTEX_SCALE baked in; the GN tree applies that 0.02 itself and
    therefore reads the raw weight from this point attribute.
    """
    try:
        attributes = mesh.attributes
    except AttributeError:
        return None
    attr = attributes.get(ADAPTIVE_WEIGHT_ATTR)
    if attr is not None and (attr.data_type != "FLOAT" or attr.domain != "POINT"):
        try:
            attributes.remove(attr)
        except Exception:
            return None
        attr = None
    if attr is None:
        try:
            attr = attributes.new(ADAPTIVE_WEIGHT_ATTR, "FLOAT", "POINT")
        except Exception:
            return None
    try:
        attr.data.foreach_set("value", weights)
    except Exception:
        return None
    return attr


def _weight_group(obj):
    group = obj.vertex_groups.get(EDGE_VERTEX_GROUP)
    if group is None:
        try:
            group = obj.vertex_groups.new(name=EDGE_VERTEX_GROUP)
        except Exception:
            return None
    if group is None:
        return None

    mesh = obj.data
    count = len(mesh.vertices)
    if count == 0:
        return group

    from . import mmt_names
    per_slot = []
    for index, material in enumerate(list(getattr(mesh, "materials", ()) or ())):
        weight = 1.0
        thin = 1.0
        if material is not None:
            data = mmt_util.info(material)
            try:
                weight = float(getattr(data, "edge_weight", 1.0))
            except (TypeError, ValueError):
                weight = 1.0
            # 4.3.2: the judgement is per material slot, never per object.  An
            # author's edge_weight is a relative factor, but a 0 on a slot that
            # skip_outline() kept must not erase its hull -- the outline of a
            # hair card / white garment stays whole even when 描边 is unticked.
            if weight <= ZERO_WEIGHT:
                weight = 1.0
            if skip_outline(material):
                weight = 0.0
            elif slot_thin(material):
                # double-sided sheet: the shell is 0.75 x the nominal 1.6 mm
                thin = THIN_SHEET_SCALE
            if weight > 0.0 and mmt_names.is_face_material(material, allow_texture=True):
                thin *= FACE_EDGE_SCALE
        per_slot.append(weight * thin)

    try:
        import numpy as np
    except Exception:
        np = None

    if np is not None:
        loops = np.empty(len(mesh.loops), dtype=np.int32)
        mesh.loops.foreach_get("vertex_index", loops)
        starts = np.empty(len(mesh.polygons), dtype=np.int32)
        mesh.polygons.foreach_get("loop_start", starts)
        totals = np.empty(len(mesh.polygons), dtype=np.int32)
        mesh.polygons.foreach_get("loop_total", totals)
        materials = np.empty(len(mesh.polygons), dtype=np.int32)
        mesh.polygons.foreach_get("material_index", materials)

        slot_weight = np.ones(max(len(per_slot), 1), dtype=np.float32)
        if per_slot:
            slot_weight[:len(per_slot)] = per_slot
        clamped = np.clip(materials, 0, len(slot_weight) - 1)
        poly_weight = slot_weight[clamped]
        loop_weight = np.repeat(poly_weight, totals)

        own = np.zeros(count, dtype=np.float32)

        # 4.3.2: a vertex's hull weight is decided by the slots that actually
        # use it:
        #     w(v) = max( { w_slot(s) : s in slots(v) } )      (0 when s is skipped)
        # A skipped slot contributes 0, so it can never win the max unless every
        # slot touching the vertex is skipped.  4.3.1 did the opposite: one hard
        # 0 pass over every vertex any decal face touched, which erased the hair,
        # feather, collar and glove vertices that share a seam with a decal and
        # left those parts with a broken outline.
        np.maximum.at(own, loops, loop_weight)

        raw = own
        scale_index = obj.vertex_groups.find(EDGE_SCALE_VERTEX_GROUP)
        if scale_index >= 0:
            raw = own * _scale_values(mesh, scale_index, np)
        # a per-vertex scale group can carry raw MMD units (0..100 rather than
        # 0..1), which ballooned the hull to centimetres and let the outline
        # swallow the body: 1.0 is the nominal thickness, so clamp to it
        raw = np.clip(raw, 0.0, 1.0)

        weights = np.round(raw * EDGE_VERTEX_SCALE, 5)
        values, inverse = np.unique(weights, return_inverse=True)
        for value_index, value in enumerate(values):
            indices = np.nonzero(inverse == value_index)[0]
            for start in range(0, len(indices), _BATCH):
                group.add([int(i) for i in indices[start:start + _BATCH]], float(value), "REPLACE")
        _write_weight_attribute(mesh, raw)
        return group

    raw = [0.0] * count
    for polygon in mesh.polygons:
        slot = polygon.material_index
        weight = per_slot[slot] if 0 <= slot < len(per_slot) else 1.0
        for vertex in polygon.vertices:
            # same max() rule as the numpy path: the vertex takes the strongest
            # slot that uses it, and only an all-skipped neighbourhood is 0
            if weight > raw[vertex]:
                raw[vertex] = weight
    scale_index = obj.vertex_groups.find(EDGE_SCALE_VERTEX_GROUP)
    if scale_index >= 0:
        for vertex in mesh.vertices:
            for entry in vertex.groups:
                if entry.group == scale_index:
                    raw[vertex.index] *= entry.weight
                    break
    # the numpy path clamps to 1.0 for the same reason: a scale group carrying
    # raw MMD units would otherwise inflate the hull to centimetres
    raw = [0.0 if value < 0.0 else (1.0 if value > 1.0 else value) for value in raw]
    buckets = {}
    for index in range(count):
        weight = round(raw[index] * EDGE_VERTEX_SCALE, 5)
        buckets.setdefault(weight, []).append(index)
    for weight, indices in buckets.items():
        for start in range(0, len(indices), _BATCH):
            group.add(indices[start:start + _BATCH], weight, "REPLACE")
    _write_weight_attribute(mesh, raw)
    return group

def relax_normals(objects=()):
    """Quality normals cost ~9 ms/frame on a 60k-vert character; the outline
    looks the same without them."""
    relax = 0
    pool = objects if objects else bpy.data.objects
    for obj in pool:
        for modifier in getattr(obj, "modifiers", ()):
            if modifier.type != "SOLIDIFY":
                continue
            name = str(getattr(modifier, "name", "") or "")
            if "edge" not in name.lower() and not name.startswith(EDGE_MODIFIER):
                continue
            try:
                if getattr(modifier, "use_quality_normals", False):
                    modifier.use_quality_normals = False
                    relax += 1
            except Exception:
                pass
    return relax


def material_alpha(material, data=None):
    """The PMX / shader alpha of one material; 1.0 when the field is absent."""
    if material is None:
        return 1.0
    data = mmt_util.info(material) if data is None else data
    if data is None:
        return 1.0
    # mmd_tools exposes ``alpha``; GenericMaterial (mmt_util) does too.  The
    # texture-side names are probed in case a converter writes them instead.
    for name in ("alpha", "texture_alpha", "material_alpha"):
        value = getattr(data, name, None)
        if value is None:
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return 1.0


def slot_open_ratio(mesh, slot):
    """Open-edge share of one material slot's edges, counted on the whole mesh.

    An edge is open when exactly one face uses it *anywhere* in the mesh: the
    border between this slot and the next one is shared by two faces and is not
    a border of the surface, even though only one of them carries this slot's
    index.  Counting per slot in isolation made every continuous body look like
    a sheet (26% "open" edges on 体) and would have hidden the body outline.
    NumPy path first; a plain dict fallback covers a build without it.
    """
    try:
        polygons = getattr(mesh, "polygons", None)
    except ReferenceError:
        return 0.0
    if not polygons:
        return 0.0
    try:
        import numpy as np
    except Exception:
        np = None
    if np is not None:
        count = len(mesh.loops)
        if count == 0:
            return 0.0
        starts = np.empty(len(polygons), dtype=np.int32)
        polygons.foreach_get("loop_start", starts)
        totals = np.empty(len(polygons), dtype=np.int32)
        polygons.foreach_get("loop_total", totals)
        materials = np.empty(len(polygons), dtype=np.int32)
        polygons.foreach_get("material_index", materials)
        index = np.arange(count, dtype=np.int32)
        first = np.repeat(starts, totals)
        size = np.repeat(totals, totals)
        following = np.where(index == first + size - 1, first, index + 1)
        loops = np.empty(count, dtype=np.int32)
        mesh.loops.foreach_get("vertex_index", loops)
        low = np.minimum(loops, loops[following]).astype(np.int64)
        high = np.maximum(loops, loops[following]).astype(np.int64)
        key = low * (int(len(mesh.vertices)) + 1) + high
        values, counts = np.unique(key, return_counts=True)
        wanted = np.repeat(materials == int(slot), totals)
        if not bool(np.any(wanted)):
            return 0.0
        slot_keys = key[wanted]
        slot_counts = counts[np.searchsorted(values, slot_keys)]
        total = int(np.unique(slot_keys).size)
        if total == 0:
            return 0.0
        return float(np.count_nonzero(slot_counts == 1)) / float(total)
    seen = {}
    for polygon in polygons:
        vertices = list(polygon.vertices)
        total = len(vertices)
        for step, va in enumerate(vertices):
            vb = vertices[(step + 1) % total]
            key = (va, vb) if va < vb else (vb, va)
            seen[key] = seen.get(key, 0) + 1
    slot_edges = set()
    for polygon in polygons:
        if int(polygon.material_index) != int(slot):
            continue
        vertices = list(polygon.vertices)
        total = len(vertices)
        for step, va in enumerate(vertices):
            vb = vertices[(step + 1) % total]
            slot_edges.add((va, vb) if va < vb else (vb, va))
    if not slot_edges:
        return 0.0
    return sum(1 for key in slot_edges if seen.get(key, 0) == 1) / float(len(slot_edges))


def slot_hidden(mesh, slot, material):
    """True when this slot's hull must stay invisible.

    4.3.2 removed the "double-sided + mostly open edges => hide" rule: a hair
    card, a shoulder feather, a collar, a cuff, a glove and a skirt hem are all
    double-sided open sheets, and they are exactly the parts that must keep
    their outline.  The decision is now the per-material one in
    :func:`skip_outline`; ``slot_open_ratio`` is kept as diagnostics only.
    """
    return skip_outline(material)


def hidden_shell(material):
    """True when this material's hull must stay invisible."""
    return skip_outline(material)


INNER_HINTS = ("瞳", "白目", "白眼", "眼白", "星目", "目光", "目2", "目3", "目4",
               "舌", "齿", "歯", "口腔", "眼球", "瞳孔",
               "iris", "pupil", "sclera", "eyewhite", "eye_white", "tongue", "teeth", "tooth")


def base_alpha(material):
    """The unlinked Alpha socket of the shading node, or 1.0 when there is none.

    A material whose PMX alpha is 1.0 can still be see-through in the node tree
    (a decal imported with ``Alpha = 0.4`` on the Principled BSDF), so both ends
    are read and the lower one wins.
    """
    tree = getattr(material, "node_tree", None)
    if tree is None:
        return 1.0
    for node in tree.nodes:
        if str(getattr(node, "bl_idname", "")) not in (
                "ShaderNodeBsdfPrincipled", "ShaderNodeBsdfDiffuse",
                "ShaderNodeEmission"):
            continue
        inputs = getattr(node, "inputs", None)
        socket = inputs.get("Alpha") if inputs is not None else None
        if socket is None or getattr(socket, "is_linked", False):
            continue
        try:
            return float(socket.default_value)
        except (TypeError, ValueError):
            continue
    return 1.0


def slot_alpha(material, data=None):
    """The effective transparency of one material: the lower of PMX / node alpha."""
    data = mmt_util.info(material) if data is None else data
    return min(material_alpha(material, data), base_alpha(material))


def slot_thin(material):
    """True for a double-sided sheet slot: hair card, feather, collar, glove.

    ``is_double_sided`` is the PMX flag; ``use_backface_culling`` off is what
    mmt_materials writes for it, so either one says "drawn from both sides".
    Those slots keep their outline, but at :data:`THIN_SHEET_SCALE` of the
    nominal shell thickness.  A plain bpy material defaults to
    ``use_backface_culling == False``, which says nothing about the surface, so
    that half of the test only counts when the material carries PMX data.
    """
    if material is None:
        return False
    data = mmt_util.info(material)
    if bool(getattr(data, "is_double_sided", False)):
        return True
    if mmt_util.mmd(material) is None:
        return False
    return getattr(material, "use_backface_culling", True) is False


def skip_outline(material):
    """Hide the hull of parts that must not carry one (4.3.2 rules).

    Exactly three groups are skipped, all decided per material:

    a) inner head parts by name: :data:`INNER_HINTS` (iris, sclera, tongue,
       teeth, 瞳/白目/星目/舌/齿/口腔 ...), matched as a case-insensitive
       substring;
    b) real see-through decals / effects: the effective alpha is below
       :data:`DECAL_ALPHA` (0.95), or the name carries a painted-decal hint
       (:data:`DECAL_HINTS`: 腮红/頬/红晕/目影/眉/睫/blush/lash/brow/shadow/decal);
    c) a PMX "no outline" flag (``enabled_toon_edge`` off, ``edge_weight`` <=
       :data:`ZERO_WEIGHT`) ANDed with (b) -- which is why the flag is not
       consulted at all here: (b) has already returned.  A flag on its own is
       deliberately NOT a skip any more, because authors switch 描边 off on
       hair, white garments, feathers, collars, gloves and skirt hems, and 4.3.1
       erased the whole outline of those parts.
    """
    name = str(getattr(material, "name", "") or "").strip()
    if not name:
        return False
    low = name.lower()
    if low.startswith(EDGE_PREFIX) or name.startswith("MMTBACKUP_"):
        return False
    if name == "目" or low in ("eye", "eyes", "bq", "表情"):
        return True
    # (a) inner head parts
    if any(hint in name or hint in low for hint in INNER_HINTS):
        return True
    # (b) transparency / decal name; (c) is this test ANDed with a PMX flag and
    # therefore never skips anything on its own
    if slot_alpha(material) < DECAL_ALPHA:
        return True
    if any(hint in name or hint in low for hint in DECAL_HINTS):
        return True
    # Secondary texture-name fallback for unnamed inner-eye/brow/lash materials
    from . import mmt_names
    if not mmt_names._has_other_semantic_role(name, "eye_mat"):
        tex_tokens = mmt_names.texture_names(material, primary_only=True)
        for tok in tex_tokens:
            tlow = tok.lower()
            if any(h in tlow for h in ("pupil", "iris", "sclera", "eyewhite", "eyelash", "eyebrow")):
                return True
    return False


def has_closed_slot(mesh, materials=None):
    """True when any material slot is a closed surface, i.e. the body.

    ``thin_sheet`` judges the whole object, and a character keeps its decals
    connected to the body through a few shared vertices: the union-find test then
    sees one open component and dropped the outline of the entire character.
    One closed slot is proof that the mesh carries a volume; its decals are
    handled per slot by :func:`slot_hidden` instead.
    """
    slots = list(getattr(mesh, "materials", ()) or ()) if materials is None else list(materials)
    for index, material in enumerate(slots):
        if material is None or skip_outline(material) or slot_hidden(mesh, index, material):
            continue
        if slot_open_ratio(mesh, index) < OPEN_EDGE_RATIO:
            return True
    return False


def boundary_edges(mesh):
    """True when the surface is open: some edge carries a single face.

    A sheet (skirt panel, glove) is an open, zero-thickness surface by
    definition; a closed body - however its materials are flagged - has every
    edge shared by two faces.  Counting is cheaper and far more reliable than a
    volume measure on meshes whose polygon winding is not consistent.
    """
    try:
        polygons = getattr(mesh, "polygons", None)
    except ReferenceError:
        return False
    if not polygons:
        return False
    try:
        import numpy as np
    except Exception:
        np = None
    if np is not None:
        try:
            count = len(mesh.loops)
            if count == 0:
                return False
            starts = np.empty(len(polygons), dtype=np.int32)
            polygons.foreach_get("loop_start", starts)
            totals = np.empty(len(polygons), dtype=np.int32)
            polygons.foreach_get("loop_total", totals)
            index = np.arange(count, dtype=np.int32)
            first = np.repeat(starts, totals)
            size = np.repeat(totals, totals)
            last = first + size - 1
            following = np.where(index == last, first, index + 1)
            loops = np.empty(count, dtype=np.int32)
            mesh.loops.foreach_get("vertex_index", loops)
            low = np.minimum(loops, loops[following]).astype(np.int64)
            high = np.maximum(loops, loops[following]).astype(np.int64)
            key = low * (int(len(mesh.vertices)) + 1) + high
            _values, counts = np.unique(key, return_counts=True)
            return bool(np.any(counts == 1))
        except Exception:
            pass
    seen = {}
    for polygon in polygons:
        vertices = list(polygon.vertices)
        for step, va in enumerate(vertices):
            vb = vertices[(step + 1) % len(vertices)]
            key = (va, vb) if va < vb else (vb, va)
            seen[key] = seen.get(key, 0) + 1
    return any(value == 1 for value in seen.values())


def closed_component(mesh):
    """True when the mesh holds at least one closed (volume-carrying) part.

    A character is a single object that carries a closed body *and* open sheets
    (skirt panels, hair cards, lashes).  Judging the whole object by its
    boundary edges alone declared such a mesh a sheet, so the body lost its
    hull as well and the outline disappeared from the entire character.  A part
    counts as closed when none of its edges is a boundary edge.
    """
    try:
        polygons = getattr(mesh, "polygons", None)
        total = int(len(mesh.vertices))
    except (AttributeError, ReferenceError):
        return False
    if not polygons or total <= 0:
        return False
    parent = list(range(total))

    def find(index):
        root = index
        while parent[root] != root:
            root = parent[root]
        while parent[index] != root:
            parent[index], index = root, parent[index]
        return root

    used = {}
    for polygon in polygons:
        vertices = list(polygon.vertices)
        size = len(vertices)
        if size < 3:
            continue
        for step, va in enumerate(vertices):
            vb = vertices[(step + 1) % size]
            key = (va, vb) if va < vb else (vb, va)
            used[key] = used.get(key, 0) + 1
            ra, rb = find(va), find(vb)
            if ra != rb:
                parent[rb] = ra
    sizes = {}
    for index in range(total):
        root = find(index)
        sizes[root] = sizes.get(root, 0) + 1
    open_roots = set()
    for (va, _vb), count in used.items():
        if count == 1:
            open_roots.add(find(va))
    for root, size in sizes.items():
        # a closed part needs a face at least, i.e. four corners (tetra on up);
        # lone vertices are not a volume
        if size >= 4 and root not in open_roots:
            return True
    return False


def boundary_stats(mesh):
    """返回 (开口边数, 总边数)。开口边占比是判断“纯薄片”的依据。"""
    try:
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(mesh)
    except Exception:
        return 0, 0
    try:
        open_edges = sum(1 for edge in bm.edges if len(edge.link_faces) < 2)
        return int(open_edges), int(len(bm.edges))
    finally:
        bm.free()


def thin_sheet(mesh, materials=None):
    """True for a mesh that is nothing but zero-thickness double-sided sheets.

    Such a part has no inside to hide a hull in: Solidify pushes its copy along
    the normal, i.e. straight onto the front face, where the opaque emission
    paints the whole part as one flat colour.  Three tests identify it - at
    least one material is rendered double-sided (``use_backface_culling`` off,
    which is what the PMX ``is_double_sided`` flag writes), the surface is open
    (:func:`boundary_edges`) and no part of the mesh is closed
    (:func:`closed_component`).  A body inside the same object keeps the hull,
    and a closed body alone is never a sheet, however its materials are
    flagged.
    """
    if mesh is None:
        return False
    slots = list(getattr(mesh, "materials", ()) or ()) if materials is None else list(materials)
    if not any(slot is not None and getattr(slot, "use_backface_culling", True) is False
               for slot in slots):
        return False
    open_edges, all_edges = boundary_stats(mesh)
    if not open_edges or not all_edges:
        return False
    if open_edges / float(all_edges) < 0.30:
        return False
    # A real character with split UV/normal seams can hit >=30% open edges
    # across the whole mesh while its face/skin/hair slots are closed volumes.
    if has_closed_slot(mesh, slots):
        return False
    return not closed_component(mesh)


def hide_shell(material):
    """Make a hull copy invisible instead of dropping its slot.

    The solidify modifier maps slot i to i + offset, so every slot must keep a
    material or the mapping shifts and parts of the mesh render with the wrong
    one.  Inner parts (eyes, lips) therefore keep their hull, but the hull is a
    plain transparent BSDF so no dark rim shows in front of them.
    """
    if not material.use_nodes or material.node_tree is None:
        return False
    tree = material.node_tree
    sink = None
    for node in tree.nodes:
        if node.type == "OUTPUT_MATERIAL":
            sink = node
            break
    if sink is None:
        return False
    holder = tree.nodes.get(SHELL_HIDE)
    if holder is None:
        holder = tree.nodes.new("ShaderNodeBsdfTransparent")
        holder.name = SHELL_HIDE
        holder.location = (-200.0, -400.0)
    for link in list(sink.inputs["Surface"].links):
        tree.links.remove(link)
    tree.links.new(holder.outputs[0], sink.inputs["Surface"])
    try:
        material.blend_method = "BLEND"
    except Exception:
        pass
    return True


def adaptive_enabled(scene=None):
    scene = getattr(scene, "scene", scene) or getattr(bpy.context, "scene", None)
    if scene is None:
        return False
    # the switch is stored as a custom property, which getattr() does not expose
    try:
        value = scene.get(ADAPTIVE_PROP, None)
    except AttributeError:
        value = None
    if value is not None:
        return bool(value)
    # the GN hull is opt-in: an unset property means the stable Solidify hull,
    # because the adaptive tree is the one that can hand out garbage widths
    return bool(getattr(scene, ADAPTIVE_PROP, False))


def fast_enabled(scene=None):
    """True when the high-FPS instanced Geometry Nodes outline is enabled."""
    scene = getattr(scene, "scene", scene) or getattr(bpy.context, "scene", None)
    if scene is None:
        return False
    try:
        value = scene.get(FAST_PROP, None)
    except AttributeError:
        value = None
    if value is not None:
        return bool(value)
    return bool(getattr(scene, FAST_PROP, False))


def _math(tree, operation, location, a=None, b=None, a_value=None, b_value=None):
    node = tree.nodes.new("ShaderNodeMath")
    try:
        node.operation = operation
    except (TypeError, AttributeError):
        node.operation = "ADD"
    node.location = location
    if a is not None:
        tree.links.new(a, node.inputs[0])
    elif a_value is not None:
        node.inputs[0].default_value = float(a_value)
    if b is not None:
        tree.links.new(b, node.inputs[1])
    elif b_value is not None:
        node.inputs[1].default_value = float(b_value)
    return node.outputs[0]


def _vector(tree, operation, location, a=None, b=None, scale=None):
    node = tree.nodes.new("ShaderNodeVectorMath")
    node.operation = operation
    node.location = location
    if a is not None:
        tree.links.new(a, node.inputs[0])
    if b is not None:
        tree.links.new(b, node.inputs[1])
    if scale is not None:
        socket = mmt_compat.gn_input(node, "Scale")
        if socket is not None:
            if isinstance(scale, (int, float)):
                socket.default_value = float(scale)
            else:
                tree.links.new(scale, socket)
    return node


def _adaptive_weight(tree, group_in, location):
    """Per-vertex Edge Weight, defaulting to 1 where the attribute is absent."""
    attr = mmt_compat.gn_node(tree.nodes, "GeometryNodeInputNamedAttribute")
    if attr is None:
        return None
    mmt_compat.set_value(attr, "data_type", "FLOAT")
    attr.location = location
    name_socket = mmt_compat.gn_input(attr, "Name")
    if name_socket is not None:
        tree.links.new(group_in.outputs[ADAPTIVE_WEIGHT], name_socket)
    value = mmt_compat.gn_output(attr, "Attribute", kind="FLOAT")
    exists = mmt_compat.gn_output(attr, "Exists", kind="BOOLEAN")
    if value is None or exists is None:
        return None
    x = location[0]
    y = location[1]
    missing = _math(tree, "SUBTRACT", (x + 180.0, y - 120.0), a_value=1.0, b=exists)
    scaled = _math(tree, "MULTIPLY", (x + 360.0, y), a=value, b=exists)
    return _math(tree, "ADD", (x + 540.0, y - 60.0), a=scaled, b=missing)


def _adaptive_material_index(tree, group_in, mesh_out):
    """Move the hull copy onto the edge material slots appended after the base ones."""
    nodes = tree.nodes
    setter = mmt_compat.gn_node(nodes, "GeometryNodeSetMaterialIndex")
    index_socket = mmt_compat.gn_input(setter, "Material Index") if setter is not None else None
    geometry_in = mmt_compat.gn_input(setter, "Geometry") if setter is not None else None
    if setter is None or index_socket is None or geometry_in is None:
        if setter is not None:
            nodes.remove(setter)
        return mesh_out
    setter.location = (460.0, -520.0)
    tree.links.new(mesh_out, geometry_in)
    # per-face base index (a field) plus the slot the hull materials were appended at
    base = mmt_compat.gn_node(nodes, "GeometryNodeInputNamedAttribute")
    current = None
    if base is not None:
        mmt_compat.set_value(base, "data_type", "INT")
        name_in = mmt_compat.gn_input(base, "Name")
        if name_in is not None:
            name_in.default_value = "material_index"
        attribute = mmt_compat.gn_output(base, "Attribute", kind="INT")
        exists = mmt_compat.gn_output(base, "Exists", kind="BOOLEAN")
        if attribute is not None and exists is not None:
            base.location = (-360.0, -600.0)
            current = _math(tree, "MULTIPLY", (-120.0, -600.0), a=attribute, b=exists)
        else:
            nodes.remove(base)
    slot = group_in.outputs[ADAPTIVE_SLOT]
    if current is not None:
        index = _math(tree, "ADD", (140.0, -600.0), a=current, b=slot)
    else:
        index = _math(tree, "ADD", (140.0, -600.0), a_value=0.0, b=slot)
    tree.links.new(index, index_socket)
    return mmt_compat.gn_output(setter, "Geometry")


def build_adaptive_group(tree):
    """Wire MMT_Adaptive_Outline; False when this build lacks a required node."""
    nodes = tree.nodes
    links = tree.links
    nodes.clear()
    group_in = nodes.new("NodeGroupInput")
    group_in.location = (-1600.0, 0.0)
    group_out = nodes.new("NodeGroupOutput")
    group_out.location = (1100.0, 120.0)

    normal_node = mmt_compat.gn_node(nodes, "GeometryNodeInputNormal")
    position = mmt_compat.gn_node(nodes, "GeometryNodeInputPosition")
    offset_node = mmt_compat.gn_node(nodes, "GeometryNodeSetPosition")
    flip = mmt_compat.gn_node(nodes, "GeometryNodeFlipFaces")
    join = mmt_compat.gn_node(nodes, "GeometryNodeJoinGeometry")
    info = mmt_compat.gn_node(nodes, "GeometryNodeObjectInfo")
    for node in (normal_node, position, offset_node, flip, join, info):
        if node is None:
            return False
    normal_node.location = (-1100.0, 200.0)
    position.location = (-1100.0, -40.0)
    offset_node.location = (600.0, 320.0)
    flip.location = (780.0, 320.0)
    join.location = (900.0, 120.0)
    info.location = (-1300.0, -300.0)

    offset_socket = mmt_compat.gn_input(offset_node, "Offset", "Position")
    geometry_in = mmt_compat.gn_input(offset_node, "Geometry")
    if offset_socket is None or geometry_in is None:
        return False

    # the camera is read in the modifier's own space, so a parented or rotated
    # character measures the distance that is actually rendered
    camera = mmt_compat.gn_input(info, "Object")
    if camera is not None:
        links.new(group_in.outputs[ADAPTIVE_CAMERA], camera)
    if not mmt_compat.set_value(info, "transform_space", "RELATIVE"):
        mmt_compat.set_value(info, "transform_space", "ORIGINAL")

    position_out = mmt_compat.gn_output(position, "Position")
    # Position is object space and Object Info with transform_space=RELATIVE
    # reports the camera in that same space, so the subtraction below is scale
    # independent.  4.2.0 pushed only Position through Transform Point (OBJECT ->
    # WORLD) and left the camera relative, mixing two spaces: any object scale
    # then inflated |delta| and pinned the clamp at its 3x ceiling.
    camera_loc = mmt_compat.gn_output(info, "Location")
    normal_out = (mmt_compat.gn_output(normal_node, "True Normal")
                  or mmt_compat.gn_output(normal_node, "Normal"))
    if position_out is None or camera_loc is None or normal_out is None:
        return False

    delta = _vector(tree, "SUBTRACT", (-1000.0, -80.0), a=position_out, b=camera_loc)
    delta_out = mmt_compat.gn_output(delta, "Vector")
    distance = _vector(tree, "LENGTH", (-820.0, -40.0), a=delta_out)
    ratio = _math(tree, "DIVIDE", (-820.0, 120.0), a=mmt_compat.gn_output(distance, "Value"),
                  b=group_in.outputs[ADAPTIVE_REF])
    # the distance term is opt-in, not an unconditional multiplier:
    #     factor = clamp(1 + View Factor * (distance / Ref Distance - 1), Min, Max)
    # At the default View Factor 0.0 the factor is exactly 1.0 (Min 0.35 and Max
    # 3.0 both sit either side of it, so neither clamp bites) and the shell is
    # width * EDGE_VERTEX_SCALE at ANY camera distance -- the same 1.6 mm
    # Solidify draws.  4.2.0 multiplied by clamp(d / RefDist) unconditionally, so
    # a factory scene camera at 11.6 m pinned the factor at SPEC_MAX_SCALE and the
    # outline rendered 4.8 mm, 3x the spec.  View Factor 1.0 restores the
    # screen-constant width a perspective camera wants.
    bias = _math(tree, "SUBTRACT", (-640.0, 120.0), a=ratio, b_value=1.0)
    view = _math(tree, "MULTIPLY", (-460.0, 160.0), a=bias,
                 b=group_in.outputs[ADAPTIVE_VIEW])
    factor = _math(tree, "ADD", (-280.0, 200.0), a=view, b_value=1.0)
    nearest = _math(tree, "MAXIMUM", (-100.0, 280.0), a=factor,
                    b=group_in.outputs[ADAPTIVE_MIN])
    farthest = _math(tree, "MINIMUM", (80.0, 320.0), a=nearest,
                     b=group_in.outputs[ADAPTIVE_MAX])

    # the view-angle term (1 / N.V at the silhouette = 4x the spec cap) stays
    # out of the path: the hull is a screen-space width problem, not a fresnel
    # one, and it inflated the shell 6x on upgraded projects
    # the socket keeps the 4.1.5 authoring unit (metres of outline); the mesh
    # works in MMD-sized units, so one EDGE_VERTEX_SCALE (0.02) turns the
    # default 0.08 into the 1.6 mm 4.1.5 actually drew.  Applied before the
    # clamp so the weight fallback cannot bypass it.
    unit_width = _math(tree, "MULTIPLY", (240.0, 400.0), a=group_in.outputs[ADAPTIVE_WIDTH],
                       b_value=EDGE_VERTEX_SCALE)
    total = _math(tree, "MULTIPLY", (240.0, 160.0), a=unit_width, b=farthest)
    weight = _adaptive_weight(tree, group_in, (-1000.0, -560.0))
    if weight is not None:
        total = _math(tree, "MULTIPLY", (500.0, 260.0), a=total, b=weight)
    # hard cap of the spec clamp, after the weights: width * 3 at the very most
    cap = _math(tree, "MULTIPLY", (500.0, 440.0), a=unit_width,
                b_value=SPEC_MAX_SCALE)
    total = _math(tree, "MINIMUM", (560.0, 300.0), a=total, b=cap)
    offset_vector = _vector(tree, "SCALE", (560.0, 420.0), a=normal_out, scale=total)

    links.new(group_in.outputs["Geometry"], geometry_in)
    links.new(mmt_compat.gn_output(offset_vector, "Vector"), offset_socket)
    links.new(mmt_compat.gn_output(offset_node, "Geometry"), mmt_compat.gn_input(flip, "Mesh"))
    shell = _adaptive_material_index(tree, group_in, mmt_compat.gn_output(flip, "Mesh"))
    if shell is None:
        return False
    # 4.3.1: a zero Edge Weight means "no hull here".  Offsetting by zero leaves
    # a second copy of the surface exactly on the first, which z-fights with the
    # decal it belongs to, so those points are dropped from the shell copy.  The
    # base surface is joined further down and is never touched.
    delete = mmt_compat.gn_node(nodes, "GeometryNodeDeleteGeometry")
    if delete is None:
        return False
    delete.location = (700.0, -400.0)
    mmt_compat.set_value(delete, "domain", "POINT")
    delete_geometry = mmt_compat.gn_input(delete, "Geometry")
    selection = mmt_compat.gn_input(delete, "Selection", kind="BOOLEAN")
    compare = mmt_compat.gn_node(nodes, "FunctionNodeCompare")
    result = mmt_compat.gn_output(compare, "Result", "BOOLEAN") if compare is not None else None
    operand_a = mmt_compat.gn_input(compare, "A", kind="FLOAT") if compare is not None else None
    operand_b = mmt_compat.gn_input(compare, "B", kind="FLOAT") if compare is not None else None
    if (delete_geometry is None or selection is None or result is None
            or operand_a is None or operand_b is None or weight is None):
        if compare is not None:
            nodes.remove(compare)
        nodes.remove(delete)
        return False
    mmt_compat.set_value(compare, "data_type", "FLOAT")
    mmt_compat.set_value(compare, "operation", "LESS_EQUAL")
    compare.location = (500.0, -400.0)
    operand_b.default_value = ZERO_WEIGHT
    links.new(weight, operand_a)
    links.new(result, selection)
    links.new(shell, delete_geometry)
    shell = mmt_compat.gn_output(delete, "Geometry")
    if shell is None:
        return False

    # original surface + offset, flipped shell: the two walls Solidify makes
    links.new(group_in.outputs["Geometry"], join.inputs[0])
    links.new(shell, join.inputs[0])
    output = mmt_compat.gn_output(join, "Geometry")
    sink = mmt_compat.gn_input(group_out, "Geometry")
    if output is None or sink is None:
        return False
    links.new(output, sink)
    return True


def _adaptive_shaped(tree):
    """True only when the tree is both shaped and actually wired.

    An interrupted upgrade (or a half-saved file) leaves the nodes in place with
    their links gone; reusing that tree renders the raw mesh with no hull, so
    the key links are checked before the current version is trusted.
    """
    names = {getattr(node, "bl_idname", "") for node in tree.nodes}
    if not {"NodeGroupInput", "NodeGroupOutput", "GeometryNodeSetPosition",
            "GeometryNodeJoinGeometry"} <= names:
        return False
    present = {getattr(socket, "name", "") for socket in mmt_compat.gn_sockets(tree, "INPUT")}
    if not all(name in present for name, _kind, _default in ADAPTIVE_INPUTS):
        return False
    position = next((node for node in tree.nodes
                     if node.bl_idname == "GeometryNodeSetPosition"), None)
    offset = mmt_compat.gn_input(position, "Offset", "Position") if position else None
    if offset is None or not offset.links:
        return False
    joined = next((node for node in tree.nodes
                   if node.bl_idname == "GeometryNodeJoinGeometry"), None)
    geometry = mmt_compat.gn_input(joined, "Geometry") if joined else None
    if geometry is None or len(geometry.links) < 2:
        return False
    output = tree.nodes.get("Group Output")
    sink = mmt_compat.gn_input(output, "Geometry") if output is not None else None
    if sink is None or not sink.links:
        return False
    info = next((node for node in tree.nodes
                 if node.bl_idname == "GeometryNodeObjectInfo"), None)
    camera = mmt_compat.gn_input(info, "Object") if info is not None else None
    if camera is None or not camera.links:
        return False
    # a tree that reads its named attributes off a hidden / wrong-type port
    # (the 4-era bug: weight 0/1, material index as float) is not reused
    for node in tree.nodes:
        if getattr(node, "bl_idname", "") != "GeometryNodeInputNamedAttribute":
            continue
        data_type = str(getattr(node, "data_type", "FLOAT") or "FLOAT")
        kind = {"INT": "INT", "FLOAT_VECTOR": "VECTOR",
                "FLOAT_COLOR": "RGBA"}.get(data_type, "FLOAT")
        value = None
        for socket in node.outputs:
            if str(getattr(socket, "name", "")) != "Attribute":
                continue
            if mmt_compat.socket_enabled(socket) and mmt_compat.socket_is_kind(socket, kind):
                value = socket
                break
        if value is None or not value.links:
            return False
    return True


def adaptive_group():
    """The MMT_Adaptive_Outline tree, created or upgraded in place; None if unusable.

    Idempotent: an existing tree of the current version is reused untouched, an
    older one is rewired in place so every modifier that already points at it
    keeps working, and a build that cannot wire the group is dropped so the
    caller falls back to Solidify.
    """
    if not mmt_compat.GN_HERE:
        return None
    tree = bpy.data.node_groups.get(ADAPTIVE_GROUP)
    fresh = False
    if tree is not None and getattr(tree, "bl_idname", "") != mmt_compat.GN_TREE:
        return None
    if tree is None:
        try:
            tree = bpy.data.node_groups.new(ADAPTIVE_GROUP, mmt_compat.GN_TREE)
        except Exception:
            return None
        fresh = True
    elif _adaptive_shaped(tree):
        try:
            if int(tree.get("mmt_version", 0)) >= ADAPTIVE_VERSION:
                return tree
        except (TypeError, ValueError):
            pass
    mmt_compat.gn_socket(tree, "Geometry", "INPUT", "NodeSocketGeometry")
    for name, kind, default in ADAPTIVE_INPUTS:
        mmt_compat.gn_socket(tree, name, "INPUT", kind, default)
    mmt_compat.gn_socket(tree, "Geometry", "OUTPUT", "NodeSocketGeometry")
    if not build_adaptive_group(tree):
        if fresh:
            try:
                bpy.data.node_groups.remove(tree)
            except Exception:
                pass
        return None
    try:
        tree["mmt_version"] = ADAPTIVE_VERSION
    except Exception:
        pass
    return tree


def _adaptive_modifier(obj, group, thickness, slot):
    modifier = mmt_compat.nodes_modifier(obj, EDGE_MODIFIER, group)
    if modifier is None:
        return None
    mmt_compat.modifier_value(modifier, group, ADAPTIVE_WIDTH, max(1e-4, float(thickness)))
    mmt_compat.modifier_value(modifier, group, ADAPTIVE_SLOT, int(slot))
    sync_camera(modifier, group)
    return modifier


FAST_INPUTS = (
    (ADAPTIVE_WIDTH, "NodeSocketFloat", EDGE_THICKNESS),
    (ADAPTIVE_SLOT, "NodeSocketInt", 0),
    (ADAPTIVE_WEIGHT, "NodeSocketString", ADAPTIVE_WEIGHT_ATTR),
)


def build_fast_group(tree):
    """Wire MMT_Fast_Outline using GeometryToInstance + SetMaterial (0 mesh merge)."""
    nodes = tree.nodes
    links = tree.links
    nodes.clear()
    group_in = nodes.new("NodeGroupInput")
    group_in.location = (-1200.0, 0.0)
    group_out = nodes.new("NodeGroupOutput")
    group_out.location = (1180.0, 120.0)

    normal_node = mmt_compat.gn_node(nodes, "GeometryNodeInputNormal")
    offset_node = mmt_compat.gn_node(nodes, "GeometryNodeSetPosition")
    flip = mmt_compat.gn_node(nodes, "GeometryNodeFlipFaces")
    join = mmt_compat.gn_node(nodes, "GeometryNodeJoinGeometry")
    inst_base = mmt_compat.gn_node(nodes, "GeometryNodeGeometryToInstance")
    inst_shell = mmt_compat.gn_node(nodes, "GeometryNodeGeometryToInstance")
    if any(node is None for node in (normal_node, offset_node, flip, join, inst_base, inst_shell)):
        return False

    normal_node.location = (-780.0, 220.0)
    offset_node.location = (220.0, 220.0)
    flip.location = (420.0, 220.0)
    inst_base.location = (820.0, 260.0)
    inst_shell.location = (820.0, -40.0)
    join.location = (1000.0, 120.0)

    offset_socket = mmt_compat.gn_input(offset_node, "Offset", "Position")
    geometry_in = mmt_compat.gn_input(offset_node, "Geometry")
    normal_out = (mmt_compat.gn_output(normal_node, "True Normal")
                  or mmt_compat.gn_output(normal_node, "Normal"))
    if offset_socket is None or geometry_in is None or normal_out is None:
        return False

    unit_width = _math(tree, "MULTIPLY", (-520.0, 100.0),
                       a=group_in.outputs[ADAPTIVE_WIDTH], b_value=EDGE_VERTEX_SCALE)
    total = unit_width
    weight = _adaptive_weight(tree, group_in, (-780.0, -260.0))
    if weight is not None:
        total = _math(tree, "MULTIPLY", (-180.0, 60.0), a=unit_width, b=weight)
    cap = _math(tree, "MULTIPLY", (-180.0, 240.0), a=unit_width, b_value=SPEC_MAX_SCALE)
    total = _math(tree, "MINIMUM", (0.0, 140.0), a=total, b=cap)
    offset_vector = _vector(tree, "SCALE", (0.0, 300.0), a=normal_out, scale=total)

    links.new(group_in.outputs["Geometry"], geometry_in)
    links.new(mmt_compat.gn_output(offset_vector, "Vector"), offset_socket)
    links.new(mmt_compat.gn_output(offset_node, "Geometry"), mmt_compat.gn_input(flip, "Mesh"))
    shell = _adaptive_material_index(tree, group_in, mmt_compat.gn_output(flip, "Mesh"))
    if shell is None:
        return False

    # Hide zero-weight shell faces by swapping their material to hidden_edge_material()
    # instead of DeleteGeometry, avoiding any per-frame mesh topology rebuild.
    set_mat = mmt_compat.gn_node(nodes, "GeometryNodeSetMaterial")
    compare = mmt_compat.gn_node(nodes, "FunctionNodeCompare")
    if set_mat is not None and compare is not None and weight is not None:
        sm_geo = mmt_compat.gn_input(set_mat, "Geometry")
        sm_sel = mmt_compat.gn_input(set_mat, "Selection", kind="BOOLEAN")
        sm_mat = mmt_compat.gn_input(set_mat, "Material")
        sm_out = mmt_compat.gn_output(set_mat, "Geometry")
        res = mmt_compat.gn_output(compare, "Result", "BOOLEAN")
        op_a = mmt_compat.gn_input(compare, "A", kind="FLOAT")
        op_b = mmt_compat.gn_input(compare, "B", kind="FLOAT")
        if all(x is not None for x in (sm_geo, sm_sel, sm_mat, sm_out, res, op_a, op_b)):
            mmt_compat.set_value(compare, "data_type", "FLOAT")
            mmt_compat.set_value(compare, "operation", "LESS_EQUAL")
            compare.location = (420.0, -240.0)
            set_mat.location = (620.0, -120.0)
            op_b.default_value = ZERO_WEIGHT
            sm_mat.default_value = hidden_edge_material()
            links.new(weight, op_a)
            links.new(res, sm_sel)
            links.new(shell, sm_geo)
            shell = sm_out
        else:
            nodes.remove(set_mat)
            nodes.remove(compare)
    else:
        for n in (set_mat, compare):
            if n is not None:
                nodes.remove(n)

    base_geo_in = mmt_compat.gn_input(inst_base, "Geometry")
    base_inst_out = mmt_compat.gn_output(inst_base, "Instances")
    shell_geo_in = mmt_compat.gn_input(inst_shell, "Geometry")
    shell_inst_out = mmt_compat.gn_output(inst_shell, "Instances")
    if any(x is None for x in (base_geo_in, base_inst_out, shell_geo_in, shell_inst_out)):
        return False
    links.new(group_in.outputs["Geometry"], base_geo_in)
    links.new(shell, shell_geo_in)
    links.new(base_inst_out, join.inputs[0])
    links.new(shell_inst_out, join.inputs[0])

    output = mmt_compat.gn_output(join, "Geometry")
    sink = mmt_compat.gn_input(group_out, "Geometry")
    if output is None or sink is None:
        return False
    links.new(output, sink)
    return True


def _fast_shaped(tree):
    names = {getattr(node, "bl_idname", "") for node in tree.nodes}
    if not {"NodeGroupInput", "NodeGroupOutput", "GeometryNodeSetPosition",
            "GeometryNodeGeometryToInstance", "GeometryNodeJoinGeometry"} <= names:
        return False
    present = {getattr(socket, "name", "") for socket in mmt_compat.gn_sockets(tree, "INPUT")}
    return all(name in present for name, _kind, _default in FAST_INPUTS)


def fast_group():
    """The MMT_Fast_Outline instanced tree, created or upgraded in place; None if unusable."""
    if not mmt_compat.GN_HERE:
        return None
    tree = bpy.data.node_groups.get(FAST_GROUP)
    fresh = False
    if tree is not None and getattr(tree, "bl_idname", "") != mmt_compat.GN_TREE:
        return None
    if tree is None:
        try:
            tree = bpy.data.node_groups.new(FAST_GROUP, mmt_compat.GN_TREE)
        except Exception:
            return None
        fresh = True
    elif _fast_shaped(tree):
        try:
            if int(tree.get("mmt_version", 0)) >= FAST_VERSION:
                return tree
        except (TypeError, ValueError):
            pass
    mmt_compat.gn_socket(tree, "Geometry", "INPUT", "NodeSocketGeometry")
    for name, kind, default in FAST_INPUTS:
        mmt_compat.gn_socket(tree, name, "INPUT", kind, default)
    mmt_compat.gn_socket(tree, "Geometry", "OUTPUT", "NodeSocketGeometry")
    if not build_fast_group(tree):
        if fresh:
            try:
                bpy.data.node_groups.remove(tree)
            except Exception:
                pass
        return None
    try:
        tree["mmt_version"] = FAST_VERSION
    except Exception:
        pass
    return tree


def _fast_modifier(obj, group, thickness, slot):
    modifier = mmt_compat.nodes_modifier(obj, EDGE_MODIFIER, group)
    if modifier is None:
        return None
    mmt_compat.modifier_value(modifier, group, ADAPTIVE_WIDTH, max(1e-4, float(thickness)))
    mmt_compat.modifier_value(modifier, group, ADAPTIVE_SLOT, int(slot))
    return modifier


def set_thickness(obj, value=None):
    """Read or write the outline width of the hull this object carries."""
    modifier = getattr(obj, "modifiers", None)
    modifier = modifier.get(EDGE_MODIFIER) if modifier is not None else None
    if modifier is None:
        return None
    if mmt_compat.modifier_kind(modifier) == "NODES":
        group = mmt_compat.modifier_group(modifier)
        if group is None:
            return None
        return mmt_compat.modifier_value(modifier, group, ADAPTIVE_WIDTH, value)
    try:
        if value is None:
            return float(modifier.thickness)
        modifier.thickness = max(1e-4, float(value))
        return float(modifier.thickness)
    except (AttributeError, TypeError, ValueError):
        return None


def upgrade(objects=()):
    """Swap the Solidify hull of an older file for the adaptive one.

    The slots are already there (the modifier maps them the same way), so the
    modifier only has to be replaced and pointed at the same edge slot.
    """
    if not mmt_compat.GN_HERE or not adaptive_enabled():
        return 0
    group = adaptive_group()
    if group is None:
        return 0
    pool = list(objects) if objects else list(bpy.data.objects)
    changed = 0
    for obj in pool:
        modifiers = getattr(obj, "modifiers", None)
        if modifiers is None:
            continue
        modifier = modifiers.get(EDGE_MODIFIER)
        if modifier is None or mmt_compat.modifier_kind(modifier) != "SOLIDIFY":
            continue
        mesh = getattr(obj, "data", None)
        materials = list(getattr(mesh, "materials", ()) or ())
        try:
            base = int(obj.get(SLOT_KEY, 0))
        except (TypeError, ValueError):
            base = 0
        if base <= 0 or base > len(materials):
            base = max(1, len(materials) // 2)
        width = float(getattr(modifier, "thickness", EDGE_THICKNESS))
        _weight_group(obj)
        fresh = _adaptive_modifier(obj, group, width, base)
        if fresh is None:
            continue
        try:
            fresh.show_render = bool(modifier.show_render)
            fresh.show_viewport = bool(modifier.show_viewport)
        except Exception:
            pass
        try:
            modifiers.remove(modifier)
            fresh.name = EDGE_MODIFIER
        except Exception:
            continue
        obj[SLOT_KEY] = base
        obj[WEIGHT_VERSION_KEY] = EDGE_WEIGHT_VERSION
        changed += 1
    return changed


def _modifier_stale(obj, modifier, group, thickness, base):
    """True when the hull on ``obj`` no longer matches the wanted mode/values.

    An object keeps the modifier it was given until something rebuilds it, so
    every value that decides the look - mode, width, edge slot, group - has to
    be compared before the modifier is trusted.
    """
    try:
        if not modifier.show_viewport or not modifier.show_render:
            return True
    except AttributeError:
        return True
    kind = mmt_compat.modifier_kind(modifier)
    if group is not None:
        if kind != "NODES" or mmt_compat.modifier_group(modifier) is not group:
            return True
        want = max(1e-4, float(thickness))
        width = mmt_compat.modifier_value(modifier, group, ADAPTIVE_WIDTH, None)
        if width is None or abs(float(width) - want) > 1e-5:
            return True
        slot = mmt_compat.modifier_value(modifier, group, ADAPTIVE_SLOT, None)
        return slot is None or int(slot) != int(base)
    if kind != "SOLIDIFY":
        return True
    for name, want in (("thickness", max(1e-4, float(thickness))),
                       ("thickness_vertex_group", 0.0),
                       ("offset", 1.0),
                       ("material_offset", float(base))):
        have = getattr(modifier, name, None)
        if have is None or abs(float(have) - want) > 1e-5:
            return True
    if str(getattr(modifier, "vertex_group", "") or "") != EDGE_VERTEX_GROUP:
        return True
    if not bool(getattr(modifier, "use_flip_normals", False)):
        return True
    return bool(getattr(modifier, "use_rim", True))


def create(objects, thickness=EDGE_THICKNESS, soft_distance=False):
    added = 0
    cache = {}
    # one lookup for the whole batch: fast instanced GN first if enabled, then
    # adaptive GN if enabled (or soft_distance requested on a perspective camera),
    # else classic Solidify (with automatic Solidify fallback if needed).
    scene = getattr(bpy.context, "scene", None)
    use_fast = fast_enabled(scene)
    use_soft = bool(soft_distance) and not use_fast and camera_mode(scene) == "PERSP"
    group = fast_group() if use_fast else (adaptive_group() if (adaptive_enabled(scene) or use_soft) else None)
    for obj in objects or ():
        _progress.step(getattr(obj, 'name', ''))
        if getattr(obj, "type", "") != "MESH" or obj.data is None:
            continue
        mesh = obj.data
        existing = obj.modifiers.get(EDGE_MODIFIER)
        slots = mesh.materials
        try:
            base = int(obj.get(SLOT_KEY, 0))
        except (TypeError, ValueError):
            base = 0
        if base < 0 or base > len(slots):
            base = 0
        # the hull slots are appended after the model's own ones, so the sheet
        # test looks at the model's materials only
        source = list(slots)[:base] if base and len(slots) > base else list(slots)
        # a zero-thickness double-sided sheet (skirt panel, glove) gets no hull:
        # its copy would land on the front face and paint the part one flat
        # colour, which is the "skin turned solid" report
        if thin_sheet(mesh, source) and not has_closed_slot(mesh, source):
            if existing is not None:
                try:
                    obj.modifiers.remove(existing)
                except Exception as error:
                    print("[MikuMikuToon] dropping the hull of a sheet failed: %s" % error)
            if base:
                _pop_slots(obj)
                try:
                    del obj[SLOT_KEY]
                except Exception:
                    pass
            continue
        try:
            weight_version = int(obj.get(WEIGHT_VERSION_KEY, 0))
        except (TypeError, ValueError):
            weight_version = 0
        if (existing is not None and weight_version == EDGE_WEIGHT_VERSION
                and not _modifier_stale(obj, existing, group, thickness, base)):
            try:
                if getattr(existing, "use_quality_normals", False):
                    existing.use_quality_normals = False
            except Exception:
                pass
            continue
        # a second call must land on the same result, so the old hull is dropped
        # instead of being kept: a mode switch or a repaired tree only takes
        # effect when the modifier is rebuilt
        if existing is not None:
            try:
                obj.modifiers.remove(existing)
            except Exception as error:
                print("[MikuMikuToon] dropping a stale edge modifier failed: %s" % error)
        if base:
            _pop_slots(obj)
            try:
                del obj[SLOT_KEY]
            except Exception:
                pass
        base = list(slots)
        for index, material in enumerate(base):
            if material is None or str(material.name or "").startswith(EDGE_PREFIX):
                slots.append(None)
            elif slot_hidden(mesh, index, material):
                # 4.3.1: an open double-sided decal slot gets the shared
                # invisible hull, exactly like the PMX-flagged skips below
                slots.append(hidden_edge_material())
            else:
                # edge_material hands back the shared transparent material for
                # the parts whose hull must stay invisible, so the colour cache
                # of the visible parts is never rewritten
                slots.append(edge_material(material, cache))
        # the hull needs real per-vertex data in both modes: Solidify reads the
        # group, the GN tree reads the mmd_edge_weight attribute
        weighted = _weight_group(obj) is not None
        if group is not None and getattr(group, "name", "") == FAST_GROUP:
            modifier = _fast_modifier(obj, group, thickness, len(base))
        elif group is not None:
            try:
                if use_soft:
                    obj[SOFT_DISTANCE_KEY] = True
                elif SOFT_DISTANCE_KEY in obj:
                    del obj[SOFT_DISTANCE_KEY]
            except Exception:
                pass
            modifier = _adaptive_modifier(obj, group, thickness, len(base))
            if use_soft and modifier is not None:
                apply_soft_distance([obj], scene)
        else:
            modifier = None
        if modifier is None:
            modifier = obj.modifiers.new(EDGE_MODIFIER, "SOLIDIFY")
            modifier.thickness = max(1e-4, float(thickness))
            modifier.offset = 1.0
            modifier.use_flip_normals = True
            modifier.use_rim = False
            modifier.use_quality_normals = False
            # factor for zero group influence, NOT a floor over the weights: the
            # group already holds edge_weight * EDGE_VERTEX_SCALE (0.02), so 0.0
            # gives thickness 0.08 * 0.02 = 1.6 mm while 1.0 ignored the group
            # and ballooned the hull to the full 80 mm
            modifier.thickness_vertex_group = 0.0
            modifier.material_offset = len(base)
            if weighted:
                modifier.vertex_group = EDGE_VERTEX_GROUP
        obj[SLOT_KEY] = len(base)
        obj[WEIGHT_VERSION_KEY] = EDGE_WEIGHT_VERSION
        added += 1
    return added


def _pop_slots(obj):
    mesh = obj.data
    if mesh is None:
        return
    slots = mesh.materials
    try:
        count = int(obj.get(SLOT_KEY, 0))
    except (TypeError, ValueError):
        count = 0
    # hull slots are always None or an mmd_edge.* material, so a real material
    # at the end means the bookkeeping is off and popping stops before it
    limit = count if count > 0 else max(1, len(slots) // 2)
    popped = 0
    while popped < limit and len(slots):
        material = slots[len(slots) - 1]
        if material is not None and not str(material.name or "").startswith(EDGE_PREFIX):
            break
        slots.pop()
        popped += 1


def remove(objects=(), everywhere=False):
    pool = list(bpy.data.objects) if everywhere else objects
    targets = edge_objects(pool)
    removed = 0
    for obj in targets:
        _progress.step(getattr(obj, 'name', ''))
        modifier = obj.modifiers.get(EDGE_MODIFIER)
        if modifier is not None:
            try:
                obj.modifiers.remove(modifier)
                removed += 1
            except Exception as error:
                print("[MikuMikuToon] removing the edge preview modifier failed: %s" % error)
        group = obj.vertex_groups.get(EDGE_VERTEX_GROUP)
        if group is not None:
            try:
                obj.vertex_groups.remove(group)
            except Exception:
                pass
        _pop_slots(obj)
        try:
            del obj[SLOT_KEY]
        except Exception:
            pass
    for material in list(bpy.data.materials):
        if str(material.name or "").startswith(EDGE_PREFIX) and material.users == 0:
            try:
                bpy.data.materials.remove(material)
            except Exception:
                pass
    for gname in (ADAPTIVE_GROUP, FAST_GROUP):
        group = bpy.data.node_groups.get(gname)
        if group is not None and group.users == 0:
            try:
                bpy.data.node_groups.remove(group)
            except Exception:
                pass
    return removed

