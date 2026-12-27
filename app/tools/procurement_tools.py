import httpx
import time

BASE_URL = "http://127.0.0.1:8000"


def fetch(path: str) -> dict:
    for attempt in range(1, 4):
        try:
            response = httpx.get(f"{BASE_URL}{path}", timeout=10)
            response.raise_for_status()
            return response.json()
        except (httpx.TransportError, httpx.HTTPStatusError) as error:
            is_client_error = (
                isinstance(error, httpx.HTTPStatusError)
                and error.response.status_code < 500
            )
            if is_client_error or attempt == 3:
                raise
            time.sleep(attempt)


def check_supplier(supplier_id: str) -> str | None:
    supplier = fetch(f"/suppliers/{supplier_id}")
    if not supplier["active"]:
        return f"Supplier {supplier_id} ({supplier['name']}) is inactive"
    return None


def check_budget(department: str, amount: int) -> str | None:
    available = fetch(f"/budgets/{department}")["available"]
    if amount > available:
        return f"{department} budget is short: needs {amount}, has {available}"
    return None


def check_approver(approver_id: str) -> str | None:
    approver = fetch(f"/approvers/{approver_id}")
    if approver["on_leave"]:
        return f"Approver {approver_id} ({approver['name']}) is on leave"
    return None


def check_charge_account(charge_account: str | None) -> str | None:
    if not charge_account:
        return "Charge account is missing"
    return None


def find_problems(pr: dict) -> list[str]:
    results = [
        check_supplier(pr["supplier_id"]),
        check_budget(pr["department"], pr["amount"]),
        check_charge_account(pr["charge_account"]),
    ]
    if pr["status"] == "PENDING_APPROVAL":
        results.append(check_approver(pr["approver_id"]))

    return [problem for problem in results if problem]


def diagnose(pr_id: str) -> list[str]:
    return find_problems(fetch(f"/requisitions/{pr_id}"))

def find_alternative_suppliers(pr_id: str) -> list[dict]:
    pr = fetch(f"/requisitions/{pr_id}")
    available = fetch(f"/budgets/{pr['department']}")["available"]
    candidates = []

    for supplier_id, supplier in fetch("/suppliers").items():
        if (
            supplier_id == pr["supplier_id"]
            or not supplier["active"]
            or pr["item"] not in supplier["prices"]
            or supplier["currency"] != pr["currency"]
            or pr["site"] not in supplier["sites"]
        ):
            continue

        amount = supplier["prices"][pr["item"]] * pr["quantity"]
        candidates.append({
            "supplier_id": supplier_id,
            "name": supplier["name"],
            "amount": amount,
            "difference": amount - pr["amount"],
            "lead_time_days": supplier["lead_time_days"],
            "rating": supplier["rating"],
            "within_budget": amount <= available,
        })

    return sorted(candidates, key=lambda c: (c["amount"], c["lead_time_days"]))

def change_supplier(pr_id: str, supplier_id: str, expected: str) -> dict:
    response = httpx.patch(
        f"{BASE_URL}/requisitions/{pr_id}/supplier",
        json={"supplier_id": supplier_id, "expected_supplier_id": expected, "approved_by": "web user"},
        timeout=10,
    )
    response.raise_for_status()
    return response.json()

if __name__ == "__main__":
    for number in range(1001, 1006):
        pr_id = f"PR-{number}"
        print(pr_id, "->", diagnose(pr_id) or "No problems found")