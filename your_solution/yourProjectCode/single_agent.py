# Stage 1: a single agent.
import json, os, sys, pathlib
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()  # reads OPENAI_API_KEY and OPENAI_MODEL from .env
MODEL = os.getenv("OPENAI_MODEL")
if not MODEL:
    raise RuntimeError("חסר OPENAI_MODEL בקובץ .env")
client = OpenAI()

REPO = pathlib.Path(__file__).resolve().parents[2]
ROOT = REPO / "instructions_and_data"
# Stage 1 results stay here; your_solution/outputs/ is for the team's final runs
OUT = REPO / "your_solution" / "stage1-single-agent"
scenario_id = sys.argv[1] if len(sys.argv) > 1 else "s2"

def read(path):
    return (ROOT / path).read_text(encoding="utf-8")

# 1. The agent's instructions (the prompt). Copy this into stage1-single-agent/prompt.md
INSTRUCTIONS = """You are a travel agent. Plan a group trip for the scenario you are given.
pay attention to the rules and constraints for every person in the group. 
You must select a hotel, activities and transport for each person in the group.
Use only items from the data files, referenced by their id. Never invent hotels, activities or prices.
Return a single JSON object in the trip_plan format, with no text before or after it."""

# 2. What the agent receives: the scenario, all the data, and an example output
user_message = f"""Scenario:
{read(f"scenarios/{scenario_id}.json")}

Transport:
{read("data/transport.json")}

Hotels:
{read("data/hotels.json")}

Activities:
{read("data/activities.json")}

Rules:
{read("data/rules.json")}

Example of a valid output (for a different scenario):
{read("output-format/example_trip_plan.json")}
"""

# 3. Call the model
response = client.responses.create(model=MODEL, instructions=INSTRUCTIONS, input=user_message)
text = response.output_text.strip().removeprefix("```json").removesuffix("```").strip()

# 4. Save the output
OUT.mkdir(parents=True, exist_ok=True)
out_file = OUT / f"trip_plan_{scenario_id}.json"
out_file.write_text(text, encoding="utf-8")
print(f"Model: {MODEL}")
print(f"Saved: {out_file.relative_to(REPO)}")
