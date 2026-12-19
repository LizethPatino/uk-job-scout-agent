"""UK Job Scout: two modes.

  offers     part-time listings, filtered for visa compliance and scored for fit
  companies  companies hiring engineers right now, ranked, each with a draft pitch

Usage:
  python src/main.py --mode offers
  python src/main.py --mode companies
  python src/main.py --mode all
  python src/main.py --mode all --dry-run   # sample data, no API keys, no LLM calls
"""

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import yaml
from dotenv import load_dotenv

from companies import group_by_company, rank_companies
from evaluator import MODEL_DEFAULT, evaluate_company_with_gemini, evaluate_job_with_gemini
from fetcher import dedupe, drop_old, fetch_all
from hard_filters import filter_jobs
from report import write_companies_report, write_offers_report

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "sample_jobs.json"


def load_config() -> dict:
    with open(ROOT / "config.example.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_profile(dry_run: bool) -> str:
    private_path = ROOT / "profile.private.yaml"
    if private_path.exists():
        with open(private_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)["candidate_profile"]
    profile = os.getenv("CANDIDATE_PROFILE_YAML", "")
    if profile:
        # The secret may hold the whole YAML file or just the profile text.
        try:
            parsed = yaml.safe_load(profile)
            if isinstance(parsed, dict) and "candidate_profile" in parsed:
                return parsed["candidate_profile"]
        except yaml.YAMLError:
            pass
        return profile
    if dry_run:
        return "Dry-run profile: React, TypeScript, Node.js engineer on a UK Student Visa."
    raise ValueError("Missing profile.private.yaml and CANDIDATE_PROFILE_YAML.")


# ── Dry-run stubs (no network, no tokens) ─────────────────────────────────────

def _stub_job_verdict(job: dict, *_args, **_kwargs) -> dict:
    return {
        "score": 8, "visa_safe": True, "constraints_ok": True,
        "reason": "Dry run: fixed verdict.", "cv_angle": "Tech/UX",
    }


def _stub_company_verdict(company: dict, *_args, **_kwargs) -> dict:
    return {
        "score": 8, "why_fit": "Dry run: fixed verdict.", "risks": "",
        "outreach_message": f"(Dry run) Draft message for {company['company']}.",
    }


def _fixture_jobs(part_time_only: bool) -> list[dict]:
    with open(FIXTURE, "r", encoding="utf-8") as f:
        jobs = json.load(f)
    return [j for j in jobs if j.get("part_time", True) or not part_time_only]


# ── Modes ─────────────────────────────────────────────────────────────────────

def run_offers(config: dict, profile: str, dry_run: bool, out_dir: Path, date_str: str) -> list[dict]:
    search, offers, llm = config["search"], config["offers"], config.get("llm", {})
    raw = _fixture_jobs(True) if dry_run else fetch_all(search["sources"], offers["queries"], search, True)
    jobs = dedupe(drop_old(raw, search.get("max_days_old", 14)))
    print(f"[offers] {len(raw)} raw -> {len(jobs)} fresh and unique")

    jobs = filter_jobs(jobs, config["hard_filters"]["excluded_keywords"])
    print(f"[offers] {len(jobs)} after hard filters (0 tokens)")

    evaluate = _stub_job_verdict if dry_run else evaluate_job_with_gemini
    model = llm.get("model", MODEL_DEFAULT)
    shortlist = []
    for job in jobs[: llm.get("max_offer_evaluations", 25)]:
        try:
            verdict = evaluate(job, profile, model)
        except Exception as exc:  # one bad LLM answer should not kill the run
            print(f"[warn] evaluation failed for {job['id']}: {exc}")
            continue
        if verdict.get("visa_safe") and verdict.get("constraints_ok") and verdict.get("score", 0) >= offers.get("min_score", 7):
            shortlist.append({**job, "ai_evaluation": verdict})
    shortlist.sort(key=lambda x: x["ai_evaluation"]["score"], reverse=True)

    (out_dir / f"offers_{date_str}.json").write_text(json.dumps(shortlist, indent=2, ensure_ascii=False), encoding="utf-8")
    write_offers_report(shortlist, out_dir / f"offers_{date_str}.md", date_str)
    print(f"[offers] {len(shortlist)} approved -> output/offers_{date_str}.md")
    return shortlist


def run_companies(config: dict, profile: str, dry_run: bool, out_dir: Path, date_str: str) -> list[dict]:
    search, comp, llm = config["search"], config["companies"], config.get("llm", {})
    raw = _fixture_jobs(False) if dry_run else fetch_all(search["sources"], comp["queries"], search, False)
    jobs = dedupe(drop_old(raw, search.get("max_days_old", 14)))
    jobs = filter_jobs(jobs, config["hard_filters"]["excluded_keywords"])
    ranked = rank_companies(group_by_company(jobs, comp["agency_keywords"]), comp["sector_keywords"])
    print(f"[companies] {len(jobs)} engineering ads -> {len(ranked)} direct employers")

    evaluate = _stub_company_verdict if dry_run else evaluate_company_with_gemini
    model = llm.get("model", MODEL_DEFAULT)
    targets = []
    for company in ranked[: llm.get("max_company_evaluations", 15)]:
        try:
            verdict = evaluate(company, profile, model)
        except Exception as exc:
            print(f"[warn] evaluation failed for {company['company']}: {exc}")
            continue
        if verdict.get("score", 0) >= comp.get("min_score", 7):
            targets.append({**company, "ai_evaluation": verdict})
    targets.sort(key=lambda c: c["ai_evaluation"]["score"], reverse=True)

    (out_dir / f"companies_{date_str}.json").write_text(json.dumps(targets, indent=2, ensure_ascii=False), encoding="utf-8")
    write_companies_report(targets, out_dir / f"companies_{date_str}.md", date_str)
    print(f"[companies] {len(targets)} targets -> output/companies_{date_str}.md")
    return targets


def main() -> None:
    parser = argparse.ArgumentParser(description="UK Job Scout Agent")
    parser.add_argument("--mode", choices=["offers", "companies", "all"], default="offers")
    parser.add_argument("--dry-run", action="store_true", help="Use sample data; no API keys or LLM calls.")
    args = parser.parse_args()

    config = load_config()
    profile = load_profile(args.dry_run)
    out_dir = ROOT / "output"
    out_dir.mkdir(exist_ok=True)
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    if args.mode in ("offers", "all"):
        run_offers(config, profile, args.dry_run, out_dir, date_str)
    if args.mode in ("companies", "all"):
        run_companies(config, profile, args.dry_run, out_dir, date_str)


if __name__ == "__main__":
    main()
