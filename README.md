# UK Job Scout Agent 🇬🇧🤖

An automated, zero-cost AI job scouting pipeline built with Python, the Reed UK API, Gemini 3.5 Flash-Lite, and GitHub Actions. Designed to filter part-time UK roles against strict legal (UK Student Visa PAYE compliance) and ergonomic constraints before scoring candidate fit.

## Architecture

```text
[Reed UK API] ──▶ [Deterministic Hard Filters] ──▶ [Gemini 3.5 Flash-Lite] ──▶ [Private Artifact JSON]
 (PAYE & PT)        (0-token Regex Gatekeeper)        (Structured JSON Rubric)      (GitHub Actions Daily)
```

### Key Engineering Decisions
* **Two-Stage Filtering (Cost & Token Optimization):** A deterministic regex gatekeeper (`src/hard_filters.py`) uses word-boundary matching (`\b`) to eliminate non-compliant or physically demanding roles at **0 token cost** before invoking the LLM.
* **Structured AI Evaluation:** Uses `google-genai` with `response_mime_type="application/json"` and `temperature=0.1` (`src/evaluator.py`) to enforce deterministic schema outputs (`score`, `visa_safe`, `health_safe`, `reason`, and tailored `cv_angle`).
* **Public/Private Separation:** Public configuration (`config.example.yaml`) lives in version control, while sensitive credentials and candidate constraints are injected via `.env` locally or encrypted **GitHub Secrets** in CI/CD. Daily outputs are stored as private GitHub Actions Artifacts rather than committed to the public tree.

## Project Structure

```text
uk-job-scout-agent/
├── .github/workflows/
│   └── daily_scout.yml      # Scheduled daily cron job (08:00 UTC) + manual trigger
├── src/
│   ├── fetcher.py           # Reed UK API client with O(1) set deduplication
│   ├── hard_filters.py      # Deterministic regex exclusion filter
│   ├── evaluator.py         # Gemini structured rubric evaluator
│   └── main.py              # Pipeline orchestrator
├── config.example.yaml      # Public search parameters & exclusion keywords
├── requirements.txt         # Minimal dependencies (requests, google-genai, pyyaml, python-dotenv)
└── .gitignore               # Protects .env, private YAML profiles, virtualenvs, and outputs
```

## Local Setup

1. **Clone and create a virtual environment:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure environment variables and private profile:**
   Create a `.env` file in the root directory:
   ```env
   REED_API_KEY=your_reed_api_key
   GEMINI_API_KEY=your_gemini_api_key
   ```
   Create a `profile.private.yaml` file with your candidate constraints and background:
   ```yaml
   candidate_profile: |
     - Status: UK Student Visa holder (max 20h/week term time, PAYE only).
     - Constraints: Desk-based or low-impact cultural/academic roles only.
     - Skills: React, TypeScript, Node.js, Python, UX/Design Engineering.
   ```

3. **Run the pipeline:**
   ```bash
   python src/main.py
   ```
   Approved matches (`score >= 7/10`) are saved locally to `output/matches_YYYY-MM-DD.json`.

## Automated Cloud Execution (GitHub Actions)

To run daily at £0 cost without a local machine:
1. Navigate to **Settings → Secrets and variables → Actions** in your repository.
2. Add three repository secrets: `REED_API_KEY`, `GEMINI_API_KEY`, and `CANDIDATE_PROFILE_YAML`.
3. Trigger manually via **Actions → Daily UK Job Scout → Run workflow**, or let it run automatically every day at `08:00 UTC`. Download results from the run's **Artifacts** section (`uk-job-matches`).