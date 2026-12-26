import bpy

from . import mmt_compat
from . import mmt_layout
from . import mmt_shading

try:
    import numpy as _np
except ImportError:  # numpy ships with Blender, but never depend on it
    _np = None

TAG = "[MikuMikuToon]"


GROUP_NAME = "MikuMikuToon_Cycles_Toon"


GROUP_INPUTS = (
    ("Base Color", "NodeSocketColor", (1.0, 1.0, 1.0, 1.0)),
    ("Hue", "NodeSocketColor", (1.0, 0.97, 0.93, 1.0)),
    ("Brightness", "NodeSocketFloat", 1.0),
    ("Specular Color", "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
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
    # appended, never inserted: interface identifiers are handed out in creation
    # order, so a socket added in the middle renumbers the ones after it.
    ("Rim Light Mask", "NodeSocketFloat", 0.5),
)

GROUP_OUTPUTS = (("Shading", "NodeSocketShader"), ("Color", "NodeSocketColor"))


def log(*parts):
    print(TAG, " ".join(str(part) for part in parts))


def _socket(group, name, kind="INPUT"):
    for item in group.interface.items_tree:
        direction = getattr(item, "in_out", None) or getattr(item, "item_type", None)
        if direction != kind:
            continue
        if item.name == name:
            return item
    return None


def _ensure(group, name, socket_type, kind="INPUT", default=None):
    item = _socket(group, name, kind)
    if item is None:
        item = group.interface.new_socket(name=name, in_out=kind, socket_type=socket_type)
    if default is not None:
        try:
            item.default_value = default
        except Exception:
            pass
    return item



CYCLES_INPUTS = (
    ("Shadow Color", "NodeSocketColor", mmt_shading.SHADOW_DEFAULT_TINT),
    ("Lit Color", "NodeSocketColor", (1.0, 1.0, 1.0, 1.0)),
    ("Light Position", "NodeSocketVector", (0.0, 300.0, -400.0)),
    ("Band Low", "NodeSocketFloat", 0.40),
    ("Band High", "NodeSocketFloat", 0.50),
    ("Toon Size", "NodeSocketFloat", 0.5),
    ("Light Mix", "NodeSocketFloat", 0.0),
    # T9: the flat/shadow switch is a port now.  It sits *before* Shadow SSS
    # (T5 pins that one to the last slot) and ships enabled, so a 4.1.5 scene
    # keeps its toon shadow on load.
    ("Shadow Enable", "NodeSocketFloat", 1.0),
    # T5: appended last, so every identifier handed out before it keeps
    # its slot in an old .blend.
    (mmt_shading.SHADOW_SSS, "NodeSocketFloat", mmt_shading.SHADOW_SSS_DEFAULT),
    # Face SDF: the identical four ports the EEVEE group carries, appended last
    # for the same identifier reason (defaults live in mmt_shading).
) + mmt_shading.FACE_SDF_DEFAULTS + (
    (mmt_shading.SHADOW_WARMTH_SOCKET, "NodeSocketFloat", 0.0),
    (mmt_shading.SURFACE_PBR_SOCKET, "NodeSocketFloat", 0.0),
    (mmt_shading.SHADOW_MASK_SOCKET, "NodeSocketFloat", 1.0),
)



def _clamped(group, label):
    """True when the scene node carrying *label* clamps its output."""
    for node in group.nodes:
        if node.label == label and getattr(node, "use_clamp", False):
            return True
    return False


def build_group():
    stale = bpy.data.node_groups.get(GROUP_NAME)
    if stale is not None:
        outline = next((node for node in stale.nodes if node.label == "Outline"), None)
        if outline is not None:
            source = outline.inputs["Color1"].links[0].from_socket if outline.inputs["Color1"].links else None
            flat = next((node for node in stale.nodes if node.label == "Flat"), None)
            if source is not None and flat is not None:
                for link in list(flat.inputs["Color"].links):
                    stale.links.remove(link)
                stale.links.new(source, flat.inputs["Color"])
            stale.nodes.remove(outline)

    group = bpy.data.node_groups.get(GROUP_NAME)
    if (group is not None and _socket(group, "Shading", "OUTPUT") is not None
            and _socket(group, "Light Mix") is not None
            and any(node.label == "Square" for node in group.nodes)
            and any(node.label == "Toon Flat" for node in group.nodes)
            and not any(node.bl_idname == "ShaderNodeBsdfToon" for node in group.nodes)
            and any(node.bl_idname == "ShaderNodeBump" for node in group.nodes)
            and any(node.label == "Outline Edge" for node in group.nodes)
            and not any(node.bl_idname == "ShaderNodeLayerWeight" for node in group.nodes)
        and not any(node.bl_idname == "ShaderNodeAmbientOcclusion" for node in group.nodes)
        and any(node.label == "Light Wrap" for node in group.nodes)
        and group.nodes.get("Add Specular") is not None
        and group.nodes.get("Add Detail Normal") is not None
    and group.nodes.get("Exposure Match") is not None
        and any(node.label == "Rim Light Gate" for node in group.nodes)
        and any(node.label == "Outline Mix" for node in group.nodes)
        and all(_socket(group, name) is not None for name, _kind, _default in GROUP_INPUTS)
        and all(_socket(group, name) is not None for name, _kind, _default in CYCLES_INPUTS)
        and _shadow_ready(group)
        and _cycles_v10_ready(group)):
        return group
    if group is not None and _migrate(group):
        # T9: an old group only gains the new ports (its nodes stay untouched),
        # so nothing the user tuned is lost and no orphan is created.
        sync_scene(bpy.context.scene, group)
        mmt_layout.arrange(group)
        return group
    if group is None:
        group = bpy.data.node_groups.new(GROUP_NAME, "ShaderNodeTree")
    else:
        group.nodes.clear()

    # a rebuild must not throw away the knobs the user tuned; remember the values
    # that live on the group interface first, and put them back at the end.  This
    # has to run before the _ensure() calls below: _ensure() writes the shipped
    # default over an existing socket, so a snapshot taken afterwards would only
    # ever see defaults (the old code did that, and lost every tuned value).
    keep = {}
    for item in group.interface.items_tree:
        if getattr(item, "in_out", None) != "INPUT":
            continue
        try:
            value = item.default_value
            keep[item.name] = tuple(value) if hasattr(value, "__len__") else float(value)
        except Exception:
            continue

    for name, socket_type, default in GROUP_INPUTS:
        _ensure(group, name, socket_type, "INPUT", default)
    for name, socket_type, default in CYCLES_INPUTS:
        _ensure(group, name, socket_type, "INPUT", default)
    for name, socket_type in GROUP_OUTPUTS:
        _ensure(group, name, socket_type, "OUTPUT")

    nodes, links = group.nodes, group.links
    source = nodes.new("NodeGroupInput")
    source.location = (-1600.0, 0.0)
    sink = nodes.new("NodeGroupOutput")
    sink.location = (1200.0, 0.0)

    def math(operation, label, location):
        node = nodes.new("ShaderNodeMath")
        node.operation = operation
        node.label = label
        node.location = location
        return node

    def mix(blend, label, location):
        node = nodes.new("ShaderNodeMixRGB")
        node.blend_type = blend
        node.label = label
        node.location = location
        return node

    # --- two-tone band from N.L, the same signal the EEVEE shadow uses ---
    geo = nodes.new("ShaderNodeNewGeometry")
    geo.label = "World"
    geo.location = (-1860.0, -420.0)

    to_light = nodes.new("ShaderNodeVectorMath")
    to_light.operation = "SUBTRACT"
    to_light.label = "Light Vector"
    to_light.location = (-1680.0, -420.0)
    light_src = mmt_shading._live_or_port(
        group, source.outputs["Light Position"],
        mmt_shading.LIVE_LIGHT_ATTR, "Cycles Live Light", (-2160.0, -420.0))
    links.new(light_src, to_light.inputs[0])
    links.new(geo.outputs["Position"], to_light.inputs[1])

    unit = nodes.new("ShaderNodeVectorMath")
    unit.operation = "NORMALIZE"
    unit.label = "Light Unit"
    unit.location = (-1500.0, -420.0)
    links.new(to_light.outputs[0], unit.inputs[0])

    dot = nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.label = "Light Dot"
    dot.location = (-1320.0, -420.0)
    links.new(unit.outputs[0], dot.inputs[0])
    links.new(geo.outputs["Normal"], dot.inputs[1])

    band = nodes.new("ShaderNodeMapRange")
    band.label = "Band"
    band.location = (-1140.0, -420.0)
    band.data_type = "FLOAT"
    band.interpolation_type = "SMOOTHSTEP"
    band.clamp = True
    # the EEVEE chain compares a wrapped N.L (0..1) with the threshold, so the
    # raw -1..1 dot has to be wrapped the same way or the terminator sits 30
    # degrees too early.
    wrap = nodes.new("ShaderNodeMath")
    wrap.operation = "MULTIPLY_ADD"
    wrap.label = "Light Wrap"
    wrap.location = (-1230.0, -420.0)
    links.new(dot.outputs["Value"], wrap.inputs[0])
    wrap.inputs[1].default_value = 0.5
    wrap.inputs[2].default_value = 0.5
    # Face SDF: node for node the chain the EEVEE shadow builds, off the same
    # four ports and the same 0.10 half width.  Use Face SDF 0.0 (the shipped
    # default) makes the MIX an exact identity, so the N.L wrap is untouched.
    lit_signal = wrap.outputs[0]
    try:
        lit_signal = mmt_shading.face_sdf_signal(
            group, source, lit_signal, (-1140.0, -760.0))
    except Exception as error:
        lit_signal = wrap.outputs[0]
        log("the Face SDF chain was skipped: %s" % error)
    links.new(lit_signal, band.inputs[0])
    links.new(source.outputs["Band Low"], band.inputs[1])
    links.new(source.outputs["Band High"], band.inputs[2])
    band.inputs[3].default_value = 1.0
    band.inputs[4].default_value = 0.0

    # T5: the second boundary is the EEVEE Shadow Toon Step High, i.e. the
    # same threshold shifted up by SHADOW_BAND_GAP; both read the synced
    # Band ports so the two engines cannot drift apart.
    gap_low = math("ADD", "Band Low Gap", (-1140.0, -580.0))
    links.new(source.outputs["Band Low"], gap_low.inputs[0])
    gap_low.inputs[1].default_value = mmt_shading.SHADOW_BAND_GAP
    gap_high = math("ADD", "Band High Gap", (-960.0, -580.0))
    links.new(source.outputs["Band High"], gap_high.inputs[0])
    gap_high.inputs[1].default_value = mmt_shading.SHADOW_BAND_GAP

    band_high = nodes.new("ShaderNodeMapRange")
    band_high.label = "Band High"
    band_high.location = (-800.0, -580.0)
    band_high.data_type = "FLOAT"
    band_high.interpolation_type = "SMOOTHSTEP"
    band_high.clamp = True
    links.new(lit_signal, band_high.inputs[0])
    links.new(gap_low.outputs[0], band_high.inputs[1])
    links.new(gap_high.outputs[0], band_high.inputs[2])
    band_high.inputs[3].default_value = 0.0
    band_high.inputs[4].default_value = 1.0

    # three flat bands: Shadow -> warm mid -> Lit, the order the EEVEE
    # chain mixes (Shadow Toon Band 1 then Band 2).  The mid colour is
    # the shared SSS chain, so both engines run one formula.
    middle = mmt_shading.shadow_sss_chain(
        nodes, links, source.outputs[mmt_shading.SHADOW_SSS],
        source.outputs["Shadow Color"], source.outputs["Lit Color"],
        (-960.0, 60.0))

    # Keep Face SDF Mask's smooth anti-aliased edge and SSS border intact even
    # when Band Low == Band High (Softness = 0.0), matching the EEVEE chain.
    band_out = band.outputs[0]
    band_high_out = band_high.outputs[0]
    sdf_use = source.outputs.get(mmt_shading.FACE_SDF_USE)
    sdf_mask = next((n for n in nodes if n.label == mmt_shading.FACE_SDF_PREFIX + " Mask"), None)
    sdf_sss = next((n for n in nodes if n.label == mmt_shading.FACE_SDF_PREFIX + " SSS Mask"), None)
    if sdf_use is not None and sdf_mask is not None:
        # band outputs 1 in shadow and 0 when lit (inverted vs Face SDF Mask).
        inv_sdf = math("SUBTRACT", mmt_shading.FACE_SDF_PREFIX + " Cycles Shadow", (-960.0, -440.0))
        inv_sdf.inputs[0].default_value = 1.0
        links.new(sdf_mask.outputs[0], inv_sdf.inputs[1])
        sm_band = mmt_shading.mix_float(group, mmt_shading.FACE_SDF_PREFIX + " Smooth Step", (-920.0, -340.0))
        if sm_band is not None:
            _n, s_fac, s_a, s_b, s_out = sm_band
            links.new(sdf_use, s_fac)
            links.new(band.outputs[0], s_a)
            links.new(inv_sdf.outputs[0], s_b)
            band_out = s_out
    if sdf_use is not None and sdf_sss is not None:
        sm_high = mmt_shading.mix_float(group, mmt_shading.FACE_SDF_PREFIX + " Smooth High", (-780.0, -460.0))
        if sm_high is not None:
            _n, h_fac, h_a, h_b, h_out = sm_high
            links.new(sdf_use, h_fac)
            links.new(band_high.outputs[0], h_a)
            links.new(sdf_sss.outputs[0], h_b)
            band_high_out = h_out

    # Eye/sclera materials carry Shadow Mask in (0.02, 0.50); drive them from
    # uniform Head Forward Lit (matching EEVEE MMT_Sub_ToonShadow 1:1) so eyes
    # stay crystal clear across front/3-quarter/side light with zero cuts.
    fdot_n = next((n for n in nodes if n.label == mmt_shading.FACE_SDF_PREFIX + " Forward Dot"), None)
    eff_fwd_sock = (fdot_n.inputs[0].links[0].from_socket
                    if fdot_n is not None and fdot_n.inputs[0].links
                    else source.outputs.get(mmt_shading.HEAD_FORWARD))
    smask_sock = source.outputs.get(mmt_shading.SHADOW_MASK_SOCKET)
    if eff_fwd_sock is not None and smask_sock is not None:
        h_dot = nodes.new("ShaderNodeVectorMath")
        h_dot.operation = "DOT_PRODUCT"
        h_dot.label = "Head Forward Dot Light"
        h_dot.location = (-960.0, -700.0)
        links.new(eff_fwd_sock, h_dot.inputs[0])
        links.new(unit.outputs[0], h_dot.inputs[1])

        h_wrap = math("MULTIPLY_ADD", "Head Forward Half Lambert", (-840.0, -700.0))
        h_wrap.use_clamp = True
        links.new(h_dot.outputs["Value"], h_wrap.inputs[0])
        h_wrap.inputs[1].default_value = 0.5
        h_wrap.inputs[2].default_value = 0.5

        h_lit = nodes.new("ShaderNodeMapRange")
        h_lit.label = "Head Forward Lit"
        h_lit.location = (-720.0, -700.0)
        h_lit.data_type = "FLOAT"
        h_lit.interpolation_type = "SMOOTHSTEP"
        h_lit.clamp = True
        h_lit.inputs[1].default_value = 0.02
        h_lit.inputs[2].default_value = 0.32
        h_lit.inputs[3].default_value = 0.0
        h_lit.inputs[4].default_value = 1.0
        links.new(h_wrap.outputs[0], h_lit.inputs[0])

        h_shd = math("SUBTRACT", "Cycles Head Shadow", (-600.0, -700.0))
        h_shd.use_clamp = True
        h_shd.inputs[0].default_value = 1.0
        links.new(h_lit.outputs[0], h_shd.inputs[1])

        eye_lo = nodes.new("ShaderNodeMapRange")
        eye_lo.label = "Eye Mask Lo"
        eye_lo.location = (-960.0, -840.0)
        eye_lo.data_type = "FLOAT"
        eye_lo.interpolation_type = "SMOOTHSTEP"
        eye_lo.clamp = True
        eye_lo.inputs[1].default_value = 0.02
        eye_lo.inputs[2].default_value = 0.06
        eye_lo.inputs[3].default_value = 0.0
        eye_lo.inputs[4].default_value = 1.0
        links.new(smask_sock, eye_lo.inputs[0])

        eye_hi = nodes.new("ShaderNodeMapRange")
        eye_hi.label = "Eye Mask Hi"
        eye_hi.location = (-960.0, -980.0)
        eye_hi.data_type = "FLOAT"
        eye_hi.interpolation_type = "SMOOTHSTEP"
        eye_hi.clamp = True
        eye_hi.inputs[1].default_value = 0.45
        eye_hi.inputs[2].default_value = 0.55
        eye_hi.inputs[3].default_value = 1.0
        eye_hi.inputs[4].default_value = 0.0
        links.new(smask_sock, eye_hi.inputs[0])

        eye_gate = math("MULTIPLY", "Eye Head Lit Gate", (-780.0, -880.0))
        eye_gate.use_clamp = True
        links.new(eye_lo.outputs[0], eye_gate.inputs[0])
        links.new(eye_hi.outputs[0], eye_gate.inputs[1])

        em_lo = mmt_shading.mix_float(group, "Eye Head Lit Step", (-660.0, -340.0))
        if em_lo is not None:
            _n, eml_f, eml_a, eml_b, eml_out = em_lo
            links.new(eye_gate.outputs[0], eml_f)
            links.new(band_out, eml_a)
            links.new(h_shd.outputs[0], eml_b)
            band_out = eml_out

        em_hi = mmt_shading.mix_float(group, "Eye Head Lit High", (-660.0, -480.0))
        if em_hi is not None:
            _n, emh_f, emh_a, emh_b, emh_out = em_hi
            links.new(eye_gate.outputs[0], emh_f)
            links.new(band_high_out, emh_a)
            links.new(h_lit.outputs[0], emh_b)
            band_high_out = emh_out

    # Multi-light GPU contribution (L2 + L3 + 3-light color tint, matching EEVEE).
    primary_lit = math("SUBTRACT", "Cycles Multi PrimaryLit", (-860.0, -520.0))
    primary_lit.inputs[0].default_value = 1.0
    links.new(band_out, primary_lit.inputs[1])
    extra_lit, light_tint = mmt_shading.multi_light_nodes(
        group, geo, primary_lit.outputs[0], sdf_use=sdf_use,
        prefix="Cycles Multi", location=(-2160.0, -1200.0))
    if extra_lit is not None:
        sub_b = math("SUBTRACT", "Cycles Multi Band", (-820.0, -340.0))
        sub_b.use_clamp = True
        links.new(band_out, sub_b.inputs[0])
        links.new(extra_lit, sub_b.inputs[1])
        band_out = sub_b.outputs[0]

        add_h = math("ADD", "Cycles Multi BandHigh", (-720.0, -480.0))
        add_h.use_clamp = True
        links.new(band_high_out, add_h.inputs[0])
        links.new(extra_lit, add_h.inputs[1])
        band_high_out = add_h.outputs[0]

    midway = mix("MIX", "Mid Tone", (-960.0, -160.0))
    links.new(band_out, midway.inputs[0])
    links.new(middle, midway.inputs[1])
    links.new(source.outputs["Shadow Color"], midway.inputs[2])

    shaded = mix("MIX", "Two Tone", (-740.0, -300.0))
    links.new(band_high_out, shaded.inputs[0])
    links.new(midway.outputs[0], shaded.inputs[1])
    links.new(source.outputs["Lit Color"], shaded.inputs[2])

    if smask_sock is not None:
        masked = mix("MIX", "Shadow Mask Mix", (-680.0, -280.0))
        links.new(smask_sock, masked.inputs[0])
        links.new(source.outputs["Lit Color"], masked.inputs[1])
        links.new(shaded.outputs[0], masked.inputs[2])
        shaded = masked

    if light_tint is not None:
        tinted = mix("MULTIPLY", "Cycles Multi Tint", (-620.0, -240.0))
        tinted.inputs[0].default_value = 1.0
        links.new(shaded.outputs[0], tinted.inputs[1])
        links.new(light_tint, tinted.inputs[2])
        shaded = tinted

    coloured = mix("MULTIPLY", "Base", (-740.0, 120.0))
    coloured.inputs[0].default_value = 1.0
    links.new(source.outputs["Base Color"], coloured.inputs[1])

    # the EEVEE chain is one flat colour until Shadow Toon is on. group inputs
    # cannot be written reliably on 4.5, so the flat mode is a structural
    # difference: the marker node exists only while the scene is flat.
    scene = getattr(bpy.context, "scene", None)
    flat = not bool(getattr(scene, "mmt_shadow_toon", False))
    # T9: the marker exists in every build now, so switching shadow on/off is a
    # link swap (``_shadow_apply``) instead of a rebuild of the whole tree.
    marker = nodes.new("ShaderNodeRGB")
    marker.label = "Flat White"
    marker.location = (-960.0, -60.0)
    try:
        # EEVEE's flat chain is Base Color * Brightness * Hue and nothing
        # else; multiplying by Lit Color here darkened/warmed every
        # texture in Cycles, so the flat branch multiplies by white.
        marker.outputs[0].default_value = (1.0, 1.0, 1.0, 1.0)
    except Exception:
        pass
    links.new(shaded.outputs[0], coloured.inputs[2])
    _wire_live_shadow_response(group, source, shaded)
    if flat:
        for link in list(coloured.inputs[2].links):
            links.remove(link)
        links.new(marker.outputs[0], coloured.inputs[2])

    # a colour must never go through ShaderNodeMath: every input of a Math
    # node is a float, so the colour collapses to grey. Brightness/Hue are
    # MULTIPLY blends, Square is a Gamma node.
    bright = mix("MULTIPLY", "Brightness", (-520.0, 280.0))
    bright.inputs[0].default_value = 1.0
    links.new(coloured.outputs[0], bright.inputs[1])
    links.new(source.outputs["Brightness"], bright.inputs[2])

    tinted = mix("MULTIPLY", "Hue", (-300.0, 280.0))
    tinted.inputs[0].default_value = 1.0
    links.new(bright.outputs[0], tinted.inputs[1])
    links.new(source.outputs["Hue"], tinted.inputs[2])

    squared = nodes.new("ShaderNodeGamma")
    squared.label = "Square"
    squared.location = (-300.0, 60.0)
    links.new(tinted.outputs[0], squared.inputs["Color"])
    # 1.0 == the EEVEE chain (which has no gamma step), so the Contrast mix
    # below blends the tinted colour with itself exactly like EEVEE does.
    squared.inputs["Gamma"].default_value = 1.0

    contrasted = mix("MIX", "Contrast", (-80.0, 200.0))
    links.new(squared.outputs[0], contrasted.inputs[1])
    links.new(tinted.outputs[0], contrasted.inputs[2])
    links.new(source.outputs["Contrast"], contrasted.inputs[0])

    # EEVEE builds the rim mask from Fresnel(IOR=2.0) soft-stepped at
    # 1 - Outline Width with a 0.02 floor (mmt_shading.py:353-364).  The old
    # Cycles chain used Layer Weight + POWER(3.0) and never read Outline Width,
    # so every material with Outline Strength > 0 drew a different rim here and
    # the width slider was dead on this side.  Rebuilt to the EEVEE formula.
    fres = nodes.new("ShaderNodeFresnel")
    fres.label = "Outline Edge"
    fres.location = (-460.0, -180.0)
    try:
        fres.inputs["IOR"].default_value = 2.0
    except Exception:
        pass
    edge_start = math("SUBTRACT", "1 - Outline Width", (-640.0, -320.0))
    edge_start.inputs[0].default_value = 1.0
    links.new(source.outputs["Outline Width"], edge_start.inputs[1])
    edge_width = math("MAXIMUM", "Rim Width", (-640.0, -180.0))
    links.new(source.outputs["Outline Width"], edge_width.inputs[0])
    try:
        edge_width.inputs[1].default_value = 0.02
    except Exception:
        pass
    edge_offset = math("SUBTRACT", "Rim Offset", (-260.0, -180.0))
    links.new(fres.outputs["Fac"], edge_offset.inputs[0])
    links.new(edge_start.outputs[0], edge_offset.inputs[1])
    edge = math("DIVIDE", "Edge Shape", (-80.0, -180.0))
    edge.use_clamp = True
    links.new(edge_offset.outputs[0], edge.inputs[0])
    links.new(edge_width.outputs[0], edge.inputs[1])
    edge_amount = math("MULTIPLY", "Outline Strength", (140.0, -180.0))
    edge_amount.use_clamp = True
    links.new(edge.outputs[0], edge_amount.inputs[0])
    links.new(source.outputs["Outline Strength"], edge_amount.inputs[1])

    # --- T4: the rim follows the key light, not just the view vector -----
    # gate = 1 - (1 - smoothstep(0.35, 0.75, wrap)) * Rim Light Mask, the same
    # formula the EEVEE chain uses (mmt_shading.build_shading_group).  wrap is
    # the half-Lambert signal already built above, so both engines gate the rim
    # on one signal.  Mask 0.0 yields exactly 1.0 and the plain 4.1.5 Fresnel
    # ring survives untouched.
    rim_dir = nodes.new("ShaderNodeMapRange")
    rim_dir.label = "Rim Light Direction"
    rim_dir.location = (140.0, -420.0)
    rim_dir.data_type = "FLOAT"
    rim_dir.interpolation_type = "SMOOTHSTEP"
    rim_dir.clamp = True
    rim_dir.inputs[1].default_value = mmt_shading.RIM_DIRECTION_LOW
    rim_dir.inputs[2].default_value = mmt_shading.RIM_DIRECTION_HIGH
    rim_dir.inputs[3].default_value = 0.0
    rim_dir.inputs[4].default_value = 1.0
    links.new(wrap.outputs[0], rim_dir.inputs[0])

    rim_inverse = math("SUBTRACT", "Rim Light Inverse", (320.0, -420.0))
    rim_inverse.inputs[0].default_value = 1.0
    links.new(rim_dir.outputs[0], rim_inverse.inputs[1])

    rim_fade = math("MULTIPLY", "Rim Light Fade", (500.0, -420.0))
    rim_fade.use_clamp = True
    links.new(rim_inverse.outputs[0], rim_fade.inputs[0])
    links.new(source.outputs[mmt_shading.RIM_LIGHT_MASK], rim_fade.inputs[1])

    rim_gate = math("SUBTRACT", "Rim Light Gate", (680.0, -420.0))
    rim_gate.use_clamp = True
    rim_gate.inputs[0].default_value = 1.0
    links.new(rim_fade.outputs[0], rim_gate.inputs[1])

    rim_amount = math("MULTIPLY", "x Rim Light Gate", (860.0, -420.0))
    rim_amount.use_clamp = True
    links.new(edge_amount.outputs[0], rim_amount.inputs[0])
    links.new(rim_gate.outputs[0], rim_amount.inputs[1])
    # --- the two layers the EEVEE chain adds on top of the base colour ---
    # EEVEE gets the specular level from ShaderToRGB(a diffuse BSDF luma).
    # Cycles has no ShaderToRGB, so the N.L the toon band already computes is
    # reused: N.L clamped to 0..1 is what that diffuse luma integrates to.
    # Without these two nodes every sub-texture/sphere map (gem additive
    # layer, iris highlight, sparkle, hair sheen) and every detail colour the
    # EEVEE group adds was silently dropped in Cycles.
    surface = math("MULTIPLY_ADD", "Surface Light", (-960.0, 460.0))
    surface.inputs[1].default_value = 2.0
    surface.inputs[2].default_value = -1.0
    links.new(wrap.outputs[0], surface.inputs[0])
    surface_lit = math("MAXIMUM", "Surface Clamp", (-790.0, 460.0))
    surface_lit.inputs[1].default_value = 0.0
    links.new(surface.outputs[0], surface_lit.inputs[0])

    spec_sharp = math("POWER", "Specular Sharpness", (-620.0, 460.0))
    # EEVEE clamps this POWER and the strength product (mmt_shading.py:308-315);
    # unclamped, a Specular Strength above 1 adds back more than the texture and
    # washes every layer to a flat bright colour in Cycles only.
    spec_sharp.use_clamp = True
    links.new(surface_lit.outputs[0], spec_sharp.inputs[0])
    links.new(source.outputs["Specular Sharpness"], spec_sharp.inputs[1])
    spec_level = math("MULTIPLY", "x Specular Strength", (-450.0, 460.0))
    spec_level.use_clamp = True
    links.new(spec_sharp.outputs[0], spec_level.inputs[0])
    links.new(source.outputs["Specular Strength"], spec_level.inputs[1])

    specular = mix("ADD", "Add Specular", (-200.0, 160.0))
    specular.name = "Add Specular"
    links.new(contrasted.outputs[0], specular.inputs[1])
    links.new(source.outputs["Specular Color"], specular.inputs[2])
    links.new(spec_level.outputs[0], specular.inputs[0])

    view = nodes.new("ShaderNodeVectorMath")
    view.operation = "DOT_PRODUCT"
    view.label = "Detail Normal x View"
    view.location = (-620.0, 660.0)
    links.new(source.outputs["Detail Normal"], view.inputs[0])
    links.new(geo.outputs["Incoming"], view.inputs[1])
    view_abs = math("ABSOLUTE", "|N dot V|", (-450.0, 660.0))
    links.new(view.outputs["Value"], view_abs.inputs[0])
    facing_edge = math("SUBTRACT", "1 - |N dot V|", (-280.0, 660.0))
    facing_edge.inputs[0].default_value = 1.0
    links.new(view_abs.outputs[0], facing_edge.inputs[1])
    detail_sharp = math("POWER", "Detail Sharpness", (-110.0, 660.0))
    detail_sharp.use_clamp = True
    detail_sharp.inputs[1].default_value = 1.6
    links.new(facing_edge.outputs[0], detail_sharp.inputs[0])
    links.new(source.outputs["Detail Sharpness"], detail_sharp.inputs[1])
    detail_level = math("MULTIPLY", "x Detail Strength", (60.0, 660.0))
    detail_level.use_clamp = True
    links.new(detail_sharp.outputs[0], detail_level.inputs[0])
    links.new(source.outputs["Detail Strength"], detail_level.inputs[1])

    detailed = mix("ADD", "Add Detail Normal", (200.0, 380.0))
    detailed.name = "Add Detail Normal"
    links.new(specular.outputs[0], detailed.inputs[1])
    links.new(source.outputs["Detail Color"], detailed.inputs[2])
    links.new(detail_level.outputs[0], detailed.inputs[0])

    edged = detailed

    # Both EEVEE and Cycles now output pure Emission(Strength=1.0) under identical
    # View Transform & Exposure, so Exposure Match stays at 1.0 for 1:1 brightness
    # and Vision HDR bloom parity (keeping the named node for backward compatibility).
    matched = mix("MULTIPLY", "Exposure Match", (420.0, 520.0))
    matched.name = "Exposure Match"
    matched.inputs[0].default_value = 1.0
    links.new(detailed.outputs[0], matched.inputs[1])
    matched.inputs[2].default_value = (1.0, 1.0, 1.0, 1.0)
    _wire_studio_hybrid_stage(group)


    # Cycles' Toon BSDF is a real BSDF: the scene light lands on it and washed
    # every texture out to a pale grey (the EEVEE chain is emission only). The
    # light response stays in colour space, exactly like the EEVEE group.
    toon = nodes.new("ShaderNodeEmission")
    toon.label = "Toon Flat"
    toon.location = (600.0, -260.0)
    links.new(matched.outputs[0], toon.inputs["Color"])
    try:
        toon.inputs["Strength"].default_value = 1.0
    except Exception:
        pass
    # the band width (Band High - Band Low) is the edge softness; the value is
    # no longer consumed by a BSDF but stays wired for the band maths above.
    soft = nodes.new("ShaderNodeMath")
    soft.operation = "SUBTRACT"
    soft.label = "Toon Softness"
    soft.location = (480.0, -260.0)
    links.new(source.outputs["Band High"], soft.inputs[0])
    links.new(source.outputs["Band Low"], soft.inputs[1])

    # detail normal: EEVEE shades it through the group's own bump chain, Cycles
    # needs a Bump node in front of the toon BSDF (Emission ignores normals).
    bump = nodes.new("ShaderNodeBump")
    bump.label = "Detail"
    bump.location = (600.0, -520.0)
    links.new(source.outputs["Detail Normal"], bump.inputs["Normal"])
    links.new(source.outputs["Detail Strength"], bump.inputs["Strength"])
    try:
        bump.inputs["Distance"].default_value = 0.1
    except Exception:
        pass
    normal_in = toon.inputs.get("Normal")
    if normal_in is not None:
        links.new(bump.outputs["Normal"], normal_in)

    emission = nodes.new("ShaderNodeEmission")
    emission.label = "Flat"
    emission.location = (600.0, 120.0)
    links.new(matched.outputs[0], emission.inputs["Color"])
    try:
        emission.inputs["Strength"].default_value = 1.0
    except Exception:
        pass

    lit = nodes.new("ShaderNodeMixShader")
    lit.label = "Light Response"
    lit.location = (820.0, -40.0)
    links.new(source.outputs["Light Mix"], lit.inputs[0])
    links.new(emission.outputs[0], lit.inputs[1])
    links.new(toon.outputs[0], lit.inputs[2])

    # the rim chain above was fully built but never linked, so Cycles drew no
    # rim at all while EEVEE did.  It is mixed exactly like the EEVEE group:
    # an emission of Outline Color over the lit shader, weighted by the gate.
    rim_light = nodes.new("ShaderNodeEmission")
    rim_light.label = "Outline Light"
    rim_light.location = (820.0, -260.0)
    links.new(source.outputs["Outline Color"], rim_light.inputs["Color"])
    try:
        rim_light.inputs["Strength"].default_value = 1.0
    except Exception:
        pass

    rim_mix = nodes.new("ShaderNodeMixShader")
    rim_mix.label = "Outline Mix"
    rim_mix.location = (920.0, -120.0)
    links.new(rim_amount.outputs[0], rim_mix.inputs[0])
    links.new(lit.outputs[0], rim_mix.inputs[1])
    links.new(rim_light.outputs[0], rim_mix.inputs[2])

    transparent = nodes.new("ShaderNodeBsdfTransparent")
    transparent.location = (820.0, -340.0)
    alpha = math("MULTIPLY", "Alpha", (600.0, -420.0))
    links.new(source.outputs["Alpha"], alpha.inputs[0])
    links.new(source.outputs["Base Alpha"], alpha.inputs[1])
    cutout = nodes.new("ShaderNodeMixShader")
    cutout.location = (1020.0, 0.0)
    links.new(alpha.outputs[0], cutout.inputs[0])
    links.new(transparent.outputs[0], cutout.inputs[1])
    links.new(rim_mix.outputs[0], cutout.inputs[2])

    links.new(cutout.outputs[0], sink.inputs["Shading"])
    links.new(detailed.outputs[0], sink.inputs["Color"])
    for name, value in keep.items():
        socket = _socket(group, name, "INPUT")
        if socket is None:
            continue
        try:
            socket.default_value = value
        except Exception:
            pass
    sync_scene(bpy.context.scene, group)
    _layout_cycles_group(group)
    return group


def _layout_cycles_group(group):
    """Arrange MikuMikuToon_Cycles_Toon into non-overlapping framed lanes."""
    light_nodes, sdf_nodes, multi_nodes, base_nodes, rim_nodes = [], [], [], [], []
    for n in group.nodes:
        if n.bl_idname in ("NodeGroupInput", "NodeGroupOutput", "NodeFrame"):
            continue
        lbl = n.label or n.name
        if lbl.startswith("Cycles Multi"):
            multi_nodes.append(n)
        elif (lbl.startswith("Face SDF") or lbl.startswith("Head Forward")
              or lbl.startswith("Eye ") or lbl == "Cycles Head Shadow"):
            sdf_nodes.append(n)
        elif lbl.startswith("Rim ") or "Outline" in lbl:
            rim_nodes.append(n)
        elif (lbl.startswith("Light") or lbl.startswith("Cycles Live")
              or lbl.startswith("Band") or lbl in ("World", "Mid Tone", "Two Tone", "Flat White", "Shadow Mask Mix")
              or lbl.startswith("Shadow Toon")):
            light_nodes.append(n)
        else:
            base_nodes.append(n)
    mmt_layout.arrange_lanes(group, [
        ("1. 基础色、细节与输出 Base & Output", base_nodes, mmt_layout.FRAME_COLOR_BASE),
        ("2. 主光与三段阴影 Main Light", light_nodes, mmt_layout.FRAME_COLOR_SHADOW),
        ("3. 面部 SDF Face SDF", sdf_nodes, mmt_layout.FRAME_COLOR_SDF),
        ("4. 多光源补光 Multi-Light", multi_nodes, mmt_layout.FRAME_COLOR_MULTI),
        ("5. 逆光边缘光 Rim Light", rim_nodes, mmt_layout.FRAME_COLOR_RIM),
    ])


def _color_out(node):
    return mmt_compat.socket_out(node, kind="RGBA") or node.outputs[0]


def _wire_live_shadow_response(group, source=None, tone_node=None):
    """Wire live light intensity depth & HSV shadow tint into a Cycles toon group."""
    if not mmt_shading._live_attr_supported():
        return False
    nodes, links = group.nodes, group.links
    if source is None:
        source = next((n for n in nodes if n.bl_idname == "NodeGroupInput"), None)
    if tone_node is None:
        tone_node = (next((n for n in nodes if n.label == "Cycles Multi Tint"), None)
                     or next((n for n in nodes if n.label == "Two Tone"), None))
    if source is None or tone_node is None:
        return False

    has_energy = any(n.label == mmt_shading.LIVE_CYCLES_ENERGY_MARKER for n in nodes)
    has_scol = any(n.label == mmt_shading.LIVE_CYCLES_SCOL_MARKER for n in nodes)
    if has_energy and has_scol:
        return False

    _p_node, p_out = mmt_compat.live_vector_node(
        group, mmt_shading.LIVE_SHADOW_PARAMS_ATTR,
        mmt_shading.LIVE_CYCLES_ENERGY_MARKER, (-1360.0, -560.0))
    _scol_node, scol_out = mmt_compat.live_vector_node(
        group, mmt_shading.LIVE_SHADOW_COL_ATTR,
        mmt_shading.LIVE_CYCLES_SCOL_MARKER, (-1360.0, -740.0))
    if p_out is None or scol_out is None:
        return False

    sep_p = nodes.new("ShaderNodeSeparateXYZ")
    sep_p.label = "Cycles Shadow Params Split"
    sep_p.location = (-1160.0, -560.0)
    links.new(p_out, sep_p.inputs[0])

    _sn, s_fac, s_a, s_b, eff_strength = mmt_shading.mix_float(
        group, "Cycles Live Strength Gate", (-960.0, -560.0), factor=0.0)
    links.new(sep_p.outputs["Y"], s_fac)
    s_a.default_value = 1.0
    links.new(sep_p.outputs["X"], s_b)

    _cn, c_fac, c_a, c_b, eff_scol = mmt_shading.mix(
        nodes, "MIX", 0.0, "Cycles Live Color Gate", (-1120.0, -740.0))
    links.new(sep_p.outputs["Y"], c_fac)
    c_a.default_value = (1.0, 1.0, 1.0, 1.0)
    links.new(scol_out, c_b)

    if "Shadow Color" in source.outputs:
        _st, _stf, sta, stb, shadow_tinted = mmt_shading.mix(
            nodes, "MULTIPLY", 1.0, "Cycles Live Shadow Tint", (-1020.0, -100.0))
        links.new(source.outputs["Shadow Color"], sta)
        links.new(eff_scol, stb)
        for link in list(links):
            if (link.from_node == source
                    and link.from_socket.name == "Shadow Color"
                    and link.to_node != _st):
                to_sock = link.to_socket
                links.remove(link)
                links.new(shadow_tinted, to_sock)

    depth_node, dfac, da, db, depth_out = mmt_shading.mix(
        nodes, "MIX", 1.0, "Cycles Shadow Energy Depth", (-500.0, -240.0))
    links.new(eff_strength, dfac)
    if "Lit Color" in source.outputs:
        links.new(source.outputs["Lit Color"], da)
    else:
        da.default_value = (1.0, 1.0, 1.0, 1.0)
    links.new(_color_out(tone_node), db)

    target = _base_colour_socket(group)
    if target is not None and target.links and target.links[0].from_node == tone_node:
        links.remove(target.links[0])
        links.new(depth_out, target)
    return True


def _flat_marker(group):
    return next((node for node in group.nodes
                 if node.label in ("Flat White", "Flat Mode")), None)


def _base_colour_socket(group):
    base = next((node for node in group.nodes if node.label == "Base"), None)
    if base is None:
        return None
    colors = mmt_compat.color_sockets(base)
    return colors[1] if len(colors) > 1 else base.inputs[2]


def _shadow_ready(group):
    """T9: the switch only works when both sources and the live link exist.

    The marker's presence alone is not a usable test: pre-T9 built it only
    while the shadow was **off**, so a shadow-on group has no marker at all
    and must still be migrated in place.
    """
    if any(node.label.startswith("Fill ") for node in group.nodes):
        return False
    if (mmt_shading._live_attr_supported()
            and (not any(node.label == mmt_shading.LIVE_CYCLES_MULTI_MARKER for node in group.nodes)
                 or not any(node.label == mmt_shading.LIVE_CYCLES_ENERGY_MARKER for node in group.nodes)
                 or not any(node.label == mmt_shading.LIVE_CYCLES_SCOL_MARKER for node in group.nodes))):
        return False
    if (mmt_shading._object_attr_supported()
            and any(node.label == mmt_shading.FACE_SDF_PREFIX + " Mask" for node in group.nodes)):
        if not any(node.label == mmt_shading.LIVE_OBJ_HEAD_MARKER for node in group.nodes):
            return False
        if (mmt_shading._live_attr_supported()
                and not any(node.label == mmt_shading.LIVE_HEAD_FWD_MARKER for node in group.nodes)):
            return False
    if _socket(group, mmt_shading.SURFACE_PBR_SOCKET, "INPUT") is None:
        return False
    if group.nodes.get(mmt_shading.MODULAR_STUDIO_NODE) is None:
        return False
    studio_node = group.nodes.get(mmt_shading.MODULAR_STUDIO_NODE)
    if studio_node is not None and "Lit Raw" not in studio_node.inputs:
        return False
    marker = _flat_marker(group)
    tone = (next((node for node in group.nodes if node.label == "Cycles Shadow Energy Depth"), None)
            or next((node for node in group.nodes if node.label == "Cycles Multi Tint"), None)
            or next((node for node in group.nodes if node.label == "Two Tone"), None))
    target = _base_colour_socket(group)
    if marker is None or tone is None or target is None or not target.links:
        return False
    source = target.links[0].from_node
    return source.as_pointer() in (marker.as_pointer(), tone.as_pointer())


def _cycles_v10_ready(group):
    """True when MikuMikuToon_Cycles_Toon carries full Classic Cel v10 parity."""
    if group is None:
        return False
    if _socket(group, mmt_shading.SHADOW_MASK_SOCKET, "INPUT") is None:
        return False
    if not any(n.label == "Eye Head Lit Gate" for n in group.nodes):
        return False
    if not any(n.label == "Shadow Mask Mix" for n in group.nodes):
        return False
    studio = group.nodes.get(mmt_shading.MODULAR_STUDIO_NODE)
    if studio is None or studio.node_tree is None:
        return False
    if not any(n.label == "Classic Cel Polish v10" for n in studio.node_tree.nodes):
        return False
    for req in ("Lit Raw", "Lit High", "Geo NdL", "Light Unit",
                mmt_shading.FACE_SDF_USE, mmt_shading.SHADOW_MASK_SOCKET):
        sock = studio.inputs.get(req)
        if sock is None or not sock.is_linked:
            return False
    b_sock = studio.inputs.get("Base Color")
    if (b_sock is None or not b_sock.is_linked
            or b_sock.links[0].from_node.bl_idname != "NodeGroupInput"):
        return False
    gap_lo = next((n for n in group.nodes if n.label == "Band Low Gap"), None)
    if gap_lo is not None and abs(float(gap_lo.inputs[1].default_value) - mmt_shading.SHADOW_BAND_GAP) > 1e-4:
        return False
    matched = group.nodes.get("Exposure Match")
    if matched is not None and abs(float(matched.inputs[2].default_value[0]) - 1.0) > 1e-3:
        return False
    return True


def _wire_studio_hybrid_stage(group):
    """Insert MMT_Sub_StudioPBR between Add Detail Normal and Exposure Match (v10 full parity)."""
    if group is None:
        return False
    for name, socket_type, default in (
        (mmt_shading.SHADOW_WARMTH_SOCKET, "NodeSocketFloat", 0.0),
        (mmt_shading.SURFACE_PBR_SOCKET, "NodeSocketFloat", 0.0),
        (mmt_shading.SHADOW_MASK_SOCKET, "NodeSocketFloat", 1.0),
    ):
        if _socket(group, name, "INPUT") is None:
            _ensure(group, name, socket_type, "INPUT", default)
    detailed = next((n for n in group.nodes if n.label == "Add Detail Normal"), None)
    matched = next((n for n in group.nodes if n.label == "Exposure Match"), None)
    source = next((n for n in group.nodes if n.bl_idname == "NodeGroupInput"), None)
    base_node = next((n for n in group.nodes if n.label == "Base"), None)
    if detailed is None or matched is None:
        return False
    studio = group.nodes.get(mmt_shading.MODULAR_STUDIO_NODE)
    studio_grp = mmt_shading.sub_studio_pbr_group()
    if studio is None:
        studio = group.nodes.new("ShaderNodeGroup")
        studio.name = mmt_shading.MODULAR_STUDIO_NODE
        studio.label = "Cycles Studio PBR"
        studio.location = (310.0, 440.0)
    studio.node_tree = studio_grp
    for link in list(studio.inputs["Color"].links):
        group.links.remove(link)
    group.links.new(_color_out(detailed), studio.inputs["Color"])
    if "Base Color" in studio.inputs:
        for link in list(studio.inputs["Base Color"].links):
            group.links.remove(link)
        # Pass unshaded Base Color (matching EEVEE's MMT_Sub_BaseColor) so Gem Glow,
        # White Hair Crystal Rim, and Comic Metal gold HSV detection work in shadow too.
        if source is not None and "Base Color" in source.outputs:
            group.links.new(source.outputs["Base Color"], studio.inputs["Base Color"])
        else:
            group.links.new(_color_out(base_node or detailed), studio.inputs["Base Color"])
    if source is not None:
        for sname in (mmt_shading.SURFACE_PBR_SOCKET, mmt_shading.SHADOW_WARMTH_SOCKET,
                      mmt_shading.SHADOW_MASK_SOCKET, mmt_shading.FACE_SDF_USE):
            if sname in source.outputs and sname in studio.inputs:
                for link in list(studio.inputs[sname].links):
                    group.links.remove(link)
                group.links.new(source.outputs[sname], studio.inputs[sname])
    for link in list(matched.inputs[1].links):
        group.links.remove(link)
    group.links.new(_color_out(studio), matched.inputs[1])

    # Wire Lit Raw / Lit High / Light Tint / Geo NdL / Light Unit from Cycles toon shadow into Studio stage
    for stale_name in ("Studio Cycles Lit Raw", "Studio Cycles Lit Gate",
                       "Studio Cycles LitHigh Gate", "Studio Cycles NdL Gate"):
        stale = group.nodes.get(stale_name)
        if stale is not None:
            group.nodes.remove(stale)
    band_shd = (next((n for n in group.nodes if n.label == "Cycles Multi Band"), None)
                or next((n for n in group.nodes if n.label == "Eye Head Lit Step"), None)
                or next((n for n in group.nodes if n.label == mmt_shading.FACE_SDF_PREFIX + " Smooth Step"), None)
                or next((n for n in group.nodes if n.label == "Face SDF Mix"), None)
                or next((n for n in group.nodes if n.label == "Band"), None))
    band_hi = (next((n for n in group.nodes if n.label == "Cycles Multi BandHigh"), None)
               or next((n for n in group.nodes if n.label == "Eye Head Lit High"), None)
               or next((n for n in group.nodes if n.label == mmt_shading.FACE_SDF_PREFIX + " Smooth High"), None)
               or next((n for n in group.nodes if n.label == "Face SDF High"), None)
               or next((n for n in group.nodes if n.label == "Band High"), None))
    tint_n = next((n for n in group.nodes if n.label == "Cycles Multi Tint"), None)
    dot_n = next((n for n in group.nodes if n.label == "Light Dot"), None)
    unit_n = next((n for n in group.nodes if n.label == "Light Unit"), None)
    shd_en = source.outputs.get("Shadow Enable") if source is not None else None
    if "Lit Raw" in studio.inputs:
        for link in list(studio.inputs["Lit Raw"].links):
            group.links.remove(link)
        if band_shd is not None:
            inv_lit = group.nodes.new("ShaderNodeMath")
            inv_lit.name = "Studio Cycles Lit Raw"
            inv_lit.label = "Studio Cycles Lit Raw"
            inv_lit.operation = "SUBTRACT"
            inv_lit.use_clamp = True
            inv_lit.location = (180.0, 220.0)
            inv_lit.inputs[0].default_value = 1.0
            group.links.new(band_shd.outputs[0], inv_lit.inputs[1])
            lit_out = inv_lit.outputs[0]
            if shd_en is not None:
                gate = mmt_shading.mix_float(group, "Studio Cycles Lit Gate", (240.0, 220.0))
                if gate is not None:
                    gn, gf, ga, gb, gout = gate
                    gn.name = "Studio Cycles Lit Gate"
                    group.links.new(shd_en, gf)
                    ga.default_value = 1.0
                    group.links.new(lit_out, gb)
                    lit_out = gout
            group.links.new(lit_out, studio.inputs["Lit Raw"])
    if "Lit High" in studio.inputs:
        for link in list(studio.inputs["Lit High"].links):
            group.links.remove(link)
        if band_hi is not None:
            hi_out = band_hi.outputs[0]
            if shd_en is not None:
                gate = mmt_shading.mix_float(group, "Studio Cycles LitHigh Gate", (240.0, 120.0))
                if gate is not None:
                    gn, gf, ga, gb, gout = gate
                    gn.name = "Studio Cycles LitHigh Gate"
                    group.links.new(shd_en, gf)
                    ga.default_value = 1.0
                    group.links.new(hi_out, gb)
                    hi_out = gout
            group.links.new(hi_out, studio.inputs["Lit High"])
    if "Light Tint" in studio.inputs:
        for link in list(studio.inputs["Light Tint"].links):
            group.links.remove(link)
        if tint_n is not None and len(tint_n.inputs) > 2 and tint_n.inputs[2].is_linked:
            group.links.new(tint_n.inputs[2].links[0].from_socket, studio.inputs["Light Tint"])
    if "Geo NdL" in studio.inputs:
        for link in list(studio.inputs["Geo NdL"].links):
            group.links.remove(link)
        if dot_n is not None:
            ndl_out = dot_n.outputs["Value"]
            if shd_en is not None:
                gate = mmt_shading.mix_float(group, "Studio Cycles NdL Gate", (240.0, 20.0))
                if gate is not None:
                    gn, gf, ga, gb, gout = gate
                    gn.name = "Studio Cycles NdL Gate"
                    group.links.new(shd_en, gf)
                    ga.default_value = 1.0
                    group.links.new(ndl_out, gb)
                    ndl_out = gout
            group.links.new(ndl_out, studio.inputs["Geo NdL"])
    if "Light Unit" in studio.inputs:
        for link in list(studio.inputs["Light Unit"].links):
            group.links.remove(link)
        if unit_n is not None:
            group.links.new(unit_n.outputs[0], studio.inputs["Light Unit"])
    return True


def _migrate(group):
    """T9: bring a pre-T9 group forward in place.

    Adds the ports it is missing and creates the flat marker when the group has
    none (a pre-T9 group built with the shadow on never had one).  Nothing is
    deleted except legacy Fill nodes, so the node tree, its links and every user
    tweak survive; the colour link itself is then picked by ``_shadow_apply``
    without a rebuild.  Returns True when the group is usable.
    """
    changed = False
    marker = _flat_marker(group)
    if marker is not None and marker.label != "Flat White":
        marker.label = "Flat White"
        changed = True
    if marker is None:
        marker = group.nodes.new("ShaderNodeRGB")
        marker.label = "Flat White"
        marker.location = (-960.0, -60.0)
        try:
            marker.outputs[0].default_value = (1.0, 1.0, 1.0, 1.0)
        except Exception:
            pass
        target = _base_colour_socket(group)
        if target is not None and not target.links:
            group.links.new(marker.outputs[0], target)
        changed = True
    for name, socket_type, default in GROUP_INPUTS + CYCLES_INPUTS:
        if _socket(group, name, "INPUT") is None:
            _ensure(group, name, socket_type, "INPUT", default)
            changed = True
    if group.nodes.get(mmt_shading.MODULAR_STUDIO_NODE) is None or not _cycles_v10_ready(group):
        if _wire_studio_hybrid_stage(group):
            changed = True
    for gap_lbl in ("Band Low Gap", "Band High Gap"):
        gn = next((n for n in group.nodes if n.label == gap_lbl), None)
        if gn is not None and abs(float(gn.inputs[1].default_value) - mmt_shading.SHADOW_BAND_GAP) > 1e-4:
            gn.inputs[1].default_value = mmt_shading.SHADOW_BAND_GAP
            changed = True
    matched = group.nodes.get("Exposure Match")
    if matched is not None and abs(float(matched.inputs[2].default_value[0]) - 1.0) > 1e-3:
        matched.inputs[2].default_value = (1.0, 1.0, 1.0, 1.0)
        changed = True
    legacy_fill = [node for node in group.nodes if node.label.startswith("Fill ")]
    if legacy_fill:
        tone = (next((node for node in group.nodes if node.label == "Cycles Multi Tint"), None)
            or next((node for node in group.nodes if node.label == "Two Tone"), None))
        target = _base_colour_socket(group)
        was_fill = bool(target is not None and target.links
                        and target.links[0].from_node in legacy_fill)
        for node in legacy_fill:
            group.nodes.remove(node)
        if target is not None and (was_fill or not target.links):
            want = tone if tone is not None else marker
            if want is not None:
                for link in list(target.links):
                    group.links.remove(link)
                group.links.new(_color_out(want), target)
        changed = True
    # Face SDF: the ports came in above; an old group also needs the mask chain
    # that feeds them.  It is inserted in place -- nothing the user built is
    # thrown away, which is the whole point of migrating instead of rebuilding.
    if not any(node.label == "Face SDF Mask" for node in group.nodes):
        source = next((node for node in group.nodes
                       if node.bl_idname == "NodeGroupInput"), None)
        wrap = next((node for node in group.nodes if node.label == "Light Wrap"), None)
        if source is not None and wrap is not None:
            signal = mmt_shading.face_sdf_signal(group, source, wrap.outputs[0],
                                                 (-1140.0, -760.0))
            if any(node.label == "Face SDF Mix" for node in group.nodes):
                for label in ("Band", "Band High"):
                    target = next((node for node in group.nodes
                                   if node.label == label), None)
                    if target is None:
                        continue
                    for link in list(target.inputs[0].links):
                        group.links.remove(link)
                    group.links.new(signal, target.inputs[0])
                changed = True
    if (mmt_shading._live_attr_supported()
            and not any(node.label == mmt_shading.LIVE_CYCLES_MARKER for node in group.nodes)):
        source = next((node for node in group.nodes
                       if node.bl_idname == "NodeGroupInput"), None)
        to_light = next((node for node in group.nodes if node.label == "Light Vector"), None)
        if source is not None and to_light is not None and "Light Position" in source.outputs:
            live_src = mmt_shading._live_or_port(
                group, source.outputs["Light Position"],
                mmt_shading.LIVE_LIGHT_ATTR, "Cycles Live Light", (-2160.0, -420.0))
            for link in list(to_light.inputs[0].links):
                group.links.remove(link)
            group.links.new(live_src, to_light.inputs[0])
            changed = True
    need_live_head = (
        mmt_shading._object_attr_supported()
        and (
            not any(node.label == mmt_shading.LIVE_OBJ_HEAD_MARKER for node in group.nodes)
            or (mmt_shading._live_attr_supported()
                and not any(node.label == mmt_shading.LIVE_HEAD_FWD_MARKER for node in group.nodes))
        )
    )
    if need_live_head:
        fdot = next((node for node in group.nodes if node.label == "Face SDF Forward Dot"), None)
        rdot = next((node for node in group.nodes if node.label == "Face SDF Right Dot"), None)
        src_node = next((node for node in group.nodes if node.bl_idname == "NodeGroupInput"), None)
        if (fdot is not None and rdot is not None
                and fdot.inputs[0].links and rdot.inputs[0].links):
            had_old_obj = any(node.label == mmt_shading.LIVE_OBJ_HEAD_MARKER for node in group.nodes)
            if (had_old_obj and src_node is not None
                    and mmt_shading.HEAD_FORWARD in src_node.outputs
                    and mmt_shading.HEAD_RIGHT in src_node.outputs):
                old_fwd = src_node.outputs[mmt_shading.HEAD_FORWARD]
                old_right = src_node.outputs[mmt_shading.HEAD_RIGHT]
                _stale_prefixes = (
                    "Face SDF Obj", "Face SDF Has Obj", "Face SDF Use Obj",
                    "Face SDF Live Forward", "Face SDF Live Right",
                    "Face SDF Local Pick", mmt_shading.LIVE_HEAD_FWD_MARKER,
                )
                for stale in [n for n in list(group.nodes)
                              if any((n.label or "").startswith(p) for p in _stale_prefixes)]:
                    try:
                        group.nodes.remove(stale)
                    except Exception:
                        pass
            else:
                old_fwd = fdot.inputs[0].links[0].from_socket
                old_right = rdot.inputs[0].links[0].from_socket
            _live_nodes, eff_fwd, eff_right = mmt_shading._resolve_live_head_axes(
                group, old_fwd, old_right, location=(-2560.0, -920.0))
            if _live_nodes:
                for node in group.nodes:
                    if node.label == "Face SDF Forward Dot" or node.label.endswith(" FDot"):
                        for link in list(node.inputs[0].links):
                            group.links.remove(link)
                        group.links.new(eff_fwd, node.inputs[0])
                    elif node.label == "Face SDF Right Dot" or node.label.endswith(" RDot"):
                        for link in list(node.inputs[0].links):
                            group.links.remove(link)
                        group.links.new(eff_right, node.inputs[0])
                changed = True
    if _wire_live_shadow_response(group):
        changed = True
    return changed and _shadow_ready(group) and _cycles_v10_ready(group)


def _shadow_apply(scene, group):
    """T9: swap the Base colour source between the bands and flat white.

    Only two links alternate; no node is created or removed, so Cycles keeps
    the shader it compiled and the toggle costs a socket/link edit.
    """
    marker = next((node for node in group.nodes
                   if node.label in ("Flat White", "Flat Mode")), None)
    if marker is None:
        return False
    if marker.label == "Flat Mode":
        marker.label = "Flat White"
    base = next((node for node in group.nodes if node.label == "Base"), None)
    tone = (next((node for node in group.nodes if node.label == "Cycles Shadow Energy Depth"), None)
            or next((node for node in group.nodes if node.label == "Cycles Multi Tint"), None)
            or next((node for node in group.nodes if node.label == "Two Tone"), None))
    if base is None or tone is None:
        return False
    colors = mmt_compat.color_sockets(base)
    target = colors[1] if len(colors) > 1 else base.inputs[2]
    flat = not bool(getattr(scene, "mmt_shadow_toon", False))
    want = marker if flat else tone
    want_out = _color_out(want)
    current = target.links[0].from_node if target.links else None
    if (current is not None and current.as_pointer() == want.as_pointer()
            and target.links[0].from_socket == want_out):
        return True
    for link in list(target.links):
        group.links.remove(link)
    group.links.new(want_out, target)
    return True


def sync_scene(scene, group=None):
    group = group or build_group()
    try:
        dark = tuple(mmt_shading._scene_tint(scene))
        lit = tuple(mmt_shading._scene_lit(scene))
        threshold = float(mmt_shading._scene_threshold(scene))
        soft = float(mmt_shading._scene_softness(scene)) * mmt_shading._effective_softness_scale(scene)
    except Exception:
        return
    half = max(0.0005, soft)
    # T9: the switch is a port, but the band and colour values still have to be
    # pushed here.  Writing only Shadow Enable left the Cycles Shadow
    # Threshold/Softness knobs dead (mmt_shading._write_step only knows the
    # EEVEE labels) and let the ramps drift apart (0.4/0.6 here vs 0.45/0.55
    # in EEVEE).  Both engines now read threshold +/- half from the same scene
    # values.
    values = {"Shadow Color": dark, "Lit Color": lit,
              "Band Low": max(0.0, threshold - half), "Band High": min(1.0, threshold + half),
              mmt_shading.SHADOW_SSS: mmt_shading._scene_sss(scene),
              "Shadow Enable": 1.0 if bool(getattr(scene, "mmt_shadow_toon", False)) else 0.0}
    try:
        values["Light Position"] = mmt_shading._light_position(scene)
    except Exception:
        pass
    try:
        mmt_shading.sync_object_head_vectors(scene, tag=True)
    except Exception:
        pass
    try:
        _frame = mmt_shading._head_frame(scene)
    except Exception:
        _frame = None
    if _frame is not None:
        # the same two ports the EEVEE group carries, written from the same
        # head bone so the two engines cannot disagree about which way is "right"
        values[mmt_shading.HEAD_FORWARD] = tuple(_frame[0])
        values[mmt_shading.HEAD_RIGHT] = tuple(_frame[1])
    for name, value in values.items():
        socket = _socket(group, name, "INPUT")
        if socket is not None:
            try:
                socket.default_value = value
            except Exception:
                pass
    face_on = bool(getattr(scene, "mmt_shadow_face", False))
    from . import mmt_names
    for material in bpy.data.materials:
        mat_warmth = mmt_shading.material_shadow_warmth(material)
        mat_pbr = mmt_shading.material_surface_pbr(material)
        lowered = (material.name or "").lower()
        is_gem = any((h in lowered) if h.isascii() else (h in material.name)
                     for h in mmt_shading.GEM_PBR_HINTS)
        sclera = (not is_gem) and mmt_names.is_sclera_material(material, allow_texture=True)
        eye = (not is_gem) and (
            sclera
            or any((h in lowered) if h.isascii() else (h in material.name)
                   for h in mmt_shading.EYE_SHADOW_HINTS)
            or mmt_names.is_eye_material(material, allow_texture=True, include_layers=True)
        )
        skip = (mmt_names.is_face_material(material, allow_texture=True)
                or any((h in lowered) if h.isascii() else (h in material.name)
                       for h in mmt_shading.FACE_SHADOW_HINTS))
        if eye:
            if face_on and not mmt_shading._is_eye_highlight_material(material):
                mat_mask = 0.24 if sclera else 0.08
                mat_warmth = 0.45 if sclera else 0.25
            else:
                mat_mask = 0.0
        else:
            mat_mask = 0.0 if (skip and not face_on) else 1.0
        if mat_warmth <= 1e-4:
            mat_dark = (float(dark[0]), float(dark[1]), float(dark[2]), 1.0)
        else:
            skin = mmt_shading._skin_tint(dark)
            mat_dark = tuple(
                float(dark[i]) * (1.0 - mat_warmth) + float(skin[i]) * mat_warmth
                for i in range(3)
            ) + (1.0,)
        for node in toon_nodes(material):
            if node.node_tree is not group:
                continue
            for name, value in values.items():
                sock = node.inputs.get(name)
                if sock is not None and not sock.links:
                    try:
                        sock.default_value = mat_dark if name == "Shadow Color" else value
                    except Exception:
                        pass
            for sname, sval in ((mmt_shading.SHADOW_WARMTH_SOCKET, mat_warmth),
                                (mmt_shading.SURFACE_PBR_SOCKET, mat_pbr),
                                (mmt_shading.SHADOW_MASK_SOCKET, mat_mask)):
                sock = node.inputs.get(sname)
                if sock is not None and not sock.links:
                    try:
                        sock.default_value = sval
                    except Exception:
                        pass
            if node.node_tree is not None:
                node.node_tree.update_tag()
    try:
        mmt_shading._write_light(scene)
    except Exception:
        pass
    mmt_shading._write_step(scene, group)
    mmt_shading._sync_sdf_edge(group, scene)
    _shadow_apply(scene, group)


def uses_cycles(scene):
    return getattr(getattr(scene, "render", None), "engine", "") == "CYCLES"


def pick_group(scene):
    if uses_cycles(scene):
        return build_group()
    return mmt_shading.shading_group()


@getattr(bpy.app.handlers, "persistent", lambda function: function)
def load_post(*_args):
    scene = getattr(bpy.context, "scene", None)
    if scene is None or not uses_cycles(scene):
        return
    changed = retarget(scene)
    if changed:
        log("engine is Cycles, %d toon node(s) retargeted to the Cycles group" % changed)


ADDITIVE_HINTS = ("宝石", "宝飾", "宝饰", "鑽", "钻", "水钻", "钻石", "gem", "jewel",
                  "sparkle", "glitter", "闪粉", "閃粉", "ラメ", "グリッター",
                  "shimmer", "珠", "星屑")
OVERLAY_SUFFIXES = ("+", "＋")
# one_click keeps a backup copy and the outline pass mirrors every material as
# mmd_edge.<name>; both inherit a '+' and would otherwise be treated as an
# overlay of a mirror of their base ("mmd_edge.颜+" over "mmd_edge.颜").
MIRROR_PREFIXES = ("MMTBACKUP_", "mmd_edge.", "MMTEDGE_", "mmt_edge.")
# Decal sheets an author lays over a finished part keep their own name instead of
# the '+' suffix: \u5934\u53d1\u8f6e\u5ed3\u7ebf sits on \u5934\u53d1, \u5ece\u98ce\u7eb9\u8def\u7ebf sits on \u5ece\u98ce.  They are
# nudged out of the base surface (never deleted) so Cycles stops interleaving them.
DECAL_HINTS = ("\u8f6e\u5ed3\u7ebf", "\u8f6e\u5ed3", "\u8f6e\u90ed\u7ebf", "\u8f6e\u90ed", "\u8fb9\u7f18\u7ebf", "\u8fb9\u7f18",
               "\u8f6e\u5ed3\u7dda", "\u7dda", "outline line", "outline", "line art", "lineart", "edge line")


def _additive(name):
    low = (name or "").lower()
    return any(hint.lower() in low for hint in ADDITIVE_HINTS)


def _droppable(name):
    """True for the sheets drop_overlays() may fold back into its base.

    Both the '+' duplicate sheet and the outline-line decal (\u5934\u53d1\u8f6e\u5ed3\u7ebf) are
    copies of the part underneath drawn from another texture, so leaving them in
    the render only produces the interleaved stripes Cycles shows.  Additive
    layers are excluded by the caller.
    """
    low = (name or "").lower()
    if name.endswith(OVERLAY_SUFFIXES):
        return True
    return any(low.endswith(hint.lower()) for hint in DECAL_HINTS)


def overlap_pairs(materials=None):
    """{overlay_name: base_name} for MMD stacked materials such as 颜+ over 颜."""
    names = {mat.name for mat in (materials if materials is not None else bpy.data.materials)}
    pairs = {}
    for name in names:
        if not name or name.startswith(MIRROR_PREFIXES):
            continue
        for suffix in OVERLAY_SUFFIXES:
            if name.endswith(suffix):
                base = name[: -len(suffix)]
                if base in names and not _additive(name):
                    pairs[name] = base
                break
        else:
            low = name.lower()
            for hint in DECAL_HINTS:
                if not low.endswith(hint.lower()):
                    continue
                base = name[: -len(hint)].strip("_- .")
                if base and base in names and not _additive(name) and not _additive(base):
                    pairs[name] = base
                break
    return pairs


def coplanar_pairs(meshes):
    """{overlay_name: base_name} for layers stacked on the *same* coordinates.

    A '+' suffix is only one way MMD stacks materials.  Real models also keep a
    fully duplicated face set under an unrelated name -- 肌1_w / 肌1_s sit exactly
    on 肌1, 裙_d sits on 裙_dp -- and no name rule can see those.  They share every
    vertex, so in Cycles the two surfaces interleave per ray: the overlay is
    partly swallowed and the stockings/arm skin look broken.  Detect them by
    comparing the rounded coordinate set of each material slot in one mesh.
    """
    pairs = {}
    for group in coord_groups(meshes):
        base = group[0]
        for name in group[1:]:
            if name == base or name in pairs or _additive(name) or _additive(base):
                continue
            pairs[name] = base
    return pairs


_COORD_CACHE = {}


def clear_pair_cache():
    _COORD_CACHE.clear()


def coord_groups(meshes):
    """[[name, ...], ...] material slots of one mesh whose vertices share coordinates.

    Each list is sorted by (vertex count, name length, name) and is only returned
    when it has two or more slots.  Kept separate from coplanar_pairs() because
    the *order* inside a group is what offset_overlaps() needs: two layers lying
    on each other must move by different amounts or they keep fighting.
    """
    groups = []
    try:
        import numpy as np
    except ImportError:
        return groups
    for obj in meshes:
        mesh = getattr(obj, "data", None)
        if mesh is None or not len(mesh.polygons):
            continue
        slots = [slot.material.name if slot.material else "" for slot in obj.material_slots]
        if len(slots) < 2:
            continue
        count = len(mesh.vertices)
        if not count:
            continue
        co = np.empty(count * 3, dtype=np.float32)
        mesh.vertices.foreach_get("co", co)
        original = mesh.attributes.get(OVERLAP_CO)
        if original is not None and len(original.data) == count:
            original.data.foreach_get("vector", co)
        signature = (count, len(mesh.polygons), tuple(slots),
                     float(co[:3].sum()), float(co[-3:].sum()))
        cached = _COORD_CACHE.get(obj.name)
        if cached is not None and cached[0] == signature:
            groups.extend(cached[1])
            continue
        co3 = np.round(co.reshape(-1, 3), 5)
        polys = len(mesh.polygons)
        loop_total = np.empty(polys, dtype=np.int32)
        mesh.polygons.foreach_get("loop_total", loop_total)
        poly_mat = np.empty(polys, dtype=np.int32)
        mesh.polygons.foreach_get("material_index", poly_mat)
        loop_vert = np.empty(len(mesh.loops), dtype=np.int32)
        mesh.loops.foreach_get("vertex_index", loop_vert)
        owner = np.repeat(np.arange(polys, dtype=np.int32), loop_total)
        by_key = {}
        found_before = len(groups)
        for index, name in enumerate(slots):
            if not name:
                continue
            chosen = np.flatnonzero(poly_mat == index)
            if not chosen.size:
                continue
            verts = np.unique(loop_vert[np.isin(owner, chosen)])
            if not verts.size:
                continue
            # Sort by position, not by vertex index: the copies of one surface
            # live at different indices (PMX duplicates them), so an index-ordered
            # key saw 肌1_s/肌1_w as one group but kept 肌1 apart from both even
            # though all three sit on exactly the same coordinates.
            pts = co3[verts]
            pts = pts[np.lexsort((pts[:, 2], pts[:, 1], pts[:, 0]))]
            key = pts.tobytes()
            by_key.setdefault(key, []).append((len(verts), len(name), name))
        for entry in by_key.values():
            if len(entry) < 2:
                continue
            entry.sort()
            groups.append([name for _size, _length, name in entry])
        _COORD_CACHE[obj.name] = (signature, groups[found_before:])
    return groups


def coplanar_ranks(meshes):
    """{material_name: steps} so stacked layers never land on the same plane again.

    A flat "everything moves by one epsilon" rule cannot separate two overlays
    that lie on each other (肌1_w / 肌1_s are exact duplicates of one another on
    奥黛塔), so each slot gets its position inside its coordinate group as a
    multiplier.  Additive layers are left alone: their plane is deliberately the
    same and they are composited in the shader.
    """
    ranks = {}
    for group in coord_groups(meshes):
        if len(group) < 2 or _additive(group[0]):
            continue
        step = 0
        for name in group[1:]:
            step += 1
            if _additive(name):
                continue
            ranks[name] = max(ranks.get(name, 0), step)
    return ranks


def near_pairs(meshes):
    """{overlay_object: base_object} for X+ meshes that are *not* vertex-identical.

    PMX models often ship the overlay (hair.bmp on 髮+) as its own object whose
    geometry was rebuilt, so the coordinate key in coord_groups() never matches and
    Cycles still interleaves the strands.  Names and a similar bounding box are
    enough: the overlay has to sit on the base, otherwise it is a separate part of
    the model that must not be moved.
    """
    by_name = {obj.name: obj for obj in meshes}
    pairs = {}
    for name, obj in by_name.items():
        if name.startswith(MIRROR_PREFIXES):
            continue
        for suffix in OVERLAY_SUFFIXES:
            if not name.endswith(suffix):
                continue
            base = by_name.get(name[: -len(suffix)])
            if base is None or base is obj or _additive(name):
                break
            try:
                lo, hi = obj.bound_box[0], obj.bound_box[6]
                size = max((hi[i] - lo[i]) for i in range(3)) * max(float(v) for v in obj.scale)
                centre = obj.matrix_world.translation
                other = base.matrix_world.translation
                reach = max(size, max(float(v) for v in base.dimensions))
            except Exception:
                break
            if reach <= 0.0:
                break
            if (centre - other).length > reach * 0.6:
                break
            pairs[name] = base.name
            break
    return pairs


def _epsilon(obj):
    try:
        size = max(float(v) for v in obj.dimensions)
    except Exception:
        size = 0.0
    return max(0.00001, size * 0.0008)


OVERLAP_GROUP = "mmt_overlap_undo"
OVERLAP_CO = "mmt_overlap_co"


def _store_original(mesh, co):
    """Keep the untouched vertex positions so the nudge can be reverted exactly."""
    attribute = mesh.attributes.get(OVERLAP_CO)
    if attribute is None:
        attribute = mesh.attributes.new(name=OVERLAP_CO, type="FLOAT_VECTOR", domain="POINT")
    attribute.data.foreach_set("vector", co)


def _stamp(obj, indices, steps):
    """Remember the nudge in a vertex group so it can be undone exactly later."""
    group = obj.vertex_groups.get(OVERLAP_GROUP)
    if group is None:
        group = obj.vertex_groups.new(name=OVERLAP_GROUP)
    else:
        group.remove(range(len(obj.data.vertices)))
    buckets = {}
    for index, step in zip(indices, steps):
        step = float(step)
        if step > 0.0:
            buckets.setdefault(step, []).append(int(index))
    for step, indices in buckets.items():
        group.add(indices, step, "REPLACE")


def _py_step_map(mesh, slots, ranks, overlay_index):
    """{vertex_index: step} for the nudge, one polygon at a time.

    Reference implementation: the foreach_get path below has to hand back
    exactly these pairs on every Blender build.
    """
    keep = set()
    for polygon in mesh.polygons:
        if polygon.material_index not in overlay_index:
            keep.update(polygon.vertices)
    steps = {}
    for polygon in mesh.polygons:
        name = slots[polygon.material_index] if polygon.material_index < len(slots) else ""
        step = ranks.get(name, 0)
        if not step:
            continue
        for index in polygon.vertices:
            if index in keep:
                continue
            steps[index] = max(steps.get(index, 0), step)
    return steps


def _numpy_step_map(mesh, slots, ranks, overlay_index):
    """foreach_get + numpy version of _py_step_map, or None when unusable.

    The properties are probed by *reading* them, not by a release-number
    branch: a Blender whose polygons or loops cannot be fetched this way (or a
    Python without numpy) drops the caller back to the per-polygon loop with
    the same result.
    """
    if _np is None:
        return None
    np = _np
    polys = len(mesh.polygons)
    loops = len(mesh.loops)
    verts = len(mesh.vertices)
    try:
        poly_mat = np.empty(polys, dtype=np.int32)
        mesh.polygons.foreach_get("material_index", poly_mat)
        poly_total = np.empty(polys, dtype=np.int32)
        mesh.polygons.foreach_get("loop_total", poly_total)
        loop_vert = np.empty(loops, dtype=np.int32)
        mesh.loops.foreach_get("vertex_index", loop_vert)
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return None
    if int(poly_total.sum()) != loops:  # a mesh that does not expose its loops
        return None
    owner = np.repeat(np.arange(polys, dtype=np.int32), poly_total)
    poly_step = np.zeros(polys, dtype=np.int32)
    for index, name in enumerate(slots):
        step = ranks.get(name, 0)
        if step:
            poly_step[poly_mat == index] = step
    spare = ranks.get("", 0)  # polygons past the slot list read as "" in _py_step_map
    if spare:
        poly_step[poly_mat >= len(slots)] = spare
    keep = np.zeros(verts, dtype=bool)
    if loops:
        keep[loop_vert[~np.isin(poly_mat, np.asarray(overlay_index, dtype=np.int32))[owner]]] = True
    vert_step = np.zeros(verts, dtype=np.int32)
    np.maximum.at(vert_step, loop_vert, poly_step[owner])
    if keep.any():
        vert_step[keep] = 0
    picked = np.flatnonzero(vert_step)
    # dict(zip(...)) from the flat lists: iterating numpy scalars per vertex is
    # the most expensive part left of this helper.
    return dict(zip(picked.tolist(), vert_step[picked].tolist()))


def _step_map(mesh, slots, ranks, overlay_index):
    steps = _numpy_step_map(mesh, slots, ranks, overlay_index)
    return _py_step_map(mesh, slots, ranks, overlay_index) if steps is None else steps


def _py_remap_materials(mesh, moves):
    """{slot: slot} applied one polygon at a time; returns the polygon count."""
    changed = 0
    for polygon in mesh.polygons:
        target = moves.get(polygon.material_index)
        if target is not None:
            polygon.material_index = target
            changed += 1
    return changed


def _numpy_remap_materials(mesh, moves):
    """foreach_get/foreach_set version of _py_remap_materials, or None.

    One lookup table over the material indices, so a 60k-face mesh costs a
    single RNA read and one write instead of 60k Python polygon objects.
    """
    if _np is None:
        return None
    np = _np
    polys = len(mesh.polygons)
    if not polys:
        return 0
    try:
        poly_mat = np.empty(polys, dtype=np.int32)
        mesh.polygons.foreach_get("material_index", poly_mat)
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return None
    table = np.full(int(poly_mat.max()) + 1, -1, dtype=np.int32)
    for source, target in moves.items():
        if 0 <= source < table.size:
            table[source] = target
    mapped = table[poly_mat]
    hit = mapped >= 0
    changed = int(hit.sum())
    if changed:
        try:
            mesh.polygons.foreach_set("material_index", np.where(hit, mapped, poly_mat))
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None
    return changed


def offset_overlaps(context, progress=None, coplanar=True, undo=False):
    """Push stacked overlay faces a hair along their normal so Cycles stops z-fighting.

    With ``undo=True`` the same vertices are pulled back by the same amount and the
    per-object marker is cleared, so switching back to EEVEE renders the untouched mesh.

    Nothing is deleted: the overlay keeps its texture and colour, it just stops
    sharing the exact same plane as the layer below it.  The vertex work is done
    with numpy so a 100k-vertex mesh takes milliseconds instead of minutes.
    """
    scene = getattr(context, "scene", context)
    pairs = overlap_pairs()
    meshes = [obj for obj in scene.objects if obj.type == "MESH"]
    object_pairs = near_pairs(meshes)
    ranks = {name: 1 for name in pairs}
    if coplanar:
        for name, base in coplanar_pairs(meshes).items():
            pairs.setdefault(name, base)
            ranks[name] = max(ranks.get(name, 0), 1)
        for name, step in coplanar_ranks(meshes).items():
            ranks[name] = max(ranks.get(name, 0), step)
    if not pairs and not object_pairs:
        return pairs, 0, 0
    try:
        import numpy as np
    except ImportError:
        np = None
    total = len(meshes)
    objects = verts = 0
    for step, obj in enumerate(meshes):
        if progress is not None:
            progress(step, total, obj.name)
        slots = [slot.material.name if slot.material else "" for slot in obj.material_slots]
        overlay_index = [index for index, name in enumerate(slots) if name in pairs]
        whole = obj.name in object_pairs
        if not overlay_index and not whole:
            continue
        marker = float(obj.get("mmt_overlap_offset", 0.0) or 0.0)
        if undo and not marker:
            continue
        if not undo and marker:
            continue
        mesh = obj.data
        if mesh.users > 1:
            obj.data = mesh = mesh.copy()
        delta = _epsilon(obj)
        if whole and not overlay_index:
            if np is None:
                continue
            count = len(mesh.vertices)
            if not count:
                continue
            co = np.empty(count * 3, dtype=np.float32)
            mesh.vertices.foreach_get("co", co)
            nrm = np.empty(count * 3, dtype=np.float32)
            mesh.vertices.foreach_get("normal", nrm)
            if not undo:
                _store_original(mesh, co)
            co += nrm * (-delta if undo else delta)
            if not undo:
                _stamp(obj, np.arange(count), np.ones(count, dtype=np.float32))
            mesh.vertices.foreach_set("co", co)
            mesh.update()
            if undo:
                del obj["mmt_overlap_offset"]
            else:
                obj["mmt_overlap_offset"] = delta
            objects += 1
            verts += count
            continue
        if np is not None:
            count = len(mesh.vertices)
            if not count:
                continue
            co = np.empty(count * 3, dtype=np.float32)
            mesh.vertices.foreach_get("co", co)
            nrm = np.empty(count * 3, dtype=np.float32)
            mesh.vertices.foreach_get("normal", nrm)
            if not undo:
                _store_original(mesh, co)
            loops = len(mesh.loops)
            loop_vert = np.empty(loops, dtype=np.int32)
            mesh.loops.foreach_get("vertex_index", loop_vert)
            polys = len(mesh.polygons)
            poly_mat = np.empty(polys, dtype=np.int32)
            mesh.polygons.foreach_get("material_index", poly_mat)
            poly_total = np.empty(polys, dtype=np.int32)
            mesh.polygons.foreach_get("loop_total", poly_total)
            owner = np.repeat(np.arange(polys, dtype=np.int32), poly_total)
            is_overlay = np.isin(poly_mat[owner], np.asarray(overlay_index, dtype=np.int32))
            if not is_overlay.any():
                continue
            overlay_verts = np.unique(loop_vert[is_overlay])
            base_verts = np.unique(loop_vert[~is_overlay])
            move = np.setdiff1d(overlay_verts, base_verts, assume_unique=True)
            if not move.size:
                continue
            # Each layer moves by its own rank: 肌1_w and 肌1_s share every
            # coordinate, so one shared delta would leave the pair coincident.
            poly_step = np.zeros(polys, dtype=np.int32)
            for index, name in enumerate(slots):
                step = ranks.get(name, 0)
                if step:
                    poly_step[poly_mat == index] = step
            vert_step = np.zeros(count, dtype=np.int32)
            np.maximum.at(vert_step, loop_vert, poly_step[owner])
            move = move[vert_step[move] > 0]
            if not move.size:
                continue
            co3 = co.reshape(-1, 3)
            nrm3 = nrm.reshape(-1, 3)
            if not undo:
                _stamp(obj, move, vert_step[move])
            co3[move] += nrm3[move] * ((delta if not undo else -delta)
                                       * vert_step[move].reshape(-1, 1))
            mesh.vertices.foreach_set("co", co3.ravel())
            moved = int(move.size)
        else:
            steps = _step_map(mesh, slots, ranks, overlay_index)
            if not undo:
                _stamp(obj, list(steps.keys()), [steps[key] for key in steps])
            for index, step in steps.items():
                vertex = mesh.vertices[index]
                vertex.co = vertex.co + vertex.normal * (delta * step * (-1 if undo else 1))
            moved = len(steps)
        if moved:
            mesh.update()
            if undo:
                del obj["mmt_overlap_offset"]
            else:
                obj["mmt_overlap_offset"] = delta
            objects += 1
            verts += moved
    if progress is not None:
        progress(total, total, "")
    return pairs, objects, verts

def toon_nodes(material):
    if material is None or not material.use_nodes or material.node_tree is None:
        return []
    names = {mmt_shading.SHADING_GROUP, GROUP_NAME}
    return [node for node in material.node_tree.nodes
            if node.bl_idname == "ShaderNodeGroup" and node.node_tree is not None
            and node.node_tree.name in names]


_ENGINE_KEY = {"scene": None, "engine": None, "toon": None}

#: Set when retarget() moved the toon nodes onto the Cycles group.  The Cycles
#: group carries its own inputs, so the EEVEE preset does not survive the swap;
#: this flag is what tells the way back to put the preset (and the overlays) back.
_CYCLES_SWAP = {"dirty": False}


def engine_changed(scene=None):
    """Retarget the toon materials when the render engine changes.

    Blender switches engines without touching material node trees, and a tooned
    model that moves from EEVEE to Cycles keeps the EEVEE group (ShaderToRGB is
    meaningless there) until something retargets it.  render_pre covers F12, but
    the viewport never fires it, so this used to be a 1.0 s timer.  It is now
    driven by the ``RenderSettings.engine`` msgbus subscription plus the
    depsgraph watch: the switch is caught in the same frame, and a still scene
    no longer wakes the interpreter.  The two attribute compares below are what
    makes calling this on every event cheap; nothing else runs unless the engine
    or the Cycles Toon toggle actually moved.

    Returns True when a retarget happened.
    """
    scene = scene if scene is not None else getattr(bpy.context, "scene", None)
    if scene is None or getattr(scene, "render", None) is None:
        return False
    key = str(getattr(scene.render, "engine", ""))
    flag = bool(getattr(scene, "mmt_cycles_toon", False))
    if key == _ENGINE_KEY["engine"] and flag == _ENGINE_KEY["toon"]:
        return False
    _ENGINE_KEY["engine"] = key
    _ENGINE_KEY["toon"] = flag
    try:
        if uses_cycles(scene):
            retarget(scene)
        else:
            existing_eevee = bpy.data.node_groups.get(mmt_shading.SHADING_GROUP)
            if existing_eevee is None:
                if not any(g.name.startswith("MikuMikuToon_Cycles") for g in bpy.data.node_groups):
                    return False
                existing_eevee = mmt_shading.shading_group()
            changed = retarget_to(existing_eevee, scene)
            # Restore here, on the engine write itself: a GUI render runs the
            # pre-render hook on the render thread, where writing the node tree is
            # off limits, so this is the only main-thread hook the swap always hits.
            if changed or _CYCLES_SWAP["dirty"]:
                _restore_eevee(scene, changed)
        # The outline hull follows the engine in the same frame: sync_hull()
        # re-enables hulls an older file left hidden and keeps the adaptive
        # group's camera input current.
        from . import mmt_edge
        mmt_edge.sync_hull(scene)
    except Exception as error:
        log("engine switch retarget skipped:", error)
        return False
    return True


def engine_poll():
    """Fallback timer, registered only when the event watch cannot be installed.

    Old Blenders without ``bpy.msgbus.subscribe_rna`` (and a file load that
    dropped the subscription) still need this; every other Blender sees the
    engine change through the events instead.
    """
    engine_changed()
    return 1.0


def _shape_stamp(scene):
    """cheap fingerprint of everything retarget() would look at"""
    parts = [str(getattr(scene.render, "engine", "")), str(bool(getattr(scene, "mmt_cycles_toon", False)))]
    names = []
    for material in bpy.data.materials:
        nodes = toon_nodes(material)
        if not nodes:
            continue
        names.append(material.name)
        names.append("|".join(sorted(str(getattr(node.node_tree, "name", "")) for node in nodes)))
    parts.append(str(len(names)))
    parts.append(str(hash(tuple(names))))
    return " ".join(parts)


def render_pre(scene, *_args):
    """A render in Cycles must never run on the EEVEE group.

    Engine switches and file loads do not touch the material node trees, so a
    model tooned under EEVEE used to render in Cycles with the EEVEE group
    (ShaderToRGB is meaningless there) until the user re-ran the toon operator
    or toggled Cycles Toon.  Retargeting right before the render keeps both
    engines honest: EEVEE is left exactly as it was.
    """
    scene = getattr(scene, "scene", scene)
    if scene is None:
        return
    if mmt_compat.off_main_thread():
        # A GUI render calls this hook on the render job thread; writing node
        # trees, materials or modifiers there is a crash risk (red line 4).  The
        # msgbus / depsgraph watches already retargeted when the engine was
        # written on the main thread, so there is nothing left to repair here.
        return
    try:
        from . import mmt_edge
        mmt_edge.sync_hull(scene)
    except Exception as error:
        log("outline hull sync skipped:", error)
    try:
        attached = mmt_compat.ensure_effects(scene)
        if attached:
            log("compositor effects attached: %d" % attached)
    except Exception as error:
        log("compositor effect sync skipped:", error)
    if uses_cycles(scene):
        stamp = _shape_stamp(scene)
        if stamp == scene.get("mmt_cycles_stamp"):
            pass
        else:
            scene["mmt_cycles_stamp"] = stamp
            retarget(scene)
        if scene.get("mmt_see_mats") and not scene.get("mmt_cycles_eye_warned"):
            scene["mmt_cycles_eye_warned"] = 1
            log("eye-through is EEVEE only: Cycles keeps the hair opaque, so the "
                "fringe still covers the eyes.  Switch the engine to EEVEE, or "
                "turn the eye-through off, to silence this note.")
    else:
        # Switching back from Cycles swaps the group back, but the EEVEE group has
        # different inputs: without re-applying the preset every material renders
        # black.  Only pay for it when a group actually had to be swapped.
        changed = retarget_to(mmt_shading.shading_group(), scene)
        if changed or _CYCLES_SWAP["dirty"]:
            # Either this hook swapped the group (headless render) or the swap
            # happened earlier and the preset still has to be put back.
            _restore_eevee(scene, changed)


def drop_overlays(context, progress=None):
    """Remove a stacked X+ layer instead of nudging it out of the way.

    Cycles resolves coincident surfaces per ray, so an overlay sheet lying on the
    face or the hair wins some rays and loses others -- the texture reads as
    broken however the shader is wired, and a sub-millimetre nudge only trades
    that for sparkle.  The overlay is therefore taken out of the render: whole
    objects are hidden, and an overlay material slot inside a shared mesh hands
    its polygons back to the base slot.  Additive layers (gems, glitter) are left
    alone because they are meant to stack.
    """
    scene = getattr(context, "scene", context)
    meshes = [obj for obj in scene.objects if obj.type == "MESH"]
    by_name = {obj.name: obj for obj in meshes}
    pairs = dict(overlap_pairs())
    for name, base in near_pairs(meshes).items():
        pairs.setdefault(name, base)
    # Also catch coplanar '+' duplicate sheets whose prefix differs slightly
    # from their base slot (e.g. '发sph+' sitting identically on '发' on Raiden),
    # while still keeping non-'+' detail passes intact via _droppable().
    for name, base in coplanar_pairs(meshes).items():
        pairs.setdefault(name, base)
    # Only X+ / X\uff0b sheets are duplicates of the base texture.  Coplanar
    # layers that merely share a footprint (\u808c1_s, \u808c1_w, \u76ee2 ...) are
    # real detail passes -- dropping them erases stockings, arm bands and the
    # pupil highlight -- so they stay and are only nudged by offset_overlaps().
    pairs = {name: base for name, base in pairs.items()
             if _droppable(name)}
    hidden = reassigned = 0
    for name, base in pairs.items():
        if _additive(name) or _additive(base):
            continue
        obj = by_name.get(name)
        if obj is not None and base in by_name and not obj.get("mmt_overlay_hidden"):
            obj.hide_render = True
            obj.hide_viewport = True
            obj["mmt_overlay_hidden"] = True
            hidden += 1
    for obj in meshes:
        slots = [slot.material.name if slot.material else "" for slot in obj.material_slots]
        if len(slots) < 2:
            continue
        mesh = obj.data
        moves = {}
        for index, name in enumerate(slots):
            base = pairs.get(name)
            if not base or base not in slots or _additive(name):
                continue
            target = slots.index(base)
            if target != index:
                moves[index] = target
        if not moves:
            continue
        if float(obj.get("mmt_overlay_slots_done", 0.0) or 0.0):
            continue
        if mesh.users > 1:
            obj.data = mesh = mesh.copy()
        changed = _numpy_remap_materials(mesh, moves)
        if changed is None:
            changed = _py_remap_materials(mesh, moves)
        reassigned += changed
        mesh.update()
        obj["mmt_overlay_slots_done"] = 1.0
    if hidden or reassigned:
        log("stacked overlays dropped (%d object(s), %d polygon(s), %d pair(s))" % (
            hidden, reassigned, len(pairs)))
    return len(pairs), hidden, reassigned


def restore_overlaps(scene):
    """Undo the Cycles-only overlay nudge so EEVEE renders the original mesh again.

    The nudge is read back from the vertex group that offset_overlaps() stamped:
    recomputing the pairs after the move does not work, because the overlay no longer
    shares the plane of the layer below it.
    """
    try:
        import numpy as np
    except ImportError:
        return 0
    objects = verts = 0
    for obj in scene.objects:
        delta = float(obj.get("mmt_overlap_offset", 0.0) or 0.0)
        group = obj.vertex_groups.get(OVERLAP_GROUP) if obj.type == "MESH" else None
        if not delta or group is None:
            continue
        mesh = obj.data
        count = len(mesh.vertices)
        if not count:
            continue
        attribute = mesh.attributes.get(OVERLAP_CO)
        if attribute is None:
            continue
        co = np.empty(count * 3, dtype=np.float32)
        attribute.data.foreach_get("vector", co)
        mesh.vertices.foreach_set("co", co)
        mesh.update()
        mesh.attributes.remove(attribute)
        moved = count
        obj.vertex_groups.remove(group)
        del obj["mmt_overlap_offset"]
        objects += 1
        verts += moved
    if objects:
        log("overlay offset undone (%d object(s), %d vertex/vertices)" % (objects, verts))
    return objects


def _swap_node_tree(node, target):
    """Swap ShaderNodeGroup.node_tree while preserving links & Face SDF/material values by socket name."""
    if node.node_tree is target:
        return False
    tree = node.id_data
    saved_links = []
    saved_vals = {}
    preserve_vals = (
        mmt_shading.FACE_SDF_USE,
        mmt_shading.HEAD_FORWARD,
        mmt_shading.HEAD_RIGHT,
        mmt_shading.SHADOW_MASK_SOCKET,
        mmt_shading.SHADOW_WARMTH_SOCKET,
        mmt_shading.SURFACE_PBR_SOCKET,
        "Brightness",
        "Hue",
        "Contrast",
        "Specular Strength",
        "Specular Sharpness",
        "Specular Color",
        "Outline Color",
        "Outline Width",
        "Outline Strength",
        "Detail Strength",
        "Detail Sharpness",
        "Detail Color",
        "Alpha",
        "Base Alpha",
        mmt_shading.RIM_LIGHT_MASK,
        mmt_shading.SHADOW_SSS,
    )
    for sock in node.inputs:
        if sock.is_linked:
            saved_links.append((sock.name, [lnk.from_socket for lnk in sock.links]))
        elif sock.name in preserve_vals:
            try:
                v = sock.default_value
                saved_vals[sock.name] = tuple(v) if hasattr(v, "__len__") else float(v)
            except Exception:
                pass
    saved_outs = []
    for sock in node.outputs:
        if sock.is_linked:
            saved_outs.append((sock.name, [lnk.to_socket for lnk in sock.links]))

    node.node_tree = target

    if tree is not None:
        # Blender's node_tree assignment remaps links by socket identifier/index,
        # which can miswire EEVEE's Face SDF (Socket_18) onto Cycles' Lit Color
        # (Socket_18). Clear index-remapped input links and restore strictly by name.
        for sock in node.inputs:
            for lnk in list(sock.links):
                tree.links.remove(lnk)
        for sname, from_socks in saved_links:
            dst = node.inputs.get(sname)
            if dst is None:
                continue
            for src_s in from_socks:
                try:
                    tree.links.new(src_s, dst)
                except Exception:
                    pass
        for sname, to_socks in saved_outs:
            src_s = node.outputs.get(sname)
            if src_s is None:
                continue
            existing = {lnk.to_socket for lnk in src_s.links}
            for dst in to_socks:
                if dst not in existing:
                    try:
                        tree.links.new(src_s, dst)
                    except Exception:
                        pass
    for sname, val in saved_vals.items():
        dst = node.inputs.get(sname)
        if dst is not None and not dst.is_linked:
            try:
                dst.default_value = val
            except Exception:
                pass
    return True


def retarget(context):
    scene = getattr(context, "scene", context)
    target = pick_group(scene)
    changed = 0
    for material in bpy.data.materials:
        for node in toon_nodes(material):
            if _swap_node_tree(node, target):
                changed += 1
    if changed:
        _CYCLES_SWAP["dirty"] = True
        log("toon group retargeted to %r for %s (%d nodes)" % (
            target.name, getattr(scene.render, "engine", "?"), changed))
    if target is not None and target.name == GROUP_NAME:
        sync_scene(scene, target)
    # Cycles ignores use_backface_culling, so an outline hull built by an older
    # version still renders as an opaque shell over the whole model. The cull
    # has to live in the shader; repair such materials as soon as we are here.
    try:
        from . import mmt_edge
        repaired = mmt_edge.repair_culls()
        # T7: files tooned by the previous release carry a Solidify hull.  The
        # adaptive group is idempotent, so this upgrades them once and does
        # nothing on the next load.
        upgraded = mmt_edge.upgrade()
    except Exception as error:
        log("outline cull repair skipped:", error)
        repaired = 0
        upgraded = 0
    if repaired:
        log("outline cull installed on %d edge material(s)" % repaired)
    if upgraded:
        log("adaptive outline installed on %d hull(s)" % upgraded)
    # Eye-through is an AOV chain and a re-toon drops the writer nodes, so the
    # compositor reads black passes forever.  repair_eye_aov itself enforces the
    # two safety rules (passes still declared, preview on), so an off switch
    # stays off; the call simply has to exist on the Cycles path.
    try:
        restored = repair_eye_aov(scene)
    except Exception as error:
        log("eye-through AOV repair skipped:", error)
        restored = 0
    if restored:
        log("eye-through AOV writers reinstated (%r)" % (restored,))
    # Stacked overlays cover the exact same planes as the layer below them.  A
    # rasteriser (EEVEE) settles that by draw order, but Cycles resolves
    # coincident surfaces per ray, so 颜+ / 髮+ / 肌1_w / 肌1_s flicker, bleed or
    # vanish.  Nudging them along their normal is the only fix that keeps the
    # texture; it lives here, on the Cycles path only, so the EEVEE look is
    # untouched.
    try:
        _pairs, dropped_objects, dropped_polys = drop_overlays(context)
    except Exception as error:
        log("overlay drop skipped:", error)
    else:
        if dropped_objects or dropped_polys:
            log("stacked overlays dropped (%d object(s), %d polygon(s), %d pair(s))" % (
                dropped_objects, dropped_polys, _pairs))
    return changed



def eye_store(context):
    """Seed the eye-through material names without a selection.

    write_masks() drives the AOV writers from the material store, and that
    store is only filled by "Match Materials" from the *selection* -- empty in
    a background render, and empty again after a re-toon done on a partially
    selected model.  When the slots are still blank, recognise them from the
    materials that actually carry a toon group, so the masks can be written on
    the Cycles path without the user pressing anything first.
    """
    from . import mmt_names
    scene = getattr(context, "scene", context)
    if scene is None:
        return None
    store = mmt_names.props(context)
    if store is None:
        return None
    keys = ("face_mat", "eye_mat", "brow_mat", "lash_mat")
    if any(getattr(store, key, "") for key in keys):
        return store
    watched = (mmt_shading.SHADING_GROUP, GROUP_NAME)
    meshes, seen = [], set()
    for obj in getattr(scene, "objects", ()):
        if obj.type != "MESH" or obj.name in seen:
            continue
        for slot in obj.material_slots:
            material = slot.material
            if material is None or not material.use_nodes or material.node_tree is None:
                continue
            if any(node.bl_idname == "ShaderNodeGroup" and node.node_tree is not None
                   and node.node_tree.name in watched for node in material.node_tree.nodes):
                seen.add(obj.name)
                meshes.append(obj)
                break
    if not meshes:
        return store
    try:
        mmt_names.match_materials(context, meshes=meshes)
        log("eye-through names seeded from %d tooned mesh(es)" % len(meshes))
    except Exception as error:
        log("cannot seed the eye-through material names: %s" % error)
    return store


def repair_eye_aov(scene):
    """Eye-through is an AOV chain: the compositor reads passes the *materials*
    have to write.  A re-toon drops those writer nodes (they are not named
    mmt_*), while the view layer keeps the passes and the compositor keeps the
    see-through group, so the masks stay black forever.  Put the writers back
    whenever the passes are declared but nothing writes them."""
    from . import mmt_seethrough
    context = bpy.context
    layer = getattr(context, "view_layer", None) if context is not None else None
    if layer is None:
        return 0
    try:
        declared = {item.name for item in layer.aovs} & set(mmt_seethrough.AOV_NAMES)
    except Exception:
        return 0
    if not declared:
        return 0
    # An off switch must stay off: the passes can stay declared long after the
    # user disabled the preview, and rebuilding the masks would silently turn
    # the hair/eye transparency back on behind their back.
    if not mmt_seethrough.preview_on(scene):
        return 0
    eye_store(context)
    for material in bpy.data.materials:
        if not material.use_nodes or material.node_tree is None:
            continue
        for node in material.node_tree.nodes:
            if node.bl_idname == "ShaderNodeOutputAOV" and node.aov_name in declared:
                return 0
    try:
        return sum(mmt_seethrough.write_masks(context))
    except Exception as error:
        log("eye-through AOV repair skipped:", error)
        return 0

def toggle_changed(scene, context=None):
    if not bpy:
        return 0
    if not bool(getattr(scene, "mmt_cycles_toon", False)):
        changed = retarget_to(mmt_shading.shading_group(), scene)
        if changed or _CYCLES_SWAP["dirty"]:
            _restore_eevee(scene, changed)
        log("cycles toon off, %d node(s) back on the EEVEE group" % changed)
        return None
    if not uses_cycles(scene):
        log("cycles toon is on but the render engine is %r, the EEVEE group stays"
            % getattr(scene.render, "engine", "?"))
        return None
    changed = retarget(scene)
    log("cycles toon on: %d node(s) on %r" % (changed, GROUP_NAME))
    return None


def _restore_eevee(scene, changed=0):
    """Put back what the Cycles group swap took away.

    Moving a material from the Cycles group to the EEVEE group rebuilds the group
    node inputs, so every preset value falls back to the group default and the
    material reads black.  The overlay sheets are also still nudged, because the
    offset was only ever needed by the ray tracer.  Both are undone once per
    switch, and the log line is printed only when something actually changed.
    """
    from . import mmt_materials
    undone = restore_overlaps(scene)
    applied = failed = 0
    for material in bpy.data.materials:
        if not toon_nodes(material):
            continue
        try:
            if mmt_materials.apply_preset(material, 0):
                applied += 1
        except Exception as error:
            failed += 1
            log("toon preset restore failed for %r: %s" % (material.name, error))
    try:
        mmt_shading.apply_face_mask(scene)
    except Exception:
        pass
    _CYCLES_SWAP["dirty"] = False
    if changed or undone or applied:
        log("toon materials restored for EEVEE (%d group(s), %d preset(s), %d overlay(s) undone%s)"
            % (changed, applied, undone, "" if not failed else ", %d failed" % failed))
    return applied


def retarget_to(target, scene):
    changed = 0
    for material in bpy.data.materials:
        for node in toon_nodes(material):
            if _swap_node_tree(node, target):
                changed += 1
    return changed


def log_state(scene):
    log("engine = %s, toon group = %r" % (getattr(scene.render, "engine", "?"),
                                          build_group().name if uses_cycles(scene)
                                          else mmt_shading.SHADING_GROUP))

