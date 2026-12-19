"""Human-readable Markdown digests, one per mode and day."""

from pathlib import Path


def _salary(lo, hi) -> str:
    if not lo and not hi:
        return "not stated"
    if lo and hi and lo != hi:
        return f"£{lo:,.0f} – £{hi:,.0f}"
    return f"£{(lo or hi):,.0f}"


def _pt(role: dict) -> str:
    """Flag roles whose ad mentions part-time: the best case for a student visa."""
    return " (mentions part-time)" if role.get("part_time_hint") else ""


def write_offers_report(shortlist: list[dict], path: Path, date_str: str) -> None:
    lines = [f"# Offers · {date_str}", "", f"{len(shortlist)} part-time roles passed the visa and fit checks.", ""]
    for job in shortlist:
        ev = job["ai_evaluation"]
        lines += [
            f"## {ev['score']}/10 · {job['title']} · {job['company']}",
            f"- Where: {job['location']} · Salary: {_salary(job['salary_min'], job['salary_max'])}",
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
        roles = "; ".join(f"[{r['title']}]({r['url']}){_pt(r)}" for r in c["roles"][:3]) or "none matching (speculative message)"
        tag = " · ★ watchlist" if c.get("watched") else ""
        lines += [
            f"## {ev['score']}/10 · {c['company']}{tag}",
            f"- Open roles: {roles}",
            f"- Sector: {c.get('sector') or ', '.join(c.get('sector_hits', [])) or 'not detected'}",
            f"- Why: {ev.get('why_fit', '')}",
        ]
        if ev.get("risks"):
            lines.append(f"- Risks: {ev['risks']}")
        lines += ["", "Draft message:", "", "> " + ev.get("outreach_message", "").replace("\n", "\n> "), ""]
    path.write_text("\n".join(lines), encoding="utf-8")


# ── Email (HTML) ──────────────────────────────────────────────────────────────

def _e(text) -> str:
    import html
    return html.escape(str(text or ""))


def build_email_html(offers: list[dict] | None, companies: list[dict] | None, date_str: str) -> str:
    parts = [
        "<div style='font-family:-apple-system,Segoe UI,Arial,sans-serif;max-width:680px;margin:auto;color:#222'>",
        f"<h1 style='font-size:22px'>Job Scout · {_e(date_str)}</h1>",
    ]
    if offers is not None:
        parts.append(f"<h2 style='font-size:18px;border-bottom:1px solid #ddd'>Offers to apply to ({len(offers)})</h2>")
        if not offers:
            parts.append("<p>No new part-time roles passed the checks today.</p>")
        for job in offers:
            ev = job["ai_evaluation"]
            parts.append(
                "<div style='margin:14px 0;padding:12px;border:1px solid #eee;border-radius:8px'>"
                f"<b>{ev['score']}/10 · {_e(job['title'])}</b> · {_e(job['company'])}<br>"
                f"<small>{_e(job['location'])} · Salary: {_e(_salary(job['salary_min'], job['salary_max']))}</small>"
                f"<p style='margin:8px 0'>{_e(ev.get('reason'))}</p>"
                f"<p style='margin:8px 0'><i>CV angle:</i> {_e(ev.get('cv_angle'))}</p>"
                f"<a href='{_e(job['redirect_url'])}'>Open the ad</a></div>"
            )
    if companies is not None:
        parts.append(f"<h2 style='font-size:18px;border-bottom:1px solid #ddd'>Companies to message ({len(companies)})</h2>")
        parts.append("<p><small>Each draft is a starting point. Check every fact before sending.</small></p>")
        if not companies:
            parts.append("<p>No company scored high enough this week.</p>")
        for c in companies:
            ev = c["ai_evaluation"]
            tag = " · ★ watchlist" if c.get("watched") else ""
            if c["roles"]:
                roles = ", ".join(f"<a href='{_e(r['url'])}'>{_e(r['title'])}</a>{_pt(r)}" for r in c["roles"][:3])
            else:
                roles = "No matching role open: speculative message"
            parts.append(
                "<div style='margin:14px 0;padding:12px;border:1px solid #eee;border-radius:8px'>"
                f"<b>{ev['score']}/10 · {_e(c['company'])}</b>{tag}<br>"
                f"<small>Roles: {roles}</small>"
                f"<p style='margin:8px 0'><i>Why:</i> {_e(ev.get('why_fit'))}</p>"
                + (f"<p style='margin:8px 0'><i>Risks:</i> {_e(ev.get('risks'))}</p>" if ev.get("risks") else "")
                + "<p style='margin:8px 0'><i>Draft message:</i></p>"
                f"<blockquote style='margin:0;padding:8px 12px;background:#f7f7f7;border-left:3px solid #999;white-space:pre-wrap'>{_e(ev.get('outreach_message'))}</blockquote>"
                "</div>"
            )
    parts.append("</div>")
    return "".join(parts)
