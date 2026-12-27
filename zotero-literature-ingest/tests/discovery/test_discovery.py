"""Offline, synthetic fixtures. No real research results or account writes."""
import copy
import json
from pathlib import Path
import sys
from unittest.mock import Mock

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import discovery as d


CR = {"DOI": "10.1234/synthetic", "title": ["Synthetic acoustic classification fixture"],
      "author": [{"given": "Ada", "family": "Example"}], "published": {"date-parts": [[2024, 5, 2]]},
      "type": "journal-article", "container-title": ["Synthetic Test Journal"],
      "abstract": "<jats:p>Test fixture only; no scientific finding.</jats:p>",
      "URL": "https://doi.org/10.1234/synthetic", "link": [{"URL": "https://example.org/paper.pdf", "content-type": "application/pdf"}]}
OA = {"id": "https://openalex.org/W123", "doi": "https://doi.org/10.1234/synthetic", "title": CR["title"][0],
      "publication_date": "2024-05-02", "type": "article", "is_retracted": False,
      "authorships": [{"author": {"display_name": "Ada Example"}}],
      "primary_location": {"source": {"display_name": "Synthetic Test Journal"}, "landing_page_url": CR["URL"]},
      "best_oa_location": {"is_oa": True, "version": "acceptedVersion", "license": "cc-by",
                           "pdf_url": "https://example.org/paper.pdf", "landing_page_url": "https://example.org/paper"},
      "abstract_inverted_index": {"Test": [0], "only": [1]}}
S2 = {"paperId": "syntheticid", "title": CR["title"][0], "authors": [{"name": "Ada Example"}],
      "year": 2024, "publicationDate": "2024-05-02", "publicationTypes": ["JournalArticle"],
      "externalIds": {"DOI": "10.1234/synthetic", "ArXiv": "2401.12345"},
      "isOpenAccess": True, "openAccessPdf": {"url": "https://example.org/paper.pdf"}}
ATOM = '''<feed xmlns="http://www.w3.org/2005/Atom" xmlns:x="http://arxiv.org/schemas/atom" xmlns:o="http://a9.com/-/spec/opensearch/1.1/">
<o:totalResults>1</o:totalResults><entry><id>http://arxiv.org/abs/2401.12345v2</id>
<title>Synthetic acoustic classification fixture</title><published>2024-01-23T00:00:00Z</published>
<summary>Synthetic fixture only.</summary><author><name>Ada Example</name></author>
<x:doi>10.1234/synthetic</x:doi><link title="pdf" type="application/pdf" href="http://arxiv.org/pdf/2401.12345v2"/></entry></feed>'''


def plan():
    return {"topic": "synthetic test", "queries": ["acoustic classification"], "sources": ["crossref", "openalex"],
            "start_year": 2022, "end_year": 2026, "per_query_limit": 5, "max_downloads": 3}


class Client:
    def __init__(self, fail=None): self.calls = []; self.fail = fail
    def get(self, url, params=None, xml=False):
        self.calls.append((url, params, xml))
        if self.fail and self.fail in url: raise d.ApiError("Synthetic HTTP 429", 429)
        if "crossref" in url:
            return {"message": copy.deepcopy(CR)} if "/works/" in url else {"message": {"items": [copy.deepcopy(CR)], "total-results": 93217}}
        if "openalex" in url:
            return copy.deepcopy(OA) if "/works/" in url else {"results": [copy.deepcopy(OA)], "meta": {"count": 21345}}
        if "unpaywall" in url:
            return {"doi": CR["DOI"], "is_oa": True, "oa_locations": [
                {"url_for_pdf": "https://example.org/published.pdf", "version": "publishedVersion", "license": "cc-by"}]}
        if "semanticscholar" in url: return {"data": [copy.deepcopy(S2)], "total": 1}
        if "arxiv" in url: return ATOM
        raise AssertionError(url)


def decisions_for(result):
    return {"search_sha256": result["search_sha256"], "reviewer": "synthetic-test-reviewer",
            "decisions": [{"record_id": r["record_id"], "decision": "include", "reason": "Synthetic selection test, not actual scholarly screening.",
                           "evidence_sources": ["synthetic fixture"], "metadata_checked": True,
                           "conflicts_reviewed": True, "duplicate_check": "distinct", "metadata_overrides": {}}
                          for r in result["papers"]]}


