# Runs scenarios with the team (run_team.run, unchanged) and keeps a full picture of every run, for the user only.
# Each agent call is wrapped from outside to record what it got and what it returned; nothing in the team changes.
# Each run gets its own new folder, nothing is overwritten, and your_solution/outputs/ is never touched:
#   run_viewer/runs/<date-time>_<sid>/  flow.html, steps.json, trace_<sid>.json, trip_plan_<sid>.json
#   python run_viewer/run_and_view.py s1 [s2 ...]      (no ids = s1-s4)   -- live: uses the model
import contextlib, copy, datetime, io, json, pathlib, sys, time

ROOT = pathlib.Path(__file__).resolve().parents[2]  # yourProjectCode/
sys.path[:0] = [str(ROOT / "trip_team"), str(ROOT)]
import run_team
from agent_skeleton import load_scenario, dumps
from agents import rules, budget, transport, trip_planner, travel_agent
from view_trace import build_html, new_run_dir

STEPS = []

# what each call got, without the scenario (the same on every call; it is shown once at the bottom)
CALLS = {
    (travel_agent, "decide"): lambda scenario, state: {"state": state},
    (rules, "open"): lambda scenario, destinations=None: {"destinations": destinations},
    (rules, "check"): lambda scenario, dest, proposal: {"destination": dest, "proposal": proposal},
    (budget, "check"): lambda scenario, dest, proposal: {"destination": dest, "proposal": proposal},
    (transport, "propose"): lambda scenario, dest, veto=None, relaxes=None:
        {"destination": dest, "veto": veto, "relaxes": relaxes},
    (trip_planner, "propose"): lambda scenario, dest, transport, veto=None, relaxes=None:
        {"destination": dest, "transport": transport, "veto": veto, "relaxes": relaxes},
}


def wrap(module, name, describe):
    fn = getattr(module, name)

    def recorded(*args):
        step = {"n": len(STEPS) + 1, "agent": module.NAME, "call": name,
                "time": datetime.datetime.now().strftime("%H:%M:%S"),
                "input": copy.deepcopy(describe(*args)), "output": None, "error": None}
        STEPS.append(step)
        t0 = time.time()
        try:
            out = fn(*args)
            step["output"] = copy.deepcopy(out)
            return out
        except Exception as e:
            step["error"] = repr(e)
            raise
        finally:
            step["seconds"] = round(time.time() - t0, 1)

    setattr(module, name, recorded)


def run_one(sid):
    STEPS.clear()
    d = new_run_dir(sid)
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        ok = run_team.run(sid, d)
    error = err.getvalue().strip() or None
    if error:
        print(error, file=sys.stderr)
    tpath, ppath = d / f"trace_{sid}.json", d / f"trip_plan_{sid}.json"
    trace = json.loads(tpath.read_text(encoding="utf-8")) if tpath.exists() else []
    plan = json.loads(ppath.read_text(encoding="utf-8")) if ppath.exists() else None
    (d / "steps.json").write_text(dumps(STEPS), encoding="utf-8")
    (d / "flow.html").write_text(build_html(sid, trace, plan, STEPS, error, load_scenario(sid)), encoding="utf-8")
    print(f"[{sid}] {'done' if ok else 'stopped with an error'}: {d / 'flow.html'}")
    return ok


def main():
    for (module, name), describe in CALLS.items():
        wrap(module, name, describe)
    ids = sys.argv[1:] or ["s1", "s2", "s3", "s4"]
    ok = [run_one(sid) for sid in ids]
    sys.exit(0 if all(ok) else 1)


if __name__ == "__main__":
    main()
