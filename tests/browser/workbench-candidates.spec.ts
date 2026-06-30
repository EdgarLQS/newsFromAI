import { test, expect } from '@playwright/test';

test.describe('workbench candidates', () => {
  test('loads candidates even when status artifacts use an older shape', async ({ page }) => {
    await page.route('**/api/status', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          date: '2026-06-30',
          task: { status: 'idle', progress_percent: 0 },
          artifacts: { has_curate: true, has_localized: true },
          stages: {},
        }),
      });
    });
    await page.route('**/api/settings/config', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ llm: { model: 'test-model' } }),
      });
    });
    await page.route('**/api/selection/candidates', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          status: 'ok',
          candidate_revision: 'sha256:test',
          categories: {
            llm: {
              name: '大模型',
              items: [
                {
                  id: 'llm-001',
                  title: 'Gemini 个性化 AI 图像生成现面向美国用户免费开放',
                  summary: 'Google 正在扩展 Gemini 的个性化图像生成能力。',
                  source_name: 'TechCrunch AI',
                  source_id: 'techcrunch-ai',
                  source_type: 'rss',
                  source_tier: 'core',
                  url: 'https://example.com/gemini',
                  priority_label: 'high',
                  event_status: 'new_event',
                  multi_sources: [],
                  interest_level: 'medium',
                  interest_score: 3,
                  interest_tags: ['Gemini'],
                  lang: 'zh',
                },
              ],
            },
          },
          items: [],
        }),
      });
    });

    await page.goto('/');

    await expect(page.locator('.candidate-item')).toHaveCount(1);
    await expect(page.locator('#candidateCount')).toContainText('1/1');
    await expect(page.getByText('Gemini 个性化 AI 图像生成现面向美国用户免费开放')).toBeVisible();
  });

  test('shows an empty synthesis preview when no pack has been built', async ({ page }) => {
    await page.route('**/api/status', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          date: '2026-06-30',
          task: { status: 'idle', progress_percent: 0 },
          artifacts: { candidate_json: true, localized_candidate_json: true, selected_json: true },
          stages: {},
        }),
      });
    });
    await page.route('**/api/settings/config', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ llm: { model: 'test-model' } }),
      });
    });
    await page.route('**/api/selection/candidates', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ status: 'ok', candidate_revision: 'sha256:test', categories: {}, items: [] }),
      });
    });
    await page.route('**/api/synthesis/pack', async (route) => {
      await route.fulfill({
        status: 404,
        contentType: 'application/json',
        body: JSON.stringify({ error: '无信息整合包，请先生成' }),
      });
    });

    await page.goto('/');
    await page.getByText('整合预览').click();

    await expect(page.getByText('暂无信息整合包')).toBeVisible();
    await expect(page.getByText('加载整合包失败')).toHaveCount(0);
  });

  test('real missing synthesis endpoint returns an empty preview instead of an error', async ({ page }) => {
    await page.goto('/');
    await page.getByText('整合预览').click();

    await expect(page.getByText('暂无信息整合包')).toBeVisible();
    await expect(page.getByText('加载整合包失败')).toHaveCount(0);
  });
});
