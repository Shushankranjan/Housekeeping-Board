# Phase 4 completion and verification report

## 1. Requested phase and status

Phase 3: **Completed and Verified**, based on developer-reported backend 40/40,
frontend 21/21, production build and all manual acceptance checks, including
ordinary task preservation after cleaning.

Phase 4: **Awaiting verification** of the mobile cleaner-menu correction.

Developer-reported automated results before this CSS correction: backend **60/60
passed**, frontend **28/28 passed**, production build **passed**. These are reported
execution results, not agent-run checks. Automated model edge cases use controlled
responses; they do not represent real Gemini calls.

Developer-reported manual results: real Gemini integration, multiple intents,
quantity preservation, date-specific cleaning preferences, room isolation,
ambiguous-request handling and persistence after backend restart **passed**.
Mobile functionality passed except the cleaner options menu overflow. The developer
clarified that **only the opened options menu overflows; the closed field fits**.
The developer reports this on every tested phone, with no desktop issue. The reported mobile layout check
therefore failed before this correction. Post-correction checks are **NOT RUN**.
The agent has not executed terminal commands. Phase 5 has not begun.

## 2. Features implemented

- Guest entry at /guest, linked from the board. A room number and text request,
  selected-room display, saving controls, safe errors and receipt confirmation.
- Backend rejection of blank messages and unknown rooms before model calls.
- Original message, validated room, hotel local date, timezone and receipt timestamp
  saved before Gemini. Original whitespace is preserved.
- Backend-only Gemini REST call with structured JSON output and Pydantic validation.
- Atomic pending task/note creation. Explicit quantity/timing are kept in the item
  description; absent quantity stays absent. Room association comes from the saved
  original, never from model output. Additional model fields are rejected.
- Room-specific active notes with date and timezone labels. A today-only note is
  retained in storage but excluded by the API on any other hotel date.
- Uncertain, malformed or failed interpretation creates no items and retains the
  original. Entire mixed-certainty requests are retained together. No review UI.

## 3. Files created or modified

Created: backend/app/guest_requests.py, backend/tests/test_phase4.py,
frontend/src/GuestRequest.tsx, frontend/src/RoomNotes.tsx,
frontend/src/Phase4.test.tsx and PHASE4.md.

Modified: backend/app/models.py, backend/app/schemas.py, backend/app/main.py,
backend/requirements.txt, backend/requirements-dev.txt, backend/.env.example,
backend/README.md, frontend/src/App.tsx, frontend/src/api.ts,
frontend/src/styles.css, frontend/src/App.test.tsx, frontend/README.md, PHASE3.md.

AGENTS.md and Butler-Housekeeping-PRD.md were not modified.

The mobile follow-up modifies frontend/src/styles.css, frontend/src/App.tsx and
PHASE4.md only. The component change shortens/hides the disabled placeholder;
assignment handlers are unchanged. No backend, database, Gemini, dependency or
test changes are included.

## 4. How it works

POST /guest-requests accepts room_number and message. It commits a GuestRequest in
processing state in a short transaction, then contacts Gemini without a database
transaction held open. A second transaction saves all validated tasks/notes and
marks the original processed. Model uncertainty, provider/configuration failures,
or invalid output mark the original review with no items. A failed item write
rolls back all items and leaves the saved original processing for Phase 5.
A saved original gets a 201 receipt without a fulfilment promise, including when
interpretation fails. A failed original write returns the existing safe 503.

GET /rooms/{number}/notes returns local_date, timezone and notes active for that
room on the configured local date. Notes are separate from tasks. Generated tasks
use the existing request kind and pending status. No room status or cleaning-task
status is changed by guest interpretation. Existing staff action routes are retained.

Startup creates the two new tables using the existing additive initialization.
No existing table data is reset. HTTPX moves from test-only to declared runtime
dependency; no Gemini SDK, frontend dependency or migration framework is added.

REST reference checked: https://aistudio.google.com/api-reference/generate-content

## 5. Developer commands

Run on Fedora in order. **Stop on any error**, including dependency installation,
collection errors, failed tests or failed startup. Share summaries and redacted
errors only; never paste URLs containing credentials, keys or environment dumps.

Prerequisites: existing PostgreSQL server, separate application and dedicated test
databases, Python 3.10+, existing backend .venv, Node 22.12+, existing frontend
dependencies, and a Gemini key/model available under your free quota. No Docker,
second database server, deployment or paid service is required. Do not enable
billing for this phase. GEMINI_MODEL is explicit rather than assuming an available
model; choose a model supporting generateContent structured JSON output.

