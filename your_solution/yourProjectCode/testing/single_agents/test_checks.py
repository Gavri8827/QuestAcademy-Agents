# Tests of the checker itself. No model, free. If these fail, fix checks.py (or the case) before
# trusting any agent test.
#   1. The s0 example plan (the project's own valid answer) passes every check.
#   2. For each check, a deliberately broken output fails.
#   3. Every case's handwritten expected answer, and every veto message in a case, matches the data.
import copy, re
import pytest
from travel_data import TRANSPORT, HOTELS, ACTIVITIES, RULES
from cases import AGENTS, all_cases, scenario, s0_scenario, s0_plan
from checks import (dow, expected_open, expected_budget, proposal_violations, time_window, planner_cost,
                    check_rules_open, check_rules_check, check_budget, check_transport, check_trip_plan,
                    check_travel_agent)

ALL = ["noa", "dana", "itai", "ran", "yael"]
CASES = {(agent, cid): test for agent in AGENTS for cid, test in all_cases(agent)}
S0, PLAN = s0_scenario(), s0_plan()


def case(agent, cid):
    return copy.deepcopy(CASES[(agent, cid)])


# ---------- 1. the s0 example passes every check ----------

def test_s0_example_passes_everything():
    allowed, rejected, documents = expected_open(S0)
    good_open = {"allowed": allowed, "rejected": [{"destination": d, "reason": "x"} for d in rejected],
                 "documents": {d: [{"doc_id": k, "traveler_ids": sorted(v)} for k, v in docs.items()]
                               for d, docs in documents.items()}}
    assert check_rules_open(S0, good_open) == []
    assert check_rules_check(S0, "ETH", PLAN, {"verdict": "approve", "violations": []}) == []
    costs, _ = expected_budget(S0, "ETH", PLAN)
    assert costs["total"] == PLAN["budget"]["total"] == 17475
    assert check_budget(S0, "ETH", PLAN, {"verdict": "approve", "total": 17475, "per_traveler": costs["per_traveler"],
                                          "budget": PLAN["budget"]}) == []
    assert check_transport(S0, "ETH", {"transport": PLAN["transport"]}) == []
    assert check_trip_plan(S0, "ETH", PLAN["transport"], PLAN) == []


def test_weekdays_and_time_windows():
    assert [dow(d) for d in ["2027-03-13", "2027-03-14", "2027-03-18"]] == ["sat", "sun", "thu"]
    earliest, latest = time_window("ETH", [{"transport_id": "T-ETH-F2", "traveler_ids": ["x"]},
                                           {"transport_id": "T-ETH-B2", "traveler_ids": ["x"]}])
    assert (earliest["x"], latest["x"]) == (18 * 60 + 55, 8 * 60)   # 18:25 + 30; 09:00 - 30 - 30
    earliest, latest = time_window("ETH", PLAN["transport"])
    assert (earliest["noa"], latest["noa"]) == (13 * 60 + 30, 16 * 60)   # 13:00 + 30; 19:30 - 180 - 30


# ---------- 2. a broken output fails each check ----------

def test_rules_open_fails_on_wrong_answer():
    bad = {"allowed": ["ETH", "ATH", "LON"], "rejected": [], "documents": {}}
    errs = " ".join(check_rules_open(S0, bad))
    assert "allowed" in errs and "rejected" in errs and "documents for LON" in errs


def test_rules_check_fails_on_missed_or_wrong_veto():
    t = case("rules", "s0_timing")
    assert check_rules_check(S0, "ETH", t["proposal"], {"verdict": "approve", "violations": []}, t["expect"])
    t = case("rules", "s0_overlap_itai")
    wrong_traveler = {"verdict": "veto", "violations": [{"rule": "overlap", "traveler": "noa"}]}
    assert check_rules_check(S0, "ETH", t["proposal"], wrong_traveler, t["expect"])
    right = {"verdict": "veto", "violations": [{"rule": "overlap", "traveler": "itai"}]}
    assert check_rules_check(S0, "ETH", t["proposal"], right, t["expect"]) == []
    false_veto = {"verdict": "veto", "violations": [{"rule": "timing", "traveler": "noa"}]}
    assert check_rules_check(S0, "ETH", PLAN, false_veto)


def test_budget_fails_on_wrong_numbers():
    costs, _ = expected_budget(S0, "ETH", PLAN)
    base = {"verdict": "approve", "total": 17475, "per_traveler": costs["per_traveler"], "budget": PLAN["budget"]}
    assert check_budget(S0, "ETH", PLAN, {**base, "total": 17000})
    assert check_budget(S0, "ETH", PLAN, {**base, "verdict": "veto", "overage": {"ran": 1}})
    t = case("budget", "s0_ran_cap_3000")
    s = scenario(t)
    veto = {"verdict": "veto", "total": 17475, "per_traveler": costs["per_traveler"], "reason": "x"}
    assert check_budget(s, "ETH", PLAN, {**veto, "overage": {"ran": 245}}) == []
    assert check_budget(s, "ETH", PLAN, {**veto, "overage": {"ran": 200}})


