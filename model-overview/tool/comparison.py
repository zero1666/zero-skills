"""Validate and render comparisons by architectural stage or legacy correspondence."""
from html import escape
import json
from pathlib import Path

from .live.overview import overview_graph
from .atlas import render_atlas
from .layout import geometry, units
from .render import edge_elements, node_svg, render_scene, scene_defs
from .schema import check, fields, ident, sequence, string, unique_object

SIDES = ("left", "right")
STATUS = {"added": "新增", "removed": "删除", "modified": "修改", "unchanged": "未变"}


def read_json(path):
    with path.open("rb") as stream:
        raw = stream.read(1_000_001)
    check(len(raw) <= 1_000_000, str(path), "JSON file exceeds 1 MB")
    return json.loads(raw, object_pairs_hook=unique_object)


def load_comparison(path):
    doc = read_json(path)
    version = doc.get("comparison") if isinstance(doc, dict) else None
    check(type(version) is int and version in (1, 2), "comparison", "expected version 1 or 2")
    fields(doc, "comparison", ("comparison", "left", "right", "rows" if version == 2 else "changes"),
           ("metrics", "title", "intro", "assessment", "interaction") if version == 2 else ())
    graphs = {}
    for side in SIDES:
        name = doc[side]
        string(name, side, 120)
        check(Path(name).name == name and not name.startswith(".") and name.endswith(".json"),
              side, "expected an overview JSON filename in the same directory")
        graphs[side] = overview_graph(read_json(path.parent / name))
    if version == 2:
        validate_rows(doc["rows"], graphs)
        comparison = {"rows": doc["rows"]}
        for key, limit in (("title", 100), ("intro", 180)):
            if key in doc:
                string(doc[key], key, limit)
                comparison[key] = doc[key]
        if "assessment" in doc:
            validate_assessment(doc["assessment"], graphs)
            comparison["assessment"] = doc["assessment"]
        if "interaction" in doc:
            validate_interaction(doc["interaction"], graphs)
            comparison["interaction"] = doc["interaction"]
        if "metrics" in doc:
            from .metrics import load_metrics
            comparison["metrics"] = load_metrics(path, doc["metrics"])
        return graphs, comparison
    sequence(doc["changes"], "changes", 1, 192)
    available = {
        side: {
            "nodes": {n["id"] for n in g["nodes"]},
            "edges": {"/".join((e["from"], e["to"], e.get("role", "data"))) for e in g["edges"]},
        } for side, g in graphs.items()
    }
    seen = set()
    for i, change in enumerate(doc["changes"]):
        where = f"changes[{i}]"
        fields(change, where, ("id", "status", "title", "summary", *SIDES))
        ident(change["id"], f"{where}.id")
        check(change["id"] not in seen, where, "duplicate change ID")
        seen.add(change["id"])
        status = change["status"]
        check(isinstance(status, str) and status in STATUS, where, "unknown status")
        string(change["title"], f"{where}.title", 60)
        string(change["summary"], f"{where}.summary", 360)
        present = {}
        for side in SIDES:
            refs = change[side]
            fields(refs, f"{where}.{side}", ("nodes", "edges"))
            present[side] = False
            for kind in ("nodes", "edges"):
                sequence(refs[kind], f"{where}.{side}.{kind}", 0, 96)
                for ref in refs[kind]:
                    string(ref, f"{where}.{side}.{kind}", 100)
                    remaining = available[side][kind]
                    check(ref in remaining, where, f"unknown or duplicate {side} {kind} reference {ref!r}")
                    remaining.remove(ref)
                    present[side] = True
        expected = (status != "added", status != "removed")
        check(tuple(present.values()) == expected, where, "references do not match change status")
        if status in {"modified", "unchanged"}:
            check(all(bool(change["left"][kind]) == bool(change["right"][kind]) for kind in ("nodes", "edges")),
                  where, "corresponding references must have the same type")
        if status == "unchanged":
            check(all(len(change["left"][kind]) == len(change["right"][kind]) for kind in ("nodes", "edges")),
                  where, "unchanged references need equal counts")
    for side in SIDES:
        for kind, remaining in available[side].items():
            check(not remaining, side, f"unclassified {kind}: {', '.join(sorted(remaining))}")
    return graphs, doc["changes"]


