# Architecture

```mermaid
flowchart LR
    subgraph sources [Flights]
        SIM[Simulator<br>flights and attacks]
        SKY[OpenSky recording<br>real aircraft routes]
    end

    subgraph pg [Postgres]
        TEL[(positions, messages,<br>commands)]
        KEY[(answer key)]
        ALERTS[(alerts)]
        PROP[(suggestions)]
        DEC[(decisions and<br>audit log)]
    end

    subgraph det [Detector]
        RULES[Rules]
        MODEL[Isolation Forest]
        CPP[C++ distance loop]
    end

    SIM --> TEL
    SKY --> TEL
    SIM -. labels .-> KEY
    TEL --> RULES --> ALERTS
    TEL --> MODEL --> ALERTS
    CPP --- RULES
    CPP --- MODEL
    KEY -. never read by the detector .-x det

    API[FastAPI<br>sign-in and roles]
    ONT[/ontology.yaml/] --> API
    ALERTS --> API
    API <--> AGENT[AI agent<br>local model]
    AGENT -- suggests --> PROP
    API --> UI[Triage queue, 3D incident,<br>link graph, audit log]
    PERSON([Operator]) -- approves or rejects --> UI
    UI -- decision --> API --> DEC
```

## One alert, start to finish

1. The simulator saves a flight, and notes any attack in the answer key.
2. The detector reads the flight without the answer key. Rules and the model
   each look for trouble. If both find the same type at the same time, the
   operator sees one alert.
3. The triage queue shows it, ranked by score.
4. An operator opens the incident page and may ask the AI agent, which reads the
   evidence and writes a suggestion.
5. The operator approves or rejects. The decision, the alert's status and the
   audit entry are saved together.

## Boundaries that matter

| Boundary | What enforces it |
|---|---|
| The detector cannot see the answer key | Separate tables, and a test that scans its code |
| Viewers cannot decide | The server checks the role on every request |
| The AI cannot decide | It has no tool that could |
| The audit log cannot be edited | A database trigger |
| Requests cannot name a table | Names come only from the ontology |

## Measuring is separate

`detector/evaluation/` builds flights in memory, runs the same detection code,
and only then compares the findings with the answers. It needs no database, so
CI can run it on every change.
