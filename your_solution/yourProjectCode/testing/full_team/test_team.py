# Offline tests of the whole team: run_team with fake agents (no model, free).
#   1. The connection: what run_team does with every kind of answer.
#   2. The tracking: one planted mistake per agent, and the right agent is blamed.
#   3. Asking Noa: when it must happen, when it must not, and what the question must say.
# The fake agents answer correctly from the data. A test changes one answer to create its situation.
import copy
import pytest
import run_team
from agents import rules, budget, transport, trip_planner, travel_agent
from cases import all_cases, s0_plan, s0_scenario, scenario
from checks import (dow, expected_budget, expected_open, first_last,
                    proposal_violations)
import team as team_code
from team import (CONNECTION, EXPECTED, blockers, case_scenario, cheapest_beds, cheapest_tickets, decision_problems,
                  is_full, judge_run, next_steps, passed, run_case, _read)
from test_travel_agent import STAGE3_EXPECT
from travel_data import HOTELS, TRANSPORT, destination, passport_dates, traveler_times, trip_dates

S0 = s0_scenario()
S0_EXPECTED = EXPECTED["s0"]


# ---------- fake agents that answer correctly ----------

def fake_open(s, destinations=None):
    allowed, rejected, documents = expected_open(s, destinations)
    return {"allowed": allowed, "rejected": [{"destination": d, "reason": "; ".join(r)} for d, r in rejected.items()],
            "documents": {d: [{"doc_id": k, "traveler_ids": sorted(v)} for k, v in docs.items()]
                          for d, docs in documents.items()}}


def fake_rules(s, dest, proposal):
    found = proposal_violations(s, dest, proposal)
    return {"verdict": "veto" if found else "approve",
            "violations": [{"rule": r, "traveler": t, "item": i, "detail": d} for r, t, i, d in found]}


def fake_budget(s, dest, proposal):
    costs, over = expected_budget(s, dest, proposal)
    out = {"per_traveler": costs["per_traveler"], "total": costs["total"]}
    if over:
        return {**out, "verdict": "veto", "overage": over, "reason": f"חריגה: {over}"}
    return {**out, "verdict": "approve", "budget": {"total": costs["total"], "by_category": costs["by_category"]}}


def fake_transport(s, dest, veto=None, relaxes=None):
    """The s0 example for s0 in Eilat, else the cheapest tickets."""
    if s["scenario_id"] == "s0" and dest == "ETH":
        return {"transport": s0_plan()["transport"], "tradeoffs": []}
    out = []
    for direction, day in zip(("outbound", "return"), first_last(s)):
        t = min((t for t in TRANSPORT.values() if t["city"] == dest and t["direction"] == direction
                 and dow(day) in t["days"]), key=lambda t: t["price_pp"])
        out.append({"transport_id": t["id"], "date": day, "traveler_ids": [x["id"] for x in s["travelers"]]})
    return {"transport": out, "tradeoffs": []}


def fake_planner(s, dest, tickets, veto=None, relaxes=None):
    """The s0 example for s0 in Eilat, else the cheapest hotel that fits everyone, and free days."""
    if s["scenario_id"] == "s0" and dest == "ETH":
        return {k: s0_plan()[k] for k in ("lodging", "days", "tradeoffs")}
    h = min((h for h in HOTELS.values() if h["city"] == dest
             and all(t["max_steps"] is None or h["steps"] <= t["max_steps"] for t in s["travelers"])),
            key=lambda h: h["room_price_per_night"]["double"])
    first, last = first_last(s)
    return {"lodging": [{"hotel_id": h["id"], "check_in": first, "check_out": last, "rooms": [
                {"room_type": "double", "traveler_ids": ["noa", "dana"]},
                {"room_type": "double", "traveler_ids": ["itai", "ran"]},
                {"room_type": "single", "traveler_ids": ["yael"]}]}],
            "days": [{"date": d.isoformat(), "items": []} for d in trip_dates(s)], "tradeoffs": []}


