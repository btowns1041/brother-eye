# Brother Eye: project context

Simulated drones report GPS positions. Some are spoofed. The system detects
them, ranks alerts, and lets a human operator approve or reject each
suggestion. Every decision goes in an audit log.

## How to help

Brandon is writing the project by hand. Explain, review and answer questions
by default. Write project code only when asked to.

## Data flow

simulator -> Postgres -> detector -> alerts -> backend -> frontend
                                                  |
                                              audit log

## Where things go

Read a folder's README.md before changing anything in it.

| Folder | Job |
|---|---|
| `simulator/` | Create flights and inject attacks |
| `detector/` | Score telemetry and raise alerts |
| `native/` | The distance loop in C++ |
| `agent/` | AI agent that suggests, never decides |
| `backend/` | FastAPI: alerts, decisions, roles, audit log |
| `frontend/` | Triage screen |
| `ontology/` | Define objects, properties and links in one config file |
| `db/` | Schema and database scripts |
| `tests/` | pytest tests |
| `docs/` | Roadmap, architecture, metrics |

## Rules

- Work on one phase at a time. See `docs/ROADMAP.md`. Do not start a phase
  until the previous one is committed and working.
- The detector never reads the simulator's ground-truth labels. Only
  evaluation code compares the two.
- Nothing executes automatically. Suggestions, including the Phase 2 LLM
  agent's, need an operator's decision.
- The API and UI read object and link definitions from `ontology/ontology.yaml`
  instead of hardcoding tables. Never add password hashes or attack labels to it.
- The backend enforces roles. Hiding a button in the frontend is not security.
- Secrets live in `.env` only. Pass values to SQL as parameters, never by
  building strings.

## Commands

```bash
source .venv/bin/activate
python db/check_connection.py
pytest -n 4
ruff check .
python -m detector.evaluation.evaluate --check
```
