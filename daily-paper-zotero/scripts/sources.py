"""Bounded public metadata adapters. Never downloads PDFs or calls Zotero/LLMs.

Crossref: journal/proceedings records by publication date.
Europe PMC (optional): biomedical publication/preprint records by FIRST_PDATE.
Every API response is untrusted input. A record is NOT proof of peer review,
PDF availability, or correctness. The host must verify the selected identity.
"""
from __future__ import annotations

import copy
import ipaddress
import json
import re
import socket
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Any, Callable

import today_policy

CROSSREF_API = "https://api.crossref.org/works"
EPMC_API = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
OPENALEX_API = "https://api.openalex.org/works"
PUBMED_SEARCH_API = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_FETCH_API = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
SEMANTIC_SCHOLAR_API = "https://api.semanticscholar.org/graph/v1/paper/search"
ROUTED_ONLY_SOURCES = ("pubmed", "semantic_scholar")
SOURCES = ("arxiv", "crossref", "europepmc", "openalex")
MAX_RESPONSE = 16 * 1024 * 1024


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.ignored = 0

    def handle_starttag(self, tag, attrs):
        if tag.lower() in {"script", "style"}:
            self.ignored += 1
        elif tag.lower() in {"p", "jats:p", "br", "title", "jats:title", "sec", "jats:sec"}:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag.lower() in {"script", "style"}:
            self.ignored = max(0, self.ignored - 1)
        elif tag.lower() in {"p", "jats:p", "title", "jats:title", "sec", "jats:sec"}:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.ignored:
            self.parts.append(data)


def text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    p = _Text()
    p.feed(value)
    p.close()
    return " ".join("".join(p.parts).split())


