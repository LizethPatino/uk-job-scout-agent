import json
import os
from google import genai
from google.genai import types


def evaluate_job_with_gemini(job: dict, candidate_profile: str) -> dict:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Missing GEMINI_API_KEY in environment variables.")

    client = genai.Client(api_key=api_key)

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
    1. UK Student Visa compliance: Is it a traditional PAYE employee contract with part-time or flexible shifts (no self-employment, freelance, B2B, or contractor roles)?
    2. Physical health safety: Is it strictly desk-based, remote, or a low-impact academic/cultural venue role with zero heavy lifting or prolonged standing?
    3. Role alignment: How well does it match her background or target roles?

    Respond ONLY with a valid JSON object matching this exact schema:
    {{
      "score": <integer from 1 to 10>,
      "visa_safe": <boolean>,
      "health_safe": <boolean>,
      "reason": "<concise 2-line explanation in English>",
      "cv_angle": "<recommended CV focus: Tech/UX, Bilingual Support, or Academic/Cultural, plus 1 key bullet to highlight>"
    }}
    """

    response = client.models.generate_content(
    model="gemini-3.5-flash-lite",
    contents=prompt,
    config=types.GenerateContentConfig(
        response_mime_type="application/json",
        temperature=0.1,
    ),
)
    return json.loads(response.text)