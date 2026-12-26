# SPDX-License-Identifier: GPL-3.0-or-later
# Layout and framing helpers for MikuMikuToon node trees (clean-room).
"""Clean left-to-right node layout and frame organisation for MMT node trees."""

COLUMN = 260.0
ROW = 190.0

# Subtle, readable dark-theme tints for NodeFrames (never harsh neon).
FRAME_COLOR = (0.16, 0.22, 0.30)
FRAME_LIGHT = (0.28, 0.23, 0.14)
FRAME_SDF = (0.24, 0.18, 0.30)
FRAME_MULTI = (0.14, 0.26, 0.26)
FRAME_RIM = (0.28, 0.16, 0.20)
FRAME_OUTPUT = (0.15, 0.26, 0.18)
FRAME_AOV = (0.20, 0.20, 0.24)

FRAME_COLOR_BASE = FRAME_COLOR
FRAME_COLOR_SHADOW = FRAME_LIGHT
FRAME_COLOR_SDF = FRAME_SDF
FRAME_COLOR_MULTI = FRAME_MULTI
FRAME_COLOR_RIM = FRAME_RIM
FRAME_COLOR_OUT = FRAME_OUTPUT


def frame(tree, label, nodes, color=None, label_size=16, name=None):
    """Wrap *nodes* in a titled, auto-shrinking NodeFrame without moving them."""
    items = [node for node in (nodes or ()) if node is not None]
    if tree is None or not items:
        return None
    box = None
    if name:
        box = tree.nodes.get(name)
        if box is not None and box.bl_idname != "NodeFrame":
            box = None
    if box is None:
        box = tree.nodes.new("NodeFrame")
        if name:
            box.name = name
    box.label = label
    box.location = (0.0, 0.0)
    try:
        box.label_size = int(label_size)
    except Exception:
        pass
    try:
        box.shrink = True
    except Exception:
        pass
    if color is not None:
        try:
            box.use_custom_color = True
            box.color = tuple(color)[:3]
        except Exception:
            pass
    for node in items:
        try:
            node.parent = box
        except Exception:
            pass
    return box


def _is_frame(node):
    return getattr(node, "bl_idname", "") == "NodeFrame"


def _is_sink(node):
    return getattr(node, "bl_idname", "") in (
        "NodeGroupOutput",
        "ShaderNodeOutputMaterial",
        "CompositorNodeComposite",
        "CompositorNodeOutputFile",
    )


def _rank(nodes, links):
    valid = {node for node in nodes if not _is_frame(node)}
    incoming = {node: [] for node in valid}
    for link in links:
        if link.from_node in valid and link.to_node in valid and link.from_node != link.to_node:
            incoming[link.to_node].append(link.from_node)
    depth = {}
    visiting = set()

    def climb(node):
        if node in depth:
            return depth[node]
        if node in visiting:
            return 0
        visiting.add(node)
        sources = incoming.get(node, ())
        level = 0 if not sources else max(climb(source) for source in sources) + 1
        visiting.discard(node)
        depth[node] = level
        return level

    for node in valid:
        climb(node)
    if depth:
        max_col = max(depth.values())
        for node in valid:
            if _is_sink(node):
                depth[node] = max_col
    return depth


def _order(columns, links):
    incoming = {}
    for link in links:
        if _is_frame(link.from_node) or _is_frame(link.to_node):
            continue
        incoming.setdefault(link.to_node, []).append(link.from_node)
    row_of = {}
    ordered = {}
    for column in sorted(columns):
        items = list(columns[column])
        if column == 0:
            items.sort(key=lambda node: (-float(node.location.y), node.label or node.name))
        else:
            def weight(node):
                parents = [row_of[p] for p in incoming.get(node, ()) if p in row_of]
                return (sum(parents) / len(parents) if parents else 0.0,
                        -float(node.location.y), node.label or node.name)
            items.sort(key=weight)
        for index, node in enumerate(items):
            row_of[node] = index
        ordered[column] = items
    return ordered


