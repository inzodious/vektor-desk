import { writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const OUT = fileURLToPath(new URL('../src/fixtures/', import.meta.url));
const save = (name, body) => writeFileSync(`${OUT}${name}.json`, `${JSON.stringify(body)}\n`);

// ---------- made-up market months ----------
let seed = 20261109;
const next = () => {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return seed / 4294967296;
};
const gauss = () => Math.sqrt(-2 * Math.log(1 - next())) * Math.cos(2 * Math.PI * next());
const months = Array.from({ length: 600 }, () => Math.round((Math.exp(0.0056 + 0.043 * gauss()) - 1) * 1e5) / 1e5);

const preset = (key, name, levers) => ({ key, name, levers });

// ---------- the answer ----------
const WHAT_IF = {
  status: 'ok',
  note: null,
  as_of: '2026-11-09',
  plan: { name: 'Sample flight plan', written: '2026-11-02' },
  start: { date: '2026-11-09', value: 16307.84 },
  target: 700000,
  goal_age: 45,
  goal_date: '2034-07-01',
  born: '1989-07-01',
  inflation_pct: 3,
  block: 12,
  cases: [
    { key: 'hist', name: 'Like the past', real_return_pct: 6.5 },
    { key: 'fcst', name: 'Forecasters', real_return_pct: 3.5 },
  ],
  case: 'hist',
  market: { from: '1976-11-30', to: '2026-10-31', months },
  deposits: { monthly: 2000, from: '2026-12-01', payroll_monthly: 600, later: { monthly: 400, from: '2028-07-01', note: 'Once the emergency fund is full' }, first_months: null },
  pay: { gross_year: 90000, keep_on_raises: 0.65, raise_month: 4 },
  levers: { raise_pct: 8, raise_saved_pct: 80, jump_pct: null, jump_date: null },
  presets: [
    preset('A', 'Keep going as is', { monthly: 1000, raise_pct: 3, raise_saved_pct: 0, jump_pct: null, jump_date: null }),
    preset('B', 'The spending plan', { monthly: 2000, raise_pct: 8, raise_saved_pct: 80, jump_pct: null, jump_date: null }),
    preset('C', 'Plan plus bigger raises', { monthly: 2000, raise_pct: 10, raise_saved_pct: 100, jump_pct: null, jump_date: null }),
    preset('D', 'Plan plus one big jump', { monthly: 2000, raise_pct: 8, raise_saved_pct: 80, jump_pct: 80, jump_date: '2029-07-01' }),
  ],
};

save('engine.what-if', WHAT_IF);
save('engine.what-if.empty', { ...WHAT_IF, status: 'not_ready', note: 'The flight plan does not carry your pay and raises yet.', market: null, pay: null, presets: [] });
save('engine.what-if.nopay', { ...WHAT_IF, pay: null, levers: null, presets: [] });
save('engine.what-if.fresh', { status: 'not_ready', note: 'No flight plan is loaded yet.', as_of: null, plan: null });
save('engine.what-if.never', { status: 'not_ready', note: 'No flight plan is loaded yet.', as_of: null, plan: null });

// ---------- the household model's made-up numbers ----------
const PARAMS = {
  infl: 0.03, infl_sd: 0, real_ret: 0.035, real_ret_sd: 0, cash_only: 0, gross: 90000, raise_mode: 1, raise_fixed: 0.1, jump_month: -1, jump_pct: 1,
  merit_mean: 0.033, merit_zero: 0.15, merit_sd: 0.012, promo_rate: 0.09, promo_raise: 0.09, promo_sd: 0.03, move_rate: 0.13, move_raise: 0.07,
  move_sd: 0.08, move_floor: -0.1, layoff: 0.06, out_median: 3.2, out_logsd: 0.75, reemp_mean: -0.03, reemp_sd: 0.13, crash_link: 4,
  force_layoff_month: -1, force_layoff_len: 0, ui_week: 350, ui_weeks: 12, cobra: 550, k401_pct: 0.06, match_pct: 0.03, k401_cap: 25500, hsa_ee: 100,
  hsa_er: 25, hsa_cap: 4500, other_check: 0, nc: 0.0399, fund_check: 200, fund_target: 10000, fund_start: 1000, spend_now: 1, spend_level: 3100,
  spend_logsd: 0.094, spend_block: 3, rent: 1200, util: 150, rent_growth: 0.035, policy: 0, transfer: 2000, transfer_index: 1, save_share: 1,
  buffer: 500, apr: 0.24, card_limit: 12000, cash_start: 1000, card_start: 0, big_sell: 0.5, big_trim_at: 0.15, big_trim_to: 0.1, big_dead: 0,
  big_plan: 0.5, big_sold_cost: 8000, loss_cf: 0, big_basis_x: 2, cg: 0.19, drag: 0.0022, beta_big: 2, vol_big: 0.8, beta_theme: 1.15,
  vol_theme: 0.27, beta_co: 1.4, vol_co: 0.36, mkt_vol: 0.167, goal: 700000, lump_month: -1, lump: 0, crash_month: -1, crash_pct: 0.35,
  cost_month: -1, cost: 0,
};
const weeks = (n) => {
  const raw = Array.from({ length: n }, () => 0.45 + 1.4 * next() ** 1.6);
  const mean = raw.reduce((a, b) => a + b, 0) / n;
  return raw.map((v) => Math.round((v / mean) * 1e6) / 1e6);
};
const real = Array.from({ length: 720 }, () => Math.round((Math.exp(0.0033 + 0.043 * gauss()) - 1) * 1e5) / 1e5);
const paydays = () => {
  const out = new Array(360).fill(0);
  for (let day = Date.UTC(2027, 0, 8); ; day += 14 * 86400000) {
    const d = new Date(day);
    const month = (d.getUTCFullYear() - 2027) * 12 + d.getUTCMonth();
    if (month >= 360) return out;
    out[month] += 1;
  }
};
const spends = (key, name, spend_level) => ({ key, name, over: { spend_level, spend_logsd: 0.094, spend_now: 1 } });
const earns = (key, name, over) => ({ key, name, over });

const HOUSEHOLD = {
  status: 'ok',
  note: null,
  as_of: '2026-11-08',
  version: 1,
  starts: '2027-01',
  market: { from: '1966-11', to: '2026-10' },
  cases: {
    spending: [spends('today', "Today's spending", 3100), spends('halfway', 'Halfway', 2600), spends('less', 'Last year', 2100), spends('budget', 'The budget', 2120)],
    income: [
      earns('stay', 'Stay at this job', { move_rate: 0.05, move_raise: 0.06 }),
      earns('typical', 'Typical raises', { move_rate: 0.13, move_raise: 0.07 }),
      earns('active', 'Active job moves', { move_rate: 0.4, move_raise: 0.11, move_floor: 0 }),
      earns('bold', 'Bold job moves', { move_rate: 0.5, move_raise: 0.15, move_floor: 0.03 }),
      earns('steady', '+10% a year', { raise_mode: 0, raise_fixed: 0.1 }),
      earns('double', '+10% a year, pay doubles in 2029', { raise_mode: 0, raise_fixed: 0.1, jump_month: 30 }),
    ],
  },
  data: {
    us: real,
    geo: Math.exp((12 / real.length) * real.reduce((s, r) => s + Math.log1p(r), 0)) - 1,
    now: weeks(30),
    old: weeks(40),
    checks: paydays(),
    first: [1000, 1500, 1200, 100, 100, 100],
    params: PARAMS,
    mark: 90,
    age_months: 450,
    opening: [6500, 0, 1100, 1100, 550, 550, 2700, 1100, 1650, 550, 508],
    split: [0.64, 0, 0.08, 0.08, 0.1, 0.1, 0, 0],
    beta: [1, 0.5, 1.52, 0.75, 0.37, 1.4, 2.61, 1.15, 1, 1.53, 1],
    vol: [0.167, 0.141, 0.271, 0.158, 0.168, 0.36, 1.142, 0.27, 0.167, 0.277, 0.167],
  },
};
const NOT_LOADED = { status: 'not_ready', note: 'Your income, spending and card numbers are not loaded on the desk yet.', as_of: null };

save('engine.household', HOUSEHOLD);
['plan', 'nopay', 'empty', 'fresh', 'never'].forEach((name) => save(`engine.household.${name}`, NOT_LOADED));
