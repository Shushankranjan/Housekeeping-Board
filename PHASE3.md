# Phase 3 completion and verification report

## Status

Phase 2: Completed and Verified from the developer's reported results: backend
18/18, frontend 11/11, TypeScript/build, live integration, grouping, room details,
empty tasks and mobile responsiveness passed.

Phase 3: **Awaiting verification**. No terminal commands, tests, builds or manual
checks were executed by the agent. All Phase 3 execution results and current
regression results are **NOT RUN**. Phase 4 has not begun.

## Implementation

- Checkout locks the occupied room and, in one transaction, creates a pending
  cleaning task and marks the room dirty.
- Assignment validates a fictional cleaner name against the server list and
  stores it on the active cleaning task. Names: Asha, Ben, Cara (the PRD permits
  a small fictional list). Assignment saves immediately when selected.
- Cleaning completes only the active cleaning task and marks the room ready in
  one transaction. It does not complete ordinary requests or require assignment.
- Seeded dirty rooms acquire a cleaning task upon assignment or cleaning.
- Room row locks serialize staff actions. A partial unique index additionally
  prevents multiple pending cleaning tasks for the same room. Repeated checkout
  or cleaning and actions from an invalid state return 409 without changes.
- Existing task responses retain their fields and add `kind` and `cleaner`.
  Ordinary tasks created through POST /tasks remain pending requests.
- Startup adds missing task columns and the unique index without deleting data.
  Existing tasks become requests with no cleaner; no description-based inference
  is made. Existing room statuses, task contents and seeding behaviour are kept.
- The existing details view adds checkout, a native cleaner selector and cleaning.
  Actions disable while saving. Successful writes reload room details/tasks and
  update that room's board group. Failures keep the last confirmed display and
  provide Reload details. A failed refresh after a successful save retries reads
  rather than repeating the write. Another room's details cannot be overwritten
  by completion of an earlier room's save.

New routes:

| Route | Success | Validation |
| --- | --- | --- |
| GET /cleaners | 200, list of names | No database write |
| POST /rooms/{number}/checkout | 200, dirty room | Occupied only |
| PUT /rooms/{number}/cleaner | 200, assigned cleaning task | Dirty only; body `{"cleaner":"Asha"}` |
| POST /rooms/{number}/clean | 200, ready room | Dirty only; no cleaner required |

Unknown rooms return 404, invalid bodies 422, invalid states 409, and database
failures a safe 503. Transactions roll back failed writes.

## Changed files

- backend/app/models.py, schemas.py, database.py, main.py
- backend/tests/test_phase1.py (assert new response fields; existing assertions retained)
- backend/tests/test_phase3.py (new)
- frontend/src/api.ts, App.tsx, styles.css, App.test.tsx
- backend/README.md, frontend/README.md, PHASE3.md (new)

No dependencies were added. AGENTS.md and Butler-Housekeeping-PRD.md are unchanged.

## Developer commands

Run these in order on Fedora. Stop on any error; share redacted errors and test
summaries only, never credentials or connection URLs. A collection error is a
failed run even if no cases execute.

Prerequisites: existing PostgreSQL server, Python 3.10+, existing backend virtual
environment with requirements-dev.txt installed, Node 22.12+ and the existing
frontend dependencies. No dependency changes or extra database server are needed.
Select the existing dedicated test database, separate from the application DB.

1. Backend verification, from the backend directory:

```bash
cd '/home/shushank/Videos/Housekeeping board/backend'
source .venv/bin/activate
```

If DATABASE_URL and POSTGRES_TEST_URL are not already configured in this terminal,
enter them privately using hidden input:

```bash
read -rsp 'Application PostgreSQL URL: ' DATABASE_URL
echo
export DATABASE_URL
read -rsp 'Dedicated test PostgreSQL URL: ' POSTGRES_TEST_URL
echo
export POSTGRES_TEST_URL
```

Do not use the application database as POSTGRES_TEST_URL. The unchanged fixture
refuses setup if either URL is absent, the database names match, connections fail,
or isolation cannot be confirmed. Only a randomly named schema inside the
dedicated test database is created/removed, never application tables.

```bash
python -m pytest -q
```

Expected: **40 passed** (18 Phase 1 regressions plus 22 Phase 3 cases).
Actual: **NOT RUN**. Tests include concurrent HTTP checkout against PostgreSQL,
rollback using injected database failures, and upgrade of an isolated original
schema with preserved records across repeated startups.

2. Frontend verification:

```bash
cd '/home/shushank/Videos/Housekeeping board/frontend'
npm test
npm run build
```

Expected: **21 passed** (11 prior cases plus 10 Phase 3 cases); TypeScript and Vite
build succeed. Actual: **NOT RUN**. Frontend tests use controlled Fetch responses;
they do not establish live integration.

3. Check existing listeners before starting services:

```bash
ss -ltnp 'sport = :8000 or sport = :5173'
```

