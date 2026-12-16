import { expect, test } from '@playwright/test';
import { MONDAY_MIDDAY, overflow, watchErrors } from './helpers.js';

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(MONDAY_MIDDAY);
});

// ---------- buckets ----------
test('Risk opens on the plan’s buckets: a bar against its cap, a verdict and one number each', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/portfolio/risk');
  const card = page.getByTestId('caps');
  await expect(card.locator('.card-head')).toHaveText('Buckets against their caps1 over its capSample flight plan');
  const rows = card.getByTestId('cap-buckets').locator('.cap-row');
  await expect(rows).toHaveCount(4);
  await expect(rows.nth(0).locator('> summary')).toHaveText('Index funds83.7%target 80%Inside');
  await expect(rows.nth(2).locator('> summary')).toHaveText('Breakthrough names12.4%cap 10%Over its cap');
  await expect(rows.nth(2)).toHaveAttribute('data-status', 'over');
  await expect(rows.nth(0).locator('.cap-bar i')).toHaveCount(3);
  await expect(rows.nth(1).locator('.cap-tick:not(.target)')).toHaveCount(1);
  await expect(rows.nth(0).locator('.cap-tick.target')).toHaveCount(1);
  await expect(card.locator('.cap-more:visible')).toHaveCount(0);
  await expect(card.locator('.cap-line:visible')).toHaveCount(0);

  const bar = await rows.nth(2).locator('.cap-bar').boundingBox();
  const tick = await rows.nth(2).locator('.cap-tick').boundingBox();
  expect(bar.x + bar.width).toBeGreaterThan(tick.x + tick.width);
  const inside = await rows.nth(1).locator('.cap-bar').boundingBox();
  const cap = await rows.nth(1).locator('.cap-tick').boundingBox();
  expect(inside.x + inside.width).toBeLessThan(cap.x);

  await rows.nth(2).locator('> summary').click();
  await expect(rows.nth(2).locator('.cap-more')).toContainText('No new money.');
  await expect(rows.nth(2).locator('tbody tr')).toHaveText(['ACME12.4%$2,022']);
  const kpis = await page.getByTestId('risk-kpis').boundingBox();
  const box = await card.boundingBox();
  expect(box.y).toBeLessThan(kpis.y);
  expect(errors).toEqual([]);
});

test('a bar piece names its holding on hover', async ({ page }) => {
  test.skip((page.viewportSize()?.width || 0) < 600, 'hover is a pointer habit');
  await page.goto('/portfolio/risk');
  await page.getByTestId('cap-buckets').locator('[data-bucket="funds"] .cap-bar i').nth(1).hover();
  await expect(page.locator('.tip')).toContainText('VXUS');
  await expect(page.locator('.tip')).toContainText('13.0%');
});

// ---------- alerts and the wash guard ----------
test('each alert is a name, a status and its share against the cap, with the sentence behind a tap', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/portfolio/risk');
  const alerts = page.getByTestId('cap-alerts').locator('.ns-row');
  await expect(alerts).toHaveCount(4);
  await expect(alerts.nth(0).locator('> summary')).toHaveText('ACMEIts own cap · 12.4% against 8%Act');
  await expect(alerts.nth(1).locator('> summary')).toHaveText('Breakthrough namesBucket cap · 12.4% against 10%Watch');
  await expect(alerts.nth(3).locator('> summary')).toHaveText('NOVAOne-company cap · 3.0% against 6%Inside');
  await expect(alerts.nth(0).locator('.cap-line')).toBeHidden();
  await alerts.nth(0).locator('> summary').click();
  await expect(alerts.nth(0).locator('.cap-line')).toHaveText('ACME is 12.4% of the account, past 10%. Trim it back to 8%, about $718.');

  const guard = page.getByTestId('wash-guard');
  await expect(guard).toHaveCount(1);
  await expect(guard.locator('> summary')).toHaveText('No ACME buys until Dec 425 days left');
  await expect(guard.locator('.cap-line')).toBeHidden();
  await guard.locator('> summary').click();
  await expect(guard.locator('.cap-line')).toHaveText('No ACME buy in any account, the HSA included, until Dec 4: it would wash the $310 loss from Nov 3.');
  const o = await overflow(page);
  expect(o.scroll).toBeLessThanOrEqual(o.view);
  expect(errors).toEqual([]);
});

test('with everything inside, the card says so and draws the alerts the desk sent', async ({ page }) => {
  await page.goto('/portfolio/risk?scenario=calm');
  const card = page.getByTestId('caps');
  await expect(card.locator('.card-head')).toHaveText('Buckets against their capsAll insideSample flight plan');
  await expect(card.getByTestId('cap-alerts').locator('.ns-row')).toHaveCount(3);
  await expect(card.locator('.chip.watch, .chip.act')).toHaveCount(0);
  await expect(card.getByTestId('wash-guard')).toHaveCount(0);
});

test('no plan means no buckets card; a plan with no holdings says why and keeps the guard', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/portfolio/risk?scenario=fresh');
  await expect(page.getByRole('heading', { level: 1, name: 'Risk' })).toBeVisible();
  await expect(page.getByTestId('caps')).toHaveCount(0);
  await page.goto('/portfolio/risk?scenario=unheld');
  const card = page.getByTestId('caps');
  await expect(card.locator('.empty-hint')).toHaveText('No holdings are loaded yet, so the buckets have nothing to measure.');
  await expect(card.getByTestId('cap-buckets')).toHaveCount(0);
  await expect(card.getByTestId('wash-guard')).toHaveCount(1);
  expect(errors).toEqual([]);
});
