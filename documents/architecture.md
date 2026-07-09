# Advanced Playwright Framework — Agent Output Architecture

Agent 4 (Playwright Coder) MUST generate files only under `output/advanced-playwright-framework/`
following this structure. The pipeline auto-scaffolds base framework files
(fixtures, utils, config, package.json, playwright.config.ts) — Agent 4 must
ONLY create feature-specific artifacts in pages/, modules/, tests/, testdata/.

## Output root

```
output/advanced-playwright-framework/
└── src/
    ├── pages/           # Page Object classes (locators + simple actions only)
    ├── modules/       # Business-logic orchestration classes
    ├── tests/         # Playwright spec files
    └── testdata/      # JSON test data + TypeScript types (when needed)
```

## Layer rules

### Layer 1 — Pages (`src/pages/<Feature>Page.ts`)

- One class per page/screen.
- Locators as arrow functions: `submitBtn = () => this.page.locator('[data-testid="submit"]');`
- Simple UI actions only: navigate, click, fill, getText.
- Inline assertions allowed via `expect()` helper methods (e.g. `expectSubmitVisible()`).
- For `textContent()` return types, use `(await locator.textContent()) || ''`.
- NO business workflows, NO cross-page orchestration.

### Layer 2 — Modules (`src/modules/<Feature>Module.ts`)

- Orchestrate multi-step workflows using Page classes.
- Use `Logger` from `../utils/Logger` for step logging.
- Methods like `doLogin()`, `completeCheckout()`, `verifySuccess()`.
- NO direct `page.locator()` calls — delegate to Page classes.

### Layer 3 — Tests (`src/tests/<feature>.spec.ts`)

- Import from `../fixtures` (NOT `@playwright/test` directly):
  `import { test, expect } from '../fixtures';`
- Use `test.describe()` with tags: `@P0`, `@P1`, `@P2`, `@Smoke`, `@Regression`.
- Use `test.step()` for every logical step (required for TTA reporter).
- Instantiate Modules in `beforeEach` or use fixture-injected page objects.
- Group scenarios: positive, negative, edge cases.

### Test data (`src/testdata/`)

- `<feature>-data.json` for test inputs.
- `<feature>-types.ts` for TypeScript interfaces when JSON is used.

## Required code patterns

**Page example:**
```typescript
import { expect, Page } from '@playwright/test';

export class LoginPage {
    constructor(private page: Page) {}

    usernameInput = () => this.page.locator('#username');
    async enterUsername(value: string): Promise<void> {
        await this.usernameInput().fill(value);
    }
}
```

**Module example:**
```typescript
import { Page } from '@playwright/test';
import { LoginPage } from '../pages/LoginPage';
import { Logger } from '../utils/Logger';

export class LoginModule {
    private loginPage: LoginPage;
    private logger: Logger;

    constructor(page: Page) {
        this.loginPage = new LoginPage(page);
        this.logger = Logger.create('LoginModule');
    }

    async doLogin(username: string, password: string): Promise<void> {
        this.logger.step(1, 'Navigate to login');
        await this.loginPage.navigate();
        await this.loginPage.enterUsername(username);
        await this.loginPage.enterPassword(password);
        await this.loginPage.clickLogin();
    }
}
```

**Spec example:**
```typescript
import { test, expect } from '../fixtures';
import { LoginModule } from '../modules/LoginModule';

test.describe('@P1 @Regression @Login Login Feature', () => {
    let loginModule: LoginModule;

    test.beforeEach(async ({ page }) => {
        loginModule = new LoginModule(page);
    });

    test('@P0 @Smoke should login successfully', async ({ page }) => {
        await test.step('Login with valid credentials', async () => {
            await loginModule.doLogin('user@example.com', 'password');
            expect(page.url()).toContain('/home');
        });
    });
});
```

## File naming

| Artifact | Pattern | Example |
|----------|---------|---------|
| Page | `<Feature>Page.ts` | `CuraLoginPage.ts` |
| Module | `<Feature>Module.ts` | `CuraAppointmentModule.ts` |
| Spec | `<feature>.spec.ts` or `tc###-<slug>.spec.ts` | `login.spec.ts` |
| Test data | `<feature>-data.json` | `cura-data.json` |
| Types | `<feature>-types.ts` | `cura-types.ts` |

## Agent output format (mandatory)

Return each file using this exact delimiter so the pipeline can write them to disk:

```
===FILE: src/pages/LoginPage.ts===
<file content here — no markdown fences>
===END FILE===

===FILE: src/modules/LoginModule.ts===
<file content here>
===END FILE===

===FILE: src/tests/login.spec.ts===
<file content here>
===END FILE===
```

Rules:
- One `===FILE: <relative-path>===` block per file.
- Paths are relative to `output/advanced-playwright-framework/`.
- No markdown code fences inside file blocks.
- Generate COMPLETE, runnable TypeScript — no placeholders or TODOs.
