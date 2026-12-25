# Every feature, explained

What each part does, how it works, why it is built that way, and where to find
it. Each one ends with a line you could say in an interview.

## 1. Flight simulator

**What:** makes up drone flights that report their position once a second for
five minutes.

**How:** each drone flies straight to a waypoint, turns at a limited rate, and
climbs gently. GPS error of about 1 m is added, and about 1 % of reports are
lost, as on a real radio. The same seed always gives the same flights.

**Why:** nobody hands out recordings of attacked drones. A simulator also knows
exactly when each attack happened, which is what makes measuring possible.

**Where:** `simulator/flight.py`, `simulator/link.py`, `simulator/scenario.py`

> "I built the simulator first, because without known answers I could not
> measure whether my detector worked."

## 2. Six ways to attack

| Attack | What happens |
|---|---|
| Jump | The reported position suddenly moves 300 to 800 m |
| Drift | It is pulled away at 3 to 5 m/s, so no single step looks odd |
| Blackout | Every report is lost for 12 to 40 seconds |
| Degraded | A third to two thirds are lost, and the rest arrive late |
| Unauthorized | Commands come from a transmitter nobody knows |
| Odd sequence | A trusted name is copied, but the order breaks procedure |

A flight can also be jammed and spoofed at once.

**Why these:** each defeats a different defence. A drift beats a speed check. A
forged name beats a list of trusted senders.

**Where:** `simulator/flight.py`, `simulator/link.py`, `simulator/commands.py`

> "I added the drift attack because it beats my own first detector."

## 3. Database and answer key

**What:** Postgres stores drones, flights, positions, messages, commands,
alerts, decisions, suggestions and the audit log.

**How:** foreign keys stop a record pointing at something that does not exist,
and `CHECK` rules refuse impossible values. The answer key (`attack_labels` and
`attack_windows`) is kept in separate tables that the detector never reads. A
test fails if detection code ever mentions them.

**Why:** a detector that can see the answers would score perfectly and be
useless.

**Where:** `db/schema.sql`

> "The database enforces the rules, so a bug in my code cannot break them."

## 4. Ontology

**What:** one file that says what the data means: a Drone *flew* a Flight, which
*triggered* an Alert, which an Operator *decided*.

**How:** the API, triage screen and link graph read this file. Table names never
come from a user's request, only from here. A test compares it with the real
tables.

**Why:** adding a type means describing it once, not editing every screen.
Palantir's products are built around the same idea.

**Where:** `ontology/ontology.yaml`, `ontology/loader.py`

> "When I added AI suggestions, they appeared in the API and the graph because I
> described them in the ontology."

## 5. Detection rules

| Rule | Raises an alert when |
|---|---|
| Speed | The drone moved more than 1.5 times its top speed |
| Link | 8 seconds of silence, 30 % lost in 20 s, or 0.6 s average delay |
| Commands | The sender is unknown, or the order breaks procedure |

**How:** troubles close together become one alert. Each alert says in words what
broke, and its score is how far past the limit it went.

**Why:** rules are fast, and an operator can check them.

**Limits:** a real emergency looks exactly like a forged return-to-home, so some
false alarms are unavoidable.

**Where:** `detector/rules.py`, `detector/link_rules.py`, `detector/command_rules.py`

> "Rules are my first line because they can explain themselves."

## 6. Isolation Forest

**What:** a machine learning model that learns normal flying and flags whatever
is different.

**How:** it splits the data at random, over and over. Normal moments sit in a
crowd and take many splits to separate. Unusual ones take few. It sees seven
numbers for each second, such as the gap between how GPS says the drone moved
and how the drone itself says it moved.

**The key idea:** those two movements are arrows. I average the arrows over 10
seconds before measuring the gap. GPS noise points a different way each second
and cancels out. A drift always points the same way and stays.

**Why this model:** it needs no examples of attacks. A model trained on labelled
attacks did very well on those and failed on a type it had never seen.

**Limits:** it misses most sudden jumps and command attacks. It works because it
runs beside the rules, not in place of them.

**Where:** `detector/features.py`, `detector/model.py`, [results](METRICS.md)

> "The rules catch what I thought of. The model catches a drift that the rules
> cannot see."

## 7. Honest measurement

**What:** precision, recall and false alarm rate for the rules, the model and
both together, for each attack.

- **Precision:** of the alerts raised, how many were real?
- **Recall:** of the real attacks, how many were caught?
- **False alarm rate:** how many clean flights raised an alert?

**How:** three separate sets of flights: one to train, one to set the alert
threshold, one to test. An alert counts only if it has the right time *and* the
right attack type.

**Where:** `detector/evaluation/`, [results](METRICS.md)

> "I never tuned on my test flights, so these numbers are not flattering
> themselves."

## 8. API, sign-in and roles

**What:** a FastAPI server between the database and the screens. Operators can
decide. Viewers can only look.

**How:** passwords are stored as slow scrypt hashes, and sign-in tokens as
hashes too, so a stolen copy of the database cannot be used to sign in. Every
request checks the role on the server.

