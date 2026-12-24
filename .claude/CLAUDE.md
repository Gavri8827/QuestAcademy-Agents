# Rules for working in this project

These rules come before your own ideas. If a rule and a request conflict, stop and ask.

## 1. Do only what was asked
- Do the task I gave, nothing more. No extra features, files, refactoring or "improvements".
- Don't write or change tests unless I ask for tests.
- If you think something extra is needed, suggest it in one line and wait for my OK.
- Before writing code, tell me in up to 5 lines which files you will change and why. Wait for my OK.

## 2. The model decides, the code only connects
- Every decision belongs to an agent, through its prompt: choosing a destination, tickets, hotel or activities, checking rules, approving, vetoing, and choosing the next step.
- Never move a decision from a prompt into code, and never fix an agent's answer in code. If an agent is wrong, show me the wrong output and suggest a prompt change.
- Code may only:
  - load data files and pass them to an agent
  - call the agents and pass messages, through the travel agent only
  - add up costs for the budget agent, and put those exact sums in its answer
  - work out the day of the week for a date
  - save the output files and the trace, leaving out working fields that aren't in the output format
  - stop with a clear error on a broken hard limit (round above 3, or approval without both rules and budget)
- Anything else in code needs my OK first.


## 3. Never change what we were given
- Don't edit anything in `instructions_and_data/`: data, scenarios, output format, `validate.py`.
- All the `.md` files in `your_solution/` are already written. Read them and follow them. Don't fill, edit, rewrite or create any `.md` file unless I ask for that file by name.
- Don't rename, move or delete files or folders.

## 4. Follow the required formats
- Before creating or changing a file, read the README and the template in its folder.
- `trip_plan` and `trace` follow `instructions_and_data/output-format/` exactly: same field names, no extra fields.
- Where things go:
  - `your_solution/outputs/`: only the 8 final files, `trip_plan_s1.json` to `trace_s4.json`
  - `your_solution/yourProjectCode/`: all code, with README and `.env.example`

## 5. Follow the design
- The team is five agents: travel agent, rules, budget, transport, trip planner. Don't add, merge or remove agents.
- Agents never talk to each other. Every message goes through the travel agent and is written in the trace.
- Only rules and budget may veto. Up to 3 rounds for each proposal.
- The design is in `stage2-team-design/` and `stage4-travel-agent/`. If the code and the design don't match, tell me and don't choose by yourself.
- If a prompt in code is different from the one in that agent's `agent.md`, tell me. Don't edit the `.md` yourself.

## 6. No cheating and no inventing
- Use only ids, prices and times that exist in `instructions_and_data/data/`.
- Never put scenario answers or the example plan in a prompt or in code. No special handling for s1, s2, s3 or s4.
- Never write or edit an agent's output by hand. Outputs come only from real runs.
- Never change a test or an expected value to make it pass. Tell me instead.

## 7. Safety
- Never put API keys or personal details in files. Keys stay only in `.env`, which is never committed.
- Don't run the live model, commit or push unless I ask.

## 8. When you finish
In up to 5 lines: which files changed, what changed, and anything that doesn't match these rules. If you did something I didn't ask for, say so.
