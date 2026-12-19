"""Job-board clients. Every source returns jobs in the same normalised shape."""

import os
import re
from datetime import datetime, timedelta, timezone

import requests

REED_URL = "https://www.reed.co.uk/api/1.0/search"
ADZUNA_URL = "https://api.adzuna.com/v1/api/jobs/gb/search/1"


def _normalise(
    *,
    source: str,
    job_id: str,
    title: str,
    company: str,
    location: str,
    salary_min,
    salary_max,
    description: str,
    url: str,
    created: str,
    query: str,
) -> dict:
    return {
        "id": f"{source}:{job_id}",
        "source": source,
        "title": title or "",
        "company": company or "Unknown",
        "location": location or "",
        "salary_min": salary_min,
        "salary_max": salary_max,
        "description": description or "",
        "redirect_url": url or "",
        "created": created or "",
        "matched_query": query,
    }


def fetch_reed_jobs(
    queries: list[str],
    location: str = "London",
    distance_miles: int = 15,
    results_to_take: int = 50,
    part_time_only: bool = True,
) -> list[dict]:
    """Reed UK search. No contract-type filter: permanent, temporary and
    fixed-term roles are all PAYE employment; contractor roles are removed
    later by the hard filters."""
    api_key = os.getenv("REED_API_KEY")
    if not api_key:
        raise ValueError("Missing REED_API_KEY in environment variables.")

    jobs = []
    for query in queries:
        params = {
            "keywords": query,
            "locationName": location,
            "distanceFromLocation": distance_miles,
            "resultsToTake": results_to_take,
        }
        if part_time_only:
            params["partTime"] = "true"
        resp = requests.get(REED_URL, params=params, auth=(api_key, ""), timeout=15)
        resp.raise_for_status()
        for item in resp.json().get("results", []):
            jobs.append(_normalise(
                source="reed",
                job_id=str(item.get("jobId")),
                title=item.get("jobTitle"),
                company=item.get("employerName"),
                location=item.get("locationName"),
                salary_min=item.get("minimumSalary"),
                salary_max=item.get("maximumSalary"),
                description=item.get("jobDescription"),
                url=item.get("jobUrl"),
                created=item.get("date"),  # dd/mm/yyyy
                query=query,
            ))
    return jobs


def fetch_adzuna_jobs(
    queries: list[str],
    location: str = "London",
    distance_miles: int = 15,
    results_to_take: int = 50,
    max_days_old: int = 14,
    part_time_only: bool = True,
) -> list[dict]:
    """Adzuna aggregates many UK boards (including company career pages)."""
    app_id = os.getenv("ADZUNA_APP_ID")
    app_key = os.getenv("ADZUNA_APP_KEY")
    if not app_id or not app_key:
        raise ValueError("Missing ADZUNA_APP_ID / ADZUNA_APP_KEY in environment variables.")

    jobs = []
    for query in queries:
        params = {
            "app_id": app_id,
            "app_key": app_key,
            "what": query,
            "where": location,
            "distance": round(distance_miles * 1.609),  # Adzuna uses km
            "results_per_page": min(results_to_take, 50),
            "max_days_old": max_days_old,
            "sort_by": "date",
            "content-type": "application/json",
        }
        if part_time_only:
            params["part_time"] = 1
        resp = requests.get(ADZUNA_URL, params=params, timeout=15)
        resp.raise_for_status()
        for item in resp.json().get("results", []):
            jobs.append(_normalise(
                source="adzuna",
                job_id=str(item.get("id")),
                title=item.get("title"),
                company=(item.get("company") or {}).get("display_name"),
                location=(item.get("location") or {}).get("display_name"),
                salary_min=item.get("salary_min"),
                salary_max=item.get("salary_max"),
                description=item.get("description"),
                url=item.get("redirect_url"),
                created=item.get("created"),  # ISO 8601
                query=query,
            ))
    return jobs


FETCHERS = {"reed": fetch_reed_jobs, "adzuna": fetch_adzuna_jobs}


def fetch_all(sources: list[str], queries: list[str], search: dict, part_time_only: bool) -> list[dict]:
    """Query every configured source; a source that fails or has no keys is skipped."""
    jobs = []
    for source in sources:
        fetcher = FETCHERS.get(source)
        if fetcher is None:
            print(f"[warn] Unknown source '{source}', skipped.")
            continue
        kwargs = {
            "queries": queries,
            "location": search.get("location", "London"),
            "distance_miles": search.get("distance_miles", 15),
            "results_to_take": search.get("results_to_take", 50),
            "part_time_only": part_time_only,
        }
        if source == "adzuna":
            kwargs["max_days_old"] = search.get("max_days_old", 14)
        try:
            found = fetcher(**kwargs)
            print(f"[{source}] {len(found)} raw results")
            jobs.extend(found)
        except (ValueError, requests.RequestException) as exc:
            print(f"[warn] {source} skipped: {exc}")
    return jobs


def _parse_date(value: str) -> datetime | None:
    for fmt in ("%d/%m/%Y", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
    return None


def drop_old(jobs: list[dict], max_days_old: int, now: datetime | None = None) -> list[dict]:
    """Keep jobs newer than max_days_old. Jobs with an unreadable date are kept."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=max_days_old)
    kept = []
    for job in jobs:
        created = _parse_date(job.get("created", ""))
        if created is None or created >= cutoff:
            kept.append(job)
    return kept


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def dedupe(jobs: list[dict]) -> list[dict]:
    """The same ad often appears on several boards: dedupe by id and by title + company."""
    seen = set()
    unique = []
    for job in jobs:
        keys = {job["id"], (_key(job["title"]), _key(job["company"]))}
        if keys & seen:
            continue
        seen |= keys
        unique.append(job)
    return unique
