import json
from pathlib import Path

import pytest

from app.tools import procurement_tools as tools

DATA_FILE = Path(__file__).parent.parent / "app" / "mock_oracle" / "data.json"


@pytest.fixture
def data(monkeypatch):
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))

    def fake_fetch(path):
        section, *key = path.strip("/").split("/")
        return data[section][key[0]] if key else data[section]

    monkeypatch.setattr(tools, "fetch", fake_fetch)
    return data


@pytest.mark.parametrize(
    "pr_id, expected",
    [
        ("PR-1001", ["Approver E-01 (Priya) is on leave"]),
        ("PR-1002", ["Supplier S-02 (Beta Traders) is inactive"]),
        ("PR-1003", ["HR budget is short: needs 250000, has 100000"]),
        ("PR-1004", ["Charge account is missing"]),
        ("PR-1005", []),
    ],
)
def test_diagnose(data, pr_id, expected):
    assert tools.diagnose(pr_id) == expected


def test_approver_leave_ignored_after_approval(data):
    data["approvers"]["E-02"]["on_leave"] = True
    assert tools.diagnose("PR-1005") == []


def test_amount_equal_to_budget_is_allowed(data):
    assert tools.check_budget("HR", 100000) is None

@pytest.mark.parametrize(
    "pr_id, expected",
    [
        ("PR-1006", ["Supplier S-02 (Beta Traders) is inactive", "Approver E-01 (Priya) is on leave"]),
        ("PR-1007", ["Supplier S-06 (Sigma Furnishings) is inactive"]),
        ("PR-1008", ["FIN budget is short: needs 90000, has 50000", "Charge account is missing"]),
        ("PR-1009", ["Supplier S-05 (Orion Visuals) is inactive"]),
        ("PR-1010", []),
    ],
)
def test_new_cases(data, pr_id, expected):
    assert tools.diagnose(pr_id) == expected


def test_amounts_match_supplier_prices(data):
    for pr in data["requisitions"].values():
        price = data["suppliers"][pr["supplier_id"]]["prices"][pr["item"]]
        assert pr["amount"] == pr["quantity"] * price

@pytest.mark.parametrize(
    "pr_id, expected",
    [("PR-1002", ["S-04", "S-03"]), ("PR-1007", ["S-01"]), ("PR-1009", [])],
)
def test_alternative_suppliers(data, pr_id, expected):
    found = tools.find_alternative_suppliers(pr_id)
    assert [c["supplier_id"] for c in found] == expected

@pytest.mark.parametrize(
    "pr_id, expected",
    [("PR-1001", "E-03"), ("PR-1006", "E-04"), ("PR-1011", "E-04")],
)
def test_next_approver(data, pr_id, expected):
    assert tools.find_next_approver(pr_id)["approver_id"] == expected


def test_approver_who_left(data):
    assert tools.diagnose("PR-1011") == ["Approver E-05 (Kiran) has left the company"]


def test_short_leave_waits(data):
    data["approvers"]["E-01"]["leave_days"] = 2
    assert tools.diagnose("PR-1001") == []


def test_no_eligible_approver(data):
    data["requisitions"]["PR-1001"]["amount"] = 5_000_000
    assert tools.find_next_approver("PR-1001") is None