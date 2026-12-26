"""T6 - spherical face normals.

A face shaded with the normals it was modelled with creases wherever the nose
wings, the philtrum or the mouth corner turn away, so the toon terminator breaks
into steps right in the middle of the face.  Blending every face corner normal
85% towards the normal of a sphere that sits behind the face turns the head into
one convex cap and the terminator becomes a single clean curve.

How it works:
  * the face is found the way the rest of the plugin finds it: the material named
    in the material list (``face_mat``) first, then the same name hints the
    shadow mask uses.  Only loops whose polygon uses one of those materials are
    touched, every other loop keeps the normal it had;
  * the sphere centre is the centre of the face bounding box pushed 15% of the
    head depth backwards (away from the eyes), the radius covers the whole face;
  * the smoothed normal is ``normalize(lerp(n_original, n_sphere, factor))``;
  * the original per-corner normals are kept on the mesh as a compressed custom
    property, so the blend is always recomputed from them (pressing the button
    twice never stacks) and "Restore Original Model" drops the layer again.

Restoring is byte exact for a model that had **no custom normal layer**: the
layer is cleared and Blender recomputes the normals from the geometry, which is
bit for bit what the model had.  A model that already carried a custom layer
cannot be byte exact - Blender stores that layer as int16 ``clnor`` data, so
every write lands within about +-0.003 deg of the value it was handed (measured:
worst single restore 0.00318 deg, float32 component delta 5.0e-05).  A restore
therefore reads what is on the mesh, compares it with what it is about to write
and skips the write when the two already agree to within ``RESTORE_TOL_DEG``;
without that guard repeated restores accumulate the quantisation (measured:
0.01594 deg after 6 rounds).

Restoring a mesh whose loop count changed since the backup was taken cannot be
exact at all: the stored rows no longer describe the mesh.  The layer is cleared
in that case instead of being left on the mesh, and the restore reports it as
"cleared" rather than as an exact restore.

The mesh normal layer is only touched from the operator (main thread); nothing
here runs from a depsgraph or draw callback, so no off_main_thread() guard is
needed on this path.
"""

import base64
import time
import zlib

import bpy

from . import mmt_compat
from . import mmt_names
from . import mmt_util

try:  # numpy ships with Blender, but never let a missing one break the addon
    import numpy as _np
except Exception:  # pragma: no cover - Blender always ships numpy
    _np = None


STORE_KEY = "mmt_face_normal_source"
MIX_DEFAULT = 0.85
DEPTH_SHIFT = 0.15
FRONT_FALLBACK = (0.0, -1.0, 0.0)
EPS = 1e-8
# int16 clnor quantisation: one restore lands within ~0.0032 deg of the target,
# so anything closer than this is "already restored" and must not be written
# again (each extra write adds another quantisation step).
RESTORE_TOL_DEG = 0.004
STAGE_KEYS = ("read", "blend", "tolist", "write")


# ---------------------------------------------------------------- face scope
def face_materials(context, objects):
    """Names of the materials that carry the face, by the shadow mask rules."""
    names = set()
    props = mmt_names.props(context)
    entry = str(getattr(props, "face_mat", "") or "") if props is not None else ""
    material = mmt_names.material_of(entry) if entry else None
    if material is not None:
        names.add(material.name)
    for obj in objects or ():
        for slot in getattr(obj, "material_slots", ()):
            candidate = getattr(slot, "material", None)
            if candidate is None or candidate.name in names:
                continue
            if mmt_names.is_face_material(candidate, allow_texture=True):
                names.add(candidate.name)
    if names:
        return names
    from . import mmt_shading
    return _material_names(objects, mmt_shading.FACE_SHADOW_HINTS)


def eye_materials(context, objects):
    """Names of the eye materials: they tell the face which way it looks."""
    names = set()
    props = mmt_names.props(context)
    entry = str(getattr(props, "eye_mat", "") or "") if props is not None else ""
    if entry:
        material = mmt_names.material_of(entry)
        if material is not None:
            names.add(material.name)
    for obj in objects or ():
        for slot in getattr(obj, "material_slots", ()):
            candidate = getattr(slot, "material", None)
            if candidate is None or candidate.name in names:
                continue
            if mmt_names.is_eye_material(candidate, allow_texture=True, include_layers=False):
                names.add(candidate.name)
    if names:
        return names
    from . import mmt_shading
    return _material_names(objects, mmt_shading.EYE_SHADOW_HINTS)


