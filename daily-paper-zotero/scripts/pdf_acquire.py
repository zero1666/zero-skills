"""Discover legitimate PDF locations and make one bounded download attempt.

The caller owns the shortlist acquisition ledger. This module never retries a
PDF request or changes Zotero records.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

import sources

MAX_METADATA = 8 * 1024 * 1024
MAX_PDF = 80 * 1024 * 1024
USER_AGENT = "daily-paper-zotero/1.9.0 (open-access PDF retrieval)"


class PublicRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not public_https(newurl):
            raise ValueError("Refusing a non-public or non-HTTPS redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def public_https(url: str) -> bool:
    return bool(sources.safe_link(url)) and urllib.parse.urlsplit(url).scheme == "https"


def open_public(url: str, *, headers: dict | None = None, timeout: int = 30):
    if not public_https(url):
        raise ValueError("Expected a public HTTPS URL")
    opener = urllib.request.build_opener(PublicRedirect())
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    response = opener.open(request, timeout=timeout)
    if not public_https(response.geturl()):
        response.close()
        raise ValueError("Final URL is not public HTTPS")
    return response


def read_metadata(url: str, accept: str = "application/json") -> bytes:
    try:
        with open_public(url, headers={"Accept": accept}) as response:
            raw = response.read(MAX_METADATA + 1)
    except (OSError, urllib.error.URLError):
        # Windows' web client can succeed when Python's TLS path fails here.
        if not (sys.platform == "win32" and accept == "text/html"
                and urllib.parse.urlsplit(url).hostname == "link.springer.com"):
            raise
        encoded = base64.b64encode(url.encode("utf-8")).decode("ascii")
        command = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                   f"$u=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{encoded}')); "
                   "(Invoke-WebRequest -Uri $u -UseBasicParsing -TimeoutSec 45).Content")
        result = subprocess.run(["powershell", "-NoProfile", "-Command", command],
                                capture_output=True, timeout=55, check=True)
        raw = result.stdout
    if len(raw) > MAX_METADATA:
        raise ValueError("Metadata response too large")
    return raw


def _json(raw: bytes) -> dict:
    value = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def openalex_pdf_urls(raw: bytes, doi: str) -> list[str]:
    work = _json(raw)
    if sources.normalize_doi(work.get("doi")) != doi:
        raise ValueError("OpenAlex DOI mismatch")
    locations = [work.get("best_oa_location"), *(work.get("locations") or [])]
    return list(dict.fromkeys(url for loc in locations if isinstance(loc, dict)
                              and loc.get("is_oa") is True
                              if (url := loc.get("pdf_url")) and public_https(url)))


def epmc_pmcid(raw: bytes, doi: str) -> str:
    rows = (_json(raw).get("resultList") or {}).get("result") or []
    for row in rows:
        if isinstance(row, dict) and sources.normalize_doi(row.get("doi")) == doi:
            pmcid = str(row.get("pmcid") or "")
            if re.fullmatch(r"PMC[1-9]\d*", pmcid):
                return pmcid
    return ""


def pmc_pdf_url(raw: bytes, pmcid: str) -> str:
    if not re.fullmatch(r"PMC[1-9]\d*", pmcid):
        raise ValueError("Invalid PMCID")
    root = ET.fromstring(raw)
    keys = [element.text or "" for element in root.iter() if element.tag.rsplit("}", 1)[-1] == "Key"]
    matches = []
    for key in keys:
        match = re.fullmatch(rf"({re.escape(pmcid)})\.(\d+)/\1\.\2\.pdf", key)
        if match:
            matches.append((int(match.group(2)), key))
    return "https://pmc-oa-opendata.s3.amazonaws.com/" + urllib.parse.quote(max(matches)[1], safe="/") if matches else ""


def crossref_pdf_urls(raw: bytes, doi: str) -> list[str]:
    item = _json(raw).get("message") or {}
    if sources.normalize_doi(item.get("DOI")) != doi:
        raise ValueError("Crossref DOI mismatch")
    return list(dict.fromkeys(url for link in (item.get("link") or []) if isinstance(link, dict)
                              and link.get("content-type") == "application/pdf"
                              if (url := link.get("URL")) and public_https(url)))


class _PdfAnchors(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self.href = ""
        self.label = ""

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href") or ""
            self.label = ""

    def handle_data(self, data):
        if self.href:
            self.label += data

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            self.links.append((self.href, self.label))
            self.href = self.label = ""


def springer_pdf_urls(raw: bytes, page_url: str, doi: str) -> list[str]:
    parser = _PdfAnchors()
    parser.feed(raw.decode("utf-8", errors="replace"))
    urls = []
    for href, label in parser.links:
        url = urllib.parse.urljoin(page_url, href)
        if ("download pdf" in label.casefold() and public_https(url)
                and urllib.parse.urlsplit(url).hostname == "link.springer.com"
                and "/content/pdf/" in urllib.parse.urlsplit(url).path
                and doi in urllib.parse.unquote(url)):
            urls.append(url)
    return list(dict.fromkeys(urls))


def discover(doi: str) -> dict:
    doi = sources.normalize_doi(doi)
    if not doi:
        raise ValueError("A valid DOI is required")
    found: list[dict] = []
    errors: list[dict] = []

    def try_source(name, url, parser, accept="application/json"):
        try:
            return parser(read_metadata(url, accept))
        except (OSError, ValueError, ET.ParseError, subprocess.SubprocessError) as exc:
            errors.append({"source": name, "error": f"{type(exc).__name__}: {exc}"})
            return None

    epmc_url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(
        {"query": f"DOI:{doi}", "format": "json", "resultType": "core", "pageSize": 5})
    pmcid = try_source("europepmc", epmc_url, lambda raw: epmc_pmcid(raw, doi))
    if pmcid:
        listing_url = "https://pmc-oa-opendata.s3.amazonaws.com/?" + urllib.parse.urlencode(
            {"list-type": 2, "prefix": pmcid + "."})
        pdf = try_source("pmc_cloud", listing_url, lambda raw: pmc_pdf_url(raw, pmcid), "application/xml")
        if pdf:
            found.append({"source": "pmc_cloud", "url": pdf})

    oa_url = sources.OPENALEX_API + "/" + urllib.parse.quote("https://doi.org/" + doi, safe=":/")
    oa_urls = try_source("openalex", oa_url, lambda raw: openalex_pdf_urls(raw, doi)) or []
    found.extend({"source": "openalex", "url": url} for url in oa_urls)

    cr_url = sources.CROSSREF_API + "/" + urllib.parse.quote(doi, safe="/")
    cr_urls = try_source("crossref", cr_url, lambda raw: crossref_pdf_urls(raw, doi)) or []
    if doi.startswith("10.1007/"):
        page_url = "https://link.springer.com/article/" + urllib.parse.quote(doi, safe="/")
        sn_urls = try_source("springer", page_url, lambda raw: springer_pdf_urls(raw, page_url, doi), "text/html") or []
        found.extend({"source": "springer", "url": url} for url in sn_urls)
    found.extend({"source": "crossref", "url": url} for url in cr_urls)
    unique = list({row["url"]: row for row in reversed(found)}.values())[::-1]
    return {"doi": doi, "candidates": unique, "metadata_errors": errors}


def _powershell_get(url: str, chunk: Path, offset: int, timeout: int) -> tuple[int, str]:
    if not public_https(url):
        raise ValueError("Expected a public HTTPS URL")
    encoded_url = base64.b64encode(url.encode("utf-8")).decode("ascii")
    encoded_path = base64.b64encode(str(chunk.resolve()).encode("utf-8")).decode("ascii")
    command = (
        "$ErrorActionPreference='Stop'; "
        f"$u=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{encoded_url}')); "
        f"$p=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{encoded_path}')); "
        f"$h=@{{'Accept'='application/pdf';'User-Agent'='{USER_AGENT}'}}; "
        + (f"$h['Range']='bytes={offset}-'; " if offset else "")
        + f"$r=Invoke-WebRequest -Uri $u -Headers $h -OutFile $p -TimeoutSec {timeout} -PassThru -UseBasicParsing; "
        + "@{status=[int]$r.StatusCode;range=[string]$r.Headers['Content-Range']} | ConvertTo-Json -Compress"
    )
    try:
        result = subprocess.run(["powershell", "-NoProfile", "-Command", command],
                                capture_output=True, timeout=timeout + 15, check=False)
    except subprocess.SubprocessError:
        if offset == 0 and chunk.exists():
            chunk.replace(chunk.with_suffix(".part"))
        raise
    if result.returncode:
        if offset == 0 and chunk.exists():
            chunk.replace(chunk.with_suffix(".part"))
        detail = result.stderr.decode("utf-8", errors="replace")[-500:]
        status = re.search(r"\((401|403|429)\)", detail)
        if status:
            raise urllib.error.HTTPError(url, int(status.group(1)), detail, None, None)
        raise OSError("PowerShell PDF GET failed: " + detail)
    meta = json.loads(result.stdout.decode("utf-8-sig"))
    return meta["status"], meta["range"]


def fetch_once(url: str, output: Path, *, timeout: int = 180, max_bytes: int = MAX_PDF,
               transport: str = "auto") -> dict:
    """One GET; keep .part on failure so a later ledgered call can resume it."""
    if not output.parent.is_dir():
        raise ValueError("Output directory must exist")
    part = output.with_name(output.name + ".part")
    offset = part.stat().st_size if part.exists() else 0
    if offset >= max_bytes:
        raise ValueError("Partial file exceeds size limit")
    if transport == "auto":
        transport = "powershell" if sys.platform == "win32" else "urllib"
    if transport not in {"powershell", "urllib"}:
        raise ValueError("Unsupported transport")
    if transport == "powershell":
        chunk_path = output.with_name(output.name + ".download")
        chunk_path.unlink(missing_ok=True)
        status, content_range = _powershell_get(url, chunk_path, offset, timeout)
        if status == 206 and offset:
            match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", content_range)
            if not match or int(match.group(1)) != offset or int(match.group(3)) > max_bytes:
                raise ValueError("Invalid resume Content-Range")
            expected = int(match.group(3))
            if offset + chunk_path.stat().st_size != expected:
                raise ValueError("Incomplete ranged response")
            with part.open("ab") as stream, chunk_path.open("rb") as chunk_stream:
                shutil.copyfileobj(chunk_stream, stream)
            chunk_path.unlink()
        elif status == 200:
            expected = None
            chunk_path.replace(part)
        else:
            raise ValueError(f"Unexpected HTTP status {status}")
    else:
        headers = {"Accept": "application/pdf", **({"Range": f"bytes={offset}-"} if offset else {})}
        with open_public(url, headers=headers, timeout=timeout) as response:
            status = response.status
            content_range = response.headers.get("Content-Range", "")
            if offset and status == 206:
                match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", content_range)
                if not match or int(match.group(1)) != offset or int(match.group(3)) > max_bytes:
                    raise ValueError("Invalid resume Content-Range")
                expected = int(match.group(3))
                mode = "ab"
            elif status == 200:
                length = response.headers.get("Content-Length", "")
                expected = int(length) if length.isdigit() else None
                mode = "wb"
            else:
                raise ValueError(f"Unexpected HTTP status {status}")
            if expected is not None and expected > max_bytes:
                raise ValueError("PDF exceeds size limit")
            with part.open(mode) as stream:
                while chunk := response.read(65536):
                    if stream.tell() + len(chunk) > max_bytes:
                        raise ValueError("PDF exceeds size limit")
                    stream.write(chunk)
    size = part.stat().st_size
    if size > max_bytes:
        raise ValueError("PDF exceeds size limit")
    if expected is not None and size != expected:
        raise ValueError(f"Incomplete PDF: {size}/{expected} bytes")
    with part.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            raise ValueError("Response is not a PDF")
    with part.open("rb") as stream:
        stream.seek(max(0, size - 2048))
        if b"%%EOF" not in stream.read():
            raise ValueError("PDF trailer missing")
    part.replace(output)
    return {"url": url, "path": str(output.resolve()), "bytes": size,
            "pdf_header_valid": True, "trailer_present": True, "http_status": status,
            "resumed_from": offset if status == 206 else 0,
            "transport": transport, "identity_verified": False}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    discovery = sub.add_parser("discover")
    discovery.add_argument("--doi", required=True)
    fetch = sub.add_parser("fetch")
    fetch.add_argument("--url", required=True)
    fetch.add_argument("--output", type=Path, required=True)
    fetch.add_argument("--timeout", type=int, default=180)
    fetch.add_argument("--transport", choices=("auto", "urllib", "powershell"), default="auto")
    args = parser.parse_args()
    try:
        result = discover(args.doi) if args.command == "discover" else fetch_once(
            args.url, args.output, timeout=args.timeout, transport=args.transport)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, urllib.error.HTTPError, subprocess.SubprocessError) as exc:
        code = exc.code if isinstance(exc, urllib.error.HTTPError) else None
        outcome = "access_denied" if code in {401, 403} else "rate_limited" if code == 429 else "failed"
        print(json.dumps({"error": f"{type(exc).__name__}: {exc}", "http_status": code,
                          "outcome": outcome}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
