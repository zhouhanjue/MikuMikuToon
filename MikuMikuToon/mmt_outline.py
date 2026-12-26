import traceback

import bpy

from . import mmt_compat


OUTLINE_MATERIAL = "mmt_outline"
OUTLINE_MODIFIER = "mmt_outline"


OUTLINE_COLOUR = (0.02, 0.02, 0.03, 1.0)


def outline_material(colour=None):
    mat = bpy.data.materials.get(OUTLINE_MATERIAL)
    if mat is None:
        mat = bpy.data.materials.new(OUTLINE_MATERIAL)
        mat.use_nodes = True
        tree = mat.node_tree
        tree.nodes.clear()
        emission = tree.nodes.new("ShaderNodeEmission")
        emission.location = (-200, 0)
        output = tree.nodes.new("ShaderNodeOutputMaterial")
        output.location = (60, 0)
        tree.links.new(emission.outputs["Emission"], output.inputs["Surface"])
        mat.use_backface_culling = True
        # EEVEE Next keeps a shadow-culling flag per material: the hull is
        # camera-only geometry and must not be culled out of / cast into the
        # shadow pass, otherwise the body loses its shadow where the hull is
        for name, value in (("use_backface_culling_shadow", True),
                            ("visible_shadow", False)):
            try:
                if mmt_compat.has(mat, name):
                    setattr(mat, name, value)
            except Exception as error:
                print("[MikuMikuToon] setting %s on the outline material failed: %s"
                      % (name, error))
        from . import mmt_edge
        mmt_edge.apply_backface_cull(tree, emission, output)

        if mmt_compat.has(mat, "shadow_method"):
            try:
                mat.shadow_method = "NONE"
            except Exception:
                pass
    write = tuple(OUTLINE_COLOUR[:3] if colour is None else tuple(colour)[:3])
    # applied on every call, not only on creation: a material carried over from
    # an older file must pick the EEVEE Next shadow flags up too
    for name, value in (("use_backface_culling", True),
                        ("use_backface_culling_shadow", True),
                        ("visible_shadow", False)):
        try:
            if mmt_compat.has(mat, name):
                setattr(mat, name, value)
        except Exception as error:
            print("[MikuMikuToon] setting %s on the outline material failed: %s"
                  % (name, error))
    for node in mat.node_tree.nodes:
        if node.bl_idname == "ShaderNodeEmission":
            node.inputs["Color"].default_value = write + (1.0,)
            node.inputs["Strength"].default_value = 1.0
    mat.diffuse_color = write + (1.0,)
    return mat


def outline_objects(objects=()):
    return [obj for obj in (objects or list(bpy.data.objects))
            if getattr(obj, "type", "") == "MESH"
            and obj.modifiers.get(OUTLINE_MODIFIER) is not None]


def has_outline(objects=()):
    return bool(outline_objects(objects))


OUTLINE_MIN_DIM_RATIO = 0.02


def silhouette_targets(objects):
    """Only the parts big enough to show a rim: a 3 mm button never needs its
    own inverted hull, and every hull costs a full extra pass of that mesh."""
    pool = [obj for obj in (objects or ())
            if getattr(obj, "type", "") == "MESH" and obj.data is not None
            and not obj.hide_viewport and not obj.hide_render]
    sizes = []
    for obj in pool:
        try:
            sizes.append((obj, float(max(obj.dimensions))))
        except Exception:
            sizes.append((obj, 0.0))
    reference = [size for obj, size in sizes
                 if not str(obj.name).upper().startswith(("WGT", "MMD_RIGID"))]
    biggest = max(reference or [size for _, size in sizes], default=0.0)
    if biggest <= 0.0:
        return pool
    limit = biggest * OUTLINE_MIN_DIM_RATIO
    return [obj for obj, size in sizes if size >= limit]


