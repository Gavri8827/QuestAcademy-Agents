# run_team: the travel agent's messenger (see RUN_TEAM_PLAN.md).
# The travel agent decides every step. This loop only carries its messages to the agent it named, keeps the
# state, writes the trace, and stops with a clear error on a broken hard limit. It never chooses, approves,
# vetoes or fixes anything.
#   python run_team.py s1 [s2 ...] [--out <folder>]      (no ids = s1-s4)
import argparse, json, pathlib, sys

sys.path[:0] = [str(p) for p in pathlib.Path(__file__).resolve().parents[:2]]  # trip_team/, and agents/ next to it
from agent_skeleton import SOLUTION, load_scenario, dumps
from agents import rules, budget, transport, trip_planner, travel_agent

MAX_ROUND = 3
MAX_STEPS = 80
NORMAL_STAGES = ("transport", "trip_plan")
PROPOSERS = ("transport", "trip_planner")
CHECKERS = ("rules", "budget")


class TeamError(Exception):
    pass


# ---------- calling an agent ----------

def call(agent, fn, *args):
    """Run one agent. A crash or an answer that is not a JSON object stops the run, naming the agent."""
    try:
        out = fn(*args)
    except Exception as e:
        raise TeamError(f"{agent}: the agent crashed or did not answer with valid JSON: {e!r}") from e
    if not isinstance(out, dict):
        raise TeamError(f"{agent}: the answer is not a JSON object: {out!r}")
    return out


def send(scenario, dec, relaxes=None):
    """Run the agent named in "to", with the message the travel agent wrote, as is.
    relaxes: what the travel agent wrote that the current alternative gives up."""
    to, dest = dec.get("to"), dec.get("destination")
    if to == "rules":
        if dec.get("destinations"):
            return call(to, rules.open, scenario, dec["destinations"])
        return call(to, rules.check, scenario, dest, dec.get("proposal") or {})
    if to == "budget":
        return call(to, budget.check, scenario, dest, dec.get("proposal") or {})
    if to == "transport":
        return call(to, transport.propose, scenario, dest, dec.get("veto"), relaxes)
    if to == "trip_planner":
        return call(to, trip_planner.propose, scenario, dest, dec.get("transport"), dec.get("veto"), relaxes)
    raise TeamError(f"travel_agent: sent to an unknown agent {to!r}")


# ---------- the output format ----------
# Only the fields of instructions_and_data/output-format; working fields (price_pp, room_price_per_night...) are left out.

PLAN_FIELDS = ("scenario_id", "status", "destination", "traveler_ids", "transport", "lodging", "days", "documents",
               "budget", "tradeoffs", "violated_constraints", "question_for_human", "alternatives")
ALT_FIELDS = ("destination", "traveler_ids", "transport", "lodging", "days", "documents", "budget", "tradeoffs",
              "relaxes")


def pick(obj, fields):
    return {k: obj[k] for k in fields if k in obj} if isinstance(obj, dict) else obj


def each(items, fields):
    return [pick(x, fields) for x in items] if isinstance(items, list) else items


def clean_plan(p, fields=PLAN_FIELDS):
    p = pick(p, fields)
    if "transport" in p:
        p["transport"] = each(p["transport"], ("transport_id", "date", "traveler_ids"))
    if "lodging" in p:
        p["lodging"] = each(p["lodging"], ("hotel_id", "check_in", "check_out", "rooms"))
        for lo in p["lodging"] if isinstance(p["lodging"], list) else []:
            if isinstance(lo, dict) and "rooms" in lo:
                lo["rooms"] = each(lo["rooms"], ("room_type", "traveler_ids"))
    if "days" in p:
        p["days"] = each(p["days"], ("date", "items"))
        for d in p["days"] if isinstance(p["days"], list) else []:
            if isinstance(d, dict) and "items" in d:
                d["items"] = each(d["items"], ("activity_id", "start", "end", "traveler_ids"))
    if "documents" in p:
        p["documents"] = each(p["documents"], ("doc_id", "traveler_ids"))
    if "budget" in p:
        p["budget"] = pick(p["budget"], ("total", "by_category"))
    if "tradeoffs" in p:
        p["tradeoffs"] = each(p["tradeoffs"], ("traveler_id", "issue", "decision", "reason"))
    if "alternatives" in p and isinstance(p["alternatives"], list):
        p["alternatives"] = [clean_plan(a, ALT_FIELDS) for a in p["alternatives"]]
    return p


