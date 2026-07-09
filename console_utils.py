"""Windows-safe console logging helpers."""
from __future__ import annotations

import sys


def configure_console_encoding() -> None:
    """Use UTF-8 on Windows terminals when supported."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def safe_log(message: str, log_fn=print) -> None:
    """Log text without crashing on Windows cp1252 consoles."""
    text = str(message)
    try:
        log_fn(text)
    except UnicodeEncodeError:
        log_fn(text.encode("ascii", errors="replace").decode("ascii"))


# ASCII-only replacements for pipeline status messages
MSG_TARGET_TICKET = "Target Jira Ticket: {ticket_id}"
MSG_CONNECTING = "Connecting to Jira MCP server (mcp-atlassian)..."
MSG_CONNECTED = "Connected! Discovered {count} Jira tools:"
MSG_USING_TOOLS = "Using {count} tool(s) to stay under TPM limit: {tools}"
MSG_STARTING = "Starting QA Pipeline for {ticket_id}"
MSG_COMPLETE = "QA PIPELINE COMPLETE!"
MSG_OUTPUT_DIR = "Generated files in {path}:"
MSG_PLAYWRIGHT_WROTE = "Wrote {count} Playwright file(s):"
MSG_PLAYWRIGHT_WARN = (
    "No ===FILE:=== blocks found. Raw output saved to {manifest}"
)
