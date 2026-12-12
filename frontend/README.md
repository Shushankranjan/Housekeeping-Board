> Current status: Phase 3 **Completed and Verified** (developer: backend 40/40, frontend 21/21, build and all manual checks passed). Phase 4 **Awaiting verification**. See [PHASE4.md](../PHASE4.md) for current setup, commands, test expectations and limitations. The instructions below describe earlier phases.

# Mobile board and room details

Phase 2 is completed and verified based on developer-reported results. Phase 3
adds checkout, cleaner assignment and cleaning to the existing details view.
See `../PHASE3.md` for current commands, acceptance checks and verification status.
Guest submission is outside this phase.

## Prerequisites

Use Node.js 22.12+ and npm, the existing backend virtual environment, and the
existing PostgreSQL server. Keep the application and dedicated test database
URLs configured privately as described in ../backend/README.md. Do not paste
credentials or connection URLs into chat. No additional PostgreSQL server or
Docker setup is needed.

The frontend fetches /api/rooms, /api/rooms/{number} and /api/tasks. Vite strips
/api and proxies to http://127.0.0.1:8000 by default. API_PROXY_TARGET overrides
this local development target when needed. No database credentials belong in
frontend environment variables. The Vite proxy avoids backend CORS changes.
This is local development setup; deployment is outside Phase 2.

## Developer commands

Run these yourself in order. Stop on any error and share only redacted output.
Expected outcomes below have NOT been observed by the agent.

1. Inspect versions and listeners before choosing ports:

~~~bash
cd '/home/shushank/Videos/Housekeeping board/frontend'
node --version
npm --version
ss -ltnp 'sport = :8000 or sport = :5173'
~~~

Expected: Node 22.12+ and npm available. If the existing API already serves this
project on 8000, reuse it. If a port belongs to another service, leave it running
and choose a free port. Substitute your chosen ports below. Vite uses strictPort
so it fails rather than silently switching ports.

2. Install, run frontend tests and build:

~~~bash
npm install
npm test
npm run build
~~~

Expected: 21 frontend cases pass and TypeScript/Vite build succeeds. npm install
creates package-lock.json; keep that generated lockfile for reproducible future
installs with npm ci. The existing lockfile and dependencies are unchanged in
Phase 3. Tests use controlled Fetch responses in
jsdom, not PostgreSQL or a claim of live integration.

3. Run Phase 1 regressions in the existing backend environment:

~~~bash
cd '/home/shushank/Videos/Housekeeping board/backend'
source .venv/bin/activate
python -m pytest -q
~~~

Prerequisite: DATABASE_URL and POSTGRES_TEST_URL are set in this terminal. Use
only a separate dedicated PostgreSQL test database. Existing test fixtures fail
closed if URLs are missing, database names match, either connection fails, or
isolation cannot be confirmed. They create/drop only random test schemas, never
reset application data. Expected: all 40 backend cases pass, including all 18
Phase 1 regressions. A collection error
is a failed run, even if zero tests execute.

4. If a suitable API is not already running, start it in that backend terminal:

~~~bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

Expected: successful startup using DATABASE_URL; missing rooms are seeded without
overwriting saved rooms/tasks. Leave this terminal running.

5. In a second terminal start Vite:

~~~bash
cd '/home/shushank/Videos/Housekeeping board/frontend'
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev -- --host 127.0.0.1 --port 5173
~~~

Open http://127.0.0.1:5173. For a physical phone on the same trusted local network,
use --host 0.0.0.0 instead, and browse to the computer's LAN address on port 5173.
The API can stay bound to loopback because Vite proxies the requests. If Fedora's
firewall blocks LAN access, use browser phone emulation first; do not disable the
firewall. A physical-phone check remains NOT RUN until actually performed.

## Manual verification

Use live API data for the normal path. Open the API docs at
http://127.0.0.1:8000/docs to compare GET /rooms and GET /tasks with the UI.
Existing edits may differ from the initial seed; the board must match saved data.

- At 320px and 375px viewport widths, compare each room number and status with
  GET /rooms. Every room appears once in Occupied, Dirty, Ready order; numbers
  are sorted within each group (2.1). Confirm no horizontal scrolling.
- Tap 101, return with Back to board, then tap 103. Check the displayed status
  against GET /rooms/{number} and tasks against GET /tasks filtered by that
  room_number. Task status is visible. If needed, create fictional tasks for
  101 and 103 through the existing Phase 1 POST /tasks API (2.2). Opening details
  performs only GET requests; Phase 3 staff actions write explicitly. Open a room
  with no tasks for its empty state.
- Use keyboard Tab/Enter as well as touch. Room buttons have text statuses,
  visible focus, and a selected state. Details receive heading focus; Back to
  board restores focus to the selected room button. No hover action is needed.
- In browser DevTools Network, disable cache and throttle requests. Reload:
  Loading rooms appears and clears after success (2.3). Open a room: its loading
  state is distinct. Select 101 then 103 quickly using the still-visible board;
  the final details must be for 103, with only its tasks. Repeat after 101 has
  already loaded to check old content disappears immediately (2.extra1).
- Block the /api/rooms request using DevTools request blocking and reload. An
  error and Retry appear, without an empty-board message (2.5). Unblock and tap
  Retry: the error clears and rooms appear once (2.extra2).
- Block /api/tasks and open a room. Expect a room-details error, not No tasks.
  Unblock and retry within details; tasks should load. Back to board must also
  work during loading or an error.
- For empty groups (2.4), use DevTools Local Overrides to override the JSON
  response to /api/rooms with only the occupied and ready entries from the
  live response. Reload and expect No dirty rooms. Override with [] to check
  No rooms found plus three empty group messages. These are controlled browser
  checks, not database edits. Remove all overrides/blocking and throttling, then
  reload and confirm the actual API response again.

## Historical Phase 2 acceptance checklist

Phase 2 was verified by the developer (11 frontend tests, 18 backend tests,
build, live integration and mobile checks). The NOT RUN cells below now refer
to rerunning these checks after Phase 3 changes; the current report is PHASE3.md.

| Checks | Expected | Actual |
| --- | --- | --- |
| 2.1 | Each API room appears once, grouped and sorted | NOT RUN |
| 2.2 | Selected room status and matching tasks; working return path | NOT RUN |
| 2.3 | Loading clears on success | NOT RUN |
| 2.4 | Empty groups and no-task state clearly identified | NOT RUN |
| 2.5 | Failure distinct from empty results; retry available | NOT RUN |
| 2.extra1 | Late success/failure cannot overwrite a newer selection | NOT RUN |
| 2.extra2 | Retry restores board without duplicates | NOT RUN |
| Additional UI cases | Empty board, detail errors/retry, live detail status, focus return | NOT RUN |
| TypeScript and Vite build | Successful build | NOT RUN |
| Phase 1: 1.1–1.3, 1.extra1–1.extra3 and existing extra checks | All 18 regression cases pass | NOT RUN |
| Narrow viewport, phone, keyboard and live API checks | Readable, usable, no horizontal scrolling or hover dependency | NOT RUN |

Phase 3 status: Completed and Verified from developer-reported results. Current
Phase 4 checks are NOT RUN; see ../PHASE4.md. Room details refresh on selection
and after staff actions.
