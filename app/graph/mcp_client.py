import asyncio
import sys

from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = StdioServerParameters(
    command=sys.executable, args=["-m", "app.mcp_server.server"]
)


async def _call(name: str, arguments: dict):
    async with Client(stdio_client(SERVER)) as client:
        return await client.call_tool(name, arguments)


def call_tool(name: str, arguments: dict):
    result = asyncio.run(_call(name, arguments))
    if result.is_error:
        raise RuntimeError(f"MCP tool {name} failed: {result.content}")
    return result.structured_content["result"]