import bpy


def version():
    try:
        return tuple(int(part) for part in bpy.app.version)
    except Exception:
        return (0, 0, 0)


BLENDER_VERSION = version()


def off_main_thread():
    try:
        return not bool(bpy.app.background)
    except Exception:
        return False


def _has_rna_property(cls, attr):
    try:
        return cls.bl_rna.properties.get(attr) is not None
    except Exception:
        return False


EEVEE_NAMES = ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE")


def eevee_here():
    """The EEVEE engine name this Blender understands, or "" when it has none."""
    prop = bpy.types.RenderSettings.bl_rna.properties.get("engine")
    if prop is None:
        return ""
    try:
        names = [item.identifier for item in prop.enum_items]
    except Exception:
        names = []
    if "BLENDER_EEVEE_NEXT" in names:
        return "BLENDER_EEVEE_NEXT"
    if "BLENDER_EEVEE" in names:
        return "BLENDER_EEVEE"
    return ""


def fix_engine(scene):
    """A .blend saved by another Blender version can name an EEVEE this build does not have."""
    if scene is None:
        return None
    current = str(getattr(scene.render, "engine", "") or "")
    if current not in EEVEE_NAMES:
        return None
    wanted = eevee_here()
    if not wanted or wanted == current:
        return None
    try:
        scene.render.engine = wanted
    except TypeError:
        return None
    log("the file asked for the '%s' engine, this Blender only has %s - switched" % (current, wanted))
    return wanted


def _scene_supports(attr):
    scene = getattr(bpy.context, "scene", None)
    if scene is not None:
        try:
            return hasattr(scene, attr)
        except Exception:
            pass
    return _has_rna_property(bpy.types.Scene, attr)


def _can_make_node(bl_idname):
    try:
        tree = bpy.data.node_groups.new("mmt_probe_tmp", "CompositorNodeTree")
    except Exception:
        return False
    try:
        tree.nodes.new(bl_idname)
        return True
    except Exception:
        return False
    finally:
        try:
            bpy.data.node_groups.remove(tree)
        except Exception:
            pass


HAS_COMPOSITING_GROUP = _scene_supports("compositing_node_group")


HAS_COMPOSITOR_EFFECTS = _scene_supports("compositor_effects")


TREE_API = ("compositor_effects" if HAS_COMPOSITOR_EFFECTS else
            ("compositing_node_group" if HAS_COMPOSITING_GROUP else "use_nodes"))


HAS_LEGACY_MIX = _can_make_node("CompositorNodeMixRGB")

HAS_TREE_INTERFACE = _has_rna_property(bpy.types.CompositorNodeTree, "interface")


def has(obj, name):
    properties = getattr(getattr(obj, "bl_rna", None), "properties", None)
    if properties is not None:
        try:
            return properties.get(name) is not None
        except Exception:
            pass
    try:
        return hasattr(obj, name)
    except Exception:
        return False


def set_value(node, name, value):
    if has(node, name):
        try:
            setattr(node, name, value)
            return True
        except Exception:
            pass
    socket = socket_in(node, name)
    return set_socket(node, name, value) if socket is not None else False


def set_socket(node, name, value):
    socket = socket_in(node, name)
    if socket is None:
        return False
    if not _fits(socket, value):
        return False
    try:
        socket.default_value = value
        return True
    except Exception:
        return False


def _fits(socket, value):
    kind = getattr(socket, "type", "")
    if kind == "VALUE":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "INT":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "BOOLEAN":
        return isinstance(value, bool)
    if kind in ("RGBA", "VECTOR"):
        return isinstance(value, (tuple, list))
    return False


def socket_in(node, name, kind=None):
    for socket in getattr(node, "inputs", ()):
        if socket.name == name and (kind is None or socket.type == kind):
            return socket
    return None


def socket_out(node, name=None, kind="RGBA"):
    for socket in getattr(node, "outputs", ()):
        if (name is None or socket.name == name) and (kind is None or socket.type == kind):
            return socket
    return None


