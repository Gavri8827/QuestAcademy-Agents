# Stage 4 – run_team: the travel agent's messenger

## Context
The travel agent (a model) decides the whole flow but can only return text. Add one short loop,
`your_solution/yourProjectCode/run_team.py`, that carries its messages automatically. No tests, no changes to
existing files (except the prompt and flow edits in A and B below, approved separately).

The loop must NOT: choose or rank destinations; decide which agent runs next or keep a fixed order of agents;
approve, veto or decide that a round failed; decide when to ask Noa or build alternatives; change, complete or fix
what an agent wrote. If the travel agent decides wrong, the fix is in its prompt, not in the loop.

## The loop (per scenario)
1. Ask the travel agent: `travel_agent.decide(scenario, state)`.
2. `send`: run the agent named in `to`, with the message the travel agent wrote, as is. Agents are called through
   their modules (`rules.open`, ...), so tests can wrap the calls:
   - rules: `rules.open(scenario, dec["destinations"])` if the message has destinations, else
     `rules.check(scenario, dec["destination"], dec["proposal"])`
   - budget: `budget.check(scenario, dec["destination"], dec["proposal"])`
   - transport: `transport.propose(scenario, dec["destination"], dec.get("veto"), relaxes)`
   - trip_planner: `trip_planner.propose(scenario, dec["destination"], dec.get("transport"), dec.get("veto"), relaxes)`
   - `relaxes` is what the travel agent wrote for the current alternative (if it did not repeat it, what it wrote
     before for this same alternative). Outside an alternative it is empty. Rules and budget do not get it.
3. Add to the state:
   - the step's fields as the travel agent wrote them (destination, stage, round, proposal, transport);
     if the step has `relaxes`, save it in `state.relaxes` for this destination;
   - when transport or trip_planner answers after a veto, the old `proposal` is removed from the state, so the new one in
     `message` is the only version the travel agent can send;
   - the answer as `message = {"from": agent, ...answer}`, unchanged (a veto is passed back in full, never
     filtered); the rules agent's opening answer also goes into allowed, rejected, documents.
4. **When the destination changes** (the step's `destination` is different from `state.destination`), before
   updating the state, the loop only records what the travel agent decided:
   1. old destination in stage `transport` or `trip_plan` -> add it to `state.tried`.
   2. its last proposal was a full plan (transport, lodging and days) -> `state.plans[old] =` that plan with its
      documents, tradeoffs, the last budget costs, and the last verdict (who, verdict, violations, overage).
      Transport only -> not added to plans.
   3. old destination in stage `alternative` -> not added to tried; its full plan goes into plans with its
      `relaxes` and the last verdict.
   4. then clear proposal, transport, message and relaxes of the old destination, and go on with the new one.
   - The same rule also runs when the destination stays the same but the stage changes from `transport` or
     `trip_plan` to `alternative`.
   - A null destination (the opening to rules) is not a change of destination: nothing is recorded.
   - `escalate` without moving to another destination: apply the same rule to the current destination first,
     then save the result.
   - The loop must not: count vetoes or look at round 3 to decide that a destination failed; add anything to
     tried or plans before the travel agent moved on; pick the next destination.
5. Write the step and the answer in the trace (`step, agent, action, summary, round`), as in the table in
   `stage4-travel-agent/travel-agent.md`:
   - travel_agent send -> `propose`; send with `veto` (back to the proposer) -> `revise`; final -> `approve` / `escalate`
   - transport / trip_planner -> `propose` in round 1, `revise` in round 2-3
   - rules / budget -> their verdict (`approve` / `veto`); rules opening -> one `veto` per rejected destination
     with its reason, and `approve` for the allowed list
   - round = the travel agent's round (opening = 1). summary = the travel agent's reason, or the answer's
     reason / violation details / verdict / a short line of what was proposed.
6. Back to 1, until the travel agent says `approve` or `escalate`.
7. Save its `trip_plan` and the trace: `trip_plan_<sid>.json`, `trace_<sid>.json`, in `your_solution/outputs/` by
   default, or in the folder given with `--out` (for test runs). The trip_plan keeps only the fields of the output
   format (`trip_plan.schema.json`): working fields such as `price_pp` and `room_price_per_night` are left out.
   Nothing else is changed.

## Guards
Stop with a clear error (and save the trace so far), never pick another step instead:
- the travel agent's step has round 4 or more;
- `approve` when rules and budget did not both approve the last version (the latest proposal they were sent, with
  no new proposal from transport / trip_planner after it). Only for `approve`, not for alternatives in `escalate`
  (that every alternative was checked by rules and budget is in the travel agent's prompt, step 7);
- the travel agent sends, in a normal stage, a destination that is already in `tried`;
- the travel agent sends to trip_planner without `transport` (never filled in by the loop);
- `relaxes` contains `everyone_travels` (not supported now: the agents plan for every traveler);
- 80 steps in one run without `approve` or `escalate`. The cap never approves, escalates or chooses anything;
- an agent crashes or returns an answer that is not valid JSON: the error names the agent.

Run: `python run_team.py s1` (one or more ids; none = s1–s4), optional `--out <folder>`.

## Before the code (approved separately)
- A. Travel agent prompt, the same text in `agents/travel_agent.py`, `stage3-agents/travel-agent/agent.md` and
  `stage4-travel-agent/travel-agent.md`:
  1. state list: `relaxes` (the constraint the current alternative gives up);
  2. state list: `plans` (each destination moved on from: last full plan, last verdict, its `relaxes`);
  3. step 6: the veto carries the vetoed `proposal`, and every send to trip_planner includes the approved
     transport, also after a veto;
  4. step 7: a plan from `plans` is reused only if rules and budget passed it; any other destination is built
     with stage `alternative`;
  5. step 7: the alternative steps (transport, then full plan, each from round 1; what passes a check; where
     each answer goes; give up after round 3; `budget` = the budget agent's last total);
  6. step 7: the question to Noa (each alternative and exactly what she gives up; `passport` only if there
     are not already 2 others).
- B. `flow.md` and `working_flow_diagram.md`: node M and rule 1 say "the first destination in the list".

## After the code
- D. `.env.example` with the variable names only. "How to run" (3-5 lines) in `yourProjectCode/README.md`, only
  after run_team works.

## Verification
By the user: `python run_team.py s1`, then `python instructions_and_data/selfValidationTool/validate.py`.
