"""Place nodes from graph precedence, semantic stage and lane, and text size."""
from collections import defaultdict
from dataclasses import dataclass
import unicodedata


def units(text):
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F", "A") else 1 for c in text)


def wrap(text, limit):
    """Keep Latin words together where possible, permit CJK line breaking."""
    lines = []
    while units(text) > limit:
        width = 0
        for index, c in enumerate(text):
            width += units(c)
            if width > limit:
                break
        cut = text.rfind(" ", max(1, index - 12), index + 1)
        if cut < index * .72:
            cut = index
        while cut > 1 and text[cut:cut + 1] in "。；，、：！？）】》":
            cut -= 1
        lines.append(text[:cut].strip())
        text = text[cut:].strip()
    if text:
        lines.append(text)
    return lines


def header_text(model, width):
    title = wrap(model["title"], max(18, (width // 2 - 70) // 19))
    subtitle = wrap(model["subtitle"], max(20, (width // 2 - 55) // 8))
    config = wrap(model["config"], max(20, (width // 2 - 55) // 7))
    height = max(96, 68 + 38 * (len(title) - 1) + 17 * len(subtitle),
                 68 + 17 * len(config))
    return title, subtitle, config, height


TITLE_STEP = 23


def heading_height(kind, lines):
    top = 68 if kind in {"tensor", "experts", "output"} else 34 if kind == "layer" else 47
    return top + max(0, lines - 1) * TITLE_STEP


def tensor_caption(node):
    parts = []
    if "shape" in node:
        parts.append(" × ".join(map(str, node["shape"])))
    if "tokens" in node:
        parts.append(f'{node["tokens"]:,} tokens')
    if "count" in node:
        parts.append(f'{node["count"]:,} 个')
    return "  ·  ".join(parts)


@dataclass
class Box:
    node: dict
    row: int
    lane: int
    x: int
    y: int
    w: int
    h: int
    title: list
    detail: list
    inline_caption: bool

    @property
    def bottom(self):
        return self.y + self.h


def geometry(doc, *, compact=False):
    lanes = {lane["id"]: i for i, lane in enumerate(doc["lanes"])}
    nodes = {n["id"]: n for n in doc["nodes"]}
    incoming = defaultdict(list)
    outgoing = defaultdict(list)
    for i, e in enumerate(doc["edges"]):
        incoming[e["to"]].append(i)
        outgoing[e["from"]].append(i)

    # Stable topological order uses the spec's node array only to break ties.
    done = set()
    topo = []
    remaining = list(nodes)
    while remaining:
        ready = [k for k in remaining if all(doc["edges"][i]["from"] in done for i in incoming[k])]
        topo.extend(ready)
        done.update(ready)
        remaining = [k for k in remaining if k not in done]

    column_width = max(266, min(338, max(units(n["label"]) for n in nodes.values()) * 9 + 86))
    if compact:
        column_width = min(206, max(180, column_width // 2 + 30))
    row_of = {}
    by_row = defaultdict(list)
    stage_rows = {}
    row_index = 0
    for stage in doc["stages"]:
        stage_id = stage["id"]
        occupied = set()
        first = row_index
        for key in topo:
            n = nodes[key]
            if n["stage"] != stage_id:
                continue
            lane = lanes[n["lane"]]
            local_parents = [doc["edges"][i]["from"] for i in incoming[key]
                             if nodes[doc["edges"][i]["from"]]["stage"] == stage_id]
            row = max([first, *(row_of[parent] + 1 for parent in local_parents)])
            while (row, lane) in occupied:
                row += 1
            occupied.add((row, lane))
            row_of[key] = row
            by_row[row].append(key)
            row_index = max(row_index, row + 1)
        stage_rows[stage_id] = (first, row_index - 1)

    # Allocate exterior tracks for edges crossing intervening rows. Reuse a
    # track only when its previous edge ends before the next begins.
    intervals = [[], []]
    tracks = {}
    for i in sorted(range(len(doc["edges"])), key=lambda j: (row_of[doc["edges"][j]["from"]], j)):
        edge = doc["edges"][i]
        a, b = row_of[edge["from"]], row_of[edge["to"]]
        if b == a + 1:
            continue
        left = lanes[nodes[edge["from"]]["lane"]] + lanes[nodes[edge["to"]]["lane"]]
        side = 0 if left < len(lanes) - 1 else 1
        stack = intervals[side]
        track = next((j for j, end in enumerate(stack) if end < a), len(stack))
        if track == len(stack):
            stack.append(b)
        else:
            stack[track] = b
        tracks[i] = (side, track)

    left = 228 + len(intervals[0]) * 13
    column_gap = 26 if compact else 39
    panel_w = len(lanes) * (column_width + column_gap) - column_gap
    right = left + panel_w
    width = max(1000, right + 44 + len(intervals[1]) * 13)
    if width > right + 44 + len(intervals[1]) * 13:
        shift = (width - right - 44 - len(intervals[1]) * 13) // 2
        left += shift
        right += shift

    # Room for actual edge labels in the row gutters, including long edges
    # entering the destination. Every requested label is rendered.
    labels_by_gap = defaultdict(list)
    crossings = defaultdict(list)
    for i, edge in enumerate(doc["edges"]):
        a, b = row_of[edge["from"]], row_of[edge["to"]]
        if i in tracks:
            crossings[a].append((i, "out"))
            crossings[b - 1].append((i, "in"))
        elif nodes[edge["from"]]["lane"] != nodes[edge["to"]]["lane"] or len(outgoing[edge["from"]]) != 1 or len(incoming[edge["to"]]) != 1:
            crossings[a].append((i, "near"))
        if "label" in edge:
            labels_by_gap[row_of[edge["to"]] - 1].append(i)

    boxes, bands, label_slots, wire_slots = {}, [], {}, {}
    y = header_text(doc["model"], width)[3] + 51
    compact_after = set()
    connected = {(e["from"], e["to"]) for e in doc["edges"]}
    for row in range(row_index - 1):
        if len(by_row[row]) == len(by_row[row + 1]) == 1:
            a, b = by_row[row][0], by_row[row + 1][0]
            if ((a, b) in connected and nodes[a]["kind"] == nodes[b]["kind"] == "layer"
                    and nodes[a]["stage"] == nodes[b]["stage"] and nodes[a]["lane"] == nodes[b]["lane"]
                    and not labels_by_gap[row]):
                compact_after.add(row)
    for stage in doc["stages"]:
        first, last = stage_rows[stage["id"]]
        band_start = y - 13
        stage_title = wrap(stage["label"], 20)
        stage_function = wrap(stage["function"], 23)
        stage_note = wrap(stage.get("note", ""), 26)
        note_height = 24 + len(stage_title) * 23 + len(stage_function) * 18 + len(stage_note) * 16
        for row in range(first, last + 1):
            row_height = 0
            for key in by_row[row]:
                n = nodes[key]
                lane = lanes[n["lane"]]
                x = left + lane * (column_width + column_gap)
                w = column_width
                wide = len(by_row[row]) == 1 and n["kind"] == "layer" and len(lanes) > 1
                if wide:
                    grow_left = min(82 if compact else 138, x - left)
                    grow_right = min(82 if compact else 138, right - x - w)
                    x -= grow_left
                    w += grow_left + grow_right
                caption_text = tensor_caption(n)
                inline = wide and 0 < units(caption_text) <= 23
                title_width = w - (120 if n["kind"] in {"operation", "fusion", "aggregate", "branch"} else 76)
                narrow_icon = compact and n["kind"] in {"operation", "fusion", "aggregate", "branch"}
                if compact and n["kind"] != "layer":
                    title_width = w - 30
                title = wrap(n["label"], title_width // 9)
                detail_width = w - 34 - (units(caption_text) * 8 + 20 if inline else 0)
                detail = wrap(n["function"], detail_width // 7)
                caption = [] if inline else wrap(caption_text, (w - 34) // 8)
                group = wrap(n.get("group", ""), (w - 34) // 8)
                h = heading_height(n["kind"], len(title)) + 18 * len(detail) + 17 * len(caption) + 17 * len(group) + 10
                if narrow_icon:
                    h += 12
                boxes[key] = Box(n, row, lane, x, y, w, h, title, detail, inline)
                row_height = max(row_height, h)
            gap_top = y + row_height
            extra = 5 * max(0, len(crossings[row]) - 1)
            for index, token in enumerate(crossings[row]):
                wire_slots[token] = gap_top + 11 + index * 5
            for index in labels_by_gap[row]:
                label_lines = wrap(doc["edges"][index]["label"], min(44, (panel_w - 20) // 7))
                label_slots[index] = (gap_top + 23 + extra, label_lines)
                extra += len(label_lines) * 15
            y = gap_top + (19 if row in compact_after else 34) + extra
        y = max(y, band_start + note_height + 30)
        bands.append((stage, band_start, y - 20, stage_title, stage_function, stage_note))

    routes = []
    for i, edge in enumerate(doc["edges"]):
        a, b = boxes[edge["from"]], boxes[edge["to"]]
        start = a.x + (outgoing[edge["from"]].index(i) + 1) * a.w / (len(outgoing[edge["from"]]) + 1)
        end = b.x + (incoming[edge["to"]].index(i) + 1) * b.w / (len(incoming[edge["to"]]) + 1)
        # Depart below the tallest box in the source row before moving across lanes.
        floor = wire_slots.get((i, "out"), a.bottom + 6)
        ceiling = wire_slots.get((i, "in"), b.y - 6)
        if i in tracks:
            side, track = tracks[i]
            channel = left - 15 - track * 13 if side == 0 else right + 15 + track * 13
            points = [(start, a.bottom), (start, floor), (channel, floor),
                      (channel, ceiling), (end, ceiling), (end, b.y)]
        else:
            mid = wire_slots.get((i, "near"), (a.bottom + b.y) / 2)
            points = [(start, a.bottom), (start, mid), (end, mid), (end, b.y)]
        label = label_slots.get(i)
        label_x = min(max((start + end) / 2, left + 165), right - 165) if right - left > 330 else (left + right) / 2
        routes.append((edge, points, (label_x, *label) if label is not None else None))
    return width, y + 32, boxes, bands, routes, left, right
