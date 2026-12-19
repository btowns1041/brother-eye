# frontend

**Job:** what the operator sees: alerts ranked by priority, and the buttons to
act on them.

**Belongs here:** pages, styles, and browser code that calls the backend.

**Does not belong here:** database access, secrets, or the only copy of a
permission check. Anyone can edit what runs in their browser.

**By phase**
- Phase 1: triage queue with approve and reject buttons, audit log view
- Phase 2: incident page with a CesiumJS 3D map and replay timeline
- Phase 3: link graph with Cytoscape.js
