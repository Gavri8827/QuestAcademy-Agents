# Tests of the whole team: run one scenario with every agent call recorded, then judge the saved run.
# Nothing in the team changes: the agent functions are wrapped from here, only while a run is going.
#   run_case(case, folder)   -> runs run_team.run once and saves trip_plan, trace, steps.json and flow.html in the folder
#   judge_run(folder)        -> passed or not, and which agent caused each problem (from the saved files only)
# A run passes if validate.py passes and the decision is right (with the "ask Noa" checks when it is infeasible).
# A wrong step in a run that passed is only a warning.
import contextlib, copy, datetime, hashlib, importlib.util, io, json, pathlib, re, shutil, sys, time

HERE = pathlib.Path(__file__).resolve().parents[1]  # testing/
ROOT = HERE.parent  # yourProjectCode/
CODE = ROOT / "trip_team"
for p in (HERE / "single_agents", HERE / "run_viewer", ROOT, CODE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import run_team
from agent_skeleton import DATA_ROOT, MODEL, SOLUTION, load_json, load_scenario, dumps
from travel_data import HOTELS, TRANSPORT, destination
from view_trace import build_html  # draws flow.html
from run_and_view import CALLS  # which agent functions to record, and how to describe what each one got
from checks import (dow, first_last, travelers, passport_problem, same, ticket_cost, planner_cost, expected_budget,
                    check_rules_open, check_rules_check, check_budget, check_transport, check_trip_plan,
                    check_travel_agent)

DRAFTS = HERE / "drafts"
OUTPUTS_S0 = HERE / "outputs_s0"  # the runs of s0, the example scenario: only for tests, never handed in
CONNECTION = "connection"  # the "connection between agents": every step is fine but the result is wrong

# ---------- the cases and the decision each one must reach (only here, never in a prompt or in the team) ----------

SCENARIOS = ["s1", "s2", "s3", "s4"]
CASES = {  # case -> (scenario, changes made in memory only)
    "s0": ("s0", {}),
    **{s: (s, {}) for s in SCENARIOS},
    "s2_abroad": ("s2", {"abroad_only": True}),
}
EXPECTED = {
    "s0": {"status": "feasible", "destinations": ["ETH"]},
    "s1": {"status": "feasible", "destinations": ["ETH", "LON"]},
    "s2": {"status": "feasible", "destinations": ["ETH"]},
    "s3": {"status": "feasible", "destinations": ["ETH", "LON"]},
    "s4": {"status": "infeasible"},
    "s2_abroad": {"status": "infeasible"},
}


def case_scenario(case):
    sid, changes = CASES[case]
    scenario = load_json("output-format/example_scenario.json") if sid == "s0" else load_scenario(sid)
    return {**copy.deepcopy(scenario), **changes}


def runs_dir(case):
    """Where the runs of a case are saved: <this folder>/<timestamp>/<case>/run_<n>/."""
    return OUTPUTS_S0 if case == "s0" else DRAFTS


# ---------- running and recording ----------

def fingerprint():
    """Changes only when the team changes: agents, run_team, travel_data, agent_skeleton, the data files, the model."""
    files = sorted((ROOT / "agents").glob("*.py")) + [CODE / f for f in ("run_team.py", "travel_data.py", "agent_skeleton.py")]
    return _hash(files + sorted((DATA_ROOT / "data").glob("*.json")))


def noa_fingerprint():
    """For the answers of ask_noa.py only (table 3): never affects the team's runs."""
    return _hash([CODE / "ask_noa.py"])


def _hash(files):
    h = hashlib.sha256(MODEL.encode())
    for f in files:
        h.update(f.name.encode() + f.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


@contextlib.contextmanager
def recorded(steps):
    """Wrap every agent function so each call is added to steps, and put the originals back at the end."""
    originals = {(m, name): getattr(m, name) for m, name in CALLS}
    current = {}  # the last step the travel agent chose: gives every other call its round, destination and stage

    def wrap(module, name, describe):
        fn = originals[(module, name)]

        def call(*args):
            step = {"n": len(steps) + 1, "agent": module.NAME, "call": name, **current,
                    "time": datetime.datetime.now().isoformat(timespec="seconds"),
                    "input": copy.deepcopy(describe(*args)), "output": None, "error": None}
            steps.append(step)
            t0 = time.time()
            try:
                out = fn(*args)
                step["output"] = copy.deepcopy(out)
            except BaseException as e:
                step["error"] = repr(e)
                raise
            finally:
                step["seconds"] = round(time.time() - t0, 1)
            if name == "decide" and isinstance(out, dict):
                current.update({k: out.get(k) for k in ("round", "destination", "stage")})
                step.update(current)
            return out
        return call

    try:
        for (module, name), describe in CALLS.items():
            setattr(module, name, wrap(module, name, describe))
        yield
    finally:
        for (module, name), fn in originals.items():
            setattr(module, name, fn)


def drop_old_s0_runs(session):
    """s0 only: a new session replaces the older ones in outputs_s0/. The runs of all other cases are always kept."""
    for old in OUTPUTS_S0.iterdir():
        if old.is_dir() and old.name != session:
            shutil.rmtree(old)


def new_run_folder(session_dir, case):
    n = 1
    while (pathlib.Path(session_dir) / case / f"run_{n}").exists():
        n += 1
    folder = pathlib.Path(session_dir) / case / f"run_{n}"
    folder.mkdir(parents=True)
    return folder


def run_case(case, folder, scenario=None):
    """One full run from zero. A crash is recorded in steps.json, never raised."""
    folder = pathlib.Path(folder)
    if (SOLUTION / "outputs").resolve() in (folder.resolve(), *folder.resolve().parents):
        raise ValueError("a test run never writes to outputs/")
    scenario = scenario or case_scenario(case)
    steps, error, err = [], None, io.StringIO()
    original = run_team.load_scenario
    run_team.load_scenario = lambda sid: copy.deepcopy(scenario)
    try:
        with recorded(steps), contextlib.redirect_stderr(err):
            run_team.run(scenario["scenario_id"], folder)
        error = err.getvalue().split("  (trace so far")[0].strip() or None
    except Exception as e:
        error = f"run_team crashed: {e!r}"
    except BaseException as e:
        error = f"stopped: {e!r}"
        raise
    finally:
        run_team.load_scenario = original
        (folder / "steps.json").write_text(dumps({
            "case": case, "fingerprint": fingerprint(), "model": MODEL, "error": error,
            "scenario": scenario, "steps": steps}), encoding="utf-8")
        draw(folder)
    return folder


def draw(folder):
    """flow.html: the run viewer's picture of a saved run, made from its files (no model)."""
    folder = pathlib.Path(folder)
    run = _read(folder / "steps.json")
    sid = run["scenario"]["scenario_id"]
    try:
        page = build_html(run["case"], _read(folder / f"trace_{sid}.json"), _read(folder / f"trip_plan_{sid}.json"),
                          run["steps"], run["error"], run["scenario"])
    except Exception as e:  # a broken answer can break the picture, but never the run or its judging
        print(f"no flow.html for {folder}: {e!r}")
        return
    (folder / "flow.html").write_text(page, encoding="utf-8")


# ---------- the travel agent: which next step fits the state ----------

def blockers(scenario, dest):
    """The constraints that rejected a destination at the start."""
    out = ["abroad_only"] if scenario["abroad_only"] and not destination(dest)["abroad"] else []
    return out + (["passport"] if any(passport_problem(scenario, dest, t) for t in scenario["travelers"]) else [])


def passed(verdict, relaxes=()):
    """A checker approved, or (in an alternative) vetoed only the constraint that is given up."""
    if verdict.get("verdict") == "approve":
        return True
    if verdict.get("from") == "budget":
        return "budget" in relaxes
    broken = {v.get("rule") for v in verdict.get("violations") or []}
    return bool(broken) and broken <= set(relaxes)


def is_full(p):
    return bool(p and p.get("transport") and p.get("lodging") and p.get("days"))


def next_steps(scenario, state):
    """The steps the travel agent may choose now, from steps 1-7 of its prompt. Each one is an "expect" for
    check_travel_agent, plus the content it must pass on: "proposal", "veto" or "transport"."""
    if not state.get("allowed") and not state.get("rejected"):
        return [{"action": "send", "to": "rules", "destinations": scenario["destinations_allowed"]}]
    dest, stage, rnd = state.get("destination"), state.get("stage"), state.get("round") or 1
    msg, proposal = state.get("message") or {}, state.get("proposal") or {}
    sender = msg.get("from")
    here = {"action": "send", "destination": dest, "stage": stage, "round": rnd}
    alternatives = [
        {"action": "send", "to": "transport", "stage": "alternative", "round": 1,
         "relaxes_for": {d: blockers(scenario, d) for d in scenario["destinations_allowed"]}},
        {"action": "escalate"}]

    def move_on():
        left = [d for d in state.get("allowed") or [] if d not in state.get("tried", []) and d != dest]
        if left and stage != "alternative":
            return [{"action": "send", "to": "transport", "destination": left[0], "stage": "transport", "round": 1}]
        return alternatives

    if not dest:
        return move_on()
    if sender in ("transport", "trip_planner"):
        new = {"transport": msg.get("transport") if sender == "transport" else state.get("transport")}
        if sender == "trip_planner":
            new.update(lodging=msg.get("lodging"), days=msg.get("days"))
        return [{**here, "to": "rules", "proposal": new}]
    if not passed(msg, state.get("relaxes") or [] if stage == "alternative" else []):
        if rnd >= 3:
            return move_on()
        planner = is_full(proposal) if stage == "alternative" else stage == "trip_plan"
        return [{**here, "to": "trip_planner" if planner else "transport", "round": rnd + 1,
                 "has_veto": True, "veto": msg, **({"transport": state.get("transport")} if planner else {})}]
    if sender == "rules":
        return [{**here, "to": "budget", "same_proposal": True}]
    if stage == "trip_plan":
        return [{"action": "approve", "same_plan": True}]
    if stage == "alternative" and is_full(proposal):
        return alternatives
    return [{"action": "send", "to": "trip_planner", "destination": dest, "round": 1,
             "stage": "alternative" if stage == "alternative" else "trip_plan",
             "transport": proposal.get("transport")}]


PARTS = ["transport", "lodging", "days"]


def missing_documents(scenario, dest, plan):
    have = {(d.get("doc_id"), i) for d in plan.get("documents") or [] for i in d.get("traveler_ids", [])}
    return sorted({doc for doc in destination(dest)["documents"] for i in travelers(scenario) if (doc, i) not in have})


def travel_agent_problems(scenario, state, out):
    options = next_steps(scenario, state)
    want = next((o for o in options if (o["action"], o.get("to")) == (out.get("action"), out.get("to"))), options[0])
    # an empty stage or round on the way to a checker means "the same as now": run_team keeps the state's value
    ignore = {k for k in ("stage", "round") if want.get("to") in ("rules", "budget") and out.get(k) is None}
    errs = check_travel_agent(state, out, {k: v for k, v in want.items() if k not in ignore})
    if errs:
        return errs
    dest = out.get("destination")
    if out.get("to") == "transport" and out.get("round") == 1 and "passport" in (out.get("relaxes") or []):
        errs += needless_passport(state)
    if "proposal" in want:
        sent = out.get("proposal") or {}
        if not same(sent, want["proposal"], PARTS):
            errs.append("ההצעה שהעביר שונה מההצעה שקיבל")
        if lack := missing_documents(scenario, dest, sent):
            errs.append(f"העביר הצעה בלי המסמכים {', '.join(lack)}")
    if "transport" in want and not same({"transport": out.get("transport")}, {"transport": want["transport"]}, ["transport"]):
        errs.append("התחבורה שהעביר למתכנן שונה מזו שאושרה")
    if "veto" in want:
        veto = out["veto"]
        if want["veto"].get("overage") and veto.get("overage") != want["veto"]["overage"]:
            errs.append("העביר את הווטו עם סכום חריגה שונה")
        if not same(veto.get("proposal"), state.get("proposal"), PARTS):
            errs.append("העביר את הווטו בלי ההצעה שנפסלה, או עם הצעה אחרת")
    if out["action"] in ("approve", "escalate"):
        plan = out.get("trip_plan") or {}
        if plan.get("scenario_id") != scenario["scenario_id"]:
            errs.append(f"scenario_id שגוי: {plan.get('scenario_id')}")
        if out["action"] == "approve":
            errs += final_plan_problems(scenario, plan)
            if plan.get("destination") != state.get("destination"):
                errs.append("היעד בתוכנית שונה מהיעד שאושר")
        else:
            errs += alternatives_problems(scenario, state, plan) + ask_noa_problems(scenario, plan)
    return errs


def final_plan_problems(scenario, plan):
    errs, dest = [], plan.get("destination")
    if missing_documents(scenario, dest, plan):
        errs.append("חסרים מסמכים בתוכנית הסופית")
    total = expected_budget(scenario, dest, plan)[0]["total"]
    if (plan.get("budget") or {}).get("total") != total:
        errs.append(f"הסכום בתוכנית {(plan.get('budget') or {}).get('total')}, צריך להיות {total}")
    return errs


def alternatives_problems(scenario, state, plan):
    """Every alternative must be a full plan that rules and budget already checked, unchanged."""
    checked = [(p["plan"], p.get("last_verdict") or {}) for p in (state.get("plans") or {}).values()]
    checked.append((state.get("proposal") or {}, state.get("message") or {}))
    errs = []
    for alt in plan.get("alternatives") or []:
        dest = alt.get("destination")
        if not any(is_full(p) and same(p, alt, PARTS) and v.get("from") == "budget"
                   and passed(v, alt.get("relaxes") or []) for p, v in checked):
            errs.append(f"החלופה {dest} היא לא תוכנית שנבדקה אצל חוקים ותקציב")
        errs += final_plan_problems(scenario, alt)
    if any("passport" in (a.get("relaxes") or []) for a in plan.get("alternatives") or []):
        errs += needless_passport(state)
    return errs


def needless_passport(state):
    """Giving up the passport rule is offered only if there are not already 2 other plans that can be offered."""
    known = {d: (p["plan"], p.get("last_verdict") or {}, p.get("relaxes")) for d, p in (state.get("plans") or {}).items()}
    known[state.get("destination")] = (state.get("proposal"), state.get("message") or {}, state.get("relaxes"))
    ready = [d for d, (p, v, relaxes) in known.items() if is_full(p) and "passport" not in (relaxes or [])
             and v.get("from") == "budget" and passed(v, relaxes or ["budget"])]
    return [f"ויתור על הדרכון בלי צורך: כבר יש 2 חלופות אחרות ({', '.join(ready)})"] if len(ready) >= 2 else []


# ---------- asking Noa ----------

GIVES_UP = {"budget": ("תקציב", "תקר", "חורג", "חריג"), "passport": ("דרכון",),
            "abroad_only": ('חו"ל', "חוץ לארץ", "בארץ", "בישראל"), "everyone_travels": ("לא כולם", "בלי", "ללא")}


def ask_noa_problems(scenario, plan):
    """The alternatives give up at least 2 different constraints from the "relaxes" list, and the question names every
    alternative, what it gives up, and by how much when it is money."""
    q = str(plan.get("question_for_human") or "").replace("״", '"').replace("”", '"').replace("''", '"')
    errs = []
    used = {r for alt in plan.get("alternatives") or [] for r in alt.get("relaxes") or []} & VALIDATE.RELAX_KEYS
    if len(used) < 2:
        errs.append(f"החלופות צריכות להשתמש ב-2 ויתורים שונים מתוך relaxes, יש {len(used)}: {', '.join(sorted(used))}")
    amounts = {int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", q)}
    for alt in plan.get("alternatives") or []:
        dest = alt.get("destination")
        name, relaxes = destination(dest)["name"], alt.get("relaxes") or []
        if dest not in q and name not in q:
            errs.append(f"השאלה לא מזכירה את החלופה {name}")
        for r in relaxes:
            if not any(w in q for w in GIVES_UP.get(r, ())):
                errs.append(f"השאלה לא אומרת שב{name} מוותרים על {r}")
        if "budget" in relaxes:
            over = expected_budget(scenario, dest, alt)[1]
            if not over:
                errs.append(f"החלופה {name} מוותרת על התקציב אבל לא חורגת ממנו")
            for who, amount in over.items():
                if amount not in amounts:
                    who = "הקבוצה" if who == "group" else travelers(scenario)[who]["name"]
                    errs.append(f"השאלה לא אומרת בכמה חורגים ב{name}: {who} ב-{amount:,}")
            if set(over) - {"group"} and "אישי" not in q:
                errs.append(f"השאלה לא אומרת שב{name} יש חריגה מתקציב אישי של מטייל")
    return errs


# ---------- judging one step ----------

def cheapest_beds(scenario, dest):
    """The lowest possible lodging cost: (for the group, per traveler). Only hotels each traveler can climb to."""
    first, last = first_last(scenario)
    nights = (datetime.date.fromisoformat(last) - datetime.date.fromisoformat(first)).days
    people = scenario["travelers"]

    def price(kind, who):
        fits = [h["room_price_per_night"][kind] for h in HOTELS.values() if h["city"] == dest
                and all(t["max_steps"] is None or h["steps"] <= t["max_steps"] for t in who)]
        return min(fits, default=float("inf")) * nights

    def group(left):
        if not left:
            return 0
        t, rest = left[0], left[1:]
        return min([price("single", [t]) + group(rest)] +
                   [price("double", [t, o]) + group([x for x in rest if x is not o]) for o in rest])

    return group(people), {t["id"]: min([price("single", [t])] + [price("double", [t, o]) / 2 for o in people if o is not t])
                           for t in people}


def cheapest_tickets(scenario, dest):
    one = 0
    for direction, day in zip(("outbound", "return"), first_last(scenario)):
        one += min((t["price_pp"] for t in TRANSPORT.values()
                    if t["city"] == dest and t["direction"] == direction and dow(day) in t["days"]), default=0)
    return one * len(scenario["travelers"]), {t["id"]: one for t in scenario["travelers"]}


def possible_veto(veto, old_costs, cheapest):
    """The veto without the overages nobody could save (even the cheapest option costs more than that).
    None if the old proposal was already the cheapest there is: then nothing better could be proposed."""
    if not veto or not veto.get("overage"):
        return veto
    group, each = cheapest
    can_save = {k: sum(old_costs.values()) - group if k == "group" else old_costs.get(k, 0) - each.get(k, 0)
                for k in veto["overage"]}
    if all(v <= 0 for v in can_save.values()):
        return None
    return {**veto, "overage": {k: v for k, v in veto["overage"].items() if can_save[k] >= v}}


def step_problems(scenario, step):
    """What is wrong in one step alone ([] = fine), given the input it got."""
    if step["error"]:
        return [f"הסוכן קרס או לא החזיר JSON תקין: {step['error']}"]
    out, got = step["output"], step["input"]
    if not isinstance(out, dict):
        return [f"התשובה היא לא אובייקט JSON: {out!r}"]
    agent, dest = step["agent"], got.get("destination")
    try:
        if agent == "travel_agent":
            return travel_agent_problems(scenario, got["state"], out)
        if agent == "rules":
            return check_rules_open(scenario, out) if step["call"] == "open" \
                else check_rules_check(scenario, dest, got["proposal"], out)
        if agent == "budget":
            return check_budget(scenario, dest, got["proposal"], out)
        veto = got.get("veto")
        before = (veto or {}).get("proposal") or {}
        if agent == "transport":
            veto = possible_veto(veto, ticket_cost(before.get("transport") or []), cheapest_tickets(scenario, dest))
            return check_transport(scenario, dest, out, veto)
        if veto:
            veto = possible_veto(veto, planner_cost(scenario, dest, before), cheapest_beds(scenario, dest))
        return check_trip_plan(scenario, dest, got["transport"], out, veto)
    except Exception as e:  # a missing field, an unknown id, a wrong type
        return [f"תשובה במבנה לא תקין: {e!r}"]


# ---------- judging a whole run ----------

def _load_validator():
    """validate.py exactly as it is, used as a module (so a case with changes is checked against its own scenario)."""
    path = DATA_ROOT / "selfValidationTool" / "validate.py"
    spec = importlib.util.spec_from_file_location("quest_validate", path)
    module = importlib.util.module_from_spec(spec)
    before, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = before
    return module


VALIDATE = _load_validator()
WORLD = VALIDATE.World(str(DATA_ROOT / "data"))


def decision_problems(scenario, plan, trace, expected):
    if plan.get("status") != expected["status"]:
        return [f"ההחלטה {plan.get('status')}, צריך להיות {expected['status']}"]
    if expected["status"] == "infeasible":
        return ask_noa_problems(scenario, plan)
    errs = []
    if plan.get("destination") not in expected["destinations"]:
        errs.append(f"היעד {plan.get('destination')}, צריך להיות {' או '.join(expected['destinations'])}")
    if any(e.get("action") == "escalate" for e in trace) or plan.get("question_for_human") or plan.get("alternatives"):
        errs.append("פנו לנועה בלי צורך")
    return errs


def result_problems(run, plan, trace, expected):
    if run["error"]:
        return [run["error"]]
    if not isinstance(plan, dict) or not isinstance(trace, list):
        return ["לא נשמרה תוכנית"]
    scenario = run["scenario"]
    try:
        # the validator adds working fields to the plan, so it gets a copy
        return (VALIDATE.check_trip_plan(WORLD, scenario, copy.deepcopy(plan))[0]
                + VALIDATE.check_trace(trace, scenario, plan.get("status"))[0]
                + decision_problems(scenario, plan, trace, expected))
    except Exception as e:
        return [f"תוכנית במבנה לא תקין: {e!r}"]


def _read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def right_steps(scenario, step):
    """For a wrong step of the travel agent: the steps it could have chosen (only to explain it in the report)."""
    try:
        return next_steps(scenario, step["input"]["state"]) if step["agent"] == "travel_agent" else []
    except Exception:  # a broken state: there is nothing to explain from it
        return []


def suspect(run, plan, result, problems, fixed):
    """The index of the wrong step that made the run fail: from what is wrong at the end, back to its cause."""
    for i, p in enumerate(problems):
        if set(p["what"]) & set(result):  # this step itself wrote what is wrong
            return i
    # the destinations where the run went wrong: where it stopped, the bad alternatives, or the final plan
    if run["error"]:
        bad = {run["steps"][-1].get("destination")} if run["steps"] else set()
    else:
        alts = (plan or {}).get("alternatives") or []
        numbers = {int(m[1]) for r in result if (m := re.match(r"alternative (\d+):", r))}
        bad = {alts[n - 1].get("destination") for n in numbers if n <= len(alts)} or {(plan or {}).get("destination")}
    bad.discard(None)

    def replaced(p):
        """A newer proposal of the same agent for this destination came later, so this mistake did not reach the end."""
        makers = [s for s in run["steps"] if s["agent"] in ("transport", "trip_planner")
                  and s.get("destination") == p["data"].get("destination")]
        last = next((s for s in reversed(makers) if s["n"] <= p["step"]), None)
        return bool(last) and any(s["agent"] == last["agent"] and s["n"] > last["n"] for s in makers)

    for i, p in enumerate(problems):
        if p["data"].get("destination") in bad and not replaced(p):
            return i
    return fixed.index(False) if False in fixed else 0


def judge_run(folder, expected=None):
    """{"passed", "result": what is wrong at the end, "problems": [{"step", "agent", "what", "kind"}], ...}.
    Each wrong step also has "data" (the whole step) and "should" (the travel agent's right steps), for the report.
    kind "failure" = the suspect in a run that failed (see suspect). The rest: "warning"."""
    folder = pathlib.Path(folder)
    run = _read(folder / "steps.json")
    sid = run["scenario"]["scenario_id"]
    plan, trace = _read(folder / f"trip_plan_{sid}.json"), _read(folder / f"trace_{sid}.json")
    result = result_problems(run, plan, trace, expected or EXPECTED[run["case"]])

    problems, fixed = [], []
    judged = [(s, step_problems(run["scenario"], s)) for s in run["steps"]]
    for k, (s, errs) in enumerate(judged):
        if errs:
            problems.append({"step": s["n"], "agent": s["agent"], "what": errs, "kind": "warning",
                             "data": s, "should": right_steps(run["scenario"], s)})
            # fixed = the same agent did the same job right later in the run (a wrong turn of the manager is not a job)
            fixed.append(s["agent"] != "travel_agent" and any(
                not e and all(t.get(f) == s.get(f) for f in ("agent", "call", "destination", "stage"))
                for t, e in judged[k + 1:]))
    if result:
        if problems:
            problems[suspect(run, plan, result, problems, fixed)]["kind"] = "failure"
        else:
            problems = [{"step": None, "agent": CONNECTION, "what": result, "kind": "failure"}]
    return {"folder": folder, "case": run["case"], "n": folder.name.removeprefix("run_"), "passed": not result,
            "result": result, "problems": problems, "plan": plan, "scenario": run["scenario"],
            "fingerprint": run["fingerprint"]}


def recent_runs(case, limit=3):
    """The last runs of a case that were made with the current code, data and model, oldest first."""
    now = fingerprint()
    folders = [p.parent for p in runs_dir(case).glob(f"*/{case}/run_*/steps.json")]
    folders.sort(key=lambda f: (f.parents[1].name, int(f.name.removeprefix("run_"))))
    same_code = [f for f in folders if (_read(f / "steps.json") or {}).get("fingerprint") == now]
    return [judge_run(f) for f in same_code[-limit:]]
