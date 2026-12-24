Look at the updated files in your_solution/yourProjectCode (the agents, the code that connects them, and testing/). Then write a plan for tests of the whole team on the full scenarios s1-s4. Show me the plan first, in 25 lines or less, and wait for my OK before writing code.

If the code that connects the agents doesn't exist or can't run a full scenario from one command, tell me first. Don't change the agents' prompts or the team's code in this task.

1. DON'T REPEAT validate.py
Read instructions_and_data/selfValidationTool/validate.py first. In the plan, list what it already checks (money, ids, dates, hours, steps, beds, documents, trace format, the 3-round limit, the structure of an infeasible answer). Run it as it is on the results, and write no test for anything on that list. Don't edit it.

2. TRACK EVERY STEP
- For each run, save steps.json: step number, agent, round, destination, the full input it got, the full output it returned, time, and any error. Do this by wrapping the agent calls from the tests, not by editing the agents.
- After the run, check each step alone with the existing functions in checks.py: rules, budget, transport and trip-planner outputs. For the travel agent, check that the next step it chose fits the state it got.
- The first step that fails is the suspect. Report: scenario, run, step number, agent, what was wrong.
- If an agent got a bad input, blame the agent that produced it, not the one that received it.
- If every step passes but the final result is wrong, report "connection between agents".

3. OFFLINE TESTS (free, no model, part of normal pytest)
Use fake agent answers to test the connection:
- all approve: one plan comes out, identical to what was approved
- one budget veto, then approve: goes back to the agent that proposed, round 2, then approved
- one rules veto, then approve: same
- budget always vetoes: 3 rounds, next destination, and in the end infeasible, with no endless loop
- final approval only after both rules and budget approved the last version
- an agent returns a broken answer or crashes: the run stops with a clear error that names the agent
Also test the tracking itself: plant one mistake in each agent's fake answer, and check that the report blames the right agent.

4. LIVE TESTS (only with --live, costs tokens)
Run the full scenario with the real model. Support choosing a scenario, and --count=3 to repeat it. Every run starts from zero.
Expected decision:
- s1: feasible, ETH or LON
- s2: feasible, ETH only
- s3: feasible, ETH or LON
- s4: infeasible
A run passes only if validate.py passes, the decision is right, and no step failed. Plans may differ between runs. If a run crashes, record it as failed and continue.
Keep the expected decisions in the tests only, never in a prompt or in the team's code.

5. FILES
Save each run separately in testing/drafts/<timestamp>/<scenario>/run_<n>/: trip_plan_<scenario>.json, trace_<scenario>.json, steps.json. Never overwrite old runs, and never write to your_solution/outputs/. A missing file for a scenario that didn't run is not a failure.
Add a separate publish command that copies one run of each scenario to outputs/, only if all 4 scenarios passed at least 3 out of 3 runs with the current code. Otherwise refuse and say why.

6. REPORT
Create testing/team_report.html in Hebrew, right-to-left, short and simple, built in code from the saved files, not by a model:
- Table 1, one row per scenario: תרחיש | מה היה צריך לצאת | מה יצא | עברו (for example "2/3") | ✅ or ❌. ✅ only if all runs passed. Not run = "לא רץ".
- Table 2, failures only: תרחיש | ריצה | צעד | הסוכן שגרם לזה | מה השתבש, in a few words.
- For each run, a short summary so I can judge if the trip makes sense: destination, hotel, total cost, Ran's cost, activities per day, what Noa and Itai got from their wishes, tradeoffs. For s4: the question for Noa and the alternatives.

WHEN DONE
Run only the offline tests, and give me the exact commands to: run s1 once live, run all scenarios 3 times live, and publish. Don't run --live; I'll do that myself. If something here doesn't match the data files or our design, tell me instead of changing it silently.