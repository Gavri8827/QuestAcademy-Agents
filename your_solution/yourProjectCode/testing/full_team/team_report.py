# Builds reports/team_report.html (Hebrew) from the saved runs: the last 3 runs of each case with the current code.
#   python full_team/team_report.py        (also runs by itself after a live team run)
import html, os, pathlib, re, urllib.parse

from team import (CASES, CONNECTION, DRAFTS, EXPECTED, HERE, _read, case_scenario, noa_fingerprint, recent_runs)
from travel_data import ACTIVITIES, HOTELS, destination  # after team, which says where the code is
from checks import expected_budget, travelers
from test_ask_noa import NOA_CASES

AGENT_HE = {"rules": "סוכן החוקים", "budget": "סוכן התקציב", "transport": "סוכן התחבורה",
            "trip_planner": "מתכנן הטיול", "travel_agent": "סוכן הנסיעות", CONNECTION: "החיבור בין הסוכנים"}
RELAX_HE = {"budget": "התקציב", "passport": "כלל הדרכון", "abroad_only": 'הדרישה לחו"ל', "everyone_travels": "שכולם נוסעים"}
STATUS_HE = {"feasible": "אפשרי", "infeasible": "לא אפשרי, פונים לנועה"}
# checks.py writes in English: a short Hebrew line for each kind of mistake (the full text is in the tooltip)
SHORT_HE = [
    (r"^verdict: expected veto", "אישר במקום לפסול"), (r"^verdict: expected approve", "פסל בלי סיבה"),
    (r"saves only", "לא חסך מספיק אחרי הווטו"), (r"identical to the previous", "החזיר את אותה הצעה אחרי וטו"),
    (r"no lodging", "תוכנית בלי מלון"), (r"^no transport", "תשובה בלי תחבורה"), (r"rooms, must be 1", "מטייל בלי חדר או בשני חדרים"),
    (r"steps", "יותר מדי מדרגות למטייל"), (r"closed on", "פעילות ביום סגור"), (r"outside the hours", "פעילות מחוץ לשעות"),
    (r"overlap", "שתי פעילויות באותו זמן"), (r"can be there from|must leave by", "פעילות לפני ההגעה או אחרי היציאה"),
    (r"vegetarian", "אוכל לא מתאים לצמחוני"), (r"not in \w+\.json", "מזהה שלא קיים בנתונים"), (r"goes to|: in [A-Z]{3}", "שייך ליעד אחר"),
    (r"outbound and", "כרטיס חסר או כפול"), (r"date|does not run|Shabbat", "תאריך או יום לא נכון"),
    (r"price", "מחיר לא נכון"), (r"^(total|per_traveler|budget|overage)", "סכום לא נכון"),
    (r"without a reason", "לא כתב סיבה"), (r"violation|vetoed with", "הפרות לא נכונות"), (r"^(allowed|rejected|documents)", "רשימת היעדים או המסמכים לא נכונה"),
    (r"^(action|to|stage|round|destinations?|chose|relaxes)", "בחר צעד לא נכון"), (r"veto was not passed", "לא העביר את הווטו"),
    (r"proposal it passed|approved trip_plan", "שינה את ההצעה בדרך"), (r"alternatives", "פחות מ-2 חלופות"),
]
MAX_WORDS = 14


def esc(x):
    return html.escape(str(x))


def short(what):
    if not re.search("[א-ת]", what):
        what = next((he for pattern, he in SHORT_HE if re.search(pattern, what)), what)
    words = what.split()
    return " ".join(words[:MAX_WORDS]) + (" …" if len(words) > MAX_WORDS else "")


def place(code):
    try:
        return destination(code)["name"]
    except KeyError:
        return str(code)


def step_he(o, did=False):
    """A step of the travel agent in words: what it should do, or (did) what it did."""
    if o.get("action") == "approve":
        return "אישר את התוכנית וסיים" if did else "לאשר את התוכנית ולסיים"
    if o.get("action") == "escalate":
        return "פנה לנועה עם חלופות" if did else "לפנות לנועה עם חלופות"
    if o.get("action") != "send":
        return "בחר צעד לא מוכר"
    text = ("שלח" if did else "לשלוח") + " ל" + AGENT_HE.get(o.get("to"), "סוכן לא מוכר")
    if o.get("destinations"):
        return text + " את רשימת היעדים"
    if o.get("destination"):
        text += f" ({place(o['destination'])})"
    if o.get("stage") == "alternative" and o.get("to") == "transport":
        text += " לבניית חלופה"
    return text + (f", סבב {o['round']}" if o.get("round") else "")


