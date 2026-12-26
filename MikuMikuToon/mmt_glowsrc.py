import bpy

from . import mmt_compat, mmt_seethrough


AOV_NAME = "MMT_GlowSource"

SOURCE_GROUP = "MikuMikuToon_GlowSource"
PREFIX = "MMT_GLOW"
NODE_NAME = "%s_source" % PREFIX
NODE_WRITER = "mmt_glow_aov"

PROP_CHARACTER = "mmt_glow_character"
PROP_COLOUR = "mmt_glow_colour"
PROP_BRIGHT = "mmt_glow_brightness"
PROP_LIVE = "mmt_glow_live"
COUPLING_FLAG = "mmt_glow_coupling"


DEFAULT_CHARACTER = 1.0
DEFAULT_COLOUR = (1.0, 0.985, 0.94, 1.0)


INPUTS = (
    ("Source", "NodeSocketColor"),
    ("Character", "NodeSocketFloat"),
    ("Colour", "NodeSocketColor"),
)


EDGE_PREFIX = "mmd_edge."

EXCLUDED_PREFIXES = (EDGE_PREFIX,)


def _layers(scene):
    return list(getattr(scene, "view_layers", ()) or ())


def ensure_aov(scene):
    written = 0
    for layer in _layers(scene):
        aovs = getattr(layer, "aovs", None)
        if aovs is None:
            continue
        if any(item.name == AOV_NAME for item in aovs):
            continue
        try:
            item = aovs.add()
            item.name = AOV_NAME
            item.type = "COLOR"
            written += 1
        except Exception as error:
            print("[MikuMikuToon] could not add the glow AOV on layer %s: %s" % (layer.name, error))
    try:
        from . import mmt_shading
        if hasattr(mmt_shading, "sync_glow_light_color"):
            mmt_shading.sync_glow_light_color(scene, force=True)
            written = max(written, 1)
    except Exception:
        pass
    return written


def excluded(material):
    name = getattr(material, "name", "") or ""
    return any(name.startswith(prefix) for prefix in EXCLUDED_PREFIXES)


def _texture(tree, depth=0):
    if tree is None or depth > 3:
        return None
    images = []
    for node in tree.nodes:
        if node.bl_idname == "ShaderNodeTexImage" and node.image is not None:
            label = (node.label or "").lower()
            name = (node.name or "").lower()
            if "base" in label or "diffuse" in label or "albedo" in label or "mmd_base" in name:
                return node.outputs["Color"]
            images.append(node.outputs["Color"])
        elif node.bl_idname == "ShaderNodeGroup" and node.node_tree is not None:
            found = _texture(node.node_tree, depth + 1)
            if found is not None:
                return found
    return images[0] if images else None


def _colours(material):
    found = _texture(getattr(material, "node_tree", None))
    if found is not None:
        return found
    colour = getattr(material, "diffuse_color", None)
    if colour is None:
        return None
    value = tuple(float(item) for item in colour)
    if max(value[:3]) <= 1e-4:
        value = (1.0, 1.0, 1.0, 1.0)
    return value


PROP_BLEND = "mmt_glow_blend"


def _is_opaque(material):
    tree = getattr(material, "node_tree", None)
    if tree is None:
        return True
    alpha = mmt_compat.socket_in(tree, "Alpha", None)
    for node in tree.nodes:
        if node.bl_idname == "ShaderNodeGroup" and node.node_tree is not None:
            socket = mmt_compat.socket_in(node, "Alpha", None)
            if socket is not None:
                if socket.is_linked:
                    return False
                try:
                    return float(socket.default_value) >= 0.999
                except Exception:
                    return False
    if alpha is not None:
        if alpha.is_linked:
            return False
        try:
            return float(alpha.default_value) >= 0.999
        except Exception:
            return False
    return True


def _ensure_writes(material):
    # 3.6.12: never rewrite surface_render_method. 3.6.11 forced BLENDED ->
    # DITHERED here, and on EEVEE that drops the sorted alpha blend (hashed
    # alpha, shadow casting), so the white hair rendered black. The glow plate
    # does not need an opaque material: stay a deliberate no-op.
    return False


def restore_blends():
    restored = 0
    for material in bpy.data.materials:
        method = material.get(PROP_BLEND)
        if not method:
            continue
        try:
            material.surface_render_method = method
            del material[PROP_BLEND]
            restored += 1
        except Exception:
            continue
    return restored

try:
    import numpy as _np
except ImportError:  # numpy ships with Blender, but never depend on it
    _np = None


