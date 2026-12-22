import { shortUsd } from './fi.js';
import { usd } from './format.js';
import { stopsTo } from './journey.js';
import { plainLine } from './jobs.js';
import { EVENTS, ageWords, monthAt, monthlyWords, monthsBetween, points, sizeWords } from './whatif.js';

export const LIVES = 4000;
export const HELD_LIVES = 1000;
export const YEARS = 20;
export const PAST = 108;
const END = YEARS * 12;
const LATER = 24;
const SAME_CASE = 0.03;
const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const list = (v) => (Array.isArray(v) ? v : []);
const tidy = (v) => Math.round(v * 1e6) / 1e6;

// ---------- the settings a lever can touch ----------
const MOVES = ['spend_level', 'spend_now', 'spend_logsd', 'transfer', 'policy', 'save_share', 'raise_mode', 'raise_fixed', 'move_rate', 'move_raise', 'move_floor', 'real_ret', 'goal'];
const HAPPENS = {
  jump: ['jump_month', 'jump_pct', 100],
  crash: ['crash_month', 'crash_pct', 100],
  gap: ['force_layoff_month', 'force_layoff_len', 1],
  cost: ['cost_month', 'cost', 1],
  bonus: ['lump_month', 'lump', 1],
};
const JUMP = HAPPENS.jump.slice(0, 2);

// ---------- the answer, read once ----------
const cases = (raw) => list(raw).filter((c) => c && typeof c.key === 'string' && c.over && typeof c.over === 'object').map((c) => ({ key: c.key, name: plainLine(c.name) || c.key, over: c.over }));

function eventsIn(from, params) {
  return Object.entries(HAPPENS)
    .filter(([, [month]]) => (num(params[month]) ?? -1) >= 0)
    .map(([kind, [month, size, unit]]) => ({ kind, on: monthAt(from, params[month]), size: Math.round(params[size] * unit) }));
}

export function house(d) {
  if (!d || d.status !== 'ok') return { state: d ? 'not_ready' : 'none', note: plainLine(d?.note) };
  const x = d.data || {};
  const p = x.params || {};
  const whole = MOVES.every((k) => num(p[k]) != null) && num(x.mark) > 0 && num(x.age_months) > 0 && list(x.us).length >= 60 && list(x.opening).length && typeof d.starts === 'string';
  if (!whole) return { state: 'not_ready', note: plainLine(d.note) };
  const from = `${d.starts.slice(0, 7)}-01`;
  const spending = cases(d.cases?.spending).reduce((kept, c) => (kept.some((k) => Math.abs(k.over.spend_level - c.over.spend_level) < SAME_CASE * k.over.spend_level) ? kept : [...kept, c]), []);
  const income = cases(d.cases?.income);
  const touched = [...new Set([...MOVES, ...[...spending, ...income].flatMap((c) => Object.keys(c.over))])].filter((k) => !JUMP.includes(k) && num(p[k]) != null);
  const over = Object.fromEntries(touched.map((k) => [k, p[k]]));
  return {
    state: 'ok',
    note: plainLine(d.note),
    asOf: d.as_of || null,
    from,
    data: x,
    sig: [d.version, d.as_of, d.starts, d.market?.to, x.us.length, x.mark, x.age_months, p.goal].join('|'),
    span: [d.market?.from, d.market?.to].map((s) => String(s || '').slice(0, 4)).filter(Boolean),
    start: x.opening.reduce((a, b) => a + b, 0),
    inflation: tidy((num(p.infl) ?? 0.03) * 100),
    kinds: Object.keys(HAPPENS).filter((k) => HAPPENS[k][0] in p),
    jumpSize: num(p.jump_pct) ?? 1,
    spending,
    income,
    base: { over: { ...over, policy: 1 }, events: eventsIn(from, p), goalAge: (x.mark + x.age_months) / 12 },
  };
}

// ---------- levers to the settings the model takes ----------
export function settings(m, levers) {
  const out = { ...levers.over };
  for (const kind of m.kinds) out[HAPPENS[kind][0]] = -1;
  for (const e of levers.events) {
    const [month, size, unit] = HAPPENS[e.kind];
    out[month] = Math.max(0, monthsBetween(m.from, e.on));
    out[size] = e.size / unit;
  }
  return out;
}

export function ask(m, levers) {
  return { over: settings(m, levers), age: levers.goalAge };
}

// ---------- the same lives, watched to the last month, for the slow ones ----------
export const pastView = (a) => !a.mid || a.mid.month > a.lines[a.lines.length - 1].month;

