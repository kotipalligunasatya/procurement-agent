from typing import Literal, TypedDict

from uuid import uuid4
from app.graph.checkpointer import create_checkpointer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from langchain_ollama import ChatOllama
from app.graph.mcp_client import call_tool

from app.tools import procurement_tools as tools


class State(TypedDict, total=False):
    pr_id: str
    requisition: dict
    problems: list[str]
    actions: list[str]
    decision: str
    report: str
    explanation: str


FIXES = {
    "inactive": "Choose an active supplier or ask for this one to be reactivated",
    "budget": "Request more budget or reduce the amount",
    "on leave": "Reassign the approval to another approver",
    "Charge account": "Ask the requester to add a charge account",
}


def fetch_requisition(state: State) -> dict:
    return {"requisition": tools.fetch(f"/requisitions/{state['pr_id']}")}


def run_checks(state: State) -> dict:
    return {"problems": call_tool("diagnose_requisition", {"pr_id": state["pr_id"]})}


def suggest_actions(state: State) -> dict:
    actions = [
        fix
        for problem in state["problems"]
        for keyword, fix in FIXES.items()
        if keyword in problem
    ]
    return {"actions": actions}

llm = ChatOllama(model="llama3.2:3b", temperature=0)


def explain(state: State) -> dict:
    prompt = (
        "You are a procurement assistant. In at most 2 short sentences, explain "
        "why this requisition is stuck and what to do. Use only the facts below. "
        "Do not add currency symbols, people, teams or numbers that are not listed.\n"
        f"Requisition: {state['pr_id']}\n"
        f"Problems: {state['problems']}\n"
        f"Actions: {state['actions']}"
    )
    try:
        text = llm.invoke(prompt).content
    except Exception as error:
        print("LLM unavailable:", error)
        text = "; ".join(state["problems"])
    return {"explanation": text}

def human_approval(state: State) -> dict:
    answer = interrupt({
        "explanation": state["explanation"],
        "problems": state["problems"],
        "actions": state["actions"],
    })
    return {"decision": "approved" if answer == "yes" else "rejected"}


def report_problems(state: State) -> dict:
    return {
        "report": f"{state['pr_id']}: proposed actions {state['decision']} "
        f"({'; '.join(state['actions'])})"
    }


def report_clear(state: State) -> dict:
    return {"report": f"{state['pr_id']}: no problems found"}


def route(state: State) -> Literal["suggest_actions", "report_clear"]:
    return "suggest_actions" if state["problems"] else "report_clear"


builder = StateGraph(State)
builder.add_node("fetch_requisition", fetch_requisition)
builder.add_node("run_checks", run_checks)
builder.add_node("suggest_actions", suggest_actions)
builder.add_node("human_approval", human_approval)
builder.add_node("report_problems", report_problems)
builder.add_node("report_clear", report_clear)
builder.add_node("explain", explain)

builder.add_edge(START, "fetch_requisition")
builder.add_edge("fetch_requisition", "run_checks")
builder.add_conditional_edges("run_checks", route)
builder.add_edge("suggest_actions", "explain")
builder.add_edge("explain", "human_approval")
builder.add_edge("human_approval", "report_problems")
builder.add_edge("report_problems", END)
builder.add_edge("report_clear", END)

graph = builder.compile(checkpointer=create_checkpointer())


if __name__ == "__main__":
    pr_id = input("Requisition ID: ").strip()
    config = {"configurable": {"thread_id": str(uuid4())}}

    result = graph.invoke({"pr_id": pr_id}, config)

    if "__interrupt__" in result:
        request = result["__interrupt__"][0].value
        print("Explanation:", request["explanation"])
        print("Problems:", request["problems"])
        print("Suggested:", request["actions"])
        answer = input("Approve? (yes/no): ").strip().lower()
        result = graph.invoke(Command(resume=answer), config)

    print(result["report"])