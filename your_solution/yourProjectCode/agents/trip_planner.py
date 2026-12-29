# The trip planner agent (trip_planner).
# Chooses the hotel and activities and builds the days around each traveler's wishes and limits,
# following the transport plan it got. If the proposal was vetoed, it builds another one from the reason.
#   propose(scenario, destination, transport, veto=None, relaxes=None) -> {"lodging": [...], "days": [...], "tradeoffs": [...]}
# Only ids that exist in hotels.json and activities.json. Never plans for another destination,
# never changes the transport, never sums costs.
from agent_skeleton import ask_json
from travel_data import TRANSPORT, HOTELS, ACTIVITIES, RULES, trip_dates, add_minutes, traveler_times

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
  An activity lasts at least duration_min, and it can start at "latest_start" at the latest, or it closes before
  it is done ("latest_start" is computed in code). If its "notes" give a fixed start time, start exactly then.
- Never schedule a place whose "notes" do not fit the traveler.
- "traveler_times" gives, for every traveler, "earliest_start" on the first day and "must_leave_by" on the last
  day, computed in code from the tickets, the transfer and the waiting time. On first_day nothing starts before
  earliest_start, and on last_day nothing ends after must_leave_by. Use these times as they are; never compute
  them yourself.
- "trip_days" also gives the weekday of every date, computed in code. Never compute weekdays yourself.
- No traveler is in two activities at the same time.
- Do not add up costs. The budget agent does that. Keep in mind the group budget and each
  personal_budget_ils: room prices are per room per night, activity prices are per person.
- If "veto" is given, your last proposal was vetoed: build a new plan that fixes the reason.
  If there is an overage, save at least that much, for the group and for each traveler named in it.
  If saving all of it is impossible, still save as much as you can: the cheapest rooms that fit everyone's
  limits, and free activities instead of paid ones. Compare with the vetoed plan ("proposal" in "veto") item by
  item: never return the same plan while something cheaper fits, and never a more expensive one. A wish is not
  a reason to choose a more expensive room after a budget veto: write a tradeoff instead.
- If "relaxes" is given, this plan is an alternative that gives up the constraints listed there. Plan as if
  those constraints do not exist, and never return an empty plan because of them. All the other constraints
  still apply. If "budget" is listed, you may go over the budget, but still keep the cost as low as you can.
- If a traveler's wish is not met, add a tradeoff with the reason, in Hebrew.
- Before you answer, check yourself: go over every item of every day, one by one, and make sure that its
  activity_id is in the "open_activities" of that same date, and that its start and end are within the hours
  written there. Also check that it does not start after its "latest_start", and that the time from start to end
  is at least its duration_min. If not, move it, replace it with an activity that fits, or remove it.

Answer with JSON. check_in is the first day of the trip and check_out the last day. Prices are copied from
the files, exactly as they are: room_price_per_night from the hotel's room type, price_pp from the activity.
Days are in date order, and the items of each day in order of their start time:
{"lodging": [{"hotel_id": "...", "check_in": "YYYY-MM-DD", "check_out": "YYYY-MM-DD",
              "rooms": [{"room_type": "double", "traveler_ids": ["...", "..."], "room_price_per_night": 0}]}],
 "days": [{"date": "YYYY-MM-DD", "items": [{"activity_id": "...", "start": "HH:MM", "end": "HH:MM",
                                             "traveler_ids": ["..."], "price_pp": 0}]}],
 "tradeoffs": [{"traveler_id": "...", "issue": "...", "decision": "...", "reason": "..."}]}"""


def open_activities(dest, weekday):
    """The activities of the destination that are open on this weekday, with their hours on it, how long they last,
    and the latest time they can start and still finish before closing."""
    out = []
    for a in ACTIVITIES.values():
        if a["city"] == dest and weekday in a["days"]:
            start, end = a["hours_override"].get(weekday, (a["open"], a["close"]))
            out.append({"activity_id": a["id"], "open": start, "close": end,
                        "duration_min": a["duration_min"], "latest_start": add_minutes(end, -a["duration_min"])})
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
        "traveler_times": traveler_times(dest, transport),
        "rules": RULES,
        "hotels": [h for h in HOTELS.values() if h["city"] == dest],
        "activities": [a for a in ACTIVITIES.values() if a["city"] == dest],
        "veto": veto,
        "relaxes": relaxes,
    }
    return ask_json(PROMPT, payload)
