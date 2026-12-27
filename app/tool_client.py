"""How the agent uses a tool of the tool server.

We start the tool server once and keep it running. Starting it for every call took 0.8 seconds, and more than
10 on a busy computer, because Python loads all its packages again each time.
"""

import atexit
import logging
import sys
from contextlib import ExitStack
from threading import Lock
from typing import Any

from anyio.from_thread import start_blocking_portal
from mcp import Client, StdioServerParameters
from mcp.server import MCPServer

from app import config, monitor

log = logging.getLogger(__name__)

# The tool server gets only these settings. MCP passes no other secrets on, such as the Sarvam key.
SERVER = StdioServerParameters(
    command=sys.executable,
    args=["-m", "app.tool_server"],
    env={name: str(getattr(config, name)) for name in ("DATABASE_URL", "MAIL_HOST", "MAIL_PORT", "MAIL_API", "MAIL_FROM")},
)


class ToolError(RuntimeError):
    pass


class Connection:
    """A running tool server. Several threads of the worker can use it at the same moment."""

    def __init__(self, server: StdioServerParameters | MCPServer) -> None:
        with ExitStack() as opened:  # if the start fails, close what is already open
            # MCP is async and our worker is not. The portal is a thread that does the async part for us.
            self.portal = opened.enter_context(start_blocking_portal())
            client = Client(server, read_timeout_seconds=60)
            self.client = opened.enter_context(self.portal.wrap_async_context_manager(client))
            self.close = opened.pop_all().close

    def call(self, name: str, arguments: dict[str, Any]) -> Any:
        return self.portal.call(self.client.call_tool, name, arguments)


_kept: Connection | None = None
_lock = Lock()


def connect() -> Connection:
    """The tool server that is already running, or a new one."""
    global _kept
    with _lock:
        if _kept is None:
            _kept = Connection(SERVER)
        return _kept


def disconnect(broken: Connection | None = None) -> None:
    """Stop the tool server. With `broken`: only if no other thread has replaced it already."""
    global _kept
    with _lock:
        if _kept is None or (broken and _kept is not broken):
            return
        old, _kept = _kept, None
    try:
        old.close()
    except Exception:  # it was broken, so it may also fail to stop. We do not need it any more
        log.warning("The tool server did not stop cleanly", exc_info=True)


atexit.register(disconnect)


def ask(name: str, arguments: dict[str, Any]) -> Any:
    """Use a tool of the running server. If the server died since the last call, start a new one and ask again.

    Asking twice is safe: every tool only reads, or does its work once per approval.
    """
    reused = _kept is not None
    connection = connect()
    try:
        return connection.call(name, arguments)
    except Exception:
        disconnect(connection)
        if not reused:
            raise
    return connect().call(name, arguments)


def call_tool(name: str, server: MCPServer | StdioServerParameters | None = None, **arguments: Any) -> Any:
    """Use one tool. Tests give their own server, which stops again after the call."""
    with monitor.call(name, "tool", input=arguments) as record:
        if server is None:
            result = ask(name, arguments)
        else:
            connection = Connection(server)
            try:
                result = connection.call(name, arguments)
            finally:
                connection.close()
        if result.is_error:
            raise ToolError(result.content[0].text.removeprefix(f"Error executing tool {name}: "))
        record.update(output=result.structured_content["result"])
    return result.structured_content["result"]
