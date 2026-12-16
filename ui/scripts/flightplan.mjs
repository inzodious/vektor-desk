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
