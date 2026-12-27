from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tool.comparison import load_comparison, view_data
from tool.live.compare import Comparison
from tool.live.source import Workspace
from tool.schema import SpecError


class ComparisonTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.workspaces = {}
        for side in ("left", "right"):
            repo = self.root / side
            repo.mkdir()
            (repo / "model.py").write_text(f"# {side} input\n# {side} output\n", encoding="utf-8")
            self.workspaces[side] = Workspace(repo, "model.py")
            model = {"title": side, "subtitle": "Scope", "version": "test", "config": "Source fixture"}
            nodes = [
                {"id": name, "kind": "operation", "label": name, "function": "Test operation",
                 "evidence": [{"file": "model.py", "start": line, "end": line, "note": name}]}
                for line, name in enumerate(("start", "result"), 1)
            ]
            if side == "right":
                nodes.append({**nodes[1], "id": "second"})
            self.write(self.root / f"{side}.json", {"schema": 1, "model": model, "nodes": nodes,
                       "edges": [{"from": "start", "to": "result"}]})
        self.spec = self.root / "compare.json"
        self.data = {"comparison": 1, "left": "left.json", "right": "right.json", "changes": [
            {"id": "first", "status": "unchanged", "title": "Input", "summary": "Shared input role",
             "left": {"nodes": ["start"], "edges": ["start/result/data"]},
             "right": {"nodes": ["start"], "edges": ["start/result/data"]}},
            {"id": "second", "status": "modified", "title": "Output", "summary": "Split output",
             "left": {"nodes": ["result"], "edges": []},
             "right": {"nodes": ["result", "second"], "edges": []}},
        ]}
        self.write(self.spec, self.data)

    @staticmethod
    def write(path, data):
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_correspondences(self):
        graphs, changes = load_comparison(self.spec)
        self.assertEqual(len(changes[1]["right"]["nodes"]), 2)
        self.assertIn('data-role="data"', view_data(graphs, changes)["sides"]["left"]["svg"])
        for operation, message in [
            (lambda c: c[1].update(status="added"), "match change status"),
            (lambda c: c[1].update(status="unchanged"), "equal counts"),
            (lambda c: c[1]["left"]["nodes"].append("start"), "duplicate left nodes"),
            (lambda c: c[1]["right"]["nodes"].append("ghost"), "unknown or duplicate right nodes"),
            (lambda c: c[0]["right"]["edges"].append("start/result/read"), "unknown or duplicate right edges"),
            (lambda c: c[1]["right"]["nodes"].remove("second"), "unclassified nodes"),
        ]:
            with self.subTest(message=message):
                candidate = deepcopy(self.data)
                operation(candidate["changes"])
                self.write(self.spec, candidate)
                with self.assertRaisesRegex(SpecError, message):
                    load_comparison(self.spec)

    def test_current_source_and_atomic_update(self):
        compare = Comparison(self.workspaces, self.spec)
        self.assertIn("# left output", compare.source("left", "result", 0)["lines"])
        right = self.root / "right/model.py"
        right.write_text("# inserted\n" + right.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(compare.source("right", "result", 0)["start"], 3)
        self.assertEqual(compare.state(), {"left": False, "right": True})
        self.assertFalse(compare.update()["changed"])
        before = compare.view
        self.spec.write_text("{", encoding="utf-8")
        with self.assertRaises(ValueError):
            compare.update()
        self.assertIs(compare.view, before)
        self.data["changes"][0]["summary"] = "Updated comparison"
        self.write(self.spec, self.data)
        self.assertTrue(compare.update()["changed"])
        self.assertTrue(compare.state()["right"])

    def test_aligned_stages_keep_sources_and_cross_stage_edges(self):
        for side in ("left", "right"):
            path = self.root / f"{side}.json"
            model = json.loads(path.read_text())
            model["stages"] = [{"id": stage, "label": stage, "function": stage}
                               for stage in ("input", "score")]
            for node in model["nodes"]:
                node["stage"] = "input" if node["id"] == "start" else "score"
                node["logic"] = f"{side} {node['id']} logic"
            if side == "right":
                model["edges"].append({"from": "result", "to": "second", "label": "project"})
            self.write(path, model)
        rows = [{"title": key, "summary": f"Both models {key}", "left": key, "right": key}
                for key in ("input", "score")]
        spec = {"comparison": 2, "left": "left.json", "right": "right.json", "rows": rows}
        self.write(self.spec, spec)
        compare = Comparison(self.workspaces, self.spec)
        view = compare.view
        self.assertEqual(view["rows"], rows)
        score = view["sides"]["right"]["stages"]["score"]
        self.assertIn('data-edge="result/second"', score["svg"])
        self.assertNotIn('data-node="start"', score["svg"])
        self.assertEqual(score["inbound"], [{"from": "start", "to": "result"}])
        self.assertEqual(view["sides"]["right"]["nodes"]["second"]["logic"], "right second logic")
        self.assertIn("# right output", compare.source("right", "second", 0)["lines"])
        spec["rows"] = list(reversed(rows))
        self.write(self.spec, spec)
        with self.assertRaisesRegex(SpecError, "overview order"):
            compare.update()
        self.assertIs(compare.view, view)

    def test_interaction_diagram_uses_model_edges_and_each_sides_source(self):
        for side in self.workspaces:
            path = self.root / f"{side}.json"
            graph = json.loads(path.read_text())
            graph["nodes"].append({**graph["nodes"][0], "id": "context"})
            graph["edges"].append({"from": "context", "to": "result"})
            self.write(path, graph)
        flow = {"caption": "Paths meet at output", "rows": [["start", "context"], ["result"]],
                "labels": {"start": "Input", "context": "Context", "result": "Output"}, "meet": "result"}
        interaction = {"title": "How do inputs meet?", "streams": ["Input", "Context"],
                       "meetLabel": "Merge", "left": flow, "right": deepcopy(flow)}
        spec = {"comparison": 2, "left": "left.json", "right": "right.json", "interaction": interaction,
                "rows": [{"title": "Overview", "summary": "Both models", "left": "overview", "right": "overview"}]}
        self.write(self.spec, spec)
        compare = Comparison(self.workspaces, self.spec)
        self.assertEqual(compare.view["interaction"], interaction)
        self.assertIn("# right output", compare.source("right", flow["meet"], 0)["lines"])
        for changes, message in [
            ({"meet": "second"}, "target must appear"),
            ({"meet": "start"}, "both inputs"),
            ({"rows": [["start", "second"], ["result"]]}, "unknown or repeated"),
            ({"labels": {"start": "Only input"}}, "missing"),
            ({"rows": [["result", "context"], ["start"]]}, "row order"),
        ]:
            with self.subTest(message=message):
                candidate = deepcopy(spec)
                candidate["interaction"]["left"].update(changes)
                self.write(self.spec, candidate)
                with self.assertRaisesRegex(SpecError, message):
                    load_comparison(self.spec)

    def test_assessment_references_the_correct_side(self):
        side = {"advantage": "Reusable encoding", "limitation": "Limited context"}
        assessment = {"difference": "Features meet at different depths", "left": dict(side),
                      "right": {**side, "nodes": ["second"]}}
        spec = {"comparison": 2, "left": "left.json", "right": "right.json",
                "rows": [{"title": "Overview", "summary": "Both models", "left": "overview", "right": "overview"}],
                "assessment": assessment}
        self.write(self.spec, spec)
        self.assertEqual(view_data(*load_comparison(self.spec))["assessment"], assessment)
        assessment["left"]["nodes"] = ["second"]
        self.write(self.spec, spec)
        with self.assertRaisesRegex(SpecError, "assessment.left.nodes"):
            load_comparison(self.spec)

    def test_internal_states_and_inactive_branch_survive_offline_render(self):
        from tool.schema import validate
        from xml.etree.ElementTree import fromstring

        doc = json.loads((self.root / "left.json").read_text())
        tracks = [{"label": "User", "size": 3, "reads": ["main"]}]
        node = doc["nodes"][0]
        node["anatomy"] = {"kind": "pyramid", "axis": "History", "tracks": tracks,
                           "parts": [{"label": "Input", "value": 32}, {"label": "Layer", "value": 16}]}
        doc["nodes"][1]["conditional"] = True
        graph = validate(doc)
        stage = view_data({"left": graph}, {"rows": []})["sides"]["left"]["stages"]["overview"]
        svg = fromstring(stage["activeAtlas"])
        self.assertIn("History → User", "".join(svg.itertext()))
        self.assertEqual([g.get("data-node") for g in svg.iter() if "data-node" in g.attrib], ["start"])
        self.assertIn('data-conditional="true"', stage["atlas"])
        self.assertIn('data-port-out=', stage["atlas"])
        tracks[0]["reads"] = ["unverified"]
        with self.assertRaisesRegex(SpecError, "input track"):
            validate(doc)
