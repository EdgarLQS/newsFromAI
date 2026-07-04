import { expect, test } from '@playwright/test';

test.describe('workbench smoke', () => {
  test('opens the main workbench page', async ({ page }) => {
    await page.goto('/');

    await expect(page).toHaveTitle(/AI 信息获取与整合工作台/);
    await expect(page.getByRole('heading', { name: /AI 信息获取与整合工作台/ })).toBeVisible();
  });

  test('presentation actions refresh and download json', async ({ page }) => {
    let liveRequests = 0;
    await page.route('**/api/synthesis/live', async (route) => {
      liveRequests += 1;
      await route.fulfill({
        contentType: 'application/json',
        body: JSON.stringify({
          business_date: '2026-07-03',
          status: 'open',
          version: 1,
          synthesis_status: 'ready',
          confirmed: 1,
          items: 1,
          topics: [{
            cluster_id: 'cluster-1',
            title: 'Test topic',
            items: [{
              id: 'item-1',
              title: 'Test article',
              url: 'https://example.com/article',
              source_name: 'Example',
              summary: 'Test summary',
              tags: ['AI'],
            }],
          }],
        }),
      });
    });
    await page.route('**/api/synthesis/version', (route) => route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ version: 1, synthesis_status: 'ready' }),
    }));
    await page.route('**/api/synthesis/export', (route) => route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify([{
        title: '测试标题',
        url: 'https://example.com/article',
        source: 'Example',
        summary: '这是一段用于测试导出的中文摘要内容，说明新闻事实背景影响和后续观察重点，适合直接播报给听众。',
        publishedAt: '2026-07-03',
      }]),
    }));

    await page.goto('/presentation');
    await expect(page.locator('#presentationRoot h1')).toContainText('AI 新闻报告');
    const originalLink = page.getByRole('link', { name: '原文链接 ↗' });
    await expect(originalLink).toBeVisible();
    await expect(originalLink).toHaveAttribute('href', 'https://example.com/article');
    await expect(originalLink).toHaveAttribute('target', '_blank');
    await expect(originalLink).toHaveAttribute('rel', 'noopener noreferrer');
    await page.getByRole('button', { name: /刷新新闻事实/ }).click();
    await expect.poll(() => liveRequests).toBeGreaterThan(1);

    const downloadPromise = page.waitForEvent('download');
    await page.getByRole('button', { name: /下载 JSON/ }).click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toBe('ai-news-report-2026-07-03.json');
  });
});
