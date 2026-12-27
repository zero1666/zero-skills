"""Validation for the version 1 overview description."""
from collections import deque
import re


class SpecError(ValueError):
    pass


KINDS = {"tensor", "operation", "layer", "fusion", "aggregate", "branch", "experts", "output"}
ROLES = {"data", "condition", "read"}
ANATOMY_KINDS = {"slots", "pyramid", "sequence", "fusion", "experts", "parallel"}
MAX_NODES = 64
MAX_EDGES = 96
KEY = re.compile(r"[a-z][a-z0-9_-]{0,39}\Z")


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise SpecError(f"duplicate JSON key {key!r}")
        obj[key] = value
    return obj


def check(condition, where, message):
    if not condition:
        raise SpecError(f"{where}: {message}")


def fields(value, where, required, optional=()):
    check(isinstance(value, dict), where, "expected object")
    missing = set(required) - value.keys()
    extra = value.keys() - set(required) - set(optional)
    check(not missing, where, f"missing {', '.join(sorted(missing))}")
    check(not extra, where, f"unsupported fields: {', '.join(sorted(extra))}")


def string(value, where, limit):
    check(isinstance(value, str) and 0 < len(value.strip()) <= limit and len(value) <= limit
          and not any(ord(c) < 32 or 127 <= ord(c) < 160 for c in value), where,
          f"expected nonempty single-line text of at most {limit} characters")


def ident(value, where):
    check(isinstance(value, str) and KEY.fullmatch(value), where, "invalid identifier")


def sequence(value, where, lo, hi):
    check(isinstance(value, list) and lo <= len(value) <= hi, where, f"expected {lo}–{hi} entries")


def indexed(items, where):
    result = {}
    for i, item in enumerate(items):
        key = item["id"]
        ident(key, f"{where}[{i}].id")
        check(key not in result, where, f"duplicate ID {key}")
        result[key] = item
    return result


def evidence(items, where):
    sequence(items, where, 1, 8)
    for i, item in enumerate(items):
        p = f"{where}[{i}]"
        fields(item, p, ("file", "start", "end", "note"))
        string(item["file"], p + ".file", 250)
        path = item["file"]
        check(not path.startswith("/") and ".." not in path.split("/") and path.endswith(".py"),
              p + ".file", "expected a repository-relative Python source path")
        check(type(item["start"]) is int and type(item["end"]) is int and
              0 < item["start"] <= item["end"], p, "expected 1-based source range")
        string(item["note"], p + ".note", 240)


def validate_anatomy(value, where):
    fields(value, where, ("kind", "parts"), ("note", "axis", "tracks"))
    ident(value["kind"], where + ".kind")
    check(value["kind"] in ANATOMY_KINDS, where + ".kind", "unknown anatomy kind")
    sequence(value["parts"], where + ".parts", 1, 16)
    for i, part in enumerate(value["parts"]):
        path = f"{where}.parts[{i}]"
        fields(part, path, ("label",), ("value",))
        string(part["label"], path + ".label", 36)
        if "value" in part:
            check(type(part["value"]) is int and 1 <= part["value"] <= 1000000,
                  path + ".value", "expected positive integer ≤ 1000000")
    if "note" in value:
        string(value["note"], where + ".note", 100)
    if "tracks" in value or "axis" in value:
        check(value["kind"] == "pyramid" and "axis" in value and "tracks" in value, where,
              "layer tracks require a pyramid, an axis and tracks")
        string(value["axis"], where + ".axis", 16)
        sequence(value["tracks"], where + ".tracks", 1, 3)
        names = {"main"}
        for track in value["tracks"]:
            fields(track, where + ".tracks", ("label", "size", "reads"))
            string(track["label"], where + ".tracks.label", 16)
            check(track["label"] not in names, where, "duplicate layer track")
            names.add(track["label"])
            check(type(track["size"]) is int and 1 <= track["size"] <= 1000000, where, "invalid track size")
        for track in value["tracks"]:
            sequence(track["reads"], where + ".tracks.reads", 0, len(names)-1)
            for source in track["reads"]:
                check(isinstance(source, str) and source in names and source != track["label"], where,
                      "unknown or self-referencing input track")
            check(len(set(track["reads"])) == len(track["reads"]), where, "duplicate track input")