def normalize_doi(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    v = value.strip()
    if v.lower().startswith(("https://", "http://")):
        u = urllib.parse.urlsplit(v)
        if u.hostname not in {"doi.org", "dx.doi.org", "www.doi.org"} or u.username or u.password or u.port or u.query or u.fragment:
            return ""
        v = urllib.parse.unquote(u.path.lstrip("/"))
    v = re.sub(r"^doi:\s*", "", v, flags=re.I)
    if re.fullmatch(r"10\.\d{4,9}/[^\s\x00-\x1f\x7f]+", v):
        return v.lower()
    return ""


def safe_link(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    try:
        u = urllib.parse.urlsplit(value.strip())
        if (u.scheme not in {"https", "http"} or not u.hostname or u.username or u.password or u.port
                or u.hostname.lower() == "localhost" or u.hostname.lower().endswith((".local", ".localhost"))):
            return ""
        try:
            if not ipaddress.ip_address(u.hostname).is_global:
                return ""
        except ValueError:
            pass
        return value.strip()
    except ValueError:
        return ""


def doi_url(doi: str) -> str:
    return "https://doi.org/" + urllib.parse.quote(doi, safe="/")


def date_parts(value: Any) -> tuple[str, str]:
    """Preserve date precision: never manufacture a day from a year/month."""
    try:
        parts = value["date-parts"][0]
        if not 1 <= len(parts) <= 3 or any(type(x) is not int for x in parts):
            return "", "unknown"
        if len(parts) == 3:
            return date(*parts).isoformat(), "day"
        if len(parts) == 2:
            date(parts[0], parts[1], 1)
            return f"{parts[0]:04d}-{parts[1]:02d}", "month"
        date(parts[0], 1, 1)
        return f"{parts[0]:04d}", "year"
    except (KeyError, TypeError, IndexError, ValueError):
        return "", "unknown"


def crossref_date(item: dict) -> tuple[str, str, str]:
    # Prefer actual online/print dates to registration/indexing or synthesized dates.
    real = [(key, *date_parts(item.get(key))) for key in ("published-online", "published-print")]
    real = [x for x in real if x[1]]
    fallback = [(key, *date_parts(item.get(key))) for key in ("published", "issued")]
    values = real or [x for x in fallback if x[1]]
    if not values:
        return "", "unknown", "missing"
    key, value, precision = min(values, key=lambda x: x[1])
    return value, precision, key


def _json(raw: bytes) -> dict:
    if len(raw) > MAX_RESPONSE:
        raise ValueError("Metadata response too large")
    d = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(d, dict):
        raise ValueError("Expected a JSON response object")
    return d


def _first(values: Any) -> str:
    return text(values[0]) if isinstance(values, list) and values else ""


def _identity_fields(p: dict) -> dict:
    """Compute canonical keys; arXiv uses its original history key for compatibility."""
    if p.get("arxiv_id"):
        p.update(paper_id="arxiv:" + p["base_id"], identifier_type="arxiv", identifier="arXiv:" + p["base_id"])
    elif p.get("doi"):
        p.update(paper_id="doi:" + p["doi"], base_id="doi:" + p["doi"], identifier_type="doi", identifier=p["doi"])
    elif p.get("pmid"):
        p.update(paper_id="pmid:" + p["pmid"], base_id="pmid:" + p["pmid"], identifier_type="pmid", identifier="PMID: " + p["pmid"])
    else:
        raise ValueError("A supported paper identifier is required")
    p.setdefault("publication_status_verified", False)
    p.setdefault("abstract_source", (p.get("sources") or ["arxiv"])[0])
    p["abstract_status"] = "available" if p.get("abstract") else "missing"
    p["dedup_aliases"] = sorted(aliases(p))
    return p


def arxiv_record(p: dict) -> dict:
    p = dict(p)
    p.setdefault("sources", ["arxiv"])
    p.setdefault("record_type", "preprint")
    p.setdefault("date_basis", "first_submission")
    p.setdefault("date_precision", "second")
    p.setdefault("venue", "arXiv")
    return _identity_fields(p)


def aliases(p: dict) -> set[str]:
    a: set[str] = set()
    if p.get("arxiv_id") or p.get("source_kind") == "arxiv_record":
        if p.get("base_id"):
            a.add("arxiv:" + p["base_id"])
        # A journal DOI is only a relation, never an identity alias for a preprint.
        return a
    d = normalize_doi(p.get("doi"))
    if d:
        a.add("doi:" + d)
    pmid = str(p.get("pmid", ""))
    if re.fullmatch(r"[1-9]\d*", pmid):
        a.add("pmid:" + pmid)
    if not a and str(p.get("base_id", "")).startswith(("doi:", "pmid:")):
        a.add(p["base_id"])
    return a


def parse_crossref(raw: bytes) -> tuple[list[dict], int | None, int]:
    data = _json(raw)
    if data.get("status") != "ok" or not isinstance(data.get("message"), dict) or not isinstance(data["message"].get("items"), list):
        raise ValueError("Invalid Crossref works response")
    items = data["message"]["items"]
    out = []
    for item in items:
        if not isinstance(item, dict) or item.get("type") not in {"journal-article", "proceedings-article"}:
            continue
        doi, title = normalize_doi(item.get("DOI")), _first(item.get("title"))
        if not doi or not title:
            continue
        published, precision, basis = crossref_date(item)
        authors = []
        for author in item.get("author") or []:
            if isinstance(author, dict):
                name = text(author.get("name")) or " ".join(filter(None, (text(author.get("given")), text(author.get("family")))))
                if name:
                    authors.append(name)
        related = []
        relations = item.get("relation") or {}
        if isinstance(relations, dict):
            for relation_type in ("has-preprint", "is-preprint-of", "is-version-of", "has-version"):
                for r in relations.get(relation_type) or []:
                    if isinstance(r, dict) and r.get("id-type") == "doi" and normalize_doi(r.get("id")):
                        related.append("doi:" + normalize_doi(r["id"]))
        pdf_links = [safe_link(x.get("URL")) for x in item.get("link") or []
                     if isinstance(x, dict) and x.get("content-type") == "application/pdf"]
        updates = [u for u in item.get("update-to", []) if isinstance(u, dict)] if isinstance(item.get("update-to", []), list) else []
        risk_flags = []
        for u in updates:
            kind = str(u.get("type", "")).lower().replace("_", "-")
            if "retract" in kind: risk_flags.append("retraction")
            elif "withdraw" in kind: risk_flags.append("withdrawal")
            elif "concern" in kind: risk_flags.append("expression_of_concern")
            elif "correct" in kind or "errat" in kind: risk_flags.append("correction")
        p = {"doi": doi, "title": title, "authors": authors, "abstract": text(item.get("abstract")),
             "published": published, "date_precision": precision, "date_basis": basis,
             "url": doi_url(doi), "pdf_url": next((u for u in pdf_links if u), ""),
             "venue": _first(item.get("container-title")), "publisher": text(item.get("publisher")),
             "record_type": item["type"], "source_kind": "crossref_record", "sources": ["crossref"],
             "related_paper_ids": related, "publication_status_verified": False,
             "risk_flags": sorted(set(risk_flags)),
             "publication_updates": [{"type": u.get("type"), "doi": normalize_doi(u.get("DOI"))} for u in updates]}
        out.append(_identity_fields(p))
    total = data["message"].get("total-results")
    return out, total if type(total) is int else None, len(items) - len(out)


def parse_europepmc(raw: bytes) -> tuple[list[dict], int | None, int]:
    data = _json(raw)
    if data.get("error") or not isinstance(data.get("resultList"), dict) or not isinstance(data["resultList"].get("result"), list):
        raise ValueError("Invalid Europe PMC search response")
    items = data["resultList"]["result"]
    out = []
    for item in items:
        if not isinstance(item, dict) or item.get("source") not in {"MED", "PMC", "PPR"}:
            continue
        title, doi = text(item.get("title")), normalize_doi(item.get("doi"))
        pmid = str(item.get("pmid") or (item.get("id", "") if item.get("source") == "MED" else ""))
        if not re.fullmatch(r"[1-9]\d*", pmid):
            pmid = ""
        if not title or not (doi or pmid):
            continue
        authors = [text(a.get("fullName")) or text(a.get("collectiveName"))
                   for a in (item.get("authorList") or {}).get("author", []) if isinstance(a, dict)]
        types = (item.get("pubTypeList") or {}).get("pubType", [])
        is_preprint = item.get("source") == "PPR" or any("preprint" in str(t).lower() for t in types)
        published = str(item.get("firstPublicationDate") or "")
        precision = "unknown"
        try:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", published):
                date.fromisoformat(published)
                precision = "day"
        except ValueError:
            published = ""
        jid = item.get("journalInfo") or {}
        journal = (jid.get("journal") or {}) if isinstance(jid, dict) else {}
        links = (item.get("fullTextUrlList") or {}).get("fullTextUrl", [])
        pdf_links = [safe_link(x.get("url")) for x in links
                     if isinstance(x, dict) and str(x.get("documentStyle", "")).lower() == "pdf"]
        risk_flags = []
        for t in types:
            kind = str(t).lower()
            if "retract" in kind: risk_flags.append("retraction")
            elif "withdraw" in kind: risk_flags.append("withdrawal")
            elif "expression of concern" in kind: risk_flags.append("expression_of_concern")
            elif "erratum" in kind or "correction" in kind: risk_flags.append("correction")
        p = {"doi": doi, "pmid": pmid, "pmcid": str(item.get("pmcid") or ""), "title": title,
             "authors": [a for a in authors if a], "abstract": text(item.get("abstractText")),
             "published": published, "date_precision": precision, "date_basis": "firstPublicationDate",
             "url": doi_url(doi) if doi else "https://pubmed.ncbi.nlm.nih.gov/" + pmid + "/",
             "pdf_url": next((u for u in pdf_links if u), ""), "venue": text(journal.get("title")),
             "record_type": "preprint" if is_preprint else "publication-record", "publication_types": types,
             "source_kind": "europepmc_record", "sources": ["europepmc"],
             "europepmc_source": item["source"], "europepmc_id": str(item.get("id") or ""),
             "risk_flags": sorted(set(risk_flags)), "publication_status_verified": False}
        out.append(_identity_fields(p))
    total = data.get("hitCount")
    return out, total if type(total) is int else None, len(items) - len(out)


def _openalex_abstract(value: Any) -> str:
    """Rebuild bounded text from OpenAlex's positional inverted index."""
    if not isinstance(value, dict) or len(value) > 4000:
        return ""
    positions: dict[int, str] = {}
    for word, offsets in value.items():
        if not isinstance(word, str) or len(word) > 100 or not isinstance(offsets, list):
            return ""
        for index in offsets:
            if type(index) is not int or not 0 <= index < 6000 or index in positions:
                return ""
            positions[index] = word
    if not positions or max(positions) > 4000 or len(positions) > 4000:
        return ""
    # Refuse sparse / malformed indexes rather than inventing word positions.
    if len(positions) != max(positions) + 1:
        return ""
    return " ".join(positions[i] for i in range(len(positions)))


def parse_openalex(raw: bytes) -> tuple[list[dict], int | None, int]:
    """Only DOI/PMID-backed works with explicit dates; not proof of publication status."""
    data = _json(raw)
    if not isinstance(data.get("results"), list) or not isinstance(data.get("meta"), dict):
        raise ValueError("Invalid OpenAlex works response")
    rows = data["results"]
    papers = []
    for item in rows:
        if not isinstance(item, dict) or item.get("type") not in {"article", "preprint"}:
            continue
        ids = item.get("ids") if isinstance(item.get("ids"), dict) else {}
        doi = normalize_doi(item.get("doi") or ids.get("doi"))
        pmid_url = ids.get("pmid")
        pmid = ""
        if isinstance(pmid_url, str):
            match = re.fullmatch(r"https://pubmed\.ncbi\.nlm\.nih\.gov/([1-9]\d*)/?", pmid_url)
            if match:
                pmid = match.group(1)
        title = text(item.get("title") or item.get("display_name"))
        published = item.get("publication_date", "")
        try:
            if not isinstance(published, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", published):
                continue
            date.fromisoformat(published)
        except ValueError:
            continue
        if not title or not (doi or pmid):
            continue
        location = item.get("primary_location") if isinstance(item.get("primary_location"), dict) else {}
        journal = location.get("source") if isinstance(location.get("source"), dict) else {}
        # Repository-first results may be unreviewed manuscripts even when typed article.
        is_preprint = item["type"] == "preprint" or journal.get("type") == "repository"
        authors = []
        for auth in (item.get("authorships") or []):
            if isinstance(auth, dict):
                author = auth.get("author") or {}
                name = text(auth.get("raw_author_name")) or (text(author.get("display_name")) if isinstance(author, dict) else "")
                if name:
                    authors.append(name)
        oa = item.get("best_oa_location") if isinstance(item.get("best_oa_location"), dict) else {}
        pdf = safe_link(oa.get("pdf_url")) if oa.get("is_oa") is True else ""
        p = {"doi": doi, "pmid": pmid, "title": title, "authors": authors,
             "abstract": _openalex_abstract(item.get("abstract_inverted_index")),
             "published": published, "date_precision": "day", "date_basis": "openalex_publication_date",
             "url": doi_url(doi) if doi else "https://pubmed.ncbi.nlm.nih.gov/" + pmid + "/",
             "pdf_url": pdf, "venue": text(journal.get("display_name")),
             "record_type": "preprint" if is_preprint else "publication-record",
             "source_kind": "openalex_record", "sources": ["openalex"],
             "openalex_id": safe_link(item.get("id")), "openalex_type": item["type"],
             "publication_status_verified": False}
        papers.append(_identity_fields(p))
    total = data["meta"].get("count")
    return papers, total if type(total) is int else None, len(rows) - len(papers)



def parse_pubmed_search(raw: bytes) -> tuple[list[str], int | None]:
    data = _json(raw)
    body = data.get("esearchresult")
    if not isinstance(body, dict) or not isinstance(body.get("idlist"), list):
        raise ValueError("Invalid PubMed ESearch response")
    ids = body["idlist"]
    if any(not isinstance(x, str) or not re.fullmatch(r"[1-9]\d*", x) for x in ids) or len(ids) > 60:
        raise ValueError("Invalid PubMed identifier list")
    count = body.get("count")
    return ids, int(count) if isinstance(count, str) and count.isdigit() else None


def _node_text(node: ET.Element | None) -> str:
    if node is None:
        return ""
    return text(" ".join(node.itertext()))


def _pubmed_day(article: ET.Element) -> tuple[str, str]:
    # Prefer explicit article publication day; indexing, revised dates, and PMID history
    # are not a reliable substitute for original publication date.
    for parent in (article.findall(".//Article/ArticleDate"), article.findall(".//Journal/JournalIssue/PubDate")):
        for node in parent:
            y, m, d = (_node_text(node.find(k)) for k in ("Year", "Month", "Day"))
            if not (y and m and d):
                continue
            try:
                month = int(m) if m.isdigit() else datetime.strptime(m[:3], "%b").month
                stamp = date(int(y), month, int(d)).isoformat()
                return stamp, "article_publication_date"
            except ValueError:
                continue
    return "", "missing_day_publication_date"


def parse_pubmed_fetch(raw: bytes) -> tuple[list[dict], int | None, int]:
    if len(raw) > MAX_RESPONSE or re.search(br'<!DOCTYPE|<!ENTITY', raw, re.I):
        raise ValueError("Unsafe or oversized PubMed XML response")
    root = ET.fromstring(raw)
    if root.tag != 'PubmedArticleSet':
        raise ValueError("Invalid PubMed EFetch response")
    articles = root.findall('PubmedArticle')
    papers = []
    for node in articles:
        pmid = _node_text(node.find('./MedlineCitation/PMID'))
        title = _node_text(node.find('./MedlineCitation/Article/ArticleTitle'))
        published, basis = _pubmed_day(node)
        if not (re.fullmatch(r'[1-9]\d*', pmid) and title and published):
            continue
        doi = ''
        for item in node.findall('.//PubmedData/ArticleIdList/ArticleId'):
            if item.attrib.get('IdType') == 'doi':
                doi = normalize_doi(_node_text(item))
                if doi:
                    break
        abst = ' '.join(_node_text(x) for x in node.findall('.//Article/Abstract/AbstractText'))
        authors = []
        for author in node.findall('.//Article/AuthorList/Author'):
            name = ' '.join(filter(None, (_node_text(author.find('ForeName')), _node_text(author.find('LastName')))))
            name = name or _node_text(author.find('CollectiveName'))
            if name:
                authors.append(name)
        pub_types = [_node_text(n) for n in node.findall('.//Article/PublicationTypeList/PublicationType')]
        is_preprint = any('preprint' in t.lower() for t in pub_types)
        p = dict(pmid=pmid, doi=doi, title=title, authors=authors, abstract=abst,
                 published=published, date_precision='day', date_basis=basis,
                 url='https://pubmed.ncbi.nlm.nih.gov/' + pmid + '/', pdf_url='',
                 venue=_node_text(node.find('.//Article/Journal/Title')),
                 record_type='preprint' if is_preprint else 'publication-record',
                 source_kind='pubmed_record', sources=['pubmed'],
                 publication_status_verified=False, publication_types=pub_types)
        papers.append(_identity_fields(p))
    return papers, len(articles), len(articles)-len(papers)


def parse_semantic_scholar(raw: bytes) -> tuple[list[dict], int | None, int]:
    data = _json(raw)
    if not isinstance(data.get('data'), list):
        raise ValueError('Invalid Semantic Scholar paper search response')
    rows = data['data']
    papers = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        ex = item.get('externalIds') if isinstance(item.get('externalIds'), dict) else {}
        doi = normalize_doi(ex.get('DOI'))
        pmid = str(ex.get('PubMed') or '')
        if not re.fullmatch(r'[1-9]\d*', pmid):
            pmid = ''
        title = text(item.get('title'))
        published = item.get('publicationDate')
        try:
            if not isinstance(published, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', published):
                continue
            date.fromisoformat(published)
        except ValueError:
            continue
        # Require a cross-provider identifier: S2 paperId alone may not be
        # sufficient to resolve an accurate Zotero bibliographic record.
        if not title or not (doi or pmid):
            continue
        types = item.get('publicationTypes') if isinstance(item.get('publicationTypes'), list) else []
        venue = text(item.get('venue'))
        # No publication type or venue verification: classify no venue as preprint.
        is_preprint = not venue or any('preprint' in str(x).lower() for x in types)
        pdf = item.get('openAccessPdf') if isinstance(item.get('openAccessPdf'), dict) else {}
        authors = [text(a.get('name')) for a in (item.get('authors') or []) if isinstance(a, dict)]
        papers.append(_identity_fields(dict(doi=doi, pmid=pmid, title=title, authors=[a for a in authors if a],
              abstract=text(item.get('abstract')), published=published, date_precision='day',
              date_basis='semantic_scholar_publication_date', url=doi_url(doi) if doi else 'https://pubmed.ncbi.nlm.nih.gov/'+pmid+'/',
              pdf_url=safe_link(pdf.get('url')), venue=venue, record_type='preprint' if is_preprint else 'publication-record',
              source_kind='semantic_scholar_record', sources=['semantic_scholar'],
              semantic_scholar_id=str(item.get('paperId') or ''),
              publication_status_verified=False, publication_types=types)))
    total = data.get('total')
    return papers, total if type(total) is int else None, len(rows)-len(papers)


def in_window(p: dict, now: datetime, days: int) -> bool:
    now = now.astimezone(timezone.utc)
    start = now - timedelta(days=days)
    try:
        if p.get("date_precision") == "second":
            published = datetime.fromisoformat(p["published"].replace("Z", "+00:00"))
            return published.tzinfo is not None and start <= published <= now
        if p.get("date_precision") == "day":
            return start.date() <= date.fromisoformat(p["published"]) <= now.date()
    except (ValueError, KeyError, TypeError):
        pass
    return False


def title_key(title: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", title).casefold() if c.isalnum())


def lexical_relevance(title: str, abstract: str, query: str) -> dict:
    """Expose literal query-term evidence for host review, never an eligibility score."""
    terms = list(dict.fromkeys(re.findall(r"\w+", unicodedata.normalize("NFKC", query).casefold())))
    title_words = set(re.findall(r"\w+", unicodedata.normalize("NFKC", title).casefold()))
    abstract_words = set(re.findall(r"\w+", unicodedata.normalize("NFKC", abstract).casefold()))
    return {"query": query, "title_matches": [term for term in terms if term in title_words],
            "abstract_matches": [term for term in terms if term in abstract_words]}


def merge_records(papers: list[dict]) -> list[dict]:
    """Merge only shared identifiers, NOT fuzzy titles or different versions."""
    groups: list[dict] = []
    # DOI-backed records first, so a PubMed-only duplicate can keep a DOI primary key.
    for incoming in sorted(papers, key=lambda p: (not bool(p.get("doi")), p["paper_id"])):
        p = copy.deepcopy(incoming)
        p.setdefault('date_evidence', [{k: p.get(k) for k in
                     ('sources', 'published', 'date_precision', 'date_basis', 'url')}])
        parsed_date = today_policy.publication_date(p)
        if p.get('date_precision') == 'second' and parsed_date is not None:
            p['published'] = parsed_date.isoformat()
        if p.get("lexical_relevance"):
            p.setdefault("lexical_relevance_signals", [p["lexical_relevance"]])
        matches = [old for old in groups if aliases(old) & aliases(p)]
        if not matches:
            groups.append(p)
            continue
        old = matches[0]
        for evidence in p['date_evidence']:
            if evidence not in old['date_evidence']:
                old['date_evidence'].append(evidence)
        if p.get('host_evidence'):
            old.setdefault('host_evidence', []).extend(p['host_evidence'])
        signals = old.setdefault("lexical_relevance_signals", [])
        for signal in p.get("lexical_relevance_signals", []):
            if signal not in signals:
                signals.append(signal)
        old.setdefault("provenance", [{k: old.get(k) for k in ("sources", "title", "published", "date_precision", "date_basis", "url", "abstract_source")}])
        old["provenance"].append({k: p.get(k) for k in ("sources", "title", "published", "date_precision", "date_basis", "url", "abstract_source")})
        host_type_conflict = (bool(old.get('host_evidence') or p.get('host_evidence'))
                              and (old.get('record_type') == 'preprint') != (p.get('record_type') == 'preprint'))
        if host_type_conflict or len(matches) > 1 or title_key(old["title"]) != title_key(p["title"]) or (old.get("doi") and p.get("doi") and old["doi"] != p["doi"]):
            old["identity_conflict"] = True
            old["identity_conflict_note"] = "Shared identifier has conflicting metadata; do not auto-select before resolution."
            continue
        old["sources"] = sorted(set(old["sources"] + p["sources"]))
        old["risk_flags"] = sorted(set(old.get("risk_flags", [])) | set(p.get("risk_flags", [])))
        old["related_paper_ids"] = sorted(set(old.get("related_paper_ids", [])) | set(p.get("related_paper_ids", [])))
        # 同精度按真实值比较；不同精度不臆造时区或日，窗口判断使用全部证据。
        old_date = today_policy.publication_date(old)
        new_date = today_policy.publication_date(p)
        if new_date is not None and (old_date is None or (
                p.get('date_precision') == old.get('date_precision') and new_date < old_date)):
            old['published'], old['date_precision'], old['date_basis'] = p['published'], p['date_precision'], p['date_basis']
        # Do not combine numbers/results across conflicting abstracts. Keep each origin.
        if not old.get("abstract") and p.get("abstract"):
            old["abstract"], old["abstract_source"] = p["abstract"], p["abstract_source"]
        for key in ("pmid", "pmcid", "pdf_url", "venue"):
            if not old.get(key) and p.get(key):
                old[key] = p[key]
        if not old.get("authors") and p.get("authors"):
            old["authors"] = p["authors"]
        _identity_fields(old)
    # Record relations for host identity review; do not silently select a different version.
    for p in groups:
        related = set(p.get("related_paper_ids", []))
        d = normalize_doi(p.get("related_published_doi"))
        if d:
            related.add("doi:" + d)
        p["related_paper_ids"] = sorted(related)
    for p in groups:
        related = set(p.get("related_paper_ids", []))
        p["possible_duplicate_paper_ids"] = [q["paper_id"] for q in groups if q is not p
            and (q["paper_id"] in related or p["paper_id"] in q.get("related_paper_ids", [])
                 or (title_key(p["title"]) and title_key(p["title"]) == title_key(q["title"])))]
    return groups


def split_budget(total: int, count: int) -> list[int]:
    return [total // count + (i < total % count) for i in range(count)]


def focused_queries(queries: list[str]) -> list[str]:
    """Translate the legacy catch-all phrase into specific paper-title searches."""
    result = []
    for query in queries:
        if " ".join(query.casefold().split()) == "audio recognition classification":
            result.extend(("audio classification", "sound event detection", "acoustic scene classification"))
        else:
            result.append(query)
    return list(dict.fromkeys(result))


def request_plan(config: dict, now: datetime, arxiv_query: Callable) -> list[dict]:
    zone = config.get("timezone", today_policy.DEFAULT_TIMEZONE)
    days = 1 if config.get("date_mode", "today") == "today" else config.get("lookback_days", 3)
    window_start, window_end = today_policy.window_bounds(now, zone, days)
    start = today_policy.local_now(window_start, zone).date().isoformat()
    end = today_policy.local_now(window_end, zone).date().isoformat()
    plan = []
    queries = focused_queries(config["search_queries"])
    budgets = split_budget(config["candidate_limit"], len(config["sources"]))
    for source, budget in zip(config["sources"], budgets):
        if not budget:
            continue
        if source == "arxiv":
            url, query = arxiv_query({**config, "candidate_limit": budget}, now)
            plan.append(dict(source=source, url=url, query=query, budget=budget, record_type="preprint"))
        elif source == "crossref":
            combinations = [(q, t) for q in queries for t in ("journal-article", "proceedings-article")]
            for (query, kind), n in zip(combinations, split_budget(budget, len(combinations))):
                if not n:
                    continue
                params = {"query.title": query, "filter": f"type:{kind},from-pub-date:{start},until-pub-date:{end}",
                          "rows": n, "sort": "relevance", "order": "desc"}
                plan.append(dict(source=source, url=CROSSREF_API + "?" + urllib.parse.urlencode(params), query=query, budget=n, record_type=kind))
        elif source == "europepmc":
            for q, n in zip(queries, split_budget(budget, len(queries))):
                if not n:
                    continue
                # Literal phrase query prevents config text escaping our source/date bounds.
                phrase = q.replace('"', ' ').replace('\\', ' ')
                query = f'(TITLE_ABS:"{phrase}") AND (SRC:MED OR SRC:PMC OR SRC:PPR) AND FIRST_PDATE:[{start} TO {end}]'
                params = {"query": query, "resultType": "core", "format": "json", "pageSize": n, "cursorMark": "*"}
                plan.append(dict(source=source, url=EPMC_API + "?" + urllib.parse.urlencode(params), query=query, budget=n, record_type="publication/preprint"))
        elif source == "openalex":
            for q, n in zip(queries, split_budget(budget, len(queries))):
                if not n:
                    continue
                params = {"search": q,
                          "filter": f"from_publication_date:{start},to_publication_date:{end},type:article|preprint",
                          "per_page": n}
                plan.append(dict(source=source, url=OPENALEX_API + "?" + urllib.parse.urlencode(params),
                                 query=q, budget=n, record_type="article/preprint"))
    return plan


class ApiRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, host: str):
        super().__init__()
        self.host = host

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlsplit(newurl)
        if u.scheme != "https" or u.hostname != self.host or u.username or u.password or u.port:
            raise ValueError("Refusing API redirect outside the official host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def failure_category(exc: BaseException) -> str:
    """Stable error category for readers; never turn a transport error into zero matches."""
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 429:
            return 'rate_limited'
        if exc.code in {401, 403}:
            return 'access_denied'
        if 500 <= exc.code <= 599:
            return 'server_unavailable'
        return 'http_error'
    reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    if isinstance(reason, socket.gaierror) or 'name resolution' in str(reason).lower() or 'resolve host' in str(reason).lower():
        return 'dns_resolution_failed'
    if isinstance(reason, (TimeoutError, socket.timeout)) or 'timed out' in str(reason).lower():
        return 'connection_timeout'
    if isinstance(exc, (ConnectionError, urllib.error.URLError, OSError)):
        return 'network_error'
    if isinstance(exc, (ValueError, ET.ParseError)):
        return 'invalid_response'
    return 'unexpected_error'


def download_json(url: str, attempts: list[int] | None = None) -> bytes:
    u = urllib.parse.urlsplit(url)
    allowed = {
        'api.crossref.org': {'/works'},
        'www.ebi.ac.uk': {'/europepmc/webservices/rest/search'},
        'api.openalex.org': {'/works'},
        'eutils.ncbi.nlm.nih.gov': {'/entrez/eutils/esearch.fcgi', '/entrez/eutils/efetch.fcgi'},
        'api.semanticscholar.org': {'/graph/v1/paper/search'},
    }
    if (u.scheme != 'https' or u.hostname not in allowed or u.path not in allowed.get(u.hostname, set())
            or u.username or u.password or u.port or u.fragment):
        raise ValueError('Not an allowed metadata API URL')
    opener = urllib.request.build_opener(ApiRedirect(u.hostname))
    headers = {'User-Agent': 'daily-paper-zotero/1.9.0 (public bibliographic metadata)',
               'Accept': 'application/xml' if u.path.endswith('/efetch.fcgi') else 'application/json'}
    request = urllib.request.Request(url, headers=headers)
    for attempt in range(2):
        if attempts is not None:
            attempts.append(attempt + 1)
        try:
            with opener.open(request, timeout=25) as response:
                raw = response.read(MAX_RESPONSE + 1)
                if len(raw) > MAX_RESPONSE:
                    raise ValueError("Metadata response too large")
                return raw
        except urllib.error.HTTPError as exc:
            if exc.code not in {429, 502, 503, 504} or attempt == 1:
                raise
            retry = exc.headers.get("Retry-After", "") if exc.headers else ""
            time.sleep(min(60, max(5, int(retry))) if retry.isdigit() else 5)
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            if attempt == 1:
                raise
            time.sleep(5)
    raise RuntimeError("Unreachable retry state")


def collect(config: dict, now: datetime, arxiv_query: Callable, arxiv_parser: Callable,
            arxiv_download: Callable, fixtures: dict | None = None,
            planned_requests: list[dict] | None = None) -> tuple[list[dict], list[dict]]:
    """Serial, bounded calls. fixtures means NO network, even for omitted sources."""
    plan = request_plan(config, now, arxiv_query) if planned_requests is None else planned_requests
    if planned_requests is not None:
        if (sum(r['budget'] for r in plan) > min(60, config['candidate_limit'])
                or any(r['source'] not in (*SOURCES, *ROUTED_ONLY_SOURCES) or r.get('execution') != 'implemented_api'
                       or type(r['budget']) is not int or r['budget'] < 1 for r in plan)):
            raise ValueError('无效或超预算的路由 API 请求计划')
    records: list[dict] = []
    logs: list[dict] = []
    last_request: dict[str, float] = {}
    indexes: dict[str, int] = {}
    cached_rss: dict[str, bytes] = {}
    for req in plan:
        source = req["source"]
        log = {**req, "api_total_results": None, "parsed_count": 0, "skipped_invalid_or_unsupported": 0,
               "attempts": 0}
        try:
            if fixtures is not None:
                values = fixtures.get(source, [])
                index = indexes.get(source, 0)
                indexes[source] = index + 1
                if index >= len(values):
                    log["status"] = "fixture_not_supplied"
                    logs.append(log)
                    continue
                raw = values[index]
                log["attempts"] = 1
                if isinstance(raw, Exception):
                    raise raw
            else:
                # No burst requests to any one metadata provider.
                wait = max(0, (3.0 if source == "arxiv" else 1.0) - (time.monotonic() - last_request.get(source, 0)))
                if wait:
                    time.sleep(wait)
                last_request[source] = time.monotonic()
                if source == "arxiv":
                    # arXiv Search API first; if its *transport* fails, try the
                    # official subject RSS (never a random mirror/scraper).
                    # A malformed API response is NOT silently replaced.
                    log["attempts"] = 1
                    try:
                        raw = arxiv_download(req["url"])
                        log['arxiv_transport'] = 'search_api'
                    except (OSError, ConnectionError, TimeoutError) as primary_error:
                        import arxiv_fallback
                        fallback_url = arxiv_fallback.rss_url(config)
                        log['arxiv_primary_failure'] = {
                            'error_type': type(primary_error).__name__,
                            'http_code': getattr(primary_error, 'code', None),
                        }
                        if not arxiv_fallback.eligible_rss_fallback_error(primary_error) or not fallback_url:
                            log['arxiv_fallback'] = 'not_available_no_category_or_nontransport_failure'
                            raise
                        log['attempts'] += 1
                        if fallback_url not in cached_rss:
                            cached_rss[fallback_url] = arxiv_fallback.download_rss(fallback_url)
                        raw = cached_rss[fallback_url]
                        log['arxiv_transport'] = 'official_rss_fallback'
                        log['arxiv_rss_url'] = fallback_url
                else:
                    attempts: list[int] = []
                    try:
                        raw = download_json(req["url"], attempts)
                    finally:
                        log["attempts"] = len(attempts)
            if source == 'pubmed':
                if isinstance(raw, dict) and fixtures is not None:
                    search_raw = raw.get('esearch')
                    fetch_raw = raw.get('efetch')
                elif fixtures is not None:
                    raise ValueError('PubMed fixture requires ESearch and EFetch response bytes')
                else:
                    search_raw = raw
                    fetch_raw = None
                ids, total = parse_pubmed_search(search_raw)
                if len(ids) > req['budget']:
                    raise ValueError('PubMed ESearch exceeds the request budget')
                if ids:
                    if fetch_raw is None:
                        params = urllib.parse.urlencode({'db':'pubmed','id':','.join(ids),'retmode':'xml'})
                        attempts = []
                        try:
                            fetch_raw = download_json(PUBMED_FETCH_API + '?' + params, attempts)
                        finally:
                            log['attempts'] += len(attempts)
                    papers, _count, invalid = parse_pubmed_fetch(fetch_raw)
                    # Reject unexpected records or duplicate IDs from second request.
                    returned = [p['pmid'] for p in papers]
                    if len(set(returned)) != len(returned) or not set(returned) <= set(ids):
                        raise ValueError('PubMed EFetch identifiers mismatch ESearch')
                    invalid += len(ids) - len(papers) - invalid
                else:
                    papers, invalid = [], 0
            elif source == "arxiv":
                if log.get('arxiv_transport') == 'official_rss_fallback':
                    import arxiv_fallback
                    papers, total, invalid = arxiv_fallback.parse_rss(raw)
                    log['rss_feed_item_count'] = total
                    log['rss_skipped_revisions_crosslists_invalid'] = invalid
                    # RSS is category-scoped, NOT the API's title/abstract search.
                    # Require at least one literal topic token before passing a
                    # candidate to human/host relevance and date verification.
                    phrases = re.findall(r'all:"([^"]+)"', req['query']) or config.get('search_queries', [])
                    tokens = [t for phrase in phrases for t in re.findall(r'\w+', phrase.casefold())
                              if len(t) >= 3 and t not in {'and', 'all', 'the', 'for', 'with'}
                              and not t.isdigit()]
                    if tokens:
                        papers = [p for p in papers if any(t in set(re.findall(r'\w+',
                            (p['title'] + ' ' + p['abstract']).casefold())) for t in tokens)]
                    log['rss_after_keyword_prefilter'] = len(papers)
                    papers = sorted(papers, key=lambda x: x['published'], reverse=True)[:req['budget']]
                else:
                    if planned_requests is not None:
                        if len(raw) > MAX_RESPONSE:
                            raise ValueError('Metadata response too large')
                        if re.search(br'<!DOCTYPE|<!ENTITY', raw, re.I):
                            raise ValueError('Unexpected XML DTD/entity')
                        raw_count = len(ET.fromstring(raw).findall('{http://www.w3.org/2005/Atom}entry'))
                        log['raw_record_count'] = raw_count
                        if raw_count > req['budget']:
                            raise ValueError('API 返回记录超过本次请求预算')
                    papers, total = arxiv_parser(raw)
                    invalid = 0
                papers = [arxiv_record(p) for p in papers]
            elif source != 'pubmed':
                papers, total, invalid = {"crossref": parse_crossref, "europepmc": parse_europepmc,
                                          "openalex": parse_openalex, "semantic_scholar": parse_semantic_scholar}[source](raw)
                if source == "crossref" and planned_requests is None:
                    # Defense against responses that disregard the requested type filter.
                    invalid += sum(p["record_type"] != req["record_type"] for p in papers)
                    papers = [p for p in papers if p["record_type"] == req["record_type"]]
            if planned_requests is not None:
                if source != 'arxiv':
                    raw_count = len(papers) + invalid
                elif log.get('arxiv_transport') == 'official_rss_fallback':
                    # RSS feed is not search-limited; expose its real count.
                    raw_count = log['rss_feed_item_count']
                log['raw_record_count'] = raw_count
                if raw_count > req['budget'] and log.get('arxiv_transport') != 'official_rss_fallback':
                    raise ValueError('API 返回记录超过本次请求预算')
                if config.get('preprint_policy', 'exclude') == 'exclude':
                    kept = [p for p in papers if p.get('record_type') != 'preprint']
                    log['skipped_preprint_count'] = len(papers) - len(kept)
                    papers = kept
            papers = papers[:req["budget"]]
            for paper in papers:
                paper["lexical_relevance"] = lexical_relevance(paper.get("title", ""), paper.get("abstract", ""), req["query"])
            log.update(status=('partial' if log.get('arxiv_transport') == 'official_rss_fallback' else 'ok'),
                       api_total_results=total, parsed_count=len(papers), skipped_invalid_or_unsupported=invalid)
            records.extend(papers)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, ET.ParseError) as exc:
            log.update(status="failed", error=f"{type(exc).__name__}: {exc}",
                       error_category=failure_category(exc),
                       http_code=exc.code if isinstance(exc, urllib.error.HTTPError) else None)
        logs.append(log)
    return records, logs
