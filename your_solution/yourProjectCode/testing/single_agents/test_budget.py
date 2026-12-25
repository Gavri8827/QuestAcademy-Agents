# The budget agent: approve or veto, with the right totals and overage.
import pytest
from cases import cases_for, saved, scenario, run
from checks import check_budget

AGENT = "budget"


def verify(test, out):
    errs = check_budget(scenario(test), test["destination"], test["proposal"], out)
    assert errs == [], "\n".join(errs)


def test_saved_output():
    verify(*saved(AGENT))


@pytest.mark.live
@pytest.mark.parametrize("test", cases_for(AGENT))
def test_live(test, record):
    out = run(AGENT, test)
    record(out)
    verify(test, out)
