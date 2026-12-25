# A picture of one run, for the user only: every agent appears once, with numbered arrows to and from the travel
# agent for every message, and under it a table of all the steps (click a row to see what was sent and returned).
# Reads saved files and writes flow.html; never changes a run or an output.
#   python view_trace.py <trace_sX.json> [--plan <trip_plan_sX.json>]
#   -> run_viewer/runs/<date-time>_<sid>_from_trace/flow.html   (a trace has only one-line summaries)
# run_and_view.py uses build_html() with the full steps of a live run.
import argparse, datetime, html, json, pathlib, shutil

HERE = pathlib.Path(__file__).resolve().parent
RUNS = HERE / "runs"

HE = {"travel_agent": "סוכן הנסיעות", "rules": "חוקים", "budget": "תקציב", "transport": "תחבורה",
      "trip_planner": "תוכנית טיול"}
NODE = {"travel_agent": "TA", "rules": "R", "budget": "B", "transport": "T", "trip_planner": "P"}
CHECKERS = ("rules", "budget")
RLM = "\u200f"

GRAPH_HEAD = f"""flowchart LR
    T["{RLM}תחבורה<br/>{RLM}מציע כרטיסים"]:::propose
    P["{RLM}תוכנית טיול<br/>{RLM}מציע מלון וימים"]:::propose
    TA{{{{"{RLM}סוכן הנסיעות<br/>{RLM}המנהל"}}}}:::manager
    R["{RLM}חוקים<br/>{RLM}בודק, רשאי לפסול"]:::check
    B["{RLM}תקציב<br/>{RLM}בודק, רשאי לפסול"]:::check"""

CLASSES = """
    classDef manager fill:#252C52,color:#ffffff,stroke:#252C52
    classDef propose fill:#D6E4FF,color:#111111,stroke:#4A6FB5
    classDef check fill:#FFE3C2,color:#111111,stroke:#C77A1E
    classDef good fill:#CDEFD8,color:#111111,stroke:#1A7F4B
    classDef human fill:#E6DAF5,color:#111111,stroke:#6B3FA0
    classDef bad fill:#FFD6D6,color:#111111,stroke:#B3261E"""


def clean(text, n=60):
    """Text that is safe inside a Mermaid label."""
    t = " ".join(str(text or "").split())
    for a, b in ((";", ","), ("#", ""), ("%", ""), ('"', "״"), ("[", "("), ("]", ")"), ("{", "("), ("}", ")"),
                 ("<", "‹"), (">", "›"), ("|", "/")):
        t = t.replace(a, b)
    return t if len(t) <= n else t[: n - 1] + "…"


# ---------- one row per step: (n, from, to, round, short text, kind, sent, returned) ----------

def answer_line(agent, out):
    if not isinstance(out, dict):
        return "?", None
    if "allowed" in out:
        rej = ", ".join(f'{r.get("destination")} ({r.get("reason")})' for r in out.get("rejected", []))
        return f'מותרים: {", ".join(out.get("allowed") or [])}' + (f". נפסלו: {rej}" if rej else ""), "approve"
    if "verdict" in out:
        if out["verdict"] == "approve":
            return "✓ אישר" + (f' (סה"כ {out.get("total")} ₪)' if agent == "budget" else ""), "approve"
        why = out.get("reason") or ", ".join(v.get("detail", "") for v in out.get("violations", []))
        return f"✗ וטו: {why}", "veto"
    if agent == "transport":
        return "הציע: " + ", ".join(t.get("transport_id", "?") for t in out.get("transport", [])), "propose"
    hotels = ", ".join(lo.get("hotel_id", "?") for lo in out.get("lodging", []))
    return f'הציע: מלון {hotels}, {sum(len(d.get("items", [])) for d in out.get("days", []))} פעילויות', "propose"


def rows_from_steps(steps):
    rows, last_to = [], None
    for s in steps:
        n, agent, out = s["n"], s["agent"], s.get("output") or {}
        if s.get("error"):
            rows.append((n, agent, "travel_agent", "", "שגיאה: " + s["error"], "error", s.get("input"), s.get("output")))
        elif agent == "travel_agent":
            act = out.get("action")
            if act == "send":
                last_to = out.get("to")
                what = ("מחזיר לתיקון" if out.get("veto") else "שולח") + (
                    f' {out["destination"]}' if out.get("destination") else "") + f': {out.get("reason", "")}'
                rows.append((n, "travel_agent", last_to, out.get("round"), what, "send", s.get("input"), out))
            else:
                plan = out.get("trip_plan") or {}
                what = (f'התוכנית מאושרת: {plan.get("destination", "")}' if act == "approve"
                        else f'פנייה לנועה: {plan.get("question_for_human", "")}')
                rows.append((n, "travel_agent", act, None, what, act, s.get("input"), out))
        else:
            what, kind = answer_line(agent, out)
            rows.append((n, agent, "travel_agent", None, what, kind, s.get("input"), out))
    return rows


