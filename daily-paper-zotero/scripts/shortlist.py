"""本地全文审阅检查点；实际只读获取和最终 MCP 写入均由宿主执行。"""
from datetime import datetime, timezone
import re
import daily
import today_policy
import workflow

POLICY = 'abstract-fulltext-compare-v2'
VERSION = '1.9.0'
ROUTING_VERSION = '1.8.0'
ATTEMPT_LIMIT = 3
OUTCOMES = {'pending', 'unknown', 'success', 'not_found', 'failed', 'rate_limited', 'access_denied'}
EVIDENCE_FIELDS = ('reading_status', 'identity_status', 'text_source', 'source_locations', 'selection_check')


def validate_policy(manifest):
    policy = manifest.get('screening_policy')
    version = manifest.get('screening_workflow_version')
    workflow_version = manifest.get('workflow_version')
    config = manifest.get('config', {})
    has_options = isinstance(config, dict) and 'source_routing' in config
    has_plan = 'source_routing_plan' in manifest
    routed = has_options or has_plan or manifest.get('source_mode') == 'live_domain_routed'
    if routed:
        raise ValueError('This v1.9.0 distribution does not support routed runs')
    expected = VERSION
    if routed and (not has_options or not has_plan
                   or not isinstance(config['source_routing'], dict) or not config['source_routing']
                   or not isinstance(manifest['source_routing_plan'], dict) or not manifest['source_routing_plan']):
        raise ValueError('Routing requires both saved options and plan; refusing legacy fallback')
    if policy == POLICY and version == workflow_version and version in {expected, '1.7.1', '1.7.2'}:
        return True
    if routed:
        raise ValueError('Routing requires workflow and screening version 1.8.0; do not migrate policy')
    if policy == 'abstract-fulltext-compare-v1':
        raise ValueError('Legacy v1.7 run blocked: recover with its original implementation; do not migrate policy')
    if 'screening_policy' in manifest or 'screening_workflow_version' in manifest:
        raise ValueError('Unknown or missing screening policy/version; refusing to reinterpret this run')
    # 仅识别已知旧磁盘格式；新版即使丢失两个 screening 字段也不能降级。
    if workflow_version not in {None, '1.4.0'}:
        raise ValueError('Missing screening markers or unknown workflow version; refusing legacy fallback')
    return False


def require_policy(manifest):
    if not validate_policy(manifest):
        raise ValueError('Legacy run cannot use v2 candidate commands')


def text(value):
    return isinstance(value, str) and bool(value.strip())


def check_budget(journal, row, day, limit):
    if row['paper_id'] not in journal and sum(
            r['first_review_date'] == day for r in journal.values()) >= limit:
        raise ValueError('Full-text candidate budget exhausted; failed attempts also count')


def preserve_keys(old, row):
    for key in ('library_id', 'existing_item_key', 'item_key', 'attachment_key', 'job_id'):
        if old.get(key) and row.get(key) != old[key]:
            raise ValueError('Cannot replace existing ' + key)


def validate_states(row):
    for field, allowed in daily.STATUSES.items():
        value = row.get(field, daily.DEFAULT_STATUS[field])
        if not isinstance(value, str) or value not in allowed:
            raise ValueError('Invalid ' + field)


def check_decision(row):
    decision = row.get('decision', 'pending')
    if not isinstance(decision, str) or decision not in {'pending', 'selected', 'rejected'}:
        raise ValueError('Invalid candidate decision')
    if decision != 'pending' and not text(row.get('comparison_reason')):
        raise ValueError('Record the observed comparison reason')
    if decision == 'selected':
        locations = row.get('source_locations')
        source = row.get('text_source')
        if (row.get('reading_status') != 'brief_ready' or row.get('identity_status') != 'matched'
                or not text(source) or source.strip().casefold() in {'abstract', 'abstract_only', '摘要', '仅摘要'}
                or not isinstance(locations, list) or len(locations) < 2
                or any(not text(x) for x in locations)
                or len({' '.join(x.split()).casefold() for x in locations}) != len(locations)):
            raise ValueError('Final picks require identity-matched key-section reading and distinct locations')
        if not isinstance(row.get('selection_check'), dict) or row['selection_check'].get('basis') != 'key_sections':
            raise ValueError('Selected candidates require selection_check.basis=key_sections')


def comparison_complete(rows):
    if not rows or any(r.get('decision', 'pending') not in {'selected', 'rejected'} for r in rows.values()):
        raise ValueError('Complete or reject all reserved candidates before final selection')
    if any(a['outcome'] in {'pending', 'unknown'} for r in rows.values() for a in attempts(r)):
        raise ValueError('Resolve pending/unknown acquisition attempts before final selection')


