# The travel data (instructions_and_data/data): loaded once, with small helpers for dates.
# Facts only. Every agent that needs data reads it from here, so nobody invents a hotel or a price.
import calendar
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


def traveler_times(dest, transport):
    """For every traveler, from their tickets: from when they can start on the first day (arrival + transfer),
    and by when they must leave on the last day (departure - waiting time - transfer)."""
    transfer, rows = destination(dest)["transfer_min"], {}
    for t in transport:
        ticket = TRANSPORT.get(t["transport_id"])
        if not ticket:
            continue
        if ticket["direction"] == "outbound":
            times = {"first_day": t["date"], "earliest_start": add_minutes(ticket["arrive"], transfer)}
        else:
            wait = RULES["timing"]["flight_checkin_buffer_min" if ticket["mode"] == "flight" else "bus_buffer_min"]
            times = {"last_day": t["date"], "must_leave_by": add_minutes(ticket["depart"], -wait - transfer)}
        for who in t.get("traveler_ids", []):
            rows.setdefault(who, {"traveler_id": who}).update(times)
    return list(rows.values())


def passport_dates(scenario, destinations):
    """For every destination with a passport rule and every traveler: until when the passport must be valid, until when
    it is valid, and the days between them (negative = it ends too early)."""
    end, rows = date(scenario["trip"]["end_date"]), []
    for dest in destinations:
        rule = destination(dest)["passport"]
        if not rule:
            continue
        need = add_months(end, rule.get("min_validity_months_after_departure", 0))
        for t in scenario["travelers"]:
            rows.append({"destination": dest, "traveler_id": t["id"], "must_be_valid_until": need.isoformat(),
                         "passport_expires": t["passport_expires"],
                         "days_to_spare": (date(t["passport_expires"]) - need).days})
    return rows


def add_months(day, months):
    years, month = divmod(day.month - 1 + months, 12)
    year, month = day.year + years, month + 1
    return dt.date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def add_minutes(hhmm, minutes):
    total = int(hhmm[:2]) * 60 + int(hhmm[3:]) + minutes
    return f"{total // 60:02d}:{total % 60:02d}"
