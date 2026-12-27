"""Bounded local PDF fallback. No Zotero writes and no hidden HTTP retries."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import time
from urllib.parse import urlsplit

import requests
from api_network import ScholarlySession
from discovery import doi_key, https_url

MAX_BYTES = 80 * 1024 * 1024
LIMIT = 3
FINAL = {'failed', 'success', 'access_denied', 'rate_limited', 'identity_pending', 'unknown'}


def now(): return datetime.now(timezone.utc).isoformat()


def save_json(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


@contextmanager
def locked(path):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_name(path.name + '.lock')
    try: fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError: raise ValueError('Ledger locked; inspect original process before recovering') from None
    os.close(fd)
    try: yield
    finally: lock.unlink()


def read_ledger(path):
    if not Path(path).exists(): return {'schema': 1, 'papers': {}, 'blocked_hosts': []}
    value = json.loads(Path(path).read_text(encoding='utf-8'))
    if value.get('schema') != 1 or not isinstance(value.get('papers'), dict):
        raise ValueError('Invalid acquisition ledger; refusing reset')
    return value


def reserve(path, doi, route, request):
    doi = doi_key(doi)
    if not doi: raise ValueError('Valid DOI required for this fallback')
    if route not in {'zotero_native', 'zotero_url', 'local'}: raise ValueError('Invalid route')
    if not request.strip(): raise ValueError('Concrete request description required')
    with locked(path):
        data = read_ledger(path); rows = data['papers'].setdefault(doi, [])
        if any(a['outcome'] in {'pending','unknown'} for a in rows):
            raise ValueError('Previous attempt unresolved; inspect task/attachment before retry')
        if len(rows) >= LIMIT: raise ValueError('Shared acquisition budget exhausted')
        host = urlsplit(request).hostname if request.startswith('https://') else ''
        if host and host in data['blocked_hosts']: raise ValueError('Host blocked for this task')
        rows.append({'id': len(rows)+1, 'route':route, 'request':request, 'host':host,
                     'started_at':now(), 'outcome':'pending'})
        save_json(path, data)
        return len(rows)


def complete(path, doi, attempt, outcome, evidence):
    if outcome not in FINAL or not evidence.strip(): raise ValueError('Outcome and evidence required')
    with locked(path):
        data = read_ledger(path); rows = data['papers'][doi_key(doi)]
        if type(attempt) is not int or not 1 <= attempt <= len(rows): raise ValueError('Invalid attempt')
        row = rows[attempt-1]
        if row['outcome'] not in {'pending','unknown'}: raise ValueError('Attempt already completed')
        row.update(outcome=outcome, evidence=evidence, completed_at=now())
        if outcome in {'access_denied','rate_limited'} and row['host']:
            data['blocked_hosts'] = sorted(set(data['blocked_hosts'] + [row['host']]))
        save_json(path, data)


def public_url(url, *, resolve=False):
    if not https_url(url): raise ValueError('Public HTTPS URL without credentials required')
    host = urlsplit(url).hostname
    if host == 'localhost' or '.' not in host or host.endswith(('.local','.localhost','.internal')):
        raise ValueError('Local destinations are not allowed')
    try: addr = ipaddress.ip_address(host)
    except ValueError: addr = None
    if addr and not addr.is_global: raise ValueError('Non-public address')
    if resolve:
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise ValueError('Non-public DNS destination')
    return host


class HttpFailure(OSError):
    def __init__(self, status, location='', retry_after=''):
        super().__init__(f'HTTP {status}'); self.status=status
        self.location=location; self.retry_after=retry_after


class HtmlResponse(ValueError):
    """An HTML page is not a PDF; stop this host instead of retrying it."""


def transfer(url, doi, dest, *, session=None, timeout=180, max_bytes=MAX_BYTES):
    """Exactly one GET. Safe partials require same URL, DOI and strong ETag."""
    dest=Path(dest); dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists(): raise ValueError('Target exists: verify/reuse it, do not overwrite')
    host=public_url(url, resolve=session is None)
    part=dest.with_suffix(dest.suffix+'.part'); meta=dest.with_suffix(dest.suffix+'.part.json')
    old={}
    if part.exists() and meta.exists(): old=json.loads(meta.read_text(encoding='utf-8'))
    etag=old.get('etag','')
    resume=(part.exists() and part.stat().st_size > 0 and old.get('url')==url and old.get('doi')==doi
            and isinstance(etag,str) and etag.startswith('"') and etag.endswith('"')
            and old.get('sha256') == hashlib.sha256(part.read_bytes()).hexdigest())
    offset=part.stat().st_size if resume else 0
    headers={'Accept':'application/pdf','Accept-Encoding':'identity','User-Agent':'zotero-literature-ingest/1.7.0'}
    if offset: headers.update(Range=f'bytes={offset}-', **{'If-Range':etag})
    owned=session is None; session=session or ScholarlySession({host})
    started=time.monotonic()
    try:
        with session.get(url, headers=headers, timeout=(15,min(45,timeout)), stream=True, allow_redirects=False) as r:
            status=r.status_code
            if status not in {200,206}: raise HttpFailure(status, https_url(r.headers.get('Location','')), r.headers.get('Retry-After',''))
            if r.headers.get('Content-Encoding','identity').lower() != 'identity': raise ValueError('Encoded byte ranges not supported')
            new_tag=r.headers.get('ETag','')
            if status==206:
                m=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',r.headers.get('Content-Range',''))
                if not offset or not m or int(m[1])!=offset or new_tag!=etag:
                    raise ValueError('Resume range/validator mismatch')
                total=int(m[3]); expected=int(m[2])+1-offset
                if int(m[2]) != total-1 or total <= offset or old.get('total') != total:
                    raise ValueError('Resume total mismatch')
                mode='ab'
            else:
                length=r.headers.get('Content-Length','')
                total=int(length) if length.isdigit() else None
                expected=total; offset=0; mode='wb'
            if total is not None and total>max_bytes: raise ValueError('PDF size limit exceeded')
            state={'url':url, 'doi':doi, 'etag':new_tag, 'total':total}
            received=0
            try:
                with part.open(mode) as f:
                    save_json(meta,state)
                    for chunk in r.iter_content(65536):
                        if time.monotonic()-started>timeout: raise TimeoutError('Transfer time limit')
                        if not chunk: continue
                        if f.tell()+len(chunk)>max_bytes: raise ValueError('PDF size limit exceeded')
                        f.write(chunk); received+=len(chunk)
            finally:
                if part.exists():
                    state['sha256']=hashlib.sha256(part.read_bytes()).hexdigest(); save_json(meta,state)
            if expected is not None and received!=expected: raise ValueError('Incomplete response bytes')
            if total is not None and part.stat().st_size!=total: raise ValueError('Incomplete PDF')
            return {'path':str(part.resolve()),'bytes':part.stat().st_size,'http_status':status,'resumed_from':offset}
    finally:
        if owned: session.close()


def verify_pdf(path, doi):
    from pypdf import PdfReader
    path=Path(path)
    with path.open('rb') as f:
        prefix=f.read(512).lstrip().lower()
        if prefix.startswith((b'<!doctype html',b'<html',b'<head',b'<body')):
            raise HtmlResponse('Not a PDF: HTML response requires source review')
        f.seek(0)
        if f.read(5)!=b'%PDF-': raise ValueError('Not a PDF: invalid signature')
        f.seek(max(0,path.stat().st_size-2048))
        if b'%%EOF' not in f.read(): raise ValueError('PDF trailer missing')
    reader=PdfReader(path, strict=True)
    if reader.is_encrypted: raise ValueError('Encrypted PDF requires separate authorized handling')
    if not 1 <= len(reader.pages) <= 1000: raise ValueError('Invalid/oversized page count')
    texts=[page.extract_text() or '' for page in reader.pages]
    first='\n'.join(texts[:2]).lower()
    pattern=r'\s*'.join(re.escape(c) for c in doi.lower())
    matched=bool(re.search(r'(?<![a-z0-9])'+pattern+r'(?![a-z0-9/_-])', first))
    result={'pages':len(texts),'doi_matched':matched,'text_pages':sum(bool(t.strip()) for t in texts),
            'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
            'identity_status':'doi_matched_title_version_review_required' if matched else 'manual_identity_review_required',
            'zotero_saved':False}
    return result


def download_once(ledger, doi, url, dest):
    # Dependency/argument failures must not consume a network attempt.
    import pypdf  # noqa: F401
    doi=doi_key(doi); public_url(url)
    if not doi: raise ValueError('Valid DOI required')
    if Path(dest).exists(): raise ValueError('Target exists; verify/reuse existing file')
    attempt=reserve(ledger,doi,'local',url)
    result={'attempt':attempt,'url':url,'zotero_saved':False}
    try:
        result.update(transfer(url,doi,Path(dest)))
        result.update(verify_pdf(result['path'],doi))
        if result['doi_matched'] and result['text_pages']==result['pages']:
            Path(result['path']).replace(dest)
            result.update(path=str(Path(dest).resolve()),outcome='success')
        else: result['outcome']='identity_pending'
    except HtmlResponse:
        result.update(outcome='access_denied',error='html_instead_of_pdf',cause='unconfirmed_html_page')
    except HttpFailure as exc:
        result.update(outcome='access_denied' if exc.status in {401,403} else 'rate_limited' if exc.status==429 else 'failed',
                      http_status=exc.status,redirect_location=exc.location,retry_after=exc.retry_after,error=str(exc))
    except Exception as exc:
        # Exception strings can contain network/proxy credentials; store only type.
        result.update(outcome='failed',error=type(exc).__name__)
    complete(ledger,doi,attempt,result['outcome'],json.dumps(result,ensure_ascii=False))
    return result


def location_candidates(path,doi):
    value=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if 'papers' in value:
        matches=[r for r in value['papers'] if doi_key((r.get('zotero_item') or {}).get('DOI'))==doi]
        if len(matches)!=1: raise ValueError('Expected one matching DOI in locations')
        value=matches[0]
    elif doi_key(value.get('doi'))!=doi: raise ValueError('Location DOI mismatch')
    result=[]
    for c in value.get('candidates',[]):
        if c.get('access_confirmed') is True and c.get('version_hint') in {'publishedVersion','acceptedVersion'}:
            public_url(c['url'])
            if c['url'] not in result: result.append(c['url'])
    return result


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
    for name in ('reserve','complete','status','fetch','auto'):
        s=sub.add_parser(name); s.add_argument('--ledger',type=Path,required=True); s.add_argument('--doi',required=True)
        if name=='reserve':
            s.add_argument('--route',required=True); s.add_argument('--request',required=True)
        if name=='complete':
            s.add_argument('--attempt',type=int,required=True); s.add_argument('--outcome',required=True); s.add_argument('--evidence',required=True)
        if name in {'fetch','auto'}: s.add_argument('--output',type=Path,required=True)
        if name=='fetch': s.add_argument('--url',required=True)
        if name=='auto': s.add_argument('--locations',type=Path,required=True)
    a=p.parse_args(argv); doi=doi_key(a.doi)
    try:
        if not doi: raise ValueError('Valid DOI required')
        if a.command=='reserve': result={'attempt':reserve(a.ledger,doi,a.route,a.request)}
        elif a.command=='complete':
            complete(a.ledger,doi,a.attempt,a.outcome,a.evidence); result={'recorded':True}
        elif a.command=='status': result=read_ledger(a.ledger)
        elif a.command=='fetch': result=download_once(a.ledger,doi,a.url,a.output)
        else:
            results=[]; urls=location_candidates(a.locations,doi)
            if not urls: raise ValueError('No confirmed-access/version candidate; host verification needed')
            for url in urls:
                state=read_ledger(a.ledger); rows=state['papers'].get(doi,[])
                if len(rows)>=LIMIT: break
                if urlsplit(url).hostname in state['blocked_hosts']: continue
                if any(x['route']=='local' and x['request']==url for x in rows): continue
                r=download_once(a.ledger,doi,url,a.output); results.append(r)
                if r['outcome'] in {'success','identity_pending'}: break
            result={'results':results,'outcome':results[-1]['outcome'] if results else 'no_remaining_candidate', 'zotero_saved':False}
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0 if result.get('outcome','success')=='success' else 1
    except (ValueError,OSError,KeyError,ImportError) as exc:
        print(json.dumps({'error':str(exc) if isinstance(exc,ValueError) else type(exc).__name__},ensure_ascii=False))
        return 2


if __name__=='__main__': raise SystemExit(main())
