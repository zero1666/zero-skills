#!/usr/bin/env python3
"""Small, standard-library helpers; the host AI performs selection, MCP calls and reading.

prepare -> record (before/after MCP actions) -> finish.
No LLM service, scheduler, Zotero connection, or PDF downloader is hidden here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import sources as paper_sources
import rating  # legacy v1.2 active-run recovery only
import today_policy
import workflow
import zotero_runtime

API = "https://export.arxiv.org/api/query"
NS = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom",
      "o": "http://a9.com/-/spec/opensearch/1.1/"}
MAX_RESPONSE = 16 * 1024 * 1024
KEY = re.compile(r"^[A-Z0-9]{8}$")
STATUSES = {
    "stage": {"selected", "pending", "done"},
    "metadata_status": {"not_attempted", "saved", "reused", "uncertain", "failed"},
    "collection_status": {"not_checked", "confirmed", "pending"},
    "pdf_status": {"not_checked", "file_confirmed", "attachment_listed", "missing", "unconfirmed", "failed"},
    "reading_status": {"not_started", "brief_ready", "brief_partial", "abstract_only", "failed"},
    "identity_status": {"not_checked", "matched", "uncertain", "mismatch"},
}
DEFAULT_STATUS = dict(zip(STATUSES, ("selected", "not_attempted", "not_checked", "not_checked", "not_started", "not_checked")))


def read_json(path: Path) -> Any:
    with path.open(encoding="utf-8-sig") as f:
        return json.load(f)


def atomic_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temp.open("x", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def parse_time(value: str) -> datetime:
    result = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Timestamp must include its timezone")
    return result.astimezone(timezone.utc)


def arxiv_id(value: str) -> tuple[str, int | None]:
    value = value.strip()
    if value.lower().startswith(("https://", "http://")):
        u = urllib.parse.urlsplit(value)
        if (u.hostname not in {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}
                or u.username or u.password or u.port or u.query or u.fragment):
            raise ValueError("Not an official arXiv identifier URL")
        if not u.path.startswith(("/abs/", "/pdf/")):
            raise ValueError("Unsupported arXiv URL path")
        value = u.path[5:]
    value = re.sub(r"^arxiv:\s*", "", value, flags=re.I)
    value = re.sub(r"\.pdf$", "", value, flags=re.I)
    match = re.fullmatch(r"(\d{4}\.\d{4,5}|[A-Za-z][A-Za-z.\-]*/\d{7})(?:v([1-9]\d*))?", value)
    if not match:
        raise ValueError("Invalid arXiv ID: " + value)
    return match.group(1), int(match.group(2)) if match.group(2) else None


def parse_feed(raw: bytes) -> tuple[list[dict[str, Any]], int | None]:
    if len(raw) > MAX_RESPONSE:
        raise ValueError("arXiv response too large")
    # Atom does not need document type declarations or custom entities.
    if re.search(br"<!DOCTYPE|<!ENTITY", raw, re.I):
        raise ValueError("Unexpected XML DTD/entity")
    root = ET.fromstring(raw)
    if root.tag != "{" + NS["a"] + "}feed":
        raise ValueError("Not an Atom feed")
    by_id: dict[str, dict[str, Any]] = {}
    for entry in root.findall("a:entry", NS):
        def value(tag: str) -> str:
            return " ".join((entry.findtext(tag, "", NS) or "").split())
        if "api/errors" in value("a:id") or value("a:title").casefold() == "error":
            raise ValueError("arXiv API error: " + value("a:summary"))
        base, version = arxiv_id(value("a:id"))
        full_id = base + (f"v{version}" if version else "")
        published = parse_time(value("a:published"))
        updated = parse_time(value("a:updated") or value("a:published"))
        if not value("a:title"):
            raise ValueError("Entry has no title")
        paper = {
            "arxiv_id": full_id, "base_id": base, "version": version,
            "title": value("a:title"),
            "authors": [" ".join((a.findtext("a:name", "", NS) or "").split())
                        for a in entry.findall("a:author", NS)],
            "abstract": value("a:summary"),
            "published": published.isoformat(), "updated": updated.isoformat(),
            "categories": [c.get("term") for c in entry.findall("a:category", NS) if c.get("term")],
            "url": "https://arxiv.org/abs/" + full_id,
            # This is a canonical URL, not evidence of a successful PDF download.
            "pdf_url": "https://arxiv.org/pdf/" + full_id,
            "related_published_doi": value("x:doi"),
            "journal_reference": value("x:journal_ref"),
            "source_kind": "arxiv_record", "publication_status_verified": False,
        }
        old = by_id.get(base)
        if old is None or (version or 0) > (old["version"] or 0):
            by_id[base] = paper
    total_text = (root.findtext("o:totalResults", "", NS) or "").strip()
    return list(by_id.values()), int(total_text) if total_text.isdigit() else None


def validate_config(config: Any) -> dict[str, Any]:
    if not isinstance(config, dict):
        raise ValueError("config must be an object")
    c = dict(config)
    allowed = {"topic", "categories", "include_keywords", "exclude_keywords", "lookback_days",
               "candidate_limit", "daily_limit", "collection_name", "library_name", "output_dir",
               "report_chars_per_paper", "sources", "search_queries", "date_mode", "timezone", "preprint_policy",
               "auto_start_zotero", "mcp_endpoint", "zotero_executable"}
    if set(c) - allowed:
        raise ValueError("Unknown config fields: " + ", ".join(sorted(set(c) - allowed)))
    for name in ("topic", "collection_name", "output_dir"):
        if not isinstance(c.get(name), str) or not c[name].strip():
            raise ValueError(f"请先填写 {name}；不能猜测研究方向或目标分类")
        c[name] = c[name].strip()
    c.setdefault("sources", ["arxiv", "crossref", "europepmc", "openalex"])
    if (not isinstance(c["sources"], list) or not 1 <= len(c["sources"]) <= 4
            or any(not isinstance(x, str) or x not in paper_sources.SOURCES for x in c["sources"])
            or len(set(c["sources"])) != len(c["sources"])):
        raise ValueError("sources must be a nonempty unique list from arxiv, crossref, europepmc, openalex")
    c.setdefault("search_queries", [c["topic"]])
    if (not isinstance(c["search_queries"], list) or not 1 <= len(c["search_queries"]) <= 3
            or any(not isinstance(x, str) or not x.strip() or len(x) > 200 for x in c["search_queries"])):
        raise ValueError("search_queries must contain 1–3 short search phrases (up to 200 characters)")
    c["search_queries"] = list(dict.fromkeys(x.strip() for x in c["search_queries"]))
    c.setdefault("categories", [])
    cats = c.get("categories")
    if (not isinstance(cats, list) or not (1 if "arxiv" in c["sources"] and "source_routing" not in c else 0) <= len(cats) <= 8
            or any(not isinstance(x, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9.\-]*", x) for x in cats)):
        raise ValueError("arxiv enabled: categories must contain 1–8 codes; otherwise 0–8")
    c["categories"] = sorted(set(cats))
    c.setdefault("date_mode", "recent")
    if c["date_mode"] not in {"today", "recent"}:
        raise ValueError("date_mode must be today or recent")
    c.setdefault("timezone", today_policy.DEFAULT_TIMEZONE)
    today_policy.resolve_timezone(c["timezone"])
    c.setdefault("preprint_policy", "exclude")
    if c["preprint_policy"] not in {"exclude", "allow"}:
        raise ValueError("preprint_policy must be exclude or allow")
    c.setdefault("auto_start_zotero", True)
    if type(c["auto_start_zotero"]) is not bool:
        raise ValueError("auto_start_zotero must be boolean")
    c.setdefault("mcp_endpoint", zotero_runtime.DEFAULT_ENDPOINT)
    c["mcp_endpoint"] = zotero_runtime.validate_endpoint(c["mcp_endpoint"])
    if "zotero_executable" in c and c["zotero_executable"] is not None:
        if not isinstance(c["zotero_executable"], str) or not c["zotero_executable"].strip():
            raise ValueError("zotero_executable must be a path or omitted")
        c["zotero_executable"] = c["zotero_executable"].strip()
    # Explicit today mode remains available for old configurations.
    for name, default, low, high in (("lookback_days", 3, 1, 14), ("candidate_limit", 60, 1, 60),
                                    ("daily_limit", 2, 1, 2), ("report_chars_per_paper", 600, 300, 1000)):
        c.setdefault(name, default)
        if type(c[name]) is not int or not low <= c[name] <= high:
            raise ValueError(f"{name} must be an integer in [{low}, {high}]")
    for name in ("include_keywords", "exclude_keywords"):
        c.setdefault(name, [])
        if not isinstance(c[name], list) or any(not isinstance(x, str) or not x.strip() for x in c[name]):
            raise ValueError(f"{name} must be a list of nonempty strings")
    c.setdefault("library_name", "")
    if not isinstance(c["library_name"], str):
        raise ValueError("library_name must be text")
    if 'source_routing' in c:
        import domain_routing
        c['source_routing'] = domain_routing.validate_options(c['source_routing'])[0]
    return c


def profile_dir(config: dict[str, Any]) -> Path:
    identity = {k: config[k] for k in ("topic", "categories", "collection_name", "library_name")}
    digest = hashlib.sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    return Path(config["output_dir"]).expanduser().resolve() / digest


def stale_lock_check(profile: Path, active: dict[str, Any]) -> tuple[bool, str]:
    """Return (reclaimable, reason) for a leftover active-run lock.

    A lock is reclaimable only when its run directory contains no files at all
    and no authoritative history row mentions that run. history.json and
    review-history.json are never modified, so no reserved budget is returned.
    Local patch 2026-11-19: explicit recovery for a process killed mid-retrieval.
    """
    raw_dir = active.get("run_dir")
    if not isinstance(raw_dir, str) or not raw_dir:
        return False, "lock has no run_dir"
    run = Path(raw_dir)
    try:
        if run.resolve().parent != (profile / "runs").resolve():
            return False, "run_dir is outside this profile"
    except OSError:
        return False, "run_dir cannot be resolved"
    if not run.is_dir():
        return False, "run directory is missing"
    try:
        if any(run.iterdir()):
            return False, "run directory has checkpoint files"
    except OSError:
        return False, "run directory cannot be read"
    marker = run.name
    for name in ("history.json", "review-history.json"):
        path = profile / name
        if not path.is_file():
            continue
        try:
            data = json.dumps(read_json(path), ensure_ascii=False)
        except (OSError, ValueError):
            return False, f"cannot read {name}; refusing to release"
        if marker in data:
            return False, f"run is referenced in {name}; recover the original run instead"
    return True, "empty run directory, no history or checkpoint references"


def release_stale_lock(config: Any) -> dict[str, Any]:
    """Explicit, audited recovery for an orphaned active-run lock.

    This never writes history.json or review-history.json and never changes
    daily quotas. Use it only after the process holding the lock has died.
    Local patch 2026-11-19.
    """
    c = validate_config(config)
    profile = profile_dir(c)
    lock_path = profile / ".active-run.json"
    if not lock_path.is_file():
        return {"released": False, "reason": "no active lock", "profile_dir": str(profile)}
    active = read_json(lock_path)
    if not isinstance(active, dict):
        raise ValueError("active lock file is invalid; refusing to touch it")
    reclaimable, reason = stale_lock_check(profile, active)
    if not reclaimable:
        return {"released": False, "reason": reason, "profile_dir": str(profile),
                "note": "Not an orphaned lock: this run may hold reserved budget. Recover the run instead of releasing."}
    audit_path = profile / "stale-lock-recovery.json"
    log = read_json(audit_path) if audit_path.is_file() else []
    if not isinstance(log, list):
        raise ValueError("stale-lock-recovery.json is invalid; refusing to overwrite it")
    entry = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "released_run_dir": active.get("run_dir"),
        "released_token": active.get("token"),
        "reason": reason,
        "evidence": "run directory empty; history.json and review-history.json contain no reference; no budget released",
    }
    log.append(entry)
    atomic_json(audit_path, log)
    lock_path.unlink()
    return {"released": True, "reason": reason, "profile_dir": str(profile),
            "audit_path": str(audit_path), "audit_entry": entry}


def query_url(config: dict[str, Any], now: datetime) -> tuple[str, str]:
    cutoff, now = today_policy.window_bounds(now, config.get("timezone", today_policy.DEFAULT_TIMEZONE),
                                           1 if config.get("date_mode") == "today" else config.get("lookback_days", 3))
    query = "(" + " OR ".join("cat:" + c for c in config["categories"]) + ")"
    query += f" AND submittedDate:[{cutoff:%Y%m%d%H%M} TO {now:%Y%m%d%H%M}]"
    params = {"search_query": query, "start": 0, "max_results": config["candidate_limit"],
              "sortBy": "submittedDate", "sortOrder": "descending"}
    return API + "?" + urllib.parse.urlencode(params), query


class OfficialRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlsplit(newurl)
        if (u.scheme != "https" or u.hostname not in {"export.arxiv.org", "arxiv.org", "www.arxiv.org"}
                or u.username or u.password or u.port):
            raise ValueError("Refusing a non-official or insecure API redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_feed(url: str) -> bytes:
    opener = urllib.request.build_opener(OfficialRedirect())
    req = urllib.request.Request(url, headers={"User-Agent": "daily-paper-zotero/1.4.0", "Accept": "application/atom+xml"})
    for attempt in range(3):
        try:
            with opener.open(req, timeout=40) as response:
                data = response.read(MAX_RESPONSE + 1)
                if len(data) > MAX_RESPONSE:
                    raise ValueError("arXiv response too large")
                return data
        except urllib.error.HTTPError as exc:
            if exc.code not in {429, 502, 503, 504} or attempt == 2:
                raise
            retry = exc.headers.get("Retry-After", "") if exc.headers else ""
            delay = min(60, max(5, int(retry))) if retry.isdigit() else 5 * (2 ** attempt)
            time.sleep(delay)
    raise RuntimeError("Unreachable retry state")


def load_history(profile: Path) -> dict[str, Any]:
    path = profile / "history.json"
    history = read_json(path) if path.exists() else {"schema_version": 1, "papers": {}}
    if not isinstance(history, dict) or history.get("schema_version") not in {1, 2} or not isinstance(history.get("papers"), dict):
        raise ValueError("History is invalid; refusing to replace it")
    for base, row in history["papers"].items():
        valid_id = False
        if base.startswith("doi:"):
            valid_id = paper_sources.normalize_doi(base[4:]) == base[4:] and bool(base[4:])
        elif base.startswith("pmid:"):
            valid_id = bool(re.fullmatch(r"[1-9]\d*", base[5:]))
        else:
            valid_id = arxiv_id(base)[0] == base
        if not valid_id or not isinstance(row, dict) or not row.get("first_selected_date"):
            raise ValueError("History record is invalid; refusing to replace it")
    return history


def prepare(config: dict[str, Any], *, now: datetime | None = None, raw_feed: bytes | None = None,
            raw_sources: dict | None = None, run_mode: str = "daily",
            zotero_status: dict[str, Any] | None = None,
            host_results: dict[str, Any] | None = None) -> dict[str, Any]:
    if run_mode not in {"daily", "test_once"}:
        raise ValueError("Invalid run_mode")
    config = validate_config(config)
    now = now or datetime.now().astimezone()
    now = today_policy.local_now(now, config["timezone"])
    routing_plan, host_papers, host_reports = None, [], []
    if 'source_routing' in config:
        import domain_routing
        import host_results as host_input
        if raw_feed is not None:
            raise ValueError('路由测试请使用 raw_sources；不能混用旧 Atom fixture')
        routing_plan = (domain_routing.rebuild_plan(config, host_results, now) if host_results is not None
                        else domain_routing.build_plan(config, now))
        host_papers, host_reports = host_input.validate_results(routing_plan, host_results, now)
    elif host_results is not None:
        raise ValueError('--host-results 需要显式 source_routing 配置')
    execution_sources = ([s['source'] for s in routing_plan['selected_sources']]
                         if routing_plan else config['sources'])
    window_now = (parse_time(routing_plan['planned_at']) if routing_plan else now)
    profile = profile_dir(config)
    profile.mkdir(parents=True, exist_ok=True)
    history = load_history(profile)
    review_history = read_json(profile / 'review-history.json') if (profile / 'review-history.json').exists() else {}
    discovery_history = {**review_history, **history['papers']}
    date = now.date().isoformat()
    used = sum(row["first_selected_date"] == date for row in history["papers"].values())
    run = profile / "runs" / (now.strftime("%Y-%m-%d_%H%M%S_") + uuid.uuid4().hex[:8])
    token = uuid.uuid4().hex
    lock_path = profile / ".active-run.json"
    try:
        with lock_path.open("x", encoding="utf-8") as f:
            json.dump({"run_dir": str(run), "token": token, "started_at": now.isoformat()}, f)
    except FileExistsError:
        active = read_json(lock_path)
        reclaimable, reason = (stale_lock_check(profile, active)
                               if isinstance(active, dict) else (False, "invalid lock file"))
        hint = ("；检测到孤儿锁，请先执行 release-stale --config <实际配置> 审计后释放" if reclaimable
                else "；该锁可能仍持有已预留额度，请恢复原任务")
        raise ValueError("已有未结束任务，请恢复该任务而非再次写入："
                         + str(active.get("run_dir")) + hint + "（" + reason + "）")
    try:
        run.mkdir(parents=True)
        url, query = (query_url(config, now) if routing_plan is None and "arxiv" in config["sources"] else ("", ""))
        source_reports = []
        if raw_feed is not None and raw_sources is not None:
            raise ValueError("Do not mix legacy and multi-source fixtures")
        if used >= config["daily_limit"] and run_mode == "daily":
            papers, total = [], None
            source_mode = "daily_limit_reached_no_fetch"
        elif routing_plan is not None:
            source_mode = 'offline_fixture' if raw_sources is not None else 'live_domain_routed'
            api_requests = [r for r in routing_plan['requests'] if r['execution'] == 'implemented_api']
            papers, source_reports = paper_sources.collect(
                config, window_now, query_url, parse_feed, download_feed,
                fixtures=raw_sources, planned_requests=api_requests)
            papers.extend(host_papers)
            source_reports.extend(host_reports)
            total = None
        elif raw_feed is not None:
            # Keep v1.0 fixture and active-run compatibility. No network on this route.
            source_mode = "offline_fixture"
            old_papers, total = parse_feed(raw_feed)
            papers = [paper_sources.arxiv_record(p) for p in old_papers]
            source_reports = [{"source": "arxiv", "status": "ok", "query": query,
                               "api_total_results": total, "parsed_count": len(papers)}]
        else:
            source_mode = "offline_fixture" if raw_sources is not None else "live_multi_api"
            papers, source_reports = paper_sources.collect(
                config, now, query_url, parse_feed, download_feed, fixtures=raw_sources)
            total = None  # Query totals overlap and must not be summed as unique papers.
        # Merge before filtering dates: another source may reveal an older first
        # publication date for the same DOI. Do not discard that evidence first.
        all_merged = paper_sources.merge_records(papers)
        days = 1 if config["date_mode"] == "today" else config["lookback_days"]
        recent = [p for p in all_merged if today_policy.dated_in_window(p, window_now, config["timezone"], days)]
        merged = recent
        merged.sort(key=lambda p: p["published"], reverse=True)
        bounded = merged[:config["candidate_limit"]]
        candidates = [p for p in bounded if not workflow.history_matches(p, discovery_history)]
        history_skipped = [{"paper_id": p["paper_id"], "history_keys": workflow.history_matches(p, discovery_history)}
                           for p in bounded if workflow.history_matches(p, discovery_history)]
        expected_sources = set(execution_sources)
        ok_sources = {r["source"] for r in source_reports if r["status"] == "ok"}
        retrieval_complete = bool(source_reports) and ok_sources == expected_sources and all(r["status"] == "ok" for r in source_reports)
        payload = {
            "source_mode": source_mode, "retrieved_at": now.isoformat(), "query": query,
            "api_url": url, "api_total_results": total, "source_reports": source_reports,
            "retrieval_complete": retrieval_complete, "successful_sources": sorted(ok_sources),
            "unavailable_or_unqueried_sources": sorted(expected_sources - ok_sources),
            "date_mode": config["date_mode"], "lookback_days": days, "target_date": date, "timezone": config["timezone"],
            "window_start_utc": today_policy.window_bounds(now, config["timezone"], days)[0].isoformat(),
            "window_end_utc": now.astimezone(timezone.utc).isoformat(),
            "history_skipped": history_skipped,
            "retrieved_record_count": len(papers), "retrieved_unique_count": len(all_merged),
            "in_window_count": len(recent), "date_filtered_count": len(all_merged) - len(recent),
            "duplicate_record_count": len(papers) - len(all_merged),
            "returned_candidate_limit": config["candidate_limit"],
            "history_skipped_count": len(bounded) - len(candidates), "candidates": candidates,
            "scope_note": "按配置本地日历窗口选择，默认今天及前两天，不是滚动72小时；精确时间换算到配置时区，只有日期的记录按来源标示日期，不能假定时区。arXiv使用首次提交/处理时间而非公告日；其他源使用首次发表日。旧稿新索引/修订不算新文。各源共享上限，非全量，接口/索引可能滞后。",
        }
        if routing_plan is not None:
            payload.update(source_routing_plan=routing_plan, execution_sources=execution_sources,
                           window_start_utc=routing_plan['window_start_utc'],
                           window_end_utc=routing_plan['window_end_utc'])
        payload.update(workflow.retrieval_summary(execution_sources, source_reports, source_mode))
        import shortlist
        workflow_version = shortlist.ROUTING_VERSION if routing_plan is not None else shortlist.VERSION
        manifest = {"screening_policy": shortlist.POLICY, "screening_workflow_version": workflow_version,
                    "schema_version": 1, "workflow_version": workflow_version, "run_mode": run_mode, "run_dir": str(run), "profile_dir": str(profile), "token": token,
                    "date": date, "created_at": now.isoformat(), "status": "prepared", "config": config,
                    "remaining_new_selections": 1 if run_mode == "test_once" else max(0, config["daily_limit"] - used),
                    "selection_policy_version": (today_policy.POLICY_VERSION if config["date_mode"] == "today"
                                                 else today_policy.RECENT_POLICY_VERSION)}
        if routing_plan is not None:
            manifest.update(source_routing_plan=routing_plan, execution_sources=execution_sources, source_mode=source_mode)
        if zotero_status is not None:
            manifest["zotero_runtime"] = zotero_status
        manifest["selection_capacity"] = manifest["remaining_new_selections"]
        manifest.update(workflow.status_fields(manifest, payload, {}))
        atomic_json(run / "candidates.json", payload)
        atomic_json(run / "run.json", manifest)
        atomic_json(run / "results.json", {})
        return {"run_dir": str(run), "candidates_file": str(run / "candidates.json"),
                "new_candidate_count": len(candidates), "remaining_new_selections": manifest["remaining_new_selections"],
                "source_mode": source_mode, "target_date": date, "timezone": config["timezone"],
                "selection_policy_version": manifest["selection_policy_version"],
                "screening_policy": manifest["screening_policy"],
                "screening_workflow_version": manifest["screening_workflow_version"],
                "zotero_runtime": manifest.get("zotero_runtime"),
                **workflow.status_fields(manifest, payload, {})}
    except Exception:
        if lock_path.exists() and read_json(lock_path).get("token") == token:
            lock_path.unlink()
        raise


def active_run(run: Path) -> tuple[dict[str, Any], Path]:
    run = run.resolve()
    manifest = read_json(run / "run.json")
    import shortlist
    shortlist.validate_policy(manifest)
    if Path(manifest["run_dir"]).resolve() != run:
        raise ValueError("Run path does not match manifest")
    profile = Path(manifest["profile_dir"])
    lock = read_json(profile / ".active-run.json")
    if lock.get("token") != manifest.get("token") or Path(lock["run_dir"]).resolve() != run:
        raise ValueError("Run does not own the active lock")
    if manifest.get("status") != "prepared":
        raise ValueError("This run has already finished")
    if 'source_routing' in manifest.get('config', {}):
        workflow.execution_sources(manifest, read_json(run / 'candidates.json'))
    return manifest, profile


def validate_result(row: dict[str, Any], *, require_ratings: bool = False) -> dict[str, Any]:
    r = {**DEFAULT_STATUS, **row}
    for field, allowed in STATUSES.items():
        if not isinstance(r.get(field), str) or r.get(field) not in allowed:
            raise ValueError("Invalid " + field)
    if not isinstance(r.get("selection_reason"), str) or not r["selection_reason"].strip():
        raise ValueError("selection_reason is required")
    for field in ("item_key", "attachment_key", "collection_key"):
        if r.get(field) and (not isinstance(r[field], str) or not KEY.fullmatch(r[field])):
            raise ValueError("Invalid " + field)
    if r["metadata_status"] in {"saved", "reused"} and not r.get("item_key"):
        raise ValueError("Confirmed metadata needs an item_key")
    if r["collection_status"] == "confirmed" and (not r.get("collection_key") or r["metadata_status"] not in {"saved", "reused"}):
        raise ValueError("Confirmed collection needs confirmed metadata and a real collection_key")
    if r["pdf_status"] == "file_confirmed":
        proof = r.get("file_evidence")
        if (not r.get("attachment_key") or r["metadata_status"] not in {"saved", "reused"}
                or not isinstance(proof, dict) or proof.get("file_readable") is not True
                or proof.get("pdf_header_valid") is not True):
            raise ValueError("file_confirmed requires an attachment key and positive file/header evidence")
    if r["reading_status"] in {"brief_ready", "brief_partial"}:
        if (not isinstance(r.get("text_source"), str) or not r["text_source"].strip()
                or not isinstance(r.get("source_locations"), list) or not r["source_locations"]
                or any(not isinstance(x, str) or not x.strip() for x in r["source_locations"])):
            raise ValueError("A reading report needs source text and source locations")
        if r.get("text_source") == "abstract_only":
            raise ValueError("Abstract-only content is not a full-text brief")
    if r["reading_status"] == "brief_ready" and r["identity_status"] != "matched":
        raise ValueError("A ready brief requires matching paper identity")
    full = (r["metadata_status"] in {"saved", "reused"} and r["collection_status"] == "confirmed"
            and r["pdf_status"] == "file_confirmed" and r["identity_status"] == "matched"
            and r["reading_status"] == "brief_ready")
    r["outcome"] = "complete" if full else "partial"
    if r["stage"] == "done" and not full:
        raise ValueError("done is only valid when storage and the light brief are both verified")
    if r["stage"] == "pending" and not str(r.get("note", "")).strip():
        raise ValueError("Pending results must explain what remains unverified")
    return rating.apply_ratings(r, required=require_ratings)


def record(run: Path, row: dict[str, Any]) -> dict[str, Any]:
    run = run.resolve()
    manifest, profile = active_run(run)
    import shortlist
    new_policy = shortlist.validate_policy(manifest)
    if not isinstance(row, dict):
        raise ValueError('result must be an object')
    if new_policy and not isinstance(row.get('paper_id'), str):
        raise ValueError('v2 final record requires exact paper_id')
    candidates = {}
    for p in read_json(run / "candidates.json")["candidates"]:
        p = paper_sources.arxiv_record(p) if p.get("arxiv_id") else p
        candidates[p["base_id"]] = p
    requested = row.get("paper_id")
    if requested:
        if not isinstance(requested, str):
            raise ValueError("paper_id must be text")
        base = arxiv_id(requested[6:])[0] if requested.startswith("arxiv:") else requested
    elif row.get("arxiv_id"):
        base = arxiv_id(row["arxiv_id"])[0]
    else:
        raise ValueError("paper_id from this run's candidates is required")
    if base not in candidates:
        raise ValueError("Can only record a paper from this run's candidates")
    if candidates[base].get("identity_conflict"):
        raise ValueError("Unresolved metadata identity conflict; skip this candidate")
    selection_policy = manifest.get("selection_policy_version")
    if selection_policy not in {None, today_policy.POLICY_VERSION, today_policy.RECENT_POLICY_VERSION}:
        raise ValueError("Unsupported selection policy")
    if selection_policy:
        candidate = candidates[base]
        prepared_at = parse_time(manifest["created_at"])
        days = manifest["config"].get("lookback_days", 3) if selection_policy == today_policy.RECENT_POLICY_VERSION else 1
        if not today_policy.dated_in_window(candidate, prepared_at, manifest["config"]["timezone"], days):
            raise ValueError("Candidate is outside the recorded calendar window")
    results = read_json(run / "results.json")
    history = load_history(profile)
    old = history["papers"].get(base)
    for other_key in workflow.history_matches(candidates[base], history["papers"]):
        if other_key != base:
            raise ValueError("Paper identifier was already selected; do not create a duplicate")
    if old and old.get("run_dir") != str(run.resolve()):
        raise ValueError("Paper was already selected in another run; do not import it again")
    source_mode = read_json(run / "candidates.json").get("source_mode")
    if manifest.get('source_routing_plan') and source_mode not in workflow.LIVE_SOURCE_MODES:
        raise ValueError('offline_fixture 路由运行禁止最终预留或写入确认')
    if (selection_policy and old is None and source_mode in workflow.LIVE_SOURCE_MODES
            and not manifest.get('screening_policy')):
        current_day = today_policy.local_now(datetime.now(timezone.utc), manifest["config"]["timezone"]).date().isoformat()
        if current_day != manifest["date"]:
            raise ValueError("This day's run has expired: finish its report without new imports, then prepare today's run")
    used = sum(p["first_selected_date"] == manifest["date"] for p in history["papers"].values())
    if old is None:
        if manifest.get("run_mode") == "test_once":
            if any(p.get("run_dir") == str(run.resolve()) for p in history["papers"].values()):
                raise ValueError("Test mode permits at most one new paper, including interrupted reservations")
        elif used >= manifest["config"]["daily_limit"]:
            raise ValueError("Daily selection limit reached (at most 1–2 distinct papers)")
    previous = old or results.get(base) or {}
    if not candidates[base].get("abstract"):
        screening = {**previous, **row}
        if (not paper_sources.safe_link(screening.get("screening_source_url"))
                or not isinstance(screening.get("screening_note"), str) or not screening["screening_note"].strip()):
            raise ValueError("Missing abstract: retrieve an actual abstract/body first and record screening_source_url + screening_note; a title alone is insufficient")
    identity_keys = ("paper_id", "base_id", "arxiv_id", "doi", "pmid", "version", "title",
                     "identifier_type", "identifier", "source_kind", "sources", "record_type",
                     "related_published_doi", "related_paper_ids", "dedup_aliases",
                     "published", "date_basis", "date_precision", "risk_flags")
    merged = {**previous, **row}
    for field in identity_keys:
        merged.pop(field, None)
        if field in candidates[base]:
            merged[field] = candidates[base][field]
    if new_policy:
        if row['paper_id'] != candidates[base]['paper_id']:
            raise ValueError('Final paper_id must exactly match the saved candidate')
        reserved_at = previous.get('final_reserved_at')
        if previous and not reserved_at:
            raise ValueError('Missing original final reservation checkpoint')
        if 'final_reserved_at' in row and row['final_reserved_at'] != reserved_at:
            raise ValueError('final_reserved_at is generated and immutable')
        merged['final_reserved_at'] = reserved_at or datetime.now(timezone.utc).isoformat()
    if new_policy or (manifest.get("workflow_version") == "1.4.0" and source_mode in workflow.LIVE_SOURCE_MODES):
        workflow.validate_dedup(merged, candidates[base], manifest.get("run_mode", "daily"),
                                initial=old is None, read_only=new_policy and merged.get('metadata_status', 'not_attempted') == 'not_attempted')
    policy = manifest.get("rating_policy_version")
    if policy not in {None, rating.POLICY_VERSION}:
        raise ValueError("Unsupported rating policy; do not silently reinterpret this run")
    if selection_policy and policy is not None:
        raise ValueError("Do not mix legacy rating and today's selection policies")
    r = validate_result(merged, require_ratings=policy is not None)
    if selection_policy:
        r = today_policy.validate_selection(r, candidates[base], manifest["config"], manifest["date"])
    shortlist.validate_final(run, r, initial=not previous)
    # Initial screening remains the original checkpoint; post-reading changes go in evaluation.
    if previous.get("screening") and r.get("screening") != previous["screening"]:
        raise ValueError("Preserve initial screening; record revised judgement in reading_evaluation")
    if previous.get("reading_evaluation") and not r.get("reading_evaluation"):
        raise ValueError("Do not erase an existing reading evaluation")
    # A retry must not silently lose a server-returned key or import-job handle.
    for key in ("item_key", "attachment_key", "job_id", "library_id", "collection_key"):
        if previous.get(key) and r.get(key) != previous[key]:
            raise ValueError(f"Refusing to replace existing {key}; resolve the conflict explicitly")
    r.update({"first_selected_date": old["first_selected_date"] if old else manifest["date"],
              "run_dir": str(run.resolve()), "updated_at": datetime.now(timezone.utc).isoformat()})
    # Write history first: a crash must never release a reserved daily slot.
    if history.get("schema_version") == 1 and (profile / "history.json").is_file() and not (profile / "history.v1.backup.json").exists():
        atomic_json(profile / "history.v1.backup.json", history)
    history["schema_version"] = 2
    history["papers"][base] = r
    atomic_json(profile / "history.json", history)
    results[base] = r
    atomic_json(run / "results.json", results)
    manifest.update(workflow.status_fields(manifest, read_json(run / "candidates.json"), results))
    atomic_json(run / "run.json", manifest)
    return r


def finish(run: Path) -> dict[str, Any]:
    run = run.resolve()
    saved = read_json(run / "run.json")
    import shortlist
    new_policy = shortlist.validate_policy(saved)
    if new_policy:
        for row in load_history(Path(saved['profile_dir']))['papers'].values():
            if row.get('run_dir') == str(run):
                checked_row = validate_result(row)
                checked_row = today_policy.validate_selection(checked_row, row, saved['config'], saved['date'])
                shortlist.validate_final(run, checked_row)
                workflow.validate_dedup(checked_row, row, saved.get('run_mode', 'daily'), initial=False,
                                        read_only=checked_row['metadata_status'] == 'not_attempted')
    if saved.get("status") == "finished":
        if Path(saved["run_dir"]).resolve() != run:
            raise ValueError("Run path does not match manifest")
        lock_path = Path(saved["profile_dir"]) / ".active-run.json"
        if lock_path.exists():
            lock = read_json(lock_path)
            if lock.get("token") == saved.get("token"):
                lock_path.unlink()  # recover interruption after manifest save
            # A different active run must never be unlocked here.
        return {k: saved[k] for k in ("status", "selected_count", "complete_count", "report_path", "outcome_status", "retrieval_state", "run_mode", "new_item_count", "reused_item_count", "pdf_confirmed_count", "brief_ready_count", "fulltext_candidate_count", "candidate_new_item_count", "candidate_reused_item_count", "candidate_rejected_count", "candidate_pending_count") if k in saved}
    manifest, profile = active_run(run)
    report = run / "report.md"
    if not report.is_file() or not report.read_text(encoding="utf-8").strip():
        raise ValueError("Write the actual daily report.md before finishing")
    # Recover a checkpoint interrupted between history and results writes.
    results = {k: v for k, v in load_history(profile)["papers"].items() if v.get("run_dir") == str(run.resolve())}
    policy = manifest.get("rating_policy_version")
    if policy not in {None, rating.POLICY_VERSION}:
        raise ValueError("Unsupported rating policy")
    selection_policy = manifest.get("selection_policy_version")
    if selection_policy not in {None, today_policy.POLICY_VERSION, today_policy.RECENT_POLICY_VERSION} or (selection_policy and policy is not None):
        raise ValueError("Unsupported or mixed selection policy")
    for key, row in results.items():
        results[key] = validate_result(row, require_ratings=policy is not None)
        if selection_policy:
            results[key] = today_policy.validate_selection(results[key], row, manifest["config"], manifest["date"])
        shortlist.validate_final(run, results[key])
        if new_policy or (manifest.get("workflow_version") == "1.4.0" and read_json(run / "candidates.json").get("source_mode") in workflow.LIVE_SOURCE_MODES):
            workflow.validate_dedup(results[key], row, manifest.get("run_mode", "daily"), initial=False,
                                    read_only=new_policy and row.get('metadata_status') == 'not_attempted')
        if row["stage"] == "selected":
            raise ValueError("Unfinished selected rows must be marked pending with an honest reason")
    atomic_json(run / "results.json", results)
    if not selection_policy:  # old active runs keep their own completion contract
        grade_counts = {g: sum(r.get("reading_evaluation", {}).get("grade") == g for r in results.values())
                        for g in rating.GRADE_LABELS}
        manifest["reading_grade_counts"] = grade_counts
        manifest["unrated_legacy_count"] = sum(not r.get("reading_evaluation") for r in results.values())
    manifest.update({"status": "finished", "finished_at": datetime.now(timezone.utc).isoformat(),
                     "selected_count": len(results), "complete_count": sum(r["outcome"] == "complete" for r in results.values()),
                     "report_path": str(report)})
    manifest.update(workflow.status_fields(manifest, read_json(run / "candidates.json"), results))
    atomic_json(run / "run.json", manifest)
    (profile / ".active-run.json").unlink()
    return {k: manifest[k] for k in ("status", "selected_count", "complete_count", "report_path", "outcome_status", "retrieval_state", "run_mode", "new_item_count", "reused_item_count", "pdf_confirmed_count", "brief_ready_count", "fulltext_candidate_count", "candidate_new_item_count", "candidate_reused_item_count", "candidate_rejected_count", "candidate_pending_count") if k in manifest}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "test-once"):
        p = sub.add_parser(name, help="Fetch candidates; test-once explicitly authorizes one extra test slot")
        p.add_argument("--config", required=True, type=Path)
        p.add_argument('--host-results', type=Path, help='本次路由计划的宿主真实结构化书目结果')
    p = sub.add_parser("release-stale", help="Audit and release an orphaned active-run lock; never changes history or quotas")
    p.add_argument("--config", required=True, type=Path)
    for name in ("review", "record", "finish", "status", "attempt", "attempt-status", "complete", "bind-target"):
        p = sub.add_parser(name)
        p.add_argument("--run-dir", required=True, type=Path)
        if name not in {"finish", "status"}:
            p.add_argument("--result", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "release-stale":
            result = release_stale_lock(read_json(args.config))
        elif args.command in {"prepare", "test-once"}:
            config = read_json(args.config)
            host_data = read_json(args.host_results) if args.host_results else None
            if args.host_results and 'source_routing' not in config:
                raise ValueError('--host-results 需要 source_routing')
            runtime = ({'ready': False, 'started': False, 'disabled': True, 'reason': '路由发现阶段不启动 Zotero'}
                       if 'source_routing' in config else
                       zotero_runtime.ensure_zotero(config) if config.get("auto_start_zotero", True)
                       else {"ready": False, "started": False, "disabled": True})
            result = prepare(config, run_mode="test_once" if args.command == "test-once" else "daily",
                             zotero_status=runtime, host_results=host_data)
            result["zotero_runtime"] = runtime
        elif args.command in {'attempt', 'attempt-status', 'complete', 'bind-target'}:
            import shortlist
            run = args.run_dir.resolve()
            row = read_json(args.result)
            result = (shortlist.bind_target(run, row) if args.command == 'bind-target'
                      else shortlist.acquisition(run, row, args.command))
        elif args.command == 'review':
            import shortlist
            result = shortlist.record(args.run_dir.resolve(), read_json(args.result))
        elif args.command == "record":
            # record 只做本地预留/记账；必须成功后宿主才可执行真实写入。
            row = read_json(args.result)
            if not isinstance(row, dict):
                raise ValueError("result must be an object")
            result = record(args.run_dir.resolve(), row)
        elif args.command == "finish":
            result = finish(args.run_dir.resolve())
        else:
            run = args.run_dir.resolve()
            manifest = read_json(run / "run.json")
            import shortlist
            shortlist.validate_policy(manifest)
            history = load_history(Path(manifest["profile_dir"]))
            results = {k: v for k, v in history["papers"].items() if v.get("run_dir") == str(run)}
            manifest.update(workflow.status_fields(manifest, read_json(run / "candidates.json"), results))
            result = {"run": manifest, "results": results}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError, ET.ParseError, urllib.error.URLError,
            zotero_runtime.ZoteroStartupError) as exc:
        print(json.dumps({"error": str(exc), "action": "No success is implied. Resolve or report this step."}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
