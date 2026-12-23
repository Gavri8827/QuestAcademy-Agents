# The travel world (instructions_and_data/data): loaded once, with small helpers for dates.
# Facts only. Every agent that needs data reads it from here, so nobody invents a hotel or a price.
import datetime as dt
from agent_skeleton import load_json

RULES = load_json("data/rules.json")
TRANSPORT = {t["id"]: t for t in load_json("data/transport.json")}
HOTELS = {h["id"]: h for h in load_json("data/hotels.json")}
ACTIVITIES = {a["id"]: a for a in load_json("data/activities.json")}


def date(s):
    return dt.date.fromisoformat(s)


def trip_dates(scenario):
    start, end = date(scenario["trip"]["start_date"]), date(scenario["trip"]["end_date"])
    return [start + dt.timedelta(days=k) for k in range((end - start).days + 1)]


def destination(code):
    return RULES["destinations"][code]
