"""Synthetic rating inputs for offline regression tests; never real paper assessments."""
from copy import deepcopy

SCREENING = {
    "basis": "abstract", "relevance": "high", "contribution": "high", "transferability": "medium",
    "rationale": "Synthetic fixture: topic match; not a real recommendation.",
    "source_locations": ["Synthetic abstract"],
}


def screening(**changes):
    return {**deepcopy(SCREENING), **changes}


def evaluation(basis="key_sections", **changes):
    e = {"basis": basis, "paper_type": "empirical", "relevance": "high", "contribution": "high",
         "transferability": "medium", "support": "adequate",
         "rationale": "Synthetic fixture only: not a real reading judgement.",
         "caveat": "No real paper, Zotero, or download was tested.", "source_locations": ["Methods", "Results"]}
    if basis == "partial_text":
        e.update(support="limited", source_locations=["Methods"])
    elif basis == "abstract_only":
        e.update(support="unknown", source_locations=["Synthetic abstract"])
    elif basis == "unavailable":
        e.update(support="unknown", relevance="unknown", contribution="unknown", transferability="unknown", source_locations=[])
    e.update(changes)
    return e


def add_rating_fixture(row):
    """Adapt existing positive state-machine fixtures to the new required contract."""
    row = dict(row)
    # Current workflow regression fixtures add an honest *synthetic* gate.
    # No fixture is ever used for a real import or real publication claim.
    row.setdefault("selection_check", {
        "basis": "abstract", "identity_verified": True, "relevance": "high",
        "publication_status": "preprint" if row.get("arxiv_id") or str(row.get("paper_id", "")).startswith("arxiv:") else "peer_reviewed_published",
        "publication_date": "2026-10-09", "update_check": "checked_no_notice_found",
        "evidence_urls": ["https://publisher.example/synthetic-only"],
        "evidence_note": "Offline synthetic fixture only; no official page or real paper was checked."
    })
    row.setdefault("screening", screening())
    reading_status = row.get("reading_status", "not_started")
    if "reading_evaluation" not in row:
        if reading_status == "brief_ready":
            locations = row.get("source_locations", [])
            row["reading_evaluation"] = evaluation(source_locations=locations)
        elif reading_status == "brief_partial":
            row["reading_evaluation"] = evaluation("partial_text", source_locations=row.get("source_locations", []))
        elif reading_status == "abstract_only":
            row["reading_evaluation"] = evaluation("abstract_only")
        elif row.get("stage") in {"pending", "done"}:
            row["reading_evaluation"] = evaluation("unavailable")
    return row
