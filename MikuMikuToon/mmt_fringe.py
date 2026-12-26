"""Front-hair gate for the eye-through.

Blending the whole hair material makes the eyes show through the back of the
head.  The hair shader is wrapped in a mix with a transparent shader whose
factor comes from the position of the shading point: hair in front of the head
centre (the fringe) goes transparent, hair behind it stays solid.
"""

import bpy
from mathutils import Vector

from . import mmt_util

PREV_KEY = "mmt_fringe_gate"
GATE_LABEL = "mmt_fringe_gate"
BAND_RATIO = 0.06


def _log(*parts):
    print("[MikuMikuToon]", *parts)


def _targets(context):
    try:
        picked = mmt_util.target_objects(context, meshes_only=True)
    except TypeError:
        picked = mmt_util.target_objects(context)
    return [obj for obj in picked if getattr(obj, "type", "") == "MESH"]


try:
    import numpy as _np
except ImportError:  # numpy ships with Blender, but never depend on it
    _np = None


NUMPY_OK = _np is not None

#: how many calls went through each implementation (tests read this)
_PATH_COUNTS = {"numpy": 0, "python": 0}

_NO_NUMPY = object()


def _face_name(context):
    try:
        props = mmt_util.mmt_names.props(context) if hasattr(mmt_util, "mmt_names") else None
    except Exception:
        props = None
    face_name = getattr(props, "face_mat", "") if props is not None else ""
    if not face_name:
        try:
            scene = context.scene
            store = scene.get("mmt_names") or {}
            face_name = store.get("face_mat", "") if isinstance(store, dict) else ""
        except Exception:
            face_name = ""
    return face_name


def _attribute_read(mesh, name, field, buf, count):
    """Fill `buf` from a mesh attribute, the fast path Blender keeps for arrays.

    Returns False when this build has no such attribute (or it is a different
    size), so the caller falls back to the per-item collection reads.
    """
    try:
        attribute = mesh.attributes.get(name)
    except Exception:
        return False
    if attribute is None:
        return False
    try:
        data = attribute.data
        if len(data) != count:
            return False
        data.foreach_get(field, buf)
        return True
    except Exception:
        return False


def _ys_numpy(obj, mesh, wanted):
    """World Y of every corner of the polygons whose slot is in `wanted`.

    Corner duplicates are kept on purpose: the loop version averages over
    polygon corners, not unique vertices, and the centre depends on that.
    Returns None when no polygon uses those slots, _NO_NUMPY when numpy cannot
    read this mesh.
    """
    np = _np
    if np is None:
        return _NO_NUMPY
    count = len(mesh.polygons)
    if not count or not wanted:
        return None
    loop_count = len(mesh.loops)
    vert_count = len(mesh.vertices)
    try:
        # Attribute arrays are one RNA fetch each; the per-item collection
        # walks below stay as the fallback for builds without them.
        materials = np.empty(count, dtype=np.int32)
        if not _attribute_read(mesh, "material_index", "value", materials, count):
            mesh.polygons.foreach_get("material_index", materials)
        totals = np.empty(count, dtype=np.int32)
        mesh.polygons.foreach_get("loop_total", totals)
        loops = np.empty(loop_count, dtype=np.int32)
        if not _attribute_read(mesh, ".corner_vert", "value", loops, loop_count):
            mesh.loops.foreach_get("vertex_index", loops)
        co = np.empty(vert_count * 3, dtype=np.float32)
        if not _attribute_read(mesh, "position", "vector", co, vert_count):
            mesh.vertices.foreach_get("co", co)
        matrix = np.array(obj.matrix_world, dtype=np.float64)
    except Exception:
        return _NO_NUMPY
    keep = np.isin(materials, np.asarray(sorted(wanted), dtype=np.int32))
    picked = totals[keep].astype(np.int64)
    if not picked.size:
        return None
    # loop_start is the running total of loop_total, so no extra read
    starts = np.cumsum(totals, dtype=np.int64) - totals
    offsets = np.arange(int(picked.sum()), dtype=np.int64)
    corners = np.repeat(starts[keep], picked)
    corners = corners + offsets - np.repeat(np.cumsum(picked) - picked, picked)
    co = co.reshape(-1, 3).astype(np.float64)
    return co[loops[corners]] @ matrix[1, :3] + matrix[1, 3]