def validate_interaction(interaction, graphs):
    fields(interaction, "interaction", ("title", "streams", "meetLabel", *SIDES))
    string(interaction["title"], "interaction.title", 80)
    sequence(interaction["streams"], "interaction.streams", 2, 2)
    for label in interaction["streams"]:
        string(label, "interaction.streams", 28)
    string(interaction["meetLabel"], "interaction.meetLabel", 20)
    for side in SIDES:
        item = interaction[side]
        where = f"interaction.{side}"
        fields(item, where, ("caption", "rows", "labels", "meet"))
        string(item["caption"], where + ".caption", 180)
        ids = {n["id"] for n in graphs[side]["nodes"]}
        sequence(item["rows"], where + ".rows", 2, 8)
        ranks = {}
        for index, row in enumerate(item["rows"]):
            sequence(row, where + ".rows", 2 if index == 0 else 1, 2)
            for node in row:
                ident(node, where + ".rows")
                check(node in ids and node not in ranks, where, f"unknown or repeated node {node}")
                ranks[node] = index
        fields(item["labels"], where + ".labels", ranks)
        for label in item["labels"].values():
            string(label, where + ".labels", 28)
        ident(item["meet"], where + ".meet")
        check(item["meet"] in ranks, where, "interaction target must appear in the diagram")
        parents = {node: [] for node in ranks}
        for edge in graphs[side]["edges"]:
            a, b = edge["from"], edge["to"]
            if a in ranks and b in ranks:
                check(ranks[a] < ranks[b], where, f"{a} → {b} must follow the row order")
                parents[b].append(a)
        sources = {node: {node} for node in item["rows"][0]}
        for row in item["rows"][1:]:
            for node in row:
                sources[node] = set().union(*(sources[p] for p in parents[node]))
        check(len(sources[item["meet"]]) == 2, where, "both inputs must reach the highlighted node")


def validate_assessment(assessment, graphs):
    fields(assessment, "assessment", ("difference", *SIDES), ("note", "dimensions"))
    string(assessment["difference"], "assessment.difference", 500)
    if "dimensions" in assessment:
        sequence(assessment["dimensions"], "assessment.dimensions", 1, 8)
        for i, dimension in enumerate(assessment["dimensions"]):
            where = f"assessment.dimensions[{i}]"
            fields(dimension, where, ("topic", *SIDES))
            string(dimension["topic"], where + ".topic", 60)
            for side in SIDES:
                string(dimension[side], where + "." + side, 500)
    if "note" in assessment:
        string(assessment["note"], "assessment.note", 360)
    for side in SIDES:
        where = f"assessment.{side}"
        item = assessment[side]
        fields(item, where, ("advantage", "limitation"), ("nodes",))
        for field in ("advantage", "limitation"):
            string(item[field], f"{where}.{field}", 360)
        refs = item.get("nodes", [])
        sequence(refs, where + ".nodes", 0, 4)
        available = {n["id"] for n in graphs[side]["nodes"]}
        for ref in refs:
            ident(ref, where + ".nodes")
            check(ref in available, where + ".nodes", f"unknown or duplicate node {ref}")
            available.remove(ref)


def validate_rows(rows, graphs):
    sequence(rows, "rows", 1, sum(len(graph["stages"]) for graph in graphs.values()))
    for index, row in enumerate(rows):
        where = f"rows[{index}]"
        fields(row, where, ("title", "summary", *SIDES), ("keypoint",))
        if "keypoint" in row:
            string(row["keypoint"], f"{where}.keypoint", 100)
        string(row["title"], f"{where}.title", 60)
        string(row["summary"], f"{where}.summary", 600)
        check(any(row[side] is not None for side in SIDES), where, "row needs a model stage")
        for side in SIDES:
            if row[side] is not None:
                ident(row[side], f"{where}.{side}")
    for side, graph in graphs.items():
        stage_ids = [stage["id"] for stage in graph["stages"]]
        aligned = [row[side] for row in rows if row[side] is not None]
        check(aligned == stage_ids, side, "list each stage once in overview order")


