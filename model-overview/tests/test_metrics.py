import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tool.metrics import load_metrics
from tool.schema import SpecError


class MetricsTest(unittest.TestCase):
    def load(self, series, **labels):
        points = [{"day": "2026-11-10", "observed": "2026-11-18 00:31", "auc": 0.75}]
        run = {"name": "training run", "session": "run-1", "source": "log", "note": "training",
               "series": [{"scene": "minister", "points": points, **item} for item in series],
               **labels}
        with TemporaryDirectory() as directory:
            path = Path(directory) / "metrics.json"
            path.write_text(json.dumps({"title": "AUC", "runs": [run]}), encoding="utf-8")
            return load_metrics(path.with_name("comparison.json"), path.name)["runs"][0]

    def test_shared_target_preserves_original_tags_and_unannotated_series(self):
        run = self.load([{"task": "completion"},
                         {"task": "pre_completion", "target": "completion", "head": "rough"}])
        self.assertNotIn("label", run)
        self.assertEqual([item["task"] for item in run["series"]], ["completion", "pre_completion"])

    def test_raw_task_fallback_can_conflict_with_explicit_target(self):
        with self.assertRaisesRegex(SpecError, "duplicate scene, target and head"):
            self.load([{"task": "completion", "head": "fine"},
                       {"task": "completion_alias", "target": "completion", "head": "fine"}])

    def test_empty_optional_labels_are_rejected(self):
        with self.assertRaisesRegex(SpecError, "run.label"):
            self.load([{"task": "completion"}], label=" ")
        for field in ("target", "head"):
            with self.subTest(field=field), self.assertRaisesRegex(SpecError, field):
                self.load([{"task": "completion", field: ""}])
