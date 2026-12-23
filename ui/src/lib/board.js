import { dayLabel } from './charts.js';
import { plural, usd } from './format.js';
import { signedPts } from './strategy.js';

export const BOARD_LINE = 'A statistical forecast, not a recommendation.';
export const YOUNG_DAYS = 126;
const MINUS = '−';

const TONE = { good: 'ok', watch: 'watch', bad: 'watch', plain: '' };

const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const text = (v) => (typeof v === 'string' && v.trim() ? v.trim() : null);
const list = (v) => (Array.isArray(v) ? v : []);

const tone = (sent) => TONE[sent] || '';

export function signedPct(v, d = 0) {
  if (v == null || Number.isNaN(v)) return '—';
  const s = Math.abs(v).toFixed(d);
  const zero = !/[1-9]/.test(s);
  return `${zero ? '' : v < 0 ? MINUS : '+'}${s}%`;
}

function sentences(words) {
  const t = text(words);
  if (!t) return [null, null];
  const cut = t.indexOf('. ');
  return cut < 0 ? [t, null] : [t.slice(0, cut + 1), t.slice(cut + 2).trim() || null];
}

// ---------- verdict cards ----------
export function splitNumber(words) {
  const t = text(words);
  if (!t) return { big: null, line: null, more: null };
  const paren = t.match(/^(.*?)\s*\(([^)]*)\)\s*$/);
  const main = paren ? paren[1] : t;
  const more = paren ? paren[2] : null;
  const lead = main.match(/^(\d[\d.,]*%?(?:\s+to\s+\d[\d.,]*%?)?)\s*(.*)$/);
  if (lead) return { big: lead[1], line: lead[2] || null, more };
  const inner = main.match(/^(.*?)\b(\d+ of \d+)\b\s*(.*)$/);
  if (inner) return { big: inner[2], line: main, more };
  return { big: null, line: main, more };
}

function verdict(v) {
  const name = text(v?.name);
  if (!name) return null;
  const sent = text(v.big) ? { big: text(v.big), line: text(v.line), more: text(v.more) } : splitNumber(v.number);
  const names = list(v.symbols).filter((s) => typeof s === 'string');
  const today = list(v.today).filter((s) => typeof s === 'string');
  const more = [sent.more, names.length ? `Names: ${names.join(', ')}.` : null, today.length ? `Leading now: ${today.join(', ')}.` : null].filter(Boolean);
  return { key: text(v.key) || name, name, verdict: text(v.verdict), tone: tone(v.tone), big: sent.big, line: sent.line, more };
}

// ---------- ranges ----------
function range(r) {
  const [lo, mid, hi] = list(r).map(num);
  return lo == null || mid == null || hi == null ? null : { lo, mid, hi };
}

export function scale(ranges) {
  const got = ranges.filter(Boolean);
  if (!got.length) return null;
  const lo = Math.min(0, ...got.map((r) => r.lo));
  const hi = Math.max(0, ...got.map((r) => r.hi));
  const span = hi - lo || 1;
  return { lo, hi, at: (v) => Math.max(0, Math.min(100, ((v - lo) / span) * 100)) };
}

function bar(r, sc, unit) {
  if (!r || !sc) return null;
  return { left: sc.at(r.lo), width: Math.max(1, sc.at(r.hi) - sc.at(r.lo)), tick: sc.at(r.mid), zero: sc.at(0), text: `${signedPct(r.lo)} to ${signedPct(r.hi)}${unit}`, mid: `${signedPct(r.mid, Math.abs(r.mid) < 10 && !Number.isInteger(r.mid) ? 1 : 0)}${unit}` };
}

// ---------- ranked names ----------
function ranked(rows) {
  const clean = list(rows).filter((r) => r && (text(r.n) || text(r.s)));
  const s12 = scale(clean.map((r) => range(r.r12)));
  const s5 = scale(clean.map((r) => range(r.r5)));
  return clean.map((r) => {
    const price = num(r.price);
    const ceiling = num(r.ceiling);
    const b5 = num(r.b5);
    const edge = num(r.e);
    const status = text(r.chip) || text(r.st);
    return {
      symbol: text(r.s) || text(r.n),
      name: text(r.n) || text(r.s),
      kind: text(r.k) || 'name',
      status,
      tone: tone(r.tone),
      odds: b5 == null ? '—' : `${Math.round(b5)}%`,
      year: bar(range(r.r12), s12, ''),
      five: bar(range(r.r5), s5, ' a year'),
      gain: num(r.g12) == null ? null : `${Math.round(r.g12)}%`,
      edge: edge == null || r.k === 'ref' ? null : `${signedPts(edge)} a year`,
      note: text(r.model_note),
      gate: price != null && ceiling != null ? { text: `${usd(price, { cents: true })} against a ceiling of ${usd(ceiling, { cents: true })}`, chip: price <= ceiling ? { t: 'Under the ceiling', tone: 'ok' } : { t: 'Over the ceiling', tone: 'watch' } } : null,
    };
  });
}

