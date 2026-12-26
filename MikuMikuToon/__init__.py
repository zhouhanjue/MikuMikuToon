bl_info = {
    "name": "MikuMikuToon",
    "author": "BVan / DEEPSEEK",
    "version": (5, 0, 5),
    "blender": (3, 6, 0),
    "location": "3D View > N Panel > MMT",
    "description": "Toon shading for MMD / FBX models: reads the native materials, one-click apply, outline, eye shadow, glow.",
    "category": "Material",
    "support": "COMMUNITY",
}

import json
import os
import time
import traceback

if "bpy" in locals():
    import importlib as _importlib
    import sys as _sys
    _prefix = __name__ + "."
    for _mname in (
        "mmt_compat", "mmt_layout",
        "mmt_names", "mmt_util", "mmt_progress", "mmt_shading", "mmt_cycles",
        "mmt_edge", "mmt_outline", "mmt_detail", "mmt_face_normal", "mmt_face_sdf",
        "mmt_face_sdf_studio",
        "mmt_fringe", "mmt_glow", "mmt_glowsrc", "mmt_expression", "mmt_materials",
        "mmt_seethrough", "mmt_i18n", "mmt_endfield",
    ):
        _mod = _sys.modules.get(_prefix + _mname)
        if _mod is not None:
            try:
                _importlib.reload(_mod)
            except Exception:
                pass

import bpy
import io

from . import mmt_compat
from . import mmt_cycles
from . import mmt_detail
from . import mmt_edge
from . import mmt_face_normal
from . import mmt_face_sdf_studio
from . import mmt_glow, mmt_glowsrc
from . import mmt_expression
from . import mmt_i18n
from . import mmt_materials
from . import mmt_names
from . import mmt_outline
from . import mmt_progress
from . import mmt_seethrough
from . import mmt_shading
from . import mmt_util


_VERSION = ".".join(str(part) for part in bl_info["version"])


LEGACY_CREDIT = "渲染 MikuMikuToon - BVan"
SUPPORT_URL = "https://ifdian.net/a/bvan01"

STAMP_TEXT = "MikuMikuToon - BVan"
STAMP_OFF_FIELDS = (
    "use_stamp_date", "use_stamp_time", "use_stamp_render_time", "use_stamp_frame",
    "use_stamp_frame_range", "use_stamp_memory", "use_stamp_hostname", "use_stamp_camera",
    "use_stamp_lens", "use_stamp_scene", "use_stamp_marker", "use_stamp_filename",
    "use_stamp_sequencer_strip", "use_stamp_labels",
)
CREDIT_ARMED = "mmt_credit_armed"
CREDIT_SAVED = "mmt_credit_saved"
CREDIT_OWN_TEXT = (
    STAMP_TEXT,
    LEGACY_CREDIT,
    "未授权修改版 / UNAUTHORIZED MODIFIED COPY",
    "未验证副本 / UNVERIFIED COPY",
)


def toon_active(scene):
    """Toon shading on: either the EEVEE shadow toon or the Cycles toon toggle."""
    if scene is None:
        return False
    return bool(getattr(scene, "mmt_shadow_toon", False)) or bool(getattr(scene, "mmt_cycles_toon", False))


def _credit_value_is(render, name, value):
    current = getattr(render, name, None)
    if isinstance(value, (list, tuple)):
        try:
            here = [float(part) for part in current]
            want = [float(part) for part in value]
        except Exception:
            return False
        if len(here) != len(want):
            return False
        return all(abs(a - b) <= 1e-4 for a, b in zip(here, want))
    if isinstance(value, float):
        try:
            return abs(float(current) - value) <= 1e-4
        except Exception:
            return current == value
    return current == value


def disarm_credit_stamp(target):
    """Clean up any render stamp written by an older pre-open-source build."""
    render = getattr(target, "render", None)
    if render is None:
        return False
    if not target.get(CREDIT_ARMED):
        if getattr(render, "stamp_note_text", "") not in CREDIT_OWN_TEXT:
            return False
        changed = False
        if _has(render, "stamp_note_text") and getattr(render, "stamp_note_text", ""):
            changed = _set(render, "stamp_note_text", "") or changed
        if _has(render, "use_stamp_note") and getattr(render, "use_stamp_note", False):
            changed = _set(render, "use_stamp_note", False) or changed
        if getattr(render, "use_stamp", False):
            changed = _set(render, "use_stamp", False) or changed
        return changed
    saved = {}
    raw = target.get(CREDIT_SAVED)
    if isinstance(raw, str) and raw:
        try:
            saved = json.loads(raw) or {}
        except Exception:
            saved = {}
        if not isinstance(saved, dict):
            saved = {}
    changed = False
    for name in ("use_stamp", "use_stamp_note", "stamp_note_text", "stamp_font_size"):
        if not _has(render, name):
            continue
        want = saved.get(name, "" if name == "stamp_note_text" else False)
        if name == "stamp_note_text" and want in CREDIT_OWN_TEXT:
            want = ""
        if not _credit_value_is(render, name, want):
            changed = _set(render, name, want) or changed
    for name in ("stamp_foreground", "stamp_background"):
        want = saved.get(name)
        if want and _has(render, name) and not _credit_value_is(render, name, want):
            changed = _set(render, name, tuple(want)) or changed
    for name in STAMP_OFF_FIELDS:
        want = saved.get(name)
        if want and _has(render, name) and not getattr(render, name, False):
            _set(render, name, True)
    try:
        del target[CREDIT_ARMED]
        del target[CREDIT_SAVED]
    except Exception:
        pass
    return changed


def clear_legacy_credit(target):
    return disarm_credit_stamp(target)


BLENDER_VERSION = mmt_compat.BLENDER_VERSION


def _has(obj, name):
    try:
        return hasattr(obj, name)
    except Exception:
        return False


def _set(obj, name, value):
    try:
        setattr(obj, name, value)
        return True
    except Exception as error:
        print("[MikuMikuToon] failed to write %s (skipped): %s" % (name, error))
        return False


def _scene_value(name, fallback=None):
    scene = getattr(bpy.context, "scene", None)
    if scene is None:
        return fallback
    if hasattr(scene, name):
        return getattr(scene, name)
    try:
        register_extra_props()
        register_scene_props()
    except Exception as error:
        print("[MikuMikuToon] failed to repair scene property %s: %s" % (name, error))
    if hasattr(scene, name):
        print("[MikuMikuToon] repaired the missing scene property %s" % (name,))
        return getattr(scene, name)
    return fallback


def register_extra_props():
    _register_prop(bpy.types.Scene, "mmt_material_props",
                   bpy.props.PointerProperty(type=mmt_names.MMTMaterialProperties),
                   _REGISTERED_PROPS)
    _register_prop(bpy.types.Scene, "mmt_mode", bpy.props.EnumProperty(
        name="Mode",
        items=[("REPLACE_MODEL", "Replace [Model] Materials", ""),
               ("REPLACE_SINGLE", "Replace a Single [Material]", "")],
        default="REPLACE_MODEL"), _REGISTERED_PROPS)
    _STYLE_SWITCH_GUARD = {"active": False}

    def _on_style_preset_change(scene, ctx=None):
        if scene is None or _STYLE_SWITCH_GUARD["active"] or mmt_compat.off_main_thread():
            return
        _STYLE_SWITCH_GUARD["active"] = True
        try:
            from . import mmt_endfield
            target = getattr(scene, "mmt_style_preset", mmt_shading.STYLE_GENSHIN)
            has_ef = any(m.name.startswith(mmt_endfield.BACKUP_PREFIX) for m in bpy.data.materials)
            has_mmt = any(m.name.startswith(BACKUP_PREFIX) for m in bpy.data.materials)
            if target == mmt_shading.STYLE_ENDFIELD:
                if has_ef:
                    mmt_endfield.sync_live_rig(scene)
                elif has_mmt and ctx is not None:
                    try:
                        bpy.ops.mikumikutoon.restore_model()
                        mmt_endfield.apply_endfield(ctx)
                    except Exception as error:
                        print("[MikuMikuToon] Endfield switch apply failed: %s" % error)
            else:
                if has_ef and ctx is not None:
                    try:
                        mmt_endfield.restore_endfield(ctx)
                        bpy.ops.mikumikutoon.start_all()
                    except Exception as error:
                        print("[MikuMikuToon] Endfield switch back failed: %s" % error)
                else:
                    mmt_shading.apply_style_preset(scene, context=ctx)
        finally:
            _STYLE_SWITCH_GUARD["active"] = False

    _register_prop(bpy.types.Scene, "mmt_style_preset", bpy.props.EnumProperty(
        name="Style Preset",
        items=[
            (mmt_shading.STYLE_GENSHIN, "Classic Toon (Default)",
             "Original MikuMikuToon cel-shading with zero extra overhead"),
            (mmt_shading.STYLE_ENDFIELD, "Endfield 1:1 (In-Game)",
             "1:1 Arknights: Endfield standalone PBR+NPR pipeline (zero external textures, 100% decoupled from Classic shaders)"),
        ],
        default=mmt_shading.STYLE_GENSHIN,
        update=_on_style_preset_change,
        description="Switch between Classic Toon (Default) and Endfield 1:1 in-game shaders"),
        _REGISTERED_PROPS)

    def _ef_sync_cb(scene, ctx=None):
        try:
            from . import mmt_endfield
            mmt_endfield.sync_live_rig(scene)
        except Exception as error:
            print("[MikuMikuToon] Endfield live sync failed: %s" % error)

    def _ef_outline_enable_cb(scene, ctx=None):
        try:
            from . import mmt_endfield
            mmt_endfield.update_outline_enable(scene)
        except Exception as error:
            print("[MikuMikuToon] Endfield outline enable update failed: %s" % error)

    def _ef_outline_cb(scene, ctx=None):
        try:
            from . import mmt_endfield
            mmt_endfield.update_outline_width(scene)
        except Exception as error:
            print("[MikuMikuToon] Endfield outline update failed: %s" % error)

    _register_prop(bpy.types.Scene, "ef_shadow_strength", bpy.props.FloatProperty(
        name="Endfield Shadow", default=0.0, min=0.0, max=1.0,
        description="Standalone Endfield shadow strength (0 = studio soft lit, 1 = full SDF/RD cel shadow)",
        update=_ef_sync_cb),
        _REGISTERED_PROPS)
    _register_prop(bpy.types.Scene, "ef_skin_sss", bpy.props.FloatProperty(
        name="Endfield Skin SSS", default=1.0, min=0.0, max=2.0,
        description="Standalone Endfield view-aligned Fresnel blush & subsurface strength on face/skin",
        update=_ef_sync_cb),
        _REGISTERED_PROPS)
    _register_prop(bpy.types.Scene, "ef_bangs_shadow_strength", bpy.props.FloatProperty(
        name="Endfield Bangs Shadow", default=1.0, min=0.0, max=2.0,
        description="Standalone Endfield hairshadow multiply strength on the forehead",
        update=_ef_sync_cb),
        _REGISTERED_PROPS)
    _register_prop(bpy.types.Scene, "ef_brow_through", bpy.props.FloatProperty(
        name="Endfield Brow Through", default=0.30, min=0.0, max=1.0,
        description="Show brows, lashes and a subtle iris through bangs without exposing skin",
        update=_ef_sync_cb),
        _REGISTERED_PROPS)
    _register_prop(bpy.types.Scene, "ef_show_skill", bpy.props.BoolProperty(
        name="Endfield Skill Equipment", default=False,
        description="Include optional skill meshes when applying Endfield shading"),
        _REGISTERED_PROPS)
    _register_prop(bpy.types.Scene, "ef_outline_enable", bpy.props.BoolProperty(
        name="Endfield Outline", default=True,
        description="Enable standalone Endfield inverted-hull outline (EF_Outline)",
        update=_ef_outline_enable_cb),
        _REGISTERED_PROPS)
    _register_prop(bpy.types.Scene, "ef_outline_width", bpy.props.FloatProperty(
        name="Endfield Outline Width", default=0.016, min=0.0, max=0.1,
        description="Thickness of the standalone Endfield outline",
        update=_ef_outline_cb),
        _REGISTERED_PROPS)
    _register_prop(bpy.types.Scene, "mmt_studio_tone", bpy.props.EnumProperty(
        name="Studio Tone",
        items=[
            ("AUTO", "Auto (Match Character)",
             "Automatically adapt studio shadow tint and rim strength to the character's palette"),
            ("COOL_WHITE", "Cool White Studio",
             "Bright cool lavender-white studio look (ideal for bright or cool-toned characters)"),
            ("WARM_CREAM", "Warm Cream Studio",
             "Soft warm peach-cream studio look (ideal for warm or pastel characters)"),
            ("NEUTRAL_PBR", "Neutral PBR Studio",
             "Neutral studio grey-white balance with crisp metallic PBR contrast"),
            ("DARK_POP", "Dark Character Boost",
             "Lifted shadow floor and stronger air rim so dark outfits stay crisp in bright studio"),
        ],
        default="AUTO",
        update=None,
        description="Select studio tone profile (Auto adapts to character palette)"),
        _REGISTERED_PROPS)


def _prop(layout, holder, name, **kwargs):
    if not _has(holder, name) and not (hasattr(holder, "get") and name in holder):
        return False
    try:
        layout.prop(holder, name, **kwargs)
        return True
    except Exception as error:
        print("[MikuMikuToon] failed to draw control %s (skipping this row): %s" % (name, error))
        return False


def _is_rigidbody_helper(obj):
    """Skip MMD physics proxy meshes when auto-discovering character meshes."""
    parent = getattr(obj, "parent", None)
    if parent is not None and str(getattr(parent, "name", "")).lower() == "rigidbodies":
        return True
    mesh = getattr(obj, "data", None)
    if mesh is None or len(getattr(mesh, "polygons", ())) < 60:
        return True
    if not any(getattr(slot, "material", None) is not None for slot in getattr(obj, "material_slots", ())):
        return True
    return False


def _face_sdf_targets(context):
    """Selected mesh objects; real character meshes in the scene when nothing is selected."""
    selected = [obj for obj in (getattr(context, "selected_objects", None) or ())
                if getattr(obj, "type", None) == "MESH"]
    if selected:
        return selected
    scene = getattr(context, "scene", None)
    meshes = [obj for obj in (getattr(scene, "objects", None) or ())
              if getattr(obj, "type", None) == "MESH"]
    characters = [obj for obj in meshes if not _is_rigidbody_helper(obj)]
    return characters or meshes


def _face_sdf_baked(context):
    """True when any target mesh already carries a face SDF bake (module may be absent)."""
    try:
        from . import mmt_face_sdf
    except Exception:
        return False
    for obj in _face_sdf_targets(context):
        try:
            if mmt_face_sdf.has_bake(obj):
                return True
        except Exception as error:
            print("[MikuMikuToon] face SDF state check failed on %s: %s" % (obj.name, error))
    return False


def _face_sdf_push_mask(context):
    """Face SDF drives the Shadow Mask: set it to 1.0 on the scene prop or the shading group."""
    pushed = False
    scene = getattr(context, "scene", None)
    if scene is not None and hasattr(scene, "mmt_shadow_mask"):
        try:
            scene.mmt_shadow_mask = 1.0
            pushed = True
        except Exception as error:
            print("[MikuMikuToon] scene mmt_shadow_mask: %s" % error)
    try:
        from . import mmt_shading
        group = bpy.data.node_groups.get(getattr(mmt_shading, "SHADING_GROUP", ""))
        if group is not None:
            mmt_shading.ensure_shadow_mask(group)
            pushed = True
    except Exception as error:
        print("[MikuMikuToon] shadow mask port: %s" % error)
    return pushed


class MIKUMIKUTOON_PT_panel(bpy.types.Panel):
    bl_label = "MikuMikuToon Toon"
    bl_idname = "MIKUMIKUTOON_PT_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'MMT'
    bl_order = 0

    def draw(self, context):

        try:
            _panel_body(self, context)
        except Exception as error:
            import traceback
            print("[MikuMikuToon] panel draw error (caught, the panel stays visible): %s" % error)
            traceback.print_exc()
            try:
                self.layout.label(text="MikuMikuToon: panel draw error, see the console", icon="ERROR")
            except Exception:
                pass


def credit_lines(context=None):
    """借物表正文：中 / 英 / 日 三套，只写「请注明渲染：渲染：BVan」。"""
    return (
        "\u8bf7\u5728\u501f\u7269\u8868\u6ce8\u660e\u6e32\u67d3\uff08\u5fc5\u987b\uff09\n"
        "\u6e32\u67d3\uff1aBVan\n"
        "\n"
        "Please credit the render:\n"
        "Render: BVan\n"
        "\n"
        "\u30ec\u30f3\u30c0\u30ea\u30f3\u30b0\u306e\u30af\u30ec\u30b8\u30c3\u30c8\u3092\u660e\u8a18\u3057\u3066\u304f\u3060\u3055\u3044\uff1a\n"
        "\u30ec\u30f3\u30c0\u30ea\u30f3\u30b0\uff1aBVan\n"
    )


CREDIT_BLOCKS = (
    ("zh", "\u8bf7\u5728\u501f\u7269\u8868\u6ce8\u660e\u6e32\u67d3\uff08\u5fc5\u987b\uff09\n\u6e32\u67d3\uff1aBVan\n"),
    ("en", "Please credit the render:\nRender: BVan\n"),
    ("ja", "\u30ec\u30f3\u30c0\u30ea\u30f3\u30b0\u306e\u30af\u30ec\u30b8\u30c3\u30c8\u3092\u660e\u8a18\u3057\u3066\u304f\u3060\u3055\u3044\uff1a\n\u30ec\u30f3\u30c0\u30ea\u30f3\u30b0\uff1aBVan\n"),
)


def ui_language():
    """\u754c\u9762\u8bed\u8a00\u7801\uff1azh / ja / \u5176\u4ed6\u4e00\u5f8b\u5f53 en\u3002"""
    try:
        code = str(bpy.context.preferences.view.language or "en_US").lower()
    except Exception:
        return "en"
    if code.startswith("zh"):
        return "zh"
    if code.startswith("ja"):
        return "ja"
    return "en"


def credit_lines_localized(context=None):
    """\u5f39\u7a97\u7528\uff1a\u53ea\u663e\u793a\u5f53\u524d\u754c\u9762\u8bed\u8a00\u90a3\u4e00\u5957\u3002"""
    wanted = ui_language()
    for code, block in CREDIT_BLOCKS:
        if code == wanted:
            return block
    return CREDIT_BLOCKS[1][1]


