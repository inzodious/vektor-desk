import { expect, test } from '@playwright/test';
import { MONDAY_MIDDAY, overflow, watchErrors } from './helpers.js';

const top = (page) => page.getByTestId('deck-card');

async function posts(page, pattern = '**/api/decisions/**', answer = { json: { ok: true } }) {
  const sent = [];
  await page.route(pattern, (route) => {
    const r = route.request();
    if (r.method() === 'GET') return route.fallback();
    sent.push(`${r.method()} ${new URL(r.url()).pathname}${r.postData() && r.postData() !== '{}' ? ` ${r.postData()}` : ''}`);
    return route.fulfill(typeof answer === 'function' ? answer(r) : answer);
  });
  return sent;
}

async function nothingLeft(page) {
  await page.route('**/api/decisions/queue*', (route) => route.fulfill({ json: { count: 0, items: [] } }));
  await page.route('**/api/decisions/next-steps*', (route) => route.fulfill({ json: { as_of: '2026-11-09', items: [] } }));
  await page.route('**/api/decisions/journal*', (route) => route.fulfill({ json: { days: [] } }));
}

test.beforeEach(async ({ page }) => {
  await page.clock.install({ time: MONDAY_MIDDAY });
});

// ---------- today ----------
test('Today shows one thing to do at a time, with one main button', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByTestId('today-value')).toHaveText('$16,308');
  await expect(top(page)).toHaveCount(1);
  await expect(page.getByTestId('deck')).toHaveAttribute('data-left', '6');
  await expect(top(page)).toHaveAttribute('data-kind', 'place');
  await expect(page.getByTestId('deck-ticket')).toContainText('$25.00');
  await expect(page.getByTestId('deck-fidelity')).toHaveAttribute('href', /^https:\/\/digital\.fidelity\.com\//);
  await expect(page.getByTestId('nav-badge').first()).toContainText('6');
});

test('a press moves on at once, can be undone, and is sent only after that', async ({ page }) => {
  const sent = await posts(page);
  await page.goto('/');
  const first = await top(page).getAttribute('data-card');
  await page.getByTestId('deck-go').click();
  await expect(top(page)).not.toHaveAttribute('data-card', first);
  await expect(page.getByTestId('deck-track')).toHaveAttribute('aria-label', '1 of 6 done today');
  await page.getByTestId('deck-undo').click();
  await expect(top(page)).toHaveAttribute('data-card', first);
  await expect(page.getByTestId('deck-track')).toHaveAttribute('aria-label', '0 of 6 done today');
  await page.clock.fastForward(10000);
  expect(sent).toEqual([]);
  await page.getByTestId('deck-go').click();
  await page.clock.fastForward(7000);
  await expect.poll(() => sent).toEqual([`POST /api/decisions/${first}/placed`]);
  await expect(page.getByTestId('deck-toast')).toHaveCount(0);
});

test('going against a rule needs one line of why, and passing takes one tap', async ({ page }) => {
  const sent = await posts(page);
  await page.goto('/');
  await page.getByTestId('deck-go').click();
  await expect(top(page).getByRole('heading')).toHaveText('Buy $400 ACME');
  await expect(page.getByTestId('deck-warn')).toContainText('Breaks your rule: no margin buys.');
  await page.getByTestId('deck-go').click();
  await expect(page.getByTestId('deck-go')).toBeDisabled();
  await page.getByTestId('deck-reason').getByRole('textbox').fill('Small and planned');
  await expect(page.getByTestId('deck-go')).toBeEnabled();
  await page.getByTestId('deck-skip').click();
  await page.getByRole('button', { name: 'Breaks my rules' }).click();
  await expect(top(page).getByRole('heading')).not.toHaveText('Buy $400 ACME');
  await page.clock.fastForward(7000);
  await expect.poll(() => sent.at(-1)).toMatch(/\/pass \{"reason":"Breaks my rules"\}$/);
});

test('a press the desk refuses comes back with the reason', async ({ page }) => {
  await posts(page, '**/api/decisions/**', { status: 500, json: { detail: 'The desk is busy.' } });
  await page.goto('/');
  const first = await top(page).getAttribute('data-card');
  await page.getByTestId('deck-go').click();
  await page.clock.fastForward(7000);
  await expect(page.getByTestId('deck-fail')).toContainText('The desk is busy.');
  await expect(top(page)).toHaveAttribute('data-card', first);
  await expect(page.getByTestId('deck-track')).toHaveAttribute('aria-label', '0 of 6 done today');
});