def situation(step):
    """What the agent got just before its mistake."""
    agent, got = step["agent"], step["input"]
    who = AGENT_HE[agent]

    def subject(proposal):
        return "התוכנית המלאה" if (proposal or {}).get("lodging") else "התחבורה"

    if agent == "travel_agent":
        state = got["state"]
        msg = state.get("message") or {}
        if not msg:
            return "התחלה, עוד לא נבדק כלום"
        sender = AGENT_HE[msg["from"]]
        if msg.get("verdict"):
            return f"{sender} {'אישר' if msg['verdict'] == 'approve' else 'פסל'} את {subject(state.get('proposal'))}"
        said = {"transport": "הציע כרטיסים", "trip_planner": "הציע מלון וימים"}
        return f"{sender} {said.get(msg['from'], 'ענה אילו יעדים מותרים')}"
    if step["call"] == "open":
        return f"{who} קיבל את רשימת היעדים"
    if agent in ("rules", "budget"):
        return f"{who} קיבל לבדיקה את {subject(got.get('proposal'))}"
    if got.get("veto"):
        return f"{who} התבקש לתקן את ההצעה אחרי וטו"
    return f"{who} התבקש להציע {'כרטיסים' if agent == 'transport' else 'מלון וימים'}"


def explain(problem, run_passed):
    """Why it went wrong and because of whom, in a line or two, built from the saved step."""
    who = AGENT_HE.get(problem["agent"], problem["agent"])
    title = f"נכשל בגלל {who}" if problem["kind"] == "failure" else f"טעות של {who}"
    mistakes = "; ".join(dict.fromkeys(short(w) for w in problem["what"]))
    if problem["agent"] == CONNECTION:
        return f"<b>{esc(title)}.</b> כל צעד בנפרד היה תקין, אבל התוצאה הסופית שגויה: {esc(mistakes)}."
    step, right = problem["data"], problem["should"]
    where = [f"צעד {problem['step']}"]
    if step.get("destination"):
        where.append(place(step["destination"]))
    if step.get("round"):
        where.append(f"סבב {step['round']}")
    try:
        out = step["output"]
        text = situation(step) + ". "
        keys = ("action", "to", "destination", "stage", "round")
        if right and isinstance(out, dict) and not any(all(out.get(k) == o[k] for k in keys if k in o) for o in right):
            sender = (step["input"]["state"].get("message") or {}).get("from")
            again = (out.get("to"), sender) in (("rules", "rules"), ("rules", "budget"), ("budget", "budget"))
            text += (f"היה צריך: {' או '.join(step_he(o) for o in right)}. "
                     f"במקום זה: {step_he(out, did=True)}{' (שוב)' if again else ''}.")
        else:
            text += f"מה השתבש: {mistakes}."
    except Exception:  # an answer too broken to describe
        text = f"מה השתבש: {mistakes}."
    end = " הריצה עברה בכל זאת." if run_passed else ""
    return f"<b>{esc(title)} ({esc(', '.join(where))}).</b> {esc(text)}{end}"


def case_title(case):
    return case_scenario(case)["title"] + (' + חו"ל בלבד (בדיקה בלבד)' if CASES[case][1] else "")


def decision(status, dests=()):
    return STATUS_HE.get(status, str(status)) + (": " + " או ".join(place(d) for d in dests) if dests else "")


def came_out(run):
    plan = run["plan"]
    if not plan:
        return "נעצר בלי תוכנית"
    feasible = plan.get("status") == "feasible"
    return decision(plan.get("status"), [plan.get("destination")] if feasible else ())


def bullets(items):
    return "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