export function askFar(m, levers, a) {
  const q = ask(m, levers);
  return pastView(a) ? { ...q, age: Math.max(q.age, (END - PAST + m.data.age_months) / 12) } : q;
}

const flat = (levers) => JSON.stringify([Object.entries(levers.over).sort(([a], [b]) => (a < b ? -1 : 1)), levers.goalAge, levers.events.map((e) => [e.kind, e.on, e.size]).sort()]);
export const same = (a, b) => flat(a) === flat(b);

// ---------- one of his named cases ----------
export function withCase(m, levers, c, kind) {
  const keys = new Set(m[kind].flatMap((k) => Object.keys(k.over)).filter((k) => !JUMP.includes(k)));
  const back = Object.fromEntries([...keys].map((k) => [k, m.base.over[k]]));
  const mine = Object.fromEntries(Object.entries(c.over).filter(([k]) => keys.has(k)));
  const next = { ...levers, over: { ...levers.over, ...back, ...mine } };
  if (kind !== 'income') return next;
  const at = num(c.over.jump_month);
  const jump = at != null && at >= 0 ? [{ kind: 'jump', on: monthAt(m.from, at), size: Math.round((num(c.over.jump_pct) ?? m.jumpSize) * 100) }] : [];
  return { ...next, events: [...jump, ...levers.events.filter((e) => e.kind !== 'jump')] };
}

export const caseOf = (m, levers, kind) => m[kind].find((c) => same(withCase(m, levers, c, kind), levers)) || null;

export function setSpend(m, levers, level) {
  const known = m.spending.find((c) => c.over.spend_level === level);
  return known ? withCase(m, levers, known, 'spending') : { ...levers, over: { ...levers.over, spend_level: level } };
}

// ---------- every spending level against every way to earn ----------
export function grid(m, levers) {
  return m.income.map((i) => ({
    key: i.key,
    name: i.name,
    cells: m.spending.map((s) => ({ key: s.key, name: s.name, levers: withCase(m, withCase(m, levers, s, 'spending'), i, 'income') })),
  }));
}

// ---------- the model's answer in dates and ages ----------
export function told(m, a) {
  const when = (w) => (w ? { month: w.month, age: w.age, date: monthAt(m.from, w.month) } : null);
  return { ...a, early: when(a.early), mid: when(a.mid), late: when(a.late), lines: a.lines.map((l) => ({ ...l, date: monthAt(m.from, l.month) })) };
}

const agesAt = (m, month) => (m.data.age_months + 0.5 + month) / 12;
export const lastAge = (m) => Math.floor((m.data.age_months + END) / 12);
export const oneAge = (age) => (Math.round(age * 10) / 10).toFixed(1);
export const ageText = (m, when) => (when ? oneAge(when.age) : `${lastAge(m)}+`);

export function gap(a, b) {
  return (a ? a.month : END) - (b ? b.month : END);
}

export function gapWords(months) {
  const n = Math.abs(months);
  if (n < 1) return null;
  if (n < 12) return `${n} ${n === 1 ? 'month' : 'months'}`;
  const years = (n / 12).toFixed(1).replace(/\.0$/, '');
  return `${years} ${years === '1' ? 'year' : 'years'}`;
}

// ---------- a hundred lives, stacked by the half year they arrive ----------
export function landing(m, a, goalAge, { before = 3, after = 11 } = {}) {
  const now = m.data.age_months / 12;
  const lo = Math.max(Math.floor(now), Math.floor(goalAge) - before);
  const hi = Math.floor(goalAge) + after;
  const last = (hi - lo) * 2;
  const high = new Array(last + 1).fill(0);
  const goalMonth = Math.trunc(goalAge * 12) - m.data.age_months;
  const dots = a.arrive.map((month) => {
    const age = month == null ? Infinity : now + (month + 0.5) / 12;
    const kind = month != null && month <= goalMonth ? 'on' : month != null && month <= goalMonth + LATER ? 'near' : 'late';
    const edge = kind === 'on' ? Math.ceil((goalAge - lo) * 2) - 1 : last;
    const x = Math.min(edge, Math.max(0, Math.floor((age - lo) * 2)));
    const y = high[x];
    high[x] += 1;
    return { x, y, kind };
  });
  return { dots, lo, hi, last, top: Math.max(...high), goal: (goalAge - lo) * 2 };
}