test('put off until tomorrow survives a reload and can be brought back', async ({ page }) => {
  await page.goto('/');
  const first = await top(page).getAttribute('data-card');
  await page.getByTestId('deck-later').click();
  await expect(top(page)).not.toHaveAttribute('data-card', first);
  await page.reload();
  await expect(page.getByTestId('deck')).toHaveAttribute('data-left', '5');
  await page.getByTestId('deck-later-back').click();
  await expect(top(page)).toHaveAttribute('data-card', first);
});

test('an empty stack says so and names the next day', async ({ page }) => {
  await nothingLeft(page);
  await page.route('**/api/decisions/flight-plan/checkpoints*', (route) => route.fulfill({ json: { as_of: '2026-11-09', next: null, items: [{ key: 'far', name: 'Tax result', date: '2026-12-31', pass: 'Under the bill', state: 'ahead', judged_by: 'desk', value: null }] } }));
  await page.goto('/');
  await expect(page.getByTestId('deck-clear')).toContainText('All clear');
  await expect(page.getByTestId('deck-clear')).toContainText('Nothing needs you until Thu Dec 31');
  await expect(page.getByTestId('nav-badge')).toHaveCount(0);
});

test('a checkpoint the desk is still reading is listed, not asked', async ({ page }) => {
  await nothingLeft(page);
  const item = { key: 'trades', name: 'November trades done', date: '2026-11-06', pass: 'One lot sold', state: 'due', judged_by: 'desk', value: 'Waiting for Fidelity data after Nov 2', done: { method: 'POST', path: '/api/decisions/flight-plan/checkpoints/trades/done' }, pass_on: null };
  await page.route('**/api/decisions/flight-plan/checkpoints*', (route) => route.fulfill({ json: { as_of: '2026-11-09', next: null, items: [item] } }));
  await page.goto('/');
  await expect(page.getByTestId('deck-clear')).toContainText('Nothing needs you.');
  const row = page.locator('[data-ahead="check:trades"]');
  await row.locator('summary').click();
  await expect(row).toContainText('Waiting for Fidelity data after Nov 2');
  await expect(row).toContainText('The desk watches this one for you.');
  await expect(row.getByTestId('ahead-early')).toHaveCount(0);
});

test('a step that is coming can be done early', async ({ page }) => {
  const sent = await posts(page);
  await page.goto('/');
  const row = page.locator('[data-ahead="plan:ACME:harvest"]');
  await row.locator('summary').click();
  await row.getByTestId('ahead-early').click();
  await expect(top(page).getByRole('heading')).toHaveText('Sell 40 ACME to harvest the loss');
  await page.getByTestId('deck-back').click();
  await expect(top(page)).toHaveAttribute('data-kind', 'place');
  await row.getByTestId('ahead-early').click();
  await page.getByTestId('deck-go').click();
  await expect(row).toHaveCount(0);
  await expect(top(page)).toHaveAttribute('data-kind', 'place');
  await page.clock.fastForward(7000);
  await expect.poll(() => sent).toEqual(['POST /api/decisions/plans/ACME/steps/harvest/done']);
});

test('the flight path answers for every planet', async ({ page }) => {
  await page.goto('/');
  const say = page.getByTestId('flight-say');
  await expect(say).toContainText('$35K: about', { timeout: 20000 });
  await expect(say).toContainText('$18,692 to go');
  await page.locator('[data-stop="700000"]').click();
  await expect(say).toContainText('$700K: about');
  await expect(say).toContainText('The goal by 45');
  await say.getByRole('link', { name: 'Get there sooner' }).click();
  await expect(page).toHaveURL(/\/what-if$/);
});

test('Today, Money and What if tell the same story on the plan', async ({ page }) => {
  await page.goto('/?scenario=plan');
  await expect(page.locator('[data-door="whatif"] b')).toHaveText(/^\d+ in 100$/);
  const odds = await page.locator('[data-door="whatif"] b').innerText();
  await expect(page.locator('[data-door="money"] b')).toHaveText('−$672');
  await page.locator('[data-door="money"]').click();
  await expect(page.getByTestId('money-gap')).toContainText('$672 behind the S&P 500 this year');
  await page.goto('/what-if?scenario=plan');
  await expect(page.getByTestId('whatif-n')).toHaveText(odds.match(/\d+/)[0]);
  await expect(page.locator('[data-row="B"] b')).toHaveText(odds.match(/\d+/)[0]);
});