Backend dependencies and full regressions:

~~~bash
cd '/home/shushank/Videos/Housekeeping board/backend'
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
~~~

Use the existing DATABASE_URL and POSTGRES_TEST_URL in this terminal. If unset,
enter privately:

~~~bash
read -rsp 'Application PostgreSQL URL: ' DATABASE_URL
echo
export DATABASE_URL
read -rsp 'Dedicated test PostgreSQL URL: ' POSTGRES_TEST_URL
echo
export POSTGRES_TEST_URL
~~~

Never use the application database for POSTGRES_TEST_URL. The unchanged fixture
refuses setup if either URL is absent, database names match, a connection fails,
or actual database identity cannot be confirmed as separate. Only random schemas
in the dedicated test database are created/dropped, never application records.

~~~bash
python -m pytest -q
~~~

Expected: **60 passed**: 40 existing cases plus 20 Phase 4 cases. The new cases use
real isolated PostgreSQL and controlled Gemini responses (including an HTTPX mock
transport for the wire contract). They make no real Gemini call and need no key.

Frontend regressions and build:

~~~bash
cd '/home/shushank/Videos/Housekeeping board/frontend'
npm test
npm run build
~~~

Expected: **28 passed**: 21 existing cases plus 7 Phase 4 cases; TypeScript and Vite
build succeed. The existing test assertions remain; existing Fetch fixtures now
also answer the notes endpoint. Frontend tests use controlled HTTP responses.
If dependencies are absent, run npm ci using the existing unchanged lockfile first.

Check listeners before starting services:

~~~bash
ss -ltnp 'sport = :8000 or sport = :5173'
~~~

Reuse this project's running services. Restart its backend in its own terminal
with Ctrl+C to load the new code/environment. Leave unfamiliar services alone;
choose free ports and substitute below if needed. The application database role
needs creation privileges for the new tables; no data reset is required.

Backend terminal, with DATABASE_URL already configured privately:

~~~bash
cd '/home/shushank/Videos/Housekeeping board/backend'
source .venv/bin/activate
read -rsp 'Gemini API key: ' GEMINI_API_KEY
echo
export GEMINI_API_KEY
read -rp 'Available free-quota Gemini model ID: ' GEMINI_MODEL
export GEMINI_MODEL
export HOTEL_TIMEZONE=Asia/Kolkata
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

Expected: startup succeeds, existing records survive, new routes appear at
http://127.0.0.1:8000/docs. Invalid HOTEL_TIMEZONE fails startup; missing key/model
preserves submissions without interpreted items, so it cannot pass real acceptance.
The example env file is documentation and is not automatically loaded.

Frontend terminal:

~~~bash
cd '/home/shushank/Videos/Housekeeping board/frontend'
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev -- --host 127.0.0.1 --port 5173
~~~

Expected: board at http://127.0.0.1:5173 and guest page at
http://127.0.0.1:5173/guest. For a physical phone on the same trusted LAN, use
--host 0.0.0.0 for Vite and open the computer's LAN address on port 5173. Keep the
API on loopback behind Vite's proxy. Do not disable the firewall. Record a blocked
physical-phone check separately if LAN access is unavailable.

## 6–8. Acceptance, expected/actual results and manual steps

Use fictional demo data and real Gemini for 4.1–4.3. Keep the staff board and
/guest in separate tabs. Refresh or reopen room details after a guest submission;
there is no polling requirement. Existing edits are preserved: do not assume 103
is still occupied. If it is no longer occupied, report that prerequisite; do not
reset application data or add an unrequested check-in endpoint.

