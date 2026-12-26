import json
from pathlib import Path

from fastapi import FastAPI, HTTPException

app = FastAPI(title="Mock Oracle Fusion")

DATA_FILE = Path(__file__).parent / "data.json"
DATA = json.loads(DATA_FILE.read_text(encoding="utf-8"))


def find(section: str, key: str) -> dict:
    record = DATA[section].get(key)
    if record is None:
        raise HTTPException(status_code=404, detail=f"{key} not found in {section}")
    return record


@app.get("/requisitions/{pr_id}")
def get_requisition(pr_id: str):
    return find("requisitions", pr_id)


@app.get("/suppliers/{supplier_id}")
def get_supplier(supplier_id: str):
    return find("suppliers", supplier_id)


@app.get("/budgets/{department}")
def get_budget(department: str):
    return find("budgets", department)


@app.get("/approvers/{approver_id}")
def get_approver(approver_id: str):
    return find("approvers", approver_id)