// ---------- what if, before his own numbers are loaded ----------
test('moving a lever moves the odds, and one tap goes back to the plan', async ({ page }) => {
  await page.goto('/what-if?scenario=plan');
  const n = page.getByTestId('whatif-n');
  const plan = Number(await n.innerText());
  const monthly = page.getByTestId('lever-monthly');
  await monthly.getByRole('slider').focus();
  for (let i = 0; i < 5; i += 1) await page.keyboard.press('ArrowRight');
  await expect(monthly.locator('output')).toHaveText('$2,500');
  await expect.poll(async () => Number(await n.innerText())).toBeGreaterThan(plan);
  await expect(page.getByTestId('whatif-gap')).toContainText('against your plan');
  await monthly.getByRole('button', { name: /^Less/ }).click();
  await expect(monthly.locator('output')).toHaveText('$2,400');
  await page.getByTestId('whatif-reset').click();
  await expect(n).toHaveText(String(plan));
  await expect(page.getByTestId('whatif-answer')).toContainText('Your plan');
});

test('things can happen on any month, and be taken out again', async ({ page }) => {
  await page.goto('/what-if?scenario=plan');
  const n = page.getByTestId('whatif-n');
  const plan = Number(await n.innerText());
  await page.locator('[data-add="gap"]').click();
  const event = page.locator('[data-event="gap"]');
  await expect(event).toContainText('6 months');
  await expect(event).toContainText('May 2028');
  await event.getByRole('button', { name: 'More: When' }).click();
  await expect(event).toContainText('Jun 2028');
  await expect.poll(async () => Number(await n.innerText())).toBeLessThan(plan);
  await event.getByRole('button', { name: 'Take out: Out of work' }).click();
  await expect(n).toHaveText(String(plan));
});

test('what helps most can be tried, kept and compared', async ({ page }) => {
  await page.goto('/what-if?scenario=plan');
  const helps = page.getByTestId('whatif-helps');
  await expect(helps).toHaveAttribute('data-ready', 'yes');
  const best = helps.locator('li').first();
  const gain = Number((await best.locator('b').innerText()).replace('+', ''));
  const plan = Number(await page.getByTestId('whatif-n').innerText());
  await best.getByRole('button', { name: 'Try it' }).click();
  await expect(page.getByTestId('whatif-n')).toHaveText(String(plan + gain));
  await page.getByTestId('whatif-keep').click();
  await expect(page.getByTestId('whatif-keep')).toBeDisabled();
  await page.reload();
  const kept = page.getByTestId('whatif-compare').locator('li').nth(4);
  await expect(kept.locator('.wi-row > b')).toHaveText(String(plan + gain));
  await kept.getByRole('button', { name: /^Remove/ }).click();
  await expect(page.getByTestId('whatif-compare').locator('li')).toHaveCount(4);
  await page.locator('[data-row="D"] .wi-row').click();
  await expect(page.locator('[data-event="jump"]')).toContainText('+80%');
});

test('the fold says how inflation is treated', async ({ page }) => {
  await page.goto('/what-if?scenario=plan');
  await page.getByTestId('whatif-about').locator('> summary').click();
  await expect(page.getByTestId('whatif-prices')).toHaveText('Prices rise 3% a year here, and your monthly amount rises with them. Raises are before inflation, so 8% is 4.9% after it.');
});

test('What if leaves pay out when the desk does not know it, and waits plainly without a plan', async ({ page }) => {
  await page.goto('/what-if?scenario=nopay');
  await expect(page.getByTestId('lever-monthly')).toBeVisible();
  await expect(page.getByTestId('lever-raise')).toHaveCount(0);
  await expect(page.locator('[data-add="jump"]')).toHaveCount(0);
  await page.goto('/what-if?scenario=empty');
  await expect(page.getByTestId('whatif-wait')).toContainText('The flight plan does not carry your pay and raises yet.');
  await page.route('**/api/engine/what-if*', (route) => route.fulfill({ status: 404, json: { detail: 'Not Found' } }));
  await page.goto('/what-if?scenario=plan');
  await expect(page.getByTestId('whatif-wait')).toContainText('Not ready yet');
});