def question(s, alternatives):
    parts = []
    for a in alternatives:
        text = {"abroad_only": 'מוותרים על הדרישה לחו"ל', "passport": "מוותרים על כלל הדרכון"}.get(a["relaxes"][0])
        over = expected_budget(s, a["destination"], a)[1]
        parts.append(f"{destination(a['destination'])['name']}: " + (text or "חורגים מהתקציב, " + ", ".join(
            f"{'תקציב הקבוצה' if k == 'group' else 'התקציב האישי של ' + k} ב-{v:,}" for k, v in over.items())))
    return "איזו חלופה את מעדיפה? " + "; ".join(parts)


def fake_travel_agent(s, state):
    """Writes the message for the step that team.next_steps allows (checked below against the travel-agent cases)."""
    options = next_steps(s, state)
    dest, msg = state.get("destination"), state.get("message") or {}
    if options[-1]["action"] == "escalate":
        done = {d: p for d, p in state["plans"].items()}
        if is_full(state.get("proposal")):
            done[dest] = {"plan": state["proposal"], "last_verdict": msg, "relaxes": state.get("relaxes")}
        ready = []
        for d, p in done.items():
            relaxes = p.get("relaxes") or blockers(s, d) or ["budget"]
            if p["last_verdict"]["from"] == "budget" and passed(p["last_verdict"], relaxes):
                ready.append({**copy.deepcopy(p["plan"]), "traveler_ids": [t["id"] for t in s["travelers"]], "relaxes": relaxes,
                              "budget": {"total": expected_budget(s, d, p["plan"])[0]["total"]}})
        if len(ready) >= 2:
            return {"action": "escalate", "trip_plan": {
                "scenario_id": s["scenario_id"], "status": "infeasible", "violated_constraints": ["אין יעד שמתאים לכולם"],
                "question_for_human": question(s, ready), "alternatives": ready}}
        new = next(d for d in s["destinations_allowed"]
                   if d not in [a["destination"] for a in ready] and blockers(s, d) != ["passport"])
        return {"action": "send", "to": "transport", "destination": new, "stage": "alternative", "round": 1,
                "relaxes": blockers(s, new) or ["budget"], "reason": "בונים חלופה"}
    step = options[0]
    out = {k: v for k, v in step.items() if k in ("action", "to", "destination", "destinations", "stage", "round", "transport")}
    out["reason"] = "הצעד הבא"
    if step["action"] == "approve":
        return {"action": "approve", "trip_plan": {"scenario_id": s["scenario_id"], "status": "feasible",
                                                   **state["proposal"], "budget": msg["budget"]}}
    if step["to"] == "rules" and "proposal" in step:
        docs = [{"doc_id": d, "traveler_ids": [t["id"] for t in s["travelers"]]} for d in destination(dest)["documents"]]
        out["proposal"] = {"destination": dest, "documents": docs, "tradeoffs": [],
                           **{k: v for k, v in step["proposal"].items() if v is not None}}
    if step["to"] == "budget":
        out["proposal"] = state["proposal"]
    if step.get("has_veto"):
        out["veto"] = {**{k: msg[k] for k in ("from", "violations", "overage", "reason") if msg.get(k)},
                       "proposal": state["proposal"]}
    return out


FAKES = {(travel_agent, "decide"): fake_travel_agent, (rules, "open"): fake_open, (rules, "check"): fake_rules,
         (budget, "check"): fake_budget, (transport, "propose"): fake_transport, (trip_planner, "propose"): fake_planner}


@pytest.fixture
def team(monkeypatch, tmp_path):
    """team(s, {(module, function): fake}) runs the team once -> (folder, steps.json, trace, trip_plan)."""
    def go(s=S0, changed=None):
        for (module, name), fn in {**FAKES, **(changed or {})}.items():
            # each agent gets and returns its own copy, like a real call
            monkeypatch.setattr(module, name, lambda *a, fn=fn: copy.deepcopy(fn(*copy.deepcopy(a))))
        folder = tmp_path / "run_1"
        folder.mkdir()
        run_case("offline", folder, s)
        sid = s["scenario_id"]
        return folder, _read(folder / "steps.json"), _read(folder / f"trace_{sid}.json"), _read(folder / f"trip_plan_{sid}.json")
    return go


