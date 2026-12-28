"""Read-only Google Drive MCP client over Google's Streamable HTTP endpoint."""

from __future__ import annotations

from typing import Any

from backend.services.google_drive_oauth import get_valid_access_token

GOOGLE_DRIVE_MCP_URL = "https://drivemcp.googleapis.com/mcp/v1self"
READ_ONLY_TOOLS = frozenset(
    {
        "get_file_metadata",
        "get_file_permissions",
        "get_shared_drive_metadata",
        "list_file_revisions",
        "list_recent_files",
        "read_file_content",
        "search_files",
    }
)


async def call_read_only_drive_tool(
    user_id: str, tool_name: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    """Call an allowlisted read tool using this user's fresh Google token."""
    if tool_name not in READ_ONLY_TOOLS:
        raise ValueError("This Google Drive tool is not enabled.")
    try:
        token = await get_valid_access_token(user_id)
        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client
    except ImportError as exc:
        raise RuntimeError("The MCP client dependency is unavailable.") from exc

    try:
        async with streamable_http_client(
            GOOGLE_DRIVE_MCP_URL,
            headers={"Authorization": f"Bearer {token}"},
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments)
                data = result.model_dump(mode="json")
                return data if isinstance(data, dict) else {"result": data}
    except (ValueError, RuntimeError):
        raise
    except Exception as exc:
        raise RuntimeError("Google Drive MCP request failed.") from exc
