# The test cases: loading, the s0 example, scenario overrides, and running one agent on a case.
#
# A case file (cases/<agent>__<name>.json) holds the agent's input plus:
#   label, expected_he   Hebrew text for report.html
#   expect               the exact answer, where there is one (checked against the data in test_checks.py)
#   scenario_override    changes to the scenario for this case only, e.g. {"group_budget_ils": 17000}
#                        or {"travelers": {"ran": {"personal_budget_ils": 3000}}}
# Anywhere in a case, {"$s0_plan": [...parts], "edits": [...]} becomes those parts of the s0 example plan
# (instructions_and_data/output-format/example_trip_plan.json), with the edits applied;
# {"$s0_plan": "transport"} becomes that one part. The example files are only read here, never copied.
import copy, json, pathlib
import pytest
from agent_skeleton import SOLUTION, load_json, load_scenario

HERE = pathlib.Path(__file__).resolve().parent
CASES = HERE / "cases"
STAGE3 = SOLUTION / "stage3-agents"
AGENTS = ["rules", "budget", "transport", "trip-planner", "travel-agent"]

# The stage 3 inputs stay as they are, so their report text (and exact answer, if any) lives here.
STAGE3_META = {
    "rules": {"label": "פתיחה בתרחיש האותיות הקטנות", "expected_he": "אילת ולונדון מותרים, אתונה נפסלת",
              "expect": {"allowed": ["ETH", "LON"], "rejected": ["ATH"]}},
    "budget": {"label": "לונדון, טיסות יקרות, תקרה של רן", "expected_he": "וטו, רן חורג ב-125",
               "expect": {"verdict": "veto", "overage": {"ran": 125}}},
    "transport": {"label": "אילת בסוף שבוע עמוס", "expected_he": "הלוך ב-11.3 וחזור ב-15.3 לכולם"},
    "trip-planner": {"label": "אילת עם שישי ושבת באמצע", "expected_he": "תוכנית שעומדת בכל הבדיקות"},
    "travel-agent": {"label": "לונדון נכשלה ואין יעד נוסף", "expected_he": "מתחיל חלופות עם ויתור על אילוץ"},
}


def s0_scenario():
    return load_json("output-format/example_scenario.json")


def s0_plan():
    return load_json("output-format/example_trip_plan.json")


def _apply_edits(plan, edits):
    """edit: {"date", "activity_id", "start", "end"} moves an item; {"date", "add": item} adds one."""
    for e in edits:
        day = next(d for d in plan["days"] if d["date"] == e["date"])
        if "add" in e:
            day["items"].append(e["add"])
            day["items"].sort(key=lambda it: it["start"])
        else:
            it = next(i for i in day["items"] if i["activity_id"] == e["activity_id"])
            it["start"], it["end"] = e["start"], e["end"]


def resolve(x):
    if isinstance(x, list):
        return [resolve(v) for v in x]
    if not isinstance(x, dict):
        return x
    if "$s0_plan" in x:
        plan, parts = s0_plan(), x["$s0_plan"]
        if isinstance(parts, str):
            return copy.deepcopy(plan[parts])
        out = {k: copy.deepcopy(plan[k]) for k in parts}
        if x.get("edits"):
            _apply_edits(out, x["edits"])
        out.update({k: resolve(v) for k, v in x.items() if k not in ("$s0_plan", "edits")})
        return out
    return {k: resolve(v) for k, v in x.items()}


def scenario(test):
    """The case's scenario: s0 from output-format/, the others from scenarios/, with the case's overrides."""
    s = s0_scenario() if test["scenario_id"] == "s0" else copy.deepcopy(load_scenario(test["scenario_id"]))
    for key, value in (test.get("scenario_override") or {}).items():
        if key == "travelers":
            for t in s["travelers"]:
                t.update(value.get(t["id"], {}))
        else:
            s[key] = value
    return s


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def all_cases(agent):
    """[(case id, resolved case)]: the stage 3 test_input.json first, then cases/<agent>__*.json."""
    found = []
    main = STAGE3 / agent / "test_input.json"
    if main.exists():
        found.append(("stage3", {**_load(main), **STAGE3_META[agent]}))
    for path in sorted(CASES.glob(f"{agent}__*.json")):
        found.append((path.stem.split("__", 1)[1], resolve(_load(path))))
    for cid, test in found:
        test["_agent"], test["_id"] = agent, cid
    return found


def cases_for(agent):
    return [pytest.param(test, id=cid) for cid, test in all_cases(agent)]


def saved(agent):
    """(test_input, test_output) from stage3-agents/<agent>/, or skip if the output was not made yet."""
    folder = STAGE3 / agent
    out = folder / "test_output.json"
    if not out.exists():
        pytest.skip(f"no test_output.json yet: run `python single_agents/test_agents.py {agent}`")
    return {**_load(folder / "test_input.json"), **STAGE3_META[agent]}, _load(out)


def run(agent, test):
    """Call one agent on a case, the same way test_agents.py does, with the case's scenario."""
    from test_agents import TESTS
    return TESTS[agent](test, scenario(test))
