# Proofr Outreach

Proofr Outreach is a local prototype for exploring Indian startup opportunities and preparing personalized founder outreach. Create an account, add your background, review startup matches, edit email drafts, and track outreach.

> **Email safety:** the app can send only a test email to the signed-in account's own login email. It does not send emails to founders. Founder email addresses are blank in the sample data.

## What the app does

1. **Create an account and profile.** Register and enter your education, previous companies, skills, interests, and target role.
2. **Extract resume details (optional).** Upload a text-based PDF resume. Local Ollama is the default extractor; the app asks you to review and correct extracted details before saving. If Ollama is unavailable, basic rule-based extraction is used. Groq is optional and only receives resume text if you configure it and explicitly consent in the upload flow.
3. **Explore matches.** The app ranks a sample of 40 Indian startups/founders using explainable overlap in profile facts, including technical tags such as Python, Java, AI, and ML.
4. **Review profiles and drafts.** View the available founder/company details and edit or regenerate a personalized draft. Technical tags are relevance hints, not verified company technology stacks or job requirements.
5. **Test and track outreach.** If SMTP is configured, send a test message to your own account email. The dashboard tracks drafts, test sends, and statuses you record manually; it does not send to startup contacts.

This is a local prototype, not a hosted or production-ready service. The dataset is for demonstrating the workflow and is not contact-ready: most founder details need further source verification, and no founder email discovery or verification is implemented. See [METHODOLOGY.md](METHODOLOGY.md) for the sourcing approach, estimates, and limitations.

## Requirements

- Python 3
- Windows PowerShell, macOS, or Linux terminal
- Ollama only if you want local LLM resume extraction
- SMTP credentials only if you want to send yourself a test email
- Groq API key only if you choose Groq extraction (optional)

No API key is needed to run the core app, match profiles, or draft emails.

## Run locally

Run these commands from the project directory.

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Copy the generated secret into `.env` as the value for `SESSION_SECRET`. You can leave the other settings unchanged if you are not using SMTP, Groq, or Ollama overrides. Then start the app:

```powershell
uvicorn app.main:app --reload
```

### macOS or Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Copy the generated secret into `.env` as the value for `SESSION_SECRET`, then start the app:

```bash
uvicorn app.main:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) and register a local account. The application creates or updates `outreach.db` and loads the startup CSV automatically when it starts.

## Resume extraction

For local extraction, install and start Ollama, then download the default model:

```powershell
ollama pull llama3.2:latest
```

The app connects to `http://127.0.0.1:11434` by default. Configure `OLLAMA_URL` or `OLLAMA_MODEL` in your local `.env` to use a different local endpoint or model. If the model is unavailable or extraction fails, the app falls back to basic extraction and lets you review the fields.

Groq is optional. Add `GROQ_API_KEY` and, if needed, `GROQ_MODEL` to your local `.env`; choose Groq in the upload form and provide consent before resume text is sent to the service. Never add real API keys to `.env.example` or commit them.

## Test email setup

Sending is optional and requires SMTP settings in `.env`:

- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, and `SMTP_PASS`
- `TEST_RECIPIENT`, set to the same email address used to sign in to the app

For Gmail, use an app password where required by Google; do not use or commit your account password. The app checks that the test recipient matches the signed-in account's login email. A `test_sent` status means the message went to your own test inbox, not to a founder. Do not configure this prototype to contact real founders.

## Data and matching

`data/startups.csv` contains 40 startup/founder sample rows and is the source used to seed the local database. The `tech_skills` values (for example Python, Java, AI, and ML) are sample relevance tags. They do not confirm a company's actual stack, current hiring needs, or a founder's personal skills. Founder email fields are intentionally blank and unverified. Read [METHODOLOGY.md](METHODOLOGY.md) before treating the sample data or email-cost estimates as researched facts.

Matching and email drafting use deterministic rules and templates; they do not call an LLM. Ollama/Groq are only used for optional resume extraction.

## Run tests

```powershell
python -m unittest discover -s tests -v
```

Run this with the project's virtual environment activated.

## Project structure

```text
app/
  auth.py             Password hashing and account authentication helpers
  emailer.py          Draft generation and test-only email delivery
  main.py             FastAPI routes and application startup
  matcher.py          Explainable profile-to-founder matching
  models.py           SQLite schema, migrations, and connection helper
  normalize.py        Skill and profile term normalization
  parser.py           PDF text extraction and basic profile parsing
  resume_llm.py       Optional Ollama/Groq structured extraction
  templates/          Jinja2 pages
data/
  startups.csv        Sample startup/founder dataset
tests/                Focused automated tests
seed.py               Loads or updates startup records from the CSV
METHODOLOGY.md        Local methodology draft for the assignment
```

## Local configuration and files

- `.env` contains local secrets and configuration. It is ignored by Git; keep it on your machine.
- `.env.example` contains placeholders and is safe to commit.
- `outreach.db` contains local accounts, profiles, drafts, and statuses. It is ignored by Git and should not be shared.
- `.venv/`, Python bytecode, and test/tool caches are generated locally and ignored.

The local database is not a shared or production database. Back it up yourself if you need to preserve local test data.

## Current limitations

- No hosted deployment is configured.
- The 40-row startup list is a small demo sample; most founder claims need independent sources and date-checked review.
- Founder emails are not discovered or verified.
- Matching weights are hand-set and have not been evaluated against user feedback.
- Resume extraction can be incorrect; review the extracted profile before saving.
- Local authentication is for a prototype and does not include email verification, password reset, or production hardening.
- External outreach statuses are recorded manually; the app does not contact founders.
- Some browser styles/scripts load from public CDNs and require an internet connection.

## Assignment submission notes

- [METHODOLOGY.md](METHODOLOGY.md) is a local draft, not a Google Doc or shareable link.
- No hosted app is configured.
- Create and push the Git repository yourself; this project does not automate submission.
