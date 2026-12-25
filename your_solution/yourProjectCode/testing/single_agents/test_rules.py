# The rules agent: "open" (which destinations are allowed) and "check" (does a proposal break a rule).
import pytest
from cases import cases_for, saved, scenario, run
from checks import check_rules_open, check_rules_check

AGENT = "rules"


def verify(test, out):
    s = scenario(test)
    if "proposal" in test:
        errs = check_rules_check(s, test["destination"], test["proposal"], out, test.get("expect"))
    else:
        errs = check_rules_open(s, out)
    assert errs == [], "\n".join(errs)


def test_saved_output():
    verify(*saved(AGENT))


@pytest.mark.live
@pytest.mark.parametrize("test", cases_for(AGENT))
def test_live(test, record):
    out = run(AGENT, test)
    record(out)
    verify(test, out)
