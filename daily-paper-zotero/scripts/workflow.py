"""Run outcomes and conservative duplicate gates; no MCP calls or truth claims."""
from datetime import datetime
import re
import sources

LIVE_SOURCE_MODES = frozenset({'live_multi_api', 'live_arxiv_api', 'live_domain_routed'})


def execution_sources(manifest, payload):
    config = manifest.get('config', {})
    plan = manifest.get('source_routing_plan')
    if plan is None:
        if 'source_routing' in config or 'source_routing_plan' in payload or payload.get('source_mode') == 'live_domain_routed':
            raise ValueError('路由运行缺少已保存执行计划')
        return config.get('sources', ['arxiv'])
    import domain_routing
    expected_plan = domain_routing.build_plan(config, domain_routing.timestamp(plan['planned_at']))
    if expected_plan != plan or payload.get('source_routing_plan') != plan:
        raise ValueError('运行清单与候选计划不一致或目录版本已变更；不能静默恢复')
    if (manifest.get('source_mode') != payload.get('source_mode')
            or payload.get('source_mode') not in {'live_domain_routed', 'offline_fixture', 'daily_limit_reached_no_fetch'}):
        raise ValueError('路由运行来源模式被改写或未知')
    expected = [s['source'] for s in plan['selected_sources']]
    if manifest.get('execution_sources') != expected or payload.get('execution_sources') != expected:
        raise ValueError('路由执行来源与保存计划不符')
    return expected


def identity_aliases(paper):
    found = sources.aliases(paper) | set(paper.get('related_paper_ids', []))
    if str(paper.get('paper_id', '')).startswith(('arxiv:', 'doi:', 'pmid:')):
        found.add(paper['paper_id'])
    doi = sources.normalize_doi(paper.get('related_published_doi'))
    if doi:
        found.add('doi:' + doi)
    return found


def history_matches(paper, history):
    title = sources.title_key(paper.get('title', ''))
    matches = []
    for key, row in history.items():
        aliases = identity_aliases(row) | {key if key.startswith(('doi:', 'pmid:')) else 'arxiv:' + key}
        if (identity_aliases(paper) & aliases or
                (title and title == sources.title_key(row.get('title', '')))):
            matches.append(key)
    return matches


def retrieval_summary(expected, reports, source_mode):
    states = {}
    for name in expected:
        rows = [r for r in reports if r.get('source') == name]
        ok = sum(r.get('status') == 'ok' for r in rows)
        states[name] = ('not_queried' if not rows else 'ok' if ok == len(rows)
                        else 'not_run' if all(r.get('status') == 'not_run' for r in rows)
                        else 'partial' if ok or any(r.get('status') == 'partial' for r in rows) else 'failed')
    state = ('skipped_quota' if source_mode == 'daily_limit_reached_no_fetch' else
             'complete' if states and all(s == 'ok' for s in states.values()) else
             'partial' if any(s in {'ok', 'partial'} for s in states.values()) else 'failed')
    return {'retrieval_state': state, 'source_states': states,
            'failed_request_count': sum(r.get('status') != 'ok' for r in reports),
            'retrieval_complete': state == 'complete',
            'successful_sources': sorted(k for k, v in states.items() if v == 'ok'),
            'unavailable_or_unqueried_sources': sorted(k for k, v in states.items() if v != 'ok')}


def outcome(manifest, payload, results):
    if payload.get('source_mode') == 'daily_limit_reached_no_fetch':
        return 'quota_exhausted'
    retrieval = payload.get('retrieval_state')
    if retrieval == 'failed':
        return 'retrieval_failed'
    if retrieval == 'partial' and not results:
        return 'retrieval_partial'
    if not payload.get('candidates'):
        return 'no_eligible_candidates' if payload.get('in_window_count', 0) else 'no_candidates'
    if manifest.get('status') != 'finished':
        return 'in_progress' if results else 'ready'
    if not results:
        return 'no_eligible_candidates'
    if manifest.get('run_mode') == 'test_once' and payload.get('source_mode') == 'offline_fixture':
        return 'offline_test_only'
    complete = all(r.get('outcome') == 'complete' for r in results.values())
    if manifest.get('run_mode') == 'test_once':
        complete = complete and len(results) == 1 and all(r.get('metadata_status') == 'saved' for r in results.values())
    return 'complete' if complete and retrieval == 'complete' else 'partial'


