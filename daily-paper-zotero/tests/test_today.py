"""v1.3 calendar and simple selection tests. Entirely synthetic, no network/MCP."""
import copy
import json
import sys
import tempfile
import unittest
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfoNotFoundError
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import daily
from legacy_fixtures import legacy_prepare
import sources
import today_policy as policy
from test_daily import feed, config, NOW
from test_sources import crossref, crossref_item, epmc, epmc_item


def gate(day='2026-10-09', **changes):
    return {'basis': 'abstract', 'identity_verified': True, 'relevance': 'high',
            'publication_status': 'peer_reviewed_published', 'publication_date': day,
            'update_check': 'checked_no_notice_found',
            'evidence_urls': ['https://publisher.example/offline-fixture'],
            'evidence_note': 'Synthetic fixture: no real paper checked.', **changes}


class DateTests(unittest.TestCase):
    def test_local_midnight_is_not_last_24_hours(self):
        start, end = policy.day_bounds(NOW, 'Asia/Tokyo')
        self.assertEqual(start.isoformat(), '2026-10-08T15:00:00+00:00')
        self.assertEqual(end, NOW)
        self.assertNotEqual(start, NOW - timedelta(days=1))

    def test_tokyo_after_utc_midnight_boundary(self):
        instant = datetime(2026, 10, 9, 16, tzinfo=timezone.utc)
        self.assertEqual(policy.local_now(instant).date().isoformat(), '2026-10-10')

    def test_yesterday_timestamp_excluded(self):
        self.assertFalse(policy.dated_today({'date_precision':'second','published':'2026-10-08T14:59:59Z'}, NOW))

    def test_midnight_included(self):
        self.assertTrue(policy.dated_today({'date_precision':'second','published':'2026-10-08T15:00:00Z'}, NOW))

    def test_same_day_future_timestamp_excluded(self):
        self.assertFalse(policy.dated_today({'date_precision':'second','published':'2026-10-09T13:00:00Z'}, NOW))

    def test_date_label_uses_local_target_without_inventing_zone(self):
        instant = datetime(2026, 10, 9, 16, tzinfo=timezone.utc)
        self.assertTrue(policy.dated_today({'date_precision':'day','published':'2026-10-10'}, instant))
        self.assertFalse(policy.dated_today({'date_precision':'day','published':'2026-10-09'}, instant))

    def test_partial_date_is_not_today(self):
        for prec, date in [('month','2026-10'),('year','2026'),('unknown','')]:
            self.assertFalse(policy.dated_today({'date_precision':prec,'published':date}, NOW))

    def test_naive_timestamp_rejected(self):
        self.assertFalse(policy.dated_today({'date_precision':'second','published':'2026-10-09T01:00:00'}, NOW))
        with self.assertRaises(ValueError): policy.day_bounds(datetime(2026,10,9))

    def test_other_configured_timezone(self):
        start, _ = policy.day_bounds(NOW, 'UTC-05:00')
        self.assertEqual(start.isoformat(), '2026-10-09T05:00:00+00:00')

    def test_timezone_bounds_reject_invalid_offsets(self):
        for value in ['+14:30','+15:00','+02:61','Invalid/Timezone']:
            with self.assertRaises(ValueError): policy.resolve_timezone(value)

    def test_tokyo_works_without_windows_tzdata(self):
        with patch.object(policy, 'ZoneInfo', side_effect=ZoneInfoNotFoundError):
            self.assertEqual(policy.resolve_timezone('Asia/Tokyo').utcoffset(None), timedelta(hours=9))

    def test_dst_day_uses_local_midnight(self):
        # US spring-forward day is not always a 24-hour UTC window.
        now = datetime(2026,3,8,18,tzinfo=timezone.utc)
        from legacy_fixtures import spring_transition_fixture
        with patch.object(policy, 'ZoneInfo', return_value=spring_transition_fixture()):
            start, _ = policy.day_bounds(now, 'America/New_York')
        self.assertEqual(start.isoformat(), '2026-03-08T05:00:00+00:00')

    def test_all_new_configs_today_and_preprints_excluded(self):
        c=config('/tmp/unused'); c.pop('preprint_policy')
        result=daily.validate_config(c)
        self.assertEqual(result['date_mode'],'today')
        self.assertEqual(result['preprint_policy'],'exclude')
        self.assertEqual(result['timezone'],'Asia/Tokyo')

    def test_rolling_mode_not_accepted(self):
        with self.assertRaises(ValueError): daily.validate_config({**config('/tmp/unused'),'date_mode':'last_24_hours'})

    def test_old_lookback_does_not_change_new_query(self):
        a=daily.validate_config({**config('/tmp/unused'),'lookback_days':1})
        b=daily.validate_config({**a,'lookback_days':14})
        self.assertEqual(daily.query_url(a,NOW),daily.query_url(b,NOW))
        self.assertEqual(sources.request_plan(a,NOW,daily.query_url),sources.request_plan(b,NOW,daily.query_url))

    def test_sources_query_same_target_day(self):
        c=daily.validate_config({**config('/tmp/unused'),'sources':['crossref','europepmc']})
        now=datetime(2026,10,9,16,tzinfo=timezone.utc)
        for req in sources.request_plan(c,now,daily.query_url):
            p=urllib.parse.parse_qs(urllib.parse.urlsplit(req['url']).query)
            if req['source']=='crossref':
                self.assertIn('from-pub-date:2026-10-10,until-pub-date:2026-10-10',p['filter'][0])
            else:
                self.assertIn('FIRST_PDATE:[2026-10-10 TO 2026-10-10]',p['query'][0])


