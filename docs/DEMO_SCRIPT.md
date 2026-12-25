# 3 minute live walkthrough

Before you start: run `docker compose up --build`, start Ollama, sign in as
`operator` at <http://127.0.0.1:8080>, and ask the AI agent about one alert, so
that the model is already loaded.

| Time | Show | Say |
|---|---|---|
| 0:00 | Triage queue | "Brother Eye watches a fleet of drones for three kinds of attack: faked GPS, radio jamming and hostile commands. The worst alerts come first, and each says why it was raised." |
| 0:25 | Open a GPS spoofing alert in 3D and play it | "The red part is where GPS was faked. The drone reports flying one way while GPS says it went another. That mismatch is what gives it away." |
| 0:55 | The jamming alert for SIM-04, then the nearby drones | "Another drone 300 metres away had radio trouble at the same moment. That points to one jammer, not one broken drone." |
| 1:20 | Click "Ask the AI agent" | "The agent reads the evidence and suggests an action. It has no tool that could approve anything, and I found out why that matters: one of my test attacks did trick it." |
| 1:45 | Approve it beside the evidence, then open the audit log | "A person decides. The decision and its audit entry are saved together, and the database refuses to edit the log." |
| 2:05 | Link graph, then click a drone | "The same data as a network. It is built from one file that describes what the data means." |
| 2:25 | `docs/METRICS.md` | "Rules catch no slow drifts, and the model misses most sudden jumps. Together they catch nearly everything. These numbers come from flights I never tuned on." |
| 2:45 | The CI page on GitHub | "Every change is tested, and the build fails if the detector gets worse." |