def create(objects, thickness=0.08, colour=None, silhouette_only=True):
    material = outline_material(colour)
    added = 0
    pool = silhouette_targets(objects) if silhouette_only else (objects or ())
    for obj in pool:
        if getattr(obj, "type", "") != "MESH" or obj.data is None:
            continue
        existing = obj.modifiers.get(OUTLINE_MODIFIER)
        if existing is not None:
            try:
                if getattr(existing, "use_quality_normals", False):
                    existing.use_quality_normals = False
            except Exception:
                pass
            continue

        for slot in obj.data.materials:
            if slot is material:
                break
        else:
            obj.data.materials.append(material)
        offset = len(obj.data.materials) - 1
        modifier = obj.modifiers.new(OUTLINE_MODIFIER, "SOLIDIFY")
        modifier.thickness = slider_metres(thickness)
        modifier.offset = 1.0
        modifier.use_flip_normals = True
        modifier.use_rim = False
        modifier.use_quality_normals = False
        modifier.material_offset = offset
        added += 1
    return added


def set_width(objects, thickness):
    thickness = slider_metres(thickness)
    changed = 0
    for obj in outline_objects(objects):
        modifier = obj.modifiers[OUTLINE_MODIFIER]
        modifier.thickness = thickness
        try:
            modifier.use_quality_normals = False
            modifier.use_rim = False
        except Exception:
            pass
        changed += 1
    return changed


def remove(objects=(), everywhere=False):


    pool = list(bpy.data.objects) if everywhere else objects
    targets = outline_objects(pool)
    removed = 0
    for obj in targets:
        modifier = obj.modifiers.get(OUTLINE_MODIFIER)
        if modifier is not None:
            try:
                obj.modifiers.remove(modifier)
                removed += 1
            except Exception as error:
                print("[MikuMikuToon] failed to remove the outline modifier: %s" % error)


        if obj.data is not None:
            slots = obj.data.materials
            for index in range(len(slots) - 1, -1, -1):
                if slots[index] is not None \
                        and slots[index].name == OUTLINE_MATERIAL:

                    slots.pop(index=index)
    material = bpy.data.materials.get(OUTLINE_MATERIAL)
    if material is not None and material.users == 0:
        try:
            bpy.data.materials.remove(material)
        except Exception:
            pass
    return removed



def draw_controls(layout, context):
    scene = context.scene
    row = layout.row(align=True)
    row.prop(scene, "mmt_edge_scale", text="Outline Thickness")
    if hasattr(scene, "mmt_edge_fast"):
        row = layout.row(align=True)
        row.prop(scene, "mmt_edge_fast", text="Fast Outline (High FPS)")
    if hasattr(scene, "mmt_edge_distance_soft"):
        row = layout.row(align=True)
        row.enabled = not bool(getattr(scene, "mmt_edge_fast", False))
        row.prop(scene, "mmt_edge_distance_soft", text="Soft Distance Outline (Close-Up / Far)")
    if hasattr(scene, "mmt_edge_adaptive"):
        row = layout.row(align=True)
        row.enabled = not bool(getattr(scene, "mmt_edge_fast", False))
        row.prop(scene, "mmt_edge_adaptive", text="Adaptive Outline (Geometry Nodes)")
        if bool(getattr(scene, "mmt_edge_fast", False)):
            layout.label(text="fast: instanced Geometry Nodes hull (~5x faster animation playback)",
                         icon="PLAY")
        elif bool(getattr(scene, "mmt_edge_adaptive", False)):
            layout.label(text="experimental: the Geometry Nodes hull follows the camera; untick to go back to the classic Solidify shell",
                         icon="EXPERIMENTAL")
        else:
            layout.label(text="default: classic Solidify hull (works on any build)", icon="INFO")
    else:
        layout.label(text="the adaptive outline switch is not registered", icon="ERROR")
    row = layout.row(align=True)
    row.scale_y = 1.2
    row.operator("mikumikutoon.outline_rebuild", text="Enable / Rebuild Outlines",
                 icon="MOD_SOLIDIFY")
    row.operator("mikumikutoon.outline_remove_all", text="Remove Outlines", icon="X")
    status = ""
    try:
        status = str(scene.get("mmt_edge_status", "") or "")
    except Exception:
        status = ""
    if status:
        kind = ""
        try:
            kind = str(scene.get("mmt_edge_status_kind", "") or "")
        except Exception:
            kind = ""
        layout.label(text=status, icon="ERROR" if kind == "ERROR" else "INFO")
    row = layout.row(align=True)
    row.prop(scene, "mmt_edge_use_color", text="Use One Outline Colour")
    sub = row.row(align=True)
    sub.enabled = bool(getattr(scene, "mmt_edge_use_color", False))
    sub.prop(scene, "mmt_edge_color", text="")