def arrange(tree, column=COLUMN, row=ROW, force=False):
    """Arrange unframed nodes left-to-right; preserve structured Frame layouts."""
    if tree is None:
        return 0
    all_nodes = list(tree.nodes)
    if not all_nodes:
        return 0
    if not force and any(_is_frame(node) for node in all_nodes):
        return 0
    nodes = [node for node in all_nodes if not _is_frame(node)]
    if not nodes:
        return 0
    depth = _rank(nodes, list(tree.links))
    columns = {}
    for node, level in depth.items():
        columns.setdefault(level, []).append(node)
    ordered = _order(columns, list(tree.links))
    for level, items in ordered.items():
        x = (level - max(ordered) / 2.0) * column
        offset = (len(items) - 1) / 2.0
        for index, node in enumerate(items):
            node.location = (x, (offset - index) * row)
    return len(nodes)


def arrange_material(tree):
    """Lay out an MMT material tree into clean, non-overlapping studio columns.

    Col 0 (-1240): UV / coordinate sources
    Col 1 ( -920): Image textures (base, toon, sphere, face SDF, detail)
    Col 2 ( -560): Intermediate color / normal stages
    Col 3 ( -240): Main MMT shading group (or unlit eye / Principled shader)
    Col 4 ( +140): Material Output (top) + separate neat AOV Masks frame (below)
    """
    if tree is None or not tree.nodes:
        return 0
    nodes = [node for node in tree.nodes if not _is_frame(node)]
    if not nodes:
        return 0

    # Detach existing MMT material frames before placing nodes cleanly.
    old_frames = [node for node in list(tree.nodes)
                  if _is_frame(node) and node.name.startswith("MMT_Frame_")]
    for node in nodes:
        if node.parent in old_frames:
            node.parent = None
    for box in old_frames:
        tree.nodes.remove(box)

    uv_nodes = []
    tex_nodes = []
    mid_nodes = []
    shader_nodes = []
    out_nodes = []
    aov_aux = []
    aov_outs = []

    tex_priority = {
        "mmt_base_tex": 0,
        "mmt_toon_tex": 1,
        "mmt_sphere_tex": 2,
        "mmt_face_sdf": 3,
        "mmt_detail_tex": 4,
    }
    uv_priority = {
        "mmt_uv": 0,
        "mmt_face_sdf_uv": 1,
        "mmt_detail_uv": 2,
    }

    for node in nodes:
        kind = node.bl_idname
        name = node.name or ""
        if kind == "ShaderNodeOutputAOV":
            aov_outs.append(node)
        elif name in ("MMT_Front_Geo", "MMT_Front_Gate"):
            aov_aux.append(node)
        elif kind == "ShaderNodeOutputMaterial":
            out_nodes.append(node)
        elif name in ("mmt_shading", "mmt_eye_emit", "mmt_eye_clear", "mmt_eye_mix") or kind in (
                "ShaderNodeBsdfPrincipled", "ShaderNodeMixShader",
                "ShaderNodeEmission", "ShaderNodeBsdfTransparent"):
            shader_nodes.append(node)
        elif kind == "ShaderNodeTexImage":
            tex_nodes.append(node)
        elif kind in ("ShaderNodeUVMap", "ShaderNodeTexCoord") or name in uv_priority:
            uv_nodes.append(node)
        else:
            # Keep MMD UV group in column 0 alongside UVMap nodes.
            grp_name = getattr(getattr(node, "node_tree", None), "name", "")
            if "UV" in grp_name.upper() or name.endswith("_uv"):
                uv_nodes.append(node)
            else:
                mid_nodes.append(node)

    uv_nodes.sort(key=lambda n: (uv_priority.get(n.name, 9), n.name))
    tex_nodes.sort(key=lambda n: (tex_priority.get(n.name, 9), n.name))
    mid_nodes.sort(key=lambda n: n.name)
    shader_nodes.sort(key=lambda n: (0 if n.name == "mmt_shading" else 1, n.name))
    aov_outs.sort(key=lambda n: getattr(n, "aov_name", "") or n.name)

    def _stack(items, x, y_top, step):
        for idx, item in enumerate(items):
            item.location = (x, y_top - idx * step)

    has_mid = bool(mid_nodes)
    x_out = 200.0
    x_shader = -180.0
    x_mid = -520.0
    x_tex = -860.0 if has_mid else -560.0
    x_uv = x_tex - 300.0

    # Place textures first so each UV source aligns beside its target texture.
    _stack(tex_nodes, x_tex, 320.0, 310.0)
    by_name = {n.name: n for n in tex_nodes}
    uv_y_cursor = 320.0
    for uv_node in uv_nodes:
        target = None
        if uv_node.name == "mmt_face_sdf_uv" and "mmt_face_sdf" in by_name:
            target = by_name["mmt_face_sdf"]
        elif uv_node.name == "mmt_detail_uv" and "mmt_detail_tex" in by_name:
            target = by_name["mmt_detail_tex"]
        elif uv_node.name == "mmt_uv" and "mmt_base_tex" in by_name:
            target = by_name["mmt_base_tex"]
        if target is not None:
            uv_node.location = (x_uv, target.location.y)
        else:
            uv_node.location = (x_uv, uv_y_cursor)
            uv_y_cursor -= 180.0

    _stack(mid_nodes, x_mid, 240.0, 220.0)
    _stack(shader_nodes, x_shader, 260.0, 200.0)
    _stack(out_nodes, x_out, 260.0, 180.0)

    # Separate neat AOV block tucked below Material Output (zero wire clash).
    if aov_outs or aov_aux:
        aov_y = -280.0
        geo = next((n for n in aov_aux if n.name == "MMT_Front_Geo"), None)
        gate = next((n for n in aov_aux if n.name == "MMT_Front_Gate"), None)
        if geo is not None:
            geo.location = (x_out - 260.0, aov_y - 110.0)
        if gate is not None:
            gate.location = (x_out - 60.0, aov_y - 110.0)
        for idx, aov in enumerate(aov_outs):
            aov.location = (x_out + 140.0, aov_y - idx * 120.0)
        frame(tree, "AOV 遮罩 (透眼 / 刘海影)", aov_aux + aov_outs,
              color=FRAME_AOV, label_size=14, name="MMT_Frame_AOV")

    return len(nodes)