// ---------- holdings ----------
function holdings(rows) {
  const clean = list(rows)
    .filter((r) => r && (text(r.n) || text(r.s)))
    .map((r) => ({ r, gap: num(r.gap_pts) ?? num(r.rel), year: num(r.gap_pts) == null || r.gap_from === 'year' }))
    .filter((x) => x.gap != null);
  const top = Math.max(1, ...clean.map((x) => Math.abs(x.gap)));
  return clean.map(({ r, gap, year }) => {
    const word = text(r.chip) || text(r.st);
    const pl = num(r.pl);
    const invested = num(r.invested);
    const first = text(r.first_buy);
    const rel = num(r.rel);
    const facts = [
      invested == null ? null : ['Put in', usd(invested)],
      first ? ['First bought', dayLabel(first.slice(0, 10), true)] : null,
      rel == null ? null : ['This year against the S&P 500', signedPts(rel)],
      pl == null ? null : ['Open gain or loss', usd(pl, { sign: true })],
      r.held === false ? ['On the desk', 'No position seen'] : null,
    ].filter(Boolean);
    return {
      symbol: text(r.s) || text(r.n),
      name: text(r.n) || text(r.s),
      gap: signedPts(gap),
      ahead: gap >= 0,
      share: (Math.abs(gap) / top) * 50,
      mark: year && r.gap_from !== null && r.k !== 'ref' ? 'this year only' : null,
      chip: word ? { t: word, tone: tone(r.tone) } : null,
      facts,
      note: text(r.model_note),
    };
  });
}

// ---------- paper strategies ----------
function paper(p) {
  const bar = num(p?.young_days) ?? YOUNG_DAYS;
  return list(p?.rows)
    .filter((r) => r && (text(r.name) || text(r.id)))
    .map((r) => {
      const traded = num(r.trading_days);
      const young = typeof r.young === 'boolean' ? r.young : traded != null && traded < bar;
      const word = text(r.chip) || (young ? 'Too young' : null);
      return { id: text(r.id) || text(r.name), picks: r.kind === 'list', name: text(r.name) || text(r.id), ahead: num(r.ahead_pts) == null ? '—' : signedPts(r.ahead_pts), days: traded != null ? plural(traded, 'trading day') : num(r.days) != null ? plural(r.days, 'day') : null, young, chip: word ? { t: word, tone: tone(r.tone) } : null };
    });
}

// ---------- the board ----------
export function board(d) {
  if (!d || typeof d !== 'object' || d.status === 'not_ready') return null;
  const cards = list(d.verdicts).map(verdict).filter(Boolean);
  const names = ranked(d.ranked);
  if (!cards.length && !names.length) return null;
  const [line, rest] = sentences(d.is);
  const lib = d.library && typeof d.library === 'object' ? d.library : null;
  const tested = num(lib?.tested);
  const through = text(d.prices_through);
  const m = d.method && typeof d.method === 'object' ? d.method : {};
  return {
    line: line || BOARD_LINE,
    through: through ? `Prices through ${dayLabel(through.slice(0, 10))}` : null,
    disclosure: text(d.disclosure),
    cards,
    names,
    holdings: holdings(d.holdings),
    paper: paper(d.paper),
    library: tested == null ? null : { tested, held: num(lib.held_up) ?? 0, text: `${tested} tested, ${num(lib.held_up) ?? 0} held up` },
    notes: [rest, text(m.range) ? `Ranges: ${text(m.range)}.` : null, text(m.not_counted) ? `Not counted: ${text(m.not_counted)}.` : null, d.model && d.model.status !== 'ok' ? text(d.model.note) : null, text(d.paper?.note), num(d.paper?.retired) ? `${plural(d.paper.retired, 'retired paper run')} left out.` : null, text(d.note)].filter(Boolean),
  };
}
