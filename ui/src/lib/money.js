import { periodStart } from './charts.js';

const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
export const SMALLEST = 0.03;

// ---------- his line and the index line, from the same starting point ----------
export function against(mine, index, period) {
  const rows = (Array.isArray(mine?.rows) ? mine.rows : []).filter((r) => r && r.date && num(r.value) != null);
  if (rows.length < 2) return null;
  const spx = new Map((Array.isArray(index?.rows) ? index.rows : []).filter((r) => r && num(r.value) != null).map((r) => [r.date, r.value]));
  const start = periodStart(period, rows[rows.length - 1].date);
  const cut = start ? rows.findIndex((r) => r.date >= start) : 0;
  if (cut < 0) return null;
  const base = Math.max(0, cut - 1);
  const shown = rows.slice(base);
  if (shown.length < 2) return null;
  const from = shown[0];
  const their = spx.get(from.date) ?? null;
  const lift = their == null ? null : from.value - their;
  const you = shown.map((r) => r.value);
  const them = shown.map((r) => (lift == null || !spx.has(r.date) ? null : spx.get(r.date) + lift));
  const lastThem = [...them].reverse().find((v) => v != null) ?? null;
  const at = them.lastIndexOf(lastThem);
  return { x: shown.map((r) => r.date), you, them, from: from.date, gap: lastThem == null ? null : you[at] - lastThem, whole: base === 0 };
}

export function gapWords(gap, period) {
  const when = { '1M': 'over the past month', '3M': 'over three months', YTD: 'this year', '1Y': 'over the past year', MAX: 'since the start' }[period] || '';
  if (gap == null) return null;
  if (Math.abs(gap) < 1) return { state: 'even', big: 'Even', text: `with the S&P 500 ${when}` };
  return { state: gap > 0 ? 'ahead' : 'behind', big: gap > 0 ? 'Ahead' : 'Behind', text: `the S&P 500 ${when}` };
}

// ---------- each holding, with both ways to colour it ----------
export function holdings(symbols = [], cost = {}, names = {}, cash = 0) {
  const total = symbols.reduce((s, r) => s + Math.max(0, r.value), 0) + Math.max(0, cash);
  if (!total) return [];
  const rows = symbols
    .filter((r) => r.value > 0)
    .map((r) => {
      const paid = num(cost[r.symbol]);
      return { symbol: r.symbol, name: names[r.symbol] || r.symbol, value: r.value, share: r.value / total, day: num(r.change_pct), dayUsd: num(r.day_change), all: paid > 0 ? r.value / paid - 1 : null, allUsd: paid > 0 ? r.value - paid : null, cash: false };
    });
  if (cash > 0) rows.push({ symbol: 'Cash', name: 'Cash', value: cash, share: cash / total, day: null, dayUsd: null, all: null, allUsd: null, cash: true });
  return rows.sort((a, b) => b.value - a.value);
}

export function blockFill(v, full) {
  const t = Math.max(-1, Math.min(1, v / full));
  return `color-mix(in oklab, ${t >= 0 ? 'var(--up)' : 'var(--dn)'} ${Math.round(Math.abs(t) * 58)}%, var(--mid))`;
}

// ---------- blocks sized by value ----------
function worst(row, side, scale) {
  const area = row.reduce((s, r) => s + r.w, 0) * scale;
  const depth = area / side;
  return Math.max(...row.map((r) => {
    const long = (r.w * scale) / depth;
    return Math.max(long / depth, depth / long);
  }));
}

export function blocks(rows, width, height) {
  if (!rows.length || !(width > 0) || !(height > 0)) return [];
  const list = rows.map((r) => ({ ...r, w: Math.max(r.share, SMALLEST) })).sort((a, b) => b.w - a.w);
  const scale = (width * height) / list.reduce((s, r) => s + r.w, 0);
  const out = [];
  let x = 0;
  let y = 0;
  let w = width;
  let h = height;
  let i = 0;
  while (i < list.length) {
    const side = Math.min(w, h);
    const row = [list[i]];
    let best = worst(row, side, scale);
    while (i + row.length < list.length) {
      const next = worst([...row, list[i + row.length]], side, scale);
      if (next > best) break;
      row.push(list[i + row.length]);
      best = next;
    }
    const depth = (row.reduce((s, r) => s + r.w, 0) * scale) / side;
    let along = 0;
    for (const r of row) {
      const long = (r.w * scale) / depth;
      out.push(w >= h ? { ...r, x, y: y + along, wide: depth, tall: long } : { ...r, x: x + along, y, wide: long, tall: depth });
      along += long;
    }
    if (w >= h) {
      x += depth;
      w -= depth;
    } else {
      y += depth;
      h -= depth;
    }
    i += row.length;
  }
  return out;
}