def journal_rows(manifest):
    path = daily.Path(manifest['profile_dir']) / 'review-history.json'
    journal = daily.read_json(path) if path.exists() else {}
    return path, journal


def save_review(run, path, journal):
    # 权威日志先落盘，派生 shortlist 失败不能退还预算。
    daily.atomic_json(path, journal)
    daily.atomic_json(run / 'shortlist.json', {k: v for k, v in journal.items() if v.get('run_dir') == str(run)})


def attempts(row):
    values = row.get('acquisition_attempts', [])
    if (not isinstance(values, list) or len(values) > ATTEMPT_LIMIT
            or any(not isinstance(a, dict) or type(a.get('attempt_id')) is not int
                   or a['attempt_id'] != i + 1 or not text(a.get('source'))
                   or not isinstance(a.get('outcome'), str) or a['outcome'] not in OUTCOMES
                   for i, a in enumerate(values))):
        raise ValueError('Invalid acquisition ledger; do not reset or repair by dropping attempts')
    return values


def record(run, row):
    run = run.resolve()
    manifest, profile = daily.active_run(run)
    require_policy(manifest)
    if not isinstance(row, dict):
        raise ValueError('review result must be an object')
    payload = daily.read_json(run / 'candidates.json')
    candidates = {p['paper_id']: p for p in payload['candidates']}
    pid = row.get('paper_id')
    if not isinstance(pid, str) or pid not in candidates:
        raise ValueError('Use a paper_id from this run')
    candidate = candidates[pid]
    path, journal = journal_rows(manifest)
    old = journal.get(pid, {})
    if old and old.get('run_dir') != str(run):
        raise ValueError('Previously reviewed candidate: reuse its recorded result, do not re-import')
    if not old:
        if manifest.get('remaining_new_selections', 0) <= 0:
            raise ValueError('No final selection capacity; do not download more candidates')
        if workflow.history_matches(candidate, daily.load_history(profile)['papers']):
            raise ValueError('Previously selected work; do not re-import')
        if workflow.history_matches(candidate, journal):
            raise ValueError('Previously reviewed work/version; do not re-import')
        if payload.get('source_mode') in workflow.LIVE_SOURCE_MODES:
            day = today_policy.local_now(datetime.now(timezone.utc), manifest['config']['timezone']).date().isoformat()
            if day != manifest['date']:
                raise ValueError('Run expired; no new full-text candidate reservations')
    if 'acquisition_attempt_count' in row:
        raise ValueError('Attempt count is derived, not writable')
    if 'acquisition_attempts' in row and row['acquisition_attempts'] != attempts(old):
        raise ValueError('Only attempt/complete may change acquisition_attempts')
    merged = {**daily.DEFAULT_STATUS, **old, **row}
    merged['acquisition_attempts'] = attempts(old)
    for key in ('paper_id', 'title', 'identifier', 'doi', 'arxiv_id', 'base_id', 'related_paper_ids',
                'related_published_doi', 'record_type', 'published', 'date_precision', 'dedup_aliases'):
        if key in candidate:
            merged[key] = candidate[key]
    merged.setdefault('decision', 'pending')
    merged['first_review_date'] = old.get('first_review_date', manifest['date'])
    merged['run_dir'] = str(run)
    limit = 1 if manifest.get('run_mode') == 'test_once' else 3
    check_budget(journal, merged, manifest['date'], limit)
    if candidate.get('identity_conflict'):
        raise ValueError('Unresolved candidate identity conflict')
    if not text(candidate.get('title')) or not (text(candidate.get('abstract')) or (
            text(merged.get('screening_abstract'))
            and daily.paper_sources.safe_link(merged.get('screening_source_url'))
            and text(merged.get('screening_note')))):
        raise ValueError('Obtain a real title and abstract before reserving full-text acquisition')
    validate_states(merged)
    if merged['metadata_status'] != 'not_attempted' or merged['collection_status'] != 'not_checked':
        raise ValueError('Candidates are local only: metadata not_attempted and collection not_checked required')
    if merged['stage'] == 'done' or any(k in merged for k in (
            'item_key', 'attachment_key', 'collection_key', 'candidate_collection_key', 'job_id', 'collection_evidence')):
        raise ValueError('Candidates must not contain Zotero write keys or collection confirmation')
    if merged['pdf_status'] not in {'not_checked', 'unconfirmed', 'missing', 'failed'}:
        raise ValueError('Candidate text is local evidence, not confirmed Zotero PDF storage')
    if merged.get('existing_item_key') and not daily.KEY.fullmatch(str(merged['existing_item_key'])):
        raise ValueError('Invalid existing_item_key')
    workflow.validate_dedup(merged, candidate, manifest.get('run_mode', 'daily'), initial=not old, read_only=True)
    merged = today_policy.validate_selection(merged, candidate, manifest['config'], manifest['date'])
    preserve_keys(old, merged)
    check_decision(merged)
    if merged['decision'] == 'selected' and not any(a['outcome'] == 'success' for a in attempts(merged)):
        raise ValueError('Record a successful budgeted read before selecting a candidate')
    final = daily.load_history(profile)['papers'].get(candidate.get('base_id', pid), {})
    if final and any(merged.get(k) != old.get(k) for k in (*EVIDENCE_FIELDS, 'decision')):
        raise ValueError('Final reservation freezes selected review evidence')
    selected = sum(v.get('run_dir') == str(run) and v.get('decision') == 'selected'
                   for k, v in journal.items() if k != pid)
    if merged['decision'] == 'selected' and selected >= manifest.get('selection_capacity', 0):
        raise ValueError('Final selection capacity exceeded; compare and choose fewer papers')
    journal[pid] = merged
    save_review(run, path, journal)
    return merged


