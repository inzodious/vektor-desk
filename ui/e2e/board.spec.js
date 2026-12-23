import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { MONDAY_MIDDAY, overflow, watchErrors } from './helpers.js';

const BOARD = JSON.parse(readFileSync(new URL('../src/fixtures/engine.strategy-board.json', import.meta.url), 'utf8'));

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(MONDAY_MIDDAY);
});

// ---------- at rest ----------
test('Strategies opens on one board: the forecast line, the price day and five verdicts with one number each', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/strategies');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Strategy board');
  await expect(page.getByRole('navigation', { name: 'Strategies views' }).getByRole('link', { name: 'Board' })).toHaveAttribute('aria-current', 'page');
  const top = page.getByTestId('board');
  await expect(top.getByTestId('board-line')).toHaveText('A statistical forecast, not a recommendation.');
  await expect(top.locator('.card-head')).toContainText('Prices through Nov 6');
  const cards = top.getByTestId('board-verdicts').locator('.sb-card');
  await expect(cards).toHaveCount(5);
  await expect(cards.nth(0)).toHaveText('S&P 500 fundThe bar67%chance of a gain in 12 months');
  await expect(cards.nth(2)).toHaveText('Any one stockBelow a coin flip31 to 46%');
  await expect(cards.nth(4)).toHaveText('ACMENot working22%to beat the S&P over 5 years');
  await expect(cards.nth(3).locator('.sb-more small')).toBeHidden();
  await cards.nth(3).locator('.sb-more summary').click();
  await expect(cards.nth(3).locator('.sb-more small')).toHaveText('Leading now: XLE, XLV, XLK.');
  await expect(page.getByTestId('library')).toHaveCount(0);
  await expect(page.getByTestId('leaderboard')).toHaveCount(0);
  await expect(page.getByTestId('strategies')).toHaveCount(0);
  await expect(page.locator('.about-body:visible')).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('ranked names read name, chip and odds at rest; ranges, edge and the gate ceiling open on a tap', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/strategies');
  const names = page.getByTestId('board-names');
  await expect(names.locator('.sb-row')).toHaveCount(9);
  const good = names.locator('[data-name="GOOD"]');
  await expect(good.locator('summary')).toHaveText('Good Company (synthetic)Passes46%');
  await expect(names.locator('[data-name="SPY"] summary')).toHaveText('S&P 500 fund (FXAIX)The bar—');
  await expect(names.locator('[data-name="NOVA"] summary .chip')).toHaveClass(/watch/);
  await expect(good.getByTestId('sb-range').first()).toBeHidden();
  await good.locator('summary').click();
  const ranges = good.getByTestId('sb-range');
  await expect(ranges).toHaveCount(2);
  await expect(ranges.nth(0)).toHaveText('Next 12 months−19% to +41%typical +7%');
  await expect(ranges.nth(1)).toHaveText('5 years, a year−5% to +20% a yeartypical +7.2% a year');
  await expect(ranges.nth(0).getByRole('img')).toHaveAttribute('aria-label', 'Next 12 months: −19% to +41%, typical +7%');
  const bar = await ranges.nth(0).locator('.sb-bar').boundingBox();
  const tick = await ranges.nth(0).locator('.sb-tick').boundingBox();
  expect(tick.x).toBeGreaterThan(bar.x);
  expect(tick.x).toBeLessThan(bar.x + bar.width);
  expect(bar.height).toBeLessThanOrEqual(8);
  await expect(good.locator('.sb-facts')).toContainText('Chance of a gain in 12 months60%');
  await expect(good.locator('.sb-facts')).toContainText('Measured edge over the market+0.6 pts a year');
  await expect(good.getByTestId('sb-gate')).toContainText('$101.50 against a ceiling of $120.00 Under the ceiling');
  const nova = names.locator('[data-name="NOVA"]');
  await nova.locator('summary').click();
  await expect(nova.getByTestId('sb-gate')).toContainText('Over the ceiling');
  const debt = names.locator('[data-name="DEBT"]');
  await expect(debt.getByTestId('sb-model-note')).toBeHidden();
  await debt.locator('summary').click();
  await expect(debt.getByTestId('sb-model-note')).toHaveText('Keeps the advisor’s numbers: the Desk has 120 days of its prices and needs 253.');
  await expect(good.getByTestId('sb-model-note')).toHaveCount(0);
  const steady = names.locator('[data-name="STDY"]');
  await steady.locator('summary').click();
  await expect(steady.getByTestId('sb-gate')).toHaveCount(0);
  await expect(names.getByTestId('disclosure')).toHaveText(BOARD.disclosure);
  expect(errors).toEqual([]);
});

