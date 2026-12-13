# Phase 6 — Public dashboard and final checks

Status: **Blocked pending hosting and verification.** The user will host the application later. No hosting provider has been selected or deployment performed in this phase. The agent ran no terminal commands, tests, build, database operations or live checks.

## Work completed

Reviewed the existing FastAPI CORS and PostgreSQL configuration, frontend API base URL and Phase 6 tests. Extended frontend/src/Phase6.test.ts so its configured-origin cases include the Phase B /hotel-date request. The existing backend Phase 6 integration test uses isolated PostgreSQL and controlled Gemini output; it is not a real Gemini or public deployment check. No runtime dependencies or product behavior changed.

## Local checks

Prerequisites: existing Python environment with requirements-dev.txt, Node 22.12+ and installed frontend dependencies, existing PostgreSQL server, privately configured DATABASE_URL and separate POSTGRES_TEST_URL. The fixture requires different database names and checks the connected identities before creating a random test schema. Never use the application database for tests. Stop on any failure, skipped required check or collection error; share summaries and redacted errors only.

~~~bash
cd '/home/shushank/Videos/Housekeeping board/backend'
source .venv/bin/activate
python -m pytest -q
cd '/home/shushank/Videos/Housekeeping board/frontend'
npm test
npm run build
~~~

Expected: all suites pass and build completes. Actual: NOT RUN by agent. The user reported test-database functionality working, without individual suite or manual results; record precise results when supplied.

For local use check listeners with ss -ltnp before starting services, reuse existing project services, and choose free ports when needed. See PHASEB.md for local startup and fictional date setup. No application database reset is needed.

## Hosting preparation

A production setup needs an HTTPS frontend serving the Vite build and /guest route, a reachable FastAPI service, and persistent PostgreSQL. Backend environment: DATABASE_URL, GEMINI_API_KEY, GEMINI_MODEL, HOTEL_TIMEZONE and, for a separate frontend origin, FRONTEND_ORIGIN set to the exact frontend origin. Frontend build: VITE_API_BASE_URL set to the public API origin; never place a secret in VITE_ variables. Alternatively a hosting proxy must forward /api to the backend and strip that prefix. The Vite development proxy is not a production server. The frontend host must serve index.html for /guest. Database schema initialization requires appropriate privileges. Use fictional data only; back up any existing database before applying schema changes. Deployment steps and service costs depend on the user's eventual provider and are not yet verified.

## Acceptance results

| ID | Expected | Actual |
| --- | --- | --- |
| 6.1 | Public board and guest page load privately on a phone | NOT RUN — no hosting |
| 6.2 | Checkout, assignment and cleaning persist through refresh | NOT RUN — no hosting |
| 6.3 | Clear guest request creates correct items; unclear request is reviewed | NOT RUN — no hosting or live Gemini check |
| 6.4 | Public JS/network/errors expose no credentials; backend calls Gemini | NOT RUN — no hosting |
| 6.extra1 | Room and guest request survive backend restart | NOT RUN — no hosting |
| 6.extra2 | Guest request on second device appears on staff board | NOT RUN — no hosting |
| Full regression/build | All backend/frontend tests and build pass | NOT RUN — results not supplied |

Manual checks after hosting: use a private phone browser and a second device; exercise both guest paths with fictional text and an occupied room, and the occupied-to-dirty-to-ready workflow. Refresh and restart the API, then verify state persistence. Inspect delivered JS, browser requests and displayed errors for secrets; verify Gemini traffic originates on the backend. Check /guest directly as well as navigation. Record actual results and failures, then fix and rerun.

Submission remains pending: public URL, a demo video at most five minutes showing checkout, assignment, cleaning, mixed and unclear guest requests, and a short note covering decisions, future work and AI use. Keep the deployed service available at least two weeks after submission. No email has been sent.

Known limitations: provider, public URL, persistent production database and availability/cost details are unknown. No live verification or demo recording has occurred. No deviations from the PRD are claimed; Phase 6 is incomplete until deployment and acceptance checks are complete.
