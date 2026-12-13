> Optional Phase A: **Awaiting verification**. See [PHASEA.md](../PHASEA.md) for booking import commands, confirmed rules and isolated PostgreSQL acceptance checks.

> Current status: Phase 5 **Awaiting verification**. See [PHASE5.md](../PHASE5.md) for current commands and acceptance steps; [PHASE4.md](../PHASE4.md) records actual Phase 4 results and deferred manual evidence. The material below is historical.

# Room and task API

Phase 2 is completed and verified based on developer-reported results. Phase 3
adds checkout, cleaner assignment and cleaning. See `../PHASE3.md` for the
current completion report, verification commands and manual checks.

## Prerequisites and setup

Use an existing PostgreSQL server, Python 3.10 or newer, and Fedora's
PostgreSQL client tools. No Docker or additional server is required.
The application role needs table creation privileges in its database.
The test role needs CREATE SCHEMA privileges in a separate test database.
Use fictional data only. Never point POSTGRES_TEST_URL at the application database.

Run these commands yourself, in order. Stop on any error and share redacted
errors only. Do not paste connection URLs or passwords.

Working directory:

~~~bash
cd '/home/shushank/Videos/Housekeeping board/backend'
python3 --version
psql --version
ss -ltnp 'sport = :8000'
~~~

If port 8000 is occupied, choose another available port and substitute it in
all commands below. Do not stop an unfamiliar existing service.
Use your existing virtual environment if suitable; otherwise:

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
~~~

Provision or select two databases on your existing PostgreSQL server using
your normal database administration workflow: an application database and a
separate dedicated test database with different names. No setup/reset commands
for application data are needed. Enter their URLs privately (input is hidden):

~~~bash
read -rsp 'Application PostgreSQL URL: ' DATABASE_URL; echo
export DATABASE_URL
read -rsp 'Dedicated test PostgreSQL URL: ' POSTGRES_TEST_URL; echo
export POSTGRES_TEST_URL
python -m pytest -q
~~~

Use PostgreSQL URLs such as postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME;
URL-encode special characters in credentials. Environment variables must be set
in each terminal that needs them. The example file is documentation only and is
not loaded automatically. Test setup fails closed if either URL is missing,
is not PostgreSQL, cannot be connected to, or database identity checks fail.
Tests create and remove only randomly named schemas in the dedicated test DB;
they do not reset public tables or application data.

Expected: all 40 test cases pass (18 existing, 22 Phase 3). A collection error is a failed run.
These are expected results, not observed results: the agent has not run commands.

## Run and manually verify

After tests pass, start the API from the same directory/environment:

~~~bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

Startup creates missing tables and seeds missing rooms 101–110. Existing room
statuses and tasks are preserved. Missing DATABASE_URL or unavailable PostgreSQL
causes startup to fail, with no SQLite fallback. Schema creation is sufficient
for initial tables. Phase 3 also adds missing task kind/cleaner columns and the
active-cleaning unique index without deleting existing records.

Open http://127.0.0.1:8000/docs and use Try it out:

1. GET /rooms: expect 200, ten sorted rooms on a fresh database; 101–104 occupied,
   105–107 dirty, 108–110 ready (1.1).
2. GET /rooms/101: expect the same room and status as the list (1.2).
3. GET /rooms/999: expect 404 naming room 999; list rooms again and confirm no
   changes (1.3).
4. POST /tasks with {"room_number":101,"description":"Bring extra towels"}:
   expect 201 with a generated ID and pending status. GET /tasks and
   GET /tasks/{id} must return the saved task (1.extra1).
5. POST a whitespace-only description, then separately a task for room 999:
   expect 422 and 404, helpful errors, and unchanged task count (1.extra2).
6. GET /tasks/999999: expect 404 identifying the missing task.
7. Stop uvicorn with Ctrl+C and run the same startup command twice. After each
   restart, confirm the task persists and rooms remain unique. Edited status
   preservation and missing-room restoration are exercised automatically in
   the isolated test database (1.extra3); Phase 1 has no status-edit endpoint.

No UI checks apply in Phase 1. Automated tests simulate database failure using
a dependency override and expect safe 503 responses for both list endpoints;
all other acceptance/persistence tests use actual PostgreSQL.

## Design and verification status

SQLAlchemy models enforce unique room numbers, valid statuses, task foreign keys,
and nonblank task descriptions. Pydantic trims descriptions, rejects blanks and
requires an integer room number. Clients cannot supply task IDs/statuses.
Each task creation is transactional; task status defaults to pending.
GET /rooms orders by room number; GET /tasks orders by generated ID.

Phase 3: Completed and Verified from developer-reported results. Current Phase 4
regression checks are NOT RUN. See ../PHASE4.md.
