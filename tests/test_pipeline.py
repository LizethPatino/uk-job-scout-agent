import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from companies import group_by_company, is_agency, rank_companies  # noqa: E402
from fetcher import dedupe, drop_old  # noqa: E402
from hard_filters import filter_jobs, passes_hard_filters  # noqa: E402

CONFIG = yaml.safe_load((ROOT / "config.example.yaml").read_text(encoding="utf-8"))
EXCLUDED = CONFIG["hard_filters"]["excluded_keywords"]
JOBS = json.loads((ROOT / "tests" / "fixtures" / "sample_jobs.json").read_text(encoding="utf-8"))


def test_hard_filters_drop_freelance_and_warehouse():
    titles = {j["title"] for j in filter_jobs(JOBS, EXCLUDED)}
    assert "Frontend Developer (Freelance)" not in titles
    assert "Warehouse Operative" not in titles


def test_continuous_delivery_is_not_excluded():
    ok, _ = passes_hard_filters({"title": "Frontend Engineer", "description": "We practise continuous delivery."}, EXCLUDED)
    assert ok


def test_temporary_contract_is_kept():
    ok, _ = passes_hard_filters({"title": "Support", "description": "Temporary contract, PAYE."}, EXCLUDED)
    assert ok


def test_dedupe_across_boards():
    unique = dedupe(JOBS)
    assert sum(1 for j in unique if j["title"] == "Part-time React Developer") == 1


def test_drop_old():
    now = datetime(2027, 1, 20, tzinfo=timezone.utc)
    jobs = [
        {"created": "01/01/2027"},             # Reed format, 19 days old
        {"created": "2027-01-15T10:00:00Z"},   # Adzuna format, 5 days old
        {"created": ""},                       # unknown date: kept
    ]
    assert len(drop_old(jobs, 14, now)) == 2


def test_agencies_are_dropped_from_companies():
    assert is_agency("Acme Recruitment", CONFIG["companies"]["agency_keywords"])
    assert not is_agency("Example Music App", CONFIG["companies"]["agency_keywords"])
    companies = group_by_company(filter_jobs(dedupe(JOBS), EXCLUDED), CONFIG["companies"]["agency_keywords"])
    assert "Acme Recruitment" not in {c["company"] for c in companies}


def test_sector_ranking_prefers_target_sectors():
    companies = group_by_company(filter_jobs(dedupe(JOBS), EXCLUDED), CONFIG["companies"]["agency_keywords"])
    ranked = rank_companies(companies, CONFIG["companies"]["sector_keywords"])
    assert ranked[0]["sector_score"] >= ranked[-1]["sector_score"]
    assert ranked[0]["sector_score"] > 0


def test_watchlist_relevant_roles():
    from watchlist import relevant_roles
    jobs = [
        {"title": "Senior Frontend Engineer", "location": "London, UK", "url": "u1", "description": "React"},
        {"title": "Account Executive", "location": "London", "url": "u2", "description": "Sales"},
        {"title": "Full Stack Engineer", "location": "New York", "url": "u3", "description": "Node"},
        {"title": "Product Engineer", "location": "Remote", "commitment": "Part-time", "url": "u4", "description": ""},
    ]
    roles = relevant_roles(jobs, ["frontend", "full stack", "product engineer"], ["london", "uk", "remote"])
    assert [r["url"] for r in roles] == ["u1", "u4"]
    assert roles[1]["part_time_hint"]


def test_merge_orders_watchlist_with_roles_first():
    from main import merge_with_watchlist
    ranked = [{"company": "From Ads", "roles": [{}]}, {"company": "Watched With Roles", "roles": [{}]}]
    watched = [
        {"company": "Watched No Roles", "roles": []},
        {"company": "Watched With Roles", "roles": [{"title": "x"}]},
    ]
    merged = [c["company"] for c in merge_with_watchlist(ranked, watched)]
    assert merged == ["Watched With Roles", "From Ads", "Watched No Roles"]


def test_email_html_escapes_content():
    from report import build_email_html
    offers = [{"title": "<script>", "company": "A&B", "location": "London", "salary_min": None, "salary_max": None,
               "redirect_url": "https://x", "ai_evaluation": {"score": 8, "reason": "r", "cv_angle": "c"}}]
    html_body = build_email_html(offers, [], "2027-01-01")
    assert "<script>" not in html_body and "A&amp;B" in html_body


def test_rss_parse_and_match():
    from rss import _matches, parse_feed
    xml_text = """<?xml version="1.0"?><rss><channel>
      <item><title>Research Assistant (Part-time)</title><link>https://example.com/1</link>
        <description>Queen Mary University of London, 0.5 FTE</description></item>
      <item><title>Professor of Chemistry</title><link>https://example.com/2</link>
        <description>University of Leeds</description></item>
    </channel></rss>"""
    items = parse_feed(xml_text, "feed")
    assert len(items) == 2
    kept = [j for j in items if _matches(j, ["part-time", "research assistant"], ["london"])]
    assert [j["redirect_url"] for j in kept] == ["https://example.com/1"]


def test_watchlist_none_is_not_fetched():
    from watchlist import fetch_board
    assert fetch_board("", "none") == (None, [])
    assert fetch_board("spotify", "none") == (None, [])