def credit_path(scene):
    render = getattr(scene, "render", None)
    if render is None:
        return ""
    try:
        path = bpy.path.abspath(render.filepath or "")
    except Exception:
        return ""
    if not path:
        return ""
    if path.endswith(("/", "\\")) or getattr(render, "is_movie_format", False):
        path = os.path.dirname(path.rstrip("/\\"))
    else:
        path = os.path.dirname(path)
    if not path:
        return ""
    return os.path.join(path, "借物表.txt")


def _credit_fallback_dir():
    """Where the credit table goes when the scene has no output folder yet."""
    for name in ("DESKTOP", "DOCUMENTS"):
        try:
            path = bpy.utils.user_resource(name)
        except Exception:
            path = ""
        if path and os.path.isdir(path):
            return path
    home = os.path.expanduser("~")
    return home if os.path.isdir(home) else ""


def write_credit(context=None):
    """把借物表写到渲染输出目录旁边；内容没变就不重写。"""
    if context is None:
        context = bpy.context
    scene = getattr(context, "scene", None) or bpy.context.scene
    target = credit_path(scene)
    if not target:
        return ""
    payload = credit_lines(context)
    try:
        if os.path.isfile(target):
            with io.open(target, encoding="utf-8") as handle:
                if handle.read() == payload:
                    return target
        directory = os.path.dirname(target)
        if directory and not os.path.isdir(directory):
            return ""
        with io.open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
        print("[MikuMikuToon] credit table written: %s" % target)
        return target
    except Exception as error:
        print("[MikuMikuToon] failed to write the credit table: %s" % error)
        return ""


def _credit_ready_banner(layout, context):
    """\u6e32\u67d3\u5b8c\u6210\u540e\u4e00\u76f4\u4eae\u7740\u7684\u6a2a\u5e45\uff0c\u6bd4\u5f39\u7a97\u96be\u9519\u8fc7\u3002"""
    scene = getattr(context, "scene", None)
    if scene is None or not scene.get("mmt_credit_ready"):
        return
    box = layout.box()
    box.alert = True
    box.label(text='Render finished - credit "Render: BVan"', icon="INFO")
    row = box.row(align=True)
    row.operator("mikumikutoon.copy_credit_short", text='Copy "Render: BVan"', icon="COPYDOWN")
    row.operator("mikumikutoon.credit_done", text='Copied', icon="CHECKMARK")


def _credit_box(layout, context):
    try:
        box = layout.box()
        row = box.row(align=True)
        row.scale_y = 1.3
        row.operator("mikumikutoon.copy_credit", text='Copy "Render: BVan"', icon="COPYDOWN")
        row.operator("mikumikutoon.save_credit", text="Save .txt", icon="FILE_TEXT")
    except Exception as error:
        print("[MikuMikuToon] failed to draw the credit box (skipped): %s" % error)


class MIKUMIKUTOON_OT_copy_credit(bpy.types.Operator):
    bl_idname = "mikumikutoon.copy_credit"
    bl_label = 'Copy "Render: BVan"'
    bl_description = "copy the render credit line to the clipboard"
    bl_options = {"REGISTER"}

    def execute(self, context):
        text = credit_short()
        try:
            context.window_manager.clipboard = text
        except Exception as error:
            self.report({"ERROR"}, "cannot write the clipboard: %s" % error)
            return {"CANCELLED"}
        scene = getattr(context, "scene", None)
        if scene is not None:
            scene["mmt_credit_ready"] = False
        self.report({"INFO"}, "credit table copied")
        return {"FINISHED"}


