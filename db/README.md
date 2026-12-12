# db

**Job:** define how data is stored, and hold database scripts.

**Belongs here:** table definitions, migrations, seed data, and
`check_connection.py`.

**Does not belong here:** passwords (those go in `.env`) or business logic.

**Key rules**
- The app connects as `gotham_app`, never as the Postgres superuser.
- Audit log rows are only added, never edited or deleted.

**Plan ahead:** Phase 3 needs a `commands` table, a telemetry message log and a
`source` field on positions. Adding them in the first schema avoids a
restructure later.

**By phase**
- Phase 1: core tables and the audit log
- Phase 3: command and message data
- Phase 4: seed command for demo data