def once(good, bad, when=lambda *a: True):
    """A fake that gives the bad answer the first time "when" is true, and the good one otherwise."""
    used = []

    def fn(*args):
        if not used and when(*args):
            used.append(1)
            return bad(*args)
        return good(*args)
    return fn


def path(run):
    return [(s["agent"], s["round"]) for s in run["steps"] if s["agent"] != "travel_agent"]


# ---------- 1. the connection ----------

def test_all_approve(team):
    folder, run, trace, plan = team()
    assert run["error"] is None
    assert [a for a, _ in path(run)] == ["rules", "transport", "rules", "budget", "trip_planner", "rules", "budget"]
    approved = [s for s in run["steps"] if s["agent"] == "budget"][-1]["input"]["proposal"]
    assert plan["status"] == "feasible"
    for part in ("destination", "transport", "lodging", "days", "documents", "tradeoffs"):
        assert plan[part] == run_team.clean_plan(copy.deepcopy(approved))[part]
    verdict = judge_run(folder, S0_EXPECTED)
    assert verdict["passed"] and verdict["problems"] == [], verdict


def test_relaxes_reaches_the_proposers(team):
    """Transport and trip planner get "relaxes" as the travel agent wrote it, also if it did not repeat it, and
    get nothing outside an alternative."""
    def forgets(s, state):
        out = fake_travel_agent(s, state)
        if out.get("to") == "trip_planner":
            out.pop("relaxes", None)
        return out
    folder, run, *_ = team(case_scenario("s4"), {(travel_agent, "decide"): forgets})
    calls = [s for s in run["steps"] if s["agent"] in ("transport", "trip_planner")]
    assert {s["stage"] for s in calls} >= {"transport", "alternative"}
    for s in calls:
        want = blockers(run["scenario"], s["destination"]) or ["budget"] if s["stage"] == "alternative" else None
        assert s["input"]["relaxes"] == want, s["n"]


def test_vetoed_proposal_leaves_the_state(team):
    """After a veto, the travel agent sees only the corrected version. The proposer still gets the old one."""
    folder, run, *_ = team(case_scenario("s4"))
    seen = 0
    for before, s in zip(run["steps"], run["steps"][1:]):
        if s["agent"] != "travel_agent":
            continue
        state = s["input"]["state"]
        if before["agent"] in ("transport", "trip_planner") and before["input"]["veto"]:
            assert "proposal" not in state
            assert before["input"]["veto"]["proposal"]
            seen += 1
        assert "vetoed_proposal" not in state, s["n"]
    assert seen


def test_traveler_times_agree_with_the_validator():
    for t in TRANSPORT.values():
        one = [{"transport_id": t["id"], "date": "2027-03-07", "traveler_ids": ["noa"]}]
        row, = traveler_times(t["city"], one)
        transfer, timing = destination(t["city"])["transfer_min"], team_code.VALIDATE
        if t["direction"] == "outbound":
            assert timing.tmin(row["earliest_start"]) == timing.tmin(t["arrive"]) + transfer
        else:
            wait = 180 if t["mode"] == "flight" else 30
            assert timing.tmin(row["must_leave_by"]) == timing.tmin(t["depart"]) - wait - transfer


def test_passport_dates_agree_with_the_validator():
    for case in team_code.CASES:
        s = case_scenario(case)
        rows = passport_dates(s, s["destinations_allowed"])
        assert {r["destination"] for r in rows} == {"ATH", "LON"}  # Eilat has no passport rule
        assert len(rows) == 2 * len(s["travelers"])
        end = team_code.VALIDATE.d_of(s["trip"]["end_date"])
        for r in rows:
            rule = destination(r["destination"])["passport"]
            need = team_code.VALIDATE.add_months(end, rule.get("min_validity_months_after_departure", 0))
            assert r["must_be_valid_until"] == str(need)
            assert (r["days_to_spare"] < 0) == (team_code.VALIDATE.d_of(r["passport_expires"]) < need)


