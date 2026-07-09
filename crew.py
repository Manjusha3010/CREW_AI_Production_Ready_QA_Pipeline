"""
CrewAI + Jira MCP: Auto-Generate Test Plans, Test Cases & Playwright Scripts
─────────────────────────────────────────────────────────────────────────────
Input  : A Jira ticket ID (e.g., QA-13)
Output : test_plan.md, test_cases.csv, advanced-playwright-framework/

Pipeline:
  1. Jira Analyst       → fetches ticket via MCP, extracts requirements
  2. Test Plan Writer   → writes complete test plan (12 sections)
  3. Test Case Writer   → writes Jira/Xray-compatible CSV test cases
  4. Playwright Coder   → generates framework-compliant TypeScript files
"""
import os
import datetime
from pathlib import Path
from crewai import Agent, Task, Crew, Process, LLM
from crewai_tools import MCPServerAdapter
from dotenv import load_dotenv
from mcp import StdioServerParameters

from playwright_output_parser import scaffold_playwright_framework, write_playwright_files
from console_utils import (
    MSG_COMPLETE,
    MSG_CONNECTED,
    MSG_CONNECTING,
    MSG_OUTPUT_DIR,
    MSG_PLAYWRIGHT_WARN,
    MSG_PLAYWRIGHT_WROTE,
    MSG_STARTING,
    MSG_TARGET_TICKET,
    MSG_USING_TOOLS,
    configure_console_encoding,
    safe_log,
)


configure_console_encoding()
load_dotenv()
# messages that Groq's OpenAI-compatible endpoint rejects. Strip it before
# every call.
class GroqLLM(LLM):
    def call(self, messages, *args, **kwargs):
        if isinstance(messages, list):
            cleaned = []
            for m in messages:
                if isinstance(m, dict):
                    m = {k: v for k, v in m.items() if k != "cache_breakpoint"}
                cleaned.append(m)
            messages = cleaned
        return super().call(messages, *args, **kwargs)

# Step 0 - Setup the Brain.
# gpt-oss-120b free tier on Groq caps at 8000 TPM, which this 4-task pipeline
# (with accumulated context) blows past. llama-3.3-70b-versatile sits at 30k
# TPM on the same tier — plenty for the full crew. Swap back if you upgrade.
groq_llm = GroqLLM(
    model="openai/llama-3.3-70b-versatile",
    base_url="https://api.groq.com/openai/v1",
    api_key=os.getenv("GROQ_KEY"),
)

# ══════════════════════════════════════════════════════════════════
#  MCP SERVER CONFIGURATION
# ══════════════════════════════════════════════════════════════════

def get_mcp_server_params() -> StdioServerParameters:
    """
    Configure the mcp-atlassian server connection.

    This tells CrewAI to launch `uvx mcp-atlassian` as a subprocess
    and communicate with it over STDIO (stdin/stdout).

    The MCP server handles:
    - Jira REST API authentication
    - ADF (Atlassian Document Format) → text conversion
    - Pagination for large result sets
    - Error handling and retries
    """
    # Accept either JIRA_USERNAME or JIRA_EMAIL (Atlassian Cloud uses email
    # as the username). Default JIRA_URL to the known workspace if missing.
    jira_username = os.getenv("JIRA_USERNAME") or os.getenv("JIRA_EMAIL", "")
    jira_url = os.getenv("JIRA_URL", "https://manjushakedarisetti.atlassian.net")
    return StdioServerParameters(
        command="uvx",
        args=["mcp-atlassian"],
        env={
            # Pass Jira credentials to the MCP server process
            "JIRA_URL": jira_url,
            "JIRA_USERNAME": jira_username,
            "JIRA_API_TOKEN": os.getenv("JIRA_API_TOKEN", ""),
            # Inherit PATH so `uvx` can find Python/Node
            "PATH": os.environ.get("PATH", ""),
            # Pin python for the uvx-spawned tool
            "UV_PYTHON": "3.12",
        },
    )

# ══════════════════════════════════════════════════════════════════
#  TEMPLATE & ARCHITECTURE LOADERS
# ══════════════════════════════════════════════════════════════════

from output_utils import (
    OUTPUT_DIR,
    get_ticket_output_dir,
    get_ticket_paths,
    parse_jira_ids,
    summarize_ticket_output,
)

