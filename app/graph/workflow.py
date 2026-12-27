from typing import Literal, TypedDict
import httpx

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
    alternatives: list[dict]
    supplier_id: str | None
    change_result: str
    next_approver: dict | None
    forward: bool
    applied: bool
    changes: list[str]


FIXES = {
    "inactive": "Choose an active supplier or ask for this one to be reactivated",
    "budget": "Request more budget or reduce the amount",
    "on leave": "Reassign the approval to another approver",
    "Charge account": "Ask the requester to add a charge account",
    "left the company": "Reassign the approval to another approver",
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
    alternatives = []
    if any("inactive" in problem for problem in state["problems"]):
        alternatives = tools.find_alternative_suppliers(state["pr_id"])
        next_approver = None
    if any(problem.startswith("Approver") for problem in state["problems"]):
        next_approver = tools.find_next_approver(state["pr_id"])
    return {"actions": actions, "alternatives": alternatives, "next_approver": next_approver}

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
        "alternatives": state["alternatives"],
        "next_approver": state["next_approver"],
        "changes": state.get("changes", []),
    })
    if isinstance(answer, str):  # terminal run
        answer = {"approved": answer == "yes"}

    offered = [c["supplier_id"] for c in state["alternatives"]]
    chosen = answer.get("supplier_id")
    return {
        "decision": "approved" if answer["approved"] else "rejected",
        "supplier_id": chosen if chosen in offered else None,
        "forward": bool(answer.get("forward")) and state["next_approver"] is not None,
    }


def apply_change(state: State) -> dict:
    pr_id, pr = state["pr_id"], state["requisition"]
    if state["decision"] != "approved":
        return {"applied": False}

    try:
        if state["supplier_id"]:
            tools.change_supplier(pr_id, state["supplier_id"], pr["supplier_id"])
            done = f"supplier changed to {state['supplier_id']}"
        elif state["forward"]:
            person = state["next_approver"]
            tools.change_approver(pr_id, person["approver_id"], pr["approver_id"])
            done = f"approval forwarded to {person['name']}"
        else:
            return {"applied": False}
    except httpx.HTTPError as error:
        return {"applied": False, "change_result": f"{pr_id}: change not confirmed. Check the requisition. ({error})"}

    return {"applied": True, "changes": state.get("changes", []) + [done]}


def route_after_apply(state: State) -> Literal["fetch_requisition", "report_problems"]:
    return "fetch_requisition" if state["applied"] else "report_problems"


def report_problems(state: State) -> dict:
    if state.get("change_result"):
        return {"report": state["change_result"]}
    made = "; ".join(state.get("changes", [])) or "none"
    return {
        "report": f"{state['pr_id']}: remaining actions {state['decision']} "
        f"({'; '.join(state['actions'])}). Changes made: {made}"
    }


def report_clear(state: State) -> dict:
    made = "; ".join(state.get("changes", []))
    if made:
        return {"report": f"{state['pr_id']}: {made}. No problems remaining"}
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
builder.add_node("apply_change", apply_change)

builder.add_edge(START, "fetch_requisition")
builder.add_edge("fetch_requisition", "run_checks")
builder.add_conditional_edges("run_checks", route)
builder.add_edge("suggest_actions", "explain")
builder.add_edge("explain", "human_approval")
builder.add_edge("human_approval", "apply_change")
builder.add_conditional_edges("apply_change", route_after_apply)
builder.add_edge("report_problems", END)
builder.add_edge("report_clear", END)

graph = builder.compile(checkpointer=create_checkpointer())


if __name__ == "__main__":
    pr_id = input("Requisition ID: ").strip()
    config = {"configurable": {"thread_id": str(uuid4())}}

    result = graph.invoke({"pr_id": pr_id}, config)

    while "__interrupt__" in result:
        request = result["__interrupt__"][0].value
        print("Explanation:", request["explanation"])
        print("Problems:", request["problems"])
        print("Suggested:", request["actions"])
        answer = input("Approve? (yes/no): ").strip().lower()
        result = graph.invoke(Command(resume=answer), config)

    print(result["report"])