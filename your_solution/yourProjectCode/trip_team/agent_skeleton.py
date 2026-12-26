# The skeleton every agent is built on: paths, data loading, and the model call.
import json, os, pathlib
from dotenv import load_dotenv

load_dotenv()  # reads OPENAI_API_KEY and OPENAI_MODEL from .env
MODEL = os.getenv("OPENAI_MODEL")
if not MODEL:
    raise RuntimeError("חסר OPENAI_MODEL בקובץ .env")

REPO = pathlib.Path(__file__).resolve().parents[3]
DATA_ROOT = REPO / "instructions_and_data"
SOLUTION = REPO / "your_solution"

_client = None

def client():
    """The OpenAI client, created on first use (so code that runs without the model needs no key)."""
    global _client
    if _client is None:
        from openai import OpenAI
        _client = OpenAI()
    return _client


def load_json(path):
    """Read a JSON file. Relative paths are taken from instructions_and_data/."""
    p = pathlib.Path(path)
    if not p.is_absolute():
        p = DATA_ROOT / p
    return json.loads(p.read_text(encoding="utf-8"))


def load_scenario(scenario_id):
    return load_json(f"scenarios/{scenario_id}.json")


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2)


def ask_json(instructions, payload):
    """Call the model and return its answer as a dict. The model must answer with one JSON object."""
    response = client().responses.create(
        model=MODEL,
        instructions=instructions,
        input="Answer with a single JSON object.\n\n" + dumps(payload),
        text={"format": {"type": "json_object"}},
    )
    text = response.output_text.strip().removeprefix("```json").removesuffix("```").strip()
    return json.loads(text)
