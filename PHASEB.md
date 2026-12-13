# Optional Phase B — Arrival priority

Status: **Awaiting verification**. File inspection and static review completed. No
terminal commands, tests, builds, application startup or database changes were run
by the agent, as required by AGENTS.md. All execution checks below are **NOT RUN**
(pending developer results). Historical Phase A/core results are not current
combined regression evidence.

## Changes and implementation

Modified:
- backend/app/models.py — nullable expected_arrival_date (PostgreSQL DATE).
- backend/app/database.py — existing additive, schema-qualified ALTER TABLE mechanism;
  fictional dates only on INSERT of missing rooms (108 today, 101 tomorrow).
- backend/app/schemas.py — arrival date in room responses; hotel-date response.
- backend/app/main.py — GET /hotel-date, calls the Phase 4 hotel_today helper on each
  request, with Cache-Control: no-store. Default timezone remains Asia/Kolkata.
- frontend/src/api.ts — date field and hotel-date Fetch function.
- frontend/src/App.tsx — load rooms and hotel date together; fail/retry if either
  read fails. Filter by existing status, then today-first, then room number.
- backend/tests/test_phase3.py — preserve the full checkout response assertion,
  including the added arrival date and its unchanged value.
- frontend/src/App.test.tsx, Phase4.test.tsx, Phase5.test.tsx, Phase55.test.tsx,
  TaskCompletion.test.tsx — supply the new hotel-date read in controlled fixtures.

Created:
- backend/tests/test_phase_b.py — additive upgrade, seed/restart preservation,
  API date contract, Kolkata midnight boundary and unchanged room/task snapshots.
- frontend/src/PhaseB.test.tsx — exact requested next-date reload example, today
  ties in each group, past/missing dates, group isolation and date-load recovery.
- PHASEB.md — this verification guide.

The existing /rooms endpoint keeps room-number order. The frontend comparator only
sorts a filtered array and does not write data. No existing expected-arrival data
source was found; Phase A occurred_at represents historical events and is not used
as an expected arrival. Existing rooms receive NULL on upgrade. Startup never fills
existing NULL values or changes dates already stored. The TypeScript field is
optional to support existing undated room fixtures; API responses include null.
No dependencies added. Phase A behavior, scheduling and integrations unchanged.
No PRD deviations. Date editing is a developer demo operation, not a new UI flow.

## Developer commands

Prerequisites: existing Python backend .venv with requirements-dev.txt installed,
existing PostgreSQL service, privately configured DATABASE_URL and a dedicated
POSTGRES_TEST_URL with a different database name. Existing test fixture checks real
database identities before creating/removing a random test schema. Do not use the
application database for tests. Node >=22.12 and existing frontend dependencies.
If dependencies are missing, use python -m pip install -r requirements-dev.txt in
backend, or npm ci in frontend. No new packages are required.

Run in order; stop on any error, failed test, collection error or skipped required
check. Share only summaries and redacted errors, never URLs, keys or passwords.

~~~bash
cd '/home/shushank/Videos/Housekeeping board/backend'
source .venv/bin/activate
python -m pytest -q tests/test_phase_b.py
python -m pytest -q
cd '/home/shushank/Videos/Housekeeping board/frontend'
npm test -- src/PhaseB.test.tsx
npm test
npm run build
~~~

Expected: three new backend cases and six new frontend cases pass; full backend
and frontend regressions pass and TypeScript/Vite build succeeds. No actual pass
counts are claimed. Full suites include core and Phase A checks.

Check listeners before startup. Reuse the existing frontend if suitable; restart
only this project's backend in its owning terminal to load code and apply the
additive schema change. Leave unrelated listeners running. If needed select free
ports and substitute consistently.

~~~bash
cd '/home/shushank/Videos/Housekeeping board/backend'
source .venv/bin/activate
ss -ltnp 'sport = :8000 or sport = :5173'
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

Keep the backend running. In a separate terminal, if Vite is not already running:

~~~bash
cd '/home/shushank/Videos/Housekeeping board/frontend'
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev -- --host 127.0.0.1 --port 5173
~~~

Expected: startup preserves rooms/tasks and adds the nullable column; the board
at http://127.0.0.1:5173 loads from the existing PostgreSQL application database.
The existing HOTEL_TIMEZONE configuration defaults to Asia/Kolkata; keep it the
same for Phase 4 and B. There is no production date override.

## Demo dates on existing rooms

After successful startup/schema upgrade, run the following from backend in the
existing environment with DATABASE_URL pointing at the intended fictional demo
database. This intentionally edits ONLY the arrival dates of three already Dirty
rooms. It prints their prior dates for your reference. It does not set statuses,
create/complete tasks, or assign cleaners. If fewer than three Dirty rooms exist,
it stops without writing; choose three rooms in another shared group by changing
status_filter, or prepare fictional rooms using the existing staff workflow.