def trip_summary(scenario, plan):
    """One full plan (the final one, or an alternative), in a few lines."""
    people = travelers(scenario)
    costs, over = expected_budget(scenario, plan["destination"], plan)
    hotels = {lo["hotel_id"]: HOTELS[lo["hotel_id"]] for lo in plan["lodging"]}
    noa_hotel = next((HOTELS[lo["hotel_id"]] for lo in plan["lodging"] for r in lo["rooms"] if "noa" in r["traveler_ids"]), None)
    got = {"noa": [], "itai": []}
    for day in plan["days"]:
        for it in day["items"]:
            a = ACTIVITIES[it["activity_id"]]
            for who, category in (("noa", "nature"), ("itai", "nightlife")):
                if who in it["traveler_ids"] and a["category"] == category:
                    got[who].append(a["name"])
    names = lambda who: esc(", ".join(dict.fromkeys(got[who])) or "אין")
    days = "; ".join(f"{int(d['date'][8:])}.{int(d['date'][5:7])}: {len(d['items'])}" for d in plan["days"])
    lines = [f"<b>יעד:</b> {esc(place(plan['destination']))}",
             f"<b>מלון:</b> {esc(', '.join(h['name'] for h in hotels.values()))}",
             f"<b>עלות כוללת:</b> {costs['total']:,} מתוך {scenario['group_budget_ils']:,}",
             f"<b>רן:</b> {costs['per_traveler']['ran']:,} מתוך {people['ran']['personal_budget_ils']:,}"]
    if over:
        lines.append("<b>חריגה:</b> " + ", ".join(
            f"{'הקבוצה' if k == 'group' else esc(people[k]['name'])} {v:,}" for k, v in over.items()))
    if plan.get("relaxes"):
        lines.append("<b>מוותרים על:</b> " + esc(", ".join(RELAX_HE.get(r, r) for r in plan["relaxes"])))
    lines += [f"<b>פעילויות בכל יום:</b> {esc(days)}",
              f"<b>נועה קיבלה:</b> מלון {'שקט' if noa_hotel and noa_hotel['quiet'] else 'לא שקט'}. טבע: {names('noa')}",
              f"<b>איתי קיבל:</b> חיי לילה: {names('itai')}"]
    trade = [f"{esc(people.get(t.get('traveler_id'), {}).get('name', ''))}: {esc(t.get('issue', ''))} ← "
             f"{esc(t.get('decision', ''))} ({esc(t.get('reason', ''))})" for t in plan.get("tradeoffs") or []]
    return bullets(lines + ["<b>פשרות:</b> " + (bullets(trade) if trade else "אין")])


def flow_link(run):
    """A link to the picture of the run, if it was drawn."""
    page = pathlib.Path(run["folder"]) / "flow.html"
    if not page.exists():
        return ""
    href = urllib.parse.quote(pathlib.Path(os.path.relpath(page, HERE / "reports")).as_posix())
    return f' <a href="{href}">תרשים הריצה</a>'


def run_summary(run):
    head = f"<h3>{'✅' if run['passed'] else '❌'} ריצה {esc(run['n'])} <small>({esc(run['folder'].parents[1].name)}/{esc(run['folder'].name)})</small>{flow_link(run)}</h3>"
    if run["result"]:
        head += "<p class='bad'>" + "<br>".join(esc(x) for x in run["result"]) + "</p>"
    plan = run["plan"]
    if not plan:
        return head
    try:
        if plan.get("status") == "feasible":
            return head + trip_summary(run["scenario"], plan)
        alts = "".join(f"<h4>חלופה {n}</h4>{trip_summary(run['scenario'], a)}"
                       for n, a in enumerate(plan.get("alternatives") or [], 1))
        return head + f"<p><b>השאלה לנועה:</b> {esc(plan.get('question_for_human'))}</p>{alts}"
    except Exception as e:  # a broken plan is still shown as a failed run
        return head + f"<p>אי אפשר לסכם, התוכנית לא תקינה: {esc(repr(e))}</p>"


def noa_results(case):
    """The results of one of Noa's answers, from the last session that ran it with the current ask_noa.py."""
    now, found = noa_fingerprint(), {}
    for f in DRAFTS.glob(f"*/noa_answers/{case}_*.json"):
        r = _read(f)
        if r and r["fingerprint"] == now:
            found.setdefault(f.parents[1].name, []).append(r)
    return found[max(found)] if found else []