def arrange_lanes(tree, lanes, column=240.0, row=175.0, lane_gap=260.0):
    """Lay out *tree* in dedicated non-overlapping horizontal lanes with Frames."""
    if tree is None:
        return
    src = next((n for n in tree.nodes if n.bl_idname == "NodeGroupInput"), None)
    snk = next((n for n in tree.nodes if n.bl_idname == "NodeGroupOutput"), None)
    cursor_y = 600.0
    max_col = 1

    for title, lane_nodes, color in lanes:
        members = [n for n in lane_nodes if n is not None and n.bl_idname != "NodeFrame"]
        if not members:
            continue
        member_ptrs = {n.as_pointer() for n in members}
        depth = {p: 0 for p in member_ptrs}
        for _ in range(len(members)):
            changed = False
            for link in tree.links:
                fp = link.from_node.as_pointer()
                tp = link.to_node.as_pointer()
                if fp in member_ptrs and tp in member_ptrs:
                    if depth[tp] <= depth[fp]:
                        depth[tp] = depth[fp] + 1
                        changed = True
            if not changed:
                break
        cols = {}
        for n in members:
            cols.setdefault(depth[n.as_pointer()], []).append(n)
        tallest = max(len(c) for c in cols.values())
        band_h = max(1, tallest) * row
        for c_idx, col_nodes in sorted(cols.items()):
            col_nodes.sort(key=lambda n: (n.label or n.name))
            x = -900.0 + c_idx * column
            for r_idx, n in enumerate(col_nodes):
                n.location = (x, cursor_y - r_idx * row)
            if c_idx > max_col:
                max_col = c_idx
        frame(tree, title, members, color)
        cursor_y -= band_h + lane_gap

    mid_y = 0.5 * (600.0 + cursor_y + lane_gap)
    if src is not None:
        src.location = (-1220.0, mid_y)
    if snk is not None:
        snk.location = (-900.0 + (max_col + 1) * column + 80.0, mid_y)