PROJECT_ROOT = Path(__file__).resolve().parent
TEMPLATE_DIR = PROJECT_ROOT / "template"
DOCUMENTS_DIR = PROJECT_ROOT / "documents"


def _load_text_file(path: Path, fallback: str = "") -> str:
    if path.exists():
        return path.read_text(encoding="utf-8")
    return fallback


TEST_PLAN_TEMPLATE = _load_text_file(TEMPLATE_DIR / "testplan.md")
JIRA_CSV_TEMPLATE = _load_text_file(TEMPLATE_DIR / "test_cases_jira.csv")
PLAYWRIGHT_ARCHITECTURE = _load_text_file(DOCUMENTS_DIR / "architecture.md")


def _make_playwright_callback(playwright_output_dir: Path, log_fn=print):
    """Build a task callback that writes files into the ticket's framework folder."""

    def _on_playwright_task_complete(output) -> None:
        raw = getattr(output, "raw", None) or str(output)
        written = write_playwright_files(raw, playwright_output_dir)
        scaffold_playwright_framework(playwright_output_dir)
        if written:
            safe_log(f"\n{MSG_PLAYWRIGHT_WROTE.format(count=len(written))}", log_fn)
            for path in written:
                safe_log(f"   - {path}", log_fn)
        else:
            manifest = playwright_output_dir / "_generation_output.md"
            manifest.write_text(raw, encoding="utf-8")
            safe_log(
                f"\n[WARN] {MSG_PLAYWRIGHT_WARN.format(manifest=manifest)}",
                log_fn,
            )

    return _on_playwright_task_complete


# ══════════════════════════════════════════════════════════════════
#  AGENTS
# ══════════════════════════════════════════════════════════════════

def create_agents(mcp_tools: list, ticket_id: str):
    """Create all four agents with MCP tools and return them."""

    # ── Agent 1: Jira Ticket Analyst ──────────────────────────────
    jira_analyst = Agent(
        role="Senior QA Analyst",
        goal=(
            f"Fetch Jira ticket {ticket_id} using the available Jira tools, "
            "then extract ALL testable requirements, acceptance criteria, "
            "edge cases, and risks."
        ),
        backstory=(
            "You are a senior QA analyst with 15+ years of experience. "
            "You have access to Jira through MCP tools. "
            "Your job is to fetch the ticket details and perform "
            "a thorough analysis of what needs to be tested. "
            "You identify functional requirements, acceptance criteria, "
            "edge cases, boundary conditions, and risks. "
            "IMPORTANT: Use the Jira tools to fetch the ticket first, "
            "then analyze what you receive."
        ),
        tools=mcp_tools,  # ← MCP tools injected here!
        llm=groq_llm,
        verbose=True,
        allow_delegation=False,
        max_iter=10,
    )
    # ── Agent 2: Test Plan Writer ─────────────────────────────────
    test_plan_writer = Agent(
        role="Test Plan Documentation Specialist",
        goal=(
            "Create a comprehensive, professional test plan document "
            "following the standard 12-section template."
        ),
        backstory=(
            f"You are a certified ISTQB test planning expert. "
            f"You write detailed test plans that teams can immediately execute. "
            f"You MUST follow this template:\n{TEST_PLAN_TEMPLATE}\n"
            f"Today's date is {datetime.date.today().strftime('%B %d, %Y')}. "
            f"Use professional markdown formatting."
        ),
        llm=groq_llm,
        verbose=True,
        allow_delegation=False,
        max_iter=10,
    )
    # ── Agent 3: Test Case Writer ─────────────────────────────────
    test_case_writer = Agent(
        role="Test Case Design Specialist",
        goal=(
            "Design detailed, executable test cases in Jira/Xray-compatible "
            "CSV format covering positive, negative, edge, and boundary scenarios."
        ),
        backstory=(
            "You are a QA engineer who specializes in test case design for "
            "Jira and Xray. You produce CSV files ready for Xray Test Case "
            "Importer import. Each test case spans multiple CSV rows (one row "
            "per step) grouped by Issue Id. Required columns:\n"
            "Issue Id, Summary, Test Type, Priority, Preconditions, "
            "Step Action, Step Data, Step Expected Result.\n\n"
            "Follow this CSV template exactly:\n"
            f"{JIRA_CSV_TEMPLATE}\n\n"
            "Rules:\n"
            "- Test Type must be 'Manual' for all rows\n"
            "- Issue Id format: TC-001, TC-002, etc.\n"
            "- Priority: P0 (Blocker), P1 (Critical), P2 (Major), P3 (Minor)\n"
            "- Repeat Issue Id, Summary, Test Type, Priority, Preconditions "
            "on every step row for the same test case\n"
            "- Quote fields containing commas\n"
            "- Output ONLY valid CSV — no markdown, no commentary"
        ),
        llm=groq_llm,
        verbose=True,
        allow_delegation=False,
        max_iter=10,
    )

    # ── Agent 4: Playwright Script Generator ──────────────────────
    playwright_coder = Agent(
        role="Playwright Automation Engineer",
        goal=(
            "Generate production-ready Playwright TypeScript files that follow "
            "the Advanced Playwright Framework architecture (Pages → Modules → Tests)."
        ),
        backstory=(
            "You are a senior SDET who writes clean, maintainable Playwright "
            "tests for the Advanced Playwright Framework. You ONLY create "
            "feature-specific files under output/advanced-playwright-framework/.\n\n"
            "You MUST follow this architecture:\n"
            f"{PLAYWRIGHT_ARCHITECTURE}\n\n"
            "Key rules:\n"
            "- Pages: locators as arrow functions, simple actions only\n"
            "- Modules: business workflows using Logger, no direct locators\n"
            "- Tests: import from '../fixtures', use test.step() and tags\n"
            "- Return files using ===FILE: <path>=== / ===END FILE=== delimiters\n"
            "- Generate COMPLETE, runnable TypeScript — no placeholders"
        ),
        llm=groq_llm,
        verbose=True,
        allow_delegation=False,
        max_iter=10,
    )

    return jira_analyst, test_plan_writer, test_case_writer, playwright_coder

