"""Calendar-day eligibility and a small, evidence-recording selection gate.

No scientific truth scoring. The host must actually inspect the cited official
pages. These checks validate fields, dates and consistency, not source truth.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

POLICY_VERSION = "today-picks-v1"
RECENT_POLICY_VERSION = "recent-picks-v1"
DEFAULT_TIMEZONE = "Asia/Shanghai"


def resolve_timezone(name: str) -> tzinfo:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("timezone must be an IANA name or explicit UTC offset")
    if name in {"UTC", "Etc/UTC", "Z"}:
        return timezone.utc
    m = re.fullmatch(r"(?:UTC)?([+-])(\d{2}):(\d{2})", name)
    if m:
        hours, minutes = int(m[2]), int(m[3])
        if hours > 14 or minutes > 59 or (hours == 14 and minutes):
            raise ValueError("Invalid UTC offset")
        delta = timedelta(hours=hours, minutes=minutes)
        return timezone(delta if m[1] == "+" else -delta)
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        # These zones have fixed current-day offsets when tzdata is absent.
        if name == "Asia/Shanghai":
            return timezone(timedelta(hours=8), name)
        if name == "Asia/Tokyo":
            return timezone(timedelta(hours=9), name)
        raise ValueError("Timezone database unavailable for " + name + "; use an explicit UTC offset") from None


def local_now(now: datetime, name: str = "Asia/Tokyo") -> datetime:
    if now.tzinfo is None:
        raise ValueError("now must have a timezone")
    return now.astimezone(resolve_timezone(name))


def day_bounds(now: datetime, name: str = "Asia/Tokyo") -> tuple[datetime, datetime]:
    """Local midnight through the current instant; never rolling last 24 hours."""
    current = local_now(now, name)
    start = datetime.combine(current.date(), time.min, tzinfo=current.tzinfo)
    return start.astimezone(timezone.utc), current.astimezone(timezone.utc)


def window_bounds(now: datetime, name: str = DEFAULT_TIMEZONE, days: int = 3) -> tuple[datetime, datetime]:
    """Local midnight of the first included day through the current instant."""
    if type(days) is not int or days < 1:
        raise ValueError("days must be a positive integer")
    current = local_now(now, name)
    first_day = current.date() - timedelta(days=days - 1)
    start = datetime.combine(first_day, time.min, tzinfo=current.tzinfo)
    return start.astimezone(timezone.utc), current.astimezone(timezone.utc)


def publication_date(paper: dict):
    """按声明精度解析，不把来源日、月、年虚构成精确时刻。"""
    try:
        value, precision = paper['published'], paper['date_precision']
        if precision == 'second':
            parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
            return parsed.astimezone(timezone.utc) if parsed.tzinfo is not None else None
        if precision == 'day' and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
            return date.fromisoformat(value)
        if precision == 'month' and re.fullmatch(r'\d{4}-\d{2}', value):
            parsed = date.fromisoformat(value + '-01')
            return parsed.year, parsed.month
        if precision == 'year' and re.fullmatch(r'\d{4}', value):
            return date(int(value), 1, 1).year
    except (KeyError, ValueError, TypeError, AttributeError):
        pass
    return None


def dated_in_window(paper: dict, now: datetime, name: str = DEFAULT_TIMEZONE, days: int = 3) -> bool:
    """所有已知日期证据均须通过；更早日期不能被合并主日期掩盖。"""
    start, end = window_bounds(now, name, days)
    local = local_now(now, name).date()
    first_day = local - timedelta(days=days - 1)
    known = False
    for evidence in [paper, *paper.get('date_evidence', [])]:
        published = publication_date(evidence)
        if published is None:
            continue
        known = True
        precision = evidence.get('date_precision')
        if precision == 'second':
            if not start <= published <= end:
                return False
        elif precision == 'day':
            if not first_day <= published <= local:
                return False
        else:
            # 保持旧的保守规则：月/年证据不补齐日，也不据此认定为窗口内新文。
            return False
    return known


def dated_today(paper: dict, now: datetime, name: str = "Asia/Tokyo") -> bool:
    """Timestamp: local date + not future. Day-only: source's reported date label.

    A date without a time/zone is never manufactured into a precise instant.
    Missing/month/year dates cannot establish today's eligibility.
    """
    current = local_now(now, name)
    try:
        if paper.get("date_precision") == "second":
            dt = datetime.fromisoformat(paper["published"].replace("Z", "+00:00"))
            return (dt.tzinfo is not None and dt <= current
                    and dt.astimezone(current.tzinfo).date() == current.date())
        if paper.get("date_precision") == "day":
            return date.fromisoformat(paper["published"]) == current.date()
    except (KeyError, ValueError, TypeError, AttributeError):
        pass
    return False


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(name + " must contain observed evidence or a specific reason")
    return value.strip()


def validate_selection(row: dict, candidate: dict, config: dict, target_day: str) -> dict:
    """Small gate before reserving one of the two daily slots. No A/B/C or scores."""
    from sources import safe_link  # late import keeps date helpers independent
    r = dict(row)
    check = r.get("selection_check")
    if not isinstance(check, dict):
        raise ValueError("Record the actual selection_check before any Zotero write")
    check = dict(check)
    allowed = {"basis", "identity_verified", "relevance", "publication_status", "publication_date",
               "update_check", "evidence_urls", "evidence_note"}
    if set(check) - allowed:
        raise ValueError("Unknown selection_check fields")
    if check.get("basis") not in {"abstract", "key_sections"}:
        raise ValueError("Read a real abstract or key sections; title-only selection is not allowed")
    if check.get("identity_verified") is not True:
        raise ValueError("Verify the exact paper identity on an official record")
    if check.get("relevance") != "high":
        raise ValueError("Only papers directly relevant to the research need may be daily picks")
    if config.get("date_mode", "today") == "recent":
        days = config.get("lookback_days", 3)
        if type(days) is not int or days < 1:
            raise ValueError("lookback_days must be a positive integer")
        try:
            last_day = date.fromisoformat(target_day)
            if candidate.get("date_precision") == "day":
                candidate_day = date.fromisoformat(candidate["published"])
            elif candidate.get("date_precision") == "second":
                published = datetime.fromisoformat(candidate["published"].replace("Z", "+00:00"))
                if published.tzinfo is None:
                    raise ValueError("Candidate timestamp must have a timezone")
                candidate_day = published.astimezone(resolve_timezone(config.get("timezone", DEFAULT_TIMEZONE))).date()
            else:
                raise ValueError("Candidate needs a verified day or timestamp")
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError("Candidate needs a verified day or timestamp") from exc
        if not (last_day - timedelta(days=days - 1) <= candidate_day <= last_day):
            raise ValueError("Selected paper is outside the recent local calendar window")
        if check.get("publication_date") != candidate_day.isoformat():
            raise ValueError("Verified publication date must match the candidate's actual local date")
    elif check.get("publication_date") != target_day:
        raise ValueError("Selected paper must have the target day's verified publication/submission date")
    status = check.get("publication_status")
    if status not in {"peer_reviewed_published", "preprint", "unknown"}:
        raise ValueError("Unknown publication_status")
    if status == "unknown":
        raise ValueError("Unverified publication/review status is not eligible for automatic import")
    is_preprint = candidate.get("record_type") == "preprint" or status == "preprint"
    if is_preprint:
        if config.get("preprint_policy", "exclude") != "allow":
            raise ValueError("Unreviewed preprints are excluded by the current collection policy")
        if candidate.get("record_type") == "preprint" and status != "preprint":
            raise ValueError("Do not relabel a preprint record as a reviewed published version")
    if check.get("update_check") not in {"checked_no_notice_found", "correction_reviewed"}:
        raise ValueError("Unresolved/unchecked updates or withdrawal/retraction concerns block automatic import")
    risks = set(candidate.get("risk_flags", []))
    if risks & {"retraction", "withdrawal", "expression_of_concern"}:
        raise ValueError("Candidate has a withdrawal/retraction/concern signal; do not auto-select")
    if "correction" in risks and check["update_check"] != "correction_reviewed":
        raise ValueError("Read the correction and its relevance before selecting this paper")
    urls = check.get("evidence_urls")
    if (not isinstance(urls, list) or not urls or len(urls) > 4
            or any(not safe_link(u) or not u.startswith("https://") for u in urls)):
        raise ValueError("Record 1–4 actual HTTPS official evidence URLs, without local paths or credentials")
    check["evidence_note"] = _text(check.get("evidence_note"), "selection_check.evidence_note")
    r["selection_reason"] = _text(r.get("selection_reason"), "selection_reason")
    r["selection_check"] = check
    r["selection_label"] = "今日精选"
    return r
