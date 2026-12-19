"""Reed UK client, plus freshness and dedupe helpers."""

import os
from datetime import datetime, timedelta, timezone

import requests

REED_URL = "https://www.reed.co.uk/api/1.0/search"


def fetch_reed_jobs(queries: list[str], search: dict, part_time_only: bool) -> list[dict]:
    """No contract-type filter: permanent, temporary and fixed-term roles are all
    PAYE employment. Contractor roles are removed later by the hard filters."""
    api_key = os.getenv("REED_API_KEY")
    if not api_key:
        raise ValueError("Missing REED_API_KEY in environment variables.")

    jobs = []
    for query in queries:
        params = {
            "keywords": query,
            "locationName": search.get("location", "London"),
            "distanceFromLocation": search.get("distance_miles", 15),
            "resultsToTake": search.get("results_to_take", 50),
        }
        if part_time_only:
            params["partTime"] = "true"
        resp = requests.get(REED_URL, params=params, auth=(api_key, ""), timeout=15)
        resp.raise_for_status()
        for item in resp.json().get("results", []):
            jobs.append({
                "id": str(item.get("jobId")),
                "title": item.get("jobTitle") or "",
                "company": item.get("employerName") or "Unknown",
                "location": item.get("locationName") or "",
                "salary_min": item.get("minimumSalary"),
                "salary_max": item.get("maximumSalary"),
                "description": item.get("jobDescription") or "",
                "redirect_url": item.get("jobUrl") or "",
                "created": item.get("date") or "",  # dd/mm/yyyy
            })
    print(f"[reed] {len(jobs)} raw results")
    return jobs


def drop_old(jobs: list[dict], max_days_old: int, now: datetime | None = None) -> list[dict]:
    """Keep jobs newer than max_days_old. Jobs with an unreadable date are kept."""
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=max_days_old)
    kept = []
    for job in jobs:
        try:
            created = datetime.strptime(job.get("created", ""), "%d/%m/%Y").replace(tzinfo=timezone.utc)
        except ValueError:
            created = None
        if created is None or created >= cutoff:
            kept.append(job)
    return kept


def dedupe(jobs: list[dict]) -> list[dict]:
    """The same ad comes back from several queries: keep the first copy."""
    seen = set()
    unique = []
    for job in jobs:
        if job["id"] not in seen:
            seen.add(job["id"])
            unique.append(job)
    return unique
