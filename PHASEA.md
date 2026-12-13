# Optional Phase A — Booking updates

1. **Status: Awaiting verification.** Implementation and static review are complete.
   The agent has executed no shell commands, tests, imports, database setup or UI
   checks. Developer reported a backend run of **156 passed, 1 failed, 1 warning**.
   The failure compared timestamp strings for the same instant with different UTC
   offsets. The assertion now compares aware datetimes; the corrected run is
   **NOT RUN**, pending developer execution. Existing
   reports contain historical core passes and outstanding manual checks; full
   current Phases 1–5 combined verification has not been supplied in this thread.

2. **Features.** Streaming JSONL import in delivery order, field and room validation,
   per-line diagnostics, globally unique event IDs, atomic outcome/state changes,
   per-room timestamp ordering, stale/equal-event handling and cleaning reuse.
   Your confirmed rules are implemented: first applied wins at equal instants;
   check-in preserves pending cleaning tasks and assignments.

3. **Files.** Modified: backend/app/models.py, backend/app/database.py,
   backend/app/main.py, backend/README.md. Created: backend/app/cleaning.py,
   backend/app/booking_input.py, backend/app/booking.py,
   backend/app/import_bookings.py, backend/events.jsonl,
   backend/tests/test_booking_input.py, backend/tests/test_phase_a.py, PHASEA.md.
   Existing working-tree content was used directly. AGENTS.md, PRD, frontend,
   dependency files and previous tests were not changed.

4. **Implementation.** Each valid delivery uses a separate SQLAlchemy transaction.
   SELECT FOR UPDATE on the room serializes timestamp checks with booking imports
   and existing staff actions. PostgreSQL TIMESTAMPTZ and UTC normalization compare
   instants. The booking_events primary key globally deduplicates event_id using
   INSERT ON CONFLICT DO NOTHING. The outcome, room timestamp/status and cleaning
   changes commit together. Duplicate delivery creates no second record and makes
   no room/task changes, even if the ID is redelivered with different valid data.
   Older timestamps record stale; equal timestamps record ignored, including
   same-type events with different IDs. Neither changes the applied timestamp.
   Newer checkout marks dirty and reuses or creates a pending cleaning task through
   the shared Phase 3 helper. Newer check-in marks occupied without modifying tasks.
   Staff checkout retains its occupied-state requirement. Booking checkout follows
   the explicitly requested newer-event rule even if current status is dirty/ready.

   Existing initialize_database creates booking_events and adds nullable
   rooms.latest_booking_at without rewriting rooms or tasks. Existing rooms start
   with no booking watermark. Staff actions do not change the booking watermark.
   Complete schema initialization once before imports; the CLI deliberately does
   not run concurrent startup DDL or seed rooms itself.

   Input follows the sample contract: room is a decimal room-number string;
   occurred_at is an ISO 8601 timestamp string with an offset. IDs are opaque and
   are not trimmed. Extra fields and blank lines are invalid. Invalid lines report
   a line number/reason and processing continues, with exit status 1. Valid preceding
   and following events commit independently. Database errors stop the import with
   a safe line diagnostic, roll back the current event and return 1. Replay after
   fixing the failure. No new dependencies are required.