def test_passport_alternative_only_when_needed():
    full = {"transport": [1], "lodging": [1], "days": [1]}
    over = {"from": "budget", "verdict": "veto", "overage": {"group": 5}}
    state = {"plans": {"LON": {"plan": full, "last_verdict": over}}, "destination": "ETH", "proposal": full,
             "message": {"from": "budget", "verdict": "approve"}, "relaxes": ["abroad_only"]}
    assert team_code.needless_passport(state)
    assert not team_code.needless_passport({**state, "plans": {}})


def test_s0_runs_have_their_own_folder(team, monkeypatch, tmp_path):
    """s0 is saved in outputs_s0/ and found there for the report. It is never one of the published scenarios."""
    assert case_scenario("s0") == S0 and "s0" not in team_code.SCENARIOS
    assert team_code.runs_dir("s0") == team_code.HERE / "outputs_s0"
    assert all(team_code.runs_dir(c) == team_code.DRAFTS for c in team_code.CASES if c != "s0")
    team()  # puts the fake agents in place
    monkeypatch.setattr(team_code, "OUTPUTS_S0", tmp_path / "outputs_s0")
    folder = run_case("s0", team_code.new_run_folder(team_code.runs_dir("s0") / "2026-01-01_00-00-00", "s0"))
    assert {f.name for f in folder.iterdir()} == {"trip_plan_s0.json", "trace_s0.json", "steps.json", "flow.html"}
    last, = team_code.recent_runs("s0")
    assert last["folder"] == folder and last["passed"], last
    new = run_case("s0", team_code.new_run_folder(team_code.runs_dir("s0") / "2026-01-02_00-00-00", "s0"))
    team_code.drop_old_s0_runs("2026-01-02_00-00-00")  # a new session replaces the older one
    assert not folder.exists() and [r["folder"] for r in team_code.recent_runs("s0")] == [new]


VETO = {"rules": lambda *a: {"verdict": "veto", "violations": [{"rule": "timing", "traveler": "dana", "item": None, "detail": "וטו לבדיקה"}]},
        "budget": lambda *a: {"verdict": "veto", "overage": {"group": 100}, "reason": "וטו לבדיקה", "total": 0, "per_traveler": {}}}
CHECK = {"rules": (rules, "check"), "budget": (budget, "check")}


@pytest.mark.parametrize("proposer", ["transport", "trip_planner"])
@pytest.mark.parametrize("checker", ["budget", "rules"])
def test_one_veto_then_approve(team, checker, proposer):
    in_stage = lambda s, dest, p: bool(p.get("lodging")) == (proposer == "trip_planner")
    _, run, trace, plan = team(changed={CHECK[checker]: once(FAKES[CHECK[checker]], VETO[checker], in_stage)})
    assert run["error"] is None and plan["status"] == "feasible"
    k = next(k for k, s in enumerate(run["steps"]) if (s["output"] or {}).get("verdict") == "veto")
    back = run["steps"][k + 2]  # the travel agent, then the agent that proposed
    assert (back["agent"], back["round"]) == (proposer, 2)
    assert back["input"]["veto"]["from"] == checker and "וטו לבדיקה" in str(back["input"]["veto"])
    assert path(run)[path(run).index((proposer, 2)) + 1:][:2] == [("rules", 2), ("budget", 2)]
    assert [e["action"] for e in trace].count("veto") == 2  # Athens at the start, and this one
    assert trace[-1]["action"] == "approve"


def test_budget_always_vetoes(team):
    _, run, trace, plan = team(changed={(budget, "check"): VETO["budget"]})
    assert run["error"] is None and plan["status"] == "infeasible"
    normal = [s for s in run["steps"] if s["agent"] == "budget" and s["stage"] != "alternative"]
    assert [(s["destination"], s["round"]) for s in normal] == [("ETH", 1), ("ETH", 2), ("ETH", 3),
                                                              ("LON", 1), ("LON", 2), ("LON", 3)]
    assert trace[-1]["action"] == "escalate"
    assert max(e["round"] for e in trace) == 3