def status_fields(manifest, payload, results):
    expected = execution_sources(manifest, payload)
    reports = payload.get('source_reports', [])
    if manifest.get('source_routing_plan') and payload.get('source_mode') != 'daily_limit_reached_no_fetch':
        planned = {r['request_id']: r for r in manifest['source_routing_plan']['requests']}
        seen = set()
        reports = list(reports)
        for report in reports:
            rid = report.get('request_id')
            if not isinstance(rid, str) or rid not in planned or rid in seen:
                raise ValueError('来源报告包含计划外或重复请求')
            if (any(report.get(k) != planned[rid][k] for k in ('source', 'site', 'query', 'budget', 'execution'))
                    or report.get('status') not in {'ok', 'partial', 'failed', 'not_run', 'fixture_not_supplied'}):
                raise ValueError('来源报告与保存计划不符')
            seen.add(rid)
        reports.extend({**r, 'status': 'not_run', 'parsed_count': 0} for rid, r in planned.items() if rid not in seen)
    retrieval = retrieval_summary(expected, reports, payload.get('source_mode'))
    if (not manifest.get('workflow_version') and not payload.get('source_reports')
            and payload.get('source_mode') != 'daily_limit_reached_no_fetch'):
        # Old successful retrievals did not record per-request evidence. Neither
        # a connection success nor its absence can be manufactured retroactively.
        retrieval.update(retrieval_state='legacy_unverified', retrieval_complete=False,
                         source_states={name: 'unverified' for name in expected},
                         successful_sources=[], unavailable_or_unqueried_sources=[])
    payload = {**payload, **retrieval}
    slots = ({'remaining_new_selections': max(0, manifest['selection_capacity'] - len(results))}
             if 'selection_capacity' in manifest else {})
    review = {}
    import shortlist
    if shortlist.validate_policy(manifest):
        review = shortlist.summary(manifest)
    state = outcome(manifest, payload, results)
    if manifest.get('status') == 'finished':
        if (review.get('candidate_pending_count', 0) or review.get('acquisition_unresolved_count', 0)
                or review.get('candidate_selected_count', 0) != len(results) and review):
            state = 'partial'
    elif review.get('fulltext_candidate_count', 0) and state == 'ready':
        state = 'in_progress'
    return {**retrieval, **slots, **review, 'outcome_status': state,
            'run_mode': manifest.get('run_mode', 'daily'),
            'new_item_count': sum(r.get('metadata_status') == 'saved' for r in results.values()),
            'reused_item_count': sum(r.get('metadata_status') == 'reused' for r in results.values()),
            'pdf_confirmed_count': sum(r.get('pdf_status') == 'file_confirmed' for r in results.values()),
            'brief_ready_count': sum(r.get('reading_status') == 'brief_ready' for r in results.values())}


def validate_dedup(row, candidate, run_mode, *, initial=True, read_only=False):
    """Validate host-recorded evidence, never assert that a search actually ran."""
    check = row.get('dedup_check')
    if not isinstance(check, dict):
        raise ValueError('Record actual MCP dedup_check before a live Zotero write')
    if (type(check.get('library_id')) is not int or check['library_id'] < 1
            or row.get('library_id') != check['library_id']):
        raise ValueError('dedup_check must identify the resolved target library')
    try:
        checked = datetime.fromisoformat(check.get('checked_at', '').replace('Z', '+00:00'))
        if checked.tzinfo is None:
            raise ValueError('missing timezone')
    except (ValueError, TypeError, AttributeError):
        raise ValueError('dedup_check needs the actual timezone-aware checked_at') from None
    queries = check.get('identifier_queries')
    if not isinstance(queries, list) or not queries or any(not isinstance(q, str) or not q.strip() for q in queries):
        raise ValueError('Record actual identifier_queries')
    # Search all known work identifiers, including version-independent arXiv ID.
    normalized = [q.casefold().strip() for q in queries]
    for alias in identity_aliases(candidate):
        identifier = alias.split(':', 1)[-1].casefold()
        if not any(identifier == q or identifier == q.removeprefix(alias.split(':', 1)[0] + ':').strip()
                   for q in normalized):
            raise ValueError('Missing duplicate query for ' + alias)
    if sources.title_key(check.get('title_query', '')) != sources.title_key(candidate.get('title', '')):
        raise ValueError('Search the full candidate title before import')
    if check.get('pagination_complete') is not True:
        raise ValueError('Incomplete duplicate-search pagination blocks import')
    matches = check.get('matched_item_keys')
    if not isinstance(matches, list) or any(not isinstance(k, str) or not re.fullmatch('[A-Z0-9]{8}', k) for k in matches):
        raise ValueError('matched_item_keys must contain actual Zotero keys')
    status = check.get('match_status')
    if status == 'new':
        if initial and row.get('metadata_status') == 'reused':
            raise ValueError('Reused metadata requires an existing duplicate checkpoint')
        if matches or row.get('existing_item_key'):
            raise ValueError('A new paper cannot have a confirmed duplicate')
    elif status == 'existing':
        if read_only:
            if not matches or row.get('existing_item_key') not in matches or row.get('metadata_status') != 'not_attempted':
                raise ValueError('Read-only provenance requires a matched existing_item_key, not imported metadata')
        elif not matches or row.get('metadata_status') != 'reused' or row.get('item_key') not in matches:
            raise ValueError('Existing papers must reuse the matched item')
        if initial and run_mode == 'test_once':
            raise ValueError('Test mode requires a genuinely new paper; existing papers cannot reserve its slot')
    else:
        raise ValueError('Uncertain duplicate identity blocks automatic import')
