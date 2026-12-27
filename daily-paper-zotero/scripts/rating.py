"""Small, source-neutral reading-priority rules. No scoring model or quality certification.

The host supplies content-based judgements. This module only validates their shape,
checks consistency with the recorded reading scope, and derives discrete priorities.
It cannot verify that a passage was actually read or that a judgement is correct.
"""
from __future__ import annotations

from typing import Any

POLICY_VERSION = "reading-priority-v1"
LEVELS = {"high", "medium", "low", "unknown"}
SUPPORT = {"adequate", "limited", "weak", "unknown"}
PAPER_TYPES = {"empirical", "theory", "resource", "review", "other"}
DIMENSIONS = ("relevance", "contribution", "transferability")
PRIORITY_LABELS = {"P1": "优先候选", "P2": "备选候选", "P3": "暂不选择", "U": "信息不足"}
GRADE_LABELS = {"A": "优先阅读", "B": "按需阅读", "C": "暂不优先", "U": "待评价"}


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be nonempty text")
    return value.strip()


def _locations(value: Any, *, minimum: int = 1) -> list[str]:
    if not isinstance(value, list) or len(value) < minimum:
        raise ValueError(f"source_locations must list at least {minimum} observed location(s)")
    result = [_text(x, "source location") for x in value]
    if len(set(result)) != len(result):
        raise ValueError("source_locations must not repeat the same location")
    return result


def _object(value: Any, allowed: set[str], name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be an object")
    if set(value) - allowed:
        raise ValueError(f"Unknown {name} fields: " + ", ".join(sorted(set(value) - allowed)))
    result = dict(value)
    for field in DIMENSIONS:
        if not isinstance(result.get(field), str) or result[field] not in LEVELS:
            raise ValueError(f"{name}.{field} must be high/medium/low/unknown")
    result["rationale"] = _text(result.get("rationale"), name + ".rationale")
    return result


def screening_priority(value: dict[str, Any]) -> str:
    """Only rank candidates against this user's topic, not scientific quality."""
    relevance = value["relevance"]
    uses = (value["contribution"], value["transferability"])
    if relevance == "low" or all(x == "low" for x in uses):
        return "P3"
    if relevance == "unknown":
        return "U"
    if relevance == "high" and "high" in uses:
        return "P1"
    if relevance in {"high", "medium"} and any(x in {"high", "medium"} for x in uses):
        return "P2"
    return "U"


def validate_screening(value: Any) -> dict[str, Any]:
    allowed = set(DIMENSIONS) | {"basis", "rationale", "source_locations", "priority"}
    s = _object(value, allowed, "screening")
    if s.get("basis") not in {"abstract", "key_sections"}:
        raise ValueError("Screening needs an actual abstract or key sections; title alone is insufficient")
    s["source_locations"] = _locations(s.get("source_locations"))
    priority = screening_priority(s)
    if "priority" in s and s["priority"] != priority:
        raise ValueError("screening.priority disagrees with its content dimensions")
    s["priority"] = priority
    return s


def reading_grade(value: dict[str, Any]) -> str:
    """A/B/C/U are workflow priorities, not calibrated probabilities or quality scores."""
    if value["basis"] in {"abstract_only", "unavailable"}:
        return "U"
    relevance = value["relevance"]
    uses = (value["contribution"], value["transferability"])
    # Known irrelevance or a demonstrably unsupported central claim is not missing data.
    if relevance == "low" or all(x == "low" for x in uses) or value["support"] == "weak":
        return "C"
    if (relevance == "unknown" or value["support"] == "unknown"
            or not any(x in {"high", "medium"} for x in uses)):
        return "U"
    if (value["basis"] == "key_sections" and relevance == "high"
            and "high" in uses and value["support"] == "adequate"):
        return "A"
    return "B"


def validate_evaluation(value: Any, row: dict[str, Any]) -> dict[str, Any]:
    allowed = set(DIMENSIONS) | {"support", "basis", "paper_type", "rationale",
                                "caveat", "source_locations", "grade"}
    e = _object(value, allowed, "reading_evaluation")
    if not isinstance(e.get("support"), str) or e["support"] not in SUPPORT:
        raise ValueError("support must be adequate/limited/weak/unknown")
    if not isinstance(e.get("paper_type"), str) or e["paper_type"] not in PAPER_TYPES:
        raise ValueError("paper_type must be empirical/theory/resource/review/other")
    if e.get("basis") not in {"key_sections", "partial_text", "abstract_only", "unavailable"}:
        raise ValueError("Unknown reading_evaluation.basis")
    e["caveat"] = _text(e.get("caveat"), "reading_evaluation.caveat")
    basis = e["basis"]
    e["source_locations"] = _locations(e.get("source_locations"), minimum=0 if basis == "unavailable" else 1)
    status = row.get("reading_status", "not_started")
    if basis in {"key_sections", "partial_text"}:
        expected_status = "brief_ready" if basis == "key_sections" else "brief_partial"
        if status != expected_status or row.get("identity_status") != "matched":
            raise ValueError("Body-based evaluation must match reading status and verified paper identity")
        if basis == "partial_text" and e["support"] == "adequate":
            raise ValueError("Partial text cannot claim adequate coverage of the main supporting evidence")
        if basis == "key_sections" and len(e["source_locations"]) < 2:
            raise ValueError("Key-section evaluation needs at least two observed source locations")
        observed = row.get("source_locations", [])
        if not isinstance(observed, list) or any(x not in observed for x in e["source_locations"]):
            raise ValueError("Evaluation locations must be among the actually recorded reading locations")
    elif basis == "abstract_only":
        if status != "abstract_only" or row.get("identity_status") == "mismatch":
            raise ValueError("Abstract evaluation must correspond to an abstract-only reading, not a wrong paper")
        if e["support"] != "unknown":
            raise ValueError("Abstract-only evidence cannot substantiate a final support judgement")
    else:
        if status not in {"not_started", "failed"} or e["source_locations"]:
            raise ValueError("Unavailable reading has no observed reading locations")
        if e["support"] != "unknown" or any(e[x] != "unknown" for x in DIMENSIONS):
            raise ValueError("Unavailable reading needs unknown dimensions; keep initial opinions in screening")
    grade = reading_grade(e)
    if "grade" in e and e["grade"] != grade:
        raise ValueError("reading_evaluation.grade disagrees with dimensions or actual evidence scope")
    e["grade"] = grade
    return e


def apply_ratings(row: dict[str, Any], *, required: bool) -> dict[str, Any]:
    """Return validated, normalized checkpoints. Legacy runs remain readable without ratings."""
    r = dict(row)
    if required and not r.get("screening"):
        raise ValueError("New runs require a screening assessment before any Zotero write")
    if "screening" in r:
        r["screening"] = validate_screening(r["screening"])
        if required and r["screening"]["priority"] not in {"P1", "P2"}:
            raise ValueError("Only P1/P2 candidates may reserve an import slot; do not fill a quota with P3/U")
    if "reading_evaluation" in r:
        r["reading_evaluation"] = validate_evaluation(r["reading_evaluation"], r)
    if required and (r.get("stage") in {"pending", "done"}
                     or r.get("reading_status") in {"brief_ready", "brief_partial", "abstract_only"}):
        if not r.get("reading_evaluation"):
            raise ValueError("Finalize this paper with a reading evaluation; unavailable/abstract only must be U")
    return r
