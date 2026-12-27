#!/usr/bin/env python3
"""Auditable paper discovery -> screening -> OA resolution -> v1 download intake.

No LLM key, no Zotero writes, no auto-approval of paper identity. API adapters
use the official provider contracts; source inspiration is documented separately.
"""
from __future__ import annotations

import argparse
import copy
import csv
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import html
import json
import os
from pathlib import Path
import re
import sys
import time
import unicodedata
from typing import Any
from urllib.parse import quote, unquote, urlsplit, urlunsplit
import xml.etree.ElementTree as ET

import requests

PROVIDERS = ("crossref", "openalex", "semantic_scholar", "arxiv", "europepmc")
API_HOSTS = {"api.crossref.org", "api.openalex.org", "api.semanticscholar.org",
             "export.arxiv.org", "api.unpaywall.org", "www.ebi.ac.uk", "pmc-oa-opendata.s3.amazonaws.com"}
INTERVALS = {"api.crossref.org": 1.1, "api.openalex.org": 1.1,
             "api.semanticscholar.org": 1.1, "export.arxiv.org": 3.1,
             "api.unpaywall.org": 1.1, "www.ebi.ac.uk": 1.1, "pmc-oa-opendata.s3.amazonaws.com": 1.1}
S2_FIELDS = "title,authors,year,abstract,venue,publicationDate,publicationTypes,externalIds,openAccessPdf,isOpenAccess,url"
NS = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom",
      "o": "http://a9.com/-/spec/opensearch/1.1/"}
VERSIONS = {"publishedVersion": 0, "acceptedVersion": 1, "unknown": 2, "submittedVersion": 3}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def digest_obj(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode()).hexdigest()


