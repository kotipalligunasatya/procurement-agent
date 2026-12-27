import json
from pathlib import Path
from datetime import datetime, timezone
from pydantic import BaseModel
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

@app.get("/suppliers")
def list_suppliers():
    return DATA["suppliers"]

AUDIT_FILE = Path(__file__).parent / "audit_log.jsonl"


class SupplierChange(BaseModel):
    supplier_id: str
    expected_supplier_id: str
    approved_by: str


@app.patch("/requisitions/{pr_id}/supplier")
def change_supplier(pr_id: str, change: SupplierChange):
    pr = find("requisitions", pr_id)
    supplier = find("suppliers", change.supplier_id)

    if pr["supplier_id"] != change.expected_supplier_id:
        raise HTTPException(409, "Requisition changed since it was reviewed")
    if (
        not supplier["active"]
        or pr["item"] not in supplier["prices"]
        or supplier["currency"] != pr["currency"]
        or pr["site"] not in supplier["sites"]
    ):
        raise HTTPException(409, "Supplier is not suitable for this requisition")

    amount = supplier["prices"][pr["item"]] * pr["quantity"]
    if amount > find("budgets", pr["department"])["available"]:
        raise HTTPException(409, "Budget does not cover the new amount")

    entry = {
        "time": datetime.now(timezone.utc).isoformat(),
        "requisition": pr_id,
        "approved_by": change.approved_by,
        "old": {"supplier_id": pr["supplier_id"], "amount": pr["amount"], "status": pr["status"]},
    }
    pr.update(supplier_id=change.supplier_id, amount=amount, status="PENDING_APPROVAL")
    entry["new"] = {"supplier_id": pr["supplier_id"], "amount": amount, "status": pr["status"]}

    with AUDIT_FILE.open("a", encoding="utf-8") as log:
        log.write(json.dumps(entry) + "\n")
    return entry