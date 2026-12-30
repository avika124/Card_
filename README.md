# ComplyLine — Credit Card Compliance Platform

A compliance platform for credit card teams: AI-assisted document analysis, review workflow, company memory conflict detection, pricing analysis, regulatory change monitoring, analytics, and an audit trail.

Backend: FastAPI (Python) with Postgres and a background worker. Frontend: React + TypeScript single-page app (Vite).

Results are decision support for qualified compliance staff, not legal advice. Every finding needs human sign-off.

## Features

| Feature | Description |
|---------|-------------|
| 🔐 Multi-user auth | JWT sessions, role-based access: Admin, Compliance Officer, Legal, Submitter |
| 🏦 Single sign-on | An organisation connects its own identity provider (OpenID Connect: Okta, Entra ID, Google Workspace) and can require it |
| 📋 Review workflow | Submit → Pending → Review → Approved/Rejected/Escalated |
| 🏢 Company Memory | Upload prior marketing/policies, auto-check for contradictions |
| 🧠 RAG Engine | Claude cites specific CFR sections using retrieved regulation text |
| 🛰️ Reg Monitor | Watches CFPB, Fed, FFIEC, OCC pages daily for changes and alerts reviewers |
| 🧾 Offer builder | Build a new card offer from a template of required disclosures, checked against fixed rules, then sent for sign-off |
| 💵 Pricing analysis | Rule-based check of fees and rates against legal caps and live competitor pricing |
| 🔔 Notifications | In-app + Slack + Email alerts for reviews, decisions, reg changes |
| 📈 Analytics | Risk breakdown, top issues, submission trends, export reports |
| 📜 Audit Log | Every action logged with user, timestamp, and detail; append-only and sealed in a hash chain; evidence pack for auditors |
| ⚖️ 9 Regulations | UDAAP, TILA/Reg Z, ECOA/Reg B, FCRA, BSA/AML, PCI DSS, SCRA, Collections, SR 11-7 |
| 📥 Export | Color-coded DOCX reports, JSON findings |

## Quick Start

### 1. Backend (FastAPI)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

cp .env.example .env
# Edit .env — add ANTHROPIC_API_KEY and a random SECRET_KEY
# Generate one with: python -c "import secrets; print(secrets.token_hex(32))"

