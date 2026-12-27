"""Recent local-calendar-day policy tests; synthetic and offline."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import today_policy as policy


NOW = datetime(2026, 10, 9, 10, tzinfo=timezone.utc)  # 18:00 Shanghai


def checked(day):
    return {
        "selection_reason": "Synthetic method utility",
        "selection_check": {
            "basis": "abstract", "identity_verified": True, "relevance": "high",
            "publication_status": "peer_reviewed_published", "publication_date": day,
            "update_check": "checked_no_notice_found",
            "evidence_urls": ["https://publisher.example/offline-fixture"],
            "evidence_note": "Synthetic fixture only.",
        },
    }


class WindowTests(unittest.TestCase):
    def test_default_timezone_is_shanghai_with_fixed_offset_fallback(self):
        self.assertEqual(policy.DEFAULT_TIMEZONE, "Asia/Shanghai")
        with patch.object(policy, "ZoneInfo", side_effect=ZoneInfoNotFoundError):
            self.assertEqual(policy.resolve_timezone("Asia/Shanghai").utcoffset(None), timedelta(hours=8))
            self.assertEqual(policy.resolve_timezone("Asia/Tokyo").utcoffset(None), timedelta(hours=9))

    def test_three_day_window_starts_at_local_midnight_and_ends_now(self):
        start, end = policy.window_bounds(NOW, "Asia/Shanghai")
        self.assertEqual(start.isoformat(), "2026-10-06T16:00:00+00:00")
        self.assertEqual(end, NOW)
        self.assertEqual(policy.window_bounds(NOW, "Asia/Shanghai", 1), policy.day_bounds(NOW, "Asia/Shanghai"))

    def test_window_rejects_invalid_days_and_naive_now(self):
        for days in (0, -1, 1.5, True):
            with self.subTest(days=days), self.assertRaises(ValueError):
                policy.window_bounds(NOW, "Asia/Shanghai", days)
        with self.assertRaises(ValueError):
            policy.window_bounds(datetime(2026, 10, 9), "Asia/Shanghai")

    def test_timestamp_boundaries_and_future(self):
        for published, eligible in (
            ("2026-10-06T15:59:59Z", False),
            ("2026-10-06T16:00:00Z", True),
            ("2026-10-09T10:00:00Z", True),
            ("2026-10-09T10:00:01Z", False),
            ("2026-10-09T09:00:00", False),
        ):
            with self.subTest(published=published):
                self.assertEqual(policy.dated_in_window({"date_precision": "second", "published": published}, NOW, "Asia/Shanghai"), eligible)

    def test_day_only_labels_keep_calendar_meaning(self):
        for published, eligible in (
            ("2026-10-06", False), ("2026-10-07", True),
            ("2026-10-09", True), ("2026-10-10", False),
        ):
            with self.subTest(published=published):
                self.assertEqual(policy.dated_in_window({"date_precision": "day", "published": published}, NOW, "Asia/Shanghai"), eligible)
        for paper in ({"date_precision": "month", "published": "2026-10"},
                      {"date_precision": "year", "published": "2026"}, {}):
            self.assertFalse(policy.dated_in_window(paper, NOW, "Asia/Shanghai"))

    def test_dst_window_uses_calendar_midnight(self):
        now = datetime(2026, 3, 9, 18, tzinfo=timezone.utc)
        from legacy_fixtures import spring_transition_fixture
        with patch.object(policy, 'ZoneInfo', return_value=spring_transition_fixture()):
            start, end = policy.window_bounds(now, "America/New_York", 3)
        self.assertEqual(start.isoformat(), "2026-03-07T05:00:00+00:00")
        self.assertEqual(end, now)


class RecentSelectionTests(unittest.TestCase):
    def test_verified_day_must_match_candidate_and_be_in_window(self):
        config = {"date_mode": "recent", "lookback_days": 3, "timezone": "Asia/Shanghai"}
        paper = {"record_type": "journal-article", "date_precision": "day", "published": "2026-10-07"}
        self.assertEqual(policy.validate_selection(checked("2026-10-07"), paper, config, "2026-10-09")["selection_check"]["publication_date"], "2026-10-07")
        for verified, published in (("2026-10-08", "2026-10-07"),
                                    ("2026-10-06", "2026-10-06"),
                                    ("2026-10-10", "2026-10-10")):
            with self.subTest(verified=verified, published=published), self.assertRaises(ValueError):
                policy.validate_selection(checked(verified), {**paper, "published": published}, config, "2026-10-09")

    def test_timestamp_candidate_date_is_converted_to_local_calendar(self):
        config = {"date_mode": "recent", "timezone": "Asia/Shanghai"}
        paper = {"record_type": "journal-article", "date_precision": "second", "published": "2026-10-06T16:00:00Z"}
        policy.validate_selection(checked("2026-10-07"), paper, config, "2026-10-09")
        with self.assertRaises(ValueError):
            policy.validate_selection(checked("2026-10-06"), paper, config, "2026-10-09")

    def test_recent_requires_precise_candidate_date(self):
        config = {"date_mode": "recent", "timezone": "Asia/Shanghai"}
        for paper in ({"record_type": "journal-article"},
                      {"record_type": "journal-article", "date_precision": "month", "published": "2026-10"},
                      {"record_type": "journal-article", "date_precision": "second", "published": "2026-10-09T08:00:00"}):
            with self.subTest(paper=paper), self.assertRaises(ValueError):
                policy.validate_selection(checked("2026-10-09"), paper, config, "2026-10-09")

    def test_legacy_missing_mode_still_accepts_candidate_without_date(self):
        policy.validate_selection(checked("2026-10-09"), {"record_type": "journal-article"}, {}, "2026-10-09")


if __name__ == "__main__":
    unittest.main()
