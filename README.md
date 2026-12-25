# Brother Eye

Detects attacks on drones and helps a person decide what to do about them.

[![A drone's reported position jumps 435 meters in one second. Click to watch the video.](docs/media/launch.jpg)](https://cdn.jsdelivr.net/gh/btowns1041/brother-eye@main/docs/media/launch.mp4)

**[▶ Watch the 27 second video](https://cdn.jsdelivr.net/gh/btowns1041/brother-eye@main/docs/media/launch.mp4)** (with sound). Every
flight and attack in it is simulated.

Simulated drones report where they are. Some have their GPS faked, their radio
jammed or hostile commands sent to them. Rules and a machine learning model flag
what looks wrong, an AI agent suggests an action, and an operator approves or
rejects it. Every decision goes in an audit log that cannot be edited.

**[Every feature explained](docs/FEATURES.md)** ·
[Architecture](docs/ARCHITECTURE.md) · [Results](docs/METRICS.md) ·
[What went wrong](docs/LESSONS.md)

## Try it

You need [Docker](https://www.docker.com). From the project folder:

```bash
docker compose up --build
```

Open <http://127.0.0.1:8080> and sign in as `operator` or `viewer`. The demo
password is in [compose.yaml](compose.yaml). It is public, so use this only on
your own computer. The maps need an internet connection.

The AI agent is optional. It needs [Ollama](https://ollama.com) running on your
computer with `ollama pull qwen3.5:9b`.

## Results

On simulated flights the detector was never tuned on:

| Detector | Precision | Recall | False alarm rate |
|---|---|---|---|
| Rules | 96.8% | 87.4% | 2.5% |
| Isolation Forest | 84.9% | 46.8% | 4.0% |
| **Both together** | **91.7%** | **99.9%** | **6.0%** |

The rules catch no slow GPS drifts, and the model misses most sudden jumps, so
they work as a pair. Results [for each attack](docs/METRICS.md), for the
[AI agent](docs/AGENT_METRICS.md), on [real aircraft](docs/REAL_AIRCRAFT.md) and
for [C++ against numpy](docs/BENCHMARK.md).

## What is simulated

- The drones, their flights and every attack are simulated.
- The [OpenSky](https://opensky-network.org) routes are **real aircraft, not
  drones**, with simulated attacks added.
- The simulator and the command rule share the same idea of normal procedure, so
  the command results are easier than real life would be.
- Approving an alert records a decision. Nothing is sent to a drone.

## Folders

| Folder | Job |
|---|---|
| [simulator](simulator/README.md) | Create flights and inject attacks |
| [detector](detector/README.md) | Rules, model and evaluation |
| [native](native/README.md) | The distance loop in C++ |
| [agent](agent/README.md) | The AI agent and its test scenarios |
| [backend](backend/README.md) | API, roles, decisions, audit log |
| [frontend](frontend/README.md) | Triage queue, 3D incident page, link graph |
| [ontology](ontology/README.md) | What the data means: objects and links |
| [db](db/README.md) | Schema, database scripts and demo data |
| [tests](tests/README.md) | Automated tests |
| [docs](docs/README.md) | Explanations and results |

Built with Python 3.11, PostgreSQL 17, FastAPI, scikit-learn, pybind11, CesiumJS
and Cytoscape.js.

## Setup without Docker (macOS with Homebrew)

1. Create the Python environment, from the project root:

   ```bash
   python3.11 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   pip install ./native   # optional: the C++ part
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

1. Simulate 12 flights, some of them attacked:

   ```bash
   python -m simulator.run --flights 12 --attacks 2 --drifts 2 --jams 2 --command-attacks 2
   ```

   For real aircraft routes, record some once and then load them:

   ```bash
   python -m simulator.opensky record
   python -m simulator.opensky load
   ```

2. Check the flights and raise alerts. The first run also trains the model:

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
pytest -n 4
ruff check .
python -m detector.evaluation.evaluate --check
```

The last one fails if the detector has got worse. The tests need Postgres running. They build temporary tables and leave your data
alone.

## License

[MIT](LICENSE)