def test_endless_loop_is_stopped(team):
    """A travel agent that never finishes is stopped, and nothing is approved for it."""
    first = lambda s, state: {"action": "send", "to": "rules", "destinations": ["ETH"], "round": 1}
    _, run, _, plan = team(changed={(travel_agent, "decide"): first})
    assert "stopped after" in run["error"] and plan is None


@pytest.mark.parametrize("too_early", ["after_rules_only", "after_new_proposal"])
def test_no_approval_before_both_checked_the_last_version(team, too_early):
    def decide(s, state):
        msg = state.get("message") or {}
        now = msg.get("from") == ("rules" if too_early == "after_rules_only" else "trip_planner") and state.get("stage") == "trip_plan"
        if now:
            return {"action": "approve", "trip_plan": {"scenario_id": "s0", "status": "feasible"}}
        return fake_travel_agent(s, state)
    folder, run, _, plan = team(changed={(travel_agent, "decide"): decide})
    assert "rules and budget did not both approve" in run["error"] and plan is None
    assert judge_run(folder, S0_EXPECTED)["problems"][0]["agent"] == "travel_agent"


def crash(*a):
    raise RuntimeError("boom")


@pytest.mark.parametrize("module, name", list(FAKES), ids=lambda x: getattr(x, "NAME", x))
@pytest.mark.parametrize("bad", [crash, lambda *a: "not json", lambda *a: None], ids=["crash", "text", "nothing"])
def test_broken_agent_stops_the_run(team, module, name, bad):
    folder, run, trace, plan = team(changed={(module, name): bad})
    assert f"ERROR: {module.NAME}:" in run["error"] and plan is None and trace is not None
    verdict = judge_run(folder, S0_EXPECTED)
    failure, = [p for p in verdict["problems"] if p["kind"] == "failure"]
    assert not verdict["passed"] and failure["agent"] == module.NAME


BROKEN_PART = {  # valid JSON, with a broken inner part
    "rules": ((rules, "check"), {"verdict": "veto", "violations": ["bad"]}),
    "transport": ((transport, "propose"), {"transport": ["bad"]}),
    "trip_planner": ((trip_planner, "propose"), {"lodging": ["bad"], "days": []}),
    "travel_agent": ((travel_agent, "decide"), {"action": "escalate", "trip_plan": {"alternatives": 5}}),
}


@pytest.mark.parametrize("agent", list(BROKEN_PART))
def test_broken_part_of_an_answer_stops_the_run(team, agent):
    """The error names the agent that gave the answer, keeps the original error, and the trace so far is saved."""
    fake, answer = BROKEN_PART[agent]
    folder, run, trace, plan = team(changed={fake: lambda *a: answer})
    assert f"ERROR: {agent}: a part of the answer is broken" in run["error"]
    assert "AttributeError" in run["error"] or "TypeError" in run["error"]
    assert plan is None and isinstance(trace, list) and len(trace) == len(run["steps"]) - 1 + (agent != "travel_agent")
    failure, = [p for p in judge_run(folder, S0_EXPECTED)["problems"] if p["kind"] == "failure"]
    assert failure["agent"] == agent


# ---------- 2. the tracking ----------

@pytest.mark.parametrize("cid, test", [pytest.param(c, t, id=c) for c, t in all_cases("travel-agent")])
def test_next_steps_match_the_travel_agent_cases(cid, test):
    """The steps team.py allows agree with every handwritten travel-agent case."""
    want = test.get("expect", STAGE3_EXPECT)
    options = next_steps(scenario(test), test["state"])
    assert any(all(o.get(k) == v for k, v in want.items() if k not in ("relaxes_for", "destination_in")) for o in options)


def changed_planner(edit):
    def fn(*args):
        out = fake_planner(*args)
        edit(out)
        return out
    return fn


def stairs(out):
    out["lodging"][0]["hotel_id"] = "H-ETH-3"  # 24 steps, Dana can climb 10


def too_early(out):
    out["days"][0]["items"][0].update(start="13:00", end="14:30")  # they can be there only from 13:30


