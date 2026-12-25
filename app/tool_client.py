"""How the agent uses a tool of the tool server."""

import asyncio
import sys
from typing import Any

from mcp import Client, StdioServerParameters
from mcp.server import MCPServer

from app import config

# The tool server gets only these settings. MCP passes no other secrets on, such as the Sarvam key.
SERVER = StdioServerParameters(
    command=sys.executable,
    args=["-m", "app.tool_server"],
    env={name: str(getattr(config, name)) for name in ("DATABASE_URL", "MAIL_HOST", "MAIL_PORT", "MAIL_API", "MAIL_FROM")},
)


class ToolError(RuntimeError):
    pass


def call_tool(name: str, server: StdioServerParameters | MCPServer = SERVER, **arguments: Any) -> Any:
    """Start the tool server, use one tool, and stop the server again."""

    async def call():
        async with Client(server, read_timeout_seconds=60) as client:
            return await client.call_tool(name, arguments)

    result = asyncio.run(call())
    if result.is_error:
        raise ToolError(result.content[0].text.removeprefix(f"Error executing tool {name}: "))
    return result.structured_content["result"]
