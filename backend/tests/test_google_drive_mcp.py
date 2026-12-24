"""Tests for the allowlisted Google Drive MCP tools."""

import asyncio
from unittest.mock import patch

import pytest

from backend.services.google_drive_mcp import READ_ONLY_TOOLS, call_read_only_drive_tool


def test_mcp_allowlist_contains_read_operations_only() -> None:
    assert "search_files" in READ_ONLY_TOOLS
    assert "read_file_content" in READ_ONLY_TOOLS
    assert "create_file" not in READ_ONLY_TOOLS
    assert "share_file" not in READ_ONLY_TOOLS
    assert "trash_file" not in READ_ONLY_TOOLS


def test_mcp_rejects_write_tool_before_accessing_user_token() -> None:
    with patch("backend.services.google_drive_mcp.get_valid_access_token") as get_token:
        with pytest.raises(ValueError, match="not enabled"):
            asyncio.run(call_read_only_drive_tool("user-id", "trash_file", {}))
    get_token.assert_not_awaited()
