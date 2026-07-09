"""
Parse Agent 4 output and write Playwright files into the framework folder structure.
"""
import re
import shutil
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
FRAMEWORK_TEMPLATE_DIR = PROJECT_ROOT / "template" / "advanced-playwright-framework"

FILE_BLOCK_PATTERN = re.compile(
    r"===FILE:\s*(?P<path>[^\s=]+)\s*===\s*\n(?P<content>.*?)(?=\n===END FILE===|\n===FILE:|$)",
    re.DOTALL,
)

# Fallback: markdown fenced blocks with a filepath comment on the first line
FENCE_PATTERN = re.compile(
    r"```(?:typescript|ts)?\s*\n//\s*(?:FILE:|file:)\s*(?P<path>[^\n]+)\n(?P<content>.*?)```",
    re.DOTALL,
)


def _clean_content(content: str) -> str:
    """Strip trailing whitespace and accidental markdown fences."""
    content = content.strip()
    if content.startswith("```"):
        lines = content.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        content = "\n".join(lines)
    return content.rstrip() + "\n"


def extract_playwright_files(raw_output: str) -> dict[str, str]:
    """Return {relative_path: file_content} from agent output."""
    files: dict[str, str] = {}

    for match in FILE_BLOCK_PATTERN.finditer(raw_output):
        rel_path = match.group("path").strip().lstrip("/")
        files[rel_path] = _clean_content(match.group("content"))

    if not files:
        for match in FENCE_PATTERN.finditer(raw_output):
            rel_path = match.group("path").strip().lstrip("/")
            files[rel_path] = _clean_content(match.group("content"))

    return files


def write_playwright_files(raw_output: str, base_dir: str | Path) -> list[str]:
    """
    Parse agent output and write files under base_dir.
    Returns list of written file paths.
    """
    base = Path(base_dir)
    files = extract_playwright_files(raw_output)
    written: list[str] = []

    for rel_path, content in files.items():
        normalized = rel_path.replace("\\", "/")
        if not normalized.startswith("src/"):
            normalized = f"src/{normalized}"

        target = base / normalized
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        written.append(str(target))

    return written


def scaffold_playwright_framework(base_dir: str | Path, overwrite: bool = False) -> list[str]:
    """
    Copy base framework files (fixtures, utils, config, package.json, etc.)
    into the ticket output folder. Agent-generated files are never overwritten
    unless overwrite=True.
    """
    base = Path(base_dir)
    template = FRAMEWORK_TEMPLATE_DIR
    if not template.exists():
        raise FileNotFoundError(f"Framework template not found: {template}")

    copied: list[str] = []
    for src_path in template.rglob("*"):
        if not src_path.is_file():
            continue

        rel = src_path.relative_to(template)
        dest = base / rel

        if dest.exists() and not overwrite:
            continue

        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_path, dest)
        copied.append(str(dest))

    # Ensure agent output directories always exist
    for folder in ("src/pages", "src/modules", "src/tests", "src/testdata"):
        (base / folder).mkdir(parents=True, exist_ok=True)

    return copied


def scaffold_framework_dirs(base_dir: str | Path) -> None:
    """Backward-compatible alias: scaffold full framework base."""
    scaffold_playwright_framework(base_dir)


def scaffold_all_ticket_outputs(output_dir: str | Path | None = None) -> dict[str, list[str]]:
    """Scaffold framework base files for every ticket folder under output/."""
    root = Path(output_dir or PROJECT_ROOT / "output")
    results: dict[str, list[str]] = {}

    if not root.exists():
        return results

    for ticket_dir in sorted(root.iterdir()):
        if not ticket_dir.is_dir():
            continue
        framework_dir = ticket_dir / "advanced-playwright-framework"
        if framework_dir.exists() or (ticket_dir / "test_plan.md").exists():
            framework_dir.mkdir(parents=True, exist_ok=True)
            results[ticket_dir.name] = scaffold_playwright_framework(framework_dir)

    return results