test('without his own numbers the page says what joins in later', async ({ page }) => {
  await page.goto('/what-if?scenario=plan');
  await expect(page.getByTestId('whatif-soon')).toHaveText('Spending and job sliders join in once your income and card numbers are on the desk.');
  await expect(page.getByTestId('lever-spend')).toHaveCount(0);
});

// ---------- what if, on his own numbers ----------
const age = async (page) => {
  await expect(page.getByTestId('whatif-answer')).toHaveAttribute('data-ready', 'yes');
  return Number(await page.getByTestId('whatif-n').innerText());
};

test('Today and What if give the same age, and Today remembers it', async ({ page }) => {
  await page.goto('/');
  const door = page.locator('[data-door="whatif"] b');
  await expect(door).toHaveText(/^Age \d+\.\d$/);
  const said = await door.innerText();
  await expect(page.getByTestId('flight-say')).toContainText('$35K: about', { timeout: 20000 });
  await page.locator('[data-door="whatif"]').click();
  await expect(page.getByTestId('whatif-n')).toHaveText(said.replace('Age ', ''));
  await expect(page.getByTestId('whatif-answer')).toContainText('If nothing changes');
  await page.goto('/');
  await expect(door).toHaveText(said);
});

test('spending less moves the age, the dots and what gets invested', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/what-if');
  await expect(page.getByTestId('whatif-n')).toBeVisible();
  const before = await age(page);
  const sent = page.locator('[data-fact="sent"] dd');
  const first = await sent.innerText();
  const spend = page.getByTestId('lever-spend');
  await expect(page.getByTestId('whatif-landing').locator('.wi-field i')).toHaveCount(100);
  const pile = await page.locator('.wi-field i').evaluateAll((l) => l.map((i) => i.style.getPropertyValue('--x')).join());
  await spend.getByRole('slider').focus();
  for (let i = 0; i < 10; i += 1) await page.keyboard.press('ArrowLeft');
  await expect(spend.locator('output')).toHaveText('$2,600');
  await expect.poll(() => age(page)).toBeLessThan(before - 1);
  await expect(page.getByTestId('whatif-gap')).toHaveText(/^1\.\d years sooner$/);
  await expect(sent).not.toHaveText(first);
  expect(await page.locator('.wi-field i').evaluateAll((l) => l.map((i) => i.style.getPropertyValue('--x')).join())).not.toBe(pile);
  await expect(page.locator('[data-pay="typical"][data-spend="halfway"]')).toHaveAttribute('aria-pressed', 'true');
  await spend.getByRole('button', { name: /to now/ }).click();
  await expect(page.getByTestId('whatif-n')).toHaveText(before.toFixed(1));
  await expect(page.getByTestId('whatif-answer')).toContainText('If nothing changes');
  expect(errors).toEqual([]);
});

test('the balance chart runs on until half are there, and says whose numbers it uses', async ({ page }) => {
  await page.goto('/what-if');
  const chart = page.getByTestId('whatif-course');
  await expect(chart).toHaveAttribute('data-half', /^\d+\.\d$/);
  const now = (await age(page)).toFixed(1);
  await expect(chart).toContainText(new RegExp(`Half (there )?by ${now}`));
  await expect(chart.locator('.ref-dot')).toHaveCount(1);
  await expect(page.getByTestId('whatif-asof')).toHaveText(/^Your numbers from [A-Z][a-z]{2} \d+$/);
  await page.getByTestId('lever-spend').getByRole('button', { name: /^Less/ }).click();
  await expect.poll(() => age(page)).toBeLessThan(Number(now));
  await expect(chart).not.toContainText(new RegExp(`Half (there )?by ${now}`));
  await chart.getByRole('button', { name: 'Table view' }).click();
  await expect(chart.locator('tbody tr').first()).toContainText(', age ');
});

test('a slow life still shows where half are there', async ({ page }) => {
  await page.goto('/what-if');
  const chart = page.getByTestId('whatif-course');
  await expect(chart).toHaveAttribute('data-half', /^\d+\.\d$/);
  const spend = page.getByTestId('lever-spend').getByRole('slider');
  await spend.focus();
  for (let i = 0; i < 24; i += 1) await page.keyboard.press('ArrowRight');
  await expect.poll(() => age(page)).toBeGreaterThan(54.5);
  await expect(chart).toHaveAttribute('data-half', (await age(page)).toFixed(1));
  await expect(chart.locator('.ref-dot')).toHaveCount(1);
});

