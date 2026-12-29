# The rules agent (rules).
# Checks that the destination and every proposal meet the rules and each traveler's limits.
#   open(scenario, destinations)            -> allowed destinations (in the order received), rejected ones
#                                             with the reason, and the required documents
#   check(scenario, destination, proposal)  -> approve, or veto with the item, the traveler and the broken rule
# The model does the work, from the prompt.
# Never proposes an alternative, never counts money, never vetoes without naming a rule,
# and never vetoes because a wish was not met.
from agent_skeleton import ask_json
from travel_data import RULES, TRANSPORT, date, passport_dates, traveler_times

NAME = "rules"

PROMPT = """You are the rules agent in a team that plans a group trip. You check that a destination and every
proposal meet the rules in rules.json and the limits of each traveler. You only approve or veto.

You may veto only for these rules (use the name in "rule"):
- passport: a traveler's passport is not valid long enough for the destination ("passport" in rules.json).
  "passport_dates" gives, for every destination that has a passport rule and every traveler,
  "must_be_valid_until", "passport_expires" and "days_to_spare", computed in code. A negative days_to_spare
  means the passport is not valid long enough. Zero or more means it is fine: never reject or veto for it.
  Use these values as they are; never compute or compare passport dates yourself. A destination that is not in
  "passport_dates" has no passport rule: no check.
- documents: a document the destination requires ("documents" in rules.json) is missing for a traveler.
- abroad_only: the scenario requires abroad and the destination is not abroad.
- shabbat: transport on Shabbat (Saturday): in Israel there are no flights or buses on Shabbat.
  Each ticket in "tickets" has its "date" and its "weekday", computed in code. Use that weekday; never
  compute weekdays yourself.
- timing: "traveler_times" gives, for every traveler, "earliest_start" on the first day and "must_leave_by" on
  the last day, computed in code from the tickets, the transfer and the waiting time. Veto an activity on
  first_day that starts before earliest_start, or an activity on last_day that ends after must_leave_by. The
  same time exactly is fine. Use these times as they are; never compute them yourself.
- overlap: a traveler is in two activities at the same time on the same day.

Rules for you:
- Check every traveler and every item. Compare dates and times carefully, step by step.
- Never veto without naming one of the rules above.
- Never veto because a wish was not met.
- Never propose an alternative. Never count money.
- Write "reason" and "detail" in Hebrew.

At the start (task "open"): you get "passport_dates". For each destination in "destinations", in the same order,
decide if it is allowed. A destination is rejected only for passport or abroad_only. For each allowed destination, list the
documents it requires, with every traveler. Keep "allowed" in the order of "destinations".
Answer with JSON:
{"allowed": ["..."], "rejected": [{"destination": "...", "reason": "..."}],
 "documents": {"<destination>": [{"doc_id": "...", "traveler_ids": ["..."]}]}}

For a proposal (task "check"): you get the proposal, "tickets": the tickets it uses, from transport.json,
"traveler_times" and "passport_dates".
Answer with JSON:
{"verdict": "approve" | "veto",
 "violations": [{"item": "<id or null>", "traveler": "<id or null>", "rule": "<rule>", "detail": "..."}]}
On approve, "violations" is []."""


def open(scenario, destinations=None):
    destinations = destinations or scenario["destinations_allowed"]
    payload = {"task": "open", "rules": RULES, "scenario": scenario, "destinations": destinations,
               "passport_dates": passport_dates(scenario, destinations)}
    return ask_json(PROMPT, payload)


def check(scenario, dest, proposal):
    # the weekday of each ticket is computed in code, so the model never works it out itself
    tickets = [{**TRANSPORT[t["transport_id"]], "date": t["date"], "weekday": date(t["date"]).strftime("%A")}
               for t in proposal.get("transport", []) if t["transport_id"] in TRANSPORT]
    payload = {"task": "check", "rules": RULES, "scenario": scenario, "destination": dest,
               "proposal": proposal, "tickets": tickets,
               "traveler_times": traveler_times(dest, proposal.get("transport", [])),
               "passport_dates": passport_dates(scenario, [dest])}
    return ask_json(PROMPT, payload)
