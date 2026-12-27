import copy
import os
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = ""  # must be set before importing the graph

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.graph import workflow
from app.mock_oracle import server
from app.tools import procurement_tools as tools


@pytest.fixture
def graph(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "DATA", copy.deepcopy(server.DATA))
    monkeypatch.setattr(server, "AUDIT_FILE", tmp_path / "audit.jsonl")
    client = TestClient(server.app)

    def fake_patch(url, json, timeout):
        return client.patch(url.removeprefix(tools.BASE_URL), json=json)

    monkeypatch.setattr(tools, "fetch", lambda path: client.get(path).json())
    monkeypatch.setattr(tools.httpx, "patch", fake_patch)
    monkeypatch.setattr(workflow, "call_tool", lambda name, args: tools.diagnose(args["pr_id"]))
    fake_llm = SimpleNamespace(invoke=lambda prompt: SimpleNamespace(content="explanation"))
    monkeypatch.setattr(workflow, "llm", fake_llm)

    return workflow.builder.compile(checkpointer=InMemorySaver())


CONFIG = {"configurable": {"thread_id": "test"}}


def test_two_approvals(graph):
    first = graph.invoke({"pr_id": "PR-1006"}, CONFIG)
    assert len(first["__interrupt__"][0].value["problems"]) == 2

    second = graph.invoke(Command(resume={"approved": True, "supplier_id": "S-03"}), CONFIG)
    assert second["__interrupt__"][0].value["problems"] == ["Approver E-01 (Priya) is on leave"]

    final = graph.invoke(Command(resume={"approved": True, "forward": True}), CONFIG)
    assert final["report"] == (
        "PR-1006: supplier changed to S-03; approval forwarded to Ravi. No problems remaining"
    )


def test_rejection_changes_nothing(graph):
    graph.invoke({"pr_id": "PR-1006"}, CONFIG)
    final = graph.invoke(Command(resume={"approved": False}), CONFIG)

    assert "rejected" in final["report"]
    assert server.DATA["requisitions"]["PR-1006"]["supplier_id"] == "S-02"
    assert not server.AUDIT_FILE.exists()