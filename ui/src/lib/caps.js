import { dayLabel } from './charts.js';
import { pct, plural, usd } from './format.js';
import { plainLine } from './jobs.js';

const P = (v, d = 1) => pct(v / 100, d);
const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const BUCKET = { ok: { t: 'Inside', tone: '' }, over: { t: 'Over its cap', tone: 'watch' } };
const ALERT = { ok: { t: 'Inside', tone: '' }, watch: { t: 'Watch', tone: 'watch' }, act: { t: 'Act', tone: 'act' } };
const KIND = { bucket: 'Bucket cap', single: 'One-company cap', own: 'Its own cap' };

export const plainDays = (text) => (plainLine(text) || '').replace(/\b\d{4}-\d{2}-\d{2}\b/g, (day) => dayLabel(day) || day) || null;
const whole = (v) => P(v, Number.isInteger(v) ? 0 : 1);

// ---------- buckets ----------
function bucketRow(b) {
  const share = num(b.share_pct) ?? 0;
  const cap = num(b.cap_pct);
  const target = num(b.target_pct);
  const status = BUCKET[b.status] ? b.status : 'ok';
  const held = (Array.isArray(b.symbols) ? b.symbols : []).filter((s) => s && typeof s.symbol === 'string' && num(s.share_pct) != null);
  const parts = held.length ? held.map((s) => ({ symbol: s.symbol, share: s.share_pct, value: num(s.value) })) : share > 0 ? [{ symbol: plainLine(b.name) || b.key, share, value: num(b.value) }] : [];
  return {
    key: b.key,
    name: plainLine(b.name) || b.key,
    share,
    cap,
    target,
    status,
    chip: BUCKET[status],
    number: P(share),
    against: cap != null ? `cap ${whole(cap)}` : target != null ? `target ${whole(target)}` : null,
    value: num(b.value) != null ? usd(b.value) : null,
    rule: plainLine(b.rule),
    parts,
    listed: held.length > 0,
  };
}

// ---------- alerts ----------
function alertRow(a, names) {
  const stem = a.id.endsWith('_cap') ? a.id.slice(0, -4) : a.id;
  const symbols = (Array.isArray(a.symbols) ? a.symbols : []).filter((s) => typeof s === 'string');
  const kind = names[stem] ? 'bucket' : a.id === 'single_company' ? 'single' : 'own';
  const name = names[stem] || (symbols.length ? symbols.slice(0, 2).join(', ') : `${stem[0].toUpperCase()}${stem.slice(1).replace(/_/g, ' ')}`);
  const status = ALERT[a.status] ? a.status : 'ok';
  const share = num(a.share_pct);
  const cap = num(a.cap_pct);
  return { id: a.id, name, kind: KIND[kind], bucket: kind === 'bucket', status, chip: ALERT[status], number: share != null && cap != null ? `${P(share)} against ${whole(cap)}` : share != null ? P(share) : null, line: plainDays(a.line) };
}

// ---------- wash guard ----------
function guardRow(n) {
  const until = dayLabel(n.until || '');
  const days = num(n.days_left);
  return { symbol: n.symbol, text: until ? `No ${n.symbol} buys until ${until}` : `No ${n.symbol} buys for now`, days: days != null && days >= 0 ? `${plural(days, 'day')} left` : null, line: plainDays(n.line) };
}

// ---------- the whole answer ----------
export function caps(d) {
  const buckets = (Array.isArray(d?.buckets) ? d.buckets : []).filter((b) => b && typeof b.key === 'string').map(bucketRow);
  const names = Object.fromEntries(buckets.map((b) => [b.key, b.name]));
  const alerts = (Array.isArray(d?.alerts) ? d.alerts : []).filter((a) => a && typeof a.id === 'string' && a.id).map((a) => alertRow(a, names));
  const noBuy = (Array.isArray(d?.no_buy) ? d.no_buy : []).filter((n) => n && typeof n.symbol === 'string' && n.symbol).map(guardRow);
  const top = Math.max(20, ...buckets.map((b) => Math.max(b.share, b.cap ?? 0, b.target ?? 0))) * 1.06;
  const over = buckets.filter((b) => b.status === 'over').length;
  const allOver = over + alerts.filter((a) => !a.bucket && a.status === 'act').length;
  const says = (n) => (n ? `${n} over ${n === 1 ? 'its cap' : 'their caps'}` : 'All inside');
  const open = alerts.filter((a) => a.status !== 'ok').length;
  return {
    plan: plainLine(d?.plan?.name),
    buckets,
    alerts,
    noBuy,
    top,
    over,
    open,
    allOver,
    head: buckets.length ? says(over) : null,
    allHead: buckets.length ? says(allOver) : null,
    note: !buckets.length && d?.plan ? plainLine(d.note) : null,
    empty: !buckets.length && !noBuy.length,
  };
}
