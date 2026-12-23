import { dayLabel } from './charts.js';
import { plural } from './format.js';
import { plainLine } from './jobs.js';
import { signedPct, signedPts } from './strategy.js';

export const PICKS_SHOWN = 8;
const PROVEN_T = 2;
const STATE = { 'waiting for prices': 'Waiting for prices', 'stopped trading': 'Stopped trading' };

const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const day = (v) => (typeof v === 'string' && v.length >= 10 ? dayLabel(v.slice(0, 10), true) || null : null);

// ---------- one company on the list ----------
function company(r) {
  const ret = num(r.return_pct);
  const ahead = num(r.ahead_pts);
  return { symbol: r.symbol, name: plainLine(r.name) || r.symbol, ret: ret == null ? null : signedPct(ret), ahead: ahead == null ? null : signedPts(ahead), up: ahead != null && ahead > 0, state: STATE[r.state] || null };
}

// ---------- what the rule did in the past, a year on average ----------
function testedLine(t) {
  const pts = num(t?.ahead_pts);
  if (pts == null) return null;
  const years = num(t.from) != null && num(t.to) != null ? ` on ${t.from} to ${t.to}` : '';
  const luck = num(t.t) == null || Math.abs(t.t) < PROVEN_T ? ', which could still be luck' : '';
  return `The rule was ${Math.abs(pts).toFixed(1)} points a year ${pts < 0 ? 'behind' : 'ahead'} when tested${years}${luck}.`;
}

// ---------- a list of picks, bought once and held ----------
export function pickList(d, id) {
  const l = (Array.isArray(d?.lists) ? d.lists : []).find((x) => x && x.id === id);
  if (!l) return null;
  const rows = (Array.isArray(l.rows) ? l.rows : []).filter((r) => r && r.symbol).map(company);
  const priced = rows.filter((r) => r.ahead != null).length;
  const ahead = num(l.names_ahead);
  const typical = num(l.typical_pct);
  const need = num(l.to_prove_pts);
  const start = day(l.starts);
  const end = day(l.ends);
  return {
    rule: plainLine(l.rule),
    facts: [start ? ['Bought', start] : null, end ? ['Held until', end] : null, ahead != null && priced ? ['Companies ahead', `${ahead} of ${priced}`] : null, typical == null ? null : ['Typical company', signedPct(typical)]].filter(Boolean),
    notes: [need == null ? null : `Needs to finish about ${Math.round(need)} points ahead${end ? ` on ${end}` : ''} to rule out luck.`, testedLine(l.tested), plainLine(l.left_out)].filter(Boolean),
    rows,
    more: rows.length > PICKS_SHOWN ? `Show all ${plural(rows.length, 'company', 'companies')}` : null,
  };
}