def _package():
    import sys
    return sys.modules.get(__package__)


def _edge_module():
    import sys
    if not __package__:
        return None
    return sys.modules.get(__package__ + ".mmt_edge")


def _vertex_scale():
    """The per-vertex factor the MMD edge hull already applies (0.02)."""
    edge = _edge_module()
    try:
        return float(getattr(edge, "EDGE_VERTEX_SCALE", 0.02))
    except (TypeError, ValueError):
        return 0.02


def slider_metres(thickness):
    """The slider is an MMD edge unit, not metres: 0.25 means 5 mm, never 0.25 m."""
    return max(1e-4, float(thickness) * _vertex_scale())


def _targets(context):
    from . import mmt_util
    targets = mmt_util.target_objects(context)
    materials = mmt_util.target_materials(context) or [
        slot.material for obj in targets
        for slot in obj.material_slots if slot.material is not None]
    return targets, materials, mmt_util


def _reapply(scene, context, quiet=True):
    """Rebuild through exactly the path the Apply button used to run."""
    targets, materials, util = _targets(context)
    if not targets:
        return ""
    package = _package()
    apply_outline = getattr(package, "apply_outline", None)
    if apply_outline is None:
        return ""
    return apply_outline(targets, materials,
                         float(getattr(scene, "mmt_edge_scale", 0.08)),
                         util.edge_colour(scene), quiet=quiet)


def colour_changed(self, context):
    """re-paint the outline now instead of waiting for the next one-click"""
    scene = getattr(context, "scene", None) if context is not None else None
    if scene is None:
        return
    try:
        done = _reapply(scene, context)
    except Exception as error:
        print("[MikuMikuToon] outline colour refresh failed: %s" % error)
        return
    print("[MikuMikuToon] outline colour refresh: %s" % done)


def width_changed(self, context):
    """live thickness: widen the hulls that already exist, build them once if none do"""
    scene = getattr(context, "scene", None) if context is not None else None
    if scene is None:
        return
    width = float(getattr(scene, "mmt_edge_scale", 0.08))
    try:
        targets, _materials, _util = _targets(context)
        edge = _edge_module()
        touched = 0
        setter = getattr(edge, "set_thickness", None) if edge is not None else None
        if callable(setter):
            for obj in targets:
                try:
                    if setter(obj, width):
                        touched += 1
                except Exception:
                    pass
        changed = set_width(targets, width)
        if touched or changed:
            print("[MikuMikuToon] outline width %.4f on %d hull(s)" % (width, touched + changed))
            return
        # nothing was there to widen: build the edge hull once instead of
        # leaving the slider dead (mmt_edge maps the value through the group weight)
        creator = getattr(edge, "create", None) if edge is not None else None
        if callable(creator) and targets:
            try:
                made = creator(targets, thickness=width)
            except Exception as error:
                made = 0
                print("[MikuMikuToon] could not build the outline hull: %s" % error)
            if made:
                try:
                    from . import mmt_materials
                    mmt_materials.drop_disabled_edges(targets)
                except Exception:
                    pass
                print("[MikuMikuToon] outline width %.4f built %d hull(s)" % (width, made))
                return
        done = _reapply(scene, context)
    except Exception as error:
        print("[MikuMikuToon] outline width refresh failed: %s" % error)
        return
    print("[MikuMikuToon] outline width %.4f: %s" % (width, done))