def test_doi_normalization():
    assert d.doi_key("https://doi.org/10.1234/ABC") == "10.1234/abc"
    assert d.doi_key("DOI: 10.1234/a(b).") == "10.1234/a(b)."
    assert not d.doi_key("some paper 10.1234/test")


def test_crossref_link_does_not_prove_open_access():
    r = d.parse_crossref(CR)
    assert r["candidates"][0]["access_confirmed"] is False
    assert r["authors"][0]["lastName"] == "Example"
    assert "jats" not in r["abstract"]


def test_openalex_open_location_and_version():
    r = d.parse_openalex(OA)
    assert r["candidates"][0]["access_confirmed"] is True
    assert r["candidates"][0]["version_hint"] == "acceptedVersion"
    assert r["abstract"] == "Test only"


def test_s2_names_are_not_split_by_guess():
    r = d.parse_s2(S2)
    assert r["authors"] == [{"creatorType": "author", "name": "Ada Example"}]
    assert r["arxiv_id"] == "2401.12345"


def test_arxiv_journal_doi_not_preprint_identity():
    papers, total = d.parse_arxiv(ATOM)
    assert total == 1
    assert papers[0]["doi"] == ""
    assert papers[0]["related_published_doi"] == CR["DOI"]
    assert papers[0]["candidates"][0]["url"].startswith("https://arxiv.org/")
    assert papers[0]["item_type"] == "preprint"


@pytest.mark.parametrize("raw", ["<html>not an API result</html>", '<!DOCTYPE x><feed/>',
    '<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/api/errors#1</id><title>Error</title></entry></feed>'])
def test_bad_arxiv_response_is_error_not_paper(raw):
    with pytest.raises(ValueError): d.parse_arxiv(raw)


def test_exact_doi_dedup_preserves_sources_and_oa_basis():
    rs = d.merge_records([d.parse_crossref(CR), d.parse_openalex(OA)])
    assert len(rs) == 1 and len(rs[0]["metadata_sources"]) == 2
    assert rs[0]["candidates"][0]["access_confirmed"] is True
    assert len(rs[0]["source_observations"]) == 2


def test_same_doi_disagreeing_title_is_flagged():
    other = copy.deepcopy(OA); other["title"] = "A very different synthetic title"
    rs = d.merge_records([d.parse_crossref(CR), d.parse_openalex(other)])
    assert len(rs) == 1
    assert any(c["field"] == "title" for c in rs[0]["conflicts"])


def test_same_title_different_dois_not_merged():
    other = copy.deepcopy(CR); other["DOI"] = "10.1234/other"
    rs = d.merge_records([d.parse_crossref(CR), d.parse_crossref(other)])
    assert len(rs) == 2 and all(r["possible_duplicates"] for r in rs)


def test_formal_and_preprint_kept_separate_with_relation():
    preprint = d.parse_arxiv(ATOM)[0][0]
    rs = d.merge_records([d.parse_crossref(CR), preprint])
    assert len(rs) == 2
    assert rs[1]["related_records"][0]["record_id"] == rs[0]["record_id"]


def test_arxiv_versions_not_silently_merged():
    p = d.parse_arxiv(ATOM)[0][0]; q = copy.deepcopy(p); q["arxiv_id"] = "2401.12345v1"
    q["source_ids"] = ["arxiv:2401.12345v1"]
    assert len(d.merge_records([p, q])) == 2


def test_search_records_actual_reads_not_provider_totals(tmp_path):
    result = d.search(plan(), tmp_path, Client())
    assert result["counts"]["retrieved_records"] == 2
    assert result["counts"]["unique_candidates"] == 1
    assert result["status"] == "ok"
    assert not (tmp_path / "pdfs").exists()
    assert d.load(tmp_path / "search_log.json")[0]["provider_reported_total"] == 93217


def test_search_partial_source_failure_keeps_other_source(tmp_path):
    result = d.search(plan(), tmp_path, Client(fail="openalex"))
    assert result["status"] == "partial" and len(result["papers"]) == 1
    log = d.load(tmp_path / "search_log.json")[-1]
    assert log["retrieved_records"] is None
    assert log["stopping_reason"] == "source_error_not_zero_results"


def test_all_sources_failed_is_not_successful_empty_search(tmp_path):
    result = d.search(plan(), tmp_path, Client(fail="https"))
    assert result["status"] == "failed" and not result["papers"]


def test_actual_empty_api_response_is_distinguished(tmp_path):
    client = Mock(); client.get.return_value = {"message": {"items": [], "total-results": 0}}
    pp = plan(); pp["sources"] = ["crossref"]
    result = d.search(pp, tmp_path, client)
    assert result["status"] == "ok" and not result["papers"]
    assert d.load(tmp_path / "search_log.json")[0]["retrieved_records"] == 0


