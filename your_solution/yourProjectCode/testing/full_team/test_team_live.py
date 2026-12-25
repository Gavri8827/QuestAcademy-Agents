# The whole team on the full scenarios, with the real model (only with --live).
# Each run is saved in drafts/<timestamp>/<case>/run_<n>/ (s0: outputs_s0/<timestamp>/s0/run_<n>/) and judged by team.py;
# your_solution/outputs/ is never touched. New s0 runs replace the older s0 runs; all other runs are kept.
#   python -m pytest full_team/test_team_live.py --live [--scenario s1] [--count=3]
import datetime
import pytest
from team import CASES, drop_old_s0_runs, judge_run, new_run_folder, run_case, runs_dir

SESSION = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def pytest_generate_tests(metafunc):
    chosen = metafunc.config.getoption("--scenario") or list(CASES)
    if unknown := [c for c in chosen if c not in CASES]:
        raise pytest.UsageError(f"unknown scenario {unknown}, choose from {list(CASES)}")
    metafunc.parametrize("case", chosen)


@pytest.mark.live
def test_full_run(case, request):
    request.config.team_ran = True  # conftest builds team_report.html at the end
    folder = run_case(case, new_run_folder(runs_dir(case) / SESSION, case))
    if case == "s0":
        drop_old_s0_runs(SESSION)  # only after the new run is saved
    verdict = judge_run(folder)
    lines = [f"{p['kind']}: step {p['step']}, {p['agent']}: {'; '.join(p['what'])}" for p in verdict["problems"]]
    assert verdict["passed"], "\n".join([f"saved in {verdict['folder']}", *verdict["result"], *lines])
