"""Base collector interface shared across Telegram, website, and email sources."""

from abc import ABC, abstractmethod

from app.modules.job_parser.normalizer import normalize_vacancy
from app.modules.job_parser.schemas import NormalizedJobData, RawVacancy
from app.modules.job_sources.models import JobSource


class BaseCollector(ABC):
    """Common interface: fetch() raw posts and normalize() into standard jobs."""

    @abstractmethod
    async def fetch(self, source: JobSource) -> list[RawVacancy]:
        """Collect raw vacancy posts from the configured source."""

    def normalize(self, raw: RawVacancy) -> NormalizedJobData:
        """Convert a raw vacancy post into a standardized job payload."""
        return normalize_vacancy(raw)
