import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { MONDAY_MIDDAY, overflow, watchErrors } from './helpers.js';

const LIST = JSON.parse(readFileSync(new URL('../src/fixtures/decisions.flight-plan.checkpoints.json', import.meta.url), 'utf8'));

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(MONDAY_MIDDAY);
});

// ---------- the Bridge card ----------
test('the Bridge opens on the flight plan: next action, next checkpoint and the line he tracks', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/bridge');
  const card = page.getByTestId('flight-plan');
  await expect(card.locator('.card-head')).toHaveText('Flight planSample flight plan');
  await expect(card.getByTestId('fp-action')).toHaveText('Next actionNov 9Move $200 from Individual to the bank for the cardDue now · to Nov 12');
  await expect(card.getByTestId('fp-checkpoint')).toHaveText('Next checkpointNov 9Automatic transfer cancelledDue');
  await expect(card.getByTestId('fp-scenario')).toHaveText('Your lineTracking line B, the spending plan');
  const box = await card.boundingBox();
  const morning = await page.getByTestId('morning').boundingBox();
  expect(box.y).toBeLessThan(morning.y);
  await card.getByTestId('fp-checkpoint').click();
  await expect(page).toHaveURL(/\/decisions#checkpoints$/);
  await expect(page.getByTestId('checkpoints')).toBeInViewport();
  expect(errors).toEqual([]);
});

test('the flight plan card shows only what the desk has, and nothing at all with no plan', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/bridge?scenario=bare');
  const card = page.getByTestId('flight-plan');
  await expect(card.getByTestId('fp-checkpoint')).toBeVisible();
  await expect(card.getByTestId('fp-action')).toHaveCount(0);
  await expect(card.getByTestId('fp-scenario')).toHaveCount(0);
  await page.goto('/bridge?scenario=fresh');
  await expect(page.getByRole('heading', { level: 1, name: 'Bridge' })).toBeVisible();
  await expect(page.getByTestId('flight-plan')).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('the flight plan card appears without a reload once the plan arrives', async ({ page }) => {
  const errors = watchErrors(page);
  const full = JSON.parse(readFileSync(new URL('../src/fixtures/decisions.flight-plan.card.json', import.meta.url), 'utf8'));
  const none = JSON.parse(readFileSync(new URL('../src/fixtures/decisions.flight-plan.card.fresh.json', import.meta.url), 'utf8'));
  let loaded = false;
  let asks = 0;
  await page.route('**/api/decisions/flight-plan/card*', (route) => {
    asks += 1;
    route.fulfill({ json: loaded ? full : none });
  });
  await page.goto('/bridge');
  await expect(page.getByRole('heading', { level: 1, name: 'Bridge' })).toBeVisible();
  await expect(page.getByTestId('morning')).toBeVisible();
  await expect(page.getByTestId('flight-plan')).toHaveCount(0);
  loaded = true;
  const before = asks;
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
  await expect(page.getByTestId('flight-plan')).toBeVisible();
  await expect(page.getByTestId('fp-action')).toContainText('Next action');
  expect(asks).toBeGreaterThan(before);
  expect(errors).toEqual([]);
});

for (const width of [390, 1440]) {
  test(`the flight plan card fits at ${width} wide`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/bridge');
    await expect(page.getByTestId('flight-plan')).toBeVisible();
    const o = await overflow(page);
    expect(o.scroll).toBeLessThanOrEqual(o.view);
    await page.goto('/decisions');
    await page.locator('[data-checkpoint="sample-transfer"] > summary').click();
    await page.getByTestId('cp-judged').locator('> summary').click();
    const d = await overflow(page);
    expect(d.scroll).toBeLessThanOrEqual(d.view);
  });
}

// ---------- the checkpoints list ----------
test('Checkpoints sit beside the steps: a date, a name, a state and one number at rest', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/decisions');
  const card = page.getByTestId('checkpoints');
  await expect(card.locator('.card-head')).toHaveText('Checkpoints1 due');
  const open = card.getByTestId('cp-open').locator('.cp-row');
  await expect(open).toHaveCount(5);
  await expect(open.nth(0).locator('> summary')).toHaveText('Nov 9Automatic transfer cancelledDue');
  await expect(open.nth(2).locator('> summary')).toHaveText('Nov 30Monthly spending$640 so farComing up');
  await expect(card.locator('.ns-more:visible')).toHaveCount(0);
  await expect(card.locator('button.btn:visible')).toHaveCount(0);
  const gap = async () => {
    const steps = await page.getByTestId('next-steps').boundingBox();
    const box = await card.boundingBox();
    return { right: box.x - (steps.x + steps.width), down: box.y - steps.y, below: box.y - (steps.y + steps.height) };
  };
  if (page.viewportSize().width >= 1100) {
    await expect.poll(async () => Math.abs((await gap()).down)).toBeLessThan(1);
    expect((await gap()).right).toBeGreaterThan(0);
  } else {
    await expect.poll(async () => (await gap()).below).toBeGreaterThan(0);
  }

  await card.getByRole('button', { name: 'Show all 7' }).click();
  await expect(open).toHaveCount(7);
  await card.getByRole('button', { name: 'Show fewer' }).click();
  await expect(open).toHaveCount(5);

  const spend = card.locator('[data-checkpoint="sample-spend"]');
  await spend.locator('> summary').click();
  await expect(spend.locator('.ns-more')).toHaveText('Passes whenAt or under $2,000 outside rentRead fromTransactionsThe desk reads$640 so far');
  await expect(spend.getByTestId('cp-judge')).toHaveCount(0);

  const judged = card.getByTestId('cp-judged');
  await expect(judged.locator('> summary')).toHaveText('Judged2');
  await expect(judged.locator('.cp-row').first()).toBeHidden();
  await judged.locator('> summary').click();
  const cap = judged.locator('[data-checkpoint="sample-cap"]');
  await expect(cap.locator('> summary')).toHaveText('Nov 5ACME back under its capACME at 12.4%Not met');
  await expect(cap.getByTestId('cp-state')).not.toHaveClass(/bad|warn|watch/);
  await expect(card).not.toContainText(/missed|overdue|late\b|failed/i);
  expect(errors).toEqual([]);
});

