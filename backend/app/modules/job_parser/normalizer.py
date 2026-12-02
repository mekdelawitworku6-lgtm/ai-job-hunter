"""Vacancy field extraction, normalization, and cross-channel deduplication."""

import hashlib
import re
from datetime import UTC, datetime

from app.modules.cv_parser.extractor import (
    _detect_education,
    _detect_experience_years,
    _detect_skills,
)
from app.modules.job_parser.schemas import NormalizedJobData, RawVacancy

_DEADLINE_PATTERNS = [
    r"(?:deadline|closing date|apply before|due date)\s*[:\-]?\s*(\d{4}-\d{2}-\d{2})",
    r"(?:deadline|closing date|apply before|due date)\s*[:\-]?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{4})",
    r"(?:deadline|closing date|apply before|due date)\s*[:\-]?\s*([A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})",
]

_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%b %d, %Y", "%b %d %Y", "%B %d, %Y", "%B %d %Y")


def _clean_line(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _extract_title(raw_text: str) -> str:
    for line in raw_text.splitlines():
        stripped = line.strip(" -•*#\t")
        if not stripped:
            continue
        match = re.match(
            r"^(?:job\s*vacancy|vacancy|job\s*title|position|role|title)\s*[:\-]\s*(.+)$",
            stripped,
            re.IGNORECASE,
        )
        if match:
            return _clean_line(match.group(1))[:255]
        return _clean_line(stripped)[:255]
    return "Untitled Vacancy"


def _extract_company(raw_text: str) -> str:
    match = re.search(
        r"^(?:company|organization|employer)\s*[:\-]\s*(.+)$", raw_text, re.IGNORECASE | re.MULTILINE
    )
    if match:
        return _clean_line(match.group(1))[:255]
    return ""


def _extract_location_and_remote(raw_text: str) -> tuple[str, bool]:
    lower = raw_text.lower()
    is_remote = any(k in lower for k in ("remote", "work from home", "wfh", "anywhere"))

    match = re.search(r"^(?:location|work\s*place|city)\s*[:\-]\s*(.+)$", raw_text, re.IGNORECASE | re.MULTILINE)
    if match:
        loc = _clean_line(match.group(1))[:120]
        return loc, is_remote or ("remote" in loc.lower())

    if "addis ababa" in lower or "addis" in lower:
        return "Addis Ababa", is_remote
    if is_remote:
        return "Remote", True
    return "", False


def _extract_deadline(raw_text: str) -> datetime | None:
    for pattern in _DEADLINE_PATTERNS:
        match = re.search(pattern, raw_text, re.IGNORECASE)
        if not match:
            continue
        candidate = _clean_line(match.group(1))
        for fmt in _DATE_FORMATS:
            try:
                dt = datetime.strptime(candidate, fmt)
                return dt.replace(hour=23, minute=59, second=59, tzinfo=UTC)
            except ValueError:
                continue
    return None


def _extract_application_url(raw_text: str) -> str | None:
    url_match = re.search(r"https?://[^\s<>()\"']+", raw_text)
    if url_match:
        return url_match.group(0).rstrip(".,;)")[:512]
    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", raw_text)
    if email_match:
        return f"mailto:{email_match.group(0)}"[:512]
    return None


def _extract_education_optional(lower_text: str) -> str | None:
    if not any(
        k in lower_text
        for k in ("ph.d", "phd", "doctorate", "master", "msc", "mba", "bachelor", "bsc", "degree", "diploma")
    ):
        return None
    return _detect_education(lower_text)


def _extract_experience_optional(lower_text: str) -> int | None:
    if not re.search(r"\d{1,2}\s*\+?\s*(?:years?|yrs?)", lower_text):
        return None
    return _detect_experience_years(lower_text)


def compute_vacancy_fingerprint(
    *,
    title: str,
    company: str,
    deadline: datetime | None,
    raw_text: str,
) -> str:
    """Compute a normalized cross-channel deduplication fingerprint."""
    norm_title = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
    norm_company = re.sub(r"\b(plc|inc|ltd|limited|sc|corp)\b", "", company.lower())
    norm_company = re.sub(r"[^a-z0-9]+", " ", norm_company).strip()
    deadline_key = deadline.date().isoformat() if deadline else ""

    if norm_company:
        key = f"{norm_title}|{norm_company}|{deadline_key}"
    else:
        snippet = re.sub(r"[^a-z0-9]+", " ", raw_text.lower()).strip()[:160]
        key = f"{norm_title}|{deadline_key}|{snippet}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def normalize_vacancy(raw: RawVacancy) -> NormalizedJobData:
    """Normalize a raw collected post into a standardized job structure."""
    text = raw.raw_text.strip()
    lower = text.lower()

    title = _clean_line(raw.title)[:255] if raw.title else _extract_title(text)
    company = _clean_line(raw.company)[:255] if raw.company else _extract_company(text)

    if raw.location:
        location = _clean_line(raw.location)[:120]
        is_remote = (
            raw.is_remote
            if raw.is_remote is not None
            else ("remote" in location.lower() or "remote" in lower)
        )
    else:
        location, is_remote = _extract_location_and_remote(text)
        if raw.is_remote is not None:
            is_remote = raw.is_remote

    deadline = raw.deadline or _extract_deadline(text)
    application_url = raw.application_url or _extract_application_url(text)
    skills = _detect_skills(lower)
    education_req = _extract_education_optional(lower)
    exp_years = _extract_experience_optional(lower)

    fingerprint = compute_vacancy_fingerprint(
        title=title,
        company=company,
        deadline=deadline,
        raw_text=text,
    )
    return NormalizedJobData(
        external_id=raw.external_id,
        fingerprint=fingerprint,
        raw_text=text,
        title=title,
        company=company,
        location=location,
        is_remote=is_remote,
        deadline=deadline,
        education_requirement=education_req,
        experience_years_min=exp_years,
        application_url=application_url,
        posted_at=raw.posted_at,
        skills=skills,
    )
