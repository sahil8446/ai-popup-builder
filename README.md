# AI Popup Builder

Enter a website URL and get three email-capture popup concepts written from that site's content. Edit one, publish it with a single script tag, and collect subscribers.

**Live demo:** https://ai-popup-builder-lake.vercel.app/
*(The backend runs on a free plan, so the first request after idle time can take about a minute.)*

![Editor and live preview](docs/editor.png)

## Features

- Website analysis and brand analysis, then three popup concepts
- Goals: grow a newsletter, promote an existing offer, or get leads
- Editor with live preview, autosave, reset and duplicate
- One-line embed script with delay and frequency limit
- Subscriber storage, CSV export, welcome email and unsubscribe link
- Warnings for claims the website text may not support
- Accounts and a dashboard for managing several popups
- Views, signups, closes and conversion rate per popup
- Delay, scroll and exit-intent triggers
- A/B testing with a significance check

## Architecture

```mermaid
flowchart LR
  UI[Next.js on Vercel] --> API[FastAPI on Render]
  API --> Reader[Website reader]
  API --> Manager[LLM provider manager]
  Manager --> Groq
  Manager --> Gemini
  Manager --> OpenAI
  API --> DB[(Neon Postgres)]
  API --> Mail[Brevo API]
  Site[Any website] -- embed.js --> API
```

## Engineering decisions

**Provider fallback.** Each provider has its own adapter. Output is validated with Pydantic inside the fallback loop, so a malformed response moves on like any other failure. Errors are classified: temporary ones get one retry, while exhausted quota or a bad key skips that provider for 10 minutes.

**Claim checking.** A second model call lists each claim with a supporting quote. Code then checks the text itself, and adds rules for risky phrases such as "proven" or "zero waste". These are warnings for a human to review, not a guarantee.

**Safety.** Private network addresses are blocked when fetching websites, each redirect is checked, public endpoints are rate limited, and popup text is never placed in outgoing email.

## Run locally

Backend (Python 3.12), from `backend/`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Frontend, from `frontend/`:

```powershell
npm install
npm run dev
```

### Environment variables (`backend/.env`)

| Name | Purpose |
|---|---|
| `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENAI_API_KEY` | At least one is required |
| `BREVO_API_KEY`, `SENDER_EMAIL`, `PUBLIC_URL` | Welcome email (optional) |
| `SECRET_KEY` | Signs login tokens |
| `ALLOW_SIGNUP` | Set to `false` to close registration |
| `FRONTEND_ORIGIN` | Allowed frontend address |
| `DATABASE_URL` | Postgres; set as a real environment variable. SQLite is used if unset |

The frontend reads `NEXT_PUBLIC_API_URL`.

### Tests

```powershell
pip install pytest
python -m pytest tests -q
```

## Known limitations

- No password reset or email verification. Generating popups does not require login.
- A/B views are counted per display, not per unique visitor, and checking results repeatedly raises the chance of a false winner.
- Content loaded by JavaScript may not be read, and navigation and footer text are skipped.
- Claim warnings can miss problems or flag true statements. Accuracy has not been measured yet.
- Rate limits are held in memory and reset when the server restarts.
- The website fetcher does not yet protect against DNS rebinding.