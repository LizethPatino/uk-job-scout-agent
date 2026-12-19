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