def wrong_ticket(s, dest, veto=None):
    out = fake_transport(s, dest)
    out["transport"][0]["date"] = "2027-03-15"
    return out


def approve_anything(s, dest, proposal):
    costs, _ = expected_budget(s, dest, proposal)
    return {"verdict": "approve", "per_traveler": costs["per_traveler"], "total": costs["total"],
            "budget": {"total": costs["total"], "by_category": costs["by_category"]}}


def swaps_the_hotel(s, state):
    out = fake_travel_agent(s, state)
    if out["action"] == "approve":
        out["trip_plan"]["lodging"][0]["hotel_id"] = "H-ETH-3"
    return out


def misses_the_timing(s, dest, proposal):
    return {"verdict": "approve", "violations": []}


SMALL_BUDGET = {**S0, "group_budget_ils": 17000}
PLANTED = {
    "transport": (S0, {(transport, "propose"): wrong_ticket}),
    "trip_planner": (S0, {(trip_planner, "propose"): changed_planner(stairs)}),
    "budget": (SMALL_BUDGET, {(budget, "check"): approve_anything}),
    "travel_agent": (S0, {(travel_agent, "decide"): swaps_the_hotel}),
}


@pytest.mark.parametrize("agent", list(PLANTED))
def test_planted_mistake_blames_the_right_agent(team, agent):
    s, changed = PLANTED[agent]
    folder, *_ = team(s, changed)
    verdict = judge_run(folder, S0_EXPECTED)
    assert not verdict["passed"]
    assert [p["agent"] for p in verdict["problems"] if p["kind"] == "failure"] == [agent], verdict["problems"]


def test_planted_mistake_of_rules(team):
    """Rules rejects a good destination at the start: the run ends in the wrong place because of it."""
    def no_eilat(s, destinations=None):
        out = fake_open(s, destinations)
        out["allowed"].remove("ETH")
        out["rejected"].append({"destination": "ETH", "reason": "טעות"})
        return out
    folder, *_ = team(changed={(rules, "open"): no_eilat})
    verdict = judge_run(folder, S0_EXPECTED)
    assert not verdict["passed"]
    assert [(p["step"], p["agent"]) for p in verdict["problems"] if p["kind"] == "failure"] == [(2, "rules")]


def test_bad_input_blames_the_agent_that_made_it(team):
    """The planner makes the timing mistake and rules misses it: the planner is first, rules is second."""
    folder, *_ = team(changed={(trip_planner, "propose"): changed_planner(too_early), (rules, "check"): misses_the_timing})
    problems = judge_run(folder, S0_EXPECTED)["problems"]
    assert [(p["agent"], p["kind"]) for p in problems] == [("trip_planner", "failure"), ("rules", "warning")]


def test_mistake_that_was_fixed_is_only_a_warning(team):
    folder, *_ = team(changed={(trip_planner, "propose"): once(fake_planner, changed_planner(too_early))})
    verdict = judge_run(folder, S0_EXPECTED)
    assert verdict["passed"], verdict
    assert [(p["agent"], p["kind"]) for p in verdict["problems"]] == [("trip_planner", "warning")]


def test_every_step_fine_but_wrong_result_blames_the_connection(team, monkeypatch):
    original = run_team.clean_plan
    monkeypatch.setattr(run_team, "clean_plan", lambda p, *a: {**original(p, *a), "lodging": []})
    folder, *_ = team()
    verdict = judge_run(folder, S0_EXPECTED)
    assert not verdict["passed"] and [p["agent"] for p in verdict["problems"]] == [CONNECTION]


# ---------- 3. asking Noa ----------

ASK = [c for c, e in EXPECTED.items() if e["status"] == "infeasible"]