def acquisition(run, row, command):
    run = run.resolve()
    manifest, _ = daily.active_run(run)
    require_policy(manifest)
    if not isinstance(row, dict):
        raise ValueError('Attempt request must be an object')
    path, journal = journal_rows(manifest)
    saved = journal.get(row.get('paper_id'), {})
    if saved.get('run_dir') != str(run):
        raise ValueError('Reserve a local candidate with review first')
    ledger = attempts(saved)
    now = datetime.now(timezone.utc).isoformat()
    if command == 'attempt':
        if saved.get('decision') != 'pending':
            raise ValueError('Acquisition requires a pending review')
        if any(a['outcome'] in {'pending', 'unknown'} for a in ledger):
            raise ValueError('Pending/unknown attempt: inspect attempt-status and reconcile; do not retry')
        if any(a['outcome'] in {'rate_limited', 'access_denied'} for a in ledger):
            raise ValueError('Paper acquisition stopped after rate_limited/access_denied; do not switch sources')
        if len(ledger) >= ATTEMPT_LIMIT:
            raise ValueError('Acquisition budget exhausted (3 attempts, including failures)')
        source = row.get('source')
        if not isinstance(source, str) or not re.fullmatch(r'(?:[a-z0-9]+(?:[.-][a-z0-9]+)*|zotero:[1-9][0-9]*)', source):
            raise ValueError('source must be a lowercase canonical hostname or zotero:LIBRARY_ID')
        if any(a['source'] == source and a['outcome'] in {'rate_limited', 'access_denied'}
               for r in journal.values() for a in attempts(r)):
            raise ValueError('Source stopped after rate_limited/access_denied; no further attempts')
        if not text(row.get('request')):
            raise ValueError('Record the exact read-only request before acquisition')
        ledger.append({'attempt_id': len(ledger) + 1, 'source': source, 'request': row['request'],
                       'outcome': 'pending', 'reserved_at': now})
        result = ledger[-1]
    elif command == 'attempt-status':
        for a in ledger:
            if a['outcome'] in {'pending', 'unknown'}:
                a['inspected_at'] = now
        result = {'paper_id': row['paper_id'], 'acquisition_attempts': ledger,
                  'acquisition_attempt_count': len(ledger), 'remaining_attempts': ATTEMPT_LIMIT - len(ledger)}
    elif command == 'complete':
        ident = row.get('attempt_id')
        if type(ident) is not int or not 1 <= ident <= len(ledger):
            raise ValueError('Use an existing attempt_id')
        result = ledger[ident - 1]
        outcome = row.get('outcome')
        if not isinstance(outcome, str) or outcome not in OUTCOMES - {'pending'}:
            raise ValueError('Invalid acquisition outcome')
        if result['outcome'] not in {'pending', 'unknown'}:
            raise ValueError('Completed attempts are immutable')
        if result['outcome'] == 'unknown' and not result.get('inspected_at'):
            raise ValueError('Inspect attempt-status before reconciling unknown outcome')
        if not text(row.get('evidence_note')):
            raise ValueError('Record observed response or reconciliation evidence')
        status = row.get('http_status')
        if status is not None and (type(status) is not int or not 100 <= status <= 599):
            raise ValueError('Invalid http_status')
        if (status == 429 and outcome != 'rate_limited') or (status in {401, 403} and outcome != 'access_denied'):
            raise ValueError('429/401/403 must stop the source')
        result.update(outcome=outcome, evidence_note=row['evidence_note'], completed_at=now)
        if status is not None:
            result['http_status'] = status
        if outcome == 'unknown':
            result.pop('inspected_at', None)
    else:
        raise ValueError('Unknown acquisition command')
    saved['acquisition_attempts'] = ledger
    save_review(run, path, journal)
    return result