def socket_like(node, names, kind=None, from_inputs=True):
    group = getattr(node, "inputs" if from_inputs else "outputs", ())
    for name in names:
        for socket in group:
            if socket.name == name and (kind is None or socket.type == kind):
                return socket
    for socket in group:
        if kind is None or socket.type == kind:
            return socket
    return None


def color_sockets(node, outputs=False, count=2):
    group = getattr(node, "outputs" if outputs else "inputs", ())
    return [socket for socket in group if socket.type == "RGBA"][:count]


def factor_socket(node):
    for socket in getattr(node, "inputs", ()):
        if socket.name in ("Fac", "Factor") and socket.type == "VALUE":
            return socket
    return None


def new_node(nodes, *names):
    for name in names:
        try:
            return nodes.new(name)
        except Exception:
            continue
    raise RuntimeError("none of these node types exist in this Blender version: %s" % ", ".join(names))


def mix_node(tree, blend_type, factor=1.0):
    for kind in ("CompositorNodeMixRGB", "ShaderNodeMix"):
        try:
            node = tree.nodes.new(kind)
        except Exception:
            continue
        if kind == "CompositorNodeMixRGB":
            node.blend_type = blend_type
            try:
                node.inputs[0].default_value = factor
            except Exception:
                pass
            return node, node.inputs[1], node.inputs[2], node.outputs[0]
        node.data_type = "RGBA"
        node.blend_type = blend_type
        fac = factor_socket(node)
        if fac is not None:
            try:
                fac.default_value = factor
            except Exception:
                pass
        colors = color_sockets(node)
        return node, colors[0], colors[1], socket_out(node)
    raise RuntimeError("cannot create either compositor mix node (MixRGB or ShaderNodeMix)")


TREE_FLAG = "mikumikutoon_compositor_tree"


EFFECT_NAME = "MikuMikuToon Compositor"


def _effects(scene):
    effects = getattr(scene, "compositor_effects", None)
    if effects is None:
        return None
    try:
        len(effects)
    except TypeError:
        return None
    return effects


def _effect_group(effect):
    try:
        return effect.node_group
    except Exception:
        return None


def _marked(tree):
    try:
        return bool(tree.get(TREE_FLAG))
    except Exception:
        return False


def _ensure_image_output(tree):
    for item in group_sockets(tree, "OUTPUT"):
        if getattr(item, "socket_type", "") == "NodeSocketColor":
            return item
    return add_group_socket(tree, "Image", "OUTPUT", "NodeSocketColor")


def _preview_wanted(scene):
    """the panel's Live Preview switch decides whether 5.3 previews the effect"""
    try:
        value = getattr(scene, "mmt_see_preview", None)
    except Exception:
        value = None
    if value is None:
        try:
            value = scene.get("mmt_see_preview", False)
        except Exception:
            value = False
    return bool(value)


def attach_effect(scene, tree):
    """Register the compositor tree as a SceneCompositorEffect (Blender 5.3).

    `scene.compositing_node_group` survives in 5.3 but is deprecated and no
    longer evaluated, so the see-through pass and the glow drew nothing even
    though the tree itself was complete.  The effect entry is what runs now, and
    it has to be enabled for render and preview and be the active one.
    """
    effects = _effects(scene)
    if effects is None or tree is None:
        return None
    effect = None
    for item in effects:
        if _effect_group(item) is tree:
            effect = item
            break
    if effect is None:
        taken = {str(getattr(item, "name", "") or "") for item in effects}
        name = EFFECT_NAME
        index = 1
        while name in taken:
            name = "%s.%03d" % (EFFECT_NAME, index)
            index += 1
        try:
            effect = effects.new(name)
        except TypeError:
            try:
                effect = effects.new()
            except Exception:
                effect = None
        except Exception:
            effect = None
        if effect is None:
            return None
        try:
            effect.node_group = tree
        except Exception:
            return None
        try:
            effect.name = name
        except Exception:
            pass
    wanted = {"enable_for_render": True, "enable_for_preview": _preview_wanted(scene)}
    for attr, value in wanted.items():
        if hasattr(effect, attr):
            try:
                setattr(effect, attr, value)
            except Exception:
                pass
    try:
        effects.active = effect
    except Exception:
        pass
    return effect