def _head_bounds_fast(context, materials):
    if not materials:
        return None
    np = _np
    if np is None:
        return _NO_NUMPY
    eye_names = set()
    for material in bpy.data.materials:
        name = str(material.name or "").strip()
        if name.startswith("目") or name.startswith("瞳"):
            eye_names.add(material.name)
    chunks = []
    for obj in _targets(context):
        mesh = getattr(obj, "data", None)
        if mesh is None:
            continue
        wanted = set()
        for index, slot in enumerate(mesh.materials):
            if slot is not None and slot.name in eye_names:
                wanted.add(index)
        ys = _ys_numpy(obj, mesh, wanted)
        if ys is _NO_NUMPY:
            return _NO_NUMPY
        if ys is not None and ys.size:
            chunks.append(ys)
    if chunks:
        eye_ys = np.concatenate(chunks)
        plane = float(eye_ys.mean())
        return plane, max(1e-4, float(eye_ys.max() - eye_ys.min()))
    names = set(material.name for material in materials if material is not None)
    chunks = []
    for obj in _targets(context):
        mesh = getattr(obj, "data", None)
        if mesh is None:
            continue
        wanted = set()
        for index, slot in enumerate(mesh.materials):
            if slot is not None and slot.name in names:
                wanted.add(index)
        ys = _ys_numpy(obj, mesh, wanted)
        if ys is _NO_NUMPY:
            return _NO_NUMPY
        if ys is not None and ys.size:
            chunks.append(ys)
    if not chunks:
        return None
    all_ys = np.concatenate(chunks)
    low = float(all_ys.min())
    high = float(all_ys.max())
    span = max(1e-4, high - low)
    return (low + high) * 0.5, max(1e-5, span * BAND_RATIO)


def _head_bounds(context, materials):
    """Measure the hair shell itself, not the whole model (hats lie far behind)."""
    if _np is not None:
        try:
            bounds = _head_bounds_fast(context, materials)
        except Exception:
            bounds = _NO_NUMPY
        if bounds is not _NO_NUMPY:
            _PATH_COUNTS["numpy"] += 1
            return bounds
    _PATH_COUNTS["python"] += 1
    return _head_bounds_python(context, materials)


def _head_bounds_python(context, materials):
    if not materials:
        return None
    eye_names = set()
    for material in bpy.data.materials:
        name = str(material.name or "").strip()
        if name.startswith("目") or name.startswith("瞳"):
            eye_names.add(material.name)
    eye_ys = []
    for obj in _targets(context):
        mesh = getattr(obj, "data", None)
        if mesh is None:
            continue
        wanted = set()
        for index, slot in enumerate(mesh.materials):
            if slot is not None and slot.name in eye_names:
                wanted.add(index)
        for polygon in mesh.polygons:
            if polygon.material_index in wanted:
                for vertex_index in polygon.vertices:
                    eye_ys.append((obj.matrix_world @ mesh.vertices[vertex_index].co).y)
    if eye_ys:
        plane = sum(eye_ys) / len(eye_ys)
        return plane, max(1e-4, (max(eye_ys) - min(eye_ys)))
    names = set(material.name for material in materials if material is not None)
    ys = []
    for obj in _targets(context):
        mesh = getattr(obj, "data", None)
        if mesh is None:
            continue
        wanted = set()
        for index, slot in enumerate(mesh.materials):
            if slot is not None and slot.name in names:
                wanted.add(index)
        if not wanted:
            continue
        for polygon in mesh.polygons:
            if polygon.material_index in wanted:
                for vertex_index in polygon.vertices:
                    ys.append((obj.matrix_world @ mesh.vertices[vertex_index].co).y)
    if not ys:
        return None
    low, high = min(ys), max(ys)
    span = max(1e-4, high - low)
    return (low + high) * 0.5, max(1e-5, span * BAND_RATIO)


def _front_sign_fast(context, centre):
    np = _np
    if np is None:
        return _NO_NUMPY
    face_name = _face_name(context)
    if not face_name:
        return -1
    for obj in _targets(context):
        mesh = getattr(obj, "data", None)
        if mesh is None:
            continue
        for index, material in enumerate(mesh.materials):
            if match := (material is not None and str(material.name or "").split(".")[0].strip().startswith(face_name.strip())):
                ys = _ys_numpy(obj, mesh, {index})
                if ys is _NO_NUMPY:
                    return _NO_NUMPY
                if ys is not None and ys.size:
                    return -1 if (float(ys.mean()) <= centre) else 1
    return -1


def _front_sign(context, centre):
    """Return -1 when the face sits at smaller Y (front is -Y), else +1."""
    if _np is not None:
        try:
            sign = _front_sign_fast(context, centre)
        except Exception:
            sign = _NO_NUMPY
        if sign is not _NO_NUMPY:
            _PATH_COUNTS["numpy"] += 1
            return sign
    _PATH_COUNTS["python"] += 1
    return _front_sign_python(context, centre)