class GateTests(unittest.TestCase):
    def setUp(self):
        self.row={'selection_reason':'Synthetic: specific useful method.', 'selection_check':gate()}
        self.paper={'record_type':'journal-article'}
        self.c={'preprint_policy':'exclude'}
    def check(self,row=None,paper=None,c=None):
        return policy.validate_selection(row or self.row,paper or self.paper,c or self.c,'2026-10-09')
    def test_pass_has_no_scientific_grade(self):
        r=self.check(); self.assertEqual(r['selection_label'],'今日精选')
        self.assertNotIn('reading_evaluation',r); self.assertNotIn('grade',r)
    def test_no_gate_rejected(self):
        with self.assertRaises(ValueError): self.check({'selection_reason':'something'})
    def test_low_or_medium_relevance_not_filler(self):
        for value in ['medium','low','unknown',True]:
            with self.assertRaises(ValueError): self.check({**self.row,'selection_check':gate(relevance=value)})
    def test_abstract_required_not_title(self):
        with self.assertRaises(ValueError): self.check({**self.row,'selection_check':gate(basis='title')})
    def test_identity_must_be_verified(self):
        with self.assertRaises(ValueError): self.check({**self.row,'selection_check':gate(identity_verified=False)})
    def test_official_date_must_match_target(self):
        with self.assertRaises(ValueError): self.check({**self.row,'selection_check':gate(day='2026-10-08')})
    def test_unknown_review_status_is_not_good_enough(self):
        with self.assertRaises(ValueError): self.check({**self.row,'selection_check':gate(publication_status='unknown')})
    def test_default_preprint_rejected(self):
        with self.assertRaises(ValueError): self.check({**self.row,'selection_check':gate(publication_status='preprint')})
    def test_preprint_cannot_masquerade_as_formal_article(self):
        with self.assertRaises(ValueError): self.check(paper={'record_type':'preprint'},c={'preprint_policy':'allow'})
    def test_explicit_allow_still_marks_preprint(self):
        r=self.check({**self.row,'selection_check':gate(publication_status='preprint')}, {'record_type':'preprint'},{'preprint_policy':'allow'})
        self.assertEqual(r['selection_check']['publication_status'],'preprint')
    def test_unchecked_or_concern_blocks(self):
        for value in ['unchecked','unknown','retracted','expression_of_concern']:
            with self.assertRaises(ValueError): self.check({**self.row,'selection_check':gate(update_check=value)})
    def test_declared_clean_does_not_erase_metadata_risk(self):
        for flag in ['retraction','withdrawal','expression_of_concern']:
            with self.assertRaises(ValueError): self.check(paper={'record_type':'journal-article','risk_flags':[flag]})
    def test_correction_needs_actual_review(self):
        p={'record_type':'journal-article','risk_flags':['correction']}
        with self.assertRaises(ValueError): self.check(paper=p)
        self.check({**self.row,'selection_check':gate(update_check='correction_reviewed')},p)
    def test_no_unsafe_evidence_urls(self):
        for urls in [[],['http://publisher.example/a'],['https://localhost/a'],['javascript:x()'],['https://u:p@host.test/a']]:
            with self.assertRaises(ValueError): self.check({**self.row,'selection_check':gate(evidence_urls=urls)})
    def test_no_empty_evidence_note(self):
        with self.assertRaises(ValueError): self.check({**self.row,'selection_check':gate(evidence_note='')})


class TodayIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.c={**config(self.tmp.name),'sources':['crossref'],'preprint_policy':'exclude'}
    def prep(self,*items,now=NOW,extra=None):
        fixtures={'crossref':[crossref(*(items or [crossref_item()])),crossref()]}
        if extra: fixtures.update(extra)
        return Path(legacy_prepare(self.c,now=now,raw_sources=fixtures)['run_dir'])
    def row(self,**changes):
        return {'paper_id':'doi:10.5555/offline-one','selection_reason':'Synthetic method utility', 'selection_check':gate(),**changes}
    def test_today_manifest_has_no_rating_requirement(self):
        run=self.prep(); manifest=daily.read_json(run/'run.json')
        self.assertEqual(manifest['selection_policy_version'],policy.POLICY_VERSION)
        self.assertNotIn('rating_policy_version',manifest)
        result=daily.record(run,self.row())
        self.assertNotIn('screening',result); self.assertNotIn('reading_evaluation',result)
    def test_gate_required_before_any_slot(self):
        run=self.prep()
        with self.assertRaises(ValueError): daily.record(run,{'paper_id':'doi:10.5555/offline-one','selection_reason':'missing check'})
        self.assertEqual(daily.read_json(run/'results.json'),{})
    def test_yesterday_published_today_indexed_excluded(self):
        run=self.prep(crossref_item(**{'published-online':{'date-parts':[[2026,10,8]]},'indexed':{'date-time':'2026-10-09T10:00:00Z'}}))
        self.assertEqual(daily.read_json(run/'candidates.json')['candidates'],[])
    def test_merge_before_filter_detects_older_version_date(self):
        self.c['sources']=['crossref','europepmc']
        run=self.prep(extra={'europepmc':[epmc(epmc_item(firstPublicationDate='2026-10-08'))]})
        d=daily.read_json(run/'candidates.json')
        self.assertEqual(d['candidates'],[])
        self.assertEqual(d['duplicate_record_count'],1)
    def test_no_broaden_after_empty_result(self):
        run=self.prep(crossref_item(**{'published-online':{'date-parts':[[2025,10,9]]}}))
        d=daily.read_json(run/'candidates.json')
        self.assertEqual(d['target_date'],'2026-10-09'); self.assertEqual(d['candidates'],[])
        self.assertEqual(len(d['source_reports']),2)
    def test_crossref_update_flag_preserved(self):
        run=self.prep(crossref_item(**{'update-to':[{'type':'retraction','DOI':'10.5555/target'}]}))
        self.assertIn('retraction',daily.read_json(run/'candidates.json')['candidates'][0]['risk_flags'])
        with self.assertRaises(ValueError): daily.record(run,self.row())
    def test_epmc_retracted_type_flag(self):
        p,_,_=sources.parse_europepmc(epmc(epmc_item(pubTypeList={'pubType':['Journal Article','Retracted Publication']})))
        self.assertIn('retraction',p[0]['risk_flags'])
    def test_pending_abstract_can_finish_without_rating(self):
        run=self.prep(); daily.record(run,self.row(stage='pending',reading_status='abstract_only',note='No full text in synthetic test.'))
        (run/'report.md').write_text('Synthetic abstract-only report; no real paper read.')
        daily.finish(run)
        manifest=daily.read_json(run/'run.json')
        self.assertEqual(manifest['selected_count'],1)
        self.assertNotIn('reading_grade_counts',manifest)
    def test_finish_checks_gate_again(self):
        run=self.prep(); row=daily.record(run,self.row(stage='pending',note='Fixture only'))
        profile=Path(daily.read_json(run/'run.json')['profile_dir'])
        h=daily.load_history(profile); del h['papers'][row['base_id']]['selection_check']
        daily.atomic_json(profile/'history.json',h)
        (run/'report.md').write_text('Fixture only')
        with self.assertRaises(ValueError): daily.finish(run)
    def test_profile_stable_with_new_options(self):
        a=daily.validate_config(self.c)
        b=daily.validate_config({**a,'timezone':'UTC','lookback_days':14,'preprint_policy':'allow'})
        self.assertEqual(daily.profile_dir(a),daily.profile_dir(b))
    def test_same_day_repeat_keeps_quota_and_id_history(self):
        run=self.prep(); daily.record(run,self.row(stage='pending',note='fixture only'))
        (run/'report.md').write_text('Fixture only'); daily.finish(run)
        next_run=self.prep()
        self.assertEqual(daily.read_json(next_run/'candidates.json')['candidates'],[])
        self.assertEqual(daily.read_json(next_run/'run.json')['remaining_new_selections'],1)
    def test_local_date_used_in_manifest_and_quota(self):
        now=datetime(2026,10,9,16,tzinfo=timezone.utc)
        run=self.prep(crossref_item(**{'published-online':{'date-parts':[[2026,10,10]]}}),now=now)
        self.assertEqual(daily.read_json(run/'run.json')['date'],'2026-10-10')
        row=daily.record(run,self.row(selection_check=gate(day='2026-10-10')))
        self.assertEqual(row['first_selected_date'],'2026-10-10')
    def test_expired_live_run_cannot_reserve_new_paper(self):
        run=self.prep()
        d=daily.read_json(run/'candidates.json'); d['source_mode']='live_multi_api'; daily.atomic_json(run/'candidates.json',d)
        future=datetime(2030,1,1,tzinfo=timezone.utc)
        with patch.object(daily,'datetime') as clock:
            clock.now.return_value=future
            clock.fromisoformat.side_effect=datetime.fromisoformat
            with self.assertRaises(ValueError): daily.record(run,self.row())

if __name__=='__main__': unittest.main()
