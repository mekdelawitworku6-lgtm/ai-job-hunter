"""Deterministic text and profile field extraction for PDF and DOCX CVs."""

import re
from dataclasses import dataclass
from io import BytesIO

import docx
import fitz

KNOWN_SKILLS: dict[str, tuple[str, str]] = {
    "python": ("Python", "backend"),
    "fastapi": ("FastAPI", "backend"),
    "django": ("Django", "backend"),
    "flask": ("Flask", "backend"),
    "sqlalchemy": ("SQLAlchemy", "backend"),
    "alembic": ("Alembic", "backend"),
    "javascript": ("JavaScript", "frontend"),
    "typescript": ("TypeScript", "frontend"),
    "react": ("React", "frontend"),
    "next.js": ("Next.js", "frontend"),
    "nextjs": ("Next.js", "frontend"),
    "node.js": ("Node.js", "backend"),
    "nodejs": ("Node.js", "backend"),
    "postgresql": ("PostgreSQL", "database"),
    "postgres": ("PostgreSQL", "database"),
    "mysql": ("MySQL", "database"),
    "mongodb": ("MongoDB", "database"),
    "sql": ("SQL", "database"),
    "docker": ("Docker", "devops"),
    "kubernetes": ("Kubernetes", "devops"),
    "git": ("Git", "devops"),
    "linux": ("Linux", "devops"),
    "aws": ("AWS", "cloud"),
    "java": ("Java", "backend"),
    "c#": ("C#", "backend"),
    "flutter": ("Flutter", "mobile"),
    "react native": ("React Native", "mobile"),
    "tailwind": ("Tailwind CSS", "frontend"),
    "html": ("HTML", "frontend"),
    "css": ("CSS", "frontend"),
    "rest api": ("REST API", "backend"),
    "graphql": ("GraphQL", "backend"),
    "accounting": ("Accounting", "finance"),
    "ifrs": ("IFRS", "finance"),
    "quickbooks": ("QuickBooks", "finance"),
    "excel": ("Excel", "office"),
    "peachtree": ("Peachtree", "finance"),
    "data analysis": ("Data Analysis", "data"),
    "machine learning": ("Machine Learning", "ai"),
    "pandas": ("Pandas", "data"),
}


@dataclass
class ExtractedCVData:
    """Structured hints extracted deterministically from a CV."""

    raw_text: str
    skills: list[tuple[str, str, str]]  # (normalized_name, display_name, category)
    education_level: str
    experience_years: int
    summary: str


def extract_text_from_pdf(data: bytes) -> str:
    """Extract plain text from a PDF document using PyMuPDF."""
    pages: list[str] = []
    with fitz.open(stream=data, filetype="pdf") as doc:
        for page in doc:
            pages.append(page.get_text("text"))
    return "\n".join(pages).strip()


def extract_text_from_docx(data: bytes) -> str:
    """Extract plain text from a DOCX document using python-docx."""
    document = docx.Document(BytesIO(data))
    parts = [p.text.strip() for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_text:
                parts.append(row_text)
    return "\n".join(parts).strip()


def _detect_education(lower_text: str) -> str:
    if any(k in lower_text for k in ("ph.d", "phd", "doctorate")):
        return "phd"
    if any(k in lower_text for k in ("master", "msc", "m.sc", "mba", "ma ")):
        return "master"
    if any(k in lower_text for k in ("bachelor", "bsc", "b.sc", "b.a", "ba ", "degree")):
        return "bachelor"
    if "diploma" in lower_text:
        return "diploma"
    return "bachelor"


def _detect_experience_years(lower_text: str) -> int:
    matches = re.findall(r"(\d{1,2})\s*\+?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience)?", lower_text)
    years = [int(m) for m in matches if 0 <= int(m) <= 40]
    return max(years) if years else 0


def _detect_skills(lower_text: str) -> list[tuple[str, str, str]]:
    found: dict[str, tuple[str, str, str]] = {}
    for keyword, (display, category) in KNOWN_SKILLS.items():
        pattern = rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])"
        if re.search(pattern, lower_text):
            norm = display.lower()
            found[norm] = (norm, display, category)
    return list(found.values())


def extract_profile_fields(raw_text: str) -> ExtractedCVData:
    """Parse normalized skills, education, experience, and summary from CV text."""
    cleaned = re.sub(r"\s+", " ", raw_text).strip()
    lower = raw_text.lower()
    return ExtractedCVData(
        raw_text=raw_text,
        skills=_detect_skills(lower),
        education_level=_detect_education(lower),
        experience_years=_detect_experience_years(lower),
        summary=cleaned[:500],
    )