def test_transport_fails_on_broken_tickets():
    bad = {"transport": [
        {"transport_id": "T-ETH-B1", "date": "2027-03-14", "traveler_ids": ALL, "price_pp": 100},   # wrong price
        {"transport_id": "T-ETH-R2", "date": "2027-03-17", "traveler_ids": ALL[:4]},               # wrong day, no yael
        {"transport_id": "T-LON-R1", "date": "2027-03-18", "traveler_ids": ["noa"]},               # other city
        {"transport_id": "T-ETH-X9", "date": "2027-03-18", "traveler_ids": ["noa"]},               # not real
    ]}
    errs = " ".join(check_transport(S0, "ETH", bad))
    for expected in ["price_pp 100", "must be on 2027-03-18", "yael", "T-LON-R1", "T-ETH-X9"]:
        assert expected in errs, expected
    s2 = scenario(case("rules", "s2_shabbat_return"))
    sat = {"transport": [{"transport_id": "T-ETH-B1", "date": "2027-03-11", "traveler_ids": ALL},
                         {"transport_id": "T-ETH-R2", "date": "2027-03-13", "traveler_ids": ALL}]}
    assert "Shabbat" in " ".join(check_transport(s2, "ETH", sat))


def test_trip_plan_fails_on_broken_plan():
    plan = copy.deepcopy(PLAN)
    plan["lodging"][0]["hotel_id"] = "H-ETH-3"                                   # dana: 24 steps
    plan["lodging"][1]["rooms"][0]["traveler_ids"].append("yael")                # 3 in a double, yael twice
    day = {d["date"]: d for d in plan["days"]}
    day["2027-03-14"]["items"][0]["start"] = "13:00"                             # before 13:30
    day["2027-03-16"]["items"][0].update(start="09:00", end="14:00")             # jeep leaves 08:00
    day["2027-03-17"]["items"][2]["activity_id"] = "A-ETH-09"                    # meat, itai vegetarian
    day["2027-03-18"]["items"][0].update(start="15:00", end="16:30")             # after 16:00
    day["2027-03-15"]["items"].append(
        {"activity_id": "A-ETH-03", "start": "15:00", "end": "17:00", "traveler_ids": ["dana"]})  # 40 steps, overlap
    errs = " ".join(check_trip_plan(S0, "ETH", PLAN["transport"], plan))
    for expected in ["dana in H-ETH-3", "double room with 3 people", "yael: in 2 rooms", "can be there from 13:30",
                     "it leaves only at 08:00", "itai is vegetarian", "must leave by 16:00",
                     "dana max 10 steps", "overlap", "outside the hours 09:00-16:00"]:
        assert expected in errs, expected


def test_trip_plan_fails_on_friday_hours_and_saturday():
    s2 = scenario(case("trip-planner", "stage3"))
    t = case("trip-planner", "stage3")
    plan = {"lodging": [{"hotel_id": "H-ETH-1", "check_in": "2027-03-11", "check_out": "2027-03-15", "rooms": [
                {"room_type": "double", "traveler_ids": ["noa", "dana"]},
                {"room_type": "double", "traveler_ids": ["itai", "ran"]},
                {"room_type": "single", "traveler_ids": ["yael"]}]}],
            "days": [{"date": "2027-03-12", "items": [   # Friday: A-ETH-08 closes at 14:00
                        {"activity_id": "A-ETH-08", "start": "14:00", "end": "16:00", "traveler_ids": ALL}]},
                     {"date": "2027-03-13", "items": [   # Saturday: A-ETH-06 closed
                        {"activity_id": "A-ETH-06", "start": "13:00", "end": "14:30", "traveler_ids": ALL}]}]}
    errs = " ".join(check_trip_plan(s2, "ETH", t["transport"], plan))
    assert "outside the hours 10:00-14:00" in errs and "closed on sat" in errs


