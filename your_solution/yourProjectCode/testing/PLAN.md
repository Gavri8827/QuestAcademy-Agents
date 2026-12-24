# Stage 3 – testing each agent alone

Each agent is tested **alone**, on a handwritten input. Only that agent runs, and plain Python (`checks.py`) compares its answer to the data files: no LLM grading. Running the agents together is stage 4.
The main base is **s0**, the project's own valid example (`instructions_and_data/output-format/`). The tests load it from there and never copy it.
s2–s4 are used only for what s0 can't show. Each veto case breaks exactly one thing.

## Cases (33): the 5 `stage3-agents/<agent>/test_input.json` + `cases/<agent>__<name>.json`
- **rules (8):** s3 open (stage 3), s0 open, s4 open, s0 plan approve, timing (A-ETH-06 at 13:00), overlap (Itai), Shabbat return, missing ETA for Yael
- **budget (4):** s0 approve (17,475; Ran 3,245), Ran cap 3,000 → `{"ran":245}`, group 17,000 → `{"group":475}`, London (stage 3) → `{"ran":125}`
- **transport (5):** s2 ETH (stage 3), s0 ETH, s3 LON; after veto: Ran 160 over (Ran cap 400 → Ran's tickets ≤ 400), Shabbat return (returns on 03-15)
- **trip-planner (6):** s0 B1+R2, s2 (stage 3: Friday hours, Saturday closures); after veto: Ran 245 over (2,845 → ≤ 2,600), timing (nothing before 13:30), overlap; other tickets: F2+B2 (from 18:55, until 08:00)
- **travel-agent (10):** start, choose ETH, proposal → rules, rules approved → budget, veto round 1 → transport round 2, transport approved → planner, plan veto → planner round 2, ETH failed round 3 → LON round 1, plan approved unchanged, s4 alternatives (stage 3)

A revision case fails if the new proposal is identical to the previous one.
Overrides (a budget, a cap) are in the case file (`scenario_override`). The original files are never edited.

## Files
| File | What it is |
|---|---|
| `checks.py` | The judge: one check per agent, returns a list of mistakes (`[]` = correct) |
| `cases.py` | Loads cases, s0, overrides and `$s0_plan` references; runs one agent |
| `test_checks.py` | Tests the judge: s0 passes everything, a broken output fails each check, every case matches the data |
| `test_<agent>.py` | Offline: the saved `test_output.json`. Live (`--live`): every case |
| `report.py`, `conftest.py` | After `--live`, writes `report.html` (Hebrew, one table per agent) |

## Run (from this folder)
```
..\..\..\venv\Scripts\python.exe -m pytest                       # offline, free
..\..\..\venv\Scripts\python.exe -m pytest --live --count=3      # all agents live, 3 times each, + report.html
```