def _has_mmt_nodes(tree):
    """True when the compositor tree carries a MikuMikuToon pass or glow group."""
    try:
        nodes = tree.nodes
    except Exception:
        return False
    for node in nodes:
        inner = getattr(getattr(node, "node_tree", None), "name", "") or ""
        name = getattr(node, "name", "") or ""
        if inner.startswith("MikuMikuToon") or name.startswith("MikuMikuToon") or name.startswith("MMT_"):
            return True
    return False


def _is_scene_tree(tree):
    """True for a compositor tree that actually renders the scene.

    Group node trees (the see-through pass, the glow chain) are CompositorNodeTree
    datablocks too and carry MMT node names, so they look like candidates but have no
    Render Layers node: attaching one as an effect replaces the composite with garbage.
    """
    try:
        nodes = tree.nodes
    except Exception:
        return False
    for node in nodes:
        if getattr(node, "bl_idname", "") == "CompositorNodeRLayers":
            return True
    return False


def drop_empty_effects(scene):
    """Remove compositor effects that only hold an empty MMT tree (left behind by a restore)."""
    effects = _effects(scene)
    if effects is None:
        return 0
    dropped = 0
    for effect in list(effects):
        group = _effect_group(effect)
        if group is None:
            continue
        if not _marked(group) and not _has_mmt_nodes(group):
            continue
        live = [n for n in group.nodes if n.bl_idname not in ("CompositorNodeRLayers", "CompositorNodeComposite",
                                                             "CompositorNodeViewer", "NodeGroupInput", "NodeGroupOutput")]
        if live:
            continue
        try:
            effects.remove(effect)
        except Exception:
            continue
        dropped += 1
        if group.users == 0:
            try:
                bpy.data.node_groups.remove(group)
            except Exception:
                pass
    return dropped


def ensure_effects(scene):
    """Re-attach every MMT compositor tree in the scene as an active effect.

    Files built before 5.3 carry their see-through/glow tree in
    `scene.compositing_node_group`, which 5.3 keeps but no longer evaluates, and
    older sessions may have left an effect entry behind switched off.  Running
    this before a render (and when the see-through is toggled) makes those files
    heal themselves instead of silently rendering without the mask.
    """
    effects = _effects(scene)
    if effects is None:
        return 0
    candidates = []
    for item in effects:
        tree = _effect_group(item)
        if tree is not None and tree not in candidates:
            candidates.append(tree)
    legacy = getattr(scene, "compositing_node_group", None)
    if legacy is not None and legacy not in candidates:
        candidates.append(legacy)
    for tree in bpy.data.node_groups:
        if getattr(tree, "bl_idname", "") != "CompositorNodeTree" or tree in candidates:
            continue
        if _marked(tree) or _has_mmt_nodes(tree):
            candidates.append(tree)
    attached = 0
    for tree in candidates:
        if not (_marked(tree) or _has_mmt_nodes(tree)):
            continue
        if not _is_scene_tree(tree):
            continue
        try:
            _ensure_image_output(tree)
            bound = [item for item in effects if _effect_group(item) is tree]
            if bound:
                for item in bound:
                    wanted = {"enable_for_render": True,
                              "enable_for_preview": _preview_wanted(scene)}
                    for attr, value in wanted.items():
                        if hasattr(item, attr):
                            try:
                                setattr(item, attr, value)
                            except Exception:
                                pass
                try:
                    effects.active = bound[0]
                except Exception:
                    pass
                continue
            if attach_effect(scene, tree) is not None:
                attached += 1
        except Exception:
            continue
    return attached


