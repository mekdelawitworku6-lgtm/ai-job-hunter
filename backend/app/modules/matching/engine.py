"""Deterministic Stage 1 (eligibility) and Stage 2 (weighted scoring) engine."""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.modules.cv_parser.models import DEFAULT_SCORE_WEIGHTS, CVProfile
from app.modules.job_parser.models import Job

EDUCATION_RANK: dict[str, int] = {
    "diploma": 1,
    "bachelor": 2,
    "master": 3,
    "phd": 4,
}

_STOP_WORDS = {"and", "or", "for", "the", "a", "an", "in", "of", "to", "with", "at"}


@dataclass
class EvaluationResult:
    """Result of deterministic eligibility and weighted scoring stages."""

    eligible: bool
    ineligible_reasons: list[str] = field(default_factory=list)
    score: float = 0.0
    score_breakdown: dict[str, float] = field(default_factory=dict)
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)


def _tokenize(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return {t for t in tokens if len(t) > 1 and t not in _STOP_WORDS}


def check_eligibility(
    job: Job, profile: CVProfile, *, now: datetime | None = None
) -> tuple[bool, list[str]]:
    """Stage 1: Strict rule-based eligibility checks (no AI)."""
    reasons: list[str] = []
    current_time = now or datetime.now(UTC)

    # 1. Deadline check
    if job.deadline is not None:
        deadline = job.deadline
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=UTC)
        if deadline < current_time:
            reasons.append("Deadline has passed.")

    # 2. Location / remote fit check
    preferred = {loc.strip().lower() for loc in (profile.preferred_locations or []) if loc.strip()}
    if preferred:
        remote_allowed = "remote" in preferred
        job_loc = (job.location or "").strip().lower()
        location_ok = False
        if job.is_remote and remote_allowed:
            location_ok = True
        elif job_loc:
            location_ok = any(pref in job_loc or job_loc in pref for pref in preferred)
        elif not job.is_remote:
            # Unspecified location in raw vacancy text is allowed unless explicitly non-matching
            location_ok = True

        if not location_ok:
            reasons.append(f"Location '{job.location or 'unspecified'}' does not match preferences.")

    # 3. Education check
    if job.education_requirement:
        req_rank = EDUCATION_RANK.get(job.education_requirement.lower(), 2)
        prof_rank = EDUCATION_RANK.get((profile.education_level or "bachelor").lower(), 2)
        if prof_rank < req_rank:
            reasons.append(
                f"Requires {job.education_requirement} education (profile has {profile.education_level})."
            )

    # 4. Experience ceiling check
    if job.experience_years_min is not None and profile.experience_years < job.experience_years_min:
        reasons.append(
            f"Requires {job.experience_years_min}+ years experience (profile has {profile.experience_years})."
        )

    return len(reasons) == 0, reasons


def evaluate_deterministic(
    *,
    job: Job,
    job_skills: list[str],
    profile: CVProfile,
    profile_skills: list[str],
    now: datetime | None = None,
) -> EvaluationResult:
    """Run Stage 1 eligibility checks and Stage 2 weighted scoring."""
    eligible, reasons = check_eligibility(job, profile, now=now)

    job_skill_map = {s.strip().lower(): s.strip() for s in job_skills if s.strip()}
    prof_skill_set = {s.strip().lower() for s in profile_skills if s.strip()}

    matched_keys = sorted(set(job_skill_map.keys()) & prof_skill_set)
    missing_keys = sorted(set(job_skill_map.keys()) - prof_skill_set)
    matched_skills = [job_skill_map[k] for k in matched_keys]
    missing_skills = [job_skill_map[k] for k in missing_keys]

    if not eligible:
        return EvaluationResult(
            eligible=False,
            ineligible_reasons=reasons,
            score=0.0,
            score_breakdown={k: 0.0 for k in DEFAULT_SCORE_WEIGHTS},
            matched_skills=matched_skills,
            missing_skills=missing_skills,
        )

    weights = dict(DEFAULT_SCORE_WEIGHTS)
    if profile.score_weights:
        weights.update(profile.score_weights)

    # 1. Skills score
    if job_skill_map:
        skills_ratio = len(matched_keys) / len(job_skill_map)
    else:
        skills_ratio = 0.5
    skills_score = round(weights["skills"] * skills_ratio, 2)

    # 2. Experience score
    if job.experience_years_min is None or job.experience_years_min <= 0:
        exp_ratio = 1.0
    else:
        exp_ratio = min(1.0, profile.experience_years / job.experience_years_min)
    exp_score = round(weights["experience"] * exp_ratio, 2)

    # 3. Education score
    edu_score = float(weights["education"])

    # 4. Location / remote fit score
    preferred = {loc.strip().lower() for loc in (profile.preferred_locations or []) if loc.strip()}
    job_loc = (job.location or "").strip().lower()
    if (job.is_remote and "remote" in preferred) or (
        job_loc and any(pref in job_loc or job_loc in pref for pref in preferred)
    ):
        loc_ratio = 1.0
    else:
        loc_ratio = 0.5
    loc_score = round(weights["location"] * loc_ratio, 2)

    # 5. Role & title fit score
    role_tokens = _tokenize(f"{profile.target_role} {profile.profile_name}")
    title_tokens = _tokenize(job.title)
    if role_tokens and title_tokens:
        role_ratio = len(role_tokens & title_tokens) / len(title_tokens)
    else:
        role_ratio = 0.5
    role_score = round(weights["role"] * min(1.0, role_ratio), 2)

    breakdown = {
        "skills": skills_score,
        "experience": exp_score,
        "education": edu_score,
        "location": loc_score,
        "role": role_score,
    }
    total_score = round(min(100.0, sum(breakdown.values())), 1)

    return EvaluationResult(
        eligible=True,
        ineligible_reasons=[],
        score=total_score,
        score_breakdown=breakdown,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
    )
