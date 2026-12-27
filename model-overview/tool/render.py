"""Render a validated architecture graph to a standalone HTML document."""
from html import escape
from pathlib import Path
import random

from .layout import TITLE_STEP, geometry, header_text, heading_height, tensor_caption, wrap

PALETTE = ("#8eddd6", "#e8bc78", "#b9a9ef", "#a0d4f6", "#d7a7ba")
EDGE = {"data": "#9abedc", "read": "#e8bc78", "condition": "#b9a9ef"}
KIND = {"tensor": "张量", "operation": "操作", "layer": "计算层", "fusion": "融合",
        "aggregate": "聚合", "branch": "选择", "experts": "专家组", "output": "输出"}


def txt(x, y, value, kind="body", fill=None, align="start"):
    ink = f' style="fill:{fill}"' if fill else ""
    return (f'<text x="{x}" y="{y}" class="{kind}" text-anchor="{align}"{ink}>'
            f'{escape(str(value))}</text>')


def texts(x, y, values, kind, step, fill=None):
    return "".join(txt(x, y + i * step, line, kind, fill) for i, line in enumerate(values))


def tile(x, y, w, h, color, depth=4):
    return (f'<path d="M{x} {y+h}h{w}v{depth}h{-w}Z" fill="{color}" fill-opacity=".13"/>'
            f'<path d="M{x+w} {y+h}l6 {-h}v{depth}l-6 {h}Z" fill="{color}" fill-opacity=".25"/>'
            f'<path d="M{x} {y+h}l6 {-h}h{w}l-6 {h}Z" fill="{color}" fill-opacity=".27" '
            f'stroke="{color}" stroke-width=".7"/>')


def glyph(node, x, y, color):
    kind = node["kind"]
    if kind in {"tensor", "experts", "output"}:
        n = node.get("tokens", node.get("count"))
        if n is None:
            shape = node.get("shape", [])
            n = shape[-2] if len(shape) > 1 and type(shape[-2]) is int else 6
        cols = min(n, 6)
        shown = min(n, 24)
        cw = 10
        rows = (shown + cols - 1) // cols
        tiles = []
        for i in range(shown):
            row, col = divmod(i, cols)
            tiles.append(tile(x + col * 12 + (rows - row - 1) * 3,
                              y + row * 7, cw, 6, color,
                              10 if kind == "experts" else 4))
        if n > shown:
            tiles.append(txt(x + 80, y + 25, "…", "small", color))
        return "".join(tiles)
    if kind == "fusion":
        return f'<path d="M{x} {y+13}l38 -13 38 13 -38 13Z" fill="{color}" fill-opacity=".17" stroke="{color}"/>'
    if kind == "aggregate":
        return f'<path d="M{x} {y}h75l-20 25h-35Z" fill="{color}" fill-opacity=".17" stroke="{color}"/>'
    if kind == "branch":
        return (f'<path d="M{x+7} {y+22}v-10h56v10M{x+35} {y}v22" fill="none" stroke="{color}"/>'
                + "".join(f'<circle cx="{x+d}" cy="{y+23}" r="2.8" fill="{color}"/>' for d in (7, 35, 63)))
    levels = 3 if kind == "layer" else 1
    return "".join(tile(x, y + i * 8, 67, 7, color, 4) for i in reversed(range(levels)))


