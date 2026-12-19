# Brother Eye

A system for detecting drone GPS spoofing and triaging the alerts. Simulated
drones report their positions, some of them faked. A detector flags suspicious
movement, and an operator approves or rejects each suggestion. Every decision is
recorded in an audit log.

**Status:** Phase 1 is done: simulated flights with GPS spoofing, a rule-based
detector, ranked alerts, approve and reject with operator and viewer roles, and
an audit log. Phase 2 is next. See the [roadmap](docs/ROADMAP.md).

## Stack

- Python 3.11
- PostgreSQL 17
- FastAPI and Uvicorn
- psycopg 3
- pytest

## Folders

| Folder | Job |
|---|---|
| [simulator](simulator/README.md) | Create flights and inject attacks |
| [detector](detector/README.md) | Score telemetry and raise alerts |
| [backend](backend/README.md) | API, roles, decisions, audit log |
| [frontend](frontend/README.md) | Triage screen |
| [ontology](ontology/README.md) | What the data means: objects and links |
| [db](db/README.md) | Schema and database scripts |
| [tests](tests/README.md) | Automated tests |
| [docs](docs/README.md) | Roadmap, architecture, metrics |

## Setup (macOS with Homebrew)

1. Create the Python environment, from the project root:

   ```bash
   python3.11 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Install and start Postgres:

   ```bash
   brew install postgresql@17
   brew services start postgresql@17
   export PATH="$(brew --prefix postgresql@17)/bin:$PATH"
   ```

3. Make Postgres check passwords. Homebrew's default accepts any password from
   this computer. In `$(brew --prefix)/var/postgresql@17/pg_hba.conf`, change
   `trust` to `scram-sha-256` on the lines starting with `host`, then run:

   ```bash
   brew services restart postgresql@17
   ```

4. Create the app user and its database. Choose a password when asked:

   ```bash
   createuser --pwprompt brother_eye_app
   createdb --owner=brother_eye_app brother_eye
   ```

5. Copy the example settings, then put your password in `.env`:

   ```bash
   cp .env.example .env
   ```

6. Check the connection:

   ```bash
   python db/check_connection.py
   ```

7. Create the tables. Run this again after pulling changes that add tables:

   ```bash
   python -m db.create_tables
   ```

8. Add yourself as an operator. It asks for a password:

   ```bash
   python -m backend.create_user --username sam --name "Sam Lee" --role operator
   ```

   Use `--role viewer` for someone who may look but not decide. To change a
   password later, which also signs that user out everywhere:

   ```bash
   python -m backend.set_password --username sam
   ```

## Run it

1. Simulate 10 flights, 3 of them with faked GPS:

   ```bash
   python -m simulator.run --flights 10 --attacks 3
   ```

2. Check the flights and raise alerts:

   ```bash
   python -m detector.run
   ```

3. Start the server:

   ```bash
   uvicorn backend.app:app --reload
   ```

   If port 8000 is taken (Docker often uses it), add `--port 8001` and use that
   port in the addresses below.

4. Open <http://127.0.0.1:8000>, sign in, and approve or reject alerts from the
   triage queue. Every decision appears in the audit log tab. The API's own
   documentation is at <http://127.0.0.1:8000/docs>.

## Tests

```bash
pytest
```

The tests need Postgres running. They build temporary tables and leave your data
alone.

## License

[MIT](LICENSE)
