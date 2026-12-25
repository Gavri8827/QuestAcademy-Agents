# The trip planner: rooms and days that fit every traveler's limits, opening hours and the transport times.
import pytest
from cases import cases_for, saved, scenario, run
from checks import check_trip_plan

AGENT = "trip-planner"


def verify(test, out):
    errs = check_trip_plan(scenario(test), test["destination"], test["transport"], out, test.get("veto"))
    assert errs == [], "\n".join(errs)


def test_saved_output():
    verify(*saved(AGENT))


@pytest.mark.live
@pytest.mark.parametrize("test", cases_for(AGENT))
def test_live(test, record):
    out = run(AGENT, test)
    record(out)
    verify(test, out)