# ══════════════════════════════════════════════════════════════════
#  TASKS
# ══════════════════════════════════════════════════════════════════

def create_tasks(
    agents: tuple,
    ticket_id: str,
    paths: dict[str, Path] | None = None,
    log_fn=print,
):
    """Create all four tasks and wire them together."""

    jira_analyst, test_plan_writer, test_case_writer, playwright_coder = agents
    paths = paths or get_ticket_paths(ticket_id)
    on_playwright_complete = _make_playwright_callback(
        paths["playwright_dir"],
        log_fn=log_fn,
    )

    # ── Task 1: Fetch & Analyze Jira Ticket ───────────────────────
    analysis_task = Task(
        description=(
            f"Fetch Jira ticket **{ticket_id}** using the available Jira MCP tools.\n\n"
            "Look for a tool that can get issue details — it might be called "
            "something like 'jira_get_issue' or 'get_issue' or similar.\n\n"
            f"Pass the ticket ID '{ticket_id}' to fetch the full details.\n\n"
            "After fetching, provide a DETAILED analysis:\n"
            "1. Summary of the ticket (what the feature/bug is about)\n"
            "2. ALL testable requirements extracted from the ticket\n"
            "3. Acceptance criteria (explicit and implicit)\n"
            "4. Potential edge cases and boundary conditions\n"
            "5. Risks and dependencies\n"
            "6. Suggested testing types (functional, regression, performance, etc.)\n\n"
            "Be thorough — all other agents depend on your analysis."
        ),
        expected_output=(
            "A detailed analysis report containing: ticket summary, "
            "testable requirements list, acceptance criteria, edge cases, "
            "risks, and recommended testing types."
        ),
        agent=jira_analyst,
    )

    # ── Task 2: Write Test Plan ───────────────────────────────────
    test_plan_task = Task(
        description=(
            f"Based on the Jira ticket analysis, create a COMPLETE test plan "
            f"for {ticket_id}.\n\n"
            "Follow the standard 12-section template EXACTLY. Include:\n"
            "- All 12 sections from the template\n"
            "- High-level test scenarios (NOT detailed test cases)\n"
            "- Realistic risk assessment with 3-5 risks\n"
            "- Proper test schedule with phases\n"
            f"- Use today's date: {datetime.date.today().strftime('%B %d, %Y')}\n\n"
            "Format everything in clean, professional markdown."
        ),
        expected_output=(
            "A complete, professional test plan document in markdown format "
            "following all 12 sections of the template."
        ),
        agent=test_plan_writer,
        context=[analysis_task],
        output_file=str(paths["test_plan"]),
    )
    # ── Task 3: Write Detailed Test Cases (Jira CSV) ──────────────
    test_cases_task = Task(
        description=(
            f"Based on the ticket analysis and test plan, create DETAILED "
            f"test cases for {ticket_id} in Jira/Xray CSV import format.\n\n"
            "Generate at least 12-15 test cases. Each test case uses multiple "
            "CSV rows (one row per step) grouped by the same Issue Id.\n\n"
            "Required CSV columns (header row MUST be included):\n"
            "Issue Id, Summary, Test Type, Priority, Preconditions, "
            "Step Action, Step Data, Step Expected Result\n\n"
            "Follow this template:\n"
            f"{JIRA_CSV_TEMPLATE}\n\n"
            "Cover these categories:\n"
            "- Happy path / positive scenarios (3-4 test cases)\n"
            "- Negative scenarios / invalid inputs (3-4 test cases)\n"
            "- Edge cases / boundary values (2-3 test cases)\n"
            "- UI/UX validations (2-3 test cases)\n"
            "- API validations if applicable (1-2 test cases)\n"
            "- Performance/load considerations (1 test case)\n\n"
            "Rules:\n"
            "- Test Type = 'Manual' on every row\n"
            "- Issue Id format: TC-001, TC-002, ...\n"
            "- Priority: P0, P1, P2, or P3\n"
            "- Quote any field containing commas\n"
            "- Output ONLY raw CSV content — no markdown fences or commentary"
        ),
        expected_output=(
            "A valid Jira/Xray-compatible CSV file with header row and "
            "12-15 test cases (multi-row per test case), ready for import."
        ),
        agent=test_case_writer,
        context=[analysis_task, test_plan_task],
        output_file=str(paths["test_cases"]),
    )

    # ── Task 4: Generate Playwright Framework Files ───────────────
    playwright_task = Task(
        description=(
            f"Based on the test cases, generate Playwright automation files "
            f"for {ticket_id} following the Advanced Playwright Framework.\n\n"
            "ARCHITECTURE (mandatory):\n"
            f"{PLAYWRIGHT_ARCHITECTURE}\n\n"
            "Create these file types as needed for the feature:\n"
            "1. src/pages/<Feature>Page.ts — locators + simple actions\n"
            "2. src/modules/<Feature>Module.ts — business workflows + Logger\n"
            "3. src/tests/<feature>.spec.ts — test specs with tags & test.step()\n"
            "4. src/testdata/<feature>-data.json — test data (if needed)\n"
            "5. src/testdata/<feature>-types.ts — TypeScript types (if needed)\n\n"
            "Tests MUST:\n"
            "- import { test, expect } from '../fixtures'\n"
            "- Use @P0/@P1/@P2, @Smoke, @Regression tags in describe blocks\n"
            "- Use test.step() for each logical step\n"
            "- Cover key positive, negative, and edge scenarios from test cases\n\n"
            "OUTPUT FORMAT (mandatory — one block per file):\n"
            "===FILE: src/pages/ExamplePage.ts===\n"
            "<complete TypeScript file content>\n"
            "===END FILE===\n\n"
            "===FILE: src/modules/ExampleModule.ts===\n"
            "<complete TypeScript file content>\n"
            "===END FILE===\n\n"
            "===FILE: src/tests/example.spec.ts===\n"
            "<complete TypeScript file content>\n"
            "===END FILE===\n\n"
            "Paths are relative to output/advanced-playwright-framework/.\n"
            "No markdown code fences inside file blocks. No placeholders."
        ),
        expected_output=(
            "Multiple complete TypeScript files delimited by ===FILE:=== blocks, "
            "following Pages → Modules → Tests architecture."
        ),
        agent=playwright_coder,
        context=[analysis_task, test_cases_task],
        output_file=str(paths["playwright_manifest"]),
        callback=on_playwright_complete,
    )

    return analysis_task, test_plan_task, test_cases_task, playwright_task