def validate(doc, *, allow_detail=True):
    fields(doc, "spec", ("schema", "model", "nodes", "edges"), ("lanes", "stages"))
    doc = dict(doc)
    doc.setdefault("lanes", [{"id": "main", "label": "主通路"}])
    doc.setdefault("stages", [{"id": "overview", "label": "模型总览", "function": "按数据依赖展开"}])
    check(type(doc["schema"]) is int and doc["schema"] == 1, "schema", "expected version 1")
    model = doc["model"]
    fields(model, "model", ("title", "subtitle", "version", "config"))
    for key, limit in (("title", 42), ("subtitle", 60), ("version", 48), ("config", 88)):
        string(model[key], f"model.{key}", limit)
    sequence(doc["lanes"], "lanes", 1, 5)
    sequence(doc["stages"], "stages", 1, 9)
    for i, lane in enumerate(doc["lanes"]):
        fields(lane, f"lanes[{i}]", ("id", "label"))
        string(lane["label"], f"lanes[{i}].label", 26)
    lanes = indexed(doc["lanes"], "lanes")
    for i, stage in enumerate(doc["stages"]):
        p = f"stages[{i}]"
        fields(stage, p, ("id", "label", "function"), ("note",))
        string(stage["label"], p + ".label", 32)
        string(stage["function"], p + ".function", 92)
        if "note" in stage:
            string(stage["note"], p + ".note", 175)
    stages = indexed(doc["stages"], "stages")
    stage_order = {key: i for i, key in enumerate(stages)}
    sequence(doc["nodes"], "nodes", 1, MAX_NODES)
    normalized_nodes = []
    for i, node in enumerate(doc["nodes"]):
        p = f"nodes[{i}]"
        fields(node, p, ("id", "kind", "label", "function", "evidence"),
               ("shape", "tokens", "count", "group", "stage", "lane", "logic", "anatomy", "conditional")
               + (("detail",) if allow_detail else ()))
        node = dict(node)
        node.setdefault("stage", next(iter(stages)))
        node.setdefault("lane", next(iter(lanes)))
        normalized_nodes.append(node)
        string(node["label"], p + ".label", 48)
        string(node["function"], p + ".function", 108)
        if "logic" in node:
            string(node["logic"], p + ".logic", 1000)
        if "anatomy" in node:
            validate_anatomy(node["anatomy"], p + ".anatomy")
        if "conditional" in node:
            check(type(node["conditional"]) is bool, p + ".conditional", "expected boolean")
        for name, options in (("stage", stages), ("lane", lanes), ("kind", KINDS)):
            ident(node[name], p + "." + name)
            check(node[name] in options, p + "." + name, "unknown value")
        for name in ("tokens", "count"):
            if name in node:
                check(type(node[name]) is int and 1 <= node[name] <= 1000000, p + "." + name,
                      "expected positive integer ≤ 1000000")
        if "shape" in node:
            sequence(node["shape"], p + ".shape", 1, 4)
            for dim in node["shape"]:
                check((type(dim) is int and 0 < dim <= 1000000) or
                      (isinstance(dim, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", dim)
                       and len(dim) <= 12), p + ".shape", "invalid dimension")
        if node["kind"] == "tensor":
            check("shape" in node, p, "tensor requires shape")
        if "group" in node:
            string(node["group"], p + ".group", 30)
        evidence(node["evidence"], p + ".evidence")
    doc["nodes"] = normalized_nodes
    nodes = indexed(normalized_nodes, "nodes")
    check(sum("detail" in n for n in normalized_nodes) <= 8, "nodes", "at most 8 detail graphs")
    for node in normalized_nodes:
        if "detail" in node:
            node["detail"] = validate_detail(node, model["version"])
    check(set(stages) == {n["stage"] for n in nodes.values()}, "stages", "every stage needs a node")
    sequence(doc["edges"], "edges", 0, MAX_EDGES)
    incoming = dict.fromkeys(nodes, 0)
    outgoing = {key: [] for key in nodes}
    used = set()
    for i, edge in enumerate(doc["edges"]):
        p = f"edges[{i}]"
        fields(edge, p, ("from", "to"), ("role", "label"))
        a, b = edge["from"], edge["to"]
        for name, key in (("from", a), ("to", b)):
            ident(key, p + "." + name)
            check(key in nodes, p + "." + name, f"unknown node {key}")
        role = edge.get("role", "data")
        ident(role, p + ".role")
        check(role in ROLES, p + ".role", "expected data, read or condition")
        check(a != b, p, "graph must be a DAG (self-edge)")
        check((a, b, role) not in used, p, "duplicate connection")
        if "label" in edge:
            string(edge["label"], p + ".label", 45)
        used.add((a, b, role))
        incoming[b] += 1
        outgoing[a].append(b)
    queue = deque(key for key, degree in incoming.items() if degree == 0)
    visited = 0
    while queue:
        a = queue.popleft()
        visited += 1
        for b in outgoing[a]:
            incoming[b] -= 1
            if incoming[b] == 0:
                queue.append(b)
    check(visited == len(nodes), "edges", "graph must be a DAG (cycle detected)")
    for edge in doc["edges"]:
        a, b = edge["from"], edge["to"]
        check(stage_order[nodes[a]["stage"]] <= stage_order[nodes[b]["stage"]], "edges",
              f"{a} → {b} goes backward across stages")
    return doc


def validate_detail(node, version):
    where = f'nodes.{node["id"]}.detail'
    raw = node["detail"]
    fields(raw, where, ("title", "subtitle", "config", "nodes", "edges", "boundary"), ("lanes", "stages"))
    boundary = raw["boundary"]
    fields(boundary, where + ".boundary", ("inputs", "outputs"), ("primary_output",))
    graph = {k: raw[k] for k in ("nodes", "edges", "stages", "lanes") if k in raw}
    model = {k: raw[k] for k in ("title", "subtitle", "config")}
    try:
        normalized = validate({"schema": 1, "model": {**model, "version": version}, **graph}, allow_detail=False)
    except SpecError as err:
        raise SpecError(f"{where}: {err}") from err
    nodes = {n["id"]: n for n in normalized["nodes"]}
    for name, port, other in (("inputs", "to", "from"), ("outputs", "from", "to")):
        path = f"{where}.boundary.{name}"
        ids = boundary[name]
        sequence(ids, path, 1, 12)
        for key in ids:
            ident(key, path)
            check(key in nodes, path, f"unknown node {key}")
            check("shape" in nodes[key], path, f"{key} requires shape")
        check(len(ids) == len(set(ids)), path, "duplicate boundary node")
        termini = nodes.keys() - {e[port] for e in normalized["edges"]}
        check(set(ids) == termini, path, "must enumerate every graph input/output terminal")
        linked = {e[other] for e in normalized["edges"]}
        check(set(ids) <= linked, path, "isolated boundary node")
    if "primary_output" in boundary:
        primary = boundary["primary_output"]
        ident(primary, where + ".boundary.primary_output")
        check(primary in boundary["outputs"], where, "primary_output must be an output terminal")
        shape = node.get("shape")
        if shape:
            child = nodes[primary]["shape"]
            check(child[-len(shape):] == shape, where, "primary output shape must match parent shape suffix")
    return {**model, **{k: normalized[k] for k in ("nodes", "edges", "stages", "lanes")}, "boundary": boundary}
