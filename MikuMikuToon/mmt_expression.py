import re

import bpy

PATTERN = re.compile(r"^(?:\u989c|\u8138|\u9b3c|\u9854|face)\s*\d+$", re.IGNORECASE)
NODE_NAME = "MMT Expression Hide"
PROP = "mmt_hide_expression"


def _matches(name):
    return bool(PATTERN.match(str(name).strip()))


def _hide(material):
    if not material.use_nodes or material.node_tree is None:
        return False
    tree = material.node_tree
    output = next((n for n in tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial"), None)
    if output is None:
        return False
    if tree.nodes.get(NODE_NAME) is not None:
        return False
    hidden = tree.nodes.new("ShaderNodeBsdfTransparent")
    hidden.name = NODE_NAME
    hidden.label = NODE_NAME
    hidden.location = (output.location.x - 220.0, output.location.y - 160.0)
    link = output.inputs["Surface"].links[0] if output.inputs["Surface"].links else None
    original = link.from_socket if link is not None else None
    if link is not None:
        tree.links.remove(link)
    tree.links.new(hidden.outputs["BSDF"], output.inputs["Surface"])
    material["mmt_expression_original"] = original.name if original is not None else ""
    material.surface_render_method = "BLENDED"
    return True


def apply(context, materials=None):
    from . import mmt_util

    scene = getattr(context, "scene", None)
    if scene is None or not bool(getattr(scene, PROP, False)):
        return []
    if materials is None:
        materials = mmt_util.target_materials(context)
    hidden = []
    for material in materials:
        if not _matches(material.name):
            continue
        if _hide(material):
            hidden.append(material.name)
    if hidden:
        print("[MikuMikuToon] expression layers hidden: %s" % ", ".join(sorted(hidden)))
    return hidden


def restore(materials):
    """undo apply(): drop the transparent node and wire the original surface back"""
    restored = []
    for material in materials or ():
        tree = getattr(material, "node_tree", None)
        if tree is None:
            continue
        node = tree.nodes.get(NODE_NAME)
        if node is None:
            continue
        output = next((n for n in tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial"), None)
        original = str(material.get("mmt_expression_original", "") or "")
        tree.nodes.remove(node)
        if output is not None:
            source = tree.nodes.get(original) if original else None
            if source is None:
                for node in tree.nodes:
                    if node.bl_idname in ("ShaderNodeOutputMaterial", "ShaderNodeBsdfTransparent"):
                        continue
                    if any(socket.type == "SHADER" for socket in node.outputs):
                        source = node
                        break
            if source is not None:
                socket = None
                for candidate in ("Shader", "BSDF", "Surface"):
                    socket = source.outputs.get(candidate)
                    if socket is not None:
                        break
                if socket is None and source.outputs:
                    socket = source.outputs[0]
                if socket is not None:
                    tree.links.new(socket, output.inputs["Surface"])
        try:
            del material["mmt_expression_original"]
        except Exception:
            pass
        restored.append(material.name)
    if restored:
        print("[MikuMikuToon] expression layers restored: %s" % ", ".join(sorted(restored)))
    return restored


def toggled(self, context):
    """switch the expression layers on or off without re-running one-click"""
    from . import mmt_util
    scene = getattr(context, "scene", None) if context is not None else None
    if scene is None:
        return
    materials = mmt_util.target_materials(context)
    if not materials:
        return
    try:
        if bool(getattr(scene, PROP, False)):
            apply(context, materials)
        else:
            restore(materials)
    except Exception as error:
        print("[MikuMikuToon] expression layer switch failed: %s" % error)
