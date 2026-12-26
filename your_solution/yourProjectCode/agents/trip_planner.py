# The trip planner agent (trip_planner).
# Chooses the hotel and activities and builds the days around each traveler's wishes and limits,
# following the transport plan it got. If the proposal was vetoed, it builds another one from the reason.
#   propose(scenario, destination, transport, veto=None, relaxes=None) -> {"lodging": [...], "days": [...], "tradeoffs": [...]}
# Only ids that exist in hotels.json and activities.json. Never plans for another destination,
# never changes the transport, never sums costs.
from agent_skeleton import ask_json
from travel_data import TRANSPORT, HOTELS, ACTIVITIES, RULES, trip_dates

NAME = "trip_planner"

PROMPT = """You are the trip planner in a team that plans a group trip. The destination and the transport
are already fixed. You choose the hotel rooms and the activities and build the days, around the wishes
and the limits of each traveler, like a person who plans a real trip would.

You receive the scenario (travelers, budget, dates), the destination, the approved transport with its
"tickets" from transport.json, rules.json, and the hotels and activities of this destination from the
data files.

Rules:
- Use only hotel_id and activity_id values you were given. Never invent a place, a time or a price.
- Only plan for the destination you were given. Do not change the transport.
- Every traveler sleeps in one room every night of the trip. double = up to 2 people, single = 1.
- Never place a traveler somewhere that does not fit their limits: no hotel or activity with more
  "steps" than the traveler's max_steps, and no food activity with vegetarian_ok false for a traveler
  whose dietary is "vegetarian".
- Read each traveler's "wishes" and "notes" (in Hebrew) and match them to the places, for example
  "quiet" for a traveler who wants quiet.
- "trip_days" gives, for every date, "open_activities": the activities that are open on that date, with their
  hours on that date, computed in code. For each day choose only activities from the "open_activities" of that
  same date, and only within the hours written there. An activity that is not in the list is closed that day.
  An activity lasts at least duration_min.
- Never schedule a place whose "notes" do not fit the traveler.
- First day: nothing starts before the traveler is at the hotel: the arrival time of his outbound
  ticket plus the destination's transfer_min. Last day: nothing ends after the traveler must leave:
  the departure time of his return ticket, minus the waiting time (flight_checkin_buffer_min for a
  flight, bus_buffer_min for a bus) and minus transfer_min.
- "trip_days" also gives the weekday of every date, computed in code. Never compute weekdays yourself.
- No traveler is in two activities at the same time.
- Do not add up costs. The budget agent does that. Keep in mind the group budget and each
  personal_budget_ils: room prices are per room per night, activity prices are per person.
- If "veto" is given, your last proposal was vetoed: build a new plan that fixes the reason.
  If there is an overage, save at least that much.
- If "relaxes" is given, this plan is an alternative that gives up the constraints listed there. Plan as if
  those constraints do not exist, and never return an empty plan because of them. All the other constraints
  still apply. If "budget" is listed, you may go over the budget, but still keep the cost as low as you can.
- If a traveler's wish is not met, add a tradeoff with the reason, in Hebrew.
- Before you answer, check yourself: go over every item of every day, one by one, and make sure that its
  activity_id is in the "open_activities" of that same date, and that its start and end are within the hours
  written there. If not, replace it with an activity that is open, or remove it.

Answer with JSON. check_in is the first day of the trip and check_out the last day. Prices are copied from
the files, exactly as they are: room_price_per_night from the hotel's room type, price_pp from the activity.
Days are in date order, and the items of each day in order of their start time:
{"lodging": [{"hotel_id": "...", "check_in": "YYYY-MM-DD", "check_out": "YYYY-MM-DD",
              "rooms": [{"room_type": "double", "traveler_ids": ["...", "..."], "room_price_per_night": 0}]}],
 "days": [{"date": "YYYY-MM-DD", "items": [{"activity_id": "...", "start": "HH:MM", "end": "HH:MM",
                                             "traveler_ids": ["..."], "price_pp": 0}]}],
 "tradeoffs": [{"traveler_id": "...", "issue": "...", "decision": "...", "reason": "..."}]}"""


def open_activities(dest, weekday):
    """The activities of the destination that are open on this weekday, with their hours on it."""
    out = []
    for a in ACTIVITIES.values():
        if a["city"] == dest and weekday in a["days"]:
            start, end = a["hours_override"].get(weekday, (a["open"], a["close"]))
            out.append({"activity_id": a["id"], "open": start, "close": end})
    return out


def trip_days(scenario, dest):
    """Every date of the trip with its weekday ("sun", "mon", ... as in the data files) and what is open on it."""
    days = [(d.isoformat(), d.strftime("%a").lower()) for d in trip_dates(scenario)]
    return [{"date": d, "weekday": w, "open_activities": open_activities(dest, w)} for d, w in days]


def propose(scenario, dest, transport, veto=None, relaxes=None):
    payload = {
        "scenario": scenario,
        "destination": dest,
        "trip_days": trip_days(scenario, dest),
        "transport": transport,
        "tickets": [TRANSPORT[tr["transport_id"]] for tr in transport if tr["transport_id"] in TRANSPORT],
        "rules": RULES,
        "hotels": [h for h in HOTELS.values() if h["city"] == dest],
        "activities": [a for a in ACTIVITIES.values() if a["city"] == dest],
        "veto": veto,
        "relaxes": relaxes,
    }
    return ask_json(PROMPT, payload)