# ---------- the trace ----------

def proposal_line(agent, answer):
    """A short line of what was proposed, from the agent's own answer."""
    if agent == "transport":
        return "תחבורה: " + ", ".join(t.get("transport_id", "?") for t in answer.get("transport", []))
    hotels = ", ".join(lo.get("hotel_id", "?") for lo in answer.get("lodging", []))
    acts = sum(len(d.get("items", [])) for d in answer.get("days", []))
    return f"מלון: {hotels}; {acts} פעילויות"


def answer_events(agent, dec, answer, rnd):
    """The trace events for one answer: (agent, action, summary, round)."""
    if agent == "rules" and dec.get("destinations"):
        events = [(agent, "veto", f'{r.get("destination")}: {r.get("reason")}', 1)
                  for r in answer.get("rejected", [])]
        if answer.get("allowed"):
            events.append((agent, "approve", "יעדים מותרים: " + ", ".join(answer["allowed"]), 1))
        return events
    if agent in CHECKERS:
        verdict = answer.get("verdict")
        if verdict not in ("approve", "veto"):
            raise TeamError(f"{agent}: invalid verdict {verdict!r}")
        if agent == "rules":
            details = "; ".join(v.get("detail", "") for v in answer.get("violations", []))
            summary = details if verdict == "veto" else "עומד בכללים"
        else:
            summary = answer.get("reason") if verdict == "veto" else f'בתקציב, סה"כ {answer.get("total")}'
        return [(agent, verdict, summary or verdict, rnd)]
    return [(agent, "propose" if rnd <= 1 else "revise", proposal_line(agent, answer), rnd)]


# ---------- one scenario ----------