def scene_tree(scene, create=True):
    if HAS_COMPOSITOR_EFFECTS:
        tree = existing_tree(scene)
        if tree is None and create:
            tree = bpy.data.node_groups.new("Compositor", "CompositorNodeTree")
            scene[TREE_FLAG] = 1
            try:
                tree[TREE_FLAG] = 1
            except Exception:
                pass
        if tree is not None:
            _ensure_image_output(tree)
            attach_effect(scene, tree)
        return tree, "compositor_effects"
    if HAS_COMPOSITING_GROUP:
        tree = scene.compositing_node_group
        if tree is None and create:
            tree = bpy.data.node_groups.new("Compositor", "CompositorNodeTree")
            scene[TREE_FLAG] = 1
            scene.compositing_node_group = tree
        return tree, "compositing_node_group"
    if not scene.use_nodes:
        if not create:
            return None, "use_nodes"
        scene[TREE_FLAG] = 1
    scene.use_nodes = True
    return scene.node_tree, "use_nodes"


def existing_tree(scene):
    if HAS_COMPOSITOR_EFFECTS:
        for item in _effects(scene) or ():
            group = _effect_group(item)
            if _marked(group):
                return group
        legacy = getattr(scene, "compositing_node_group", None)
        if legacy is not None and scene.get(TREE_FLAG):
            return legacy
        return None
    if HAS_COMPOSITING_GROUP:
        return scene.compositing_node_group
    if scene.use_nodes and scene.node_tree is not None:
        return scene.node_tree
    return None


def sequencer_strips(scene):
    if scene is None or not getattr(getattr(scene, "render", None), "use_sequencer", False):
        return []
    editor = getattr(scene, "sequence_editor", None)
    if editor is None:
        return []
    try:
        return [strip.name for strip in editor.strips if not strip.mute]
    except Exception:
        return []


def forget_key(owner, key):
    try:
        del owner[key]
        return True
    except Exception:
        return False


def drop_tree(scene, tree):
    effects = _effects(scene)
    if effects is not None:
        for item in list(effects):
            if tree is None or _effect_group(item) is tree:
                try:
                    effects.remove(item)
                except Exception:
                    pass
    if HAS_COMPOSITING_GROUP:
        try:
            if tree is None or scene.compositing_node_group is tree:
                scene.compositing_node_group = None
        except Exception:
            pass
    elif not HAS_COMPOSITOR_EFFECTS:
        scene.use_nodes = False
    if tree is not None and getattr(tree, "users", 0) == 0:
        try:
            bpy.data.node_groups.remove(tree)
        except Exception:
            pass
    forget_key(scene, TREE_FLAG)
    return True


def group_sockets(tree, in_out="INPUT"):
    if HAS_TREE_INTERFACE:
        return [item for item in tree.interface.items_tree
                if getattr(item, "in_out", "") == in_out]
    return list(tree.inputs if in_out == "INPUT" else tree.outputs)


def add_group_socket(tree, name, in_out, kind):
    if HAS_TREE_INTERFACE:
        return tree.interface.new_socket(name, in_out=in_out, socket_type=kind)
    collection = tree.inputs if in_out == "INPUT" else tree.outputs
    return collection.new(kind, name)


def clear_group_sockets(tree, in_out="OUTPUT"):
    sockets = group_sockets(tree, in_out)
    for socket in sockets:
        if HAS_TREE_INTERFACE:
            tree.interface.remove(socket)
        else:
            (tree.inputs if in_out == "INPUT" else tree.outputs).remove(socket)
    return len(sockets)


def tree_socket(tree, name, in_out, kind="NodeSocketColor"):
    return add_group_socket(tree, name, in_out, kind)


def find_sink(tree, create=True):
    if HAS_COMPOSITING_GROUP:
        node = next((item for item in tree.nodes
                     if item.bl_idname == "NodeGroupOutput"), None)
        if node is None and create:
            outputs = [item for item in tree.interface.items_tree
                       if item.in_out == "OUTPUT"]
            if not outputs:
                tree.interface.new_socket("Image", in_out="OUTPUT",
                                          socket_type="NodeSocketColor")
            node = tree.nodes.new("NodeGroupOutput")
            node.location = (400, 0)
        return node
    node = next((item for item in tree.nodes
                 if item.bl_idname == "CompositorNodeComposite"), None)
    if node is None and create:
        node = tree.nodes.new("CompositorNodeComposite")
        node.location = (400, 0)
    return node


