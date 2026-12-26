import json
from pathlib import Path

import pytest

from app.tools import procurement_tools as tools

DATA_FILE = Path(__file__).parent.parent / "app" / "mock_oracle" / "data.json"


@pytest.fixture
def data(monkeypatch):
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))

    def fake_fetch(path):
        section, key = path.strip("/").split("/")
        return data[section][key]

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