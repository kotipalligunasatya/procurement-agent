from uuid import uuid4
from pathlib import Path
from fastapi.responses import FileResponse

import httpx
from fastapi import FastAPI, HTTPException
from langgraph.types import Command
from pydantic import BaseModel

from app.graph.workflow import graph

app = FastAPI(title="Procurement Agent")
@app.get("/")
def home():
    return FileResponse(Path(__file__).parent / "index.html")

class Decision(BaseModel):
    approved: bool
    supplier_id: str | None = None
    forward: bool = False


@app.post("/diagnose/{pr_id}")
def diagnose(pr_id: str):
    thread_id = str(uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    try:
        result = graph.invoke({"pr_id": pr_id}, config)
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 404:
            raise HTTPException(404, "Requisition or related record not found")
        raise HTTPException(502, "Oracle service returned an error")
    except httpx.RequestError:
        raise HTTPException(503, "Oracle service is unreachable")

    if "__interrupt__" in result:
        return {"thread_id": thread_id, **result["__interrupt__"][0].value}
    return {"report": result["report"]}


@app.post("/decision/{thread_id}")
def decide(thread_id: str, decision: Decision):
    config = {"configurable": {"thread_id": thread_id}}

    if "human_approval" not in graph.get_state(config).next:
        raise HTTPException(404, "No approval is waiting for this thread_id")

    result = graph.invoke(Command(resume=decision.model_dump()), config)
    if "__interrupt__" in result:
        return {"thread_id": thread_id, **result["__interrupt__"][0].value}
    return {"report": result["report"]}