def node_svg(box, prefix, boundary, *, compact=False):
    n = box.node
    x, y, w, h = box.x, box.y, box.w, box.h
    color = PALETTE[box.lane]
    source = "\n".join(f'{e["file"]}:{e["start"]}–{e["end"]} · {e["note"]}' for e in n["evidence"])
    action = ""
    badge = boundary.get(n["id"], KIND[n["kind"]])
    if "detail" in n:
        action = (f' data-open="detail-{n["id"]}" role="button" tabindex="0" '
                  f'aria-label="{escape(n["label"])}，展开子图" aria-controls="detail-{n["id"]}"')
        badge = "展开 ↗"
    parts = [f'<g data-node="{n["id"]}" data-kind="{n["kind"]}"{action}><title>{escape(source)}</title>']
    if action:
        parts.append(f'<rect class="hit" x="{x}" y="{y}" width="{w}" height="{h}" rx="6"/>')
    kind = n["kind"]
    center = x + w / 2
    if kind in {"tensor", "experts", "output"}:
        parts.append(f'<path d="M{x+11} {y+45}l25 -27h{w-72}l-25 27Z" '
                     f'fill="{color}" fill-opacity=".06" stroke="{color}" stroke-opacity=".29"/>')
        parts.append(glyph(n, center - 38, y + 8, color))
        parts.append(txt(x + 17, y + 28, badge, "badge", color))
        title_y = y + 57
    elif kind == "layer":
        parts.append(f'<path d="M{x} {y+30}l16 -27h{w-16}l-16 27Z" fill="url(#{prefix}node)" '
                     f'stroke="{color}" stroke-opacity=".66"/>')
        parts.append(f'<path d="M{x} {y+30}h{w-16}v7h{16-w}Z" fill="{color}" fill-opacity=".17"/>')
        parts.append(txt(x + w - 25, y + 20, badge, "badge", color, "end"))
        title_y = y + 23
    elif kind in {"fusion", "aggregate", "branch"}:
        parts.append(f'<path d="M{x+9} {y+h-2}H{x+w-9}" stroke="{color}" stroke-opacity=".35"/>')
        parts.append(txt(x + 15, y + 16, badge, "badge", color))
        parts.append(glyph(n, x + w - 95, y + 12, color))
        title_y = y + 36
    else:
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" fill="url(#{prefix}node)" '
                     f'stroke="{color}" stroke-opacity=".32"/>')
        parts.append(txt(x + 15, y + 16, badge, "badge", color))
        parts.append(glyph(n, x + w - 95, y + 12, color))
        title_y = y + 36
    narrow_offset = 12 if compact and kind in {"operation", "aggregate", "fusion", "branch"} else 0
    parts.append(texts(x + 15, title_y + narrow_offset, box.title, "node-title", TITLE_STEP))
    baseline = y + heading_height(kind, len(box.title)) + narrow_offset + 12
    parts.append(texts(x + 15, baseline, box.detail, "body", 18))
    if box.inline_caption:
        parts.append(txt(x + w - 18, baseline, tensor_caption(n), "caption", color, "end"))
        baseline += 18 * len(box.detail)
    else:
        baseline += 18 * len(box.detail)
        caption = wrap(tensor_caption(n), (w - 34) // 8)
        parts.append(texts(x + 15, baseline, caption, "caption", 17, color))
        baseline += 17 * len(caption)
    parts.append(texts(x + 15, baseline, wrap(n.get("group", ""), (w - 34) // 8), "small", 17))
    parts.append("</g>")
    return "".join(parts)


def scene_defs(prefix):
    markers = "".join(
        f'<marker id="{prefix}arrow-{role}" viewBox="0 0 7 8" refX="6" refY="4" markerWidth="6" '
        f'markerHeight="6" orient="auto"><path d="M0 0 7 4 0 8Z" fill="{color}"/></marker>'
        for role, color in EDGE.items()
    )
    return (f'<defs><radialGradient id="{prefix}space" cx="53%" cy="39%" r="70%">'
             '<stop stop-color="#192a40"/><stop offset=".56" stop-color="#101a2d"/>'
             '<stop offset="1" stop-color="#080d18"/></radialGradient>'
             f'<linearGradient id="{prefix}node" x2="100%" y2="100%"><stop stop-color="#202f47"/>'
             '<stop offset="1" stop-color="#111c30"/></linearGradient>' + markers + '</defs>')


def edge_elements(routes, prefix, compare):
    scene = []
    for edge, points, label in routes:
        role = edge.get("role", "data")
        dash = ' stroke-dasharray="5 5"' if role != "data" else ""
        path = " ".join(f"{'M' if i == 0 else 'L'}{x:.2f} {y:.2f}" for i, (x, y) in enumerate(points))
        edge_role = f' data-role="{role}"' if compare else ""
        scene.append(f'<path data-edge="{edge["from"]}/{edge["to"]}"{edge_role} d="{path}" fill="none" '
                     f'stroke="{EDGE[role]}" stroke-opacity=".68" stroke-width="1.5" '
                     f'stroke-linejoin="round" marker-end="url(#{prefix}arrow-{role})"{dash}/>')
    for edge, _, label in routes:
        if label:
            x, y, lines = label
            for i, line in enumerate(lines):
                scene.append(txt(x, y + i * 15, line, "edge-label", EDGE[edge.get("role", "data")], "middle"))
    return scene


def render_scene(doc, prefix="", boundary=None, *, compare=False):
    boundary = boundary or {}
    width, height, boxes, bands, routes, left, right = geometry(doc)
    model = doc["model"]
    title, subtitle, config, header = header_text(model, width)
    scene = [f'<svg id="{prefix}scene" class="scene" viewBox="0 0 {width} {height}" role="group" aria-labelledby="{prefix}scene-title">',
             f'<title id="{prefix}scene-title">{escape(model["title"])} · 模型总览</title>',
             scene_defs(prefix),
             f'<rect width="{width}" height="{height}" fill="url(#{prefix}space)"/>']
    rng = random.Random(24693)
    for _ in range(min(640, height // 7)):
        x, y = rng.randrange(24, width - 24), rng.randrange(115, height - 35)
        scene.append(f'<circle cx="{x}" cy="{y}" r="{rng.choice((.45,.55,.7,1))}" '
                     f'fill="#a6c5e5" opacity="{rng.choice((.08,.12,.18,.25))}"/>')
    scene.extend([texts(44, 49, title, "title", 38),
                  texts(46, 49 + (len(title) - 1) * 38 + 24, subtitle, "subtitle", 17),
                  txt(width - 44, 38, model["version"], "small", align="end"),
                  "".join(txt(width - 44, 63 + i * 17, line, "small", align="end")
                          for i, line in enumerate(config)),
                  f'<path d="M44 {header}H{width-44}" stroke="#3a5068" opacity=".62"/>'])
    columns = len(doc["lanes"])
    column_width = (right - left - (columns - 1) * 39) / columns
    for i, lane in enumerate(doc["lanes"]):
        x = left + i * (column_width + 39) + column_width / 2
        scene.append(txt(x, header + 28, lane["label"], "lane", PALETTE[i], "middle"))
    for i, (_, top, bottom, title, function, note) in enumerate(bands):
        scene.append(f'<path d="M38 {top}H{width-38}V{bottom}H38Z" fill="#10192a" '
                     f'fill-opacity="{.48 if i%2==0 else .16}" stroke="#47607d" stroke-opacity=".25"/>')
        scene.append(f'<path d="M44 {top+18}V{bottom-18}" stroke="#6788a9" opacity=".52"/>')
        baseline = top + 38
        scene.append(texts(58, baseline, title, "stage", 23))
        baseline += len(title) * 23
        scene.append(texts(58, baseline, function, "body", 18))
        baseline += len(function) * 18 + 6
        scene.append(texts(58, baseline, note, "small", 16))
    scene.extend(edge_elements(routes, prefix, compare))
    scene.extend(node_svg(box, prefix, boundary) for box in boxes.values())
    scene.append(txt(47, height - 20, "实线 · 数据流    虚线 · 条件／读取    张量阵列为示意，数量以标注为准", "small"))
    scene.append("</svg>")
    return "".join(scene)


def render(doc):
    model = doc["model"]
    scenes = ['<section id="overview" data-scene>', render_scene(doc), '</section>']
    for node in doc["nodes"]:
        if "detail" not in node:
            continue
        detail = node["detail"]
        key = "detail-" + node["id"]
        child = {**detail, "model": {**model, **{k: detail[k] for k in ("title", "subtitle", "config")}}}
        boundary = {key: label for kind, label in (("inputs", "层入口"), ("outputs", "层出口"))
                    for key in detail["boundary"][kind]}
        scenes.append(f'<section id="{key}" data-scene hidden aria-label="{escape(detail["title"])}">')
        scenes.append(render_scene(child, key + "-", boundary))
        scenes.append('</section>')
    shell = Path(__file__).with_name("shell.html").read_text(encoding="utf-8")
    top, bottom = shell.split("{{SCENE}}", 1)
    return top.replace("{{TITLE}}", escape(model["title"])) + "".join(scenes) + bottom
