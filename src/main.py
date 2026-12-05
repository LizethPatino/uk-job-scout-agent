import json
import os
from datetime import datetime, timezone
from pathlib import Path
import yaml
from dotenv import load_dotenv

from fetcher import fetch_reed_jobs
from hard_filters import filter_jobs
from evaluator import evaluate_job_with_gemini

load_dotenv()


def load_config() -> tuple[dict, str]:
    with open("config.example.yaml", "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    private_path = Path("profile.private.yaml")
    if private_path.exists():
        with open(private_path, "r", encoding="utf-8") as f:
            private_data = yaml.safe_load(f)
            profile = private_data["candidate_profile"]
    else:
        profile = os.getenv("CANDIDATE_PROFILE_YAML", "")
        if not profile:
            raise ValueError("Missing profile.private.yaml and CANDIDATE_PROFILE_YAML.")

    return config, profile


def run() -> None:
    config, profile = load_config()

    raw_jobs = fetch_reed_jobs(
        queries=config["search"]["queries"],
        location=config["search"]["location"],
        distance_miles=config["search"]["distance_miles"],
        results_to_take=config["search"]["results_to_take"],
    )
    print(f"Raw jobs fetched: {len(raw_jobs)}")

    filtered = filter_jobs(raw_jobs, config["hard_filters"]["excluded_keywords"])
    print(f"Jobs after hard filters (0 tokens): {len(filtered)}")

    # Safety cap: evaluate up to 10 jobs per run to protect free-tier quota
    shortlist = []
    for job in filtered[:10]:
        verdict = evaluate_job_with_gemini(job, profile)
        if verdict.get("visa_safe") and verdict.get("constraints_ok") and verdict.get("score", 0) >= 7:
            shortlist.append({**job, "ai_evaluation": verdict})

    shortlist.sort(key=lambda x: x["ai_evaluation"]["score"], reverse=True)

    Path("output").mkdir(exist_ok=True)
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out_file = f"output/matches_{date_str}.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(shortlist, f, indent=2, ensure_ascii=False)

    print(f"Approved matches (>=7/10): {len(shortlist)} -> Saved to {out_file}")


if __name__ == "__main__":
    run()