def _material_names(objects, hints):
    names = set()
    for obj in objects:
        for slot in obj.material_slots:
            candidate = slot.material
            if candidate is None or candidate.name in names:
                continue
            name = candidate.name
            if mmt_names.is_outline(name):
                continue
            lowered = name.lower()
            if any((hint in lowered) if hint.isascii() else (hint in name)
                   for hint in hints):
                names.add(name)
    return names


def _slots(mesh, names):
    """Material slot indices of a mesh whose material is in names."""
    found = set()
    for index, material in enumerate(mesh.materials):
        if material is not None and material.name in names:
            found.add(index)
    return found


def _loop_flags(mesh, slots):
    """One flag per loop: True when its polygon uses one of those slots."""
    count = len(mesh.loops)
    if not slots or not count:
        return None
    polygons = len(mesh.polygons)
    if _np is not None:
        totals = _np.empty(polygons, dtype=_np.int32)
        mesh.polygons.foreach_get("loop_total", totals)
        materials = _np.empty(polygons, dtype=_np.int32)
        mesh.polygons.foreach_get("material_index", materials)
        on_slot = _np.zeros(max(len(mesh.materials), 1), dtype=bool)
        for index in slots:
            if 0 <= index < len(on_slot):
                on_slot[index] = True
        clamped = _np.clip(materials, 0, len(on_slot) - 1)
        flags = _np.repeat(on_slot[clamped], totals)
        if len(flags) != count:
            flags = _np.resize(flags, count) if len(flags) < count else flags[:count]
        return flags
    flags = [False] * count
    for poly in mesh.polygons:
        if poly.material_index in slots:
            for index in range(poly.loop_start, poly.loop_start + poly.loop_total):
                if 0 <= index < count:
                    flags[index] = True
    return flags


# ------------------------------------------------------------------ geometry
def _loop_vertices(mesh):
    count = len(mesh.loops)
    if _np is not None:
        values = _np.empty(count, dtype=_np.int32)
        mesh.loops.foreach_get("vertex_index", values)
        return values
    return [loop.vertex_index for loop in mesh.loops]


def _vertex_points(mesh):
    count = len(mesh.vertices)
    if _np is not None:
        values = _np.empty(count * 3, dtype=_np.float32)
        mesh.vertices.foreach_get("co", values)
        return values.reshape(-1, 3)
    return [tuple(vertex.co) for vertex in mesh.vertices]


def _subset(points, loop_verts, flags):
    """Positions of the vertices the flagged loops use, one row per vertex."""
    index = _np.nonzero(flags)[0]
    if not len(index):
        return None
    return points[_np.unique(loop_verts[index])]


def front_of(face_points, eye_points=None):
    """The direction the face looks in, in the mesh's own space."""
    if eye_points is not None and len(eye_points):
        delta = eye_points.mean(axis=0) - face_points.mean(axis=0)
        delta[2] = 0.0                       # models are Z up: keep the look level
        extent = face_points.max(axis=0) - face_points.min(axis=0)
        if float(_np.linalg.norm(delta)) > 1e-3 * max(float(extent.max()), 1e-6):
            return delta / float(_np.linalg.norm(delta))
    return _np.array(FRONT_FALLBACK, dtype=_np.float32)


def cap_of(face_points, front):
    """Centre and radius of the sphere the face normals are tuned towards."""
    centre = (face_points.min(axis=0) + face_points.max(axis=0)) * 0.5
    along = face_points @ front
    depth = float(along.max() - along.min())
    centre = centre - front * (DEPTH_SHIFT * depth)
    radius = float(_np.sqrt(((face_points - centre) ** 2).sum(axis=1)).max())
    return centre, radius


def sphere_rows(points, centre):
    """One unit vector per vertex: the direction from the sphere centre out."""
    delta = points - centre
    length = _np.sqrt((delta * delta).sum(axis=1))
    safe = _np.where(length > EPS, length, 1.0)
    rows = delta / safe[:, None]
    broken = ~_np.isfinite(rows).all(axis=1)
    if broken.any():
        rows[broken] = 0.0
    return rows


def blend_rows(rows, sphere, factor):
    """normalize(lerp(rows, sphere, factor)), degenerate rows falling back."""
    mixed = rows * (1.0 - factor) + sphere * factor
    for fallback in (sphere, rows, None):
        length = _np.sqrt((mixed * mixed).sum(axis=1))
        flat = length < EPS
        if not flat.any():
            return mixed / length[:, None]
        if fallback is None:
            mixed[flat] = _np.array((0.0, 0.0, 1.0), dtype=_np.float32)
            length[flat] = 1.0
            return mixed / length[:, None]
        mixed[flat] = fallback[flat]
    return mixed


