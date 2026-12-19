# UK Job Scout Agent 🇬🇧🤖

An automated, zero-cost AI job scouting pipeline built with Python, the Reed UK API, the Greenhouse, Lever and Ashby job-board APIs, Gemini 3.5 Flash-Lite, and GitHub Actions. It runs in two modes: **offers** finds part-time listings, and **companies** finds employers hiring engineers right now and drafts a direct part-time pitch for each. Designed to filter part-time UK roles against strict legal (UK Student Visa PAYE compliance) and work-setting constraints before scoring candidate fit.

## Architecture

```text
Mode 1 · offers
[Reed]           ─▶ [Dedupe + freshness] ─▶ [Regex hard filters] ─▶ [Gemini rubric] ─▶ offers_DATE.md / .json
 (part-time only)    (0 tokens)               (0 tokens)              (visa, fit, score)

Mode 2 · companies
[Reed + watchlist boards] ─▶ [Dedupe + filters] ─▶ [Group by employer, drop agencies] ─▶ [Sector pre-rank] ─▶ [Gemini fit + draft pitch] ─▶ companies_DATE.md / .json
 (all engineering ads)                     (0 tokens)                          (0 tokens)
```

### Why two modes
Most part-time developer roles are never advertised. A company advertising a full-time React role already has the need and the budget, so it is a good target for a direct part-time proposal. The companies mode turns job ads into a ranked outreach list; the candidate reviews every draft and sends it herself.

### Key Engineering Decisions
* **Two-Stage Filtering (Cost & Token Optimization):** A deterministic regex gatekeeper (`src/hard_filters.py`) uses word-boundary matching (`\b`) to eliminate non-compliant or out-of-scope roles at **0 token cost** before invoking the LLM.
* **Structured AI Evaluation:** Uses `google-genai` with `response_mime_type="application/json"` and `temperature=0.1` (`src/evaluator.py`) to enforce deterministic schema outputs (`score`, `visa_safe`, `constraints_ok`, `reason`, and tailored `cv_angle`).
* **Visa-aware, not contract-blind:** permanent, temporary and fixed-term roles are all PAYE employment, so the agent no longer restricts searches to permanent roles. Self-employed, freelance and contractor roles are removed by the hard filters and double-checked by the LLM.
* **Watchlist via official job-board APIs:** `watchlist.yaml` lists companies to follow. Their vacancies are read from the public Greenhouse, Lever and Ashby job-board APIs (board set per company in the file); no scraping of sites whose terms forbid it.
* **Grounded drafts:** the outreach prompt may only use facts from the candidate profile, and every draft is reviewed by a human before it is sent.
* **Public/Private Separation:** Public configuration (`config.example.yaml`) lives in version control, while sensitive credentials and candidate constraints are injected via `.env` locally or encrypted **GitHub Secrets** in CI/CD. Results are emailed to the candidate and never uploaded as Actions artifacts, because artifacts and logs of a public repository are visible to others; the logs only print counts.

## Project Structure

```text
uk-job-scout-agent/
├── .github/workflows/
│   └── daily_scout.yml      # Morning triggers + UK-time gate with retries; manual trigger with mode choice
├── src/
│   ├── fetcher.py           # Reed client, dedupe, freshness filter
│   ├── hard_filters.py      # Deterministic regex exclusion filter
│   ├── companies.py         # Group ads by employer, drop agencies, sector pre-rank
│   ├── watchlist.py         # Greenhouse / Lever / Ashby job-board APIs
│   ├── report.py            # Markdown digests + HTML email
│   ├── notifier.py          # Email delivery (SMTP)
│   ├── evaluator.py         # Gemini rubrics: job fit and company fit + draft pitch
│   └── main.py              # Pipeline orchestrator
├── tests/                   # pytest suite + sample data for --dry-run
├── watchlist.yaml           # Companies to follow (edit freely)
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
   SMTP_USER=your_gmail_address
   SMTP_PASSWORD=your_gmail_app_password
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
   python src/main.py --mode offers      # part-time listings
   python src/main.py --mode companies   # employers to pitch, with draft messages
   python src/main.py --mode all --dry-run   # sample data, no keys, no LLM calls
   python -m pytest -q tests
   ```
   Results are saved to `output/` as a readable Markdown digest plus JSON.

## Automated Cloud Execution (GitHub Actions)

To run daily at £0 cost without a local machine:
1. Navigate to **Settings → Secrets and variables → Actions** in your repository.
2. Add repository secrets: `REED_API_KEY`, `GEMINI_API_KEY`, `CANDIDATE_PROFILE_YAML`, and for the email digest `SMTP_USER` (your Gmail address), `SMTP_PASSWORD` (a Gmail app password, not your normal password) and optionally `EMAIL_TO`.
3. Trigger manually via **Actions → Daily UK Job Scout → Run workflow**, or let it run on its own every morning (offers daily, companies on Mondays). The digest arrives by email.
4. **Schedule and retries:** GitHub runs cron in UTC and often starts scheduled runs late, so the workflow has hourly triggers from 05:17 to 12:17 UTC and a `gate` job that lets through only the first one past 07:00 London time (it follows the clocks changing). If that run fails, for example because Gemini is overloaded, the next trigger retries; after a successful run the rest of the day is skipped. Gemini calls also retry on 429/503 with backoff, and a run where more than half of the evaluations fail stops without emailing so that a later trigger can retry.