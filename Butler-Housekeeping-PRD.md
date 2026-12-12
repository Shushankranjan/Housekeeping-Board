# Housekeeping board
## Product requirements document · Butler AI engineering internship

[Original exercise](https://heybutler.io/join/intern-exercise)

Give hotel staff a phone-friendly board for tracking room status and managing cleaning work. Guests can type requests. An LLM turns those requests into room-specific tasks or notes, with staff review when the system cannot interpret them reliably.

**Technology.** Any language or framework is acceptable. Butler prefers Python for the back end.

**Project database.** Use PostgreSQL with SQLAlchemy from Phase 1 through deployment. Read the connection URL from the DATABASE_URL environment variable.

**Testing workflow.** The phases and tests below are a suggested implementation order. After each phase, record the actual outcome and mark each test Pass or Fail. Duplicate the blank row to add cases. Fix failures and rerun affected tests before continuing. Keep a few useful automated tests in the codebase.

### How to use this PRD

The numbered tests and submission checklist come from the supplied PRD. The implementation details and additional checks below describe project decisions. Suggested defaults can be adjusted without changing the required outcomes. Work on one approved phase at a time.

Use Python, FastAPI and Pydantic for the API, React with TypeScript, Vite, plain CSS and native Fetch for the interface, and Gemini for interpreting requests. Keep credentials on the server. Use pytest and FastAPI TestClient with an isolated PostgreSQL test database. Never reset application data during tests.

The developer runs terminal commands. Provide the commands and expected results, then record actual results only after receiving evidence. Leave unexecuted checks marked **Not run**. Rerun earlier tests affected by changes. Report results separately if the PRD is read-only.

## Phase 1 · Room and task API

Store rooms and tasks through a simple API. Seed ten fictional rooms including 101, 102 and 103. Use clear operation names, sensible validation and helpful errors.

### Implementation details

- Give each room a unique number and one status from `occupied`, `dirty` or `ready`. A room can have many tasks. Each task belongs to one existing room.
- Suggested first-run seed for a reproducible demo: 101–104 occupied, 105–107 dirty and 108–110 ready. Insert missing rooms only. Restarting must preserve edits and existing tasks.
- Store a generated task ID, room number, nonblank description and status. New tasks default to `pending`. The other valid status is `completed`.
- Validate input before writing. Return a helpful error that identifies the missing room or task. Reject an invalid request without creating a partial record.

### API contract

| Operation | Successful result | Error to handle |
| --- | --- | --- |
| `GET /rooms` | 200 with room numbers and statuses in room-number order | Database failure must be distinguishable from an empty list |
| `GET /rooms/{number}` | 200 with the selected room | 404 for an unknown room |
| `POST /tasks` | 201 with the saved task, including its ID | 404 for an unknown room, 422 for a blank description |
| `GET /tasks` | 200 with saved tasks or an empty list | Database failure must be distinguishable from an empty list |
| `GET /tasks/{id}` | 200 with one task | 404 for an unknown task |

Example task creation body: `{"room_number":101,"description":"Bring extra towels"}`. The server supplies the ID and initial status.

**Completion gate.** Verify room reads, task creation and persistence against PostgreSQL. Leave checkout, assignment, cleaning and guest interpretation for their own phases.

### Test cases

Rows marked `extra` are additional project checks.


| ID | Setup and action | Expected result | Actual result | Status |
| --- | --- | --- | --- | --- |
| 1.1 | Read the initial room list. | Ten distinct rooms appear, including 101, 102 and 103. Each is occupied, dirty or ready. |  | Not run |
| 1.2 | Read room 101 individually. | Its number and status match the list. |  | Not run |
| 1.3 | Request a nonexistent room. | A helpful error appears and stored rooms remain unchanged. |  | Not run |
| 1.extra1 | Create a task for 101, then list tasks and read its ID. | Both reads return the same pending task for 101. |  | Not run |
| 1.extra2 | Submit a blank description and a task for an unknown room separately. | Both requests fail with helpful errors. The task count stays unchanged. |  | Not run |
| 1.extra3 | Change a room status in the test database and restart the app twice. | The edit and existing tasks survive. The original ten rooms remain unique. |  | Not run |
|  |  |  |  |  |

## Phase 2 · Mobile board and room details

Use the API for all board data. Group rooms by status. Let staff tap a room for details. Keep the interface calm and understandable without instructions.

### Implementation details

- Fetch the room list when the board opens. Render Occupied, Dirty and Ready groups in a stable order. Show each room number prominently with a text status. Colour may reinforce the label.
- Tapping a room opens its number, current status and associated tasks. Use the Phase 1 responses and match tasks by room number. Show a clear empty state if the selected room has no tasks.
- Keep loading, empty results and failed requests visually distinct. Give staff a way to retry a failed load. Never show another room’s details while the selected room loads.
- Check the layout on a narrow phone screen. Staff must be able to open a room and return to the board without horizontal scrolling or hover interactions.

**Completion gate.** A staff member can find and inspect any room using live API data. Keep this phase read-only. Add staff actions in Phase 3.

### Test cases

Rows marked `extra` are additional project checks.


| ID | Setup and action | Expected result | Actual result | Status |
| --- | --- | --- | --- | --- |
| 2.1 | Compare the phone view to the API response. | Every room appears once under its current status. |  | Not run |
| 2.2 | Open 101, then 103. | Each view displays the selected room’s details. |  | Not run |
| 2.3 | Delay the API response. | A loading state clears when rooms load. |  | Not run |
| 2.4 | Leave one status group empty. | Staff can tell the group has no rooms. |  | Not run |
| 2.5 | Simulate a failed fetch. | The board distinguishes an error from an empty result. |  | Not run |
| 2.extra1 | Open 101 and quickly switch to 103 while the first response is delayed. | The final view shows 103 and only its tasks. |  | Not run |
| 2.extra2 | Restore the API after a failed load and retry. | The error clears and each room appears once. |  | Not run |
|  |  |  |  |  |

## Phase 3 · Checkout, assignment and cleaning

Connect all actions to the API. Test in order with an occupied room.

| Starting status | Staff action | Task change | Resulting status |
| --- | --- | --- | --- |
| Occupied | Check out guest | Create a cleaning task | Dirty |
| Dirty | Mark room cleaned | Complete the cleaning task | Ready |

### Implementation details

1. **Checkout.** Allow checkout for an occupied room. In one database transaction, mark the room dirty and create one pending cleaning task. Identify cleaning tasks explicitly so that completing cleaning never closes a guest request.
2. **Assignment.** Let staff select a cleaner for the dirty room. A small list of fictional names is sufficient. Save the selection against the active cleaning task and show it when the room reopens. For a seeded dirty room without a cleaning task, create one when first needed.
3. **Cleaning.** Complete the active cleaning task and move the room to ready in one transaction. A seeded dirty room must also be cleanable before assignment. Do not require a cleaner selection to mark a room cleaned.
4. **Repeated actions.** Validate the current state on the server. Prevent simultaneous checkout requests from creating duplicate active cleaning tasks. A repeated or invalid action must leave the stored state consistent.
5. **Feedback.** Disable the action while saving. On success, refresh the affected room and its group. On failure, show the error and restore the last confirmed state.

**Completion gate.** Run the full occupied → dirty → ready sequence on a phone. Confirm each transition survives refresh. Leave booking event ingestion to optional Phase A.

### Test cases

Rows marked `extra` are additional project checks.


| ID | Setup and action | Expected result | Actual result | Status |
| --- | --- | --- | --- | --- |
| 3.1 | Check out the guest and refresh. | The room moves to Dirty and has a cleaning task. |  | Not run |
| 3.2 | Assign a cleaner and reopen the room. | The assignment persists for that room only. |  | Not run |
| 3.3 | Mark the room cleaned and refresh. | Its cleaning task is complete and the room appears under Ready. |  | Not run |
| 3.4 | Repeat on a phone. | Main actions take one or two taps and changes are visible. |  | Not run |
| 3.extra1 | Send two checkout requests for the same occupied room at nearly the same time. | The room is dirty with exactly one active cleaning task. |  | Not run |
| 3.extra2 | Add a towel task before marking the room cleaned. | The cleaning task completes and the towel task remains pending. |  | Not run |
| 3.extra3 | Simulate a failed task write during checkout. | The room remains occupied and no cleaning task is saved. |  | Not run |
|  |  |  |  |  |

## Phase 4 · Guest requests and LLM processing

Let a guest type a request for their room. Use an LLM to turn it into tasks or notes visible on the staff board.

### Implementation details

- Give the guest a simple way to identify their room and submit a text request. Show the selected room before submission. Reject blank messages and unknown rooms before calling Gemini.
- Save the original text and validated room together before contacting Gemini. Keep the database transaction short. Call Gemini from the backend after the original message is saved.
- Ask Gemini for structured items. Each item should identify a task or note, its description and any explicitly stated timing or quantity. Validate the response with Pydantic. The backend controls room association and all database writes.
- Create tasks for actions and notes for preferences. For the mixed request in 4.2, store one pending towel task and a separate skip-cleaning note for today. Use the hotel’s configured local date and disclose the demo timezone. Do not infer a quantity or mark the room cleaned.
- Save all validated items for one request together. Display them in the matching room details and confirm receipt to the guest. Preserve uncertain or failed requests for Phase 5 without creating guessed items.

**Completion gate.** Verify a real Gemini request end to end. Use controlled responses for automated edge cases and identify them in the report. Leave the staff review interface for Phase 5.

### Test cases

Rows marked `extra` are additional project checks.


| ID | Setup and action | Expected result | Actual result | Status |
| --- | --- | --- | --- | --- |
| 4.1 | Request extra towels from occupied room 103. | The board shows the towel request for 103. |  | Not run |
| 4.2 | Submit “Can I have extra towels, and please skip cleaning today.” | Both instructions appear for the same room. The cleaning preference applies today. No quantity is invented. |  | Not run |
| 4.3 | Refresh and inspect other rooms. | The request remains visible only on the original room. |  | Not run |
| 4.extra1 | Submit an empty message or an unknown room. | No Gemini call is made and no task is created. |  | Not run |
| 4.extra2 | Use a controlled response that attempts to change the room number. | No data is written to a different room. |  | Not run |
| 4.extra3 | View a skip-cleaning-today note on the following local date. | It no longer appears as an active instruction for today. |  | Not run |
|  |  |  |  |  |

## Phase 5 · Staff review

Preserve the original message and room for staff review if the request is unclear or the LLM fails. Do not silently lose or invent information.

### Implementation details

- Route a request to review when the meaning is unclear, Gemini times out or fails, or the response cannot be validated. Retain the original wording and room without relying on a second model call.
- Suggested default for mixed certainty: if any part cannot be interpreted reliably, keep the entire request together for review. Avoid creating partial tasks that staff could duplicate.
- Show a visible review indicator on the staff board. Opening it must reveal the original room number and full message. Render the guest text as plain text. Keep review items distinct from confirmed tasks and notes.
- If processing stops after the original message is saved, keep the unprocessed message visible to staff. A guest receipt should indicate that the message was received without promising fulfilment.

**Completion gate.** Staff can find the original room and message after refresh for every failure path. Approval, editing and dismissal controls are outside the agreed scope.

### Test cases

Rows marked `extra` are additional project checks.


| ID | Setup and action | Expected result | Actual result | Status |
| --- | --- | --- | --- | --- |
| 5.1 | Submit “Can you bring the usual?” | Staff can review the text and room. No item is guessed. |  | Not run |
| 5.2 | Simulate an LLM failure after submitting a request. | Staff can still review the original request after refresh. |  | Not run |
| 5.3 | Simulate an unreadable model response. | Staff can review the message and no fabricated task appears. |  | Not run |
| 5.extra1 | Submit “Bring towels and the usual” using the suggested mixed-certainty rule. | The entire message is available for review with no partial tasks. |  | Not run |
| 5.extra2 | Interrupt processing after saving the message, then reopen the board. | The original request remains discoverable by staff. |  | Not run |
|  |  |  |  |  |

**Core check.** Verify phases 1–5 together before attempting either optional goal. Go straight to phase 6 if skipping both.

## Optional phase A · Booking updates

Accept booking updates containing event_id, type, room and occurred_at. Use occurred_at to determine when an event happened, since delivery order can differ from event order. Repeated delivery must leave the room and its tasks correct.

**Sample events.jsonl from Butler, in delivery order**

```jsonl
{"event_id": "e1", "type": "checkout", "room": "101", "occurred_at": "2027-01-10T10:00:00Z"}
{"event_id": "e1", "type": "checkout", "room": "101", "occurred_at": "2027-01-10T10:00:00Z"}
{"event_id": "e2", "type": "checkin", "room": "102", "occurred_at": "2027-01-10T14:00:00Z"}
{"event_id": "e3", "type": "checkout", "room": "102", "occurred_at": "2027-01-10T09:00:00Z"}
```

### Implementation details

- Start only after the core check and explicit approval. Accept the sample JSONL through a simple import function or API. Validate event ID, supported type, known room and timezone-aware timestamp.
- Record processed event IDs uniquely. Apply each event and record its processing outcome atomically so retries cannot create extra tasks.
- Compare timestamps as instants for the same room. A newer checkout applies the Phase 3 checkout rules. A newer check-in sets the room to occupied. An older event must leave the more recent room state and tasks intact.
- Before implementing conflicting events with identical timestamps or a check-in with an outstanding cleaning task, confirm the desired behaviour. The supplied example does not settle those cases.

**Completion gate.** Replay the supplied events in delivery order, then replay the entire file. Verify stored rooms and task counts after both runs.

### Test cases

Rows marked `extra` are additional project checks.


| ID | Setup and action | Expected result | Actual result | Status |
| --- | --- | --- | --- | --- |
| A.1 | Start with 101 occupied and no open cleaning task. Deliver the first two lines. | Room 101 is dirty with exactly one cleaning task. |  | Not run |
| A.2 | Deliver the remaining lines in order. | Room 102 stays occupied because the 14:00 check-in followed the 09:00 checkout. Room 101 still has one cleaning task. |  | Not run |
| A.extra1 | Replay all four lines after the first successful import. | Room 101 still has one cleaning task. Room 102 remains occupied without a stale checkout task. |  | Not run |
|  |  |  |  |  |

## Optional phase B · Arrival priority

Show rooms with guests arriving today first.

### Implementation details

- Start only with explicit approval. Use an optional arrival date per room. Fictional seed dates are sufficient for the demo unless booking data is already available.
- Compare dates using the same hotel timezone as Phase 4. Within each status group, put today’s arrivals first, then other rooms. Use room number to break ties.
- A missing date receives ordinary priority. Sorting must preserve the room’s status, tasks and cleaner assignment.

**Completion gate.** Verify ordering with today, tomorrow and missing dates. Leave additional scheduling screens and external booking integrations out of scope.

### Test cases

Rows marked `extra` are additional project checks.


| ID | Setup and action | Expected result | Actual result | Status |
| --- | --- | --- | --- | --- |
| B.1 | Use two rooms in the same group with arrivals today and tomorrow. | Today’s arrival appears first. |  | Not run |
| B.extra1 | Reload the board on the next local date. | Priority moves to the new day’s arrivals without changing any room status. |  | Not run |
|  |  |  |  |  |

## Phase 6 · Public dashboard and final checks

Publish the dashboard without requiring an account or setup. Keep API keys private.

### Implementation details

1. Deploy the frontend and API with persistent PostgreSQL storage. Set the production database URL and Gemini key on the server. Keep test credentials separate. Use fictional records only.
2. Verify the public dashboard and guest entry point in a private mobile browser. Confirm that neither requires a developer account, local installation or a running laptop.
3. Repeat the room workflow and both guest request paths against the deployed backend. Verify saved state after a refresh and a backend restart. Confirm failures are visible and recoverable.
4. Inspect the delivered JavaScript, browser network requests and displayed errors for leaked credentials. Confirm the backend makes the Gemini call.
5. Record a demo of five minutes or less. Show checkout, assignment, cleaning, a mixed guest request and an unclear request. Prepare the short submission note with actual decisions, limitations, next steps and AI use.

**Completion gate.** Verify the live URL from a separate device, record actual results and complete the submission checklist. Keep the deployment available for at least two weeks after submission.

### Test cases

Rows marked `extra` are additional project checks.


| ID | Setup and action | Expected result | Actual result | Status |
| --- | --- | --- | --- | --- |
| 6.1 | Open the public link in a private browser on a phone. | The board loads without login or setup. |  | Not run |
| 6.2 | Repeat phase 3 on the live board. | Assignment, checkout and cleaning work and persist after refresh. |  | Not run |
| 6.3 | Submit a clear request and an unclear one. | The first produces correct tasks or notes. Staff can review the second. |  | Not run |
| 6.4 | Inspect frontend files and browser requests. | No private API key is exposed. |  | Not run |
| 6.extra1 | Restart the deployed API after editing a room and submitting a guest request. | The room change and request remain visible. Seed data has not overwritten them. |  | Not run |
| 6.extra2 | Open the public guest entry point on a second device and submit a request for 103. | Staff can see the result on the first device after refresh without needing a local server. |  | Not run |
|  |  |  |  |  |

## Submission checklist

Reply to Butler’s email with all three items.

- [ ] **Public dashboard link.** Anyone with the link can use the working product without an account or setup. Keep it online for at least two weeks. Free hosting is acceptable. Keep API keys private.
- [ ] **Demo video.** Maximum length of five minutes.
- [ ] **Short note.** Explain the decisions made, what you would do next and how you used AI tools.

## Evaluation and technical interview

Butler will check that the live link works without setup, all required features work end to end, the interface and code show care, and the code includes useful tests. Be candid about trade-offs and unfinished work.

During the technical interview, the candidate will walk through the live dashboard and code with Butler and make a small change.
