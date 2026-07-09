"""
Entry point for the CrewAI + Jira MCP QA Pipeline.
Usage:
  python main.py QA-13
  python main.py QA-13 QA-14 QA-15

Outputs (per ticket):
  output/<TICKET_ID>/test_plan.md
  output/<TICKET_ID>/test_cases.csv
  output/<TICKET_ID>/advanced-playwright-framework/src/{pages,modules,tests,testdata}/

Web UI:
  python -u ui/app.py
  (or double-click ui/start-ui.bat)
  Opens at http://127.0.0.1:8765
"""

import sys
from dotenv import load_dotenv
load_dotenv()

from crew import parse_jira_ids, run_crew, run_crew_batch


if __name__ == "__main__":
    if len(sys.argv) > 1:
        ticket_ids = parse_jira_ids(" ".join(sys.argv[1:]))
    else:
        ticket_ids = ["QA-13"]

    if len(ticket_ids) == 1:
        run_crew(ticket_ids[0])
    else:
        run_crew_batch(ticket_ids)