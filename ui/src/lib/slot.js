import { dayLabel } from './charts.js';
import { pts, usd } from './format.js';
import { plainLine } from './jobs.js';
import { plainDays } from './caps.js';

const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const signed = (v) => (num(v) == null ? '—' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(1)}%`);

// ---------- the company slot against the S&P 500 ----------
export function slot(d) {
  if (!d || !d.plan) return { state: 'none' };
  const gap = num(d.gap_pts);
  const bench = plainLine(d.benchmark);
  const symbols = (Array.isArray(d.symbols) ? d.symbols : [])
    .filter((s) => s && typeof s.symbol === 'string' && s.symbol)
    .map((s) => ({ symbol: s.symbol, first: dayLabel(s.first || '', true) || '—', cost: num(s.cost) != null ? usd(s.cost) : '—', own: signed(s.return_pct), bench: signed(s.bench_return_pct), gap: num(s.gap_pts) != null ? pts(s.gap_pts / 100) : '—', held: s.held !== false }));
  return {
    state: typeof d.status === 'string' ? d.status : 'not_ready',
    verdict: plainLine(d.verdict) || 'Not read yet',
    tone: d.status === 'stop' || d.stops_new_money ? 'watch' : '',
    number: gap != null ? pts(gap / 100) : null,
    line: plainDays(d.line) || plainDays(d.note),
    bench: bench || 'S&P 500',
    symbols,
    notes: (Array.isArray(d.notes) ? d.notes : []).map(plainLine).filter(Boolean),
  };
}
