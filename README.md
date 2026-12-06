# Proofr Outreach

A local prototype for matching a candidate profile with Indian startup founders, drafting fact-grounded outreach, and tracking outreach status.

## What works

- Add a profile manually or extract candidate facts from a text-based PDF CV with local Ollama.
- Register and log in with a separate account and password-protected profile.
- Rank the seeded founders using deterministic, explainable rules.
- Review, edit, save, and regenerate email drafts.
- Send a test message only to the signed-in account's login email; `TEST_RECIPIENT` must match it.
- Track draft, test-send, and manually recorded external outreach statuses.

Matching is rule-based. CV extraction uses local Ollama by default, with a rule-based fallback; optional Groq extraction requires an API key and explicit consent in the upload form. The seed contains 40 startup/founder rows. Founder emails are intentionally blank and no email-finding or verification is implemented. Source links point to official company websites; they do not independently verify every founder fact. Treat the data as a research sample, not a contact-ready list.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000` and create an account. Configure SMTP only if you want to send a test message to that account's login email; set `TEST_RECIPIENT` to the same address. Never commit `.env`.
Create an account on first use. Set `SESSION_SECRET` in `.env` to a long random value (for example, generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`). Set `COOKIE_SECURE=true` when serving the app over HTTPS.

## Resume extraction

Install/start Ollama locally and ensure the default model is present:

```powershell
ollama pull llama3.2:latest
```

The app calls Ollama at `http://127.0.0.1:11434` by default with the smaller `llama3.2:latest`, a 2,048-token context window, and a 256-token output cap. It keeps the model warm for 10 minutes to speed up repeat uploads. Override `OLLAMA_MODEL` in your local `.env` if you prefer another model. If Ollama is unavailable or extraction fails, the upload flow tells you and falls back to basic rules. Review and correct the prefilled form, then save it.

Groq is optional. Set `GROQ_API_KEY` and, if needed, `GROQ_MODEL` in your local `.env`, select Groq in the upload form, and check the consent box. The resume text is sent to Groq only after that explicit consent. Never put API keys in the repository.

Run the focused tests with:

```powershell
python -m unittest discover -s tests -v
```

## Data and sourcing

`data/startups.csv` is the seed dataset loaded by `seed.py` and contains 40 startup/founder rows. It includes official company websites but not separate citations for every founder biography. Founder email addresses are blank; do not guess them or treat this as contact-ready data. See [METHODOLOGY.md](METHODOLOGY.md) for sourcing and verification limitations.

## Structure

- `app/main.py` — FastAPI routes and workflow
- `app/models.py` — SQLite schema
- `app/parser.py` — PDF text extraction and deterministic profile parsing fallback
- `app/resume_llm.py` — structured Ollama/Groq resume extraction
- `app/matcher.py` — explainable rule-based ranking
- `app/emailer.py` — draft generation and test-only sending
- `app/templates/` — Jinja2 screens
- `seed.py` / `data/startups.csv` — sample database seed
- `tests/` — focused matcher, email safety, and resume extraction tests

## Safety

The in-app send route requires `TEST_RECIPIENT` to exactly match the signed-in account's login email, and the sender helper independently checks the configured test recipient. `test_sent` means a test email went to the account owner, not that the founder was contacted. The app does not send to startup contacts.
