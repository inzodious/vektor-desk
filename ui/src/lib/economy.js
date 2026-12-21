import { dayLabel } from './charts.js';
import { plainDays } from './caps.js';
import { count } from './format.js';

const TONE = { good: 'ok', watch: 'watch' };
const real = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const list = (v) => (Array.isArray(v) ? v : []);
const words = (v) => (typeof v === 'string' && v.trim() ? plainDays(v) : null);

export function gaugeValue(value, unit) {
  const v = real(value);
  if (v == null) return null;
  if (unit === 'count') return `${v < 0 ? '−' : ''}${count(Math.abs(v))}`;
  const digits = Number.isInteger(v) ? 0 : Math.abs(v) < 10 ? 2 : 1;
  const t = `${v < 0 ? '−' : ''}${Math.abs(v).toFixed(digits)}`;
  return unit === 'pts' ? `${t} pts` : `${t}%`;
}

// ---------- the economy in one line ----------
export function economy(d) {
  if (!d || d.status !== 'ok' || !words(d.badge)) return null;
  const odds = real(d.recession_odds_pct);
  return {
    badge: words(d.badge),
    tone: TONE[d.tone] || '',
    odds: odds == null ? null : Math.round(odds),
    line: words(d.line),
    note: words(d.note) === words(d.line) ? null : words(d.note),
    asOf: d.as_of ? dayLabel(d.as_of) : null,
    rows: list(d.rows)
      .filter((r) => r && r.name)
      .map((r) => ({ key: r.key || r.name, name: r.name, value: gaugeValue(r.value, r.unit), line: words(r.line), loud: r.state === 'watch' || r.state === 'stress' }))
      .filter((r) => r.value != null),
    next: list(d.next)
      .filter((n) => n && n.name && n.date)
      .slice(0, 3)
      .map((n) => ({ key: `${n.date}:${n.name}`, name: n.name, day: dayLabel(n.date) })),
  };
}