def _front_sign_python(context, centre):
    face_name = _face_name(context)
    if not face_name:
        return -1
    for obj in _targets(context):
        mesh = getattr(obj, "data", None)
        if mesh is None:
            continue
        for index, material in enumerate(mesh.materials):
            if match := (material is not None and str(material.name or "").split(".")[0].strip().startswith(face_name.strip())):
                ys = []
                for polygon in mesh.polygons:
                    if polygon.material_index == index:
                        for vertex_index in polygon.vertices:
                            ys.append((obj.matrix_world @ mesh.vertices[vertex_index].co).y)
                if ys:
                    return -1 if (sum(ys) / len(ys)) <= centre else 1
    return -1


def apply(context, materials):
    """Wrap every hair shader in a transparent mix driven by front/back position."""
    scene = context.scene
    bounds = _head_bounds(context, materials)
    if bounds is None:
        _log("cannot gate the front hair: no mesh to measure")
        return 0
    centre, band = bounds
    done = 0
    store = dict(scene.get(PREV_KEY) or {})
    for material in materials:
        if str(material.name or "").startswith("mmd_edge."):
            continue
        tree = getattr(material, "node_tree", None)
        if tree is None or not material.use_nodes:
            continue
        if material.name in store:
            continue
        output = next((node for node in tree.nodes if node.type == "OUTPUT_MATERIAL"), None)
        if output is None:
            continue
        surface = output.inputs.get("Surface")
        if surface is None or not surface.is_linked:
            continue
        link = surface.links[0]
        source_node = link.from_node.name
        source_socket = link.from_socket.name
        store[material.name] = [source_node, source_socket, link.from_socket.identifier]
        geometry = tree.nodes.new("ShaderNodeNewGeometry")
        geometry.name = GATE_LABEL + " geometry"
        geometry.location = (-1100.0, -700.0)
        split = tree.nodes.new("ShaderNodeSeparateXYZ")
        split.name = GATE_LABEL + " split"
        split.location = (-900.0, -700.0)
        tree.links.new(geometry.outputs["Position"], split.inputs[0])
        gate = tree.nodes.new("ShaderNodeMapRange")
        gate.name = GATE_LABEL + " map"
        gate.location = (-700.0, -700.0)
        gate.clamp = True
        sign = _front_sign(context, centre)
        gate.inputs["From Min"].default_value = centre - band * sign
        gate.inputs["From Max"].default_value = centre + band * sign
        gate.inputs["To Min"].default_value = 1.0
        gate.inputs["To Max"].default_value = 0.0
        tree.links.new(split.outputs["Y"], gate.inputs["Value"])
        clear = tree.nodes.new("ShaderNodeBsdfTransparent")
        clear.name = GATE_LABEL + " clear"
        clear.location = (-500.0, -800.0)
        mix = tree.nodes.new("ShaderNodeMixShader")
        mix.name = GATE_LABEL + " mix"
        mix.location = (-200.0, -300.0)
        tree.links.new(link.from_socket, mix.inputs[1])
        tree.links.new(clear.outputs[0], mix.inputs[2])
        tree.links.new(gate.outputs[0], mix.inputs[0])
        for old in list(surface.links):
            tree.links.remove(old)
        tree.links.new(mix.outputs[0], surface)
        done += 1
    if done:
        scene[PREV_KEY] = store
        _log("front hair gate applied to %d material(s)" % done)
    return done


def clear(context):
    scene = context.scene
    store = dict(scene.get(PREV_KEY) or {})
    if not store:
        return 0
    done = 0
    for name, saved in store.items():
        material = bpy.data.materials.get(name)
        if material is None or not material.use_nodes or material.node_tree is None:
            continue
        tree = material.node_tree
        output = next((node for node in tree.nodes if node.type == "OUTPUT_MATERIAL"), None)
        if output is None:
            continue
        surface = output.inputs.get("Surface")
        for old in list(surface.links):
            tree.links.remove(old)
        source = tree.nodes.get(saved[0]) if saved and saved[0] else None
        if source is not None:
            socket = source.outputs.get(saved[1]) if len(saved) > 1 else None
            if socket is None and len(saved) > 2:
                socket = next((out for out in source.outputs if out.identifier == saved[2]), None)
            if socket is not None:
                tree.links.new(socket, surface)
        for node in list(tree.nodes):
            if str(node.name or "").startswith(GATE_LABEL):
                tree.nodes.remove(node)
        done += 1
    if PREV_KEY in scene.keys():
        del scene[PREV_KEY]
    if done:
        _log("front hair gate removed from %d material(s)" % done)
    return done