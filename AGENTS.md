# Project Instructions

## Source of Truth
- Read this file and `Butler-Housekeeping-PRD.md` completely before each phase.
- Inspect the existing code and tests first. Briefly outline the approach,
  relevant PRD test IDs and files likely to change, then begin coding.
- Use PRD defaults where applicable and disclose any assumptions.
- Treat the PRD as the single source of truth for product requirements.
- Never invent features, requirements, workflows or business rules.
- Do not modify this file or the PRD unless explicitly instructed.
- If a requirement is ambiguous and affects product behaviour,
  ask me before implementing it.

## Phase-Based Development
- Implement only the phase I explicitly request.
- Never automatically proceed to the next phase.
- Do not implement optional stretch goals without my permission.
- Preserve functionality from previously completed phases.
- Stop at the requested phase. Verify Phases 1–5 together before either
  optional goal. Each optional goal requires explicit approval.

## Execution responsibilities

- The agent reads and edits project files, writes code and tests, and
  reviews results. The developer runs all terminal commands.
- Use file inspection and editing tools without running shell commands.
  If a file cannot be inspected directly, request the relevant output.
- Provide copyable Fedora commands in order. State the working directory,
  prerequisites, expected outcomes and when to stop on an error.
- Reuse existing services and environments where suitable. Check before
  assuming ports are free. Do not require Docker or a second PostgreSQL
  server solely to isolate tests.
- Do not request secrets in pasted output. Ask for redacted errors.

## Approved technology stack

- Backend: Python, FastAPI, Pydantic and SQLAlchemy.
- Database: PostgreSQL from Phase 1 through deployment. Read
  `DATABASE_URL` from the environment. Do not fall back to SQLite.
- Frontend: React, TypeScript, Vite, plain CSS and native Fetch.
- Guest interpretation: Gemini API, called only from the backend.
- Tests: pytest and FastAPI TestClient with HTTPX.
- Add dependencies only as their phase requires them. Declare all runtime
  and test dependencies in the project’s dependency files.

## Engineering Principles
- Validate input on the backend. Use transactions for related changes.
- Preserve existing data when seeding. Prevent duplicate cleaning tasks
  on repeated checkout.
- Keep the architecture simple and understandable.
- Follow KISS, DRY and YAGNI principles.
- Avoid unnecessary dependencies and abstractions.
- Keep frontend, backend and business logic properly separated.
- Write readable, maintainable code that I can explain in an interview.
- Do not overengineer the application.
- Never hardcode API keys or credentials.
- Do not introduce paid services without approval.

## Frontend Guidelines
- Follow a mobile-first approach.
- Prioritize usability for housekeeping staff.
- Keep the interface clean, calm and consistent.
- Main actions should take one or two taps.
- Avoid unnecessary gradients, animations, decorative elements,
  oversized headings and generic AI-generated dashboard designs.
- Do not introduce UI features outside the PRD.
- Keep styling easy to modify independently of business logic.

## Anti-Hallucination Rules
- Inspect existing files before making changes.
- Never assume a file, function, API or dependency exists.
- Verify unfamiliar APIs against official documentation.
- Never fabricate API responses or test results.
- Do not use mock implementations to claim a feature is complete.
- Use mocks only where appropriate for testing.
- Clearly disclose assumptions and limitations.
- Never claim something works without verification.
- If blocked, explain the exact blocker instead of inventing a solution.

## Testing Requirements
- Review the relevant phase's test cases before coding.
- Write meaningful automated tests where appropriate.
- Provide commands for the developer to run applicable tests and
  regression checks for previously completed phases.
- Use a dedicated PostgreSQL test database via `POSTGRES_TEST_URL`.
  Refuse to run database setup or cleanup if the test URL is missing,
  points to the application database or cannot be confirmed as isolated.
  Never reset application data.
- After coding, report **Awaiting verification** and request the results.
  Distinguish expected outcomes from observed results.
- Mark skipped, blocked and unexecuted checks **NOT RUN** with the reason.
  A collection error is a failed test run, even if no test cases ran.
- Mark a phase **Verified** only when all applicable acceptance and
  regression checks pass, including required manual checks.
- Fix failures caused by your changes and provide rerun commands.
- Do not weaken or delete tests to make them pass.
- Provide manual testing instructions for UI functionality.

## Change Management
- Do not rewrite unrelated working code.
- Do not change the established technology stack without approval.
- Do not delete existing functionality without approval.
- Provide deployment, push or commit commands only when explicitly requested.
  The developer executes them.

## Mandatory Phase Completion Report
Report in chat. Update the same report when the developer shares results.

1. Requested phase and status (Awaiting verification, Blocked, Failed or Verified).
2. Features implemented.
3. Files created or modified.
4. How the implementation works.
5. Commands to run the application.
6. PRD test IDs and additional checks with expected and actual results.
7. Tests passed, failed and not run.
8. Manual verification steps.
9. Known limitations or unresolved issues.
10. Any deviations from the PRD.

Wait for my approval before starting the next phase.