NUMPY_OK = _np is not None

#: how many calls went through each implementation (tests read this)
_PATH_COUNTS = {"numpy": 0, "python": 0}

_NO_NUMPY = object()


def _average_colour_fast(image, samples=24):
    """The same sampled brightest-quarter mean, read with one buffer copy.

    `image.pixels[:]` builds a tuple of every float in the image (33.5M for a
    4K map); `foreach_get` fills a numpy buffer instead, and the sampling,
    alpha test, luma sort and mean all stay in C.  Returns _NO_NUMPY when numpy
    cannot do the job, so the loop below stays the one fallback path.
    """
    np = _np
    if np is None:
        return _NO_NUMPY
    try:
        width, height = image.size
        width, height = int(width), int(height)
    except Exception:
        return _NO_NUMPY
    if not width or not height:
        return None
    count = width * height
    pixels = getattr(image, "pixels", None)
    if pixels is None:
        return _NO_NUMPY
    try:
        buf = np.empty(count * 4, dtype=np.float32)
        getter = getattr(pixels, "foreach_get", None)
        if getter is not None:
            getter(buf)
        else:
            buf = np.asarray(pixels[:], dtype=np.float32)
    except Exception:
        return _NO_NUMPY
    if buf.size < 4:
        return None
    step = max(1, count // (samples * samples))
    stride = 4 * step
    taken = (buf.size - 4) // stride + 1
    if taken <= 0:
        return None
    picks = buf[np.arange(taken, dtype=np.int64)[:, None] * stride
                + np.arange(4, dtype=np.int64)]
    picks = picks[picks[:, 3] >= 0.5]
    if picks.shape[0] == 0:
        return None
    red = picks[:, 0].astype(np.float64)
    green = picks[:, 1].astype(np.float64)
    blue = picks[:, 2].astype(np.float64)
    luma = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    # lexsort keeps the old tuple sort order: luma first, then red, green, blue
    order = np.lexsort((blue, green, red, luma))
    top = order[int(luma.size * 0.75):]
    if top.size == 0:
        top = order[-1:]
    return (float(red[top].mean()), float(green[top].mean()),
            float(blue[top].mean()), 1.0)


def _average_colour(image, samples=24):
    if _np is not None:
        try:
            colour = _average_colour_fast(image, samples)
        except Exception:
            colour = _NO_NUMPY
        if colour is not _NO_NUMPY:
            _PATH_COUNTS["numpy"] += 1
            return colour
    _PATH_COUNTS["python"] += 1
    return _average_colour_python(image, samples)


def _average_colour_python(image, samples=24):
    try:
        width, height = image.size
        if not width or not height:
            return None
        pixels = image.pixels[:]
    except Exception:
        return None
    if not pixels:
        return None
    step = max(1, (width * height) // (samples * samples))
    picked = []
    for index in range(0, len(pixels) - 3, 4 * step):
        red, green, blue, alpha = pixels[index:index + 4]
        if alpha < 0.5:
            continue
        picked.append((0.2126 * red + 0.7152 * green + 0.0722 * blue, red, green, blue))
    if not picked:
        return None
    picked.sort()
    top = picked[int(len(picked) * 0.75):] or picked[-1:]
    count = len(top)
    return (sum(item[1] for item in top) / count,
            sum(item[2] for item in top) / count,
            sum(item[3] for item in top) / count, 1.0)


def _material_colour(material):
    cached = material.get("mmt_glow_source_colour")
    if cached is not None:
        return tuple(cached)
    tree = getattr(material, "node_tree", None)
    socket = _texture(tree) if tree is not None else None
    colour = None
    if socket is not None:
        image = getattr(socket.node, "image", None)
        if image is not None:
            colour = _average_colour(image)
    if colour is None:
        value = tuple(float(item) for item in getattr(material, "diffuse_color", (1, 1, 1, 1)))
        colour = value if max(value[:3]) > 1e-4 else (1.0, 1.0, 1.0, 1.0)
    try:
        material["mmt_glow_source_colour"] = list(colour)
    except Exception:
        pass
    return colour


def sync_materials(scene=None):
    added = removed = 0
    for material in bpy.data.materials:
        tree = getattr(material, "node_tree", None)
        if not getattr(material, "use_nodes", False) or tree is None:
            continue
        node = next((item for item in tree.nodes
                     if item.bl_idname == "ShaderNodeOutputAOV" and item.aov_name == AOV_NAME), None)
        if excluded(material):
            if node is not None:
                tree.nodes.remove(node)
                removed += 1
            continue
        if node is None:
            node = tree.nodes.new("ShaderNodeOutputAOV")
            node.name = NODE_WRITER
            node.label = "MMT Glow Source"
            node.aov_name = AOV_NAME
            node.location = (520, -380)
            added += 1
        elif not node.name.startswith("mmt_"):
            # a writer written by an older build is named MMT_GlowSource_aov and
            # mmt_materials.drop_other_nodes() keeps only the mmt_ prefix, so a
            # re-toon silently deleted it and the glow source went black outside
            # the one texture that still had a writer.  Rename it on sight.
            node.name = NODE_WRITER
        colour = mmt_compat.socket_in(node, "Color", None)
        if colour is None:
            continue
        value = _material_colour(material)
        try:
            colour.default_value = value
        except Exception:
            continue
        _ensure_writes(material)

    for group in bpy.data.node_groups:
        stale = [item for item in getattr(group, "nodes", ())
                 if item.bl_idname == "ShaderNodeOutputAOV" and item.aov_name == AOV_NAME]
        for item in stale:
            group.nodes.remove(item)
            removed += 1
    return added, removed


def _writer(tree):
    return next((item for item in tree.nodes
                 if item.bl_idname == "ShaderNodeOutputAOV" and item.aov_name == AOV_NAME), None)


def coverage():
    """(materials that write the glow source, materials that do not)"""
    have = missing = 0
    for material in bpy.data.materials:
        tree = getattr(material, "node_tree", None)
        if not getattr(material, "use_nodes", False) or tree is None:
            continue
        if excluded(material):
            continue
        if _writer(tree) is not None:
            have += 1
        else:
            missing += 1
    return have, missing


def sync(scene=None):
    """declare the glow AOV and give every material a writer (idempotent)"""
    if scene is None:
        scene = getattr(bpy.context, "scene", None)
    declared = ensure_aov(scene) if scene is not None else 0
    added, removed = sync_materials(scene)
    return declared, added, removed


def _repair(scene):
    # 3.6.12: the EEVEE glow reads the render layer again (the 3.6.10 wiring), so
    # the per material AOV plate must not be re-attached here. Only heal files
    # that 3.6.11 already saved with a forced DITHERED blend method.
    return 0, restore_blends()


def build_group():
    group = bpy.data.node_groups.get(SOURCE_GROUP)
    if group is not None:
        names = [item.name for item in group.interface.items_tree]
        if "Glow" in names and names.count("Source") == 1:
            return group

        bpy.data.node_groups.remove(group)
    group = bpy.data.node_groups.new(SOURCE_GROUP, "CompositorNodeTree")
    interface = group.interface
    for name, kind in INPUTS:
        socket = interface.new_socket(name=name, in_out="INPUT", socket_type=kind)
        if kind == "NodeSocketFloat":
            socket.default_value = DEFAULT_CHARACTER
        else:
            socket.default_value = (*DEFAULT_COLOUR,)
    interface.new_socket(name="Glow", in_out="OUTPUT", socket_type="NodeSocketColor")

    nodes, links = group.nodes, group.links
    source = nodes.new("NodeGroupInput")
    source.location = (-620, 0)
    sink = nodes.new("NodeGroupOutput")
    sink.location = (420, 0)

    def grab(name):

        return mmt_compat.socket_out(source, name, None)

    scale = _scalar_colour(nodes, "character", "brightness x", (-420, -120))
    for item in scale.inputs:
        if item.type == "VALUE":
            links.new(grab("Character"), item)

    lit, lit_a, lit_b, lit_out = mmt_compat.mix_node(group, "MULTIPLY", 1.0)
    lit.name = "%s_brightness" % PREFIX
    lit.location = (-220, 60)
    links.new(grab("Source"), lit_a)
    links.new(mmt_compat.socket_out(scale, None, None), lit_b)

    tint, tint_a, tint_b, tint_out = mmt_compat.mix_node(group, "MULTIPLY", 1.0)
    tint.name = "%s_colour" % PREFIX
    tint.label = "x glow colour"
    tint.location = (0, 60)
    links.new(lit_out, tint_a)
    links.new(grab("Colour"), tint_b)

    out = mmt_compat.socket_in(sink, "Glow", None) or sink.inputs[0]
    links.new(tint_out, out)
    return group


def _scalar_colour(nodes, name, label, location):
    node = mmt_compat.new_node(nodes, "CompositorNodeCombineColor", "ShaderNodeCombineColor")
    node.name = "%s_%s" % (PREFIX, name)
    node.label = label
    node.location = location
    if mmt_compat.has(node, "mode"):
        try:
            node.mode = "RGB"
        except Exception:
            pass
    return node


def source_node(tree):
    return next((node for node in tree.nodes if node.name == NODE_NAME), None)


def _aov_socket(layers):
    if layers is None:
        return None
    for item in getattr(layers, "outputs", ()):
        if item.name == AOV_NAME:
            return item
    return None


def _emit_socket(layers):
    if layers is None:
        return None
    for name in ("Emit", "Emission"):
        socket = layers.outputs.get(name)
        if socket is not None:
            return socket
    return None


def attach(tree, layers, glow):
    node = source_node(tree)
    if node is None:
        node = tree.nodes.new("CompositorNodeGroup")
        node.name = NODE_NAME
        node.label = "MikuMikuToon Glow Source"
        node.location = (-260, -260)
    node.node_tree = build_group()

    feed = _aov_socket(layers) or _emit_socket(layers)
    if feed is None and layers is not None:
        # last resort: the beauty pass, so the glow never loses its source
        feed = layers.outputs.get("Image")
    source_socket = mmt_compat.socket_in(node, "Source", None)
    if feed is not None and source_socket is not None:
        for link in list(source_socket.links):
            tree.links.remove(link)
        tree.links.new(feed, source_socket)

    emission = mmt_compat.socket_in(glow, "Emission", "RGBA") or mmt_compat.socket_in(glow, "Emission")
    if emission is not None:
        for link in list(emission.links):
            tree.links.remove(link)
        tree.links.new(mmt_compat.socket_out(node, "Glow", None), emission)
    return node


def remove(tree):
    node = source_node(tree)
    if node is not None:
        tree.nodes.remove(node)
        return True
    return False


def value(colour):
    return max(float(colour[0]), float(colour[1]), float(colour[2]))


def _busy(scene):
    return bool(scene.get(COUPLING_FLAG))


def _guard(scene, body):
    scene[COUPLING_FLAG] = 1
    try:
        body()
    finally:
        scene[COUPLING_FLAG] = 0


def _colour_changed(self, context):
    scene = getattr(context, "scene", None) if context is not None else None
    if scene is None or _busy(scene):
        return
    level = max(0.0, min(4.0, value(self.mmt_glow_colour)))
    _guard(scene, lambda: setattr(scene, PROP_BRIGHT, level))
    _changed(scene)


def _brightness_changed(self, context):
    scene = getattr(context, "scene", None) if context is not None else None
    if scene is None or _busy(scene):
        return
    try:
        apply_values(scene)
        from . import mmt_glow
        mmt_glow.sync_cycles_glow(scene)
    except Exception as error:
        print("[MikuMikuToon] glow brightness update failed: %s" % error)


def _live_changed(self, context):
    scene = getattr(context, "scene", None) if context is not None else None
    if scene is None:
        return
    try:
        mmt_seethrough.apply_live_preview(context, bool(self.mmt_glow_live))
    except Exception as error:
        print("[MikuMikuToon] cannot switch the live preview: %s" % (error,))


def _changed(scene, context=None):
    try:
        apply_values(scene)
    except Exception as error:
        print("[MikuMikuToon] could not update the glow source values: %s" % (error,))


def register_props():
    scene = bpy.types.Scene
    scene.mmt_glow_live = bpy.props.BoolProperty(
        name="Live Preview",
        description="Show the glow in the 3D view while you work (view only, the render is unchanged)",
        default=False, update=_live_changed)
    scene.mmt_glow_brightness = bpy.props.FloatProperty(
        name="Glow Brightness",
        description="Overall glow brightness; 0 mutes the glow but keeps the colours",
        default=1.0, min=0.0, max=4.0, update=_brightness_changed)
    scene.mmt_glow_character = bpy.props.FloatProperty(
        name="Glow Brightness (legacy)",
        description="Old knob, kept so older files keep loading",
        default=DEFAULT_CHARACTER, min=0.0, max=4.0, update=_changed)
    scene.mmt_glow_colour = bpy.props.FloatVectorProperty(
        name="Glow Colour", description="Overall glow colour; only the glow is tinted, the character is untouched",
        default=DEFAULT_COLOUR, size=4, subtype="COLOR", min=0.0, max=4.0,
        update=_colour_changed)


def unregister_props():
    scene = bpy.types.Scene
    for name in (PROP_CHARACTER, PROP_COLOUR, PROP_BRIGHT, PROP_LIVE,
                 "mmt_glow_outline", "mmt_glow_outline_colour"):
        if hasattr(scene, name):
            delattr(scene, name)


def apply_values(scene, node=None):
    if node is None:
        node = glow_node(scene)
    if node is None:
        return 0
    try:
        _repair(scene)
    except Exception as error:
        print("[MikuMikuToon] glow source coverage repair failed: %s" % (error,))
    wanted = (
        ("Brightness", float(getattr(scene, "mmt_glow_brightness", 1.0))),
        ("Tint", tuple(getattr(scene, PROP_COLOUR, DEFAULT_COLOUR))),
    )
    written = 0
    for name, value in wanted:
        socket = mmt_compat.socket_in(node, name, None)
        if socket is None:
            continue
        try:
            socket.default_value = value
            written += 1
        except Exception:
            continue
    try:
        from . import mmt_shading
        if hasattr(mmt_shading, "sync_glow_light_color"):
            mmt_shading.sync_glow_light_color(scene, force=True)
            written = max(written, 1)
    except Exception:
        pass
    return written


def cleanup(scene):
    tree = mmt_compat.existing_tree(scene)
    if tree is not None:
        for node in list(tree.nodes):
            if node.name == NODE_NAME:
                tree.nodes.remove(node)
    layers = _layers(scene)
    if layers is not None:
        for item in list(getattr(layers, "aovs", [])):
            if item.name == AOV_NAME:
                try:
                    layers.aovs.remove(item)
                except Exception:
                    pass
    for material in bpy.data.materials:
        if material.get(PROP_BLEND) is not None:
            try:
                material.surface_render_method = material[PROP_BLEND]
            except Exception:
                pass
            try:
                del material[PROP_BLEND]
            except Exception:
                pass
        tree = getattr(material, "node_tree", None)
        if tree is None:
            continue
        for node in [item for item in tree.nodes
                     if item.bl_idname == "ShaderNodeOutputAOV" and item.aov_name == AOV_NAME]:
            tree.nodes.remove(node)


def glow_node(scene):
    tree = mmt_compat.existing_tree(scene)
    if tree is None:
        return None
    for node in tree.nodes:
        if node.name == "MMT_GLOW_group":
            return node
    return None


def draw(layout):
    box = layout.box()
    box.label(text="Glow colour / brightness", icon="COLOR")
    box.prop(bpy.context.scene, PROP_COLOUR, text="Colour")
    if hasattr(bpy.context.scene, "mmt_glow_follow_light"):
        box.prop(bpy.context.scene, "mmt_glow_follow_light", text="Glow Follows Light Color")
    box.prop(bpy.context.scene, PROP_BRIGHT, text="Brightness")
    box.prop(bpy.context.scene, "mmt_glow_threshold", text="Threshold")
    box.label(text="threshold: only pixels brighter than this glow", icon="INFO")
    box.prop(bpy.context.scene, PROP_LIVE, text="Live Preview (show it in the 3D view)")



def opaque_fix(context=None):
    import bpy as _bpy
    from . import mmt_names as _names
    changed = 0
    hair = set()
    try:
        store = _names.props(context) if context is not None else None
        if store is not None:
            for key in ("hair_mat", "fohair_mat", "hair_edge_mat", "fohair_edge_mat"):
                name = getattr(store, key, "")
                if name:
                    hair.add(name)
    except Exception:
        pass
    for material in _bpy.data.materials:
        if getattr(material, "surface_render_method", "") != "BLENDED":
            continue
        alpha = None
        if material.use_nodes:
            output = next((n for n in material.node_tree.nodes
                           if n.bl_idname == "ShaderNodeOutputMaterial"), None)
            if output is not None and output.inputs["Surface"].is_linked:
                source = output.inputs["Surface"].links[0].from_node
                if source.bl_idname == "ShaderNodeGroup":
                    socket = source.inputs.get("Alpha")
                    if socket is not None:
                        alpha = socket
        if alpha is None or alpha.is_linked or float(alpha.default_value) < 0.999:
            continue
        try:
            if material.name in hair:
                if not material.use_transparency_overlap:
                    material.use_transparency_overlap = True
                    changed += 1
            else:
                material.surface_render_method = "DITHERED"
                changed += 1
        except Exception:
            continue
    if changed:
        print("[MikuMikuToon] opaque fix: %d materials were forced opaque" % changed)
    return changed
