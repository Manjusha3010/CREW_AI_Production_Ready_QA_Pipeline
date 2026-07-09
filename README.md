# CrewAI Jira QA Pipeline

Generate QA artifacts from Jira tickets using CrewAI + Jira MCP.

This project takes one or more Jira IDs and produces:
- `test_plan.md` (structured test plan)
- `test_cases.csv` (Jira/Xray-compatible test cases)
- Playwright framework files under `advanced-playwright-framework/src/`

It also includes a lightweight local web UI for batch execution.

---

## Live Demo (Option 1)

This project is deployed on Vercel as a static documentation/demo UI:

- [https://crew-ai-production-ready-qa-pipeline-d6dwvo4bw.vercel.app](https://crew-ai-production-ready-qa-pipeline-d6dwvo4bw.vercel.app)
- Alias: [https://crew-ai-production-ready-qa-pipelin.vercel.app](https://crew-ai-production-ready-qa-pipelin.vercel.app)

Note:
- This Vercel app is the docs/demo frontend (Option 1).
- Full CrewAI + Jira execution still runs locally via Python.

---

## Super Simple File Guide

If you are new, read this first:

- `main.py`
  - The starter file.
  - You run this from terminal (`python main.py QA-14`).
  - It sends ticket IDs to `crew.py`.

- `crew.py`
  - The brain of the pipeline.
  - Defines 4 agents (Jira analysis, test plan, test cases, Playwright code).
  - Runs tasks in sequence and writes outputs per ticket.

- `playwright_output_parser.py`
  - Takes Agent 4 text output and turns it into real files.
  - Writes files into `output/<TICKET_ID>/advanced-playwright-framework/`.
  - Adds base framework files (fixtures/config/utils/package files) so tests can run.

- `output_utils.py`
  - Keeps all output paths organized.
  - Builds paths like `test_plan.md`, `test_cases.csv`, and Playwright folder.
  - Creates simple output summaries for CLI/UI.

- `console_utils.py`
  - Safe logging helper (especially for Windows terminal).
  - Prevents Unicode/emoji print crashes.
  - Provides standard log messages used in `crew.py`.

---

## What This Project Does

From `crew.py` onward, the flow is:

1. **Jira Analyst agent**
   - Fetches Jira issue details via MCP (`mcp-atlassian`)
   - Extracts requirements, acceptance criteria, risks

2. **Test Plan Writer agent**
   - Generates a markdown plan using the template in `template/testplan.md`

3. **Test Case Writer agent**
   - Generates Jira/Xray importable CSV using `template/test_cases_jira.csv`

4. **Playwright Coder agent**
   - Generates framework-aligned Page/Module/Test/TestData files
   - Output is parsed and written into output framework folders

5. **Framework scaffold step**
   - Adds base support files (fixtures/config/utils/package/playwright config)
   - Ensures generated code is runnable/type-checkable in output folders

---

## Project Structure

```text
Chapter_15_CREW_AI_Production_QA_Pipeline/
├── crew.py                          # Main CrewAI pipeline (agents + tasks + orchestration)
├── main.py                          # CLI entrypoint
├── playwright_output_parser.py      # Parses Agent 4 file blocks and writes files
├── output_utils.py                  # Output folder helpers
├── console_utils.py                 # Windows-safe logging
├── template/
│   ├── testplan.md
│   ├── test_cases_jira.csv
│   └── advanced-playwright-framework/
│       ├── package.json
│       ├── playwright.config.ts
│       └── src/{fixtures,config,utils}/...
├── documents/
│   └── architecture.md              # Rules for Playwright output structure
├── ui/
│   ├── app.py                       # Local web server UI
│   ├── index.html                   # UI page
│   └── start-ui.bat                 # Windows launcher
└── output/
    └── <TICKET_ID>/
        ├── test_plan.md
        ├── test_cases.csv
        └── advanced-playwright-framework/
            └── src/{pages,modules,tests,testdata}/...
```

---

## Prerequisites

- **Python** 3.11+ (3.12 recommended)
- **Node.js** 18+
- **npm**
- Jira Cloud access + API token
- Groq API key
- `uvx` available (used to run `mcp-atlassian`)

---

## 1) Setup (First Time)

### A. Create and activate Python virtual environment

Windows (PowerShell):

```powershell
cd d:\manjusha\AITester2xBlueprint\Chapter_15_CREW_AI_Production_QA_Pipeline
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### B. Install Python dependencies

```powershell
pip install crewai crewai-tools python-dotenv mcp
```

> If your project already has these installed in `.venv`, you can skip.

### C. Configure environment variables

Create/update `.env` in project root with **your own values**:

```env
GROQ_KEY=your_groq_api_key
JIRA_URL=https://your-company.atlassian.net
JIRA_EMAIL=your-jira-email
JIRA_API_TOKEN=your-jira-api-token
CREWAI_TRACING_ENABLED=true
```

Do **not** commit secrets.

---

## 2) Run From CLI

Single ticket:

```powershell
python main.py QA-14
```

Multiple tickets:

```powershell
python main.py QA-13 QA-14 QA-15
```

Outputs are generated per ticket under:

```text
output/<TICKET_ID>/
```

---

## 3) Run From UI (Batch Friendly)

Start UI:

```powershell
python -u ui/app.py
```

or double-click:

```text
ui/start-ui.bat
```

Open browser:

- `http://127.0.0.1:8765`

Notes:
- Keep the terminal window open while UI is running.
- First pipeline run may take longer due to lazy loading/imports.

---

## 4) Output Explained

For each ticket (example `QA-14`):

```text
output/QA-14/
├── test_plan.md
├── test_cases.csv
└── advanced-playwright-framework/
    ├── package.json
    ├── playwright.config.ts
    ├── tsconfig.json
    ├── .env.example
    └── src/
        ├── fixtures/
        ├── config/
        ├── utils/
        ├── pages/
        ├── modules/
        ├── tests/
        └── testdata/
```

---

## 5) Run Generated Playwright Tests

```powershell
cd output/QA-14/advanced-playwright-framework
npm install
npx playwright install chromium
```

Set runtime `.env` (inside this folder):

```env
BASE_URL=https://your-app-url
TEST_USERNAME=your-test-user
TEST_PASSWORD=your-test-password
```

Run tests:

```powershell
npx playwright test --project=chromium
```

Headed mode for login file:

```powershell
npx playwright test src/tests/login.spec.ts --project=chromium --headed --workers=1
```

View report:

```powershell
npx playwright show-report
```

---

## 6) How Agent 4 Output Is Parsed

The Playwright agent returns file blocks in this format:

```text
===FILE: src/pages/LoginPage.ts===
<content>
===END FILE===
```

`playwright_output_parser.py`:
- extracts these blocks
- writes them under `output/<TICKET_ID>/advanced-playwright-framework/`
- scaffolds missing framework base files from `template/advanced-playwright-framework/`

---

## 7) Troubleshooting

### UI not opening
- Use `ui/start-ui.bat`
- Check terminal for chosen port (default `8765`)
- Keep terminal open

### UnicodeEncodeError on Windows console
- Project uses `console_utils.py` + UTF-8 console handling
- If needed, run in terminal with UTF-8 (`chcp 65001`)

### Playwright tests fail with missing selectors
- Generated tests are based on ticket intent and may need locator alignment
- Update page object selectors in `src/pages/*.ts`

### `npm install` every run?
- No. Run once per output folder unless dependencies change or `node_modules` is removed.

### Jira MCP connection issues
- Verify `JIRA_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`
- Ensure network allows Atlassian access

---

## 8) New Team Member Quick Start

```powershell
# 1) Setup env once
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install crewai crewai-tools python-dotenv mcp

# 2) Configure root .env
# (GROQ_KEY, JIRA_URL, JIRA_EMAIL, JIRA_API_TOKEN)

# 3) Generate artifacts
python main.py QA-14

# 4) Run generated tests
cd output/QA-14/advanced-playwright-framework
npm install
npx playwright install chromium
npx playwright test src/tests/login.spec.ts --project=chromium --headed --workers=1
```

---

## 9) Important Files to Read First

- `crew.py`
- `main.py`
- `documents/architecture.md`
- `playwright_output_parser.py`
- `ui/app.py`

These files explain nearly the full lifecycle: generate -> parse -> scaffold -> run.
