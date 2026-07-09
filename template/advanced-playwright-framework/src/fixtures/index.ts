import { test as base, expect } from '@playwright/test';

/**
 * Minimal fixtures entry point for agent-generated tests.
 * Re-exports Playwright test/expect so specs can use:
 *   import { test, expect } from '../fixtures';
 */
export const test = base;
export { expect };