def _verify_shell(edge, targets, adaptive):
    """Say it out loud when the rebuilt hull does not match the switch."""
    group_name = getattr(edge, "EDGE_VERTEX_GROUP", "mmd_edge_preview")
    modifier_name = getattr(edge, "EDGE_MODIFIER", "mmd_edge_preview")
    wanted = "NODES" if adaptive else "SOLIDIFY"
    broken = []
    for obj in targets:
        modifier = obj.modifiers.get(modifier_name)
        kind = getattr(modifier, "type", None) if modifier is not None else None
        if kind != wanted or obj.vertex_groups.get(group_name) is None:
            broken.append(str(getattr(obj, "name", "?")))
    if broken:
        print("[MikuMikuToon] warning: the outline hull did not follow the switch on %d mesh(es): %s"
              % (len(broken), ", ".join(broken[:3])))


def _t(text):
    """The english key, translated when the interface language is chinese."""
    try:
        translated = bpy.app.translations.pgettext(text)
        return translated or text
    except Exception:
        return text


def _mode_name(adaptive, fast=False):
    if fast:
        return _t("Fast Instance Outline")
    return _t("Geometry Nodes") if adaptive else _t("classic Solidify")


def shell_metres(obj):
    """The shell thickness in metres, read through the public mmt_edge interface.

    create() writes the slider value on the modifier and the per-vertex factor
    (EDGE_VERTEX_SCALE) into the vertex group, so the visible shell is
    width x weight. Both ends are read here; nothing about the numbers is assumed.
    """
    edge = _edge_module()
    if edge is None or obj is None:
        return 0.0
    modifier_name = getattr(edge, "EDGE_MODIFIER", "mmd_edge_preview")
    group_name = getattr(edge, "EDGE_VERTEX_GROUP", "mmd_edge_preview")
    modifiers = getattr(obj, "modifiers", None)
    modifier = modifiers.get(modifier_name) if modifiers is not None else None
    if modifier is None:
        return 0.0
    reader = getattr(edge, "set_thickness", None)
    if not callable(reader):
        return 0.0
    try:
        width = float(reader(obj, None))
    except (TypeError, ValueError):
        return 0.0
    scale = float(getattr(edge, "EDGE_VERTEX_SCALE", 0.02))
    if mmt_compat.modifier_kind(modifier) == "NODES":
        return width * scale
    factor = float(getattr(modifier, "thickness_vertex_group", 0.0))
    weight = scale
    group = obj.vertex_groups.get(group_name)
    if group is not None and getattr(obj, "data", None) is not None:
        peak = 0.0
        for vertex in list(obj.data.vertices)[:20000]:
            for entry in vertex.groups:
                if entry.group == group.index:
                    peak = max(peak, float(entry.weight))
        if peak > 0.0:
            weight = peak
    return width * (factor + (1.0 - factor) * weight)


def _outline_pool():
    """Every mesh that already carries an outline of either kind (no selection)."""
    edge = _edge_module()
    names = [getattr(edge, "EDGE_MODIFIER", "mmd_edge_preview"), OUTLINE_MODIFIER]
    prefixes = (getattr(edge, "EDGE_PREFIX", "mmd_edge."), OUTLINE_MATERIAL)
    found = []
    for obj in list(bpy.data.objects):
        if getattr(obj, "type", "") != "MESH" or getattr(obj, "data", None) is None:
            continue
        if any(obj.modifiers.get(name) is not None for name in names):
            found.append(obj)
            continue
        if any(slot.material is not None
               and str(slot.material.name or "").startswith(prefixes)
               for slot in obj.material_slots):
            found.append(obj)
    return found


def _pool_materials(objects):
    materials = []
    for obj in objects:
        for slot in obj.material_slots:
            if slot.material is not None and slot.material not in materials:
                materials.append(slot.material)
    return materials


