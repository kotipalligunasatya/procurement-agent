from mcp.server import MCPServer

from app.tools import procurement_tools as tools

mcp = MCPServer("Procurement")


@mcp.tool()
def diagnose_requisition(pr_id: str) -> list[str]:
    """List the problems blocking a purchase requisition. Empty means none found."""
    return tools.diagnose(pr_id)


@mcp.tool()
def verify_supplier(supplier_id: str) -> str:
    """Check whether a supplier is active."""
    return tools.check_supplier(supplier_id) or f"Supplier {supplier_id} is active"


if __name__ == "__main__":
    mcp.run()