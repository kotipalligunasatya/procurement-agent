import asyncio

from mcp import Client

from app.mcp_server.server import mcp
from app.tools import procurement_tools as tools


def call(name, arguments):
    async def run():
        async with Client(mcp) as client:
            return await client.call_tool(name, arguments)

    return asyncio.run(run())


def test_diagnose_tool(monkeypatch):
    monkeypatch.setattr(tools, "diagnose", lambda pr_id: ["problem"])
    result = call("diagnose_requisition", {"pr_id": "PR-1002"})
    assert result.structured_content == {"result": ["problem"]}


def test_supplier_tool(monkeypatch):
    monkeypatch.setattr(tools, "check_supplier", lambda supplier_id: None)
    result = call("verify_supplier", {"supplier_id": "S-01"})
    assert result.structured_content == {"result": "Supplier S-01 is active"}