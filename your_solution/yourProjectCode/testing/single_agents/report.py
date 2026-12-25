# Writes report.html after a --live run: one Hebrew table per agent.
# ✅/❌ come only from checks.py (the test passed or failed). "מה הסוכן החזיר" is built here from the
# agent's real output, never from the expected answer.
import html
from travel_data import RULES, TRANSPORT
from cases import AGENTS, all_cases, scenario
from checks import ticket_cost, planner_cost, first_last

AGENT_HE = {"rules": "סוכן החוקים", "budget": "סוכן התקציב", "transport": "סוכן התחבורה",
            "trip-planner": "מתכנן הטיול", "travel-agent": "סוכן הנסיעות"}
TO_HE = {"rules": "סוכן החוקים", "budget": "סוכן התקציב", "transport": "סוכן התחבורה",
         "trip_planner": "מתכנן הטיול"}
RULE_HE = {"passport": "דרכון", "documents": "מסמכים", "abroad_only": "חו\"ל בלבד", "shabbat": "שבת",
           "timing": "תזמון", "overlap": "חפיפה"}
RELAX_HE = {"budget": "תקציב", "passport": "דרכון", "abroad_only": "חו\"ל בלבד", "everyone_travels": "כולם נוסעים"}
MODE_HE = {"flight": "טיסה", "bus": "אוטובוס"}
MAX_WORDS = 12


def _dest(code):
    return RULES["destinations"].get(code, {}).get("name", "יעד לא מוכר")


def _names(test, ids):
    people = {t["id"]: t["name"] for t in scenario(test)["travelers"]}
    names = [people.get(i, "מטייל לא מוכר") for i in ids if i]
    return ", ".join(names[:2]) + (f" ועוד {len(names) - 2}" if len(names) > 2 else "")


def _date(d):
    y, m, day = d.split("-")
    return f"{int(day)}.{int(m)}"


def _money(n):
    return f"{round(n):,}"


def _who(test, key):
    return "הקבוצה" if key == "group" else _names(test, [key])


def say_rules(test, out):
    if "proposal" not in test:
        ok = ", ".join(_dest(d) for d in out.get("allowed", [])) or "אין"
        bad = ", ".join(_dest(r.get("destination")) for r in out.get("rejected", [])) or "אין"
        return f"מותרים: {ok}. נפסלו: {bad}"
    if out.get("verdict") == "approve":
        return "אישר, בלי הפרות" if not out.get("violations") else "אישר, אבל עם הפרות"
    parts = []
    for rule in dict.fromkeys(v.get("rule") for v in out.get("violations") or []):
        who = [v.get("traveler") for v in out["violations"] if v.get("rule") == rule and v.get("traveler")]
        parts.append(RULE_HE.get(rule, "חוק לא מוכר") + (f" ({_names(test, list(dict.fromkeys(who)))})" if who else ""))
    return "וטו: " + ("; ".join(parts) or "בלי פירוט")


def say_budget(test, out):
    total = out.get("total")
    if out.get("verdict") == "approve":
        ran = (out.get("per_traveler") or {}).get("ran")
        return f"אישר, סה\"כ {_money(total)}" + (f", רן {_money(ran)}" if ran is not None else "")
    over = "; ".join(f"{_who(test, k)} חורג ב-{_money(v)}" for k, v in (out.get("overage") or {}).items())
    return "וטו: " + (over or "בלי חריגה")


def _legs(items, direction):
    legs = []
    for tr in items:
        t = TRANSPORT.get(tr.get("transport_id"))
        if not t:
            legs.append("כרטיס לא קיים")
        elif t["direction"] == direction:
            legs.append(f"{MODE_HE.get(t['mode'], t['mode'])} {_date(tr.get('date', '0-0-0'))}")
    return ", ".join(dict.fromkeys(legs)) or "אין"


def say_transport(test, out):
    items = out.get("transport") or []
    text = f"הלוך: {_legs(items, 'outbound')}. חזור: {_legs(items, 'return')}"
    over = (test.get("veto") or {}).get("overage") or {}
    if over:
        cost = ticket_cost(items)
        text += ". " + "; ".join(f"{_who(test, k)} משלם {_money(cost.get(k, sum(cost.values())))}" for k in over)
    return text


def say_trip_planner(test, out):
    s = scenario(test)
    first, last = first_last(s)
    days = {d.get("date"): d.get("items", []) for d in out.get("days") or []}
    n = sum(len(v) for v in days.values())
    start = min((i["start"] for i in days.get(first, [])), default=None)
    end = max((i["end"] for i in days.get(last, [])), default=None)
    text = f"{n} פעילויות, יום ראשון " + (f"מ-{start}" if start else "ריק") + \
           ", אחרון " + (f"עד {end}" if end else "ריק")
    over = (test.get("veto") or {}).get("overage") or {}
    if over:
        cost = planner_cost(s, test["destination"], out)
        text += ", " + "; ".join(f"{_who(test, k)} {_money(cost.get(k, sum(cost.values())))}" for k in over)
    return text