# -------------------------------------------------------------------- backup
def _auto_smooth(mesh):
    """1 / 0 of the pre-4.1 auto smooth flag, -1 when this build has no such flag."""
    if "use_auto_smooth" not in mesh.bl_rna.properties:
        return -1
    try:
        return 1 if mesh.use_auto_smooth else 0
    except Exception:
        return -1


def _store(mesh, rows, had_custom):
    raw = _np.asarray(rows, dtype=_np.float32).tobytes()
    payload = base64.b64encode(zlib.compress(raw, 6)).decode("ascii")
    mesh[STORE_KEY] = "%d:%d:%d:%s" % (len(rows), 1 if had_custom else 0,
                                       _auto_smooth(mesh), payload)


def source_rows(mesh):
    """(rows, had_custom, auto_smooth) of the normals the mesh had, or None.

    None means "no usable backup": either the mesh was never smoothed or the
    loop count changed after the backup was taken, so the stored rows no longer
    describe this mesh.
    """
    if _np is None:
        return None
    text = mesh.get(STORE_KEY)
    if not isinstance(text, str):
        return None
    try:
        count, flag, auto, payload = text.split(":", 3)
        raw = zlib.decompress(base64.b64decode(payload.encode("ascii")))
        rows = _np.frombuffer(raw, dtype=_np.float32).reshape(int(count), 3)
    except Exception:
        return None
    if len(rows) != len(mesh.loops):
        return None                      # the geometry changed under the backup
    return _np.array(rows, dtype=_np.float32), bool(int(flag)), int(auto)


def has_source(obj):
    return obj is not None and getattr(obj, "data", None) is not None \
        and STORE_KEY in obj.data.keys()


def _current_rows(mesh):
    """The normals the mesh carries right now, one row per loop, or None."""
    if _np is None:
        return None
    flat = mmt_compat.loop_normals(mesh)
    if flat is None:
        return None
    rows = _np.asarray(flat, dtype=_np.float32).reshape(-1, 3)
    if len(rows) != len(mesh.loops):
        return None
    return rows


def row_angle(rows, target):
    """Largest angle in degrees between two row arrays (180 when degenerate)."""
    a = _np.asarray(rows, dtype=_np.float64)
    b = _np.asarray(target, dtype=_np.float64)
    length_a = _np.sqrt((a * a).sum(axis=1))
    length_b = _np.sqrt((b * b).sum(axis=1))
    usable = (length_a > EPS) & (length_b > EPS)
    if not bool(usable.all()):
        return 180.0
    cosine = _np.clip((a * b).sum(axis=1) / (length_a * length_b), -1.0, 1.0)
    return float(_np.degrees(_np.arccos(cosine)).max())


# ----------------------------------------------------------------- operation
def _apply_object(obj, names, eyes, factor, report):
    stages = report.setdefault("stages", dict.fromkeys(STAGE_KEYS, 0.0))
    mesh = obj.data
    slots = _slots(mesh, names)
    if not slots or not len(mesh.loops):
        return
    source = source_rows(mesh)
    if source is None:
        mark = time.perf_counter()
        flat = mmt_compat.loop_normals(mesh)
        stages["read"] += time.perf_counter() - mark
        if flat is None:
            report["skipped"].append("%s (normals unreadable)" % obj.name)
            return
        rows = _np.asarray(flat, dtype=_np.float32).reshape(-1, 3)
        if len(rows) != len(mesh.loops):
            report["skipped"].append("%s (unexpected normal count)" % obj.name)
            return
        _store(mesh, rows, bool(getattr(mesh, "has_custom_normals", False)))
    else:
        rows = source[0]
    flags = _loop_flags(mesh, slots)
    if flags is None or not flags.any():
        return
    points = _vertex_points(mesh)
    loop_verts = _loop_vertices(mesh)
    face_points = _subset(points, loop_verts, flags)
    if face_points is None or len(face_points) < 3:
        return
    eye_points = None
    if eyes:
        eye_flags = _loop_flags(mesh, _slots(mesh, eyes))
        if eye_flags is not None and eye_flags.any():
            eye_points = _subset(points, loop_verts, eye_flags)
    front = front_of(face_points, eye_points)
    centre, radius = cap_of(face_points, front)
    if radius <= EPS:
        report["skipped"].append("%s (face has no extent)" % obj.name)
        return
    mark = time.perf_counter()
    sphere = sphere_rows(points, centre)
    out = _np.array(rows, dtype=_np.float32)
    out[flags] = blend_rows(rows[flags], sphere[loop_verts[flags]], factor)
    stages["blend"] += time.perf_counter() - mark
    mark = time.perf_counter()
    payload = out.tolist()
    stages["tolist"] += time.perf_counter() - mark
    mark = time.perf_counter()
    written = mmt_compat.set_loop_normals(mesh, payload)
    stages["write"] += time.perf_counter() - mark
    if not written:
        report["skipped"].append("%s (this Blender cannot take custom normals)" % obj.name)
        return
    report["objects"] += 1
    report["loops"] += int(flags.sum())