def rows_from_trace(trace):
    rows = []
    for i, e in enumerate(trace):
        agent, act = e.get("agent"), e.get("action")
        if agent == "travel_agent" and act in ("propose", "revise"):
            to = next((x.get("agent") for x in trace[i + 1:] if x.get("agent") != "travel_agent"), None)
            rows.append((e.get("step"), agent, to, e.get("round"), f'{act}: {e.get("summary")}', "send", None, None))
        elif agent == "travel_agent":
            rows.append((e.get("step"), agent, act, e.get("round"), e.get("summary"), act, None, None))
        else:
            mark = {"approve": "✓ ", "veto": "✗ "}.get(act, "")
            rows.append((e.get("step"), agent, "travel_agent", e.get("round"), mark + f'{act}: {e.get("summary")}',
                         act, None, None))
    return rows


def short(n, rnd, kind, what):
    """The short line of a step on an arrow; the full text is in the table under the diagram."""
    if kind == "send":
        return f"({n}) " + ("תיקון, " if what.startswith(("מחזיר", "revise")) else "") + f"סבב {rnd}"
    if kind == "approve":
        return f"({n}) ✓ אישר"
    if kind == "veto":
        return f"({n}) ✗ וטו"
    if kind == "error":
        return f"({n}) שגיאה"
    return f"({n}) הצעה"


# ---------- the diagram: each agent once, an arrow out and an arrow back with every step on it ----------

def diagram(rows):
    """One double arrow between the travel agent and each agent; each line on it is one message and its answer."""
    pairs, pending, extra = {}, {}, []
    for n, frm, to, rnd, what, kind, _, _ in rows:
        if to in ("approve", "escalate"):
            end = "OK" if to == "approve" else "NOA"
            extra.append(f'    {end}(["{RLM}({n}) {clean(what, 80)}"]):::{"good" if to == "approve" else "human"}')
            extra.append(f"    TA ==> {end}")
        elif frm == "travel_agent" and to in NODE:
            pending[to] = short(n, rnd, kind, what)
            pairs.setdefault(to, [])
        elif frm in NODE:
            ans = short(n, rnd, kind, what)
            pairs.setdefault(frm, []).append(f"{pending.pop(frm, '')} ⇄ {ans}".strip(" ⇄"))
    for agent, sent in pending.items():  # a message with no answer (the run stopped)
        pairs[agent].append(f"{sent} ⇄ (אין תשובה)")
    lines = [GRAPH_HEAD]
    for agent, items in pairs.items():  # in the order each agent was first used
        lines.append(f'    TA <-->|"{"<br/>".join(RLM + x for x in items)}"| {NODE[agent]}')
    return "\n".join(lines + extra) + CLASSES


# ---------- the page ----------

def js(obj):
    return html.escape(json.dumps(obj, ensure_ascii=False, indent=2))


