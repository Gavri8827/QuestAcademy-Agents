# The transport agent: one outbound and one return ticket per traveler, real tickets on days they run.
import pytest
from cases import cases_for, saved, scenario, run
from checks import check_transport

AGENT = "transport"


def verify(test, out):
    errs = check_transport(scenario(test), test["destination"], out, test.get("veto"))
    assert errs == [], "\n".join(errs)


def test_saved_output():
    verify(*saved(AGENT))


@pytest.mark.live
@pytest.mark.parametrize("test", cases_for(AGENT))
def test_live(test, record):
    out = run(AGENT, test)
    record(out)
    verify(test, out)
