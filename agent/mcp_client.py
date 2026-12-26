import os
from contextlib import asynccontextmanager

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


MCP_SERVER_URL = os.getenv(
    "MCP_SERVER_URL",
    "http://127.0.0.1:8000/mcp/"
)


@asynccontextmanager
async def connect_mcp(token: str):
    """Connect to Twiggy MCP server using the user's bearer token."""

    if not token:
        raise ValueError("Authentication token is required")

    headers = {
        "Authorization": f"Bearer {token}"
    }

    async with streamablehttp_client(
        MCP_SERVER_URL,
        headers=headers
    ) as (read_stream, write_stream, get_session_id):

        async with ClientSession(
            read_stream,
            write_stream
        ) as session:

            await session.initialize()
            yield session


async def get_available_tools(token: str):
    """Return tools exposed by the authenticated MCP server."""

    async with connect_mcp(token) as session:
        result = await session.list_tools()
        return result.tools