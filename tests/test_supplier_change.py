import copy

import pytest
from fastapi.testclient import TestClient

from app.mock_oracle import server


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "DATA", copy.deepcopy(server.DATA))
    monkeypatch.setattr(server, "AUDIT_FILE", tmp_path / "audit.jsonl")
    return TestClient(server.app)


def change(client, new, expected="S-02"):
    body = {"supplier_id": new, "expected_supplier_id": expected, "approved_by": "tester"}
    return client.patch("/requisitions/PR-1002/supplier", json=body)


def test_valid_change(client):
    response = change(client, "S-03")
    assert response.status_code == 200
    assert response.json()["new"] == {"supplier_id": "S-03", "amount": 31200, "status": "PENDING_APPROVAL"}
    assert server.AUDIT_FILE.exists()


@pytest.mark.parametrize("new, expected", [("S-07", "S-02"), ("S-03", "S-01")])
def test_rejected_change(client, new, expected):
    assert change(client, new, expected).status_code == 409
    assert not server.AUDIT_FILE.exists()

def forward(client, pr_id, new, expected):
    body = {"approver_id": new, "expected_approver_id": expected, "approved_by": "tester"}
    return client.patch(f"/requisitions/{pr_id}/approver", json=body)


def test_forward(client):
    assert forward(client, "PR-1001", "E-03", "E-01").status_code == 200


@pytest.mark.parametrize(
    "pr_id, new, expected",
    [("PR-1001", "E-03", "E-02"), ("PR-1006", "E-03", "E-01"), ("PR-1003", "E-04", "E-02")],
)
def test_forward_rejected(client, pr_id, new, expected):
    assert forward(client, pr_id, new, expected).status_code == 409