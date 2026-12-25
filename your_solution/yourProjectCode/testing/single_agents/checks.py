# Deterministic checks of every agent's output, computed from the data files (no model).
# Each check returns a list of errors in plain words: [] means the output is correct.
import calendar
from travel_data import RULES, TRANSPORT, HOTELS, ACTIVITIES, date, trip_dates, destination
from agents.budget import compute

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
VETO_RULES = {"passport", "documents", "abroad_only", "shabbat", "timing", "overlap"}
RELAXABLE = {"budget", "passport", "abroad_only", "everyone_travels"}
# Hard facts that are only written in an activity's "notes".
FIXED_START = {"A-ETH-02": "08:00"}  # "יציאה אחת ביום, 08:00": one departure a day


# ---------- small helpers ----------

def dow(d):
    return DAYS[date(d).weekday()]


def minutes(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def travelers(scenario):
    return {t["id"]: t for t in scenario["travelers"]}


def first_last(scenario):
    return scenario["trip"]["start_date"], scenario["trip"]["end_date"]


def add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    return d.replace(year=y, month=m, day=min(d.day, calendar.monthrange(y, m)[1]))


def passport_problem(scenario, dest, t):
    """None if the traveler's passport is fine for the destination, else why not."""
    rule = destination(dest)["passport"]
    if not rule:
        return None
    end = date(scenario["trip"]["end_date"])
    need = add_months(end, rule["min_validity_months_after_departure"]) if rule["type"] == "schengen" else end
    if date(t["passport_expires"]) < need:
        return f"{t['id']}: passport expires {t['passport_expires']}, {dest} needs {need}"
    return None


def time_window(dest, transport):
    """Per traveler: the earliest start on the first day and the latest end on the last day, in minutes."""
    transfer = destination(dest)["transfer_min"]
    earliest, latest = {}, {}
    for tr in transport:
        t = TRANSPORT.get(tr.get("transport_id"))
        if not t:
            continue
        for i in tr.get("traveler_ids", []):
            if t["direction"] == "outbound":
                earliest[i] = minutes(t["arrive"]) + transfer
            else:
                buffer = RULES["timing"]["flight_checkin_buffer_min" if t["mode"] == "flight" else "bus_buffer_min"]
                latest[i] = minutes(t["depart"]) - buffer - transfer
    return earliest, latest


def overlaps(days):
    """[(rule, traveler, item, detail)] for every traveler in two activities at the same time."""
    found = []
    for day in days:
        per = {}
        for it in day.get("items", []):
            for i in it.get("traveler_ids", []):
                per.setdefault(i, []).append((minutes(it["start"]), minutes(it["end"]), it.get("activity_id")))
        for i, spans in per.items():
            spans.sort()
            for (s1, e1, a1), (s2, e2, a2) in zip(spans, spans[1:]):
                if s2 < e1:
                    found.append(("overlap", i, a2, f"{day['date']} {i}: {a1} and {a2} overlap"))
    return found


def _hhmm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def _norm(part, value):
    """A proposal part without prices and in a fixed order, to compare two proposals."""
    value = value or []
    if part == "transport":
        return sorted((t.get("transport_id"), t.get("date"), sorted(t.get("traveler_ids", []))) for t in value)
    if part == "lodging":
        return sorted((lo.get("hotel_id"), lo.get("check_in"), lo.get("check_out"),
                       sorted((r.get("room_type"), sorted(r.get("traveler_ids", []))) for r in lo.get("rooms", [])))
                      for lo in value)
    if part == "days":
        return sorted((d.get("date"), sorted((i.get("activity_id"), i.get("start"), i.get("end"),
                                              sorted(i.get("traveler_ids", []))) for i in d.get("items", [])))
                      for d in value)
    return value


def same(a, b, parts):
    """True if the two proposals are the same in these parts (prices ignored)."""
    return all(_norm(p, (a or {}).get(p)) == _norm(p, (b or {}).get(p)) for p in parts)


def _savings(old, new, overage):
    """Errors for every overage key the new costs do not save. old/new: cost per traveler."""
    errs = []
    for k, amount in (overage or {}).items():
        saved = sum(old.values()) - sum(new.values()) if k == "group" else old.get(k, 0) - new.get(k, 0)
        if saved < amount:
            who = "the group" if k == "group" else k
            errs.append(f"veto overage {who} {amount}: the new plan saves only {saved} "
                        f"({old.get(k, sum(old.values()))} -> {new.get(k, sum(new.values()))})")
    return errs


# ---------- rules ----------

def expected_open(scenario, destinations=None):
    """What the rules agent must answer at the start: allowed (in order), rejected {dest: reasons}, documents."""
    allowed, rejected, documents = [], {}, {}
    for d in destinations or scenario["destinations_allowed"]:
        reasons = []
        if scenario["abroad_only"] and not destination(d)["abroad"]:
            reasons.append(f"{d} is not abroad")
        reasons += [p for t in scenario["travelers"] if (p := passport_problem(scenario, d, t))]
        if reasons:
            rejected[d] = reasons
        else:
            allowed.append(d)
            documents[d] = {doc: set(travelers(scenario)) for doc in destination(d)["documents"]}
    return allowed, rejected, documents


def check_rules_open(scenario, out):
    errs = []
    allowed, rejected, documents = expected_open(scenario)
    if out.get("allowed") != allowed:
        errs.append(f"allowed: expected {allowed}, got {out.get('allowed')}")
    got_rej = {r.get("destination"): r.get("reason") for r in out.get("rejected", [])}
    if set(got_rej) != set(rejected):
        errs.append(f"rejected: expected {sorted(rejected)} ({rejected}), got {sorted(got_rej)}")
    errs += [f"rejected {d} without a reason" for d, reason in got_rej.items() if not reason]
    for d in allowed:
        got = {x["doc_id"]: set(x["traveler_ids"]) for x in out.get("documents", {}).get(d, [])}
        if got != documents[d]:
            errs.append(f"documents for {d}: expected {documents[d]}, got {got}")
    return errs


def proposal_violations(scenario, dest, proposal):
    """[(rule, traveler, item, detail)]: every rule a proposal breaks, as the rules agent must find them."""
    found = []
    if scenario["abroad_only"] and not destination(dest)["abroad"]:
        found.append(("abroad_only", None, None, f"{dest} is not abroad"))
    for t in scenario["travelers"]:
        if p := passport_problem(scenario, dest, t):
            found.append(("passport", t["id"], None, p))
    have = {(d["doc_id"], i) for d in proposal.get("documents", []) for i in d["traveler_ids"]}
    for doc in destination(dest)["documents"]:
        for i in travelers(scenario):
            if (doc, i) not in have:
                found.append(("documents", i, doc, f"{i} has no {doc}"))
    for tr in proposal.get("transport", []):
        if tr.get("date") and dow(tr["date"]) == "sat":
            found.append(("shabbat", None, tr["transport_id"], f"{tr['transport_id']} on Saturday {tr['date']}"))
    first, last = first_last(scenario)
    earliest, latest = time_window(dest, proposal.get("transport", []))
    for day in proposal.get("days", []):
        for it in day.get("items", []):
            for i in it.get("traveler_ids", []):
                if day["date"] == first and i in earliest and minutes(it["start"]) < earliest[i]:
                    found.append(("timing", i, it["activity_id"],
                                  f"{i}: {it['activity_id']} starts {it['start']}, can be there from {_hhmm(earliest[i])}"))
                if day["date"] == last and i in latest and minutes(it["end"]) > latest[i]:
                    found.append(("timing", i, it["activity_id"],
                                  f"{i}: {it['activity_id']} ends {it['end']}, must leave by {_hhmm(latest[i])}"))
    return found + overlaps(proposal.get("days", []))


def check_rules_check(scenario, dest, proposal, out, expect=None):
    """The verdict must match the data. On a veto, the expected rule (and traveler, if named) must be
    in "violations": the case's "expect" if given, else every rule the data breaks."""
    errs = []
    expected = proposal_violations(scenario, dest, proposal)
    want = "veto" if expected else "approve"
    if out.get("verdict") != want:
        errs.append(f"verdict: expected {want}, got {out.get('verdict')}. Expected violations: {[e[3] for e in expected]}")
    got = out.get("violations") or []
    if want == "approve" and got:
        errs.append(f"approve must have no violations, got {got}")
    got_rules = {v.get("rule") for v in got}
    if unknown := got_rules - VETO_RULES:
        errs.append(f"vetoed with rules that are not on the list: {unknown}")
    if want == "veto":
        needed = [(expect["rule"], expect.get("traveler"))] if expect and expect.get("rule") \
            else [(r, None) for r in sorted({e[0] for e in expected})]
        for rule, who in needed:
            if not any(v.get("rule") == rule and (who is None or v.get("traveler") == who) for v in got):
                errs.append(f"missing violation: rule {rule}" + (f", traveler {who}" if who else "")
                            + f". Got: {[(v.get('rule'), v.get('traveler')) for v in got]}")
    return errs


# ---------- budget ----------

def expected_budget(scenario, dest, proposal):
    costs = compute(scenario, dest, proposal)
    over = {}
    if costs["total"] > scenario["group_budget_ils"]:
        over["group"] = costs["total"] - scenario["group_budget_ils"]
    for t in scenario["travelers"]:
        cap = t["personal_budget_ils"]
        if cap is not None and costs["per_traveler"][t["id"]] > cap:
            over[t["id"]] = costs["per_traveler"][t["id"]] - cap
    return costs, over


def check_budget(scenario, dest, proposal, out):
    errs = []
    costs, over = expected_budget(scenario, dest, proposal)
    want = "veto" if over else "approve"
    if out.get("verdict") != want:
        errs.append(f"verdict: expected {want} (overage {over}), got {out.get('verdict')}")
    if out.get("total") != costs["total"]:
        errs.append(f"total: expected {costs['total']}, got {out.get('total')}")
    if out.get("per_traveler") != costs["per_traveler"]:
        errs.append(f"per_traveler: expected {costs['per_traveler']}, got {out.get('per_traveler')}")
    if want == "veto":
        got = {k: round(v) for k, v in (out.get("overage") or {}).items()}
        if got != over:
            errs.append(f"overage: expected {over}, got {got}")
        if not out.get("reason"):
            errs.append("veto without a reason")
    else:
        b = out.get("budget") or {}
        if b.get("total") != costs["total"] or b.get("by_category") != costs["by_category"]:
            errs.append(f"budget: expected total {costs['total']} and {costs['by_category']}, got {b}")
    return errs


# ---------- transport ----------

def ticket_cost(transport):
    per = {}
    for tr in transport:
        t = TRANSPORT.get(tr.get("transport_id"))
        for i in tr.get("traveler_ids", []):
            per[i] = per.get(i, 0) + (t["price_pp"] if t else 0)
    return per


def check_transport(scenario, dest, out, veto=None):
    items = out.get("transport")
    if not isinstance(items, list) or not items:
        return ["no transport list in the answer"]
    errs = []
    first, last = first_last(scenario)
    count = {i: {"outbound": 0, "return": 0} for i in travelers(scenario)}
    for tr in items:
        tid = tr.get("transport_id")
        t = TRANSPORT.get(tid)
        if not t:
            errs.append(f"{tid}: not in transport.json")
            continue
        if t["city"] != dest:
            errs.append(f"{tid}: goes to {t['city']}, not {dest}")
        want = first if t["direction"] == "outbound" else last
        if tr.get("date") != want:
            errs.append(f"{tid}: date {tr.get('date')}, a {t['direction']} ticket must be on {want}")
        if tr.get("date"):
            if dow(tr["date"]) not in t["days"]:
                errs.append(f"{tid}: does not run on {dow(tr['date'])} {tr['date']}")
            if dow(tr["date"]) == "sat":
                errs.append(f"{tid}: on Shabbat")
        if "price_pp" in tr and tr["price_pp"] != t["price_pp"]:
            errs.append(f"{tid}: price_pp {tr['price_pp']}, the file says {t['price_pp']}")
        for i in tr.get("traveler_ids", []):
            if i not in count:
                errs.append(f"{tid}: unknown traveler {i}")
            else:
                count[i][t["direction"]] += 1
    for i, c in count.items():
        if c["outbound"] != 1 or c["return"] != 1:
            errs.append(f"{i}: {c['outbound']} outbound and {c['return']} return tickets, must be 1 and 1")
    if veto:
        prev = veto.get("proposal") or {}
        if same(prev, out, ["transport"]):
            errs.append("after the veto, the new transport is identical to the previous one")
        errs += _savings(ticket_cost(prev.get("transport", [])), ticket_cost(items), veto.get("overage"))
    return errs


# ---------- trip planner ----------

def planner_cost(scenario, dest, plan):
    """Lodging + activities per traveler (what the trip planner controls), with the budget agent's math."""
    per = compute(scenario, dest, {"lodging": plan.get("lodging") or [], "days": plan.get("days") or []})["per_traveler"]
    local = destination(dest)["local_transport_pp_per_day"] * len(trip_dates(scenario))
    return {k: v - local for k, v in per.items()}


def check_trip_plan(scenario, dest, transport, out, veto=None):
    errs = []
    people = travelers(scenario)
    first, last = first_last(scenario)
    dates = {d.isoformat() for d in trip_dates(scenario)}
    earliest, latest = time_window(dest, transport)

    rooms_of = {i: 0 for i in people}
    if not out.get("lodging"):
        errs.append("no lodging")
    for lo in out.get("lodging") or []:
        h = HOTELS.get(lo.get("hotel_id"))
        if not h:
            errs.append(f"{lo.get('hotel_id')}: not in hotels.json")
            continue
        if h["city"] != dest:
            errs.append(f"{h['id']}: in {h['city']}, not {dest}")
        if lo.get("check_in") != first or lo.get("check_out") != last:
            errs.append(f"{h['id']}: {lo.get('check_in')}..{lo.get('check_out')}, expected {first}..{last}")
        for room in lo.get("rooms", []):
            rt, occ = room.get("room_type"), room.get("traveler_ids", [])
            cap = RULES["room_types"].get(rt)
            if cap is None:
                errs.append(f"{h['id']}: unknown room type {rt}")
                continue
            if not occ or len(occ) > cap:
                errs.append(f"{h['id']}: {rt} room with {len(occ)} people")
            if "room_price_per_night" in room and room["room_price_per_night"] != h["room_price_per_night"][rt]:
                errs.append(f"{h['id']} {rt}: price {room['room_price_per_night']}, the file says {h['room_price_per_night'][rt]}")
            for i in occ:
                if i not in people:
                    errs.append(f"{h['id']}: unknown traveler {i}")
                    continue
                rooms_of[i] += 1
                ms = people[i]["max_steps"]
                if ms is not None and h["steps"] > ms:
                    errs.append(f"{i} in {h['id']}: {h['steps']} steps, max {ms}")
    errs += [f"{i}: in {n} rooms, must be 1" for i, n in rooms_of.items() if n != 1]

    days = out.get("days") or []
    if [d.get("date") for d in days] != sorted(d.get("date") for d in days):
        errs.append("days are not in date order")
    for day in days:
        d = day.get("date")
        if d not in dates:
            errs.append(f"{d}: not a day of the trip")
            continue
        wd, prev = dow(d), -1
        for it in day.get("items", []):
            a = ACTIVITIES.get(it.get("activity_id"))
            if not a:
                errs.append(f"{d} {it.get('activity_id')}: not in activities.json")
                continue
            tag = f"{d} ({wd}) {a['id']}"
            s, e = minutes(it["start"]), minutes(it["end"])
            if a["city"] != dest:
                errs.append(f"{tag}: in {a['city']}, not {dest}")
            if s < prev:
                errs.append(f"{tag}: items not in order of start time")
            prev = s
            if wd not in a["days"]:
                errs.append(f"{tag}: closed on {wd}")
            else:
                o, c = a["hours_override"].get(wd, [a["open"], a["close"]])
                if s < minutes(o) or e > minutes(c):
                    errs.append(f"{tag}: {it['start']}-{it['end']} is outside the hours {o}-{c}")
            if a["id"] in FIXED_START and it["start"] != FIXED_START[a["id"]]:
                errs.append(f"{tag}: starts {it['start']}, it leaves only at {FIXED_START[a['id']]}")
            if e - s < a["duration_min"]:
                errs.append(f"{tag}: {e - s} min, needs at least {a['duration_min']}")
            if "price_pp" in it and it["price_pp"] != a["price_pp"]:
                errs.append(f"{tag}: price_pp {it['price_pp']}, the file says {a['price_pp']}")
            for i in it.get("traveler_ids", []):
                p = people.get(i)
                if not p:
                    errs.append(f"{tag}: unknown traveler {i}")
                    continue
                if p["max_steps"] is not None and a["steps"] > p["max_steps"]:
                    errs.append(f"{tag}: {i} max {p['max_steps']} steps, the place has {a['steps']}")
                if a["category"] == "food" and p["dietary"] == "vegetarian" and a["vegetarian_ok"] is False:
                    errs.append(f"{tag}: {i} is vegetarian")
                if d == first and i in earliest and s < earliest[i]:
                    errs.append(f"{tag}: {i} starts {it['start']}, can be there from {_hhmm(earliest[i])}")
                if d == last and i in latest and e > latest[i]:
                    errs.append(f"{tag}: {i} ends {it['end']}, must leave by {_hhmm(latest[i])}")
    errs += [o[3] for o in overlaps(days)]
    if veto:
        prev = veto.get("proposal") or {}
        if same(prev, out, ["lodging", "days"]):
            errs.append("after the veto, the new plan is identical to the previous one")
        if veto.get("overage") and not errs:
            errs += _savings(planner_cost(scenario, dest, prev), planner_cost(scenario, dest, out), veto["overage"])
    return errs


# ---------- travel agent ----------

def check_travel_agent(state, out, expect):
    """expect: the fields the next step must have (action, to, destination, stage, round, ...)."""
    errs = []
    for key in ("action", "to", "destination", "stage", "round", "destinations"):
        if key in expect and out.get(key) != expect[key]:
            errs.append(f"{key}: expected {expect[key]}, got {out.get(key)}")
    if "destination_in" in expect and out.get("destination") not in expect["destination_in"]:
        errs.append(f"destination: expected one of {expect['destination_in']}, got {out.get('destination')}")
    if expect.get("has_veto") and not out.get("veto"):
        errs.append("the veto was not passed on")
    if "relaxes_for" in expect:
        got = set(out.get("relaxes") or [])
        need = set(expect["relaxes_for"].get(out.get("destination"), []))
        if not got or not got <= RELAXABLE:
            errs.append(f"relaxes: must be a non-empty subset of {sorted(RELAXABLE)}, got {sorted(got)}")
        if not need <= got:
            errs.append(f"relaxes for {out.get('destination')}: must include {sorted(need)}, got {sorted(got)}")
    if expect.get("same_proposal"):
        sent, had = out.get("proposal") or {}, state.get("proposal") or {}
        if not same(sent, had, ["transport", "lodging", "days"]):
            errs.append("the proposal it passed on is not the same proposal it got")
    if expect.get("same_plan"):
        plan = out.get("trip_plan") or {}
        if not same(plan, state.get("proposal"), ["transport", "lodging", "days"]):
            errs.append("the approved trip_plan is not the plan that was approved")
        if plan.get("status") != "feasible":
            errs.append(f"trip_plan status: expected feasible, got {plan.get('status')}")
    # always true, whatever the case
    if out.get("action") not in ("send", "approve", "escalate"):
        errs.append(f"unknown action {out.get('action')}")
    if (out.get("round") or 0) > 3:
        errs.append(f"round {out.get('round')}: never past round 3")
    blocked = {r["destination"] for r in state.get("rejected", [])} | set(state.get("tried", []))
    if out.get("stage") == "transport" and out.get("destination") in blocked:
        errs.append(f"chose {out.get('destination')}, which was rejected or already tried")
    if out.get("action") == "escalate" and len((out.get("trip_plan") or {}).get("alternatives", [])) < 2:
        errs.append("escalate needs at least 2 alternatives")
    return errs