// ---------- the balance by age, in a frame that stays put while he drags ----------
export function course(m, a, target, goalAge) {
  const gapMonths = a.lines.length > 1 ? a.lines[1].month - a.lines[0].month : 6;
  const first = a.lines[0].month - gapMonths;
  const spot = (month) => (month - first) / gapMonths;
  const last = a.lines.length;
  const ages = [first, ...a.lines.map((l) => l.month)].map((month) => agesAt(m, month));
  const ticks = [];
  for (let age = Math.ceil(ages[0] / 2) * 2; age <= ages[last]; age += 2) ticks.push({ i: spot(age * 12 - m.data.age_months - 0.5), label: String(age) });
  const half = a.mid ? spot(a.mid.month) : null;
  const pick = (k) => [m.start, ...a.lines.map((l) => l[k])];
  const low = Math.min(...pick('p10'));
  return {
    x: [m.from, ...a.lines.map((l) => l.date)],
    ages,
    ticks,
    lucky: pick('p90'),
    middle: pick('p50'),
    unlucky: pick('p10'),
    goal: spot(Math.trunc(goalAge * 12) - m.data.age_months),
    half: half != null && half <= last ? half : null,
    frame: [low < -0.1 * target ? low : 0, target * 1.5],
  };
}

// ---------- words ----------
export function movesWords(rate) {
  if (rate <= 0) return 'Never';
  const n = 1 / rate;
  if (n < 1.05) return 'Every year';
  return `Every ${n < 4 ? n.toFixed(1).replace(/\.0$/, '') : Math.round(n)} years`;
}

export const POLICIES = [
  { v: 1, t: 'Once the card is paid' },
  { v: 0, t: 'Every month, no matter what' },
  { v: 2, t: 'Everything left over' },
];

const pc = (v) => `${tidy(v * 100)}%`;

export function label(m, levers) {
  const { base } = m;
  const o = levers.over;
  const b = base.over;
  const spend = caseOf(m, levers, 'spending');
  const earn = caseOf(m, levers, 'income');
  const bits = [];
  if (o.spend_level !== b.spend_level) bits.push(spend ? spend.name : `${monthlyWords(o.spend_level)} spending`);
  const pay = ['raise_mode', 'raise_fixed', 'move_rate', 'move_raise'].some((k) => o[k] !== b[k]);
  const jump = levers.events.some((e) => e.kind === 'jump');
  if (earn && (pay || jump)) bits.push(earn.name);
  else if (pay) bits.push(o.raise_mode === 0 ? `${pc(o.raise_fixed)} raises` : `job moves ${movesWords(o.move_rate).toLowerCase()} for +${pc(o.move_raise)}`);
  if (o.policy !== b.policy) bits.push(o.policy === 2 ? 'everything left over' : 'the same amount no matter what');
  if (o.transfer !== b.transfer && o.policy !== 2) bits.push(`${monthlyWords(o.transfer)} a month`);
  if (o.save_share !== b.save_share) bits.push(`${pc(o.save_share)} of each raise`);
  if (o.real_ret !== b.real_ret) bits.push(`${pc(o.real_ret)} market`);
  levers.events.filter((e) => e.kind !== 'jump' || !earn).forEach((e) => bits.push(`${EVENTS[e.kind].name.toLowerCase()} ${sizeWords(e)}`));
  if (o.goal !== b.goal || levers.goalAge !== base.goalAge) bits.push(`${shortUsd(o.goal)} by ${ageWords(levers.goalAge)}`);
  if (!bits.length) return 'If nothing changes';
  const text = bits.join(', ');
  return text[0].toUpperCase() + text.slice(1);
}

// ---------- one push on each lever ----------
export function pushes(m, levers) {
  const o = levers.over;
  const to = (over) => ({ ...levers, over: { ...o, ...over } });
  const twice = Math.min(0.5, tidy(o.move_rate * 2));
  const bonus = levers.events.some((e) => e.kind === 'bonus') || !m.kinds.includes('bonus');
  return [
    o.spend_level > 1000 ? { key: 'spend', text: 'Spend $500 less a month', to: to({ spend_level: o.spend_level - 500 }) } : null,
    o.raise_mode === 1 && o.move_rate > 0 && twice > o.move_rate ? { key: 'moves', text: `Change jobs ${movesWords(twice).toLowerCase()}`, to: to({ move_rate: twice }) } : null,
    o.raise_mode === 1 && o.move_rate > 0 ? { key: 'lift', text: 'Get 5 points more at each move', to: to({ move_raise: tidy(o.move_raise + 0.05) }) } : null,
    o.raise_mode === 0 ? { key: 'raise', text: 'Raises 2 points bigger', to: to({ raise_fixed: tidy(o.raise_fixed + 0.02) }) } : null,
    o.policy === 0 ? { key: 'policy', text: 'Pay the card before you invest', to: to({ policy: 1 }) } : null,
    o.policy !== 2 ? { key: 'send', text: 'Invest $500 more a month', to: to({ transfer: o.transfer + 500 }) } : null,
    o.save_share < 1 ? { key: 'saved', text: 'Invest all of each raise', to: to({ save_share: 1 }) } : null,
    bonus ? null : { key: 'bonus', text: 'Add a one-time $10K in a year', to: { ...levers, events: [...levers.events, { kind: 'bonus', on: monthAt(m.from, 12), size: 10000 }] } },
  ].filter(Boolean);
}

