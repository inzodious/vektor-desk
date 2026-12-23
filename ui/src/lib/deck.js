import { dayLabel } from './charts.js';
import { kindName, lampSummary, lampsOf, needsReason, oneLine, originName } from './decisions.js';
import { checkpointRow } from './flightplan.js';
import { usd } from './format.js';
import { LAMP, lampWords } from './ideas.js';
import { stepRow } from './nextsteps.js';
import { accountLabel } from '../live/context.js';

const FUNDS = { cash: 'from cash', deposit: 'from the next deposit', margin: 'on margin' };
const NOTED = ['hold_off', 'memo', 'alert'];
const RANK = { place: 0, step: 1, decide: 1, check: 2 };
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export const AHEAD_SHOWN = 4;
export const REASONS = ['Too much risk', 'Breaks my rules', 'Not worth it'];

const list = (v) => (Array.isArray(v) ? v : []);
const dayOf = (v) => (typeof v === 'string' && v.length >= 10 ? v.slice(0, 10) : null);

export function stampOf(day) {
  if (!day) return null;
  const [, m, d] = day.split('-').map(Number);
  return { mon: MON[m - 1], day: String(d) };
}

function by(day, today, word = 'By') {
  if (!day || day < today) return 'Due now';
  if (day === today) return 'Last day';
  return `${word} ${dayLabel(day)}`;
}

// ---------- a step from his plan ----------
function planDone(s) {
  const r = s.ref || {};
  if (s.source !== 'plan' || !r.symbol || !r.step_id || s.completes === 'desk') return null;
  return { method: 'POST', path: `/api/decisions/plans/${encodeURIComponent(r.symbol)}/steps/${encodeURIComponent(r.step_id)}/done`, body: {} };
}

function stepCard(s, today) {
  const row = stepRow(s);
  const from = dayOf(s.date);
  const until = dayOf(s.until) || from;
  const act = row.done ? { method: 'POST', path: row.done, body: null } : planDone(s);
  return {
    id: s.id,
    kind: 'step',
    kick: s.source === 'you' ? 'You said' : 'Your plan',
    title: row.text,
    symbol: row.symbol,
    from,
    until,
    due: from && from > today ? `Starts ${dayLabel(from)}` : by(until, today),
    why: [row.why, row.detail].filter(Boolean).join(' ') || null,
    more: [row.basis, row.changes].filter(Boolean),
    go: act ? { ...act, label: 'Done', said: 'Done' } : null,
    skip: row.undo ? { method: 'DELETE', path: row.undo, body: null, label: 'Skip', said: 'Skipped' } : null,
    later: { local: true },
    broker: Boolean(row.symbol) || /fidelity/i.test(row.text),
    open: s.source === 'plan' && row.symbol ? `/portfolio/stocks?symbol=${encodeURIComponent(row.symbol)}` : null,
  };
}

// ---------- a question only he can answer ----------
function decideCard(d, today) {
  const base = `/api/decisions/${encodeURIComponent(d.id)}`;
  const ask = needsReason(d);
  const lamps = lampsOf(d);
  const act = lamps ? lamps.filter((l) => l.status !== 'ok') : [];
  const noted = NOTED.includes(d.kind);
  const expires = dayOf(d.expires_at);
  return {
    id: d.id,
    kind: 'decide',
    kick: originName(d.origin),
    title: d.title || kindName(d.kind),
    symbol: d.symbol || null,
    from: null,
    until: expires,
    due: expires ? by(expires, today) : 'Your call',
    why: oneLine(d.thesis) || null,
    against: oneLine(d.bear_case || d.skeptic?.counter_case) || null,
    warn: act.map((l) => ({ id: l.id, tone: l.status, name: LAMP[l.id] || l.label, text: lampWords(l.detail) })),
    lights: lampSummary(lamps),
    ask,
    go: { method: 'POST', path: `${base}/approve`, body: { reason: null }, label: noted ? 'Got it' : 'Approve', said: noted ? 'Noted' : 'Approved' },
    skip: ask ? { method: 'POST', path: `${base}/pass`, body: { reason: '' }, label: 'Pass', said: 'Passed' } : { method: 'POST', path: `${base}/dismiss`, body: { reason: null }, label: 'No thanks', said: 'Dismissed' },
    later: { method: 'POST', path: `${base}/snooze`, body: { days: 1 }, said: 'Back tomorrow' },
    where: noted || !d.account ? null : [accountLabel(d.account), FUNDS[d.funding]].filter(Boolean).join(', '),
    open: `/decisions?d=${encodeURIComponent(d.id)}`,
  };
}

// ---------- approved, not placed yet ----------
function placeCard(d) {
  const base = `/api/decisions/${encodeURIComponent(d.id)}`;
  return {
    id: d.id,
    kind: 'place',
    kick: 'Ready to place',
    title: d.title || kindName(d.kind),
    symbol: d.symbol || null,
    from: null,
    until: null,
    due: d.amount_usd != null ? usd(d.amount_usd) : 'You approved it',
    why: 'You said yes. Enter it in Fidelity, press Place there, then tell the desk. Tap a box to copy it.',
    go: { method: 'POST', path: `${base}/placed`, body: {}, label: 'I placed it', said: 'Marked placed' },
    skip: null,
    later: { local: true },
    ticket: `${base}/ticket`,
    broker: true,
    open: `/decisions?d=${encodeURIComponent(d.id)}`,
  };
}