def find_layers(tree, create=True):
    node = next((item for item in tree.nodes
                 if item.bl_idname == "CompositorNodeRLayers"), None)
    if node is None and create:
        node = tree.nodes.new("CompositorNodeRLayers")
        node.location = (-200, 0)
    return node


def find_source(tree, sink=None, create=True):
    sink = sink if sink is not None else find_sink(tree, create)
    target = sink_input(sink) if sink is not None else None
    if target is not None and target.is_linked:
        upstream = resolve_reroutes(target.links[0].from_socket)
        layers = (upstream.node if getattr(upstream, "node", None) is not None
                  and upstream.node.bl_idname == "CompositorNodeRLayers"
                  else find_layers(tree, create))
        return upstream, layers
    layers = next((item for item in tree.nodes
                   if item.bl_idname == "CompositorNodeRLayers"
                   and not any(out.is_linked for out in item.outputs)), None)
    if layers is None:
        layers = find_layers(tree, create)
    if layers is None:
        return None, None
    return socket_out(layers, "Image", "RGBA"), layers


def resolve_reroutes(socket):
    seen = 0
    while socket is not None and socket.is_linked and seen < 32:
        link = socket.links[0]
        upstream_node, upstream_socket = link.from_node, link.from_socket
        socket = upstream_socket
        if upstream_node.bl_idname != "NodeReroute":
            break
        seen += 1
    return socket


def sink_input(sink):
    return socket_like(sink, ("Image", "Image", "Surface"), "RGBA")


def _engine_items(scene):
    try:
        return {item.identifier for item in
                type(scene.render).bl_rna.properties["engine"].enum_items}
    except Exception:
        return set()


def repair_engine(scene):
    items = _engine_items(scene)
    if not items:
        return False
    current = str(getattr(scene.render, "engine", "") or "")
    if current in items:
        return False
    wanted = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in items else "BLENDER_EEVEE"
    if wanted in items and ("EEVEE" in current or not current):
        try:
            scene.render.engine = wanted
            print("[MikuMikuToon] the scene render engine '%s' does not exist in this Blender, switched to '%s'" % (current, wanted))
            return True
        except Exception:
            return False
    return False


def has_custom_normals():
    """True when this build can take custom split normals from Python."""
    try:
        return bpy.types.Mesh.bl_rna.functions.get("normals_split_custom_set") is not None
    except Exception:
        return False


def has_corner_normals():
    return _has_rna_property(bpy.types.Mesh, "corner_normals")


def loop_normals(mesh):
    """Per-corner normals of a mesh as a flat float list (loops * 3), or None.

    The flat shape is what foreach_get fills.  set_loop_normals() accepts it
    directly as well, so a caller never has to know who reshapes.
    """
    if mesh is None:
        return None
    try:
        count = len(mesh.loops)
    except Exception:
        return None
    values = [0.0] * (count * 3)
    if has_corner_normals():
        try:
            mesh.corner_normals.foreach_get("vector", values)
            return values
        except Exception:
            pass
    split = getattr(mesh, "calc_normals_split", None)
    if not callable(split):
        return None
    try:
        split()
        for index, loop in enumerate(mesh.loops):
            normal = loop.normal
            values[index * 3] = normal[0]
            values[index * 3 + 1] = normal[1]
            values[index * 3 + 2] = normal[2]
    except Exception:
        return None
    return values


