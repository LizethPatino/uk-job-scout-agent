"""Mode 2: turn engineering job ads into a ranked list of companies to pitch directly.

A company advertising a full-time React role has the need and the budget for
front-end work. Most part-time developer roles are never advertised, so the
agent finds those companies and the candidate writes to them with a
part-time (PAYE) proposal.
"""

import re


def _has_word(text: str, word: str) -> bool:
    return re.search(r"\b" + re.escape(word.lower()) + r"\b", text) is not None


def is_agency(company: str, agency_keywords: list[str]) -> bool:
    name = (company or "").lower()
    if not name or name == "unknown":
        return True
    return any(_has_word(name, kw) for kw in agency_keywords)


def group_by_company(jobs: list[dict], agency_keywords: list[str]) -> list[dict]:
    """One entry per hiring company (agencies dropped), with its open roles."""
    companies: dict[str, dict] = {}
    for job in jobs:
        if is_agency(job["company"], agency_keywords):
            continue
        key = re.sub(r"[^a-z0-9]+", " ", job["company"].lower()).strip()
        entry = companies.setdefault(key, {"company": job["company"], "roles": []})
        entry["roles"].append({
            "title": job["title"],
            "location": job["location"],
            "salary_min": job["salary_min"],
            "salary_max": job["salary_max"],
            "url": job["redirect_url"],
            "description": job["description"],
        })
    return list(companies.values())


def sector_score(company: dict, sector_keywords: list[str]) -> tuple[int, list[str]]:
    """Zero-token pre-ranking: how many target-sector words appear in its ads."""
    text = " ".join(f"{r['title']} {r['description']}" for r in company["roles"]).lower()
    hits = [kw for kw in sector_keywords if _has_word(text, kw)]
    return len(hits), hits


def rank_companies(companies: list[dict], sector_keywords: list[str]) -> list[dict]:
    ranked = []
    for company in companies:
        score, hits = sector_score(company, sector_keywords)
        ranked.append({**company, "sector_hits": hits, "sector_score": score})
    # More sector matches first, then companies with more open roles.
    ranked.sort(key=lambda c: (c["sector_score"], len(c["roles"])), reverse=True)
    return ranked
