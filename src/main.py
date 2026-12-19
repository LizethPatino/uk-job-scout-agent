"""UK Job Scout: two modes.

  offers     part-time listings, filtered for visa compliance and scored for fit
  companies  companies hiring engineers right now, ranked, each with a draft pitch

Usage:
  python src/main.py --mode offers
  python src/main.py --mode companies
  python src/main.py --mode all
  python src/main.py --mode all --dry-run   # sample data, no API keys, no LLM calls, no email
  python src/main.py --mode all --no-email  # real run, digest only in output/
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
from fetcher import dedupe, drop_old, fetch_reed_jobs
from hard_filters import filter_jobs
from notifier import send_email
from report import build_email_html, write_companies_report, write_offers_report
from watchlist import scan_watchlist

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "sample_jobs.json"
WATCHLIST_FIXTURE = ROOT / "tests" / "fixtures" / "sample_watchlist.json"


def load_config() -> dict:
    with open(ROOT / "config.example.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_watchlist() -> dict:
    """watchlist.private.yaml (git-ignored) wins over the public watchlist.yaml."""
    for name in ("watchlist.private.yaml", "watchlist.yaml"):
        path = ROOT / name
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
    return {}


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


class TooManyFailures(RuntimeError):
    """Raised so the scheduled workflow marks the run as failed and retries later."""


def check_failures(mode: str, failures: int, attempted: int) -> None:
    # A digest built from less than half of the evaluations is not worth sending.
    if attempted and failures * 2 > attempted:
        raise TooManyFailures(f"[{mode}] {failures} of {attempted} evaluations failed; no email sent, the next scheduled run will retry.")


# ── Modes ─────────────────────────────────────────────────────────────────────

def run_offers(config: dict, profile: str, dry_run: bool, out_dir: Path, date_str: str) -> list[dict]:
    search, offers, llm = config["search"], config["offers"], config.get("llm", {})
    raw = _fixture_jobs(True) if dry_run else fetch_reed_jobs(offers["queries"], search, part_time_only=True)
    jobs = dedupe(drop_old(raw, search.get("max_days_old", 14)))
    print(f"[offers] {len(raw)} raw -> {len(jobs)} fresh and unique")

    jobs = filter_jobs(jobs, config["hard_filters"]["excluded_keywords"])
    print(f"[offers] {len(jobs)} after hard filters (0 tokens)")

    evaluate = _stub_job_verdict if dry_run else evaluate_job_with_gemini
    model = llm.get("model", MODEL_DEFAULT)
    shortlist = []
    batch = jobs[: llm.get("max_offer_evaluations", 25)]
    failures = 0
    for job in batch:
        try:
            verdict = evaluate(job, profile, model)
        except Exception as exc:  # one bad LLM answer should not kill the run
            print(f"[warn] evaluation failed for {job['id']}: {exc}")
            failures += 1
            continue
        if verdict.get("visa_safe") and verdict.get("constraints_ok") and verdict.get("score", 0) >= offers.get("min_score", 7):
            shortlist.append({**job, "ai_evaluation": verdict})
    shortlist.sort(key=lambda x: x["ai_evaluation"]["score"], reverse=True)
    check_failures("offers", failures, len(batch))

    (out_dir / f"offers_{date_str}.json").write_text(json.dumps(shortlist, indent=2, ensure_ascii=False), encoding="utf-8")
    write_offers_report(shortlist, out_dir / f"offers_{date_str}.md", date_str)
    print(f"[offers] {len(shortlist)} approved -> output/offers_{date_str}.md")
    return shortlist


def run_companies(config: dict, profile: str, dry_run: bool, out_dir: Path, date_str: str) -> list[dict]:
    search, comp, llm = config["search"], config["companies"], config.get("llm", {})
    raw = _fixture_jobs(False) if dry_run else fetch_reed_jobs(comp["queries"], search, part_time_only=False)
    jobs = dedupe(drop_old(raw, search.get("max_days_old", 14)))
    jobs = filter_jobs(jobs, config["hard_filters"]["excluded_keywords"])
    ranked = rank_companies(group_by_company(jobs, comp["agency_keywords"]), comp["sector_keywords"])
    print(f"[companies] {len(jobs)} engineering ads -> {len(ranked)} direct employers")

    watch = load_watchlist()
    if dry_run:
        watched = json.loads(WATCHLIST_FIXTURE.read_text(encoding="utf-8"))
    else:
        settings = watch.get("settings", {})
        watched = scan_watchlist(watch.get("companies", []), settings.get("role_keywords", []), settings.get("location_keywords", []))
    ranked = merge_with_watchlist(ranked, watched)

    evaluate = _stub_company_verdict if dry_run else evaluate_company_with_gemini
    model = llm.get("model", MODEL_DEFAULT)
    targets = []
    batch = ranked[: llm.get("max_company_evaluations", 25)]
    failures = 0
    for company in batch:
        try:
            verdict = evaluate(company, profile, model)
        except Exception as exc:
            print(f"[warn] evaluation failed for {company['company']}: {exc}")
            failures += 1
            continue
        if verdict.get("score", 0) >= comp.get("min_score", 7):
            targets.append({**company, "ai_evaluation": verdict})
    targets.sort(key=lambda c: c["ai_evaluation"]["score"], reverse=True)
    check_failures("companies", failures, len(batch))

    (out_dir / f"companies_{date_str}.json").write_text(json.dumps(targets, indent=2, ensure_ascii=False), encoding="utf-8")
    write_companies_report(targets, out_dir / f"companies_{date_str}.md", date_str)
    print(f"[companies] {len(targets)} targets -> output/companies_{date_str}.md")
    return targets


def merge_with_watchlist(ranked: list[dict], watched: list[dict]) -> list[dict]:
    """Order for evaluation: watched companies with a matching role, then companies
    found through job ads, then watched companies with no matching role (speculative)."""
    watched_names = {w["company"].lower() for w in watched}
    from_ads = [c for c in ranked if c["company"].lower() not in watched_names]
    with_roles = [{**w, "watched": True} for w in watched if w["roles"]]
    without_roles = [{**w, "watched": True} for w in watched if not w["roles"]]
    return with_roles + from_ads + without_roles


def main() -> None:
    parser = argparse.ArgumentParser(description="UK Job Scout Agent")
    parser.add_argument("--mode", choices=["offers", "companies", "all"], default="offers")
    parser.add_argument("--dry-run", action="store_true", help="Use sample data; no API keys or LLM calls.")
    parser.add_argument("--no-email", action="store_true", help="Write the digest to output/ without emailing it.")
    args = parser.parse_args()

    config = load_config()
    profile = load_profile(args.dry_run)
    out_dir = ROOT / "output"
    out_dir.mkdir(exist_ok=True)
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    offers = companies = None
    if args.mode in ("offers", "all"):
        offers = run_offers(config, profile, args.dry_run, out_dir, date_str)
    if args.mode in ("companies", "all"):
        companies = run_companies(config, profile, args.dry_run, out_dir, date_str)

    html_body = build_email_html(offers, companies, date_str)
    (out_dir / f"digest_{date_str}.html").write_text(html_body, encoding="utf-8")
    counts = []
    if offers is not None:
        counts.append(f"{len(offers)} offers")
    if companies is not None:
        counts.append(f"{len(companies)} companies")
    subject = f"Job Scout · {date_str} · " + ", ".join(counts)
    if args.dry_run or args.no_email:
        print(f"[email] not sent ({'dry run' if args.dry_run else '--no-email'}); preview: output/digest_{date_str}.html")
    else:
        text_body = "\n\n".join(
            f.read_text(encoding="utf-8")
            for f in (out_dir / f"offers_{date_str}.md", out_dir / f"companies_{date_str}.md")
            if f.exists()
        )
        send_email(subject, html_body, text_body)


if __name__ == "__main__":
    main()
