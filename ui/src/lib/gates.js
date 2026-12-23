import { postJson } from './api.js';
import { dayLabel } from './charts.js';
import { plural } from './format.js';
import { plainLine } from './jobs.js';
import { plainDays } from './caps.js';

const GATE = { pass: { t: 'Passes', tone: 'ok' }, fail: { t: 'Fails', tone: '' }, no_data: { t: 'No data', tone: '' }, flagged: { t: 'Flagged, your call', tone: 'watch' } };
const SOURCE = { plan: 'In your plan', watchlist: 'On your watchlist', list: 'On the growth picks list' };
const FLAG_PATH = '/api/engine/gates/flag';
const int = (v) => (Number.isInteger(v) ? v : null);

// ---------- one gate of one company ----------
function gateRow(g, defs) {
  const status = GATE[g.status] ? g.status : 'no_data';
  const def = defs[g.n] || {};
  const flags = (Array.isArray(g.detail?.flags) ? g.detail.flags : [])
    .filter((f) => f && typeof f.accession === 'string' && f.accession)
    .map((f) => ({
      accession: f.accession,
      filed: dayLabel(f.filed || '', true) || null,
      what: (Array.isArray(f.what) ? f.what : []).map(plainLine).filter(Boolean).join(', ') || 'A filing the desk flags',
      url: typeof f.url === 'string' && /^https:\/\//.test(f.url) ? f.url : null,
      cleared: Boolean(f.cleared),
    }));
  return { n: g.n, short: plainLine(def.short) || `Gate ${g.n}`, rule: plainLine(def.rule), status, chip: GATE[status], line: plainDays(g.line), flags };
}

// ---------- one company ----------
function companyRow(r, defs) {
  const list = (Array.isArray(r.gates) ? r.gates : []).filter((g) => g && int(g.n) != null).map((g) => gateRow(g, defs));
  const flagged = list.some((g) => g.status === 'flagged');
  const judged = list.length > 0 && !list.some((g) => g.status === 'no_data');
  const passes = r.passes_today === true && !flagged;
  const passed = int(r.passed);
  const of = int(r.of);
  const scored = int(r.scored);
  const year = dayLabel(r.fiscal_year_end || '', true);
  const filed = dayLabel(r.filed || '', true);
  const word = plainLine(r.plan_status);
  return {
    symbol: r.symbol,
    name: plainLine(r.name) || r.symbol,
    rank: int(r.rank),
    verdict: plainLine(r.verdict) || (passes ? 'Passes today' : 'Not judged yet'),
    tone: passes ? 'ok' : flagged ? 'watch' : '',
    passes,
    count: passed == null || of == null ? null : scored != null && scored < of ? `${passed} of ${scored} scored` : `${passed} of ${of} gates`,
    planSays: plainLine(r.plan_says),
    planWord: word ? `Plan says ${word}` : null,
    differs: Boolean(word) && judged && (word.toLowerCase() === 'passes') !== passes,
    source: [SOURCE[r.source] || null, r.held ? 'held' : null].filter(Boolean).join(' · ') || null,
    figures: year ? `Figures from the year ending ${year}${filed ? `, filed ${filed}` : ''}.` : null,
    gates: list,
  };
}

// ---------- the whole answer ----------
export function gates(d) {
  if (!d) return { state: 'none', rows: [], disclosure: null };
  const defs = Object.fromEntries((Array.isArray(d.gates) ? d.gates : []).filter((g) => g && int(g.n) != null).map((g) => [g.n, g]));
  const rows = (Array.isArray(d.rows) ? d.rows : []).filter((r) => r && typeof r.symbol === 'string' && r.symbol).map((r) => companyRow(r, defs));
  const c = d.counts || {};
  const passing = int(c.passing) ?? rows.filter((r) => r.passes).length;
  const flagged = int(c.flagged) ?? 0;
  const noData = int(c.no_data) ?? 0;
  const sent = /^(\d+ of \d+|\S+)\s+(.+)$/.exec(plainLine(d.headline) || '');
  const note = plainDays(d.note);
  return {
    state: rows.length ? 'ok' : 'empty',
    note,
    scoredNote: rows.length ? note : null,
    plan: plainLine(d.plan?.name),
    disclosure: plainLine(d.disclosure),
    rows,
    total: rows.length,
    passing,
    head: !rows.length ? null : sent ? sent[1] : `${passing} of ${rows.length}`,
    sub: !rows.length ? null : sent ? sent[2] : ['pass today', flagged ? `${flagged} flagged` : null, noData ? `${plural(noData, 'name')} short on data` : null].filter(Boolean).join(' · '),
    defs: Object.values(defs)
      .sort((a, b) => a.n - b.n)
      .map((g) => ({ n: g.n, short: plainLine(g.short) || `Gate ${g.n}`, rule: plainLine(g.rule) })),
    caveats: (Array.isArray(d.caveats) ? d.caveats : []).map(plainLine).filter(Boolean),
  };
}

// ---------- his call on a flagged filing ----------
export async function setFlag(accession, cleared) {
  try {
    await postJson(FLAG_PATH, { accession, cleared });
    return cleared ? 'Flag cleared. The scorecard is re-scored.' : 'Flag restored. The scorecard is re-scored.';
  } catch (e) {
    if (e.status === 400) return 'The desk does not hold that filing any more.';
    throw e;
  }
}
