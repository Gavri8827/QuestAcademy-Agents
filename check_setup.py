# Setup check: LangGraph + OpenAI. Run: python check_setup.py
import os
from typing import TypedDict
from dotenv import load_dotenv
from openai import OpenAI
from langgraph.graph import StateGraph, START, END

load_dotenv()
MODEL = os.getenv("OPENAI_MODEL")
if not MODEL:
    raise RuntimeError("חסר OPENAI_MODEL בקובץ .env")
client = OpenAI()  # reads OPENAI_API_KEY from the .env file

class State(TypedDict):
    question: str
    answer: str

def ask_model(state: State) -> dict:
    r = client.responses.create(model=MODEL, input=state["question"])
    return {"answer": r.output_text}

graph = StateGraph(State)
graph.add_node("ask_model", ask_model)
graph.add_edge(START, "ask_model")
graph.add_edge("ask_model", END)
app = graph.compile()

result = app.invoke({"question": "Answer in one word: what is the capital of Greece?", "answer": ""})
print("Model:", MODEL)
print("Answer:", result["answer"])
print("Everything works!")