def stage_view(graph, stage, prefix):
    nodes = [node for node in graph["nodes"] if node["stage"] == stage["id"]]
    ids = {node["id"] for node in nodes}
    lanes = [lane for lane in graph["lanes"] if any(n["lane"] == lane["id"] for n in nodes)]
    internal = [e for e in graph["edges"] if e["from"] in ids and e["to"] in ids]
    section = {**graph, "nodes": nodes, "edges": internal, "stages": [stage], "lanes": lanes}
    _, _, boxes, _, routes, _, _ = geometry(section, compact=True)
    # Trim the overview's title and stage margins while keeping routed edges and labels in view.
    xs = [x for box in boxes.values() for x in (box.x, box.x + box.w)]
    ys = [y for box in boxes.values() for y in (box.y, box.bottom)]
    for _, points, label in routes:
        xs.extend(x for x, _ in points)
        ys.extend(y for _, y in points)
        if label:
            x, _, lines = label
            half_width = max(units(line) for line in lines) * 3.5
            xs.extend((x - half_width, x + half_width))
    width = int(max(xs) - min(xs) + 28)
    height = int(max(ys) - min(ys) + 28)
    original_colors = {lane["id"]: index for index, lane in enumerate(graph["lanes"])}
    svg = [f'<svg class="scene" role="group" aria-label="{escape(stage["label"])}" '
           f'style="--diagram-min:{round(width * 0.78)}px;max-width:{width}px" viewBox="{min(xs)-14} {min(ys)-14} {width} {height}">',
           scene_defs(prefix), *edge_elements(routes, prefix, compare=True)]
    for box in boxes.values():
        box.lane = original_colors[box.node["lane"]]
        svg.append(node_svg(box, prefix, {}, compact=True))
    svg.append("</svg>")
    inbound = [edge for edge in graph["edges"] if edge["from"] not in ids and edge["to"] in ids]
    color = "#8dded6" if prefix.startswith("left-") else "#c6b7f0"
    atlas = render_atlas(nodes, internal, stage["label"], prefix, color)
    result = {"svg": "".join(svg), "atlas": atlas, "label": stage["label"], "function": stage["function"],
              "note": stage.get("note", ""), "inbound": inbound}
    active = [n for n in nodes if not n.get("conditional")]
    if len(active) != len(nodes):
        ids = {n["id"] for n in active}
        edges = [e for e in internal if e["from"] in ids and e["to"] in ids]
        result["activeAtlas"] = render_atlas(active, edges, stage["label"], prefix, color) if active else ""
    return result


def view_data(graphs, changes):
    layered = isinstance(changes, dict)
    sides = {}
    for side, graph in graphs.items():
        sides[side] = {
            "nodes": {n["id"]: {"label": n["label"], "evidence": n["evidence"],
                                "logic": n.get("logic", n["function"])} for n in graph["nodes"]},
            "title": graph["model"]["title"],
        }
        if layered:
            sides[side].update(graph["model"])
            sides[side]["edges"] = graph["edges"]
            for n in graph["nodes"]:
                entry = sides[side]["nodes"][n["id"]]
                entry["stage"] = n["stage"]
                entry["conditional"] = n.get("conditional", False)
            sides[side]["stages"] = {stage["id"]: stage_view(graph, stage, side + "-" + stage["id"] + "-")
                                     for stage in graph["stages"]}
        else:
            badges = {node: STATUS[c["status"]] for c in changes for node in c[side]["nodes"]}
            sides[side]["svg"] = render_scene(graph, side + "-", badges, compare=True)
    if layered:
        return {"sides": sides, **changes}
    return {"sides": sides, "changes": changes, "statuses": STATUS}


def comparison_page(view=None):
    folder = Path(__file__).parent
    shell = folder.joinpath("shell.html").read_text(encoding="utf-8")
    styles = shell.split("<style>", 1)[1].split("</style>", 1)[0]
    page = folder.joinpath("compare.html").read_text(encoding="utf-8").replace("/* SHARED_STYLES */", styles)
    for script in ("metric_chart", "metric_report"):
        page = page.replace(f"/* {script.upper()} */", (folder / f"{script}.js").read_text(encoding="utf-8"))
    data = json.dumps(view, ensure_ascii=False).replace("<", "\\u003c")
    return page.replace("/* INITIAL_COMPARISON */ null", data)
