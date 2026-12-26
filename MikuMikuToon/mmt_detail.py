import bpy
import numpy as np

from . import mmt_util
from . import mmt_compat
from . import mmt_progress as _progress


DETAIL_UV = "mmt_detail_uv"
DETAIL_TEX = "mmt_detail_tex"
DETAIL_MAP = "mmt_detail_map"

DETAIL_IMAGE = "mmt_detail_"


_CACHE = {}


SIGMA_SMALL_DIV = 512.0
SIGMA_LARGE_DIV = 32.0

FEATHER = 8

FULL_SLOPE = 0.02

# T8: the two scale knobs.  They multiply the gaussian sigmas (detail_scale) and
# the slope gain ``1 / FULL_SLOPE`` (detail_gain); 0 on either is the documented
# no-op (the result is the plain flat normal, exactly like detail normal being off).
DEFAULT_SCALE = 1.0
DEFAULT_GAIN = 1.0
SCALE_MIN = 0.0
SCALE_MAX = 4.0
GAIN_MIN = 0.0
GAIN_MAX = 4.0


def _clamp(value, low, high, fallback):
    """finite float inside [low, high]; a NaN / garbage value falls back."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return fallback
    if value != value or value in (float("inf"), float("-inf")):
        return fallback
    return max(low, min(high, value))


def _scene(scene=None):
    if scene is not None:
        return scene
    try:
        return bpy.context.scene
    except Exception:
        return None


def params(scene=None):
    """(detail_scale, detail_gain) as written on the scene, clamped to the UI range.

    The scene properties carry hard limits, but an old .blend, a driver or a
    script can still hand over anything; every consumer goes through here.
    """
    scene = _scene(scene)
    scale = _clamp(getattr(scene, "mmt_detail_scale", DEFAULT_SCALE),
                   SCALE_MIN, SCALE_MAX, DEFAULT_SCALE)
    gain = _clamp(getattr(scene, "mmt_detail_gain", DEFAULT_GAIN),
                  GAIN_MIN, GAIN_MAX, DEFAULT_GAIN)
    return scale, gain


def _pair(scale, gain):
    if scale is None or gain is None:
        scene_scale, scene_gain = params()
        scale = scene_scale if scale is None else scale
        gain = scene_gain if gain is None else gain
    return (_clamp(scale, SCALE_MIN, SCALE_MAX, DEFAULT_SCALE),
            _clamp(gain, GAIN_MIN, GAIN_MAX, DEFAULT_GAIN))


def strength_from(scene=None):
    scene = _scene(scene)
    return _clamp(getattr(scene, "mmt_detail_strength", 1.0), 0.0, 4.0, 1.0)


def neutral(scale=None, gain=None):
    """True when the params make detail normal a visual no-op."""
    scale, gain = _pair(scale, gain)
    return scale <= 0.0 or gain <= 0.0


def _token(scale, gain):
    """stable name token: two decimals, so the cache key and the image name agree."""
    return "s%03d_g%03d" % (int(round(scale * 100.0)), int(round(gain * 100.0)))


def cache_key(image, kind, scale=None, gain=None):
    scale, gain = _pair(scale, gain)
    return (image.name, tuple(image.size), kind, round(scale, 2), round(gain, 2))

HAIR_HINTS = (
    "髪", "髮", "发", "鬓", "鬢", "前鬓", "前鬢", "后鬓", "後鬢",
    "刘海", "劉海", "侧发", "側髪", "横髪", "もみあげ",
    "hair", "bang", "fringe", "kami", "かみ",
)
METAL_HINTS = ("金属", "金屬", "宝石", "宝飾", "宝饰", "鎌", "剣", "鉱", "鑽", "钻", "金", "銀", "银",
               "metal", "gold", "silver", "gem", "jewel", "armor", "blade", "sword")


def _hits(name, hints):
    low = (name or "").lower()
    return [hint for hint in hints if hint.lower() in low]


def classify(mat):
    from . import mmt_names
    name = mat.name if mat is not None else ""
    if mmt_names.is_outline(name) or name.startswith("MMTBACKUP_"):
        return None, "outline or backup material"
    hit = _hits(name, METAL_HINTS)
    if hit:
        return "metal", "material name contains \"%s\"" % hit[0]
    if not mmt_names.is_hair_skip_name(name):
        hit = _hits(name, HAIR_HINTS)
        if hit:
            return "hair", "material name contains \"%s\"" % hit[0]
        if mmt_names.is_hair_material(mat, allow_texture=True, allow_weak_name=False):
            return "hair", "material texture indicates hair"
    img = base_image(mat)
    if img is not None:
        tex_tokens = mmt_names.texture_names(mat, primary_only=True)
        for tok in tex_tokens:
            mhit = _hits(tok, METAL_HINTS)
            if mhit:
                return "metal", "texture name contains \"%s\"" % mhit[0]
    data = mmt_util.info(mat) if mat is not None else None
    mode = int(getattr(data, "sphere_texture_type", 0) or 0)
    if mode in (1, 2):
        return None, "sphere mode %d but the name is unrecognized (skin and eyes may use it too, skipped to be safe)" % mode
    return None, "no hair or metal hint in the name"


def base_image(mat):
    tree = mat.node_tree if mat is not None else None
    if tree is not None:
        image = getattr(tree.nodes.get(mmt_util.BASE_TEX), "image", None)
        if image is not None:
            return image
    try:
        node = mmt_util.texture_nodes(mat).get("base")
    except Exception as error:
        print("[MikuMikuToon] detail normal: reading the base color texture failed: %s" % error)
        return None
    return getattr(node, "image", None)


def _box(field, radius):
    if radius < 1:
        return field
    out = field
    for axis in (0, 1):
        pad = [(0, 0)] * out.ndim
        pad[axis] = (radius, radius)
        padded = np.pad(out, pad, mode="edge")
        cum = np.cumsum(padded, axis=axis, dtype=np.float64)
        zero = np.zeros_like(np.take(cum, [0], axis=axis))
        cum = np.concatenate([zero, cum], axis=axis)
        size = 2 * radius + 1
        low = np.take(cum, range(size, cum.shape[axis]), axis=axis)
        high = np.take(cum, range(0, cum.shape[axis] - size), axis=axis)
        out = (low - high) / float(size)
    return out


def _gauss(field, sigma):
    radius = max(1, int(round(sigma)) - 1)
    out = field
    for _ in range(3):
        out = _box(out, radius)
    return out


def _feather_distance(solid, limit):
    inside = solid.copy()
    dist = np.zeros(solid.shape, np.float32)
    for step in range(1, limit + 1):
        er = inside.copy()
        er[1:, :] &= inside[:-1, :]
        er[:-1, :] &= inside[1:, :]
        er[:, 1:] &= inside[:, :-1]
        er[:, :-1] &= inside[:, 1:]
        inside = er
        if not inside.any():
            break
        dist[inside] = step
    return dist


def normal_array(image, scale=DEFAULT_SCALE, gain=DEFAULT_GAIN):
    scale, gain = _pair(scale, gain)
    width, height = image.size
    if width < 8 or height < 8:
        return None, "the texture is only %dx%d, too small" % (width, height)
    if scale <= 0.0 or gain <= 0.0:
        flat = np.zeros((height, width, 4), dtype=np.float32)
        flat[:, :, 0] = 0.5
        flat[:, :, 1] = 0.5
        flat[:, :, 2] = 1.0
        flat[:, :, 3] = 1.0
        return flat, "neutral (scale %.2f gain %.2f): flat normal" % (scale, gain)
    buffer = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(buffer)
    rgba = buffer.reshape(height, width, 4)

    value = np.ascontiguousarray(rgba[:, :, :3].max(axis=2), dtype=np.float64)
    solid = np.ascontiguousarray(rgba[:, :, 3]) > 0.5
    del buffer, rgba
    if not solid.any():
        return None, "the whole image has alpha 0"
    mask = solid.astype(np.float64)
    side = float(max(width, height))
    sigma_small = max(1.0, side / SIGMA_SMALL_DIV * scale)
    sigma_large = max(2.0, side / SIGMA_LARGE_DIV * scale)

    def masked(sigma):
        den = _gauss(mask, sigma)
        num = _gauss(value * mask, sigma)
        out = np.zeros_like(num)
        good = den > 0.02
        np.divide(num, den, out=out, where=good)
        return out, good

    small, _ = masked(sigma_small)
    large, ok_large = masked(sigma_large)
    detail = small - large
    detail[~ok_large] = 0.0
    del small, large
    detail *= np.clip(_feather_distance(solid, FEATHER) / float(FEATHER), 0.0, 1.0)
    detail[~solid] = 0.0

    dx = np.zeros_like(detail)
    dy = np.zeros_like(detail)
    dx[:, 1:-1] = (detail[:, 2:] - detail[:, :-2]) * 0.5
    dy[1:-1, :] = (detail[2:, :] - detail[:-2, :]) * 0.5

    # T8: detail_gain scales the reciprocal of FULL_SLOPE (1/0.02 = 50 at gain 1)
    gain_slope = gain / FULL_SLOPE
    normal = np.dstack([-dx * gain_slope, -dy * gain_slope, np.ones_like(detail)])
    normal /= np.maximum(np.linalg.norm(normal, axis=2, keepdims=True), 1e-6)
    tilt = float(np.degrees(np.arctan(np.sqrt(dx * dx + dy * dy)[solid] * gain_slope)).max())

    array = np.dstack([normal * 0.5 + 0.5, np.ones_like(detail)])
    return array, "sigma %.1f/%.1f x%.2f | gain %.2f | max slope %.1f deg" % (
        sigma_small, sigma_large, scale, gain, tilt)


def detail_image(image, kind, note=None, scale=None, gain=None):
    scale, gain = _pair(scale, gain)
    key = cache_key(image, kind, scale, gain)
    if key in _CACHE:
        found = bpy.data.images.get(_CACHE[key])
        if found is not None:
            return found
        del _CACHE[key]
    if scale <= 0.0 or gain <= 0.0:
        return None
    name = "%s%s_%s_%s" % (DETAIL_IMAGE, kind, _token(scale, gain), image.name)
    existing = bpy.data.images.get(name)
    same_source = existing is not None and existing.get("mmt_detail_source") == image.name
    if same_source and existing.size[0] == image.size[0] \
            and existing.size[1] == image.size[1]:
        _CACHE[key] = name
        return existing
    if not image.has_data:
        try:
            image.reload()
        except Exception as error:
            print("[MikuMikuToon] detail normal: cannot read the texture data (%s): %s" % (image.name, error))
            return None
    array, how = normal_array(image, scale, gain)
    if array is None:
        print("[MikuMikuToon] detail normal: cannot compute %s (%s)" % (image.name, how))
        return None
    height, width = array.shape[0], array.shape[1]
    created = bpy.data.images.new(name, width, height, alpha=True)

    try:
        created.colorspace_settings.name = "Non-Color"
    except Exception as error:
        print("[MikuMikuToon] detail normal: cannot set the color space (%s)" % error)
    created.pixels.foreach_set(np.ascontiguousarray(array, dtype=np.float32).ravel())
    created.update()
    try:
        created.use_fake_user = False
    except Exception:
        pass
    # a long base texture name can be truncated into a collision; the marker
    # tells the fast path above whether this really is this texture's map
    try:
        created["mmt_detail_source"] = image.name
        created["mmt_detail_scale"] = round(scale, 2)
        created["mmt_detail_gain"] = round(gain, 2)
    except Exception:
        pass
    _CACHE[key] = created.name
    print("[MikuMikuToon] detail normal: %s computed (%s | %s)" % (image.name, how, note or kind))
    return created


def drop_images():
    stale = [image for image in bpy.data.images
             if image.name.startswith(DETAIL_IMAGE) and not image.users]
    for image in stale:
        try:
            bpy.data.images.remove(image)
        except Exception as error:
            print("[MikuMikuToon] detail normal: deleting the image failed %s (%s)" % (image.name, error))
    _CACHE.clear()
    return len(stale)


def _prune():
    """delete generated maps that no node points at any more (old params)."""
    dropped = 0
    for image in list(bpy.data.images):
        if not image.name.startswith(DETAIL_IMAGE) or image.users:
            continue
        for key, cached in list(_CACHE.items()):
            if cached == image.name:
                del _CACHE[key]
        try:
            bpy.data.images.remove(image)
            dropped += 1
        except Exception:
            pass
    return dropped


def group_node(mat):
    tree = mat.node_tree if mat is not None else None
    if tree is None:
        return None
    marker = tree.nodes.get("mmt_shading")
    if marker is not None and marker.bl_idname == "ShaderNodeGroup":
        return marker
    return next((node for node in tree.nodes
                 if node.bl_idname == "ShaderNodeGroup" and node.node_tree is not None
                 and node.node_tree.name.startswith("MikuMikuToon_")), None)


def wired(mat):
    tree = mat.node_tree if mat is not None else None
    if tree is None:
        return False
    node = group_node(mat)
    if node is None or node.inputs.get("Detail Normal") is None:
        return False
    return bool(node.inputs["Detail Normal"].links)


def remove(mat):
    tree = mat.node_tree if mat is not None else None
    if tree is None:
        return 0
    node = group_node(mat)
    socket = node.inputs.get("Detail Normal") if node is not None else None
    if socket is not None:
        for link in list(socket.links):
            tree.links.remove(link)
    if node is not None and node.inputs.get("Detail Strength") is not None:
        node.inputs["Detail Strength"].default_value = 0.0
    dead = [item for item in tree.nodes
            if item.name.startswith((DETAIL_UV, DETAIL_TEX, DETAIL_MAP))]
    for item in dead:
        tree.nodes.remove(item)
    return len(dead)


def apply(mat, strength=1.0, scale=None, gain=None):
    tree = mat.node_tree if mat is not None else None
    if tree is None:
        return False, "no node tree"
    node = group_node(mat)
    if node is None:
        return False, "not toon shaded yet (the MikuMikuToon shading group is missing)"
    if node.inputs.get("Detail Normal") is None or node.inputs.get("Detail Strength") is None:

        remove(mat)
        return False, ("this material's shading group uses the old interface (no \"detail normal\" socket); click the toon shading button again to get the new group")
    scale, gain = _pair(scale, gain)
    if scale <= 0.0 or gain <= 0.0:
        # documented no-op: identical to detail normal being off.  The scene knob
        # stays on; refresh() rewires the material as soon as both are above 0.
        remove(mat)
        return False, "detail scale / gain is 0: detail normal is a no-op"
    kind, why = classify(mat)
    if kind is None:
        remove(mat)
        return False, why
    image = base_image(mat)
    if image is None:
        remove(mat)
        return False, "no base color texture"
    normal = detail_image(image, kind, scale=scale, gain=gain)
    if normal is None:
        remove(mat)
        return False, "the normal map could not be computed"

    remove(mat)
    uv = tree.nodes.new("ShaderNodeTexCoord")
    uv.name = DETAIL_UV
    uv.label = "Detail Normal UV"
    uv.location = (-900, -320)

    sample = tree.nodes.new("ShaderNodeTexImage")
    sample.name = DETAIL_TEX
    sample.label = "Detail Normal (generated)"
    sample.location = (-700, -320)
    sample.extension = "EXTEND"
    sample.image = normal
    tree.links.new(uv.outputs["UV"], sample.inputs["Vector"])

    mapper = tree.nodes.new("ShaderNodeNormalMap")
    mapper.name = DETAIL_MAP
    mapper.label = "Tangent Space -> World"
    mapper.location = (-480, -320)
    mapper.inputs["Strength"].default_value = 1.0
    tree.links.new(sample.outputs["Color"], mapper.inputs["Color"])
    tree.links.new(mapper.outputs["Normal"], node.inputs["Detail Normal"])
    if node.inputs.get("Detail Strength") is not None:
        node.inputs["Detail Strength"].default_value = float(strength)
    return True, why


def apply_all(materials, strength=1.0, enabled=True, scale=None, gain=None):
    done, notes = 0, []
    for mat in materials:
        _progress.step(getattr(mat, 'name', ''))
        if not enabled:
            remove(mat)
            continue
        ok, why = apply(mat, strength, scale, gain)
        if ok:
            done += 1
        notes.append("%s：%s" % (mat.name, why))
    if not enabled:
        drop_images()
    else:
        _prune()
    return done, notes


def _busy_rendering():
    """True while a render job owns the job thread (is_job_running exists since 2.8)."""
    if mmt_compat.off_main_thread():
        return False
    try:
        return bool(bpy.app.is_job_running("RENDER"))
    except Exception:
        return False


def refresh(scene=None, materials=None, context=None):
    """Regenerate the cached maps for new scale / gain values.

    Fast path: the Detail Normal link is kept and only the TexImage's image is
    swapped, so nothing the user wired is torn down.  A material that detail
    normal is on for but that lost its chain (it was neutral, or it was applied
    by an older version) is rewired through apply().  Neutral params (scale or
    gain == 0) only zero Detail Strength, which is the visual no-op.
    """
    scene = _scene(scene)
    scale, gain = params(scene)
    is_neutral = scale <= 0.0 or gain <= 0.0
    strength = strength_from(scene)
    enabled = bool(getattr(scene, "mmt_detail_normal", False)) if scene is not None else True
    pool = list(materials) if materials is not None else list(bpy.data.materials)
    touched = 0
    for mat in pool:
        if mat is None:
            continue
        tree = mat.node_tree if mat is not None else None
        node = group_node(mat)
        if tree is None or node is None:
            continue
        normal_socket = node.inputs.get("Detail Normal")
        strength_socket = node.inputs.get("Detail Strength")
        if normal_socket is None or strength_socket is None:
            continue
        if is_neutral:
            if normal_socket.links:
                strength_socket.default_value = 0.0
                touched += 1
            continue
        if not normal_socket.links:
            if enabled and classify(mat)[0] is not None:
                ok, _why = apply(mat, strength, scale, gain)
                if ok:
                    touched += 1
            continue
        sample = tree.nodes.get(DETAIL_TEX)
        kind, _why = classify(mat)
        image = base_image(mat)
        if sample is None or kind is None or image is None:
            ok, _why = apply(mat, strength, scale, gain)
            if ok:
                touched += 1
            continue
        normal = detail_image(image, kind, scale=scale, gain=gain)
        if normal is not None and sample.image != normal:
            sample.image = normal
        strength_socket.default_value = strength
        touched += 1
    if not is_neutral:
        _prune()
    if context is not None and getattr(context, "view_layer", None) is not None:
        context.view_layer.update()
    return touched


def rebuild(scene=None, context=None, materials=None):
    """refresh() behind the render-job guard; returns how many materials changed."""
    if _busy_rendering():
        return 0
    try:
        return refresh(scene, materials=materials, context=context)
    except Exception as error:
        print("[MikuMikuToon] detail normal: refreshing after a parameter change failed: %s" % error)
        return 0


def params_changed(scene, context=None):
    """scene.mmt_detail_scale / mmt_detail_gain update callback.

    Property updates only ever run on the main thread, but a render job may be
    running (GUI render owns the job thread): skip the rebuild then and let the
    next apply / refresh pick the values up, so no RNA is written from there.
    An RNA update callback has to return None.
    """
    rebuild(scene, context)
    return None


def reset(scene=None):
    """back to defaults (Restore Original Model): unwire, delete the maps, reset the knobs."""
    scene = _scene(scene)
    removed = 0
    for mat in list(bpy.data.materials):
        try:
            removed += remove(mat)
        except Exception as error:
            print("[MikuMikuToon] detail normal: unwiring %s failed: %s" % (getattr(mat, "name", "?"), error))
    dropped = drop_images()
    for name, value in (("mmt_detail_normal", False),
                        ("mmt_detail_strength", 1.0),
                        ("mmt_detail_scale", DEFAULT_SCALE),
                        ("mmt_detail_gain", DEFAULT_GAIN)):
        if scene is None or not hasattr(scene, name):
            continue
        try:
            setattr(scene, name, value)
        except Exception:
            pass
    return {"materials": removed, "images": dropped}


@getattr(bpy.app.handlers, "persistent", lambda function: function)
def detail_load_post(*args):
    """old .blend migration: maps saved by a pre-T8 version are named without the
    parameter token and were never keyed by it, so rebuild them on load."""
    try:
        scene = bpy.context.scene
    except Exception:
        return
    if scene is None or not bool(getattr(scene, "mmt_detail_normal", False)):
        return
    try:
        refresh(scene)
    except Exception as error:
        print("[MikuMikuToon] detail normal: migrating the generated maps on load failed: %s" % error)

