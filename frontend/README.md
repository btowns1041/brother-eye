# frontend

**Job:** what the operator sees: alerts ranked by priority, and the buttons to
act on them.

**Belongs here:** pages, styles, and browser code that calls the backend.

**Does not belong here:** database access, secrets, or the only copy of a
permission check. Anyone can edit what runs in their browser.

**Files**
- `style.css`: the look of every page, light and dark
- `common.js`: API calls, messages and the sheet that asks for a decision
- `index.html`, `app.js`: triage queue and audit log
- `incident.html`, `incident.js`: 3D replay, evidence, AI suggestions, decision
- `graph.html`, `graph.js`: link graph

**Design rules**
- Green and red are only for decisions. Blue means you can click it.
- Buttons react when pressed, not when released.
- Movement shows where something came from, and is replaced by a short fade when
  the computer is set to reduce motion.
- Do not blur over the 3D map. It changes every frame, so blurring is slow.
