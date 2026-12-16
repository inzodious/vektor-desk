import { postJson } from './api.js';
import { dayLabel } from './charts.js';
import { plainLine } from './jobs.js';

const STATE = { open: 'Due now', partial: 'Partly done' };
const UNDO_BASE = '/api/decisions/next-steps/';
const BADGE = { yes: 'Lab backs it', no_edge: 'No clear edge', no: 'Lab disagrees' };

// ---------- one row ----------
function evidenceOf(s, readings) {
  if (s.backed === 'untested') return { tests: [], chip: null };
  const list = (Array.isArray(s.evidence) ? s.evidence : []).filter((e) => e && typeof e === 'object');
  const tests = list.filter((e) => plainLine(e.sentence) || plainLine(e.title)).map((e, k) => ({ key: e.row || `t${k}`, row: typeof e.row === 'string' && e.row ? e.row : null, title: plainLine(e.title), sentence: plainLine(e.sentence) }));
  const words = plainLine(readings?.[s.backed]) || plainLine(list[0]?.words);
  return { tests, chip: words ? { text: BADGE[s.backed] || words, words, tone: s.backed === 'no' ? 'watch' : '' } : null };
}

function span(from, to) {
  const a = dayLabel(from || '');
  const b = dayLabel(to || '');
  return a && b ? `${a} to ${b}` : a || (b ? `until ${b}` : '');
}

export function readWords(read) {
  if (!read || typeof read !== 'object') return null;
  const when = span(read.date, read.until);
  if (!when) return null;
  const phrase = plainLine(read.phrase);
  return `read as ${when}${phrase ? `, from “${phrase}”` : ''}`;
}

export function undoPath(undo) {
  return undo && undo.method === 'DELETE' && typeof undo.path === 'string' && undo.path.startsWith(UNDO_BASE) && undo.path.length > UNDO_BASE.length ? undo.path : null;
}

export function closePath(act, tail) {
  return act && act.method === 'POST' && typeof act.path === 'string' && act.path.startsWith(UNDO_BASE) && act.path.endsWith(`/${tail}`) && act.path.length > UNDO_BASE.length + tail.length + 1 ? act.path : null;
}

function coveredBy(c) {
  if (!c || typeof c.id !== 'string' || !c.id) return null;
  const on = dayLabel(c.date || '');
  const text = plainLine(c.text);
  return { text: 'Covered by your plan', words: `${text ? `Your plan has this step: ${text}` : 'Your plan has a step for this'}${on ? `, on ${on}` : ''}.` };
}

export function stepRow(s, readings = null, asOf = null) {
  const date = dayLabel(s.date || '');
  const mine = s.source === 'you';
  const done = closePath(s.done, 'done');
  const over = !!done && !!asOf && typeof s.until === 'string' && s.until < asOf;
  const until = over ? '' : dayLabel(s.until || '');
  const read = mine ? readWords(s.read) : null;
  const window = date && until ? `to ${until}` : !date && until ? `Until ${until}` : null;
  const meta = [mine ? 'Your words' : null, STATE[s.status] || null, window, plainLine(s.when)].filter(Boolean);
  const queued = s.completes === 'you' && typeof s.ref?.decision_id === 'string' ? s.ref.decision_id : null;
  return {
    id: s.id,
    symbol: s.symbol || null,
    mine,
    stamp: date || null,
    text: plainLine(s.text) || 'A step with no words yet',
    detail: plainLine(s.detail),
    meta: meta.join(' · ') || null,
    read,
    why: plainLine(s.why),
    basis: plainLine(s.basis),
    changes: plainLine(s.changes_if),
    queue: queued ? `/decisions?d=${encodeURIComponent(queued)}` : null,
    done,
    undo: mine || done ? undoPath(s.undo) : null,
    covered: coveredBy(s.covered_by),
    ...evidenceOf(s, readings),
  };
}

// ---------- the list ----------
export function nextSteps(d) {
  const asOf = typeof d?.as_of === 'string' ? d.as_of.slice(0, 10) : null;
  const rows = (list) => (Array.isArray(list) ? list : []).filter((s) => s && s.id).map((s) => stepRow(s, d?.readings, asOf));
  const items = rows(d?.items);
  const standing = rows(d?.standing);
  const days = Number(d?.days) > 0 ? Number(d.days) : 90;
  return { items, standing, days, empty: !items.length && !standing.length };
}

// ---------- a pass that became a step ----------
export function addedStep(out) {
  const s = out?.step;
  if (!s || typeof s !== 'object' || !s.id) return null;
  const row = stepRow(s);
  return { id: row.id, text: row.text, read: row.read, undo: row.undo };
}

export async function doneStep(path) {
  try {
    await postJson(path, null);
    return 'Marked done. It is off your next steps.';
  } catch (e) {
    if (e.status === 404 || e.status === 409) return 'It had already left your next steps.';
    throw e;
  }
}

export async function undoStep(path) {
  try {
    await postJson(path, null, { method: 'DELETE' });
    return 'Taken off your next steps.';
  } catch (e) {
    if (e.status === 404 || e.status === 409) return 'It had already left your next steps.';
    throw e;
  }
}