def say_travel_agent(test, out):
    action = out.get("action")
    if action == "approve":
        return f"אישר תוכנית ל{_dest((out.get('trip_plan') or {}).get('destination'))}"
    if action == "escalate":
        return f"העביר לנועה עם {len((out.get('trip_plan') or {}).get('alternatives', []))} חלופות"
    if action != "send":
        return "צעד לא מוכר"
    text = f"שלח ל{TO_HE.get(out.get('to'), 'סוכן לא מוכר')}"
    if out.get("to") == "rules" and out.get("destinations"):
        return text + f" {len(out['destinations'])} יעדים"
    if out.get("destination"):
        text += f": {_dest(out['destination'])}"
    if out.get("round"):
        text += f", סבב {out['round']}"
    if out.get("stage") == "alternative":
        text += ", חלופה"
    if out.get("relaxes"):
        text += ", מוותר על " + ", ".join(RELAX_HE.get(r, "אילוץ לא מוכר") for r in out["relaxes"])
    if out.get("veto"):
        text += ", עם הווטו"
    return text


SAY = {"rules": say_rules, "budget": say_budget, "transport": say_transport,
       "trip-planner": say_trip_planner, "travel-agent": say_travel_agent}


def said(agent, test, out):
    try:
        text = SAY[agent](test, out) if isinstance(out, dict) else "תשובה לא תקינה"
    except Exception:
        text = "תשובה לא תקינה"
    words = text.split()
    return " ".join(words[:MAX_WORDS]) + (" …" if len(words) > MAX_WORDS else "")


def row(agent, test, runs):
    """(what we checked, what the agent returned, match cell, matched?) for one case."""
    if not runs or any(r["status"] == "crash" for r in runs):
        return test["label"], "—", "לא רץ", False
    passed = sum(r["status"] == "pass" for r in runs)
    shown = next((r for r in runs if r["status"] == "fail"), runs[-1])  # a failing answer tells more
    count = f" {passed}/{len(runs)}" if len(runs) > 1 else ""
    ok = passed == len(runs)
    cell = f"✅{count}" if ok else f"❌{count} · צפוי: {test['expected_he']}"
    return test["label"], said(agent, test, shown["out"]), cell, ok


def explain(agent, test, runs):
    """For a case with ❌: because of whom it failed, what it should have done, and what it did (each different answer)."""
    did = {}
    for r in runs:
        if r["status"] == "fail":
            text = said(agent, test, r["out"])
            did[text] = did.get(text, 0) + 1
    what = "; ".join(f"{text} ({n} מתוך {len(runs)} הרצות)" for text, n in did.items())
    return (f"<tr><td colspan=\"3\" class=\"why\"><b>נכשל בגלל {AGENT_HE[agent]}.</b> המצב: {html.escape(test['label'])}. "
            f"היה צריך: {html.escape(test['expected_he'])}. במקום זה: {html.escape(what)}.</td></tr>")


def write(results, path):
    sections = []
    for agent in AGENTS:
        rows, body = [], ""
        for cid, test in all_cases(agent):
            runs = results.get((agent, cid), [])
            a, b, c, ok = row(agent, test, runs)
            rows.append((a, b, c, ok))
            body += (f"<tr><td>{html.escape(a)}</td><td>{html.escape(b)}</td>"
                     f"<td class=\"{'ok' if ok else 'bad'}\">{html.escape(c)}</td></tr>")
            if c.startswith("❌"):
                body += explain(agent, test, runs)
        good = sum(r[3] for r in rows)
        sections.append(f"<h2>{AGENT_HE[agent]}: {good} מתוך {len(rows)} תואמים</h2>"
                        f"<table><tr><th>מה בדקנו</th><th>מה הסוכן החזיר</th><th>תואם?</th></tr>{body}</table>")
    path.write_text(f"""<!DOCTYPE html>
<html lang="he" dir="rtl"><head><meta charset="utf-8"><title>בדיקת הסוכנים</title>
<style>
body {{ font-family: system-ui, Arial, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem; color: #222; }}
h1 {{ font-size: 1.6rem; }} h2 {{ font-size: 1.2rem; margin-top: 2rem; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #ddd; padding: .5rem .7rem; text-align: right; vertical-align: top; }}
th {{ background: #f4f4f4; }} td.ok {{ color: #186a3b; }} td.bad {{ color: #a12622; }} td.why {{ background: #fafafa; }}
</style></head><body>
<h1>בדיקת הסוכנים, כל סוכן לבד</h1>
{''.join(sections)}
</body></html>
""", encoding="utf-8")
