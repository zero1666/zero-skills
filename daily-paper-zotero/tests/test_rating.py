"""Offline rule and integration tests. Ratings below belong to synthetic fixtures only."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import daily
from legacy_fixtures import legacy_prepare
import rating
from rating_fixtures import screening, evaluation
from test_daily import NOW, config, feed


def body_row(**changes):
    r = {"reading_status": "brief_ready", "identity_status": "matched", "text_source": "synthetic fixture",
         "source_locations": ["Methods", "Results"]}
    r.update(changes)
    return r


class ScreeningRuleTests(unittest.TestCase):
    def test_high_relevance_high_value_p1(self):
        self.assertEqual(rating.validate_screening(screening())["priority"], "P1")

    def test_transferable_without_novel_method_can_be_p1(self):
        self.assertEqual(rating.validate_screening(screening(contribution="low", transferability="high"))["priority"], "P1")

    def test_medium_relevance_p2_even_high_value(self):
        self.assertEqual(rating.validate_screening(screening(relevance="medium"))["priority"], "P2")

    def test_both_medium_p2(self):
        self.assertEqual(rating.validate_screening(screening(contribution="medium", transferability="medium"))["priority"], "P2")

    def test_low_relevance_p3(self):
        self.assertEqual(rating.validate_screening(screening(relevance="low"))["priority"], "P3")

    def test_low_uses_p3(self):
        self.assertEqual(rating.validate_screening(screening(contribution="low", transferability="low"))["priority"], "P3")

    def test_unknown_relevance_not_low(self):
        self.assertEqual(rating.validate_screening(screening(relevance="unknown"))["priority"], "U")

    def test_unknown_uses_not_low(self):
        self.assertEqual(rating.validate_screening(screening(contribution="unknown", transferability="unknown"))["priority"], "U")

    def test_title_only_rejected(self):
        with self.assertRaises(ValueError): rating.validate_screening(screening(basis="title"))

    def test_missing_location_rejected(self):
        with self.assertRaises(ValueError): rating.validate_screening(screening(source_locations=[]))

    def test_arbitrary_priority_rejected(self):
        with self.assertRaises(ValueError): rating.validate_screening(screening(relevance="medium", priority="P1"))

    def test_prestige_and_numeric_fields_not_accepted(self):
        for key in ("impact_factor", "institution", "source_bonus", "score", "citations"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                rating.validate_screening(screening(**{key: 99}))

    def test_invalid_level_rejected(self):
        with self.assertRaises(ValueError): rating.validate_screening(screening(relevance=True))


class FinalGradeTests(unittest.TestCase):
    def grade(self, value, row=None):
        return rating.validate_evaluation(value, row or body_row())["grade"]

    def test_a_requires_key_sections_and_support(self):
        self.assertEqual(self.grade(evaluation()), "A")

    def test_limited_support_b(self):
        self.assertEqual(self.grade(evaluation(support="limited")), "B")

    def test_medium_relevance_b(self):
        self.assertEqual(self.grade(evaluation(relevance="medium")), "B")

    def test_medium_value_and_transfer_b(self):
        self.assertEqual(self.grade(evaluation(contribution="medium", transferability="medium")), "B")

    def test_low_relevance_c_not_quality_failure(self):
        self.assertEqual(self.grade(evaluation(relevance="low")), "C")

    def test_actual_evidence_weakness_c(self):
        self.assertEqual(self.grade(evaluation(support="weak")), "C")

    def test_missing_support_u_not_c(self):
        self.assertEqual(self.grade(evaluation(support="unknown")), "U")

    def test_abstract_only_u(self):
        self.assertEqual(self.grade(evaluation("abstract_only"), {"reading_status": "abstract_only"}), "U")

    def test_unavailable_u_even_download_saved(self):
        self.assertEqual(self.grade(evaluation("unavailable"), {"reading_status": "failed", "pdf_status": "file_confirmed"}), "U")

    def test_partial_text_maximum_b(self):
        self.assertEqual(self.grade(evaluation("partial_text"), body_row(reading_status="brief_partial")), "B")

    def test_partial_text_unknown_support_u(self):
        self.assertEqual(self.grade(evaluation("partial_text", support="unknown"), body_row(reading_status="brief_partial")), "U")

    def test_partial_text_c_for_observed_problem(self):
        self.assertEqual(self.grade(evaluation("partial_text", support="weak"), body_row(reading_status="brief_partial")), "C")

    def test_partial_cannot_claim_adequate(self):
        with self.assertRaises(ValueError): self.grade(evaluation("partial_text", support="adequate"), body_row(reading_status="brief_partial"))

    def test_cannot_call_partial_reading_key_sections(self):
        with self.assertRaises(ValueError): self.grade(evaluation(), body_row(reading_status="brief_partial"))

    def test_abstract_cannot_have_final_support(self):
        with self.assertRaises(ValueError): self.grade(evaluation("abstract_only", support="adequate"), {"reading_status": "abstract_only"})

    def test_cannot_forge_a_on_abstract(self):
        with self.assertRaises(ValueError): self.grade(evaluation("abstract_only", grade="A"), {"reading_status": "abstract_only"})

    def test_different_sources_or_venues_do_not_change_grade(self):
        for source in ("arxiv", "crossref", "europepmc"):
            self.assertEqual(self.grade(evaluation(), body_row(sources=[source], journal="irrelevant venue", citations=99999)), "A")

    def test_readable_text_file_pending_not_automatic_downgrade(self):
        self.assertEqual(self.grade(evaluation(), body_row(pdf_status="unconfirmed")), "A")

    def test_theory_no_experiment_penalty(self):
        row=body_row(source_locations=["Assumptions", "Main theorem"])
        self.assertEqual(self.grade(evaluation(paper_type="theory", source_locations=row["source_locations"]), row), "A")

    def test_resource_no_novel_architecture_penalty(self):
        self.assertEqual(self.grade(evaluation(paper_type="resource", contribution="medium", transferability="high")), "A")

    def test_review_can_use_same_scope_rules(self):
        self.assertEqual(self.grade(evaluation(paper_type="review")), "A")

    def test_locations_must_already_be_observed(self):
        with self.assertRaises(ValueError): self.grade(evaluation(source_locations=["Methods", "Invented Table 9"]))

    def test_mismatch_blocks_body_grade(self):
        with self.assertRaises(ValueError): self.grade(evaluation(), body_row(identity_status="mismatch"))

    def test_key_sections_needs_two_distinct_locations(self):
        for locations in (["Methods"], ["Methods", "Methods"]):
            with self.subTest(locations=locations), self.assertRaises(ValueError): self.grade(evaluation(source_locations=locations))

    def test_no_real_caveat_rejected(self):
        with self.assertRaises(ValueError): self.grade(evaluation(caveat=" "))

    def test_unavailable_cannot_hold_fake_reading_locations(self):
        with self.assertRaises(ValueError): self.grade(evaluation("unavailable", source_locations=["Invented"]), {"reading_status":"failed"})


class RatingIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.c = config(self.tmp.name)
        self.run = Path(legacy_prepare(self.c, now=NOW, raw_feed=feed())["run_dir"])
        # These tests exercise recovery of genuine v1.2-shaped active manifests,
        # NOT the new v1.3 selection workflow (covered in test_today.py).
        manifest = daily.read_json(self.run / "run.json")
        manifest.pop("selection_policy_version", None)
        manifest["rating_policy_version"] = rating.POLICY_VERSION
        daily.atomic_json(self.run / "run.json", manifest)

    def reserve(self, aid="2610.00001v1", **changes):
        return daily.record(self.run, {"arxiv_id":aid, "selection_reason":"Synthetic fixture only", "screening":screening(), **changes})

    def pending(self, **changes):
        return self.reserve(stage="pending", note="No real operation performed", reading_status="failed",
                            reading_evaluation=evaluation("unavailable"), **changes)

    def complete(self, **changes):
        return self.reserve(stage="done", metadata_status="saved", collection_status="confirmed", pdf_status="file_confirmed",
                            item_key="ABCDEFGH", attachment_key="BCDEFGHI", collection_key="CDEFGHIJ",
                            file_evidence={"file_readable":True,"pdf_header_valid":True},
                            **body_row(), reading_evaluation=evaluation(**changes))

    def test_v12_recovery_preserves_original_policy(self):
        self.assertEqual(daily.read_json(self.run/"run.json")["rating_policy_version"], rating.POLICY_VERSION)

    def test_screening_required_before_reservation(self):
        with self.assertRaises(ValueError):
            daily.record(self.run, {"arxiv_id":"2610.00001", "selection_reason":"Missing assessment"})
        self.assertEqual(daily.read_json(self.run/"results.json"), {})

    def test_p3_or_unknown_cannot_reserve(self):
        for relevance in ("low", "unknown"):
            with self.subTest(relevance=relevance), self.assertRaises(ValueError): self.reserve(screening=screening(relevance=relevance))

    def test_cannot_done_without_final_evaluation(self):
        self.reserve()
        with self.assertRaises(ValueError): self.reserve(stage="pending", note="Missing final assessment")

    def test_p1_can_be_downgraded_to_b(self):
        self.reserve()
        row=self.complete(support="limited")
        self.assertEqual(row["screening"]["priority"], "P1")
        self.assertEqual(row["reading_evaluation"]["grade"], "B")

    def test_complete_workflow_can_have_c(self):
        row=self.complete(support="weak")
        self.assertEqual(row["outcome"], "complete")
        self.assertEqual(row["reading_evaluation"]["grade"], "C")

    def test_low_grade_does_not_release_quota(self):
        self.complete(support="weak")
        self.reserve("2610.00002v1")
        with self.assertRaises(ValueError): self.reserve("2610.00003v1")

    def test_cannot_rewrite_initial_screening(self):
        self.reserve()
        with self.assertRaises(ValueError): self.reserve(screening=screening(relevance="medium"))

    def test_unknown_policy_rejected(self):
        manifest=daily.read_json(self.run/"run.json"); manifest["rating_policy_version"]="unknown-newer-version"
        daily.atomic_json(self.run/"run.json",manifest)
        with self.assertRaises(ValueError): self.reserve()

    def test_legacy_active_run_can_finish_without_fabricated_rating(self):
        manifest=daily.read_json(self.run/"run.json"); del manifest["rating_policy_version"]
        daily.atomic_json(self.run/"run.json", manifest)
        row=daily.record(self.run, {"arxiv_id":"2610.00001", "selection_reason":"Legacy fixture", "stage":"pending", "note":"Legacy: no real operations"})
        self.assertNotIn("reading_evaluation",row)
        (self.run/"report.md").write_text("Legacy offline fixture.")
        daily.finish(self.run)
        result=daily.read_json(self.run/"run.json")
        self.assertEqual(result["unrated_legacy_count"],1)

    def test_grade_counts_saved_without_changing_daily_quota(self):
        self.complete(support="limited")
        (self.run/"report.md").write_text("Synthetic B-grade report; no real paper.")
        daily.finish(self.run)
        self.assertEqual(daily.read_json(self.run/"run.json")["reading_grade_counts"], {"A":0,"B":1,"C":0,"U":0})

    def test_finish_independently_requires_assessments(self):
        row=self.pending()
        profile=Path(daily.read_json(self.run/"run.json")["profile_dir"])
        history=daily.load_history(profile); del history["papers"][row["base_id"]]["reading_evaluation"]
        daily.atomic_json(profile/"history.json", history)
        (self.run/"report.md").write_text("Incomplete fixture report.")
        with self.assertRaises(ValueError): daily.finish(self.run)

    def test_preserves_keys_on_rating_revision(self):
        row=self.complete(support="limited")
        changed=daily.record(self.run, {"arxiv_id":"2610.00001", "reading_evaluation":evaluation(support="weak")})
        self.assertEqual(changed["item_key"],row["item_key"])
        self.assertEqual(changed["reading_evaluation"]["grade"],"C")

    def test_history_keeps_rating_and_no_repeat_recommendation(self):
        self.pending(); (self.run/"report.md").write_text("Synthetic U report.")
        daily.finish(self.run)
        next_run=Path(legacy_prepare(self.c, now=NOW, raw_feed=feed())["run_dir"])
        self.assertNotIn("2610.00001", [p["base_id"] for p in daily.read_json(next_run/"candidates.json")["candidates"]])

    def test_existing_config_and_profile_unchanged(self):
        self.assertNotIn("rating_policy_version", daily.validate_config(self.c))
        self.assertEqual(daily.profile_dir(daily.validate_config(self.c)), Path(daily.read_json(self.run/"run.json")["profile_dir"]))

    def test_pending_u_is_idempotent(self):
        self.pending(); (self.run/"report.md").write_text("Synthetic U report.")
        self.assertEqual(daily.finish(self.run),daily.finish(self.run))


if __name__ == "__main__": unittest.main()
