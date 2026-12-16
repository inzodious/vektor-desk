import { expect, test } from '@playwright/test';
import { MONDAY_MIDDAY, overflow, watchErrors } from './helpers.js';

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(MONDAY_MIDDAY);
});

// ---------- at rest ----------
test('the flight plan paths card states where he stands, his balance and the share of the way', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/portfolio');
  const card = page.getByTestId('fi-plan');
  await expect(card).toHaveAttribute('data-state', 'ok');
  await expect(card.locator('.card-head')).toHaveText('Flight plan pathsHistory returnsSample flight plan');
  await expect(card.locator('[data-fpl="line"]')).toHaveText('Where you standTracking The spending plan, $16.3K vs $16.1K');
  await expect(card.locator('[data-fpl="balance"]')).toHaveText('Your balance$16,308As of Nov 9');
  await expect(card.locator('[data-fpl="progress"]')).toHaveText('Of the way2.3%to $700K by age 45');
  await expect(card.getByRole('img', { name: 'Your balance against the plan’s 5 lines' })).toBeVisible();
  await expect(card.locator('svg path.mark')).toHaveCount(8);
  await expect(card.locator('svg text', { hasText: /^You$/ })).toHaveCount(1);
  const fi = await page.getByTestId('fi-path').boundingBox();
  const box = await card.boundingBox();
  expect(box.y).toBeLessThan(fi.y);
  await expect(card.locator('.cap-line:visible')).toHaveCount(0);
  await expect(card.locator('.about-body:visible')).toHaveCount(0);
  const o = await overflow(page);
  expect(o.scroll).toBeLessThanOrEqual(o.view);
  expect(errors).toEqual([]);
});

// ---------- the scenarios ----------
test('each scenario is a name and the age it reaches FI, with its words behind a tap', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/portfolio');
  const card = page.getByTestId('fi-plan');
  const rows = card.getByTestId('fpl-scenarios').locator('.ns-row');
  await expect(rows).toHaveCount(5);
  await expect(rows.nth(0).locator('> summary')).toHaveText('A · Keep going as isFI at age 52');
  await expect(rows.nth(1).locator('> summary')).toHaveText('B · The spending planYour lineFI at age 48.5');
  await expect(card.locator('[data-base="yes"]')).toHaveCount(1);
  await rows.nth(1).locator('> summary').click();
  await expect(rows.nth(1).locator('.cap-line')).toHaveText('Cut spending to the plan and invest the difference. Half of the paths arrive between ages 47 and 50.5. Odds: 1% by age 45, 71% by age 50.');

  const rerun = card.getByTestId('fpl-rerun');
  await expect(rerun.locator('> summary')).toHaveText('This month’s re-runAt $880 a month held steady: $700.0K at age 48.8 (history case)');
  await rerun.locator('> summary').click();
  await expect(rerun).toContainText('One week of deposits is a thin read; it firms up after Dec 1.');
  await card.getByTestId('fpl-about').locator('> summary').click();
  await expect(card.getByTestId('fpl-about').locator('li')).toHaveCount(3);

  await card.getByRole('button', { name: 'Table view' }).click();
  await expect(card.getByRole('columnheader', { name: 'Your balance' })).toBeVisible();
  await expect(card.getByRole('columnheader', { name: 'The spending plan, low 1 in 10' })).toBeVisible();
  const o = await overflow(page);
  expect(o.scroll).toBeLessThanOrEqual(o.view);
  expect(errors).toEqual([]);
});

test('hovering the chart reads the lines on that date', async ({ page }) => {
  test.skip((page.viewportSize()?.width || 0) < 600, 'hover is a pointer habit');
  await page.goto('/portfolio');
  const card = page.getByTestId('fi-plan');
  const hit = card.locator('svg rect.hit');
  await hit.scrollIntoViewIfNeeded();
  const box = await hit.boundingBox();
  await page.mouse.move(box.x + box.width - 2, box.y + box.height / 2);
  await expect(page.locator('.tip')).toContainText('Jan 2036');
  await expect(page.locator('.tip')).toContainText('Everything at once');
  await expect(page.locator('.tip')).not.toContainText('Your balance');
});

// ---------- before the lines begin, and with no plan ----------
test('before the plan’s lines begin the card says why; with no plan it does not show', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/portfolio?scenario=early');
  const card = page.getByTestId('fi-plan');
  await expect(card.locator('[data-fpl="line"]')).toHaveText('Where you standThe plan’s lines begin on Jan 8, with the first planned deposit.');
  await expect(card.locator('svg text', { hasText: /^You$/ })).toHaveCount(0);
  await expect(card.locator('svg path.mark')).toHaveCount(8);
  await page.goto('/portfolio?scenario=unheld');
  await expect(page.getByTestId('fi-plan')).toHaveAttribute('data-state', 'not_ready');
  await expect(page.getByTestId('fi-plan').locator('[data-fpl="line"]')).toContainText('No balances are loaded yet');
  await expect(page.getByTestId('fi-plan').locator('svg')).toHaveCount(0);
  await page.goto('/portfolio?scenario=fresh');
  await expect(page.getByRole('heading', { level: 1, name: 'Holdings' })).toBeVisible();
  await expect(page.getByTestId('fi-plan')).toHaveCount(0);
  expect(errors).toEqual([]);
});
