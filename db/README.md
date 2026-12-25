# db

**Job:** define how data is stored, and hold database scripts.

**Belongs here:** table definitions (`schema.sql`), `create_tables.py`,
`connection.py`, migrations, seed data, and `check_connection.py`.

**Does not belong here:** passwords (those go in `.env`) or business logic.

**Key rules**
- The app connects as `brother_eye_app`, never as the Postgres superuser.
- Audit log rows are only added, never edited or deleted.
- Table and column names match `ontology/ontology.yaml`.
  `tests/test_schema.py` compares the two.
- `decisions.alert_id` is UNIQUE, so each alert gets one final decision.
- What was attacked goes in `attack_labels` and `attack_windows`. They are not in
  the ontology, and the detector never reads them.
- `sessions` holds sign-ins as token hashes. Like `users.password_hash`, it is
  never listed in the ontology.

**Changing the schema:** `python -m db.create_tables` adds new tables and leaves
existing ones alone. To change a column in an existing table, rebuild the
development database. This deletes all its data:

```bash
dropdb brother_eye
createdb --owner=brother_eye_app brother_eye
python -m db.create_tables
```

**Demo data:** `python -m db.seed` fills an empty database. It does nothing if
there are already flights.