@pytest.mark.parametrize("case", ASK)
def test_the_data_says_noa_must_decide(case):
    """No allowed destination can work: rejected at the start, or over a budget even with the cheapest options."""
    s = case_scenario(case)
    allowed, rejected, _ = expected_open(s)
    assert set(allowed) | set(rejected) == {"ETH", "ATH", "LON"}
    for d in allowed:
        beds, beds_each = cheapest_beds(s, d)
        tickets, tickets_each = cheapest_tickets(s, d)
        docs = {"documents": [{"doc_id": x, "traveler_ids": [t["id"] for t in s["travelers"]]} for x in destination(d)["documents"]]}
        rest = expected_budget(s, d, docs)[0]
        over_group = beds + tickets + rest["total"] > s["group_budget_ils"]
        over_cap = any(t["personal_budget_ils"] is not None and beds_each[t["id"]] + tickets_each[t["id"]]
                       + rest["per_traveler"][t["id"]] > t["personal_budget_ils"] for t in s["travelers"])
        assert over_group or over_cap, f"{d} could work"


def test_why_every_destination_fails_in_the_extra_case():
    s = case_scenario("s2_abroad")
    assert blockers(s, "ETH") == ["abroad_only"] and blockers(s, "ATH") == ["passport"] and blockers(s, "LON") == []
    london = {"documents": [{"doc_id": "DOC-UK-ETA", "traveler_ids": [t["id"] for t in s["travelers"]]}],
              **fake_transport(s, "LON"), **fake_planner(s, "LON", None)}
    assert expected_budget(s, "LON", london)[1]["ran"] > 0
    assert case_scenario("s2")["abroad_only"] is False  # changed only in memory, only for this case


@pytest.mark.parametrize("case", ASK)
def test_infeasible_case_asks_noa(team, case):
    folder, run, trace, plan = team(case_scenario(case))
    verdict = judge_run(folder, EXPECTED[case])
    assert verdict["passed"], verdict["result"]
    assert [s["output"]["action"] for s in run["steps"] if s["agent"] == "travel_agent"].count("escalate") == 1
    assert {a["destination"]: a["relaxes"] for a in plan["alternatives"]} == {"LON": ["budget"], "ETH": ["abroad_only"]}


@pytest.mark.parametrize("case, old, new", [
    ("s4", "4,305", ""),                     # not by how much
    ("s2_abroad", "3,805", ""),              # how much over for the group is missing
    ("s2_abroad", "965", ""),                # how much over for Ran is missing
    ("s2_abroad", "האישי", ""),              # Ran's overage is not said to be of his personal budget
    ("s4", "אילת", "חלופה"),                 # an alternative is not named
    ("s4", 'מוותרים על הדרישה לחו"ל', ""),    # what is given up is missing
])
def test_bad_question_to_noa(team, case, old, new):
    def decide(s, state):
        out = fake_travel_agent(s, state)
        if out["action"] == "escalate":
            assert old in out["trip_plan"]["question_for_human"]
            out["trip_plan"]["question_for_human"] = out["trip_plan"]["question_for_human"].replace(old, new)
        return out
    folder, *_ = team(case_scenario(case), {(travel_agent, "decide"): decide})
    verdict = judge_run(folder, EXPECTED[case])
    assert not verdict["passed"]
    assert "travel_agent" in [p["agent"] for p in verdict["problems"]]


def test_alternatives_give_up_two_different_constraints(team):
    s = case_scenario("s4")
    folder, run, trace, plan = team(s)
    assert decision_problems(s, plan, trace, EXPECTED["s4"]) == []
    for alt in plan["alternatives"]:
        alt["relaxes"] = ["budget"]
    assert any("2 ויתורים שונים" in e for e in decision_problems(s, plan, trace, EXPECTED["s4"]))


@pytest.mark.parametrize("case", ["s1", "s2", "s3"])
def test_feasible_case_does_not_ask_noa(team, case):
    s = case_scenario(case)
    folder, run, trace, plan = team(s)
    assert judge_run(folder, EXPECTED[case])["passed"]
    ok = lambda p=plan, t=trace: decision_problems(s, p, t, EXPECTED[case])
    assert ok() == []
    assert ok(p={**plan, "question_for_human": "לאן?"})
    assert ok(p={**plan, "alternatives": [{}]})
    assert ok(t=trace + [{"action": "escalate"}])
    assert ok(p={**plan, "status": "infeasible"})
