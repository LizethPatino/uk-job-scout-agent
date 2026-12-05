import re


def passes_hard_filters(job: dict, excluded_keywords: list[str]) -> tuple[bool, str]:
    text_blob = f"{job.get('title', '')} {job.get('description', '')}".lower()

    for kw in excluded_keywords:
        pattern = r"\b" + re.escape(kw.lower()) + r"\b"
        if re.search(pattern, text_blob):
            return False, f"Excluded by key word: {kw}"

    return True, "OK"


def filter_jobs(jobs: list[dict], excluded_keywords: list[str]) -> list[dict]:
    valid = []
    for job in jobs:
        ok, _ = passes_hard_filters(job, excluded_keywords)
        if ok:
            valid.append(job)
    return valid