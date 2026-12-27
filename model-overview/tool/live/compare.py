"""Serve two reviewed graphs and their explicitly classified differences."""
from functools import partial
from http.server import ThreadingHTTPServer
import subprocess
from threading import Lock
from urllib.parse import parse_qs, urlsplit

from ..comparison import SIDES, comparison_page, load_comparison, view_data
from .overview import Handler as OverviewHandler, SourceEvidence
from .source import Workspace


class Comparison:
    def __init__(self, workspaces, spec):
        self.workspaces, self.spec = workspaces, spec
        self.lock = Lock()
        self.graphs, self.changes, self.sources = {}, [], {}
        self.update()

    def update(self):
        with self.lock:
            graphs, changes = load_comparison(self.spec)
            if graphs == self.graphs and changes == self.changes:
                return {**self.view, "changed": False}
            sources = {}
            for side in SIDES:
                if graphs[side] == self.graphs.get(side):
                    sources[side] = self.sources[side]
                else:
                    sources[side] = SourceEvidence(self.workspaces[side], graphs[side],
                                                   from_commit=side not in self.sources)
            view = view_data(graphs, changes)
            self.graphs, self.changes, self.sources, self.view = graphs, changes, sources, view
            return {**view, "changed": True}

    def state(self):
        with self.lock:
            sources = self.sources
        return {side: source.state()["stale"] for side, source in sources.items()}

    def source(self, side, node, evidence):
        if side not in SIDES:
            raise ValueError("选择左侧或右侧模型")
        with self.lock:
            sources = self.sources[side]
        return sources.source(node, evidence)


class Handler(OverviewHandler):
    def dispatch(self, post=False):
        if not self.same_origin(post):
            return
        url = urlsplit(self.path)
        comparison = self.overview
        try:
            if url.path == "/" and not post:
                self.send_data(comparison_page(), html=True)
            elif url.path == "/api/view" and not post:
                self.send_data(comparison.view)
            elif url.path == "/api/state" and not post:
                self.send_data(comparison.state())
            elif url.path == "/api/source" and not post:
                query = parse_qs(url.query)
                self.send_data(comparison.source(query.get("side", [""])[0], query.get("node", [""])[0],
                                                 int(query.get("evidence", ["0"])[0])))
            elif url.path == "/api/update" and post:
                self.send_data(comparison.update())
            else:
                self.send_data({"error": "未找到"}, 404)
        except (ValueError, OSError, RecursionError, subprocess.TimeoutExpired) as err:
            self.send_data({"error": str(err)}, 422)


def serve(spec, left_repo, left_model, right_repo, right_model, port, *, bind="127.0.0.1", allowed_host=None):
    comparison = Comparison({"left": Workspace(left_repo, left_model), "right": Workspace(right_repo, right_model)}, spec)
    with ThreadingHTTPServer((bind, port), partial(Handler, comparison)) as server:
        if allowed_host:
            server.allowed_hosts = {allowed_host.lower()}
        print(f"http://{allowed_host or bind}:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