It uses 101, 104, 108 if all are Dirty, otherwise the first three Dirty rooms in
room-number order. Low number gets tomorrow, middle gets NULL, high gets today.
Other rooms' existing arrival dates are preserved, so compare the selected three's
relative order; other arrivals today can also appear ahead of ordinary rooms.

~~~bash
cd '/home/shushank/Videos/Housekeeping board/backend'
source .venv/bin/activate
python - <<'PY'
from datetime import timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import application_engine
from app.guest_requests import hotel_today, hotel_timezone
from app.models import Room

engine = application_engine()
try:
    with Session(engine) as session, session.begin():
        status_filter = "dirty"
        rooms = session.scalars(select(Room).where(Room.status == status_filter)
                                .order_by(Room.number).with_for_update()).all()
        by_number = {room.number: room for room in rooms}
        chosen = ([by_number[n] for n in (101, 104, 108)]
                  if all(n in by_number for n in (101, 104, 108)) else rooms[:3])
        if len(chosen) != 3:
            raise SystemExit("Need three rooms in the same group; no dates changed.")
        today = hotel_today()
        print("Hotel date:", today, str(hotel_timezone()))
        print("Prior dates:", [(r.number, str(r.expected_arrival_date)) for r in chosen])
        low, middle, high = chosen
        low.expected_arrival_date = today + timedelta(days=1)
        middle.expected_arrival_date = None
        high.expected_arrival_date = today
        print("Today relative order:", [high.number, low.number, middle.number])
        print("Next day relative order:", [low.number, middle.number, high.number])
finally:
    engine.dispose()
PY
~~~

Dates are not refreshed automatically on restart: rerun this intentional demo
setup only when you want new fictional dates. To test a today tie, set the low
room's expected_arrival_date to today instead of today + timedelta(days=1) in the
same snippet. Low must appear before high; middle remains ordinary.

## Acceptance and regression report

| IDs/check | Expected | Actual |
| --- | --- | --- |
| B.1 | Same-group today before tomorrow and NULL: 108,101,104 | NOT RUN — pending developer |
| B.extra1 | New local date on reload: 101,104,108; same statuses/tasks/cleaner | NOT RUN — pending developer |
| Additional ties | Two today arrivals ordered by number in all three groups | NOT RUN — pending developer |
| Additional ordinary dates | Tomorrow, past, NULL and absent dates ordered by number | NOT RUN — pending developer |
| Additional hotel midnight | UTC 18:29 to 18:30 crosses midnight in Kolkata; new date returned | NOT RUN — pending developer |
| Upgrade/restart (1.extra3) | Existing rooms, nulls, stored dates and assignments survive | NOT RUN — pending developer |
| Core 1–5, Phase A, existing extra checks | Full suites pass; no workflow regressions | NOT RUN — pending developer |
| TypeScript/Vite build | Successful build | NOT RUN — pending developer |
| Live/mobile checks | API-backed ordering, details and staff actions persist | NOT RUN — pending developer |

Passed: no newly observed test passes. Failed: no new run. All automated and
manual checks are NOT RUN. Controlled clock/Fetch tests do not establish live
browser/database integration. Prior outstanding Phase A rerun and core manual
checks remain pending; no phase is newly marked Verified.

## Manual verification

1. In /docs compare GET /hotel-date to today's date in Asia/Kolkata. Compare
   GET /rooms arrival dates to the demo output. Capture GET /rooms and GET /tasks
   before reloading; include task IDs, kind, status, description and cleaner.
2. Open the board at 320px and 375px widths and on a phone. All rooms must appear
   once in the same status groups, today arrivals first, numbers ascending within
   both tiers. Check the three chosen rooms' relative order against printed output.
   For 101,104,108 Dirty the order is 108,101,104. Check details and Ben/other saved
   cleaner assignment without clicking staff mutation actions.
3. Restart the backend and reload. Dates, statuses, tasks and assignments must
   match the captured API data. Confirm existing stored nulls stay null.
4. The automated frontend reload test changes the mocked server date to tomorrow,
   unmounts/remounts the real board and expects 101,104,108. For a controlled browser
   check use DevTools Local Overrides for /api/hotel-date, keep timezone unchanged,
   change ONLY local_date to tomorrow, then reload. Label this a simulated date
   check; compare /rooms and /tasks before/after. Remove the override afterward.
   Changing the browser clock alone should not affect the hotel date.
5. Verify a same-day tie using the modified demo setup above; both today rooms
   must appear by number. Past arrivals remain ordinary. Remove overrides and
   verify the live date response again. Optionally observe a real local-midnight
   reload; no need to change the OS clock.
6. Block /api/hotel-date, reload, expect a board load error. Unblock and Retry;
   correct groups/order return. Repeat existing core guest request/review, phone
   checkout/assignment/cleaning and refresh checks using fictional rooms, retaining
   the previous Phase 1–5 reports as the detailed manual checklists.

Known limitations: ordering refreshes on board load/retry, not continuously at
midnight while a board stays open. No arrival-date editor or integrations are
included. Live verification is pending developer execution. Work stops at B.
