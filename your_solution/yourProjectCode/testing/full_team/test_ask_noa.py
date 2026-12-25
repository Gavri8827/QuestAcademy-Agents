# Noa's answer, with the real model (only with --live): choose() on the s4 plan saved in outputs/, so the team
# does not run again. Each result is saved in drafts/<timestamp>/noa_answers/ for table 3 of team_report.html.
#   python -m pytest full_team/test_ask_noa.py --live -s        (-s shows the printed lines)
import datetime, json
import pytest
import ask_noa
from agent_skeleton import dumps
from team import DRAFTS, SOLUTION, noa_fingerprint
from travel_data import HOTELS, destination

# her answer -> what the chosen alternative must give up (only here, never in the prompt)
NOA_CASES = {
    "gives_up_abroad": ("אני מוותרת על חו״ל, העיקר לא לחרוג בתקציב", ["abroad_only"]),
    "gives_up_budget": ("חייבים חו״ל, מאשרת את כל החריגה בתקציב", ["budget"]),
}
SESSION = DRAFTS / datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S") / "noa_answers"


@pytest.mark.live
@pytest.mark.parametrize("noa_case", list(NOA_CASES))
def test_choose(noa_case, request):
    answer, relaxes = NOA_CASES[noa_case]
    plan = json.loads((SOLUTION / "outputs" / "trip_plan_s4.json").read_text(encoding="utf-8"))
    want = [a for a in plan.get("alternatives") or [] if a["relaxes"] == relaxes]
    assert len(want) == 1, f"the saved s4 plan must have one alternative that gives up exactly {relaxes}"

    request.config.team_ran = True  # conftest rebuilds team_report.html at the end
    result = {"case": noa_case, "fingerprint": noa_fingerprint(), "passed": False, "destination": None, "reply": None}
    try:
        choice, alt = ask_noa.choose(plan, answer)
        result.update(passed=alt == want[0], destination=choice["destination"], reply=choice["reply"])
    except Exception as e:
        result["reply"] = f"קריסה: {e!r}"
        raise
    finally:
        SESSION.mkdir(parents=True, exist_ok=True)
        n = len(list(SESSION.glob(f"{noa_case}_*.json"))) + 1
        (SESSION / f"{noa_case}_{n}.json").write_text(dumps(result), encoding="utf-8")

    print(f"\nנועה: {answer}\nתשובה: {choice['reply']}")
    if alt:
        print(f"יעד: {destination(alt['destination'])['name']}\nמלון: "
              f"{', '.join(HOTELS[lo['hotel_id']]['name'] for lo in alt['lodging'])}\nסה\"כ: {alt['budget']['total']:,}")
    assert alt == want[0], f"expected the alternative that gives up {relaxes}, got {choice}"
