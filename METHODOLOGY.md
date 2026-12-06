# Methodology draft

This file is a draft to transfer into the requested Google Doc. It is not itself a Google Doc or a shareable Google Docs link.

## Approach

I interpreted the brief as a workflow that turns a candidate's background into a short list of relevant startup founders, then helps the candidate prepare and safely test an individual outreach email. The prototype includes profile entry and PDF text extraction, ranked founder cards, founder/company profiles, editable drafts, test-only sending, and a manual outreach dashboard.

A review of Mapped's publicly accessible product walkthrough on [mpped.com](https://mpped.com) was completed on 6 December 2026. It presents resume/background questions, extracted-fact review, ranked people, a person profile, editable email drafts, and an outreach pipeline; its public page lists a Pro plan at US$49.99/month. No account was created and the logged-in product was not tested, so this is a review of the public walkthrough, not a claim of hands-on use. The prototype adapts the workflow for Indian startups without copying Mapped's design or data.

I chose a small FastAPI and SQLite application so the complete flow runs locally without required API keys or paid AI services. It supports account registration and login, profile entry and PDF extraction, ranked founder cards, editable drafts, test-only sending, and manual outreach tracking. Resume extraction uses local Ollama by default, with a deterministic fallback; optional Groq use requires explicit consent. The dataset has 40 startup/founder rows, but it is a research sample, not a complete or contact-ready Indian startup database.

## Data sourcing

