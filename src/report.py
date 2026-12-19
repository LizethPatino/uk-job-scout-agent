"""Human-readable Markdown digests, one per mode and day."""

from pathlib import Path


def _salary(lo, hi) -> str:
    if not lo and not hi:
        return "not stated"
    if lo and hi and lo != hi:
        return f"£{lo:,.0f} – £{hi:,.0f}"
    return f"£{(lo or hi):,.0f}"


def write_offers_report(shortlist: list[dict], path: Path, date_str: str) -> None:
    lines = [f"# Offers · {date_str}", "", f"{len(shortlist)} part-time roles passed the visa and fit checks.", ""]
    for job in shortlist:
        ev = job["ai_evaluation"]
        lines += [
            f"## {ev['score']}/10 · {job['title']} · {job['company']}",
            f"- Where: {job['location']} · Salary: {_salary(job['salary_min'], job['salary_max'])} · Source: {job['source']}",
            f"- Why: {ev.get('reason', '')}",
            f"- CV angle: {ev.get('cv_angle', '')}",
            f"- Apply: {job['redirect_url']}",
            "",
        ]
    path.write_text("\n".join(lines), encoding="utf-8")


def write_companies_report(targets: list[dict], path: Path, date_str: str) -> None:
    lines = [
        f"# Companies to pitch · {date_str}",
        "",
        f"{len(targets)} companies are hiring engineers and look worth a direct part-time pitch.",
        "Check every draft before sending: it is a starting point, not a final message.",
        "",
    ]
    for c in targets:
        ev = c["ai_evaluation"]
        roles = "; ".join(f"[{r['title']}]({r['url']})" for r in c["roles"][:3])
        lines += [
            f"## {ev['score']}/10 · {c['company']}",
            f"- Open roles: {roles}",
            f"- Sector signals: {', '.join(c.get('sector_hits', [])) or 'none'}",
            f"- Why: {ev.get('why_fit', '')}",
        ]
        if ev.get("risks"):
            lines.append(f"- Risks: {ev['risks']}")
        lines += ["", "Draft message:", "", "> " + ev.get("outreach_message", "").replace("\n", "\n> "), ""]
    path.write_text("\n".join(lines), encoding="utf-8")