def _live_materials(materials):
    """Drop stale material pointers: one deleted material must not stop the rebuild."""
    alive = []
    for mat in materials or ():
        try:
            if mat is not None and mat.name:
                alive.append(mat)
        except ReferenceError:
            continue
    return alive


def _remember(scene, status, kind):
    print("[MikuMikuToon] outline status: %s" % status)
    if scene is None:
        return
    try:
        scene["mmt_edge_status"] = status
        scene["mmt_edge_status_kind"] = kind
    except Exception:
        traceback.print_exc()


def selfcheck(scene, targets, adaptive, width, fast=False):
    """Count the hulls that were really built and say how thin the thinnest is."""
    edge = _edge_module()
    modifier_name = getattr(edge, "EDGE_MODIFIER", "mmd_edge_preview")
    group_name = getattr(edge, "EDGE_VERTEX_GROUP", "mmd_edge_preview")
    wanted = "NODES" if (fast or adaptive) else "SOLIDIFY"
    built = [obj for obj in targets if obj.modifiers.get(modifier_name) is not None]
    matching = [obj for obj in built
                if mmt_compat.modifier_kind(obj.modifiers[modifier_name]) == wanted]
    thinnest = min([shell_metres(obj) for obj in built], default=0.0)
    print("[MikuMikuToon] outline self-check: targets=%d hulls=%d wanted=%s matching=%d "
          "group=%s thinnest=%.6f m width=%.4f"
          % (len(targets), len(built), wanted, len(matching), group_name, thinnest, width))
    if not built:
        kind = "ERROR"
        status = _t("the outline did not build: 0 modifier on %d mesh(es) | width %.4f | adaptive %s") \
            % (len(targets), width, adaptive)
        print("[MikuMikuToon] outline diagnostic: %d target(s), 0 %s modifier, width %.4f, "
              "adaptive=%s" % (len(targets), modifier_name, width, adaptive))
    elif thinnest < 0.0001:
        kind = "ERROR"
        status = _t("the outline hull is thinner than 0.1 mm: %d hull(s), thinnest %.6f m") \
            % (len(built), thinnest)
        print("[MikuMikuToon] outline diagnostic: thinnest shell %.6f m on %d hull(s), "
              "width %.4f, adaptive=%s" % (thinnest, len(built), width, adaptive))
    elif len(matching) < len(built):
        kind = "WARNING"
        status = _t("the outline did not follow the switch: %d of %d hull(s) are %s") \
            % (len(built) - len(matching), len(built), _mode_name(adaptive, fast=fast))
    else:
        kind = "INFO"
        status = _t("outline rebuilt: %d hull(s), shell %.6f m | %s") \
            % (len(built), thinnest, _mode_name(adaptive, fast=fast))
    _remember(scene, status, kind)
    return {"targets": len(targets), "hulls": len(built), "matching": len(matching),
            "thinnest": thinnest, "adaptive": bool(adaptive), "fast": bool(fast), "width": width,
            "objects": list(targets), "status": status, "status_kind": kind}