def set_loop_normals(mesh, normals):
    """Write per-corner custom normals; False when this build cannot.

    normals is one row per loop, or the flat loops * 3 list loop_normals()
    returns - that flat shape is reshaped here instead of being handed to RNA,
    where it raised TypeError and the failure was swallowed as a plain False.
    A length that is neither shape is refused loudly instead of silently.
    """
    if mesh is None or normals is None or not has_custom_normals():
        return False
    try:
        loops = len(mesh.loops)
        count = len(normals)
    except Exception:
        return False
    if count == 0 or loops == 0:
        return False
    if count == loops * 3:
        flat = list(normals)
        rows = [tuple(flat[index:index + 3]) for index in range(0, count, 3)]
    elif count == loops:
        rows = normals
    else:
        print("[MikuMikuToon] set_loop_normals: %d normals for %d loops, refused"
              % (count, loops))
        return False
    setter = getattr(mesh, "normals_split_custom_set", None)
    if not callable(setter):
        return False
    if _has_rna_property(bpy.types.Mesh, "use_auto_smooth"):
        try:
            mesh.use_auto_smooth = True   # before 4.1 custom normals need this flag
        except Exception:
            pass
    try:
        setter(rows)
        return True
    except Exception as error:
        print("[MikuMikuToon] set_loop_normals failed: %s" % (error,))
        return False


def clear_custom_normals(obj):
    """Drop the custom split normal layer of a mesh object (main thread, object mode)."""
    mesh = getattr(obj, "data", None)
    if mesh is None or getattr(obj, "type", "") != "MESH":
        return False
    if not getattr(mesh, "has_custom_normals", False):
        return True
    clear = getattr(bpy.ops.mesh, "customdata_custom_splitnormals_clear", None)
    if clear is None:
        return False
    try:
        with bpy.context.temp_override(object=obj, active_object=obj,
                                       selected_objects=[obj],
                                       selected_editable_objects=[obj]):
            return "FINISHED" in clear()
    except Exception:
        return False


# --------------------------------------------------------------- geometry nodes
# The Geometry Nodes API moved a lot between 3.6 and 4.x: the tree type name,
# the group interface, ``modifier.node_group`` and the Set Position socket names
# all differ.  Everything below is probed once, and the callers degrade to the
# Solidify hull when a piece is missing - no version comparisons anywhere.

GN_TREE = "GeometryNodeTree"


GN_REQUIRED = ("GeometryNodeSetPosition", "GeometryNodeInputNormal",
               "GeometryNodeInputPosition", "GeometryNodeFlipFaces",
               "GeometryNodeJoinGeometry", "GeometryNodeObjectInfo")


def _gn_probe():
    """True when this build can create and evaluate a geometry node group."""
    try:
        tree = bpy.data.node_groups.new("mmt_gn_probe", GN_TREE)
    except Exception:
        return False
    try:
        for name in GN_REQUIRED:
            tree.nodes.new(name)
        return hasattr(tree, "interface")
    except Exception:
        return False
    finally:
        try:
            bpy.data.node_groups.remove(tree)
        except Exception:
            pass


GN_HERE = _gn_probe()


def gn_sockets(tree, in_out="INPUT"):
    interface = getattr(tree, "interface", None)
    if interface is not None:
        try:
            return [item for item in interface.items_tree
                    if getattr(item, "in_out", "") == in_out]
        except Exception:
            return []
    collection = getattr(tree, "inputs" if in_out == "INPUT" else "outputs", ())
    return list(collection)


def gn_socket(tree, name, in_out="INPUT", kind="NodeSocketFloat", default=None):
    """Find or create one interface socket; never raises, may return None."""
    for socket in gn_sockets(tree, in_out):
        if getattr(socket, "name", "") == name:
            return socket
    interface = getattr(tree, "interface", None)
    try:
        if interface is not None:
            socket = interface.new_socket(name, in_out=in_out, socket_type=kind)
        else:
            collection = tree.inputs if in_out == "INPUT" else tree.outputs
            socket = collection.new(kind, name)
    except Exception:
        return None
    if default is not None:
        try:
            socket.default_value = default
        except Exception:
            pass
    return socket


def gn_identifier(tree, name):
    """The modifier key of an exposed group input, or "" when it has none."""
    for socket in gn_sockets(tree, "INPUT"):
        if getattr(socket, "name", "") == name:
            return str(getattr(socket, "identifier", "") or "")
    return ""


