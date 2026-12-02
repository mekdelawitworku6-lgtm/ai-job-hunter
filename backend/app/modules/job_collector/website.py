"""Website collector using httpx and BeautifulSoup for Ethiojobs and career pages."""

from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from app.modules.job_collector.base import BaseCollector
from app.modules.job_parser.schemas import RawVacancy
from app.modules.job_sources.models import JobSource

_CARD_SELECTORS = (
    "article.job-item",
    "article.vacancy",
    "div.job-card",
    "div.job-item",
    "div.vacancy-item",
    "li.job-listing",
    "article",
)


class WebsiteCollector(BaseCollector):
    """Polls HTML career pages and job boards without headless browser overhead."""

    def __init__(self, http_client: httpx.AsyncClient | None = None, timeout: float = 20.0) -> None:
        self._external_client = http_client
        self._timeout = timeout

    async def fetch(self, source: JobSource) -> list[RawVacancy]:
        """Download HTML from source.identifier and parse vacancy cards."""
        headers = {
            "User-Agent": "AIJobHunter/0.1 (+private-vacancy-collector)",
            "Accept": "text/html,application/xhtml+xml",
        }
        if self._external_client is not None:
            resp = await self._external_client.get(source.identifier, headers=headers)
            resp.raise_for_status()
            return self.parse_html(resp.text, base_url=source.identifier)

        async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=True) as client:
            resp = await client.get(source.identifier, headers=headers)
            resp.raise_for_status()
            return self.parse_html(resp.text, base_url=source.identifier)

    def parse_html(self, html: str, base_url: str) -> list[RawVacancy]:
        """Extract RawVacancy entries from an HTML job listing page."""
        soup = BeautifulSoup(html, "html.parser")
        cards = []
        for selector in _CARD_SELECTORS:
            matched = soup.select(selector)
            if matched:
                cards = matched
                break

        vacancies: list[RawVacancy] = []
        seen_urls: set[str] = set()

        for card in cards:
            link_el = card.find("a", href=True)
            title_el = card.find(["h1", "h2", "h3", "h4"]) or link_el
            title = title_el.get_text(" ", strip=True) if title_el else ""
            raw_text = card.get_text("\n", strip=True)
            if not raw_text or len(raw_text) < 20:
                continue

            company_el = card.select_one(".company, .employer, [data-company]")
            location_el = card.select_one(".location, .city, [data-location]")
            href = urljoin(base_url, str(link_el["href"])) if link_el else None
            if href and href in seen_urls:
                continue
            if href:
                seen_urls.add(href)

            vacancies.append(
                RawVacancy(
                    external_id=href,
                    raw_text=raw_text,
                    title=title or None,
                    company=company_el.get_text(" ", strip=True) if company_el else None,
                    location=location_el.get_text(" ", strip=True) if location_el else None,
                    application_url=href,
                )
            )
        return vacancies