def rebuild(context=None):
    """Drop every outline hull on the targets, then build the one the switch asks for."""
    context = context if context is not None else getattr(bpy, "context", None)
    scene = getattr(context, "scene", None)
    edge = _edge_module()
    empty = {"targets": 0, "hulls": 0, "matching": 0, "thinnest": 0.0,
             "adaptive": False, "fast": False, "width": 0.0, "objects": [], "status": "",
             "status_kind": ""}
    if scene is None or edge is None:
        print("[MikuMikuToon] outline rebuild skipped: no scene or the edge module is not loaded")
        return empty
    width = float(getattr(scene, "mmt_edge_scale", 0.08))
    adaptive = bool(getattr(scene, "mmt_edge_adaptive", False))
    fast = bool(getattr(scene, "mmt_edge_fast", False))
    targets, materials, util = [], [], None
    try:
        targets, materials, util = _targets(context)
    except Exception:
        traceback.print_exc()
    if not targets:
        # nothing selected: put the outline back on whatever already carries one
        targets = _outline_pool()
        materials = _pool_materials(targets)
        util = util or _util_module()
    else:
        targets = [obj for obj in targets if getattr(obj, "type", "") == "MESH"]
        try:
            selected = list(getattr(context, "selected_objects", ()) or ())
        except Exception:
            selected = []
        if not selected:
            # no selection at all: the whole scene's outlined meshes are fair game
            extra = [obj for obj in _outline_pool() if obj not in targets]
            targets += extra
            if not materials:
                materials = _pool_materials(targets)
    if not targets:
        print("[MikuMikuToon] outline rebuild: nothing selected and no mesh carries an outline yet")
        status = _t("no mesh to outline: select the model first")
        _remember(scene, status, "ERROR")
        empty.update({"status": status, "status_kind": "ERROR", "adaptive": adaptive,
                      "width": width})
        return empty
    # drop first: keeping the old modifier would keep its type and lose the group
    remover = getattr(edge, "remove", None)
    if callable(remover):
        try:
            remover(targets)
        except Exception:
            traceback.print_exc()
    creator = getattr(edge, "create", None)
    soft_dist = bool(getattr(scene, "mmt_edge_distance_soft", True)) and not fast
    if callable(creator):
        try:
            creator(targets, thickness=width, soft_distance=soft_dist)
        except Exception:
            traceback.print_exc()
    else:
        print("[MikuMikuToon] outline rebuild: mmt_edge.create is missing")
    # edge.remove() deletes the now unused mmd_edge.* materials, so the list
    # collected above can hold dead pointers: re-check it right before painting
    materials = _live_materials(materials)
    if materials:
        try:
            from . import mmt_materials
            colour = util.edge_colour(scene) if util is not None else None
            mmt_materials.apply_edge_preview(materials, thickness=width,
                                             colour=colour, objects=targets)
        except Exception:
            traceback.print_exc()
    return selfcheck(scene, targets, adaptive or soft_dist, width, fast=fast)


def remove_all(scene=None):
    """Remove both outline kinds from the whole file, everywhere."""
    scene = scene if scene is not None else getattr(bpy.context, "scene", None)
    removed = 0
    edge = _edge_module()
    if edge is not None:
        try:
            removed += int(edge.remove(everywhere=True) or 0)
        except Exception:
            traceback.print_exc()
    try:
        removed += int(remove(everywhere=True) or 0)
    except Exception:
        traceback.print_exc()
    status = _t("outlines removed: %d") % removed
    _remember(scene, status, "INFO")
    return removed


def _util_module():
    import sys
    if not __package__:
        return None
    return sys.modules.get(__package__ + ".mmt_util")


def adaptive_changed(self, context):
    """swap Geometry Nodes <-> classic Solidify by rebuilding the edge hull now"""
    try:
        scene = getattr(context, "scene", None) if context is not None else None
        if scene is None:
            return
        result = rebuild(context)
        targets = list(result.get("objects") or ())
        edge = _edge_module()
        adaptive = bool(getattr(scene, "mmt_edge_adaptive", False))
        fast = bool(getattr(scene, "mmt_edge_fast", False))
        if targets and edge is not None:
            _verify_shell(edge, targets, fast or adaptive)
        print("[MikuMikuToon] outline switched to %s: %d hull(s), thinnest %.6f m"
              % (_mode_name(adaptive, fast=fast), len(targets), float(result.get("thinnest") or 0.0)))
    except Exception:
        traceback.print_exc()
        return
    mode = "Fast Instance Outline" if fast else ("Geometry Nodes" if adaptive else "classic Solidify")
    print("[MikuMikuToon] outline switched to %s: %d hull(s)" % (mode, len(targets)))


def fast_changed(self, context):
    """Switch to/from high-FPS instanced Geometry Nodes outline immediately."""
    adaptive_changed(self, context)