// ---------- a checkpoint he judges ----------
function checkCard(c) {
  const row = checkpointRow(c);
  if (!row.done) return null;
  return {
    id: `check:${row.key}`,
    kind: 'check',
    kick: 'Did this happen?',
    title: row.name,
    symbol: null,
    from: dayOf(c.date),
    until: null,
    due: row.state === 'due' ? 'Quick yes or no' : `On ${row.stamp}`,
    why: row.pass,
    go: { method: 'POST', path: row.done, body: null, label: 'Yes', said: 'Marked yes' },
    skip: row.passOn ? { method: 'POST', path: row.passOn, body: null, label: 'No', said: 'Marked no' } : null,
    later: { local: true, label: 'Not yet' },
    open: '/decisions#checkpoints',
  };
}

// ---------- a checkpoint the desk is still reading ----------
const deskReads = (c) => c.state === 'due' && c.judged_by === 'desk' && typeof c.value === 'string' && c.value.trim() !== '';

// ---------- what is coming ----------
function aheadStep(s, today) {
  const card = stepCard(s, today);
  return { id: s.id, day: card.from, stamp: stampOf(card.from), title: card.title, why: card.why, card: card.go ? card : null };
}

function aheadCheck(c) {
  const row = checkpointRow(c);
  const card = deskReads(c) ? null : checkCard(c);
  return { id: `check:${row.key}`, day: dayOf(c.date), stamp: stampOf(dayOf(c.date)), title: row.name, why: [row.pass, row.value].filter(Boolean).join('. ') || null, card, check: true };
}

// ---------- the whole deck ----------
export function deck({ steps, queue, placing, checks, today, hidden = {}, gone = [] }) {
  const open = list(queue?.items).filter((d) => d && d.id);
  const asked = new Set(open.map((d) => d.id));
  const rows = list(steps?.items).filter((s) => s && s.id && !s.covered_by && !(s.completes === 'you' && asked.has(s.ref?.decision_id)));
  const points = list(checks?.items).filter((c) => c && c.key);
  const approved = list(placing?.days).flatMap((g) => list(g?.items)).filter((d) => d && d.id && d.status === 'approved');
  const started = rows.filter((s) => dayOf(s.date) && dayOf(s.date) <= today);
  const all = [
    ...approved.map(placeCard),
    ...started.map((s) => stepCard(s, today)).filter((c) => c.go),
    ...open.map((d) => decideCard(d, today)),
    ...points.filter((c) => c.state === 'due' && !deskReads(c)).map(checkCard).filter(Boolean),
  ].filter((c) => !gone.includes(c.id));
  const cards = all.filter((c) => !(hidden[c.id] && hidden[c.id] > today));
  const order = (c) => (c.until && c.until > today ? c.until : today);
  cards.sort((a, b) => (a.kind === 'place' ? -1 : 0) - (b.kind === 'place' ? -1 : 0) || (a.kind === 'check') - (b.kind === 'check') || order(a).localeCompare(order(b)) || RANK[a.kind] - RANK[b.kind]);
  const later = all.length - cards.length;
  const ahead = [
    ...rows.filter((s) => dayOf(s.date) && (dayOf(s.date) > today || (dayOf(s.date) === today && !stepCard(s, today).go))).map((s) => aheadStep(s, today)),
    ...points.filter((c) => (c.state === 'ahead' || deskReads(c)) && dayOf(c.date)).map(aheadCheck),
  ]
    .filter((r) => !gone.includes(r.id))
    .sort((a, b) => a.day.localeCompare(b.day) || Number(Boolean(a.check)) - Number(Boolean(b.check)));
  return { cards, later, ahead, next: ahead.find((r) => r.day >= today) || null };
}

// ---------- put off until tomorrow, on this device ----------
const LATER = 'desk.today.later';
const COUNT = 'desk.today.done';

function read(key, store) {
  try {
    const v = JSON.parse(store.getItem(key) || 'null');
    return v && typeof v === 'object' ? v : null;
  } catch {
    return null;
  }
}

function write(key, value, store) {
  try {
    store.setItem(key, JSON.stringify(value));
  } catch {
    return false;
  }
  return true;
}

export function tomorrow(today) {
  const d = new Date(`${today}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
}

export function readLater(today, store = globalThis.localStorage) {
  const had = read(LATER, store) || {};
  return Object.fromEntries(Object.entries(had).filter(([, until]) => typeof until === 'string' && until > today));
}

export function writeLater(map, store = globalThis.localStorage) {
  return write(LATER, map, store);
}

export function readCount(today, store = globalThis.localStorage) {
  const had = read(COUNT, store);
  return had && had.day === today && Number.isInteger(had.n) ? had.n : 0;
}

export function writeCount(today, n, store = globalThis.localStorage) {
  return write(COUNT, { day: today, n }, store);
}
