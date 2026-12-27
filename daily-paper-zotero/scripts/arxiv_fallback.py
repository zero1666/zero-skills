"""Official arXiv RSS fallback when the search API transport is unavailable.

The RSS is a daily *announcement* feed, NOT a search endpoint. Only announcements
marked `new` qualify. Neither an announcement date nor an RSS item proves the
original submission date, peer review or PDF availability. No scraping, proxy,
account, mirror, or third-party key is used.
"""
from __future__ import annotations

import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import timezone

ATOM_ARXIV = 'http://arxiv.org/schemas/atom'
DC = 'http://purl.org/dc/elements/1.1/'
MAX_RSS = 16 * 1024 * 1024
# Explicit discipline mapping, not guesswork from the paper's topic.
DOMAIN_CATEGORIES = {
    'computer_science': ('cs',), 'nlp': ('cs.CL',),
    'computer_vision': ('cs.CV',), 'audio_speech': ('cs.SD', 'eess.AS'),
    'mathematics': ('math',), 'physics': ('physics',),
    'astronomy': ('astro-ph',), 'engineering': ('eess',),
    'materials': ('cond-mat.mtrl-sci',), 'chemistry': ('physics.chem-ph',),
    'earth_science': ('physics.geo-ph',), 'biology': ('q-bio',),
    'neuroscience': ('q-bio.NC',), 'economics': ('econ',),
}


def categories_for(config: dict) -> list[str]:
    explicit = config.get('categories') or []
    if explicit:
        cats = explicit
    else:
        opts = config.get('source_routing') or {}
        domains = opts.get('domains') or []
        try:
            # Aliases are validated and normalized by the existing router.
            import domain_routing
            _, canonical, unknown = domain_routing.validate_options(opts)
            if unknown:
                return []
            cats = [cat for domain in canonical for cat in DOMAIN_CATEGORIES.get(domain, ())]
        except (ValueError, KeyError, TypeError, ImportError):
            cats = []
    cats = list(dict.fromkeys(cats))
    if not cats or len(cats) > 8 or any(
        not isinstance(cat, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9.\-]*', cat)
        for cat in cats
    ):
        return []
    return cats


def rss_url(config: dict) -> str | None:
    cats = categories_for(config)
    if not cats:
        return None
    return 'https://rss.arxiv.org/rss/' + '+'.join(cats)


class RSSRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlsplit(newurl)
        if (u.scheme != 'https' or u.hostname not in {'rss.arxiv.org', 'export.arxiv.org'}
                or u.username or u.password or u.port or u.fragment
                or not u.path.startswith('/rss/')):
            raise ValueError('Refusing nonofficial arXiv RSS redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_rss(url: str) -> bytes:
    u = urllib.parse.urlsplit(url)
    if (u.scheme != 'https' or u.hostname != 'rss.arxiv.org' or
            not re.fullmatch(r'/rss/[A-Za-z0-9.\-]+(?:\+[A-Za-z0-9.\-]+)*', u.path) or
            u.query or u.fragment or u.username or u.password or u.port):
        raise ValueError('Not a supported official arXiv RSS URL')
    opener = urllib.request.build_opener(RSSRedirect())
    req = urllib.request.Request(url, headers={
        'User-Agent': 'daily-paper-zotero/1.9.0 (official RSS fallback; read-only)',
        'Accept': 'application/rss+xml, application/xml;q=0.9'
    })
    with opener.open(req, timeout=25) as response:
        raw = response.read(MAX_RSS + 1)
    if len(raw) > MAX_RSS:
        raise ValueError('Official RSS response too large')
    return raw


def parse_rss(raw: bytes) -> tuple[list[dict], int, int]:
    """Returns (valid-new-entries, total-feed-items, rejected-items)."""
    if len(raw) > MAX_RSS or re.search(br'<!DOCTYPE|<!ENTITY', raw, re.I):
        raise ValueError('Unsafe/oversized RSS XML')
    root = ET.fromstring(raw)
    if root.tag != 'rss' or root.attrib.get('version') != '2.0':
        raise ValueError('Not official RSS 2.0 structure')
    channel = root.find('channel')
    if channel is None:
        raise ValueError('Missing RSS channel')
    items = channel.findall('item')
    from daily import arxiv_id  # import here to avoid circular module imports
    from sources import text
    out = []
    for item in items:
        a_type = (item.findtext(f'{{{ATOM_ARXIV}}}announce_type') or '').strip().lower()
        if a_type != 'new':  # replacements and cross-lists are NOT new original papers
            continue
        title = text(item.findtext('title') or '')
        url = (item.findtext('link') or '').strip()
        try:
            # Only recognize canonical arXiv abstract URLs, not random RSS links.
            u = urllib.parse.urlsplit(url)
            if (u.scheme != 'https' or u.hostname not in {'arxiv.org', 'www.arxiv.org'}
                    or not u.path.startswith('/abs/') or u.query or u.fragment):
                continue
            base, version = arxiv_id(url)
            if version is not None and version != 1:
                continue
            stamp = parsedate_to_datetime((item.findtext('pubDate') or '').strip())
            if stamp is None or stamp.tzinfo is None:
                continue
            stamp = stamp.astimezone(timezone.utc).isoformat()
        except (ValueError, TypeError, IndexError):
            continue
        description = text(item.findtext('description') or '')
        if 'Abstract:' in description:
            description = description.split('Abstract:', 1)[1].strip()
        creator = text(item.findtext(f'{{{DC}}}creator') or '')
        authors = [part.strip() for part in creator.split(',') if part.strip()]
        if not title or not description:
            continue
        cats = [text(x.text or '') for x in item.findall('category') if text(x.text or '')]
        paper = {
            'arxiv_id': base + ('v1' if version == 1 else ''), 'base_id': base,
            'version': version, 'title': title, 'authors': authors,
            'abstract': description, 'published': stamp, 'updated': stamp,
            'categories': cats,
            'url': 'https://arxiv.org/abs/' + base,
            'pdf_url': 'https://arxiv.org/pdf/' + base,
            'related_published_doi': text(item.findtext(f'{{{ATOM_ARXIV}}}DOI') or ''),
            'journal_reference': text(item.findtext(f'{{{ATOM_ARXIV}}}journal_reference') or ''),
            'source_kind': 'arxiv_rss_announcement',
            'date_basis': 'arxiv_first_announcement_not_submission',
            'announcement_type': a_type, 'original_submission_date_verified': False,
            'publication_status_verified': False,
        }
        out.append(paper)
    # Multiple category listings can repeat an ID. Keep one per arXiv base ID.
    unique = {p['base_id']: p for p in out}
    return list(unique.values()), len(items), len(items) - len(unique)


def eligible_rss_fallback_error(exc: Exception) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in {403, 408, 429, 500, 502, 503, 504}
    return isinstance(exc, (urllib.error.URLError, ConnectionError, TimeoutError))