uvicorn backend.app.main:app --reload --port 8010
```

API docs at http://localhost:8010/docs

With no `DATABASE_URL` set, the backend keeps its data in a SQLite file (`data/complyline.db`) and runs
background jobs inside the API process, so this one command is the whole backend. To run the same layout
as production (Postgres, API and a separate worker) use `docker compose up --build`.

### 2. Frontend (React + TypeScript)

```bash
cd frontend
npm install
cp .env.example .env   # VITE_API_URL should point at the backend above
npm run dev
```

Open http://localhost:5173

The checks CI runs on the frontend: `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`.
See [frontend/README.md](frontend/README.md) for how the frontend is organised.

**Accounts**

- **Local development:** with `SEED_DEMO_USERS=true` in `.env` (the default in `.env.example`), four demo
  accounts are created on first start: `admin@`, `compliance@`, `legal@` and `marketing@company.com`,
  all with the password `password123`.
- **Production (`APP_ENV=production`):** demo accounts are never created. Set `ADMIN_EMAIL` and
  `ADMIN_PASSWORD` to create the first administrator, then add everyone else in **Settings → Users**.
  The password is applied when the two settings are first set and whenever they are changed, so an
  administrator who then chooses their own password keeps it. If every administrator is locked out,
  set a new `ADMIN_PASSWORD` and restart.

Passwords are stored with Argon2 and must be at least 12 characters. An account whose password does not
meet the rules, or that an administrator created or reset, is asked to choose a new one at sign-in.
Five failed sign-ins lock that account's sign-in for 15 minutes. In production the published demo
password (`password123`) never opens an account: an administrator has to reset that account first.

## First Run Checklist

1. Sign in as `compliance@company.com`
2. Go to **Library → Regulations** → click **Load** beside each official source (the regulation text
   itself, from the eCFR, the U.S. Code and the CFPB)
3. Go to **Library → Company memory** → add earlier communications
4. Go to **Library → Regulator monitor** → add the standard pages, then **Check now**
5. Sign in as `marketing@company.com` → **Submit a document** → paste any marketing copy
6. Or build one: **Offer builder** → **Start a new offer**

## User Roles

| Role | Submit | Review Queue | Make Decisions | Analytics | Settings |
|------|--------|-------------|----------------|-----------|----------|
| Admin | ✅ | ✅ | ✅ | ✅ | ✅ |
| Compliance | ✅ | ✅ | ✅ | ✅ | — |
| Legal | ✅ | ✅ | ✅ | ✅ | — |
| Submitter | ✅ | — | — | — | — |

## Project Structure

```
.
├── frontend/                     # React + TypeScript single-page app
│   └── src/
│       ├── app/                  # Routes, the page frame (top bar and page links), access rules
│       ├── components/ui/        # Design system: buttons, fields, tables, dialogs, charts
│       ├── features/             # One folder per area: submissions, pricing, knowledge, admin…
│       ├── lib/                  # API client and types, sign-in state, formatting
│       └── styles/index.css      # Design tokens: colours, type scale, spacing
├── backend/
│   ├── app/
│   │   ├── main.py               # App entry point: start-up, middleware, routes
│   │   ├── platform/             # Shared foundations: config, database, job queue, AI client,
│   │   │                         #   audit log, logging, safe web fetching, data import
│   │   ├── identity/             # Organisations, users, sign-in, roles
│   │   ├── documents/            # Submissions, file text extraction, company memory
│   │   ├── compliance/           # The analysis, findings, review decisions, reports, analytics
│   │   ├── regulations/          # Regulation list, knowledge base, regulator change monitor
│   │   ├── pricing/              # Deterministic pricing analysis (no AI)
│   │   ├── market/               # Industry pricing and wording, read daily from issuers' public pages
│   │   └── offers/               # Offer builder: template, fixed-rule checks, drafts, Word and PDF export
│   ├── worker/main.py            # Background worker: runs queued jobs and the daily schedules
│   ├── migrations/               # Database schema versions (Alembic)
│   └── tests/
├── docs/                         # Architecture proposal and product overview
├── test-docs/                    # Sample documents for Company Memory
├── Dockerfile                    # One image for the API and the worker
├── render.yaml                   # Render: API, worker and Postgres
├── docker-compose.yml            # The same layout locally
└── .github/workflows/ci.yml      # Backend lint and tests (SQLite, Postgres); frontend checks; image build
```

Each area under `backend/app/` keeps its own routes (`api.py`), storage (`repo.py`) and, where it has any,
background jobs (`jobs.py`). Areas reach the database, the AI model and the job queue only through `platform/`.

## How the backend works

- **Database.** Postgres when `DATABASE_URL` is set, otherwise a SQLite file. The schema is created and
  upgraded automatically at start-up. Every row belongs to an organisation, and every query is limited to
  the signed-in user's organisation.
- **Organisations kept apart twice.** On Postgres, each request and each background job is also bound to
  its organisation in the database (`platform/tenancy.py`), and row-level security hides every other
  organisation's rows from it, so a query that forgot its filter still returns nothing it should not.
  This needs a database user that is not a superuser; if yours is one, set `DATABASE_ROLE` to an ordinary
  role that owns the tables. Settings → Sign-in and security says whether it is in force. `TENANT_ISOLATION=off`
  switches the binding off. On the SQLite file only the application's own filters apply.
- **Accuracy check.** Settings → Accuracy check runs a fixed set of short test documents with known
  problems (`accuracy/cases.py`: 17 documents, 22 planted problems, 4 written to be clean) through the same
  analysis as a submitted document, one AI call each, and scores the result by fixed rules
  (`accuracy/scoring.py`): a planted problem counts as found when a finding quotes its passage or describes
  what is missing under the expected regulation; a high or medium finding on a clean document is a false
  alarm. Each run is kept with its date, model and test-set version, and the latest goes into the evidence
  pack. The expected answers were written with the product and have not been reviewed by counsel.
- **Limits that keep one request from stopping the service.** Request bodies are counted as they arrive
  and cut off at `MAX_REQUEST_MB`; uploaded files are read on a worker thread; reading pricing terms out of
  a document stops after three seconds; an outbound fetch has a total time limit. `docs/security.md`
  section 6 lists what an internal review found and what is still open.
- **Optional settings.** `SECOND_PERSON_REVIEW=true` stops a reviewer deciding a document they submitted
  themselves. `CLIENT_IP_HEADER` names a header your hosting edge overwrites with the caller's address
  (for example `CF-Connecting-IP`), for the sign-in limits and the audit log.
- **Audit log.** Entries cannot be changed or removed (a database trigger refuses it). Each carries a
  SHA-256 hash of itself and of the entry before it, one chain per organisation, so an altered, removed
  or inserted entry is found and reported with its number. Administrators can download an evidence pack
  (the sealed log, a script that re-checks it without this system, who has access, the settings in force).
- **Single sign-on.** OpenID Connect, authorization code with PKCE (`identity/sso.py`). The return address
  to register at the provider is `<API address>/api/auth/sso/callback`; the API address is taken from
  `PUBLIC_API_URL`, or from `RENDER_EXTERNAL_URL`, which Render sets by itself. The provider's client
  secret is stored encrypted with a key derived from `SECRET_KEY`: if `SECRET_KEY` changes, an
  administrator has to enter the client secret again.
- **Background jobs.** Anything slow (a document analysis, re-reading competitor pages, checking regulator
  pages) is a job stored in the database. A job survives a restart, is retried if it fails, and the same
  work is never queued twice. The worker service runs them; if no worker is running, the API runs them itself.
- **Daily schedule.** Competitor pricing and the watched regulator pages are re-read once a day
  (`DAILY_JOBS_UTC_HOUR`, 10:00 UTC by default).
- **Market data.** Once a day each card on the source list (Settings → Market sources) is read from the
  issuer's own public pages: the card page, then its rates-and-fees table where one is linked or published
  as a PDF. An exact copy of every page is stored before anything is extracted. Each figure is checked
  against plausibility limits; one that fails, or that jumps since the last read, is held out of the
  statistics until a second read confirms it. Statistics (median, average, range, number of cards) are
  saved per day and per fee tier. Clauses are grouped by wording with the numbers masked, by fixed rules
  and without a model. Issuers whose pages are drawn by script give headline figures only; the Data health
  section of Industry pricing lists every gap and its reason.
- **Regulation library.** Official sources are the rule text itself: Regulations Z, B, V and F from the
  eCFR, the UDAAP sections of the U.S. Code, the CFPB's UDAAP examination manual (a PDF), and current
  agency guidance. A source is stored as short passages (about 800 characters); an analysis is sent only
  the few passages closest to the document. Loading a source again replaces its stored copy.
- **Offer builder.** An offer is built from a versioned template (`offers/template.py`): an ordered list
  of blocks, each marked required or optional with its citation, laid out after the Regulation Z model
  application table. Prices start at the industry median for the tier. Fixed rules (`offers/rules.py`,
  using the same legal limits as the pricing analysis) check every price and that every required block
  is present and complete; an offer cannot be sent while any check fails. The model may draft only the
  headline and opening paragraph, and its draft is discarded unless it passes the same wording rules.
  Sending puts the offer in the review queue as a document, where it gets the normal AI review and a
  reviewer's decision. Exports (Word and PDF) are marked DRAFT until approved and end with an appendix
  of every check, its result and its citation. The builder covers the federal rules listed in its
  checks. It does not cover state law or a bank's own policies, and does not replace sign-off by counsel.
- **AI model.** One client (`platform/llm.py`) makes every model call. It asks for a fixed JSON shape,
  treats a cut-off or refused reply as a failure, never as a result, and logs token use and cost per call.
  The model reads and explains text. Fees, rates, legal limits and pricing verdicts come from fixed rules.
- **Health.** `GET /healthz` (process is up) and `GET /readyz` (database answers). Administrators can see
  workers, queue, schedules and failed jobs at `GET /api/admin/operations`.

## Tests

```bash
pytest                      # SQLite
TEST_DATABASE_URL=postgresql://user:pass@127.0.0.1:5432/complyline_test pytest   # Postgres (use the address, not "localhost")
ruff check backend
```

The tests never call the real AI service or the internet. CI runs them on both databases for every change.

## REST API

Full interactive docs at `/docs` once the backend is running. Key routes:

```
POST   /api/auth/login
GET    /api/auth/me
POST   /api/submissions                 # submit; the analysis runs in the background
GET    /api/submissions/{id}/status     # poll until the analysis is done
GET    /api/submissions                 # list (filtered by role/company)
GET    /api/submissions/{id}
POST   /api/submissions/{id}/review     # approve/reject/escalate
GET    /api/submissions/{id}/docx       # download report
GET    /api/memory/stats
POST   /api/memory/documents
GET    /api/kb/stats
POST   /api/kb/ingest-url
GET    /api/reg-monitor/watches
POST   /api/reg-monitor/run-check
GET    /api/analytics
POST   /api/revenue/analyze             # deterministic pricing analysis
GET    /api/revenue/market              # competitor pricing benchmarks and their sources
GET    /api/offers                      # offers built here; POST to start one
POST   /api/offers/{id}                 # save a draft: returns the document and every check
POST   /api/offers/{id}/submit          # send for review (refused while a check fails)
GET    /api/offers/{id}/export          # ?format=docx|pdf
GET    /api/offers/template             # every block, its citation and wordings
GET    /api/audit-log
GET    /api/admin/operations            # workers, queue, schedules, failed jobs (admin)
GET    /healthz, /readyz
```

## Notification Setup

### Slack
1. Create an incoming webhook at api.slack.com/apps
2. Add `SLACK_WEBHOOK_URL` to `.env`
3. Go to Settings → Notifications → Test Slack

### Email
Add to `.env`:
```
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your@gmail.com
SMTP_PASSWORD=your-app-password
FROM_EMAIL=compliance@company.com
```

## Deploying

`render.yaml` describes the production setup on Render: the API (web service), a background worker and a
Postgres database. The frontend is deployed separately (Vercel, root directory `frontend`).

- Set `ANTHROPIC_API_KEY` on the API service in the dashboard. `SECRET_KEY` is generated. Optionally set
  `ADMIN_EMAIL` and `ADMIN_PASSWORD` to create, or regain access to, an administrator.
- Set `FRONTEND_ORIGIN` (backend) and `VITE_API_URL` (frontend) to wherever each is deployed.
- Run exactly one API instance. Scale background work with the worker (`WORKER_CONCURRENCY`, or more workers).
- `pandoc` must be available for Word documents; the Docker image installs it.
- `frontend/vercel.json` sends the site's security headers. Its Content-Security-Policy names the API's
  address (`connect-src`). **If the API moves, change it there too**, or the browser will block every call.
- `docs/security.md` is the overview for a bank's security review: each control, where it is tested, and
  what is not in place.

### Going back to an earlier version

The database only ever gains tables and columns, and from this version on the application starts on a
database that a newer version has upgraded. Versions before this one do not: they refuse to start on a
newer database, so the host keeps the current version running. To undo a release from before that point,
fix forward rather than roll back.

### Upgrading an existing installation

Nothing needs to be done by hand. On its first start the new version:

1. creates the database schema;
2. imports the data written by earlier versions (the `compliance.db` file and the `json_db/` and
   `company_db/` folders in `DATA_DIR`) into the database. The old files are only read, never changed;
3. if the service was running on the SQLite file and `DATABASE_URL` now points at an empty Postgres, copies
   that data across once.

Earlier versions kept one copy of the knowledge base and company memory for everyone. After the import, the
regulation text is given to every organisation and the company documents to the organisation with the most users.

Accounts carried over with the published demo password (`password123`) cannot sign in until an
administrator resets them. If that is every account, set `ADMIN_EMAIL` (an existing or a new address) and
`ADMIN_PASSWORD` on the API service: that account can then sign in and reset the others in
**Settings → Users**. Any other account with a password shorter than 12 characters must choose a new one
at its next sign-in.

## License
MIT