5. **Commands and prerequisites.** Developer executes everything below. Use the
   existing Python 3.10+ backend .venv, installed requirements-dev.txt dependencies
   and existing PostgreSQL server. Retain privately configured DATABASE_URL and a
   separate POSTGRES_TEST_URL. Never paste URLs, passwords or keys. Stop on the
   first error, failed test, skipped required check or collection error. If existing
   dependencies are missing, install with python -m pip install -r requirements-dev.txt
   from backend in the existing environment before running tests.

   Run the acceptance replay and all backend regressions in order:

   ```bash
   cd '/home/shushank/Videos/Housekeeping board/backend'
   source .venv/bin/activate
   python -m pytest -q -s tests/test_phase_a.py::test_sample_file_and_replay
   python -m pytest -q
   ```

   The existing fixture refuses setup if either URL is missing, DB names match,
   connections fail or actual database identity cannot confirm isolation. It
   creates/removes only a randomly named schema in the dedicated test database.
   The acceptance test initializes fresh rooms without modifying existing test
   public tables or application data. It imports the exact events.jsonl file twice
   and prints observed JSON summaries for each run. CLI tests also exercise main
   with a file path against the same isolated fixture engine.

   For the current combined core regression, also run the existing frontend suite
   and build without changing the frontend:

   ```bash
   cd '/home/shushank/Videos/Housekeeping board/frontend'
   npm test
   npm run build
   ```

   Exact importer command, from backend with DATABASE_URL pointing at the intended
   already initialized database:

   ```bash
   python -m app.import_bookings ./events.jsonl
   ```

   It needs no running HTTP server. For another file substitute its path. Perform
   sample verification through pytest above; do not run this sample command against
   existing application data to manufacture the test starting state. The importer
   reads DATABASE_URL; POSTGRES_TEST_URL is used by the safe pytest fixture.

   Application startup/schema upgrade, only after the tests pass: check listeners,
   reuse suitable project processes and restart only this project's backend in its
   owning terminal. Leave unfamiliar listeners running. If 8000 is occupied by an
   unrelated process, choose a free port and substitute consistently.

   ```bash
   cd '/home/shushank/Videos/Housekeeping board/backend'
   source .venv/bin/activate
   ss -ltnp 'sport = :8000 or sport = :5173'
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

   Keep existing private Gemini settings and hotel timezone for guest regressions.
   Startup applies the additive schema change and preserves existing data. No new
   frontend startup or configuration is required; reuse the existing frontend.

6. **Acceptance and regression results.** Expected outcomes are not observations.

   | Check | Expected | Actual |
   | --- | --- | --- |
   | A.1, first two deliveries | 101 dirty, exactly one pending cleaning task | PASS — developer backend run; printed sample summaries not supplied |
   | A.2, complete first import | 102 occupied, zero tasks; e3 stale; three event records | PASS — developer backend run; printed sample summaries not supplied |
   | A.extra1, complete replay | Same room statuses, task contents/counts and three event records | PASS — developer backend run; printed sample summaries not supplied |
   | Validation | Invalid fields/unknown rooms rejected with line/reason; no invalid record | PASS — developer backend run; printed sample summaries not supplied |
   | Timestamp offsets/ties | Compare actual instants; equal events ignored; first applied persists | PASS — developer backend run; printed sample summaries not supplied |
   | Pending cleaning on check-in | Occupied, existing task pending, same assignment and guest tasks | PASS — developer backend run; printed sample summaries not supplied |
   | Atomic failure/retry | No partial ID/status/task/watermark; failed event can be replayed | PASS — developer backend run; printed sample summaries not supplied |
   | Concurrent imports and IDs | One ID record and needed cleaning task only | PASS — developer backend run; printed sample summaries not supplied |
   | Concurrent same-room order | Locked timestamp check preserves latest applied state | FAILED timestamp text assertion; aware-datetime fix awaiting rerun |
   | Additive upgrade/restart | Saved room status, task ID/content and assignment survive | PASS — developer backend run; printed sample summaries not supplied |
   | Phase 1–5 backend and existing extra regressions | Full suite passes; Phase 3 locking/rollback unchanged | FAILED run — 156 passed, 1 timestamp assertion failed; rerun pending |
   | Existing frontend suite/build | Pass; frontend untouched | NOT RUN — no results supplied |

   Expected sample summaries after both first import and replay: 101 dirty with
   one cleaning task, 102 occupied with zero cleaning tasks, three processed-event
   records and e3 outcome stale. First delivery outcomes: applied, duplicate,
   applied, stale. Replay outcomes: duplicate four times.

7. **Counts.** Developer-reported backend result: **156 passed, 1 failed**, one
   Starlette TestClient/HTTPX deprecation warning. The failed assertion compared
   2027-01-10T16:30:00+05:30 with 2027-01-10T11:00:00+00:00 as strings; both are the
   same instant. Changed only that assertion to compare timezone-aware datetimes,
   preserving the expected timestamp. No application/database behavior changed.
   Inspected the remaining Phase A timestamp assertions: the others compare
   snapshots within the same environment or already compare aware datetimes.
   No dependency changes were made for the warning.

   Corrected targeted/full reruns, frontend suite/build and unreported manual checks
   remain **NOT RUN**. Run from backend in the existing .venv with both private URLs:

   ```bash
   python -m pytest -q tests/test_phase_a.py::test_concurrent_newer_and_older_same_room
   python -m pytest -q
   ```

   Stop on an error. Expected: targeted case passes and all 157 backend cases pass
   if collection is unchanged. Share the summaries and redacted errors only.

8. **Manual verification.** No new UI is introduced. Compare saved room/task data
   before and after normal backend startup to confirm preservation, without resetting
   records. Refresh the existing board and inspect matching room details. Recheck
   staff checkout → assign → clean, preserving a guest task, against fictional data
   in an appropriate environment. Carry forward outstanding core phone/guest/review
   manual checks; unreported historical checks are not assumed passed. PostgreSQL
   acceptance of the exact booking file is the isolated printed test above.

9. **Limitations.** The corrected backend rerun and complete current core manual
   acceptance remain pending. An occupied room may retain pending cleaning after check-in by
   your decision; existing staff cleaning controls remain restricted to dirty rooms.
   No frontend action was added to complete cleaning while occupied. Same-instant
   winner under concurrent imports is the transaction that first applies the event.
   Malformed file encoding or I/O failure stops import; prior commits remain.

10. **Deviations.** No intended product deviation. Tie and pending-cleaning behavior
    use your explicit decisions. Phase B, external integrations, deployment and
    frontend changes are outside this implementation. No next phase starts without
    your approval.
