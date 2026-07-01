import { expect, test } from '@playwright/test';

test.describe('workbench smoke', () => {
  test('opens the main workbench page', async ({ page }) => {
    await page.goto('/');

    await expect(page).toHaveTitle(/AI 信息获取与整合工作台/);
    await expect(page.getByRole('heading', { name: /AI 信息获取与整合工作台/ })).toBeVisible();
  });
});
