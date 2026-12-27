"""Read measured AUC/GAUC series referenced by a reviewed comparison."""
from datetime import date
import json
from pathlib import Path

from .schema import check, fields, sequence, string, unique_object


def load_metrics(spec_path, filename):
    string(filename, "metrics", 120)
    folder = spec_path.parent.resolve()
    path = (folder / filename).resolve()
    check(Path(filename).name == filename and not filename.startswith(".")
          and filename.endswith(".json") and path.parent == folder, "metrics",
          "expected a JSON file in the comparison directory")
    with path.open("rb") as stream:
        raw = stream.read(1_000_001)
    check(len(raw) <= 1_000_000, "metrics", "file exceeds 1 MB")
    data = json.loads(raw, object_pairs_hook=unique_object)
    fields(data, "metrics", ("title", "runs"))
    string(data["title"], "metrics.title", 120)
    sequence(data["runs"], "metrics.runs", 1, 20)
    for run in data["runs"]:
        fields(run, "run", ("name", "session", "source", "note", "series"), ("label",))
        for key in ("name", "session", "source", "note"):
            string(run[key], "run." + key, 800)
        if "label" in run:
            string(run["label"], "run.label", 100)
        sequence(run["series"], "run.series", 1, 512)
        seen_tasks = set()
        seen_curves = set()
        for series in run["series"]:
            fields(series, "series", ("scene", "task", "points"), ("target", "head"))
            for key in ("scene", "task"):
                string(series[key], "series." + key, 100)
            for key in ("target", "head"):
                if key in series:
                    string(series[key], "series." + key, 100)
            pair = series["scene"], series["task"]
            check(pair not in seen_tasks, "series", "duplicate scene and task")
            seen_tasks.add(pair)
            curve = series["scene"], series.get("target", series["task"]), series.get("head")
            check(curve not in seen_curves, "series", "duplicate scene, target and head")
            seen_curves.add(curve)
            validate_points(series["points"])
    return data


def validate_points(points):
    sequence(points, "points", 1, 2000)
    previous = None
    for point in points:
        fields(point, "point", ("day", "observed"), ("auc", "gauc", "auc_n", "gauc_n"))
        string(point["day"], "point.day", 10)
        day = date.fromisoformat(point["day"])
        check(previous is None or previous < day, "point.day", "days must increase")
        previous = day
        string(point["observed"], "point.observed", 100)
        check("auc" in point or "gauc" in point, "point", "expected a measured metric")
        for name in ("auc", "gauc"):
            if name in point:
                value = point[name]
                check(type(value) in (int, float) and 0 <= value <= 1, name, "expected [0,1]")
            if name + "_n" in point:
                count = point[name + "_n"]
                check(name in point and type(count) is int and count >= 0, name, "invalid sample count")