def gn_node(nodes, *names):
    """Create the first node type this build actually knows, else None."""
    for name in names:
        try:
            return nodes.new(name)
        except (RuntimeError, TypeError):
            continue
    return None


# Blender hides the data-type ports a node does not use instead of deleting
# them: the port stays in the collection with ``enabled = False`` and several
# ports share one name (FunctionNodeCompare carries four "A" in a row).  Picking
# the first name match therefore hands back a dead port, and an INT read off the
# float port lands as 0/1: that is how a material index turned "everything solid
# colour" and an outline weight became 1.0 = 50x the 1.6 mm width.

SOCKET_KINDS = {
    "FLOAT": ("VALUE", "FLOAT"),
    "VALUE": ("VALUE", "FLOAT"),
    "INT": ("INT",),
    "BOOLEAN": ("BOOLEAN",),
    "VECTOR": ("VECTOR",),
    "RGBA": ("RGBA", "COLOR"),
    "COLOR": ("RGBA", "COLOR"),
    "STRING": ("STRING",),
    "OBJECT": ("OBJECT",),
    "GEOMETRY": ("GEOMETRY",),
}

_PORT_WARNINGS = set()


def socket_enabled(socket):
    """Blender 4.x/5.x expose the hidden ports of a node as enabled == False."""
    return getattr(socket, "enabled", True) is not False


def socket_is_kind(socket, kind):
    if not kind:
        return True
    wanted = SOCKET_KINDS.get(str(kind).upper())
    if wanted is None:
        return True
    return str(getattr(socket, "type", "") or "").upper() in wanted


def _port_warn(label, name, kind, sockets):
    key = (label, name, kind)
    if key in _PORT_WARNINGS:
        return
    _PORT_WARNINGS.add(key)
    print("[MikuMikuToon] %s: no enabled%s port named %r; falling back to the "
          "first name match (ports: %s)"
          % (label, "" if not kind else " %s" % kind, name,
             ", ".join("%s/%s/enabled=%r"
                       % (getattr(s, "name", ""), getattr(s, "type", ""),
                          getattr(s, "enabled", "?")) for s in sockets)))


def _port(sockets, name, kind, label):
    first = None
    for socket in sockets:
        if str(getattr(socket, "name", "")).lower() != name.lower():
            continue
        if first is None:
            first = socket
        if not socket_enabled(socket):
            continue
        if not socket_is_kind(socket, kind):
            continue
        return socket
    if first is not None:
        _port_warn(label, name, kind, list(sockets))
    return first


def gn_input(node, *names, kind=None):
    """First enabled input socket matching the names in priority order.

    ``kind`` ("INT" / "FLOAT" / "VECTOR" / "RGBA") accepts only a port of that
    data type.  When nothing matches, the first name match is returned with one
    warning, so a build that lacks the port keeps its old behaviour instead of
    raising.
    """
    for name in names:
        socket = _port(getattr(node, "inputs", ()), name, kind, "gn_input")
        if socket is not None:
            return socket
    return None


def gn_output(node, *names, kind=None):
    """First enabled output socket matching the names; see :func:`gn_input`."""
    for name in names:
        socket = _port(getattr(node, "outputs", ()), name, kind, "gn_output")
        if socket is not None:
            return socket
    return None


def modifier_kind(modifier):
    return str(getattr(modifier, "type", "") or "")


def modifier_group(modifier):
    group = getattr(modifier, "node_group", None)
    return group if isinstance(group, bpy.types.NodeTree) else None


def nodes_modifier(obj, name, tree):
    """Add a NODES modifier bound to *tree*; None when this build cannot."""
    if not GN_HERE or tree is None:
        return None
    try:
        modifier = obj.modifiers.new(name, "NODES")
    except Exception:
        return None
    if not has(modifier, "node_group"):
        try:
            obj.modifiers.remove(modifier)
        except Exception:
            pass
        return None
    try:
        modifier.node_group = tree
    except Exception:
        try:
            obj.modifiers.remove(modifier)
        except Exception:
            pass
        return None
    return modifier