test('dragging a slider answers while he holds it and settles when he lets go', async ({ page }) => {
  await page.goto('/what-if');
  await expect(page.getByTestId('whatif-n')).toBeVisible();
  const before = await age(page);
  const slider = page.getByTestId('lever-moves').getByRole('slider');
  await slider.scrollIntoViewIfNeeded();
  const box = await slider.boundingBox();
  const at = (share) => [box.x + 13 + (box.width - 26) * share, box.y + box.height / 2];
  await page.mouse.move(...at(13 / 60));
  await page.mouse.down();
  await page.mouse.move(...at(0.5), { steps: 4 });
  await expect(page.getByTestId('whatif')).toHaveAttribute('data-held', 'yes');
  await expect.poll(() => age(page)).toBeLessThan(before);
  await page.mouse.up();
  await expect(page.getByTestId('whatif')).toHaveAttribute('data-held', 'no');
  await expect(page.getByTestId('lever-moves').locator('output')).toHaveText(/^Every 3(\.\d)? years$/);
  await expect(page.getByTestId('lever-pay').getByRole('button')).toContainText('Your own mix');
});

test('the transfer rule decides what the card carries', async ({ page }) => {
  await page.goto('/what-if');
  const card = page.locator('[data-fact="card"] dd');
  await expect(card).toBeVisible();
  const paid = Number((await card.innerText()).split(' ')[0]);
  await expect(page.getByTestId('whatif-room')).toHaveText(/^About \$1,\d{3} a month gets through at this spending\.$/);
  await page.getByTestId('lever-policy').getByRole('button').click();
  await page.getByRole('option', { name: 'Every month, no matter what' }).click();
  await expect.poll(async () => Number((await card.innerText()).split(' ')[0])).toBeGreaterThan(paid + 20);
  await expect(page.getByTestId('whatif-room')).toHaveCount(0);
  await page.getByTestId('lever-policy').getByRole('button').click();
  await page.getByRole('option', { name: 'Everything left over' }).click();
  await expect(page.getByTestId('lever-transfer')).toHaveCount(0);
});

test('a life picked from the grid moves every slider with it', async ({ page }) => {
  await page.goto('/what-if');
  const grid = page.getByTestId('whatif-compare');
  await expect(grid).toHaveAttribute('data-ready', 'yes', { timeout: 20000 });
  await expect(grid.locator('[data-pay]')).toHaveCount(18);
  const cell = grid.locator('[data-pay="double"][data-spend="less"]');
  const said = await cell.innerText();
  await cell.click();
  await expect(page.getByTestId('whatif-n')).toHaveText(said);
  await expect(page.getByTestId('lever-spend').locator('output')).toHaveText('$2,100');
  await expect(page.getByTestId('lever-raise').locator('output')).toHaveText('10%');
  await expect(page.getByTestId('lever-moves')).toHaveCount(0);
  await expect(page.locator('[data-event="jump"]')).toContainText('+100%');
  await expect(page.locator('[data-event="jump"]')).toContainText('Jul 2029');
  await expect(page.locator('[data-add="jump"]')).toHaveCount(0);
  await expect(page.getByTestId('whatif-keep')).toHaveCount(0);
  await page.locator('[data-add="crash"]').click();
  await expect(page.getByTestId('whatif-keep')).toBeEnabled();
});

test('a mix of his own can be tried, kept and found again', async ({ page }) => {
  await page.goto('/what-if');
  const helps = page.getByTestId('whatif-helps');
  await expect(helps).toHaveAttribute('data-ready', 'yes', { timeout: 20000 });
  const before = await age(page);
  await expect(page.getByTestId('whatif-keep')).toHaveCount(0);
  await helps.locator('[data-try="lift"]').click();
  await expect.poll(() => age(page)).toBeLessThan(before);
  await page.locator('[data-add="crash"]').click();
  await expect(page.locator('[data-event="crash"]')).toContainText('−35%');
  await page.getByTestId('whatif-keep').click();
  await expect(page.getByTestId('whatif-keep')).toHaveCount(0);
  const mine = (await age(page)).toFixed(1);
  await page.reload();
  const kept = page.locator('.wi-kept li');
  await expect(kept).toHaveCount(1);
  await expect(kept.locator('b')).toHaveText(mine, { timeout: 20000 });
  await expect(kept).toContainText('Job moves every 8 years for +12%, market crash −35%');
  await kept.locator('.wi-row').click();
  await expect(page.getByTestId('whatif-n')).toHaveText(mine);
  await kept.getByRole('button', { name: /^Remove/ }).click();
  await expect(kept).toHaveCount(0);
});

