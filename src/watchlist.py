"""Watchlist: companies the candidate likes, checked through their public job-board APIs.

Many startups publish vacancies through Greenhouse, Lever or Ashby. All three
offer public, unauthenticated job-board APIs meant for exactly this use, so no
scraping is involved.
"""

import html
import re

import requests

TIMEOUT = 15


def _clean(text: str) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _greenhouse(slug: str) -> list[dict] | None:
    resp = requests.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", params={"content": "true"}, timeout=TIMEOUT)
    if resp.status_code != 200:
        return None
    return [
        {
            "title": j.get("title", ""),
            "location": (j.get("location") or {}).get("name", ""),
            "url": j.get("absolute_url", ""),
            "description": _clean(j.get("content", "")),
        }
        for j in resp.json().get("jobs", [])
    ]


def _lever(slug: str) -> list[dict] | None:
    resp = requests.get(f"https://api.lever.co/v0/postings/{slug}", params={"mode": "json"}, timeout=TIMEOUT)
    if resp.status_code != 200 or not isinstance(resp.json(), list):
        return None
    return [
        {
            "title": j.get("text", ""),
            "location": (j.get("categories") or {}).get("location", "") or "",
            "commitment": (j.get("categories") or {}).get("commitment", "") or "",
            "url": j.get("hostedUrl", ""),
            "description": _clean(j.get("descriptionPlain", "")),
        }
        for j in resp.json()
    ]


def _ashby(slug: str) -> list[dict] | None:
    resp = requests.get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", timeout=TIMEOUT)
    if resp.status_code != 200:
        return None
    return [
        {
            "title": j.get("title", ""),
            "location": j.get("location", "") or "",
            "commitment": j.get("employmentType", "") or "",
            "url": j.get("jobUrl", ""),
            "description": _clean(j.get("descriptionPlain", "")),
        }
        for j in resp.json().get("jobs", [])
    ]


BOARDS = {"greenhouse": _greenhouse, "lever": _lever, "ashby": _ashby}


def fetch_board(slug: str, ats: str) -> list[dict] | None:
    """Jobs on the company's board, or None if it could not be read.
    ats "none" means the company has its own careers site: nothing is fetched."""
    if ats == "none":
        return []
    try:
        return BOARDS[ats](slug)
    except (requests.RequestException, ValueError):
        return None


def relevant_roles(jobs: list[dict], role_keywords: list[str], location_keywords: list[str]) -> list[dict]:
    """Keep roles that match the target role and are in London, the UK or remote."""
    keep = []
    for job in jobs:
        title = job["title"].lower()
        where = f"{job.get('location', '')} {job.get('commitment', '')}".lower()
        if not any(re.search(r"\b" + re.escape(k.lower()) + r"\b", title) for k in role_keywords):
            continue
        if location_keywords and not any(k.lower() in where for k in location_keywords):
            continue
        text = f"{job['title']} {job.get('commitment', '')} {job['description']}".lower()
        keep.append({**job, "part_time_hint": "part-time" in text or "part time" in text})
    return keep


def scan_watchlist(entries: list[dict], role_keywords: list[str], location_keywords: list[str]) -> list[dict]:
    """One result per watched company, with or without open roles."""
    results = []
    for entry in entries:
        jobs = fetch_board(entry["slug"], entry["ats"])
        roles = relevant_roles(jobs or [], role_keywords, location_keywords)
        results.append({
            "company": entry["name"],
            "sector": entry.get("sector", ""),
            "roles": [
                {
                    "title": r["title"],
                    "location": r.get("location", ""),
                    "salary_min": None,
                    "salary_max": None,
                    "url": r["url"],
                    "description": r["description"],
                    "part_time_hint": r["part_time_hint"],
                }
                for r in roles
            ],
        })
        if entry["ats"] == "none":
            status = "own careers site: speculative only"
        elif jobs is None:
            status = f"{entry['ats']} board not found: check the slug"
        else:
            status = f"{len(jobs)} open, {len(roles)} relevant"
        print(f"[watchlist] {entry['name']}: {status}")
    return results
