import { test, expect } from '@playwright/test';

const baseURL = process.env.NEWS_FROM_AI_BASE_URL || 'http://127.0.0.1:8765';

test.describe('v0.19 presentation handoff browser acceptance', () => {
  test('presentation page exposes handoff controls and stale-safe export affordances', async ({ page }) => {
    await page.goto(`${baseURL}/presentation`);
    await page.getByRole('button', { name: /素材资产/ }).click();

    await expect(page.getByRole('heading', { name: /演示策划包/ })).toBeVisible();
    await expect(page.getByRole('button', { name: /生成资产清单/ })).toBeVisible();
    await expect(page.getByRole('button', { name: /导出 Asset Manifest/ })).toBeVisible();
    await expect(page.getByRole('button', { name: /导出 Handoff/ })).toBeVisible();
  });

  test('handoff export calls revision-protected API and surfaces output file names', async ({ page }) => {
    await page.route('**/api/presentation/state', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ status: 'ready', revision: 3 }),
      });
    });
    await page.route('**/api/presentation/pack', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          pack_id: 'pp-test',
          slides: [{ slide_id: 's1', title: 'Test slide', slide_type: 'cover', blocks: [] }],
          intent: { audience: 'general', goal: 'inform' },
          narrative: { core_message: 'Test message' },
          trace: { method: 'rule' },
        }),
      });
    });
    await page.route('**/api/presentation/assets', async (route) => {
      if (route.request().method() === 'GET') {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            pack_id: 'pp-test',
            revision: 3,
            status: 'suggested',
            assets: [
              {
                asset_id: 'a1',
                slide_id: 's1',
                asset_type: 'image',
                title: 'Hero',
                status: 'accepted',
                prompt: 'hero visual',
              },
            ],
          }),
        });
        return;
      }
      await route.fallback();
    });

    let exportPayload: unknown = null;
    await page.route('**/api/presentation/export/handoff', async (route) => {
      exportPayload = route.request().postDataJSON();
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          file_name: 'presentation_handoff.r3.json',
          markdown_file_name: 'presentation_handoff.r3.md',
          pack_id: 'pp-test',
          revision: 3,
          handoff: { version: 'presentation_handoff.v1', pack_id: 'pp-test', revision: 3 },
        }),
      });
    });

    await page.goto(`${baseURL}/presentation`);
    await page.getByRole('button', { name: /素材资产/ }).click();
    await page.getByRole('button', { name: /导出 Handoff/ }).click();

    expect(exportPayload).toEqual({ expected_revision: 3 });
    await expect(page.locator('#handoffMeta')).toContainText('presentation_handoff.r3.json');
    await expect(page.locator('#handoffMeta')).toContainText('presentation_handoff.r3.md');
  });
});