// ---------- money ----------
test('every holding is a block that opens its sheet', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/money');
  await expect(page.getByTestId('money-value')).toHaveText('$16,308');
  await expect(page.locator('[data-block]')).toHaveCount(6);
  const big = await page.locator('[data-block="FXAIX"]').boundingBox();
  const small = await page.locator('[data-block="ACME"]').boundingBox();
  expect(big.width * big.height).toBeGreaterThan(small.width * small.height * 5);
  expect(Math.min(small.width, small.height)).toBeGreaterThan(24);
  await page.locator('[data-block="FXAIX"]').click();
  await expect(page.getByRole('dialog')).toContainText('FXAIX');
  await page.keyboard.press('Escape');
  await page.getByTestId('money-blocks').getByRole('button', { name: 'Table view' }).click();
  await expect(page.getByTestId('money-blocks').locator('tbody tr')).toHaveCount(6);
  expect(errors).toEqual([]);
});

test('the race against the index follows the period and the colors follow the choice', async ({ page }) => {
  await page.goto('/money');
  const race = page.getByTestId('money-race');
  await race.getByRole('button', { name: /Show/ }).click();
  await race.getByRole('option', { name: 'All' }).click();
  await expect(page.getByTestId('money-gap')).toContainText('$695 behind the S&P 500 since the start');
  const own = page.getByTestId('money-blocks');
  await expect(own.locator('[data-block="FTEC"]')).toContainText('−2.3%');
  await own.getByRole('button', { name: /Color by/ }).click();
  await own.getByRole('option', { name: 'Since you bought' }).click();
  await expect(own.locator('[data-block="FTEC"]')).toContainText('+12%');
});

// ---------- ideas ----------
test('an idea can be tried in dollars before anything is asked', async ({ page }) => {
  const asked = [];
  await page.route('**/api/preflight', (route) => {
    asked.push(route.request().postDataJSON());
    return route.fallback();
  });
  await page.goto('/ideas');
  await expect(page.getByTestId('ideas').locator('[data-idea]')).toHaveCount(8);
  await page.locator('[data-idea="GOOD"]').click();
  const box = page.getByTestId('try');
  await expect(box).toHaveAttribute('data-symbol', 'GOOD');
  await expect(box.getByTestId('try-low')).toHaveText('$81');
  await box.getByRole('button', { name: 'More: Put in' }).click();
  await expect(box.getByTestId('try-low')).toHaveText('$122');
  await expect(box.getByTestId('try-fit')).toHaveAttribute('data-state', 'clear');
  await expect.poll(() => asked.at(-1)).toEqual({ kind: 'buy', side: 'buy', symbol: 'GOOD', amount_usd: 150, account: 'individual-0001', funding: 'cash' });
});

