import colorsys
import math
import traceback
import os
import time

import bpy
from mathutils import Vector

from . import mmt_compat
from . import mmt_layout


SHADING_GROUP = "MikuMikuToon_Shading"

#: T4: how much the rim follows the key light instead of a plain Fresnel ring.
#: 0.0 keeps the 4.1.5 look bit for bit, 1.0 leaves the rim only on the lit side.
RIM_LIGHT_MASK = "Rim Light Mask"
#: runtime vector socket the rim copies the key light direction from.  It is a
#: socket of its own instead of ``Shadow Light Position`` so the rim works with
#: Shadow Toon off, and so an EEVEE group still looks socket-less to code that
#: expects the shadow chain to add its socket (tests/test_t1_event_driven.py).
RIM_LIGHT_DIRECTION = "Rim Light Direction"
RIM_DIRECTION_LOW = 0.35
RIM_DIRECTION_HIGH = 0.75
#: T5: how hard the terminator band is pushed towards a warm
#: sub-surface look. 0.0 keeps the flat 4.1.5 linear midpoint.
SHADOW_SSS = "Shadow SSS"
SHADOW_SSS_DEFAULT = 0.30
SHADOW_SSS_SATURATION = 0.38
# Blender HSV hue: negative shifts red-peach skin mid-band gently toward rosy
# coral rather than muddy yellow-ochre.
SHADOW_SSS_HUE_SHIFT = -0.020
# Legacy fill sockets from 4.2-4.3.2 are still tolerated in _runtime_inputs()
# so opening an existing .blend does not retire its shading group.
_LEGACY_FILL_INPUTS = ("Fill Position", "Fill Color", "Fill Weight")
# Live GPU uniform attribute names: updating world[LIVE_*] pushes the active
# multi-light rig (up to 3 real lights, with #4+ aggregated into slot 3) to
# every EEVEE and Cycles material without dirtying node trees or triggering
# shader recompilation (~30-40x faster when dragging any light).
LIVE_LIGHT_ATTR = "mmt_live_light"
LIVE_LIGHT2_ATTR = "mmt_live_light2"
LIVE_LIGHT3_ATTR = "mmt_live_light3"
LIVE_LIGHT1_COL_ATTR = "mmt_live_light1_col"
LIVE_LIGHT2_COL_ATTR = "mmt_live_light2_col"
LIVE_LIGHT3_COL_ATTR = "mmt_live_light3_col"
LIVE_LIGHT_WEIGHTS_ATTR = "mmt_live_light_w"
LIVE_SHADOW_PARAMS_ATTR = "mmt_live_shadow_p"
LIVE_SHADOW_COL_ATTR = "mmt_live_shadow_col"
LIVE_STYLE_PARAMS_ATTR = "mmt_live_style_p"
LIVE_STUDIO_TINT_ATTR = "mmt_live_studio_t"
LIVE_V10_PARAMS_ATTR = "mmt_live_v10_p"
LIVE_V10_EXTRA_ATTR = "mmt_live_v10_e"
LIVE_ALL_ATTRS = (
    LIVE_LIGHT_ATTR, LIVE_LIGHT2_ATTR, LIVE_LIGHT3_ATTR,
    LIVE_LIGHT1_COL_ATTR, LIVE_LIGHT2_COL_ATTR, LIVE_LIGHT3_COL_ATTR,
    LIVE_LIGHT_WEIGHTS_ATTR,
    LIVE_SHADOW_PARAMS_ATTR, LIVE_SHADOW_COL_ATTR,
    LIVE_STYLE_PARAMS_ATTR, LIVE_STUDIO_TINT_ATTR,
    LIVE_V10_PARAMS_ATTR, LIVE_V10_EXTRA_ATTR,
)
LIVE_SHADOW_MARKER = "Shadow Toon Live Light Attr"
LIVE_MULTI_MARKER = "Shadow Toon Multi L2 Attr"
LIVE_RIM_MARKER = "Rim Live Light Attr"
LIVE_CYCLES_MARKER = "Cycles Live Light Attr"
LIVE_CYCLES_MULTI_MARKER = "Cycles Multi L2 Attr"
LIVE_SHADOW_PARAMS_MARKER = "Shadow Tint Live Params"
LIVE_SHADOW_COL_MARKER = "Shadow Tint Live Col"
LIVE_CYCLES_ENERGY_MARKER = "Cycles Live Shadow Params"
LIVE_CYCLES_SCOL_MARKER = "Cycles Live Shadow Col"
LIVE_STYLE_MARKER = "Studio Live Style Params"
LIVE_STUDIO_TINT_MARKER = "Studio Live Adaptive Params"
LIVE_CYCLES_STYLE_MARKER = "Cycles Live Style Params"
LIVE_OBJ_HEAD_ATTR = "mmt_head_local_fwd"
LIVE_OBJ_HEAD_MARKER = "Face SDF Obj Local Forward"
LIVE_HEAD_FWD_ATTR = "mmt_live_head_fwd"
LIVE_HEAD_FWD_MARKER = "Face SDF Live Head Attr"
MESH_REST_FRONT_ATTR = "mmt_face_rest_front"
SHADOW_MID = "Shadow Toon Mid"

#: Face SDF (Agent B): the anime face shadow comes from a signed distance field
#: instead of the geometric N.L.  Four optional ports, appended and defaulted so
#: an old .blend keeps its look: ``Use Face SDF`` 0.0 makes the MIX in the chain
#: an exact identity, so the 4.1.5 terminator is untouched until it is raised.
FACE_SDF = "Face SDF"
FACE_SDF_USE = "Use Face SDF"
HEAD_FORWARD = "Head Forward"
HEAD_RIGHT = "Head Right"
#: every node this chain owns starts with this, so a rebuilt chain can drop them
FACE_SDF_PREFIX = "Face SDF"
#: half width of the SDF terminator at Softness = 0 (~1.5px subpixel AA so a
#: hard cel edge stays crisp without screen-pixel staircasing); dragging
#: Shadow Softness > 0 smoothly widens the gradient via FACE_SDF_SOFTNESS_SCALE.
FACE_SDF_HALF = 0.0012
FACE_SDF_SOFTNESS_SCALE = 0.16
FACE_SDF_SSS_LOW = 0.0003
FACE_SDF_SSS_HIGH = 0.0036
FACE_SDF_DEFAULTS = (
    (FACE_SDF, "NodeSocketColor", (1.0, 1.0, 1.0, 1.0)),
    (FACE_SDF_USE, "NodeSocketFloat", 0.0),
    (HEAD_FORWARD, "NodeSocketVector", (0.0, -1.0, 0.0)),
    (HEAD_RIGHT, "NodeSocketVector", (1.0, 0.0, 0.0)),
)
#: bone names that stand for the head, matched loosely (case and affixes)
HEAD_BONE_HINTS = ("head", "\u982d", "\u5934")


INPUTS = (
    ("Base Color", "NodeSocketColor", (1.0, 1.0, 1.0, 1.0)),
    ("Hue", "NodeSocketColor", (1.0, 0.97, 0.93, 1.0)),
    ("Brightness", "NodeSocketFloat", 1.0),
    ("Specular Color", "NodeSocketColor", (1.0, 1.0, 1.0, 1.0)),
    ("Specular Strength", "NodeSocketFloat", 0.25),
    ("Specular Sharpness", "NodeSocketFloat", 0.55),
    ("Outline Color", "NodeSocketColor", (1.0, 0.88, 0.78, 1.0)),
    ("Outline Width", "NodeSocketFloat", 0.30),
    ("Outline Strength", "NodeSocketFloat", 0.0),
    ("Alpha", "NodeSocketFloat", 1.0),
    ("Base Alpha", "NodeSocketFloat", 1.0),

    ("Detail Normal", "NodeSocketVector", (0.0, 0.0, 1.0)),
    ("Detail Strength", "NodeSocketFloat", 0.0),
    ("Detail Sharpness", "NodeSocketFloat", 1.6),
    ("Detail Color", "NodeSocketColor", (1.0, 1.0, 1.0, 1.0)),


    ("Contrast", "NodeSocketFloat", 0.0),


    # appended, never inserted: the interface identifiers are handed out in
    # creation order, so a socket added in the middle renumbers every socket
    # after it and an old .blend would read Alpha's user value into Base Alpha.
    ("Rim Light Mask", "NodeSocketFloat", 0.5),

    # T5: appended, never inserted (interface identifiers are handed
    # out in creation order).
    # T5: appended, never inserted (interface identifiers are handed
    # out in creation order).
    (SHADOW_SSS, "NodeSocketFloat", SHADOW_SSS_DEFAULT),
    # Face SDF: appended last for the very same reason.  They are also added in
    # place by ensure_face_sdf_inputs(), so a live group gains them without a
    # rebuild and keeps every value the user tuned.
) + FACE_SDF_DEFAULTS

OUTPUTS = (
    ("Shading", "NodeSocketShader"),
    ("Color", "NodeSocketColor"),
)


LAYOUT = {

    "Group Inputs": (-1500, 800),
    "Group Outputs": (760, 380),

    "Brightness": (-1280, 800),
    "x Brightness": (-1060, 800),
    "x Hue": (-840, 800),
    "Contrast": (-620, 800),

    "Specular Edge": (-1280, 600),
    "Specular Sharpness": (-1060, 600),
    "x Specular Strength": (-840, 600),

    "Add Specular": (-620, 400),
    "Add Detail Normal": (-400, 400),
    "Main Shading": (-180, 400),

    "Geometry": (-1500, 140),
    "Detail Normal x View": (-1280, 140),
    "|N·V|": (-1060, 140),
    "1 - |N·V|": (-840, 140),
    "Detail Sharpness": (-620, 140),
    "x Detail Strength": (-400, 140),

    "Outline Edge": (-1280, -120),
    "1 - Outline Width": (-1060, -120),
    "Outline Width": (-620, -120),
    "x Outline Strength": (-400, -120),
    "Outline Light": (-180, -120),

    "Outline Mix": (40, 300),
    "Transparent": (40, 100),
    "Alpha Mix": (260, 300),
    "Transparent 2": (260, 60),
    "Base Alpha Mix": (480, 300),
}


PRESETS = (
    ("Toon Shading", {
        "Sphere Strength": 0.30,
        "Hue": (1.00, 0.992, 0.980, 1.0),
        "Brightness": 1.05,
        "Contrast": 0.24,
        "Specular Strength": 0.0,
        "Outline Color": (1.00, 0.88, 0.78, 1.0),
        "Outline Strength": 0.0,
    }),
    ("Cool", {
        "Sphere Strength": 0.30,
        "Hue": (0.97, 0.990, 1.028, 1.0),
        "Brightness": 1.05,
        "Contrast": 0.24,
        "Specular Strength": 0.0,
        "Outline Color": (0.82, 0.90, 1.00, 1.0),
        "Outline Strength": 0.0,
    }),
    ("Warm Night", {
        "Sphere Strength": 0.30,
        "Hue": (1.05, 0.975, 0.88, 1.0),
        "Brightness": 0.97,
        "Contrast": 0.24,
        "Specular Strength": 0.0,
        "Outline Color": (1.00, 0.74, 0.48, 1.0),
        "Outline Strength": 0.55,
    }),
)


def preset_names():
    return [name for name, _ in PRESETS]

def preset_values(index):
    if not 0 <= index < len(PRESETS):
        return "", {}
    name, values = PRESETS[index]
    return name, values


def _color_inputs(node):
    return [socket for socket in node.inputs if socket.type == "RGBA"]


def _color_output(node):
    return next((socket for socket in node.outputs if socket.type == "RGBA"),
                node.outputs[0])


def _factor_input(node):
    return next((socket for socket in node.inputs
                 if socket.name in {"Factor", "Fac"} and socket.type == "VALUE"),
                None)


def mix(nodes, blend_type, factor=1.0, label="", location=(0, 0)):
    node = nodes.new("ShaderNodeMix")
    node.data_type = "RGBA"
    node.blend_type = blend_type
    node.label = label
    node.location = location
    fac = _factor_input(node)
    if fac is not None:
        fac.default_value = float(factor)
    colors = _color_inputs(node)
    return (node, fac, colors[0] if colors else None,
            colors[1] if len(colors) > 1 else None, _color_output(node))


def math_node(nodes, operation, value=None, label="", location=(0, 0),
              clamp=False):
    node = nodes.new("ShaderNodeMath")
    node.operation = operation
    node.label = label
    node.location = location
    node.use_clamp = clamp
    if value is not None and len(node.inputs) > 1:
        node.inputs[1].default_value = float(value)
    return node


def combine(nodes, location, label=""):
    node = nodes.new("ShaderNodeCombineColor")
    node.mode = "RGB"
    node.location = location
    node.label = label
    return node


def ramp(nodes, location, elements, label=""):
    node = nodes.new("ShaderNodeValToRGB")
    node.location = location
    node.label = label
    color_ramp = node.color_ramp
    while len(color_ramp.elements) > 1:
        color_ramp.elements.remove(color_ramp.elements[-1])
    color_ramp.elements[0].position = elements[0][0]
    color_ramp.elements[0].color = elements[0][1]
    for position, color in elements[1:]:
        element = color_ramp.elements.new(position)
        element.color = color
    return node


def fresnel(nodes, ior, location, label=""):
    node = nodes.new("ShaderNodeFresnel")
    node.location = location
    node.label = label
    node.inputs["IOR"].default_value = ior
    return node


def soft_step(nodes, value_socket, centre_socket, width_socket, location,
              label=""):
    links = nodes.id_data.links
    width = math_node(nodes, "MAXIMUM", 0.02, "%s Width" % label,
                      (location[0] - 180, location[1] - 160))
    links.new(width_socket, width.inputs[0])
    offset = math_node(nodes, "SUBTRACT", None, "%s Offset" % label,
                       (location[0] - 180, location[1]))
    links.new(value_socket, offset.inputs[0])
    links.new(centre_socket, offset.inputs[1])
    step = math_node(nodes, "DIVIDE", None, label, location, clamp=True)
    links.new(offset.outputs[0], step.inputs[0])
    links.new(width.outputs[0], step.inputs[1])
    return step


def _set_hsv(node):
    if hasattr(node, "mode"):
        try:
            node.mode = "HSV"
        except Exception:
            pass


def shadow_sss_chain(nodes, links, sss, dark, lit, location, label=SHADOW_MID):
    """T5: midpoint colour -> HSV lift, the exact maths ``mid_colour()`` runs.

    Saturation becomes ``min(1, S * (1 + 0.45 * sss))`` and the hue rotates by
    ``0.05 * sss`` towards warm crimson.  ``sss`` is a socket (the ``Shadow SSS``
    group input), so both engines keep the band live while the value moves.
    """
    lx, ly = location
    base, _fac, low, high, out = mix(nodes, "MIX", 0.5, label, (lx, ly))
    for socket, value in ((low, dark), (high, lit)):
        if hasattr(value, "is_output"):
            links.new(value, socket)
        else:
            socket.default_value = value
    split = mmt_compat.new_node(nodes, "ShaderNodeSeparateColor", "ShaderNodeSeparateHSV")
    split.label = label + " HSV"
    split.location = (lx + 220, ly)
    _set_hsv(split)
    links.new(out, split.inputs[0])
    hue, sat, value = split.outputs[0], split.outputs[1], split.outputs[2]

    lift = math_node(nodes, "MULTIPLY", None, label + " Saturation Lift",
                     (lx + 420, ly - 140))
    links.new(sss, lift.inputs[0])
    lift.inputs[1].default_value = SHADOW_SSS_SATURATION

    boosted = math_node(nodes, "MULTIPLY_ADD", None, label + " Saturation",
                        (lx + 620, ly - 140))
    links.new(sat, boosted.inputs[0])
    links.new(lift.outputs[0], boosted.inputs[1])
    links.new(sat, boosted.inputs[2])

    clamped = math_node(nodes, "MINIMUM", None, label + " Saturation Clamp",
                        (lx + 820, ly - 140))
    links.new(boosted.outputs[0], clamped.inputs[0])
    clamped.inputs[1].default_value = 1.0

    shift = math_node(nodes, "MULTIPLY", None, label + " Hue Lift",
                      (lx + 420, ly - 320))
    links.new(sss, shift.inputs[0])
    shift.inputs[1].default_value = SHADOW_SSS_HUE_SHIFT

    turned = math_node(nodes, "ADD", None, label + " Hue", (lx + 620, ly - 320))
    links.new(hue, turned.inputs[0])
    links.new(shift.outputs[0], turned.inputs[1])

    wrapped = math_node(nodes, "WRAP", None, label + " Hue Wrap",
                        (lx + 820, ly - 320))
    links.new(turned.outputs[0], wrapped.inputs[0])
    wrapped.inputs[1].default_value = 1.0
    wrapped.inputs[2].default_value = 0.0

    combine = mmt_compat.new_node(nodes, "ShaderNodeCombineColor", "ShaderNodeCombineHSV")
    combine.label = label + " Colour"
    combine.location = (lx + 1040, ly)
    _set_hsv(combine)
    links.new(wrapped.outputs[0], combine.inputs[0])
    links.new(clamped.outputs[0], combine.inputs[1])
    links.new(value, combine.inputs[2])
    return combine.outputs[0]


DATA_DIR = "MikuMikuToonData"


def _input_names(group):
    return {socket.name for socket in mmt_compat.group_sockets(group, "INPUT")}


def _static_inputs():
    return {name for name, _kind, _default in INPUTS}


def _runtime_inputs():
    """sockets ``build_shadow_chain()`` adds at runtime.

    They are legal on the group but must NOT be required: a group is built bare
    and only gains them when a shadow chain is built.  Leaving them out of the
    allowed set made the next ``shading_group()`` call read a freshly built chain
    as a stale group -- it renamed the live group aside and rebuilt a bare one,
    dropping the chain and the light socket with it.
    """
    return {
        SHADOW_MASK_SOCKET, SHADOW_WARMTH_SOCKET, SHADOW_LIGHT_POSITION,
        RIM_LIGHT_DIRECTION, SURFACE_PBR_SOCKET,
        EF_KIND_SOCKET, EF_KIND_B_SOCKET, EF_KIND_C_SOCKET,
        EF_NORMAL_SOCKET, EF_NORMAL_MIX_SOCKET, EF_METAL_SOCKET,
        EF_AO_SOCKET, EF_EMIT_SOCKET,
        EF_HAIR_HL_SOCKET, EF_HAIR_FLOW_SOCKET,
        EF_ROUGHNESS_SOCKET, EF_REFLECT_SOCKET, EF_SOFT_NORMAL_SOCKET,
        EF_AUX_COLOR_SOCKET, EF_AUX_EXTRA_SOCKET,
        EF_LUT_DARK_SOCKET, EF_LUT_VALID_SOCKET,
    } | set(_LEGACY_FILL_INPUTS)


def stale_group(group):
    if group is None:
        return False
    present = _input_names(group)
    if _static_inputs() - present:
        return True
    return bool(present - (_static_inputs() | _runtime_inputs()))


def _retire(group):
    _invalidate_light()
    present = _input_names(group)
    missing = sorted(_static_inputs() - present)
    extra = sorted(present - (_static_inputs() | _runtime_inputs()))
    try:
        group.use_fake_user = False
    except Exception:
        pass
    group.name = SHADING_GROUP + "_old"
    print("[MikuMikuToon] the toon group is from an older version (missing %s | extra %s); renaming it aside and rebuilding a new group"
          % ("、".join(missing) or "none", "、".join(extra) or "none"))


def _interface_values(group):
    """defaults a rebuild must carry over (red line 3: never lose a tuned value)"""
    values = {}
    for socket in mmt_compat.group_sockets(group, "INPUT"):
        try:
            value = socket.default_value
        except Exception:
            continue
        values[socket.name] = tuple(value) if hasattr(value, "__len__") else float(value)
    return values


def _restore_values(group, values):
    for socket in mmt_compat.group_sockets(group, "INPUT"):
        if socket.name not in values:
            continue
        try:
            socket.default_value = values[socket.name]
        except Exception:
            pass


def _repoint(old, new):
    """material group nodes keep pointing at the retired tree unless they follow"""
    moved = 0
    for material in bpy.data.materials:
        tree = getattr(material, "node_tree", None)
        if tree is None:
            continue
        for node in tree.nodes:
            if node.bl_idname == "ShaderNodeGroup" and node.node_tree is old:
                node.node_tree = new
                moved += 1
    return moved


def shading_group():
    group = bpy.data.node_groups.get(SHADING_GROUP)
    if group is not None and len(group.nodes):
        # Face SDF: add the four ports in place *before* the staleness test, or
        # an older group would read as stale and be retired (losing its shadow
        # chain) instead of migrated.
        ensure_face_sdf_inputs(group)
        ensure_endfield_inputs(group)
    if group is not None and len(group.nodes) and stale_group(group):
        # a group from an older version is rebuilt, not patched: the rim gate is
        # a whole node chain, not one socket.  The interface defaults survive the
        # rebuild and the material nodes are moved onto the new group, so a user
        # who opened an old .blend keeps every value they tuned.
        values = _interface_values(group)
        _retire(group)
        rebuilt = build_shading_group()
        if rebuilt is not None:
            _restore_values(rebuilt, values)
            _repoint(group, rebuilt)
            if group.users == 0:
                try:
                    bpy.data.node_groups.remove(group)
                except Exception:
                    pass
            # a rebuilt group is bare: with Shadow Toon on, the shadow chain and
            # the two runtime ports it owns must come back immediately, or an
            # old .blend loses Shadow Mask / Shadow Light Position on first load.
            scene = getattr(bpy.context, "scene", None)
            if scene is not None and bool(getattr(scene, "mmt_shadow_toon", False)):
                shadow_refresh(scene)
        group = rebuilt
    if group is not None and len(group.nodes):
        if not is_modular_group(group):
            upgrade_modular_group(group, getattr(bpy.context, "scene", None))
        return group
    return build_shading_group()


# -------------------------------------------- Modular Sub-NodeGroups (4.3.4+)
SUB_PREFIX = "MMT_Sub_"
SUB_LIVE_LIGHT = "MMT_Sub_LiveLight"
SUB_BASE_COLOR = "MMT_Sub_BaseColor"
SUB_RIM_LIGHT = "MMT_Sub_RimLight"
SUB_FACE_SDF = "MMT_Sub_FaceSDF"
SUB_EXTRA_LIGHT = "MMT_Sub_ExtraLight"
SUB_MULTI_LIGHT = "MMT_Sub_MultiLight"
SUB_SHADOW_TINT = "MMT_Sub_ShadowTint"
SUB_TOON_SHADOW = "MMT_Sub_ToonShadow"
SUB_STUDIO_PBR = "MMT_Sub_StudioPBR"

MODULAR_BASE_NODE = "MMT_Base_Color_Stage"
MODULAR_SHADOW_NODE = "MMT_Toon_Shadow_Stage"
MODULAR_STUDIO_NODE = "MMT_Studio_PBR_Stage"
MODULAR_RIM_NODE = "MMT_Rim_Light_Stage"
MODULAR_ENDFIELD_NODE = "MMT_Endfield_Stage"
EF_KIND_SOCKET = "EF Kind"
EF_KIND_B_SOCKET = "EF Kind B"
EF_NORMAL_SOCKET = "EF Normal"
EF_NORMAL_MIX_SOCKET = "EF Normal Mix"
EF_METAL_SOCKET = "EF Metal"
EF_AO_SOCKET = "EF AO"
EF_EMIT_SOCKET = "EF Emit"
EF_HAIR_HL_SOCKET = "EF Hair HL"
EF_HAIR_FLOW_SOCKET = "EF Hair Flow"
EF_KIND_C_SOCKET = "EF Kind C"
EF_ROUGHNESS_SOCKET = "EF Roughness"
EF_REFLECT_SOCKET = "EF Reflectivity"
EF_SOFT_NORMAL_SOCKET = "EF Soft Normal"
EF_AUX_COLOR_SOCKET = "EF Aux Color"
EF_AUX_EXTRA_SOCKET = "EF Aux Extra"
EF_LUT_DARK_SOCKET = "EF LUT Dark"
EF_LUT_VALID_SOCKET = "EF LUT Valid"


def _set_socket_default(socket, value):
    if socket is None or value is None or not hasattr(socket, "default_value"):
        return
    try:
        socket.default_value = value
    except Exception:
        pass


def _build_sub_group(name, inputs, outputs, builder, rebuild=False):
    """Create or reuse a clean framed MMT_Sub_* shader node group."""
    group = bpy.data.node_groups.get(name)
    if group is not None and len(group.nodes) and not rebuild:
        present_in = {s.name for s in mmt_compat.group_sockets(group, "INPUT")}
        present_out = {s.name for s in mmt_compat.group_sockets(group, "OUTPUT")}
        want_in = {item[0] for item in inputs}
        want_out = {item[0] for item in outputs}
        if want_in <= present_in and want_out <= present_out:
            return group
    if group is None:
        group = bpy.data.node_groups.new(name, "ShaderNodeTree")
    else:
        group.nodes.clear()
        _TINT_NODES["key"] = None
        _TINT_NODES["items"] = []
    present_in = {s.name for s in mmt_compat.group_sockets(group, "INPUT")}
    for sname, skind, default in inputs:
        if sname not in present_in:
            mmt_compat.add_group_socket(group, sname, "INPUT", skind)
        sock = next((s for s in mmt_compat.group_sockets(group, "INPUT")
                     if s.name == sname), None)
        _set_socket_default(sock, default)
    present_out = {s.name for s in mmt_compat.group_sockets(group, "OUTPUT")}
    for sname, skind in outputs:
        if sname not in present_out:
            mmt_compat.add_group_socket(group, sname, "OUTPUT", skind)
    builder(group)
    return group


def _mix_vector(tree, fac_sock, vec_a, vec_b, label, location):
    """Pick between *vec_a* (fac=0) and *vec_b* (fac=1) with runtime probing."""
    nodes, links = tree.nodes, tree.links
    lx, ly = location
    node = mmt_compat.gn_node(nodes, "ShaderNodeMix")
    if node is not None and hasattr(node, "data_type"):
        try:
            node.data_type = "VECTOR"
            node.label = label
            node.location = location
            fac = next((s for s in node.inputs if s.enabled and s.type == "VALUE"), None)
            vecs = [s for s in node.inputs if s.enabled and s.type == "VECTOR"]
            out = next((s for s in node.outputs if s.enabled and s.type == "VECTOR"), None)
            if fac is not None and len(vecs) >= 2 and out is not None:
                links.new(fac_sock, fac)
                links.new(vec_a, vecs[0])
                links.new(vec_b, vecs[1])
                return [node], out
        except Exception:
            pass
        nodes.remove(node)
    # Portable fallback for Blender builds without ShaderNodeMix VECTOR mode.
    inv = math_node(nodes, "SUBTRACT", None, label + " Inv", (lx, ly - 90))
    inv.inputs[0].default_value = 1.0
    links.new(fac_sock, inv.inputs[1])
    sa = nodes.new("ShaderNodeVectorMath")
    sa.operation = "SCALE"
    sa.label = label + " A"
    sa.location = (lx + 160, ly - 90)
    links.new(vec_a, sa.inputs[0])
    links.new(inv.outputs[0], sa.inputs["Scale"])
    sb = nodes.new("ShaderNodeVectorMath")
    sb.operation = "SCALE"
    sb.label = label + " B"
    sb.location = (lx + 160, ly + 60)
    links.new(vec_b, sb.inputs[0])
    links.new(fac_sock, sb.inputs["Scale"])
    add = nodes.new("ShaderNodeVectorMath")
    add.operation = "ADD"
    add.label = label
    add.location = (lx + 340, ly)
    links.new(sa.outputs["Vector"], add.inputs[0])
    links.new(sb.outputs["Vector"], add.inputs[1])
    return [inv, sa, sb, add], add.outputs["Vector"]


def _clamp_float(nodes, links, value_sock, lo, hi, label, location):
    """Clamp *value_sock* to [lo, hi] using ShaderNodeClamp when available."""
    node = mmt_compat.gn_node(nodes, "ShaderNodeClamp")
    if node is not None:
        node.label = label
        node.location = location
        try:
            node.clamp_type = "MINMAX"
        except Exception:
            pass
        links.new(value_sock, node.inputs[0])
        node.inputs[1].default_value = float(lo)
        node.inputs[2].default_value = float(hi)
        return [node], node.outputs[0]
    lx, ly = location
    c_lo = math_node(nodes, "MAXIMUM", lo, label + " Lo", (lx, ly))
    links.new(value_sock, c_lo.inputs[0])
    c_hi = math_node(nodes, "MINIMUM", hi, label + " Hi", (lx + 160, ly))
    links.new(c_lo.outputs[0], c_hi.inputs[0])
    return [c_lo, c_hi], c_hi.outputs[0]


def _hsv_shift_node(nodes, links, color_sock, sss_sock, label, location):
    """Apply T5 warm SSS shift: Hue +0.05*sss, Sat *(1+0.45*sss) in 3 nodes."""
    lx, ly = location
    hsv = mmt_compat.gn_node(nodes, "ShaderNodeHueSaturation")
    if hsv is not None:
        hue = math_node(nodes, "MULTIPLY_ADD", SHADOW_SSS_HUE_SHIFT,
                        label + " Hue", (lx, ly + 70))
        hue.inputs[2].default_value = 0.5
        links.new(sss_sock, hue.inputs[0])

        sat = math_node(nodes, "MULTIPLY_ADD", SHADOW_SSS_SATURATION,
                        label + " Sat", (lx, ly - 90))
        sat.inputs[2].default_value = 1.0
        links.new(sss_sock, sat.inputs[0])

        hsv.label = label + " Colour"
        hsv.location = (lx + 210, ly)
        hsv.inputs["Value"].default_value = 1.0
        hsv.inputs["Fac"].default_value = 1.0
        links.new(hue.outputs[0], hsv.inputs["Hue"])
        links.new(sat.outputs[0], hsv.inputs["Saturation"])
        links.new(color_sock, hsv.inputs["Color"])
        return [hue, sat, hsv], hsv.outputs[0]
    # Fallback to explicit HSV chain if Hue/Saturation node is absent.
    out = shadow_sss_chain(nodes, links, sss_sock, color_sock, color_sock, location, label)
    return [], out


def sub_live_light_group(rebuild=False):
    """Shared 4-node helper: live VIEW_LAYER main light with port fallback."""
    def _build(group):
        nodes, links = group.nodes, group.links
        src = nodes.new("NodeGroupInput")
        src.location = (-560, 0)
        out = nodes.new("NodeGroupOutput")
        out.location = (460, 0)
        attr_node, attr_out = mmt_compat.live_vector_node(
            group, LIVE_LIGHT_ATTR, LIVE_SHADOW_MARKER, (-340, 120))
        if attr_node is None or attr_out is None:
            links.new(src.outputs["Fallback Light"], out.inputs["Light Position"])
            return
        length = nodes.new("ShaderNodeVectorMath")
        length.operation = "LENGTH"
        length.label = "Live Light Length"
        length.location = (-140, 120)
        links.new(attr_out, length.inputs[0])

        flag = math_node(nodes, "GREATER_THAN", 0.001, "Has Live Light", (40, 120))
        links.new(length.outputs["Value"], flag.inputs[0])

        pick_nodes, picked = _mix_vector(
            group, flag.outputs[0], src.outputs["Fallback Light"], attr_out,
            "Select Live Light", (220, 40))
        links.new(picked, out.inputs["Light Position"])
        mmt_layout.frame(group, "实时主光 (GPU Uniform / 端口回退)",
                         [attr_node, length, flag] + pick_nodes,
                         color=mmt_layout.FRAME_LIGHT)

    return _build_sub_group(
        SUB_LIVE_LIGHT,
        (("Fallback Light", "NodeSocketVector", (0.0, 300.0, -400.0)),),
        (("Light Position", "NodeSocketVector"),),
        _build,
        rebuild=rebuild,
    )


def sub_base_color_group(rebuild=False):
    """Stage 1: Base Color x Brightness x Hue x Contrast + Specular + Detail Normal."""
    def _build(group):
        nodes, links = group.nodes, group.links
        src = nodes.new("NodeGroupInput")
        src.location = (-920, 40)
        out = nodes.new("NodeGroupOutput")
        out.location = (880, 180)

        # Frame 1: Base brightness / hue / contrast
        level = combine(nodes, (-640, 260), "Brightness RGB")
        for ch in ("Red", "Green", "Blue"):
            links.new(src.outputs["Brightness"], level.inputs[ch])
        bright, _, ba, bb, bright_out = mix(nodes, "MULTIPLY", 1.0, "x Brightness", (-420, 260))
        links.new(src.outputs["Base Color"], ba)
        links.new(level.outputs["Color"], bb)

        tinted, _, ta, tb, tint_out = mix(nodes, "MULTIPLY", 1.0, "x Hue", (-200, 260))
        links.new(bright_out, ta)
        links.new(src.outputs["Hue"], tb)

        contrast, cfac, ca, cb, contrast_out = mix(nodes, "MULTIPLY", 1.0, "Contrast", (20, 260))
        links.new(tint_out, ca)
        links.new(tint_out, cb)
        links.new(src.outputs["Contrast"], cfac)
        mmt_layout.frame(group, "① 基础明暗与色相", [level, bright, tinted, contrast],
                         color=mmt_layout.FRAME_COLOR)

        # Frame 2: Specular highlight
        spec_bsdf = nodes.new("ShaderNodeBsdfDiffuse")
        spec_bsdf.label = "Specular Light"
        spec_bsdf.location = (-640, -60)
        spec_rgb = nodes.new("ShaderNodeShaderToRGB")
        spec_rgb.label = "Specular to RGB"
        spec_rgb.location = (-440, -60)
        spec_bw = nodes.new("ShaderNodeRGBToBW")
        spec_bw.label = "Specular Luma"
        spec_bw.location = (-240, -60)
        links.new(spec_bsdf.outputs[0], spec_rgb.inputs[0])
        links.new(spec_rgb.outputs["Color"], spec_bw.inputs[0])
        spec_pow = math_node(nodes, "POWER", 0.55, "Specular Sharpness", (-40, -60), clamp=True)
        links.new(spec_bw.outputs[0], spec_pow.inputs[0])
        links.new(src.outputs["Specular Sharpness"], spec_pow.inputs[1])
        spec_mul = math_node(nodes, "MULTIPLY", None, "x Specular Strength", (160, -60), clamp=True)
        links.new(spec_pow.outputs[0], spec_mul.inputs[0])
        links.new(src.outputs["Specular Strength"], spec_mul.inputs[1])

        lit, lit_fac, lit_a, lit_b, lit_out = mix(nodes, "ADD", 0.0, "Add Specular", (380, 180))
        links.new(contrast_out, lit_a)
        links.new(src.outputs["Specular Color"], lit_b)
        links.new(spec_mul.outputs[0], lit_fac)
        mmt_layout.frame(group, "② 高光叠加 Specular",
                         [spec_bsdf, spec_rgb, spec_bw, spec_pow, spec_mul, lit],
                         color=mmt_layout.FRAME_LIGHT)

        # Frame 3: Detail normal view highlight
        geo = nodes.new("ShaderNodeNewGeometry")
        geo.location = (-640, -340)
        ddot = nodes.new("ShaderNodeVectorMath")
        ddot.operation = "DOT_PRODUCT"
        ddot.label = "Detail Normal · View"
        ddot.location = (-440, -340)
        links.new(src.outputs["Detail Normal"], ddot.inputs[0])
        links.new(geo.outputs["Incoming"], ddot.inputs[1])
        dabs = math_node(nodes, "ABSOLUTE", None, "|N·V|", (-240, -340))
        links.new(ddot.outputs["Value"], dabs.inputs[0])
        dface = math_node(nodes, "SUBTRACT", None, "1 - |N·V|", (-60, -340))
        dface.inputs[0].default_value = 1.0
        links.new(dabs.outputs[0], dface.inputs[1])
        dpow = math_node(nodes, "POWER", None, "Detail Sharpness", (120, -340), clamp=True)
        links.new(dface.outputs[0], dpow.inputs[0])
        links.new(src.outputs["Detail Sharpness"], dpow.inputs[1])
        dmul = math_node(nodes, "MULTIPLY", None, "x Detail Strength", (320, -340), clamp=True)
        links.new(dpow.outputs[0], dmul.inputs[0])
        links.new(src.outputs["Detail Strength"], dmul.inputs[1])

        detailed, dfac, da, db, detailed_out = mix(
            nodes, "ADD", 0.0, "Add Detail Normal", (620, 180))
        links.new(lit_out, da)
        links.new(src.outputs["Detail Color"], db)
        links.new(dmul.outputs[0], dfac)
        mmt_layout.frame(group, "③ 法线细节 Detail Normal",
                         [geo, ddot, dabs, dface, dpow, dmul, detailed],
                         color=mmt_layout.FRAME_MULTI)

        links.new(detailed_out, out.inputs["Color"])

    return _build_sub_group(
        SUB_BASE_COLOR,
        (
            ("Base Color", "NodeSocketColor", (0.8, 0.8, 0.8, 1.0)),
            ("Hue", "NodeSocketColor", (1.0, 0.992, 0.980, 1.0)),
            ("Brightness", "NodeSocketFloat", 1.05),
            ("Contrast", "NodeSocketFloat", 0.24),
            ("Specular Color", "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
            ("Specular Sharpness", "NodeSocketFloat", 0.55),
            ("Specular Strength", "NodeSocketFloat", 0.0),
            ("Detail Color", "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
            ("Detail Normal", "NodeSocketVector", (0.0, 0.0, 1.0)),
            ("Detail Sharpness", "NodeSocketFloat", 1.6),
            ("Detail Strength", "NodeSocketFloat", 0.0),
        ),
        (("Color", "NodeSocketColor"),),
        _build,
        rebuild=rebuild,
    )


def sub_rim_light_group(rebuild=False):
    """Stage 3: Fresnel outline rim gated by key-light half-Lambert direction."""
    live_grp = sub_live_light_group(rebuild=rebuild)

    def _build(group):
        nodes, links = group.nodes, group.links
        src = nodes.new("NodeGroupInput")
        src.location = (-960, 0)
        out = nodes.new("NodeGroupOutput")
        out.location = (760, 20)

        # Frame 1: Fresnel outline silhouette
        edge = fresnel(nodes, 2.0, (-660, 220), "Outline Edge")
        start = math_node(nodes, "SUBTRACT", None, "1 - Outline Width", (-660, 40))
        start.inputs[0].default_value = 1.0
        links.new(src.outputs["Outline Width"], start.inputs[1])
        width = math_node(nodes, "MAXIMUM", 0.02, "Width Floor", (-460, 40))
        links.new(src.outputs["Outline Width"], width.inputs[0])
        offset = math_node(nodes, "SUBTRACT", None, "Edge Offset", (-460, 220))
        links.new(edge.outputs["Fac"], offset.inputs[0])
        links.new(start.outputs[0], offset.inputs[1])
        shape = math_node(nodes, "DIVIDE", None, "Outline Width", (-260, 160), clamp=True)
        links.new(offset.outputs[0], shape.inputs[0])
        links.new(width.outputs[0], shape.inputs[1])
        level = math_node(nodes, "MULTIPLY", None, "x Outline Strength", (-60, 160), clamp=True)
        links.new(shape.outputs[0], level.inputs[0])
        links.new(src.outputs["Outline Strength"], level.inputs[1])
        mmt_layout.frame(group, "① 菲涅尔轮廓边缘",
                         [edge, start, width, offset, shape, level],
                         color=mmt_layout.FRAME_RIM)

        # Frame 2: Light-direction gate (1 - (1 - dir) * mask == Mix(mask, 1.0, dir))
        live = nodes.new("ShaderNodeGroup")
        live.node_tree = live_grp
        live.label = LIVE_RIM_MARKER
        live.location = (-660, -240)
        links.new(src.outputs[RIM_LIGHT_DIRECTION], live.inputs["Fallback Light"])

        geo = nodes.new("ShaderNodeNewGeometry")
        geo.location = (-660, -400)
        lvec = nodes.new("ShaderNodeVectorMath")
        lvec.operation = "SUBTRACT"
        lvec.label = "Rim Light Vector"
        lvec.location = (-440, -240)
        links.new(live.outputs["Light Position"], lvec.inputs[0])
        links.new(geo.outputs["Position"], lvec.inputs[1])

        lunit = nodes.new("ShaderNodeVectorMath")
        lunit.operation = "NORMALIZE"
        lunit.label = "Rim Light Unit"
        lunit.location = (-260, -240)
        links.new(lvec.outputs["Vector"], lunit.inputs[0])

        ldot = nodes.new("ShaderNodeVectorMath")
        ldot.operation = "DOT_PRODUCT"
        ldot.label = "Rim Light Dot"
        ldot.location = (-80, -240)
        links.new(lunit.outputs["Vector"], ldot.inputs[0])
        links.new(geo.outputs["Normal"], ldot.inputs[1])

        lwrap = math_node(nodes, "MULTIPLY_ADD", 0.5, "Rim Light Wrap", (100, -240))
        lwrap.inputs[2].default_value = 0.5
        links.new(ldot.outputs["Value"], lwrap.inputs[0])

        ldir = nodes.new("ShaderNodeMapRange")
        ldir.label = "Rim Light Direction"
        ldir.location = (280, -240)
        ldir.data_type = "FLOAT"
        ldir.interpolation_type = "SMOOTHSTEP"
        ldir.clamp = True
        ldir.inputs[1].default_value = RIM_DIRECTION_LOW
        ldir.inputs[2].default_value = RIM_DIRECTION_HIGH
        ldir.inputs[3].default_value = 0.0
        ldir.inputs[4].default_value = 1.0
        links.new(lwrap.outputs[0], ldir.inputs[0])

        gate_mix = mix_float(group, "Rim Light Gate", (480, -200), factor=0.0)
        gate_node, gfac, ga, gb, gate_out = gate_mix
        ga.default_value = 1.0
        links.new(src.outputs[RIM_LIGHT_MASK], gfac)
        links.new(ldir.outputs[0], gb)
        mmt_layout.frame(group, "② 逆光方向门控",
                         [live, geo, lvec, lunit, ldot, lwrap, ldir, gate_node],
                         color=mmt_layout.FRAME_LIGHT)

        gated = math_node(nodes, "MULTIPLY", None, "x Rim Light Gate", (520, 120), clamp=True)
        links.new(level.outputs[0], gated.inputs[0])
        links.new(gate_out, gated.inputs[1])

        rim_emit = nodes.new("ShaderNodeEmission")
        rim_emit.label = "Outline Light"
        rim_emit.location = (520, -40)
        rim_emit.inputs["Strength"].default_value = 1.0
        links.new(src.outputs["Outline Color"], rim_emit.inputs["Color"])

        links.new(gated.outputs[0], out.inputs["Rim Factor"])
        links.new(rim_emit.outputs["Emission"], out.inputs["Rim Shader"])

    return _build_sub_group(
        SUB_RIM_LIGHT,
        (
            ("Outline Color", "NodeSocketColor", (1.0, 0.88, 0.78, 1.0)),
            ("Outline Width", "NodeSocketFloat", 0.35),
            ("Outline Strength", "NodeSocketFloat", 0.0),
            (RIM_LIGHT_MASK, "NodeSocketFloat", 0.5),
            (RIM_LIGHT_DIRECTION, "NodeSocketVector", (0.0, 300.0, -400.0)),
        ),
        (
            ("Rim Factor", "NodeSocketFloat"),
            ("Rim Shader", "NodeSocketShader"),
        ),
        _build,
        rebuild=rebuild,
    )


def _resolve_live_head_axes(tree, fallback_fwd, fallback_right, location=(-1280, 0)):
    """Resolve world-space horizontal (Head Forward, Head Right) on the GPU.

    Priority chain before transforming ``OBJECT -> WORLD``:
      1. Per-object ``mmt_head_local_fwd`` via ``ShaderNodeAttribute(OBJECT)``
         (used when 2+ Face SDF characters need independent bone animation);
      2. Scene/World ``mmt_live_head_fwd`` via ``ShaderNodeAttribute(VIEW_LAYER)``
         (used for single-character scenes so animating bones only tags World and
         NEVER triggers a second pass of 70k-vertex Armature / Outline modifiers!);
      3. Static ``fallback_fwd`` / ``fallback_right`` ports (legacy .blend files
         or port-driven unit tests).

    Both GPU paths go through ``VectorTransform(OBJECT -> WORLD)``, so rotating a
    root Empty, Armature, or Mesh turns the Face SDF shadow with zero frame lag
    and zero shader recompilation.
    Returns ``(created_nodes, eff_fwd_socket, eff_right_socket)``.
    """
    if not _object_attr_supported():
        return [], fallback_fwd, fallback_right
    lx, ly = location
    attr_node, attr_vec = mmt_compat.object_vector_node(
        tree, LIVE_OBJ_HEAD_ATTR, LIVE_OBJ_HEAD_MARKER, (lx, ly + 80))
    if attr_node is None or attr_vec is None:
        return [], fallback_fwd, fallback_right
    nodes, links = tree.nodes, tree.links
    vt = mmt_compat.gn_node(nodes, "ShaderNodeVectorTransform")
    sep = mmt_compat.gn_node(nodes, "ShaderNodeSeparateXYZ")
    comb = mmt_compat.gn_node(nodes, "ShaderNodeCombineXYZ")
    if vt is None or sep is None or comb is None:
        for n in (attr_node, vt, sep, comb):
            if n is not None:
                try:
                    nodes.remove(n)
                except Exception:
                    pass
        return [], fallback_fwd, fallback_right

    created = [attr_node]
    local_vec = attr_vec

    # Single-character zero-mesh-tag channel: VIEW_LAYER world["mmt_live_head_fwd"].
    # Per-object attribute takes precedence whenever non-zero (multi-character scenes).
    if _live_attr_supported():
        live_node, live_vec = mmt_compat.live_vector_node(
            tree, LIVE_HEAD_FWD_ATTR, LIVE_HEAD_FWD_MARKER, (lx, ly - 100))
        if live_node is not None and live_vec is not None:
            created.append(live_node)
            olen = nodes.new("ShaderNodeVectorMath")
            olen.operation = "LENGTH"
            olen.label = "Face SDF Obj Override Len"
            olen.location = (lx + 140, ly + 180)
            links.new(attr_vec, olen.inputs[0])
            created.append(olen)

            has_obj = math_node(nodes, "GREATER_THAN", 0.001, "Face SDF Has Obj Override",
                                (lx + 280, ly + 180))
            links.new(olen.outputs["Value"], has_obj.inputs[0])
            created.append(has_obj)

            pick_nodes, picked_local = _mix_vector(
                tree, has_obj.outputs[0], live_vec, attr_vec,
                "Face SDF Local Pick", (lx + 160, ly + 20))
            created.extend(pick_nodes)
            local_vec = picked_local

    vlen = nodes.new("ShaderNodeVectorMath")
    vlen.operation = "LENGTH"
    vlen.label = "Face SDF Obj Len"
    vlen.location = (lx + 340, ly + 260)
    links.new(local_vec, vlen.inputs[0])
    created.append(vlen)

    has_attr = math_node(nodes, "GREATER_THAN", 0.001, "Face SDF Has Obj Attr",
                         (lx + 480, ly + 260))
    links.new(vlen.outputs["Value"], has_attr.inputs[0])
    created.append(has_attr)

    vt.label = "Face SDF Obj To World"
    vt.location = (lx + 340, ly + 40)
    try:
        vt.vector_type = "VECTOR"
        vt.convert_from = "OBJECT"
        vt.convert_to = "WORLD"
    except Exception:
        pass
    vt_in = mmt_compat.gn_input(vt, "Vector") or vt.inputs[0]
    vt_out = mmt_compat.gn_output(vt, "Vector") or vt.outputs[0]
    links.new(local_vec, vt_in)
    created.append(vt)

    flat = nodes.new("ShaderNodeVectorMath")
    flat.operation = "MULTIPLY"
    flat.label = "Face SDF Obj XY"
    flat.location = (lx + 500, ly + 40)
    flat.inputs[1].default_value = (1.0, 1.0, 0.0)
    links.new(vt_out, flat.inputs[0])
    created.append(flat)

    xy_len = nodes.new("ShaderNodeVectorMath")
    xy_len.operation = "LENGTH"
    xy_len.label = "Face SDF Obj XY Len"
    xy_len.location = (lx + 660, ly + 260)
    links.new(flat.outputs["Vector"], xy_len.inputs[0])
    created.append(xy_len)

    has_xy = math_node(nodes, "GREATER_THAN", 0.001, "Face SDF Obj XY Valid",
                       (lx + 800, ly + 260))
    links.new(xy_len.outputs["Value"], has_xy.inputs[0])
    created.append(has_xy)

    use_obj = math_node(nodes, "MULTIPLY", None, "Face SDF Use Obj Axes",
                        (lx + 960, ly + 260))
    links.new(has_attr.outputs[0], use_obj.inputs[0])
    links.new(has_xy.outputs[0], use_obj.inputs[1])
    created.append(use_obj)

    obj_fwd = nodes.new("ShaderNodeVectorMath")
    obj_fwd.operation = "NORMALIZE"
    obj_fwd.label = "Face SDF Obj Forward"
    obj_fwd.location = (lx + 660, ly + 40)
    links.new(flat.outputs["Vector"], obj_fwd.inputs[0])
    created.append(obj_fwd)

    sep.label = "Face SDF Obj Split"
    sep.location = (lx + 820, ly - 100)
    links.new(obj_fwd.outputs["Vector"], sep.inputs[0])
    created.append(sep)

    neg_y = math_node(nodes, "MULTIPLY", -1.0, "Face SDF Obj -Y", (lx + 960, ly - 100))
    links.new(sep.outputs["Y"], neg_y.inputs[0])
    created.append(neg_y)

    comb.label = "Face SDF Obj Right"
    comb.location = (lx + 1120, ly - 100)
    links.new(neg_y.outputs[0], comb.inputs["X"])
    links.new(sep.outputs["X"], comb.inputs["Y"])
    comb.inputs["Z"].default_value = 0.0
    created.append(comb)

    f_nodes, eff_fwd = _mix_vector(
        tree, use_obj.outputs[0], fallback_fwd, obj_fwd.outputs["Vector"],
        "Face SDF Live Forward", (lx + 1300, ly + 80))
    r_nodes, eff_right = _mix_vector(
        tree, use_obj.outputs[0], fallback_right, comb.outputs["Vector"],
        "Face SDF Live Right", (lx + 1300, ly - 120))
    created.extend(f_nodes)
    created.extend(r_nodes)
    return created, eff_fwd, eff_right


def sub_face_sdf_group(rebuild=False):
    """Reusable Face SDF evaluator shared by Main Light, L2, L3, and Cycles."""
    _existing = bpy.data.node_groups.get(SUB_FACE_SDF)
    if _existing is not None:
        if "Head Lit" not in {s.name for s in mmt_compat.group_sockets(_existing, "OUTPUT")}:
            rebuild = True
        elif _object_attr_supported():
            if _shadow_labelled(_existing, LIVE_OBJ_HEAD_MARKER) is None:
                rebuild = True
            elif (_live_attr_supported()
                  and _shadow_labelled(_existing, LIVE_HEAD_FWD_MARKER) is None):
                rebuild = True

    def _build(group):
        nodes, links = group.nodes, group.links
        src = nodes.new("NodeGroupInput")
        src.location = (-2520, 0)
        out = nodes.new("NodeGroupOutput")
        out.location = (1060, 20)

        # Frame 0: Live per-object OBJECT->WORLD head axes (falls back to ports)
        live_nodes, eff_fwd, eff_right = _resolve_live_head_axes(
            group, src.outputs[HEAD_FORWARD], src.outputs[HEAD_RIGHT],
            location=(-2280, -40))
        if live_nodes:
            mmt_layout.frame(group, "⓪ 实时物体朝向 (OBJECT→WORLD)",
                             live_nodes, color=mmt_layout.FRAME_LIGHT)

        # Frame 1: Horizontal projection + R/G cheek channel selection
        flat = nodes.new("ShaderNodeVectorMath")
        flat.operation = "MULTIPLY"
        flat.label = "Horizontal XY"
        flat.location = (-780, 200)
        flat.inputs[1].default_value = (1.0, 1.0, 0.0)
        links.new(src.outputs["Light Vector"], flat.inputs[0])

        lxy = nodes.new("ShaderNodeVectorMath")
        lxy.operation = "NORMALIZE"
        lxy.label = "Face SDF Light Unit"
        lxy.location = (-600, 200)
        links.new(flat.outputs["Vector"], lxy.inputs[0])

        rdot = nodes.new("ShaderNodeVectorMath")
        rdot.operation = "DOT_PRODUCT"
        rdot.label = "Face SDF Right Dot"
        rdot.location = (-400, 260)
        links.new(eff_right, rdot.inputs[0])
        links.new(lxy.outputs["Vector"], rdot.inputs[1])

        side = math_node(nodes, "GREATER_THAN", 0.0, "Face SDF Side", (-200, 260))
        links.new(rdot.outputs["Value"], side.inputs[0])

        channels = mmt_compat.new_node(nodes, "ShaderNodeSeparateColor", "ShaderNodeSeparateRGB")
        channels.label = "Face SDF Channels"
        channels.location = (-200, 80)
        links.new(src.outputs[FACE_SDF], channels.inputs[0])

        pick = mix_float(group, "Face SDF Pick", (20, 200))
        pick_node, pfac, pa, pb, chosen = pick
        links.new(side.outputs[0], pfac)
        links.new(mmt_compat.gn_output(channels, "Green"), pa)
        links.new(mmt_compat.gn_output(channels, "Red"), pb)
        mmt_layout.frame(group, "① 左右面通道选择",
                         [flat, lxy, rdot, side, channels, pick_node],
                         color=mmt_layout.FRAME_SDF)

        # Frame 2: Azimuth acos/pi threshold + elevation bias
        fdot = nodes.new("ShaderNodeVectorMath")
        fdot.operation = "DOT_PRODUCT"
        fdot.label = "Face SDF Forward Dot"
        fdot.location = (-400, -140)
        links.new(eff_fwd, fdot.inputs[0])
        links.new(lxy.outputs["Vector"], fdot.inputs[1])

        cl_nodes, clamped = _clamp_float(
            nodes, links, fdot.outputs["Value"], -1.0, 1.0, "Clamp Dot", (-220, -140))
        angle = math_node(nodes, "ARCCOSINE", None, "Face SDF Angle", (-20, -140))
        links.new(clamped, angle.inputs[0])

        thr = math_node(nodes, "DIVIDE", math.pi, "Face SDF Threshold", (160, -140), clamp=True)
        links.new(angle.outputs[0], thr.inputs[0])

        shifted = math_node(nodes, "ADD", 0.0, "Face SDF Threshold Shift", (340, -140))
        links.new(thr.outputs[0], shifted.inputs[0])
        links.new(src.outputs["Threshold Shift"], shifted.inputs[1])

        z_sep = nodes.new("ShaderNodeSeparateXYZ")
        z_sep.label = "Elev Z"
        z_sep.location = (-220, -340)
        links.new(src.outputs["Light Unit"], z_sep.inputs[0])

        z_abs = math_node(nodes, "ABSOLUTE", None, "|L.z|", (-20, -340))
        links.new(z_sep.outputs["Z"], z_abs.inputs[0])

        z_bias = nodes.new("ShaderNodeMapRange")
        z_bias.label = "Elev Bias"
        z_bias.location = (160, -340)
        z_bias.data_type = "FLOAT"
        z_bias.interpolation_type = "LINEAR"
        z_bias.clamp = True
        z_bias.inputs[1].default_value = 0.78
        z_bias.inputs[2].default_value = 1.0
        z_bias.inputs[3].default_value = 0.0
        z_bias.inputs[4].default_value = 0.22 * 0.65
        links.new(z_abs.outputs[0], z_bias.inputs[0])

        eff = math_node(nodes, "ADD", None, "Eff Threshold", (520, -220), clamp=True)
        links.new(shifted.outputs[0], eff.inputs[0])
        links.new(z_bias.outputs[0], eff.inputs[1])
        mmt_layout.frame(group, "② 夹角与仰角阈值",
                         [fdot] + cl_nodes + [angle, thr, shifted, z_sep, z_abs, z_bias, eff],
                         color=mmt_layout.FRAME_LIGHT)

        # Frame 3: Hard cel edge & warm SSS edge masks
        lo = math_node(nodes, "SUBTRACT", None, "Face SDF Low", (680, 140))
        links.new(eff.outputs[0], lo.inputs[0])
        links.new(src.outputs["Edge Half"], lo.inputs[1])
        hi = math_node(nodes, "ADD", None, "Face SDF High", (680, -20))
        links.new(eff.outputs[0], hi.inputs[0])
        links.new(src.outputs["Edge Half"], hi.inputs[1])

        mask = nodes.new("ShaderNodeMapRange")
        mask.label = "Face SDF Mask"
        mask.location = (860, 140)
        mask.data_type = "FLOAT"
        mask.interpolation_type = "SMOOTHSTEP"
        mask.clamp = True
        links.new(chosen, mask.inputs[0])
        links.new(lo.outputs[0], mask.inputs[1])
        links.new(hi.outputs[0], mask.inputs[2])
        mask.inputs[3].default_value = 0.0
        mask.inputs[4].default_value = 1.0

        sss_lo = math_node(nodes, "ADD", None, "Face SDF SSS Low", (680, -180))
        links.new(eff.outputs[0], sss_lo.inputs[0])
        links.new(src.outputs["SSS Low"], sss_lo.inputs[1])
        sss_hi = math_node(nodes, "ADD", None, "Face SDF SSS High", (680, -340))
        links.new(eff.outputs[0], sss_hi.inputs[0])
        links.new(src.outputs["SSS High"], sss_hi.inputs[1])

        sss_mask = nodes.new("ShaderNodeMapRange")
        sss_mask.label = "Face SDF SSS Mask"
        sss_mask.location = (860, -180)
        sss_mask.data_type = "FLOAT"
        sss_mask.interpolation_type = "SMOOTHSTEP"
        sss_mask.clamp = True
        links.new(chosen, sss_mask.inputs[0])
        links.new(sss_lo.outputs[0], sss_mask.inputs[1])
        links.new(sss_hi.outputs[0], sss_mask.inputs[2])
        sss_mask.inputs[3].default_value = 0.0
        sss_mask.inputs[4].default_value = 1.0
        # Smooth head-facing irradiance for eyes/sclera: stays 100% pure crystal
        # bright across all front/3-quarter/side light angles (0..105 deg) and
        # only harmonizes gently in deep backlight so eyes always pop like jewels.
        h_dot = nodes.new("ShaderNodeVectorMath")
        h_dot.operation = "DOT_PRODUCT"
        h_dot.label = "Head Forward Dot Light"
        h_dot.location = (480, -480)
        links.new(eff_fwd, h_dot.inputs[0])
        links.new(src.outputs["Light Unit"], h_dot.inputs[1])
        h_wrap = math_node(nodes, "MULTIPLY_ADD", 0.5, "Head Forward Half Lambert", (680, -480), clamp=True)
        h_wrap.inputs[2].default_value = 0.5
        links.new(h_dot.outputs["Value"], h_wrap.inputs[0])
        h_lit = nodes.new("ShaderNodeMapRange")
        h_lit.label = "Head Forward Lit"
        h_lit.location = (860, -480)
        h_lit.data_type = "FLOAT"
        h_lit.interpolation_type = "SMOOTHSTEP"
        h_lit.clamp = True
        h_lit.inputs[1].default_value = 0.02
        h_lit.inputs[2].default_value = 0.32
        h_lit.inputs[3].default_value = 0.0
        h_lit.inputs[4].default_value = 1.0
        links.new(h_wrap.outputs[0], h_lit.inputs[0])

        mmt_layout.frame(group, "③ 硬边界与暖色 SSS",
                         [lo, hi, mask, sss_lo, sss_hi, sss_mask, h_dot, h_wrap, h_lit],
                         color=mmt_layout.FRAME_OUTPUT)

        links.new(mask.outputs[0], out.inputs["Mask"])
        links.new(sss_mask.outputs[0], out.inputs["SSS Mask"])
        links.new(h_lit.outputs[0], out.inputs["Head Lit"])

    return _build_sub_group(
        SUB_FACE_SDF,
        (
            ("Light Vector", "NodeSocketVector", (0.0, -1.0, 0.0)),
            ("Light Unit", "NodeSocketVector", (0.0, -1.0, 0.0)),
            (FACE_SDF, "NodeSocketColor", (0.5, 0.5, 0.5, 1.0)),
            (HEAD_FORWARD, "NodeSocketVector", (0.0, -1.0, 0.0)),
            (HEAD_RIGHT, "NodeSocketVector", (1.0, 0.0, 0.0)),
            ("Threshold Shift", "NodeSocketFloat", 0.0),
            ("Edge Half", "NodeSocketFloat", FACE_SDF_HALF),
            ("SSS Low", "NodeSocketFloat", FACE_SDF_SSS_LOW),
            ("SSS High", "NodeSocketFloat", FACE_SDF_SSS_HIGH),
        ),
        (
            ("Mask", "NodeSocketFloat"),
            ("SSS Mask", "NodeSocketFloat"),
            ("Head Lit", "NodeSocketFloat"),
        ),
        _build,
        rebuild=rebuild,
    )


def sub_extra_light_group(rebuild=False):
    """Reusable single extra-light (L2 / L3) N.L + Face SDF evaluator."""
    sdf_grp = sub_face_sdf_group(rebuild=rebuild)

    def _build(group):
        nodes, links = group.nodes, group.links
        src = nodes.new("NodeGroupInput")
        src.location = (-860, 0)
        out = nodes.new("NodeGroupOutput")
        out.location = (760, 40)

        # Frame 1: Geometric N.L step
        geo = nodes.new("ShaderNodeNewGeometry")
        geo.location = (-620, 140)
        lvec = nodes.new("ShaderNodeVectorMath")
        lvec.operation = "SUBTRACT"
        lvec.label = "Light Vector"
        lvec.location = (-420, 200)
        links.new(src.outputs["Light Position"], lvec.inputs[0])
        links.new(geo.outputs["Position"], lvec.inputs[1])

        lunit = nodes.new("ShaderNodeVectorMath")
        lunit.operation = "NORMALIZE"
        lunit.label = "Light Unit"
        lunit.location = (-240, 200)
        links.new(lvec.outputs["Vector"], lunit.inputs[0])

        dot = nodes.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        dot.label = "N · L"
        dot.location = (-60, 200)
        links.new(geo.outputs["Normal"], dot.inputs[0])
        links.new(lunit.outputs["Vector"], dot.inputs[1])

        wrap = math_node(nodes, "MULTIPLY_ADD", 0.5, "Half Lambert", (120, 200))
        wrap.inputs[2].default_value = 0.5
        links.new(dot.outputs["Value"], wrap.inputs[0])

        step = nodes.new("ShaderNodeMapRange")
        step.label = "Extra Light Step"
        step.location = (300, 200)
        step.data_type = "FLOAT"
        step.interpolation_type = "SMOOTHSTEP"
        step.clamp = True
        links.new(wrap.outputs[0], step.inputs[0])
        links.new(src.outputs["Threshold Low"], step.inputs[1])
        links.new(src.outputs["Threshold High"], step.inputs[2])
        step.inputs[3].default_value = 0.0
        step.inputs[4].default_value = 1.0
        mmt_layout.frame(group, "① 补光 N·L 明暗",
                         [geo, lvec, lunit, dot, wrap, step],
                         color=mmt_layout.FRAME_LIGHT)

        # Frame 2: Reuse MMT_Sub_FaceSDF & weight
        sdf = nodes.new("ShaderNodeGroup")
        sdf.node_tree = sdf_grp
        sdf.label = "Face SDF"
        sdf.location = (40, -140)
        links.new(lvec.outputs["Vector"], sdf.inputs["Light Vector"])
        links.new(lunit.outputs["Vector"], sdf.inputs["Light Unit"])
        links.new(src.outputs[FACE_SDF], sdf.inputs[FACE_SDF])
        links.new(src.outputs[HEAD_FORWARD], sdf.inputs[HEAD_FORWARD])
        links.new(src.outputs[HEAD_RIGHT], sdf.inputs[HEAD_RIGHT])
        links.new(src.outputs["SDF Shift"], sdf.inputs["Threshold Shift"])
        links.new(src.outputs["SDF Half"], sdf.inputs["Edge Half"])

        pick = mix_float(group, "Use Face SDF", (340, -80))
        pick_node, pfac, pa, pb, picked = pick
        links.new(src.outputs[FACE_SDF_USE], pfac)
        links.new(step.outputs[0], pa)
        links.new(sdf.outputs["Mask"], pb)

        weighted = math_node(nodes, "MULTIPLY", None, "x Light Weight", (540, 40))
        links.new(picked, weighted.inputs[0])
        links.new(src.outputs["Weight"], weighted.inputs[1])
        mmt_layout.frame(group, "② 面部 SDF 切换与加权",
                         [sdf, pick_node, weighted],
                         color=mmt_layout.FRAME_SDF)

        links.new(weighted.outputs[0], out.inputs["Lit Weight"])

    return _build_sub_group(
        SUB_EXTRA_LIGHT,
        (
            ("Light Position", "NodeSocketVector", (0.0, 0.0, 0.0)),
            ("Weight", "NodeSocketFloat", 0.0),
            (FACE_SDF_USE, "NodeSocketFloat", 0.0),
            (FACE_SDF, "NodeSocketColor", (0.5, 0.5, 0.5, 1.0)),
            (HEAD_FORWARD, "NodeSocketVector", (0.0, -1.0, 0.0)),
            (HEAD_RIGHT, "NodeSocketVector", (1.0, 0.0, 0.0)),
            ("Threshold Low", "NodeSocketFloat", SHADOW_THRESHOLD - 0.0005),
            ("Threshold High", "NodeSocketFloat", SHADOW_THRESHOLD + 0.0005),
            ("SDF Shift", "NodeSocketFloat", 0.0),
            ("SDF Half", "NodeSocketFloat", FACE_SDF_HALF),
        ),
        (("Lit Weight", "NodeSocketFloat"),),
        _build,
        rebuild=rebuild,
    )


def sub_multi_light_group(rebuild=False):
    """Multi-light GPU uniform combiner (L2 + L3 + 3-light color tint)."""
    extra_grp = sub_extra_light_group(rebuild=rebuild)

    def _build(group):
        nodes, links = group.nodes, group.links
        src = nodes.new("NodeGroupInput")
        src.location = (-1040, 0)
        out = nodes.new("NodeGroupOutput")
        out.location = (1060, 0)

        if not _live_attr_supported():
            out.inputs["Extra Lit"].default_value = 0.0
            out.inputs["Light Tint"].default_value = (1.0, 1.0, 1.0, 1.0)
            return

        # Frame 1: VIEW_LAYER GPU Uniform attributes
        w_node, w_vec = mmt_compat.live_vector_node(
            group, LIVE_LIGHT_WEIGHTS_ATTR, "Shadow Toon Multi Weights", (-780, 280))
        c1_node, c1_vec = mmt_compat.live_vector_node(
            group, LIVE_LIGHT1_COL_ATTR, "Light 1 Color", (-780, 140))
        l2_node, l2_vec = mmt_compat.live_vector_node(
            group, LIVE_LIGHT2_ATTR, LIVE_MULTI_MARKER, (-780, 0))
        c2_node, c2_vec = mmt_compat.live_vector_node(
            group, LIVE_LIGHT2_COL_ATTR, "Light 2 Color", (-780, -140))
        l3_node, l3_vec = mmt_compat.live_vector_node(
            group, LIVE_LIGHT3_ATTR, "Light 3 Pos", (-780, -280))
        c3_node, c3_vec = mmt_compat.live_vector_node(
            group, LIVE_LIGHT3_COL_ATTR, "Light 3 Color", (-780, -420))

        w_sep = nodes.new("ShaderNodeSeparateXYZ")
        w_sep.label = "Weights (w2, w3, live)"
        w_sep.location = (-560, 280)
        links.new(w_vec, w_sep.inputs[0])

        live_flag = math_node(nodes, "GREATER_THAN", 0.5, "Multi Live Flag", (-360, 320))
        links.new(w_sep.outputs["Z"], live_flag.inputs[0])
        mmt_layout.frame(group, "① 实时多光源属性 (VIEW_LAYER)",
                         [w_node, c1_node, l2_node, c2_node, l3_node, c3_node, w_sep, live_flag],
                         color=mmt_layout.FRAME_MULTI)

        # Frame 2: Reuse MMT_Sub_ExtraLight for L2 and L3
        def _extra(label, lpos, weight, y):
            node = nodes.new("ShaderNodeGroup")
            node.node_tree = extra_grp
            node.label = label
            node.location = (-140, y)
            links.new(lpos, node.inputs["Light Position"])
            links.new(weight, node.inputs["Weight"])
            for sname in (FACE_SDF_USE, FACE_SDF, HEAD_FORWARD, HEAD_RIGHT,
                          "Threshold Low", "Threshold High", "SDF Shift", "SDF Half"):
                links.new(src.outputs[sname], node.inputs[sname])
            return node

        l2_eval = _extra("补光 L2", l2_vec, w_sep.outputs["X"], 100)
        l3_eval = _extra("补光 L3", l3_vec, w_sep.outputs["Y"], -220)

        extra_raw = math_node(nodes, "ADD", None, "L2 + L3", (120, 40))
        links.new(l2_eval.outputs["Lit Weight"], extra_raw.inputs[0])
        links.new(l3_eval.outputs["Lit Weight"], extra_raw.inputs[1])

        extra_cap = math_node(nodes, "MINIMUM", 1.0, "Extra Lit", (300, 140))
        links.new(extra_raw.outputs[0], extra_cap.inputs[0])
        mmt_layout.frame(group, "② 补光 L2 / L3 求值",
                         [l2_eval, l3_eval, extra_raw, extra_cap],
                         color=mmt_layout.FRAME_LIGHT)

        # Frame 3: Weighted 3-light color average
        cs1 = nodes.new("ShaderNodeVectorMath")
        cs1.operation = "SCALE"
        cs1.label = "C1 × w1"
        cs1.location = (120, -140)
        links.new(c1_vec, cs1.inputs[0])
        links.new(src.outputs["Primary Lit"], cs1.inputs["Scale"])

        cs2 = nodes.new("ShaderNodeVectorMath")
        cs2.operation = "SCALE"
        cs2.label = "C2 × w2"
        cs2.location = (120, -280)
        links.new(c2_vec, cs2.inputs[0])
        links.new(l2_eval.outputs["Lit Weight"], cs2.inputs["Scale"])

        cs3 = nodes.new("ShaderNodeVectorMath")
        cs3.operation = "SCALE"
        cs3.label = "C3 × w3"
        cs3.location = (120, -420)
        links.new(c3_vec, cs3.inputs[0])
        links.new(l3_eval.outputs["Lit Weight"], cs3.inputs["Scale"])

        c12 = nodes.new("ShaderNodeVectorMath")
        c12.operation = "ADD"
        c12.label = "C1 + C2"
        c12.location = (300, -200)
        links.new(cs1.outputs["Vector"], c12.inputs[0])
        links.new(cs2.outputs["Vector"], c12.inputs[1])

        c123 = nodes.new("ShaderNodeVectorMath")
        c123.operation = "ADD"
        c123.label = "C1 + C2 + C3"
        c123.location = (480, -240)
        links.new(c12.outputs["Vector"], c123.inputs[0])
        links.new(cs3.outputs["Vector"], c123.inputs[1])

        wsum = math_node(nodes, "ADD", None, "Weight Sum", (300, -40))
        links.new(src.outputs["Primary Lit"], wsum.inputs[0])
        links.new(extra_raw.outputs[0], wsum.inputs[1])

        wsafe = math_node(nodes, "MAXIMUM", 0.0001, "Safe Sum", (480, -40))
        links.new(wsum.outputs[0], wsafe.inputs[0])
        invw = math_node(nodes, "DIVIDE", None, "1 / Sum", (640, -40))
        invw.inputs[0].default_value = 1.0
        links.new(wsafe.outputs[0], invw.inputs[1])

        avg = nodes.new("ShaderNodeVectorMath")
        avg.operation = "SCALE"
        avg.label = "Average Light Color"
        avg.location = (640, -220)
        links.new(c123.outputs["Vector"], avg.inputs[0])
        links.new(invw.outputs[0], avg.inputs["Scale"])

        tot_lit = math_node(nodes, "MINIMUM", 1.0, "Total Lit", (480, 120))
        links.new(wsum.outputs[0], tot_lit.inputs[0])

        tint_fac = math_node(nodes, "MULTIPLY", None, "Tint Factor", (640, 120), clamp=True)
        links.new(live_flag.outputs[0], tint_fac.inputs[0])
        links.new(tot_lit.outputs[0], tint_fac.inputs[1])

        tint_mix, tfac, ta, tb, tint_out = mix(nodes, "MIX", 0.0, "Light Tint", (840, -40))
        ta.default_value = (1.0, 1.0, 1.0, 1.0)
        links.new(tint_fac.outputs[0], tfac)
        links.new(avg.outputs["Vector"], tb)
        mmt_layout.frame(group, "③ 三光源色彩加权",
                         [cs1, cs2, cs3, c12, c123, wsum, wsafe, invw, avg,
                          tot_lit, tint_fac, tint_mix],
                         color=mmt_layout.FRAME_COLOR)

        links.new(extra_cap.outputs[0], out.inputs["Extra Lit"])
        links.new(tint_out, out.inputs["Light Tint"])

    return _build_sub_group(
        SUB_MULTI_LIGHT,
        (
            ("Primary Lit", "NodeSocketFloat", 1.0),
            (FACE_SDF_USE, "NodeSocketFloat", 0.0),
            (FACE_SDF, "NodeSocketColor", (0.5, 0.5, 0.5, 1.0)),
            (HEAD_FORWARD, "NodeSocketVector", (0.0, -1.0, 0.0)),
            (HEAD_RIGHT, "NodeSocketVector", (1.0, 0.0, 0.0)),
            ("Threshold Low", "NodeSocketFloat", SHADOW_THRESHOLD - 0.0005),
            ("Threshold High", "NodeSocketFloat", SHADOW_THRESHOLD + 0.0005),
            ("SDF Shift", "NodeSocketFloat", 0.0),
            ("SDF Half", "NodeSocketFloat", FACE_SDF_HALF),
        ),
        (
            ("Extra Lit", "NodeSocketFloat"),
            ("Light Tint", "NodeSocketColor"),
        ),
        _build,
        rebuild=rebuild,
    )


def _ensure_shadow_energy_fade(group, lit=None):
    """Insert the GPU shadow-energy fade into a ShadowTint group (idempotent).

    The energy factor is a scene/world uniform read through a VIEW_LAYER
    Attribute, so fading the shadow costs zero Python work per frame.
    """
    if group is None:
        return False
    if any(node.label == "Shadow Energy Fade" for node in group.nodes):
        return False
    out = next((node for node in group.nodes if node.bl_idname == "NodeGroupOutput"), None)
    if out is None:
        return False
    socket = out.inputs.get("Shadow Tint")
    if socket is None or not socket.is_linked:
        return False
    source = socket.links[0].from_socket
    nodes, links = group.nodes, group.links
    attr = nodes.new("ShaderNodeAttribute")
    attr.attribute_type = "VIEW_LAYER"
    attr.attribute_name = SHADOW_ENERGY_ATTR
    attr.label = "Shadow Energy Live"
    attr.location = (540, -240)
    fac = attr.outputs.get("Fac")
    if fac is None:
        nodes.remove(attr)
        return False
    inv = math_node(nodes, "SUBTRACT", None, "Shadow Energy Inverse", (700, -240))
    inv.inputs[0].default_value = 1.0
    links.new(fac, inv.inputs[1])
    mnode, mfac, ma, mb, mout = mix(nodes, "MIX", 1.0, "Shadow Energy Fade", (860, -160))
    if mnode is None or mfac is None or ma is None or mb is None or mout is None:
        return False
    mb.default_value = lit if lit is not None else SHADOW_DEFAULT_LIT
    links.new(source, ma)
    links.new(inv.outputs[0], mfac)
    links.remove(socket.links[0])
    links.new(mout, socket)
    return True


def sub_shadow_tint_group(tint=None, scene=None, rebuild=False):
    """3-Band Genshin Shadow Tint: Skin Warmth + Warm SSS Mid-Band + Shadow Mask + Live Energy/Color."""
    dark = tint if tint is not None else (_scene_tint(scene) if scene is not None else SHADOW_DEFAULT_TINT)
    lit = _scene_lit(scene) if scene is not None else SHADOW_DEFAULT_LIT

    existing = bpy.data.node_groups.get(SUB_SHADOW_TINT)
    if existing is not None and (
        _shadow_labelled(existing, LIVE_SHADOW_PARAMS_MARKER) is None
        or _shadow_labelled(existing, LIVE_SHADOW_COL_MARKER) is None
    ):
        rebuild = True

    def _build(group):
        nodes, links = group.nodes, group.links
        src = nodes.new("NodeGroupInput")
        src.location = (-1080, 0)
        out = nodes.new("NodeGroupOutput")
        out.location = (1020, 80)

        # Frame 0: Live light energy strength & weighted shadow tint (unit-test safe via live_active gate)
        _p_node, p_out = mmt_compat.live_vector_node(
            group, LIVE_SHADOW_PARAMS_ATTR, LIVE_SHADOW_PARAMS_MARKER, (-1080, 280))
        _scol_node, scol_out = mmt_compat.live_vector_node(
            group, LIVE_SHADOW_COL_ATTR, LIVE_SHADOW_COL_MARKER, (-1080, -240))
        if p_out is not None and scol_out is not None:
            sep_p = nodes.new("ShaderNodeSeparateXYZ")
            sep_p.label = "Shadow Params Split"
            sep_p.location = (-880, 280)
            links.new(p_out, sep_p.inputs[0])

            smix_n, smix_fac, smix_a, smix_b, eff_strength = mix_float(
                group, "Shadow Live Strength Gate", (-680, 340), factor=0.0)
            links.new(sep_p.outputs["Y"], smix_fac)
            smix_a.default_value = 1.0
            links.new(sep_p.outputs["X"], smix_b)

            cmix_n, cmix_fac, cmix_a, cmix_b, eff_scol = mix(
                nodes, "MIX", 0.0, "Shadow Live Color Gate", (-820, -240))
            links.new(sep_p.outputs["Y"], cmix_fac)
            cmix_a.default_value = (1.0, 1.0, 1.0, 1.0)
            links.new(scol_out, cmix_b)
            mmt_layout.frame(group, "⓪ 实时光源强弱与色相信号",
                             [_p_node, sep_p, smix_n, _scol_node, cmix_n],
                             color=mmt_layout.FRAME_LIGHT)
        else:
            eff_strength = None
            eff_scol = None

        # Frame 1: Skin warm shadow & SSS warm mid-band color
        skin_mix, sfac, sa, sb, dark_out = mix(nodes, "MIX", 0.0, SHADOW_SKIN_MIX, (-580, 140))
        sa.default_value = dark
        sb.default_value = _skin_tint(dark)
        links.new(src.outputs[SHADOW_WARMTH_SOCKET], sfac)

        if eff_scol is not None:
            dark_tint_n, _, dta, dtb, dark_lit = mix(
                nodes, "MULTIPLY", 1.0, "Shadow Dark Light Tint", (-380, 140))
            links.new(dark_out, dta)
            links.new(eff_scol, dtb)
            frame1_extra = [dark_tint_n]
        else:
            dark_lit = dark_out
            frame1_extra = []

        mid_base, _, ma, mb, mid_raw = mix(nodes, "MIX", 0.5, SHADOW_MID, (-360, -60))
        links.new(dark_out, ma)
        mb.default_value = lit

        hsv_nodes, mid_out = _hsv_shift_node(
            nodes, links, mid_raw, src.outputs[SHADOW_SSS], SHADOW_MID, (-140, -60))
        if eff_scol is not None:
            mid_tint_n, _, mta, mtb, mid_lit = mix(
                nodes, "MULTIPLY", 1.0, "Shadow Mid Light Tint", (40, -60))
            links.new(mid_out, mta)
            links.new(eff_scol, mtb)
            frame1_extra.append(mid_tint_n)
        else:
            mid_lit = mid_out
        mmt_layout.frame(group, "① 皮肤暖影与 SSS 过渡色",
                         [skin_mix, mid_base] + hsv_nodes + frame1_extra,
                         color=mmt_layout.FRAME_RIM)

        # Frame 2: Shadow Mask gate (Mix(mask, 1.0, step)) + 3-band blend + energy depth
        m1 = mix_float(group, SHADOW_MASK_THREE, (80, 260))
        m1_node, m1_fac, m1_a, m1_b, f1 = m1
        m1_a.default_value = 1.0
        links.new(src.outputs[SHADOW_MASK_SOCKET], m1_fac)
        links.new(src.outputs["Step Low"], m1_b)

        m2 = mix_float(group, SHADOW_MASK_SIX, (280, 260))
        m2_node, m2_fac, m2_a, m2_b, f2 = m2
        m2_a.default_value = 1.0
        links.new(src.outputs[SHADOW_MASK_SOCKET], m2_fac)
        links.new(src.outputs["Step High"], m2_b)

        b1, b1_fac, b1_a, b1_b, b1_out = mix(nodes, "MIX", 0.0, SHADOW_BAND_ONE, (280, 40))
        links.new(f1, b1_fac)
        links.new(dark_lit, b1_a)
        links.new(mid_lit, b1_b)

        b2, b2_fac, b2_a, b2_b, b2_out = mix(nodes, "MIX", 0.0, SHADOW_BAND_TWO, (500, 80))
        links.new(f2, b2_fac)
        links.new(b1_out, b2_a)
        b2_b.default_value = lit

        if eff_strength is not None:
            depth_n, depth_fac, depth_a, depth_b, depth_out = mix(
                nodes, "MIX", 1.0, "Shadow Energy Depth", (740, 80))
            links.new(eff_strength, depth_fac)
            depth_a.default_value = lit
            links.new(b2_out, depth_b)
            frame2_nodes = [m1_node, m2_node, b1, b2, depth_n]
        else:
            depth_out = b2_out
            frame2_nodes = [m1_node, m2_node, b1, b2]
        mmt_layout.frame(group, "② 三段阴影混合与遮罩",
                         frame2_nodes,
                         color=mmt_layout.FRAME_OUTPUT)

        links.new(depth_out, out.inputs["Shadow Tint"])

    group = _build_sub_group(
        SUB_SHADOW_TINT,
        (
            ("Step Low", "NodeSocketFloat", 1.0),
            ("Step High", "NodeSocketFloat", 1.0),
            (SHADOW_MASK_SOCKET, "NodeSocketFloat", 1.0),
            (SHADOW_WARMTH_SOCKET, "NodeSocketFloat", 0.0),
            (SHADOW_SSS, "NodeSocketFloat", SHADOW_SSS_DEFAULT),
        ),
        (("Shadow Tint", "NodeSocketColor"),),
        _build,
        rebuild=rebuild,
    )
    return group


def sub_toon_shadow_group(tint=None, scene=None, rebuild=False):
    """Stage 2: Complete modular Toon Shadow (Main N.L + Face SDF + Hard EEVEE Cast Shadow + Multi-Light + Tint)."""
    existing = bpy.data.node_groups.get(SUB_TOON_SHADOW)
    if existing is not None and not rebuild:
        present_out = {s.name for s in mmt_compat.group_sockets(existing, "OUTPUT")}
        has_eye_gate = any(n.label == "Eye Head Lit Gate" for n in existing.nodes)
        has_cast_v2 = any(n.label == "Cast Shadow Hard Cut v2" for n in existing.nodes)
        if not ({"Lit Raw", "Lit High", "Light Tint", "Geo NdL", "Light Unit"} <= present_out) \
                or not has_eye_gate or not has_cast_v2:
            rebuild = True
    live_grp = sub_live_light_group(rebuild=rebuild)
    sdf_grp = sub_face_sdf_group(rebuild=rebuild)
    multi_grp = sub_multi_light_group(rebuild=rebuild)
    tint_grp = sub_shadow_tint_group(tint=tint, scene=scene, rebuild=rebuild)

    threshold = _scene_threshold(scene) if scene is not None else SHADOW_THRESHOLD
    soft = _scene_softness(scene) if scene is not None else SHADOW_SOFTNESS
    half = max(0.0005, soft * _effective_softness_scale(scene))
    sdf_shift = threshold - SHADOW_SDF_BASE
    sdf_extra = max(0.0, soft - SHADOW_SOFTNESS)
    sdf_half = FACE_SDF_HALF + sdf_extra * FACE_SDF_SOFTNESS_SCALE

    def _build(group):
        nodes, links = group.nodes, group.links
        src = nodes.new("NodeGroupInput")
        src.location = (-1080, 0)
        out = nodes.new("NodeGroupOutput")
        out.location = (1100, 120)

        # Frame 1: Main light N.L + Face SDF switch
        live = nodes.new("ShaderNodeGroup")
        live.node_tree = live_grp
        live.label = "主光源位置"
        live.location = (-820, 260)
        links.new(src.outputs[SHADOW_LIGHT_POSITION], live.inputs["Fallback Light"])

        geo = nodes.new("ShaderNodeNewGeometry")
        geo.label = SHADOW_NORMAL
        geo.location = (-820, 60)

        lvec = nodes.new("ShaderNodeVectorMath")
        lvec.operation = "SUBTRACT"
        lvec.label = SHADOW_LIGHT_VECTOR
        lvec.location = (-580, 240)
        links.new(live.outputs["Light Position"], lvec.inputs[0])
        links.new(geo.outputs["Position"], lvec.inputs[1])

        lunit = nodes.new("ShaderNodeVectorMath")
        lunit.operation = "NORMALIZE"
        lunit.label = SHADOW_LIGHT_UNIT
        lunit.location = (-400, 240)
        links.new(lvec.outputs["Vector"], lunit.inputs[0])

        dot = nodes.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        dot.label = SHADOW_DOT
        dot.location = (-220, 240)
        links.new(geo.outputs["Normal"], dot.inputs[0])
        links.new(lunit.outputs["Vector"], dot.inputs[1])

        wrap = math_node(nodes, "MULTIPLY_ADD", 0.5, SHADOW_WRAP, (-40, 240))
        wrap.inputs[2].default_value = 0.5
        links.new(dot.outputs["Value"], wrap.inputs[0])

        step = nodes.new("ShaderNodeMapRange")
        step.label = SHADOW_STEP
        step.location = (140, 320)
        step.data_type = "FLOAT"
        step.interpolation_type = "SMOOTHSTEP"
        step.clamp = True
        step.inputs[1].default_value = threshold - half
        step.inputs[2].default_value = threshold + half
        links.new(wrap.outputs[0], step.inputs[0])

        step_h = nodes.new("ShaderNodeMapRange")
        step_h.label = SHADOW_STEP_HIGH
        step_h.location = (140, 100)
        step_h.data_type = "FLOAT"
        step_h.interpolation_type = "SMOOTHSTEP"
        step_h.clamp = True
        step_h.inputs[1].default_value = threshold + SHADOW_BAND_GAP - half
        step_h.inputs[2].default_value = threshold + SHADOW_BAND_GAP + half
        links.new(wrap.outputs[0], step_h.inputs[0])

        sdf = nodes.new("ShaderNodeGroup")
        sdf.node_tree = sdf_grp
        sdf.label = "面部 SDF 阴影"
        sdf.location = (-220, -140)
        links.new(lvec.outputs["Vector"], sdf.inputs["Light Vector"])
        links.new(lunit.outputs["Vector"], sdf.inputs["Light Unit"])
        links.new(src.outputs[FACE_SDF], sdf.inputs[FACE_SDF])
        links.new(src.outputs[HEAD_FORWARD], sdf.inputs[HEAD_FORWARD])
        links.new(src.outputs[HEAD_RIGHT], sdf.inputs[HEAD_RIGHT])
        sdf.inputs["Threshold Shift"].default_value = sdf_shift
        sdf.inputs["Edge Half"].default_value = sdf_half
        sdf.inputs["SSS Low"].default_value = sdf_half * 0.25
        sdf.inputs["SSS High"].default_value = sdf_half * 3.0

        sm_lo = mix_float(group, FACE_SDF_PREFIX + " Smooth Step", (360, 260))
        sm_lo_n, lo_fac, lo_a, lo_b, step_lo_raw = sm_lo
        links.new(src.outputs[FACE_SDF_USE], lo_fac)
        links.new(step.outputs[0], lo_a)
        links.new(sdf.outputs["Mask"], lo_b)

        sm_hi = mix_float(group, FACE_SDF_PREFIX + " Smooth High", (360, 60))
        sm_hi_n, hi_fac, hi_a, hi_b, step_hi_raw = sm_hi
        links.new(src.outputs[FACE_SDF_USE], hi_fac)
        links.new(step_h.outputs[0], hi_a)
        links.new(sdf.outputs["SSS Mask"], hi_b)

        # Eye/sclera materials carry Shadow Mask in (0.02, 0.50); drive them
        # from uniform Head Forward Lit so eyes stay clear in front light and
        # blend naturally in backlight/night scenes with zero eyeball cuts.
        eye_lo_n, eye_lo = _map_range(nodes, links, src.outputs[SHADOW_MASK_SOCKET], 0.02, 0.06, 0.0, 1.0, "Eye Mask Lo", (160, -340))
        eye_hi_n, eye_hi = _map_range(nodes, links, src.outputs[SHADOW_MASK_SOCKET], 0.45, 0.55, 1.0, 0.0, "Eye Mask Hi", (160, -480))
        eye_gate = math_node(nodes, "MULTIPLY", None, "Eye Head Lit Gate", (340, -400), clamp=True)
        links.new(eye_lo, eye_gate.inputs[0])
        links.new(eye_hi, eye_gate.inputs[1])

        em_lo_n, eml_f, eml_a, eml_b, step_lo_eye = mix_float(group, "Eye Head Lit Step", (480, 260))
        links.new(eye_gate.outputs[0], eml_f)
        links.new(step_lo_raw, eml_a)
        links.new(sdf.outputs["Head Lit"], eml_b)

        em_hi_n, emh_f, emh_a, emh_b, step_hi_eye = mix_float(group, "Eye Head Lit High", (480, 60))
        links.new(eye_gate.outputs[0], emh_f)
        links.new(step_hi_raw, emh_a)
        links.new(sdf.outputs["Head Lit"], emh_b)

        mmt_layout.frame(group, "① 主光源明暗 (N·L / 面部 SDF)",
                         [live, geo, lvec, lunit, dot, wrap, step, step_h,
                          sdf, sm_lo_n, sm_hi_n, eye_lo_n, eye_hi_n, eye_gate,
                          em_lo_n, em_hi_n],
                         color=mmt_layout.FRAME_LIGHT)

        # Frame 1.5: Real 3D EEVEE Cast Shadow Probe (razor-crisp cel cut, zero SSS smudge)
        # Strictly gated to sunlit N.L > 0.06..0.14 (well before the 0.20 sunlit cut so zero seam),
        # excludes Face SDF & Eyes so Face SDF stays 100% pristine.
        cast_nodes = []
        cast_eff_sock = None
        cast_vis_hard = None
        cast_attr_n, cast_attr_vec = mmt_compat.live_vector_node(
            group, LIVE_STUDIO_TINT_ATTR, LIVE_STUDIO_TINT_MARKER, (-820, -560))
        if cast_attr_vec is not None:
            dif_probe = nodes.new("ShaderNodeBsdfDiffuse")
            dif_probe.label = "Cast Shadow Probe"
            dif_probe.location = (-820, -720)
            dif_probe.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
            dif_probe.inputs["Roughness"].default_value = 1.0
            links.new(geo.outputs["Normal"], dif_probe.inputs["Normal"])

            s2r = nodes.new("ShaderNodeShaderToRGB")
            s2r.label = "Cast Shadow ToRGB"
            s2r.location = (-640, -720)
            links.new(dif_probe.outputs["BSDF"], s2r.inputs["Shader"])

            s2r_bw = nodes.new("ShaderNodeRGBToBW")
            s2r_bw.label = "Cast Shadow Luma"
            s2r_bw.location = (-460, -720)
            links.new(s2r.outputs["Color"], s2r_bw.inputs[0])

            cast_sep = nodes.new("ShaderNodeSeparateXYZ")
            cast_sep.label = "Cast Params (Flux, BG, Str)"
            cast_sep.location = (-640, -560)
            links.new(cast_attr_vec, cast_sep.inputs["Vector"])
            cast_eff_sock = cast_sep.outputs["Z"]

            # SUN (flux_x > 0) vs POINT (flux_x < 0, inverse square via |lvec|^2)
            is_pt = math_node(nodes, "LESS_THAN", 0.0, "Cast Is Point", (-460, -480))
            links.new(cast_sep.outputs["X"], is_pt.inputs[0])
            abs_fl = math_node(nodes, "ABSOLUTE", None, "Cast Abs Flux", (-460, -580))
            links.new(cast_sep.outputs["X"], abs_fl.inputs[0])
            d2_vec = _vec_math(nodes, "DOT_PRODUCT", "Cast Light Dist2", (-460, -380))
            links.new(lvec.outputs["Vector"], d2_vec.inputs[0])
            links.new(lvec.outputs["Vector"], d2_vec.inputs[1])
            d2_safe = math_node(nodes, "MAXIMUM", 0.04, "Cast Dist2 Safe", (-300, -380))
            links.new(d2_vec.outputs["Value"], d2_safe.inputs[0])
            pt_fl = math_node(nodes, "DIVIDE", None, "Cast Point Flux", (-140, -460))
            links.new(abs_fl.outputs[0], pt_fl.inputs[0])
            links.new(d2_safe.outputs[0], pt_fl.inputs[1])
            bf_n, bf_f, bf_a, bf_b, base_flux = mix_float(group, "Cast Base Flux", (20, -520))
            links.new(is_pt.outputs[0], bf_f)
            links.new(abs_fl.outputs[0], bf_a)
            links.new(pt_fl.outputs[0], bf_b)

            ndl_pos = math_node(nodes, "MAXIMUM", 0.0, "Cast Pos NdL", (-140, -600), clamp=True)
            links.new(dot.outputs["Value"], ndl_pos.inputs[0])
            exp_raw = math_node(nodes, "MULTIPLY", None, "Cast Exp Flux Raw", (180, -560))
            links.new(base_flux, exp_raw.inputs[0])
            links.new(ndl_pos.outputs[0], exp_raw.inputs[1])
            exp_safe = math_node(nodes, "MAXIMUM", 0.005, "Cast Exp Flux Safe", (340, -560))
            links.new(exp_raw.outputs[0], exp_safe.inputs[0])

            s2r_sub = math_node(nodes, "SUBTRACT", None, "Cast Luma - BG", (-140, -720))
            links.new(s2r_bw.outputs[0], s2r_sub.inputs[0])
            links.new(cast_sep.outputs["Y"], s2r_sub.inputs[1])
            cast_raw = math_node(nodes, "DIVIDE", None, "Cast Raw Vis", (500, -680), clamp=True)
            links.new(s2r_sub.outputs[0], cast_raw.inputs[0])
            links.new(exp_safe.outputs[0], cast_raw.inputs[1])
            # SDF-style razor-crisp anti-aliased anime cut over high-res filtered EEVEE shadow map
            cast_step_n, cast_step = _map_range(
                nodes, links, cast_raw.outputs[0], 0.40, 0.48, 0.0, 1.0,
                "Cast Shadow Hard Cut v2", (660, -680))

            # Safety gates: sufficient expected flux + sunlit N.L > 0.06..0.14 (zero terminator seam)
            # + not Face SDF + Shadow Mask >= 0.85 + cast enabled
            has_fl_n, has_fl = _map_range(
                nodes, links, exp_raw.outputs[0], 0.025, 0.08, 0.0, 1.0,
                "Cast Has Flux", (340, -720))
            ndl_gt_n, ndl_gt = _map_range(
                nodes, links, dot.outputs["Value"], 0.06, 0.14, 0.0, 1.0,
                "Cast NdL Gate", (340, -860))
            cast_on = math_node(nodes, "GREATER_THAN", 0.001, "Cast Enabled Flag", (340, -1000))
            links.new(cast_eff_sock, cast_on.inputs[0])
            one_m_sdf = math_node(nodes, "SUBTRACT", None, "Cast Non-FaceSDF", (180, -860), clamp=True)
            one_m_sdf.inputs[0].default_value = 1.0
            links.new(src.outputs[FACE_SDF_USE], one_m_sdf.inputs[1])
            msk_gt_n, msk_gt = _map_range(
                nodes, links, src.outputs[SHADOW_MASK_SOCKET], 0.75, 0.95, 0.0, 1.0,
                "Cast Mask Gate", (180, -1000))

            cg1 = math_node(nodes, "MULTIPLY", None, "Cast Gate 1", (500, -820), clamp=True)
            links.new(has_fl, cg1.inputs[0])
            links.new(cast_on.outputs[0], cg1.inputs[1])
            cg2 = math_node(nodes, "MULTIPLY", None, "Cast Gate 2", (660, -820), clamp=True)
            links.new(cg1.outputs[0], cg2.inputs[0])
            links.new(ndl_gt, cg2.inputs[1])
            cg3 = math_node(nodes, "MULTIPLY", None, "Cast Gate 3", (820, -820), clamp=True)
            links.new(cg2.outputs[0], cg3.inputs[0])
            links.new(one_m_sdf.outputs[0], cg3.inputs[1])
            cg4 = math_node(nodes, "MULTIPLY", None, "Cast Gate Final", (980, -820), clamp=True)
            links.new(cg3.outputs[0], cg4.inputs[0])
            links.new(msk_gt, cg4.inputs[1])

            cvis_n, cvis_f, cvis_a, cvis_b, cast_vis_hard = mix_float(group, "Cast Vis Hard", (840, -640))
            links.new(cg4.outputs[0], cvis_f)
            cvis_a.default_value = 1.0
            links.new(cast_step, cvis_b)

            step_lo_min = math_node(nodes, "MINIMUM", None, "Cast Combine Step", (540, 340), clamp=True)
            links.new(step_lo_eye, step_lo_min.inputs[0])
            links.new(cast_vis_hard, step_lo_min.inputs[1])
            step_lo_cast = step_lo_min.outputs[0]

            step_hi_min = math_node(nodes, "MINIMUM", None, "Cast Combine High", (540, 140), clamp=True)
            links.new(step_hi_eye, step_hi_min.inputs[0])
            links.new(cast_vis_hard, step_hi_min.inputs[1])
            step_hi_cast = step_hi_min.outputs[0]

            cast_nodes = [
                cast_attr_n, dif_probe, s2r, s2r_bw, cast_sep, is_pt, abs_fl,
                d2_vec, d2_safe, pt_fl, bf_n, ndl_pos, exp_raw, exp_safe,
                s2r_sub, cast_raw, cast_step_n, has_fl_n, ndl_gt_n, cast_on, one_m_sdf,
                msk_gt_n, cg1, cg2, cg3, cg4, cvis_n, step_lo_min, step_hi_min,
            ]
            mmt_layout.frame(group, "①.5 高清硬切真实自投影 (EEVEE Cast Shadow)",
                             cast_nodes, color=mmt_layout.FRAME_RIM)
        else:
            step_lo_cast = step_lo_eye
            step_hi_cast = step_hi_eye

        # Frame 2: Multi-light (L2 + L3 + 3-light color tint)
        multi = nodes.new("ShaderNodeGroup")
        multi.node_tree = multi_grp
        multi.label = "多光源叠加 (L2/L3)"
        multi.location = (360, -240)
        links.new(step_lo_cast, multi.inputs["Primary Lit"])
        links.new(src.outputs[FACE_SDF_USE], multi.inputs[FACE_SDF_USE])
        links.new(src.outputs[FACE_SDF], multi.inputs[FACE_SDF])
        links.new(src.outputs[HEAD_FORWARD], multi.inputs[HEAD_FORWARD])
        links.new(src.outputs[HEAD_RIGHT], multi.inputs[HEAD_RIGHT])
        multi.inputs["Threshold Low"].default_value = threshold - half
        multi.inputs["Threshold High"].default_value = threshold + half
        multi.inputs["SDF Shift"].default_value = sdf_shift
        multi.inputs["SDF Half"].default_value = sdf_half

        add_lo_base = math_node(nodes, "ADD", None, "Shadow Toon Base Step", (600, 420), clamp=True)
        links.new(step_lo_eye, add_lo_base.inputs[0])
        links.new(multi.outputs["Extra Lit"], add_lo_base.inputs[1])

        add_hi_base = math_node(nodes, "ADD", None, "Shadow Toon Base High", (600, 280), clamp=True)
        links.new(step_hi_eye, add_hi_base.inputs[0])
        links.new(multi.outputs["Extra Lit"], add_hi_base.inputs[1])

        add_lo = math_node(nodes, "ADD", None, "Shadow Toon Multi Step", (600, 140), clamp=True)
        links.new(step_lo_cast, add_lo.inputs[0])
        links.new(multi.outputs["Extra Lit"], add_lo.inputs[1])

        add_hi = math_node(nodes, "ADD", None, "Shadow Toon Multi High", (600, 0), clamp=True)
        links.new(step_hi_cast, add_hi.inputs[0])
        links.new(multi.outputs["Extra Lit"], add_hi.inputs[1])
        mmt_layout.frame(group, "② 多光源叠加", [multi, add_lo_base, add_hi_base, add_lo, add_hi],
                         color=mmt_layout.FRAME_MULTI)

        # Frame 3: 3-Band shadow tint (clean dual-tint strength blend -> ZERO SSS orange smudge!)
        stint_base = nodes.new("ShaderNodeGroup")
        stint_base.node_tree = tint_grp
        stint_base.label = "三段阴影染色 (基础)"
        stint_base.location = (780, 320)
        links.new(add_lo_base.outputs[0], stint_base.inputs["Step Low"])
        links.new(add_hi_base.outputs[0], stint_base.inputs["Step High"])
        links.new(src.outputs[SHADOW_MASK_SOCKET], stint_base.inputs[SHADOW_MASK_SOCKET])
        links.new(src.outputs[SHADOW_WARMTH_SOCKET], stint_base.inputs[SHADOW_WARMTH_SOCKET])
        links.new(src.outputs[SHADOW_SSS], stint_base.inputs[SHADOW_SSS])

        stint = nodes.new("ShaderNodeGroup")
        stint.node_tree = tint_grp
        stint.label = "三段阴影染色"
        stint.location = (780, 80)
        links.new(add_lo.outputs[0], stint.inputs["Step Low"])
        links.new(add_hi.outputs[0], stint.inputs["Step High"])
        links.new(src.outputs[SHADOW_MASK_SOCKET], stint.inputs[SHADOW_MASK_SOCKET])
        links.new(src.outputs[SHADOW_WARMTH_SOCKET], stint.inputs[SHADOW_WARMTH_SOCKET])
        links.new(src.outputs[SHADOW_SSS], stint.inputs[SHADOW_SSS])

        f3_nodes = [stint_base, stint]
        if cast_eff_sock is not None:
            cmix, cm_f, cm_a, cm_b, tint_combined = mix(
                nodes, "MIX", 0.0, "Cast Shadow Tint Mix", (960, 200))
            links.new(cast_eff_sock, cm_f)
            links.new(stint_base.outputs["Shadow Tint"], cm_a)
            links.new(stint.outputs["Shadow Tint"], cm_b)
            # Effective Lit Raw for Stage 2.5 (prevents hair highlight inside hat cast shadow)
            lraw_n, lr_f, lr_a, lr_b, lit_raw_eff = mix_float(group, "Cast Lit Raw Eff", (960, 380))
            links.new(cast_eff_sock, lr_f)
            links.new(add_lo_base.outputs[0], lr_a)
            links.new(add_lo.outputs[0], lr_b)
            lhi_n, lh_f, lh_a, lh_b, lit_hi_eff = mix_float(group, "Cast Lit High Eff", (960, 500))
            links.new(cast_eff_sock, lh_f)
            links.new(add_hi_base.outputs[0], lh_a)
            links.new(add_hi.outputs[0], lh_b)
            f3_nodes.extend([cmix, lraw_n, lhi_n])
        else:
            tint_combined = stint.outputs["Shadow Tint"]
            lit_raw_eff = add_lo.outputs[0]
            lit_hi_eff = add_hi.outputs[0]

        ltint, _, lta, ltb, ltint_out = mix(
            nodes, "MULTIPLY", 1.0, "Shadow Toon Multi Tint", (960, -80))
        links.new(tint_combined, lta)
        links.new(multi.outputs["Light Tint"], ltb)

        mult, _, ma, mb, final_out = mix(
            nodes, "MULTIPLY", 1.0, SHADOW_MULTIPLY, (1140, 120))
        links.new(src.outputs["Color"], ma)
        links.new(ltint_out, mb)
        f3_nodes.extend([ltint, mult])
        mmt_layout.frame(group, "③ 三段阴影着色输出", f3_nodes,
                         color=mmt_layout.FRAME_OUTPUT)

        links.new(final_out, out.inputs["Color"])
        links.new(lit_raw_eff, out.inputs["Lit Raw"])
        links.new(lit_hi_eff, out.inputs["Lit High"])
        links.new(multi.outputs["Light Tint"], out.inputs["Light Tint"])
        links.new(dot.outputs["Value"], out.inputs["Geo NdL"])
        links.new(lunit.outputs["Vector"], out.inputs["Light Unit"])

    return _build_sub_group(
        SUB_TOON_SHADOW,
        (
            ("Color", "NodeSocketColor", (1.0, 1.0, 1.0, 1.0)),
            (SHADOW_LIGHT_POSITION, "NodeSocketVector", (0.0, 300.0, -400.0)),
            (SHADOW_MASK_SOCKET, "NodeSocketFloat", 1.0),
            (SHADOW_WARMTH_SOCKET, "NodeSocketFloat", 0.0),
            (SHADOW_SSS, "NodeSocketFloat", SHADOW_SSS_DEFAULT),
            (FACE_SDF, "NodeSocketColor", (0.5, 0.5, 0.5, 1.0)),
            (FACE_SDF_USE, "NodeSocketFloat", 0.0),
            (HEAD_FORWARD, "NodeSocketVector", (0.0, -1.0, 0.0)),
            (HEAD_RIGHT, "NodeSocketVector", (1.0, 0.0, 0.0)),
        ),
        (
            ("Color", "NodeSocketColor"),
            ("Lit Raw", "NodeSocketFloat"),
            ("Lit High", "NodeSocketFloat"),
            ("Light Tint", "NodeSocketColor"),
            ("Geo NdL", "NodeSocketFloat"),
            ("Light Unit", "NodeSocketVector"),
        ),
        _build,
        rebuild=rebuild,
    )


def _vec_math(nodes, op, label="", location=(0, 0)):
    node = nodes.new("ShaderNodeVectorMath")
    node.operation = op
    if label:
        node.label = label
    node.location = location
    return node


def _sep_rgb(nodes, links, sock, loc=(0, 0)):
    try:
        sep = nodes.new("ShaderNodeSeparateColor")
        outs = (sep.outputs["Red"], sep.outputs["Green"], sep.outputs["Blue"])
    except Exception:
        sep = nodes.new("ShaderNodeSeparateRGB")
        outs = (sep.outputs[0], sep.outputs[1], sep.outputs[2])
    sep.location = loc
    links.new(sock, sep.inputs[0])
    return sep, outs


def _comb_rgb(nodes, links, r, g, b, loc=(0, 0)):
    try:
        comb = nodes.new("ShaderNodeCombineColor")
    except Exception:
        comb = nodes.new("ShaderNodeCombineRGB")
    comb.location = loc
    links.new(r, comb.inputs[0])
    links.new(g, comb.inputs[1])
    links.new(b, comb.inputs[2])
    return comb, comb.outputs[0]


def _gamma_rgb(nodes, links, sock, exp, label, loc=(0, 0)):
    lx, ly = loc
    sep, (r, g, b) = _sep_rgb(nodes, links, sock, (lx, ly))
    created = [sep]
    outs = []
    for idx, ch in enumerate((r, g, b)):
        cy = ly - idx * 80
        mx = math_node(nodes, "MAXIMUM", 1e-5, f"{label} Safe {idx}", (lx + 140, cy), clamp=False)
        links.new(ch, mx.inputs[0])
        pw = math_node(nodes, "POWER", exp, f"{label} Pow {idx}", (lx + 280, cy), clamp=False)
        links.new(mx.outputs[0], pw.inputs[0])
        created.extend((mx, pw))
        outs.append(pw.outputs[0])
    comb, col_out = _comb_rgb(nodes, links, outs[0], outs[1], outs[2], (lx + 420, ly))
    created.append(comb)
    return created, col_out


def _map_range(nodes, links, val_sock, fmin, fmax, tmin, tmax, label, loc, smooth=True):
    node = nodes.new("ShaderNodeMapRange")
    node.label = label
    node.location = loc
    node.data_type = "FLOAT"
    node.interpolation_type = "SMOOTHSTEP" if smooth else "LINEAR"
    node.clamp = True
    node.inputs[1].default_value = float(fmin)
    node.inputs[2].default_value = float(fmax)
    node.inputs[3].default_value = float(tmin)
    node.inputs[4].default_value = float(tmax)
    if val_sock is not None:
        links.new(val_sock, node.inputs[0])
    return node, node.outputs[0]


def sub_studio_pbr_group(rebuild=False):
    """Stage 2.5: 经典卡渲纯净精修阶段 v6（硬切天使环 + 多层通透阴影 + 眼眸宝石增艳，100% 哑光零发油）。

    直接承接 Stage 2（MMT_Sub_ToonShadow）的用户阴影与真实几何自投影输出，彻底杜绝发油/塑料感：
    - 零程序化菲涅尔边缘光、零 (N·H)^4 塑料布林冯反光；
    - 六项纯二次元插画级精修：
      1. 二阶色相阶梯深褶皱阴影（深 N·L 区域冷蓝紫/暖玫瑰紫偏移，豁免面部 SDF 与眼眸）；
      2. 暗部通透渐变与天光冷反射（纯法线朝向与近界通透呼吸，零视角塑料油膜）；
      3. 显式丝袜零贴图哑光透肤（随主光阴影明暗同步）；
      4. 眼瞳宝石通透增艳与神之眼元素辉光；
      5. 原神/二次元硬切锯齿头发天使环（随主光移动、仅作用于受光发冠、不爆白不冲撞手绘高光）；
      6. 保色相高光柔膝（>0.94 温和压缩，豁免瞳孔/星目/宝石）。
    """
    existing = bpy.data.node_groups.get(SUB_STUDIO_PBR)
    if existing is not None and not rebuild:
        present_in = {s.name for s in mmt_compat.group_sockets(existing, "INPUT")}
        has_ao = any(n.bl_idname == "ShaderNodeAmbientOcclusion" for n in existing.nodes)
        has_polish = any(n.label == "Classic Cel Polish v10" for n in existing.nodes)
        if not ({"Lit Raw", "Lit High", "Light Tint", SHADOW_MASK_SOCKET,
                 "Geo NdL", "Light Unit", FACE_SDF_USE} <= present_in) \
                or has_ao or not has_polish:
            rebuild = True

    def _build(group):
        nodes, links = group.nodes, group.links
        src = nodes.new("NodeGroupInput")
        src.location = (-1380, 0)
        out = nodes.new("NodeGroupOutput")
        out.location = (2540, 120)

        # ---- 0. Live GPU Uniforms ----
        style_node, style_vec = mmt_compat.live_vector_node(
            group, LIVE_STYLE_PARAMS_ATTR, LIVE_STYLE_MARKER, (-1380, -220))
        if style_vec is not None:
            style_sep = nodes.new("ShaderNodeSeparateXYZ")
            style_sep.label = "Style Params XYZ"
            style_sep.location = (-1160, -220)
            links.new(style_vec, style_sep.inputs["Vector"])
            polish_mix = style_sep.outputs["X"]
            adv_shd_eff = style_sep.outputs["Y"]
            hair_hl_eff = style_sep.outputs["Z"]
        else:
            z_val = nodes.new("ShaderNodeValue")
            z_val.outputs[0].default_value = 0.0
            z_val.location = (-1160, -220)
            style_sep = z_val
            polish_mix = z_val.outputs[0]
            adv_shd_eff = z_val.outputs[0]
            hair_hl_eff = z_val.outputs[0]

        sp_node, sp_vec = mmt_compat.live_vector_node(
            group, LIVE_SHADOW_PARAMS_ATTR, "Classic Live Shadow Params", (-1380, -380))
        if sp_vec is not None:
            sp_sep = nodes.new("ShaderNodeSeparateXYZ")
            sp_sep.label = "Classic Shadow Params Split"
            sp_sep.location = (-1160, -380)
            links.new(sp_vec, sp_sep.inputs[0])
            sp_gate_n, spg_f, spg_a, spg_b, live_shd_str = mix_float(
                group, "Classic Live Shadow Str", (-960, -380), factor=0.0)
            links.new(sp_sep.outputs["Y"], spg_f)
            spg_a.default_value = 1.0
            links.new(sp_sep.outputs["X"], spg_b)
            sp_extra = [sp_node, sp_sep, sp_gate_n]
        else:
            sp_one = nodes.new("ShaderNodeValue")
            sp_one.outputs[0].default_value = 1.0
            sp_one.location = (-1160, -380)
            live_shd_str = sp_one.outputs[0]
            sp_extra = [sp_one]

        v10_node, v10_vec = mmt_compat.live_vector_node(
            group, LIVE_V10_PARAMS_ATTR, "Classic Live V10 Params", (-1380, -820))
        if v10_vec is not None:
            v10_sep = nodes.new("ShaderNodeSeparateXYZ")
            v10_sep.label = "V10 Params (Rim, Metal, GemGlow)"
            v10_sep.location = (-1160, -820)
            links.new(v10_vec, v10_sep.inputs["Vector"])
            cel_rim_eff = v10_sep.outputs["X"]
            metal_cel_eff = v10_sep.outputs["Y"]
            gem_glow_eff = v10_sep.outputs["Z"]
            sp_extra.extend([v10_node, v10_sep])
        else:
            v10_d1 = nodes.new("ShaderNodeValue"); v10_d1.outputs[0].default_value = 0.55; v10_d1.location = (-1160, -820)
            v10_d2 = nodes.new("ShaderNodeValue"); v10_d2.outputs[0].default_value = 0.80; v10_d2.location = (-1160, -880)
            v10_d3 = nodes.new("ShaderNodeValue"); v10_d3.outputs[0].default_value = 0.90; v10_d3.location = (-1160, -940)
            cel_rim_eff, metal_cel_eff, gem_glow_eff = v10_d1.outputs[0], v10_d2.outputs[0], v10_d3.outputs[0]
            sp_extra.extend([v10_d1, v10_d2, v10_d3])

        v10e_node, v10e_vec = mmt_compat.live_vector_node(
            group, LIVE_V10_EXTRA_ATTR, "Classic Live V10 Extra", (-1380, -980))
        if v10e_vec is not None:
            v10e_sep = nodes.new("ShaderNodeSeparateXYZ")
            v10e_sep.label = "V10 Extra (HairHeight)"
            v10e_sep.location = (-1160, -980)
            links.new(v10e_vec, v10e_sep.inputs["Vector"])
            hair_hl_height = v10e_sep.outputs["X"]
            sp_extra.extend([v10e_node, v10e_sep])
        else:
            v10_h0 = nodes.new("ShaderNodeValue"); v10_h0.outputs[0].default_value = 0.0; v10_h0.location = (-1160, -980)
            hair_hl_height = v10_h0.outputs[0]
            sp_extra.append(v10_h0)

        geo = nodes.new("ShaderNodeNewGeometry")
        geo.location = (-1380, -560)
        n_sep = nodes.new("ShaderNodeSeparateXYZ")
        n_sep.label = "Geo Normal XYZ"
        n_sep.location = (-1160, -720)
        links.new(geo.outputs["Normal"], n_sep.inputs["Vector"])
        n_z = n_sep.outputs["Z"]

        ndv = _vec_math(nodes, "DOT_PRODUCT", "N dot V", (-1160, -560))
        links.new(geo.outputs["Normal"], ndv.inputs[0])
        links.new(geo.outputs["Incoming"], ndv.inputs[1])
        ndv_clamp = math_node(nodes, "MAXIMUM", 0.0, "N.V Clamp", (-980, -560), clamp=True)
        links.new(ndv.outputs["Value"], ndv_clamp.inputs[0])
        one_m_v = math_node(nodes, "SUBTRACT", None, "1 - N.V", (-800, -560), clamp=True)
        one_m_v.inputs[0].default_value = 1.0
        links.new(ndv_clamp.outputs[0], one_m_v.inputs[1])

        lit_hi_h = math_node(nodes, "MULTIPLY", 0.5, "Lit High Half", (-1160, 140), clamp=True)
        links.new(src.outputs["Lit High"], lit_hi_h.inputs[0])
        lit_avg = math_node(nodes, "MULTIPLY_ADD", 0.5, "Lit Blend", (-980, 180), clamp=True)
        links.new(src.outputs["Lit Raw"], lit_avg.inputs[0])
        links.new(lit_hi_h.outputs[0], lit_avg.inputs[2])

        base_bw = nodes.new("ShaderNodeRGBToBW")
        base_bw.label = "Base Luma"
        base_bw.location = (-1160, 280)
        links.new(src.outputs["Base Color"], base_bw.inputs[0])

        # ---- 1. Material Masks (Skin, Eye Iris, Eye Highlight, Gem, Tights, Hair) ----
        skin_n, skin_w = _map_range(nodes, links, src.outputs[SHADOW_WARMTH_SOCKET], 0.65, 0.90, 0.0, 1.0, "Skin Mask", (-860, 420))
        one_m_skin = math_node(nodes, "SUBTRACT", None, "1 - Skin", (-680, 420), clamp=True)
        one_m_skin.inputs[0].default_value = 1.0
        links.new(skin_w, one_m_skin.inputs[1])

        one_m_sdf = math_node(nodes, "SUBTRACT", None, "1 - FaceSDF", (-680, 300), clamp=True)
        one_m_sdf.inputs[0].default_value = 1.0
        links.new(src.outputs[FACE_SDF_USE], one_m_sdf.inputs[1])

        # Eye Iris band (Surface PBR == 0.24)
        ei_lo_n, ei_lo = _map_range(nodes, links, src.outputs[SURFACE_PBR_SOCKET], 0.22, 0.23, 0.0, 1.0, "Eye Iris Lo", (-860, 620))
        ei_hi_n, ei_hi = _map_range(nodes, links, src.outputs[SURFACE_PBR_SOCKET], 0.25, 0.26, 1.0, 0.0, "Eye Iris Hi", (-860, 500))
        eye_iris_n = math_node(nodes, "MULTIPLY", None, "Eye Iris Mask", (-680, 560), clamp=True)
        links.new(ei_lo, eye_iris_n.inputs[0])
        links.new(ei_hi, eye_iris_n.inputs[1])
        eye_iris_w = eye_iris_n.outputs[0]
        one_m_ei = math_node(nodes, "SUBTRACT", None, "1 - EyeIris", (-520, 560), clamp=True)
        one_m_ei.inputs[0].default_value = 1.0
        links.new(eye_iris_w, one_m_ei.inputs[1])

        # Eye Highlight / Star-Eye band (Surface PBR == 0.29)
        eh_lo_n, eh_lo = _map_range(nodes, links, src.outputs[SURFACE_PBR_SOCKET], 0.27, 0.28, 0.0, 1.0, "Eye HL Lo", (-860, 860))
        eh_hi_n, eh_hi = _map_range(nodes, links, src.outputs[SURFACE_PBR_SOCKET], 0.30, 0.31, 1.0, 0.0, "Eye HL Hi", (-860, 740))
        eye_hl_n = math_node(nodes, "MULTIPLY", None, "Eye HL Mask", (-680, 800), clamp=True)
        links.new(eh_lo, eye_hl_n.inputs[0])
        links.new(eh_hi, eye_hl_n.inputs[1])
        eye_hl_w = eye_hl_n.outputs[0]
        one_m_eh = math_node(nodes, "SUBTRACT", None, "1 - EyeHL", (-520, 800), clamp=True)
        one_m_eh.inputs[0].default_value = 1.0
        links.new(eye_hl_w, one_m_eh.inputs[1])

        gm_lo_n, gm_lo = _map_range(nodes, links, src.outputs[SURFACE_PBR_SOCKET], 0.76, 0.80, 0.0, 1.0, "Gem Lo", (-860, 220))
        gm_hi_n, gm_hi = _map_range(nodes, links, src.outputs[SURFACE_PBR_SOCKET], 0.84, 0.88, 1.0, 0.0, "Gem Hi", (-860, 60))
        gm_band = math_node(nodes, "MULTIPLY", None, "Gem Band", (-680, 140), clamp=True)
        links.new(gm_lo, gm_band.inputs[0])
        links.new(gm_hi, gm_band.inputs[1])
        gem_w_n = math_node(nodes, "MULTIPLY", None, "Gem Mask", (-520, 140), clamp=True)
        links.new(gm_band.outputs[0], gem_w_n.inputs[0])
        links.new(one_m_skin.outputs[0], gem_w_n.inputs[1])
        gem_w = gem_w_n.outputs[0]
        one_m_gem = math_node(nodes, "SUBTRACT", None, "1 - Gem", (-360, 140), clamp=True)
        one_m_gem.inputs[0].default_value = 1.0
        links.new(gem_w, one_m_gem.inputs[1])

        non_eg1 = math_node(nodes, "MULTIPLY", None, "Non Eye1", (-360, 560), clamp=True)
        links.new(one_m_ei.outputs[0], non_eg1.inputs[0])
        links.new(one_m_eh.outputs[0], non_eg1.inputs[1])
        non_eye_gem = math_node(nodes, "MULTIPLY", None, "Non EyeGem", (-200, 560), clamp=True)
        links.new(non_eg1.outputs[0], non_eye_gem.inputs[0])
        links.new(one_m_gem.outputs[0], non_eye_gem.inputs[1])

        tg_lo_n, tg_lo = _map_range(nodes, links, src.outputs[SURFACE_PBR_SOCKET], 0.56, 0.58, 0.0, 1.0, "Tights Lo", (-860, -140))
        tg_hi_n, tg_hi = _map_range(nodes, links, src.outputs[SURFACE_PBR_SOCKET], 0.62, 0.64, 1.0, 0.0, "Tights Hi", (-860, -280))
        tg_band = math_node(nodes, "MULTIPLY", None, "Tights Band", (-680, -200), clamp=True)
        links.new(tg_lo, tg_band.inputs[0])
        links.new(tg_hi, tg_band.inputs[1])
        tights_w_n = math_node(nodes, "MULTIPLY", None, "Tights Mask", (-520, -200), clamp=True)
        links.new(tg_band.outputs[0], tights_w_n.inputs[0])
        links.new(one_m_skin.outputs[0], tights_w_n.inputs[1])
        tights_w = tights_w_n.outputs[0]
        one_m_tights = math_node(nodes, "SUBTRACT", None, "1 - Tights", (-360, -200), clamp=True)
        one_m_tights.inputs[0].default_value = 1.0
        links.new(tights_w, one_m_tights.inputs[1])

        # Hair-Only Mask: Shadow Warmth == 0.28 AND Shadow Mask >= 0.85 AND non-eye AND non-FaceSDF
        hw_lo_n, hw_lo = _map_range(nodes, links, src.outputs[SHADOW_WARMTH_SOCKET], 0.18, 0.24, 0.0, 1.0, "Hair Warmth Lo", (-860, 1080))
        hw_hi_n, hw_hi = _map_range(nodes, links, src.outputs[SHADOW_WARMTH_SOCKET], 0.32, 0.40, 1.0, 0.0, "Hair Warmth Hi", (-860, 960))
        hsm_n, hsm_hi = _map_range(nodes, links, src.outputs[SHADOW_MASK_SOCKET], 0.70, 0.90, 0.0, 1.0, "Hair ShadowMask Gate", (-680, 1120))
        hm1 = math_node(nodes, "MULTIPLY", None, "Hair Mask 1", (-680, 1000), clamp=True)
        links.new(hw_lo, hm1.inputs[0])
        links.new(hw_hi, hm1.inputs[1])
        hm2 = math_node(nodes, "MULTIPLY", None, "Hair Mask 2", (-520, 1040), clamp=True)
        links.new(hm1.outputs[0], hm2.inputs[0])
        links.new(hsm_hi, hm2.inputs[1])
        hm3 = math_node(nodes, "MULTIPLY", None, "Hair Mask 3", (-360, 1040), clamp=True)
        links.new(hm2.outputs[0], hm3.inputs[0])
        links.new(non_eg1.outputs[0], hm3.inputs[1])
        hair_mask_n = math_node(nodes, "MULTIPLY", None, "Hair Only Mask", (-200, 1040), clamp=True)
        links.new(hm3.outputs[0], hair_mask_n.inputs[0])
        links.new(one_m_sdf.outputs[0], hair_mask_n.inputs[1])
        hair_w = hair_mask_n.outputs[0]

        # ---- 2A. Crisp Hard-Stepped 2nd-Tier Deep Core Shadow (ZERO smooth gradient!) ----
        one_m_lit_raw = math_node(nodes, "SUBTRACT", None, "1 - LitRaw", (-160, 20), clamp=True)
        one_m_lit_raw.inputs[0].default_value = 1.0
        links.new(src.outputs["Lit Raw"], one_m_lit_raw.inputs[1])
        # Razor-clean flat anime 2nd step (width 0.03 -> flat cel color block, ZERO 3D gradient!)
        deep_raw_n, deep_raw = _map_range(nodes, links, src.outputs["Geo NdL"], -0.22, -0.19, 1.0, 0.0, "Deep Fold Raw", (-160, 180))
        deep_lg_n, deep_lg = _map_range(nodes, links, base_bw.outputs[0], 0.03, 0.18, 0.0, 1.0, "Deep Fold Luma Guard", (-160, 320))

        df1 = math_node(nodes, "MULTIPLY", None, "Deep Fac 1", (20, 180), clamp=True)
        links.new(deep_raw, df1.inputs[0])
        links.new(one_m_lit_raw.outputs[0], df1.inputs[1])
        df2 = math_node(nodes, "MULTIPLY", None, "Deep Fac 2", (160, 180), clamp=True)
        links.new(df1.outputs[0], df2.inputs[0])
        links.new(one_m_sdf.outputs[0], df2.inputs[1])
        df2b = math_node(nodes, "MULTIPLY", None, "Deep Fac NonSkin", (230, 180), clamp=True)
        links.new(df2.outputs[0], df2b.inputs[0])
        links.new(one_m_skin.outputs[0], df2b.inputs[1])
        df3 = math_node(nodes, "MULTIPLY", None, "Deep Fac 3", (300, 180), clamp=True)
        links.new(df2b.outputs[0], df3.inputs[0])
        links.new(non_eye_gem.outputs[0], df3.inputs[1])
        df4 = math_node(nodes, "MULTIPLY", None, "Deep Fac 4", (440, 180), clamp=True)
        links.new(df3.outputs[0], df4.inputs[0])
        links.new(src.outputs[SHADOW_MASK_SOCKET], df4.inputs[1])
        df5 = math_node(nodes, "MULTIPLY", None, "Deep Fac 5", (580, 180), clamp=True)
        links.new(df4.outputs[0], df5.inputs[0])
        links.new(live_shd_str, df5.inputs[1])
        df6 = math_node(nodes, "MULTIPLY", None, "Deep Fac 6", (720, 180), clamp=True)
        links.new(df5.outputs[0], df6.inputs[0])
        links.new(adv_shd_eff, df6.inputs[1])
        df7 = math_node(nodes, "MULTIPLY", None, "Deep Fac 7", (860, 180), clamp=True)
        links.new(df6.outputs[0], df7.inputs[0])
        links.new(deep_lg, df7.inputs[1])
        deep_fac = math_node(nodes, "MULTIPLY", 0.85, "Deep Fold Weight", (1000, 180), clamp=True)
        links.new(df7.outputs[0], deep_fac.inputs[0])

        deep_tint_n, dt_f, dt_a, dt_b, deep_tint_col = mix(
            nodes, "MIX", 0.0, "Deep Fold Hue Palette", (220, 340))
        links.new(skin_w, dt_f)
        dt_a.default_value = (0.76, 0.80, 0.94, 1.0)  # Crisp deep cool-indigo 2nd flat step (cloth / hair)
        dt_b.default_value = (0.90, 0.82, 0.85, 1.0)  # Unused on bare skin (gated out by one_m_skin)

        deep_mul, dm_f, dm_a, dm_b, after_deep = mix(
            nodes, "MULTIPLY", 0.0, "2nd-Tier Deep Fold Shadow", (440, 360))
        links.new(deep_fac.outputs[0], dm_f)
        links.new(src.outputs["Color"], dm_a)
        links.new(deep_tint_col, dm_b)
        deep_nodes = [
            one_m_lit_raw, deep_raw_n, deep_lg_n, df1, df2, df2b, df3, df4, df5, df6, df7,
            deep_fac, deep_tint_n, deep_mul,
        ]

        # ---- 2B. Zero additive grey fog in shadows (dark clothes stay rich & crisp dark!) ----
        after_bounce = after_deep
        bounce_nodes = []

        # ---- 3. Zero-Texture Matte Tights Skin-Through (shadow-obeying, zero plastic gloss) ----
        sheer_c_n, sheer_c = _map_range(nodes, links, ndv_clamp.outputs[0], 0.25, 0.92, 0.0, 1.0, "Tights Center N.V", (-160, -560))
        edge_d_n, edge_d = _map_range(nodes, links, one_m_v.outputs[0], 0.45, 0.92, 0.0, 1.0, "Tights Grazing Edge", (-160, -700))
        dk_tg_n, dk_tg = _map_range(nodes, links, base_bw.outputs[0], 0.18, 0.48, 1.0, 0.0, "Dark Tights Factor", (-160, -840))

        tg_skin_lit, tsl_f, tsl_a, tsl_b, tg_skin_col = mix(
            nodes, "MIX", 0.0, "Tights Shaded Skin", (40, -520))
        links.new(lit_avg.outputs[0], tsl_f)
        tsl_a.default_value = (0.66, 0.46, 0.44, 1.0)
        tsl_b.default_value = (0.86, 0.66, 0.60, 1.0)

        tg_str = math_node(nodes, "MULTIPLY_ADD", 0.12, "Tights Sheer Gain", (40, -680), clamp=True)
        tg_str.inputs[2].default_value = 0.06
        links.new(dk_tg, tg_str.inputs[0])
        tg_s1 = math_node(nodes, "MULTIPLY", None, "Tights Sheer x NV", (220, -680), clamp=True)
        links.new(sheer_c, tg_s1.inputs[0])
        links.new(tg_str.outputs[0], tg_s1.inputs[1])
        tg_sheer_fac = math_node(nodes, "MULTIPLY", None, "Tights Sheer Fac", (400, -680), clamp=True)
        links.new(tg_s1.outputs[0], tg_sheer_fac.inputs[0])
        links.new(tights_w, tg_sheer_fac.inputs[1])

        tights_skin_mix, tsm_f, tsm_a, tsm_b, after_tg_sheer = mix(
            nodes, "MIX", 0.0, "Tights Skin Sheerness", (960, 200))
        links.new(tg_sheer_fac.outputs[0], tsm_f)
        links.new(after_bounce, tsm_a)
        links.new(tg_skin_col, tsm_b)

        tg_edg_g = math_node(nodes, "MULTIPLY_ADD", 0.08, "Tights Edge Gain", (40, -840), clamp=True)
        tg_edg_g.inputs[2].default_value = 0.06
        links.new(dk_tg, tg_edg_g.inputs[0])
        tg_e1 = math_node(nodes, "MULTIPLY", None, "Tights Edge x Grazing", (220, -840), clamp=True)
        links.new(edge_d, tg_e1.inputs[0])
        links.new(tg_edg_g.outputs[0], tg_e1.inputs[1])
        tg_e2 = math_node(nodes, "MULTIPLY", None, "Tights Edge Fac", (400, -840), clamp=True)
        links.new(tg_e1.outputs[0], tg_e2.inputs[0])
        links.new(tights_w, tg_e2.inputs[1])
        tights_edge_mul, tem_f, tem_a, tem_b, after_tights = mix(
            nodes, "MULTIPLY", 0.0, "Tights Edge Density", (1120, 200))
        links.new(tg_e2.outputs[0], tem_f)
        links.new(after_tg_sheer, tem_a)
        tem_b.default_value = (0.20, 0.19, 0.24, 1.0)

        # ---- 4. Pure Illustration Eye Jewel Pop & Gem Radiance (zero plastic sheen!) ----
        eye_hsv = mmt_compat.gn_node(nodes, "ShaderNodeHueSaturation")
        eye_pop_nodes = []
        if eye_hsv is not None:
            eye_hsv.label = "Eye Jewel Chroma"
            eye_hsv.location = (1120, 560)
            eye_hsv.inputs["Hue"].default_value = 0.5
            eye_hsv.inputs["Saturation"].default_value = 1.15
            eye_hsv.inputs["Value"].default_value = 1.05
            links.new(eye_iris_w, eye_hsv.inputs["Fac"])
            links.new(after_tights, eye_hsv.inputs["Color"])
            after_eye_chroma = eye_hsv.outputs["Color"]
            eye_pop_nodes.append(eye_hsv)
        else:
            after_eye_chroma = after_tights

        cl_n, cl_mask = _map_range(nodes, links, base_bw.outputs[0], 0.64, 0.90, 0.0, 0.28, "Eye Catchlight Band", (900, 420))
        cl_w = math_node(nodes, "MULTIPLY", None, "Eye Catchlight Lift", (1120, 420), clamp=True)
        links.new(cl_mask, cl_w.inputs[0])
        links.new(eye_iris_w, cl_w.inputs[1])
        eye_hl_lift = math_node(nodes, "MULTIPLY", 0.26, "Star-Eye Lift", (1120, 720), clamp=True)
        links.new(eye_hl_w, eye_hl_lift.inputs[0])
        eye_sparkle_fac = math_node(nodes, "ADD", None, "Eye Sparkle Total", (1280, 520), clamp=True)
        links.new(cl_w.outputs[0], eye_sparkle_fac.inputs[0])
        links.new(eye_hl_lift.outputs[0], eye_sparkle_fac.inputs[1])

        eye_sparkle_add, esp_f, esp_a, esp_b, after_eye = mix(
            nodes, "ADD", 0.0, "Eye Jewel Sparkle", (1340, 200))
        links.new(eye_sparkle_fac.outputs[0], esp_f)
        links.new(after_eye_chroma, esp_a)
        links.new(after_eye_chroma, esp_b)
        eye_pop_nodes.extend([cl_n, cl_w, eye_hl_lift, eye_sparkle_fac, eye_sparkle_add])

        # ---- Shared Camera-Space Normal & Key Light (used by Metal Shine & Hair Angel Ring) ----
        ncam = nodes.new("ShaderNodeVectorTransform")
        ncam.label = "Hair Normal Camera"
        ncam.vector_type = "NORMAL"
        ncam.convert_from = "WORLD"
        ncam.convert_to = "CAMERA"
        ncam.location = (40, 1260)
        links.new(geo.outputs["Normal"], ncam.inputs["Vector"])
        nc_sep = nodes.new("ShaderNodeSeparateXYZ")
        nc_sep.label = "Hair Ncam XYZ"
        nc_sep.location = (220, 1260)
        links.new(ncam.outputs["Vector"], nc_sep.inputs["Vector"])

        lcam = nodes.new("ShaderNodeVectorTransform")
        lcam.label = "Hair KeyLight Camera"
        lcam.vector_type = "VECTOR"
        lcam.convert_from = "WORLD"
        lcam.convert_to = "CAMERA"
        lcam.location = (40, 1080)
        links.new(src.outputs["Light Unit"], lcam.inputs["Vector"])
        lc_sep = nodes.new("ShaderNodeSeparateXYZ")
        lc_sep.label = "Hair Lcam XYZ"
        lc_sep.location = (220, 1080)
        links.new(lcam.outputs["Vector"], lc_sep.inputs["Vector"])

        lc_y_lo = math_node(nodes, "MAXIMUM", -0.75, "Hair LcY Min", (380, 1080))
        links.new(lc_sep.outputs["Y"], lc_y_lo.inputs[0])
        lc_y_c = math_node(nodes, "MINIMUM", 0.75, "Hair LcY Clamp", (520, 1080))
        links.new(lc_y_lo.outputs[0], lc_y_c.inputs[0])

        lc_x_lo = math_node(nodes, "MAXIMUM", -0.75, "Hair LcX Min", (380, 940))
        links.new(lc_sep.outputs["X"], lc_x_lo.inputs[0])
        lc_x_c = math_node(nodes, "MINIMUM", 0.75, "Hair LcX Clamp", (520, 940))
        links.new(lc_x_lo.outputs[0], lc_x_c.inputs[0])

        # ---- Shared Base HSV (strictly gates Gold Trim & Ornament Crystal pixels) ----
        base_hsv_sep = mmt_compat.gn_node(nodes, "ShaderNodeSeparateColor")
        if base_hsv_sep is not None:
            try:
                base_hsv_sep.mode = "HSV"
            except Exception:
                pass
            base_hsv_sep.label = "Base Color HSV"
            base_hsv_sep.location = (-1160, 420)
            links.new(src.outputs["Base Color"], base_hsv_sep.inputs[0])
            base_h = base_hsv_sep.outputs[0]
            base_s = base_hsv_sep.outputs[1]
            base_v = base_hsv_sep.outputs[2]
            hsv_extra = [base_hsv_sep]
        else:
            z_h = nodes.new("ShaderNodeValue"); z_h.outputs[0].default_value = 0.0; z_h.location = (-1160, 420)
            base_h = base_s = base_v = z_h.outputs[0]
            hsv_extra = [z_h]

        # ---- 4B. Hard-Cut Comic Metal & Gold-Trim Shine Blocks (ZERO cloth/hair/skin spill!) ----
        one_m_hair = math_node(nodes, "SUBTRACT", None, "1 - Hair", (-40, 1040), clamp=True)
        one_m_hair.inputs[0].default_value = 1.0
        links.new(hair_w, one_m_hair.inputs[1])

        mt_lo_n, mt_lo = _map_range(nodes, links, src.outputs[SURFACE_PBR_SOCKET], 0.88, 0.90, 0.0, 1.0, "Metal Exp Lo", (-860, -1040))
        mt_hi_n, mt_hi = _map_range(nodes, links, src.outputs[SURFACE_PBR_SOCKET], 0.94, 0.96, 1.0, 0.0, "Metal Exp Hi", (-860, -1160))
        metal_exp = math_node(nodes, "MULTIPLY", None, "Metal Explicit", (-680, -1100), clamp=True)
        links.new(mt_lo, metal_exp.inputs[0])
        links.new(mt_hi, metal_exp.inputs[1])

        # Ornament (0.42) & gold-trim cloth (0.48) ONLY -> HSV warm-gold pixel filter
        og_lo_n, og_lo = _map_range(nodes, links, src.outputs[SURFACE_PBR_SOCKET], 0.39, 0.41, 0.0, 1.0, "OrnGold Lo", (-860, -1280))
        og_hi_n, og_hi = _map_range(nodes, links, src.outputs[SURFACE_PBR_SOCKET], 0.49, 0.51, 1.0, 0.0, "OrnGold Hi", (-860, -1400))
        orn_gold_slot = math_node(nodes, "MULTIPLY", None, "OrnGold Slot", (-680, -1340), clamp=True)
        links.new(og_lo, orn_gold_slot.inputs[0])
        links.new(og_hi, orn_gold_slot.inputs[1])

        gh_lo_n, gh_lo = _map_range(nodes, links, base_h, 0.035, 0.060, 0.0, 1.0, "Gold H Lo", (-520, -1220))
        gh_hi_n, gh_hi = _map_range(nodes, links, base_h, 0.145, 0.175, 1.0, 0.0, "Gold H Hi", (-520, -1340))
        gs_lo_n, gs_lo = _map_range(nodes, links, base_s, 0.16, 0.26, 0.0, 1.0, "Gold S Lo", (-520, -1460))
        gs_hi_n, gs_hi = _map_range(nodes, links, base_s, 0.76, 0.88, 1.0, 0.0, "Gold S Hi", (-520, -1580))
        gv_lo_n, gv_lo = _map_range(nodes, links, base_v, 0.26, 0.40, 0.0, 1.0, "Gold V Lo", (-520, -1700))

        gp1 = math_node(nodes, "MULTIPLY", None, "Gold Px 1", (-340, -1280), clamp=True)
        links.new(gh_lo, gp1.inputs[0]); links.new(gh_hi, gp1.inputs[1])
        gp2 = math_node(nodes, "MULTIPLY", None, "Gold Px 2", (-340, -1460), clamp=True)
        links.new(gs_lo, gp2.inputs[0]); links.new(gs_hi, gp2.inputs[1])
        gp3 = math_node(nodes, "MULTIPLY", None, "Gold Px 3", (-180, -1360), clamp=True)
        links.new(gp1.outputs[0], gp3.inputs[0]); links.new(gp2.outputs[0], gp3.inputs[1])
        gp4 = math_node(nodes, "MULTIPLY", None, "Gold Px 4", (-20, -1460), clamp=True)
        links.new(gp3.outputs[0], gp4.inputs[0]); links.new(gv_lo, gp4.inputs[1])
        gold_px = math_node(nodes, "MULTIPLY", None, "Gold Trim Mask", (140, -1400), clamp=True)
        links.new(gp4.outputs[0], gold_px.inputs[0]); links.new(orn_gold_slot.outputs[0], gold_px.inputs[1])

        mm1 = math_node(nodes, "ADD", None, "Metal Raw Mask", (300, -1240), clamp=True)
        links.new(metal_exp.outputs[0], mm1.inputs[0]); links.new(gold_px.outputs[0], mm1.inputs[1])
        mm2 = math_node(nodes, "MULTIPLY", None, "Metal NonSkin", (440, -1240), clamp=True)
        links.new(mm1.outputs[0], mm2.inputs[0]); links.new(one_m_skin.outputs[0], mm2.inputs[1])
        mm3 = math_node(nodes, "MULTIPLY", None, "Metal NonEye", (580, -1240), clamp=True)
        links.new(mm2.outputs[0], mm3.inputs[0]); links.new(non_eg1.outputs[0], mm3.inputs[1])
        metal_w_n = math_node(nodes, "MULTIPLY", None, "Metal Comic Mask", (720, -1240), clamp=True)
        links.new(mm3.outputs[0], metal_w_n.inputs[0]); links.new(one_m_hair.outputs[0], metal_w_n.inputs[1])
        metal_w = metal_w_n.outputs[0]

        # Diagonal view-space flat comic shine stripes (ZERO Phong gradient!)
        md1 = math_node(nodes, "MULTIPLY_ADD", 0.38, "Metal Diag XY", (300, -1040))
        links.new(nc_sep.outputs["X"], md1.inputs[0])
        links.new(nc_sep.outputs["Y"], md1.inputs[2])
        m_diag = math_node(nodes, "MULTIPLY_ADD", -0.18, "Metal Diag Light", (460, -1040))
        links.new(lc_x_c.outputs[0], m_diag.inputs[0])
        links.new(md1.outputs[0], m_diag.inputs[2])

        ms1_lo_n, ms1_lo = _map_range(nodes, links, m_diag.outputs[0], 0.10, 0.15, 0.0, 1.0, "Metal Slash1 Lo", (620, -960))
        ms1_hi_n, ms1_hi = _map_range(nodes, links, m_diag.outputs[0], 0.33, 0.38, 1.0, 0.0, "Metal Slash1 Hi", (620, -1080))
        ms1 = math_node(nodes, "MULTIPLY", None, "Metal Slash 1", (780, -1020), clamp=True)
        links.new(ms1_lo, ms1.inputs[0]); links.new(ms1_hi, ms1.inputs[1])

        ms2_lo_n, ms2_lo = _map_range(nodes, links, m_diag.outputs[0], -0.22, -0.18, 0.0, 1.0, "Metal Slash2 Lo", (620, -1380))
        ms2_hi_n, ms2_hi = _map_range(nodes, links, m_diag.outputs[0], -0.10, -0.06, 1.0, 0.0, "Metal Slash2 Hi", (620, -1500))
        ms2_raw = math_node(nodes, "MULTIPLY", None, "Metal Slash 2", (780, -1440), clamp=True)
        links.new(ms2_lo, ms2_raw.inputs[0]); links.new(ms2_hi, ms2_raw.inputs[1])
        ms2 = math_node(nodes, "MULTIPLY", 0.58, "Metal Slash 2 W", (920, -1440), clamp=True)
        links.new(ms2_raw.outputs[0], ms2.inputs[0])

        m_slash = math_node(nodes, "ADD", None, "Metal Slash Total", (940, -1100), clamp=True)
        links.new(ms1.outputs[0], m_slash.inputs[0]); links.new(ms2.outputs[0], m_slash.inputs[1])

        # Recessed dark facet for crisp comic 3-tone metallic contrast
        m_dk_n, m_dk = _map_range(nodes, links, m_diag.outputs[0], -0.42, -0.34, 1.0, 0.0, "Metal Dark Facet", (780, -1600))
        m_dk_w1 = math_node(nodes, "MULTIPLY", None, "Metal Dark x Mask", (940, -1600), clamp=True)
        links.new(m_dk, m_dk_w1.inputs[0]); links.new(metal_w, m_dk_w1.inputs[1])
        m_dk_w2 = math_node(nodes, "MULTIPLY", None, "Metal Dark x Str", (1080, -1600), clamp=True)
        links.new(m_dk_w1.outputs[0], m_dk_w2.inputs[0]); links.new(metal_cel_eff, m_dk_w2.inputs[1])
        m_dk_fac = math_node(nodes, "MULTIPLY", 0.30, "Metal Dark Fac", (1220, -1600), clamp=True)
        links.new(m_dk_w2.outputs[0], m_dk_fac.inputs[0])

        metal_dark_mul, mdf_f, mdf_a, mdf_b, after_metal_dk = mix(
            nodes, "MULTIPLY", 0.0, "Comic Metal Dark Facet", (1420, 200))
        links.new(m_dk_fac.outputs[0], mdf_f)
        links.new(after_eye, mdf_a)
        mdf_b.default_value = (0.70, 0.66, 0.62, 1.0)

        m_lit_sc = math_node(nodes, "MULTIPLY_ADD", 0.65, "Metal Lit Scale", (940, -1240), clamp=True)
        m_lit_sc.inputs[2].default_value = 0.35
        links.new(src.outputs["Lit Raw"], m_lit_sc.inputs[0])
        ms_g1 = math_node(nodes, "MULTIPLY", None, "Metal Shine G1", (1100, -1140), clamp=True)
        links.new(m_slash.outputs[0], ms_g1.inputs[0]); links.new(metal_w, ms_g1.inputs[1])
        ms_g2 = math_node(nodes, "MULTIPLY", None, "Metal Shine G2", (1240, -1140), clamp=True)
        links.new(ms_g1.outputs[0], ms_g2.inputs[0]); links.new(m_lit_sc.outputs[0], ms_g2.inputs[1])
        ms_g3 = math_node(nodes, "MULTIPLY", None, "Metal Shine G3", (1380, -1140), clamp=False)
        links.new(ms_g2.outputs[0], ms_g3.inputs[0]); links.new(metal_cel_eff, ms_g3.inputs[1])
        ms_g4 = math_node(nodes, "MULTIPLY", 0.84, "Metal Shine Scale", (1520, -1140), clamp=False)
        links.new(ms_g3.outputs[0], ms_g4.inputs[0])
        metal_shine_fac = math_node(nodes, "MINIMUM", 0.90, "Metal Shine Fac", (1660, -1140), clamp=True)
        links.new(ms_g4.outputs[0], metal_shine_fac.inputs[0])

        m_col_sc = _vec_math(nodes, "SCALE", "Metal Base Lift", (1100, -1360))
        m_col_sc.inputs["Scale"].default_value = 1.56
        links.new(src.outputs["Base Color"], m_col_sc.inputs[0])
        m_col_add = _vec_math(nodes, "ADD", "Metal Gold Bias", (1260, -1360))
        m_col_add.inputs[1].default_value = (0.30, 0.27, 0.19)
        links.new(m_col_sc.outputs["Vector"], m_col_add.inputs[0])
        m_col_tgt, _mcf, mc_a, mc_b, metal_shine_col = mix(
            nodes, "MIX", 0.55, "Metal Shine Target", (1420, -1360))
        links.new(m_col_add.outputs["Vector"], mc_a)
        mc_b.default_value = (1.06, 1.02, 0.92, 1.0)

        metal_shine_mix, msm_f, msm_a, msm_b, after_metal = mix(
            nodes, "MIX", 0.0, "Comic Metal Hard Shine", (1580, 200))
        links.new(metal_shine_fac.outputs[0], msm_f)
        links.new(after_metal_dk, msm_a)
        links.new(metal_shine_col, msm_b)

        metal_nodes = [
            one_m_hair, mt_lo_n, mt_hi_n, metal_exp, og_lo_n, og_hi_n, orn_gold_slot,
            gh_lo_n, gh_hi_n, gs_lo_n, gs_hi_n, gv_lo_n, gp1, gp2, gp3, gp4, gold_px,
            mm1, mm2, mm3, metal_w_n, md1, m_diag, ms1_lo_n, ms1_hi_n, ms1,
            ms2_lo_n, ms2_hi_n, ms2_raw, ms2, m_slash, m_dk_n, m_dk_w1, m_dk_w2, m_dk_fac,
            metal_dark_mul, m_lit_sc, ms_g1, ms_g2, ms_g3, ms_g4, metal_shine_fac,
            m_col_sc, m_col_add, m_col_tgt, metal_shine_mix,
        ] + hsv_extra

        # ---- 4C. Gem & Vision Real HDR Elemental Glow (triggers Genshin Bloom!) ----
        # Explicit Gems/Visions (0.82) + vivid crystal drops inside 0.42 ornament slots ONLY
        orn_lo_n, orn_lo = _map_range(nodes, links, src.outputs[SURFACE_PBR_SOCKET], 0.40, 0.41, 0.0, 1.0, "OrnOnly Lo", (620, -40))
        orn_hi_n, orn_hi = _map_range(nodes, links, src.outputs[SURFACE_PBR_SOCKET], 0.43, 0.44, 1.0, 0.0, "OrnOnly Hi", (620, -160))
        orn_only = math_node(nodes, "MULTIPLY", None, "Ornament Slot Only", (780, -100), clamp=True)
        links.new(orn_lo, orn_only.inputs[0]); links.new(orn_hi, orn_only.inputs[1])

        js_n, js_hi = _map_range(nodes, links, base_s, 0.74, 0.86, 0.0, 1.0, "Orn Jewel High Sat", (780, -240))
        jv_n, jv_hi = _map_range(nodes, links, base_v, 0.46, 0.62, 0.0, 1.0, "Orn Jewel Bright Val", (780, -360))
        oj1 = math_node(nodes, "MULTIPLY", None, "Orn Jewel SV", (940, -240), clamp=True)
        links.new(js_hi, oj1.inputs[0]); links.new(jv_hi, oj1.inputs[1])
        oj2 = math_node(nodes, "MULTIPLY", None, "Orn Jewel Slot", (940, -100), clamp=True)
        links.new(oj1.outputs[0], oj2.inputs[0]); links.new(orn_only.outputs[0], oj2.inputs[1])
        oj3 = math_node(nodes, "MULTIPLY", None, "Orn Jewel Clean", (1100, -100), clamp=True)
        links.new(oj2.outputs[0], oj3.inputs[0]); links.new(one_m_skin.outputs[0], oj3.inputs[1])
        oj4 = math_node(nodes, "MULTIPLY", None, "Orn Jewel NonHair", (1240, -100), clamp=True)
        links.new(oj3.outputs[0], oj4.inputs[0]); links.new(one_m_hair.outputs[0], oj4.inputs[1])
        orn_jewel_w = math_node(nodes, "MULTIPLY", 0.72, "Orn Jewel Weight", (1380, -100), clamp=True)
        links.new(oj4.outputs[0], orn_jewel_w.inputs[0])

        gem_glow_mask_n = math_node(nodes, "ADD", None, "Gem Vision Glow Mask", (1520, -40), clamp=True)
        links.new(gem_w, gem_glow_mask_n.inputs[0])
        links.new(orn_jewel_w.outputs[0], gem_glow_mask_n.inputs[1])
        gem_glow_mask = gem_glow_mask_n.outputs[0]

        gem_hsv = mmt_compat.gn_node(nodes, "ShaderNodeHueSaturation")
        if gem_hsv is not None:
            gem_hsv.label = "Gem Elemental Radiance"
            gem_hsv.location = (1740, 200)
            gem_hsv.inputs["Hue"].default_value = 0.5
            gem_hsv.inputs["Saturation"].default_value = 1.26
            gem_hsv.inputs["Value"].default_value = 1.14
            links.new(gem_glow_mask, gem_hsv.inputs["Fac"])
            links.new(after_metal, gem_hsv.inputs["Color"])
            gem_chroma_col = gem_hsv.outputs["Color"]
            gem_extra_nodes = [gem_hsv]
        else:
            gem_chroma_col = after_metal
            gem_extra_nodes = []

        # Real HDR Self-Luminous Elemental Core (glows cleanly even in shade -> drives Genshin Glow!)
        gem_lit = math_node(nodes, "MULTIPLY_ADD", 0.35, "Gem Lit Scale", (1100, 40), clamp=True)
        gem_lit.inputs[2].default_value = 0.65
        links.new(lit_avg.outputs[0], gem_lit.inputs[0])
        gem_core = math_node(nodes, "MULTIPLY_ADD", 0.55, "Gem Inner Core", (1260, 40), clamp=False)
        gem_core.inputs[2].default_value = 0.65
        links.new(ndv_clamp.outputs[0], gem_core.inputs[0])
        gg1 = math_node(nodes, "MULTIPLY", None, "Gem Glow G1", (1420, 40), clamp=False)
        links.new(gem_glow_mask, gg1.inputs[0]); links.new(gem_glow_eff, gg1.inputs[1])
        gg2 = math_node(nodes, "MULTIPLY", None, "Gem Glow G2", (1580, 40), clamp=False)
        links.new(gg1.outputs[0], gg2.inputs[0]); links.new(gem_lit.outputs[0], gg2.inputs[1])
        gg3 = math_node(nodes, "MULTIPLY", None, "Gem Glow G3", (1740, 40), clamp=False)
        links.new(gg2.outputs[0], gg3.inputs[0]); links.new(gem_core.outputs[0], gg3.inputs[1])
        gem_hdr_gain = math_node(nodes, "MULTIPLY_ADD", 1.35, "Gem Vision HDR Gain", (1900, 40), clamp=False)
        gem_hdr_gain.inputs[2].default_value = 1.0
        links.new(gg3.outputs[0], gem_hdr_gain.inputs[0])

        gem_hdr_scale = _vec_math(nodes, "SCALE", "Gem Vision HDR Glow", (1920, 200))
        links.new(gem_chroma_col, gem_hdr_scale.inputs[0])
        links.new(gem_hdr_gain.outputs[0], gem_hdr_scale.inputs["Scale"])
        after_jewels = gem_hdr_scale.outputs["Vector"]

        eye_pop_nodes.extend([
            orn_lo_n, orn_hi_n, orn_only, js_n, jv_n, oj1, oj2, oj3, oj4, orn_jewel_w,
            gem_glow_mask_n, gem_lit, gem_core, gg1, gg2, gg3, gem_hdr_gain, gem_hdr_scale,
        ] + gem_extra_nodes)

        # ---- 5. Genshin Hard-Cut Anime Hair Angel Ring (Height Control + White-Hair Crystal Rim) ----
        h_shift_base = math_node(nodes, "MULTIPLY_ADD", 0.11, "Hair Ring Base Height", (660, 1080))
        h_shift_base.inputs[2].default_value = 0.34
        links.new(lc_y_c.outputs[0], h_shift_base.inputs[0])
        h_shift = math_node(nodes, "ADD", None, "Hair Ring Height", (800, 1080))
        links.new(h_shift_base.outputs[0], h_shift.inputs[0])
        links.new(hair_hl_height, h_shift.inputs[1])

        lc_x_sc = math_node(nodes, "MULTIPLY", 0.14, "Hair LcX Shift", (660, 940))
        links.new(lc_x_c.outputs[0], lc_x_sc.inputs[0])
        tilt_x = math_node(nodes, "SUBTRACT", None, "Hair Tilt X", (800, 1200))
        links.new(nc_sep.outputs["X"], tilt_x.inputs[0])
        links.new(lc_x_sc.outputs[0], tilt_x.inputs[1])
        tilt_x2 = math_node(nodes, "MULTIPLY", None, "Hair Tilt X2", (940, 1200))
        links.new(tilt_x.outputs[0], tilt_x2.inputs[0])
        links.new(tilt_x.outputs[0], tilt_x2.inputs[1])
        arc_curve = math_node(nodes, "MULTIPLY_ADD", -0.18, "Hair Arc Curve", (1080, 1260))
        links.new(tilt_x2.outputs[0], arc_curve.inputs[0])
        links.new(nc_sep.outputs["Y"], arc_curve.inputs[2])
        y_arc = math_node(nodes, "SUBTRACT", None, "Hair Y Arc", (1220, 1200))
        links.new(arc_curve.outputs[0], y_arc.inputs[0])
        links.new(h_shift.outputs[0], y_arc.inputs[1])

        # Broad, sweeping anime M-shaped notches along continuous camera-space X
        p1_in = math_node(nodes, "MULTIPLY_ADD", 3.6, "Hair Wave1 In", (540, 1440))
        p1_in.inputs[2].default_value = 0.25
        links.new(tilt_x.outputs[0], p1_in.inputs[0])
        t1_pp = math_node(nodes, "PINGPONG", 0.5, "Hair TriWave 1", (700, 1440))
        links.new(p1_in.outputs[0], t1_pp.inputs[0])
        t1 = math_node(nodes, "MULTIPLY", 2.0, "Hair Tri1 [0..1]", (840, 1440), clamp=True)
        links.new(t1_pp.outputs[0], t1.inputs[0])

        p2_in = math_node(nodes, "MULTIPLY_ADD", 7.4, "Hair Wave2 In", (540, 1580))
        p2_in.inputs[2].default_value = 0.61
        links.new(tilt_x.outputs[0], p2_in.inputs[0])
        t2_pp = math_node(nodes, "PINGPONG", 0.5, "Hair TriWave 2", (700, 1580))
        links.new(p2_in.outputs[0], t2_pp.inputs[0])
        t2 = math_node(nodes, "MULTIPLY", 2.0, "Hair Tri2 [0..1]", (840, 1580), clamp=True)
        links.new(t2_pp.outputs[0], t2.inputs[0])

        t1_c = math_node(nodes, "SUBTRACT", 0.5, "Hair Tri1 Center", (980, 1440))
        links.new(t1.outputs[0], t1_c.inputs[0])
        t2_c = math_node(nodes, "SUBTRACT", 0.5, "Hair Tri2 Center", (980, 1580))
        links.new(t2.outputs[0], t2_c.inputs[0])
        j2 = math_node(nodes, "MULTIPLY", 0.018, "Hair Jag Fine", (1120, 1580))
        links.new(t2_c.outputs[0], j2.inputs[0])
        jag = math_node(nodes, "MULTIPLY_ADD", 0.044, "Hair Zigzag Offset", (1260, 1480))
        links.new(t1_c.outputs[0], jag.inputs[0])
        links.new(j2.outputs[0], jag.inputs[2])

        cl_p2 = math_node(nodes, "MULTIPLY", 0.25, "Hair Clump2", (980, 1320))
        links.new(t2.outputs[0], cl_p2.inputs[0])
        clump = math_node(nodes, "MULTIPLY_ADD", 0.75, "Hair Clump Signal", (1120, 1320), clamp=True)
        links.new(t1.outputs[0], clump.inputs[0])
        links.new(cl_p2.outputs[0], clump.inputs[2])
        gap_n, gap_cut = _map_range(nodes, links, clump.outputs[0], 0.08, 0.16, 0.0, 1.0, "Hair Strand Gap Cut", (1280, 1320))

        abs_tx = math_node(nodes, "ABSOLUTE", None, "Hair Abs TiltX", (980, 1080))
        links.new(tilt_x.outputs[0], abs_tx.inputs[0])
        h_env_n, h_env = _map_range(nodes, links, abs_tx.outputs[0], 0.22, 0.68, 1.0, 0.0, "Hair Crescent Taper", (1140, 1080))

        y_main = math_node(nodes, "ADD", None, "Hair Main Y", (1420, 1380))
        links.new(y_arc.outputs[0], y_main.inputs[0])
        links.new(jag.outputs[0], y_main.inputs[1])
        bm_lo_n, bm_lo = _map_range(nodes, links, y_main.outputs[0], -0.056, -0.032, 0.0, 1.0, "Hair Main Lo", (1580, 1440))
        bm_hi_n, bm_hi = _map_range(nodes, links, y_main.outputs[0], 0.032, 0.056, 1.0, 0.0, "Hair Main Hi", (1580, 1300))
        bm_raw = math_node(nodes, "MULTIPLY", None, "Hair Main Band", (1740, 1380), clamp=True)
        links.new(bm_lo, bm_raw.inputs[0])
        links.new(bm_hi, bm_raw.inputs[1])

        # White-hair crystalline outer cel border (delicate ice-sky framing on white/silver hair)
        bo_lo_n, bo_lo = _map_range(nodes, links, y_main.outputs[0], -0.072, -0.054, 0.0, 1.0, "Hair Outer Lo", (1580, 1620))
        bo_hi_n, bo_hi = _map_range(nodes, links, y_main.outputs[0], 0.054, 0.072, 1.0, 0.0, "Hair Outer Hi", (1580, 1500))
        bo_raw = math_node(nodes, "MULTIPLY", None, "Hair Outer Band", (1740, 1560), clamp=True)
        links.new(bo_lo, bo_raw.inputs[0]); links.new(bo_hi, bo_raw.inputs[1])
        one_m_bm = math_node(nodes, "SUBTRACT", None, "1 - Hair Main", (1880, 1500), clamp=True)
        one_m_bm.inputs[0].default_value = 1.0
        links.new(bm_raw.outputs[0], one_m_bm.inputs[1])
        bo_rim = math_node(nodes, "MULTIPLY", None, "Hair Outer Border", (2020, 1560), clamp=True)
        links.new(bo_raw.outputs[0], bo_rim.inputs[0]); links.new(one_m_bm.outputs[0], bo_rim.inputs[1])

        y_sub_off = math_node(nodes, "MULTIPLY_ADD", 0.55, "Hair Sub Offset", (1420, 1140))
        y_sub_off.inputs[2].default_value = 0.095
        links.new(jag.outputs[0], y_sub_off.inputs[0])
        y_sub = math_node(nodes, "ADD", None, "Hair Sub Y", (1560, 1140))
        links.new(y_arc.outputs[0], y_sub.inputs[0])
        links.new(y_sub_off.outputs[0], y_sub.inputs[1])
        bs_lo_n, bs_lo = _map_range(nodes, links, y_sub.outputs[0], -0.022, -0.010, 0.0, 1.0, "Hair Sub Lo", (1720, 1200))
        bs_hi_n, bs_hi = _map_range(nodes, links, y_sub.outputs[0], 0.010, 0.022, 1.0, 0.0, "Hair Sub Hi", (1720, 1060))
        bs_raw = math_node(nodes, "MULTIPLY", None, "Hair Sub Band", (1880, 1140), clamp=True)
        links.new(bs_lo, bs_raw.inputs[0])
        links.new(bs_hi, bs_raw.inputs[1])
        bs_w = math_node(nodes, "MULTIPLY", 0.28, "Hair Sub Weight", (2020, 1140), clamp=True)
        links.new(bs_raw.outputs[0], bs_w.inputs[0])

        ring_sum = math_node(nodes, "ADD", None, "Hair Dual Band", (2020, 1320), clamp=True)
        links.new(bm_raw.outputs[0], ring_sum.inputs[0])
        links.new(bs_w.outputs[0], ring_sum.inputs[1])
        ring_gap = math_node(nodes, "MULTIPLY", None, "Hair Jagged Gap", (2160, 1320), clamp=True)
        links.new(ring_sum.outputs[0], ring_gap.inputs[0])
        links.new(gap_cut, ring_gap.inputs[1])
        ring_shape = math_node(nodes, "MULTIPLY", None, "Hair Jagged Shape", (2300, 1320), clamp=True)
        links.new(ring_gap.outputs[0], ring_shape.inputs[0])
        links.new(h_env, ring_shape.inputs[1])

        bo_gap = math_node(nodes, "MULTIPLY", None, "Hair Outer Gap", (2160, 1560), clamp=True)
        links.new(bo_rim.outputs[0], bo_gap.inputs[0]); links.new(gap_cut, bo_gap.inputs[1])
        bo_shape = math_node(nodes, "MULTIPLY", None, "Hair Outer Shape", (2300, 1560), clamp=True)
        links.new(bo_gap.outputs[0], bo_shape.inputs[0]); links.new(h_env, bo_shape.inputs[1])

        tc_gen = nodes.new("ShaderNodeTexCoord")
        tc_gen.label = "Hair Rest Height Coord"
        tc_gen.location = (1140, 760)
        gen_sep = nodes.new("ShaderNodeSeparateXYZ")
        gen_sep.label = "Hair Rest Gen XYZ"
        gen_sep.location = (1280, 760)
        links.new(tc_gen.outputs["Generated"], gen_sep.inputs["Vector"])
        # Adapt head-height gate smoothly when user lowers Hair Ring Height (< 0) for wide hats
        hh_neg = math_node(nodes, "MINIMUM", 0.0, "Hair Height Neg", (1140, 640))
        links.new(hair_hl_height, hh_neg.inputs[0])
        gen_z_adj = math_node(nodes, "MULTIPLY_ADD", -0.28, "Hair GenZ Adj", (1280, 640))
        links.new(hh_neg.outputs[0], gen_z_adj.inputs[0])
        links.new(gen_sep.outputs["Z"], gen_z_adj.inputs[2])
        hl_top_n, hl_top = _map_range(nodes, links, gen_z_adj.outputs[0], 0.75, 0.84, 0.0, 1.0, "Hair Head Height Gate", (1420, 720))

        hl_lit_n, hl_lit = _map_range(nodes, links, src.outputs["Lit Raw"], 0.35, 0.78, 0.0, 1.0, "Hair HL Lit Gate", (1420, 960))
        # When user lowers Hair Ring Height (< 0) for wide hats, gently relax the n_z crown gate
        # so the ring drops cleanly onto forehead bangs while Generated.z still blocks chest hair.
        nz_adj = math_node(nodes, "MULTIPLY_ADD", -0.95, "Hair NZ Adj", (1280, 840))
        links.new(hh_neg.outputs[0], nz_adj.inputs[0])
        links.new(n_z, nz_adj.inputs[2])
        hl_crn_n, hl_crn = _map_range(nodes, links, nz_adj.outputs[0], 0.18, 0.48, 0.0, 1.0, "Hair HL Crown Gate", (1420, 840))
        hl_ctr_n, hl_ctr = _map_range(nodes, links, ndv_clamp.outputs[0], 0.32, 0.58, 0.0, 1.0, "Hair HL Anti-Oil Gate", (1420, 580))

        hg1 = math_node(nodes, "MULTIPLY", None, "Hair Gate 1", (1620, 880), clamp=True)
        links.new(hair_w, hg1.inputs[0])
        links.new(hl_lit, hg1.inputs[1])
        hg2 = math_node(nodes, "MULTIPLY", None, "Hair Gate 2", (1760, 880), clamp=True)
        links.new(hg1.outputs[0], hg2.inputs[0])
        links.new(hl_crn, hg2.inputs[1])
        hg2b = math_node(nodes, "MULTIPLY", None, "Hair Gate HeadTop", (1760, 740), clamp=True)
        links.new(hg2.outputs[0], hg2b.inputs[0])
        links.new(hl_top, hg2b.inputs[1])
        hg3 = math_node(nodes, "MULTIPLY", None, "Hair Gate 3", (1900, 880), clamp=True)
        links.new(hg2b.outputs[0], hg3.inputs[0])
        links.new(hl_ctr, hg3.inputs[1])
        hg4 = math_node(nodes, "MULTIPLY", None, "Hair Gate Shape", (2040, 880), clamp=True)
        links.new(hg3.outputs[0], hg4.inputs[0])
        links.new(ring_shape.outputs[0], hg4.inputs[1])
        hg5 = math_node(nodes, "MULTIPLY", None, "Hair Gate Str", (2180, 880), clamp=False)
        links.new(hg4.outputs[0], hg5.inputs[0])
        links.new(hair_hl_eff, hg5.inputs[1])
        hg6 = math_node(nodes, "MULTIPLY", 0.44, "Hair Gate Scale", (2320, 880), clamp=False)
        links.new(hg5.outputs[0], hg6.inputs[0])
        ring_fac = math_node(nodes, "MINIMUM", 0.70, "Hair Angel Ring Fac", (2460, 880), clamp=True)
        links.new(hg6.outputs[0], ring_fac.inputs[0])

        # White-hair delicate crystal sky-blue border + pure pearl inner sheen
        lh_n, light_hair = _map_range(nodes, links, base_bw.outputs[0], 0.48, 0.72, 0.0, 1.0, "Light Hair Factor", (1900, 1440))
        wr1 = math_node(nodes, "MULTIPLY", None, "WhiteRim G1", (2040, 1440), clamp=True)
        links.new(hg3.outputs[0], wr1.inputs[0]); links.new(bo_shape.outputs[0], wr1.inputs[1])
        wr2 = math_node(nodes, "MULTIPLY", None, "WhiteRim G2", (2180, 1440), clamp=True)
        links.new(wr1.outputs[0], wr2.inputs[0]); links.new(light_hair, wr2.inputs[1])
        wr3 = math_node(nodes, "MULTIPLY", None, "WhiteRim Str", (2320, 1440), clamp=True)
        links.new(wr2.outputs[0], wr3.inputs[0]); links.new(hair_hl_eff, wr3.inputs[1])
        wr_fac = math_node(nodes, "MULTIPLY", 0.50, "White Hair Crystal Border Fac", (2460, 1440), clamp=True)
        links.new(wr3.outputs[0], wr_fac.inputs[0])

        white_rim_mix, wrm_f, wrm_a, wrm_b, after_white_rim = mix(
            nodes, "MIX", 0.0, "White Hair Crystal Rim", (2060, 200))
        links.new(wr_fac.outputs[0], wrm_f)
        links.new(after_jewels, wrm_a)
        wrm_b.default_value = (0.58, 0.77, 0.99, 1.0)

        hl_sc = _vec_math(nodes, "SCALE", "Hair HL Base Lift", (1420, 440))
        hl_sc.inputs["Scale"].default_value = 1.48
        links.new(src.outputs["Base Color"], hl_sc.inputs[0])
        hl_add = _vec_math(nodes, "ADD", "Hair HL Pastel Bias", (1580, 440))
        hl_add.inputs[1].default_value = (0.065, 0.062, 0.080)
        links.new(hl_sc.outputs["Vector"], hl_add.inputs[0])
        hl_cap = _vec_math(nodes, "MINIMUM", "Hair HL Cap", (1740, 440))
        hl_cap.inputs[1].default_value = (1.02, 1.01, 1.04)
        links.new(hl_add.outputs["Vector"], hl_cap.inputs[0])
        hl_tgt_n, _htf, ht_a, ht_b, hl_target = mix(
            nodes, "MIX", 0.16, "Hair HL Target Tint", (1900, 440))
        links.new(hl_cap.outputs["Vector"], ht_a)
        ht_b.default_value = (1.02, 1.00, 0.98, 1.0)

        hair_hl_mix, hhm_f, hhm_a, hhm_b, after_hair_hl = mix(
            nodes, "MIX", 0.0, "Hair Hard-Cut Angel Ring", (2220, 200))
        links.new(ring_fac.outputs[0], hhm_f)
        links.new(after_white_rim, hhm_a)
        links.new(hl_target, hhm_b)

        hair_hl_nodes = [
            ncam, nc_sep, lcam, lc_sep, lc_y_lo, lc_y_c, h_shift_base, h_shift, lc_x_lo, lc_x_c, lc_x_sc,
            tilt_x, tilt_x2, arc_curve, y_arc, p1_in, t1_pp, t1,
            p2_in, t2_pp, t2, t1_c, t2_c, j2, jag, cl_p2, clump, gap_n, abs_tx, h_env_n,
            y_main, bm_lo_n, bm_hi_n, bm_raw, bo_lo_n, bo_hi_n, bo_raw, one_m_bm, bo_rim, bo_gap, bo_shape,
            y_sub_off, y_sub, bs_lo_n, bs_hi_n, bs_raw, bs_w,
            ring_sum, ring_gap, ring_shape, tc_gen, gen_sep, hh_neg, gen_z_adj, hl_top_n, hl_lit_n, hl_crn_n, hl_ctr_n,
            hg1, hg2, hg2b, hg3, hg4, hg5, hg6, ring_fac,
            lh_n, wr1, wr2, wr3, wr_fac, white_rim_mix,
            hl_sc, hl_add, hl_cap, hl_tgt_n, hair_hl_mix,
        ]

        # ---- 5B. Crisp 1-2px Hard-Cut Cel Backlight Rim Light (strictly lit silhouette, ZERO oil!) ----
        rm_edg_n, rm_edg = _map_range(nodes, links, one_m_v.outputs[0], 0.73, 0.79, 0.0, 1.0, "Cel Rim Hard Edge", (1900, 620))
        rm_dir_n, rm_dir = _map_range(nodes, links, src.outputs["Geo NdL"], 0.06, 0.36, 0.0, 1.0, "Cel Rim Lit Side", (1900, 740))
        rm_hd = math_node(nodes, "MULTIPLY_ADD", -0.30, "Cel Rim Hair Damp", (1900, 860), clamp=True)
        rm_hd.inputs[2].default_value = 1.0
        links.new(hair_w, rm_hd.inputs[0])
        one_m_gg = math_node(nodes, "SUBTRACT", None, "1 - GemGlow", (1900, 980), clamp=True)
        one_m_gg.inputs[0].default_value = 1.0
        links.new(gem_glow_mask, one_m_gg.inputs[1])

        rm1 = math_node(nodes, "MULTIPLY", None, "Cel Rim G1", (2060, 680), clamp=True)
        links.new(rm_edg, rm1.inputs[0]); links.new(rm_dir, rm1.inputs[1])
        rm2 = math_node(nodes, "MULTIPLY", None, "Cel Rim G2", (2200, 680), clamp=True)
        links.new(rm1.outputs[0], rm2.inputs[0]); links.new(non_eye_gem.outputs[0], rm2.inputs[1])
        rm3 = math_node(nodes, "MULTIPLY", None, "Cel Rim G3", (2340, 680), clamp=True)
        links.new(rm2.outputs[0], rm3.inputs[0]); links.new(one_m_gg.outputs[0], rm3.inputs[1])
        rm4 = math_node(nodes, "MULTIPLY", None, "Cel Rim G4", (2480, 680), clamp=True)
        links.new(rm3.outputs[0], rm4.inputs[0]); links.new(rm_hd.outputs[0], rm4.inputs[1])
        rm5 = math_node(nodes, "MULTIPLY", None, "Cel Rim LiveStr", (2620, 680), clamp=True)
        links.new(rm4.outputs[0], rm5.inputs[0]); links.new(live_shd_str, rm5.inputs[1])
        rm6 = math_node(nodes, "MULTIPLY", None, "Cel Rim Eff", (2760, 680), clamp=False)
        links.new(rm5.outputs[0], rm6.inputs[0]); links.new(cel_rim_eff, rm6.inputs[1])
        rm7 = math_node(nodes, "MULTIPLY", 0.58, "Cel Rim Scale", (2900, 680), clamp=False)
        links.new(rm6.outputs[0], rm7.inputs[0])
        cel_rim_fac = math_node(nodes, "MINIMUM", 0.72, "Cel Rim Fac", (3040, 680), clamp=True)
        links.new(rm7.outputs[0], cel_rim_fac.inputs[0])

        rc_sc = _vec_math(nodes, "SCALE", "Cel Rim Base Lift", (2060, 500))
        rc_sc.inputs["Scale"].default_value = 1.25
        links.new(src.outputs["Base Color"], rc_sc.inputs[0])
        rc_add = _vec_math(nodes, "ADD", "Cel Rim Sunlight Bias", (2200, 500))
        rc_add.inputs[1].default_value = (0.28, 0.27, 0.26)
        links.new(rc_sc.outputs["Vector"], rc_add.inputs[0])
        rc_mix, _rcf, rc_a, rc_b, rc_raw = mix(
            nodes, "MIX", 0.52, "Cel Rim Warm Tint", (2360, 500))
        links.new(rc_add.outputs["Vector"], rc_a)
        rc_b.default_value = (1.00, 0.97, 0.92, 1.0)
        rc_lt, _rltf, rlt_a, rlt_b, cel_rim_col = mix(
            nodes, "MULTIPLY", 1.0, "Cel Rim Light Tint", (2520, 500))
        links.new(rc_raw, rlt_a)
        links.new(src.outputs["Light Tint"], rlt_b)

        cel_rim_mix, crm_f, crm_a, crm_b, after_rim = mix(
            nodes, "MIX", 0.0, "Hard-Cut Cel Rim Light", (2380, 200))
        links.new(cel_rim_fac.outputs[0], crm_f)
        links.new(after_hair_hl, crm_a)
        links.new(cel_rim_col, crm_b)

        rim_v10_nodes = [
            rm_edg_n, rm_dir_n, rm_hd, one_m_gg, rm1, rm2, rm3, rm4, rm5, rm6, rm7, cel_rim_fac,
            rc_sc, rc_add, rc_mix, rc_lt, cel_rim_mix,
        ]

        # ---- 6. Hue-Preserving Highlight Soft-Knee (>0.94, exempts eyes, Visions & crystal gems!) ----
        peaks = nodes.new("ShaderNodeSeparateXYZ")
        peaks.location = (1380, -480)
        links.new(after_rim, peaks.inputs[0])
        response_nodes = [peaks]

        def scalar(op, name, a, b, x, y):
            n = math_node(nodes, op, None, name, (x, y), clamp=False)
            for socket, val in zip(n.inputs, (a, b)):
                if hasattr(val, "is_output"):
                    links.new(val, socket)
                else:
                    socket.default_value = val
            response_nodes.append(n)
            return n.outputs[0]

        peak_rg = scalar("MAXIMUM", "Peak RG", peaks.outputs[0], peaks.outputs[1], 1540, -480)
        peak = scalar("MAXIMUM", "Peak RGB", peak_rg, peaks.outputs[2], 1680, -480)
        above = scalar("SUBTRACT", "Above Diffuse Knee", peak, 0.94, 1540, -620)
        delta = scalar("MAXIMUM", "Highlight Excess", above, 0.0, 1680, -620)
        span = scalar("ADD", "Shoulder Width", delta, 0.14, 1540, -760)
        ratio = scalar("DIVIDE", "Peak Fraction", delta, span, 1680, -760)
        excess = scalar("MULTIPLY", "Highlight Loss", ratio, delta, 1840, -620)
        safe_peak = scalar("MAXIMUM", "Safe Peak", peak, 0.001, 1840, -480)
        loss = scalar("DIVIDE", "Relative Loss", excess, safe_peak, 1980, -560)
        gain = scalar("SUBTRACT", "Highlight Gain", 1.0, loss, 1980, -700)

        ex1 = math_node(nodes, "ADD", None, "Exempt Eye+Gem 1", (1680, -340), clamp=True)
        links.new(gem_glow_mask, ex1.inputs[0])
        links.new(eye_iris_w, ex1.inputs[1])
        ex2 = math_node(nodes, "ADD", None, "Exempt Eye+Gem All", (1840, -340), clamp=True)
        links.new(ex1.outputs[0], ex2.inputs[0])
        links.new(eye_hl_w, ex2.inputs[1])
        knee_mask = math_node(nodes, "SUBTRACT", None, "Soft-Knee Mask", (1980, -340), clamp=True)
        knee_mask.inputs[0].default_value = 1.0
        links.new(ex2.outputs[0], knee_mask.inputs[1])
        response_nodes.extend([ex1, ex2, knee_mask])

        shoulder, sh_fac, sh_a, sh_b, protected = mix(
            nodes, "MULTIPLY", 1.0, "Classic Cel Polish v10", (2560, 180))
        links.new(knee_mask.outputs[0], sh_fac)
        links.new(after_rim, sh_a)
        links.new(gain, sh_b)

        mix_out, mo_fac, mo_a, mo_b, final_out = mix(
            nodes, "MIX", 0.0, "Classic Polish Enable", (2760, 140))
        links.new(polish_mix, mo_fac)
        links.new(src.outputs["Color"], mo_a)
        links.new(protected, mo_b)

        f1_nodes = [
            style_sep, geo, n_sep, ndv, ndv_clamp, one_m_v, lit_hi_h, lit_avg, base_bw,
            skin_n, one_m_skin, one_m_sdf, ei_lo_n, ei_hi_n, eye_iris_n, one_m_ei,
            eh_lo_n, eh_hi_n, eye_hl_n, one_m_eh,
            gm_lo_n, gm_hi_n, gm_band, gem_w_n, one_m_gem, non_eg1, non_eye_gem,
            tg_lo_n, tg_hi_n, tg_band, tights_w_n, one_m_tights,
            hw_lo_n, hw_hi_n, hsm_n, hm1, hm2, hm3, hair_mask_n,
        ] + sp_extra
        if style_node is not None:
            f1_nodes.append(style_node)
        mmt_layout.frame(group, "① 实时参数与纯净材质门控", f1_nodes, color=mmt_layout.FRAME_LIGHT)

        f2_nodes = deep_nodes + bounce_nodes + [
            sheer_c_n, edge_d_n, dk_tg_n, tg_skin_lit, tg_str, tg_s1, tg_sheer_fac, tights_skin_mix,
            tg_edg_g, tg_e1, tg_e2, tights_edge_mul,
            shoulder, mix_out,
        ] + eye_pop_nodes + metal_nodes + rim_v10_nodes + response_nodes
        mmt_layout.frame(group, "② 二阶硬切深影 · 漫画金属 · 宝石HDR发光 · 逆光细边", f2_nodes, color=mmt_layout.FRAME_RIM)
        mmt_layout.frame(group, "③ 原神硬切锯齿头发天使环（高度可控 + 白发冰晶边）", hair_hl_nodes, color=mmt_layout.FRAME_COLOR)

        links.new(final_out, out.inputs["Color"])

    return _build_sub_group(
        SUB_STUDIO_PBR,
        (
            ("Color", "NodeSocketColor", (1.0, 1.0, 1.0, 1.0)),
            ("Base Color", "NodeSocketColor", (1.0, 1.0, 1.0, 1.0)),
            (SURFACE_PBR_SOCKET, "NodeSocketFloat", 0.0),
            (SHADOW_WARMTH_SOCKET, "NodeSocketFloat", 0.0),
            (SHADOW_MASK_SOCKET, "NodeSocketFloat", 1.0),
            ("Lit Raw", "NodeSocketFloat", 1.0),
            ("Lit High", "NodeSocketFloat", 1.0),
            ("Light Tint", "NodeSocketColor", (1.0, 1.0, 1.0, 1.0)),
            ("Geo NdL", "NodeSocketFloat", 1.0),
            ("Light Unit", "NodeSocketVector", (0.0, 0.6, 0.8)),
            (FACE_SDF_USE, "NodeSocketFloat", 0.0),
        ),
        (("Color", "NodeSocketColor"),),
        _build,
        rebuild=rebuild,
    )


def upgrade_stale_subgroups(scene=None):
    """Hot-upgrade outdated MMT_Sub_* groups in an open scene without resetting user work."""
    changed = False
    existing_sdf = bpy.data.node_groups.get(SUB_FACE_SDF)
    if existing_sdf is not None:
        hl_node = next((n for n in existing_sdf.nodes if n.label == "Head Forward Lit"), None)
        if hl_node is not None and abs(float(hl_node.inputs[1].default_value) - 0.02) > 0.01:
            sub_face_sdf_group(rebuild=True)
            changed = True
    existing_shd = bpy.data.node_groups.get(SUB_TOON_SHADOW)
    if existing_shd is not None and not any(n.label == "Cast Shadow Hard Cut v2" for n in existing_shd.nodes):
        sub_toon_shadow_group(scene=scene, rebuild=True)
        changed = True
    existing = bpy.data.node_groups.get(SUB_STUDIO_PBR)
    if existing is not None and not any(n.label == "Classic Cel Polish v10" for n in existing.nodes):
        sub_studio_pbr_group(rebuild=True)
        changed = True
    cyc_grp = bpy.data.node_groups.get("MikuMikuToon_Cycles_Toon")
    if cyc_grp is not None:
        try:
            from . import mmt_cycles
            if not mmt_cycles._cycles_v10_ready(cyc_grp):
                mmt_cycles.build_group()
                changed = True
        except Exception:
            pass
    if not changed:
        return False
    main_grp = bpy.data.node_groups.get(SHADING_GROUP)
    if main_grp is not None and is_modular_group(main_grp):
        try:
            _ensure_modular_studio_stage(main_grp)
        except Exception:
            pass
    for grp in (bpy.data.node_groups.get(SUB_FACE_SDF),
                bpy.data.node_groups.get(SUB_TOON_SHADOW),
                bpy.data.node_groups.get(SUB_STUDIO_PBR),
                main_grp,
                bpy.data.node_groups.get("MikuMikuToon_Cycles_Toon")):
        if grp is not None:
            try:
                grp.update_tag()
            except Exception:
                pass
    _invalidate_light()
    targets = [scene] if scene is not None else list(getattr(bpy.data, "scenes", ()) or ())
    for target in targets:
        if target is None:
            continue
        try:
            _migrate_defaults(target)
            if bool(getattr(target, "mmt_shadow_toon", False)):
                _set_shadow_maps(target, True)
                for grp in _shadow_trees():
                    _write_step(target, grp)
                    _sync_sdf_edge(grp, target)
            shadow_color_changed(target)
            try:
                from . import mmt_seethrough
                mmt_seethrough.setting_changed(target)
            except Exception:
                pass
            try:
                from . import mmt_edge
                mmt_edge.upgrade_festivity_edges(target)
            except Exception:
                pass
            apply_face_mask(target)
            _write_light(target)
            _sync_cycles_group(target)
        except Exception:
            pass
    try:
        dg = bpy.context.evaluated_depsgraph_get()
        if dg is not None:
            dg.update()
    except Exception:
        pass
    try:
        wm = getattr(bpy.context, "window_manager", None)
        for win in getattr(wm, "windows", ()) if wm is not None else ():
            screen = getattr(win, "screen", None)
            for area in getattr(screen, "areas", ()) if screen is not None else ():
                if area.type == "VIEW_3D":
                    area.tag_redraw()
    except Exception:
        pass
    return True


def _ensure_modular_studio_stage(group):
    """Ensure MODULAR_STUDIO_NODE sits cleanly before Main Shading on modular groups."""
    if not is_modular_group(group):
        return None
    ensure_shadow_mask(group)
    ensure_shadow_warmth(group)
    ensure_surface_pbr(group)
    studio = group.nodes.get(MODULAR_STUDIO_NODE)
    studio_grp = sub_studio_pbr_group()
    if studio is None:
        studio = group.nodes.new("ShaderNodeGroup")
        studio.name = MODULAR_STUDIO_NODE
        studio.label = "2.5 原神 1:1 增强 Genshin 1:1"
        studio.location = (-40, 200)
    studio.node_tree = studio_grp

    base = group.nodes.get(MODULAR_BASE_NODE)
    shadow = group.nodes.get(MODULAR_SHADOW_NODE)
    main = _shadow_main(group)
    source = _shadow_group_input(group)
    upstream = shadow if shadow is not None else base

    if upstream is not None and "Color" in studio.inputs:
        for link in list(studio.inputs["Color"].links):
            group.links.remove(link)
        group.links.new(_color_output(upstream), studio.inputs["Color"])
    if base is not None and "Base Color" in studio.inputs:
        for link in list(studio.inputs["Base Color"].links):
            group.links.remove(link)
        group.links.new(_color_output(base), studio.inputs["Base Color"])
    if source is not None:
        for sname in (SURFACE_PBR_SOCKET, SHADOW_WARMTH_SOCKET, SHADOW_MASK_SOCKET, FACE_SDF_USE):
            if sname in source.outputs and sname in studio.inputs:
                for link in list(studio.inputs[sname].links):
                    group.links.remove(link)
                group.links.new(source.outputs[sname], studio.inputs[sname])
    for sname in ("Lit Raw", "Lit High", "Light Tint", "Geo NdL", "Light Unit"):
        if sname in studio.inputs:
            for link in list(studio.inputs[sname].links):
                group.links.remove(link)
            if shadow is not None and sname in shadow.outputs:
                group.links.new(shadow.outputs[sname], studio.inputs[sname])
    if main is not None and "Color" in main.inputs:
        for link in list(main.inputs["Color"].links):
            group.links.remove(link)
        group.links.new(studio.outputs["Color"], main.inputs["Color"])
    return studio


def is_modular_group(group):
    """True when *group* uses the clean 9-node modular MMT_Sub_* architecture."""
    if group is None:
        return False
    return group.nodes.get(MODULAR_BASE_NODE) is not None


def _populate_modular_shading(group):
    """Populate *group* with the clean modular MMT shading pipeline."""
    base_grp = sub_base_color_group()
    studio_grp = sub_studio_pbr_group()
    rim_grp = sub_rim_light_group()
    ensure_surface_pbr(group)
    nodes, links = group.nodes, group.links
    nodes.clear()

    source = nodes.new("NodeGroupInput")
    source.location = (-880, 0)
    sink = nodes.new("NodeGroupOutput")
    sink.location = (860, 60)

    # 1. Base Color stage
    base = nodes.new("ShaderNodeGroup")
    base.name = MODULAR_BASE_NODE
    base.label = "1. 基础调色 Base Color"
    base.node_tree = base_grp
    base.location = (-560, 200)
    for sname in ("Base Color", "Hue", "Brightness", "Contrast",
                  "Specular Color", "Specular Sharpness", "Specular Strength",
                  "Detail Color", "Detail Normal", "Detail Sharpness", "Detail Strength"):
        if sname in source.outputs and sname in base.inputs:
            links.new(source.outputs[sname], base.inputs[sname])

    # 2.5 Genshin 1:1 In-Game stage (zero-cost pass-through in GENSHIN_CEL)
    ensure_shadow_mask(group)
    ensure_shadow_warmth(group)
    studio = nodes.new("ShaderNodeGroup")
    studio.name = MODULAR_STUDIO_NODE
    studio.label = "2.5 原神 1:1 增强 Genshin 1:1"
    studio.node_tree = studio_grp
    studio.location = (-40, 200)
    links.new(base.outputs["Color"], studio.inputs["Color"])
    links.new(base.outputs["Color"], studio.inputs["Base Color"])
    for sname in (SURFACE_PBR_SOCKET, SHADOW_WARMTH_SOCKET, SHADOW_MASK_SOCKET):
        if sname in source.outputs and sname in studio.inputs:
            links.new(source.outputs[sname], studio.inputs[sname])

    # 3. Rim Light stage (stage 2 Toon Shadow inserts cleanly between base & studio)
    rim = nodes.new("ShaderNodeGroup")
    rim.name = MODULAR_RIM_NODE
    rim.label = "3. 逆光边缘光 Rim Light"
    rim.node_tree = rim_grp
    rim.location = (-220, -160)
    for sname in ("Outline Color", "Outline Width", "Outline Strength",
                  RIM_LIGHT_MASK, RIM_LIGHT_DIRECTION):
        if sname in source.outputs and sname in rim.inputs:
            links.new(source.outputs[sname], rim.inputs[sname])

    # 4. Pure Emission=1.0 + Rim Mix + Single Combined Alpha Mix
    main_shader = nodes.new("ShaderNodeEmission")
    main_shader.location = (160, 200)
    main_shader.label = "Main Shading"
    main_shader.inputs["Strength"].default_value = 1.0
    links.new(studio.outputs["Color"], main_shader.inputs["Color"])

    alpha_mul = math_node(nodes, "MULTIPLY", None, "Alpha Combine", (120, -140), clamp=True)
    links.new(source.outputs["Alpha"], alpha_mul.inputs[0])
    links.new(source.outputs["Base Alpha"], alpha_mul.inputs[1])

    rim_mix = nodes.new("ShaderNodeMixShader")
    rim_mix.label = "4. 混合轮廓光"
    rim_mix.location = (360, 120)
    links.new(rim.outputs["Rim Factor"], rim_mix.inputs["Fac"])
    links.new(main_shader.outputs["Emission"], rim_mix.inputs[1])
    links.new(rim.outputs["Rim Shader"], rim_mix.inputs[2])

    clear = nodes.new("ShaderNodeBsdfTransparent")
    clear.label = "Transparent"
    clear.location = (360, -100)

    alpha_mix = nodes.new("ShaderNodeMixShader")
    alpha_mix.label = "5. 透明混合"
    alpha_mix.location = (600, 60)
    links.new(alpha_mul.outputs[0], alpha_mix.inputs["Fac"])
    links.new(clear.outputs["BSDF"], alpha_mix.inputs[1])
    links.new(rim_mix.outputs["Shader"], alpha_mix.inputs[2])

    mmt_layout.frame(group, "最终着色与透明输出 (纯 Emission=1.0)",
                     [main_shader, alpha_mul, rim_mix, clear, alpha_mix],
                     color=mmt_layout.FRAME_OUTPUT)

    links.new(alpha_mix.outputs["Shader"], sink.inputs["Shading"])
    links.new(base.outputs["Color"], sink.inputs["Color"])
    return group


def upgrade_modular_group(group, scene=None):
    """Upgrade a legacy 190-node flat MikuMikuToon_Shading in-place safely.

    Never clears ``group.interface``, preserving every existing material link
    and tuned socket default (Red Line #3).
    """
    if group is None or group.name != SHADING_GROUP:
        return False
    if is_modular_group(group):
        return False
    ensure_face_sdf_inputs(group)
    if RIM_LIGHT_DIRECTION not in _input_names(group):
        mmt_compat.add_group_socket(group, RIM_LIGHT_DIRECTION, "INPUT",
                                    "NodeSocketVector")
    had_shadow = (_shadow_labelled(group, SHADOW_MULTIPLY) is not None
                  or (scene is not None and bool(getattr(scene, "mmt_shadow_toon", False))))
    _populate_modular_shading(group)
    if had_shadow:
        build_shadow_chain(group, tint=_scene_tint(scene) if scene is not None else None)
    return True


def build_shading_group():
    group = bpy.data.node_groups.get(SHADING_GROUP)
    if group is not None and len(group.nodes):
        ensure_face_sdf_inputs(group)
        if not is_modular_group(group):
            upgrade_modular_group(group, getattr(bpy.context, "scene", None))
        return group
    for stale in [item for item in bpy.data.node_groups
                  if item.name.startswith(SHADING_GROUP + "_old") and item.users == 0]:
        try:
            bpy.data.node_groups.remove(stale)
        except Exception:
            pass
    if group is None:
        group = bpy.data.node_groups.new(SHADING_GROUP, "ShaderNodeTree")
    for name, kind, _ in INPUTS:
        mmt_compat.add_group_socket(group, name, "INPUT", kind)
    for name, kind in OUTPUTS:
        mmt_compat.add_group_socket(group, name, "OUTPUT", kind)
    for socket in mmt_compat.group_sockets(group, "INPUT"):
        for name, _kind, default in INPUTS:
            if socket.name == name and hasattr(socket, "default_value"):
                socket.default_value = default
    for socket in mmt_compat.group_sockets(group, "INPUT"):
        if socket.name == SHADOW_SSS and hasattr(socket, "default_value"):
            socket.default_value = _scene_sss(getattr(bpy.context, "scene", None))

    if RIM_LIGHT_DIRECTION not in _input_names(group):
        mmt_compat.add_group_socket(group, RIM_LIGHT_DIRECTION, "INPUT",
                                    "NodeSocketVector")
    for socket in mmt_compat.group_sockets(group, "INPUT"):
        if socket.name == RIM_LIGHT_DIRECTION and hasattr(socket, "default_value"):
            try:
                socket.default_value = _light_position(getattr(bpy.context, "scene", None))
            except Exception:
                socket.default_value = (0.0, 300.0, -400.0)

    _populate_modular_shading(group)
    return group


def apply_preset(group_node, values):
    for name, value in values.items():
        socket = group_node.inputs.get(name)
        if socket is None:
            continue
        try:
            if socket.type == "RGBA":
                socket.default_value = tuple(value)
            elif socket.type in ("VALUE", "INT"):
                socket.default_value = float(value)
            else:


                print("[MikuMikuToon] preset entry %s maps to a socket of type %s, skipped" % (name, socket.type))
        except Exception as error:
            print("[MikuMikuToon] cannot write preset entry %s: %s" % (name, error))




# ---------------------------------------------------------------- Shadow Toon
SHADOW_DIFFUSE = "Shadow Toon Diffuse"
SHADOW_TO_RGB = "Shadow Toon Light"
SHADOW_LUMA = "Shadow Toon Luma"
SHADOW_STEP = "Shadow Toon Step"
SHADOW_STEP_HIGH = "Shadow Toon Step High"
SHADOW_BAND_ONE = "Shadow Toon Band 1"
SHADOW_BAND_TWO = "Shadow Toon Band 2"
SHADOW_MASK_FOUR = "Shadow Toon Mask 4"
SHADOW_MASK_FIVE = "Shadow Toon Mask 5"
SHADOW_MASK_SIX = "Shadow Toon Mask 6"
SHADOW_BAND_GAP = 0.014
SHADOW_MIX = "Shadow Toon Mix"
SHADOW_MULTIPLY = "Shadow Toon Multiply"
SHADOW_SKIN_MIX = "Shadow Toon Skin Mix"
# Genshin clean cel ramp palette (linear RGB):
# - Clothes / white fabric / metal: crisp vivid sky-periwinkle (never muddy/milky grey)
# - Skin & face (Shadow Warmth = 1.0): light fresh warm Genshin peach (clean anime pastel)
# - Hair (Shadow Warmth = 0.28): clean crisp periwinkle-lavender
SHADOW_DEFAULT_TINT = (0.62, 0.67, 0.85, 1.0)
SHADOW_SKIN_TINT = (0.85, 0.67, 0.63, 1.0)
SHADOW_OLD_TINT = (0.62, 0.60, 0.78, 1.0)
SHADOW_PREV_TINTS = (
    (0.69, 0.73, 0.87, 1.0),
    (0.58, 0.63, 0.80, 1.0),
    (0.64, 0.68, 0.84, 1.0),
    (0.58, 0.62, 0.78, 1.0),
    SHADOW_OLD_TINT,
    (0.54, 0.41, 0.44, 1.0),
)
SHADOW_MID_POS = 0.5
SHADOW_DEFAULT_LIT = (1.0, 1.0, 1.0, 1.0)
# Classic 5.0.3 Genshin Face SDF & cel shadow balance:
# - Threshold 0.60 + SDF_BASE 0.45 (+0.15 shift) reveals the iconic sculpted
#   Genshin cheek-wing & nose-wing SDF shadow cleanly at natural 3/4 key lights.
# - Crisp cel terminator (Softness 0.08) gives punchy anime hair/cloth depth.
SHADOW_THRESHOLD = 0.60
SHADOW_SDF_BASE = 0.45
SHADOW_SOFTNESS = 0.0
SHADOW_SOFTNESS_SCALE = 0.05
STUDIO_SOFTNESS_SCALE = 0.08
STUDIO_BAND_GAP = 0.032
STYLE_GENSHIN = "GENSHIN_CEL"
STYLE_GENSHIN_1TO1 = "GENSHIN_1TO1"
STYLE_ENDFIELD = "ENDFIELD"
STYLE_STUDIO = STYLE_GENSHIN_1TO1
LIVE_ENDFIELD_ATTR = "mmt_live_ef"
LIVE_ENDFIELD_MARKER = "Endfield Live Params"
STUDIO_TONES = ("AUTO", "COOL_WHITE", "WARM_CREAM", "NEUTRAL_PBR", "DARK_POP")
SHADOW_LABEL_PREFIX = "Shadow Toon"
SHADOW_MASK_SOCKET = "Shadow Mask"
SHADOW_WARMTH_SOCKET = "Shadow Warmth"
SURFACE_PBR_SOCKET = "Surface PBR"
METAL_PBR_HINTS = (
    "metal", "gold", "silver", "iron", "steel", "brass", "bronze",
    "chrome", "armor", "armour", "weapon", "sword", "buckle", "button",
    "chain", "ring", "crown", "tiara", "bell", "bracelet", "necklace",
    "earring", "brooch", "emblem", "clasp",
    "金属", "金屬", "金", "银", "銀", "铁", "鐵", "钢", "鋼",
    "盔甲", "铠甲", "鎧甲", "护甲", "護甲", "肩甲", "胸甲", "臂甲", "腿甲",
    "战甲", "戰甲", "装甲", "裝甲", "机甲", "機甲",
    "武器", "剑", "劍", "扣", "链", "鏈", "铃", "鈴",
    "戒指", "耳环", "耳環", "耳坠", "耳墜", "项链", "項鏈",
    "手镯", "手鐲", "发簪", "髮簪", "徽", "钉", "釘", "金饰", "金飾", "银饰", "銀飾",
)
GEM_PBR_HINTS = (
    "gem", "jewel", "crystal", "diamond", "vision", "glass", "lens",
    "ruby", "sapphire", "emerald", "amber", "topaz", "amethyst", "orb",
    "神之眼", "宝石", "寶石", "水晶", "钻石", "鑽石", "玻璃",
    "珠", "玉", "翠", "翡翠", "琉璃", "玛瑙", "瑪瑙", "琥珀", "水滴", "晶",
)
SHADOW_ENERGY_ATTR = "mmt_shadow_energy"
MMT_LIGHT_LEVEL_ATTR = "mmt_light_level"      # live light level 0..1
SHADOW_ENERGY_BASELINE = 1000.0            # watts at which the shadow is fully gone
SHADOW_ENERGY_BASELINE_SUN = 3.0           # strength units for a sun lamp
_LIGHT_RAW = {"value": 0.0, "kind": "POINT"}
# Energy driven shadow: the irradiance where the shadow starts to thin out.
# level = e / (e + SHADOW_ENERGY_REF) saturates smoothly, so a very bright rig
# removes the shadow entirely and a dim one keeps it (never a dead black plate).
SHADOW_ENERGY_REF = 0.03          # point/spot/area: irradiance in W/m2
SHADOW_ENERGY_REF_SUN = 1.2       # sun: Blender reports its strength, not W/m2
SHADOW_ENERGY_MAX = 0.90
SHADOW_NORM_REF_SUN = 3.0         # Sun strength = 3.0 -> 1.0 standard toon reference
SHADOW_NORM_REF_LOCAL = 4.0       # Local light irradiance = 4.0 W/m2 -> 1.0 standard toon reference
_LIGHT_ENERGY = {"value": 0.0}
_SHADOW_ENERGY_APPLIED = {"factor": None, "at": 0.0}
_GLOW_LIGHT_TINT_CACHE = {"key": None}
_GLOW_LIGHT_STATE = {"col": (1.0, 1.0, 1.0), "has_light": False}
SHADOW_ENERGY_INTERVAL = 0.0     # every frame the light actually changes (2 sockets ~2 ms)
_SHADING_NODES = {"size": -1, "items": []}
_TINT_NODES = {"key": None, "items": []}
SHADOW_MASK_ONE = "Shadow Toon Mask 1"
SHADOW_MASK_TWO = "Shadow Toon Mask 2"
SHADOW_MASK_THREE = "Shadow Toon Mask 3"

FACE_SHADOW_HINTS = ("顔", "颜", "顏", "臉", "脸", "面部", "脸部", "臉部", "face", "kao")
SKIN_SHADOW_HINTS = ("肌", "肤", "膚", "skin", "hada", "neck", "脖", "颈", "頸", "首")
_BODY_SKIN_HINTS = ("体", "體", "body")
_CLOTH_EXCLUDE_HINTS = ("衣", "服", "裙", "裤", "褲", "袖", "领", "領", "鞋", "靴", "袜", "襪",
                        "披肩", "披风", "披風", "斗篷", "头带", "頭帶", "丝带", "絲帶", "缎带", "緞帶", "帽", "手套",
                        "金属", "金屬", "饰", "飾", "装", "裝", "宝石", "宝飾", "宝饰", "钻", "鑽",
                        "cloth", "dress", "skirt", "suit", "armor", "metal", "shoe", "boot",
                        "glove", "stocking", "sock", "cape", "cloak", "mantle", "ribbon", "hat",
                        "crown", "gem", "jewel", "accessory", "ornament")
HAIR_SHADOW_HINTS = ("髪", "髮", "发", "鬓", "鬢", "前鬓", "前鬢", "后鬓", "後鬢",
                     "刘海", "劉海", "侧发", "側髪", "横髪", "もみあげ",
                     "hair", "bang", "fringe", "kami", "かみ")
EYE_SHADOW_HINTS = ("瞳", "目", "白目", "白眼", "眼白", "星目", "目光", "眼球", "瞳孔",
                    "口舌", "舌", "齿", "齒",
                    "eye", "pupil", "iris", "sclera", "tongue", "teeth", "tooth", "ひとみ")
_SHADOW_SOURCE = {}


def _shadow_sockets(tree):
    return mmt_compat.group_sockets(tree, "INPUT")


def ensure_shadow_mask(tree):
    socket = next((s for s in _shadow_sockets(tree) if s.name == SHADOW_MASK_SOCKET), None)
    if socket is None:
        mmt_compat.add_group_socket(tree, SHADOW_MASK_SOCKET, "INPUT", "NodeSocketFloat")
        socket = next((s for s in _shadow_sockets(tree) if s.name == SHADOW_MASK_SOCKET), None)
        if socket is not None:
            socket.default_value = 1.0
        _invalidate_light()
    group = tree
    for mat in bpy.data.materials:
        mat_tree = getattr(mat, "node_tree", None)
        if mat_tree is None:
            continue
        for node in mat_tree.nodes:
            if node.bl_idname != "ShaderNodeGroup" or node.node_tree is not group:
                continue
            if SHADOW_MASK_SOCKET in node.inputs:
                node.inputs[SHADOW_MASK_SOCKET].default_value = 1.0
    return socket


def _shadow_group_input(tree):
    return next((node for node in tree.nodes if node.bl_idname == "NodeGroupInput"), None)


def _shadow_math(tree, operation, label, location, first=1.0):
    node = tree.nodes.new("ShaderNodeMath")
    node.operation = operation
    node.label = label
    node.location = location
    node.use_clamp = False
    node.inputs[0].default_value = first
    return node


def ensure_shadow_light(tree):
    """input socket that carries the light position into the N.L shadow chain.
    a sun is expressed as position = direction * 500, so one chain serves every light type."""
    names = [socket.name for socket in mmt_compat.group_sockets(tree, "INPUT")]
    if SHADOW_LIGHT_POSITION not in names:
        mmt_compat.add_group_socket(tree, SHADOW_LIGHT_POSITION, "INPUT", "NodeSocketVector")
        # a brand-new socket reads (0, 0, 0); with the old direction still cached
        # _write_light() would return early and the terminator would never move.
        _invalidate_light()
    return True


def ensure_face_sdf_inputs(group):
    """the four Face SDF ports, added in place on a live group (idempotent).

    A group from before this port block must gain them *without* a rebuild:
    ``stale_group()`` would otherwise retire a live tree and take the shadow
    chain -- and every value the user tuned on it -- with it.
    """
    if group is None:
        return False
    present = {socket.name for socket in mmt_compat.group_sockets(group, "INPUT")}
    for name, kind, default in FACE_SDF_DEFAULTS:
        if name in present:
            continue
        mmt_compat.add_group_socket(group, name, "INPUT", kind)
        socket = next((item for item in mmt_compat.group_sockets(group, "INPUT")
                       if item.name == name), None)
        if socket is not None:
            try:
                socket.default_value = default
            except Exception:
                pass
    return True


def ensure_endfield_inputs(group):
    """Endfield material-kind + aux-texture ports, added in place (idempotent)."""
    if group is None:
        return False
    present = _input_names(group)
    specs = (
        (EF_KIND_SOCKET, "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
        (EF_KIND_B_SOCKET, "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
        (EF_NORMAL_SOCKET, "NodeSocketVector", (0.0, 0.0, 0.0)),
        (EF_NORMAL_MIX_SOCKET, "NodeSocketFloat", 0.0),
        (EF_METAL_SOCKET, "NodeSocketFloat", 0.0),
        (EF_AO_SOCKET, "NodeSocketFloat", 1.0),
        (EF_EMIT_SOCKET, "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
        (EF_HAIR_HL_SOCKET, "NodeSocketFloat", 0.0),
        (EF_HAIR_FLOW_SOCKET, "NodeSocketFloat", 0.5),
        (EF_KIND_C_SOCKET, "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
        (EF_ROUGHNESS_SOCKET, "NodeSocketFloat", 0.55),
        (EF_REFLECT_SOCKET, "NodeSocketFloat", 1.0),
        (EF_SOFT_NORMAL_SOCKET, "NodeSocketVector", (0.0, 0.0, 0.0)),
        (EF_AUX_COLOR_SOCKET, "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
        (EF_AUX_EXTRA_SOCKET, "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
        (EF_LUT_DARK_SOCKET, "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
        (EF_LUT_VALID_SOCKET, "NodeSocketFloat", 0.0),
    )
    for name, kind, default in specs:
        if name in present:
            continue
        mmt_compat.add_group_socket(group, name, "INPUT", kind)
        socket = next((item for item in mmt_compat.group_sockets(group, "INPUT")
                       if item.name == name), None)
        if socket is not None:
            try:
                socket.default_value = default
            except Exception:
                pass
    return True


def mix_float(tree, label, location=(0, 0), factor=0.0):
    """scalar MIX (fac 0.0 -> A exactly), the blend the SDF mask rides in on."""
    nodes = tree.nodes
    node = mmt_compat.gn_node(nodes, "ShaderNodeMix", "ShaderNodeMixRGB")
    if node is None:
        return None
    node.label = label
    node.location = location
    node.blend_type = "MIX"
    if node.bl_idname == "ShaderNodeMixRGB":
        node.inputs[0].default_value = float(factor)
        return node, node.inputs[0], node.inputs[1], node.inputs[2], node.outputs[0]
    node.data_type = "FLOAT"
    fac = mmt_compat.socket_in(node, "Factor", "VALUE")
    first = mmt_compat.socket_in(node, "A", "VALUE")
    second = mmt_compat.socket_in(node, "B", "VALUE")
    out = mmt_compat.gn_output(node, "Result", kind="FLOAT")
    if fac is None or first is None or second is None or out is None:
        return None
    fac.default_value = float(factor)
    return node, fac, first, second, out


def _holder_output(node):
    """the socket a labelled holder exposes: Vector for CombineXYZ, Value else."""
    if node is None:
        return None
    if node.bl_idname == "ShaderNodeCombineXYZ":
        out = mmt_compat.gn_output(node, "Vector", kind="VECTOR")
    else:
        out = mmt_compat.gn_output(node, "Value", kind="VALUE")
    return out if out is not None else node.outputs[0]


def _holder_linked(node):
    out = _holder_output(node)
    return bool(out is not None and out.links)


def _holder_read(node):
    """the value a labelled holder carries: 3 floats for VECTOR, 1 for VALUE."""
    if node is None:
        return None
    if node.bl_idname == "ShaderNodeCombineXYZ":
        values = []
        for name in ("X", "Y", "Z"):
            socket = mmt_compat.gn_input(node, name, kind="VALUE")
            values.append(float(socket.default_value) if socket is not None else 0.0)
        return tuple(values)
    out = _holder_output(node)
    return float(out.default_value) if out is not None else None


def _holder_write(node, value):
    """set a holder value.

    VECTOR holders are ``ShaderNodeCombineXYZ``: a ``ShaderNodeRGB`` treats a
    negative component as an out-of-range colour and clamps it, which turned
    ``Head Forward (0,-1,0)`` into ``(0,0,0)`` and mirrored every shadow that
    reads it (4.3.0 bug).
    """
    if node is None:
        return False
    if node.bl_idname == "ShaderNodeCombineXYZ":
        try:
            items = [float(item) for item in list(value)[:3]]
        except TypeError:
            items = [float(value)] * 3
        while len(items) < 3:
            items.append(0.0)
        ok = True
        for name, item in zip(("X", "Y", "Z"), items):
            socket = mmt_compat.gn_input(node, name, kind="VALUE")
            if socket is None:
                ok = False
                continue
            try:
                socket.default_value = item
            except Exception:
                ok = False
        return ok
    out = _holder_output(node)
    if out is None:
        return False
    try:
        out.default_value = float(value)
    except Exception:
        return False
    return True


def _face_sdf_holder(tree, name, kind, default):
    """a labelled node inside a material tree that carries one port value.

    VECTOR values live on a ``ShaderNodeCombineXYZ``.  A holder saved by 4.3.0
    as a ``ShaderNodeRGB`` is migrated in place, links included, so an existing
    material keeps working and gains the correct sign.
    """
    label = "Face SDF Port " + name
    wanted = "ShaderNodeValue" if kind == "VALUE" else "ShaderNodeCombineXYZ"
    node = next((item for item in tree.nodes if item.label == label), None)
    migrated = False
    if node is not None and node.bl_idname != wanted:
        fresh = mmt_compat.gn_node(tree.nodes, wanted)
        if fresh is not None:
            old_output = node.outputs[0]
            fresh.label = label
            fresh.name = label
            fresh.location = node.location
            if node.bl_idname == "ShaderNodeRGB" and wanted == "ShaderNodeCombineXYZ":
                try:
                    _holder_write(fresh, tuple(old_output.default_value)[:3])
                except Exception:
                    pass
            new_output = _holder_output(fresh)
            for link in list(old_output.links):
                try:
                    tree.links.new(new_output, link.to_socket)
                except Exception:
                    pass
            tree.nodes.remove(node)
            node = fresh
            migrated = True
    if node is None:
        node = mmt_compat.gn_node(tree.nodes, wanted)
        if node is None:
            return None
        node.label = label
        node.name = label
        _holder_write(node, default)
        return _holder_output(node)
    if not migrated and not _holder_linked(node):
        _holder_write(node, default)
    return _holder_output(node)


def _face_sdf_chain_port(tree, source, name, kind):
    """a socket the mask chain may link to for port *name*.

    Inside a group the port is an output of NodeGroupInput and links straight.
    A material holds it on the ShaderNodeGroup, whose *input* cannot be used as
    a link source, so take the socket the user linked into it when there is one
    and otherwise park the value in a labelled holder node that
    ``sync_face_sdf_ports()`` keeps in step with the port.
    """
    outputs = getattr(source, "outputs", None)
    if outputs is not None and getattr(source, "bl_idname", "") == "NodeGroupInput":
        return outputs.get(name)
    inputs = getattr(source, "inputs", None)
    sock = inputs.get(name) if inputs is not None else None
    if sock is None:
        return None
    if sock.links:
        return sock.links[0].from_socket
    if kind == "VALUE":
        try:
            amount = float(sock.default_value)
        except Exception:
            amount = 0.0
        return _face_sdf_holder(tree, name, kind, amount)
    try:
        default = tuple(sock.default_value)
    except Exception:
        default = (1.0, 1.0, 1.0)
    return _face_sdf_holder(tree, name, kind, default[:3])


def sync_face_sdf_ports():
    """carry the port values of every material group node into its mask chain.

    Called from ``_write_light()`` (the head frame moves with the skeleton) and
    by the acceptance test, never on a timer.
    """
    for mat in bpy.data.materials:
        tree = getattr(mat, "node_tree", None)
        if tree is None:
            continue
        for node in tree.nodes:
            if node.bl_idname != "ShaderNodeGroup":
                continue
            inputs = getattr(node, "inputs", None)
            if inputs is None:
                continue
            for name in (HEAD_FORWARD, HEAD_RIGHT):
                holder = next((item for item in tree.nodes
                               if item.label == "Face SDF Port " + name), None)
                sock = inputs.get(name)
                if holder is None or sock is None or sock.links:
                    continue
                _holder_write(holder, tuple(sock.default_value))
            holder = next((item for item in tree.nodes
                           if item.label == "Face SDF Port " + FACE_SDF_USE), None)
            sock = inputs.get(FACE_SDF_USE)
            if holder is not None and sock is not None and not sock.links:
                _holder_write(holder, float(sock.default_value))
        # 4.3.2: the light holder is NOT mirrored from the shadow vector here.
        # _write_light() owns it; copying the vector's build-time default back
        # into it used to freeze the mask at (0,-0.243,0.97) no matter where the
        # key light actually pointed.


def _face_sdf_port(source, name):
    """the socket called *name* on a group node (an input) or a group input node.

    Inside a group the ports are outputs of the NodeGroupInput; a material
    reaches them as the inputs of its ShaderNodeGroup instance, so ask both.
    """
    for holder in (getattr(source, "inputs", None), getattr(source, "outputs", None)):
        if holder is None:
            continue
        try:
            sock = holder.get(name)
        except Exception:
            sock = None
        if sock is not None:
            return sock
    return None


def face_sdf_mask(tree, source, location=(0, 0)):
    """anime face shadow out of the SDF, as a lit-ness signal (0 dark, 1 lit).

    1. the key light ``L`` (Shadow Light Position, else Light Position) is
       flattened onto the head plane and normalized -> ``L_xy``;
    2. ``dot(Head Right, L_xy) > 0`` picks the SDF's Red channel, else Green --
       no UV mirroring, the head frame does the flip;
    3. ``threshold = acos(clamp(dot(Head Forward, L_xy))) / pi`` -- the original
       anime angle, so 0 deg -> 0.0, 90 deg -> 0.5, 180 deg -> 1.0;
    4. a SMOOTHSTEP MapRange over ``threshold -+ FACE_SDF_HALF``.

    Returns None -- and the caller keeps its plain N.L chain -- when the tree has
    no group input or the group carries no Face SDF ports.
    """
    if source is None:
        return None
    sdf = _face_sdf_chain_port(tree, source, FACE_SDF, "COLOR")
    forward = _face_sdf_chain_port(tree, source, HEAD_FORWARD, "VECTOR")
    right = _face_sdf_chain_port(tree, source, HEAD_RIGHT, "VECTOR")
    light = None
    # Use the surface-to-light vector (live_light - Geometry.Position) so point
    # lights near the character and characters moved off the world origin stay
    # 100% angle-synced with body N.L shadows (for SUN 500*dir - P == 500*dir).
    vector = (_shadow_labelled(tree, SHADOW_LIGHT_VECTOR)
              or _shadow_labelled(tree, "Light Vector"))
    unit_3d = (_shadow_labelled(tree, SHADOW_LIGHT_UNIT)
               or _shadow_labelled(tree, "Light Unit"))
    if vector is not None and vector.outputs:
        light = vector.outputs[0]
    if light is None:
        light = _face_sdf_chain_port(tree, source, SHADOW_LIGHT_POSITION, "VECTOR")
    if light is None:
        light = _face_sdf_chain_port(tree, source, "Light Position", "VECTOR")
    if light is None:
        # a tree with no group source at all (a bare material chain) falls back
        # to the holder that _write_light() writes in every tree
        light = _face_sdf_holder(tree, "Light Position", "VECTOR",
                                 (0.0, 300.0, -400.0))
    if any(item is None for item in (sdf, forward, right, light)):
        return None
    nodes, links = tree.nodes, tree.links
    lx, ly = location
    _live_nodes, forward, right = _resolve_live_head_axes(
        tree, forward, right, location=(lx - 1400, ly - 180))
    split = mmt_compat.gn_node(nodes, "ShaderNodeSeparateXYZ")
    flat = mmt_compat.gn_node(nodes, "ShaderNodeCombineXYZ")
    unit = mmt_compat.gn_node(nodes, "ShaderNodeVectorMath")
    right_dot = mmt_compat.gn_node(nodes, "ShaderNodeVectorMath")
    front_dot = mmt_compat.gn_node(nodes, "ShaderNodeVectorMath")
    channels = mmt_compat.gn_node(nodes, "ShaderNodeSeparateColor",
                                  "ShaderNodeSeparateRGB")
    mask = mmt_compat.gn_node(nodes, "ShaderNodeMapRange")
    if any(item is None for item in (split, flat, unit, right_dot, front_dot,
                                     channels, mask)):
        return None

    split.label = "Face SDF Light Split"
    split.location = (lx, ly)
    links.new(light, split.inputs[0])
    flat.label = "Face SDF Light XY"
    flat.location = (lx + 140, ly)
    links.new(split.outputs["X"], flat.inputs["X"])
    links.new(split.outputs["Y"], flat.inputs["Y"])
    flat.inputs["Z"].default_value = 0.0
    unit.operation = "NORMALIZE"
    unit.label = "Face SDF Light Unit"
    unit.location = (lx + 280, ly)
    links.new(flat.outputs["Vector"], unit.inputs[0])

    right_dot.operation = "DOT_PRODUCT"
    right_dot.label = "Face SDF Right Dot"
    right_dot.location = (lx + 420, ly)
    links.new(right, right_dot.inputs[0])
    links.new(unit.outputs["Vector"], right_dot.inputs[1])
    side = math_node(nodes, "GREATER_THAN", 0.0, "Face SDF Side", (lx + 560, ly))
    links.new(right_dot.outputs["Value"], side.inputs[0])

    channels.label = "Face SDF Channels"
    channels.location = (lx + 420, ly - 200)
    if hasattr(channels, "mode"):
        try:
            channels.mode = "RGB"
        except Exception:
            pass
    links.new(sdf, channels.inputs[0])
    red = mmt_compat.gn_output(channels, "Red")
    green = mmt_compat.gn_output(channels, "Green")
    pick = mix_float(tree, "Face SDF Pick", (lx + 720, ly - 240))
    if pick is None or red is None or green is None:
        return None
    _pick_node, pick_fac, pick_a, pick_b, chosen = pick
    links.new(side.outputs[0], pick_fac)
    links.new(green, pick_a)
    links.new(red, pick_b)

    front_dot.operation = "DOT_PRODUCT"
    front_dot.label = "Face SDF Forward Dot"
    front_dot.location = (lx + 420, ly - 400)
    links.new(forward, front_dot.inputs[0])
    links.new(unit.outputs["Vector"], front_dot.inputs[1])
    # ``threshold = acos(dot(Head Forward, L_xy)) / pi`` -- the original anime
    # number: 0 deg (light dead ahead) -> 0.0, 90 deg (side) -> 0.5, 180 deg
    # (behind) -> 1.0.  The dot is clamped with two Math nodes instead of the
    # ARCCOSINE clamp flag: ``use_clamp`` clamps the *output* of acos, which
    # would cut 90 deg down to 1.0 and lose the whole second half.
    clamp_low = math_node(nodes, "MAXIMUM", -1.0, "Face SDF Clamp Low",
                          (lx + 560, ly - 400))
    links.new(front_dot.outputs["Value"], clamp_low.inputs[0])
    clamp_high = math_node(nodes, "MINIMUM", 1.0, "Face SDF Clamp High",
                           (lx + 690, ly - 400))
    links.new(clamp_low.outputs[0], clamp_high.inputs[0])
    angle = math_node(nodes, "ARCCOSINE", None, "Face SDF Angle",
                      (lx + 820, ly - 400))
    links.new(clamp_high.outputs[0], angle.inputs[0])
    threshold = math_node(nodes, "DIVIDE", math.pi, "Face SDF Threshold",
                          (lx + 950, ly - 400), clamp=True)
    links.new(angle.outputs[0], threshold.inputs[0])
    # Link Face SDF directly with the scene Shadow Threshold slider
    # (delta = mmt_shadow_threshold - SHADOW_SDF_BASE, 0.0 at the legacy 0.45)
    # and with 3D light elevation |L_unit.z| so overhead/low lights darken the
    # face in sync with body N.L instead of leaving the face glowing brightly.
    thresh_shift = math_node(nodes, "ADD", 0.0, "Face SDF Threshold Shift",
                             (lx + 1040, ly - 400))
    links.new(threshold.outputs[0], thresh_shift.inputs[0])
    eff_thresh = math_node(nodes, "ADD", 0.0, "Face SDF Eff Threshold",
                           (lx + 1130, ly - 400), clamp=True)
    links.new(thresh_shift.outputs[0], eff_thresh.inputs[0])
    if unit_3d is not None and unit_3d.outputs:
        z_split = mmt_compat.gn_node(nodes, "ShaderNodeSeparateXYZ")
        if z_split is not None:
            z_split.label = "Face SDF Elev Split"
            z_split.location = (lx + 560, ly - 560)
            links.new(unit_3d.outputs[0], z_split.inputs[0])
            z_abs = math_node(nodes, "ABSOLUTE", None, "Face SDF Elev Abs",
                              (lx + 690, ly - 560))
            links.new(z_split.outputs["Z"], z_abs.inputs[0])
            z_over = math_node(nodes, "SUBTRACT", 0.78, "Face SDF Elev Over",
                               (lx + 820, ly - 560))
            links.new(z_abs.outputs[0], z_over.inputs[0])
            z_pos = math_node(nodes, "MAXIMUM", 0.0, "Face SDF Elev Pos",
                              (lx + 950, ly - 560))
            links.new(z_over.outputs[0], z_pos.inputs[0])
            z_bias = math_node(nodes, "MULTIPLY", 0.65, "Face SDF Elev Bias",
                               (lx + 1040, ly - 560))
            links.new(z_pos.outputs[0], z_bias.inputs[0])
            links.new(z_bias.outputs[0], eff_thresh.inputs[1])

    low = math_node(nodes, "SUBTRACT", None, "Face SDF Low", (lx + 1230, ly - 400))
    links.new(eff_thresh.outputs[0], low.inputs[0])
    low.inputs[1].default_value = FACE_SDF_HALF
    high = math_node(nodes, "ADD", None, "Face SDF High", (lx + 1370, ly - 400))
    links.new(eff_thresh.outputs[0], high.inputs[0])
    high.inputs[1].default_value = FACE_SDF_HALF

    mask.data_type = "FLOAT"
    mask.interpolation_type = "SMOOTHSTEP"
    mask.clamp = True
    mask.label = "Face SDF Mask"
    mask.location = (lx + 1530, ly - 240)
    links.new(chosen, mask.inputs[0])
    links.new(low.outputs[0], mask.inputs[1])
    links.new(high.outputs[0], mask.inputs[2])
    mask.inputs[3].default_value = 0.0
    mask.inputs[4].default_value = 1.0

    # Delicate warm SSS rim right on the lit edge of the SDF terminator.
    sss_low = math_node(nodes, "ADD", FACE_SDF_SSS_LOW, "Face SDF SSS Low", (lx + 1230, ly - 540))
    links.new(eff_thresh.outputs[0], sss_low.inputs[0])
    sss_high = math_node(nodes, "ADD", FACE_SDF_SSS_HIGH, "Face SDF SSS High", (lx + 1370, ly - 540))
    links.new(eff_thresh.outputs[0], sss_high.inputs[0])
    sss_mask = mmt_compat.gn_node(nodes, "ShaderNodeMapRange")
    if sss_mask is not None:
        sss_mask.data_type = "FLOAT"
        sss_mask.interpolation_type = "SMOOTHSTEP"
        sss_mask.clamp = True
        sss_mask.label = "Face SDF SSS Mask"
        sss_mask.location = (lx + 1530, ly - 440)
        links.new(chosen, sss_mask.inputs[0])
        links.new(sss_low.outputs[0], sss_mask.inputs[1])
        links.new(sss_high.outputs[0], sss_mask.inputs[2])
        sss_mask.inputs[3].default_value = 0.0
        sss_mask.inputs[4].default_value = 1.0
    return mask.outputs[0]


def _face_sdf_formula_ready(group):
    """True when *group* carries the acos threshold + Shadow Threshold, elev & live head sync."""
    node = _shadow_labelled(group, FACE_SDF_PREFIX + " Angle")
    if node is None or getattr(node, "bl_idname", "") != "ShaderNodeMath":
        return False
    if str(getattr(node, "operation", "")) != "ARCCOSINE":
        return False
    if _shadow_labelled(group, FACE_SDF_PREFIX + " Threshold Shift") is None:
        return False
    if _object_attr_supported():
        if _shadow_labelled(group, LIVE_OBJ_HEAD_MARKER) is None:
            return False
        if (_live_attr_supported()
                and _shadow_labelled(group, LIVE_HEAD_FWD_MARKER) is None):
            return False
    return True


def _face_sdf_source(tree):
    """the node whose sockets carry the Face SDF ports.

    A real material keeps them on its ShaderNodeGroup instance (there is no
    NodeGroupInput in a material tree), so prefer that node and fall back to a
    bare group tree's input node -- which is what the unit tests build.
    """
    for node in tree.nodes:
        if node.bl_idname != "ShaderNodeGroup":
            continue
        inputs = getattr(node, "inputs", None)
        if inputs is None:
            continue
        if inputs.get(HEAD_RIGHT) is None or inputs.get(FACE_SDF) is None:
            continue
        return node
    return _shadow_group_input(tree)


def face_sdf_signal(tree, source, signal, location=(0, 0)):
    """blend *signal* (the chain's N.L lit-ness) with the SDF mask.

    ``Fac`` is ``Use Face SDF``, whose default 0.0 makes the MIX an exact
    identity, so a material that never touches the port keeps the 4.1.5
    terminator; the mask only takes over when the slider is raised.
    """
    if source is None:
        return signal
    use = _face_sdf_chain_port(tree, source, FACE_SDF_USE, "VALUE")
    if use is None:
        return signal
    mask = face_sdf_mask(tree, source, (location[0], location[1] - 260))
    if mask is None:
        return signal
    blended = mix_float(tree, "Face SDF Mix", location)
    if blended is None:
        return signal
    _node, fac, first, second, out = blended
    tree.links.new(signal, first)
    tree.links.new(mask, second)
    if use is not None:
        tree.links.new(use, fac)
    else:
        port = _face_sdf_port(source, FACE_SDF_USE)
        if port is not None:
            try:
                fac.default_value = float(port.default_value)
            except Exception:
                pass
    return out


def _horizontal(vector):
    """unit vector on the XY plane; None when the input has no heading."""
    x, y = float(vector[0]), float(vector[1])
    length = math.hypot(x, y)
    if length < 1e-6:
        return None
    return (x / length, y / length, 0.0)


def _right_of(forward):
    """the character's own right for *forward*: ``mmt_face_sdf.right_of``.

    ``normalize(cross((0, 0, 1), forward))`` -- for a head that looks down -Y
    that is ``(1, 0, 0)``, the direction the baked R channel lights ("lighting
    from +right lights the character's right cheek").  Right is derived from
    forward so the node chain and the bake stay on one convention whichever
    way a rig points its head; a head bone whose forward is degenerate falls
    back to the mesh's axes instead of inventing a right vector.
    """
    if forward is None:
        return None
    return _horizontal((-forward[1], forward[0], 0.0))


def _head_bone_name(name):
    text = str(name or "")
    lowered = text.lower()
    return any(hint in lowered for hint in HEAD_BONE_HINTS)


def _main_token(scene=None):
    try:
        if scene is not None:
            return scene.as_pointer()
        scenes = getattr(bpy.data, "scenes", None)
        return scenes[0].as_pointer() if scenes else 0
    except Exception:
        return 0


_HEAD_BONE_CACHE = {"at": 0.0, "arm": None, "bone_name": None, "token": 0, "valid": False}
_STORED_HEAD_CACHE = {"at": 0.0, "kind": None, "obj": None, "bone_name": None, "rest": None, "token": 0, "valid": False}


def _head_bone():
    """The pose bone that stands for the head; avoids hair/accessory bones (0.5 s TTL)."""
    now = time.monotonic()
    token = _main_token()
    if (_HEAD_BONE_CACHE.get("valid")
            and _HEAD_BONE_CACHE.get("token") == token
            and (now - float(_HEAD_BONE_CACHE.get("at", 0.0))) < 0.5):
        arm = _HEAD_BONE_CACHE.get("arm")
        bone_name = _HEAD_BONE_CACHE.get("bone_name")
        if arm is None:
            return None
        try:
            if arm.users > 0 and arm.type == "ARMATURE":
                bones = getattr(getattr(arm, "pose", None), "bones", None)
                if bones is not None and bone_name in bones:
                    return (arm, bones[bone_name])
        except ReferenceError:
            pass
    try:
        from . import mmt_face_sdf
        picker = getattr(mmt_face_sdf, "_pick_head_pose_bone", None)
    except Exception:
        picker = None
    found = None
    for obj in bpy.data.objects:
        if getattr(obj, "type", "") != "ARMATURE":
            continue
        if callable(picker):
            bone = picker(obj)
            if bone is not None:
                if found is None or len(bone.name) < len(found[1].name):
                    found = (obj, bone)
            continue
        pose = getattr(obj, "pose", None)
        bones = getattr(pose, "bones", None) if pose is not None else None
        if not bones:
            continue
        for bone in bones:
            if not _head_bone_name(bone.name):
                continue
            if found is None or len(bone.name) < len(found[1].name):
                found = (obj, bone)
    _HEAD_BONE_CACHE["at"] = now
    _HEAD_BONE_CACHE["token"] = token
    _HEAD_BONE_CACHE["valid"] = True
    _HEAD_BONE_CACHE["arm"] = found[0] if found is not None else None
    _HEAD_BONE_CACHE["bone_name"] = found[1].name if found is not None else None
    return found


def _first_mesh(scene):
    """the first mesh object of *scene* (direct objects, then all_objects)."""
    if scene is None:
        return None
    for obj in getattr(scene, "objects", ()) or ():
        if getattr(obj, "type", "") == "MESH":
            return obj
    for obj in getattr(getattr(scene, "collection", None), "all_objects", ()) or ():
        if getattr(obj, "type", "") == "MESH":
            return obj
    return None


def _read_vec3_prop(obj, key):
    if obj is None:
        return None
    try:
        raw = obj.get(key)
    except Exception:
        return None
    if raw is None:
        return None
    try:
        values = [float(value) for value in raw]
    except Exception:
        return None
    if len(values) < 3:
        return None
    return (values[0], values[1], values[2])


def _stored_local_front(obj):
    return _read_vec3_prop(obj, "mmt_head_local_front")


def _eval_obj(obj, depsgraph=None):
    """Return the depsgraph-evaluated copy of *obj* when available, else *obj*."""
    if obj is None:
        return None
    if depsgraph is not None:
        try:
            ev = obj.evaluated_get(depsgraph)
            if ev is not None:
                return ev
        except Exception:
            pass
    return obj


def _mesh_armature(mesh_obj):
    if mesh_obj is None:
        return None
    finder = getattr(mesh_obj, "find_armature", None)
    arm = None
    if callable(finder):
        try:
            arm = finder()
        except Exception:
            arm = None
    if arm is None:
        parent = getattr(mesh_obj, "parent", None)
        if getattr(parent, "type", "") == "ARMATURE":
            arm = parent
    return arm


def _mesh_head_pose_bone(mesh_obj, arm_obj):
    """Resolve the head pose bone for *mesh_obj* on *arm_obj* (evaluated or original)."""
    if arm_obj is None:
        return None
    pose = getattr(arm_obj, "pose", None)
    bones = getattr(pose, "bones", None) if pose is not None else None
    if not bones:
        return None
    if (mesh_obj is not None
            and getattr(mesh_obj, "parent_type", "") == "BONE"
            and getattr(mesh_obj, "parent", None) is getattr(arm_obj, "original", arm_obj)):
        pb_name = str(getattr(mesh_obj, "parent_bone", "") or "")
        if pb_name and pb_name in bones:
            return bones[pb_name]
    for holder in (mesh_obj, getattr(arm_obj, "original", arm_obj)):
        if holder is None:
            continue
        try:
            bname = str(holder.get("mmt_head_bone_name", "") or "")
        except Exception:
            bname = ""
        if bname and bname in bones:
            return bones[bname]
    try:
        from . import mmt_face_sdf
        orig_arm = getattr(arm_obj, "original", arm_obj)
        picked = mmt_face_sdf._pick_head_pose_bone_from_mesh(mesh_obj, orig_arm)
        if picked is not None and picked.name in bones:
            if mesh_obj is not None:
                try:
                    mesh_obj["mmt_head_bone_name"] = picked.name
                except Exception:
                    pass
            return bones[picked.name]
    except Exception:
        pass
    for bone in bones:
        if _head_bone_name(bone.name):
            return bone
    return None


def _mesh_uses_face_sdf(obj):
    """True when MESH *obj* carries Face SDF attributes, a bake image, or an enabled Face SDF material."""
    if obj is None or getattr(obj, "type", "") != "MESH":
        return False
    try:
        if (obj.get(MESH_REST_FRONT_ATTR) is not None
                or obj.get(LIVE_OBJ_HEAD_ATTR) is not None
                or obj.get("mmt_head_local_front") is not None):
            return True
    except Exception:
        pass
    try:
        img = bpy.data.images.get("mmt_face_sdf_" + obj.name)
        if img is not None and int(img.size[0] or 0) > 0:
            return True
    except Exception:
        pass
    for slot in getattr(obj, "material_slots", ()) or ():
        mat = getattr(slot, "material", None)
        tree = getattr(mat, "node_tree", None) if mat is not None else None
        if tree is None:
            continue
        for node in tree.nodes:
            if node.bl_idname != "ShaderNodeGroup" or node.node_tree is None:
                continue
            sock = node.inputs.get(FACE_SDF_USE)
            if sock is None:
                continue
            if sock.is_linked or float(getattr(sock, "default_value", 0.0)) > 1e-4:
                return True
    return False


_SDF_MESH_CACHE = {"key": None, "names": None, "objs": None, "token": 0, "scene": None, "at": 0.0}
_LIVE_READY_CACHE = {
    "key": None, "uniforms": False,
    "obj_head_key": None, "obj_head": False,
    "world_head_key": None, "world_head": False,
}


def invalidate_head_cache():
    """Clear cached Face SDF mesh list and live-readiness flags."""
    _SDF_MESH_CACHE["key"] = None
    _SDF_MESH_CACHE["names"] = None
    _SDF_MESH_CACHE["objs"] = None
    _SDF_MESH_CACHE["token"] = 0
    _SDF_MESH_CACHE["scene"] = None
    _SDF_MESH_CACHE["at"] = 0.0
    _HEAD_BONE_CACHE["valid"] = False
    _HEAD_BONE_CACHE["arm"] = None
    _HEAD_BONE_CACHE["token"] = 0
    _HEAD_BONE_CACHE["at"] = 0.0
    _STORED_HEAD_CACHE["valid"] = False
    _STORED_HEAD_CACHE["obj"] = None
    _STORED_HEAD_CACHE["token"] = 0
    _STORED_HEAD_CACHE["at"] = 0.0
    _LIVE_READY_CACHE["key"] = None
    _LIVE_READY_CACHE["obj_head_key"] = None
    _LIVE_READY_CACHE["world_head_key"] = None
    _CACHED_HEAD["frame"] = None
    _CACHED_HEAD["signature"] = None
    _SHADOW_LIGHT_DIR["head_dirty"] = True
    _SHADOW_LIGHT_DIR["head_world_dirty"] = False


def _face_sdf_meshes(scene=None):
    """Cached list of MESH objects participating in Face SDF (O(1) on warm frames)."""
    now = time.monotonic()
    token = _main_token(scene)
    if (_SDF_MESH_CACHE.get("token") == token
            and _SDF_MESH_CACHE.get("objs") is not None
            and (now - float(_SDF_MESH_CACHE.get("at", 0.0))) < 0.5):
        cached = []
        valid = True
        for obj in _SDF_MESH_CACHE["objs"]:
            try:
                if obj is None or obj.users <= 0 or obj.type != "MESH":
                    valid = False
                    break
                cached.append(obj)
            except ReferenceError:
                valid = False
                break
        if valid:
            return cached
    try:
        key = (token, len(bpy.data.objects), len(bpy.data.materials), len(bpy.data.images))
    except Exception:
        key = None
    if key is not None and _SDF_MESH_CACHE.get("key") == key and _SDF_MESH_CACHE.get("objs") is not None:
        cached = []
        valid = True
        for obj in _SDF_MESH_CACHE["objs"]:
            try:
                if obj is None or obj.users <= 0 or obj.type != "MESH":
                    valid = False
                    break
                cached.append(obj)
            except ReferenceError:
                valid = False
                break
        if valid:
            _SDF_MESH_CACHE["token"] = token
            _SDF_MESH_CACHE["at"] = now
            return cached
    found = []
    seen = set()
    pools = []
    if scene is not None:
        pools.append(getattr(scene, "objects", ()) or ())
    pools.append(bpy.data.objects)
    for pool in pools:
        for obj in pool:
            if getattr(obj, "type", "") != "MESH":
                continue
            ptr = obj.as_pointer()
            if ptr in seen:
                continue
            seen.add(ptr)
            if _mesh_uses_face_sdf(obj):
                found.append(obj)
    if key is not None:
        _SDF_MESH_CACHE["key"] = key
        _SDF_MESH_CACHE["names"] = tuple(obj.name for obj in found)
        _SDF_MESH_CACHE["objs"] = tuple(found)
        _SDF_MESH_CACHE["token"] = token
        _SDF_MESH_CACHE["scene"] = token
        _SDF_MESH_CACHE["at"] = now
    return found


def _mesh_rest_front(mesh_obj):
    """Mesh-local rest-pose 3D front vector for *mesh_obj*, migrating legacy arm keys if needed."""
    rest = _read_vec3_prop(mesh_obj, MESH_REST_FRONT_ATTR)
    if rest is None:
        rest = _read_vec3_prop(mesh_obj, "mmt_head_local_front")
    if rest is not None:
        v = Vector(rest)
        if v.length > 1e-6:
            v.normalize()
            return v
    # Legacy .blend: only armature carried mmt_head_local_front -> derive mesh-local rest front
    arm = _mesh_armature(mesh_obj)
    if arm is not None:
        arm_local = _stored_local_front(arm)
        if arm_local is not None:
            pb = _mesh_head_pose_bone(mesh_obj, arm)
            if pb is not None:
                try:
                    arm_rest = pb.bone.matrix_local.to_3x3() @ Vector(arm_local)
                    # Assume mesh/armature rest space share orientation (standard MMD/FBX)
                    v = Vector(arm_rest)
                    if v.length > 1e-6:
                        v.normalize()
                        return v
                except Exception:
                    pass
    try:
        from . import mmt_face_sdf
        local = mmt_face_sdf.head_front_local(mesh_obj)
        if local is not None:
            v = Vector(local)
            if v.length > 1e-6:
                v.normalize()
                return v
    except Exception:
        pass
    return None


def _mesh_head_vectors(mesh_obj, depsgraph=None):
    """Exact (mesh_local_deformed_3d, world_horiz_fwd, world_horiz_right) for *mesh_obj*.

    Uses Blender's exact Armature modifier linear transform:
        world_3d = R_arm @ (B_pose @ B_rest^-1) @ R_arm^-1 @ R_mesh @ f_mesh_rest
        local_3d = R_mesh^-1 @ world_3d
    so rotating a root Empty, Armature, Mesh directly, head/root bones, or any
    3D combination of all of them produces dot = 1.0 against the deformed face.
    """
    f_rest = _mesh_rest_front(mesh_obj)
    if f_rest is None:
        return None
    ev_mesh = _eval_obj(mesh_obj, depsgraph)
    r_m = ev_mesh.matrix_world.to_3x3()
    arm = _mesh_armature(mesh_obj)
    world_3d = None
    local_3d = None
    if arm is not None:
        ev_arm = _eval_obj(arm, depsgraph)
        ev_pb = _mesh_head_pose_bone(mesh_obj, ev_arm)
        if ev_pb is not None:
            try:
                r_a = ev_arm.matrix_world.to_3x3()
                bone_delta = ev_pb.matrix.to_3x3() @ ev_pb.bone.matrix_local.to_3x3().inverted()
                r_a_inv = r_a.inverted()
                r_m_inv = r_m.inverted()
                world_3d = r_a @ (bone_delta @ (r_a_inv @ (r_m @ f_rest)))
                local_3d = r_m_inv @ world_3d
            except Exception:
                try:
                    bone_delta = ev_pb.matrix.to_3x3() @ ev_pb.bone.matrix_local.to_3x3().inverted()
                    local_3d = bone_delta @ f_rest
                    world_3d = r_m @ local_3d
                except Exception:
                    world_3d = None
    if world_3d is None or local_3d is None:
        local_3d = Vector(f_rest)
        world_3d = r_m @ local_3d
    if local_3d.length > 1e-6:
        local_3d = local_3d.normalized()
    else:
        local_3d = Vector(f_rest)
    forward = _horizontal(world_3d)
    right = _right_of(forward)
    return ((float(local_3d.x), float(local_3d.y), float(local_3d.z)),
            forward, right)


def _tag_object_attr(obj):
    """Tag only OBJECT-level transform/attributes — NEVER geometry/modifiers (avoids re-running Armature/Outline!)."""
    if obj is None:
        return
    try:
        obj.update_tag(refresh={"OBJECT"})
    except Exception:
        try:
            obj.update_tag()
        except Exception:
            pass


def is_anim_playing():
    """True while any Blender window is actively playing timeline animation."""
    try:
        wm = getattr(bpy.context, "window_manager", None)
        if wm is None:
            return False
        for win in getattr(wm, "windows", ()) or ():
            scr = getattr(win, "screen", None)
            if scr is not None and getattr(scr, "is_animation_playing", False):
                return True
    except Exception:
        pass
    return False


def _world_for_live_head(scene):
    if scene is None or not _live_attr_supported():
        return None
    return getattr(scene, "world", None)


def sync_object_head_vectors(scene=None, depsgraph=None, tag=True, allow_mesh_tag=True):
    """Sync deformed mesh-local head forward vector(s) for GPU Face SDF shading.

    Single-character fast path (99% of scenes):
      - Writes ``world["mmt_live_head_fwd"]`` (VIEW_LAYER GPU uniform) and removes
        any stale per-object ``mmt_head_local_fwd`` override once so the shader
        reads the World uniform and transforms it ``OBJECT -> WORLD`` on GPU.
      - Pure object rotation (Empty / Armature / Mesh): ``local_3d`` is constant
        -> 0 writes, 0 tags, 0 lag.
      - Bone / action rotation: writes ONLY ``world["mmt_live_head_fwd"]`` and
        tags ONLY World (NEVER calls ``mesh_obj.update_tag``!), completely avoiding
        the 90-165 ms second-pass re-evaluation of Armature / Solidify / GN Outline!

    Multi-character path (2+ Face SDF meshes):
      - Clears ``world["mmt_live_head_fwd"]`` and writes per-object
        ``mesh["mmt_head_local_fwd"]`` so each character animates independently.
      - During animation playback (``allow_mesh_tag=False``), updates evaluated
        object properties without tagging mesh modifiers.

    Returns ``(changed_objects, primary_frame)``.
    """
    changed = []
    primary = None
    sdf_meshes = _face_sdf_meshes(scene)
    if not sdf_meshes:
        return changed, primary

    world = _world_for_live_head(scene)
    # Use zero-mesh-tag VIEW_LAYER path for single character when shaders support it.
    single_world = (
        len(sdf_meshes) == 1
        and world is not None
        and _live_world_head_shader_ready()
    )

    if single_world:
        mesh_obj = sdf_meshes[0]
        vecs = _mesh_head_vectors(mesh_obj, depsgraph=depsgraph)
        if vecs is None:
            return changed, primary
        local_3d, fwd, right = vecs
        if fwd is not None and right is not None:
            primary = (fwd, right, "mesh:%s" % mesh_obj.name)
        if mesh_obj.get(MESH_REST_FRONT_ATTR) is None:
            rest = _mesh_rest_front(mesh_obj)
            if rest is not None:
                try:
                    mesh_obj[MESH_REST_FRONT_ATTR] = (float(rest.x), float(rest.y), float(rest.z))
                except Exception:
                    pass
        # Drop any stale per-object override once so the shader falls through to
        # VIEW_LAYER world["mmt_live_head_fwd"] without ever tagging mesh_obj again.
        if LIVE_OBJ_HEAD_ATTR in mesh_obj:
            try:
                del mesh_obj[LIVE_OBJ_HEAD_ATTR]
                if depsgraph is not None:
                    ev_mesh = _eval_obj(mesh_obj, depsgraph)
                    if ev_mesh is not None and ev_mesh is not mesh_obj and LIVE_OBJ_HEAD_ATTR in ev_mesh:
                        try:
                            del ev_mesh[LIVE_OBJ_HEAD_ATTR]
                        except Exception:
                            pass
                if tag and allow_mesh_tag:
                    _tag_object_attr(mesh_obj)
            except Exception:
                pass
        prev = _read_vec3_prop(world, LIVE_HEAD_FWD_ATTR)
        if not _same_vec(prev, local_3d, tol=2e-4):
            try:
                world[LIVE_HEAD_FWD_ATTR] = local_3d
                if depsgraph is not None:
                    ev_w = _eval_obj(world, depsgraph)
                    if ev_w is not None and ev_w is not world:
                        try:
                            ev_w[LIVE_HEAD_FWD_ATTR] = local_3d
                        except Exception:
                            pass
                if tag:
                    world.update_tag()
                    _SHADOW_LIGHT_DIR["head_world_dirty"] = False
                else:
                    _SHADOW_LIGHT_DIR["head_world_dirty"] = True
            except Exception:
                pass
        return changed, primary

    # Multi-character (or no World / older shader tree): clear shared world head
    # uniform so each mesh uses its own per-object mmt_head_local_fwd attribute.
    if world is not None and LIVE_HEAD_FWD_ATTR in world:
        try:
            del world[LIVE_HEAD_FWD_ATTR]
            if tag:
                world.update_tag()
            else:
                _SHADOW_LIGHT_DIR["head_world_dirty"] = True
        except Exception:
            pass

    for mesh_obj in sdf_meshes:
        vecs = _mesh_head_vectors(mesh_obj, depsgraph=depsgraph)
        if vecs is None:
            continue
        local_3d, fwd, right = vecs
        if primary is None and fwd is not None and right is not None:
            primary = (fwd, right, "mesh:%s" % mesh_obj.name)
        if mesh_obj.get(MESH_REST_FRONT_ATTR) is None:
            rest = _mesh_rest_front(mesh_obj)
            if rest is not None:
                try:
                    mesh_obj[MESH_REST_FRONT_ATTR] = (float(rest.x), float(rest.y), float(rest.z))
                except Exception:
                    pass
        prev = _read_vec3_prop(mesh_obj, LIVE_OBJ_HEAD_ATTR)
        if not _same_vec(prev, local_3d, tol=1e-5):
            try:
                mesh_obj[LIVE_OBJ_HEAD_ATTR] = local_3d
                if depsgraph is not None:
                    ev_mesh = _eval_obj(mesh_obj, depsgraph)
                    if ev_mesh is not None and ev_mesh is not mesh_obj:
                        try:
                            ev_mesh[LIVE_OBJ_HEAD_ATTR] = local_3d
                        except Exception:
                            pass
                if tag and allow_mesh_tag:
                    _tag_object_attr(mesh_obj)
                changed.append(mesh_obj)
            except Exception:
                pass
    return changed, primary


def _stored_head():
    """(kind, object, bone, local_front) of a stored bake frame, or None (0.5 s TTL)."""
    now = time.monotonic()
    token = _main_token()
    if (_STORED_HEAD_CACHE.get("valid")
            and _STORED_HEAD_CACHE.get("token") == token
            and (now - float(_STORED_HEAD_CACHE.get("at", 0.0))) < 0.5):
        kind = _STORED_HEAD_CACHE.get("kind")
        if kind is None:
            return None
        obj = _STORED_HEAD_CACHE.get("obj")
        try:
            if obj is not None and obj.users > 0:
                if kind == "bone":
                    bones = getattr(getattr(obj, "pose", None), "bones", None)
                    bname = _STORED_HEAD_CACHE.get("bone_name") or ""
                    if bones is not None and bname in bones:
                        return kind, obj, bones[bname], _STORED_HEAD_CACHE.get("rest")
                else:
                    return kind, obj, None, _STORED_HEAD_CACHE.get("rest")
        except ReferenceError:
            pass
    res = None
    for obj in bpy.data.objects:
        if getattr(obj, "type", "") == "MESH":
            rest = _read_vec3_prop(obj, MESH_REST_FRONT_ATTR)
            if rest is not None:
                res = ("mesh", obj, None, rest)
                break
    if res is None:
        for obj in bpy.data.objects:
            local = _stored_local_front(obj)
            if local is None:
                continue
            if getattr(obj, "type", "") == "ARMATURE":
                name = str(obj.get("mmt_head_bone_name", "") or "")
                bones = getattr(getattr(obj, "pose", None), "bones", None)
                if not name or bones is None or name not in bones:
                    continue
                res = ("bone", obj, bones[name], local)
                break
            if getattr(obj, "type", "") == "MESH":
                res = ("object", obj, None, local)
                break
    _STORED_HEAD_CACHE["at"] = now
    _STORED_HEAD_CACHE["token"] = token
    _STORED_HEAD_CACHE["valid"] = True
    if res is not None:
        _STORED_HEAD_CACHE["kind"] = res[0]
        _STORED_HEAD_CACHE["obj"] = res[1]
        _STORED_HEAD_CACHE["bone_name"] = res[2].name if res[2] is not None else None
        _STORED_HEAD_CACHE["rest"] = res[3]
    else:
        _STORED_HEAD_CACHE["kind"] = None
        _STORED_HEAD_CACHE["obj"] = None
        _STORED_HEAD_CACHE["bone_name"] = None
        _STORED_HEAD_CACHE["rest"] = None
    return res


def _head_matrix_signature(depsgraph=None):
    """Cheap fingerprint of every matrix the head frame is derived from.

    ``_write_light`` caches the frame and only refreshed it on a depsgraph flag;
    rotating the character (root empty, armature, head bone, or mesh directly)
    changes these matrices, and comparing evaluated matrices per update cannot
    go stale.
    """
    owners = []
    seen = set()

    def _add(item):
        if item is None:
            return
        ptr = item.as_pointer() if hasattr(item, "as_pointer") else id(item)
        if ptr not in seen:
            seen.add(ptr)
            owners.append(item)

    try:
        sdf_meshes = _face_sdf_meshes(getattr(bpy.context, "scene", None))
        for m in sdf_meshes:
            em = _eval_obj(m, depsgraph)
            _add(em)
            arm = _mesh_armature(m)
            if arm is not None:
                ea = _eval_obj(arm, depsgraph)
                _add(ea)
                epb = _mesh_head_pose_bone(m, ea)
                if epb is not None:
                    _add(epb)
        if not owners:
            stored = _stored_head()
            if stored is not None:
                _kind, owner, bone, _local = stored
                eo = _eval_obj(owner, depsgraph)
                _add(eo)
                if bone is not None:
                    epb = getattr(getattr(eo, "pose", None), "bones", None)
                    _add(epb.get(bone.name) if epb is not None else bone)
            else:
                bone = _head_bone()
                if bone is not None:
                    ea = _eval_obj(bone[0], depsgraph)
                    _add(ea)
                    epb = getattr(getattr(ea, "pose", None), "bones", None)
                    _add(epb.get(bone[1].name) if epb is not None else bone[1])
                fallback = _first_mesh(getattr(bpy.context, "scene", None))
                if fallback is not None:
                    _add(_eval_obj(fallback, depsgraph))
    except Exception:
        return None
    values = []
    for owner in owners:
        try:
            matrix = owner.matrix_world if hasattr(owner, "matrix_world") else owner.matrix
            for row in matrix:
                values.extend(round(float(value), 6) for value in row)
        except Exception:
            return None
    return tuple(values)


def _pick_forward(candidate, reference):
    """choose between *candidate* and its opposite; never invent a direction.

    MMD rigs rest facing -Y, so with no mesh hint the candidate pointing down
    -Y wins.  A mesh face hint (``mmt_face_sdf.head_front_hint``) wins over
    that default, which keeps a head modelled facing the other way correct.
    The selector can only flip 180 degrees: it never tilts or rescales the axis.
    """
    if candidate is None:
        return None
    if reference is not None:
        facing = (float(candidate[0]) * float(reference[0])
                  + float(candidate[1]) * float(reference[1]))
        if facing < 0.0:
            return (-candidate[0], -candidate[1], 0.0)
        return candidate
    if float(candidate[1]) > 0.0:
        return (-candidate[0], -candidate[1], 0.0)
    return candidate


def _mesh_front_hint(scene):
    """world-space face front of the scene's mesh, from ``mmt_face_sdf``."""
    mesh_obj = _first_mesh(scene)
    if mesh_obj is None:
        return None
    try:
        from . import mmt_face_sdf
        return mmt_face_sdf.head_front_hint(mesh_obj)
    except Exception as error:
        print("[MikuMikuToon] cannot read the mesh face front: %s" % error)
        return None


def _head_frame(scene, depsgraph=None):
    """(forward, right, source): the head's horizontal axes, world space.

    Prefers exact mesh+armature+bone evaluation on any Face SDF mesh (handling
    root Empty, Armature, direct Mesh rotation, and posed bones uniformly), then
    falls back cleanly to stored armature/object keys and heuristic axes.
    """
    for mesh_obj in _face_sdf_meshes(scene):
        vecs = _mesh_head_vectors(mesh_obj, depsgraph=depsgraph)
        if vecs is not None and vecs[1] is not None and vecs[2] is not None:
            return vecs[1], vecs[2], "mesh:%s" % mesh_obj.name
    stored = _stored_head()
    if stored is not None:
        kind, owner, bone, local = stored
        eo = _eval_obj(owner, depsgraph)
        basis = eo.matrix_world.to_3x3()
        if kind == "bone":
            epb = getattr(getattr(eo, "pose", None), "bones", None)
            use_bone = epb.get(bone.name) if epb is not None else bone
            forward = _horizontal(basis @ use_bone.matrix.to_3x3() @ Vector(local))
            source = "stored-bone:%s" % bone.name
        else:
            forward = _horizontal(basis @ Vector(local))
            source = "stored-object:%s" % owner.name
        right = _right_of(forward)
        if forward is not None and right is not None:
            return forward, right, source
    reference = _mesh_front_hint(scene)
    bone = _head_bone()
    if bone is not None:
        armature, pose_bone = bone
        try:
            ea = _eval_obj(armature, depsgraph)
            epb = getattr(getattr(ea, "pose", None), "bones", None)
            use_bone = epb.get(pose_bone.name) if epb is not None else pose_bone
            matrix = ea.matrix_world @ use_bone.matrix
            forward = _pick_forward(_horizontal(matrix.col[1][:3]), reference)
        except Exception:
            forward = None
        right = _right_of(forward)
        if forward is not None and right is not None:
            return forward, right, "bone:%s" % pose_bone.name
    fallback = _first_mesh(scene)
    if fallback is not None:
        if reference is not None:
            forward = tuple(reference)
        else:
            ef = _eval_obj(fallback, depsgraph)
            forward = _pick_forward(_horizontal(ef.matrix_world.col[1][:3]), None)
        right = _right_of(forward)
        if forward is not None and right is not None:
            return forward, right, "object:%s" % fallback.name
    return None


_LIVE_ATTR_CAP = {"checked": False, "ok": False}
_OBJ_ATTR_CAP = {"checked": False, "ok": False}


def _live_attr_supported():
    """Runtime probe for ShaderNodeAttribute(VIEW_LAYER) support (no version check)."""
    if _LIVE_ATTR_CAP["checked"]:
        return _LIVE_ATTR_CAP["ok"]
    prop = getattr(getattr(bpy.types, "ShaderNodeAttribute", None), "bl_rna", None)
    prop = prop.properties.get("attribute_type") if prop is not None else None
    modes = ({item.identifier for item in prop.enum_items}
             if prop is not None else set())
    _LIVE_ATTR_CAP["checked"] = True
    _LIVE_ATTR_CAP["ok"] = "VIEW_LAYER" in modes
    return _LIVE_ATTR_CAP["ok"]


def _object_attr_supported():
    """Runtime probe for ShaderNodeAttribute(OBJECT) + VectorTransform support."""
    if _OBJ_ATTR_CAP["checked"]:
        return _OBJ_ATTR_CAP["ok"]
    prop = getattr(getattr(bpy.types, "ShaderNodeAttribute", None), "bl_rna", None)
    prop = prop.properties.get("attribute_type") if prop is not None else None
    modes = ({item.identifier for item in prop.enum_items}
             if prop is not None else set())
    has_vt = getattr(bpy.types, "ShaderNodeVectorTransform", None) is not None
    _OBJ_ATTR_CAP["checked"] = True
    _OBJ_ATTR_CAP["ok"] = ("OBJECT" in modes) and has_vt
    return _OBJ_ATTR_CAP["ok"]


def _live_or_port(tree, port_socket, attr_name, prefix, location=(0, 0)):
    """Select live VIEW_LAYER scene vector when present (length > 1e-3), else port.

    Uses pure VectorMath SCALE + ADD so it works identically on Blender 3.6-5.3
    without any ShaderNodeMix socket-index variance.
    """
    attr_node, attr_out = mmt_compat.live_vector_node(
        tree, attr_name, prefix + " Attr", location)
    if attr_node is None or attr_out is None:
        return port_socket
    nodes, links = tree.nodes, tree.links
    lx, ly = location

    length = nodes.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    length.label = prefix + " Len"
    length.location = (lx + 150, ly + 80)
    links.new(attr_out, length.inputs[0])

    has_live = math_node(nodes, "GREATER_THAN", None, prefix + " Flag",
                         (lx + 300, ly + 80))
    has_live.inputs[1].default_value = 0.001
    links.new(length.outputs["Value"], has_live.inputs[0])

    inv = math_node(nodes, "SUBTRACT", None, prefix + " Fallback",
                    (lx + 300, ly - 60))
    inv.inputs[0].default_value = 1.0
    links.new(has_live.outputs[0], inv.inputs[1])

    live_scaled = nodes.new("ShaderNodeVectorMath")
    live_scaled.operation = "SCALE"
    live_scaled.label = prefix + " Live"
    live_scaled.location = (lx + 450, ly + 80)
    links.new(attr_out, live_scaled.inputs[0])
    links.new(has_live.outputs[0], live_scaled.inputs["Scale"])

    port_scaled = nodes.new("ShaderNodeVectorMath")
    port_scaled.operation = "SCALE"
    port_scaled.label = prefix + " Port"
    port_scaled.location = (lx + 450, ly - 60)
    links.new(port_socket, port_scaled.inputs[0])
    links.new(inv.outputs[0], port_scaled.inputs["Scale"])

    picked = nodes.new("ShaderNodeVectorMath")
    picked.operation = "ADD"
    picked.label = prefix + " Pick"
    picked.location = (lx + 610, ly)
    links.new(live_scaled.outputs["Vector"], picked.inputs[0])
    links.new(port_scaled.outputs["Vector"], picked.inputs[1])
    return picked.outputs["Vector"]


def _ensure_live_rim(group):
    """Upgrade an existing bare shading group in-place so Rim reads the live uniform."""
    if group is None or not _live_attr_supported():
        return False
    if _shadow_labelled(group, LIVE_RIM_MARKER) is not None:
        return False
    rim_vec = _shadow_labelled(group, "Rim Light Vector")
    source = _shadow_group_input(group)
    if rim_vec is None or source is None or RIM_LIGHT_DIRECTION not in source.outputs:
        return False
    rim_src = _live_or_port(group, source.outputs[RIM_LIGHT_DIRECTION],
                            LIVE_LIGHT_ATTR, "Rim Live Light", (-1960, -420))
    for link in list(rim_vec.inputs[0].links):
        group.links.remove(link)
    group.links.new(rim_src, rim_vec.inputs[0])
    return True


def _node_groups_sig():
    sg = bpy.data.node_groups.get(SHADING_GROUP)
    sub = bpy.data.node_groups.get(SUB_FACE_SDF)
    toon_sub = bpy.data.node_groups.get(SUB_TOON_SHADOW)
    cg = bpy.data.node_groups.get("MikuMikuToon_Cycles_Toon")
    return (
        len(bpy.data.node_groups),
        len(sg.nodes) if sg is not None else -1,
        len(sub.nodes) if sub is not None else -1,
        len(toon_sub.nodes) if toon_sub is not None else -1,
        len(cg.nodes) if cg is not None else -1,
    )


def _live_uniforms_ready():
    """True when active toon groups read live multi-light GPU uniforms (cached)."""
    if not _live_attr_supported():
        return False
    try:
        key = _node_groups_sig()
    except Exception:
        key = None
    if key is not None and _LIVE_READY_CACHE.get("key") == key:
        return bool(_LIVE_READY_CACHE.get("uniforms", False))
    found = False
    ok = True
    for name, marker, multi_marker in (
            (SHADING_GROUP, LIVE_SHADOW_MARKER, LIVE_MULTI_MARKER),
            ("MikuMikuToon_Cycles_Toon", LIVE_CYCLES_MARKER, LIVE_CYCLES_MULTI_MARKER)):
        group = bpy.data.node_groups.get(name)
        if group is None:
            continue
        found = True
        if name == SHADING_GROUP:
            if _shadow_labelled(group, SHADOW_LIGHT_VECTOR) is not None:
                if (_shadow_labelled(group, marker) is None
                        or _shadow_labelled(group, multi_marker) is None
                        or _shadow_labelled(group, LIVE_SHADOW_PARAMS_MARKER) is None
                        or _shadow_labelled(group, LIVE_SHADOW_COL_MARKER) is None):
                    ok = False
                    break
            if _shadow_labelled(group, "Rim Light Vector") is not None:
                if _shadow_labelled(group, LIVE_RIM_MARKER) is None:
                    ok = False
                    break
        else:
            if (_shadow_labelled(group, marker) is None
                    or _shadow_labelled(group, multi_marker) is None
                    or _shadow_labelled(group, LIVE_CYCLES_ENERGY_MARKER) is None
                    or _shadow_labelled(group, LIVE_CYCLES_SCOL_MARKER) is None):
                ok = False
                break
    res = found and ok
    if key is not None:
        _LIVE_READY_CACHE["key"] = key
        _LIVE_READY_CACHE["uniforms"] = res
    return res


def _face_sdf_eval_dir(tree, light_vec, forward, right, red, green, prefix, location,
                       light_unit=None):
    """Evaluate the baked Face SDF for one arbitrary light vector socket.

    Reuses the tree's existing Face SDF Channels / Head Forward / Head Right
    sockets so extra lights add zero extra texture reads.
    """
    nodes, links = tree.nodes, tree.links
    lx, ly = location
    split = mmt_compat.gn_node(nodes, "ShaderNodeSeparateXYZ")
    flat = mmt_compat.gn_node(nodes, "ShaderNodeCombineXYZ")
    unit = mmt_compat.gn_node(nodes, "ShaderNodeVectorMath")
    r_dot = mmt_compat.gn_node(nodes, "ShaderNodeVectorMath")
    f_dot = mmt_compat.gn_node(nodes, "ShaderNodeVectorMath")
    mask = mmt_compat.gn_node(nodes, "ShaderNodeMapRange")
    if any(n is None for n in (split, flat, unit, r_dot, f_dot, mask)):
        return None
    split.label = prefix + " Split"
    split.location = (lx, ly)
    links.new(light_vec, split.inputs[0])

    flat.label = prefix + " XY"
    flat.location = (lx + 130, ly)
    links.new(split.outputs["X"], flat.inputs["X"])
    links.new(split.outputs["Y"], flat.inputs["Y"])
    flat.inputs["Z"].default_value = 0.0

    unit.operation = "NORMALIZE"
    unit.label = prefix + " Unit"
    unit.location = (lx + 260, ly)
    links.new(flat.outputs["Vector"], unit.inputs[0])

    r_dot.operation = "DOT_PRODUCT"
    r_dot.label = prefix + " RDot"
    r_dot.location = (lx + 390, ly)
    links.new(right, r_dot.inputs[0])
    links.new(unit.outputs["Vector"], r_dot.inputs[1])

    side = math_node(nodes, "GREATER_THAN", 0.0, prefix + " Side", (lx + 520, ly))
    links.new(r_dot.outputs["Value"], side.inputs[0])

    pick = mix_float(tree, prefix + " Pick", (lx + 650, ly))
    if pick is None:
        return None
    _pn, p_fac, p_a, p_b, chosen = pick
    links.new(side.outputs[0], p_fac)
    links.new(green, p_a)
    links.new(red, p_b)

    f_dot.operation = "DOT_PRODUCT"
    f_dot.label = prefix + " FDot"
    f_dot.location = (lx + 390, ly - 150)
    links.new(forward, f_dot.inputs[0])
    links.new(unit.outputs["Vector"], f_dot.inputs[1])

    cl_lo = math_node(nodes, "MAXIMUM", -1.0, prefix + " CLo", (lx + 520, ly - 150))
    links.new(f_dot.outputs["Value"], cl_lo.inputs[0])
    cl_hi = math_node(nodes, "MINIMUM", 1.0, prefix + " CHi", (lx + 640, ly - 150))
    links.new(cl_lo.outputs[0], cl_hi.inputs[0])
    ang = math_node(nodes, "ARCCOSINE", None, prefix + " Ang", (lx + 760, ly - 150))
    links.new(cl_hi.outputs[0], ang.inputs[0])
    thr = math_node(nodes, "DIVIDE", math.pi, prefix + " Thr", (lx + 880, ly - 150), clamp=True)
    links.new(ang.outputs[0], thr.inputs[0])
    shift = math_node(nodes, "ADD", 0.0, prefix + " Shift", (lx + 960, ly - 150))
    links.new(thr.outputs[0], shift.inputs[0])
    eff = math_node(nodes, "ADD", 0.0, prefix + " Eff", (lx + 1040, ly - 150), clamp=True)
    links.new(shift.outputs[0], eff.inputs[0])
    if light_unit is not None:
        z_split = mmt_compat.gn_node(nodes, "ShaderNodeSeparateXYZ")
        if z_split is not None:
            z_split.label = prefix + " ZSplit"
            z_split.location = (lx + 520, ly - 280)
            links.new(light_unit, z_split.inputs[0])
            z_abs = math_node(nodes, "ABSOLUTE", None, prefix + " ZAbs", (lx + 640, ly - 280))
            links.new(z_split.outputs["Z"], z_abs.inputs[0])
            z_over = math_node(nodes, "SUBTRACT", 0.78, prefix + " ZOver", (lx + 760, ly - 280))
            links.new(z_abs.outputs[0], z_over.inputs[0])
            z_pos = math_node(nodes, "MAXIMUM", 0.0, prefix + " ZPos", (lx + 880, ly - 280))
            links.new(z_over.outputs[0], z_pos.inputs[0])
            z_bias = math_node(nodes, "MULTIPLY", 0.65, prefix + " ZBias", (lx + 960, ly - 280))
            links.new(z_pos.outputs[0], z_bias.inputs[0])
            links.new(z_bias.outputs[0], eff.inputs[1])
    lo = math_node(nodes, "SUBTRACT", FACE_SDF_HALF, prefix + " Low", (lx + 1140, ly - 150))
    links.new(eff.outputs[0], lo.inputs[0])
    hi = math_node(nodes, "ADD", FACE_SDF_HALF, prefix + " High", (lx + 1260, ly - 150))
    links.new(eff.outputs[0], hi.inputs[0])

    mask.data_type = "FLOAT"
    mask.interpolation_type = "SMOOTHSTEP"
    mask.clamp = True
    mask.label = prefix + " Mask"
    mask.location = (lx + 1400, ly - 60)
    links.new(chosen, mask.inputs[0])
    links.new(lo.outputs[0], mask.inputs[1])
    links.new(hi.outputs[0], mask.inputs[2])
    mask.inputs[3].default_value = 0.0
    mask.inputs[4].default_value = 1.0
    return mask.outputs[0]


def multi_light_nodes(tree, geometry, primary_lit, sdf_use=None,
                      threshold=SHADOW_THRESHOLD, half=0.005,
                      prefix="Shadow Toon Multi", location=(0, -1100)):
    """Build GPU multi-light contribution nodes (L2 + L3 + 3-light color tint).

    Returns ``(extra_lit_socket, tint_color_socket)`` or ``(None, None)`` when
    ``ShaderNodeAttribute(VIEW_LAYER)`` is unavailable on this Blender build.
    When only 1 white light exists (or in headless tests without live uniforms),
    ``extra_lit = 0.0`` and ``tint_color = (1, 1, 1)`` — exact 1.0 identity.
    """
    if not _live_attr_supported():
        return None, None
    nodes, links = tree.nodes, tree.links
    lx, ly = location

    w_node, w_vec = mmt_compat.live_vector_node(
        tree, LIVE_LIGHT_WEIGHTS_ATTR, prefix + " Weights", (lx, ly))
    c1_node, c1_vec = mmt_compat.live_vector_node(
        tree, LIVE_LIGHT1_COL_ATTR, prefix + " C1 Attr", (lx, ly - 120))
    l2_node, l2_vec = mmt_compat.live_vector_node(
        tree, LIVE_LIGHT2_ATTR, prefix + " L2 Attr", (lx, ly - 240))
    c2_node, c2_vec = mmt_compat.live_vector_node(
        tree, LIVE_LIGHT2_COL_ATTR, prefix + " C2 Attr", (lx, ly - 360))
    l3_node, l3_vec = mmt_compat.live_vector_node(
        tree, LIVE_LIGHT3_ATTR, prefix + " L3 Attr", (lx, ly - 480))
    c3_node, c3_vec = mmt_compat.live_vector_node(
        tree, LIVE_LIGHT3_COL_ATTR, prefix + " C3 Attr", (lx, ly - 600))
    w_split = mmt_compat.gn_node(nodes, "ShaderNodeSeparateXYZ")
    if any(x is None for x in (w_vec, c1_vec, l2_vec, c2_vec, l3_vec, c3_vec, w_split)):
        return None, None
    w_split.label = prefix + " WSplit"
    w_split.location = (lx + 180, ly)
    links.new(w_vec, w_split.inputs[0])
    w2_sock = w_split.outputs["X"]
    w3_sock = w_split.outputs["Y"]
    live_flag = math_node(nodes, "GREATER_THAN", 0.5, prefix + " LiveFlag", (lx + 340, ly))
    links.new(w_split.outputs["Z"], live_flag.inputs[0])

    # Reuse Face SDF sockets if present so L2 and L3 also drive crisp Face SDF shadows.
    sdf_ch = _shadow_labelled(tree, "Face SDF Channels")
    sdf_r = mmt_compat.gn_output(sdf_ch, "Red") if sdf_ch is not None else None
    sdf_g = mmt_compat.gn_output(sdf_ch, "Green") if sdf_ch is not None else None
    sdf_fdot = _shadow_labelled(tree, "Face SDF Forward Dot")
    sdf_rdot = _shadow_labelled(tree, "Face SDF Right Dot")
    sdf_fwd = (sdf_fdot.inputs[0].links[0].from_socket
               if sdf_fdot is not None and sdf_fdot.inputs[0].links else None)
    sdf_right = (sdf_rdot.inputs[0].links[0].from_socket
                 if sdf_rdot is not None and sdf_rdot.inputs[0].links else None)
    can_sdf = (sdf_use is not None and sdf_r is not None and sdf_g is not None
               and sdf_fwd is not None and sdf_right is not None)

    def _one_extra(light_pos_sock, weight_sock, tag, row_y):
        sub = nodes.new("ShaderNodeVectorMath")
        sub.operation = "SUBTRACT"
        sub.label = prefix + " " + tag + " Vec"
        sub.location = (lx + 200, row_y)
        links.new(light_pos_sock, sub.inputs[0])
        links.new(geometry.outputs["Position"], sub.inputs[1])

        unit = nodes.new("ShaderNodeVectorMath")
        unit.operation = "NORMALIZE"
        unit.label = prefix + " " + tag + " Unit"
        unit.location = (lx + 360, row_y)
        links.new(sub.outputs["Vector"], unit.inputs[0])

        dot = nodes.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        dot.label = prefix + " " + tag + " Dot"
        dot.location = (lx + 520, row_y)
        links.new(geometry.outputs["Normal"], dot.inputs[0])
        links.new(unit.outputs["Vector"], dot.inputs[1])

        wrap = math_node(nodes, "MULTIPLY_ADD", None, prefix + " " + tag + " Wrap",
                         (lx + 680, row_y))
        wrap.inputs[1].default_value = 0.5
        wrap.inputs[2].default_value = 0.5
        links.new(dot.outputs["Value"], wrap.inputs[0])

        st = nodes.new("ShaderNodeMapRange")
        st.label = prefix + " " + tag + " Step"
        st.location = (lx + 840, row_y)
        st.clamp = True
        st.data_type = "FLOAT"
        st.interpolation_type = "SMOOTHSTEP"
        st.inputs[1].default_value = threshold - half
        st.inputs[2].default_value = threshold + half
        st.inputs[3].default_value = 0.0
        st.inputs[4].default_value = 1.0
        links.new(wrap.outputs[0], st.inputs[0])
        lit_sock = st.outputs[0]

        if can_sdf:
            sdf_k = _face_sdf_eval_dir(
                tree, sub.outputs["Vector"], sdf_fwd, sdf_right, sdf_r, sdf_g,
                prefix + " " + tag + " SDF", (lx + 200, row_y - 220),
                light_unit=unit.outputs["Vector"])
            if sdf_k is not None:
                blend = mix_float(tree, prefix + " " + tag + " FaceMix", (lx + 1020, row_y))
                if blend is not None:
                    _bn, bf, ba, bb, bo = blend
                    links.new(sdf_use, bf)
                    links.new(lit_sock, ba)
                    links.new(sdf_k, bb)
                    lit_sock = bo

        weighted = math_node(nodes, "MULTIPLY", None, prefix + " " + tag + " W",
                             (lx + 1180, row_y))
        links.new(lit_sock, weighted.inputs[0])
        links.new(weight_sock, weighted.inputs[1])
        return weighted.outputs[0]

    u2 = _one_extra(l2_vec, w2_sock, "L2", ly - 240)
    u3 = _one_extra(l3_vec, w3_sock, "L3", ly - 640)

    extra_raw = math_node(nodes, "ADD", None, prefix + " ExtraRaw", (lx + 1320, ly - 320))
    links.new(u2, extra_raw.inputs[0])
    links.new(u3, extra_raw.inputs[1])
    extra = math_node(nodes, "MINIMUM", 1.0, prefix + " Extra", (lx + 1440, ly - 320))
    links.new(extra_raw.outputs[0], extra.inputs[0])

    # Weighted RGB light tint: (C1*u1 + C2*u2 + C3*u3) / max(u1+u2+u3, 1e-4)
    # Uses unclamped u1+u2+u3 as denominator so overlapping lights stay a true
    # convex colour blend and never over-brighten.
    cs1 = nodes.new("ShaderNodeVectorMath")
    cs1.operation = "SCALE"
    cs1.label = prefix + " CS1"
    cs1.location = (lx + 1360, ly - 100)
    links.new(c1_vec, cs1.inputs[0])
    links.new(primary_lit, cs1.inputs["Scale"])

    cs2 = nodes.new("ShaderNodeVectorMath")
    cs2.operation = "SCALE"
    cs2.label = prefix + " CS2"
    cs2.location = (lx + 1360, ly - 480)
    links.new(c2_vec, cs2.inputs[0])
    links.new(u2, cs2.inputs["Scale"])

    cs3 = nodes.new("ShaderNodeVectorMath")
    cs3.operation = "SCALE"
    cs3.label = prefix + " CS3"
    cs3.location = (lx + 1360, ly - 640)
    links.new(c3_vec, cs3.inputs[0])
    links.new(u3, cs3.inputs["Scale"])

    c12 = nodes.new("ShaderNodeVectorMath")
    c12.operation = "ADD"
    c12.label = prefix + " C12"
    c12.location = (lx + 1520, ly - 240)
    links.new(cs1.outputs["Vector"], c12.inputs[0])
    links.new(cs2.outputs["Vector"], c12.inputs[1])

    c123 = nodes.new("ShaderNodeVectorMath")
    c123.operation = "ADD"
    c123.label = prefix + " C123"
    c123.location = (lx + 1680, ly - 320)
    links.new(c12.outputs["Vector"], c123.inputs[0])
    links.new(cs3.outputs["Vector"], c123.inputs[1])

    wsum_raw = math_node(nodes, "ADD", None, prefix + " WSum", (lx + 1520, ly - 100))
    links.new(primary_lit, wsum_raw.inputs[0])
    links.new(extra_raw.outputs[0], wsum_raw.inputs[1])

    wsum_safe = math_node(nodes, "MAXIMUM", 1e-4, prefix + " WSafe", (lx + 1680, ly - 100))
    links.new(wsum_raw.outputs[0], wsum_safe.inputs[0])

    inv_w = math_node(nodes, "DIVIDE", None, prefix + " InvW", (lx + 1840, ly - 100))
    inv_w.inputs[0].default_value = 1.0
    links.new(wsum_safe.outputs[0], inv_w.inputs[1])

    avg_c = nodes.new("ShaderNodeVectorMath")
    avg_c.operation = "SCALE"
    avg_c.label = prefix + " AvgCol"
    avg_c.location = (lx + 1840, ly - 320)
    links.new(c123.outputs["Vector"], avg_c.inputs[0])
    links.new(inv_w.outputs[0], avg_c.inputs["Scale"])

    tot_lit = math_node(nodes, "MINIMUM", 1.0, prefix + " TotLit", (lx + 1680, ly + 40))
    links.new(wsum_raw.outputs[0], tot_lit.inputs[0])

    tint_fac = math_node(nodes, "MULTIPLY", None, prefix + " TintFac", (lx + 1840, ly + 40))
    links.new(live_flag.outputs[0], tint_fac.inputs[0])
    links.new(tot_lit.outputs[0], tint_fac.inputs[1])

    _tn, t_fac, t_a, t_b, tint_out = mix(
        nodes, "MIX", 0.0, prefix + " TintMix", (lx + 2020, ly - 160))
    t_a.default_value = (1.0, 1.0, 1.0, 1.0)
    links.new(tint_fac.outputs[0], t_fac)
    links.new(avg_c.outputs["Vector"], t_b)

    return extra.outputs[0], tint_out


_CACHED_LIGHT = {"scene": None, "names": (), "objs": None, "token": 0, "count": -1, "center": None, "at": 0.0}
_CACHED_HEAD = {"frame": None}


def _subject_center(scene):
    """Cached approximate world centre of the main character mesh for irradiance."""
    if scene is None:
        return (0.0, 0.0, 1.0)
    now = time.monotonic()
    token = _main_token(scene)
    if (_CACHED_LIGHT.get("token") == token
            and _CACHED_LIGHT.get("center") is not None
            and (now - float(_CACHED_LIGHT.get("at", 0.0))) < 0.5):
        return _CACHED_LIGHT["center"]
    try:
        count = len(scene.objects)
    except Exception:
        return (0.0, 0.0, 1.0)
    if (_CACHED_LIGHT.get("token") == token
            and _CACHED_LIGHT.get("count") == count
            and _CACHED_LIGHT.get("center") is not None):
        _CACHED_LIGHT["at"] = now
        return _CACHED_LIGHT["center"]
    best = None
    best_score = -1
    for obj in scene.objects:
        if getattr(obj, "type", "") != "MESH" or getattr(obj, "data", None) is None:
            continue
        if getattr(obj, "hide_viewport", False) and getattr(obj, "hide_render", False):
            continue
        mesh = obj.data
        nverts = len(getattr(mesh, "vertices", ()))
        if nverts < 50:
            continue
        from . import mmt_names
        has_face = any(
            mmt_names.is_face_material(m, allow_texture=True)
            or any((h in m.name.lower()) if h.isascii() else (h in m.name)
                   for h in FACE_SHADOW_HINTS)
            for m in getattr(mesh, "materials", ()) if m is not None
        )
        score = nverts + (1_000_000 if has_face else 0)
        if score > best_score:
            best_score = score
            best = obj
    center = (0.0, 0.0, 1.0)
    if best is not None:
        try:
            from mathutils import Vector
            pts = [best.matrix_world @ Vector(corner) for corner in best.bound_box]
            avg = sum(pts, Vector((0.0, 0.0, 0.0))) / max(len(pts), 1)
            center = (float(avg.x), float(avg.y), float(avg.z))
        except Exception:
            center = (0.0, 0.0, 1.0)
    _CACHED_LIGHT["center"] = center
    _CACHED_LIGHT["scene"] = token
    _CACHED_LIGHT["token"] = token
    _CACHED_LIGHT["at"] = now
    return center


def _scene_lights(scene):
    """Cached list of LIGHT objects in *scene* (O(1) on warm frames via direct Object refs)."""
    if scene is None:
        return []
    now = time.monotonic()
    token = _main_token(scene)
    if (_CACHED_LIGHT.get("token") == token
            and _CACHED_LIGHT.get("objs") is not None
            and (now - float(_CACHED_LIGHT.get("at", 0.0))) < 0.5):
        lights = []
        valid = True
        for obj in _CACHED_LIGHT["objs"]:
            try:
                if obj is None or obj.users <= 0 or obj.type != "LIGHT" or obj.data is None:
                    valid = False
                    break
                lights.append(obj)
            except ReferenceError:
                valid = False
                break
        if valid:
            return lights
    try:
        count = len(scene.objects)
    except Exception:
        count = -1
    if (_CACHED_LIGHT.get("token") == token
            and _CACHED_LIGHT.get("count") == count
            and _CACHED_LIGHT.get("objs") is not None):
        lights = []
        valid = True
        for obj in _CACHED_LIGHT["objs"]:
            try:
                if obj is None or obj.users <= 0 or obj.type != "LIGHT" or obj.data is None:
                    valid = False
                    break
                lights.append(obj)
            except ReferenceError:
                valid = False
                break
        if valid:
            _CACHED_LIGHT["at"] = now
            return lights
    try:
        lights = [obj for obj in scene.objects
                  if obj.type == "LIGHT" and getattr(obj, "data", None) is not None]
    except Exception:
        lights = []
    _CACHED_LIGHT["scene"] = token
    _CACHED_LIGHT["token"] = token
    _CACHED_LIGHT["count"] = count
    _CACHED_LIGHT["names"] = tuple(obj.name for obj in lights)
    _CACHED_LIGHT["objs"] = tuple(lights)
    _CACHED_LIGHT["at"] = now
    return lights


def _light_visible(obj, for_render=False):
    try:
        if for_render:
            return not bool(getattr(obj, "hide_render", False))
        if bool(getattr(obj, "hide_viewport", False)):
            return False
        hide_get = getattr(obj, "hide_get", None)
        if callable(hide_get) and hide_get():
            return False
    except Exception:
        pass
    return True


def _light_norm_colour(data):
    """Return normalized linear RGB hue (max channel = 1.0) and luminance."""
    try:
        col = getattr(data, "color", (1.0, 1.0, 1.0))
        r, g, b = max(0.0, float(col[0])), max(0.0, float(col[1])), max(0.0, float(col[2]))
    except Exception:
        return (1.0, 1.0, 1.0), 1.0
    peak = max(r, g, b)
    if peak <= 1e-6:
        return (1.0, 1.0, 1.0), 0.0
    luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return (r / peak, g / peak, b / peak), luma


def _light_axis_z(obj, raw):
    """Local +Z axis in world space (light emits along -Z for SUN/AREA/SPOT)."""
    if raw:
        mode = getattr(obj, "rotation_mode", "XYZ")
        if mode == "QUATERNION":
            mat = obj.rotation_quaternion.to_matrix()
        elif mode == "AXIS_ANGLE":
            mat = obj.matrix_world.to_3x3()
        else:
            mat = obj.rotation_euler.to_matrix()
        return mat.col[2]
    return obj.matrix_world.to_3x3().col[2]


def _light_entry(obj, center, prefer_raw=False):
    """(irradiance_W_m2, pos_tuple, dir_tuple, norm_colour) for one active light."""
    data = getattr(obj, "data", None)
    if data is None:
        return None
    energy = float(getattr(data, "energy", 0.0) or 0.0)
    if energy <= 1e-6:
        return None
    col, luma = _light_norm_colour(data)
    if luma <= 1e-6:
        return None
    raw = prefer_raw and obj.parent is None and not getattr(obj, "constraints", ())
    ltype = str(getattr(data, "type", "POINT") or "POINT")
    if ltype == "SUN":
        z_col = _light_axis_z(obj, raw)
        # Shaders use L = light_position - fragment_position. A Sun emits
        # along -Z, so the vector *towards* the source is its world +Z axis.
        dx, dy, dz = (float(v) for v in z_col)
        ln = (dx * dx + dy * dy + dz * dz) ** 0.5
        if ln <= 1e-6:
            return None
        dx, dy, dz = dx / ln, dy / ln, dz / ln
        pos = (dx * 500.0, dy * 500.0, dz * 500.0)
        return (energy * luma, pos, (dx, dy, dz), col)

    spot = obj.location if raw else obj.matrix_world.translation
    px, py, pz = float(spot[0]), float(spot[1]), float(spot[2])
    vx, vy, vz = px - center[0], py - center[1], pz - center[2]
    d2 = vx * vx + vy * vy + vz * vz
    dist = d2 ** 0.5
    if dist > 1e-6:
        dx, dy, dz = vx / dist, vy / dist, vz / dist
    else:
        dx, dy, dz = 0.0, 0.0, 1.0
    factor = 1.0
    if ltype in ("SPOT", "AREA"):
        z_col = _light_axis_z(obj, raw)
        # Light shines along -Z; direction from light to subject is (-dx, -dy, -dz).
        # dot(light_to_subject, emit_dir) = dot((-dx,-dy,-dz), (-zx,-zy,-zz)) = dx*zx+dy*zy+dz*zz
        z_ln = (float(z_col[0]) ** 2 + float(z_col[1]) ** 2 + float(z_col[2]) ** 2) ** 0.5
        if z_ln > 1e-6:
            cos_a = (dx * float(z_col[0]) + dy * float(z_col[1]) + dz * float(z_col[2])) / z_ln
            if ltype == "AREA":
                factor = max(0.15, min(1.0, cos_a))
            else:
                half_angle = 0.5 * float(getattr(data, "spot_size", math.pi * 0.5) or math.pi * 0.5)
                blend = float(getattr(data, "spot_blend", 0.15) or 0.0)
                cos_out = math.cos(half_angle)
                cos_in = math.cos(half_angle * max(0.0, 1.0 - blend))
                if cos_a <= cos_out:
                    factor = 0.0
                elif cos_in > cos_out + 1e-4:
                    factor = max(0.0, min(1.0, (cos_a - cos_out) / (cos_in - cos_out)))
    if factor <= 1e-5:
        return None
    irrad = (energy * luma * factor) / (4.0 * math.pi * max(d2, 0.25))
    return (irrad, (px, py, pz), (dx, dy, dz), col)


def _smoothstep(edge0, edge1, x):
    if edge1 <= edge0:
        return 1.0 if x >= edge1 else 0.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def _shadow_energy_response(total_norm, has_light, scene=None):
    """Return ``(shadow_strength, live_active, has_light_flag)`` for ``mmt_live_shadow_p``.

    - No active light / energy <= 0: ``shadow_strength = 0.0`` (removes fake directional shadow).
    - ``mmt_shadow_follow_light == False``: ``shadow_strength = 1.0`` whenever light exists.
    - Dim light keeps full deep shadow (``1.0``), brighter light smoothly fades it toward ``0.08``.
    """
    if not has_light:
        return (0.0, 1.0, 0.0)
    if scene is not None and not getattr(scene, "mmt_shadow_follow_light", True):
        return (1.0, 1.0, 1.0)
    strength = 1.0 - 0.92 * _smoothstep(0.6, 8.5, float(total_norm))
    return (max(0.08, min(1.0, strength)), 1.0, 1.0)


def _shadow_tint_from_light(weighted_col, has_light, scene=None):
    """HSV shadow tint driven by active lights; white/neutral light returns exact ``(1, 1, 1)``."""
    if not has_light:
        return (1.0, 1.0, 1.0)
    if scene is not None and not getattr(scene, "mmt_shadow_follow_light", True):
        return (1.0, 1.0, 1.0)
    try:
        r, g, b = float(weighted_col[0]), float(weighted_col[1]), float(weighted_col[2])
        h, s, _v = colorsys.rgb_to_hsv(max(0.0, min(1.0, r)),
                                       max(0.0, min(1.0, g)),
                                       max(0.0, min(1.0, b)))
    except Exception:
        return (1.0, 1.0, 1.0)
    if s < 0.02:
        return (1.0, 1.0, 1.0)
    sr, sg, sb = colorsys.hsv_to_rgb(h, min(0.75, s * 0.72), 1.0)
    return (float(sr), float(sg), float(sb))


def _glow_tint_from_light(weighted_col, has_light):
    """HSV bloom tint driven by active lights; white/no-light returns ``(1, 1, 1)``."""
    if not has_light:
        return (1.0, 1.0, 1.0)
    try:
        r, g, b = float(weighted_col[0]), float(weighted_col[1]), float(weighted_col[2])
        h, s, _v = colorsys.rgb_to_hsv(max(0.0, min(1.0, r)),
                                       max(0.0, min(1.0, g)),
                                       max(0.0, min(1.0, b)))
    except Exception:
        return (1.0, 1.0, 1.0)
    if s < 0.02:
        return (1.0, 1.0, 1.0)
    gr, gg, gb = colorsys.hsv_to_rgb(h, min(0.85, s * 0.80), 1.0)
    return (float(gr), float(gg), float(gb))


_PALETTE_CACHE = {"key": None, "result": None}
_STUDIO_PROFILES = {
    "COOL_WHITE": {
        "shadow_color": (0.73, 0.76, 0.88, 1.0),
        "rim_strength": 0.42,
        "tone_warmth": 0.0,
        "shadow_lift": 0.0,
    },
    "WARM_CREAM": {
        "shadow_color": (0.84, 0.74, 0.78, 1.0),
        "rim_strength": 0.36,
        "tone_warmth": 1.0,
        "shadow_lift": 0.0,
    },
    "NEUTRAL_PBR": {
        "shadow_color": (0.76, 0.77, 0.84, 1.0),
        "rim_strength": 0.38,
        "tone_warmth": 0.25,
        "shadow_lift": 0.0,
    },
    "DARK_POP": {
        "shadow_color": (0.79, 0.81, 0.89, 1.0),
        "rim_strength": 0.52,
        "tone_warmth": 0.0,
        "shadow_lift": 0.14,
    },
}


def analyze_character_palette(scene=None):
    """快速采样角色贴图亮度与冷暖倾向（< 2ms 缓存），自动匹配柔光白棚色调。"""
    try:
        import numpy as _np
    except ImportError:
        _np = None
    imgs = []
    seen = set()
    for mat in bpy.data.materials:
        name = getattr(mat, "name", "") or ""
        lowered = name.lower()
        if ("mmd_edge" in lowered or "mmt_edge" in lowered or "outline" in lowered
                or "mmt_studio" in lowered):
            continue
        if any((h in lowered) if h.isascii() else (h in name) for h in EYE_SHADOW_HINTS):
            continue
        tree = getattr(mat, "node_tree", None)
        if tree is None:
            continue
        node = tree.nodes.get("mmt_base_tex")
        if node is None or node.bl_idname != "ShaderNodeTexImage" or node.image is None:
            for n in tree.nodes:
                if n.bl_idname == "ShaderNodeTexImage" and n.image is not None:
                    ntxt = ((n.label or "") + " " + (n.image.name or "")).lower()
                    if any(k in ntxt for k in ("lightmap", "normal", "nrm", "bump", "sph", "spa", "toon", "mmt_fallback")):
                        continue
                    node = n
                    break
        img = getattr(node, "image", None) if node is not None else None
        if img is None or img.name in seen:
            continue
        if img.name.startswith("MMT_FALLBACK_") or not getattr(img, "has_data", False):
            continue
        seen.add(img.name)
        imgs.append(img)
    key = tuple(i.name for i in imgs)
    if _PALETTE_CACHE["key"] == key and _PALETTE_CACHE["result"] is not None:
        return _PALETTE_CACHE["result"]

    total_r = total_g = total_b = count = 0.0
    for img in imgs[:12]:
        try:
            w, h = img.size[0], img.size[1]
            n_px = w * h
            if n_px <= 0:
                continue
            step = max(1, n_px // 256)
            if _np is not None:
                arr = _np.empty(n_px * 4, dtype=_np.float32)
                img.pixels.foreach_get(arr)
                rgb = arr.reshape(-1, 4)[::step, :3]
                r, g, b = float(rgb[:, 0].mean()), float(rgb[:, 1].mean()), float(rgb[:, 2].mean())
            else:
                px = img.pixels
                r = g = b = 0.0
                c = 0
                for idx in range(0, min(len(px), n_px * 4), step * 4):
                    r += px[idx]
                    g += px[idx + 1]
                    b += px[idx + 2]
                    c += 1
                if c <= 0:
                    continue
                r, g, b = r / c, g / c, b / c
            total_r += r
            total_g += g
            total_b += b
            count += 1.0
        except Exception:
            continue
    if count <= 0.0:
        res = {"avg_luma": 0.55, "warm_bias": 0.0, "profile": "COOL_WHITE"}
    else:
        mr, mg, mb = total_r / count, total_g / count, total_b / count
        avg_luma = 0.2126 * mr + 0.7152 * mg + 0.0722 * mb
        warm_bias = mr - mb
        if avg_luma < 0.40:
            profile = "DARK_POP"
        elif warm_bias > 0.14:
            profile = "WARM_CREAM"
        elif warm_bias > 0.06:
            profile = "NEUTRAL_PBR"
        else:
            profile = "COOL_WHITE"
        res = {"avg_luma": avg_luma, "warm_bias": warm_bias, "profile": profile}
    _PALETTE_CACHE["key"] = key
    _PALETTE_CACHE["result"] = res
    return res


def _resolve_studio_profile(scene=None):
    tone = str(getattr(scene, "mmt_studio_tone", "AUTO") or "AUTO") if scene is not None else "AUTO"
    if tone == "AUTO" or tone not in _STUDIO_PROFILES:
        tone = analyze_character_palette(scene)["profile"]
    return _STUDIO_PROFILES.get(tone, _STUDIO_PROFILES["COOL_WHITE"])


def _world_bg_luma(world):
    """Estimate World Background uniform diffuse luminance for EEVEE Cast Shadow normalization."""
    if world is None or not getattr(world, "use_nodes", False) or world.node_tree is None:
        return 0.0
    bg = next((n for n in world.node_tree.nodes if n.bl_idname == "ShaderNodeBackground"), None)
    if bg is None:
        return 0.0
    try:
        strength = max(0.0, float(bg.inputs["Strength"].default_value))
        col_sock = bg.inputs["Color"]
        if col_sock.is_linked:
            # HDRI / environment texture: stay conservative so shadows never over-darken
            return 0.05 * strength
        col = col_sock.default_value
        luma = 0.2126 * float(col[0]) + 0.7152 * float(col[1]) + 0.0722 * float(col[2])
        return max(0.0, luma * strength)
    except Exception:
        return 0.0


def _cast_shadow_params(scene, primary_obj=None, primary_kind=""):
    """Live GPU vector ``(flux_x, world_bg_luma, cast_shadow_eff)`` for ``mmt_live_studio_t``.

    - SUN light:   ``flux_x = +(energy * luma) / pi`` (distance-independent)
    - POINT light: ``flux_x = -(energy * luma) / (4 * pi^2)`` (inverse-square via ``|lvec|^2``)
    - SPOT / AREA / Cycles / Endfield / disabled: ``(0.0, 0.0, 0.0)`` (exact no-op)
    """
    if scene is None:
        return (0.0, 0.0, 0.0)
    if getattr(scene, "mmt_style_preset", STYLE_GENSHIN) == STYLE_ENDFIELD:
        return (0.0, 0.0, 0.0)
    engine = str(getattr(getattr(scene, "render", None), "engine", "") or "")
    if "EEVEE" not in engine.upper():
        return (0.0, 0.0, 0.0)
    if not bool(getattr(scene, "mmt_cast_shadow", True)):
        return (0.0, 0.0, 0.0)
    if not bool(getattr(getattr(scene, "eevee", None), "use_shadows", True)):
        return (0.0, 0.0, 0.0)
    try:
        cast_str = max(0.0, min(1.0, float(getattr(scene, "mmt_cast_shadow_strength", 1.0))))
    except (TypeError, ValueError):
        cast_str = 1.0
    if cast_str <= 1e-4 or primary_obj is None:
        return (0.0, 0.0, 0.0)
    data = getattr(primary_obj, "data", None)
    if data is None or not bool(getattr(data, "use_shadow", True)):
        return (0.0, 0.0, 0.0)
    energy = max(0.0, float(getattr(data, "energy", 0.0) or 0.0))
    _col, luma = _light_norm_colour(data)
    if energy * luma <= 1e-5:
        return (0.0, 0.0, 0.0)
    if primary_kind == "SUN":
        flux_x = (energy * luma) / math.pi
    elif primary_kind == "POINT":
        flux_x = -(energy * luma) / (4.0 * math.pi * math.pi)
    else:
        return (0.0, 0.0, 0.0)
    bg_luma = _world_bg_luma(getattr(scene, "world", None))
    return (round(float(flux_x), 5), round(float(bg_luma), 5), round(float(cast_str), 4))


def _studio_adaptive_params(scene):
    """Fallback cast-shadow uniform when no active key light exists."""
    return (0.0, 0.0, 0.0)


def _style_params(scene):
    """Live GPU vector ``(polish_mix, adv_shadow_eff, hair_hl_eff)`` for ``mmt_live_style_p``."""
    if scene is not None and getattr(scene, "mmt_style_preset", STYLE_GENSHIN) == STYLE_ENDFIELD:
        return (0.0, 0.0, 0.0)
    if scene is None:
        return (1.0, 0.75, 0.75)
    adv_on = bool(getattr(scene, "mmt_adv_shadow", True))
    hl_on = bool(getattr(scene, "mmt_hair_highlight", True))
    try:
        adv_str = max(0.0, min(1.0, float(getattr(scene, "mmt_adv_shadow_strength", 0.75)))) if adv_on else 0.0
    except (TypeError, ValueError):
        adv_str = 0.75 if adv_on else 0.0
    try:
        hl_str = max(0.0, min(1.5, float(getattr(scene, "mmt_hair_highlight_strength", 0.75)))) if hl_on else 0.0
    except (TypeError, ValueError):
        hl_str = 0.75 if hl_on else 0.0
    return (1.0, round(adv_str, 4), round(hl_str, 4))


def _effective_softness_scale(scene):
    return SHADOW_SOFTNESS_SCALE


def _effective_band_gap(scene):
    return SHADOW_BAND_GAP


def _v10_params(scene):
    """Live GPU vector ``(cel_rim_eff, metal_cel_eff, gem_glow_eff)`` for ``mmt_live_v10_p``."""
    if scene is not None and getattr(scene, "mmt_style_preset", STYLE_GENSHIN) == STYLE_ENDFIELD:
        return (0.0, 0.0, 0.0)
    if scene is None:
        return (0.55, 0.80, 0.90)
    rim_on = bool(getattr(scene, "mmt_cel_rim", True))
    mtl_on = bool(getattr(scene, "mmt_metal_cel", True))
    gem_on = bool(getattr(scene, "mmt_gem_glow", True))
    try:
        rim_s = max(0.0, min(1.5, float(getattr(scene, "mmt_cel_rim_strength", 0.55)))) if rim_on else 0.0
    except (TypeError, ValueError):
        rim_s = 0.55 if rim_on else 0.0
    try:
        mtl_s = max(0.0, min(1.5, float(getattr(scene, "mmt_metal_cel_strength", 0.80)))) if mtl_on else 0.0
    except (TypeError, ValueError):
        mtl_s = 0.80 if mtl_on else 0.0
    try:
        gem_s = max(0.0, min(2.0, float(getattr(scene, "mmt_gem_glow_strength", 0.90)))) if gem_on else 0.0
    except (TypeError, ValueError):
        gem_s = 0.90 if gem_on else 0.0
    return (round(rim_s, 4), round(mtl_s, 4), round(gem_s, 4))


def _v10_extra(scene):
    """Live GPU vector ``(hair_hl_height, 0, 0)`` for ``mmt_live_v10_e``."""
    if scene is None or getattr(scene, "mmt_style_preset", STYLE_GENSHIN) == STYLE_ENDFIELD:
        return (0.0, 0.0, 0.0)
    try:
        hh = max(-0.30, min(0.30, float(getattr(scene, "mmt_hair_highlight_height", 0.0))))
    except (TypeError, ValueError):
        hh = 0.0
    return (round(hh, 4), 0.0, 0.0)


def _collect_lights(scene, prefer_raw=False, for_render=False):
    """Rank every active visible light by physical irradiance at the character.

    Returns 13-tuple matching ``LIVE_ALL_ATTRS``.
    When no visible active light exists, ``shadow_params = (0.0, 1.0, 0.0)``
    so no fake directional shadow is drawn.
    """
    style_p = _style_params(scene)
    adap_p = _studio_adaptive_params(scene)
    v10_p = _v10_params(scene)
    v10_e = _v10_extra(scene)
    default = ((0.0, 300.0, -400.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0),
               (1.0, 1.0, 1.0), (1.0, 1.0, 1.0), (1.0, 1.0, 1.0),
               (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (1.0, 1.0, 1.0),
               style_p, adap_p, v10_p, v10_e)
    if scene is None:
        _GLOW_LIGHT_STATE["col"] = (1.0, 1.0, 1.0)
        _GLOW_LIGHT_STATE["has_light"] = False
        return default
    lights = _scene_lights(scene)
    if not lights:
        _LIGHT_ENERGY["value"] = 0.0
        _LIGHT_ENERGY["ref"] = SHADOW_ENERGY_REF
        _LIGHT_RAW["value"] = 0.0
        _GLOW_LIGHT_STATE["col"] = (1.0, 1.0, 1.0)
        _GLOW_LIGHT_STATE["has_light"] = False
        return default
    center = _subject_center(scene)
    ranked = []
    kinds = {}
    owners = {}
    for obj in lights:
        if not _light_visible(obj, for_render=for_render):
            continue
        entry = _light_entry(obj, center, prefer_raw=prefer_raw)
        if entry is not None:
            ranked.append(entry)
            kinds[id(entry)] = str(getattr(getattr(obj, "data", None), "type", "POINT") or "POINT")
            owners[id(entry)] = obj
    if not ranked:
        _LIGHT_ENERGY["value"] = 0.0
        _LIGHT_ENERGY["ref"] = SHADOW_ENERGY_REF
        _LIGHT_RAW["value"] = 0.0
        _GLOW_LIGHT_STATE["col"] = (1.0, 1.0, 1.0)
        _GLOW_LIGHT_STATE["has_light"] = False
        return default
    ranked.sort(key=lambda item: item[0], reverse=True)
    e1, p1, _d1, c1 = ranked[0]
    p1_kind = kinds.get(id(ranked[0])) or "POINT"
    p1_owner = owners.get(id(ranked[0]))
    adap_p = _cast_shadow_params(scene, p1_owner, p1_kind)
    try:
        _LIGHT_ENERGY["value"] = float(e1)
    except (TypeError, ValueError):
        _LIGHT_ENERGY["value"] = 0.0
    _LIGHT_ENERGY["ref"] = (SHADOW_ENERGY_REF_SUN
                            if p1_kind == "SUN" else SHADOW_ENERGY_REF)
    _LIGHT_RAW["kind"] = p1_kind
    try:
        _LIGHT_RAW["value"] = max(float(getattr(getattr(p1_owner, "data", None),
                                               "energy", 0.0) or 0.0), 0.0)
    except (TypeError, ValueError, AttributeError):
        _LIGHT_RAW["value"] = 0.0

    # Aggregate normalized intensity & irradiance-weighted light color across all active lights
    total_norm = 0.0
    wr = wg = wb = w_sum = 0.0
    for item in ranked:
        ei, _pi, _di, ci = item
        ref_i = SHADOW_NORM_REF_SUN if kinds.get(id(item)) == "SUN" else SHADOW_NORM_REF_LOCAL
        norm_i = ei / ref_i
        total_norm += norm_i
        wr += norm_i * ci[0]
        wg += norm_i * ci[1]
        wb += norm_i * ci[2]
        w_sum += norm_i
    if w_sum > 1e-6:
        wr, wg, wb = wr / w_sum, wg / w_sum, wb / w_sum
        peak = max(wr, wg, wb, 1e-6)
        w_col = (wr / peak, wg / peak, wb / peak)
    else:
        w_col = c1
    shadow_params = _shadow_energy_response(total_norm, True, scene=scene)
    shadow_col = _shadow_tint_from_light(w_col, True, scene=scene)
    _GLOW_LIGHT_STATE["col"] = _glow_tint_from_light(w_col, True)
    _GLOW_LIGHT_STATE["has_light"] = True

    e1_safe = max(e1, 1e-6)
    p2, c2, w2 = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0), 0.0
    p3, c3, w3 = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0), 0.0
    if len(ranked) >= 2:
        e2, p2, _d2, c2 = ranked[1]
        w2 = max(0.0, min(1.0, e2 / e1_safe))
    if len(ranked) == 3:
        e3, p3, _d3, c3 = ranked[2]
        w3 = max(0.0, min(1.0, e3 / e1_safe))
    elif len(ranked) > 3:
        # Aggregate #3..#N by irradiance so scenes with 4+ lights all contribute.
        tail = ranked[2:]
        e_sum = sum(item[0] for item in tail)
        sx = sum(item[0] * item[2][0] for item in tail)
        sy = sum(item[0] * item[2][1] for item in tail)
        sz = sum(item[0] * item[2][2] for item in tail)
        sn = (sx * sx + sy * sy + sz * sz) ** 0.5
        if sn > 1e-6:
            p3 = (center[0] + sx / sn * 500.0,
                  center[1] + sy / sn * 500.0,
                  center[2] + sz / sn * 500.0)
        else:
            p3 = tail[0][1]
        cr = sum(item[0] * item[3][0] for item in tail) / max(e_sum, 1e-6)
        cg = sum(item[0] * item[3][1] for item in tail) / max(e_sum, 1e-6)
        cb = sum(item[0] * item[3][2] for item in tail) / max(e_sum, 1e-6)
        peak = max(cr, cg, cb, 1e-6)
        c3 = (cr / peak, cg / peak, cb / peak)
        w3 = max(0.0, min(1.0, e_sum / e1_safe))
    return (p1, p2, p3, c1, c2, c3, (w2, w3, 1.0), shadow_params, shadow_col, style_p, adap_p, v10_p, v10_e)


def _primary_light(scene):
    """Strongest active visible LIGHT in *scene* (backward-compatible helper)."""
    if scene is None:
        return None
    lights = _scene_lights(scene)
    if not lights:
        return None
    center = _subject_center(scene)
    best_obj = None
    best_e = -1.0
    for obj in lights:
        if not _light_visible(obj, for_render=False):
            continue
        entry = _light_entry(obj, center, prefer_raw=False)
        if entry is not None and entry[0] > best_e:
            best_e = entry[0]
            best_obj = obj
    return best_obj if best_obj is not None else lights[0]


def _light_pos_from_obj(obj, prefer_raw=False):
    if obj is None or getattr(obj, "data", None) is None:
        return (0.0, 300.0, -400.0)
    raw = prefer_raw and obj.parent is None and not getattr(obj, "constraints", ())
    if getattr(obj.data, "type", "") == "SUN":
        column = _light_axis_z(obj, raw)
        direction = column
        length = (direction[0] ** 2 + direction[1] ** 2 + direction[2] ** 2) ** 0.5
        if length > 1e-6:
            return (direction[0] / length * 500.0,
                    direction[1] / length * 500.0,
                    direction[2] / length * 500.0)
        return (0.0, 300.0, -400.0)
    spot = obj.location if raw else obj.matrix_world.translation
    return (float(spot[0]), float(spot[1]), float(spot[2]))


def _light_position(scene):
    """Primary light world point (from the active multi-light rig)."""
    return _collect_lights(scene, prefer_raw=False)[0]


def _same_vec(a, b, tol=1e-5):
    if a is None or b is None:
        return False
    try:
        return (abs(a[0] - b[0]) <= tol
                and abs(a[1] - b[1]) <= tol
                and abs(a[2] - b[2]) <= tol)
    except Exception:
        return False


def _same_rig(a, b, tol=1e-5):
    if a is None or b is None or len(a) != len(b):
        return False
    return all(_same_vec(x, y, tol) for x, y in zip(a, b))


_FLUSH_SCHEDULED = {"pending": False, "in_flush": False, "world": False, "objects": set()}


def _flush_live_timer():
    """One-shot 0s timer to flush a post-depsgraph uniform tag via incremental dg.update (~0.03 ms)."""
    _FLUSH_SCHEDULED["pending"] = False
    need_world = bool(_FLUSH_SCHEDULED.get("world"))
    _FLUSH_SCHEDULED["world"] = False
    pending_names = list(_FLUSH_SCHEDULED.get("objects") or ())
    _FLUSH_SCHEDULED["objects"].clear()
    _FLUSH_SCHEDULED["in_flush"] = True
    try:
        scene = getattr(bpy.context, "scene", None)
        if scene is None:
            return None
        tagged = False
        if need_world:
            world = getattr(scene, "world", None)
            if world is not None and (LIVE_LIGHT_ATTR in world or LIVE_HEAD_FWD_ATTR in world):
                world.update_tag()
                tagged = True
            elif LIVE_LIGHT_ATTR in scene:
                scene.update_tag()
                tagged = True
        for obj_name in pending_names:
            obj = bpy.data.objects.get(obj_name)
            if obj is not None:
                _tag_object_attr(obj)
                tagged = True
        if tagged:
            try:
                dg = bpy.context.evaluated_depsgraph_get()
                if dg is not None:
                    dg.update()
            except Exception:
                pass
        wm = getattr(bpy.context, "window_manager", None)
        for win in getattr(wm, "windows", ()) if wm is not None else ():
            screen = getattr(win, "screen", None)
            for area in getattr(screen, "areas", ()) if screen is not None else ():
                if area.type == "VIEW_3D":
                    area.tag_redraw()
    except Exception:
        pass
    finally:
        _FLUSH_SCHEDULED["in_flush"] = False
    return None


def _schedule_live_flush(objects=(), world=False):
    if world:
        _FLUSH_SCHEDULED["world"] = True
    for obj in objects or ():
        name = getattr(obj, "name", None)
        if name:
            _FLUSH_SCHEDULED["objects"].add(name)
    if bpy.app.background or _FLUSH_SCHEDULED["pending"]:
        return
    try:
        _FLUSH_SCHEDULED["pending"] = True
        bpy.app.timers.register(_flush_live_timer, first_interval=0.0)
    except Exception:
        _FLUSH_SCHEDULED["pending"] = False


def _live_world_head_shader_ready():
    """True when active toon groups include the zero-mesh-tag VIEW_LAYER head node (cached)."""
    if not (_object_attr_supported() and _live_attr_supported()):
        return False
    try:
        key = _node_groups_sig()
    except Exception:
        key = None
    if key is not None and _LIVE_READY_CACHE.get("world_head_key") == key:
        return bool(_LIVE_READY_CACHE.get("world_head", False))
    found = False
    ok = True
    for name in (SHADING_GROUP, "MikuMikuToon_Cycles_Toon"):
        group = bpy.data.node_groups.get(name)
        if group is None:
            continue
        if _shadow_labelled(group, FACE_SDF_PREFIX + " Mask") is None:
            continue
        found = True
        if (_shadow_labelled(group, LIVE_OBJ_HEAD_MARKER) is None
                or _shadow_labelled(group, LIVE_HEAD_FWD_MARKER) is None):
            ok = False
            break
    res = found and ok
    if key is not None:
        _LIVE_READY_CACHE["world_head_key"] = key
        _LIVE_READY_CACHE["world_head"] = res
    return res


def _live_obj_head_ready(scene=None):
    """True when active toon groups resolve Face SDF axes via GPU attributes (World or Object)."""
    if not _object_attr_supported():
        return False
    meshes = _face_sdf_meshes(scene)
    if not meshes:
        return False
    world = _world_for_live_head(scene)
    if len(meshes) == 1 and world is not None and _live_world_head_shader_ready():
        if world.get(LIVE_HEAD_FWD_ATTR) is not None or meshes[0].get(LIVE_OBJ_HEAD_ATTR) is not None:
            return True
    try:
        key = (_node_groups_sig(), tuple(m.name for m in meshes))
    except Exception:
        key = None
    if key is not None and _LIVE_READY_CACHE.get("obj_head_key") == key:
        if all(m.get(LIVE_OBJ_HEAD_ATTR) is not None for m in meshes):
            return bool(_LIVE_READY_CACHE.get("obj_head", False))
    for m in meshes:
        if m.get(LIVE_OBJ_HEAD_ATTR) is None:
            return False
    found = False
    ok = True
    for name in (SHADING_GROUP, "MikuMikuToon_Cycles_Toon"):
        group = bpy.data.node_groups.get(name)
        if group is None:
            continue
        if _shadow_labelled(group, FACE_SDF_PREFIX + " Mask") is None:
            continue
        found = True
        if _shadow_labelled(group, LIVE_OBJ_HEAD_MARKER) is None:
            ok = False
            break
    res = found and ok
    if key is not None:
        _LIVE_READY_CACHE["obj_head_key"] = key
        _LIVE_READY_CACHE["obj_head"] = res
    return res


def write_live_light_pre(scene):
    """Push the full multi-light rig + tag World *before* depsgraph eval (0-frame lag).

    Handles ANY light moving, rotating, changing energy/color/spot, or being
    hidden/added/removed — all in ONE World uniform update (~34 ms draw, zero
    shader recompile).
    """
    if scene is None or bpy.app.background:
        return False
    live_rig = _collect_lights(scene, prefer_raw=True, for_render=False)
    if _same_rig(_SHADOW_LIGHT_DIR.get("live_rig"), live_rig):
        return False
    if _push_live_rig(scene, live_rig, tag=True):
        _SHADOW_LIGHT_DIR["live_rig"] = live_rig
        _SHADOW_LIGHT_DIR["live"] = live_rig[0]
        sync_glow_light_color(scene)
        return True
    return False


def _push_live_rig(scene, live_rig, tag=True):
    """Write changed multi-light uniform vectors to World (preferred) or Scene."""
    if scene is None or not _live_attr_supported():
        return False
    pairs = tuple(zip(LIVE_ALL_ATTRS, live_rig))
    prev = _SHADOW_LIGHT_DIR.get("pushed_rig")
    world = getattr(scene, "world", None)
    if world is not None:
        try:
            wrote = False
            for idx, (attr, val) in enumerate(pairs):
                if attr in scene:
                    del scene[attr]
                if (prev is not None and idx < len(prev)
                        and attr in world and _same_vec(prev[idx], val)):
                    continue
                world[attr] = val
                wrote = True
            if wrote or prev is None:
                _SHADOW_LIGHT_DIR["pushed_rig"] = live_rig
            if tag:
                world.update_tag()
            return True
        except Exception:
            pass
    try:
        for attr, val in pairs:
            scene[attr] = val
        _SHADOW_LIGHT_DIR["pushed_rig"] = live_rig
        if tag:
            scene.update_tag()
        return True
    except Exception:
        return False


def _push_live_uniform(scene, direction, tag=True):
    """Single-vector wrapper kept for backward compatibility."""
    rig = (direction, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0),
           (1.0, 1.0, 1.0), (1.0, 1.0, 1.0), (1.0, 1.0, 1.0),
           (0.0, 0.0, 1.0), (1.0, 1.0, 1.0), (1.0, 1.0, 1.0),
           _style_params(scene), _studio_adaptive_params(scene),
           _v10_params(scene), _v10_extra(scene))
    return _push_live_rig(scene, rig, tag=tag)


def _unit_direction(value):
    """normalised direction of a light vector, for the Face SDF dot products."""
    try:
        vector = [float(value[0]), float(value[1]), float(value[2])]
    except (TypeError, ValueError, IndexError):
        return (0.0, 0.0, -1.0)
    length = (vector[0] ** 2 + vector[1] ** 2 + vector[2] ** 2) ** 0.5
    if length <= 1e-9:
        return (0.0, 0.0, -1.0)
    return (vector[0] / length, vector[1] / length, vector[2] / length)


def _endfield_params(scene):
    """(enabled, reserved, reserved) live vector for the Endfield style stage."""
    if scene is not None and getattr(scene, "mmt_style_preset", STYLE_GENSHIN) == STYLE_ENDFIELD:
        return (1.0, 0.0, 0.0)
    return (0.0, 0.0, 0.0)


def _publish_endfield_params(scene):
    """Write world["mmt_live_ef"] so the Endfield stage enables on the GPU."""
    if scene is None:
        return
    params = _endfield_params(scene)
    try:
        world = getattr(scene, "world", None)
        if world is not None:
            cur = world.get(LIVE_ENDFIELD_ATTR)
            if cur is None or len(cur) != 3 or not _same_vec(tuple(cur), params):
                world[LIVE_ENDFIELD_ATTR] = params
                world.update_tag()
        else:
            scene[LIVE_ENDFIELD_ATTR] = params
    except Exception:
        pass


def _write_light(scene, depsgraph=None, force_head=False, from_frame_change=False):
    """Sync the active multi-light rig & head orientation to GPU uniforms and ports.

    In interactive GUI mode when groups carry the VIEW_LAYER multi-light nodes
    and live head-axis nodes:
      - Lights update via ``world[...]`` + ``world.update_tag()`` (0-frame lag).
      - Pure light moves skip all head/mesh work entirely (< 0.3 ms).
      - Pure object rotation (Empty / Armature / Mesh) updates purely on the GPU
        via ``VectorTransform(OBJECT -> WORLD)`` (0-frame lag, 0 Python writes).
      - Single-character bone / action rotation writes ONLY
        ``world["mmt_live_head_fwd"]`` (merged into a single ``world.update_tag()``
        with lights) and NEVER calls ``mesh.update_tag()``, completely avoiding
        the 90-165 ms second-pass re-evaluation of Armature / Solidify / GN Outline.
      - During animation playback (``from_frame_change`` or ``is_anim_playing()``),
        no redundant 0 s timer flush / double viewport redraw is scheduled.
    """
    _publish_endfield_params(scene)
    live_rig = _collect_lights(scene, prefer_raw=False, for_render=False)
    direction = live_rig[0]
    fast_live = (not bpy.app.background) and _live_uniforms_ready()
    playing = bool(from_frame_change) or is_anim_playing()
    prev_live_rig = _SHADOW_LIGHT_DIR.get("live_rig")
    prev_frame = _SHADOW_LIGHT_DIR.get("frame")
    pre_matched = _same_rig(prev_live_rig, live_rig)
    head_dirty = bool(force_head) or bool(_SHADOW_LIGHT_DIR.get("head_dirty", True))

    # Ultra-fast path for interactive light dragging when character head did not move:
    # skip all head/mesh matrix work and avoid redundant flushes.
    if fast_live and not head_dirty and _CACHED_HEAD["frame"] is not None:
        if not pre_matched:
            _push_live_rig(scene, live_rig, tag=True)
            _SHADOW_LIGHT_DIR["live_rig"] = live_rig
            _SHADOW_LIGHT_DIR["live"] = direction
            sync_glow_light_color(scene)
            if not playing:
                _schedule_live_flush(world=True)
        _SHADOW_LIGHT_DIR["dir"] = direction
        _SHADOW_LIGHT_DIR["rig"] = (live_rig, prev_frame or ())
        return direction

    obj_changed, obj_primary = sync_object_head_vectors(
        scene, depsgraph=depsgraph, tag=False, allow_mesh_tag=not playing)
    world_head_dirty = bool(_SHADOW_LIGHT_DIR.pop("head_world_dirty", False))
    obj_gpu_ready = _live_obj_head_ready(scene)

    # Fast path when GPU OBJECT->WORLD handles object & bone-pose head axes:
    # merge light + single-character head updates into AT MOST ONE world.update_tag()
    # and never tag 70k-vertex mesh modifiers during playback.
    if obj_gpu_ready and (fast_live or from_frame_change):
        _SHADOW_LIGHT_DIR["head_dirty"] = False
        if obj_primary is not None:
            _CACHED_HEAD["frame"] = obj_primary
        world_tagged = False
        if not pre_matched:
            _push_live_rig(scene, live_rig, tag=True)
            _SHADOW_LIGHT_DIR["live_rig"] = live_rig
            _SHADOW_LIGHT_DIR["live"] = direction
            sync_glow_light_color(scene)
            world_tagged = True
        if world_head_dirty and not world_tagged:
            world = getattr(scene, "world", None)
            if world is not None:
                try:
                    world.update_tag()
                    world_tagged = True
                except Exception:
                    pass
        if obj_changed:
            if not playing:
                for mesh_obj in obj_changed:
                    _tag_object_attr(mesh_obj)
            elif not world_tagged:
                world = getattr(scene, "world", None)
                if world is not None:
                    try:
                        world.update_tag()
                        world_tagged = True
                    except Exception:
                        pass
        if fast_live and not playing:
            if world_tagged or obj_changed:
                _schedule_live_flush(objects=obj_changed, world=world_tagged)
        frame = _CACHED_HEAD["frame"]
        frame_flat = tuple(value for pair in (frame[:2] if frame else ()) for value in pair)
        _SHADOW_LIGHT_DIR["dir"] = direction
        _SHADOW_LIGHT_DIR["frame"] = frame_flat
        _SHADOW_LIGHT_DIR["rig"] = (live_rig, frame_flat)
        return direction

    # Non-fast-live fallback (headless / legacy groups): flush deferred tags cleanly.
    if world_head_dirty:
        world = getattr(scene, "world", None)
        if world is not None:
            try:
                world.update_tag()
            except Exception:
                pass
    if obj_changed and not playing:
        for mesh_obj in obj_changed:
            _tag_object_attr(mesh_obj)

    if from_frame_change and not _face_sdf_meshes(scene) and _live_uniforms_ready():
        if not pre_matched:
            _push_live_rig(scene, live_rig, tag=fast_live)
            _SHADOW_LIGHT_DIR["live_rig"] = live_rig
            _SHADOW_LIGHT_DIR["live"] = direction
            sync_glow_light_color(scene)
        _SHADOW_LIGHT_DIR["dir"] = direction
        return direction

    need_frame = (
        (not fast_live)
        or bool(obj_changed)
        or head_dirty
        or (_CACHED_HEAD["frame"] is None)
    )
    signature = _CACHED_HEAD.get("signature")
    if not need_frame:
        signature = _head_matrix_signature(depsgraph=depsgraph)
        if signature != _CACHED_HEAD.get("signature"):
            need_frame = True          # the character rotated / moved: the frame moved with it
    if need_frame:
        try:
            frame = obj_primary if obj_primary is not None else _head_frame(scene, depsgraph=depsgraph)
        except Exception as error:
            frame = None
            print("[MikuMikuToon] cannot read the head frame: %s" % error)
        _CACHED_HEAD["frame"] = frame
        _CACHED_HEAD["signature"] = None if head_dirty else signature
        _SHADOW_LIGHT_DIR["head_dirty"] = False
    else:
        frame = _CACHED_HEAD["frame"]
    rig = (live_rig,
           tuple(value for pair in (frame[:2] if frame else ()) for value in pair))
    if (not obj_changed
            and _SHADOW_LIGHT_DIR.get("rig") == rig
            and pre_matched):
        return direction
    _SHADOW_LIGHT_DIR["rig"] = rig
    _SHADOW_LIGHT_DIR["dir"] = direction
    _SHADOW_LIGHT_DIR["frame"] = rig[1]

    if not pre_matched:
        _push_live_rig(scene, live_rig, tag=fast_live)
        _SHADOW_LIGHT_DIR["live_rig"] = live_rig
        _SHADOW_LIGHT_DIR["live"] = direction
        sync_glow_light_color(scene)
        if fast_live:
            _schedule_live_flush(world=True)

    if fast_live:
        if obj_changed:
            _schedule_live_flush(objects=obj_changed)
        # Fallback when active groups lack LIVE_OBJ_HEAD_MARKER: update ports + tag materials.
        if frame is not None and rig[1] != prev_frame:
            touched = False
            for mat in bpy.data.materials:
                tree = getattr(mat, "node_tree", None)
                if tree is None:
                    continue
                mat_dirty = False
                for node in tree.nodes:
                    if node.bl_idname != "ShaderNodeGroup" or node.node_tree is None:
                        continue
                    use_sock = node.inputs.get(FACE_SDF_USE)
                    if use_sock is None:
                        continue
                    if (not use_sock.is_linked
                            and float(getattr(use_sock, "default_value", 0.0)) <= 1e-4):
                        continue
                    for name, value in ((HEAD_FORWARD, frame[0]),
                                        (HEAD_RIGHT, frame[1])):
                        sock = node.inputs.get(name)
                        if sock is not None and not sock.is_linked:
                            try:
                                sock.default_value = value
                                mat_dirty = True
                            except Exception:
                                pass
                for place, value in (("Face SDF Port " + HEAD_FORWARD, frame[0]),
                                     ("Face SDF Port " + HEAD_RIGHT, frame[1])):
                    holder = next((item for item in tree.nodes
                                   if item.label == place), None)
                    if holder is not None and not _holder_linked(holder):
                        _holder_write(holder, value)
                        mat_dirty = True
                if mat_dirty:
                    touched = True
                    try:
                        mat.update_tag()
                    except Exception:
                        pass
            if touched:
                _schedule_live_flush()
        return direction

    for mat in bpy.data.materials:
        tree = getattr(mat, "node_tree", None)
        if tree is None:
            continue
        for node in tree.nodes:
            if node.bl_idname == "ShaderNodeGroup" and node.node_tree is not None:
                socket = node.inputs.get(SHADOW_LIGHT_POSITION)
                if socket is not None:
                    socket.default_value = direction
                # T4: the rim keeps its own copy of the same direction, so it
                # still works while Shadow Toon is off.
                rim = node.inputs.get(RIM_LIGHT_DIRECTION)
                if rim is not None:
                    rim.default_value = direction
                if frame is not None:
                    for name, value in ((HEAD_FORWARD, frame[0]),
                                        (HEAD_RIGHT, frame[1])):
                        sock = node.inputs.get(name)
                        if sock is not None:
                            try:
                                sock.default_value = value
                            except Exception:
                                pass
                    # the material's own mask chain reads labelled holders, not
                    # the group node's inputs (an input cannot feed a link)
                    for place, value in (("Face SDF Port " + HEAD_FORWARD, frame[0]),
                                         ("Face SDF Port " + HEAD_RIGHT, frame[1])):
                        holder = next((item for item in tree.nodes
                                       if item.label == place), None)
                        if holder is not None and not _holder_linked(holder):
                            _holder_write(holder, value)
    unit = _unit_direction(direction)
    for place in _shadow_trees():
        for holder in place.nodes:
            if holder.bl_idname != "ShaderNodeCombineXYZ":
                continue
            if holder.label == "Face SDF Port Light Position":
                _holder_write(holder, unit)
            elif holder.label == "Face SDF Port " + HEAD_FORWARD and frame is not None:
                _holder_write(holder, frame[0])
            elif holder.label == "Face SDF Port " + HEAD_RIGHT and frame is not None:
                _holder_write(holder, frame[1])
    for name in (SHADING_GROUP, "MikuMikuToon_Cycles_Toon"):
        group = bpy.data.node_groups.get(name)
        if group is not None:
            try:
                group.update_tag()
            except Exception:
                pass
    for mat in bpy.data.materials:
        tree = getattr(mat, "node_tree", None)
        if tree is None:
            continue
        for node in tree.nodes:
            if node.bl_idname != "ShaderNodeGroup" or node.node_tree is None:
                continue
            if node.node_tree.name != "MikuMikuToon_Cycles_Toon":
                continue
            socket = node.inputs.get("Light Position")
            if socket is not None:
                socket.default_value = direction
    # a material created after this write has to inherit the same direction, so
    # the group interface keeps it as well (that is where new nodes read it from)
    interface = {
        SHADING_GROUP: {SHADOW_LIGHT_POSITION: direction, RIM_LIGHT_DIRECTION: direction},
        "MikuMikuToon_Cycles_Toon": {"Light Position": direction},
    }
    if frame is not None:
        # both groups carry the same two ports, so one write feeds EEVEE and
        # Cycles; a material created later inherits it from the interface.
        for name in (SHADING_GROUP, "MikuMikuToon_Cycles_Toon"):
            interface[name][HEAD_FORWARD] = frame[0]
            interface[name][HEAD_RIGHT] = frame[1]
    for name, wanted in interface.items():
        group = bpy.data.node_groups.get(name)
        if group is None:
            continue
        for socket in mmt_compat.group_sockets(group, "INPUT"):
            if socket.name not in wanted or not hasattr(socket, "default_value"):
                continue
            try:
                socket.default_value = wanted[socket.name]
            except Exception:
                pass
    return direction


def _skin_tint(dark):
    """Derive Genshin warm peach-coral skin shadow from the scene's master shadow tint.

    At default daylight ``(0.58, 0.62, 0.78)`` this returns ``SHADOW_SKIN_TINT``
    ``(0.76, 0.56, 0.50)``; darkening or tinting ``Shadow Color`` (night/sunset)
    scales the skin shadow proportionally so the whole character stays cohesive.
    """
    r, g, b = float(dark[0]), float(dark[1]), float(dark[2])
    ref_y = (0.2126 * SHADOW_DEFAULT_TINT[0]
             + 0.7152 * SHADOW_DEFAULT_TINT[1]
             + 0.0722 * SHADOW_DEFAULT_TINT[2])
    cur_y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    scale = max(0.0, min(1.35, cur_y / max(1e-4, ref_y)))
    # Blend 85% scaled Genshin warm peach + 15% user tint so custom night/sunset hues carry through
    sr = min(1.0, SHADOW_SKIN_TINT[0] * scale)
    sg = min(1.0, SHADOW_SKIN_TINT[1] * scale)
    sb = min(1.0, SHADOW_SKIN_TINT[2] * scale)
    return (0.85 * sr + 0.15 * r,
            0.85 * sg + 0.15 * g,
            0.85 * sb + 0.15 * b,
            1.0)


_SKIN_IMG_CACHE = {}


def _image_looks_like_skin(material):
    """快速判断材质主贴图是否偏暖肉色；无贴图或无数据时返回 True（保持单测兼容）。"""
    if material is None or not getattr(material, "use_nodes", False):
        return True
    tree = getattr(material, "node_tree", None)
    if tree is None:
        return True
    node = tree.nodes.get("mmt_base_tex")
    if node is None or getattr(node, "image", None) is None:
        for n in tree.nodes:
            if n.bl_idname == "ShaderNodeTexImage" and n.image is not None:
                ntxt = ((n.label or "") + " " + (n.image.name or "")).lower()
                if any(k in ntxt for k in ("lightmap", "normal", "nrm", "bump", "sph", "spa", "toon", "mmt_fallback")):
                    continue
                node = n
                break
    img = getattr(node, "image", None) if node is not None else None
    if img is None or not getattr(img, "has_data", False):
        return True
    name = getattr(img, "name", "") or ""
    if name.startswith("MMT_FALLBACK_"):
        return True
    if name in _SKIN_IMG_CACHE:
        return _SKIN_IMG_CACHE[name]
    try:
        w, h = int(img.size[0]), int(img.size[1])
    except Exception:
        return True
    n_px = w * h
    if n_px <= 16:
        return True
    mr = mg = mb = 0.0
    try:
        import numpy as _np
        arr = _np.empty(n_px * 4, dtype=_np.float32)
        img.pixels.foreach_get(arr)
        rgb = arr.reshape(-1, 4)[::max(1, n_px // 256), :3]
        mr, mg, mb = float(rgb[:, 0].mean()), float(rgb[:, 1].mean()), float(rgb[:, 2].mean())
    except Exception:
        try:
            px = img.pixels
            step = max(1, n_px // 256)
            c = 0
            for idx in range(0, min(len(px), n_px * 4), step * 4):
                mr += px[idx]
                mg += px[idx + 1]
                mb += px[idx + 2]
                c += 1
            if c <= 0:
                return True
            mr, mg, mb = mr / c, mg / c, mb / c
        except Exception:
            return True
    is_skin = bool(mr > mg > mb and mr > 0.55 and (mr - mb) > 0.04)
    if name:
        _SKIN_IMG_CACHE[name] = is_skin
    return is_skin


def material_shadow_warmth(material):
    """Genshin material ramp warmth: 1.0 skin/face/neck, 0.28 hair, 0.0 clothes/metal."""
    from . import mmt_names
    name = getattr(material, "name", "") or ""
    lowered = name.lower()
    if mmt_names.is_face_name(name) or any(
            (hint in lowered) if hint.isascii() else (hint in name)
            for hint in FACE_SHADOW_HINTS + SKIN_SHADOW_HINTS):
        return 1.0
    is_cloth = any((hint in lowered) if hint.isascii() else (hint in name)
                   for hint in _CLOTH_EXCLUDE_HINTS)
    if not is_cloth and not mmt_names.is_hair_skip_name(name) and any(
            (hint in lowered) if hint.isascii() else (hint in name)
            for hint in HAIR_SHADOW_HINTS):
        return 0.28
    if not is_cloth and any((hint in lowered) if hint.isascii() else (hint in name)
                            for hint in _BODY_SKIN_HINTS):
        return 1.0 if _image_looks_like_skin(material) else 0.0
    # Fallback: check image names and file basenames when material name is generic
    if not is_cloth:
        tokens = mmt_names.texture_names(material, primary_only=False)
        for token in tokens:
            ilow = token.lower()
            if ("skin" in ilow or "face" in ilow
                    or "肌" in token or "颜" in token or "顏" in token or "顔" in token
                    or "脸" in token or "臉" in token):
                return 1.0
            if ("body" in ilow or "体" in token or "體" in token) and _image_looks_like_skin(material):
                return 1.0
        if not mmt_names.is_hair_skip_name(name) and (
                mmt_names.texture_matches(material, "hair_mat", primary_only=True)
                or mmt_names.texture_matches(material, "fohair_mat", primary_only=True)):
            return 0.28
    return 0.0


def material_shadow_tint(material, dark):
    """Per-material shadow colour for Cycles (matches EEVEE's Shadow Warmth blend)."""
    warmth = material_shadow_warmth(material)
    if warmth <= 1e-4:
        return (float(dark[0]), float(dark[1]), float(dark[2]), 1.0)
    skin = _skin_tint(dark)
    return tuple(float(dark[i]) * (1.0 - warmth) + float(skin[i]) * warmth for i in range(3)) + (1.0,)


def ensure_shadow_warmth(tree):
    """Runtime Float port selecting cool cloth (0.0) vs warm Genshin skin (1.0) shadow."""
    socket = next((s for s in _shadow_sockets(tree) if s.name == SHADOW_WARMTH_SOCKET), None)
    if socket is None:
        mmt_compat.add_group_socket(tree, SHADOW_WARMTH_SOCKET, "INPUT", "NodeSocketFloat")
        socket = next((s for s in _shadow_sockets(tree) if s.name == SHADOW_WARMTH_SOCKET), None)
        if socket is not None:
            try:
                socket.default_value = 0.0
            except Exception:
                pass
            for attr, val in (("min_value", 0.0), ("max_value", 1.0)):
                try:
                    setattr(socket, attr, val)
                except Exception:
                    pass
        _invalidate_light()
    return socket


_TIGHTS_PBR_HINTS = (
    "丝袜", "絲襪", "黑丝", "黑絲", "白丝", "白絲", "连裤袜", "連褲襪",
    "tights", "stocking", "pantyhose", "nylon", "タイツ", "ストッキング",
)
_LEATHER_PBR_HINTS = ("leather", "boot", "shoe", "glove", "heel", "靴", "鞋", "手套", "皮")
_ORNAMENT_PBR_HINTS = ("饰", "飾", "蝴蝶结", "蝴蝶結", "流苏", "流蘇", "花边", "花邊",
                       "ribbon", "bow", "tassel", "ornament", "accessory", "trim", "lace")


_GOLD_RATIO_CACHE = {}


def detect_gold_trim_ratio(img):
    """快速统计贴图中暖金色装饰像素占比（带图像名缓存，< 1ms）。"""
    if img is None or not getattr(img, "has_data", False):
        return 0.0
    name = getattr(img, "name", "") or ""
    if name in _GOLD_RATIO_CACHE:
        return _GOLD_RATIO_CACHE[name]
    try:
        w, h = int(img.size[0]), int(img.size[1])
    except Exception:
        return 0.0
    n_px = w * h
    if n_px <= 64:
        return 0.0
    ratio = 0.0
    try:
        import numpy as _np
        arr = _np.empty(n_px * 4, dtype=_np.float32)
        img.pixels.foreach_get(arr)
        rgb = arr.reshape(-1, 4)[::16, :3]
        r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
        mx = _np.maximum(_np.maximum(r, g), b)
        mn = _np.minimum(_np.minimum(r, g), b)
        d = mx - mn
        s = _np.where(mx > 1e-5, d / _np.maximum(mx, 1e-5), 0.0)
        hue = _np.zeros_like(mx)
        mr = (d > 1e-5) & (mx == r)
        mg = (d > 1e-5) & (mx == g) & (~mr)
        mb = (d > 1e-5) & (~mr) & (~mg)
        hue[mr] = (((g[mr] - b[mr]) / d[mr]) % 6.0) / 6.0
        hue[mg] = ((b[mg] - r[mg]) / d[mg] + 2.0) / 6.0
        hue[mb] = ((r[mb] - g[mb]) / d[mb] + 4.0) / 6.0
        gold = ((hue >= 0.055) & (hue <= 0.145)
                & (s >= 0.18) & (s <= 0.72)
                & (mx >= 0.28) & (mx <= 0.94))
        ratio = float(gold.mean())
    except Exception:
        try:
            px = img.pixels
            step = max(1, n_px // 256)
            hit = 0
            tot = 0
            for idx in range(0, min(len(px), n_px * 4), step * 4):
                r, g, b = px[idx], px[idx + 1], px[idx + 2]
                h_v, s_v, v_v = colorsys.rgb_to_hsv(max(0.0, min(1.0, r)),
                                                    max(0.0, min(1.0, g)),
                                                    max(0.0, min(1.0, b)))
                if 0.055 <= h_v <= 0.145 and 0.18 <= s_v <= 0.72 and 0.28 <= v_v <= 0.94:
                    hit += 1
                tot += 1
            ratio = float(hit) / max(tot, 1)
        except Exception:
            ratio = 0.0
    if name:
        _GOLD_RATIO_CACHE[name] = ratio
    return ratio


_EYE_HIGHLIGHT_HINTS = ("星目", "目光", "眼高光", "高光", "星", "highlight", "ハイライト", "star")


def _is_eye_highlight_material(material):
    if material is None:
        return False
    name = getattr(material, "name", "") or ""
    low = name.lower()
    if not any((h in low) if h.isascii() else (h in name) for h in _EYE_HIGHLIGHT_HINTS):
        return False
    from . import mmt_names
    return (mmt_names.is_eye_material(material, allow_texture=True, include_layers=True)
            or any(k in name or k in low for k in ("目", "眼", "瞳", "eye", "ハイライト")))


def material_surface_pbr(material):
    """区分材质通道标签：脸/皮肤/眼白=0.0，眼瞳=0.24，星目/眼高光=0.29，头发=0.18，宝石=0.82，金属=0.92，丝袜=0.60，皮革=0.34，饰品=0.42，局部金饰布料=0.48，布料=0.16。"""
    if material is None:
        return 0.0
    name = getattr(material, "name", "") or ""
    lowered = name.lower()
    from . import mmt_names
    # 先排除神之眼/宝石（“神之眼”含“眼”字，必须归类为宝石 0.82 而非眼球 0.24）
    if any((h in lowered) if h.isascii() else (h in name) for h in GEM_PBR_HINTS):
        return 0.82
    # 口腔/牙齿归为 0.0（避免误入眼瞳 0.24 增艳通道）
    if any((h in lowered) if h.isascii() else (h in name)
           for h in ("口舌", "舌", "齿", "齒", "tongue", "teeth", "tooth")):
        return 0.0
    # 再判断眼/脸/皮肤，避免“金色头发”等误判为金属
    if mmt_names.is_sclera_material(material, allow_texture=True):
        return 0.0
    if _is_eye_highlight_material(material):
        return 0.29
    if (any((h in lowered) if h.isascii() else (h in name) for h in EYE_SHADOW_HINTS)
            or mmt_names.is_eye_material(material, allow_texture=True, include_layers=True)):
        if mmt_names.is_brow_material(material, allow_texture=True) \
                or mmt_names.is_lash_material(material, allow_texture=True):
            return 0.0
        return 0.24
    if (mmt_names.is_face_material(material, allow_texture=True)
            or any((h in lowered) if h.isascii() else (h in name) for h in FACE_SHADOW_HINTS)):
        return 0.0
    if (any((h in lowered) if h.isascii() else (h in name) for h in SKIN_SHADOW_HINTS)
            or (any((h in lowered) if h.isascii() else (h in name) for h in _BODY_SKIN_HINTS)
                and not any((h in lowered) if h.isascii() else (h in name) for h in _CLOTH_EXCLUDE_HINTS)
                and _image_looks_like_skin(material))):
        return 0.0
    # 排除“发饰/头饰/披风”等饰品或布料，防止“发饰”因含“发”误入头发 0.18
    is_cloth_or_orn = any((h in lowered) if h.isascii() else (h in name) for h in _CLOTH_EXCLUDE_HINTS)
    if (not is_cloth_or_orn
            and not mmt_names.is_hair_skip_name(name)
            and (mmt_names.is_hair_material(material, allow_texture=True)
                 or any((h in lowered) if h.isascii() else (h in name) for h in HAIR_SHADOW_HINTS))):
        return 0.18
    if any((h in lowered) if h.isascii() else (h in name) for h in METAL_PBR_HINTS):
        return 0.92
    if any((h in lowered) if h.isascii() else (h in name) for h in _TIGHTS_PBR_HINTS):
        return 0.60
    mmd_data = getattr(material, "mmd_material", None)
    if mmd_data is not None and int(getattr(mmd_data, "sphere_texture_type", 0) or 0) == 2:
        return 0.68
    if any((h in lowered) if h.isascii() else (h in name) for h in _LEATHER_PBR_HINTS):
        return 0.34
    if any((h in lowered) if h.isascii() else (h in name) for h in _ORNAMENT_PBR_HINTS):
        return 0.42
    tree = getattr(material, "node_tree", None)
    if tree is not None:
        base_node = tree.nodes.get("mmt_base_tex")
        if base_node is not None and getattr(base_node, "image", None) is not None:
            img = base_node.image
            if not str(getattr(img, "name", "") or "").startswith("MMT_FALLBACK_"):
                ratio = detect_gold_trim_ratio(img)
                if 0.005 < ratio < 0.42:
                    return 0.48
    return 0.16


def ensure_surface_pbr(tree):
    socket = next((s for s in _shadow_sockets(tree) if s.name == SURFACE_PBR_SOCKET), None)
    if socket is None:
        mmt_compat.add_group_socket(tree, SURFACE_PBR_SOCKET, "INPUT", "NodeSocketFloat")
        socket = next((s for s in _shadow_sockets(tree) if s.name == SURFACE_PBR_SOCKET), None)
    if socket is not None:
        socket.default_value = 0.0
        socket.min_value = 0.0
        socket.max_value = 1.0
    return socket


def light_level(scene=None):
    """0.0 = no light at all (the model is pure shadow), 1.0 = the 1000 W baseline."""
    raw = max(float(_LIGHT_RAW.get("value") or 0.0), 0.0)
    base = SHADOW_ENERGY_BASELINE_SUN if _LIGHT_RAW.get("kind") == "SUN" else SHADOW_ENERGY_BASELINE
    if base <= 0.0:
        return 0.0
    # the baseline keeps the standard toon shadow; only brighter light fades it
    return max(0.0, min(1.0, (raw - base) / base))


def shadow_energy_factor(scene=None):
    """Shadow multiplier driven by how bright the rig actually is (always on).

    Bright light thins the shadow out until it is gone; a dim light keeps the
    shadow but never at full strength, so the dark side stays readable instead
    of turning into a dead black plate.  There is no user facing control.
    """
    try:
        energy = float(_LIGHT_ENERGY.get("value", 0.0))
    except (TypeError, ValueError):
        energy = 0.0
    if energy <= 0.0:
        return SHADOW_ENERGY_MAX
    try:
        ref = float(_LIGHT_ENERGY.get("ref", SHADOW_ENERGY_REF))
    except (TypeError, ValueError):
        ref = SHADOW_ENERGY_REF
    level = energy / (energy + max(ref, 1e-4))
    # squared: an ordinary key light keeps most of the shadow, only a really
    # strong rig fades it away (the user asked for "no shadow" at full light).
    level = level * level
    return max(0.0, min(SHADOW_ENERGY_MAX, SHADOW_ENERGY_MAX * (1.0 - level)))


def _shading_nodes():
    """(material, group node) pairs, cached so the light tick never walks every tree."""
    materials = bpy.data.materials
    cache = _SHADING_NODES
    if cache["size"] == len(materials):
        alive = True
        for mat, node in cache["items"]:
            try:
                if node is None or node.node_tree is None:
                    alive = False
                    break
            except ReferenceError:
                alive = False
                break
        if alive:
            return cache["items"]
    group = bpy.data.node_groups.get(SHADING_GROUP)
    items = []
    if group is not None:
        for mat in materials:
            tree = getattr(mat, "node_tree", None)
            if tree is None:
                continue
            for node in tree.nodes:
                if node.bl_idname == "ShaderNodeGroup" and node.node_tree is group:
                    items.append((mat, node))
                    break
    cache["size"] = len(materials)
    cache["items"] = items
    return items


def _apply_shadow_energy(scene, force=False):
    """Publish the energy factor as a scene/world uniform (shader fades the shadow)."""
    factor = shadow_energy_factor(scene)
    last = _SHADOW_ENERGY_APPLIED.get("factor")
    if not force and last is not None and abs(last - factor) < 0.01:
        return factor
    _SHADOW_ENERGY_APPLIED["factor"] = factor
    world = getattr(scene, "world", None)
    try:
        if world is not None:
            world[SHADOW_ENERGY_ATTR] = float(factor)
            world[MMT_LIGHT_LEVEL_ATTR] = float(light_level(scene))
            world.update_tag()
        else:
            scene[SHADOW_ENERGY_ATTR] = float(factor)
            scene.update_tag()
    except Exception as error:
        print("[MikuMikuToon] cannot publish the shadow energy: %s" % error)
    return factor


def apply_face_mask(scene):
    """mask 0 = the material ignores the EEVEE shadow; also syncs per-material Shadow Warmth."""
    face_on = bool(getattr(scene, "mmt_shadow_face", False))
    group = bpy.data.node_groups.get(SHADING_GROUP)
    if group is None:
        return False
    for mat in bpy.data.materials:
        tree = getattr(mat, "node_tree", None)
        if tree is None:
            continue
        warmth = material_shadow_warmth(mat)
        for node in tree.nodes:
            if node.bl_idname != "ShaderNodeGroup" or node.node_tree is not group:
                continue
            if SHADOW_WARMTH_SOCKET in node.inputs and not node.inputs[SHADOW_WARMTH_SOCKET].links:
                try:
                    node.inputs[SHADOW_WARMTH_SOCKET].default_value = warmth
                except Exception:
                    pass
            if SURFACE_PBR_SOCKET in node.inputs and not node.inputs[SURFACE_PBR_SOCKET].links:
                try:
                    node.inputs[SURFACE_PBR_SOCKET].default_value = material_surface_pbr(mat)
                except Exception:
                    pass
            if SHADOW_MASK_SOCKET not in node.inputs:
                continue
            lowered = mat.name.lower()
            from . import mmt_names
            is_gem = any((h in lowered) if h.isascii() else (h in mat.name) for h in GEM_PBR_HINTS)
            sclera = (not is_gem) and mmt_names.is_sclera_material(mat, allow_texture=True)
            eye = (not is_gem) and (
                sclera
                or any((hint in lowered) if hint.isascii() else (hint in mat.name)
                       for hint in EYE_SHADOW_HINTS)
                or mmt_names.is_eye_material(mat, allow_texture=True, include_layers=True)
            )
            skip = (mmt_names.is_face_material(mat, allow_texture=True)
                    or any((hint in lowered) if hint.isascii() else (hint in mat.name)
                           for hint in FACE_SHADOW_HINTS))
            if eye:
                # Keep eyes crystal clear & luminous in all front/3-quarter/side light:
                # star-eye highlights stay 100% unshaded (0.0); iris/sclera only blend
                # gently in deep >105 deg backlight via Head Forward Lit.
                if face_on and not _is_eye_highlight_material(mat):
                    node.inputs[SHADOW_MASK_SOCKET].default_value = 0.24 if sclera else 0.08
                    if SHADOW_WARMTH_SOCKET in node.inputs and not node.inputs[SHADOW_WARMTH_SOCKET].links:
                        try:
                            node.inputs[SHADOW_WARMTH_SOCKET].default_value = 0.45 if sclera else 0.25
                        except Exception:
                            pass
                else:
                    node.inputs[SHADOW_MASK_SOCKET].default_value = 0.0
            else:
                node.inputs[SHADOW_MASK_SOCKET].default_value = 0.0 if (skip and not face_on) else 1.0
    return True


def _shadow_labelled(tree, label, _seen=None):
    if tree is None:
        return None
    for node in tree.nodes:
        if node.label == label:
            return node
    if _seen is None:
        _seen = set()
    ptr = tree.as_pointer()
    if ptr in _seen:
        return None
    _seen.add(ptr)
    for node in tree.nodes:
        if node.bl_idname != "ShaderNodeGroup":
            continue
        sub = getattr(node, "node_tree", None)
        if sub is None or not str(getattr(sub, "name", "")).startswith(SUB_PREFIX):
            continue
        found = _shadow_labelled(sub, label, _seen)
        if found is not None:
            return found
    return None


def _shadow_main(tree):
    return next((node for node in tree.nodes if node.label == "Main Shading"), None)


def _shadow_source(tree):
    base = tree.nodes.get(MODULAR_BASE_NODE)
    if base is not None:
        return base
    node = next((n for n in tree.nodes if n.label == "Add Detail Normal"), None)
    if node is not None:
        return node
    return _SHADOW_SOURCE.get(tree.name)


SHADOW_LEGACY = ("Shadow Toon Ramp",)
SHADOW_NORMAL = "Shadow Toon Geometry"
SHADOW_DOT = "Shadow Toon Light Dot"
SHADOW_WRAP = "Shadow Toon Light Wrap"
SHADOW_LIGHT_SOCKET = "Shadow Light"
SHADOW_LIGHT_POSITION = "Shadow Light Position"
SHADOW_LIGHT_VECTOR = "Shadow Toon Light Vector"
SHADOW_LIGHT_UNIT = "Shadow Toon Light Unit"
SHADOW_GRADIENT = "Shadow Toon Gradient"
_SHADOW_LIGHT_DIR = {"dir": None}


def _invalidate_light():
    """forget the cached light rig: the chain or the socket it lives on changed"""
    _SHADOW_LIGHT_DIR["dir"] = None
    _SHADOW_LIGHT_DIR["rig"] = None
    _SHADOW_LIGHT_DIR["live"] = None
    _SHADOW_LIGHT_DIR["live_rig"] = None
    _SHADOW_LIGHT_DIR["pushed_rig"] = None
    _SHADOW_LIGHT_DIR["frame"] = None
    _SHADOW_LIGHT_DIR["head_dirty"] = True
    _CACHED_LIGHT["scene"] = None
    _CACHED_LIGHT["names"] = ()
    _CACHED_LIGHT["objs"] = None
    _CACHED_LIGHT["token"] = 0
    _CACHED_LIGHT["count"] = -1
    _CACHED_LIGHT["center"] = None
    _CACHED_LIGHT["at"] = 0.0
    _CACHED_HEAD["frame"] = None
    _CACHED_HEAD["signature"] = None
    _SDF_MESH_CACHE["key"] = None
    _SDF_MESH_CACHE["names"] = None
    _SDF_MESH_CACHE["objs"] = None
    _SDF_MESH_CACHE["token"] = 0
    _SDF_MESH_CACHE["scene"] = None
    _SDF_MESH_CACHE["at"] = 0.0
    _HEAD_BONE_CACHE["valid"] = False
    _HEAD_BONE_CACHE["arm"] = None
    _HEAD_BONE_CACHE["token"] = 0
    _HEAD_BONE_CACHE["at"] = 0.0
    _STORED_HEAD_CACHE["valid"] = False
    _STORED_HEAD_CACHE["obj"] = None
    _STORED_HEAD_CACHE["token"] = 0
    _STORED_HEAD_CACHE["at"] = 0.0
    _GLOW_LIGHT_TINT_CACHE["key"] = None
    _LIVE_READY_CACHE["key"] = None
    _LIVE_READY_CACHE["obj_head_key"] = None
    _TINT_NODES["key"] = None
    _TINT_NODES["items"] = []
    _SHADING_NODES["size"] = -1
    _SHADING_NODES["items"] = []
    _LIVE_READY_CACHE["world_head_key"] = None
    _SHADOW_LIGHT_DIR["head_world_dirty"] = False


def _shadow_nodes(tree):
    labels = (SHADOW_DIFFUSE, SHADOW_TO_RGB, SHADOW_LUMA, SHADOW_STEP,
              SHADOW_MIX, SHADOW_MULTIPLY) + SHADOW_LEGACY
    return [node for node in tree.nodes
            if node.name == MODULAR_SHADOW_NODE
            or node.label in labels or node.label.startswith(SHADOW_LABEL_PREFIX)
            or node.label.startswith("Fill ")
            or node.label.startswith(FACE_SDF_PREFIX)]


def _shadow_relink(tree, main):
    source = _shadow_source(tree)
    if main is None or source is None:
        return False
    studio = tree.nodes.get(MODULAR_STUDIO_NODE)
    if studio is not None and "Color" in studio.inputs:
        for link in list(studio.inputs["Color"].links):
            tree.links.remove(link)
        tree.links.new(_color_output(source), studio.inputs["Color"])
        for link in list(main.inputs["Color"].links):
            tree.links.remove(link)
        tree.links.new(_color_output(studio), main.inputs["Color"])
        return True
    for link in list(main.inputs["Color"].links):
        tree.links.remove(link)
    tree.links.new(_color_output(source), main.inputs["Color"])
    return True


def _build_modular_shadow_stage(tree, main, source, tint=None):
    """Insert ONE clean MMT_Sub_ToonShadow stage between Base Color & Studio/Main."""
    scene = getattr(bpy.context, "scene", None)
    ensure_shadow_light(tree)
    ensure_shadow_mask(tree)
    ensure_shadow_warmth(tree)
    ensure_surface_pbr(tree)
    ensure_face_sdf_inputs(tree)
    group_input = _shadow_group_input(tree)

    shadow_grp = sub_toon_shadow_group(tint=tint, scene=scene)
    stage = tree.nodes.new("ShaderNodeGroup")
    stage.name = MODULAR_SHADOW_NODE
    stage.label = "2. 卡通阴影 Toon Shadow"
    stage.node_tree = shadow_grp
    stage.location = (-260, 200)

    tree.links.new(_color_output(source), stage.inputs["Color"])
    if group_input is not None:
        for sname in (SHADOW_LIGHT_POSITION, SHADOW_MASK_SOCKET,
                      SHADOW_WARMTH_SOCKET, SHADOW_SSS,
                      FACE_SDF, FACE_SDF_USE, HEAD_FORWARD, HEAD_RIGHT):
            if sname in group_input.outputs and sname in stage.inputs:
                tree.links.new(group_input.outputs[sname], stage.inputs[sname])

    _ensure_modular_studio_stage(tree)
    studio = tree.nodes.get(MODULAR_STUDIO_NODE)
    if studio is not None and "Color" in studio.inputs:
        for link in list(studio.inputs["Color"].links):
            tree.links.remove(link)
        tree.links.new(stage.outputs["Color"], studio.inputs["Color"])
    else:
        for link in list(main.inputs["Color"].links):
            tree.links.remove(link)
        tree.links.new(stage.outputs["Color"], main.inputs["Color"])

    if scene is not None:
        _write_step(scene, tree)
        _sync_sdf_edge(tree, scene)
        shadow_color_changed(scene)
        _write_light(scene)
        apply_face_mask(scene)
    return True


def build_shadow_chain(tree, location=(0, -260), tint=None):
    """Diffuse light -> hard step (no gradient) -> tint multiply."""
    if _shadow_nodes(tree):
        drop_shadow_chain(tree)
    main = _shadow_main(tree)
    if main is None:
        return False
    source = _shadow_source(tree)
    if source is None:
        return False
    _SHADOW_SOURCE[tree.name] = source
    if is_modular_group(tree):
        return _build_modular_shadow_stage(tree, main, source, tint=tint)
    lx, ly = location

    geometry = tree.nodes.new("ShaderNodeNewGeometry")
    geometry.label = SHADOW_NORMAL
    geometry.location = (lx, ly - 260)

    dot = tree.nodes.new("ShaderNodeVectorMath")
    dot.label = SHADOW_DOT
    dot.operation = "DOT_PRODUCT"
    dot.location = (lx + 200, ly - 260)

    wrap = tree.nodes.new("ShaderNodeMath")
    wrap.label = SHADOW_WRAP
    wrap.operation = "MULTIPLY_ADD"
    wrap.inputs[1].default_value = 0.5
    wrap.inputs[2].default_value = 0.5
    wrap.location = (lx + 400, ly - 260)

    scene = getattr(bpy.context, "scene", None)
    threshold = _scene_threshold(scene) if scene is not None else SHADOW_THRESHOLD
    soft = _scene_softness(scene) if scene is not None else SHADOW_SOFTNESS
    half = max(0.0005, soft * _effective_softness_scale(scene))
    step = tree.nodes.new("ShaderNodeMapRange")
    step.label = SHADOW_STEP
    step.location = (lx + 580, ly - 260)
    step.clamp = True
    step.data_type = "FLOAT"
    step.interpolation_type = "SMOOTHSTEP"
    step.inputs[1].default_value = threshold - half
    step.inputs[2].default_value = threshold + half
    step.inputs[3].default_value = 0.0
    step.inputs[4].default_value = 1.0

    # second boundary: the lit band starts a little higher than the shadow band
    high = tree.nodes.new("ShaderNodeMapRange")
    high.label = SHADOW_STEP_HIGH
    high.location = (lx + 580, ly - 400)
    high.clamp = True
    high.data_type = "FLOAT"
    high.interpolation_type = "SMOOTHSTEP"
    high.inputs[1].default_value = threshold + SHADOW_BAND_GAP - half
    high.inputs[2].default_value = threshold + SHADOW_BAND_GAP + half
    high.inputs[3].default_value = 0.0
    high.inputs[4].default_value = 1.0

    # three flat anime bands: shadow -> band -> lit, each boundary softened by Softness
    dark = tint if tint is not None else SHADOW_DEFAULT_TINT
    lit = _scene_lit(scene) if scene is not None else SHADOW_DEFAULT_LIT
    ensure_shadow_warmth(tree)
    group_input = _shadow_group_input(tree)
    warmth_source = group_input.outputs.get(SHADOW_WARMTH_SOCKET) if group_input is not None else None
    skin_mix, skin_fac, skin_a, skin_b, dark_out = mix(
        tree.nodes, "MIX", 0.0, SHADOW_SKIN_MIX, (lx + 580, ly - 540))
    skin_a.default_value = dark
    skin_b.default_value = _skin_tint(dark)
    if warmth_source is not None:
        tree.links.new(warmth_source, skin_fac)

    band_one, fac_one, one_a, one_b, band_out = mix(
        tree.nodes, "MIX", 0.0, SHADOW_BAND_ONE, (lx + 780, ly - 200))
    one_a.default_value = dark
    tree.links.new(dark_out, one_a)
    band_two, fac_two, two_a, two_b, toon_out = mix(
        tree.nodes, "MIX", 0.0, SHADOW_BAND_TWO, (lx + 1000, ly - 200))
    tree.links.new(band_out, two_a)
    two_b.default_value = lit
    # T5: the mid tone is computed in the group instead of baked, so the
    # Shadow SSS port stays live on every material sharing this group.
    sss_source = group_input.outputs.get(SHADOW_SSS) if group_input is not None else None
    if sss_source is not None:
        tree.links.new(shadow_sss_chain(tree.nodes, tree.links, sss_source,
                                        dark_out, lit, (lx + 780, ly - 400)), one_b)
    else:
        one_b.default_value = _scene_mid(scene)

    mult, _fac2, colour_in, shade_in, out = mix(
        tree.nodes, "MULTIPLY", 1.0, SHADOW_MULTIPLY, (lx + 1220, ly - 260))

    vector = tree.nodes.new("ShaderNodeVectorMath")
    vector.label = SHADOW_LIGHT_VECTOR
    vector.operation = "SUBTRACT"
    vector.location = (lx + 20, ly - 360)

    unit = tree.nodes.new("ShaderNodeVectorMath")
    unit.label = SHADOW_LIGHT_UNIT
    unit.operation = "NORMALIZE"
    unit.location = (lx + 110, ly - 360)

    tree.links.new(geometry.outputs["Normal"], dot.inputs[0])
    ensure_shadow_light(tree)
    light_source = _shadow_group_input(tree)
    if light_source is not None and SHADOW_LIGHT_POSITION in light_source.outputs:
        live_light = _live_or_port(tree, light_source.outputs[SHADOW_LIGHT_POSITION],
                                   LIVE_LIGHT_ATTR, "Shadow Toon Live Light",
                                   (lx - 660, ly - 360))
        tree.links.new(live_light, vector.inputs[0])
        tree.links.new(geometry.outputs["Position"], vector.inputs[1])
        tree.links.new(vector.outputs["Vector"], unit.inputs[0])
        tree.links.new(unit.outputs["Vector"], dot.inputs[1])
    else:
        dot.inputs[1].default_value = (0.0, 0.6, -0.8)
    tree.links.new(dot.outputs["Value"], wrap.inputs[0])
    # Face SDF: the same mask the Cycles group builds replaces the geometric
    # N.L once Use Face SDF leaves 0.0; at 0.0 the MIX is an exact identity, so
    # a material that never touches the port keeps the 4.1.5 terminator.
    signal = wrap.outputs[0]
    try:
        signal = face_sdf_signal(tree, _face_sdf_source(tree), signal,
                                 (lx + 40, ly - 760))
    except Exception as error:
        signal = wrap.outputs[0]
        # never swallow it silently: a broken chain must be visible in the log
        print("[MikuMikuToon] the Face SDF chain was skipped: %s" % error)
        traceback.print_exc()
    tree.links.new(signal, step.inputs[0])
    tree.links.new(signal, high.inputs[0])
    shade_signal = None

    # Bypass Shadow Toon Step's 0.001 razor re-binarisation when Use Face SDF
    # is active so the face keeps Face SDF Mask's smooth anti-aliased edge and
    # delicate SSS halo even at Softness = 0.0.
    step_out = step.outputs[0]
    high_out = high.outputs[0]
    sdf_src = _face_sdf_source(tree)
    sdf_use = _face_sdf_chain_port(tree, sdf_src, FACE_SDF_USE, "VALUE") if sdf_src is not None else None
    sdf_mask_node = _shadow_labelled(tree, FACE_SDF_PREFIX + " Mask")
    sdf_sss_node = _shadow_labelled(tree, FACE_SDF_PREFIX + " SSS Mask")
    if sdf_use is not None and sdf_mask_node is not None:
        sm_step = mix_float(tree, FACE_SDF_PREFIX + " Smooth Step", (lx + 650, ly - 320))
        if sm_step is not None:
            _n, s_fac, s_a, s_b, s_out = sm_step
            tree.links.new(sdf_use, s_fac)
            tree.links.new(step.outputs[0], s_a)
            tree.links.new(sdf_mask_node.outputs[0], s_b)
            step_out = s_out
    if sdf_use is not None and sdf_sss_node is not None:
        sm_high = mix_float(tree, FACE_SDF_PREFIX + " Smooth High", (lx + 650, ly - 460))
        if sm_high is not None:
            _n, h_fac, h_a, h_b, h_out = sm_high
            tree.links.new(sdf_use, h_fac)
            tree.links.new(high.outputs[0], h_a)
            tree.links.new(sdf_sss_node.outputs[0], h_b)
            high_out = h_out

    # Multi-light GPU contribution (L2 + L3 + 3-light color tint, 0 extra cost
    # and exact identity when only 1 white light exists).
    extra_lit, light_tint = multi_light_nodes(
        tree, geometry, step_out, sdf_use=sdf_use,
        threshold=threshold, half=half,
        prefix="Shadow Toon Multi", location=(lx - 200, ly - 1220))
    if extra_lit is not None:
        add_step = _shadow_math(tree, "ADD", "Shadow Toon Multi Step", (lx + 680, ly - 240))
        add_step.use_clamp = True
        tree.links.new(step_out, add_step.inputs[0])
        tree.links.new(extra_lit, add_step.inputs[1])
        step_out = add_step.outputs[0]

        add_high = _shadow_math(tree, "ADD", "Shadow Toon Multi High", (lx + 680, ly - 380))
        add_high.use_clamp = True
        tree.links.new(high_out, add_high.inputs[0])
        tree.links.new(extra_lit, add_high.inputs[1])
        high_out = add_high.outputs[0]

    mask = ensure_shadow_mask(tree)
    source_node = _shadow_group_input(tree)
    if mask is not None and source_node is not None and SHADOW_MASK_SOCKET in source_node.outputs:
        inv = _shadow_math(tree, "SUBTRACT", SHADOW_MASK_ONE, (lx + 700, ly - 420), 1.0)
        mul = _shadow_math(tree, "MULTIPLY", SHADOW_MASK_TWO, (lx + 860, ly - 420), 1.0)
        fade = _shadow_math(tree, "SUBTRACT", SHADOW_MASK_THREE, (lx + 1020, ly - 420), 1.0)
        tree.links.new(step_out, inv.inputs[1])
        tree.links.new(inv.outputs[0], mul.inputs[0])
        tree.links.new(source_node.outputs[SHADOW_MASK_SOCKET], mul.inputs[1])
        tree.links.new(mul.outputs[0], fade.inputs[1])
        tree.links.new(fade.outputs[0], fac_one)
        inv2 = _shadow_math(tree, "SUBTRACT", SHADOW_MASK_FOUR, (lx + 700, ly - 520), 1.0)
        mul2 = _shadow_math(tree, "MULTIPLY", SHADOW_MASK_FIVE, (lx + 860, ly - 520), 1.0)
        fade2 = _shadow_math(tree, "SUBTRACT", SHADOW_MASK_SIX, (lx + 1020, ly - 520), 1.0)
        tree.links.new(high_out, inv2.inputs[1])
        tree.links.new(inv2.outputs[0], mul2.inputs[0])
        tree.links.new(source_node.outputs[SHADOW_MASK_SOCKET], mul2.inputs[1])
        tree.links.new(mul2.outputs[0], fade2.inputs[1])
        tree.links.new(fade2.outputs[0], fac_two)
    else:
        tree.links.new(step_out, fac_one)
        tree.links.new(high_out, fac_two)

    if light_tint is not None:
        _tm, _tf, tm_a, tm_b, tinted = mix(
            tree.nodes, "MULTIPLY", 1.0, "Shadow Toon Multi Tint", (lx + 1120, ly - 200))
        tree.links.new(toon_out, tm_a)
        tree.links.new(light_tint, tm_b)
        toon_out = tinted

    if _live_attr_supported():
        _p_node, p_out = mmt_compat.live_vector_node(
            tree, LIVE_SHADOW_PARAMS_ATTR, LIVE_SHADOW_PARAMS_MARKER, (lx + 720, ly - 760))
        sep_p = tree.nodes.new("ShaderNodeSeparateXYZ")
        sep_p.label = "Shadow Params Split"
        sep_p.location = (lx + 880, ly - 760)
        tree.links.new(p_out, sep_p.inputs[0])

        _sn, s_fac, s_a, s_b, eff_strength = mix_float(
            tree, "Shadow Live Strength Gate", (lx + 1040, ly - 720), factor=0.0)
        tree.links.new(sep_p.outputs["Y"], s_fac)
        s_a.default_value = 1.0
        tree.links.new(sep_p.outputs["X"], s_b)

        _scol_node, scol_out = mmt_compat.live_vector_node(
            tree, LIVE_SHADOW_COL_ATTR, LIVE_SHADOW_COL_MARKER, (lx + 720, ly - 920))
        _cn, c_fac, c_a, c_b, eff_scol = mix(
            tree.nodes, "MIX", 0.0, "Shadow Live Color Gate", (lx + 960, ly - 920))
        tree.links.new(sep_p.outputs["Y"], c_fac)
        c_a.default_value = (1.0, 1.0, 1.0, 1.0)
        tree.links.new(scol_out, c_b)

        _dt, _dtf, dta, dtb, dt_out = mix(
            tree.nodes, "MULTIPLY", 1.0, "Shadow Live Color Tint", (lx + 1140, ly - 320))
        tree.links.new(toon_out, dta)
        tree.links.new(eff_scol, dtb)

        _dp, dp_fac, dp_a, dp_b, dp_out = mix(
            tree.nodes, "MIX", 1.0, "Shadow Energy Depth", (lx + 1180, ly - 220))
        tree.links.new(eff_strength, dp_fac)
        dp_a.default_value = lit
        tree.links.new(dt_out, dp_b)
        toon_out = dp_out

    tree.links.new(toon_out, shade_in)
    tree.links.new(_color_output(source), colour_in)
    for link in list(main.inputs["Color"].links):
        tree.links.remove(link)
    tree.links.new(out, main.inputs["Color"])
    if scene is not None:
        _write_light(scene)
        apply_face_mask(scene)
    return True


def drop_shadow_chain(tree):
    nodes = _shadow_nodes(tree)
    if not nodes:
        return False
    _invalidate_light()
    main = _shadow_main(tree)
    for node in nodes:
        tree.nodes.remove(node)
    _shadow_relink(tree, main)
    return True


def _same_id(a, b):
    """Compare two Blender IDs safely across original vs depsgraph-evaluated copies."""
    if a is None or b is None:
        return False
    oa = getattr(a, "original", a)
    ob = getattr(b, "original", b)
    if oa == ob:
        return True
    try:
        return oa.as_pointer() == ob.as_pointer()
    except Exception:
        return getattr(oa, "name", None) == getattr(ob, "name", None)


def _ancestor_chain_has(start, target):
    node = getattr(start, "original", start)
    for _step in range(64):
        if node is None:
            return False
        if _same_id(node, target):
            return True
        node = getattr(node, "parent", None)
    return False


def _add_ancestors(start, names_out):
    node = getattr(start, "original", start)
    for _step in range(64):
        if node is None:
            return
        name = getattr(node, "name", None)
        if name:
            if name in names_out:
                return
            names_out.add(name)
        node = getattr(node, "parent", None)


def _add_constraint_drivers(mesh_obj, arm, names_out):
    """Add any external control armature driving the head bone chain (e.g. MikuMikuRig)."""
    try:
        pb = _mesh_head_pose_bone(mesh_obj, arm)
        seen_bones = set()
        for _step in range(32):
            if pb is None or pb.name in seen_bones:
                break
            seen_bones.add(pb.name)
            for con in getattr(pb, "constraints", ()) or ():
                tgt = getattr(con, "target", None)
                if tgt is not None and tgt is not arm:
                    _add_ancestors(tgt, names_out)
            pb = getattr(pb, "parent", None)
    except Exception:
        pass


def _head_watch_names(scene=None):
    """O(1)-lookup set of object names whose transform/pose affects any Face SDF head.

    Uses the cached SDF mesh list and walks each mesh's short parent chain plus
    any external control rig constraining the head chain (e.g. MikuMikuRig),
    never scanning rigidbodies/joints.
    """
    names = set()
    try:
        sdf_meshes = _face_sdf_meshes(scene)
        for mesh_obj in sdf_meshes:
            _add_ancestors(mesh_obj, names)
            arm = _mesh_armature(mesh_obj)
            if arm is not None:
                _add_ancestors(arm, names)
                _add_constraint_drivers(mesh_obj, arm, names)
        if not names:
            stored = _stored_head()
            if stored is not None:
                _add_ancestors(stored[1], names)
            else:
                bone = _head_bone()
                if bone is not None:
                    _add_ancestors(bone[0], names)
    except Exception:
        pass
    return names


def _head_rig_moved(obj):
    """True when *obj* (original or evaluated) is any Face SDF mesh, its rig, or an ancestor."""
    try:
        orig = getattr(obj, "original", obj)
        name = getattr(orig, "name", None)
        if not name:
            return False
        return name in _head_watch_names(getattr(bpy.context, "scene", None))
    except Exception:
        return False


def light_edit(depsgraph):
    """True when this depsgraph update carries a light or head-rig edit (O(1) on large MMD rigs).

    On huge MMD characters (1000+ rigidbodies/joints), iterating every entry in
    ``depsgraph.updates`` costs ~4-6 ms in Python RNA wrapper allocation.  We:
      1. Short-circuit immediately on the first light or watched head object;
      2. When ``len(updates) > 64``, check only the few lights + watched head
         objects directly instead of walking 1000+ rigidbodies.
    """
    updates = getattr(depsgraph, "updates", None)
    if not updates:
        return False
    scene = getattr(bpy.context, "scene", None)
    try:
        if depsgraph.id_type_updated("LIGHT"):
            return True
    except Exception:
        pass
    n_upd = len(updates)
    if n_upd > 64:
        watch_names = _head_watch_names(scene)
        # Huge batch (e.g. rotating an MMD root with 1000+ rigidbodies): check
        # lights + head pose directly in O(lights + sdf_meshes) << 0.3 ms.
        try:
            rig_now = _collect_lights(scene, prefer_raw=False, for_render=False)
            if not _same_rig(_SHADOW_LIGHT_DIR.get("live_rig"), rig_now):
                return True
        except Exception:
            pass
        # Check if any watched object is among the first few updates (root Empty /
        # Armature are normally emitted near the front), else mark head dirty once
        # and let sync_object_head_vectors (~0.2 ms) verify the 1 SDF mesh.
        for idx, update in enumerate(updates):
            if idx >= 32:
                break
            try:
                ident = update.id
            except Exception:
                continue
            if isinstance(ident, bpy.types.Light):
                return True
            if isinstance(ident, bpy.types.Object):
                if ident.type == "LIGHT":
                    return True
                if ident.name in watch_names:
                    _SHADOW_LIGHT_DIR["head_dirty"] = True
                    return True
        if watch_names:
            _SHADOW_LIGHT_DIR["head_dirty"] = True
            return True
        return False

    watch_names = None
    for update in updates:
        try:
            ident = update.id
        except Exception:
            continue
        if isinstance(ident, bpy.types.Light):
            return True
        if isinstance(ident, bpy.types.Object):
            kind = getattr(ident, "type", "")
            if kind == "LIGHT":
                return True
            if kind in {"ARMATURE", "MESH", "EMPTY"}:
                if watch_names is None:
                    watch_names = _head_watch_names(scene)
                if ident.name in watch_names:
                    _SHADOW_LIGHT_DIR["head_dirty"] = True
                    return True
    return False


def shadow_light_poll():
    """Fallback tick: only used when the depsgraph watch cannot be installed,
    and from the pre-render hook.  A normal Blender syncs the light from the
    depsgraph event (see ``light_edit``) and never runs this.

    It runs whether or not Shadow Toon is on: the T4 rim reads the same light
    vector, so a scene with the shadow chain off still has to hand the key light
    direction to the group.
    """
    try:
        scene = getattr(bpy.context, "scene", None)
        if scene is not None:
            depsgraph = None
            try:
                depsgraph = bpy.context.evaluated_depsgraph_get()
            except Exception:
                depsgraph = None
            _write_light(scene, depsgraph=depsgraph)
    except Exception:
        pass
    return 0.5


def _scene_tint(scene):
    colour = getattr(scene, "mmt_shadow_color", None)
    if colour is None or len(colour) < 3:
        return SHADOW_DEFAULT_TINT
    return (colour[0], colour[1], colour[2], 1.0)


def sync_glow_light_color(scene, force=False):
    """Combine user's glow palette with active light tint (cached, zero-cost on pos drag)."""
    if scene is None:
        return False
    try:
        from . import mmt_glow
    except Exception:
        return False
    colour = getattr(scene, "mmt_glow_colour", None)
    if colour is None or len(colour) < 3:
        colour = getattr(scene, "mmt_glow_color", None)
    if colour is None or len(colour) < 3:
        colour = getattr(mmt_glow, "GLOW_TINT", (1.0, 0.99, 0.96, 1.0))
    ur, ug, ub = float(colour[0]), float(colour[1]), float(colour[2])

    follow = bool(getattr(scene, "mmt_glow_follow_light", True))
    if follow and _GLOW_LIGHT_STATE.get("has_light", False):
        lr, lg, lb = _GLOW_LIGHT_STATE.get("col", (1.0, 1.0, 1.0))
        r = max(0.0, min(1.0, ur * float(lr)))
        g = max(0.0, min(1.0, ug * float(lg)))
        b = max(0.0, min(1.0, ub * float(lb)))
    else:
        r, g, b = ur, ug, ub

    tree = getattr(scene, "node_tree", None)
    if tree is None:
        tree = getattr(scene, "compositing_node_group", None)
    engine = str(getattr(getattr(scene, "render", None), "engine", ""))
    cache_key = (
        scene.as_pointer(),
        tree.as_pointer() if tree is not None else 0,
        engine,
        round(r, 3), round(g, 3), round(b, 3),
    )
    if not force and _GLOW_LIGHT_TINT_CACHE.get("key") == cache_key:
        return True

    updated = False
    if tree is not None:
        node = tree.nodes.get(getattr(mmt_glow, "GLOW_PREFIX", "MMT_GLOW") + "_group")
        if node is not None:
            socket = node.inputs.get("Tint")
            if socket is not None and not socket.is_linked:
                try:
                    socket.default_value = (r, g, b, 1.0)
                    updated = True
                except Exception:
                    pass
    try:
        if hasattr(mmt_glow, "apply_cycles_glow_tint"):
            updated = bool(mmt_glow.apply_cycles_glow_tint(scene, (r, g, b, 1.0))) or updated
    except Exception:
        pass

    _GLOW_LIGHT_TINT_CACHE["key"] = cache_key
    return updated


def push_glow_tint(scene):
    """Push effective glow tint (user palette * light tint) to active glow compositor."""
    return sync_glow_light_color(scene, force=True)


def _migrate_defaults(scene):
    """Upgrade untouched legacy shadow defaults to the Genshin daylight palette."""
    if scene is None:
        return
    value = getattr(scene, "mmt_shadow_color", None)
    if value is not None and len(value) >= 3:
        if any(max(abs(value[i] - prev[i]) for i in range(3)) <= 0.004
               for prev in SHADOW_PREV_TINTS):
            try:
                scene.mmt_shadow_color = SHADOW_DEFAULT_TINT
            except Exception:
                pass
    see_tint = getattr(scene, "mmt_see_tint", None)
    if see_tint is not None and len(see_tint) >= 3 \
            and any(max(abs(see_tint[i] - prev[i]) for i in range(3)) <= 0.004
                    for prev in ((0.79, 0.61, 0.59), (0.70, 0.48, 0.48), (1.0, 0.5, 0.5), (0.84, 0.64, 0.58), (0.87, 0.72, 0.70))):
        try:
            scene.mmt_see_tint = (0.77, 0.58, 0.56, 1.0)
        except Exception:
            pass
    # Upgrade untouched legacy soft-gradient defaults (0.08 / 0.15 / 0.35) to crisp 0.0 flat cel
    soft_v = getattr(scene, "mmt_shadow_softness", None)
    if soft_v is not None:
        try:
            sv = float(soft_v)
            if any(abs(sv - old) <= 0.005 for old in (0.08, 0.15, 0.35)):
                scene.mmt_shadow_softness = SHADOW_SOFTNESS
        except Exception:
            pass
    cast_v = getattr(scene, "mmt_cast_shadow_strength", None)
    if cast_v is not None:
        try:
            if abs(float(cast_v) - 0.70) <= 0.005:
                scene.mmt_cast_shadow_strength = 1.0
        except Exception:
            pass


def _scene_sss(scene):
    """T5: the warm band amount, clamped and safe against NaN / missing data."""
    value = getattr(scene, "mmt_shadow_sss", None)
    if value is None:
        return SHADOW_SSS_DEFAULT
    try:
        value = float(value)
    except (TypeError, ValueError):
        return SHADOW_SSS_DEFAULT
    if not math.isfinite(value):
        return SHADOW_SSS_DEFAULT
    return max(0.0, min(1.0, value))


def mid_colour(dark, lit, sss):
    """T5: the terminator band colour, the user facing T5 formula.

    sss = 0 is the 4.1.5 linear midpoint bit for bit; above that the HSV
    saturation is lifted and the hue rotated towards warm crimson, exactly the
    maths ``shadow_sss_chain()`` runs inside the node tree.
    """
    try:
        sss = float(sss)
    except (TypeError, ValueError):
        sss = 0.0
    if not math.isfinite(sss):
        sss = 0.0
    sss = max(0.0, min(1.0, sss))
    middle = ((dark[0] + lit[0]) * 0.5,
              (dark[1] + lit[1]) * 0.5,
              (dark[2] + lit[2]) * 0.5)
    if sss <= 0.0:
        return middle + (1.0,)
    hue, sat, value = colorsys.rgb_to_hsv(*middle)
    sat = min(1.0, sat * (1.0 + SHADOW_SSS_SATURATION * sss))
    hue = (hue + SHADOW_SSS_HUE_SHIFT * sss) % 1.0
    red, green, blue = colorsys.hsv_to_rgb(hue, sat, value)
    return (red, green, blue, 1.0)


def _scene_mid(scene):
    """the band colour is derived, never picked: half way between the shadow and
    the lit colour, lifted towards warm skin by Shadow SSS (0 = the 4.1.5 flat
    midpoint)."""
    dark = _scene_tint(scene) if scene is not None else SHADOW_DEFAULT_TINT
    lit = _scene_lit(scene) if scene is not None else SHADOW_DEFAULT_LIT
    return mid_colour(dark, lit, _scene_sss(scene))


def _write_sss(scene):
    """push the scene SSS amount onto both group interfaces and every material
    group node, so a material created earlier follows the slider too."""
    value = _scene_sss(scene)
    for material in bpy.data.materials:
        tree = getattr(material, "node_tree", None)
        if tree is None:
            continue
        for node in tree.nodes:
            if node.bl_idname != "ShaderNodeGroup" or node.node_tree is None:
                continue
            socket = node.inputs.get(SHADOW_SSS)
            if socket is not None:
                try:
                    socket.default_value = value
                except Exception:
                    pass
    for group in bpy.data.node_groups:
        for socket in mmt_compat.group_sockets(group, "INPUT"):
            if socket.name != SHADOW_SSS or not hasattr(socket, "default_value"):
                continue
            try:
                socket.default_value = value
            except Exception:
                pass
    return value


def shadow_sss_changed(scene, context=None):
    _write_sss(scene)
    push_glow_tint(scene)
    _sync_cycles_group(scene)
    if context is not None and getattr(context, "view_layer", None) is not None:
        context.view_layer.update()


def _gradient_ready(group):
    """both band mixes must exist, otherwise the group predates the three-band look."""
    return (_shadow_labelled(group, SHADOW_BAND_ONE) is not None
            and _shadow_labelled(group, SHADOW_BAND_TWO) is not None
            and _shadow_labelled(group, SHADOW_STEP_HIGH) is not None)


def _scene_lit(scene):
    """the colour the lit half of the terminator is multiplied by (white = untouched)."""
    colour = getattr(scene, "mmt_shadow_lit", None)
    if colour is None or len(colour) < 3:
        return SHADOW_DEFAULT_LIT
    return (colour[0], colour[1], colour[2], 1.0)


def shadow_color_changed(scene, context=None):
    _write_shadow_tints(scene)
    push_glow_tint(scene)
    _sync_cycles_group(scene)


def _tint_nodes():
    """Cached (skin_mix, band_one, band_two, middle, depth) nodes; a label walk is far too slow per tick."""
    key = tuple((group.name, group.as_pointer(), len(group.nodes),
                 group.nodes[0].as_pointer() if len(group.nodes) else 0)
                for group in bpy.data.node_groups
                if getattr(group, "bl_idname", "") == "ShaderNodeTree")
    cache = _TINT_NODES
    if cache["key"] == key:
        return cache["items"]
    items = []
    for group in bpy.data.node_groups:
        if getattr(group, "bl_idname", "") != "ShaderNodeTree":
            continue
        skin_mix = _shadow_labelled(group, SHADOW_SKIN_MIX)
        one = _shadow_labelled(group, SHADOW_BAND_ONE)
        two = _shadow_labelled(group, SHADOW_BAND_TWO)
        middle = _shadow_labelled(group, SHADOW_MID)
        depth = _shadow_labelled(group, "Shadow Energy Depth")
        if any(node is not None for node in (skin_mix, one, two, middle, depth)):
            items.append((skin_mix, one, two, middle, depth))
    cache["key"] = key
    cache["items"] = items
    return items


def _write_shadow_tints(scene, full=True):
    """Repaint the shadow band colours only.

    ``full=False`` (the every-frame light tick) writes just the two sockets that
    carry the fade, because every group socket write costs about 1 ms in a scene
    with a hundred MikuMikuToon materials.
    """
    tint = _scene_tint(scene)
    skin = _skin_tint(tint)
    lit = _scene_lit(scene)
    mid = _scene_mid(scene)

    for skin_mix, one, two, middle, depth in _tint_nodes():
        try:
            if not full:
                if one is not None:
                    colours = _color_inputs(one)
                    if len(colours) > 1:
                        colours[0].default_value = tint
                if skin_mix is not None:
                    colours = _color_inputs(skin_mix)
                    if len(colours) > 0:
                        colours[0].default_value = tint
                continue
            if skin_mix is not None:
                colours = _color_inputs(skin_mix)
                if len(colours) > 1:
                    colours[0].default_value = tint
                    colours[1].default_value = skin
            if one is not None:
                colours = _color_inputs(one)
                if len(colours) > 1:
                    colours[0].default_value = tint
                    colours[1].default_value = mid
            if two is not None:
                colours = _color_inputs(two)
                if len(colours) > 1:
                    colours[1].default_value = lit
            if middle is not None:
                colours = _color_inputs(middle)
                if len(colours) > 1:
                    colours[0].default_value = tint
                    colours[1].default_value = lit
            if depth is not None:
                colours = _color_inputs(depth)
                if len(colours) > 0 and not colours[0].is_linked:
                    colours[0].default_value = lit
        except ReferenceError:
            _TINT_NODES["key"] = None


def _scene_threshold(scene):
    value = getattr(scene, "mmt_shadow_threshold", None)
    if value is None:
        return SHADOW_THRESHOLD
    return max(0.0, min(1.0, float(value)))


def _scene_softness(scene):
    value = getattr(scene, "mmt_shadow_softness", None)
    if value is None:
        return SHADOW_SOFTNESS
    return max(0.0, min(float(value), 1.0))


def _write_step(scene, group):
    half = max(0.0005, _scene_softness(scene) * _effective_softness_scale(scene))
    band_gap = _effective_band_gap(scene)
    value = _scene_threshold(scene)
    done = False
    for label, offset in ((SHADOW_STEP, 0.0),
                          (SHADOW_STEP_HIGH, band_gap),
                          ("Shadow Toon Multi L2 Step", 0.0),
                          ("Shadow Toon Multi L3 Step", 0.0),
                          ("Cycles Multi L2 Step", 0.0),
                          ("Cycles Multi L3 Step", 0.0)):
        node = _shadow_labelled(group, label)
        if node is None or node.bl_idname != "ShaderNodeMapRange":
            continue
        node.inputs[1].default_value = value + offset - half
        node.inputs[2].default_value = value + offset + half
        done = True
    for gap_label in ("Band Low Gap", "Band High Gap"):
        node = _shadow_labelled(group, gap_label)
        if node is not None and node.bl_idname == "ShaderNodeMath" and len(node.inputs) > 1:
            node.inputs[1].default_value = band_gap
            done = True
    sdf_shift = value - SHADOW_SDF_BASE
    for shift_label in (FACE_SDF_PREFIX + " Threshold Shift",
                        "Shadow Toon Multi L2 SDF Shift",
                        "Shadow Toon Multi L3 SDF Shift",
                        "Cycles Multi L2 SDF Shift",
                        "Cycles Multi L3 SDF Shift"):
        node = _shadow_labelled(group, shift_label)
        if node is not None and node.bl_idname == "ShaderNodeMath" and len(node.inputs) > 1:
            if not node.inputs[1].is_linked:
                node.inputs[1].default_value = sdf_shift
                done = True
    # Sync modular MMT_Sub_FaceSDF & MMT_Sub_MultiLight instance sockets
    sub_trees = [group]
    if group.name == SHADING_GROUP:
        toon_sub = bpy.data.node_groups.get(SUB_TOON_SHADOW)
        if toon_sub is not None:
            sub_trees.append(toon_sub)
    for st in sub_trees:
        for node in st.nodes:
            if node.bl_idname != "ShaderNodeGroup" or node.node_tree is None:
                continue
            tname = node.node_tree.name
            if tname == SUB_FACE_SDF:
                if "Threshold Shift" in node.inputs and not node.inputs["Threshold Shift"].is_linked:
                    node.inputs["Threshold Shift"].default_value = sdf_shift
                    done = True
            elif tname == SUB_MULTI_LIGHT:
                for sname, sval in (("Threshold Low", value - half),
                                    ("Threshold High", value + half),
                                    ("SDF Shift", sdf_shift)):
                    if sname in node.inputs and not node.inputs[sname].is_linked:
                        node.inputs[sname].default_value = sval
                        done = True
    return done


def shadow_threshold_changed(scene, context=None):
    for group in bpy.data.node_groups:
        if getattr(group, "bl_idname", "") != "ShaderNodeTree":
            continue
        _write_step(scene, group)
        _sync_sdf_edge(group, scene)
    if scene is not None:
        # T9: under Cycles the ramp lives in the toon group's Band Low/High
        # ports, so the same knob must push them too; otherwise the slider is
        # dead on the Cycles side and the two engines' bands drift apart.
        _sync_cycles_group(scene)


def shadow_softness_changed(scene, context=None):
    shadow_threshold_changed(scene, context)


def shadow_face_changed(scene, context=None):
    apply_face_mask(scene)
    if context is not None and getattr(context, "view_layer", None) is not None:
        context.view_layer.update()


def _set_shadow_maps(scene, enable):
    """Enable high-definition EEVEE shadow maps when real 3D Cast Self-Shadow is active.

    The toon surface itself outputs pure Emission so EEVEE shadow maps never
    produce raw polygon acne on faces; they only feed our razor-crisp, non-FaceSDF
    Cast Shadow Probe (hat brims onto hair, chin onto neck, arms onto sleeves).
    """
    eevee = getattr(scene, "eevee", None)
    if eevee is None or not hasattr(eevee, "use_shadows"):
        return False
    cast_wanted = (
        bool(enable)
        and bool(getattr(scene, "mmt_cast_shadow", True))
        and float(getattr(scene, "mmt_cast_shadow_strength", 1.0)) > 0.001
        and getattr(scene, "mmt_style_preset", STYLE_GENSHIN) != STYLE_ENDFIELD
    )
    eevee.use_shadows = True if cast_wanted else (not bool(enable))
    if cast_wanted:
        try:
            if hasattr(eevee, "shadow_resolution_scale"):
                eevee.shadow_resolution_scale = 1.0
            if hasattr(eevee, "shadow_ray_count") and int(eevee.shadow_ray_count) < 2:
                eevee.shadow_ray_count = 2
            if hasattr(eevee, "shadow_step_count") and int(eevee.shadow_step_count) < 10:
                eevee.shadow_step_count = 10
            if hasattr(eevee, "use_shadow_jitter_viewport"):
                eevee.use_shadow_jitter_viewport = False
        except Exception:
            pass
        try:
            for obj in _scene_lights(scene):
                ld = getattr(obj, "data", None)
                if ld is None:
                    continue
                if hasattr(ld, "shadow_maximum_resolution"):
                    if float(ld.shadow_maximum_resolution) > 0.0005:
                        ld.shadow_maximum_resolution = 0.0005
                if hasattr(ld, "shadow_filter_radius"):
                    if float(ld.shadow_filter_radius) > 1.0:
                        ld.shadow_filter_radius = 1.0
        except Exception:
            pass
    return True


def _sync_cycles_group(scene):
    """keep the Cycles toon band in step with the shadow colours and threshold"""
    try:
        from . import mmt_cycles
        if mmt_cycles.uses_cycles(scene):
            mmt_cycles.sync_scene(scene)
    except Exception as error:
        print("[MikuMikuToon] cycles toon sync skipped: %s" % (error,))


def _cycles_toon_here(scene):
    """T9: True when the Cycles toon group is the thing on screen."""
    try:
        from . import mmt_cycles
    except Exception:
        return False
    engine = str(getattr(getattr(scene, "render", None), "engine", ""))
    return (engine.startswith("CYCLES")
            and bool(getattr(scene, "mmt_cycles_toon", False))
            and mmt_cycles.uses_cycles(scene))


def _shadow_trees():
    """every node tree that can carry a toon shadow chain.

    The chain lives in the toon *group* under Cycles and directly in the
    *material* tree under EEVEE, so both have to be visited or an old EEVEE
    material would keep the 4.3.1 threshold for ever.
    """
    seen = set()
    trees = []
    for group in list(bpy.data.node_groups) + [getattr(material, "node_tree", None)
                                               for material in bpy.data.materials]:
        if group is None or getattr(group, "bl_idname", "") != "ShaderNodeTree":
            continue
        pointer = group.as_pointer()
        if pointer in seen:
            continue
        seen.add(pointer)
        trees.append(group)
    return trees


def _sync_sdf_edge(group, scene=None):
    """Keep Face SDF transition crisp at default body softness, softening smoothly only above it."""
    soft = _scene_softness(scene) if scene is not None else 0.0
    sdf_extra = max(0.0, soft - SHADOW_SOFTNESS)
    half = FACE_SDF_HALF + sdf_extra * FACE_SDF_SOFTNESS_SCALE
    sss_low = half * 0.25
    sss_high = half * 3.0
    for lbl, val in ((FACE_SDF_PREFIX + " Low", half),
                     (FACE_SDF_PREFIX + " High", half),
                     (FACE_SDF_PREFIX + " SSS Low", sss_low),
                     (FACE_SDF_PREFIX + " SSS High", sss_high),
                     ("Shadow Toon Multi L2 SDF Low", half),
                     ("Shadow Toon Multi L2 SDF High", half),
                     ("Shadow Toon Multi L3 SDF Low", half),
                     ("Shadow Toon Multi L3 SDF High", half),
                     ("Cycles Multi L2 SDF Low", half),
                     ("Cycles Multi L2 SDF High", half),
                     ("Cycles Multi L3 SDF Low", half),
                     ("Cycles Multi L3 SDF High", half),
                     ("Face SDF Elev Over", 0.78),
                     ("Face SDF Elev Bias", 0.65),
                     ("Shadow Toon Multi L2 SDF ZOver", 0.78),
                     ("Shadow Toon Multi L2 SDF ZBias", 0.65),
                     ("Shadow Toon Multi L3 SDF ZOver", 0.78),
                     ("Shadow Toon Multi L3 SDF ZBias", 0.65),
                     ("Cycles Multi L2 SDF ZOver", 0.78),
                     ("Cycles Multi L2 SDF ZBias", 0.65),
                     ("Cycles Multi L3 SDF ZOver", 0.78),
                     ("Cycles Multi L3 SDF ZBias", 0.65)):
        node = _shadow_labelled(group, lbl)
        if node is not None and len(node.inputs) > 1 and not node.inputs[1].is_linked:
            try:
                node.inputs[1].default_value = float(val)
            except Exception:
                pass
    # Sync modular MMT_Sub_FaceSDF & MMT_Sub_MultiLight instance sockets
    sub_trees = [group]
    if group.name == SHADING_GROUP:
        toon_sub = bpy.data.node_groups.get(SUB_TOON_SHADOW)
        if toon_sub is not None:
            sub_trees.append(toon_sub)
    for st in sub_trees:
        for node in st.nodes:
            if node.bl_idname != "ShaderNodeGroup" or node.node_tree is None:
                continue
            tname = node.node_tree.name
            if tname == SUB_FACE_SDF:
                for sname, sval in (("Edge Half", half),
                                    ("SSS Low", sss_low),
                                    ("SSS High", sss_high)):
                    if sname in node.inputs and not node.inputs[sname].is_linked:
                        node.inputs[sname].default_value = float(sval)
            elif tname == SUB_MULTI_LIGHT:
                if "SDF Half" in node.inputs and not node.inputs["SDF Half"].is_linked:
                    node.inputs["SDF Half"].default_value = float(half)


def shadow_refresh(scene, context=None):
    _migrate_defaults(scene)
    """Rebuild (or strip) the shadow chain so old ramp chains cannot survive a file load."""
    if scene is None:
        return False
    enable = bool(getattr(scene, "mmt_shadow_toon", False))
    if _cycles_toon_here(scene):
        # T9: under Cycles the band chain lives in the toon group, so a switch
        # only has to push the port, never touch the EEVEE chains.
        _write_light(scene)
        _sync_cycles_group(scene)
        return False
    if enable and not str(scene.render.engine).startswith("BLENDER_EEVEE"):
        return False
    _set_shadow_maps(scene, enable)
    changed = False
    main_group = bpy.data.node_groups.get(SHADING_GROUP)
    if main_group is not None and len(main_group.nodes) and not is_modular_group(main_group):
        changed = upgrade_modular_group(main_group, scene) or changed
    for group in _shadow_trees():
        if _shadow_main(group) is None:
            continue
        if enable:
            _ensure_live_rim(group)
            step = _shadow_labelled(group, SHADOW_STEP)
            need_live = (_live_attr_supported()
                         and (_shadow_labelled(group, LIVE_SHADOW_MARKER) is None
                              or _shadow_labelled(group, LIVE_MULTI_MARKER) is None
                              or _shadow_labelled(group, LIVE_SHADOW_PARAMS_MARKER) is None
                              or _shadow_labelled(group, LIVE_SHADOW_COL_MARKER) is None))
            legacy = (_shadow_labelled(group, SHADOW_LEGACY[0]) is not None
                      or step is None
                      or step.bl_idname != "ShaderNodeMapRange"
                      or _shadow_labelled(group, SHADOW_DOT) is None
                      or _shadow_labelled(group, SHADOW_LIGHT_UNIT) is None
                      or not _gradient_ready(group))
            if (legacy or need_live or _shadow_labelled(group, SHADOW_MULTIPLY) is None
                    or _shadow_labelled(group, SHADOW_SKIN_MIX) is None
                    or _shadow_labelled(group, "Fill Add") is not None
                    or _shadow_labelled(group, FACE_SDF_PREFIX + " Mask") is None
                    or _shadow_labelled(group, FACE_SDF_PREFIX + " Smooth Step") is None
                    or not _face_sdf_formula_ready(group)):
                # 4.3.2: never leave a group stripped.  Drop, then rebuild, but
                # if the rebuild raises or returns nothing, say so loudly instead
                # of silently shipping a material with no shadow at all -- that
                # failure used to be invisible until the next file load.
                dropped = False
                built = None
                try:
                    dropped = drop_shadow_chain(group)
                    built = build_shadow_chain(group, tint=_scene_tint(scene))
                except Exception:
                    import traceback
                    traceback.print_exc()
                    built = None
                if not built:
                    print("[mmt] shadow chain rebuild failed on %r; ports kept"
                          % getattr(group, "name", "?"))
                changed = bool(built) or bool(dropped) or changed
            if is_modular_group(group):
                if group.nodes.get(MODULAR_SHADOW_NODE) is not None:
                    sub_toon_shadow_group(scene=scene)
                _ensure_modular_studio_stage(group)
            _write_step(scene, group)
            _sync_sdf_edge(group, scene)
        else:
            if is_modular_group(group):
                _ensure_modular_studio_stage(group)
            changed = drop_shadow_chain(group) or changed
    _write_sss(scene)
    _write_light(scene)
    apply_face_mask(scene)
    push_glow_tint(scene)
    _sync_cycles_group(scene)
    return changed


@getattr(bpy.app.handlers, "persistent", lambda function: function)
def shadow_load_post(*args):
    _invalidate_light()
    try:
        scene = bpy.context.scene
    except Exception:
        return
    shadow_refresh(scene)


def shadow_toon_changed(scene, context=None):
    _migrate_defaults(scene)
    enable = bool(getattr(scene, "mmt_shadow_toon", False))
    if _cycles_toon_here(scene):
        # T9: the Cycles switch is a port, not a chain rebuild.
        _sync_cycles_group(scene)
        _write_light(scene)
        if context is not None and getattr(context, "view_layer", None) is not None:
            context.view_layer.update()
        return
    if enable and not str(scene.render.engine).startswith("BLENDER_EEVEE"):
        scene.mmt_shadow_toon = False
        return
    _set_shadow_maps(scene, enable)
    for group in _shadow_trees():
        if _shadow_main(group) is None:
            continue
        if enable:
            _ensure_live_rim(group)
            step = _shadow_labelled(group, SHADOW_STEP)
            need_live = (_live_attr_supported()
                         and (_shadow_labelled(group, LIVE_SHADOW_MARKER) is None
                              or _shadow_labelled(group, LIVE_MULTI_MARKER) is None
                              or _shadow_labelled(group, LIVE_SHADOW_PARAMS_MARKER) is None
                              or _shadow_labelled(group, LIVE_SHADOW_COL_MARKER) is None))
            stale = (step is not None and step.bl_idname != "ShaderNodeMapRange") \
                or _shadow_labelled(group, SHADOW_DOT) is None \
                or _shadow_labelled(group, SHADOW_LIGHT_UNIT) is None \
                or not _gradient_ready(group) \
                or need_live
            if stale:
                drop_shadow_chain(group)
            if (stale or not _shadow_labelled(group, SHADOW_MULTIPLY)
                    or _shadow_labelled(group, SHADOW_SKIN_MIX) is None
                    or _shadow_labelled(group, "Fill Add") is not None
                    or _shadow_labelled(group, FACE_SDF_PREFIX + " Mask") is None
                    or _shadow_labelled(group, FACE_SDF_PREFIX + " Smooth Step") is None
                    or not _face_sdf_formula_ready(group)):
                if (_shadow_labelled(group, SHADOW_SKIN_MIX) is None
                        or _shadow_labelled(group, "Fill Add") is not None
                        or _shadow_labelled(group, FACE_SDF_PREFIX + " Mask") is None
                        or _shadow_labelled(group, FACE_SDF_PREFIX + " Smooth Step") is None
                        or not _face_sdf_formula_ready(group)):
                    # drop legacy fill or pre-SDF nodes once before rebuilding
                    drop_shadow_chain(group)
                build_shadow_chain(group, tint=_scene_tint(scene))
            if is_modular_group(group):
                if group.nodes.get(MODULAR_SHADOW_NODE) is not None:
                    sub_toon_shadow_group(scene=scene)
                _ensure_modular_studio_stage(group)
        else:
            if is_modular_group(group):
                _ensure_modular_studio_stage(group)
            drop_shadow_chain(group)
    _write_sss(scene)
    _write_light(scene)
    apply_face_mask(scene)
    push_glow_tint(scene)
    if context is not None and getattr(context, "view_layer", None) is not None:
        context.view_layer.update()


_STYLE_APPLYING = {"active": False}


def _backup_cel_params(scene):
    import json
    if "_mmt_cel_backup" in scene:
        return
    vs = getattr(scene, "view_settings", None)
    scol = getattr(scene, "mmt_shadow_color", SHADOW_DEFAULT_TINT)
    data = {
        "mmt_shadow_threshold": float(getattr(scene, "mmt_shadow_threshold", SHADOW_THRESHOLD)),
        "mmt_shadow_softness": float(getattr(scene, "mmt_shadow_softness", SHADOW_SOFTNESS)),
        "mmt_shadow_color": [float(c) for c in scol],
        "mmt_shadow_sss": float(getattr(scene, "mmt_shadow_sss", SHADOW_SSS_DEFAULT)),
        "mmt_edge_scale": float(getattr(scene, "mmt_edge_scale", 0.08)),
        "mmt_contrast": float(getattr(scene, "mmt_contrast", 0.24)),
        "mmt_edge_use_color": bool(getattr(scene, "mmt_edge_use_color", False)),
        "view_transform": str(getattr(vs, "view_transform", "Standard")) if vs is not None else "Standard",
        "look": str(getattr(vs, "look", "None")) if vs is not None else "None",
    }
    try:
        from . import mmt_glow
        present, _api, glow_node = mmt_glow.glow_state(scene)
        if present and glow_node is not None:
            gs = {}
            for sname in ("Strength", "Threshold", "Size", "Aura", "Gain", "Tint"):
                sock = glow_node.inputs.get(sname)
                if sock is not None:
                    val = sock.default_value
                    gs[sname] = [float(c) for c in val] if sname == "Tint" else float(val)
            data["glow_sockets"] = gs
    except Exception:
        pass
    scene["_mmt_cel_backup"] = json.dumps(data)


def _restore_cel_params(scene):
    import json
    raw = scene.get("_mmt_cel_backup")
    if raw:
        try:
            data = json.loads(raw)
        except Exception:
            data = {}
    else:
        data = {}
    defaults = {
        "mmt_shadow_threshold": SHADOW_THRESHOLD,
        "mmt_shadow_softness": SHADOW_SOFTNESS,
        "mmt_shadow_color": SHADOW_DEFAULT_TINT,
        "mmt_shadow_sss": SHADOW_SSS_DEFAULT,
        "mmt_edge_scale": 0.08,
        "mmt_contrast": 0.24,
        "mmt_edge_use_color": False,
    }
    for key, fallback in defaults.items():
        if hasattr(scene, key):
            val = data.get(key, fallback)
            try:
                if key == "mmt_shadow_color":
                    vals = list(val)
                    if len(vals) == 3:
                        vals.append(1.0)
                    setattr(scene, key, tuple(vals[:4]))
                else:
                    setattr(scene, key, val)
            except Exception:
                pass
    vt = data.get("view_transform", "Standard")
    lk = data.get("look", "None")
    mmt_compat.set_view_transform(scene, (vt, "Standard"), look=lk)
    try:
        from . import mmt_glow
        present, _api, glow_node = mmt_glow.glow_state(scene)
        if present:
            gs = data.get("glow_sockets")
            if gs and glow_node is not None:
                for sname, val in gs.items():
                    sock = glow_node.inputs.get(sname)
                    if sock is not None:
                        try:
                            sock.default_value = tuple(float(c) for c in val) if sname == "Tint" else float(val)
                        except Exception:
                            pass
            else:
                mmt_glow.apply_look(scene, "Genshin Glow", add_if_missing=False, tame=False)
    except Exception:
        pass
    if "_mmt_cel_backup" in scene:
        try:
            del scene["_mmt_cel_backup"]
        except Exception:
            pass


def apply_style_preset(scene, style=None, context=None):
    """切换卡通风格预设：默认经典卡渲（原神风格）或终末地 1:1。"""
    if scene is None or _STYLE_APPLYING["active"]:
        return None
    _STYLE_APPLYING["active"] = True
    try:
        target = style or getattr(scene, "mmt_style_preset", STYLE_GENSHIN)
        if target == STYLE_ENDFIELD:
            return None
        _restore_cel_params(scene)

        for group in _shadow_trees():
            if is_modular_group(group):
                if group.nodes.get(MODULAR_SHADOW_NODE) is not None:
                    sub_toon_shadow_group(scene=scene)
                _ensure_modular_studio_stage(group)
            _write_step(scene, group)
            _sync_sdf_edge(group, scene)
        _write_sss(scene)
        shadow_color_changed(scene)
        _write_light(scene, force_head=True)
        apply_face_mask(scene)
        _sync_cycles_group(scene)
        if context is not None and getattr(context, "view_layer", None) is not None:
            context.view_layer.update()
    finally:
        _STYLE_APPLYING["active"] = False
    return None


def studio_param_changed(scene, context=None):
    """柔光 AO / 轻 PBR 强度滑杆回调：只刷新实时 uniform，不重建节点。"""
    if scene is None:
        return None
    _write_light(scene)
    _sync_cycles_group(scene)
    return None


def adv_param_changed(scene, context=None):
    """头发天使环高光 / 多层通透阴影实时回调：只刷新 GPU uniform，零着色器重编译。"""
    if scene is None:
        return None
    _write_light(scene)
    return None


def cast_shadow_changed(scene, context=None):
    """真实几何自投影开关/强度实时回调：同步 EEVEE 阴影贴图状态与 GPU uniform。"""
    if scene is None:
        return None
    if bool(getattr(scene, "mmt_shadow_toon", False)):
        _set_shadow_maps(scene, True)
    _write_light(scene)
    return None
