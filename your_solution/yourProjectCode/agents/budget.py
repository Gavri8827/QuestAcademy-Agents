# The budget agent (budget).
# Computes costs and checks that they stay within the group budget and each traveler's personal cap.
#   check(scenario, destination, proposal) -> approve or veto, with the cost per traveler and for the whole
#                                            plan, the overage if any, and the plan's "budget" field
# A Python function adds up the costs, so the money is never calculated "in its head".
# The model does the rest: compares the costs to the budgets, works out the overage and decides.
# Never proposes an alternative, never looks for the cheapest plan, and never checks rules that are not about money.
from agent_skeleton import ask_json
from travel_data import RULES, TRANSPORT, HOTELS, ACTIVITIES, date, trip_dates, destination

NAME = "budget"
CATEGORIES = ["transport", "lodging", "activities", "documents", "local_transport"]

PROMPT = """You are the budget agent in a team that plans a group trip. You check that a proposal stays within
the group budget and within the personal budget of each traveler. You only approve or veto.

You may veto only for:
- the group: the total cost is more than the scenario's group_budget_ils.
- a traveler: the traveler's cost is more than his personal_budget_ils.
  A traveler whose personal_budget_ils is null has no personal cap.

Rules for you:
- "costs" were added up in code from the prices in the data files. Use them as they are; never change them.
- The overage is the cost minus the budget.
- Never propose an alternative. Never look for the cheapest plan. Never check rules that are not about money.
- Write "reason" in Hebrew: who is over the budget and by how much.

Answer with JSON. per_traveler is the cost of each traveler and total the cost of the whole plan, copied
from "costs":
On veto:    {"verdict": "veto", "per_traveler": {"<traveler id>": <cost>}, "total": <cost>,
             "overage": {"group" | "<traveler id>": <amount>}, "reason": "..."}
On approve: {"verdict": "approve", "per_traveler": {"<traveler id>": <cost>}, "total": <cost>,
             "budget": {"total": <cost>, "by_category": <costs by_category>}}"""


# ---------- the costs, computed in code ----------

def compute(scenario, dest, proposal):
    """Cost by category and per traveler, from the prices in the data files (rules.json "costs")."""
    per = {t["id"]: 0.0 for t in scenario["travelers"]}
    cat = {c: 0.0 for c in CATEGORIES}

    def pay(category, amount, traveler):
        cat[category] += amount
        if traveler in per:
            per[traveler] += amount

    for d in proposal.get("documents", []):
        fee = RULES["documents"][d["doc_id"]]["fee_pp_ils"]
        for i in d["traveler_ids"]:
            pay("documents", fee, i)
    for tr in proposal.get("transport", []):
        t = TRANSPORT[tr["transport_id"]]
        for i in tr["traveler_ids"]:
            pay("transport", t["price_pp"], i)
    for lo in proposal.get("lodging", []):
        h = HOTELS[lo["hotel_id"]]
        nights = (date(lo["check_out"]) - date(lo["check_in"])).days
        for room in lo["rooms"]:
            price = h["room_price_per_night"][room["room_type"]] * nights  # per room, not per person
            cat["lodging"] += price
            for i in room["traveler_ids"]:  # split between the people in the room, for personal caps
                per[i] += price / len(room["traveler_ids"])
    for day in proposal.get("days", []):
        for it in day["items"]:
            for i in it["traveler_ids"]:
                pay("activities", ACTIVITIES[it["activity_id"]]["price_pp"], i)
    local = destination(dest)["local_transport_pp_per_day"] * len(trip_dates(scenario))
    for i in per:
        pay("local_transport", local, i)

    return {"total": round(sum(cat.values())),
            "by_category": {k: round(v) for k, v in cat.items()},
            "per_traveler": {k: round(v) for k, v in per.items()}}


# ---------- the agent ----------

def check(scenario, dest, proposal):
    costs = compute(scenario, dest, proposal)
    payload = {"scenario": scenario, "destination": dest, "proposal": proposal, "costs": costs}
    out = ask_json(PROMPT, payload)
    # the model decides (verdict, overage, reason); the numbers always come from the code
    out["per_traveler"], out["total"] = costs["per_traveler"], costs["total"]
    if out.get("verdict") == "approve":
        out["budget"] = {"total": costs["total"], "by_category": costs["by_category"]}
    return out
