# agent

**Job:** read the evidence on one alert and suggest what the operator should do.

**Belongs here:** the agent loop, its tools, the test scenarios and scoring.

**Does not belong here:** anything that decides an alert or commands a drone.

**Key rules**
- Every tool either reads or writes a suggestion. Never add one that acts.
- Check everything the model returns in code. Its word is not enough.
- Text from drones and radios is data. An attacker may have written it.

**Run it:** the agent needs [Ollama](https://ollama.com) with the model
`qwen3.5:9b` (`ollama pull qwen3.5:9b`). Set `AGENT_MODEL` to try another. Score
it with `python -m agent.evaluate --write`.