# ══════════════════════════════════════════════════════════════════
#  CREW ORCHESTRATION
# ══════════════════════════════════════════════════════════════════

def run_crew(ticket_id: str, log_fn=None):
    """
    Main function: Connect to Jira MCP → Create Crew → Run Pipeline.

    The MCPServerAdapter handles:
    1. Launching `uvx mcp-atlassian` as a subprocess
    2. Discovering all available Jira tools via MCP protocol
    3. Converting MCP tools to CrewAI-compatible BaseTool instances
    4. Cleaning up the subprocess when done (context manager)
    """
    log = log_fn or print
    ticket_id = ticket_id.strip().upper()
    paths = get_ticket_paths(ticket_id)

    safe_log(f"\n{MSG_TARGET_TICKET.format(ticket_id=ticket_id)}", log)
    safe_log("=" * 60, log)

    # Create per-ticket output directories
    paths["ticket_dir"].mkdir(parents=True, exist_ok=True)
    scaffold_playwright_framework(paths["playwright_dir"])

    # ── Connect to Jira MCP Server ────────────────────────────────
    server_params = get_mcp_server_params()

    safe_log(MSG_CONNECTING, log)

    with MCPServerAdapter(server_params, connect_timeout=60) as mcp_tools:
        # Show discovered tools
        tool_names = [t.name for t in mcp_tools]
        safe_log(MSG_CONNECTED.format(count=len(mcp_tools)), log)
        for name in tool_names:
            safe_log(f"   - {name}", log)
        safe_log("", log)

        # Groq free tier caps `gpt-oss-120b` at 8000 TPM. mcp-atlassian
        # exposes ~49 tools — every tool schema is added to the system
        # prompt and easily blows the budget. Filter to just what Agent 1
        # actually needs: read a Jira issue.
        ALLOWED = {"jira_get_issue", "jira_search"}
        filtered_tools = [t for t in mcp_tools if t.name in ALLOWED]
        safe_log(
            MSG_USING_TOOLS.format(
                count=len(filtered_tools),
                tools=[t.name for t in filtered_tools],
            ),
            log,
        )

        # ── Create Agents (inject MCP tools into Agent 1) ─────────
        agents = create_agents(filtered_tools, ticket_id)

        # ── Create Tasks (wired sequentially) ─────────────────────
        tasks = create_tasks(agents, ticket_id, paths, log_fn=log)

        # ── Assemble the Crew ─────────────────────────────────────
        crew = Crew(
            agents=list(agents),
            tasks=list(tasks),
            process=Process.sequential,
            verbose=True,
            max_rpm=4,  # Rate limit for Groq free tier
        )

        # ── Run! ──────────────────────────────────────────────────
        safe_log(f"\n{MSG_STARTING.format(ticket_id=ticket_id)}", log)
        safe_log("=" * 60, log)

        result = crew.kickoff()

        safe_log("\n" + "=" * 60, log)
        safe_log(MSG_COMPLETE, log)
        safe_log("=" * 60, log)
        summary = summarize_ticket_output(ticket_id)
        safe_log(f"\n{MSG_OUTPUT_DIR.format(path=summary['ticket_dir'])}", log)
        safe_log("   - test_plan.md", log)
        safe_log("   - test_cases.csv", log)
        safe_log("   - advanced-playwright-framework/src/", log)
        safe_log("", log)

        return {"result": result, "summary": summary}


def run_crew_batch(ticket_ids: list[str], log_fn=None) -> list[dict]:
    """Run the pipeline sequentially for multiple Jira ticket IDs."""
    log = log_fn or print
    results: list[dict] = []
    seen: set[str] = set()
    ids: list[str] = []

    for item in ticket_ids:
        for tid in parse_jira_ids(item):
            if tid not in seen:
                seen.add(tid)
                ids.append(tid)

    for index, ticket_id in enumerate(ids, start=1):
        safe_log(f"\n{'#' * 60}", log)
        safe_log(f"# Batch {index}/{len(ids)} - {ticket_id}", log)
        safe_log(f"{'#' * 60}", log)
        results.append(run_crew(ticket_id, log_fn=log_fn))

    return results