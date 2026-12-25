# Adds the --live switch (pytest.ini says where the code is),
# and after a --live run writes report.html from the real results.
import pathlib
import pytest

HERE = pathlib.Path(__file__).resolve().parent
REPORTS = HERE / "reports"  # every report made for the user: report.html, failures.txt, team_report.html

RESULTS = {}  # (agent, case id) -> [{"status": "pass" | "fail" | "crash", "out": the agent's answer}]


def pytest_addoption(parser):
    parser.addoption("--live", action="store_true", help="also run the tests that call the model")
    parser.addoption("--scenario", action="append", help="full team runs: only this scenario (can be repeated)")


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
    if getattr(session.config, "team_ran", False):
        import team_report
        team_report.write()
    if RESULTS:  # only when single-agent live tests ran, so a team run does not empty their report
        import json, report
        REPORTS.mkdir(exist_ok=True)
        report.write(RESULTS, REPORTS / "report.html")
        # failures.txt: for every failed or crashed run, the checker's message and the agent's full answer
        lines = []
        for (agent, case), runs in RESULTS.items():
            for n, r in enumerate(runs, 1):
                if r["status"] != "pass":
                    lines += [f"=== {agent} / {case} / run {n} of {len(runs)}: {r['status']}",
                              f"why: {r['why']}",
                              "answer: " + json.dumps(r["out"], ensure_ascii=False, indent=2), ""]
        (REPORTS / "failures.txt").write_text("\n".join(lines) or "no failures\n", encoding="utf-8")
