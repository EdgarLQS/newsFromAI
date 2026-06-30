import { test, expect } from '@playwright/test';

test.describe('/presentation v0.18 acceptance', () => {
  test('presentation page exposes asset workflow controls', async ({ page }) => {
    const consoleErrors: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });

    await page.goto('/presentation');
    await expect(page.getByText('演示策划包')).toBeVisible();
    await expect(page.locator('#btnReplan')).toBeVisible();
    await expect(page.locator('#btnSave')).toBeVisible();
    await expect(page.locator('#btnValidate')).toBeVisible();
    await expect(page.locator('#btnFinalize')).toBeVisible();
    await expect(page.locator('#btnExportMd')).toBeAttached();
    await expect(page.getByRole('button', { name: /素材资产/ })).toBeVisible();
    await expect(page.locator('#btnPlanAssets')).toBeAttached();
    await expect(page.locator('#btnSaveAssets')).toBeAttached();
    await expect(page.locator('#btnExportAssetManifest')).toBeAttached();
    expect(consoleErrors).toEqual([]);
  });

  test('asset API requires revision protection', async ({ request }) => {
    const response = await request.post('/api/presentation/assets/plan', {
      data: {},
    });
    expect([409, 422]).toContain(response.status());
    if (response.status() === 422) {
      const payload = await response.json();
      expect(String(payload.error)).toContain('expected_revision');
    }
  });
});