**Why:** hiding a button is not security. Anyone can edit the page in their own
browser.

**Where:** `backend/app.py`, `backend/security.py`

> "The viewer's buttons are hidden for convenience. The server is what says no."

## 9. Triage queue and decisions

**What:** alerts with the worst first, and Approve or Reject on each, or on the
incident page beside the evidence.

**How:** a decision, the alert's new status and the audit entry are saved in one
transaction: all three or none. The row is locked first, so two operators cannot
decide the same alert. A second decision is refused.

**Where:** `backend/app.py` (`decide`), `frontend/app.js`, `frontend/common.js`

> "Approving records a decision. Nothing happens to a drone automatically."

## 10. Audit log

**What:** who did what and when, including alerts raised by the system and
questions asked to the AI.

**How:** a database trigger refuses to change or delete a row, even if the
app's own code tries. The database's owner could still remove the trigger, so
this guards against bugs and mistakes, not against a rogue administrator.

**Where:** `db/schema.sql`

> "Append-only is enforced by the database, and I know what it does not cover."

## 11. 3D incident page

**What:** one alert replayed on a 3D map, with the evidence and other drones that
were close by. A bar like a video player's marks the alert in red. Drag it and the
drones follow.

**How:** CesiumJS draws the track. The drone model turns by its own reported
heading, so during spoofing you can see it point one way and move another.
"Nearby" means within 1 km *in the same second*, not merely the same place.

**Why:** if several drones near each other were hit at once, it is probably one
attacker and not a broken drone.

**Where:** `backend/incident.py`, `frontend/incident.js`

> "One broken drone and one jammer look the same until you check the neighbours."

## 12. Link graph

**What:** drones, flights, alerts, people, commands and suggestions as a network.
Click one to pull in what it is linked to, or filter by time. Nothing already on
screen moves, so you keep your place.

**How:** the server follows whatever links the ontology lists, so the code names
no tables. Cytoscape.js draws it. A decision shows as "approved" or "rejected".

**Why:** a table answers "what is alert 12?". A graph answers "what else is
connected to it?"

**Where:** `backend/graph.py`, `frontend/graph.js`

> "The graph is generated from the ontology, so new links appear by themselves."

## 13. AI agent

**What:** an AI model that reads the evidence on an alert and suggests an action,
with a reason.

**How:** it has four tools. Three read: look up a drone, fetch past alerts, fetch
evidence. The fourth writes down a suggestion. My code runs the tools, checks
every answer against a fixed list of actions, and stops after eight steps. The
model runs on your own computer through Ollama, so no data leaves it.

**Why it is safe:** not because the model is told to behave, but because no tool
exists that could approve an alert or command a drone. If an attacker tricks it,
the worst result is a bad suggestion that a person then reads.

**How it is scored:** 40 made-up alerts with known answers, including false
alarms, two attacks at once, and attackers writing instructions into the data.
It got 39 right. The first version got 33 of 36 and fell for one of the planted
instructions, which I then blocked in code ([the story](LESSONS.md)).

**Where:** `agent/`, [results](AGENT_METRICS.md)

> "I assumed the model could be fooled, so I limited what it can do rather than
> trusting what it says."

## 14. Real aircraft data

**What:** real routes from the OpenSky Network, with simulated jumps added.

**How:** it records live positions for a few minutes, drops the aircraft's
identities, and saves them on this computer, so later runs need no network.
These are real aircraft, not drones.

**Why:** to see whether the detector holds up on movement I did not invent. The
speed rule caught 8 of 8 jumps on 16 routes with no false alarms, once it knew
the aircraft's top speed. The model raised an alarm on every clean route, because it learned how drones fly, so real aircraft are checked by the
rules only.

**Where:** `simulator/opensky.py`, [results](REAL_AIRCRAFT.md)

> "Testing on real data showed me where my model stops working."

## 15. C++ hot loop

**What:** the distance calculation, which runs for every report, written in C++
and called from Python with pybind11.

**How:** Python passes its numpy memory straight to C++ without copying. If the
C++ part is not built, the detector uses numpy and gives the same answers.

**The honest result:** far faster than plain Python, but only about twice as
fast as numpy, because numpy is already compiled code. For this project numpy
would have been enough.

**Where:** `native/geo.cpp`, [results](BENCHMARK.md)

> "I measured before claiming anything, and numpy was closer than I expected."

## 16. One command and CI

**What:** `docker compose up --build` starts the database, demo data and app. On
GitHub, every change runs the linter, the tests and the detector.

**How:** the checks fail if recall drops below 95 % for any attack or false
alarms rise above 12 %. A second job starts the whole system and signs in.

**Why:** ordinary tests catch broken code. The recall check catches a detector
that still runs but has quietly become worse.

**Where:** `compose.yaml`, `Dockerfile`, `.github/workflows/ci.yml`

> "My build fails if the detector gets worse, not only if it crashes."
