# Copies one passing run of each of s1-s4 to your_solution/outputs/.
# Only if the last 3 runs of all 4 scenarios passed, with the current code, data and model. Otherwise it refuses.
#   python full_team/publish.py
import shutil, sys

from team import SCENARIOS, SOLUTION, recent_runs

NEEDED = 3


def refusals(runs):
    """Why publishing is not allowed ([] = allowed). runs: {scenario: its last runs}."""
    why = []
    for sid, last in runs.items():
        good = sum(r["passed"] for r in last)
        if len(last) < NEEDED:
            why.append(f"{sid}: only {len(last)} of {NEEDED} runs with the current code")
        elif good < NEEDED:
            why.append(f"{sid}: only {good} of the last {NEEDED} runs passed")
    return why


def main():
    runs = {sid: recent_runs(sid, NEEDED) for sid in SCENARIOS}
    if why := refusals(runs):
        sys.exit("Not published:\n  " + "\n  ".join(why))
    for sid, last in runs.items():
        for name in (f"trip_plan_{sid}.json", f"trace_{sid}.json"):
            shutil.copyfile(last[-1]["folder"] / name, SOLUTION / "outputs" / name)
        print(f"{sid}: published {last[-1]['folder']}")


if __name__ == "__main__":
    main()
