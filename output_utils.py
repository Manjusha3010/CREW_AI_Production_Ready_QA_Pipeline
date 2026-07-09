"""Lightweight output helpers (no CrewAI imports — safe for UI startup)."""
from __future__ import annotations

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_ROOT / "output"


def get_ticket_output_dir(ticket_id: str) -> Path:
    """Per-ticket output root: output/<TICKET_ID>/"""
    safe_id = ticket_id.strip().upper().replace("/", "-")
    return OUTPUT_DIR / safe_id


def get_ticket_paths(ticket_id: str) -> dict[str, Path]:
    """Resolved output paths for a single Jira ticket."""
    ticket_dir = get_ticket_output_dir(ticket_id)
    playwright_dir = ticket_dir / "advanced-playwright-framework"
    return {
        "ticket_dir": ticket_dir,
        "test_plan": ticket_dir / "test_plan.md",
        "test_cases": ticket_dir / "test_cases.csv",
        "playwright_dir": playwright_dir,
        "playwright_manifest": playwright_dir / "_generation_output.md",
    }


def build_output_tree(base_dir: Path, max_depth: int = 6) -> list[dict]:
    """Return a flat list of generated files for UI display."""
    if not base_dir.exists():
        return []

    entries: list[dict] = []
    for path in sorted(base_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(base_dir).as_posix()
        depth = rel.count("/")
        if depth > max_depth:
            continue
        entries.append(
            {
                "path": rel,
                "size": path.stat().st_size,
                "category": rel.split("/")[0] if "/" in rel else "root",
            }
        )
    return entries


def format_folder_tree(base_dir: Path, prefix: str = "") -> str:
    if not base_dir.exists():
        return f"{prefix}(not generated yet)\n"

    lines: list[str] = []
    entries = sorted(base_dir.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    for index, entry in enumerate(entries):
        is_last = index == len(entries) - 1
        branch = "└── " if is_last else "├── "
        lines.append(f"{prefix}{branch}{entry.name}{'/' if entry.is_dir() else ''}")
        if entry.is_dir():
            extension = "    " if is_last else "│   "
            lines.append(format_folder_tree(entry, prefix + extension))
    return "".join(lines)


def summarize_ticket_output(ticket_id: str) -> dict:
    """Summary of generated artifacts for one ticket (used by CLI and UI)."""
    paths = get_ticket_paths(ticket_id)
    ticket_dir = paths["ticket_dir"]

    return {
        "ticket_id": ticket_id.strip().upper(),
        "ticket_dir": str(ticket_dir),
        "test_plan": str(paths["test_plan"]) if paths["test_plan"].exists() else None,
        "test_cases": str(paths["test_cases"]) if paths["test_cases"].exists() else None,
        "playwright_dir": str(paths["playwright_dir"]),
        "files": build_output_tree(ticket_dir),
        "folder_structure": format_folder_tree(ticket_dir),
    }


def parse_jira_ids(raw: str) -> list[str]:
    """Parse comma/newline/space-separated Jira IDs."""
    tokens = re.split(r"[\s,;]+", raw.strip())
    ids: list[str] = []
    for token in tokens:
        cleaned = token.strip().upper()
        if cleaned and cleaned not in ids:
            ids.append(cleaned)
    return ids