class MIKUMIKUTOON_OT_save_credit(bpy.types.Operator):
    bl_idname = "mikumikutoon.save_credit"
    bl_label = "Save Credit File"
    bl_description = "write the credit table next to the render output"
    bl_options = {"REGISTER"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        render = context.scene.render
        original = render.filepath
        target = ""
        try:
            if not original or not os.path.isdir(os.path.dirname(bpy.path.abspath(original)) or ""):
                folder = _credit_fallback_dir()
                if folder:
                    render.filepath = os.path.join(folder, "\u501f\u7269\u8868.txt")
            target = write_credit(context)
        finally:
            render.filepath = original
        if not target:
            try:
                context.window_manager.clipboard = credit_lines(context)
                self.report({"INFO"}, "no output folder yet - credits copied to the clipboard instead")
            except Exception as error:
                self.report({"WARNING"}, "credit table skipped: %s" % error)
            return {"FINISHED"}
        self.report({"INFO"}, "credit table written: %s" % target)
        return {"FINISHED"}

def _sequencer_warning(layout, context):
    try:
        strips = mmt_compat.sequencer_strips(context.scene)
    except Exception as error:
        print("[MikuMikuToon] failed to check the sequencer: %s" % error)
        return False
    if not strips:
        return False
    try:
        box = layout.box()
        try:
            box.alert = True
        except Exception:
            pass
        box.label(text="Renders go through the Video Sequencer (%d strips): the compositor is skipped,"
                       % len(strips), icon="ERROR")
        box.label(text="so glow does not show up in renders.")
        row = box.row(align=True)
        row.scale_y = 1.3
        row.operator("mikumikutoon.sequencer_off", text="Turn Off Sequencer", icon="CHECKMARK")
    except Exception as error:
        print("[MikuMikuToon] failed to draw the sequencer warning (skipped): %s" % error)
        return False
    return True


def _remove_legacy_damage_node(scene):
    """Cleanly remove any legacy mmt_integrity_damage compositor node left in older .blend files."""
    if scene is None:
        return False
    tree = mmt_compat.existing_tree(scene)
    if tree is None:
        return False
    removed = False
    for node in [n for n in tree.nodes if n.name == "mmt_integrity_damage"]:
        in_sock = node.inputs[0].links[0].from_socket if node.inputs and node.inputs[0].links else None
        out_targets = [lk.to_socket for lk in list(tree.links) if lk.from_node == node]
        for lk in [lk for lk in list(tree.links) if lk.from_node == node or lk.to_node == node]:
            tree.links.remove(lk)
        if in_sock is not None:
            for dst in out_targets:
                try:
                    tree.links.new(in_sock, dst)
                except Exception:
                    pass
        tree.nodes.remove(node)
        removed = True
    grp = bpy.data.node_groups.get("MikuMikuToon_Integrity_Damage")
    if grp is not None and grp.users == 0:
        try:
            bpy.data.node_groups.remove(grp)
        except Exception:
            pass
    return removed


class MIKUMIKUTOON_PT_others(bpy.types.Panel):
    """\u72ec\u7acb\u9879\uff1a\u8d5e\u52a9\u3001\u501f\u7269\u8868\u3001\u7248\u672c\u4fe1\u606f\u3002"""
    bl_label = "\u5176\u5b83 / Others"
    bl_idname = "MIKUMIKUTOON_PT_others"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'MMT'
    bl_order = 1
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        try:
            _others_body(self, context)
        except Exception as error:
            import traceback
            print("[MikuMikuToon] others panel draw error (caught, the panel stays visible): %s" % error)
            traceback.print_exc()


def _others_body(self, context):
    layout = self.layout

    support = layout.box()
    support.label(text="❤ Support", icon="FUND")
    support.label(text="Your support is what keeps this add-on updated and maintained.")
    button = support.row(align=True)
    button.scale_y = 1.6
    button.operator("mikumikutoon.support_page", text="❤ Open Afdian \u00b7 Support", icon="FUND")

    _credit_box(layout, context)

    about = layout.box()
    about.label(text=mmt_i18n.text_of("Version %s", _VERSION) + "  (GPL-3.0-or-later)", icon="INFO")


def _fold(layout, scene, prop, label, icon='NONE'):
    """Clickable fold bar: box + a triangle-icon prop row (no 4.x-only API).

    Returns the inner box while the flag is on, None when it is folded away,
    so `if box is not None:` is the whole draw guard.
    """
    box = layout.box()
    opened = bool(getattr(scene, prop, False))
    row = box.row(align=True)
    row.scale_y = 1.25
    _prop(row, scene, prop, text=label,
          icon="TRIA_DOWN" if opened else "TRIA_RIGHT", emboss=False)
    return box if opened else None


def _panel_body(self, context):
    layout = self.layout
    _sequencer_warning(layout, context)
    scene = context.scene

    quick = layout.box()
    quick.label(text="1. One click", icon='SHADERFX')
    button = quick.row()
    button.scale_y = 2.2
    button.operator("mikumikutoon.start_all", text="One-Click Toon", icon="PLAY")
    quick.label(text="select the model, press this once", icon="INFO")
    button = quick.row()
    button.scale_y = 1.4
    button.operator("mikumikutoon.restore_model",
                    text="Restore Original Model", icon="LOOP_BACK")
    quick.label(text="back to the raw model", icon="INFO")

    # first screen = one-click, restore, and the master switches only
    core = quick.box()
    core.label(text="Core switches", icon='PREFERENCES')
    _prop(core.row(align=True), scene, "mmt_style_preset", text="Style Preset")
    _cur_style = getattr(scene, "mmt_style_preset", mmt_shading.STYLE_GENSHIN)
    if _cur_style == mmt_shading.STYLE_ENDFIELD:
        ef_box = core.box()
        _prop(ef_box.row(align=True), scene, "ef_shadow_strength", text="Endfield Shadow")
        _prop(ef_box.row(align=True), scene, "ef_skin_sss", text="Endfield Skin SSS")
        _prop(ef_box.row(align=True), scene, "ef_bangs_shadow_strength", text="Endfield Bangs Shadow")
        _prop(ef_box.row(align=True), scene, "ef_brow_through", text="Endfield Brow Through")
        ef_out = ef_box.row(align=True)
        _prop(ef_box.row(align=True), scene, "ef_show_skill", text="Endfield Skill Equipment")
        _prop(ef_out, scene, "ef_outline_enable", text="Endfield Outline")
        ef_sub = ef_out.row(align=True)
        ef_sub.enabled = bool(getattr(scene, "ef_outline_enable", True))
        _prop(ef_sub, scene, "ef_outline_width", text="Endfield Outline Width")
    if _cur_style != mmt_shading.STYLE_ENDFIELD:
        _prop(core.row(align=True), scene, "mmt_auto_exposure",
              text="keep highlights from clipping")
        _prop(core.row(align=True), scene, "mmt_shadow_toon",
              text="Shadow Toon (EEVEE shadows)")
        _prop(core.row(align=True), scene, "mmt_cycles_toon", text="Cycles Toon")
        core.operator("mikumikutoon.cycles_overlap", text="Fix Cycles Overlaps",
                      icon='MOD_SOLIDIFY')
        if not bool(getattr(scene, "mmt_shadow_toon", False)):
            core.operator("mikumikutoon.bake_face_sdf",
                          text=mmt_i18n.text_of("Auto Bake & Use Face SDF"),
                          icon="MOD_REMESH")

    # the shadow rows stay out of the way until the master switch is on
    if _cur_style != mmt_shading.STYLE_ENDFIELD and bool(getattr(scene, "mmt_shadow_toon", False)):
        shadow = quick.box()
        shadow.label(text="Shadow Toon (EEVEE lights and shadows)", icon='LIGHT_SUN')
        _prop(shadow.row(align=True), scene, "mmt_shadow_color", text="Shadow Color")
        _prop(shadow.row(align=True), scene, "mmt_shadow_lit", text="Shadow Lit Color")
        _prop(shadow.row(align=True), scene, "mmt_shadow_threshold", text="Shadow Threshold")
        _prop(shadow.row(align=True), scene, "mmt_shadow_softness", text="Shadow Softness")
        _prop(shadow.row(align=True), scene, "mmt_shadow_sss", text="Shadow SSS (warm band)")
        _prop(shadow.row(align=True), scene, "mmt_shadow_face", text="Shadow on Face")
        _prop(shadow.row(align=True), scene, "mmt_shadow_follow_light", text="Shadow Follows Light")
        hl_row = shadow.row(align=True)
        _prop(hl_row, scene, "mmt_hair_highlight", text="Hair Angel Ring")
        hl_sub = hl_row.row(align=True)
        hl_sub.enabled = bool(getattr(scene, "mmt_hair_highlight", True))
        _prop(hl_sub, scene, "mmt_hair_highlight_strength", text="Strength")
        if bool(getattr(scene, "mmt_hair_highlight", True)):
            _prop(shadow.row(align=True), scene, "mmt_hair_highlight_height", text="Hair Ring Height")
        adv_row = shadow.row(align=True)
        _prop(adv_row, scene, "mmt_adv_shadow", text="2-Tier Crisp Shadow")
        adv_sub = adv_row.row(align=True)
        adv_sub.enabled = bool(getattr(scene, "mmt_adv_shadow", True))
        _prop(adv_sub, scene, "mmt_adv_shadow_strength", text="Strength")
        cast_row = shadow.row(align=True)
        _prop(cast_row, scene, "mmt_cast_shadow", text="Cast Self-Shadow (Hat / Neck)")
        cast_sub = cast_row.row(align=True)
        cast_sub.enabled = bool(getattr(scene, "mmt_cast_shadow", True))
        _prop(cast_sub, scene, "mmt_cast_shadow_strength", text="Strength")
        rim_row = shadow.row(align=True)
        _prop(rim_row, scene, "mmt_cel_rim", text="Hard Cel Rim Light")
        rim_sub = rim_row.row(align=True)
        rim_sub.enabled = bool(getattr(scene, "mmt_cel_rim", True))
        _prop(rim_sub, scene, "mmt_cel_rim_strength", text="Strength")
        mtl_row = shadow.row(align=True)
        _prop(mtl_row, scene, "mmt_metal_cel", text="Comic Metal Shine")
        mtl_sub = mtl_row.row(align=True)
        mtl_sub.enabled = bool(getattr(scene, "mmt_metal_cel", True))
        _prop(mtl_sub, scene, "mmt_metal_cel_strength", text="Strength")
        gem_row = shadow.row(align=True)
        _prop(gem_row, scene, "mmt_gem_glow", text="Gem & Vision Glow")
        gem_sub = gem_row.row(align=True)
        gem_sub.enabled = bool(getattr(scene, "mmt_gem_glow", True))
        _prop(gem_sub, scene, "mmt_gem_glow_strength", text="Strength")
        sdf = shadow.row(align=True)
        sdf.operator("mikumikutoon.bake_face_sdf",
                     text=mmt_i18n.text_of("Auto Bake & Use Face SDF"),
                     icon="MOD_REMESH")
        if _face_sdf_baked(context):
            shadow.label(text=mmt_i18n.text_of(
                "baked - the toon shadow now follows the SDF mask"), icon='CHECKMARK')

    common = layout.box()
    common.label(text="2. Common", icon='PREFERENCES')

    eyes = _fold(common, scene, "mmt_ui_eye_open", "Eye-through Settings", 'HIDE_OFF')
    if eyes is not None:
        try:
            mmt_seethrough.draw_controls(eyes, context)
        except Exception as error:
            eyes.label(text="could not draw the eye-through controls: %s" % error, icon='ERROR')

    glow = _fold(common, scene, "mmt_ui_glow_open", "Glow Settings", 'LIGHT')
    if glow is not None:
        try:
            mmt_glow.draw_controls(glow, context)
        except Exception as error:
            glow.label(text="could not draw the glow controls: %s" % error, icon='ERROR')

    edge = _fold(common, scene, "mmt_ui_edge_open",
                 "Outline Settings (classic Solidify by default)", 'MOD_SOLIDIFY')
    if edge is not None:
        try:
            mmt_outline.draw_controls(edge, context)
        except Exception as error:
            edge.label(text="could not draw the outline controls: %s" % error, icon='ERROR')

    sdf_studio = _fold(common, scene, "mmt_ui_sdf_open",
                       "Face SDF Studio (Bake / Export / Import)", 'MOD_REMESH')
    if sdf_studio is not None:
        try:
            mmt_face_sdf_studio.draw_controls(sdf_studio, context)
        except Exception as error:
            sdf_studio.label(text="could not draw the Face SDF Studio controls: %s" % error, icon='ERROR')

    advanced = layout.box()
    opened = bool(getattr(scene, "mmt_advanced_open", False))
    row = advanced.row(align=True)
    row.scale_y = 1.2
    _prop(row, scene, "mmt_advanced_open", text="3. Advanced (only if you know why)",
          icon="TRIA_DOWN" if opened else "TRIA_RIGHT", emboss=False)
    if opened:
        toon_box = advanced.box()
        toon_box.label(text="Toon Shading", icon='SHADERFX')
        _prop(toon_box, scene, "mmt_mode", text="Toon Mode")
        row = toon_box.row(align=True)
        row.operator("mikumikutoon.one_click", text="Re-apply Toon Shading", icon="FILE_REFRESH")
        row = toon_box.row(align=True)
        _prop(row, scene, "mmt_contrast", text="Contrast")
        row = toon_box.row(align=True)
        if _sphere_materials(context):
            _prop(row, scene, "mmt_sphere_add", text="Additive Sphere Strength")
        else:
            # a slider that looks alive and changes nothing is worse than a greyed one
            row.enabled = False
            _prop(row, scene, "mmt_sphere_add", text="Additive Sphere Strength")
            toon_box.label(
                text="no MMD sphere map on the selected materials: additive sphere strength has nothing to drive",
                icon='INFO')
        row = toon_box.row(align=True)
        _prop(row, scene, "mmt_rim_light_mask", text="Rim Light Mask (EEVEE + Cycles)")
        row = toon_box.row(align=True)
        _prop(row, scene, "mmt_detail_normal", text="Detail Normal (hair / metal)")
        sub = row.row(align=True)
        sub.enabled = bool(getattr(scene, "mmt_detail_normal", False))
        _prop(sub, scene, "mmt_detail_strength", text="Strength")
        row.operator("mikumikutoon.set_detail", text="Apply", icon="CHECKMARK")
        row = toon_box.row(align=True)
        row.label(text="Detail Tuning")
        sub = row.row(align=True)
        sub.enabled = bool(getattr(scene, "mmt_detail_normal", False))
        _prop(sub, scene, "mmt_detail_scale", text="Scale")
        _prop(sub, scene, "mmt_detail_gain", text="Gain")
        row = toon_box.row(align=True)
        row.operator("mikumikutoon.set_eye_shadow", text="Set Eye Shadow", icon="HIDE_OFF")


        try:
            row = advanced.row(align=True)
            row.prop(scene, "mmt_hide_expression", text="Hide expression face layers")
            advanced.label(text="Faces \u989c2/\u989c3/\u989c4: on some models they cover the eye white; turn on and click one-click again",
                           icon="INFO")
            mmt_seethrough._names_section(advanced, context)
        except Exception as error:
            print("[MikuMikuToon] failed to draw the material name section: %s" % error)


# every long pass owns a real-time progress scope (status bar + progress bar)
mmt_materials.apply_edge_preview = mmt_progress.wrap(
    mmt_materials.apply_edge_preview, "Edge preview",
    lambda materials=(), thickness=0.08, colour=None, objects=(): len(list(materials or ())))
mmt_edge.create = mmt_progress.wrap(
    mmt_edge.create, "Edge preview",
    lambda objects=(), thickness=0.0: len(list(objects or ())))
mmt_outline.create = mmt_progress.wrap(
    mmt_outline.create, "Outline", lambda objects=(), **kwargs: len(list(objects or ())))
mmt_detail.apply_all = mmt_progress.wrap(
    mmt_detail.apply_all, "Detail texture",
    lambda materials=(), strength=1.0, enabled=True, scale=None, gain=None:
    len(list(materials or ())))


class MIKUMIKUTOON_OT_apply_look(bpy.types.Operator):
    bl_idname = "mikumikutoon.apply_look"
    bl_label = "Apply Look"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        done = []
        for call in (bpy.ops.mikumikutoon.set_contrast,
                     bpy.ops.mikumikutoon.set_edge_width,
                     bpy.ops.mikumikutoon.set_sphere_add):
            try:
                call("EXEC_DEFAULT")
                done.append(call.idname().split(".")[-1])
            except Exception as error:
                print("[MikuMikuToon] %s failed: %s" % (call.idname(), error))
        if done:
            self.report({"INFO"}, "applied: %s" % ", ".join(done))
            return {"FINISHED"}
        self.report({"ERROR"}, "nothing could be applied")
        return {"CANCELLED"}


class MIKUMIKUTOON_OT_apply_preset(bpy.types.Operator):
    bl_idname = "mikumikutoon.apply_preset"
    bl_label = "Apply Toon Preset"
    bl_options = {"REGISTER", "UNDO"}

    preset_index: bpy.props.IntProperty(default=0)

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        materials = mmt_util.target_materials(context)
        if not materials:
            self.report({"ERROR"}, mmt_util.no_material_reason(context))
            return {"CANCELLED"}
        report = []
        issues = []
        scene = context.scene
        detail = bool(getattr(scene, "mmt_detail_normal", False))
        strength = float(getattr(scene, "mmt_detail_strength", 1.0))
        detail_scale, detail_gain = mmt_detail.params(scene)
        done = 0
        mmt_progress.begin("Toon materials", len(materials))
        try:
            for index, mat in enumerate(materials):
                mmt_progress.label("Toon materials %d/%d  %s" % (index + 1, len(materials), mat.name))
                if mmt_materials.apply_preset(mat, self.preset_index,
                                              report=report, issues=issues):
                    done += 1
                mmt_progress.step(mat.name)
        finally:
            mmt_progress.end()
        name = mmt_shading.preset_names()[self.preset_index] \
            if 0 <= self.preset_index < len(mmt_shading.preset_names()) else "?"
        self.report({"INFO"}, "applied '%s': %d materials" % (name, done))
        try:
            mmt_expression.apply(context, materials)
        except Exception as error:
            print("[MikuMikuToon] expression hide skipped: %s" % error)

        wired, notes = mmt_detail.apply_all(materials, strength, enabled=detail,
                                           scale=detail_scale, gain=detail_gain)
        for line in notes:
            print("[MikuMikuToon] detail normal %s" % line)
        if detail:
            if wired:
                print("[MikuMikuToon] detail normal wired: %d materials (strength %.2f)" % (wired, strength))
            else:
                self.report({"WARNING"}, "detail normal is on but no hair or metal material was recognised, nothing was wired")
        for line in report:
            print("[MikuMikuToon]", line)
        if issues:
            shown = ", ".join(issues[:4]) + ("…" if len(issues) > 4 else "")
            self.report({"WARNING"},
                        "%d materials have no base texture on disk (%s), they will look washed out. Usual causes: the texture was packed into the .blend and the original file is gone, or the model folder was moved or renamed. Put the textures back, or keep the image inside the .blend, and click once more"
                        % (len(issues), shown))
        return {"FINISHED"}


def _outline_targets(targets, materials):
    mmd_materials, plain = [], []
    for mat in materials:
        if mat is None:
            continue
        (mmd_materials if mmt_util.is_mmd(mat) else plain).append(mat)
    plain_objects = []
    for obj in targets:
        used = [slot.material for slot in obj.material_slots if slot.material]
        if used and not any(mmt_util.is_mmd(mat) for mat in used):
            plain_objects.append(obj)
    return mmd_materials, plain, plain_objects


def _mesh_objects(context):
    pool = list(getattr(context, "selected_objects", None) or ())
    return [obj for obj in pool if getattr(obj, "type", "") == "MESH"]


def apply_outline(targets, materials, scale, colour, quiet=False):
    mmd_materials, _plain, plain_objects = _outline_targets(targets, materials)
    notes = []
    if mmd_materials:
        try:
            scene = getattr(bpy.context, "scene", None)
            soft_dist = bool(getattr(scene, "mmt_edge_distance_soft", True)) if scene is not None else False
            mmt_edge.create(targets, soft_distance=soft_dist)
        except Exception as error:
            notes.append("MMD edge preview failed (%s)" % error)
        mmt_materials.apply_edge_preview(mmd_materials, thickness=scale,
                                         colour=colour, objects=targets)
        notes.append("MMD Edge Preview")
    if plain_objects:
        added = mmt_outline.create(plain_objects, thickness=scale, colour=colour)
        notes.append("built outlines on %d meshes" % added)
    if not notes:
        notes.append("no material can be outlined")
    if not quiet:
        print("[MikuMikuToon] outline: %s (thickness %.3f)" % (", ".join(notes), scale))
    return ", ".join(notes)


def _error_text(error):
    text = str(error or "").strip()
    while text.startswith("Error:"):
        text = text[len("Error:"):].strip()
    return text


class MIKUMIKUTOON_OT_one_click(bpy.types.Operator):
    bl_idname = "mikumikutoon.one_click"
    bl_label = "Toon Shading"
    bl_description = ("one click: read the native MMD materials, apply the toon preset, build the MMD edge preview. A failing step is reported on its own and does not affect the others")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        _scene = getattr(context, "scene", None)
        _style = getattr(_scene, "mmt_style_preset", mmt_shading.STYLE_GENSHIN) if _scene is not None else mmt_shading.STYLE_GENSHIN
        from . import mmt_endfield
        if _style == mmt_shading.STYLE_ENDFIELD:
            if any(m.name.startswith(BACKUP_PREFIX) for m in bpy.data.materials):
                try:
                    bpy.ops.mikumikutoon.restore_model()
                except Exception as error:
                    print("[MikuMikuToon] legacy restore before Endfield skipped: %s" % error)
            counts = mmt_endfield.apply_endfield(context)
            if not counts:
                self.report({"ERROR"}, "no target mesh or material found for Endfield 1:1")
                return {"CANCELLED"}
            msg = "Endfield 1:1 applied: %s" % counts
            print("[MikuMikuToon] " + msg)
            self.report({"INFO"}, msg)
            return {"FINISHED"}
        if any(m.name.startswith(mmt_endfield.BACKUP_PREFIX) for m in bpy.data.materials):
            try:
                mmt_endfield.restore_endfield(context)
            except Exception as error:
                print("[MikuMikuToon] Endfield restore before toon skipped: %s" % error)
        mmt_compat.repair_engine(context.scene)
        try:
            fixed, substituted = mmt_util.repair_textures(mmt_util.target_materials(context))
            if fixed or substituted:
                print("[MikuMikuToon] textures: %d found again, %d replaced with neutral" % (fixed, substituted))
        except Exception as error:
            print("[MikuMikuToon] texture repair skipped: %s" % error)
        if not mmt_util.target_objects(context):
            self.report({"ERROR"}, mmt_util.no_material_reason(context))
            return {"CANCELLED"}
        try:
            mmt_expression.apply(context, mmt_util.target_materials(context))
        except Exception as error:
            print("[MikuMikuToon] expression hide skipped: %s" % error)

        try:
            snapshot_materials(mmt_util.target_materials(context))
        except Exception as error:
            print("[MikuMikuToon] restore point failed: %s" % error)
        try:
            matched = mmt_names.match_materials(context)
            if matched:
                print("[MikuMikuToon] material slots filled: %d name(s) recognised" % len(matched))
        except Exception as error:
            print("[MikuMikuToon] material match skipped: %s" % error)
        try:
            broken = mmt_materials.missing_images(context)
            if broken:
                print("[MikuMikuToon] %d texture image(s) are missing on disk (for example '%s') - those materials will show a flat colour" % (len(broken), broken[0].name))
        except Exception as error:
            print("[MikuMikuToon] missing image check skipped: %s" % error)
        steps = (
            ("Toon Shading", lambda: bpy.ops.mikumikutoon.apply_preset(preset_index=0)),
        )
        done, skipped = [], []
        for label, call in steps:
            try:
                result = call()
            except Exception as error:
                skipped.append("%s: %s" % (label, _error_text(error)))
                continue
            (done if "FINISHED" in result else skipped).append(label)
        if "Toon Shading" not in done:
            self.report({"ERROR"}, "toon shading failed: %s" % ", ".join(skipped))
            return {"CANCELLED"}

        targets = mmt_util.target_objects(context)
        edge_mats = mmt_util.target_materials(context) or [
            slot.material for obj in targets
            for slot in obj.material_slots if slot.material is not None]
        scene = context.scene

        dropped = sum(mmt_materials.drop_other_nodes(mat) for mat in edge_mats)
        print("[MikuMikuToon] removed %d non-toon nodes (only mmt_* and the output remain in the material tree)" % dropped)
        outline = apply_outline(targets, edge_mats, float(_scene_value("mmt_edge_scale", 0.08)),
                                mmt_util.edge_colour(scene))
        done.append(outline)

        try:
            scene.view_settings.view_transform = "Standard"
            scene.view_settings.look = "None"
            print("[MikuMikuToon] view transform -> Standard")
        except Exception as error:
            print("[MikuMikuToon] failed to set the view transform: %s" % error)





        if _scene_value("mmt_auto_exposure", False):
            try:
                value, why = mmt_materials.auto_exposure(scene)
                if value is not None:
                    self.report({"INFO"}, "auto exposure: %s" % why)
                    print("[MikuMikuToon] auto exposure: %s" % why)
            except Exception as error:
                print("[MikuMikuToon] auto exposure failed: %s" % error)


        try:
            if clear_legacy_credit(context.scene):
                print("[MikuMikuToon] cleared the credit stamp left by an older version")
        except Exception as error:
            print("[MikuMikuToon] failed to clear the old credit: %s" % error)
        message = "toon shading applied: %s" % ", ".join(done)
        if skipped:
            message += "; skipped %s" % ", ".join(skipped)
        scene = context.scene
        if getattr(scene, "camera", None) is None:
            message += "; there is no camera in the scene, so rendering will fail - add one first"
            self.report({"WARNING"}, message)
        self.report({"INFO"}, message)
        print("[MikuMikuToon] %s" % message)
        return {"FINISHED"}


class MIKUMIKUTOON_OT_set_eye_shadow(bpy.types.Operator):
    bl_idname = "mikumikutoon.set_eye_shadow"
    bl_label = "MMD Set Eye Shadow"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        targets = [slot.material for obj in mmt_util.target_objects(context)
                   for slot in obj.material_slots
                   if slot.material is not None
                   and mmt_materials.is_eye_shadow(slot.material)]
        if not targets:
            self.report({"WARNING"}, "no material with 'eye shadow' in its name was found")
            return {"CANCELLED"}
        for mat in targets:
            mmt_materials.set_eye_shadow(mat)
        self.report({"INFO"}, "eye shadow materials set: %d" % len(targets))
        return {"FINISHED"}


class MIKUMIKUTOON_OT_cycles_overlap(bpy.types.Operator):
    bl_idname = "mikumikutoon.cycles_overlap"
    bl_label = "Fix Cycles Overlaps"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        window = context.window_manager
        started = time.time()
        window.progress_begin(0, 100)

        def progress(step, total, name):
            window.progress_update(100.0 * (step / total) if total else 100.0)
            if name and step % 25 == 0:
                print("[MikuMikuToon] overlap: %d/%d %s" % (step, total, name))

        try:
            pairs, objects, verts = mmt_cycles.drop_overlays(context, progress)
        finally:
            window.progress_end()
        if not pairs:
            self.report({"WARNING"}, "no stacked material (name + '+') was found")
            return {"CANCELLED"}
        self.report({"INFO"}, "overlaps: %d pair(s), %d object(s), %d vertex/vertices nudged in %.2fs"
                    % (pairs, objects, verts, time.time() - started))
        return {"FINISHED"}


class MIKUMIKUTOON_OT_edge_preview_create(bpy.types.Operator):
    bl_idname = "mikumikutoon.edge_preview_create"
    bl_label = "MMD Edge Preview"

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        targets = _mesh_objects(context)
        if not targets:
            self.report({"ERROR"}, "select the meshes to outline in object mode")
            return {"CANCELLED"}
        materials = [slot.material for obj in targets for slot in obj.material_slots
                     if slot.material is not None]
        mmd_materials = [mat for mat in materials if mmt_util.is_mmd(mat)]
        if not mmd_materials:
            self.report({"ERROR"}, "the selected meshes contain no MMD model (the outline reads the MMD material edge colour)")
            return {"CANCELLED"}
        try:
            relaxed = mmt_edge.relax_normals()
            if relaxed:
                print("[MikuMikuToon] outline: dropped quality normals on %d modifier(s) (same look, cheaper)" % relaxed)
        except Exception as error:
            print("[MikuMikuToon] outline: could not relax the normals: %s" % error)
        added = mmt_edge.create(targets)
        mmt_materials.apply_edge_preview(mmd_materials, objects=targets)
        if not added:
            self.report({"INFO"}, "the selected meshes already have the edge preview")
            return {"CANCELLED"}
        self.report({"INFO"}, "edge preview added: %d meshes" % added)
        return {"FINISHED"}


class MIKUMIKUTOON_OT_edge_preview_clean(bpy.types.Operator):
    bl_idname = "mikumikutoon.edge_preview_clean"
    bl_label = "Remove Edge Preview"

    def execute(self, context):
        mmt_util.settle_object_mode(context)


        done = []
        removed = mmt_edge.remove(everywhere=True)
        if removed:
            done.append("MMD edge preview: %d" % removed)
        removed = mmt_outline.remove(everywhere=True)
        if removed:
            done.append("built outlines: %d" % removed)
        if not done:
            self.report({"WARNING"}, "the scene has no outline to remove (neither the MMD edge preview nor a built outline)")
            return {"CANCELLED"}
        self.report({"INFO"}, "removed: %s" % ", ".join(done))
        return {"FINISHED"}


class MIKUMIKUTOON_OT_outline_rebuild(bpy.types.Operator):
    bl_idname = "mikumikutoon.outline_rebuild"
    bl_label = "Enable / Rebuild Outlines"
    bl_description = "Drop every outline hull on the selection and build it again with the current width and mode"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        try:
            _sc = getattr(context, "scene", None)
            from . import mmt_endfield
            if (_sc is not None and getattr(_sc, "mmt_style_preset", "") == mmt_shading.STYLE_ENDFIELD) or any(
                m.name.startswith(mmt_endfield.BACKUP_PREFIX) for m in bpy.data.materials
            ):
                if _sc is not None:
                    _sc.ef_outline_enable = True
                    mmt_endfield.update_outline_enable(_sc)
                self.report({"INFO"}, "Endfield outline rebuilt")
                return {"FINISHED"}
            result = mmt_outline.rebuild(context)
        except Exception:
            traceback.print_exc()
            self.report({"ERROR"}, "the outline rebuild raised, see the system console")
            return {"CANCELLED"}
        status = str(result.get("status") or "")
        if not int(result.get("hulls") or 0):
            self.report({"ERROR"}, status or "the outline did not build")
            return {"CANCELLED"}
        if str(result.get("status_kind") or "") == "ERROR":
            self.report({"ERROR"}, status)
            return {"FINISHED"}
        self.report({"INFO"}, status)
        return {"FINISHED"}


class MIKUMIKUTOON_OT_outline_remove_all(bpy.types.Operator):
    bl_idname = "mikumikutoon.outline_remove_all"
    bl_label = "Remove Outlines"
    bl_description = "Remove every outline in the file: the MMD edge preview and the built outlines"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        try:
            _sc = getattr(context, "scene", None)
            from . import mmt_endfield
            if (_sc is not None and getattr(_sc, "mmt_style_preset", "") == mmt_shading.STYLE_ENDFIELD) or any(
                o.type == "MESH" and o.modifiers.get(mmt_endfield.OUTLINE_MOD_NAME) is not None
                for o in bpy.data.objects
            ):
                if _sc is not None:
                    _sc.ef_outline_enable = False
                    mmt_endfield.update_outline_enable(_sc)
                mmt_endfield._remove_outlines()
                self.report({"INFO"}, "Endfield outlines removed")
                return {"FINISHED"}
            removed = mmt_outline.remove_all(getattr(context, "scene", None))
        except Exception:
            traceback.print_exc()
            self.report({"ERROR"}, "could not remove the outline, see the system console")
            return {"CANCELLED"}
        if not removed:
            self.report({"WARNING"}, "the scene has no outline to remove")
            return {"FINISHED"}
        self.report({"INFO"}, "outlines removed: %d" % removed)
        return {"FINISHED"}


class MIKUMIKUTOON_OT_add_glow(bpy.types.Operator):
    bl_idname = "mikumikutoon.add_glow"
    bl_label = "Add Glow"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        mmt_progress.begin("Glow", 2)
        mmt_progress.label("building the glow nodes")
        if not mmt_glow.insert_glow(context.scene):
            mmt_progress.end()
            self.report({"ERROR"}, "cannot build the compositor node tree")
            return {"CANCELLED"}
        mmt_progress.step("glow nodes")
        mmt_progress.label("measuring the glow strength")


        strength, why = mmt_glow.apply_strength(context.scene)
        mmt_progress.step("glow strength")
        mmt_progress.end()
        context.scene["mmt_glow_strength"] = strength
        context.scene["mmt_glow_note"] = why
        self.report({"INFO"},
                    "glow added (strength %.2f): %s; tune strength/threshold/size/aura/gain on the compositor node"
                    % (strength, why))
        return {"FINISHED"}


class MIKUMIKUTOON_OT_glow_look(bpy.types.Operator):
    bl_idname = "mikumikutoon.glow_look"
    bl_label = "Apply Glow Preset"
    bl_options = {"REGISTER", "UNDO"}

    look: bpy.props.StringProperty(default="")

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        name = self.look or (mmt_glow.look_names() or [""])[0]
        tame = bool(_scene_value("mmt_glow_tame", True))
        ok, why = mmt_glow.apply_look(context.scene, name, tame=tame)
        if not ok:
            self.report({"ERROR"}, why)
            return {"CANCELLED"}
        try:
            context.scene["mmt_glow_look"] = name
        except Exception:
            pass
        self.report({"INFO"}, "glow preset applied: %s" % why)
        return {"FINISHED"}


class MIKUMIKUTOON_OT_remove_glow(bpy.types.Operator):
    bl_idname = "mikumikutoon.remove_glow"
    bl_label = "Remove Glow"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        if not mmt_glow.remove_glow(context.scene):
            self.report({"WARNING"}, "the scene has no glow node")
            return {"CANCELLED"}


        for name, value in (("mmt_glow_look", None),
                            ("mmt_glow_presets_open", False)):
            try:
                if name in context.scene:
                    del context.scene[name]
                elif hasattr(context.scene, name):
                    setattr(context.scene, name, value)
            except Exception as error:
                print("[MikuMikuToon] failed to clear %s: %s" % (name, error))
        return {"FINISHED"}


class MIKUMIKUTOON_OT_sequencer_off(bpy.types.Operator):

    bl_idname = "mikumikutoon.sequencer_off"
    bl_label = "Turn Off Sequencer"
    bl_description = ("when the Video Sequencer is on and has strips, renders go through it and the compositor "
                      "(glow) is skipped; this turns that post-processing step off")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(mmt_compat.sequencer_strips(getattr(context, "scene", None)))

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        scene = context.scene
        strips = mmt_compat.sequencer_strips(scene)
        if not strips:
            self.report({"INFO"}, "the sequencer is not in the way")
            return {"CANCELLED"}
        scene.render.use_sequencer = False
        print("[MikuMikuToon] sequencer post-processing turned off (%d strips were in the way: %s); "
              "the compositor takes part in the render again" % (len(strips), ", ".join(strips)))
        self.report({"WARNING"},
                    "sequencer turned off (%d strips were in the way): renders go through the compositor again"
                    % len(strips))
        return {"FINISHED"}


class MIKUMIKUTOON_OT_set_edge_width(bpy.types.Operator):
    bl_idname = "mikumikutoon.set_edge_width"
    bl_label = "Apply Outline Settings"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        scene = context.scene
        scale = float(_scene_value("mmt_edge_scale", 0.08))
        colour = mmt_util.edge_colour(scene)
        targets = mmt_util.target_objects(context)
        materials = mmt_util.target_materials(context) or [
            slot.material for obj in targets
            for slot in obj.material_slots if slot.material is not None]
        if not materials:
            self.report({"ERROR"}, mmt_util.no_material_reason(context))
            return {"CANCELLED"}
        apply_outline(targets, materials, scale, colour)
        self.report({"INFO"}, "outline re-applied: thickness %.2f | colour %s"
                    % (scale, "uniform %s" % (tuple(round(v, 3) for v in colour),)
                       if colour else "the model's own"))
        return {"FINISHED"}


class MIKUMIKUTOON_OT_set_sphere_add(bpy.types.Operator):
    bl_idname = "mikumikutoon.set_sphere_add"
    bl_label = "Apply Additive Sphere Strength"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        value = float(_scene_value("mmt_sphere_add", 1.0))
        materials = mmt_util.target_materials(context) or [
            slot.material for obj in mmt_util.target_objects(context)
            for slot in obj.material_slots if slot.material is not None]
        if not materials:
            self.report({"ERROR"}, mmt_util.no_material_reason(context))
            return {"CANCELLED"}
        done = sum(1 for mat in materials
                   if mmt_util.set_sphere_strength(mat, value))
        self.report({"INFO"}, "additive sphere strength set to x%.2f: %d materials" % (value, done))
        print("[MikuMikuToon] additive sphere strength x%.2f applied to %d materials" % (value, done))
        return {"FINISHED"}


class MIKUMIKUTOON_OT_set_contrast(bpy.types.Operator):
    bl_idname = "mikumikutoon.set_contrast"
    bl_label = "Apply Contrast"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        value = float(_scene_value("mmt_contrast", 0.24))
        materials = mmt_util.target_materials(context) or [
            slot.material for obj in mmt_util.target_objects(context)
            for slot in obj.material_slots if slot.material is not None]
        if not materials:
            self.report({"ERROR"}, mmt_util.no_material_reason(context))
            return {"CANCELLED"}
        done = stale = 0
        for mat in materials:
            tree = getattr(mat, "node_tree", None)
            node = tree.nodes.get("mmt_shading") if tree is not None else None
            if node is None:
                continue
            socket = node.inputs.get("Contrast")
            if socket is None:
                stale += 1
                continue
            socket.default_value = value
            done += 1
        if stale and not done:
            self.report({"WARNING"}, "these materials still use an old shading group: run One-Click Toon again to get the contrast knob")
        elif stale:
            self.report({"INFO"}, "contrast set to %.2f: %d materials (%d old groups need a One-Click Toon re-run)" % (value, done, stale))
        else:
            self.report({"INFO"}, "contrast set to %.2f: %d materials" % (value, done))
        print("[MikuMikuToon] contrast %.2f applied to %d materials (%d old groups skipped)" % (value, done, stale))
        return {"FINISHED"}


class MIKUMIKUTOON_OT_set_detail(bpy.types.Operator):
    bl_idname = "mikumikutoon.set_detail"
    bl_label = "Apply Detail Normal"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        scene = context.scene
        on = bool(getattr(scene, "mmt_detail_normal", False))
        strength = float(getattr(scene, "mmt_detail_strength", 1.0))
        scale, gain = mmt_detail.params(scene)
        materials = mmt_util.target_materials(context) or [
            slot.material for obj in mmt_util.target_objects(context)
            for slot in obj.material_slots if slot.material is not None]
        if not materials:
            self.report({"ERROR"}, mmt_util.no_material_reason(context))
            return {"CANCELLED"}
        done, notes = mmt_detail.apply_all(materials, strength, enabled=on, scale=scale, gain=gain)
        for line in notes:
            print("[MikuMikuToon] detail normal %s" % line)
        if not on:
            self.report({"INFO"}, "detail normal is off: the links were removed and the generated image deleted")
        elif mmt_detail.neutral(scale, gain):
            self.report({"INFO"}, "detail normal is a no-op: scale or gain is 0")
        elif done:
            self.report({"INFO"}, "detail normal wired: %d materials (strength %.2f)" % (done, strength))
        else:
            self.report({"WARNING"}, "no hair or metal material recognised (by name and MMD sphere mode), nothing was wired")
        return {"FINISHED"}


class MIKUMIKUTOON_OT_selfcheck(bpy.types.Operator):
    bl_idname = "mikumikutoon.selfcheck"
    bl_label = "Print Self-Check Report"
    bl_description = ("checks whether the panel / operators / scene properties / render pre-handler are all present and prints the full report to the system console")
    bl_options = {"REGISTER"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        ok = report_registration(force=True)
        if ok:
            self.report({"INFO"}, "the self-check is all green; the full report was printed to the system console")
        else:
            self.report({"WARNING"},
                        "the self-check found problems; the full report was printed to the system console (Window -> Toggle System Console)")
        return {"FINISHED"}



BACKUP_PREFIX = "MMTBACKUP_"
BACKUP_PROP = "mmt_backup_material"
BACKUP_STATE = "mmt_backup_state"
RESTORE_KEY = "mmt_restore_list"


def snapshot_material(material):
    name = material.get(BACKUP_PROP)
    if name:
        return False
    try:
        copy = material.copy()
    except Exception:
        return False
    copy.name = BACKUP_PREFIX + material.name
    copy.use_fake_user = True
    material[BACKUP_PROP] = copy.name
    material[BACKUP_STATE] = getattr(material, "surface_render_method", "")
    return True


def snapshot_materials(materials):
    made = 0
    names = []
    for material in materials:
        if snapshot_material(material):
            made += 1
        backup = material.get(BACKUP_PROP)
        if backup:
            names.append(backup)
    scene = bpy.context.scene
    if scene is not None and "mmt_restore_view" not in scene.keys():
        scene["mmt_restore_view"] = scene.view_settings.view_transform
        scene["mmt_restore_exposure"] = scene.view_settings.exposure
    if scene is not None and names:
        merged = list(scene.get(RESTORE_KEY, []))
        for name in names:
            if name not in merged:
                merged.append(name)
        scene[RESTORE_KEY] = merged
    if made:
        print("[MikuMikuToon] restore point: %d materials saved" % made)
    return made


def restore_materials():
    restored = 0
    backups = [item for item in bpy.data.materials if item.name.startswith(BACKUP_PREFIX)]
    for backup in backups:
        original = bpy.data.materials.get(backup.name[len(BACKUP_PREFIX):])
        if original is None:
            continue
        try:
            tree = backup.node_tree.copy() if backup.use_nodes and backup.node_tree else None
            if tree is not None:
                original.node_tree = tree
            original.diffuse_color = tuple(backup.diffuse_color)
            original.use_backface_culling = backup.use_backface_culling
            original.use_transparency_overlap = backup.use_transparency_overlap
            state = original.get(BACKUP_STATE)
            if state:
                original.surface_render_method = state
            for key in (BACKUP_PROP, BACKUP_STATE):
                if key in original.keys():
                    del original[key]
            restored += 1
        except Exception as error:
            print("[MikuMikuToon] cannot restore %s: %s" % (original.name, error))
            continue
        try:
            bpy.data.materials.remove(backup)
        except Exception:
            pass
    print("[MikuMikuToon] restore: %d materials put back" % restored)
    return restored


PURGE_PREFIXES = ("MMTTOON_", "mmd_edge.", "MikuMikuToon_", "MMT_", "MikuMikuToon See Through")


def purge_unused(meshes=None):
    """Drop the toon-only datablocks a restore leaves behind (0 users, our prefixes)."""
    pool = list(meshes) if meshes is not None else list(bpy.data.meshes)
    for mesh_data in pool:
        for index in range(len(mesh_data.materials) - 1, -1, -1):
            material = mesh_data.materials[index]
            name = getattr(material, "name", "") if material is not None else ""
            if not name.startswith("mmd_edge."):
                continue
            if len(mesh_data.materials) <= 1:
                break
            mesh_data.materials.pop(index=index)
    removed = 0
    for collection in (bpy.data.materials, bpy.data.node_groups, bpy.data.meshes):
        for item in list(collection):
            if item.users:
                continue
            name = str(getattr(item, "name", "") or "")
            if not name.startswith(PURGE_PREFIXES):
                continue
            try:
                collection.remove(item)
                removed += 1
            except Exception:
                pass
    for material in list(bpy.data.materials):
        name = str(material.name)
        if not name.startswith("MMTTOON_"):
            continue
        if name[len("MMTTOON_"):] not in bpy.data.materials:
            # no restored twin took the name back - a user material that merely
            # happens to be called MMTTOON_* must never be deleted
            continue
        if material.use_fake_user:
            material.use_fake_user = False
        try:
            bpy.data.materials.remove(material, do_unlink=True)
            removed += 1
        except Exception:
            pass
    return removed


def purge_settled(meshes=None):
    """purge_unused until the counts stop dropping (restoring frees users in waves)"""
    total = 0
    for _round in range(3):
        dropped = purge_unused(meshes)
        total += dropped
        if not dropped:
            break
    return total


class MIKUMIKUTOON_OT_restore_model(bpy.types.Operator):
    bl_idname = "mikumikutoon.restore_model"
    bl_label = "Restore Original Model"
    bl_description = ("turn every MikuMikuToon effect off and put the materials back to how the "
                      "MMD model looked before the first one-click toon")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        restored = 0
        scene = context.scene
        missing = []
        orphans = []
        wanted = list(scene.get(RESTORE_KEY, [])) if scene is not None else []
        if not wanted:
            wanted = [item.name for item in bpy.data.materials
                      if item.name.startswith(BACKUP_PREFIX)]
        targets = mmt_util.target_objects(context)
        if targets and wanted:
            live = set()
            for obj in targets:
                for slot in obj.material_slots:
                    if slot.material is not None:
                        live.add(slot.material.name)
            wanted = [name for name in wanted if name[len(BACKUP_PREFIX):] in live]
        from . import mmt_progress
        scope = mmt_progress.begin("Restore original model", max(1, len(wanted)))
        for name in wanted:
            mmt_progress.step(name)
            backup = bpy.data.materials.get(name)
            if backup is None:
                if bpy.data.materials.get(name[len(BACKUP_PREFIX):]) is not None:
                    missing.append(name[len(BACKUP_PREFIX):])
                continue
            kept = name[len(BACKUP_PREFIX):]
            original = bpy.data.materials.get(kept)
            if original is None:
                orphans.append(kept)
                continue
            try:
                for obj in bpy.data.objects:
                    if obj.type != "MESH":
                        continue
                    for slot in obj.material_slots:
                        if slot.material == original:
                            slot.material = backup
                original.name = "MMTTOON_" + kept
                backup.name = kept
                backup.use_fake_user = True
                restored += 1
            except Exception as error:
                print("[MikuMikuToon] restore %s failed: %s" % (kept, error))
        mmt_progress.end()
        if scene is not None:
            if "mmt_restore_view" in scene.keys():
                scene.view_settings.view_transform = scene["mmt_restore_view"]
                del scene["mmt_restore_view"]
            if "mmt_restore_exposure" in scene.keys():
                scene.view_settings.exposure = scene["mmt_restore_exposure"]
                del scene["mmt_restore_exposure"]
            if RESTORE_KEY in scene.keys():
                del scene[RESTORE_KEY]
        done, skipped = [], []
        scope_targets = [obj for obj in context.selected_objects if obj.type == "MESH"]
        if not scope_targets and context.object is not None and context.object.type == "MESH":
            scope_targets = [context.object]
        for label, operator in (("Glow", "remove_glow"),
                                ("Eye-through", "see_through_off")):
            call = getattr(bpy.ops.mikumikutoon, operator, None)
            if call is None:
                skipped.append(label + " (missing)")
                continue
            try:
                result = call()
            except Exception as error:
                skipped.append("%s (%s)" % (label, error))
                continue
            (done if "FINISHED" in result else skipped).append(label)
        try:
            from . import mmt_edge
            if scope_targets:
                removed_edges = mmt_edge.remove(objects=scope_targets)
            else:
                removed_edges = mmt_edge.remove(everywhere=True)
        except Exception as error:
            skipped.append("Outline (%s)" % error)
        else:
            (done if removed_edges else skipped).append("Outline")
        try:
            normal_summary = mmt_face_normal.restore_summary()
        except Exception as error:
            skipped.append("Face normals (%s)" % error)
        else:
            if normal_summary["exact"]:
                done.append("Face normals on %d mesh(es)" % normal_summary["exact"])
            if normal_summary["cleared"]:
                self.report({"WARNING"},
                            "%d mesh(es) changed topology and could not be restored "
                            "exactly; their custom normals were cleared"
                            % normal_summary["cleared"])
                done.append("Face normals cleared on %d mesh(es) (topology changed)"
                            % normal_summary["cleared"])
            if normal_summary["failed"]:
                skipped.append("Face normals on %d mesh(es) (%s)"
                               % (normal_summary["failed"],
                                  ", ".join(normal_summary["failed_names"][:5])))
        try:
            from . import mmt_face_sdf
            removed_sdf = mmt_face_sdf.remove()
            for img in [item for item in bpy.data.images
                        if str(getattr(item, "name", "")).startswith(mmt_face_sdf_studio.EXPORT_IMG_PREFIX)]:
                try:
                    bpy.data.images.remove(img)
                except Exception:
                    pass
        except ImportError:
            removed_sdf = 0
        except Exception as error:
            skipped.append("Face SDF (%s: %s)" % (type(error).__name__, error))
        else:
            removed_count = 0
            if isinstance(removed_sdf, bool):
                removed_count = int(removed_sdf)
            elif isinstance(removed_sdf, int):
                removed_count = removed_sdf
            elif isinstance(removed_sdf, (list, tuple, set)):
                removed_count = len(removed_sdf)
            if removed_count:
                done.append("Face SDF on %d mesh(es)" % removed_count)
        try:
            from . import mmt_detail
            detail_reset = mmt_detail.reset(scene)
            if detail_reset["materials"] or detail_reset["images"]:
                done.append("Detail normal (%d node(s), %d map(s))"
                            % (detail_reset["materials"], detail_reset["images"]))
        except Exception as error:
            print("[MikuMikuToon] detail normal reset: %s" % error)
        scope_meshes = [obj.data for obj in scope_targets if obj.data is not None]
        owned = {obj.data.name for obj in bpy.data.objects if getattr(obj, "data", None) is not None}
        scope_meshes += [mesh_data for mesh_data in bpy.data.meshes if mesh_data.name not in owned]
        purged = purge_settled(scope_meshes or None)
        dropped_effects = mmt_compat.drop_empty_effects(context.scene)
        try:
            if any(m.name.startswith("EFBACKUP_") for m in bpy.data.materials) or any(
                g.name.startswith("EF_Shader_") for g in bpy.data.node_groups
            ):
                from . import mmt_endfield
                ef_r = mmt_endfield.restore_endfield(context)
                if ef_r:
                    done.append("Endfield standalone (%d material(s))" % ef_r)
        except Exception as error:
            print("[MikuMikuToon] Endfield standalone restore skipped: %s" % error)
        message = "restored %d materials" % restored
        if missing:
            shown = ", ".join(missing[:5])
            if len(missing) > 5:
                shown += ", ..."
            message += ("; %d material(s) have no restore point and stay toon: %s"
                        % (len(missing), shown))
        if purged:
            message += "; purged %d unused data block(s)" % purged
        if orphans:
            shown = ", ".join(orphans[:5])
            if len(orphans) > 5:
                shown += ", ..."
            message += ("; %d restore point(s) have no toon material left (renamed or deleted): %s"
                        % (len(orphans), shown))
        if done:
            message += "; turned off " + ", ".join(done)
        if skipped:
            message += "; skipped " + ", ".join(skipped)
        self.report({"INFO"}, message)
        print("[MikuMikuToon] " + message)
        return {"FINISHED"}


class MIKUMIKUTOON_OT_bake_face_sdf(bpy.types.Operator):
    bl_idname = "mikumikutoon.bake_face_sdf"
    bl_label = "Auto Bake & Use Face SDF"
    bl_description = ("auto-calibrate and bake a character-matched 9-angle Face SDF shadow mask, "
                      "enable toon shadows, and bind it immediately. Restore Original Model removes it")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        if getattr(context, "mode", "OBJECT") != "OBJECT":
            return False
        return bool(_face_sdf_targets(context))

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        try:
            from . import mmt_face_sdf
        except Exception as error:
            self.report({"WARNING"}, mmt_i18n.text_of(
                "face SDF module is not available: %s: %s",
                type(error).__name__, error))
            return {"CANCELLED"}
        targets = _face_sdf_targets(context)
        if not targets:
            self.report({"WARNING"}, mmt_i18n.text_of(
                "no mesh object to bake: select a face mesh first"))
            return {"CANCELLED"}
        scene = getattr(context, "scene", None)
        # True one-click: enable Shadow Toon + Shadow on Face automatically so
        # the baked SDF takes effect immediately without hunting checkboxes.
        if scene is not None:
            for attr in ("mmt_shadow_toon", "mmt_shadow_face"):
                if hasattr(scene, attr) and not bool(getattr(scene, attr, False)):
                    try:
                        setattr(scene, attr, True)
                    except Exception:
                        pass
            try:
                mmt_shading.shadow_refresh(scene)
            except Exception as error:
                print("[MikuMikuToon] face SDF shadow_refresh: %s" % error)
        # Respect Studio settings (style, resolution, material/UV overrides, auto-save)
        # while preserving 100% zero-friction default behavior for one-click workflows.
        studio_kw = mmt_face_sdf_studio.bake_kwargs(scene) if scene is not None else {}
        mat_override = studio_kw.get("face_material")
        uv_override = studio_kw.get("uv_layer")
        # If a target's face materials are not toon-shaded yet, convert them so
        # the SDF port exists and activates in one click on any character.
        for obj in targets:
            try:
                for mat in mmt_face_sdf._face_materials(obj, context, face_material=mat_override):
                    if mmt_detail.group_node(mat) is None:
                        mmt_materials.apply_preset(mat, 0)
            except Exception as error:
                print("[MikuMikuToon] face SDF auto-toon on %s: %s" % (obj.name, error))
        try:
            result = mmt_face_sdf.bake_face_sdf(objects=tuple(targets), **studio_kw)
        except Exception as error:
            self.report({"WARNING"}, mmt_i18n.text_of(
                "face SDF bake failed: %s: %s", type(error).__name__, error))
            return {"CANCELLED"}
        baked = 0
        if isinstance(result, dict):
            for key in ("baked", "count", "objects", "meshes"):
                value = result.get(key)
                if isinstance(value, bool):
                    continue
                if isinstance(value, int):
                    baked = value
                    break
                if isinstance(value, (list, tuple, set)):
                    baked = len(value)
                    break
        if not baked:
            for obj in targets:
                try:
                    if mmt_face_sdf.has_bake(obj):
                        baked += 1
                except Exception as error:
                    print("[MikuMikuToon] face SDF state check failed on %s: %s"
                          % (obj.name, error))
        applied = 0
        failures = []
        for obj in targets:
            try:
                if mmt_face_sdf.apply_to_face(obj, face_material=mat_override, uv_layer=uv_override):
                    applied += 1
            except Exception as error:
                failures.append("%s (%s: %s)" % (obj.name, type(error).__name__, error))
        # Optional auto-save to local disk ONLY when explicitly enabled in Face SDF Studio
        s_props = mmt_face_sdf_studio.studio_props(scene)
        if s_props is not None and bool(getattr(s_props, "auto_save", False)):
            for obj in targets:
                try:
                    if not mmt_face_sdf.has_bake(obj):
                        continue
                    layers, _reason = mmt_face_sdf.bake_object_arrays(
                        obj, context=context, **studio_kw,
                    )
                    if layers is not None:
                        rgba_exp = mmt_face_sdf_studio._export_rgba_from_layers(
                            layers, s_props.sdf_space, s_props.channel_mode, s_props.dilate,
                        )
                        out_path = mmt_face_sdf_studio.resolve_output_path(obj, s_props)
                        final_path = mmt_face_sdf_studio.save_rgba_to_disk(
                            rgba_exp, out_path, s_props.file_format, s_props.bit_depth,
                        )
                        s_props.last_saved_path = final_path
                except Exception as error:
                    print("[MikuMikuToon] face SDF auto-save on %s failed: %s" % (obj.name, error))
        mask_on = _face_sdf_push_mask(context)
        if scene is not None:
            try:
                mmt_shading.apply_face_mask(scene)
                mmt_shading._invalidate_light()
                mmt_shading._write_light(scene)
                mmt_shading.sync_face_sdf_ports()
            except Exception as error:
                print("[MikuMikuToon] face SDF sync: %s" % error)
        message = mmt_i18n.text_of(
            "baked face SDF on %d mesh(es), applied to %d, Shadow Mask = 1.0",
            baked, applied)
        if not mask_on:
            message += "; " + mmt_i18n.text_of(
                "the shadow node group is not built yet, run One-Click Toon first")
        self.report({"INFO"}, message)
        print("[MikuMikuToon] " + message)
        if failures:
            self.report({"WARNING"}, mmt_i18n.text_of(
                "face SDF could not be applied on %s", ", ".join(failures[:5])))
        return {"FINISHED"}


class MIKUMIKUTOON_OT_start_all(bpy.types.Operator):
    bl_idname = "mikumikutoon.start_all"
    bl_label = "One-Click Toon"
    bl_description = ("the beginner button: toon shading with outline, shadow toon + auto-baked "
                      "Face SDF (hard edge, softness 0), eye-through, then glow. A failing step "
                      "is reported on its own and never cancels the others")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        _scene = getattr(context, "scene", None)
        _style = getattr(_scene, "mmt_style_preset", mmt_shading.STYLE_GENSHIN) if _scene is not None else mmt_shading.STYLE_GENSHIN
        from . import mmt_endfield
        if _style == mmt_shading.STYLE_ENDFIELD:
            if any(m.name.startswith(BACKUP_PREFIX) for m in bpy.data.materials):
                try:
                    bpy.ops.mikumikutoon.restore_model()
                except Exception as error:
                    print("[MikuMikuToon] legacy restore before Endfield skipped: %s" % error)
            counts = mmt_endfield.apply_endfield(context)
            if not counts:
                self.report({"ERROR"}, "no target mesh or material found for Endfield 1:1")
                return {"CANCELLED"}
            msg = "Endfield 1:1 applied: %s" % counts
            print("[MikuMikuToon] " + msg)
            self.report({"INFO"}, msg)
            return {"FINISHED"}
        if any(m.name.startswith(mmt_endfield.BACKUP_PREFIX) for m in bpy.data.materials):
            try:
                mmt_endfield.restore_endfield(context)
            except Exception as error:
                print("[MikuMikuToon] Endfield restore before toon skipped: %s" % error)
        materials = mmt_util.target_materials(context)
        try:
            fixed, substituted = mmt_util.repair_textures(materials)
            if fixed or substituted:
                print("[MikuMikuToon] textures: %d found again, %d replaced with neutral" % (fixed, substituted))
        except Exception as error:
            print("[MikuMikuToon] texture repair skipped: %s" % error)
        if not mmt_util.target_objects(context):
            self.report({"ERROR"}, mmt_util.no_material_reason(context))
            return {"CANCELLED"}
        try:
            mmt_expression.apply(context, materials)
        except Exception as error:
            print("[MikuMikuToon] expression hide skipped: %s" % error)

        def _enable_shadow_and_sdf():
            scene = getattr(context, "scene", None)
            if scene is not None:
                if not bool(getattr(scene, "mmt_shadow_toon", False)):
                    try:
                        scene.mmt_shadow_softness = mmt_shading.SHADOW_SOFTNESS
                    except Exception:
                        pass
                for attr in ("mmt_shadow_toon", "mmt_shadow_face"):
                    try:
                        if not bool(getattr(scene, attr, False)):
                            setattr(scene, attr, True)
                    except Exception:
                        pass
            return bpy.ops.mikumikutoon.bake_face_sdf()

        def _add_preset_glow():
            ok, note = mmt_glow.apply_look(context.scene, "Genshin Glow", add_if_missing=True, tame=False)
            if ok:
                try:
                    mmt_shading.sync_glow_light_color(context.scene, force=True)
                except Exception:
                    pass
                print("[MikuMikuToon] glow preset applied fast (Genshin Glow): %s" % note)
                return {"FINISHED"}
            return bpy.ops.mikumikutoon.add_glow()

        steps = (
            ("Toon + Outline", lambda: bpy.ops.mikumikutoon.one_click()),
            ("Shadow + Face SDF", _enable_shadow_and_sdf),
            ("Eye-through", lambda: bpy.ops.mikumikutoon.see_through()),
            ("Glow", _add_preset_glow),
        )
        done, skipped = [], []
        for label, call in steps:
            try:
                result = call()
            except Exception as error:
                skipped.append("%s (%s)" % (label, error))
                print("[MikuMikuToon] %s failed: %s" % (label, error))
                continue
            (done if "FINISHED" in result else skipped).append(label)
        if "Toon + Outline" not in done:
            self.report({"ERROR"}, "one-click toon failed: %s" % ", ".join(skipped))
            return {"CANCELLED"}
        summary = "done: " + ", ".join(done)
        if skipped:
            summary += " | skipped: " + ", ".join(skipped)
        print("[MikuMikuToon] one-click toon -> %s" % summary)
        self.report({"INFO"}, summary)
        return {"FINISHED"}


class MIKUMIKUTOON_OT_credit_popup(bpy.types.Operator):
    bl_idname = "mikumikutoon.credit_popup"
    bl_label = "MikuMikuToon \u501f\u7269\u8868"
    bl_description = "Render finished - copy the credit lines"

    def invoke(self, context, event):
        return context.window_manager.invoke_popup(self, width=520)

    def draw(self, context):
        layout = self.layout
        for line in credit_lines_localized(context).splitlines():
            layout.label(text=line)
        layout.separator()
        layout.label(text=credit_short())
        row = layout.row(align=True)
        row.scale_y = 1.3
        row.operator("mikumikutoon.copy_credit_short", text='Copy "Render: BVan"', icon="COPYDOWN")
        row.operator("mikumikutoon.credit_close", icon="CANCEL")

    def execute(self, context):
        return {"FINISHED"}


def credit_short():
    """\u5f39\u7a97\u91cc\u201c\u590d\u5236\u201d\u53ea\u62ff\u90a3\u4e00\u53e5\u7f72\u540d\u884c\uff08\u8ddf\u754c\u9762\u8bed\u8a00\uff09\u3002"""
    blocks = list(CREDIT_BLOCKS)
    index = {"zh": 0, "ja": 2}.get(ui_language(), 1)
    block = blocks[index] if 0 <= index < len(blocks) else blocks[0]
    lines = []
    for item in ([block] if isinstance(block, str) else block):
        lines.extend(str(item).splitlines())
    for line in lines:
        if "BVan" in line:
            return line.strip()
    return "Render: BVan"


class MIKUMIKUTOON_OT_copy_credit_short(bpy.types.Operator):
    bl_idname = "mikumikutoon.copy_credit_short"
    bl_label = "\u590d\u5236\u6e32\u67d3\uff1aBVan"
    bl_description = "copy the render credit line"

    def execute(self, context):
        text = credit_short()
        try:
            context.window_manager.clipboard = text
        except Exception as error:
            self.report({"ERROR"}, "cannot write the clipboard: %s" % error)
            return {"CANCELLED"}
        scene = getattr(context, "scene", None)
        if scene is not None:
            scene["mmt_credit_ready"] = False
        self.report({"INFO"}, "copied: %s" % text)
        return {"FINISHED"}


class MIKUMIKUTOON_OT_credit_done(bpy.types.Operator):
    bl_idname = "mikumikutoon.credit_done"
    bl_label = "\u5df2\u590d\u5236"

    def execute(self, context):
        scene = getattr(context, "scene", None)
        if scene is not None:
            scene["mmt_credit_ready"] = False
        return {"FINISHED"}


class MIKUMIKUTOON_OT_credit_close(bpy.types.Operator):
    bl_idname = "mikumikutoon.credit_close"
    bl_label = "\u5173\u95ed"

    def execute(self, context):
        return {"CANCELLED"}


def _popup_context():
    """\u627e\u4e00\u4e2a\u771f\u6b63\u80fd\u5f39\u7a97\u53e3\u7684\u4e0a\u4e0b\u6587\uff08timer \u91cc bpy.context \u5e38\u5e38\u6ca1\u6709 window\uff09\u3002"""
    window = getattr(bpy.context, "window", None)
    if window is None:
        windows = list(getattr(bpy.context.window_manager, "windows", []) or [])
        window = windows[0] if windows else None
    if window is None:
        return None
    screen = getattr(window, "screen", None)
    if screen is None:
        return None
    area = None
    for preferred in ("VIEW_3D", "IMAGE_EDITOR", "PROPERTIES"):
        for candidate in screen.areas:
            if candidate.type == preferred:
                area = candidate
                break
        if area is not None:
            break
    if area is None and screen.areas:
        area = screen.areas[0]
    region = None
    if area is not None:
        for candidate in area.regions:
            if candidate.type == "WINDOW":
                region = candidate
                break
    return {"window": window, "screen": screen, "area": area, "region": region}


def credit_popup_timer(*_args):
    """\u6e32\u67d3\u5b8c\u5f39\u501f\u7269\u8868\uff1b\u540e\u53f0\u6e32\u67d3\u4e0d\u5f39\u3002"""
    if bpy.app.background:
        return None
    holder = _popup_context()
    if holder is None:
        print("[MikuMikuToon] credit popup skipped: no window yet")
        return 1.0
    try:
        with bpy.context.temp_override(**holder):
            bpy.ops.mikumikutoon.credit_popup("INVOKE_DEFAULT")
    except Exception as error:
        print("[MikuMikuToon] credit popup skipped: %s" % error)
    return None


class MIKUMIKUTOON_OT_support_page(bpy.types.Operator):
    bl_idname = "mikumikutoon.support_page"
    bl_label = "\u8d5e\u52a9\u652f\u6301"
    bl_description = "Open the Afdian page (https://ifdian.net/a/bvan01)"

    def execute(self, context):
        bpy.ops.wm.url_open(url=SUPPORT_URL)
        return {"FINISHED"}


class MIKUMIKUTOON_OT_setup_studio_stage(bpy.types.Operator):
    bl_idname = "mikumikutoon.setup_studio_stage"
    bl_label = "White Studio Stage"
    bl_description = "Build or remove the white grid studio floor, 3-point softbox lights, white world, and gentle camera DOF"
    bl_options = {"REGISTER", "UNDO"}

    _COL_NAME = "MMT_White_Studio_Stage"

    @classmethod
    def _subject_bounds(cls, scene):
        from mathutils import Vector
        pts = []
        for obj in scene.objects:
            if obj.type != "MESH" or obj.data is None:
                continue
            if obj.name.startswith("MMT_Studio_"):
                continue
            if len(getattr(obj.data, "polygons", ())) < 60:
                continue
            for corner in obj.bound_box:
                pts.append(obj.matrix_world @ Vector(corner))
        if not pts:
            return Vector((0.0, 0.0, 0.8)), 0.0, 1.6
        low_z = min(p.z for p in pts)
        high_z = max(p.z for p in pts)
        cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
        cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
        cz = 0.5 * (low_z + high_z)
        return Vector((cx, cy, cz)), low_z, max(high_z - low_z, 1.2)

    @classmethod
    def _remove_stage(cls, scene):
        import json
        col = bpy.data.collections.get(cls._COL_NAME)
        if col is not None:
            for obj in list(col.objects):
                data = getattr(obj, "data", None)
                bpy.data.objects.remove(obj, do_unlink=True)
                if data is not None and getattr(data, "users", 0) == 0:
                    if isinstance(data, bpy.types.Mesh):
                        bpy.data.meshes.remove(data)
                    elif isinstance(data, bpy.types.Light):
                        bpy.data.lights.remove(data)
            for sc in bpy.data.scenes:
                if col.name in sc.collection.children:
                    sc.collection.children.unlink(col)
            bpy.data.collections.remove(col)
        mat = bpy.data.materials.get("MMT_Studio_Floor_Mat")
        if mat is not None and getattr(mat, "users", 0) == 0:
            bpy.data.materials.remove(mat)

        raw = scene.get("_mmt_stage_backup")
        if raw:
            try:
                bkp = json.loads(raw)
            except Exception:
                bkp = {}
            world = getattr(scene, "world", None)
            if world is not None and world.use_nodes and world.node_tree is not None:
                bg = next((n for n in world.node_tree.nodes if n.bl_idname == "ShaderNodeBackground"), None)
                if bg is not None:
                    if "world_color" in bkp:
                        bg.inputs["Color"].default_value = tuple(bkp["world_color"])
                    if "world_strength" in bkp:
                        bg.inputs["Strength"].default_value = float(bkp["world_strength"])
            cam = getattr(scene, "camera", None)
            if cam is not None and getattr(cam, "data", None) is not None and hasattr(cam.data, "dof"):
                cam.data.dof.use_dof = bool(bkp.get("use_dof", False))
            if hasattr(scene.render, "use_motion_blur") and "use_motion_blur" in bkp:
                scene.render.use_motion_blur = bool(bkp["use_motion_blur"])
            for lname, lvis in bkp.get("hidden_lights", {}).items():
                lobj = bpy.data.objects.get(lname)
                if lobj is not None:
                    try:
                        lobj.hide_render = bool(lvis.get("hide_render", False))
                        lobj.hide_viewport = bool(lvis.get("hide_viewport", False))
                    except Exception:
                        pass
            try:
                del scene["_mmt_stage_backup"]
            except Exception:
                pass

    @classmethod
    def _build_stage(cls, scene):
        import json
        from mathutils import Vector
        center, min_z, height = cls._subject_bounds(scene)

        bkp = {}
        world = getattr(scene, "world", None)
        if world is None:
            world = bpy.data.worlds.new("MMT_Studio_World")
            scene.world = world
        world.use_nodes = True
        nt = world.node_tree
        bg = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeBackground"), None)
        if bg is None:
            bg = nt.nodes.new("ShaderNodeBackground")
            out = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputWorld"), None)
            if out is None:
                out = nt.nodes.new("ShaderNodeOutputWorld")
            nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
        bkp["world_color"] = [float(c) for c in bg.inputs["Color"].default_value]
        bkp["world_strength"] = float(bg.inputs["Strength"].default_value)

        # Softly hide existing non-MMT scene lights so harsh lamps don't overpower the studio rig
        hidden_lights = {}
        for obj in scene.objects:
            if obj.type == "LIGHT" and not obj.name.startswith("MMT_Studio_"):
                hidden_lights[obj.name] = {
                    "hide_render": bool(obj.hide_render),
                    "hide_viewport": bool(obj.hide_viewport),
                }
                obj.hide_render = True
                obj.hide_viewport = True
        bkp["hidden_lights"] = hidden_lights
        scene["_mmt_stage_backup"] = json.dumps(bkp)

        studio_bg = (0.88, 0.89, 0.91, 1.0)
        bg.inputs["Color"].default_value = studio_bg
        bg.inputs["Strength"].default_value = 1.0

        col = bpy.data.collections.new(cls._COL_NAME)
        scene.collection.children.link(col)

        size = max(24.0, height * 18.0)
        half = size * 0.5
        mesh = bpy.data.meshes.new("MMT_Studio_Floor_Mesh")
        mesh.from_pydata(
            [(-half, -half, 0.0), (half, -half, 0.0), (half, half, 0.0), (-half, half, 0.0)],
            [],
            [(0, 1, 2, 3)],
        )
        mesh.update()
        floor = bpy.data.objects.new("MMT_Studio_Floor", mesh)
        floor.location = (center.x, center.y, min_z - 0.002)
        if hasattr(floor, "visible_shadow"):
            floor.visible_shadow = False
        col.objects.link(floor)

        mat = bpy.data.materials.get("MMT_Studio_Floor_Mat") or bpy.data.materials.new("MMT_Studio_Floor_Mat")
        mat.use_nodes = True
        mnt = mat.node_tree
        mnt.nodes.clear()
        scale = max(height / 1.6, 0.5)

        tex_coord = mnt.nodes.new("ShaderNodeTexCoord")
        tex_coord.location = (-920, 160)
        brick = mnt.nodes.new("ShaderNodeTexBrick")
        brick.location = (-680, 200)
        brick.offset = 0.0
        brick.squash = 1.0
        brick.inputs["Scale"].default_value = 1.15 / scale
        brick.inputs["Mortar Size"].default_value = 0.0035
        brick.inputs["Mortar Smooth"].default_value = 0.30
        brick.inputs["Bias"].default_value = 0.0
        brick.inputs["Brick Width"].default_value = 1.0
        brick.inputs["Row Height"].default_value = 1.0
        brick.inputs["Color1"].default_value = studio_bg
        brick.inputs["Color2"].default_value = studio_bg
        brick.inputs["Mortar"].default_value = (0.52, 0.54, 0.58, 1.0)
        mnt.links.new(tex_coord.outputs["Object"], brick.inputs["Vector"])

        # Radial distance fade so grid lines melt smoothly into the infinite white studio horizon
        rad_len = mnt.nodes.new("ShaderNodeVectorMath")
        rad_len.operation = "LENGTH"
        rad_len.location = (-680, -40)
        mnt.links.new(tex_coord.outputs["Object"], rad_len.inputs[0])

        rad_fade = mnt.nodes.new("ShaderNodeMapRange")
        rad_fade.interpolation_type = "SMOOTHSTEP"
        rad_fade.clamp = True
        rad_fade.location = (-480, -40)
        rad_fade.inputs[1].default_value = 1.6 * height
        rad_fade.inputs[2].default_value = 5.5 * height
        rad_fade.inputs[3].default_value = 0.0
        rad_fade.inputs[4].default_value = 1.0
        mnt.links.new(rad_len.outputs["Value"], rad_fade.inputs[0])

        _bg_mix, bg_fac, bg_a, bg_b, floor_grid_out = mmt_shading.mix(
            mnt.nodes, "MIX", 0.0, "Grid Horizon Fade", (-280, 140))
        mnt.links.new(rad_fade.outputs[0], bg_fac)
        mnt.links.new(brick.outputs["Color"], bg_a)
        bg_b.default_value = studio_bg

        # Dual-layer softbox contact & drop shadows driven by AO scalar (AO=1.0 -> pure 1.0 at horizon)
        ao_tight = mnt.nodes.new("ShaderNodeAmbientOcclusion")
        ao_tight.location = (-680, -240)
        ao_tight.samples = 12
        ao_tight.only_local = False
        ao_tight.inputs["Distance"].default_value = 0.22 * scale

        ao_wide = mnt.nodes.new("ShaderNodeAmbientOcclusion")
        ao_wide.location = (-680, -440)
        ao_wide.samples = 16
        ao_wide.only_local = False
        ao_wide.inputs["Distance"].default_value = 1.35 * scale

        _tc_mix, tc_fac, tc_a, tc_b, tc_out = mmt_shading.mix(
            mnt.nodes, "MIX", 1.0, "Tight AO Tint", (-420, -240))
        mnt.links.new(ao_tight.outputs["AO"], tc_fac)
        tc_a.default_value = (0.68, 0.71, 0.78, 1.0)
        tc_b.default_value = (1.0, 1.0, 1.0, 1.0)

        _wc_mix, wc_fac, wc_a, wc_b, wc_out = mmt_shading.mix(
            mnt.nodes, "MIX", 1.0, "Wide AO Tint", (-420, -440))
        mnt.links.new(ao_wide.outputs["AO"], wc_fac)
        wc_a.default_value = (0.82, 0.84, 0.89, 1.0)
        wc_b.default_value = (1.0, 1.0, 1.0, 1.0)

        _t_mix, _t_fac, ta_a, ta_b, ta_out = mmt_shading.mix(
            mnt.nodes, "MULTIPLY", 1.0, "Floor Tight Contact AO", (-80, 100))
        mnt.links.new(floor_grid_out, ta_a)
        mnt.links.new(tc_out, ta_b)

        _w_mix, _w_fac, wa_a, wa_b, ao_out = mmt_shading.mix(
            mnt.nodes, "MULTIPLY", 1.0, "Floor Wide Soft AO", (100, 100))
        mnt.links.new(ta_out, wa_a)
        mnt.links.new(wc_out, wa_b)

        emit = mnt.nodes.new("ShaderNodeEmission")
        emit.location = (280, 100)
        emit.inputs["Strength"].default_value = 1.0
        mnt.links.new(ao_out, emit.inputs["Color"])

        mout = mnt.nodes.new("ShaderNodeOutputMaterial")
        mout.location = (480, 100)
        mnt.links.new(emit.outputs["Emission"], mout.inputs["Surface"])
        floor.data.materials.append(mat)

        dist = 2.4 * height
        specs = (
            ("MMT_Studio_Key", (0.85, -1.0, 0.75), (1.0, 0.985, 0.96), 36.0 * dist * dist, 1.8 * height),
            ("MMT_Studio_Fill", (-1.0, -0.8, 0.35), (0.93, 0.96, 1.0), 6.5 * dist * dist, 2.4 * height),
            ("MMT_Studio_Rim", (0.2, 1.0, 0.85), (0.97, 0.99, 1.0), 8.5 * dist * dist, 1.6 * height),
        )
        for lname, offset, lcol, energy, lsize in specs:
            ldata = bpy.data.lights.new(lname, type="AREA")
            ldata.color = lcol
            ldata.energy = energy
            ldata.size = lsize
            lobj = bpy.data.objects.new(lname, ldata)
            off = Vector(offset).normalized() * dist
            lobj.location = center + off
            direction = center - lobj.location
            lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
            col.objects.link(lobj)

    def execute(self, context):
        scene = context.scene
        if bpy.data.collections.get(self._COL_NAME) is not None:
            self._remove_stage(scene)
            msg = "Removed White Studio Stage"
        else:
            self._build_stage(scene)
            msg = "Built White Studio Stage"
        mmt_shading._invalidate_light()
        mmt_shading._write_light(scene, force_head=True)
        mmt_shading.shadow_refresh(scene, context)
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class MIKUMIKUTOON_OT_endfield_apply(bpy.types.Operator):
    bl_idname = "mikumikutoon.endfield_apply"
    bl_label = "One-Click Endfield 1:1"
    bl_description = "Apply the 100% standalone Arknights: Endfield 1:1 pipeline (zero coupling to Classic/Genshin shaders, zero external textures)"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        from . import mmt_endfield
        counts = mmt_endfield.apply_endfield(context)
        if not counts:
            self.report({"ERROR"}, "no target mesh or material found for Endfield 1:1")
            return {"CANCELLED"}
        msg = "Endfield 1:1 applied: %s" % counts
        print("[MikuMikuToon] " + msg)
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class MIKUMIKUTOON_OT_endfield_restore(bpy.types.Operator):
    bl_idname = "mikumikutoon.endfield_restore"
    bl_label = "Restore Endfield Model"
    bl_description = "Remove standalone Endfield shaders, compositor, outlines, and restore original materials"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mmt_util.settle_object_mode(context)
        from . import mmt_endfield
        restored = mmt_endfield.restore_endfield(context)
        msg = "Endfield 1:1 restored %d material(s)" % restored
        print("[MikuMikuToon] " + msg)
        self.report({"INFO"}, msg)
        return {"FINISHED"}


CLASSES = (
    MIKUMIKUTOON_OT_support_page,

    MIKUMIKUTOON_OT_credit_popup,
    MIKUMIKUTOON_OT_credit_close,
    MIKUMIKUTOON_OT_credit_done,
    MIKUMIKUTOON_OT_copy_credit_short,

    MIKUMIKUTOON_OT_copy_credit,
    MIKUMIKUTOON_OT_save_credit,
    MIKUMIKUTOON_OT_restore_model,
    MIKUMIKUTOON_OT_bake_face_sdf,
    MIKUMIKUTOON_OT_start_all,
    MIKUMIKUTOON_OT_apply_look,
    MIKUMIKUTOON_OT_set_edge_width,
    MIKUMIKUTOON_OT_set_sphere_add,
    MIKUMIKUTOON_OT_set_contrast,
    MIKUMIKUTOON_OT_set_detail,
    MIKUMIKUTOON_OT_selfcheck,
    MIKUMIKUTOON_PT_panel,
    MIKUMIKUTOON_PT_others,
    MIKUMIKUTOON_OT_one_click,
    MIKUMIKUTOON_OT_apply_preset,
    MIKUMIKUTOON_OT_set_eye_shadow,
    MIKUMIKUTOON_OT_edge_preview_create,
    MIKUMIKUTOON_OT_edge_preview_clean,
    MIKUMIKUTOON_OT_outline_rebuild,
    MIKUMIKUTOON_OT_outline_remove_all,
    MIKUMIKUTOON_OT_add_glow,
    MIKUMIKUTOON_OT_glow_look,
    MIKUMIKUTOON_OT_remove_glow,
    MIKUMIKUTOON_OT_sequencer_off,
    MIKUMIKUTOON_OT_cycles_overlap,
    MIKUMIKUTOON_OT_setup_studio_stage,
    MIKUMIKUTOON_OT_endfield_apply,
    MIKUMIKUTOON_OT_endfield_restore,

    mmt_seethrough.MIKUMIKUTOON_OT_see_through,
    mmt_seethrough.MIKUMIKUTOON_OT_see_through_off,
) + mmt_face_sdf_studio.CLASSES



def _compositor_tree(scene):
    tree = getattr(scene, "node_tree", None)
    if tree is None:
        tree = getattr(scene, "compositing_node_group", None)
    return tree


def _push_glow_tint(scene):
    """Sync legacy mmt_glow_color into mmt_glow_colour and the glow group Tint."""
    colour = getattr(scene, "mmt_glow_color", None)
    if colour is None or len(colour) < 3:
        return
    rgba = (float(colour[0]), float(colour[1]), float(colour[2]), 1.0)
    if not mmt_glowsrc._busy(scene) and hasattr(scene, "mmt_glow_colour"):
        mmt_glowsrc._guard(scene, lambda: setattr(scene, "mmt_glow_colour", rgba))
    tree = _compositor_tree(scene)
    if tree is None:
        return
    group = getattr(mmt_glow, "GLOW_PREFIX", "MMT_GLOW") + "_group"
    node = tree.nodes.get(group)
    if node is None:
        return
    socket = node.inputs.get("Tint")
    if socket is None or socket.is_linked:
        return
    try:
        socket.default_value = rgba
    except Exception:
        pass


def _push_glow_threshold(scene):
    tree = _compositor_tree(scene)
    if tree is not None:
        group = getattr(mmt_glow, "GLOW_PREFIX", "MMT_GLOW") + "_group"
        node = tree.nodes.get(group)
        if node is not None:
            socket = node.inputs.get("Threshold")
            if socket is not None and not socket.is_linked:
                try:
                    socket.default_value = float(getattr(scene, "mmt_glow_threshold", mmt_glow.GLOW_THRESHOLD))
                except Exception:
                    pass
    try:
        mmt_glow.sync_cycles_glow(scene)
    except Exception:
        pass

RIM_MASK_SOCKET = getattr(mmt_shading, "RIM_LIGHT_MASK", "Rim Light Mask")


def _shading_group_names():
    """EEVEE group + every Cycles group, read through getattr so a rename in the
    sibling modules cannot silently break the knob."""
    names = [getattr(mmt_shading, "SHADING_GROUP", "MikuMikuToon_Shading")]
    cycles_name = getattr(mmt_cycles, "GROUP_NAME", "MikuMikuToon_Cycles_Toon")
    if cycles_name not in names:
        names.append(cycles_name)
    for tree in bpy.data.node_groups:
        name = str(getattr(tree, "name", ""))
        if name.startswith("MikuMikuToon_Cycles") and name not in names:
            names.append(name)
    return names


def _push_rim_light_mask(scene, context=None):
    """write the knob into the EEVEE and the Cycles group: interface defaults
    (new group nodes inherit it) and the live nodes already in the materials."""
    value = float(getattr(scene, "mmt_rim_light_mask", 0.5))
    names = _shading_group_names()
    written = 0
    for name in names:
        group = bpy.data.node_groups.get(name)
        if group is None:
            continue
        for socket in mmt_compat.group_sockets(group, "INPUT"):
            if socket.name != RIM_MASK_SOCKET or not hasattr(socket, "default_value"):
                continue
            try:
                socket.default_value = value
                written += 1
            except Exception:
                pass
    for mat in bpy.data.materials:
        tree = getattr(mat, "node_tree", None)
        if tree is None:
            continue
        for node in tree.nodes:
            if node.bl_idname != "ShaderNodeGroup" or node.node_tree is None:
                continue
            if str(node.node_tree.name) not in names:
                continue
            socket = node.inputs.get(RIM_MASK_SOCKET)
            if socket is None or not hasattr(socket, "default_value"):
                continue
            try:
                socket.default_value = value
                written += 1
            except Exception:
                pass
    print("[MikuMikuToon] rim light mask %.2f -> %d socket(s) in %s"
          % (value, written, ", ".join(names)))
    # update callbacks must return None, so the count is only logged


def _toon_materials(context=None):
    context = context if context is not None else bpy.context
    return mmt_util.target_materials(context) or [
        slot.material for obj in mmt_util.target_objects(context)
        for slot in obj.material_slots if slot.material is not None]


def _sphere_materials(context=None):
    """Only the materials whose additive sphere layer can actually be driven:
    an MMD material with a sphere texture node that still has an image."""
    ready = []
    for mat in _toon_materials(context):
        if mat is None or not mmt_util.is_mmd(mat):
            continue
        tree = getattr(mat, "node_tree", None)
        node = tree.nodes.get(mmt_util.SPHERE_TEX) if tree is not None else None
        if node is not None and getattr(node, "image", None) is not None:
            ready.append(mat)
    return ready


def _contrast_changed(scene, context=None):
    """Live contrast slider: write the scene value into every toon shading node.

    The slider is scene-wide like the shadow threshold, so it must not go
    through the selection: an active light (or an empty selection) used to
    leave every material untouched.  Eye layers keep the flattened look that
    mmt_materials._flatten_eye pins with Contrast 0.0.
    """
    value = float(getattr(scene, "mmt_contrast", 0.24))
    done = 0
    for mat in bpy.data.materials:
        tree = getattr(mat, "node_tree", None)
        node = tree.nodes.get("mmt_shading") if tree is not None else None
        if node is None:
            continue
        socket = node.inputs.get("Contrast")
        if socket is None:
            continue
        try:
            if mmt_materials._is_eye(mat):
                continue
            socket.default_value = value
            done += 1
        except Exception:
            pass
    if done:
        print("[MikuMikuToon] contrast %.2f -> %d material(s)" % (value, done))


def _sphere_add_changed(scene, context=None):
    """live additive sphere strength: same call the Apply button used to run."""
    value = float(getattr(scene, "mmt_sphere_add", 1.0))
    done = sum(1 for mat in _toon_materials(context)
               if mmt_util.set_sphere_strength(mat, value))
    if done:
        print("[MikuMikuToon] additive sphere strength x%.2f -> %d material(s)" % (value, done))
    else:
        print("[MikuMikuToon] additive sphere strength x%.2f: no MMD sphere map on the "
              "selected materials, nothing to drive" % value)


SCENE_PROPS = (
    ("mmt_hide_expression", "Bool", dict(name="Hide expression layers", default=False, update=mmt_expression.toggled, description="hide the duplicate face layers (颜2/颜3/颜4) that can cover the eye white; off by default because some models keep the face skin there")),
    ("mmt_glow_color", "FloatVector", dict(name="Glow Colour", subtype="COLOR",
                                          size=4, min=0.0, max=1.0,
                                          default=mmt_glow.GLOW_TINT,
                                          update=lambda scene, context: _push_glow_tint(scene),
                                          description="colour the bloom is tinted with (white = keep the source colours)")),
    ("mmt_glow_threshold", "Float", dict(name="Glow Threshold", default=mmt_glow.GLOW_THRESHOLD,
                                        min=0.0, max=4.0, precision=3,
                                        update=lambda scene, context: _push_glow_threshold(scene))),
    ("mmt_edge_scale", "Float", dict(name="Outline Thickness", default=0.08,
                                    min=0.0005, max=1.0, precision=4,
                                    update=mmt_outline.width_changed,
                                    description="thickness of the MMD outline (inner shell)")),
    ("mmt_edge_fast", "Bool", dict(name="Fast Outline (High FPS)", default=False,
                                   update=mmt_outline.fast_changed,
                                   description="high-FPS instanced Geometry Nodes outline: ~5x faster animation playback than Solidify with identical EEVEE/Cycles renders")),
    ("mmt_edge_distance_soft", "Bool", dict(name="Soft Distance Outline (Close-Up / Far)", default=True,
                                            update=mmt_outline.adaptive_changed,
                                            description="gently scales outline width with camera distance (0.55x in close-ups to prevent thick lines, up to 1.65x in far shots to avoid broken edges)")),
    ("mmt_edge_adaptive", "Bool", dict(name="Adaptive Outline (Geometry Nodes)", default=False,
                                      update=mmt_outline.adaptive_changed,
                                      description="optional experimental switch: on = Geometry Nodes hull whose width follows camera distance and view angle; off (the default) = the classic Solidify shell")),
    ("mmt_edge_use_color", "Bool", dict(name="Use One Outline Colour", default=False, update=mmt_outline.colour_changed,
                                       description="off = auto-tinted outlines derived from each material's base texture; on = all materials use the uniform colour picked below")),
    ("mmt_edge_color", "FloatVector", dict(name="Outline Colour", subtype="COLOR", update=mmt_outline.colour_changed,
                                          size=3, min=0.0, max=1.0,
                                          default=(0.05, 0.05, 0.05))),


    ("mmt_glow_presets_open", "Bool", dict(name="game glow presets expanded", default=False)),

    ("mmt_glow_tame", "Bool", dict(name="per-model falloff", default=True, update=mmt_glow.tame_changed)),

    ("mmt_auto_exposure", "Bool", dict(name="per-model auto exposure", default=False)),

    ("mmt_contrast", "Float", dict(name="Contrast", default=0.24, min=0.0, max=1.0,
                                   update=_contrast_changed,
                                   description="base anime color depth contrast (0.24 = vivid Genshin cel default; lower for flatter pastel or raise for punchier darks)")),
    ("mmt_sphere_add", "Float", dict(name="Additive Sphere Strength", default=1.0,
                                    min=0.0, max=4.0, precision=2,
                                    update=_sphere_add_changed,
                                    description="strength of the MMD sphere mode 2 layer (additive: glitter / metal / rhinestone). 1.00 = the same as MMD")),
    ("mmt_rim_light_mask", "Float", dict(name="Rim Light Mask", default=0.5,
                                        min=0.0, max=1.0, precision=2,
                                        update=_push_rim_light_mask,
                                        description="how much of the back-light rim survives: written into both the EEVEE group (MikuMikuToon_Shading) and the Cycles group (MikuMikuToon_Cycles_Toon), 0.5 = the 4.2.0 default")),


    ("mmt_shadow_toon", "Bool", dict(name="Shadow Toon",
                                     description="Let EEVEE shadows darken the toon colours (EEVEE only, compositor off)",
                                     default=False,
                                     update=mmt_shading.shadow_toon_changed)),
    ("mmt_shadow_color", "FloatVector", dict(name="Shadow Color", subtype="COLOR",
                                            size=4, min=0.0, max=1.0,
                                            default=mmt_shading.SHADOW_DEFAULT_TINT,
                                            update=mmt_shading.shadow_color_changed,
                                            description="the colour the lit toon colours are multiplied by where the EEVEE shadow falls")),
    ("mmt_shadow_lit", "FloatVector", dict(name="Shadow Lit Color", subtype="COLOR",
                                           size=4, min=0.0, max=1.0,
                                           default=(1.0, 1.0, 1.0, 1.0),
                                           update=mmt_shading.shadow_color_changed,
                                           description="the colour the lit half is multiplied by: the two-tone pair is Shadow Color x Shadow Lit Color")),
    ("mmt_shadow_threshold", "Float", dict(name="Shadow Threshold", default=mmt_shading.SHADOW_THRESHOLD,
                                           min=0.0, max=1.0, precision=2,
                                           update=mmt_shading.shadow_threshold_changed,
                                           description="luma below this becomes shadow: lower = smaller shadow area, 0.60 default = shadow where N.L < 0.20")),
    ("mmt_cycles_toon", "Bool", dict(name="Cycles Toon", default=False,
                                     update=mmt_cycles.toggle_changed,
                                     description="build the toon with Cycles-safe nodes (no Shader to RGB) so the plugin also renders under Cycles")),
    ("mmt_shadow_face", "Bool", dict(name="Shadow on Face", default=False,
                                     update=mmt_shading.shadow_face_changed,
                                     description="off = face materials ignore the EEVEE shadow (keeps the face clean, the Genshin way)")),
    ("mmt_shadow_follow_light", "Bool", dict(name="Shadow Follows Light", default=True,
                                             update=lambda scene, ctx=None: (mmt_shading.shadow_refresh(scene, ctx), None)[1],
                                             description="let active light intensity control shadow depth and light color tint shadows")),
    ("mmt_hair_highlight", "Bool", dict(name="Hair Angel Ring", default=True,
                                        update=mmt_shading.adv_param_changed,
                                        description="crisp anime hard-cut zigzag hair angel-ring highlight (100% matte illustration feel, follows key light, zero plastic oil)")),
    ("mmt_hair_highlight_strength", "Float", dict(name="Hair Angel Ring Strength", default=0.75,
                                                  min=0.0, max=1.5, precision=2,
                                                  update=mmt_shading.adv_param_changed,
                                                  description="opacity of the hard-cut anime hair angel ring (0 = off, 0.75 = balanced Genshin cel default)")),
    ("mmt_hair_highlight_height", "Float", dict(name="Hair Ring Height", default=0.0,
                                                min=-0.30, max=0.30, precision=2,
                                                update=mmt_shading.adv_param_changed,
                                                description="vertical offset of the hair angel ring (-0.15 lowers it onto bangs below wide hats, +0.15 raises it toward the crown)")),
    ("mmt_adv_shadow", "Bool", dict(name="2-Tier Crisp Shadow", default=True,
                                    update=mmt_shading.adv_param_changed,
                                    description="crisp flat-stepped 2nd-tier deep crevice shadow + dark-cloth readability guard (100% flat anime cel, ZERO smooth body gradient)")),
    ("mmt_adv_shadow_strength", "Float", dict(name="2-Tier Shadow Strength", default=0.75,
                                              min=0.0, max=1.0, precision=2,
                                              update=mmt_shading.adv_param_changed,
                                              description="intensity of the crisp flat-stepped 2nd-tier deep fold shadow")),
    ("mmt_cast_shadow", "Bool", dict(name="Cast Self-Shadow (Hat / Neck)", default=True,
                                     update=mmt_shading.cast_shadow_changed,
                                     description="blend razor-crisp real 3D EEVEE cast shadows (hat brims onto hair, chin onto neck, arms onto clothes) seamlessly into the flat cel shadow while keeping Face SDF pristine")),
    ("mmt_cast_shadow_strength", "Float", dict(name="Cast Self-Shadow Strength", default=1.0,
                                               min=0.0, max=1.0, precision=2,
                                               update=mmt_shading.cast_shadow_changed,
                                               description="strength of crisp real 3D EEVEE geometric cast shadows fused into the flat cel shadow (1.0 = exact seamless match with body shadow)")),
    ("mmt_cel_rim", "Bool", dict(name="Hard Cel Rim Light", default=True,
                                 update=mmt_shading.adv_param_changed,
                                 description="crisp 1-2px hard-cut anime sunlight silhouette rim line (strictly lit-side edge only, zero wide oily Fresnel sheen)")),
    ("mmt_cel_rim_strength", "Float", dict(name="Hard Cel Rim Strength", default=0.55,
                                           min=0.0, max=1.5, precision=2,
                                           update=mmt_shading.adv_param_changed,
                                           description="brightness of the razor-crisp hard-cut anime rim line")),
    ("mmt_metal_cel", "Bool", dict(name="Comic Metal Shine", default=True,
                                   update=mmt_shading.adv_param_changed,
                                   description="flat-cut 2-step anime comic metallic highlight blocks on real metal armor, buttons, and gold trims (strictly excludes cloth, skin, and hair)")),
    ("mmt_metal_cel_strength", "Float", dict(name="Comic Metal Strength", default=0.80,
                                             min=0.0, max=1.5, precision=2,
                                             update=mmt_shading.adv_param_changed,
                                             description="intensity of the flat-cut comic metallic shine blocks on metal and gold ornaments")),
    ("mmt_gem_glow", "Bool", dict(name="Gem & Vision Glow", default=True,
                                  update=mmt_shading.adv_param_changed,
                                  description="real HDR elemental luminescence on Visions and crystal gems (exempt from highlight compression so Genshin Glow blooms naturally around them)")),
    ("mmt_gem_glow_strength", "Float", dict(name="Gem Glow Strength", default=0.90,
                                            min=0.0, max=2.0, precision=2,
                                            update=mmt_shading.adv_param_changed,
                                            description="HDR emission strength of Visions and crystal gems (drives elemental bloom)")),
    ("mmt_glow_follow_light", "Bool", dict(name="Glow Follows Light Color", default=True,
                                           update=lambda scene, ctx=None: (mmt_shading.sync_glow_light_color(scene, force=True), None)[1],
                                           description="tint bloom/glow subtly by the weighted active light color")),
    ("mmt_studio_ao", "Float", dict(name="Genshin Ramp & Rim", default=0.75,
                                    min=0.0, max=1.0, precision=2,
                                    update=mmt_shading.studio_param_changed,
                                    description="strength of the Genshin 1:1 colored shadow terminator ramp and crisp Fresnel rim")),
    ("mmt_studio_pbr", "Float", dict(name="Genshin Metal & Spec", default=0.85,
                                     min=0.0, max=1.0, precision=2,
                                     update=mmt_shading.studio_param_changed,
                                     description="strength of the Genshin 1:1 view-space Metallic Matcap, dual-layer specular, and hair angel-ring")),
    ("mmt_shadow_softness", "Float", dict(name="Shadow Softness", default=mmt_shading.SHADOW_SOFTNESS,
                                          min=0.0, max=1.0, precision=3,
                                          update=mmt_shading.shadow_softness_changed,
                                          description="width of the shadow edge: 0 = razor hard (default), 1.0 = the widest edge (0.1 of the light range)")),
    ("mmt_shadow_sss", "Float", dict(name="Shadow SSS", default=mmt_shading.SHADOW_SSS_DEFAULT,
                                     min=0.0, max=1.0, precision=2,
                                     update=mmt_shading.shadow_sss_changed,
                                     description="warm sub-surface terminator band: lifts the saturation and turns the mid tone towards crimson (0 = the old linear midpoint)")),
    ("mmt_detail_normal", "Bool", dict(name="Detail Normal (hair / metal)", default=False,
                                      description="generate a detail normal map from the base texture and feed it into the additive layer only (flat colour areas are untouched). Off by default")),
    ("mmt_detail_strength", "Float", dict(name="Detail Normal Strength", default=1.0,
                                         min=0.0, max=4.0, precision=2,
                                         description="strength of the additive light in the detail normal layer")),
    ("mmt_detail_scale", "Float", dict(name="Detail Normal Scale", default=mmt_detail.DEFAULT_SCALE,
                                       min=mmt_detail.SCALE_MIN, max=mmt_detail.SCALE_MAX, precision=2,
                                       update=mmt_detail.params_changed,
                                       description="scales both gaussian sigmas of the generated detail normal: 0 = no-op (same as detail normal off), 1 = the 512/32 default, above 1 = coarser detail")),
    ("mmt_detail_gain", "Float", dict(name="Detail Normal Gain", default=mmt_detail.DEFAULT_GAIN,
                                      min=mmt_detail.GAIN_MIN, max=mmt_detail.GAIN_MAX, precision=2,
                                      update=mmt_detail.params_changed,
                                      description="scales the slope gain (1/0.02 = 50 at 1.0): 0 = no-op (flat normal), higher = sharper detail relief")),


    ("mmt_material_slots_open", "Bool", dict(name="material names expanded", default=False,
                                             description="expand the material name list (edit it directly if the detection was wrong)")),

    ("mmt_see_through", "Float", dict(name="See Through", default=mmt_seethrough.STRENGTH,
                                      min=0.0, max=1.0, precision=2,
                                      update=mmt_seethrough.setting_changed,
                                      description="how much the eyes and brows show through the hair: 0 = off, 1 = the hair is fully transparent over them")),
    ("mmt_see_fringe", "Float", dict(name="Fringe Shadow", default=mmt_seethrough.FRINGE,
                                     min=0.0, max=1.0, precision=2,
                                     update=mmt_seethrough.setting_changed,
                                     description="strength of the soft band along the fringe where the hair overlaps the face")),
    ("mmt_see_soft", "Float", dict(name="Softness", default=mmt_seethrough.SOFT,
                                   min=0.0, max=1.0, precision=2,
                                   update=mmt_seethrough.setting_changed,
                                   description="how much the eyes seen through the hair are blurred (0 = sharp, 1 = the softest)")),
    ("mmt_see_offset_y", "Float", dict(name="Fringe Offset Y", default=mmt_seethrough.YOFFSET,
                                       min=-60.0, max=60.0, precision=2,
                                       update=mmt_seethrough.setting_changed,
                                       description="how far the fringe shadow is shifted vertically (in depth-normalised units)")),
    ("mmt_see_offset_x", "Float", dict(name="Fringe Offset X", default=mmt_seethrough.XOFFSET,
                                       min=-60.0, max=60.0, precision=2,
                                       update=mmt_seethrough.setting_changed,
                                       description="how far the fringe shadow is shifted horizontally (in depth-normalised units)")),
    ("mmt_see_tint", "FloatVector", dict(name="Hair Shadow", subtype="COLOR", size=4,
                                         min=0.0, max=1.0, default=mmt_seethrough.TINT,
                                         update=mmt_seethrough.setting_changed,
                                         description="the colour the fringe shadow multiplies the image by")),
    ("mmt_see_preview", "Bool", dict(name="Live Preview", default=False,
                                     update=mmt_seethrough.preview_changed,
                                     description="run the compositor in the 3D view while you work (renders are not affected)")),    ("mmt_see_force_dither", "Bool", dict(name="Force opaque eyes", default=False, update=mmt_seethrough.dither_changed,
                                         description="some packs keep the eye materials blended and EEVEE writes no mask for blended surfaces, so the eye-through looks dead - turn this on and press Re-apply Eyes")),
    


    ("mmt_ui_eye_open", "Bool", dict(name="eye-through section expanded", default=False,
                                     description="UI only: the Eye-through section starts folded so the first screen stays short")),
    ("mmt_ui_glow_open", "Bool", dict(name="glow section expanded", default=False,
                                      description="UI only: the Glow section starts folded so the first screen stays short")),
    ("mmt_ui_edge_open", "Bool", dict(name="outline section expanded", default=False,
                                      description="UI only: the Outline section starts folded so the first screen stays short")),
    ("mmt_ui_sdf_open", "Bool", dict(name="Face SDF Studio section expanded", default=False,
                                     description="UI only: the Face SDF Studio section starts folded so the first screen stays short")),
    ("mmt_sdf_studio", "Pointer", dict(name="Face SDF Studio Settings",
                                       type=mmt_face_sdf_studio.MIKUMIKUTOON_PG_face_sdf_studio)),

    ("mmt_advanced_open", "Bool", dict(name="advanced settings expanded", default=False,
                                       description="expand the '5. Advanced' section of the panel")),
)


_REGISTERED_CLASSES = []
_REGISTERED_PROPS = []


def _class_exists(name):
    if getattr(bpy.types, name, None) is not None:
        return True
    for cls in _REGISTERED_CLASSES:
        if getattr(cls, "__name__", "") == name:
            return True
    return False


def _register_classes(classes, label, keep):
    done = 0
    for cls in classes:
        name = getattr(cls, "__name__", repr(cls))
        if _class_exists(name):
            continue
        try:
            bpy.utils.register_class(cls)
        except Exception as error:
            if "already registered" in str(error):


                continue
            print("[MikuMikuToon] failed to register %s (skipping this one, registering the rest): %s -> %s"
                  % (label, name, error))
            continue
        keep.append(cls)
        done += 1
    return done


def _forget_class(name):
    for index, known in enumerate(_REGISTERED_CLASSES):
        if getattr(known, "__name__", "") == name:
            del _REGISTERED_CLASSES[index]
            return True
    return False


def _unregister_classes(classes, label):
    for cls in reversed(list(classes)):
        name = getattr(cls, "__name__", repr(cls))
        if not _class_exists(name):
            continue
        try:
            bpy.utils.unregister_class(cls)
        except Exception as error:
            print("[MikuMikuToon] failed to unregister %s: %s -> %s" % (label, name, error))
        finally:
            _forget_class(name)


def _register_prop(holder, name, prop, keep):
    if hasattr(holder, name):
        return False
    try:
        setattr(holder, name, prop)
        keep.append((holder, name))
        return True
    except Exception as error:
        print("[MikuMikuToon] failed to register property %s: %s" % (name, error))
        return False


CHECK_PROPS = ("mmt_mode", "mmt_edge_scale", "mmt_auto_exposure",
               "mmt_detail_normal", "mmt_detail_strength",
               "mmt_detail_scale", "mmt_detail_gain",
               "mmt_material_slots_open", "mmt_advanced_open", "mmt_rim_light_mask",
                                       "mmt_shadow_toon", "mmt_shadow_color", "mmt_shadow_threshold", "mmt_shadow_softness", "mmt_shadow_sss", "mmt_shadow_face", "mmt_cycles_toon", 
                                        "mmt_glow_color")


def check_registration():
    missing = []
    detail = {}

    panel = getattr(bpy.types, "MIKUMIKUTOON_PT_panel", None)
    detail["panel class"] = panel is not None
    if panel is None:
        missing.append("the panel class MIKUMIKUTOON_PT_panel was not registered")
    else:
        detail["sidebar tab"] = getattr(panel, "bl_category", None)
        detail["space / region"] = "%s / %s" % (getattr(panel, "bl_space_type", "?"),
                                           getattr(panel, "bl_region_type", "?"))
        if not detail["sidebar tab"]:
            missing.append("the panel has no bl_category (it will not appear in any sidebar tab)")
        if detail["space / region"] != "VIEW_3D / UI":
            missing.append("the panel is not in the 3D view sidebar (it is in %s)"
                           % detail["space / region"])


    wanted_ops = ("one_click", "apply_preset", "set_edge_width", "set_eye_shadow",
                  "add_glow", "remove_glow", "glow_look", "set_sphere_add",
                  "set_detail", "cycles_overlap",
                  "material_match", "see_through", "see_through_off")
    ops = [op for op in wanted_ops if _has(bpy.ops.mikumikutoon, op)]
    detail["operator"] = ops
    detail["all operators present"] = len(ops) == len(wanted_ops)
    if "one_click" not in ops:
        missing.append("the operator mikumikutoon.one_click was not registered (the 'Toon Shading' button will not work)")


    props = [name for name in CHECK_PROPS if _has(bpy.types.Scene, name)]
    detail["scene property"] = props
    detail["all scene properties present"] = len(props) == len(CHECK_PROPS)
    for name in CHECK_PROPS:
        if name not in props:
            missing.append("the scene property %s was not registered (its row disappears from the panel)" % name)


    detail["material name property group"] = _has(bpy.types.Scene, "mmt_material_props")
    if not detail["material name property group"]:
        missing.append("the scene property mmt_material_props was not registered (the material name list will not work)")


    mounted = any(getattr(handler, "__name__", "") == "before_render"
                  for handler in bpy.app.handlers.render_pre)
    detail["render pre-handler"] = mounted
    if not mounted:
        missing.append("there is no before_render on render_pre (the damage and the light sync will not run)")

    return missing, detail


def report_registration(force=False):
    missing, detail = check_registration()
    line = "[MikuMikuToon] self-check: %s" % ("all green" if not missing else
                                        "%d items are wrong" % len(missing))
    if not missing and not force:
        print(line + "| panel in 3D view N -> %s" % (detail.get("sidebar tab") or "?"))
        return True

    print("=" * 68)
    print("[MikuMikuToon] self-check report (v%s)" % _VERSION)
    print("-" * 68)
    print("  Blender        : %s" % bpy.app.version_string)
    print("  add-on module  : %s" % __file__)
    print("  panel class    : %s" % ("present" if detail["panel class"] else "MISSING"))
    if detail.get("sidebar tab"):
        print("  sidebar tab    : %r (3D view -> N -> this tab)" % detail["sidebar tab"])
    print("  panel location : %s" % detail.get("space / region", "?"))
    print("  operators      : %s (%s)"
          % (", ".join(detail["operator"]) or "NONE AT ALL",
             "complete" if detail["all operators present"] else "INCOMPLETE"))
    print("  scene props    : %s (%s)"
          % (", ".join(detail["scene property"]) or "NONE AT ALL",
             "complete" if detail["all scene properties present"] else "INCOMPLETE"))
    print("  render pre     : %s" % ("attached" if detail["render pre-handler"] else "NOT ATTACHED"))
    if missing:
        print("-" * 68)
        print("  problems:")
        for item in missing:
            print("    * %s" % item)
        print("-" * 68)
        print("  what to do (try these in order):")
        print("    1) Preferences -> Add-ons -> disable MikuMikuToon and enable it again;")
        print("    2) if that does not help, restart Blender (a running Blender does not reload add-on code);")
        print("    3) check **above** this report for a 'failed to register' line - that line is the root cause;")
        print("    4) copy everything from the first [MikuMikuToon] line down to here and send it to the author.")
    else:
        print("-" * 68)
        print("  everything is fine. If you still cannot see the panel in the UI:")
        print("    * the panel is in the **3D view** sidebar: press N and look for '%s' in the tab column;"
              % (detail.get("sidebar tab") or "Toon"))
        print("    * sidebar tabs can be collapsed or hidden; right-click the tab column or look at the arrow at the top of the sidebar;")
        print("    * make sure the current window is a 3D view, not the shader or compositor editor.")
    print("=" * 68)
    return not missing


_SELFCHECK_SCHEDULED = False


def _selfcheck_timer():
    try:
        report_registration()
    except Exception as error:
        print("[MikuMikuToon] the self-check itself raised (this does not affect normal use): %s" % error)
    return None


def schedule_selfcheck(delay=1.0):
    global _SELFCHECK_SCHEDULED
    if _SELFCHECK_SCHEDULED:
        return
    try:


        bpy.app.timers.register(_selfcheck_timer, first_interval=delay,
                                persistent=True)
        _SELFCHECK_SCHEDULED = True
    except Exception as error:

        print("[MikuMikuToon] cannot schedule the delayed self-check (%s), running it right away instead" % error)
        report_registration()


def register_scene_props():
    for name, kind, options in SCENE_PROPS:
        maker = {"Float": bpy.props.FloatProperty,
                 "Bool": bpy.props.BoolProperty,
                 "String": bpy.props.StringProperty,
                 "FloatVector": bpy.props.FloatVectorProperty,
                "Pointer": bpy.props.PointerProperty}[kind]
        try:
            prop = maker(**options)
        except Exception as error:
            print("[MikuMikuToon] failed to build property %s: %s" % (name, error))
            continue
        _register_prop(bpy.types.Scene, name, prop, _REGISTERED_PROPS)


def unregister_scene_props():

    for holder, name in reversed(list(_REGISTERED_PROPS)):
        try:
            delattr(holder, name)
        except Exception:
            pass
    del _REGISTERED_PROPS[:]

    for name, _kind, _options in SCENE_PROPS:
        if hasattr(bpy.types.Scene, name):
            try:
                delattr(bpy.types.Scene, name)
            except Exception:
                pass


def fix_engine_load(*_args):
    """Opening a file that another Blender version saved can leave an engine name this build rejects,
    or legacy pre-open-source damage/stamp artifacts; clean them silently."""
    try:
        for scene in bpy.data.scenes:
            mmt_compat.fix_engine(scene)
            clear_legacy_credit(scene)
            _remove_legacy_damage_node(scene)
    except Exception as error:
        print("[MikuMikuToon] load cleanup skipped:", error)


if hasattr(bpy.app.handlers, "persistent"):
    fix_engine_load = bpy.app.handlers.persistent(fix_engine_load)



def _other_copy_active():
    mine = __package__ or ""
    for handler in bpy.app.handlers.render_pre:
        module = getattr(handler, "__module__", "") or ""
        if module.endswith("mmt_cycles") and not module.startswith(mine):
            return module
    return ""


def register():

    mmt_i18n.register(__name__)
    _register_classes(CLASSES, "class", _REGISTERED_CLASSES)

    _register_classes(mmt_names.CLASSES, "material names class", _REGISTERED_CLASSES)


    unregister_scene_props()
    register_extra_props()
    register_scene_props()
    mmt_glowsrc.register_props()

    other = _other_copy_active()
    if other:
        print("[MikuMikuToon] another copy is already running (%s) - the two will fight over the same materials; disable one of them" % other)
    bpy.app.handlers.load_post.append(mmt_shading.shadow_load_post)
    bpy.app.handlers.load_post.append(mmt_detail.detail_load_post)
    bpy.app.handlers.load_post.append(mmt_cycles.load_post)
    bpy.app.handlers.load_post.append(fix_engine_load)
    bpy.app.handlers.load_post.append(_engine_load_post)
    bpy.app.handlers.render_pre.append(mmt_cycles.render_pre)
    watch_events_start()
    if before_render not in bpy.app.handlers.render_pre:
        bpy.app.handlers.render_pre.append(before_render)

    if not bpy.app.background:
        def _hot_upgrade_subgroups():
            try:
                if not mmt_compat.off_main_thread():
                    mmt_shading.upgrade_stale_subgroups()
                    for sc in list(bpy.data.scenes):
                        clear_legacy_credit(sc)
                        _remove_legacy_damage_node(sc)
            except Exception:
                pass
            return None
        try:
            bpy.app.timers.register(_hot_upgrade_subgroups, first_interval=0.15)
        except Exception:
            pass

    report_registration()

    schedule_selfcheck()


def unregister():
    mmt_i18n.unregister(__name__)
    try:
        mmt_glowsrc.unregister_props()
    except Exception:
        pass
    unregister_scene_props()
    _unregister_classes(CLASSES, "class")

    _unregister_classes(mmt_names.CLASSES, "material names class")
    del _REGISTERED_CLASSES[:]

    if bpy.app.timers.is_registered(mmt_shading.shadow_light_poll):
        bpy.app.timers.unregister(mmt_shading.shadow_light_poll)
    watch_events_stop()
    for handler in list(bpy.app.handlers.load_post):
        if handler is _engine_load_post:
            bpy.app.handlers.load_post.remove(handler)
    for handler in list(bpy.app.handlers.load_post):
        if handler is mmt_shading.shadow_load_post:
            bpy.app.handlers.load_post.remove(handler)
        if handler is mmt_cycles.load_post:
            bpy.app.handlers.load_post.remove(handler)
        if handler is mmt_detail.detail_load_post:
            bpy.app.handlers.load_post.remove(handler)
        if handler is fix_engine_load:
            bpy.app.handlers.load_post.remove(handler)
    for handler in list(bpy.app.handlers.render_pre):
        if handler is before_render:
            bpy.app.handlers.render_pre.remove(handler)
        if handler is mmt_cycles.render_pre:
            bpy.app.handlers.render_pre.remove(handler)


def _job_running(job_type):
    try:
        return bool(bpy.app.is_job_running(job_type))
    except Exception:
        return True


def _persistent(function):
    persistent = getattr(bpy.app.handlers, "persistent", None)
    if persistent is None:
        print("[MikuMikuToon] this Blender has no bpy.app.handlers.persistent; the pre-render handler does not survive a factory reset (opening the Toon panel re-attaches it)")
        return function
    return persistent(function)


#: Our own msgbus owner.  ``bpy.context.window_manager`` is a struct every other
#: add-on also subscribes on, so ``clear_by_owner`` on it would wipe their watches
#: together with ours.  A private sentinel keeps the subscription, and only that
#: subscription, ours to clear.
_WATCH_OWNER = object()

_WATCH_EVENTS = {"engine": False, "depsgraph": False, "owner": None}


def _engine_notify():
    """msgbus callback: ``RenderSettings.engine`` was written."""
    try:
        mmt_cycles.engine_changed()
    except Exception as error:
        print("[MikuMikuToon] engine watch failed: %s" % error)


def _subscribe_engine():
    """Watch ``RenderSettings.engine`` through msgbus (3.6+ has subscribe_rna)."""
    if _WATCH_EVENTS["engine"]:
        return True
    msgbus = getattr(bpy, "msgbus", None)
    if msgbus is None or not hasattr(msgbus, "subscribe_rna"):
        return False
    try:
        msgbus.subscribe_rna(key=(bpy.types.RenderSettings, "engine"),
                             owner=_WATCH_OWNER, args=(), notify=_engine_notify)
    except Exception as error:
        print("[MikuMikuToon] msgbus engine watch unavailable (%s); the 1.0 s timer stays as the fallback" % error)
        return False
    _WATCH_EVENTS["engine"] = True
    _WATCH_EVENTS["owner"] = _WATCH_OWNER
    return True


def _unsubscribe_engine():
    owner = _WATCH_EVENTS.get("owner")
    _WATCH_EVENTS["engine"] = False
    _WATCH_EVENTS["owner"] = None
    msgbus = getattr(bpy, "msgbus", None)
    if msgbus is None or owner is None:
        return
    try:
        msgbus.clear_by_owner(owner)
    except Exception:
        pass


@_persistent
def watch_light_pre(scene, depsgraph=None):
    """Pre-depsgraph live uniform push + World tag: 0-frame lag, zero recompile."""
    try:
        if scene is None or getattr(scene, "render", None) is None:
            return
        if _job_running("RENDER"):
            return
        mmt_shading.write_live_light_pre(scene)
        from . import mmt_endfield
        mmt_endfield.sync_live_rig(scene, depsgraph=depsgraph)
    except Exception:
        pass


@_persistent
def watch_changes(scene, depsgraph=None):
    """Event driven replacement for the 0.5 s light timer and the 1.0 s engine timer.

    The depsgraph fires on every real edit, and both things the plugin used to
    poll for are visible in it: a LIGHT edit moves the cartoon terminator in the
    same frame, and an engine write retargets the toon group in the same frame.
    A scene standing still therefore wakes Python not at all.  Nothing here
    writes unless ``_write_light``'s own direction cache or the engine cache says
    something actually changed, so the handler cannot loop on its own output.
    """
    try:
        if scene is None or getattr(scene, "render", None) is None:
            return
        if _job_running("RENDER"):
            return
        if mmt_shading._FLUSH_SCHEDULED.get("in_flush"):
            return
        # During timeline playback, watch_frame_post handles light + head sync
        # cleanly once per frame with zero mesh tags and zero 0 s flush timers.
        if mmt_shading.is_anim_playing():
            return
        if depsgraph is not None and mmt_shading.light_edit(depsgraph):
            # the T4 rim reads the same light vector, so this write is no longer
            # tied to Shadow Toon; the direction cache in _write_light() keeps an
            # edit that does not move the light from touching anything.
            mmt_shading._write_light(scene, depsgraph=depsgraph)
        mmt_cycles.engine_changed(scene)
        from . import mmt_endfield
        mmt_endfield.sync_live_rig(scene, depsgraph=depsgraph)
    except Exception as error:
        print("[MikuMikuToon] change watch skipped: %s" % error)


@_persistent
def watch_frame_post(scene, depsgraph=None):
    """Keep light uniforms and posed head SDF vectors synced across animation frames."""
    try:
        if scene is None or getattr(scene, "render", None) is None:
            return
        if _job_running("RENDER") and mmt_compat.off_main_thread():
            return
        # Animation frames can rotate any body/spine/root/control bone without
        # triggering depsgraph_update_post first, so always refresh head pose here
        # via refresh={'OBJECT'} only (no geometry re-eval, no 0s flush redraw).
        mmt_shading._write_light(scene, depsgraph=depsgraph, force_head=True,
                                 from_frame_change=True)
        from . import mmt_endfield
        mmt_endfield.sync_live_rig(scene, depsgraph=depsgraph)
    except Exception as error:
        print("[MikuMikuToon] frame watch skipped: %s" % error)


def _is_our_handler(handler, func_name):
    if getattr(handler, "__name__", "") != func_name:
        return False
    mod = str(getattr(handler, "__module__", "") or "")
    return (mod == __name__ or mod.endswith(".miku_miku_toon") or mod == "MikuMikuToon")


def _prune_handler(bucket, func_name):
    if bucket is None:
        return
    for handler in list(bucket):
        if _is_our_handler(handler, func_name):
            try:
                bucket.remove(handler)
            except Exception:
                pass


def watch_events_start():
    """Install the event watches cleanly (deduplicated across hot-reloads)."""
    pre = getattr(bpy.app.handlers, "depsgraph_update_pre", None)
    if pre is not None:
        _prune_handler(pre, "watch_light_pre")
        pre.append(watch_light_pre)
    handlers = getattr(bpy.app.handlers, "depsgraph_update_post", None)
    if handlers is not None:
        _prune_handler(handlers, "watch_changes")
        handlers.append(watch_changes)
        _WATCH_EVENTS["depsgraph"] = True
    else:
        print("[MikuMikuToon] this Blender has no depsgraph handler: the light falls back to the pre-render hook and the watchdog")
    frame_post = getattr(bpy.app.handlers, "frame_change_post", None)
    if frame_post is not None:
        _prune_handler(frame_post, "watch_frame_post")
        frame_post.append(watch_frame_post)
    if not _subscribe_engine():
        try:
            bpy.app.timers.register(mmt_cycles.engine_poll, first_interval=1.0, persistent=True)
        except Exception as error:
            print("[MikuMikuToon] failed to start the engine watcher: %s" % error)


def watch_events_stop():
    _prune_handler(getattr(bpy.app.handlers, "depsgraph_update_pre", None), "watch_light_pre")
    _prune_handler(getattr(bpy.app.handlers, "depsgraph_update_post", None), "watch_changes")
    _prune_handler(getattr(bpy.app.handlers, "frame_change_post", None), "watch_frame_post")
    _WATCH_EVENTS["depsgraph"] = False
    _unsubscribe_engine()
    for timer in (mmt_cycles.engine_poll, mmt_shading.shadow_light_poll):
        if bpy.app.timers.is_registered(timer):
            bpy.app.timers.unregister(timer)


@_persistent
def _engine_load_post(*_args):
    """msgbus subscriptions do not survive a file load: put the watch back.

    The stale subscription is dropped first, otherwise subscribing again would run
    ``engine_changed`` twice for every switch.  The fallback timer only stays when
    the subscription really failed.
    """
    _unsubscribe_engine()
    if _subscribe_engine():
        if bpy.app.timers.is_registered(mmt_cycles.engine_poll):
            bpy.app.timers.unregister(mmt_cycles.engine_poll)
        return
    if bpy.app.timers.is_registered(mmt_cycles.engine_poll):
        return
    try:
        bpy.app.timers.register(mmt_cycles.engine_poll, first_interval=1.0, persistent=True)
    except Exception as error:
        print("[MikuMikuToon] failed to restore the engine watcher: %s" % error)


@_persistent
def before_render(scene=None, *args, **kwargs):
    try:
        if __name__ not in bpy.context.preferences.addons:
            return
        target = scene if scene is not None else bpy.context.scene
        if target is None or getattr(target, "render", None) is None:
            print("[MikuMikuToon] pre-render handler skipped: no scene available (scene=%r)" % (target,))
            return

        if mmt_compat.off_main_thread():
            return

        try:
            clear_legacy_credit(target)
            _remove_legacy_damage_node(target)
        except Exception:
            pass

        try:
            strips = mmt_compat.sequencer_strips(target)
            if strips:
                print("[MikuMikuToon] this render goes through the Video Sequencer (%d strips: %s): "
                      "the compositor is skipped, so glow will not show up"
                      % (len(strips), ", ".join(strips)))
        except Exception as error:
            print("[MikuMikuToon] failed to check the sequencer before the render: %s" % error)

        try:
            from . import mmt_shading
            mmt_shading.shadow_light_poll()
            mmt_shading.sync_glow_light_color(target, force=True)
            from . import mmt_endfield
            mmt_endfield.sync_live_rig(target)
        except Exception as error:
            print("[MikuMikuToon] light sync before the render failed: %s" % error)
    except Exception as error:
        print("[MikuMikuToon] pre-render handling failed: %s" % error)