| PRD/check | Action and expected result | Actual |
| --- | --- | --- |
| 4.1 | From /guest select occupied 103; confirm selected room before sending Extra towels. Receipt names 103. Refresh the board/open 103: one pending towel task. Verify the real provider path, not a test fixture. | PASS — developer-reported manual verification |
| 4.2 | Submit Can I have extra towels, and please skip cleaning today. One towel task and a separate skip-cleaning note appear in that room; no invented quantity, room/cleaning status unchanged. Note date equals hotel local date, timezone Asia/Kolkata. Count items added by this message separately from the earlier towel request. | NOT RUN |
| 4.3 | Refresh both pages and restart the API. Items remain only on 103; inspect 101 and another room. Guest entry remains available. | NOT RUN |
| 4.extra1 | Blank/whitespace request and unknown room: validation error; no model call or generated items. Automated test also checks no original is saved. | NOT RUN |
| 4.extra2 | Controlled model output includes room_number=101: rejected entirely; original remains associated with 103; no items written to either room. | NOT RUN |
| 4.extra3 | Automated test advances hotel local date: today-only note disappears from active notes while stored note remains. On the following real local date reopen/refresh 103 to confirm UI behaviour. | NOT RUN |
| Atomic/failure checks | Controlled uncertainty, invalid item, invented quantity/timing, timeout, HTTP failure, bad JSON and failed item write retain original with no partial items. Failed original write makes no provider call. | NOT RUN |
| Guest UI | At 320px/375px and on phone: room selection/message readable, no horizontal scrolling, controls disabled while sending, receipt visible. Keyboard labels/focus usable. | NOT RUN |
| Guest errors | Block /api/guest-requests, submit, unblock: safe error and retained input. Network uncertainty does not claim the message was lost. Unknown room gives a specific safe error. | NOT RUN |
| Notes errors | Block /api/rooms/103/notes and open 103: notes error distinct from empty notes, tasks and staff actions remain visible. Unblock and Retry notes: correct room/date/notes. | NOT RUN |
| Room switching | Throttle notes, open 101 then 103: no previous room's notes appear in 103. Room notes/text render as plain text. | NOT RUN |
| Phases 1–3 regression | All 40 previous backend and 21 frontend cases pass. Repeat board grouping, details/loading/error/retry, mobile checkout → assignment → cleaning and refresh persistence. An ordinary/generated towel request remains pending after cleaning. | NOT RUN |
| Build/secret check | Production build passes. Browser network shows only calls to this backend, no Gemini key/provider call; no key in frontend source or environment. | NOT RUN |

Before correction: automated **60/60 backend and 28/28 frontend PASS**, build PASS,
and the manual results listed above PASS. Known failure: opened native cleaner
options menu on mobile. After correction: automated rerun, build, desktop comparison
and the four-width/device layout matrix are **NOT RUN** (developer executes them).
Unreported manual checks remain explicitly unconfirmed rather than assumed passed.
A collection error counts as a failed run.

## 9–10. Assumptions, limitations and PRD deviations

- Demo timezone: Asia/Kolkata, configurable through HOTEL_TIMEZONE. The submission's
  hotel date anchors today even if processing crosses midnight. Active notes are
  recalculated on reads; an already open page refreshes on reopening/reloading.
- Model ID is required through GEMINI_MODEL so an unavailable or billable default
  is not silently chosen. Key/model remain server-only. Real integration has passed according to the
  developer; retain the verified model configuration.
- Explicit quantity/timing are stored as labelled description text to preserve the
  existing task response contract. Pydantic checks structure and exact source
  excerpts; it cannot prove the semantic correctness of every model description.
- Processing runs during submission with a bounded HTTP timeout and no automatic
  provider retries. Originals survive interruption; a lost browser response can
  leave receipt uncertain. No retry queue or duplicate-submission protocol added.
- Staff review indicators/screens and original-message discovery belong to Phase 5
  and are intentionally absent. Originals are retained in PostgreSQL for that phase.
- No intended PRD deviations. No Phase 5, optional goals, deployment or UI redesign.

Stop at Phase 4. Await developer verification and explicit approval for later work.


## Mobile cleaner-menu follow-up

### Diagnosis and minimal correction

The selector is a real HTML select inside a label inside .cleaner-picker, which is
a flex item in .room-actions. Previously the picker was auto-sized, with only
min-width: 0; the select had max-width: 100% but no definite width. This is a
potential containing-width weakness, not proof of page overflow. The developer's
clarification identifies the observed failure as the **opened browser-native
options popup**, not the closed select or its parent. Native popup positioning
is controlled by the browser/OS and cannot be measured or forced by DOM CSS alone.

The minimal CSS correction gives .cleaner-picker a full row (flex-basis: 100%)
and max-width: 100% below 48rem, then gives its select width: 100% and min-width: 0.
This supplies a definite, viewport-bounded anchor to the native popup and removes
content-based sizing from the mobile control. Existing card padding remains.
The rules cover 320, 375, 390 and 430 CSS-pixel widths. At 48rem and above the
existing desktop sizing/layout rules are unchanged. Native select behaviour,
keyboard access, actual cleaner choices and save handlers remain unchanged.

