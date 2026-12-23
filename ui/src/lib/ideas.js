import { board } from './board.js';
import { plainDays } from './caps.js';
import { dayLabel } from './charts.js';
import { usd } from './format.js';
import { cleanSymbol } from './research.js';
import { todayEt } from './tax.js';

const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);

export const AMOUNT = { min: 50, max: 5000, step: 50, start: 500 };
export const startAt = (ready) => (ready >= AMOUNT.min ? Math.min(AMOUNT.start, Math.floor(ready / AMOUNT.step) * AMOUNT.step) : AMOUNT.start);
export const FUNDING = [
  { v: 'cash', t: 'Cash I have' },
  { v: 'deposit', t: 'My next deposit' },
];
export const WHY = ['Long-term hold', 'Fits my plan', 'Good price right now'];

// ---------- a fund named in brackets is the one to buy ----------
function buyable(r) {
  const inside = /\(([A-Z]{2,6})\)\s*$/.exec(String(r.n || ''));
  return r.k === 'ref' && inside ? inside[1] : cleanSymbol(r.s);
}

const plainName = (n, s) => String(n || s).replace(/\s*\(.*\)\s*$/, '') || s;

// ---------- names worth a look ----------
export function ideas(d) {
  const b = board(d);
  if (!b) return null;
  const raw = (Array.isArray(d.ranked) ? d.ranked : []).filter((r) => r && r.k !== 'basket');
  const shown = new Map(b.names.map((n) => [n.symbol, n]));
  const rows = raw
    .map((r) => {
      const symbol = buyable(r);
      const n = shown.get(String(r.s || r.n || '').trim());
      if (!symbol || !n) return null;
      const range = Array.isArray(r.r12) && r.r12.length === 3 && r.r12.every((v) => num(v) != null) ? r.r12 : null;
      const price = num(r.price);
      const ceiling = num(r.ceiling);
      return {
        key: String(r.s || symbol),
        symbol,
        name: plainName(r.n, symbol),
        bar: r.k === 'ref',
        chip: n.status ? { t: n.status, tone: n.tone } : null,
        beats: num(r.b5),
        up: num(r.g12),
        range,
        price: r.k === 'ref' ? null : price,
        ceiling: ceiling != null && price != null ? { value: ceiling, under: price <= ceiling } : null,
        note: n.note,
      };
    })
    .filter(Boolean);
  return { rows, line: b.line, disclosure: b.disclosure, through: b.through };
}

// ---------- the same name on the discount list ----------
export function onSale(d) {
  const out = {};
  (Array.isArray(d?.rows) ? d.rows : []).forEach((r) => {
    if (r && r.symbol && r.group === 'buy') out[r.symbol] = r.stance_label || 'Worth buying now';
  });
  return out;
}

// ---------- cash a buy can use today ----------
export const spendable = (d, cash) => num(d?.cash?.spendable_usd) ?? num(cash) ?? 0;

export function readyWords(d, ready) {
  if (ready > 0) return `${usd(ready)} ready`;
  const keep = num(d?.cash?.keep_usd);
  return keep > 0 ? `None above the ${usd(keep)} your plan keeps` : 'None ready today';
}

// ---------- when his plan starts new money, and what it says about a name ----------
export function planHolds(d, now = new Date()) {
  const from = d?.cash?.new_money_starts;
  const starts = typeof from === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(from) && from > todayEt(now) ? dayLabel(from) : null;
  const why = {};
  (Array.isArray(d?.rows) ? d.rows : []).forEach((r) => {
    if (r?.symbol && r.size?.limited_by === 'flight plan' && typeof r.size.note === 'string') why[r.symbol] = plainDays(r.size.note);
  });
  return { starts, why };
}

// ---------- a year from now, in dollars ----------
export function inAYear(row, amount) {
  if (!row?.range || !amount) return null;
  const [lo, mid, hi] = row.range.map((v) => amount * (1 + v / 100));
  const top = Math.max(hi, amount) * 1.04;
  const X = (v) => Math.max(0, Math.min(100, (v / top) * 100));
  return { lo, mid, hi, left: X(lo), width: Math.max(1, X(hi) - X(lo)), tick: X(mid), now: X(amount) };
}

// ---------- does it fit his rules ----------
const VERDICT = { clear: { t: 'Fits your rules', tone: 'ok' }, flagged: { t: 'Worth a second look', tone: 'watch' }, blocked: { t: 'Against your rules', tone: 'watch' } };
export const LAMP = { concentration: 'Size', drift_after: 'Mix', funding: 'Cash', wash_sales: 'Wash sale', lots_tax: 'Tax', plan_rules: 'Rules' };

export function lampWords(detail) {
  const t = plainDays(detail) || '';
  const broke = /^Breaks ([a-z0-9_, -]+)\.$/.exec(t);
  return broke ? `Breaks your rule: ${broke[1].replace(/[-_]/g, ' ')}.` : t;
}

export function fit(d) {
  if (!d || !Array.isArray(d.lights)) return null;
  const lights = d.lights.map((l) => ({ id: l.id, name: LAMP[l.id] || l.label || l.id, ok: l.status === 'ok', text: lampWords(l.detail) }));
  const loud = lights.filter((l) => !l.ok);
  const shares = num(d.trade?.shares);
  const price = num(d.trade?.price);
  return { ...(VERDICT[d.status] || VERDICT.flagged), state: d.status, lights, loud, shares, price, buys: shares != null && price != null ? `${shares < 10 ? shares.toFixed(2) : Math.round(shares * 10) / 10} shares at ${usd(price, { cents: true })}` : null };
}

export function draftOf({ row, amount, account, funding, thesis }) {
  return { kind: 'buy', symbol: row.symbol, account, amount_usd: amount, funding, thesis: thesis.trim(), title: `Buy ${usd(amount)} of ${row.symbol}` };
}