def save(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(path)


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def text(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", str(value)))).strip()


def title_key(value: str) -> str:
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", text(value)).casefold()))


def doi_key(value: Any) -> str:
    s = unquote(text(value)).strip()
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s, flags=re.I)
    s = re.sub(r"^doi:\s*", "", s, flags=re.I).strip().lower()
    # Do not strip valid trailing DOI punctuation or guess a DOI out of prose.
    return s if re.fullmatch(r"10\.\d{4,9}/\S+", s) else ""


def arxiv_key(value: Any) -> str:
    s = text(value)
    s = re.sub(r"^https?://(?:export\.)?arxiv\.org/(?:abs|pdf)/", "", s, flags=re.I)
    s = re.sub(r"^arxiv:\s*", "", s, flags=re.I)
    s = re.sub(r"\.pdf$", "", s, flags=re.I)
    return s if re.fullmatch(r"(?:\d{4}\.\d{4,5}|[a-z][a-z.\-]+/\d{7})(?:v\d+)?", s, re.I) else ""


def https_url(value: Any) -> str:
    s = str(value or "").strip()
    try:
        p = urlsplit(s)
        # arXiv's documented Atom feed uses HTTP links; use the same official
        # host and path over HTTPS, not guessed publisher PDF path templates.
        if p.scheme == "http" and p.hostname in {"arxiv.org", "export.arxiv.org", "doi.org", "dx.doi.org"}:
            p = p._replace(scheme="https")
        if p.scheme != "https" or not p.hostname or p.username or p.password or p.port not in (None, 443):
            return ""
        # No stored credential-bearing download URLs from public indices.
        if re.search(r"(?:api[_-]?key|access[_-]?token|signature|token)=", p.query, re.I):
            return ""
        return urlunsplit(p)
    except ValueError:
        return ""


def candidate(url: Any, provider: str, source_record: str, oa: bool,
              version: str = "unknown", license_: str = "") -> dict[str, Any] | None:
    url = https_url(url)
    if not url or urlsplit(url).hostname == "content.openalex.org":
        # Paid/content-credit APIs require separate explicit configuration.
        return None
    return {"url": url, "access_confirmed": oa is True,
            "access_basis": f"{provider} source record: {source_record}; "
                            + ("API identifies this full-text location as openly accessible; identity/availability still require verification."
                               if oa else "Link only; openness/authorized access must be checked before downloading."),
            "source_record": source_record, "provider": provider,
            "version_hint": ("submittedVersion" if urlsplit(url).hostname in {"arxiv.org", "export.arxiv.org"}
                             and version == "unknown" else version if version in VERSIONS else "unknown"),
            "license": text(license_)}


def named_authors(names: list[str]) -> list[dict[str, str]]:
    # Do not guess family/given-name boundaries from a display name.
    return [{"creatorType": "author", "name": text(n)} for n in names if text(n)]


def crossref_authors(authors: list[dict[str, Any]]) -> list[dict[str, str]]:
    out = []
    for a in authors:
        if a.get("family"):
            out.append({"creatorType": "author", "lastName": text(a["family"]), "firstName": text(a.get("given"))})
        elif a.get("name"):
            out.append({"creatorType": "author", "name": text(a["name"])})
        elif a.get("given"):
            out.append({"creatorType": "author", "name": text(a["given"])})
    return out


def author_label(a: dict[str, Any]) -> str:
    return text(a.get("name") or " ".join([a.get("firstName", ""), a.get("lastName", "")]))


def year_of(value: Any) -> int | None:
    m = re.match(r"^(\d{4})(?:-|$)", str(value or ""))
    return int(m.group(1)) if m else None


def new_record(provider: str, sid: str, title: str, authors: list[dict[str, str]],
               date_: str, kind: str, venue: str, doi: str, url: str, abstract: str = "") -> dict[str, Any]:
    if not text(title) or not sid:
        raise ValueError("Source record has no usable title or identifier")
    return {"record_id": "", "title": text(title), "authors": authors,
            "date": str(date_ or ""), "year": year_of(date_), "item_type": kind,
            "venue": text(venue), "doi": doi_key(doi), "arxiv_id": "", "url": https_url(url),
            "abstract": text(abstract), "candidates": [], "landing_pages": [],
            "metadata_sources": [{"provider": provider, "id": sid}],
            "source_ids": [f"{provider}:{sid}"], "source_observations": [],
            "conflicts": [], "possible_duplicates": [], "screening": {"decision": "pending"}}


def date_scope(row, plan):
    values = [row.get('date')] + [x.get('date') for x in row.get('source_observations', [])]
    valid = []
    for value in values:
        try:
            if not isinstance(value, str) or not re.match(r'^\d{4}-\d{2}-\d{2}(?:$|T)', value):
                continue
            valid.append(date.fromisoformat(value[:10]).isoformat())
        except ValueError:
            pass
    if not valid:
        return 'unknown'
    return 'in_range' if plan['start_date'] <= min(valid) <= plan['end_date'] else 'out_of_range'


def parse_europepmc(w):
    sid = str(w.get('id') or w.get('pmcid') or '')
    types = (w.get('pubTypeList') or {}).get('pubType') or []
    kind = 'preprint' if w.get('source') == 'PPR' or any('preprint' in t.lower() for t in types) else 'journalArticle'
    journal = ((w.get('journalInfo') or {}).get('journal') or {}).get('title', '')
    names = [a.get('fullName') or a.get('collectiveName') for a in (w.get('authorList') or {}).get('author', [])]
    doi = doi_key(w.get('doi'))
    url = 'https://doi.org/' + doi if doi else 'https://europepmc.org/article/' + str(w.get('source', 'MED')) + '/' + sid
    row = new_record('europepmc', str(w.get('source', 'MED')) + ':' + sid, w.get('title'),
        named_authors(names), w.get('firstPublicationDate', ''), kind, journal, doi, url, w.get('abstractText', ''))
    row['pmcid'] = str(w.get('pmcid') or '')
    row['pmid'] = sid if w.get('source') == 'MED' else str(w.get('pmid') or '')
    row['publication_status_verified'] = False
    row['is_retracted'] = any('retract' in t.lower() for t in types)
    return row


def parse_crossref(w: dict[str, Any]) -> dict[str, Any]:
    dates = []
    for k in ("published-online", "published-print", "published", "issued"):
        dp = (w.get(k) or {}).get("date-parts") or []
        if dp and dp[0]:
            parts = dp[0]
            if 1 <= len(parts) <= 3 and all(type(v) is int for v in parts):
                try:
                    date(*(parts + [1] * (3-len(parts))))
                except ValueError:
                    continue
                dates.append((k, '-'.join(str(v) if i == 0 else str(v).zfill(2) for i,v in enumerate(parts))))
    real = [v for k,v in dates if k in {'published-online', 'published-print'}]
    d = min(real or [v for _,v in dates], default='')
    doi = doi_key(w.get("DOI"))
    source = "https://api.crossref.org/works/" + quote(doi, safe="/")
    type_ = {"journal-article": "journalArticle", "proceedings-article": "conferencePaper",
             "posted-content": "preprint", "book-chapter": "bookSection", "book": "book"}.get(w.get("type"), "document")
    r = new_record("crossref", doi or text(w.get("URL")), (w.get("title") or [""])[0],
                   crossref_authors(w.get("author") or []), d, type_,
                   (w.get("container-title") or [""])[0], doi, w.get("URL") or ("https://doi.org/" + doi), w.get("abstract", ""))
    r["metadata_sources"][0]["url"] = source
    r["extra_fields"] = {k: str(w[k]) for k in ("volume", "issue", "page") if w.get(k)}
    for loc in w.get("link") or []:
        if loc.get("content-type") == "application/pdf":
            c = candidate(loc.get("URL"), "crossref", source, False)
            if c: r["candidates"].append(c)
    return r


def inverted_abstract(index: Any) -> str:
    if not isinstance(index, dict): return ""
    places = {i: word for word, indexes in index.items() if isinstance(indexes, list)
              for i in indexes if isinstance(i, int) and 0 <= i < 200000}
    return " ".join(places[i] for i in sorted(places))


def openalex_locations(w: dict[str, Any]) -> tuple[list, list]:
    source = str(w.get("id", "")); candidates = []; landings = []
    locations = [w.get("best_oa_location"), w.get("primary_location")] + (w.get("locations") or [])
    for loc in locations:
        if not isinstance(loc, dict): continue
        oa = loc.get("is_oa") is True
        c = candidate(loc.get("pdf_url"), "openalex", source, oa, loc.get("version", "unknown"), loc.get("license", ""))
        if c: candidates.append(c)
        link = https_url(loc.get("landing_page_url"))
        if link: landings.append({"url": link, "is_oa": oa, "source_record": source,
                                  "version_hint": loc.get("version") or "unknown"})
    return dedup_candidates(candidates), unique_objects(landings)


def parse_openalex(w: dict[str, Any]) -> dict[str, Any]:
    source = (w.get("primary_location") or {}).get("source") or {}
    kind = {"article": "journalArticle", "review": "journalArticle", "preprint": "preprint",
            "proceedings-article": "conferencePaper", "book-chapter": "bookSection", "book": "book"}.get(w.get("type"), "document")
    r = new_record("openalex", w.get("id", ""), w.get("title") or w.get("display_name", ""),
                   named_authors([(a.get("author") or {}).get("display_name", "") for a in w.get("authorships", [])]),
                   w.get("publication_date") or str(w.get("publication_year") or ""), kind,
                   source.get("display_name", ""), w.get("doi", ""),
                   (w.get("primary_location") or {}).get("landing_page_url") or w.get("doi") or w.get("id", ""),
                   inverted_abstract(w.get("abstract_inverted_index")))
    r["metadata_sources"][0]["url"] = w.get("id", "")
    r["candidates"], r["landing_pages"] = openalex_locations(w)
    r["is_retracted"] = w.get("is_retracted") is True
    return r


def parse_s2(w: dict[str, Any]) -> dict[str, Any]:
    ids = w.get("externalIds") or {}; types = w.get("publicationTypes") or []
    kind = "conferencePaper" if "Conference" in types else "journalArticle" if "JournalArticle" in types else "preprint" if "Preprint" in types else "document"
    sid = w.get("paperId", ""); source = "https://api.semanticscholar.org/graph/v1/paper/" + sid
    r = new_record("semantic_scholar", sid, w.get("title", ""),
                   named_authors([a.get("name", "") for a in w.get("authors") or []]),
                   w.get("publicationDate") or str(w.get("year") or ""), kind, w.get("venue", ""),
                   ids.get("DOI", ""), w.get("url") or ("https://www.semanticscholar.org/paper/" + sid), w.get("abstract", ""))
    r["arxiv_id"] = arxiv_key(ids.get("ArXiv"))
    r["metadata_sources"][0]["url"] = source
    loc = w.get("openAccessPdf") or {}
    c = candidate(loc.get("url"), "semantic_scholar", source, w.get("isOpenAccess") is True,
                  "unknown", loc.get("license", ""))
    if c: r["candidates"].append(c)
    return r


def parse_arxiv(raw: str) -> tuple[list[dict[str, Any]], int | None]:
    # Atom has no need for DTDs; reject entities rather than expanding them.
    if re.search(r"<!DOCTYPE|<!ENTITY", raw, re.I): raise ValueError("Unexpected XML DTD/entity")
    root = ET.fromstring(raw); papers = []
    if root.tag != "{" + NS["a"] + "}feed": raise ValueError("Not an arXiv Atom feed")
    for e in root.findall("a:entry", NS):
        def val(k): return e.findtext(k, default="", namespaces=NS)
        identifier = val("a:id")
        if "api/errors" in identifier or text(val("a:title")).casefold() == "error":
            raise ValueError("arXiv returned an API error entry")
        aid = arxiv_key(identifier)
        if not aid: raise ValueError("Invalid arXiv identifier in response")
        r = new_record("arxiv", aid, val("a:title"),
                       named_authors([a.findtext("a:name", default="", namespaces=NS) for a in e.findall("a:author", NS)]),
                       val("a:published")[:10], "preprint", "arXiv", "", identifier, val("a:summary"))
        # arxiv:doi is usually the *journal* DOI, not the preprint's identity.
        r["arxiv_id"] = aid; r["related_published_doi"] = doi_key(val("x:doi"))
        r["journal_reference"] = text(val("x:journal_ref"))
        r["metadata_sources"][0]["url"] = https_url(identifier)
        for loc in e.findall("a:link", NS):
            if loc.get("title") == "pdf" or loc.get("type") == "application/pdf":
                c = candidate(loc.get("href"), "arxiv", https_url(identifier), True, "submittedVersion")
                if c: r["candidates"].append(c)
        papers.append(r)
    total = root.findtext("o:totalResults", default="", namespaces=NS)
    return papers, int(total) if total.isdigit() else None


def unique_objects(values: list) -> list:
    out = []; seen = set()
    for v in values:
        key = digest_obj(v)
        if key not in seen: seen.add(key); out.append(v)
    return out


def dedup_candidates(values: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_url = {}
    for c in values:
        if not isinstance(c, dict) or not c.get("url"): continue
        old = by_url.get(c["url"])
        if old is None or (c.get("access_confirmed") is True and old.get("access_confirmed") is not True):
            by_url[c["url"]] = copy.deepcopy(c)
    return sorted(by_url.values(), key=lambda c: (c.get("access_confirmed") is not True,
                  VERSIONS.get(c.get("version_hint"), 2)))


def identity_key(r: dict[str, Any]) -> str:
    if r.get("doi"): return "doi:" + r["doi"]
    if r.get("arxiv_id") and r.get("item_type") == "preprint": return "arxiv:" + r["arxiv_id"]
    return r["source_ids"][0]


def merge_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Exact DOI or exact versioned arXiv ID. Title-only matches remain separate."""
    merged = {}; order = []
    for src in records:
        key = identity_key(src)
        observation = {k: copy.deepcopy(src.get(k)) for k in
                       ("title", "authors", "date", "doi", "arxiv_id", "item_type", "venue", "metadata_sources")}
        if key not in merged:
            r = copy.deepcopy(src); r["record_id"] = "P" + hashlib.sha256(key.encode()).hexdigest()[:16]
            r["source_observations"] = [observation]; merged[key] = r; order.append(key)
            continue
        r = merged[key]; r["source_observations"].append(observation)
        for field in ("title", "date", "item_type", "venue"):
            a, b = r.get(field), src.get(field)
            if a and b and title_key(str(a)) != title_key(str(b)):
                r["conflicts"].append({"field": field, "kept": a, "alternative": b,
                                        "source": src["metadata_sources"]})
        for field in ("abstract", "arxiv_id", "extra_fields"):
            if not r.get(field) and src.get(field): r[field] = copy.deepcopy(src[field])
        r["metadata_sources"] = unique_objects(r["metadata_sources"] + src["metadata_sources"])
        r["source_ids"] = list(dict.fromkeys(r["source_ids"] + src["source_ids"]))
        r["candidates"] = dedup_candidates(r["candidates"] + src["candidates"])
        r["landing_pages"] = unique_objects(r["landing_pages"] + src["landing_pages"])
        r["is_retracted"] = r.get("is_retracted", False) or src.get("is_retracted", False)
        r["matched_queries"] = list(dict.fromkeys(r.get("matched_queries", []) + src.get("matched_queries", [])))
    papers = [merged[k] for k in order]
    names: dict[str, list] = {}
    for r in papers: names.setdefault(title_key(r["title"]), []).append(r)
    for group in names.values():
        if len(group) > 1:
            for r in group: r["possible_duplicates"] = [p["record_id"] for p in group if p is not r]
    for r in papers:
        doi = r.get("related_published_doi")
        if doi and "doi:" + doi in merged:
            partner = merged["doi:" + doi]
            r.setdefault("related_records", []).append({"record_id": partner["record_id"], "basis": "arXiv supplied journal DOI; version relationship requires review"})
    return papers


class ApiError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message); self.status = status


class ApiClient:
    """Fixed-host read-only API client; cache, bounded retries, credential-safe logs."""
    def __init__(self, root: Path, refresh: bool = False, attempts: int = 2):
        self.root = root; self.refresh = refresh; self.attempts = attempts
        self.cache = root / "cache"; self.cache.mkdir(parents=True, exist_ok=True)
        from api_network import ScholarlySession
        self.session = ScholarlySession(API_HOSTS)
        self.last: dict[str, float] = {}
        self.blocked: dict[str, str] = {}

    def log(self, value: dict) -> None:
        with (self.root / "request_log.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"at": now(), **value}, ensure_ascii=False) + "\n")

    def get(self, url: str, params: dict | None = None, xml: bool = False) -> Any:
        p = urlsplit(url)
        if p.scheme != "https" or p.hostname not in API_HOSTS or p.username or p.password or p.query:
            raise ValueError("Only fixed public API endpoints without embedded parameters are allowed")
        params = dict(params or {}); headers = {"User-Agent": "zotero-literature-ingest/1.6.0"}
        if p.hostname == "api.openalex.org" and os.environ.get("OPENALEX_API_KEY"):
            headers["Authorization"] = "Bearer " + os.environ["OPENALEX_API_KEY"]
        if p.hostname == "api.semanticscholar.org" and os.environ.get("SEMANTIC_SCHOLAR_API_KEY"):
            headers["x-api-key"] = os.environ["SEMANTIC_SCHOLAR_API_KEY"]
        public_params = {k: v for k, v in params.items() if k not in {"email", "mailto", "api_key"}}
        stamp = digest_obj({"url": url, "params": public_params, "xml": xml})
        cache_path = self.cache / (stamp + ".json")
        if cache_path.exists() and not self.refresh:
            cached = load(cache_path)
            self.log({"endpoint": url, "params": public_params, "status": "cached", "fetched_at": cached["fetched_at"]})
            return cached["payload"]
        if p.hostname in self.blocked:
            raise ApiError("Provider suspended for this run: " + self.blocked[p.hostname])
        last_error = ApiError("Request did not complete")
        for attempt in range(self.attempts):
            gap = INTERVALS[p.hostname] - (time.monotonic() - self.last.get(p.hostname, 0))
            if gap > 0: time.sleep(gap)
            self.last[p.hostname] = time.monotonic(); start = time.monotonic()
            try:
                with self.session.get(url, params=params, headers=headers, timeout=(10, 25),
                                      allow_redirects=False, stream=True) as r:
                    status = r.status_code
                    self.log({"endpoint": url, "params": public_params, "http_status": status, "attempt": attempt + 1})
                    if status != 200:
                        last_error = ApiError(f"HTTP {status} from {p.hostname}", status)
                        if status in (401, 403):
                            self.blocked[p.hostname] = f"HTTP {status}: credentials/permission required"; raise last_error
                        if status == 429 or status in (500, 502, 503, 504):
                            retry = r.headers.get("Retry-After", "")
                            try: wait = float(retry) if retry else 2.0 ** (attempt + 1)
                            except ValueError:
                                try: wait = (parsedate_to_datetime(retry) - datetime.now(timezone.utc)).total_seconds()
                                except (TypeError, ValueError): wait = 2.0 ** (attempt + 1)
                            if wait > 10 or attempt + 1 == self.attempts:
                                self.blocked[p.hostname] = f"HTTP {status}; retry later"; raise last_error
                            time.sleep(max(0, wait)); continue
                        raise last_error
                    chunks = []; size = 0
                    for part in r.iter_content(64 * 1024):
                        size += len(part)
                        if size > 16 * 1024 * 1024 or time.monotonic() - start > 60:
                            raise ApiError("API response exceeded size/time budget")
                        chunks.append(part)
                    raw = b"".join(chunks).decode("utf-8-sig")
                    payload = raw if xml else json.loads(raw)
                    save(cache_path, {"fetched_at": now(), "endpoint": url, "params": public_params, "payload": payload})
                    return payload
            except requests.RequestException as exc:
                # requests exception strings can contain keys/emails; only report the class.
                last_error = ApiError(f"{type(exc).__name__} from {p.hostname}")
                self.log({"endpoint": url, "params": public_params, "error": str(last_error), "attempt": attempt + 1})
                if attempt + 1 < self.attempts: time.sleep(2.0 ** (attempt + 1))
            except (ValueError, UnicodeDecodeError) as exc:
                raise ApiError(f"Invalid API response from {p.hostname}: {type(exc).__name__}") from None
        self.blocked[p.hostname] = str(last_error)
        raise last_error


class SourceFailure(ApiError):
    def __init__(self, cause: Exception, records: list, total: int | None, native_query: str):
        message = str(cause) if isinstance(cause, ApiError) else type(cause).__name__
        super().__init__(message)
        self.records = records
        self.total = total
        self.native_query = native_query


def arxiv_query(q: str, start: int, end: int) -> str:
    # Plain-text queries are ANDed terms. Native syntax is supplied via an override.
    tokens = re.findall(r'"[^"\n]+"|[^\s]+', q)
    parts = ["all:" + json.dumps(t.strip('"'), ensure_ascii=False) for t in tokens]
    return "(" + " AND ".join(parts) + f") AND submittedDate:[{start}01010000 TO {end}12312359]"


def fetch_source(client: ApiClient, provider: str, query: str, start: int, end: int,
                 limit: int, native: str | None = None, *, start_date=None, end_date=None) -> tuple[list, int | None, str]:
    records = []; total = None; cursor = "*"; offset = 0
    first, last = start_date or f'{start}-01-01', end_date or f'{end}-12-31'
    page_size = min(100, limit)
    native_query = native or query
    while len(records) < limit:
        count = min(page_size, limit - len(records))
        try:
            if provider == "crossref":
                params = {"query.bibliographic": native_query, "filter": f"from-pub-date:{first},until-pub-date:{last}",
                          "rows": count, "cursor": cursor}
                if os.environ.get("SEARCH_EMAIL"): params["mailto"] = os.environ["SEARCH_EMAIL"]
                data = client.get("https://api.crossref.org/works", params)["message"]
                total = data.get("total-results"); raw = data.get("items") or []
                batch = [parse_crossref(w) for w in raw]; next_cursor = data.get("next-cursor")
                done = len(raw) < count or not next_cursor
                cursor = next_cursor
            elif provider == "openalex":
                params = {"search": native_query, "filter": f"from_publication_date:{first},to_publication_date:{last}",
                          "per_page": count, "cursor": cursor}
                data = client.get("https://api.openalex.org/works", params)
                total = (data.get("meta") or {}).get("count"); raw = data.get("results") or []
                batch = [parse_openalex(w) for w in raw]; next_cursor = (data.get("meta") or {}).get("next_cursor")
                done = len(raw) < count or not next_cursor; cursor = next_cursor
            elif provider == "semantic_scholar":
                params = {"query": native_query, "year": f"{start}-{end}", "limit": count, "offset": offset, "fields": S2_FIELDS}
                data = client.get("https://api.semanticscholar.org/graph/v1/paper/search", params)
                total = data.get("total"); raw = data.get("data") or []
                batch = [parse_s2(w) for w in raw]; next_ = data.get("next")
                done = len(raw) < count or next_ is None or next_ <= offset
                offset = next_ or (offset + len(raw))
            elif provider == "arxiv":
                native_query = (f"({native}) AND submittedDate:[{start}01010000 TO {end}12312359]"
                                if native else arxiv_query(query, start, end))
                if start_date:
                    native_query = native_query.replace(f'{start}01010000 TO {end}12312359',
                        first.replace('-', '') + '0000 TO ' + last.replace('-', '') + '2359')
                raw = client.get("https://export.arxiv.org/api/query",
                                 {"search_query": native_query, "start": offset, "max_results": count,
                                  "sortBy": "relevance", "sortOrder": "descending"}, xml=True)
                batch, total = parse_arxiv(raw); offset += len(batch)
                done = len(batch) < count or (total is not None and offset >= total)
            elif provider == 'europepmc':
                phrase = native_query.replace('"', ' ').replace('\\', ' ')
                ep_query = f'(TITLE_ABS:"{phrase}") AND FIRST_PDATE:[{first} TO {last}] AND (SRC:MED OR SRC:PMC OR SRC:PPR)'
                data = client.get('https://www.ebi.ac.uk/europepmc/webservices/rest/search',
                    {'query': ep_query, 'format': 'json', 'resultType': 'core', 'pageSize': count, 'cursorMark': cursor})
                raw = data['resultList']['result']; total = data.get('hitCount')
                batch = [parse_europepmc(w) for w in raw]
                next_cursor = data.get('nextCursorMark')
                done = len(raw) < count or not next_cursor or next_cursor == cursor
                cursor = next_cursor
            else: raise ValueError(f"Unknown source: {provider}")
        except (ApiError, ValueError, KeyError, TypeError, ET.ParseError) as exc:
            raise SourceFailure(exc, records, total, native_query) from None
        records.extend(batch)
        if done or not batch: break
    return records, total, native_query


def plan_check(plan: dict[str, Any]) -> None:
    queries = plan.get("queries")
    if not isinstance(queries, list) or not 1 <= len(queries) <= 12: raise ValueError("Use 1..12 query strings or query objects")
    for q in queries:
        plain = q.get("text") if isinstance(q, dict) else q
        if not isinstance(plain, str) or not plain.strip() or len(plain) > 1000: raise ValueError("Each query needs nonblank text (<=1000 chars)")
    if not plan.get("sources") or any(p not in PROVIDERS for p in plan["sources"]): raise ValueError("Invalid sources")
    if len(plan["sources"]) != len(set(plan["sources"])): raise ValueError("Repeated source")
    start, end = plan.get("start_year"), plan.get("end_year")
    if type(start) is not int or type(end) is not int or not 1600 <= start <= end <= date.today().year + 1:
        raise ValueError("Invalid inclusive publication-year interval")
    if 'start_date' in plan or 'end_date' in plan:
        try:
            a, b = date.fromisoformat(plan['start_date']), date.fromisoformat(plan['end_date'])
        except (KeyError, TypeError, ValueError):
            raise ValueError('Both start_date and end_date must be ISO dates') from None
        if a > b or a.year < start or b.year > end:
            raise ValueError('Exact date window must fit the publication-year interval')
    limit = plan.get("per_query_limit", 30)
    if type(limit) is not int or not 1 <= limit <= 200: raise ValueError("per_query_limit must be 1..200 per source per query")
    maximum = plan.get("max_downloads", 20)
    if type(maximum) is not int or not 1 <= maximum <= 500: raise ValueError("max_downloads must be 1..500")


def search(plan: dict[str, Any], out: Path, client: Any = None, resume: bool = False) -> dict:
    plan_check(plan); out.mkdir(parents=True, exist_ok=True)
    stored = out / "search_plan.json"
    if stored.exists() and (not resume or digest_obj(load(stored)) != digest_obj(plan)):
        raise ValueError("Search run exists; --resume requires the unchanged plan; use a new directory for changed queries")
    save(stored, plan); client = client or ApiClient(out)
    records = []; logs = []
    for query in plan["queries"]:
        q = query["text"] if isinstance(query, dict) else query
        for provider in plan["sources"]:
            override = (query.get("by_source") or {}).get(provider) if isinstance(query, dict) else None
            log = {"provider": provider, "query": q, "at": now(), "retrieval_cap": plan.get("per_query_limit", 30)}
            try:
                batch, total, native = fetch_source(client, provider, q, plan["start_year"], plan["end_year"],
                                                  plan.get("per_query_limit", 30), override,
                                                  start_date=plan.get('start_date'), end_date=plan.get('end_date'))
                for r in batch: r["matched_queries"] = [q]
                records.extend(batch)
                log.update({"status": "ok", "native_query": native, "retrieved_records": len(batch),
                            "provider_reported_total": total,
                            "stopping_reason": "retrieval_cap" if len(batch) >= plan.get("per_query_limit", 30) else "provider_page_end"})
            except SourceFailure as exc:
                for r in exc.records: r["matched_queries"] = [q]
                records.extend(exc.records)
                log.update({"status": "partial" if exc.records else "error", "retrieved_records": len(exc.records) if exc.records else None,
                            "provider_reported_total": exc.total, "native_query": exc.native_query,
                            "error": str(exc), "stopping_reason": "source_error_not_zero_results"})
            except (ApiError, ValueError, KeyError, TypeError, ET.ParseError) as exc:
                log.update({"status": "error", "retrieved_records": None,
                            "error": str(exc) if isinstance(exc, ApiError) else type(exc).__name__,
                            "stopping_reason": "source_error_not_zero_results"})
            logs.append(log)
            save(out / "search_log.json", logs)
            save(out / "raw_records.json", records)
    papers = merge_records(records)
    for r in papers:
        y = r.get("year")
        r["year_scope"] = "unknown" if y is None else "in_range" if plan["start_year"] <= y <= plan["end_year"] else "out_of_range"
        if plan.get('start_date'):
            r['date_scope'] = date_scope(r, plan)
        if not r.get("abstract"): r["abstract_status"] = "missing_not_evidence_of_irrelevance"
    errors = sum(x["status"] != "ok" for x in logs)
    result = {"schema_version": 2, "phase": "discovered", "at": now(), "search_plan": plan,
              "status": "failed" if errors == len(logs) and not records else "partial" if errors else "ok",
              "counts": {"retrieved_records": len(records), "unique_candidates": len(papers), "source_query_errors": errors},
              "papers": papers, "search_sha256": digest_obj(papers)}
    save(out / "search_results.json", result)
    export_table(out / "search_results.csv", papers)
    save(out / "decisions.template.json", {"search_sha256": result["search_sha256"],
          "reviewer": "", "decisions": [{"record_id": r["record_id"], "decision": "pending", "reason": "",
              "evidence_sources": [], "metadata_checked": False, "metadata_overrides": {},
              "duplicate_check": "pending", "conflicts_reviewed": False} for r in papers]})
    lines = ["# 检索结果（尚未下载/入库）", "", f"状态：{result['status']}；实际读取 {len(records)} 条记录，合并后 {len(papers)} 个候选。",
             "接口报告的总数只记录在日志中，不作为已读取/筛选数；这是限额定向检索，不是系统综述。", ""]
    for r in papers:
        lines += [f"## {r['record_id']} · {r['title']}", f"年份：{r['year'] or '未知'}；类型：{r['item_type']}；DOI：{r['doi'] or '无'}",
                  f"来源：{r['url']}", f"摘要：{r['abstract'] or '缺失，需补充核验'}", ""]
    (out / "search_summary.md").write_text("\n".join(lines), encoding="utf-8")
    return result


def export_table(path: Path, papers: list) -> None:
    fields = ["record_id", "title", "year", "item_type", "doi", "arxiv_id", "venue", "url", "decision", "reason", "candidate_pdf_count"]
    def cell(v):
        s = str(v if v is not None else "")
        return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader()
        for r in papers:
            row = {k: r.get(k, "") for k in fields}
            row.update({"decision": r.get("screening", {}).get("decision", "pending"),
                        "reason": r.get("screening", {}).get("reason", ""), "candidate_pdf_count": len(r.get("candidates", []))})
            writer.writerow({k: cell(v) for k, v in row.items()})


def zotero_item(r: dict[str, Any]) -> dict[str, Any]:
    kind = r.get("item_type", "document")
    item = {"itemType": kind, "title": r["title"], "creators": r.get("authors", []),
            "date": r.get("date", ""), "url": r.get("url", ""), "tags": []}
    if r.get("abstract"): item["abstractNote"] = r["abstract"]
    if r.get("doi"):
        if kind in {"journalArticle", "conferencePaper", "preprint"}: item["DOI"] = r["doi"]
        else: item["extra"] = "DOI: " + r["doi"]
    if r.get("venue"):
        if kind == "journalArticle": item["publicationTitle"] = r["venue"]
        elif kind == "conferencePaper": item["proceedingsTitle"] = r["venue"]
        elif kind == "preprint": item["repository"] = r["venue"]
        elif kind == "bookSection": item["bookTitle"] = r["venue"]
    if kind == "preprint" and r.get("arxiv_id"):
        item["archiveID"] = r["arxiv_id"]
    extra = r.get("extra_fields") or {}
    if kind in {"journalArticle", "conferencePaper", "bookSection"}:
        if extra.get("page"): item["pages"] = extra["page"]
    if kind == "journalArticle":
        for k in ("volume", "issue"):
            if extra.get(k): item[k] = extra[k]
    return item


OVERRIDE_FIELDS = {"title", "authors", "date", "item_type", "venue", "doi", "url", "arxiv_id", "abstract"}


def select(results_path: Path, decisions_path: Path, out: Path) -> dict:
    results, decisions = load(results_path), load(decisions_path)
    if results.get("search_sha256") != digest_obj(results["papers"]) or decisions.get("search_sha256") != results.get("search_sha256"):
        raise ValueError("Search/decisions hash mismatch; review the actual search result")
    if not text(decisions.get("reviewer")): raise ValueError("Reviewer is required")
    papers = {r["record_id"]: r for r in results["papers"]}; seen = set(); selected = []; screening = []
    for dec in decisions.get("decisions", []):
        rid = dec.get("record_id"); decision = dec.get("decision")
        if rid not in papers or rid in seen: raise ValueError("Unknown or repeated record_id in decisions")
        if decision not in {"include", "exclude", "pending"}: raise ValueError("Invalid decision")
        seen.add(rid)
        if decision != "pending" and (not text(dec.get("reason")) or not dec.get("evidence_sources")):
            raise ValueError("Include/exclude decisions need a reason and actual evidence source(s)")
        r = copy.deepcopy(papers[rid]); r["screening"] = copy.deepcopy(dec)
        if decision == "include":
            if dec.get("metadata_checked") is not True: raise ValueError("Included metadata needs an explicit check")
            if r.get("year_scope") == "out_of_range" and not text(dec.get("scope_exception")):
                raise ValueError("Out-of-range candidate requires a documented scope exception")
            if (r.get("conflicts") or r.get("is_retracted")) and dec.get("conflicts_reviewed") is not True:
                raise ValueError("Review metadata conflicts/retraction status before selection")
            if r.get("possible_duplicates") and dec.get("duplicate_check") not in {"distinct", "preferred_version"}:
                raise ValueError("Resolve possible duplicates explicitly")
            overrides = dec.get("metadata_overrides") or {}
            if set(overrides) - OVERRIDE_FIELDS: raise ValueError("Unsupported metadata override")
            if "doi" in overrides and overrides["doi"] and not doi_key(overrides["doi"]): raise ValueError("Invalid DOI override")
            r.update(overrides)
            if "date" in overrides: r["year"] = year_of(r["date"])
            if results['search_plan'].get('start_date'):
                if date_scope(r, results['search_plan']) != 'in_range' and not text(dec.get('scope_exception')):
                    raise ValueError('Exact date missing/outside window: verify date or document scope_exception')
            selected.append(r)
        screening.append(r)
    if set(papers) - seen: raise ValueError("Every candidate needs an explicit include/exclude/pending row")
    if len(selected) > results["search_plan"].get("max_downloads", 20): raise ValueError("Selected count exceeds the search plan's max_downloads")
    out.mkdir(parents=True, exist_ok=True)
    if (out / "selected_input.json").exists(): raise ValueError("Selection output exists; use a new directory")
    intake = {"schema_version": 2, "search_sha256": results["search_sha256"], "papers": []}
    for r in selected:
        intake["papers"].append({"record_id": r["record_id"], "source_ids": r["source_ids"],
            "metadata_source": r["metadata_sources"], "zotero_item": zotero_item(r),
            "candidates": dedup_candidates(r["candidates"]), "landing_pages": r["landing_pages"],
            "screening": r["screening"], "arxiv_id": r.get("arxiv_id", "")})
    save(out / "selected_input.json", intake); save(out / "screening_decisions.json", decisions)
    export_table(out / "screening_log.csv", screening)
    return intake


def unpaywall_locations(w: dict[str, Any], expected_doi: str) -> tuple[list, list]:
    if doi_key(w.get("doi")) != expected_doi: raise ValueError("Unpaywall DOI mismatch")
    candidates = []; landings = []
    source = "https://api.unpaywall.org/v2/" + quote(expected_doi, safe="/")
    for loc in [w.get("best_oa_location")] + (w.get("oa_locations") or []):
        if not isinstance(loc, dict): continue
        c = candidate(loc.get("url_for_pdf"), "unpaywall", source, w.get("is_oa") is True,
                      loc.get("version", "unknown"), loc.get("license", ""))
        if c: candidates.append(c)
        page = https_url(loc.get("url_for_landing_page"))
        if page: landings.append({"url": page, "is_oa": w.get("is_oa") is True, "source_record": source,
                                  "version_hint": loc.get("version") or "unknown"})
    return dedup_candidates(candidates), unique_objects(landings)


def resolve(input_path: Path, out: Path, client: Any = None, use_unpaywall: bool = True,
             use_openalex: bool = True, use_s2: bool = False, allow_preprints: bool = False,
             use_pmc: bool = False) -> dict:
    """Find candidate PDF URLs only. Downloading remains a separate, later phase."""
    intake = load(input_path)
    if not isinstance(intake.get("papers"), list): raise ValueError("Expected normalized papers input")
    out.mkdir(parents=True, exist_ok=True)
    if (out / "resolved_input.json").exists(): raise ValueError("Resolve run exists; use a new directory")
    client = client or ApiClient(out); reports = []
    for r in intake["papers"]:
        doi = doi_key(r.get("zotero_item", {}).get("DOI"))
        rows = r.get("candidates", []); landings = r.get("landing_pages", []); attempts = []
        if doi:
            if use_pmc:
                from fulltext_locations import pmc_locations
                try:
                    cs, failures = pmc_locations(client, doi)
                    rows += cs
                    attempts.append({'provider': 'pmc_cloud', 'status': 'partial' if failures else 'ok',
                                     'pdf_locations': len(cs), 'details': failures})
                except (ApiError, ValueError, KeyError, TypeError, ET.ParseError) as exc:
                    attempts.append({'provider': 'pmc_cloud', 'status': 'error', 'reason': str(exc)})
            for provider in (["unpaywall"] if use_unpaywall else []) + (["openalex"] if use_openalex else []) + (["semantic_scholar"] if use_s2 else []):
                try:
                    if provider == "unpaywall":
                        email = os.environ.get("UNPAYWALL_EMAIL", "").strip()
                        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
                            attempts.append({"provider": provider, "status": "not_configured", "reason": "Set UNPAYWALL_EMAIL; no fabricated email is used"}); continue
                        w = client.get("https://api.unpaywall.org/v2/" + quote(doi, safe="/"), {"email": email})
                        cs, ls = unpaywall_locations(w, doi)
                    elif provider == "openalex":
                        w = client.get("https://api.openalex.org/works/https://doi.org/" + quote(doi, safe="/"))
                        if doi_key(w.get("doi")) != doi: raise ValueError("OpenAlex DOI mismatch")
                        cs, ls = openalex_locations(w)
                    else:
                        w = client.get("https://api.semanticscholar.org/graph/v1/paper/DOI:" + quote(doi, safe="/"), {"fields": S2_FIELDS})
                        rr = parse_s2(w)
                        if rr["doi"] != doi: raise ValueError("Semantic Scholar DOI mismatch")
                        cs, ls = rr["candidates"], []
                    rows += cs; landings += ls
                    attempts.append({"provider": provider, "status": "ok", "pdf_locations": len(cs), "landing_pages": len(ls)})
                except (ApiError, ValueError, KeyError, TypeError) as exc:
                    attempts.append({"provider": provider, "status": "error", "reason": str(exc) if isinstance(exc, ApiError) else type(exc).__name__})
        all_rows = dedup_candidates(rows)
        usable = [c for c in all_rows if allow_preprints or c.get("version_hint") != "submittedVersion"]
        r["candidates"] = usable
        r["deferred_candidates"] = [c for c in all_rows if c not in usable]
        r["landing_pages"] = unique_objects(landings)
        r["resolution_attempts"] = attempts
        state = "candidate_ready_not_downloaded" if any(c.get("access_confirmed") is True for c in usable) else "needs_web_or_authorized_access"
        reports.append({"record_id": r["record_id"], "doi": doi, "status": state,
                        "candidate_count": len(usable), "deferred_preprints": len(r["deferred_candidates"]), "attempts": attempts})
        save(out / "resolution_log.json", reports)
    save(out / "resolved_input.json", intake)
    return {"papers": len(intake["papers"]), "candidate_ready": sum(r["status"] == "candidate_ready_not_downloaded" for r in reports),
            "needs_web_or_authorized_access": sum(r["status"] != "candidate_ready_not_downloaded" for r in reports)}


def lookup(doi: str, out: Path, client: Any = None) -> dict:
    doi = doi_key(doi)
    if not doi: raise ValueError("A single valid DOI is required")
    out.mkdir(parents=True, exist_ok=True); client = client or ApiClient(out)
    records = []; logs = []
    for provider in ("crossref", "openalex"):
        try:
            if provider == "crossref":
                w = client.get("https://api.crossref.org/works/" + quote(doi, safe="/"))["message"]; r = parse_crossref(w)
            else:
                w = client.get("https://api.openalex.org/works/https://doi.org/" + quote(doi, safe="/")); r = parse_openalex(w)
            if r["doi"] != doi: raise ValueError("DOI mismatch")
            records.append(r); logs.append({"provider": provider, "status": "ok"})
        except (ApiError, ValueError, KeyError, TypeError) as exc:
            logs.append({"provider": provider, "status": "error", "reason": str(exc) if isinstance(exc, ApiError) else type(exc).__name__})
    papers = merge_records(records)
    result = {"schema_version": 2, "phase": "doi_lookup", "status": ("partial" if any(x["status"] != "ok" for x in logs) else "ok") if papers else "failed",
              "search_plan": {"max_downloads": 1}, "papers": papers, "search_sha256": digest_obj(papers), "lookup_log": logs}
    if (out / "search_results.json").exists(): raise ValueError("Lookup result exists; use a new directory")
    save(out / "search_results.json", result)
    save(out / "decisions.template.json", {"search_sha256": result["search_sha256"], "reviewer": "", "decisions": [
        {"record_id": r["record_id"], "decision": "pending", "reason": "", "evidence_sources": [], "metadata_checked": False,
         "conflicts_reviewed": False, "duplicate_check": "pending", "metadata_overrides": {}} for r in papers]})
    return result


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__); sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("search", help="Multi-source topic/title search; no downloads or Zotero writes")
    s.add_argument("--plan", type=Path); s.add_argument("--query", action="append")
    s.add_argument("--sources", nargs="+", choices=PROVIDERS, default=list(PROVIDERS))
    s.add_argument("--start-year", type=int, default=date.today().year - 4); s.add_argument("--end-year", type=int, default=date.today().year)
    s.add_argument("--limit", type=int, default=30); s.add_argument("--max-downloads", type=int, default=20)
    s.add_argument("--out", type=Path, required=True); s.add_argument("--resume", action="store_true")
    k = sub.add_parser("lookup", help="Exact DOI lookup, not a guessed top search hit")
    k.add_argument("--doi", required=True); k.add_argument("--out", type=Path, required=True)
    t = sub.add_parser("select", help="Export explicitly screened candidates to v1-compatible intake")
    t.add_argument("--results", type=Path, required=True); t.add_argument("--decisions", type=Path, required=True); t.add_argument("--out", type=Path, required=True)
    r = sub.add_parser("resolve", help="OA location cascade; no file download or Zotero write")
    r.add_argument("--input", type=Path, required=True); r.add_argument("--out", type=Path, required=True)
    r.add_argument("--no-unpaywall", action="store_true"); r.add_argument("--no-openalex", action="store_true")
    r.add_argument('--no-pmc', action='store_true', help='Disable PMC metadata location discovery')
    r.add_argument("--semantic-scholar", action="store_true"); r.add_argument("--allow-preprints", action="store_true")
    args = p.parse_args(argv)
    try:
        if args.command == "search":
            if args.plan and args.query: raise ValueError("Choose --plan or --query, not both")
            plan = load(args.plan) if args.plan else {"topic": "; ".join(args.query or []), "queries": args.query or [],
                "sources": args.sources, "start_year": args.start_year, "end_year": args.end_year,
                "per_query_limit": args.limit, "max_downloads": args.max_downloads}
            result = search(plan, args.out, resume=args.resume)
            print(json.dumps({"status": result["status"], **result["counts"], "output": str(args.out)}, ensure_ascii=False))
            return 2 if result["status"] == "failed" else 0
        if args.command == "lookup":
            result = lookup(args.doi, args.out)
            print(json.dumps({"status": result["status"], "candidates": len(result["papers"])}))
            return 2 if result["status"] == "failed" else 0
        if args.command == "select":
            result = select(args.results, args.decisions, args.out); print(f"Selected for download: {len(result['papers'])}; not downloaded or imported")
        else:
            result = resolve(args.input, args.out, use_unpaywall=not args.no_unpaywall,
                             use_openalex=not args.no_openalex, use_s2=args.semantic_scholar, allow_preprints=args.allow_preprints,
                             use_pmc=not args.no_pmc)
            print(json.dumps(result, ensure_ascii=False))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr); return 2


if __name__ == "__main__":
    raise SystemExit(main())