The current sample has 40 startup/founder rows covering a range of Indian technology businesses. The seed list spans fintech, SaaS, commerce, education, consumer, mobility, and logistics to exercise different candidate-to-founder match signals. It is a broad seed list, not a vetted list of early-stage employers; some entries are mature or publicly listed. Each row's `source_url` points to a company homepage. Two rows also have a `founder_source_url` to a first-party biography/leadership page: [Razorpay's leadership page](https://razorpay.com/newsroom/leadership-team/) supports Harshil Mathur's identity and co-founder role; [Zerodha's About page](https://zerodha.com/about/) supports Nithin Kamath's identity and founder role. These pages were accessed on 6 December 2026. They do not verify every field in those rows: education, past companies, skills, descriptions, and the other 38 founder records still need independent source review. The current dataset therefore has 40 company homepage URLs, **2 founder identity/role sources, and 0 verified founder emails**. Emails are blank; no company or founder address was invented.

For a stronger dataset, I would shortlist companies from official startup/incubator portfolio pages and company websites, prioritizing early-stage Indian companies with a clear product, active hiring potential, and publicly verifiable company information. For every row I would record the source URL and date checked, and keep founder identity/background sources separate from company sources. I would respect each site's terms and use manual research or permitted APIs rather than prohibited scraping.

## Email-finding method

No founder emails have been added to the sample, and the app does not discover or verify addresses. For a real sample, I would first check official company contact/team pages and other founder-published professional channels for a publicly listed business address. I would record the exact source URL and date, and avoid guessing personal addresses or sending unsolicited verification emails.

Verification should distinguish syntax, domain mail routing, and mailbox-level confidence. A syntax check and DNS MX lookup are inexpensive, but do not prove a specific inbox exists. For higher confidence I would evaluate a reputable email verification provider, use its permitted verification workflow, and record the provider result and date. I would not use SMTP mailbox probing as proof: servers often block or mislead such checks.

**Cost per 1,000:** the prototype itself has no provider cost because it does not find or verify addresses; it also has zero verified founder emails. DeBounce's [official pricing page](https://debounce.com/pricing/) currently lists one credit per email validation, a starting rate of US$0.00045 per check, and 100 free credits. That gives a starting estimate of about **US$0.45 for 1,000 validations**, before any free credits (pricing checked 6 December 2026; prices and terms can change). This is verification only—not finding 1,000 founder addresses, research labour, or any separately priced data enrichment. Verification is a confidence signal, not a guarantee of delivery. DeBounce was not integrated or used in this prototype.

## Matching and personalisation

The matcher uses deterministic overlap rules for education, previous companies, industry interests, candidate skills, city, and a startup `tech_skills` field. The `tech_skills` values (for example Python, Java, AI, and ML) are seed relevance hints, not verified production stacks or open job requirements. Technical overlap is surfaced as role relevance, not as a claim about a founder's personal expertise. The draft builder phrases it as the candidate's experience and interest, rather than asserting the company uses that technology. Email copy uses templates rather than an LLM, which avoids API keys and limits unsupported claims. Users can inspect and edit each draft before any test send.

This is deliberately transparent rather than sophisticated: the weights are hand-set and have not been evaluated against user feedback. Profile extraction uses an LLM but can still be wrong; users must review and correct the prefilled fields before saving.

## Tools and AI used

The app uses Python, FastAPI, SQLite, Jinja2, HTMX, and browser-loaded Tailwind CSS. PDF text extraction uses `pypdf`. An AI assistant in VS Code was used to help inspect the project, implement changes, and prepare tests and documentation; the code and claims still need the submitter's review. Resume extraction uses local Ollama by default (configured for the smaller `llama3.2:latest` with a 2,048-token context window); the deterministic parser is the fallback. Groq is optional and only receives resume text after explicit consent. Matching and email drafting remain deterministic. SMTP is optional and is restricted by the app to the configured test recipient.

## Tech stack and architecture

FastAPI handles routes and form submissions. Jinja2 renders the profile, people, profile-detail, message, and dashboard screens. SQLite stores the candidate profile, startups, founders, matches, email drafts, and statuses. `seed.py` loads the CSV into the database on app startup. The LLM extraction client, deterministic fallback parser, matcher, and email generator are separate modules so they can be tested independently of the web layer.

The app supports separate local accounts with password hashes and signed sessions, and scopes profiles, matches, drafts, and statuses by account. Test email delivery is additionally limited to the signed-in account's login email. It is still a local prototype, not a production multi-tenant service: it lacks email verification, password reset, rate limiting, robust account recovery, and a hosted deployment.

## Costs

Local development uses free/open-source Python packages and SQLite. The default Ollama model runs locally with no per-request API fee; hardware and electricity are local costs. Optional Groq use requires the user's own API key and may incur provider charges; it is not configured in the demo. Hosting and a domain would incur costs if deployed; they have not been provisioned or priced for this prototype. Optional SMTP depends on the sender provider's terms and limits. Email discovery and mailbox verification are not implemented; the US$0.45/1,000 figure above is a third-party planning estimate for verification only, not a cost incurred by the app.

At scale, the largest recurring costs would likely be permitted contact-data access, mailbox verification, hosting/database operations, and deliverability/compliance work—not the rule-based matcher. Those costs should be measured against an actual provider and usage volume before committing to a budget.

## Limitations and trade-offs

- The seed dataset has 40 rows, but founder emails are blank, technical role tags are not validated against live vacancies, and most founder facts still need citations and date-checked review.
- Startup source links point to official company websites and are not citations for all biography claims.
- There is no email-finding or mailbox-verification implementation.
- Matching uses hand-tuned rules and has no relevance evaluation dataset.
- LLM extraction can still miss or misclassify facts; basic rules are used if the model fails. Users must review the extracted profile before saving.
- The app has basic local authentication but no email verification, password reset, production hardening, or hosted deployment.
- Test emails go only to `TEST_RECIPIENT`; the `test_sent` status is distinct from an externally recorded `sent` status. No real founders should be contacted during the assignment.
- The interface loads Tailwind CSS and HTMX from public CDNs, so those assets are not bundled locally.

## Beyond the product (brownie points)

I would first improve data trust: source and date every founder/company fact, provide correction/removal workflows, and clearly label confidence and contact provenance. Next I would evaluate ranking quality with user feedback and let candidates adjust priorities such as stage, city, sector, or role.

For a production direction, I would add authenticated user accounts, consent-aware data retention and CV deletion, a job queue for permitted enrichment, rate limits, audit logs, and tenant-isolated storage. I would keep the human review step before every outbound message, add duplicate-contact and suppression checks, and make sending opt-in with a visible audit trail. I would scale only after measuring match relevance, email accuracy, bounce rates, and user-reported outcomes.
