import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { MONDAY_MIDDAY, overflow, watchErrors } from './helpers.js';

const fixture = (name) => JSON.parse(readFileSync(new URL(`../src/fixtures/${name}.json`, import.meta.url), 'utf8'));
const BASE = fixture('engine.gates');
const CLEARED = fixture('engine.gates.cleared');

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(MONDAY_MIDDAY);
});

// ---------- at rest ----------
test('the scorecard ranks each company: a name, its verdict and gates passed', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/strategies/gates');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Seven gates');
  await expect(page.getByRole('navigation', { name: 'Strategies views' }).getByRole('link', { name: 'Seven gates' })).toHaveAttribute('aria-current', 'page');
  await expect(page.locator('.phero')).toContainText('1 of 4');
  await expect(page.locator('.phero')).toContainText('fully scored pass today · 1 flagged · 1 short on data');
  const card = page.getByTestId('gates');
  const rows = card.getByTestId('gate-rows').locator('.gate-row');
  await expect(rows).toHaveCount(5);
  await expect(rows.nth(0).locator('> summary')).toHaveText('1Good Company (synthetic)GOOD · 7 of 7 gatesPasses today');
  await expect(rows.nth(1).locator('> summary')).toHaveText('2Split Company (synthetic)SPLT · 6 of 7 gatesFlagged, your call');
  await expect(rows.nth(3).locator('> summary')).toHaveText('4Debt Company (synthetic)DEBT · 5 of 7 gatesFails gates 1 and 2');
  await expect(rows.nth(0).getByTestId('gate-verdict')).toHaveClass(/ok/);
  await expect(rows.nth(3).getByTestId('gate-verdict')).not.toHaveClass(/ok|watch|act/);
  await expect(card.locator('.gate:visible')).toHaveCount(0);
  await expect(card.locator('.about-body:visible')).toHaveCount(0);
  await expect(card.getByTestId('disclosure')).toHaveText(BASE.disclosure);
  const o = await overflow(page);
  expect(o.scroll).toBeLessThanOrEqual(o.view);
  expect(errors).toEqual([]);
});

// ---------- the gates ----------
test('a company opens to its seven gates, with no data and flagged as their own states', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/strategies/gates');
  const card = page.getByTestId('gates');
  const fresh = card.locator('[data-company="NEWC"]');
  await fresh.locator('> summary').click();
  await expect(fresh.locator('.gate')).toHaveCount(7);
  await expect(fresh.locator('[data-gate="1"]')).toHaveText('1Earns well on its capitalOnly 3 of 5 years have operating income, equity and debt in the filings.No data');
  await expect(fresh.locator('[data-gate="1"]')).toHaveAttribute('data-status', 'no_data');
  await expect(fresh.locator('[data-gate="2"] .chip')).toHaveText('Passes');
  const debt = card.locator('[data-company="DEBT"]');
  await debt.locator('> summary').click();
  await expect(debt.locator('[data-gate="2"]')).toHaveText('2Light on debtNet debt is 5.9 times EBITDA.Fails');
  await expect(debt.locator('[data-gate="2"] .chip')).not.toHaveClass(/act|watch/);
  await expect(debt.locator('.gate-foot')).toHaveText('In your plan. Plan says watch. Figures from the year ending Dec 31, 2025, filed Feb 14, 2026.');
  await card.getByTestId('gates-about').locator('> summary').click();
  await expect(card.getByTestId('gates-about').locator('.gate-defs li')).toHaveCount(7);
  const o = await overflow(page);
  expect(o.scroll).toBeLessThanOrEqual(o.view);
  expect(errors).toEqual([]);
});