test('holdings show one number against the same dollars in the S&P 500, the rest on a tap; paper strategies are too young until 126 trading days', async ({ page }) => {
  await page.goto('/strategies');
  const held = page.getByTestId('board-holdings');
  await expect(held.locator('.sb-hold')).toHaveCount(6);
  await expect(held.locator('[data-holding="FTEC"] summary')).toHaveText('FTECWorking+4.4 pts');
  await expect(held.locator('[data-holding="ACME"] summary')).toHaveText('ACME (synthetic)Not working−58.3 pts');
  await expect(held.locator('[data-holding="FXAIX"] .chip')).toHaveText('The bar');
  await expect(held.locator('[data-holding="VXUS"] .chip')).toHaveText('Core');
  await expect(held.locator('[data-holding="STDY"] summary')).toHaveText('Steady Holdings (synthetic)Core+1.2 ptsthis year only');
  await expect(held.locator('[data-holding="ACME"] .sb-facts')).toBeHidden();
  await held.locator('[data-holding="ACME"] summary').click();
  await expect(held.locator('[data-holding="ACME"] .sb-facts')).toHaveText('Put in$3,900First boughtJan 22, 2024This year against the S&P 500−41.5 ptsOpen gain or loss−$1,240');
  const paper = page.getByTestId('board-paper');
  await expect(paper.locator('.sb-paper')).toHaveCount(4);
  await expect(paper.locator('[data-paper="as-held"]')).toHaveText('As heldToo young+2.4 pts25 trading days');
  await expect(paper.locator('[data-paper="sector-leaders"]')).toHaveText('Sector leadersToo young−0.6 pts20 trading days');
});

test('a list of picks opens to its companies, on the board and in the race', async ({ page }) => {
  let asked = 0;
  page.on('request', (r) => (asked += r.url().includes('/api/engine/paper-lists') ? 1 : 0));
  await page.goto('/strategies');
  const row = page.getByTestId('board-paper').locator('[data-paper="made-up-picks-2026-08"]');
  await expect(row.locator('summary')).toHaveText('Made-up picks, Aug 3PicksToo young+2.5 pts66 trading days');
  expect(asked).toBe(0);
  await row.locator('summary').click();
  const picks = row.getByTestId('picks');
  await expect(picks.locator('.pk-facts')).toHaveText('BoughtAug 4, 2026Held untilAug 4, 2029Companies ahead5 of 9Typical company+6.3%');
  await expect(picks.locator('[data-pick]')).toHaveCount(8);
  await expect(picks.locator('[data-pick="GOOD"]')).toHaveText('GOODGood Company (synthetic)+21.6 pts+24.6%');
  await expect(picks).toContainText('Needs to finish about 19 points ahead on Aug 4, 2029 to rule out luck.');
  await expect(picks).toContainText('1.6 points a year ahead when tested on 2011 to 2025, which could still be luck.');
  await picks.getByRole('button', { name: 'Show all 10 companies' }).click();
  await expect(picks.locator('[data-pick="WAIT"]')).toHaveText('WAITWaiting Company (synthetic)Waiting for prices');
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(wide).toBeLessThanOrEqual(0);
  await page.goto('/strategies#library');
  const racer = page.getByTestId('leaderboard').locator('[data-row="made-up-picks-2026-08"]');
  await expect(racer.locator('.lb-name')).toHaveText('Made-up picks, Aug 3Picks');
  await racer.getByText('The companies', { exact: true }).click();
  await expect(racer.locator('[data-pick]')).toHaveCount(8);
});

