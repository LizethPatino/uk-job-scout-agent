import json
import os
import time

MODEL_DEFAULT = "gemini-3.5-flash-lite"
# Waits between attempts when Gemini is overloaded (503) or rate-limited (429).
RETRY_WAITS_SECONDS = (10, 30, 90)


def _ask_gemini(prompt: str, model: str) -> dict:
    # Imported here so the dry run and the tests work without the SDK installed.
    from google import genai
    from google.genai import errors, types

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Missing GEMINI_API_KEY in environment variables.")

    client = genai.Client(api_key=api_key)
    config = types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1)
    for wait in (*RETRY_WAITS_SECONDS, None):
        try:
            response = client.models.generate_content(model=model, contents=prompt, config=config)
            return json.loads(response.text)
        except errors.APIError as exc:
            if wait is None or exc.code not in (429, 503):
                raise
            print(f"[gemini] {exc.code}, retrying in {wait}s")
            time.sleep(wait)


def evaluate_job_with_gemini(job: dict, candidate_profile: str, model: str = MODEL_DEFAULT) -> dict:
    prompt = f"""
    Evaluate this UK job listing for the following candidate:

    CANDIDATE PROFILE & CONSTRAINTS:
    {candidate_profile}

    JOB LISTING:
    - Title: {job['title']}
    - Company: {job['company']}
    - Location: {job['location']}
    - Salary: {job['salary_min']} - {job['salary_max']}
    - Description: {job['description']}

    Strictly evaluate:
    1. UK Student Visa compliance: Is it an employee contract paid through PAYE (permanent, temporary or fixed-term are all fine), part-time or with flexible hours that can stay within 20 hours a week in term time? Self-employment, freelance, B2B or contractor engagements are NOT compliant.
    2. Work-setting fit: Is it desk-based, remote, or an academic/cultural venue role, with no manual handling or long on-your-feet shifts? Roles working with children are NOT a fit.
    3. Role alignment: How well does it match her background or target roles?

    Respond ONLY with a valid JSON object matching this exact schema:
    {{
      "score": <integer from 1 to 10>,
      "visa_safe": <boolean>,
      "constraints_ok": <boolean>,
      "reason": "<concise 2-line explanation in English>",
      "cv_angle": "<recommended CV focus: Tech/UX, Bilingual Support, or Academic/Cultural, plus 1 key bullet to highlight>"
    }}
    """
    return _ask_gemini(prompt, model)


def evaluate_company_with_gemini(company: dict, candidate_profile: str, model: str = MODEL_DEFAULT) -> dict:
    roles = "\n".join(
        f"    - {r['title']} ({r['location']}): {r['description'][:600]}"
        for r in company["roles"][:3]
    ) or "    (No matching open roles right now: this would be a speculative message.)"
    sector = f"\n    SECTOR: {company['sector']}" if company.get("sector") else ""
    prompt = f"""
    You help an experienced software engineer find a part-time employee role in London.
    The company below is either advertising engineering roles (often full-time) or is on her
    watchlist of companies she admires. Decide whether it is worth pitching a part-time
    arrangement to them, and draft the first message.

    CANDIDATE PROFILE & CONSTRAINTS:
    {candidate_profile}

    COMPANY: {company['company']}{sector}
    OPEN ROLES:
{roles}

    Rules:
    - Score fit from 1 to 10: overlap between her real experience and their stack and domain,
      and how plausible a part-time (16-20 h/week) employee arrangement is for a company like this.
      With no open roles, score on domain fit and plausibility only; the message then asks whether
      they would consider part-time help with front-end or product work.
      Large corporates with rigid hiring, and roles that clearly need on-call or full-time presence, score low.
    - The message must only use facts that appear in the candidate profile. Never invent numbers,
      employers, projects or skills. If the profile has no fact for something, leave it out.
    - The message: plain British English, no buzzwords, under 120 words, addressed to the hiring
      manager or founder. Mention one concrete reason she fits THIS company, the offer
      (16-20 h/week in term time, full-time in university vacations, PAYE employee contract),
      and a short ask for a 15-minute call. No subject line, no signature.

    Respond ONLY with a valid JSON object matching this exact schema:
    {{
      "score": <integer from 1 to 10>,
      "why_fit": "<one sentence in English>",
      "risks": "<one sentence in English, or empty string>",
      "outreach_message": "<the draft message>"
    }}
    """
    return _ask_gemini(prompt, model)