// ---------- how far each lever goes ----------
export function reach(m) {
  const { over, goalAge } = m.base;
  const levels = [over.spend_level, ...m.spending.map((c) => c.over.spend_level)];
  const step = over.goal >= 400000 ? 50000 : 10000;
  const now = Math.ceil(m.data.age_months / 12 + 1);
  return {
    spend: { min: Math.max(0, Math.floor((Math.min(...levels) * 0.6) / 100) * 100), max: Math.ceil((Math.max(...levels) * 1.4) / 100) * 100, step: 50 },
    transfer: { min: 0, max: Math.max(5000, Math.ceil((over.transfer * 2) / 1000) * 1000), step: 100 },
    moves: { min: 0, max: Math.max(60, Math.ceil(over.move_rate * 100)), step: 1 },
    lift: { min: 0, max: 40, step: 1 },
    raise: { min: 0, max: 25, step: 1 },
    saved: { min: 0, max: 100, step: 5 },
    real: { min: 0, max: 10, step: 0.5 },
    goal: { min: step, max: Math.ceil((over.goal * 3) / step) * step, step },
    goalAge: { min: now, max: Math.min(lastAge(m) - 1, Math.max(goalAge + 12, now + 12)), step: 1 },
  };
}

export const lastMonth = (m, levers) => Math.min(END - 1, Math.trunc(levers.goalAge * 12) - m.data.age_months + 36);

// ---------- his way there, for Today ----------
export function briefAsks(m) {
  const { goal } = m.base.over;
  return stopsTo(goal).map((stop) => ({ stop, over: { ...settings(m, m.base), goal: stop }, age: m.base.goalAge }));
}

export function briefOf(m, answers) {
  const stops = {};
  answers.forEach(({ stop, a }) => {
    const t = told(m, a);
    stops[stop] = { mid: t.mid?.date || null, early: t.early?.date || null, late: t.late?.date || null };
  });
  const top = answers.find((x) => x.stop === m.base.over.goal);
  return { share: top.a.share, age: top.a.mid?.age ?? null, stops };
}

// ---------- the ones he keeps ----------
const KEEP = 'desk.whatif.household';
export const KEEP_MAX = 6;

export function readKept(m, store = globalThis.localStorage) {
  try {
    const keys = Object.keys(m.base.over).sort().join();
    return list(JSON.parse(store.getItem(KEEP) || '[]')).filter((k) => k && k.id && k.levers?.over && num(k.levers.goalAge) != null && Array.isArray(k.levers.events) && k.levers.events.every((e) => m.kinds.includes(e?.kind)) && Object.keys(k.levers.over).sort().join() === keys);
  } catch {
    return [];
  }
}

export function writeKept(kept, store = globalThis.localStorage) {
  try {
    store.setItem(KEEP, JSON.stringify(kept.slice(-KEEP_MAX)));
  } catch {
    return false;
  }
  return true;
}

// ---------- the numbers beside the picture ----------
export function facts(m, levers, a) {
  const months = Math.trunc(levers.goalAge * 12) - m.data.age_months + 1;
  const carried = Math.round(a.carried);
  return [
    { key: 'sent', name: 'Invested a month', value: usd(Math.round(a.sent / 10) * 10), more: 'on average' },
    { key: 'worth', name: `Worth at ${ageWords(levers.goalAge)}`, value: shortUsd(a.net), more: 'after the card' },
    { key: 'card', name: 'With card debt', value: carried ? `${carried} ${carried === 1 ? 'month' : 'months'}` : 'Never', more: carried ? `of ${months}, ${usd(Math.round(a.interest))} interest` : 'paid in full' },
  ];
}

export { points };
