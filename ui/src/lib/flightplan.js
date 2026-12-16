import { postJson } from './api.js';
import { dayLabel } from './charts.js';
import { plainLine } from './jobs.js';

const BASE = '/api/decisions/flight-plan/checkpoints/';
const STATE = { ahead: { t: 'Coming up', tone: '' }, due: { t: 'Due', tone: 'info' }, passed: { t: 'Passed', tone: 'ok' }, missed: { t: 'Not met', tone: '' } };
const ACTION = { now: 'Due now', soon: 'Coming up', later: 'Later' };
const SAID = { done: 'Marked passed.', pass: 'Marked not met.', undo: 'Your mark is cleared.' };
export const CHECKPOINTS_SHOWN = 5;

const words = (v) => (typeof v === 'number' && Number.isFinite(v) ? String(v) : plainLine(v));
const cap = (s) => `${s[0].toUpperCase()}${s.slice(1)}`;

// ---------- one checkpoint ----------
export function actPath(act, method, tail = '') {
  if (!act || act.method !== method || typeof act.path !== 'string' || !act.path.startsWith(BASE)) return null;
  const rest = act.path.slice(BASE.length);
  const key = tail ? (rest.endsWith(`/${tail}`) ? rest.slice(0, -tail.length - 1) : '') : rest;
  return key && !key.includes('/') ? act.path : null;
}

export function checkpointRow(c) {
  const state = STATE[c.state] ? c.state : 'ahead';
  const mine = c.judged_by === 'you';
  const judged = state === 'passed' || state === 'missed';
  const source = plainLine(c.source);
  const undo = actPath(c.undo, 'DELETE');
  return {
    key: c.key,
    stamp: dayLabel(c.date || '') || null,
    name: plainLine(c.name) || 'A checkpoint with no name yet',
    state,
    chip: STATE[state],
    value: words(c.value),
    pass: plainLine(c.pass),
    source: mine ? 'You judge this one' : source ? cap(source) : null,
    reason: plainLine(c.reason),
    mine,
    judged,
    done: undo ? null : actPath(c.done, 'POST', 'done'),
    passOn: undo ? null : actPath(c.pass_on, 'POST', 'pass'),
    undo,
  };
}

// ---------- the list ----------
export function checkpoints(d) {
  const rows = (Array.isArray(d?.items) ? d.items : []).filter((c) => c && c.key).map(checkpointRow);
  const due = rows.filter((r) => r.state === 'due');
  const ahead = rows.filter((r) => r.state === 'ahead');
  const judged = rows.filter((r) => r.judged);
  return { plan: plainLine(d?.plan), open: [...due, ...ahead], judged, due: due.length, empty: !rows.length };
}

// ---------- the Bridge card ----------
export function flightCard(d) {
  const c = d?.card;
  if (!c || typeof c !== 'object') return null;
  const asOf = typeof c.as_of === 'string' ? c.as_of.slice(0, 10) : null;
  const a = c.next_action;
  const p = c.next_checkpoint;
  const text = plainLine(a?.text);
  const until = a && typeof a.due_to === 'string' && a.due_to !== a.due_from && !(asOf && a.due_to < asOf) ? dayLabel(a.due_to) : '';
  const action = text ? { text, stamp: dayLabel(a.due_from || a.due_to || '') || null, line: [ACTION[a.state] || null, until ? `to ${until}` : null].filter(Boolean).join(' · ') || null } : null;
  const point = p && p.key ? checkpointRow(p) : null;
  const scenario = plainLine(c.scenario);
  if (!action && !point && !scenario) return null;
  return { plan: plainLine(c.plan?.name), action, point, scenario };
}

// ---------- his own verdict ----------
export async function markCheckpoint(kind, path) {
  try {
    await postJson(path, null, kind === 'undo' ? { method: 'DELETE' } : undefined);
    return SAID[kind];
  } catch (e) {
    if (e.status === 404) return 'That checkpoint is no longer in your flight plan.';
    throw e;
  }
}