def noa_table():
    rows = ""
    for case, (answer, relaxes) in NOA_CASES.items():
        last = noa_results(case)
        shown = next((r for r in last if not r["passed"]), last[-1] if last else None)  # a failure tells more
        got = "לא רץ" if not shown else place(shown["destination"]) if shown["destination"] else f"בלי בחירה: {shown['reply']}"
        want = "החלופה שמוותרת רק על " + ", ".join(RELAX_HE[r] for r in relaxes)
        rows += (f"<tr><td>{esc(answer)}</td><td>{esc(want)}</td><td>{esc(got)}</td>"
                 f"<td>{'—' if not last else '✅' if all(r['passed'] for r in last) else '❌'}</td></tr>")
    return ("<h2>התשובה של נועה</h2><table><tr><th>מה נועה ענתה</th><th>מה היה צריך לחזור</th><th>מה חזר</th>"
            f"<th></th></tr>{rows}</table>")


def build(runs):
    """runs: {case: its judged runs}."""
    table1, table2, details = "", "", ""
    for case, last in runs.items():
        # numbered 1, 2, 3 in the report: the folder's own number starts again in every session
        last = [{**r, "n": n} for n, r in enumerate(last, 1)]
        title, want = esc(case_title(case)), EXPECTED[case]
        good = sum(r["passed"] for r in last)
        ok = bool(last) and good == len(last)
        got = "; ".join(dict.fromkeys(came_out(r) for r in last)) or "לא רץ"
        table1 += (f"<tr><td>{title}</td><td>{esc(decision(want['status'], want.get('destinations', ())))}</td>"
                   f"<td>{esc(got)}</td><td>{f'{good}/{len(last)}' if last else 'לא רץ'}</td>"
                   f"<td>{('✅' if ok else '❌') if last else '—'}</td></tr>")
        for r in last:
            for p in r["problems"]:
                what = short(p["what"][0]) + (f" (ועוד {len(p['what']) - 1})" if len(p["what"]) > 1 else "")
                table2 += (f"<tr><td>{title}</td><td>{esc(r['n'])}</td><td>{esc(p['step'] or '—')}</td>"
                           f"<td>{esc(AGENT_HE.get(p['agent'], p['agent']))}</td>"
                           f"<td title=\"{esc(chr(10).join(p['what']))}\">{esc(what)}</td>"
                           f"<td>{'❌ הכשיל את הריצה' if p['kind'] == 'failure' else '⚠️ אזהרה'}</td></tr>"
                           f"<tr><td colspan='6' class='why'>{explain(p, r['passed'])}</td></tr>")
        if last:
            details += f"<h2>{title}</h2>" + "".join(run_summary(r) for r in last)
    table2 = table2 or "<tr><td colspan='6'>אין</td></tr>"
    return f"""<!DOCTYPE html>
<html lang="he" dir="rtl"><head><meta charset="utf-8"><title>בדיקת הצוות המלא</title>
<style>
body {{ font-family: system-ui, Arial, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem; color: #222; }}
h1 {{ font-size: 1.6rem; }} h2 {{ font-size: 1.2rem; margin-top: 2rem; }} h3 {{ font-size: 1rem; }} h4 {{ margin: .5rem 0; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #ddd; padding: .5rem .7rem; text-align: right; vertical-align: top; }}
th {{ background: #f4f4f4; }} .bad {{ color: #a12622; }} .why {{ background: #fafafa; }} small {{ color: #666; font-weight: normal; }}
</style></head><body>
<h1>בדיקת הצוות המלא</h1>
<p>עד 3 הריצות האחרונות של כל תרחיש, עם הקוד הנוכחי.</p>
<table><tr><th>תרחיש</th><th>מה היה צריך לצאת</th><th>מה יצא</th><th>עברו</th><th></th></tr>{table1}</table>
<h2>כשלים ואזהרות</h2>
<p>אזהרה: צעד שגוי בריצה שעברה, או טעות נוספת בריצה שנכשלה.</p>
<table><tr><th>תרחיש</th><th>ריצה</th><th>צעד</th><th>הסוכן שגרם לזה</th><th>מה השתבש</th><th>סוג</th></tr>{table2}</table>
{noa_table()}
{details}
</body></html>
"""


def write(path=HERE / "reports" / "team_report.html"):
    path.parent.mkdir(exist_ok=True)
    path.write_text(build({case: recent_runs(case) for case in CASES}), encoding="utf-8")
    print(f"\nreport: {path}")


if __name__ == "__main__":
    write()