def build_html(sid, trace, plan=None, steps=None, error=None, scenario=None):
    rows = rows_from_steps(steps) if steps else rows_from_trace(trace or [])
    if plan:
        b = (plan.get("budget") or {}).get("total")
        result = f'{plan.get("status")} | {plan.get("destination", "")}' + (f' | סה"כ {b} ₪' if b is not None else "")
    else:
        result = "אין תוכנית (הריצה נעצרה)"
    parts = [f"<h1>ריצה של {html.escape(sid)}</h1>", f"<p><b>תוצאה:</b> {html.escape(result)}</p>"]
    if error:
        parts.append(f'<p class="err"><b>שגיאה:</b> {html.escape(error)}</p>')
    if plan and plan.get("status") == "infeasible":
        parts.append(f'<p><b>השאלה לנועה:</b> {html.escape(str(plan.get("question_for_human", "")))}</p>')
    if not steps:
        parts.append('<p class="note">הריצה הזו נעשתה עם <code>run_team.py</code>, ששומר רק את ה-trace: שורה קצרה לכל צעד. '
                     'לכן אין כאן את מה שנשלח לכל סוכן ומה שחזר ממנו. כדי לקבל ריצה מלאה: '
                     '<code>python run_viewer/run_and_view.py ' + html.escape(sid) + '</code></p>')
    parts.append('<h2>תרשים הריצה</h2><p>כל סוכן מופיע פעם אחת. על כל חץ כתובים מספרי הצעדים שעברו בו, לפי הסדר (הפירוט המלא בטבלה למטה): '
                 'כל שורה על חץ היא הודעה של סוכן הנסיעות ⇄ התשובה שקיבל. ✓ אישור, ✗ וטו.</p>')
    parts.append(f'<div class="diagram" dir="ltr"><pre class="mermaid">{html.escape(diagram(rows))}</pre></div>')
    parts.append("<h2>כל הצעדים</h2>" + ("<p>לחצו על שורה כדי לראות מה נשלח ומה חזר.</p>" if steps else ""))
    parts.append('<table><tr><th>#</th><th>מ</th><th>אל</th><th>סבב</th><th>מה קרה</th></tr>')
    for n, frm, to, rnd, what, kind, sent, got in rows:
        cells = (f'<td>{n}</td><td>{HE.get(frm, frm)}</td><td>{html.escape(str(HE.get(to, to) or ""))}</td>'
                 f'<td>{rnd or ""}</td>')
        if steps:
            body = (f'<div class="io"><div><b>קיבל</b><pre dir="ltr">{js(sent)}</pre></div>'
                    f'<div><b>החזיר</b><pre dir="ltr">{js(got)}</pre></div></div>')
            cells += f'<td><details><summary>{html.escape(what)}</summary>{body}</details></td>'
        else:
            cells += f"<td>{html.escape(what)}</td>"
        parts.append(f'<tr class="{kind}">{cells}</tr>')
    parts.append("</table>")
    for name, obj in (("trace", trace), ("trip_plan", plan), ("התרחיש", scenario)):
        if obj:
            parts.append(f'<details class="box"><summary>{name}</summary><pre dir="ltr">{js(obj)}</pre></details>')
    return f"""<!DOCTYPE html>
<html lang="he" dir="rtl"><head><meta charset="utf-8"><title>ריצה {html.escape(sid)}</title>
<style>
body {{ font-family: Arial, sans-serif; margin: 24px; }}
.diagram {{ overflow-x: auto; border: 1px solid #ddd; padding: 8px; text-align: center; }}
.note {{ background: #FFF4D6; border: 1px solid #E0B84C; padding: 8px 12px; border-radius: 6px; }}
table {{ border-collapse: collapse; width: 100%; }}
td, th {{ border-bottom: 1px solid #e5e5e5; padding: 6px 8px; text-align: right; vertical-align: top; }}
tr.veto td, tr.error td {{ background: #FFE8E8; }}
tr.approve td {{ background: #EEF9F1; }}
tr.send td {{ background: #F1F3FA; }}
tr.escalate td {{ background: #F3EDFA; }}
summary {{ cursor: pointer; }}
.io {{ display: flex; gap: 12px; }} .io > div {{ flex: 1; min-width: 0; }}
pre[dir=ltr] {{ background: #f6f6f6; padding: 8px; overflow: auto; max-height: 480px; font-size: 12px; text-align: left; }}
details.box {{ border: 1px solid #ddd; border-radius: 6px; margin: 8px 0; padding: 6px 10px; }}
.err {{ color: #b00020; }}
</style>
<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
<script>mermaid.initialize({{ startOnLoad: true, flowchart: {{ htmlLabels: true, useMaxWidth: false, nodeSpacing: 70, rankSpacing: 180 }} }});</script>
</head><body>
{chr(10).join(parts)}
</body></html>"""


def new_run_dir(sid, suffix=""):
    d = RUNS / f'{datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")}_{sid}{suffix}'
    d.mkdir(parents=True, exist_ok=False)
    return d


def main():
    ap = argparse.ArgumentParser(description="Draw a diagram from a saved trace.")
    ap.add_argument("trace")
    ap.add_argument("--plan")
    args = ap.parse_args()
    tpath = pathlib.Path(args.trace)
    sid = tpath.stem.replace("trace_", "")
    ppath = pathlib.Path(args.plan) if args.plan else tpath.with_name(f"trip_plan_{sid}.json")
    trace = json.loads(tpath.read_text(encoding="utf-8"))
    plan = json.loads(ppath.read_text(encoding="utf-8")) if ppath.exists() else None
    d = new_run_dir(sid, "_from_trace")
    shutil.copy(tpath, d / tpath.name)
    if plan:
        shutil.copy(ppath, d / ppath.name)
    (d / "flow.html").write_text(build_html(sid, trace, plan), encoding="utf-8")
    print(f"saved {d / 'flow.html'}")


if __name__ == "__main__":
    main()