def modifier_key(modifier, identifier):
    """The holder of one modifier input: the modifier, a 5.x input entry, or None."""
    if not identifier:
        return None
    inputs = getattr(getattr(modifier, "properties", None), "inputs", None)
    entry = getattr(inputs, identifier, None) if inputs is not None else None
    if entry is not None and hasattr(entry, "value"):
        return entry
    try:
        if identifier in list(modifier.keys()):
            return modifier
    except (AttributeError, TypeError):
        pass
    return None


def modifier_value(modifier, tree, name, value=None):
    """Read or write one exposed group input of a NODES modifier."""
    identifier = gn_identifier(tree, name)
    holder = modifier_key(modifier, identifier)
    if holder is None:
        return None
    try:
        if holder is modifier:
            if value is None:
                return modifier.get(identifier)
            modifier[identifier] = value
            return modifier.get(identifier)
        if value is None:
            return holder.value
        holder.value = value
        return holder.value
    except Exception:
        return None


def live_vector_node(tree, attr_name, label, location=(0, 0)):
    """Create a ShaderNodeAttribute(VIEW_LAYER) reading a live scene vector.

    Updating a scene custom property feeds a GPU uniform directly in EEVEE Next
    and Cycles without dirtying any material node tree or recompiling shaders.
    Returns ``(node, vector_output)`` when supported, else ``(None, None)``.
    """
    if tree is None:
        return None, None
    try:
        node = tree.nodes.new("ShaderNodeAttribute")
    except Exception:
        return None, None
    prop = node.bl_rna.properties.get("attribute_type")
    modes = ({item.identifier for item in prop.enum_items}
             if prop is not None else set())
    if "VIEW_LAYER" not in modes:
        try:
            tree.nodes.remove(node)
        except Exception:
            pass
        return None, None
    node.attribute_type = "VIEW_LAYER"
    node.attribute_name = str(attr_name)
    node.label = str(label)
    node.location = location
    out = gn_output(node, "Vector")
    if out is None:
        try:
            tree.nodes.remove(node)
        except Exception:
            pass
        return None, None
    return node, out


def object_vector_node(tree, attr_name, label, location=(0, 0)):
    """Create a ShaderNodeAttribute(OBJECT) reading a per-object custom vector.

    Unlike VIEW_LAYER (scene-wide), OBJECT attributes live on each mesh object,
    allowing per-character Face SDF orientation and zero-recompile updates.
    Returns ``(node, vector_output)`` when supported, else ``(None, None)``.
    """
    if tree is None:
        return None, None
    try:
        node = tree.nodes.new("ShaderNodeAttribute")
    except Exception:
        return None, None
    prop = node.bl_rna.properties.get("attribute_type")
    modes = ({item.identifier for item in prop.enum_items}
             if prop is not None else set())
    if "OBJECT" not in modes:
        try:
            tree.nodes.remove(node)
        except Exception:
            pass
        return None, None
    node.attribute_type = "OBJECT"
    node.attribute_name = str(attr_name)
    node.label = str(label)
    node.location = location
    out = gn_output(node, "Vector")
    if out is None:
        try:
            tree.nodes.remove(node)
        except Exception:
            pass
        return None, None
    return node, out


def set_view_transform(scene, candidates=("AgX", "Filmic", "Standard"), look="None"):
    """按候选列表安全设置色彩管理 view_transform 与 look（直接探测赋值以兼容 OCIO 动态枚举）。"""
    vs = getattr(scene, "view_settings", None)
    if vs is None:
        return None
    chosen = None
    for name in candidates:
        try:
            vs.view_transform = name
            chosen = name
            break
        except Exception:
            continue
    if look is not None:
        look_candidates = (look,) if isinstance(look, str) else tuple(look)
        for lk_name in look_candidates:
            try:
                vs.look = lk_name
                break
            except Exception:
                continue
    return chosen