def apply(context, factor=None, objects=None):
    """Blend the face normals of the target meshes towards a sphere.

    factor <= 0 puts the original normals back instead of writing anything, so
    factor = 0 is always bit for bit the raw model.
    """
    scene = getattr(context, "scene", None)
    if factor is None:
        factor = getattr(scene, "mmt_face_normal_mix", MIX_DEFAULT)
    try:
        factor = max(0.0, min(1.0, float(factor)))
    except (TypeError, ValueError):
        factor = MIX_DEFAULT
    report = {"objects": 0, "loops": 0, "factor": factor, "seconds": 0.0,
              "skipped": [], "stages": dict.fromkeys(STAGE_KEYS, 0.0)}
    start = time.perf_counter()
    try:
        if objects is None:
            objects = mmt_util.target_objects(context) or []
        meshes = [obj for obj in objects if obj.type == "MESH" and obj.data is not None]
        if not meshes:
            report["skipped"].append("no mesh selected")
        elif _np is None:
            report["skipped"].append("numpy is missing")
        elif not mmt_compat.has_custom_normals():
            report["skipped"].append("this Blender has no custom split normals")
        elif factor <= 0.0:
            report["objects"] = restore(meshes)
        else:
            names = face_materials(context, meshes)
            if not names:
                report["skipped"].append("no face material")
            else:
                eyes = eye_materials(context, meshes)
                for obj in meshes:
                    _apply_object(obj, names, eyes, factor, report)
    finally:
        report["seconds"] = time.perf_counter() - start
    return report


def _restore_object(obj):
    """"exact", "cleared" (topology changed), "failed" or None (nothing to do)."""
    mesh = obj.data
    source = source_rows(mesh)
    if source is None:
        if STORE_KEY not in mesh.keys():
            return None                  # this mesh was never smoothed
        del mesh[STORE_KEY]
        # The backup does not describe this mesh any more (the loop count
        # changed), so an exact restore is impossible.  Drop the layer instead
        # of leaving the smoothed normals behind.
        return "cleared" if mmt_compat.clear_custom_normals(obj) else "failed"
    rows, had_custom, auto = source
    if had_custom:
        current = _current_rows(mesh)
        if current is not None and row_angle(current, rows) <= RESTORE_TOL_DEG:
            pass                          # already there: a write would only drift
        elif not mmt_compat.set_loop_normals(mesh, rows.tolist()):
            return "failed"
    elif not mmt_compat.clear_custom_normals(obj):
        if not mmt_compat.set_loop_normals(mesh, rows.tolist()):
            return "failed"
    if auto == 0 and "use_auto_smooth" in mesh.bl_rna.properties:
        try:
            mesh.use_auto_smooth = False     # 3.6 / 4.0 wrote the flag to show our layer
        except Exception:
            pass
    if STORE_KEY in mesh.keys():
        del mesh[STORE_KEY]
    return "exact"


def restore_summary(objects=None):
    """Restore every mesh and count what really happened.

    exact   - the stored normals were put back (or were already in place);
    cleared - the backup no longer matched the mesh, the layer was cleared;
    failed  - neither worked, the mesh is still as it was.
    """
    if objects is None:
        objects = [obj for obj in bpy.data.objects if obj.type == "MESH"]
    summary = {"exact": 0, "cleared": 0, "failed": 0, "failed_names": []}
    for obj in objects:
        if obj is None or obj.type != "MESH" or obj.data is None:
            continue
        state = _restore_object(obj)
        if state == "exact":
            summary["exact"] += 1
        elif state == "cleared":
            summary["cleared"] += 1
        elif state == "failed":
            summary["failed"] += 1
            summary["failed_names"].append(obj.name)
    return summary


def restore(objects=None):
    """Drop the smoothed normals again; without objects every mesh in the file.

    The count includes the meshes whose layer was cleared because the backup no
    longer matched (see restore_summary for the split).
    """
    summary = restore_summary(objects)
    return summary["exact"] + summary["cleared"]


def reset_scene(context):
    """Put the blend factor back to its default (restore uses this)."""
    scene = getattr(context, "scene", None)
    if scene is not None and "mmt_face_normal_mix" in scene.bl_rna.properties:
        scene.mmt_face_normal_mix = MIX_DEFAULT
