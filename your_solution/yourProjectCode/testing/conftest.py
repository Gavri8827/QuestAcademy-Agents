# Makes the project code importable (world, agents, test_agents), adds the --live switch,
# and after a --live run writes report.html from the real results.
import pathlib, sys
import pytest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))  # yourProjectCode
sys.path.insert(0, str(HERE))         # testing (checks, cases, report)

RESULTS = {}  # (agent, case id) -> [{"status": "pass" | "fail" | "crash", "out": the agent's answer}]


def pytest_addoption(parser):
    parser.addoption("--live", action="store_true", help="also run the tests that call the model")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--live"):
        return
    skip = pytest.mark.skip(reason="calls the model: run with --live")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def record(request):
    """A live test calls record(out) right after the agent answers."""
    box = {}
    request.node._record_box = box
    return lambda out: box.__setitem__("out", out)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    box = getattr(item, "_record_box", None)
    test = getattr(item, "funcargs", {}).get("test")
    if rep.when != "call" or box is None or not isinstance(test, dict):
        return
    # crash = the agent never answered (an error before record); otherwise checks.py decided
    status = "crash" if "out" not in box else ("pass" if rep.passed else "fail")
    RESULTS.setdefault((test["_agent"], test["_id"]), []).append({
        "status": status, "out": box.get("out"),
        # the checker's own list of mistakes (the assert message), without pytest's explanation after it
        "why": str(call.excinfo.value).split("\nassert ")[0] if call.excinfo else ""})


def pytest_sessionfinish(session):
    if session.config.getoption("--live"):
        import json, report
        report.write(RESULTS, HERE / "report.html")
        # failures.txt: for every failed or crashed run, the checker's message and the agent's full answer
        lines = []
        for (agent, case), runs in RESULTS.items():
            for n, r in enumerate(runs, 1):
                if r["status"] != "pass":
                    lines += [f"=== {agent} / {case} / run {n} of {len(runs)}: {r['status']}",
                              f"why: {r['why']}",
                              "answer: " + json.dumps(r["out"], ensure_ascii=False, indent=2), ""]
        (HERE / "failures.txt").write_text("\n".join(lines) or "no failures\n", encoding="utf-8")