The disabled placeholder was the longest option text (Choose a cleaner). It is
now the short text Choose and carries the hidden attribute, so supporting native
pickers omit the prompt from their opened list; if a picker still displays it,
the fallback text is shorter. The visible Cleaner label still identifies the
field, the empty value remains disabled, and no cleaner is selected automatically.
This removes unnecessary placeholder width without replacing the native control.
The developer reports the problem across phones, with desktop unaffected.

These changes are pending native-browser verification, **not a confirmed
native-popup fix**. No overflow-x: hidden, clipping, custom dropdown,
dependency or redesign was added. If only the native popup still overflows while
the DOM fits, report the browser/OS; do not add page-overflow hiding as a workaround.

### Commands and expected results after correction

Prerequisites: existing frontend dependencies and Node 22.12+. Use the existing
backend service and data; it needs no restart or schema changes for this fix.
Stop on any command error and share redacted errors and summaries.

~~~bash
cd '/home/shushank/Videos/Housekeeping board/frontend'
npm test
npm run build
ss -ltnp 'sport = :5173'
~~~

Expected: **28 frontend tests pass** and production build succeeds. Both are
**NOT RUN after correction**. The jsdom suite verifies assignment behaviour,
saving/error handling and persistence reads; it cannot verify CSS geometry or
OS-native menus. No tests were added that pretend to verify those behaviours.
Backend **60/60** remains the reported baseline; no backend rerun is necessary
for this frontend presentation-only change.

Reuse this project's existing Vite process and reload the page to load the CSS.
If not running and port 5173 is free, use:

~~~bash
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev -- --host 127.0.0.1 --port 5173
~~~

For an existing trusted-LAN phone setup, retain its host binding (0.0.0.0 if used).
Do not stop unfamiliar listeners. If another service occupies 5173, choose a free
port and use it in both the command and browser address.

### Manual retest matrix (all NOT RUN after correction)

1. At **320px, 375px, 390px and 430px** viewport widths, reload and open a dirty
   room. Confirm the closed select, label, action button and room card fit with
   no horizontal page scrolling. The cleaner picker now occupies its own row.
2. Confirm the closed empty field reads Choose under the Cleaner label. Open the
   options menu: only actual cleaners should be offered where hidden options are
   supported; any displayed placeholder must use the short text. Select a cleaner,
   reopen it with a cleaner already
   selected, and cancel it. All options must be reachable and the menu must stay
   usable inside the device display. Record each width separately.
3. Repeat on the originally affected physical phone/browser. Desktop device
   emulation does not reproduce every OS-native picker. Record OS/browser and
   whether the overflow is the DOM control or only its native popup.
4. Select a different cleaner: confirm saving disables the control, saved name
   appears, and refresh/reopening preserves the assignment for this room only
   (PRD **3.2**). Repeat with a failed assignment and confirm the prior value/error.
5. Check **768px and 1024px**: original desktop arrangement/appearance and keyboard
   selection still work. Verify the full phone workflow remains usable (**3.4**)
   and no horizontal scrolling returns (Phase 2 narrow-screen requirement).

For diagnosis only, DevTools can inspect bounding boxes of .room-actions,
.cleaner-picker, its label and select and compare the page's scrollWidth with
clientWidth before/after opening. A native popup can overflow the screen without
changing these DOM measurements. Record the visual popup result separately.

### Outstanding acceptance evidence

- Required: corrected mobile cleaner popup/control retest at all four requested
  widths, the affected native browser, desktop comparison, frontend tests/build.
- PRD **4.1–4.3**: developer-reported real/manual checks passed; **4.extra1–4.extra3**
  have passing automated coverage in the reported backend run. The report does
  not assume that 'date-specific preferences passed' included physically viewing
  the note on the following local date; confirm that UI observation if not already
  covered. Controlled next-date backend behaviour is already tested and passed.
- Separate manual error/retry, rapid-room-switch and credential/network inspection
  rows remain unconfirmed where no specific result was supplied. Do not treat
  these as newly observed failures or claim they passed from the unit tests.
- Phase 5 staff review UI is outside this phase and has not begun.

No PRD deviations are introduced. Await developer results before marking Phase 4
Completed and Verified.
