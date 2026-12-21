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