def test_revisions_fail_when_identical_or_not_cheaper():
    t = case("trip-planner", "s0_after_budget_veto")
    s = scenario(t)
    same_plan = copy.deepcopy(t["veto"]["proposal"])
    assert "identical" in " ".join(check_trip_plan(s, "ETH", t["transport"], same_plan, t["veto"]))
    assert planner_cost(s, "ETH", same_plan)["ran"] == 2845
    t = case("transport", "s0_after_budget_veto")
    old = copy.deepcopy(t["veto"]["proposal"])
    assert "identical" in " ".join(check_transport(scenario(t), "ETH", old, t["veto"]))
    pricier = {"transport": [{"transport_id": "T-ETH-F2", "date": "2027-03-14", "traveler_ids": ALL},
                             {"transport_id": "T-ETH-R2", "date": "2027-03-18", "traveler_ids": ALL}]}
    assert "saves only 0" in " ".join(check_transport(scenario(t), "ETH", pricier, t["veto"]))
    cheaper = {"transport": [{"transport_id": "T-ETH-B1", "date": "2027-03-14", "traveler_ids": ALL},
                             {"transport_id": "T-ETH-R2", "date": "2027-03-18", "traveler_ids": ALL}]}
    assert check_transport(scenario(t), "ETH", cheaper, t["veto"]) == []


def test_travel_agent_fails_on_wrong_step():
    t = case("travel-agent", "s0_eth_failed_round3")
    assert check_travel_agent(t["state"], {"action": "send", "to": "transport", "destination": "LON",
                                           "stage": "transport", "round": 1}, t["expect"]) == []
    errs = " ".join(check_travel_agent(t["state"], {"action": "send", "to": "transport", "destination": "ETH",
                                                    "stage": "transport", "round": 4}, t["expect"]))
    assert "destination" in errs and "never past round 3" in errs
    t = case("travel-agent", "s0_plan_approved")
    good = {"action": "approve", "trip_plan": {**PLAN, "status": "feasible"}}
    assert check_travel_agent(t["state"], good, t["expect"]) == []
    changed = copy.deepcopy(good)
    changed["trip_plan"]["days"][0]["items"].pop()
    assert "not the plan that was approved" in " ".join(check_travel_agent(t["state"], changed, t["expect"]))


# ---------- 3. every case matches the data ----------

def _full(test):
    """The proposal a veto message in a case is about, with the case's fixed transport if any."""
    veto = test.get("veto") or (test.get("state") or {}).get("message") or {}
    prop = veto.get("proposal") or (test.get("state") or {}).get("proposal")
    if not prop:
        return None  # e.g. the stage 3 travel-agent input: a message with no proposal to recompute it from
    return {"documents": [], "transport": test.get("transport") or [], **prop}


@pytest.mark.parametrize("key", sorted(CASES), ids=lambda k: f"{k[0]}-{k[1]}")
def test_case_matches_the_data(key):
    agent, cid = key
    t = case(agent, cid)
    s = scenario(t)
    assert t.get("label") and t.get("expected_he"), "every case needs label and expected_he for the report"
    assert len(t["label"].split()) <= 8, "label is more than 8 words"
    exp = t.get("expect") or {}

    if agent == "rules" and "proposal" not in t:
        allowed, rejected, _ = expected_open(s)
        assert allowed == exp["allowed"] and sorted(rejected) == sorted(exp["rejected"])
    elif agent == "rules":
        found = proposal_violations(s, t["destination"], t["proposal"])
        if exp["verdict"] == "approve":
            assert found == []
        else:
            assert {f[0] for f in found} == {exp["rule"]}, f"breaks more than one thing: {found}"
            if exp.get("traveler"):
                assert exp["traveler"] in {f[1] for f in found}
    elif agent == "budget" and exp:
        costs, over = expected_budget(s, t["destination"], t["proposal"])
        assert ("veto" if over else "approve") == exp["verdict"]
        if "overage" in exp:
            assert over == exp["overage"]
        if "total" in exp:
            assert costs["total"] == exp["total"]
        if "ran" in exp:
            assert costs["per_traveler"]["ran"] == exp["ran"]

    # a veto message in a case must be one the real agent could send
    msg = t.get("veto") or (t.get("state") or {}).get("message") or {}
    dest = t.get("destination") or (t.get("state") or {}).get("destination")
    full = _full(t)
    if msg.get("from") == "budget" and full:
        costs, over = expected_budget(s, dest, full)
        assert (msg["verdict"] == "veto") == bool(over)
        assert msg.get("overage", {}) == over and msg["total"] == costs["total"]
    if msg.get("from") == "rules" and msg.get("verdict") == "veto" and full:
        found = {(f[0], f[1]) for f in proposal_violations(s, dest, full)}
        for v in msg["violations"]:
            assert (v["rule"], v["traveler"]) in found or (v["traveler"] is None and v["rule"] in {f[0] for f in found})


@pytest.mark.parametrize("key", sorted(CASES), ids=lambda k: f"{k[0]}-{k[1]}")
def test_case_uses_only_real_ids(key):
    known = set(TRANSPORT) | set(HOTELS) | set(ACTIVITIES) | set(RULES["documents"])
    used = set(re.findall(r"'((?:T|H|A)-[A-Z]{3}-[A-Z0-9]+|DOC-[A-Z-]+)'", repr(CASES[key])))
    assert used <= known, f"unknown ids: {used - known}"