test('an opened row leads with the plan’s word where the desk disagrees with it', async ({ page }) => {
  const rows = BASE.rows.map((r) => (r.symbol === 'DEBT' ? { ...r, plan_status: 'passes' } : r));
  await page.route('**/api/engine/gates', (route) => route.fulfill({ json: { ...BASE, rows } }));
  await page.goto('/strategies/gates');
  const debt = page.locator('[data-company="DEBT"]');
  await expect(debt.locator('> summary')).not.toContainText('Plan says');
  await debt.locator('> summary').click();
  await expect(debt.locator('.gate-more > *').first()).toHaveText('Plan says passes. The desk reads it differently today: fails gates 1 and 2.');
  await expect(debt.locator('.gate-foot')).not.toContainText('Plan says');
});

test('a flagged filing is his call: Clear the flag re-scores, and the flag can go back', async ({ page }) => {
  const errors = watchErrors(page);
  const calls = [];
  let cleared = false;
  await page.route('**/api/engine/gates', (route) => route.fulfill({ json: cleared ? CLEARED : BASE }));
  await page.route('**/api/engine/gates/flag', async (route) => {
    const body = route.request().postDataJSON();
    calls.push(body);
    cleared = body.cleared;
    await route.fulfill({ json: { accession: body.accession, symbol: 'SPLT', cleared: body.cleared } });
  });
  await page.goto('/strategies/gates');
  const card = page.getByTestId('gates');
  const row = card.locator('[data-company="SPLT"]');
  await expect(row.getByTestId('gate-verdict')).toHaveText('Flagged, your call');
  await expect(row).toHaveAttribute('data-passes', 'no');
  await row.locator('> summary').click();
  const six = row.locator('[data-gate="6"]');
  await expect(six).toContainText('an officer or director change, filed Oct 20, 2026');
  await expect(six.getByRole('link', { name: 'Read the filing' })).toHaveAttribute('href', 'https://example.test/SPLT/0001');
  await six.getByTestId('gate-flag').click();
  await expect(card.getByTestId('gate-msg')).toHaveText('Flag cleared. The scorecard is re-scored.');
  await expect(row.getByTestId('gate-verdict')).toHaveText('Passes today');
  await expect(six.getByTestId('gate-flag')).toHaveText('Put the flag back');
  await six.getByTestId('gate-flag').click();
  await expect(card.getByTestId('gate-msg')).toHaveText('Flag restored. The scorecard is re-scored.');
  await expect(row.getByTestId('gate-verdict')).toHaveText('Flagged, your call');
  expect(calls).toEqual([
    { accession: 'SPLT-0001', cleared: true },
    { accession: 'SPLT-0001', cleared: false },
  ]);
  expect(errors).toEqual([]);
});

test('a filing the desk no longer holds says so plainly', async ({ page }) => {
  await page.route('**/api/engine/gates/flag', (route) => route.fulfill({ status: 400, json: { detail: 'unknown accession' } }));
  await page.goto('/strategies/gates');
  const row = page.locator('[data-company="SPLT"]');
  await row.locator('> summary').click();
  await row.getByTestId('gate-flag').click();
  await expect(page.getByTestId('gate-msg')).toHaveText('The desk does not hold that filing any more.');
});

// ---------- short on data ----------
test('a scorecard short on data leads with what is known and says what the plan says', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/strategies/gates?scenario=now');
  await expect(page.locator('.phero')).toContainText('None');
  await expect(page.locator('.phero')).toContainText('fully scored yet · 1 flagged · 5 short on data');
  await expect(page.locator('.phero')).not.toContainText('0 of');
  const rows = page.getByTestId('gate-rows').locator('.gate-row');
  await expect(rows.nth(0).locator('> summary')).toHaveText('1Good Company (synthetic)GOOD · 6 of 6 scored · Plan says passesNo data on gate 5');
  await expect(rows.nth(2).getByTestId('gate-plan-says')).toHaveText(' · Plan says fair value');
  await expect(rows.nth(0).getByTestId('gate-verdict')).not.toHaveClass(/ok/);
  await expect(page.getByTestId('gates-note')).toBeHidden();
  await page.getByTestId('gates-about').locator('> summary').click();
  await expect(page.getByTestId('gates-note')).toHaveText('Scored just now from the figures the Desk already holds. A gate with no figure yet fills in after the next research run.');
  const o = await overflow(page);
  expect(o.scroll).toBeLessThanOrEqual(o.view);
  expect(errors).toEqual([]);
});