test('he judges his own checkpoints: It passed, Not met, and Clear my mark', async ({ page }) => {
  const errors = watchErrors(page);
  const marks = {};
  const calls = [];
  const item = (c) => {
    const m = marks[c.key];
    if (m === undefined) return c;
    if (m === null) return { ...c, state: 'due', reason: null, judged_at: null, undo: null };
    return { ...c, state: m === 'done' ? 'passed' : 'missed', reason: m === 'done' ? 'You marked it passed.' : 'You marked it not met.', undo: { method: 'DELETE', path: `/api/decisions/flight-plan/checkpoints/${c.key}` } };
  };
  await page.route('**/api/decisions/flight-plan/checkpoints', (route) => route.fulfill({ json: { ...LIST, items: LIST.items.map(item) } }));
  await page.route('**/api/decisions/flight-plan/checkpoints/**', async (route) => {
    const parts = new URL(route.request().url()).pathname.split('/').slice(5);
    const method = route.request().method();
    calls.push(`${method} ${parts.join('/')}`);
    expect(route.request().postData()).toBeNull();
    marks[parts[0]] = method === 'DELETE' ? null : parts[1];
    await route.fulfill({ json: { key: parts[0], state: method === 'DELETE' ? 'due' : parts[1] === 'done' ? 'passed' : 'missed', reason: null } });
  });
  await page.goto('/decisions');
  const card = page.getByTestId('checkpoints');
  const row = card.locator('[data-checkpoint="sample-transfer"]');
  await row.locator('> summary').click();
  await expect(row.getByTestId('cp-judge')).toHaveText('Yours to judgeIt passedNot met');
  await row.getByTestId('cp-done').click();
  await expect(card.getByTestId('cp-msg')).toHaveText('Marked passed.');
  await expect(card.getByTestId('cp-open').locator('[data-checkpoint="sample-transfer"]')).toHaveCount(0);
  await expect(card.locator('.card-head .chip')).toHaveText('6 ahead');
  const judged = card.getByTestId('cp-judged');
  await expect(judged.locator('> summary')).toHaveText('Judged3');
  await judged.locator('> summary').click();
  const marked = judged.locator('[data-checkpoint="sample-transfer"]');
  await expect(marked.getByTestId('cp-state')).toHaveText('Passed');
  await marked.locator('> summary').click();
  await expect(marked.getByTestId('cp-judge')).toHaveText('Yours to judgeClear my mark');
  await marked.getByTestId('cp-undo').click();
  await expect(card.getByTestId('cp-msg')).toHaveText('Your mark is cleared.');
  await expect(card.locator('.card-head .chip')).toHaveText('1 due');

  const again = card.getByTestId('cp-open').locator('[data-checkpoint="sample-transfer"]');
  await again.locator('> summary').click();
  await again.getByTestId('cp-pass').click();
  await expect(card.getByTestId('cp-msg')).toHaveText('Marked not met.');
  await expect(judged.locator('[data-checkpoint="sample-transfer"]').getByTestId('cp-state')).toHaveText('Not met');
  expect(calls).toEqual(['POST sample-transfer/done', 'DELETE sample-transfer', 'POST sample-transfer/pass']);
  expect(errors).toEqual([]);
});

test('a checkpoint that left the plan says so plainly', async ({ page }) => {
  await page.route('**/api/decisions/flight-plan/checkpoints/**', (route) => route.fulfill({ status: 404, json: { detail: 'That checkpoint is not in your flight plan.' } }));
  await page.goto('/decisions');
  const card = page.getByTestId('checkpoints');
  const row = card.locator('[data-checkpoint="sample-transfer"]');
  await row.locator('> summary').click();
  await row.getByTestId('cp-done').click();
  await expect(card.getByTestId('cp-msg')).toHaveText('That checkpoint is no longer in your flight plan.');
});

test('with no flight plan the steps keep the full width and no checkpoints card shows', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/decisions?scenario=fresh');
  await expect(page.getByRole('heading', { level: 1, name: 'Decisions' })).toBeVisible();
  await expect(page.getByTestId('checkpoints')).toHaveCount(0);
  expect(errors).toEqual([]);
});

// ---------- his own step, covered by the plan ----------
test('a step of his own that the plan covers says so with one plain chip, and stays his to take off', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/decisions?scenario=covered');
  const card = page.getByTestId('next-steps');
  const mine = card.locator('[data-step="you:s_20261109150000_32032d_4835"]');
  await expect(mine.getByTestId('ns-covered')).toHaveText('Covered by your plan');
  await expect(mine.getByTestId('ns-covered')).not.toHaveClass(/watch|act|ok/);
  await expect(mine.getByTestId('ns-backed')).toHaveCount(0);
  await expect(card.getByTestId('ns-covered')).toHaveCount(1);
  await mine.locator('> summary').click();
  await expect(mine).toContainText('Covered by your plan’s step on Dec 7. Yours to take off the list.');
  await expect(mine.getByTestId('ns-undo')).toBeVisible();
  const o = await overflow(page);
  expect(o.scroll).toBeLessThanOrEqual(o.view);
  expect(errors).toEqual([]);
});