def run(sid, out_dir):
    scenario = load_scenario(sid)
    state = {"tried": [], "plans": {}}
    rec = {}             # working record of the current destination: last proposal, last budget costs, last verdict
    approved_by = set()  # checkers that approved the latest proposal from transport / trip_planner
    trace = []

    def log(agent, action, summary, rnd):
        trace.append({"step": len(trace) + 1, "agent": agent, "action": action, "summary": summary, "round": rnd})

    def record_old():
        """The travel agent moved on from the current destination: record it (never decided here)."""
        old, stage = state.get("destination"), state.get("stage")
        if not old:
            return
        p = rec.get("proposal") or {}
        full = bool(p.get("transport") and p.get("lodging") and p.get("days"))
        if stage in NORMAL_STAGES and old not in state["tried"]:
            state["tried"].append(old)
        if full:
            entry = {"plan": p, "last_budget": rec.get("budget"), "last_verdict": rec.get("verdict")}
            if stage == "alternative":
                entry["relaxes"] = state.get("relaxes")
            state["plans"][old] = entry
        for k in ("proposal", "transport", "message", "relaxes"):
            state.pop(k, None)
        rec.clear()
        approved_by.clear()

    def save(trip_plan=None):
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"trace_{sid}.json").write_text(dumps(trace), encoding="utf-8")
        if trip_plan is not None:
            (out_dir / f"trip_plan_{sid}.json").write_text(dumps(clean_plan(trip_plan)), encoding="utf-8")

    source = "travel_agent"  # the agent whose answer is being handled, for the error if a part of it is broken
    try:
        for _ in range(MAX_STEPS):
            dec = call("travel_agent", travel_agent.decide, scenario, state)
            source = "travel_agent"
            action, rnd = dec.get("action"), dec.get("round")
            if isinstance(rnd, int) and rnd > MAX_ROUND:
                raise TeamError(f"travel_agent: round {rnd}, the limit is {MAX_ROUND}")
            rnd = rnd if isinstance(rnd, int) else state.get("round") or 1

            if action in ("approve", "escalate"):
                plan = dec.get("trip_plan")
                if not isinstance(plan, dict):
                    raise TeamError(f"travel_agent: {action} without a trip_plan")
                if action == "approve" and not {"rules", "budget"} <= approved_by:
                    raise TeamError("travel_agent: approve, but rules and budget did not both approve the last version")
                if any("everyone_travels" in (a.get("relaxes") or []) for a in plan.get("alternatives", [])
                       if isinstance(a, dict)):
                    raise TeamError("travel_agent: everyone_travels is not supported")
                if action == "escalate":
                    record_old()
                summary = dec.get("reason") or (plan.get("question_for_human") if action == "escalate"
                                                 else "התוכנית מוכנה")
                log("travel_agent", action, summary, rnd)
                save(plan)
                return True
            if action != "send":
                raise TeamError(f"travel_agent: unknown action {action!r}")

            to, dest, stage = dec.get("to"), dec.get("destination"), dec.get("stage")
            if stage in NORMAL_STAGES and dest in state["tried"]:
                raise TeamError(f"travel_agent: sent {dest}, which is already in tried")
            if to == "trip_planner" and not dec.get("transport"):
                raise TeamError("travel_agent: sent to trip_planner without transport")
            if "everyone_travels" in (dec.get("relaxes") or []):
                raise TeamError("travel_agent: everyone_travels is not supported")

            # the travel agent moved on: a new destination, or the same one as an alternative
            old = state.get("destination")
            if dest and old and (dest != old or (stage == "alternative" and state.get("stage") in NORMAL_STAGES)):
                record_old()

            log("travel_agent", "revise" if dec.get("veto") else "propose", dec.get("reason", ""), rnd)
            # if it did not repeat "relaxes", what it wrote before for this same alternative
            answer = send(scenario, dec, dec.get("relaxes") or state.get("relaxes"))
            source = to
            for e in answer_events(to, dec, answer, rnd):
                log(*e)

            # the state: the step as the travel agent wrote it, and the answer as it came
            if dest:
                state["destination"] = dest
            for k in ("stage", "round", "proposal", "transport", "relaxes"):
                if dec.get(k) is not None:
                    state[k] = dec[k]
            # after a veto the old version leaves the state, so it can't be sent again in place of the new one in "message"
            if to in PROPOSERS and dec.get("veto"):
                state.pop("proposal", None)
            state["message"] = {"from": to, **answer}
            if to == "rules" and dec.get("destinations"):
                for k in ("allowed", "rejected", "documents"):
                    state[k] = answer.get(k)
            elif to in CHECKERS:
                rec["proposal"] = dec.get("proposal")
                rec["verdict"] = {"from": to, "verdict": answer.get("verdict"),
                                  "violations": answer.get("violations"), "overage": answer.get("overage"),
                                  "reason": answer.get("reason")}
                if to == "budget":
                    rec["budget"] = {k: answer.get(k) for k in ("per_traveler", "total", "overage", "budget")}
                (approved_by.add if answer.get("verdict") == "approve" else approved_by.discard)(to)
            elif to in PROPOSERS:
                approved_by.clear()
        raise TeamError(f"stopped after {MAX_STEPS} steps without approve or escalate")
    except Exception as e:
        if not isinstance(e, TeamError):
            e = TeamError(f"{source}: a part of the answer is broken: {e!r}")
        save()
        print(f"[{sid}] ERROR: {e}  (trace so far saved in {out_dir})", file=sys.stderr)
        return False


def main():
    ap = argparse.ArgumentParser(description="Run the team on scenarios.")
    ap.add_argument("ids", nargs="*", default=["s1", "s2", "s3", "s4"])
    ap.add_argument("--out", default=str(SOLUTION / "outputs"))
    args = ap.parse_args()
    out_dir = pathlib.Path(args.out)
    ok = [run(sid, out_dir) for sid in args.ids]
    for sid, good in zip(args.ids, ok):
        print(f"[{sid}] {'done' if good else 'stopped with an error'}")
    sys.exit(0 if all(ok) else 1)


if __name__ == "__main__":
    main()
