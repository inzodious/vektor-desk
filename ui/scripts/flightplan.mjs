import { writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const DIR = fileURLToPath(new URL('../src/fixtures/', import.meta.url));
const write = (name, body) => {
  writeFileSync(`${DIR}${name}.json`, `${JSON.stringify(body, null, 1)}\n`);
  console.log(`wrote ${name}.json`);
};

// ---------- synthetic book: invented symbols and figures ----------
const MONDAY = '2026-11-09';
const TOTAL = 16308;
const PLAN = { name: 'Sample flight plan', written: '2026-11-02' };
const held = (symbol, share) => ({ symbol, share_pct: share, value: Math.round(TOTAL * share) / 100 });
const bucket = (key, name, rule, symbols, o = {}) => {
  const share = Math.round(symbols.reduce((a, s) => a + s.share_pct, 0) * 100) / 100 || o.share || 0;
  return { key, name, share_pct: share, value: Math.round(TOTAL * share) / 100, target_pct: o.target ?? null, cap_pct: o.cap ?? null, status: o.cap != null && share > o.cap ? 'over' : 'ok', rule, symbols };
};

// ---------- caps: buckets, alerts and the wash guard ----------
const BUCKETS = [
  bucket('funds', 'Index funds', 'Everything new goes here.', [held('FXAIX', 60.7), held('VXUS', 13), held('BND', 10)], { target: 80 }),
  bucket('sleeve', 'Company picks', 'Seven gates first.', [held('NOVA', 3)], { cap: 15 }),
  bucket('breakthrough', 'Breakthrough names', 'No new money.', [held('ACME', 12.4)], { cap: 10 }),
  bucket('cash', 'Cash', 'Only what a trade needs.', [], { target: 0, share: 0.9 }),
];
const ALERTS = [
  { id: 'acme_cap', status: 'act', line: 'ACME is 12.4% of the account, past 10%. Trim it back to 8%, about $718.', share_pct: 12.4, cap_pct: 8, symbols: ['ACME'], trim_above_pct: 10, trim_usd: 717.55 },
  { id: 'breakthrough_cap', status: 'watch', line: 'Breakthrough names are 12.4% of the account, over the 10% cap. No new money here until the account passes about $20,222.', share_pct: 12.4, cap_pct: 10, symbols: ['ACME'], clears_at_usd: 20221.92 },
  { id: 'berkshire_cap', status: 'ok', line: 'BIGB is 0.0% of the account, inside its 6% cap.', share_pct: 0, cap_pct: 6, symbols: ['BIGB'] },
  { id: 'single_company', status: 'ok', line: 'NOVA 3.0% is inside the 6% cap for one company.', share_pct: 3, cap_pct: 6, symbols: ['NOVA'], trim_to_pct: 4 },
];
const NO_BUY = [{ symbol: 'ACME', sold: '2026-11-03', until: '2026-12-04', days_left: 25, loss: 310, sold_in: ['individual-1111'], line: 'No ACME buy in any account, the HSA included, until 2026-12-04: it would wash the $310 loss from 2026-11-03.' }];
const caps = (o = {}) => ({ as_of: MONDAY, today: MONDAY, plan: PLAN, accounts: ['individual-1111'], total: TOTAL, buckets: BUCKETS, alerts: ALERTS, note: null, no_buy: NO_BUY, ...o });
const calm = [
  bucket('funds', 'Index funds', 'Everything new goes here.', [held('FXAIX', 64.1), held('VXUS', 13), held('BND', 10)], { target: 80 }),
  bucket('sleeve', 'Company picks', 'Seven gates first.', [held('NOVA', 3)], { cap: 15 }),
  bucket('breakthrough', 'Breakthrough names', 'No new money.', [held('ACME', 9)], { cap: 10 }),
  bucket('cash', 'Cash', 'Only what a trade needs.', [], { target: 0, share: 0.9 }),
];
const none = { as_of: MONDAY, today: MONDAY, plan: null, accounts: [], total: null, buckets: [], alerts: [], note: 'No flight plan is loaded yet.', no_buy: [] };

write('engine.caps', caps());
write('engine.caps.calm', caps({ buckets: calm, no_buy: [], alerts: [{ id: 'acme_cap', status: 'ok', line: 'ACME is 9.0% of the account, inside 10%.', share_pct: 9, cap_pct: 8, symbols: ['ACME'], trim_above_pct: 10, trim_usd: null }, { id: 'breakthrough_cap', status: 'ok', line: 'Breakthrough names are 9.0% of the account, inside the 10% cap.', share_pct: 9, cap_pct: 10, symbols: ['ACME'] }, ALERTS[2]] }));
write('engine.caps.unheld', caps({ accounts: [], total: null, buckets: [], alerts: [], note: 'No holdings are loaded yet, so the buckets have nothing to measure.' }));
for (const scenario of ['fresh', 'never', 'empty']) write(`engine.caps.${scenario}`, none);

// ---------- FI view against the plan: five invented lines, the base line's band, his balance ----------
const START = '2026-11-02';
const BORN = 1989.5;
const DAYS = [START, '2026-12-01', '2027-01-01', '2027-07-01', ...Array.from({ length: 9 }, (_, i) => `${2028 + i}-01-01`)];
const years = (day) => (Date.parse(day) - Date.parse(START)) / 31557600000;
const ageAt = (day) => Math.round((Number(day.slice(0, 4)) + (Number(day.slice(5, 7)) - 1) / 12 - BORN) * 100) / 100;
const grow = (monthly, rate) => (day) => {
  const t = years(day);
  const g = (1 + rate) ** t;
  return Math.round(16000 * g + (monthly * 12 * (g - 1)) / rate);
};
const SCENARIOS = [
  ['A', 'Keep going as is', 'Today’s deposits and spending, nothing changed', 250, 52],
  ['B', 'The spending plan', 'Cut spending to the plan and invest the difference', 900, 48.5],
  ['C', 'Plan plus a raise', 'The spending plan with a 10% raise each year', 1300, 46],
  ['D', 'Plan plus side income', 'The spending plan with consulting income on top', 1800, 44.5],
  ['E', 'Everything at once', 'The raise, the side income and the spending plan together', 2500, 42],
];
const result = (mid, shift) => ({ median_age: mid + shift, age_p25: mid + shift - 1.5, age_p75: mid + shift + 2, chance_by: { 45: Math.max(0, Math.min(0.95, Math.round((0.5 + (45 - mid - shift) * 0.14) * 100) / 100)), 50: Math.max(0, Math.min(0.99, Math.round((0.5 + (50 - mid - shift) * 0.14) * 100) / 100)) } });
const line = (monthly, rate) => DAYS.map((date) => ({ date, age: ageAt(date), p50: grow(monthly, rate)(date) }));
const scenarios = SCENARIOS.map(([key, name, what, monthly, mid]) => ({ key, name, what, base: key === 'B', lines: { hist: line(monthly, 0.06), fcst: line(monthly, 0.03) }, results: { hist: result(mid, 0), fcst: result(mid, 1) } }));
const bandOf = (rate) => DAYS.map((date) => { const p50 = grow(900, rate)(date); const w = Math.sqrt(years(date)); return { date, age: ageAt(date), p10: Math.round(p50 * (1 - Math.min(0.4, 0.12 * w))), p50, p90: Math.round(p50 * (1 + 0.17 * w)) }; });
const TRACK = { key: 'B', word: 'Tracking', expected: 16110, gap_usd: 198, gap_pct: 1.23, same_line: ['A', 'B', 'C', 'D', 'E'], in_band: true, band_now: { p10: 15890, p50: 16110, p90: 16420 }, lines_now: { A: 16030, B: 16110, C: 16150, D: 16210, E: 16290 }, too_early: true, clear_from: '2027-01-01', line: 'Tracking The spending plan, $16.3K vs $16.1K. Too early to tell the lines apart.' };
const fiPlan = (o = {}) => ({
  as_of: MONDAY,
  status: 'ok',
  note: null,
  line: 'Tracking The spending plan, $16.3K vs $16.1K',
  plan: PLAN,
  target: 700000,
  goal_age: 45,
  goal_date: '2034-07-01',
  progress_pct: 2.33,
  base: 'B',
  case: 'hist',
  cases: ['hist', 'fcst'],
  balance: { date: MONDAY, value: TOTAL, start_date: START, start_value: 16000, counted_from: START, accounts: ['individual-1111', 'hsa-2222'], assumed: [{ name: '401k_with_match', per_check: 300, checks: 0, usd: 0 }], notes: ['The desk sees no 401k account, so it is counted at the plan’s $300.00 a paycheck with no market moves.'] },
  history: [{ date: '2026-10-30', value: 15890 }, { date: START, value: 16000 }, { date: '2026-11-06', value: 16394 }, { date: MONDAY, value: TOTAL }],
  scenarios,
  band: { key: 'B', cases: { hist: bandOf(0.06), fcst: bandOf(0.03) } },
  tracking: { hist: TRACK, fcst: TRACK },
  rerun: { month: '2026-11', plan_written: PLAN.written, savings: { since: START, days: 7, deposits: 500, assumed: 0, monthly: 880 }, start_value: TOTAL, cases: { hist: { real_return_pct: 6, median_age: 48.8, age_p25: 47.3, age_p75: 50.9, chance_by: { 45: 0.04, 50: 0.66 }, plan_median_age: { A: 52, B: 48.5, C: 46, D: 44.5, E: 42 }, nearest: 'B' }, fcst: { real_return_pct: 3, median_age: 49.9, age_p25: 48.2, age_p75: 52.3, chance_by: { 45: 0.01, 50: 0.52 }, plan_median_age: { A: 53, B: 49.5, C: 47, D: 45.5, E: 43 }, nearest: 'B' } }, line: 'At $880 a month held steady: $700.0K at age 48.8 (history case)', note: 'One week of deposits is a thin read; it firms up after 2026-12-01.', status: 'ok', paths: 2000, method: 'Block bootstrap of 12-month blocks of US market months, re-centred to each case’s real return, 2000 paths, fixed seed' },
  caveats: ['The lines are the plan’s own simulation, in what the accounts read. They are not a forecast of his accounts.', 'The whole portfolio is modelled as the market, so single-company risk is not in the lines or the band.', 'The desk sees no 401k account, so it is counted at the plan’s $300.00 a paycheck with no market moves.'],
  ...o,
});
const noPlan = { as_of: MONDAY, status: 'not_ready', note: 'No flight plan is loaded yet.', line: null, plan: null, target: null, goal_age: null, goal_date: null, progress_pct: null, base: null, case: null, cases: [], balance: null, history: [], scenarios: [], band: null, tracking: {}, rerun: null, caveats: [] };

write('engine.fi-plan', fiPlan());
write('engine.fi-plan.early', fiPlan({ line: null, note: 'The plan’s lines begin on 2027-01-08, with the first planned deposit.', history: [], tracking: { hist: null, fcst: null }, rerun: { ...fiPlan().rerun, status: 'waiting', line: null, note: 'The first re-run comes after a month of deposits.' } }));
write('engine.fi-plan.unheld', fiPlan({ status: 'not_ready', line: null, note: 'No balances are loaded yet, so there is nothing to set against the plan.', balance: null, history: [], progress_pct: null, scenarios: [], band: null, tracking: {}, rerun: null }));
for (const scenario of ['fresh', 'never', 'empty']) write(`engine.fi-plan.${scenario}`, noPlan);

// ---------- seven-gate scorecard: invented companies and figures ----------
const DISCLOSURE = 'Sample disclosure: a research list built from public filings, not advice. Nothing here places a trade.';
const GATES = [
  [1, 'Earns well on its capital', 'Return on capital of 15% on average over 5 years, and never under 10%.'],
  [2, 'Light on debt', 'Net debt under 2 times EBITDA.'],
  [3, 'Growing', 'Revenue up 5% and earnings up 7% a year over 4 years.'],
  [4, 'Not printing shares', 'Share count up no more than 1% over 5 years.'],
  [5, 'Fairly priced', 'Forward P/E at or under its own 5-year average.'],
  [6, 'Nothing odd in the filings', 'No auditor change, restatement or leadership filing in the last 120 days.'],
  [7, 'Not already owned through the funds', 'Under 3% of what you hold is this company through your funds.'],
].map(([n, short, rule]) => ({ n, short, rule }));
const PASS = {
  1: ['pass', 20.1, 'pct', 'Return on capital averaged 20.1% over 5 years, lowest year 16.5%.'],
  2: ['pass', 0.2, 'x', 'Net debt is 0.2 times EBITDA.'],
  3: ['pass', 10, 'pct', 'Revenue +10.0% and net income +10.0% a year over 4 years.'],
  4: ['pass', -4.9, 'pct', 'Share count down 4.9% over 5 years.'],
  5: ['pass', 20, 'x', 'Forward P/E 20.0 against a 25.0 average.'],
  6: ['pass', 0, 'flags', 'No auditor, restatement or leadership filing in the last 120 days.'],
  7: ['pass', 1.2, 'pct', '1.2% of what you hold is already this company through the funds.'],
};
const gate = (n, over) => { const [status, value, unit, text] = over || PASS[n]; return { n, status, value, unit, line: text, detail: n === 6 ? { flags: over?.[4] || [], days: 120 } : {} }; };
const company = (rank, symbol, name, verdict, over = {}, o = {}) => {
  const list = GATES.map((g) => gate(g.n, over[g.n]));
  const passed = list.filter((g) => g.status === 'pass').length;
  return { symbol, name, source: 'plan', plan_status: passed === 7 ? 'passes' : 'watch', held: false, rank, passes_today: passed === 7, verdict, passed, of: 7, price_to_average: 0.8, fiscal_year_end: '2025-12-31', filed: '2026-02-14', gates: list, ...o };
};
const flagOf = (cleared) => [{ accession: 'SPLT-0001', filed: '2026-10-20', items: ['5.02'], what: ['an officer or director change'], url: 'https://example.test/SPLT/0001', cleared }];
const ROWS = [
  company(1, 'GOOD', 'Good Company (synthetic)', 'Passes today'),
  company(2, 'SPLT', 'Split Company (synthetic)', 'Flagged, your call', { 6: ['flagged', 1, 'flags', 'Flagged, your call: an officer or director change filed on 2026-10-20.', flagOf(false)] }),
  company(3, 'NOVA', 'Nova Systems (synthetic)', 'Fails gate 5', { 5: ['fail', 31, 'x', 'Forward P/E 31.0 against a 24.0 average.'] }, { held: true, source: 'watchlist' }),
  company(4, 'DEBT', 'Debt Company (synthetic)', 'Fails gates 1 and 2', { 1: ['fail', 6.4, 'pct', 'Return on capital averaged 6.4% over 5 years, lowest year 5.3%.'], 2: ['fail', 5.9, 'x', 'Net debt is 5.9 times EBITDA.'] }),
  company(5, 'NEWC', 'New Company (synthetic)', 'No data on gates 1, 3 and 4', { 1: ['no_data', null, null, 'Only 3 of 5 years have operating income, equity and debt in the filings.'], 3: ['no_data', null, null, 'Fewer than 5 fiscal years in the filings.'], 4: ['no_data', null, null, 'Fewer than 6 years of share counts in the filings.'] }),
];
const scorecard = (o = {}) => ({ as_of: MONDAY, status: 'ok', note: null, disclosure: DISCLOSURE, plan: PLAN, gates: GATES, limits: { roic_avg_pct: 15, roic_min_pct: 10, net_debt_to_ebitda: 2, revenue_growth_pct: 5, earnings_growth_pct: 7, growth_years: 4, share_years: 5, share_room_pct: 1, lookthrough_pct: 3 }, counts: { names: 5, passing: 1, flagged: 1, no_data: 1 }, rows: ROWS, caveats: ['Figures are from each company’s annual filings with the SEC. A company that files under other accounting rules has no figures here.', 'Gate 6 only flags filings. It does not judge them: read the filing, then clear the flag or leave it.', 'Ranked by gates passed, then by forward P/E against the company’s own average.'], ...o });

write('engine.gates', scorecard());
write('engine.gates.cleared', scorecard({ counts: { names: 5, passing: 2, flagged: 0, no_data: 1 }, rows: ROWS.map((r) => (r.symbol === 'SPLT' ? company(2, 'SPLT', 'Split Company (synthetic)', 'Passes today', { 6: ['pass', 0, 'flags', 'One filing flagged and cleared by you.', flagOf(true)] }) : r)) }));
write('engine.gates.unscored', scorecard({ status: 'not_ready', note: 'The scorecard fills in after one night of research on the plan’s companies.', counts: { names: 0, passing: 0, flagged: 0, no_data: 0 }, rows: [] }));
for (const scenario of ['fresh', 'never', 'empty']) write(`engine.gates.${scenario}`, { as_of: MONDAY, status: 'not_ready', note: 'No flight plan is loaded yet.', disclosure: null, plan: null, gates: [], limits: {}, counts: { names: 0, passing: 0, flagged: 0, no_data: 0 }, rows: [], caveats: [] });

// ---------- company slot against the S&P 500: invented purchases ----------
const RULE = { from: '2026-11-02', behind_pts: 10, after_years: 3, per_paycheck_usd: 20 };
const slotBase = { as_of: MONDAY, today: MONDAY, plan: PLAN, status: 'empty', verdict: 'No purchase yet', gap_pts: null, line: 'The company slot has no purchase yet. The S&P 500 comparison starts with the first one.', note: null, first_purchase: null, years: null, review_on: null, stops_new_money: false, benchmark: null, invested: null, return_pct: null, bench_return_pct: null, symbols: [], purchases: [], notes: [], rule: RULE };
const bought = [
  { symbol: 'GOOD', first: '2026-05-04', cost: 1000, held: true, return_pct: 12, bench_return_pct: 7.5, gap_pts: 4.5 },
  { symbol: 'NOVA', first: '2026-08-03', cost: 490, held: true, return_pct: -2, bench_return_pct: 3.1, gap_pts: -5.1 },
];
const lots = bought.map((b) => ({ symbol: b.symbol, acquired: b.first, sold: null, cost: b.cost, return_pct: b.return_pct, bench_return_pct: b.bench_return_pct, gap_pts: b.gap_pts }));
write('engine.slot', slotBase);
write('engine.slot.bought', { ...slotBase, status: 'early', verdict: 'Ahead of the S&P 500', gap_pts: 1.34, line: 'The slot is 1.3 points ahead of the S&P 500 after 6 months. The plan\u2019s rule is read from 2029-05-04.', first_purchase: '2026-05-04', years: 0.52, review_on: '2029-05-04', benchmark: 'SPY', invested: 1490, return_pct: 7.4, bench_return_pct: 6.06, symbols: bought, purchases: lots, notes: ['1 company lot has no purchase date or cost, so the desk cannot tell whether it belongs to the slot.'] });
write('engine.slot.stop', { ...slotBase, status: 'stop', verdict: 'Stop new money', gap_pts: -12.4, line: 'The slot is 12.4 points behind the S&P 500 after 3.1 years. Past 10 points behind after 3 years, the plan stops new money to it.', first_purchase: '2026-05-04', years: 3.1, review_on: '2029-05-04', stops_new_money: true, benchmark: 'SPY', invested: 1490, return_pct: 21, bench_return_pct: 33.4, symbols: bought, purchases: lots });
for (const scenario of ['fresh', 'never', 'empty']) write(`engine.slot.${scenario}`, { ...slotBase, plan: null, status: 'not_ready', verdict: null, line: null, note: 'No flight plan is loaded yet, so there is no company slot to follow.', rule: null });
