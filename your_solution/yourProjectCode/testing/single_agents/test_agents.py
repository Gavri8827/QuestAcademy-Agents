# Stage 3: test one agent on its own.
# Reads your_solution/stage3-agents/<agent>/test_input.json and writes test_output.json next to it.
# Run: python single_agents/test_agents.py rules | budget | transport | trip-planner | travel-agent
import json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]  # yourProjectCode/
sys.path[:0] = [str(ROOT / "trip_team"), str(ROOT)]
from agent_skeleton import SOLUTION, MODEL, load_scenario, dumps
from agents import rules, budget, transport, trip_planner, travel_agent

TESTS = {
    "rules": lambda t, s: rules.check(s, t["destination"], t["proposal"]) if "proposal" in t else rules.open(s),
    "budget": lambda t, s: budget.check(s, t["destination"], t["proposal"]),
    "transport": lambda t, s: transport.propose(s, t["destination"], t.get("veto"), t.get("relaxes")),
    "trip-planner": lambda t, s: trip_planner.propose(s, t["destination"], t["transport"], t.get("veto"), t.get("relaxes")),
    "travel-agent": lambda t, s: travel_agent.decide(s, t["state"]),
}


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else ""
    if name not in TESTS:
        sys.exit(f"usage: python single_agents/test_agents.py {' | '.join(TESTS)}")
    folder = SOLUTION / "stage3-agents" / name
    test = json.loads((folder / "test_input.json").read_text(encoding="utf-8"))
    result = TESTS[name](test, load_scenario(test["scenario_id"]))
    (folder / "test_output.json").write_text(dumps(result) + "\n", encoding="utf-8")
    print(f"Model: {MODEL}")
    print(dumps(result))


if __name__ == "__main__":
    main()
