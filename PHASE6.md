# Phase 6 — Public dashboard and final checks

Status: **Awaiting verification; deployment blocked on Render account access and repository availability.** Render is the selected provider. No deployment, terminal commands, tests, build, database operations or live checks were performed by the agent.

## Render preparation (2026-12-13)

Added `render.yaml` for a free Python web service, static site and free Render Postgres in the same region. The static site rewrites `/guest` to `index.html`. The API uses the internal database URL and server-only Gemini configuration. The default hotel timezone is Asia/Kolkata. The Blueprint and live behavior have not been validated on Render.

Render free Postgres expires 30 days after creation and has no backups; schedule submission so the required two-week availability fits before expiry. The free API spins down after 15 idle minutes and can take about a minute to wake. Usage limits can suspend services. See https://render.com/docs/free. No paid service is authorized by this configuration.

### Deployment setup

Use a Render account and a Git-connected repository containing the current project and `render.yaml`; this agent has not checked whether one exists. Creating a new Blueprint creates new resources: check the workspace for existing services/databases first and avoid reusing resource names accidentally. Use fictional data only. Never enter production credentials into frontend variables or send them in chat.

1. In Render, create a Blueprint from the repository and branch containing the current files. Review all resource names and free plans before applying. Render prompts for `GEMINI_API_KEY`, `GEMINI_MODEL`, `FRONTEND_ORIGIN`, and `VITE_API_BASE_URL`; enter the private Gemini key and working model privately. Since generated service URLs may not be known yet, use temporary public placeholders such as `https://example.com` for the two origin variables; then correct them immediately after resource creation.
2. In the API service Environment, set `FRONTEND_ORIGIN` to the exact HTTPS static-site origin without a trailing slash or path. In the static site Environment, set `VITE_API_BASE_URL` to the exact HTTPS API origin without a trailing slash or `/api`. Save and redeploy the affected services so the frontend is rebuilt. The Blueprint database reference supplies `DATABASE_URL` on the API only. Do not add test credentials to production.
3. Confirm both services report successful deploys, then open the board and `/guest` directly. Stop and share redacted errors if a build, deployment, or startup fails. Do not delete or reset any existing database to troubleshoot.
4. Run the live acceptance checks below and record actual results. Check expiry date and workspace usage before submission, and keep the service available for at least two weeks afterward.

`sync: false` variables are requested on initial Blueprint creation only; update them in each service Environment thereafter. The PRD accepts free hosting but its two-week availability requirement must still be met. See https://render.com/docs/blueprint-spec and https://render.com/docs/redirects-rewrites.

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

A production setup needs an HTTPS frontend serving the Vite build and /guest route, a reachable FastAPI service, and persistent PostgreSQL. Backend environment: DATABASE_URL, GEMINI_API_KEY, GEMINI_MODEL, HOTEL_TIMEZONE and, for a separate frontend origin, FRONTEND_ORIGIN set to the exact frontend origin. Frontend build: VITE_API_BASE_URL set to the public API origin; never place a secret in VITE_ variables. Alternatively a hosting proxy must forward /api to the backend and strip that prefix. The Vite development proxy is not a production server. The frontend host must serve index.html for /guest. Database schema initialization requires appropriate privileges. Use fictional data only; back up any existing database before applying schema changes. Render setup is described above; the Blueprint and actual service availability remain unverified.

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

Known limitations: public URL, Render workspace/repository access, production database, and actual service availability are unknown. No live verification or demo recording has occurred. No deviations from the PRD are claimed; Phase 6 is incomplete until deployment and acceptance checks are complete.
