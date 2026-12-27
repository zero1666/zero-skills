"""Serve a reviewed overview, with read-only access to its source evidence."""
from difflib import SequenceMatcher
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import subprocess
from threading import Lock
from urllib.parse import parse_qs, urlsplit

from ..render import render_scene
from ..schema import SpecError, unique_object, validate
from .source import Workspace, decode


class Overview:
    def __init__(self, workspace, spec):
        self.workspace = workspace
        self.spec = spec.resolve()
        self.lock = Lock()
        self.raw = None
        self.update()

    def update(self):
        with self.lock:
            with self.spec.open("rb") as stream:
                raw = stream.read(1_000_001)
            if len(raw) > 1_000_000:
                raise SpecError("总览描述超过 1 MB")
            if raw == self.raw:
                return {**self.view, "changed": False}
            graph = overview_graph(json.loads(raw, object_pairs_hook=unique_object))
            if self.raw is not None and graph == self.graph:
                self.raw = raw
                return {**self.view, "changed": False}
            sources = SourceEvidence(self.workspace, graph, from_commit=self.raw is None)
            view = {"title": graph["model"]["title"], "svg": render_scene(graph, "live-")}
            self.raw, self.graph, self.view, self.sources = raw, graph, view, sources
            return {**view, "changed": True}

    def state(self):
        return self.sources.state()

    def source(self, node, index):
        return self.sources.source(node, index)


def overview_graph(doc):
    if isinstance(doc, dict) and isinstance(doc.get("nodes"), list):
        doc = {**doc, "nodes": [{k: v for k, v in node.items() if k != "detail"}
                                if isinstance(node, dict) else node for node in doc["nodes"]]}
    return validate(doc, allow_detail=False)


class SourceEvidence:
    def __init__(self, workspace, graph, *, from_commit):
        self.workspace = workspace
        self.logic = {node["id"]: node.get("logic", node["function"]) for node in graph["nodes"]}
        evidence = {node["id"]: node["evidence"] for node in graph["nodes"]}
        files = {item["file"] for items in evidence.values() for item in items}
        files.add(workspace.model)
        baseline = {file: workspace.read(file) for file in sorted(files)}
        version = graph["model"]["version"]
        if from_commit and re.fullmatch(r"[0-9a-f]{7,40}", version):
            for file in baseline:
                result = subprocess.run(["git", "-C", str(workspace.root), "show",
                                         f"{version}:{file}"], capture_output=True, timeout=5)
                if result.returncode == 0:
                    baseline[file] = result.stdout
        for items in evidence.values():
            for item in items:
                if item["end"] > len(decode(baseline[item["file"]]).splitlines()):
                    raise SpecError(f"源码范围超出文件：{item['file']}:{item['end']}")
        self.evidence, self.baseline = evidence, baseline

    def state(self):
        for file, original in self.baseline.items():
            try:
                if self.workspace.read(file) == original:
                    continue
            except (OSError, ValueError):
                pass
            return {"stale": True}
        return {"stale": False}

    def source(self, node, index):
        items = self.evidence.get(node, [])
        if not 0 <= index < len(items):
            raise ValueError("找不到节点对应的源码")
        item = items[index]
        before = self.baseline[item["file"]]
        after = self.workspace.read(item["file"])
        old, current = decode(before).splitlines(), decode(after).splitlines()
        start, end = item["start"] - 1, item["end"]
        if before != after:
            ranges = []
            for tag, a, b, c, d in SequenceMatcher(None, old, current).get_opcodes():
                left, right = max(a, start), min(b, end)
                if tag == "insert" and start < a < end:
                    ranges.append((c, d))
                elif left < right and tag == "equal":
                    ranges.append((c + left - a, c + right - a))
                elif left < right and tag == "replace":
                    ranges.append((c, d))
            if not ranges:
                raise ValueError("当前源码中的原定位已删除，请更新总览描述")
            start, end = ranges[0][0], ranges[-1][1]
        first, last = max(0, start - 4), min(len(current), end + 4)
        return {"file": item["file"], "start": start + 1, "end": end,
                "first": first + 1, "lines": current[first:last], "logic": self.logic[node],
                "notes": [entry["note"] for entry in items]}


class Handler(BaseHTTPRequestHandler):
    def __init__(self, overview, *args, **kwargs):
        self.overview = overview
        super().__init__(*args, **kwargs)

    def send_data(self, data, status=200, html=False):
        body = (data if html else json.dumps(data, ensure_ascii=False)).encode()
        self.send_response(status)
        self.send_header("Content-Type", ("text/html" if html else "application/json") + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def same_origin(self, post):
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        allowed_hosts = getattr(self.server, "allowed_hosts", {"127.0.0.1", "localhost"})
        if host.split(":")[0].lower() not in allowed_hosts or (post and origin and origin != "http://" + host):
            self.send_data({"error": "请求来源与服务地址不匹配"}, 403)
            return False
        return True

    def dispatch(self, post=False):
        if not self.same_origin(post):
            return
        url = urlsplit(self.path)
        try:
            if url.path == "/" and not post:
                html = Path(__file__).with_name("overview.html").read_text(encoding="utf-8")
                shell = Path(__file__).parents[1].joinpath("shell.html").read_text(encoding="utf-8")
                css = shell.split("<style>", 1)[1].split("</style>", 1)[0]
                self.send_data(html.replace("/* SHARED_STYLES */", css), html=True)
            elif url.path == "/api/view" and not post:
                self.send_data(self.overview.view)
            elif url.path == "/api/state" and not post:
                self.send_data(self.overview.state())
            elif url.path == "/api/source" and not post:
                query = parse_qs(url.query)
                self.send_data(self.overview.source(query.get("node", [""])[0],
                                                    int(query.get("evidence", ["0"])[0])))
            elif url.path == "/api/update" and post:
                self.send_data(self.overview.update())
            else:
                self.send_data({"error": "未找到"}, 404)
        except (ValueError, OSError, RecursionError, subprocess.TimeoutExpired) as err:
            self.send_data({"error": str(err)}, 422)

    def do_GET(self):
        self.dispatch()

    def do_POST(self):
        self.dispatch(True)

    def log_message(self, format, *args):
        if args[1] != "200":
            super().log_message(format, *args)


def serve(repo, model, spec, port):
    overview = Overview(Workspace(repo, model), spec)
    with ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, overview)) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