test('a list of picks says so in one line while its companies are not there', async ({ page }) => {
  await page.route('**/api/engine/paper-lists*', (route) => route.fulfill({ status: 404, json: { detail: 'Not Found' } }));
  await page.goto('/strategies');
  const row = page.getByTestId('board-paper').locator('[data-paper="made-up-picks-2026-08"]');
  await row.locator('summary').click();
  await expect(row).toContainText('The companies on this list aren’t here yet.');
});

test('a paper strategy past 126 trading days wears the desk’s own chip', async ({ page }) => {
  const rows = [{ ...BOARD.paper.rows[0], id: 'old-leader', name: 'Old leader', trading_days: 138, days: 200, young: false, chip: 'Ahead', tone: 'good', ahead_pts: 3.1 }];
  await page.route('**/api/engine/strategy-board*', (route) => route.fulfill({ json: { ...BOARD, paper: { ...BOARD.paper, rows } } }));
  await page.goto('/strategies');
  const row = page.getByTestId('board-paper').locator('[data-paper="old-leader"]');
  await expect(row).toHaveText('Old leaderAhead+3.1 pts138 trading days');
  await expect(row.locator('.chip')).toHaveClass(/ok/);
});

// ---------- the library behind its count ----------
test('the library is one count line, and the whole library opens behind it', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/strategies');
  const fold = page.getByTestId('board-library');
  await expect(fold.locator('summary')).toHaveText('Library24 tested, 5 held up');
  await expect(page.getByTestId('library')).toHaveCount(0);
  await fold.locator('summary').click();
  await expect(page.getByTestId('library')).toBeVisible();
  await expect(page.getByTestId('leaderboard')).toBeVisible();
  await expect(page.getByTestId('stages')).toBeVisible();
  await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
  await fold.locator('summary').first().click();
  await expect(page.getByTestId('library')).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('a link to the library lands with it open', async ({ page }) => {
  await page.goto('/strategies/mixes');
  await page.locator('[data-mix="tech-tilt"]').getByTestId('mix-race').click();
  await expect(page).toHaveURL(/\/strategies#library$/);
  await expect(page.getByTestId('board')).toBeVisible();
  await expect(page.getByTestId('board-library')).toBeInViewport();
  await expect(page.getByTestId('leaderboard')).toBeVisible();
});

// ---------- no board ----------
test('with no board stored the page is the race as before', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/strategies?scenario=fresh');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Race');
  await expect(page.getByTestId('board')).toHaveCount(0);
  await expect(page.getByTestId('board-library')).toHaveCount(0);
  await expect(page.getByTestId('library')).toBeVisible();
  expect(errors).toEqual([]);
});

test('a board with fewer verdicts and no disclosure draws what arrives', async ({ page }) => {
  await page.route('**/api/engine/strategy-board*', (route) => route.fulfill({ json: { ...BOARD, verdicts: BOARD.verdicts.slice(0, 4), disclosure: null, holdings: [], paper: { ...BOARD.paper, rows: [] } } }));
  await page.goto('/strategies');
  await expect(page.getByTestId('board-verdicts').locator('.sb-card')).toHaveCount(4);
  await expect(page.getByTestId('disclosure')).toHaveCount(0);
  await expect(page.getByTestId('board-holdings')).toHaveCount(0);
  await expect(page.getByTestId('board-paper')).toHaveCount(0);
  await expect(page.getByTestId('board-names')).toBeVisible();
});

for (const width of [390, 1440]) {
  test(`the board fits at ${width} wide with a name open`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/strategies');
    await page.getByTestId('board-names').locator('[data-name="ACME"] summary').click();
    await page.getByTestId('board-library').locator('summary').first().click();
    await expect(page.getByTestId('library')).toBeVisible();
    const o = await overflow(page);
    expect(o.scroll).toBeLessThanOrEqual(o.view);
  });
}