def validate_target(target, manifest):
    if (not isinstance(target, dict) or type(target.get('library_id')) is not int or target['library_id'] < 1
            or not isinstance(target.get('collection_key'), str) or not daily.KEY.fullmatch(target['collection_key'])):
        raise ValueError('Bind a real target library and collection')
    proof = target.get('verification')
    if (not isinstance(proof, dict) or proof.get('method') != 'get_collection_details'
            or proof.get('library_id') != target['library_id'] or proof.get('collection_key') != target['collection_key']
            or proof.get('collection_name') != manifest['config']['collection_name']
            or (manifest['config'].get('library_name') and proof.get('library_name') != manifest['config']['library_name'])
            or not text(proof.get('evidence_note'))):
        raise ValueError('Target requires independent collection-details verification matching configured names')
    daily.parse_time(proof.get('checked_at', ''))


def bind_target(run, target):
    run = run.resolve()
    manifest, _ = daily.active_run(run)
    require_policy(manifest)
    validate_target(target, manifest)
    if manifest.get('final_target') and manifest['final_target'] != target:
        raise ValueError('Final target binding is immutable')
    manifest['final_target'] = target
    daily.atomic_json(run / 'run.json', manifest)
    return target


def validate_final(run, row, *, initial=False):
    manifest = daily.read_json(run / 'run.json')
    if not validate_policy(manifest):
        return
    _, journal = journal_rows(manifest)
    rows = {k: v for k, v in journal.items() if v.get('run_dir') == str(run)}
    comparison_complete(rows)
    saved = rows.get(row.get('paper_id'), {})
    if saved.get('decision') != 'selected' or saved.get('paper_id') != row.get('paper_id'):
        raise ValueError('Only the same selected full-text candidate may enter final history')
    check_decision(saved)
    check_decision({**row, 'decision': 'selected', 'comparison_reason': saved['comparison_reason']})
    for key in EVIDENCE_FIELDS:
        if row.get(key) != saved.get(key):
            raise ValueError('Final evidence must match saved review: ' + key)
    if not any(a['outcome'] == 'success' for a in attempts(saved)):
        raise ValueError('Selected candidate has no successful budgeted read')
    target = manifest.get('final_target')
    validate_target(target, manifest)
    if row.get('library_id') != target['library_id'] or row.get('collection_key') != target['collection_key']:
        raise ValueError('Final result does not match immutable target')
    if row.get('candidate_collection_key'):
        raise ValueError('Candidate collection confirmation is not final evidence')
    if initial and (row.get('stage') != 'selected' or row.get('metadata_status') != 'not_attempted'
                    or row.get('collection_status') not in {'not_checked', 'pending'}
                    or row.get('pdf_status') != 'not_checked'
                    or any(k in row for k in ('item_key', 'attachment_key', 'job_id', 'collection_evidence'))):
        raise ValueError('First record must reserve stage=selected before any real import')
    if row.get('collection_status') == 'confirmed':
        proof = row.get('collection_evidence')
        if (not isinstance(proof, dict) or proof.get('method') != 'get_item_details'
                or proof.get('library_id') != target['library_id'] or proof.get('item_key') != row.get('item_key')
                or not isinstance(proof.get('collection_keys'), list)
                or target['collection_key'] not in proof['collection_keys']
                or not text(proof.get('evidence_note'))):
            raise ValueError('Confirmed collection requires independent item readback matching item and target')
        checked = daily.parse_time(proof.get('checked_at', ''))
        if checked < daily.parse_time(row.get('final_reserved_at', '')):
            raise ValueError('Collection readback must follow final reservation')


def summary(manifest):
    validate_policy(manifest)
    _, journal = journal_rows(manifest)
    rows = [v for v in journal.values() if v.get('run_dir') == manifest['run_dir']]
    return {'fulltext_candidate_count': len(rows),
            'candidate_selected_count': sum(v.get('decision') == 'selected' for v in rows),
            'candidate_new_item_count': 0,
            'candidate_reused_item_count': 0,
            'candidate_existing_text_count': sum(bool(v.get('existing_item_key')) for v in rows),
            'acquisition_unresolved_count': sum(a['outcome'] in {'pending', 'unknown'} for v in rows for a in attempts(v)),
            'candidate_pending_count': sum(v.get('decision', 'pending') == 'pending' for v in rows),
            'candidate_rejected_count': sum(v.get('decision') == 'rejected' for v in rows),
            'acquisition_attempt_count': sum(len(attempts(v)) for v in rows)}
