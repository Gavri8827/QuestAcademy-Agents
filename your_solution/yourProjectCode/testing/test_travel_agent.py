# The travel agent (manager): the right next step for a given state.
# Each case says what the step must be in "expect". The stage 3 input has no "expect", so it is here.
import pytest
from cases import cases_for, saved, run
from checks import check_travel_agent

AGENT = "travel-agent"

# s4: LON was vetoed at round 3 and no allowed destination is left -> build an alternative
# for a rejected destination, relaxing the constraint that blocked it.
STAGE3_EXPECT = {
    "action": "send", "to": "transport", "stage": "alternative", "round": 1,
    "destination_in": ["ETH", "ATH"],
    "relaxes_for": {"ETH": ["abroad_only"], "ATH": ["passport"]},
}


def verify(test, out):
    errs = check_travel_agent(test["state"], out, test.get("expect", STAGE3_EXPECT))
    assert errs == [], "\n".join(errs)


def test_saved_output():
    verify(*saved(AGENT))


@pytest.mark.live
@pytest.mark.parametrize("test", cases_for(AGENT))
def test_live(test, record):
    out = run(AGENT, test)
    record(out)
    verify(test, out)