def test_partial_second_page_preserved(tmp_path):
    pp = plan(); pp["sources"] = ["crossref"]; pp["per_query_limit"] = 101
    client = Mock(); client.get.side_effect = [
        {"message": {"items": [copy.deepcopy(CR)] * 100, "total-results": 200, "next-cursor": "page-2"}},
        d.ApiError("Synthetic second page failure")]
    result = d.search(pp, tmp_path, client)
    assert result["status"] == "partial" and result["counts"]["retrieved_records"] == 100


def test_search_resume_requires_unchanged_plan(tmp_path):
    d.search(plan(), tmp_path, Client())
    with pytest.raises(ValueError): d.search(plan(), tmp_path, Client())
    pp = plan(); pp["queries"] = ["changed"]
    with pytest.raises(ValueError): d.search(pp, tmp_path, Client(), resume=True)
    assert d.search(plan(), tmp_path, Client(), resume=True)["counts"]["unique_candidates"] == 1


def test_selection_hash_and_metadata_gate(tmp_path):
    root = tmp_path / "search"; result = d.search(plan(), root, Client()); dec = decisions_for(result)
    dec["search_sha256"] = "wrong"; d.save(tmp_path / "dec.json", dec)
    with pytest.raises(ValueError, match="hash"): d.select(root / "search_results.json", tmp_path / "dec.json", tmp_path / "selected")
    dec["search_sha256"] = result["search_sha256"]; dec["decisions"][0]["metadata_checked"] = False
    d.save(tmp_path / "dec.json", dec)
    with pytest.raises(ValueError, match="metadata"): d.select(root / "search_results.json", tmp_path / "dec.json", tmp_path / "selected")


def test_selection_supplies_verified_identifiers_for_native_route(tmp_path):
    root = tmp_path / "search"; result = d.search(plan(), root, Client())
    d.save(tmp_path / "dec.json", decisions_for(result))
    intake = d.select(root / "search_results.json", tmp_path / "dec.json", tmp_path / "selected")
    paper = intake["papers"][0]
    assert paper["zotero_item"]["DOI"] == CR["DOI"]
    assert paper["record_id"] == result["papers"][0]["record_id"]
    # v1.4 hands the selected DOI/identity to the host MCP workflow, not fulltext.stage.
    assert len(intake["papers"]) == 1



def test_omitted_screening_rows_rejected(tmp_path):
    root = tmp_path / "search"; result = d.search(plan(), root, Client())
    dec = decisions_for(result); dec["decisions"] = []; d.save(tmp_path / "dec.json", dec)
    with pytest.raises(ValueError, match="Every candidate"): d.select(root / "search_results.json", tmp_path / "dec.json", tmp_path / "sel")


def test_exclusion_without_evidence_rejected(tmp_path):
    root = tmp_path / "search"; result = d.search(plan(), root, Client())
    dec = decisions_for(result); dec["decisions"][0].update(decision="exclude", evidence_sources=[])
    d.save(tmp_path / "dec.json", dec)
    with pytest.raises(ValueError, match="evidence"): d.select(root / "search_results.json", tmp_path / "dec.json", tmp_path / "sel")


def test_resolver_cascade_prefers_published_and_skips_unconfigured_email(tmp_path, monkeypatch):
    monkeypatch.delenv("UNPAYWALL_EMAIL", raising=False)
    d.save(tmp_path / "in.json", {"papers": [{"record_id": "R1", "zotero_item": {"DOI": CR["DOI"], "title": "Synthetic"}, "candidates": []}]})
    result = d.resolve(tmp_path / "in.json", tmp_path / "resolve", Client())
    assert result["candidate_ready"] == 1
    log = d.load(tmp_path / "resolve/resolution_log.json")[0]
    assert log["attempts"][0]["status"] == "not_configured"
    assert not (tmp_path / "resolve/pdfs").exists()


def test_unpaywall_matching_doi_required():
    with pytest.raises(ValueError, match="mismatch"):
        d.unpaywall_locations({"doi": "10.1234/other"}, CR["DOI"])