test('an idea goes on Today with one tap of why, and never buys anything', async ({ page }) => {
  const sent = await posts(page, '**/api/decisions', { json: { id: 'd_new' } });
  await page.goto('/ideas');
  await page.locator('[data-idea="GOOD"]').click();
  await page.getByTestId('try-add').click();
  await page.getByRole('button', { name: 'Fits my plan' }).click();
  await expect(page.getByTestId('try-done')).toContainText('Nothing is bought until you approve it and place it yourself.');
  expect(JSON.parse(sent[0].replace('POST /api/decisions ', ''))).toEqual({ kind: 'buy', symbol: 'GOOD', account: 'individual-0001', amount_usd: 100, funding: 'cash', thesis: 'Fits my plan', title: 'Buy $100 of GOOD' });
  await page.getByRole('link', { name: 'Go to Today' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Today');
});

test('a broken rule is named before he adds the idea', async ({ page }) => {
  await page.route('**/api/preflight', (route) => route.continue({ headers: { ...route.request().headers(), 'x-desk-scenario': 'margin' } }));
  await page.goto('/ideas');
  const box = page.getByTestId('try-fit');
  await expect(box).toHaveAttribute('data-state', 'blocked');
  await expect(box).toContainText('Against your rules');
  await expect(box).toContainText('Breaks your rule: no margin buys.');
});

test('before new money starts the page says when, and why the plan holds a name', async ({ page }) => {
  await page.goto('/ideas?scenario=wait');
  await expect(page.getByTestId('ideas-starts')).toHaveText('New money starts Dec 1. Until then your steps on Today cover every buy, so play with these all you like.');
  const box = page.getByTestId('try');
  await expect(box.getByRole('button', { name: /Pay with/ })).toContainText('My next deposit');
  await expect(box.getByTestId('try-holds')).toHaveCount(0);
  await page.locator('[data-idea="QUAL"]').click();
  await expect(box.getByTestId('try-holds')).toHaveText('Your flight plan starts new money on Dec 1; until then spare cash follows your steps.');
  await page.goto('/ideas');
  await expect(page.getByTestId('ideas').locator('[data-idea]')).toHaveCount(8);
  await expect(page.getByTestId('ideas-starts')).toHaveCount(0);
});

test('with no cash above the buffer the page says the plan keeps it', async ({ page }) => {
  await page.goto('/ideas?scenario=buffer');
  await expect(page.getByTestId('try')).toContainText('None above the $700 your plan keeps');
  await page.goto('/ideas');
  await expect(page.getByTestId('try')).not.toContainText('your plan keeps');
});

test('the economy is one line that opens to its gauges, and stays away until it is loaded', async ({ page }) => {
  await page.goto('/ideas');
  const eco = page.getByTestId('economy');
  await expect(eco.locator('> summary')).toHaveText('The economySteady12 in 100 odds of a recession within a year');
  await expect(eco.getByTestId('gauges')).toBeHidden();
  await eco.locator('> summary').click();
  await expect(eco.getByTestId('gauges').locator('li')).toHaveCount(7);
  await expect(eco.locator('li.loud')).toContainText('Inflation, 1 year');
  await expect(eco).toContainText('Next: Inflation report Nov 13');
  const o = await overflow(page);
  expect(o.scroll).toBeLessThanOrEqual(o.view);
  await page.goto('/ideas?scenario=fresh');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Ideas');
  await page.waitForLoadState('networkidle');
  await expect(eco).toHaveCount(0);
});

test('any ticker can be tried, watched or looked into', async ({ page }) => {
  const sent = await posts(page, '**/api/engine/watchlist');
  await page.goto('/ideas');
  const any = page.getByTestId('ideas-any');
  await any.fill('12!');
  await any.press('Enter');
  await expect(page.getByText('Use a ticker, like FXAIX.')).toBeVisible();
  await any.fill('zed');
  await any.press('Enter');
  const box = page.getByTestId('try');
  await expect(box).toHaveAttribute('data-symbol', 'ZED');
  await expect(box).toContainText('The desk has not run the odds on this one.');
  await box.getByTestId('try-watch').click();
  await expect(box).toContainText('The desk now watches ZED.');
  expect(sent).toEqual(['POST /api/engine/watchlist {"symbol":"ZED"}']);
  await box.getByTestId('try-dive').click();
  await expect(page.getByRole('dialog', { name: 'Console' }).getByLabel('Ask a desk')).toHaveValue('Deep dive on ZED. Is it worth $100 now?');
});

// ---------- the shape of the four pages ----------
test('nothing on the four pages is wider than the screen or taller than three of them', async ({ page }, info) => {
  const phone = info.project.name === 'phone';
  for (const [path, tall] of [['/', phone ? 2100 : 1180], ['/money', phone ? 2100 : 1700], ['/what-if?scenario=plan', phone ? 2200 : 1180], ['/what-if', phone ? 2700 : 1600], ['/ideas', phone ? 1650 : 950]]) {
    await page.goto(path);
    await page.waitForLoadState('networkidle');
    const o = await overflow(page);
    expect(o.scroll, path).toBeLessThanOrEqual(o.view);
    expect(await page.evaluate(() => document.documentElement.scrollHeight), path).toBeLessThanOrEqual(tall);
  }
});
