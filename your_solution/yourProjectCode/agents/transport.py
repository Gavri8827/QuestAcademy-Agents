# The transport agent (transport).
# Proposes an outbound and a return ticket for every traveler to the destination the manager chose.
# If the proposal was vetoed, it builds another plan from the reason it got.
#   propose(scenario, destination, veto=None, relaxes=None) -> {"transport": [...], "tradeoffs": [...]}
# Only ids that exist in transport.json. Never plans for another destination. Never sums costs.
from agent_skeleton import ask_json
from travel_data import TRANSPORT, trip_dates

NAME = "transport"

PROMPT = """You are the transport agent in a team that plans a group trip from Tel Aviv.
The manager already chose the destination. You propose the outbound and the return ticket for every traveler.

You receive the scenario (travelers, budget, dates), the destination, and "options": the tickets from
transport.json for this destination. Each option lists the days it runs ("days").

Rules:
- Every traveler gets exactly one outbound ticket on the first day of the trip and exactly one return
  ticket on the last day. You may split the group between tickets.
- Use only transport_id values from "options". Never invent a ticket, a time or a price.
- A ticket can only be used on a day that is in its "days". "trip_days" gives every date of the trip
  with its weekday, computed in code. Use those weekdays; never compute weekdays yourself.
- In Israel there are no flights or buses on Shabbat (Saturday).
- Only plan for the destination you were given.
- Do not add up costs. The budget agent does that.
- Keep in mind the group budget and each traveler's personal_budget_ils.
- If "veto" is given, your last proposal was vetoed: build a new plan that fixes the reason.
  If there is an overage, save at least that much.
- If "relaxes" is given, this plan is an alternative that gives up the constraints listed there. Plan as if
  those constraints do not exist, and never return an empty plan because of them. All the other constraints
  still apply. If "budget" is listed, you may go over the budget, but still keep the cost as low as you can.
- If a traveler's wish is not met because of the tickets, add a tradeoff with the reason, in Hebrew.

Answer with JSON. "date" is the day you use the ticket (the first day of the trip for an outbound ticket,
the last day for a return ticket). "price_pp" is copied from the option, exactly as it is:
{"transport": [{"transport_id": "...", "date": "YYYY-MM-DD", "traveler_ids": ["..."], "price_pp": 0}],
 "tradeoffs": [{"traveler_id": "...", "issue": "...", "decision": "...", "reason": "..."}]}"""


def trip_days(scenario):
    """Every date of the trip with its weekday, computed in code ("sun", "mon", ... as in the data files)."""
    return [{"date": d.isoformat(), "weekday": d.strftime("%a").lower()} for d in trip_dates(scenario)]


def options(dest):
    return [{k: t[k] for k in ("id", "direction", "mode", "name", "depart", "arrive", "price_pp", "days")}
            for t in TRANSPORT.values() if t["city"] == dest]


def propose(scenario, dest, veto=None, relaxes=None):
    opts = options(dest)
    payload = {"scenario": scenario, "destination": dest, "trip_days": trip_days(scenario),
               "options": opts, "veto": veto, "relaxes": relaxes}
    return ask_json(PROMPT, payload)
