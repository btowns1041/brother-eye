# Roadmap

Do not start a phase until the previous one is committed and working. If an
item takes far longer than expected, move on and return to it. Phases 3 and 4
can be swapped.

## Phase 1: Core backend and triage

- [x] Step 0: project setup
- [x] Step 1: database and ontology layer
  - [x] Agree on object types, properties and link types
  - [x] One config file that defines them, for the API and UI to read instead of
        hardcoding each table
  - [x] Small loader module with tests
  - [x] Postgres tables that match the config
- [x] Simulator with GPS spoofing
- [x] FastAPI backend
- [x] Rule-based detector
- [x] Triage queue with approve and reject buttons
- [x] Audit log
- [x] Operator and viewer roles

**Done when:** you can simulate flights, see ranked alerts, approve or reject a
suggestion, and find every decision in the audit log.

## Phase 2: Incident view and intelligence

- [x] Incident page: CesiumJS 3D map with replay timeline, nearby drones hit in the same time window
- [x] Isolation Forest compared with the rules on precision, recall and false alarm rate
- [x] LLM agent with three tools (look up a drone, fetch past alerts, propose an
      action) that only suggests and never executes
- [x] Test set of 30 to 50 scenarios, agent scores, one prompt injection attempt
- [x] README
- [ ] Demo video (script in [DEMO_SCRIPT.md](DEMO_SCRIPT.md))

**Done when:** the project is complete end to end and tagged v1.0.

## Phase 3: Depth

- [x] Link graph with Cytoscape.js. Nodes: drones, flights, alerts, operators.
      Edges: flew, triggered, approved, affected nearby. Click to expand, time filter.
- [x] Jamming attack: telemetry gaps, dropped packets, rising latency; detected
      with features like gap length and message rate
- [x] Command attacks: commands table with a source field; detect unauthorized
      sources and odd sequences such as a sudden return-to-home
- [x] Retrain on all three attack types, with results per type and a held-out type
- [x] Update the agent's tools and test set, including two attacks at once

**Done when:** all three attacks are detected, the graph view works, and metrics
are reported per attack.

## Phase 4: Realism and engineering polish

- [x] OpenSky data as base routes with attacks injected on top, cached locally.
      State in the README that these are real aircraft, not drones.
- [x] Docker compose file that starts Postgres, the app and the simulator with
      one command, plus a seed command for demo data
- [x] GitHub Actions: tests, linter, and the detector on a fixed seeded dataset,
      failing if recall drops below a threshold (runs once this branch is on GitHub)
- [x] C++ hot loop (distance and speed) with pybind11, benchmarked honestly
      against pure Python and numpy

**Done when:** a stranger can clone the repo, run one command and see the system
working, and CI is green.

## Phase 5: Finish

- [x] Final metrics table
- [x] Architecture diagram
- [ ] 3 minute demo video
- [x] Short write-up of what failed and how it was fixed
- [x] Clean repo