test('a fully scored name carries no plan line and the page no scoring note', async ({ page }) => {
  await page.goto('/strategies/gates');
  const rows = page.getByTestId('gate-rows').locator('.gate-row');
  await expect(rows.nth(0).getByTestId('gate-plan-says')).toHaveCount(0);
  await expect(rows.nth(4).locator('> summary')).toHaveText('5New Company (synthetic)NEWC · 4 of 4 scored · Plan says watchNo data on gates 1, 3 and 4');
  await expect(page.getByTestId('gates-note')).toHaveCount(0);
});

// ---------- empty, and the disclosure elsewhere ----------
test('before a night of research the page says what it waits for', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/strategies/gates?scenario=unscored');
  await expect(page.getByTestId('gates-empty')).toContainText('The scorecard fills in after one night of research on the plan’s companies.');
  await expect(page.getByTestId('disclosure')).toHaveText(BASE.disclosure);
  await page.goto('/strategies/gates?scenario=fresh');
  await expect(page.getByTestId('gates-empty')).toContainText('No flight plan is loaded yet.');
  await expect(page.getByTestId('disclosure')).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('the watchlist carries the plan’s disclosure line as the desk sends it', async ({ page }) => {
  const line = 'A different line, straight from the plan file.';
  await page.route('**/api/engine/gates', (route) => route.fulfill({ json: { ...BASE, disclosure: line } }));
  await page.goto('/research/watchlist');
  await expect(page.getByTestId('watchlist').getByTestId('disclosure')).toHaveText(line);
  await page.goto('/strategies/gates');
  await expect(page.getByTestId('gates').getByTestId('disclosure')).toHaveText(line);
});

// ---------- the company slot ----------
test('the company slot is one line: no purchase yet until the first one', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/strategies/gates');
  const card = page.getByTestId('slot');
  await expect(card).toHaveAttribute('data-state', 'empty');
  await expect(card.locator('summary')).toHaveText('Company slot against the S&P 500No purchase yet');
  await expect(card.getByTestId('slot-gap')).toHaveCount(0);
  await expect(card.locator('.cap-line')).toBeHidden();
  await card.locator('summary').click();
  await expect(card.locator('.cap-line')).toHaveText('The company slot has no purchase yet. The S&P 500 comparison starts with the first one.');
  await expect(card.getByTestId('slot-rows')).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('once it has purchases the slot shows its verdict and points against the index, companies on drill-down', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/strategies/gates?scenario=bought');
  const card = page.getByTestId('slot');
  await expect(card.locator('summary')).toHaveText('Company slot against the S&P 500+1.3 ptsAhead of the S&P 500');
  await expect(card.locator('.coslot-row').first()).toBeHidden();
  await card.locator('summary').click();
  await expect(card.locator('.coslot-row')).toHaveText(['GOODFirst bought May 4, 2026 · $1,000 in+4.5 pts+12.0% against +7.5%', 'NOVAFirst bought Aug 3, 2026 · $490 in−5.1 pts−2.0% against +3.1%']);
  await expect(card.locator('.coslot-key')).toHaveText('Each return is set against SPY over the same days.');
  await expect(card).toContainText('1 company lot has no purchase date or cost');
  const o = await overflow(page);
  expect(o.scroll).toBeLessThanOrEqual(o.view);
  await page.goto('/strategies/gates?scenario=stop');
  await expect(page.getByTestId('slot-verdict')).toHaveText('Stop new money');
  await expect(page.getByTestId('slot-verdict')).toHaveClass(/watch/);
  await expect(page.getByTestId('slot-gap')).toHaveText('−12.4 pts');
  await page.goto('/strategies/gates?scenario=fresh');
  await expect(page.getByTestId('gates-empty')).toBeVisible();
  await expect(page.getByTestId('slot')).toHaveCount(0);
  expect(errors).toEqual([]);
});