Reuse this project's services where suitable. Restart this project's existing
backend after stopping it with Ctrl+C in its own terminal so it loads the new
code and applies the additive schema update. Do not stop unfamiliar services.
If ports belong to other services, choose free ports and substitute them below.
The application database role must own or be permitted to alter the tasks table.

Backend terminal (with DATABASE_URL set privately):

```bash
cd '/home/shushank/Videos/Housekeeping board/backend'
source .venv/bin/activate
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Expected: successful startup, existing records preserved, new routes at
http://127.0.0.1:8000/docs. Stop if startup fails; share redacted errors.

Frontend terminal:

```bash
cd '/home/shushank/Videos/Housekeeping board/frontend'
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev -- --host 127.0.0.1 --port 5173
```

Expected: board at http://127.0.0.1:5173. For a physical phone on the same trusted
LAN, use `--host 0.0.0.0` in place of `--host 127.0.0.1`, then open the computer's
LAN address on port 5173. The API stays on loopback behind the Vite proxy. Do not
disable Fedora's firewall; if LAN access is unavailable, report the phone check
as blocked and use browser device emulation for the viewport checks.

## Acceptance and manual verification

Use fictional demo data. Choose a currently occupied room from the live board;
do not assume 101 is still occupied after previous work. These actions intentionally
change demo state. No reset/check-in endpoint is part of this phase.

| Check | Action and expected result | Actual |
| --- | --- | --- |
| 3.1 | Open an occupied room, tap Check out guest. It moves to Dirty with exactly one pending cleaning task. Refresh and confirm both persist. | NOT RUN |
| 3.2 | Select Asha. Confirm the saved cleaner on the task, return to the board, reopen and refresh. Assignment persists only for this room. | NOT RUN |
| 3.extra2 | Before cleaning, POST /tasks in API docs with this room number and description Bring extra towels. Reopen the room. After cleaning, the towel task must remain pending. | NOT RUN |
| 3.3 | Tap Mark room cleaned. It moves to Ready; only its cleaning task completes. Refresh and confirm status, completion and assignment persist. | NOT RUN |
| 3.4 | Repeat the full sequence on a phone using another occupied room. Checkout/clean each need one action tap from details; cleaner selection uses a native selector without a separate save. Check 320px and 375px widths, readable controls and no horizontal scrolling. | NOT RUN |
| 3.extra1 | Automated simultaneous requests must yield 200 and 409, one dirty room and exactly one active cleaning task. | NOT RUN |
| 3.extra3 | Automated injected cleaning-task insert failure must yield 503, occupied room and no saved task. | NOT RUN |
| Seeded dirty | Choose a dirty room with no cleaning task. Clean without assignment: it becomes Ready with a completed unassigned cleaning task. For another such room, assign first and reopen; exactly one pending cleaning task exists. | NOT RUN |
| Saving feedback | Throttle requests in DevTools. Actions and cleaner selector disable during saving; confirmed room/group updates after success. | NOT RUN |
| Write failure | Block the checkout or cleaner URL in DevTools. Submit and confirm an error with the last confirmed status/cleaner. Remove blocking and use Reload details before retrying. | NOT RUN |
| Refresh failure | Block /api/tasks after details load, then check out. Expect Saved, but could not refresh. Unblock and Reload details: show Dirty with one cleaning task, without another POST. | NOT RUN |
| Selection race | Throttle a checkout, open another room before it completes. The selected room and its tasks remain correct when the earlier action finishes. | NOT RUN |
| Invalid states | Use API docs to repeat checkout for a dirty room and cleaning for a ready room: 409 with helpful detail, no additional tasks or state changes. | NOT RUN |
| Restart persistence | Restart this project's API twice. Saved statuses, assignments and task states remain; ten room numbers remain unique. | NOT RUN |
| Phase 1 regression | All 18 existing backend cases pass, including task input validation, persistence and safe errors. | NOT RUN |
| Phase 2 regression | All 11 existing frontend cases pass. Repeat grouping, correct room/task selection, empty tasks/groups, loading, failed fetch/retry, quick switching, Back to board and mobile layout with live data. | NOT RUN |
| Build | TypeScript compilation and Vite production build pass. | NOT RUN |

## Results, limitations and deviations

Current change: passed **NOT RUN**; failed **NOT RUN**; automated, build, live and
manual checks **NOT RUN** because the developer executes them. Static source
review is complete; it is not execution evidence.

The additive startup update is intentionally small and handles the known original
schema; this is not a general migration framework. Use one backend process for
this local verification. Cleaner names are fictional. Booking ingestion,
check-in/reset controls, Gemini and guest request entry are outside Phase 3.
No PRD deviations are intended. No runtime blocker is currently established;
runtime behaviour remains unverified until the developer reports results.

Stop after Phase 3 verification. Do not begin Phase 4 without explicit approval.
