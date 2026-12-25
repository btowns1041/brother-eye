# frontend

**Job:** what the operator sees: alerts ranked by priority, and the buttons to
act on them.

**Belongs here:** pages, styles, and browser code that calls the backend.

**Does not belong here:** database access, secrets, or the only copy of a
permission check. Anyone can edit what runs in their browser.

**Files**
- `index.html`, `app.js`: triage queue and audit log
- `incident.html`, `incident.js`: 3D replay, evidence and AI suggestions
- `graph.html`, `graph.js`: link graph