def test_preprint_candidates_deferred_by_default(tmp_path):
    inp = {"papers": [{"record_id": "R1", "zotero_item": {"title": "Synthetic", "itemType": "preprint"},
            "candidates": [d.candidate("https://arxiv.org/pdf/2401.12345", "arxiv", "fixture", True, "submittedVersion")]}]}
    d.save(tmp_path / "in.json", inp)
    r = d.resolve(tmp_path / "in.json", tmp_path / "out", Client())
    assert r["candidate_ready"] == 0
    assert d.load(tmp_path / "out/resolved_input.json")["papers"][0]["deferred_candidates"]
    r = d.resolve(tmp_path / "in.json", tmp_path / "allow", Client(), allow_preprints=True)
    assert r["candidate_ready"] == 1


def test_arxiv_pdf_url_never_defaults_to_formal_version():
    c = d.candidate("https://arxiv.org/pdf/2401.12345", "semantic_scholar", "fixture", True)
    assert c["version_hint"] == "submittedVersion"


def test_candidates_order_and_billing_endpoint_excluded():
    assert d.candidate("https://content.openalex.org/works/W123.pdf", "openalex", "fixture", True) is None
    values = [d.candidate("https://example.org/pre.pdf", "test", "fixture", True, "submittedVersion"),
              d.candidate("https://example.org/pub.pdf", "test", "fixture", True, "publishedVersion")]
    assert d.dedup_candidates(values)[0]["version_hint"] == "publishedVersion"


@pytest.mark.parametrize("url", ["http://example.org/file.pdf", "file:///secret", "https://user:pass@example.org/x", "https://example.org/x?api_key=secret"])
def test_unsafe_urls_not_exported(url):
    assert d.candidate(url, "fixture", "fixture", True) is None


def test_api_cache_does_not_log_or_store_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "TEST-SECRET-NOT-A-REAL-KEY")
    c = d.ApiClient(tmp_path); response = Mock(status_code=200, headers={})
    response.__enter__ = Mock(return_value=response); response.__exit__ = Mock(return_value=None)
    response.iter_content.return_value = [b'{"results":[]}']
    c.session.get = Mock(return_value=response)
    first = c.get("https://api.openalex.org/works", {"search": "fixture", "mailto": "private@test.invalid"})
    second = c.get("https://api.openalex.org/works", {"search": "fixture", "mailto": "private@test.invalid"})
    assert first == second and c.session.get.call_count == 1
    for p in tmp_path.rglob("*"):
        if p.is_file():
            content = p.read_text(); assert "TEST-SECRET" not in content and "private@test.invalid" not in content


def test_unexpected_api_host_rejected(tmp_path):
    c = d.ApiClient(tmp_path)
    with pytest.raises(ValueError): c.get("https://untrusted.example/works")


def test_rate_limit_suspends_provider_without_sleeping_long(tmp_path):
    c = d.ApiClient(tmp_path); response = Mock(status_code=429, headers={"Retry-After": "1000"})
    response.__enter__ = Mock(return_value=response); response.__exit__ = Mock(return_value=None)
    c.session.get = Mock(return_value=response)
    with pytest.raises(d.ApiError): c.get("https://api.openalex.org/works")
    with pytest.raises(d.ApiError, match="suspended"): c.get("https://api.openalex.org/works")
    assert c.session.get.call_count == 1


def test_search_uses_distinct_source_query_syntax():
    client = Client(); d.fetch_source(client, "arxiv", "audio classification", 2022, 2026, 5)
    assert 'all:"audio"' in client.calls[0][1]["search_query"]
    assert "submittedDate:[202201010000 TO 202612312359]" in client.calls[0][1]["search_query"]


def test_lookup_checks_actual_doi_response(tmp_path):
    result = d.lookup(CR["DOI"], tmp_path, Client())
    assert result["status"] == "ok" and len(result["papers"]) == 1
    assert result["papers"][0]["screening"]["decision"] == "pending"


def test_csv_formula_injection_guard(tmp_path):
    r = d.parse_crossref(CR); r["title"] = "=DANGEROUS_FORMULA"
    d.export_table(tmp_path / "x.csv", [r])
    assert "'=DANGEROUS_FORMULA" in (tmp_path / "x.csv").read_text(encoding="utf-8-sig")


def test_out_of_scope_requires_reason(tmp_path):
    pp = plan(); pp["start_year"] = 2025
    root = tmp_path / "search"; result = d.search(pp, root, Client())
    dec = decisions_for(result); d.save(tmp_path / "dec.json", dec)
    with pytest.raises(ValueError, match="scope exception"):
        d.select(root / "search_results.json", tmp_path / "dec.json", tmp_path / "sel")
