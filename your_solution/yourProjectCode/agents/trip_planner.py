# The trip planner agent (trip_planner).
# Chooses the hotel and activities and builds the days around each traveler's wishes and limits,
# following the transport plan it got. If the proposal was vetoed, it builds another one from the reason.
#   propose(scenario, destination, transport, veto=None) -> {"lodging": [...], "days": [...], "tradeoffs": [...]}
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
- Never schedule a place on a day it is closed (not in "days"), or outside its hours
  ("hours_override" wins on its days). An activity lasts at least duration_min.
- Never schedule a place whose "notes" do not fit the traveler.
- First day: nothing starts before the traveler is at the hotel: the arrival time of his outbound
  ticket plus the destination's transfer_min. Last day: nothing ends after the traveler must leave:
  the departure time of his return ticket, minus the waiting time (flight_checkin_buffer_min for a
  flight, bus_buffer_min for a bus) and minus transfer_min.
- "trip_days" gives every date of the trip with its weekday, computed in code. Use those weekdays
  for opening days and hours_override; never compute weekdays yourself.
- No traveler is in two activities at the same time.
- Do not add up costs. The budget agent does that. Keep in mind the group budget and each
  personal_budget_ils: room prices are per room per night, activity prices are per person.
- If "veto" is given, your last proposal was vetoed: build a new plan that fixes the reason.
  If there is an overage, save at least that much.
- If a traveler's wish is not met, add a tradeoff with the reason, in Hebrew.

Answer with JSON. check_in is the first day of the trip and check_out the last day. Prices are copied from
the files, exactly as they are: room_price_per_night from the hotel's room type, price_pp from the activity.
Days are in date order, and the items of each day in order of their start time:
{"lodging": [{"hotel_id": "...", "check_in": "YYYY-MM-DD", "check_out": "YYYY-MM-DD",
              "rooms": [{"room_type": "double", "traveler_ids": ["...", "..."], "room_price_per_night": 0}]}],
 "days": [{"date": "YYYY-MM-DD", "items": [{"activity_id": "...", "start": "HH:MM", "end": "HH:MM",
                                             "traveler_ids": ["..."], "price_pp": 0}]}],
 "tradeoffs": [{"traveler_id": "...", "issue": "...", "decision": "...", "reason": "..."}]}"""


def trip_days(scenario):
    """Every date of the trip with its weekday, computed in code ("sun", "mon", ... as in the data files)."""
    return [{"date": d.isoformat(), "weekday": d.strftime("%a").lower()} for d in trip_dates(scenario)]


def propose(scenario, dest, transport, veto=None):
    payload = {
        "scenario": scenario,
        "destination": dest,
        "trip_days": trip_days(scenario),
        "transport": transport,
        "tickets": [TRANSPORT[tr["transport_id"]] for tr in transport if tr["transport_id"] in TRANSPORT],
        "rules": RULES,
        "hotels": [h for h in HOTELS.values() if h["city"] == dest],
        "activities": [a for a in ACTIVITIES.values() if a["city"] == dest],
        "veto": veto,
    }
    return ask_json(PROMPT, payload)
