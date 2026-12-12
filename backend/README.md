# backend

**Job:** the FastAPI server between the database and the screen.

**Belongs here:** API routes, request validation, login and roles, the approve
and reject logic, and audit log writes.

**Does not belong here:** detection math or page layout.

**Key rules**
- Operators can approve and reject. Viewers can only look. Check this on the
  server for every request.
- Save a decision and its audit entry in the same transaction, so neither can
  exist without the other.

**By phase**
- Phase 1: alerts, decisions, roles, audit log
- Phase 2: incident endpoint and the LLM agent, which only suggests
- Phase 3: data for the link graph
