"""Read-only location discovery; never download PDFs or write Zotero."""
import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, urljoin, quote, parse_qs
import xml.etree.ElementTree as ET

from discovery import ApiError, candidate, doi_key, https_url, dedup_candidates, ApiClient

BUCKET = 'https://pmc-oa-opendata.s3.amazonaws.com'


def pmc_locations(client, doi):
    """Enumerate actual versions and inspect each identity; never prefer max version."""
    doi = doi_key(doi)
    if not doi:
        raise ValueError('Valid DOI required')
    data = client.get('https://www.ebi.ac.uk/europepmc/webservices/rest/search',
        {'query': 'DOI:"' + doi.replace('"', '') + '"', 'format': 'json', 'resultType': 'core', 'pageSize': 10})
    rows = data['resultList']['result']
    ids = sorted({r.get('pmcid', '') for r in rows if doi_key(r.get('doi')) == doi
                  and re.fullmatch(r'PMC[1-9]\d*', r.get('pmcid', ''))})
    found, logs = [], []
    if len(ids) > 3:
        raise ValueError('Ambiguous DOI: more than three PMC identities')
    for pmcid in ids:
        try:
            raw = client.get(BUCKET + '/', {'list-type': 2, 'prefix': pmcid + '.', 'max-keys': 1000}, xml=True)
            root = ET.fromstring(raw)
            keys = {e.text for e in root.iter() if e.tag.rsplit('}', 1)[-1] == 'Key'}
            if any(e.text == 'true' for e in root.iter() if e.tag.rsplit('}', 1)[-1] == 'IsTruncated'):
                logs.append({'pmcid': pmcid, 'status': 'partial', 'reason': 'listing_truncated'})
            metadata = sorted(k for k in keys if k and re.fullmatch(rf'{pmcid}\.\d+/{pmcid}\.\d+\.json', k))
            if len(metadata) > 10:
                logs.append({'pmcid': pmcid, 'status': 'partial', 'reason': 'version_cap'})
            for key in metadata[:10]:
                try:
                    m = client.get(BUCKET + '/' + key)
                    if doi_key(m.get('doi')) != doi or m.get('pmcid') != pmcid:
                        raise ValueError('PMC metadata identity mismatch')
                    if m.get('is_retracted') is True:
                        logs.append({'source': key, 'status': 'deferred', 'reason': 'retracted'})
                        continue
                    loc = urlsplit(m.get('pdf_url') or '')
                    pdf_key = loc.path.lstrip('/')
                    if (loc.scheme != 's3' or loc.netloc != 'pmc-oa-opendata' or pdf_key not in keys
                            or not pdf_key.endswith('.pdf') or pdf_key.rsplit('/',1)[0] != key.rsplit('/',1)[0]):
                        raise ValueError('PDF absent from verified version listing')
                    manuscript = m.get('is_manuscript')
                    version = 'acceptedVersion' if manuscript is True else 'publishedVersion' if manuscript is False else 'unknown'
                    c = candidate(BUCKET + '/' + quote(pdf_key, safe='/'), 'pmc_cloud', BUCKET+'/'+key,
                                  True, version, m.get('license_code', ''))
                    c.update(pmcid=pmcid, pmc_version=m.get('version'), metadata_title=m.get('title'),
                             metadata_doi=doi, metadata_md5=(parse_qs(loc.query).get('md5') or [''])[0])
                    found.append(c)
                except (ApiError, ValueError, KeyError, TypeError) as exc:
                    logs.append({'source': key, 'status': 'error', 'reason': str(exc)})
        except (ApiError, ValueError, KeyError, TypeError, ET.ParseError) as exc:
            logs.append({'pmcid': pmcid, 'status': 'error', 'reason': str(exc)})
    return dedup_candidates(found), logs


class PdfLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.urls = []; self.href = ''; self.label = ''; self.dois = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'meta':
            if a.get('name', '').lower() == 'citation_pdf_url': self.urls.append(a.get('content', ''))
            if a.get('name', '').lower() == 'citation_doi': self.dois.append(doi_key(a.get('content')))
        if tag == 'a':
            self.href, self.label = a.get('href', ''), ''

    def handle_data(self, value):
        if self.href: self.label += value

    def handle_endtag(self, tag):
        if tag == 'a':
            if 'download pdf' in ' '.join(self.label.lower().split()): self.urls.append(self.href)
            self.href, self.label = '', ''


def publisher_locations(html, page_url, doi):
    """Parse host-fetched HTML, not arbitrary network URLs. Keep access unconfirmed."""
    if not https_url(page_url) or not doi_key(doi): raise ValueError('HTTPS page and DOI required')
    parser = PdfLinks(); parser.feed(html)
    if parser.dois and any(d != doi_key(doi) for d in parser.dois): raise ValueError('Page DOI mismatch')
    # Require explicit DOI metadata or the target DOI in the article page URL.
    from urllib.parse import unquote
    if not parser.dois and doi_key(doi) not in unquote(page_url).lower(): raise ValueError('Page identity unconfirmed')
    result = []
    for href in parser.urls:
        url = https_url(urljoin(page_url, href))
        # Host must separately verify off-site CDN links, never assume their authority.
        if url and urlsplit(url).hostname == urlsplit(page_url).hostname:
            c = candidate(url, 'publisher_page', page_url, False)
            if c: result.append(c)
    return dedup_candidates(result)


def partition_by_hosts(candidates, supported_hosts):
    """Host supplies domains verified from the live tool contract, not from this skill."""
    hosts = {h.lower() for h in supported_hosts}
    return {'supported': [c for c in candidates if urlsplit(c['url']).hostname in hosts],
            'unsupported': [c for c in candidates if urlsplit(c['url']).hostname not in hosts]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--doi', required=True); p.add_argument('--out', type=Path, required=True)
    p.add_argument('--html', type=Path); p.add_argument('--page-url')
    p.add_argument('--supported-host', action='append', default=[])
    a = p.parse_args()
    if a.out.exists(): p.error('Output exists; choose a new file')
    if bool(a.html) != bool(a.page_url): p.error('--html and --page-url are required together')
    a.out.parent.mkdir(parents=True, exist_ok=True)
    errors = []
    try:
        if a.html:
            candidates = publisher_locations(a.html.read_text(encoding='utf-8-sig'), a.page_url, a.doi)
        else:
            candidates, errors = pmc_locations(ApiClient(a.out.parent / (a.out.stem+'-metadata')), a.doi)
    except (ApiError, ValueError, KeyError, TypeError) as exc:
        candidates = []; errors.append({'status': 'error', 'reason': str(exc)})
    result = {'doi': doi_key(a.doi), 'candidates': candidates, 'errors': errors,
              'status': 'partial' if errors and candidates else 'failed' if errors else 'ok',
              'downloaded': False, 'zotero_saved': False,
              'capability': partition_by_hosts(candidates, a.supported_host) if a.supported_host else 'not_checked'}
    a.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
