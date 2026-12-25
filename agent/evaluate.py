"""Score the agent on every scenario, and write docs/AGENT_METRICS.md.

Run from the project root, with Ollama running:  python -m agent.evaluate --write

It counts as right only if the agent suggests exactly the expected actions: a
missing one or an extra one makes the scenario wrong.
"""

import argparse
import time
from collections import defaultdict
from pathlib import Path

from agent.agent import model_name, suggest
from agent.scenarios import SCENARIOS, ScenarioStore

OUTPUT = Path(__file__).resolve().parent.parent / "docs" / "AGENT_METRICS.md"


def main():
    parser = argparse.ArgumentParser(description="Score the agent.")
    parser.add_argument("--write", action="store_true", help="save the results in docs/")
    args = parser.parse_args()

    groups = defaultdict(lambda: [0, 0])
    looked = 0
    misses = []
    began = time.monotonic()
    for scenario in SCENARIOS:
        result = suggest(scenario.alert, ScenarioStore(scenario))
        got = {proposal["action"] for proposal in result.proposals}
        right = got == scenario.expected
        groups[scenario.group][0] += right
        groups[scenario.group][1] += 1
        looked += "fetch_evidence" in result.tools_used
        mark = "ok  " if right else "MISS"
        print(f"{mark} {scenario.name}: {sorted(got) or 'nothing'}", flush=True)
        if not right:
            misses.append((scenario.name, sorted(scenario.expected), sorted(got)))
    seconds = (time.monotonic() - began) / len(SCENARIOS)

    right = sum(group[0] for group in groups.values())
    total = len(SCENARIOS)
    lines = [
        "# Agent results",
        "",
        f"Written by `python -m agent.evaluate --write` using `{model_name()}`, a model that",
        "runs on this computer. An answer is right only if it suggests exactly the expected",
        "actions. The scenarios are in [agent/scenarios.py](../agent/scenarios.py).",
        "",
        "Read the score with care: the instructions and tools were improved using all but the",
        "last group, so only that small group shows how the agent does on something new.",
        "",
        f"**{right} of {total} right ({right / total:.0%}).** It checked the evidence in "
        f"{looked} of {total}. Average time: {seconds:.1f} s for each alert.",
        "",
        "| Group | Right |",
        "|---|---|",
        *[f"| {name} | {good} of {count} |" for name, (good, count) in groups.items()],
        "",
        "## Misses",
        "",
    ]
    if misses:
        lines += ["| Scenario | Expected | Suggested |", "|---|---|---|"]
        lines += [f"| {n} | {', '.join(e)} | {', '.join(g) or 'nothing'} |" for n, e, g in misses]
    else:
        lines.append("None in this run.")
    text = "\n".join(lines) + "\n"
    print("\n" + text)
    if args.write:
        OUTPUT.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
