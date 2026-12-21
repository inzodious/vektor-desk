import { shortUsd } from './fi.js';
import { plainLine } from './jobs.js';

export const PATHS = 10000;
export const QUICK_PATHS = 3000;
export const SLOW_MS = 60;
export const YEARS = 25;
const STEP = 6;
const PAST = 36;
const SEED = 20261221;
const SAFE = 1;
const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

// ---------- a repeatable draw ----------
export function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ---------- market months shifted to one yearly real return ----------
export function centred(months, realPct) {
  if (!months.length) return [];
  const grown = months.reduce((s, r) => s + Math.log(1 + r), 0) / months.length;
  const want = Math.log(1 + realPct / 100) / 12;
  const shift = Math.exp(want - grown);
  return months.map((r) => (1 + r) * shift);
}

// ---------- part in stocks, the rest at a steady safe rate ----------
export function mixed(growth, stocks, safePct) {
  const part = clamp(stocks, 0, 100) / 100;
  const safe = (1 + safePct / 100) ** (1 / 12) - 1;
  return Float64Array.from(growth, (g) => 1 + part * (g - 1) + (1 - part) * safe);
}

// ---------- which twelve-month block each future lives through, year by year ----------
export function draws(count, months, block, paths, seed = SEED) {
  const next = rng(seed);
  const blocks = Math.ceil(months / block);
  const room = Math.max(1, count - block);
  const out = new Uint16Array(paths * blocks);
  for (let i = 0; i < out.length; i += 1) out[i] = Math.floor(next() * room);
  return { out, blocks, block, paths };
}

// ---------- the calendar ----------
const parts = (day) => day.split('-').map(Number);
export function monthsBetween(from, to) {
  const [y0, m0] = parts(from);
  const [y1, m1] = parts(to);
  return (y1 - y0) * 12 + (m1 - m0);
}

export function monthAt(from, n) {
  const [y, m] = parts(from);
  const at = y * 12 + (m - 1) + n;
  return `${Math.floor(at / 12)}-${String((at % 12) + 1).padStart(2, '0')}-01`;
}

export function ageAt(born, from, n) {
  const [by, bm, bd] = parts(born);
  const [y, m, d] = parts(from);
  return y + (m - 1 + n) / 12 + (d - 1) / 365.25 - (by + (bm - 1) / 12 + (bd - 1) / 365.25);
}

// ---------- the answer, read once ----------
export function whatIf(d) {
  if (!d || d.status !== 'ok') return { state: d ? 'not_ready' : 'none', note: plainLine(d?.note) };
  const months = (Array.isArray(d.market?.months) ? d.market.months : []).filter((r) => num(r) != null && r > -1);
  const cases = (Array.isArray(d.cases) ? d.cases : []).filter((c) => c && typeof c.key === 'string' && num(c.real_return_pct) != null);
  const start = num(d.start?.value);
  const target = num(d.target);
  const goalAge = num(d.goal_age);
  if (months.length < 60 || !cases.length || start == null || !target || !goalAge || !d.born || !d.start?.date) return { state: 'not_ready', note: plainLine(d.note) };
  const dep = d.deposits || {};
  const pay = d.pay || {};
  const lev = d.levers || {};
  const base = {
    monthly: num(lev.monthly) ?? num(dep.monthly) ?? 0,
    raise: num(lev.raise_pct) ?? 0,
    saved: num(lev.raise_saved_pct) ?? 100,
    target,
    goalAge,
    real: (cases.find((c) => c.key === d.case) || cases[0]).real_return_pct,
    stocks: num(lev.stocks_pct) ?? 100,
    events: num(lev.jump_pct) ? [{ kind: 'jump', on: String(lev.jump_date || d.start.date), size: lev.jump_pct }] : [],
  };
  return {
    state: 'ok',
    plan: plainLine(d.plan?.name),
    start,
    from: d.start.date,
    born: d.born,
    inflation: num(d.inflation_pct) ?? 3,
    block: num(d.block) || 12,
    safe: num(d.safe_real_pct) ?? SAFE,
    months,
    span: [d.market?.from, d.market?.to].map((x) => String(x || '').slice(0, 4)).filter(Boolean),
    cases: cases.map((c) => ({ key: c.key, name: plainLine(c.name) || c.key, real: c.real_return_pct })),
    deposits: {
      from: typeof dep.from === 'string' ? dep.from : d.start.date,
      payroll: num(dep.payroll_monthly) ?? 0,
      later: num(dep.later?.monthly) && dep.later?.from ? { monthly: dep.later.monthly, from: dep.later.from } : null,
    },
    pay: { gross: num(pay.gross_year), keep: num(pay.keep_on_raises) ?? 1, raiseMonth: num(pay.raise_month) || 4 },
    base,
    presets: (Array.isArray(d.presets) ? d.presets : [])
      .filter((p) => p && p.key && p.levers)
      .map((p) => ({
        key: p.key,
        name: plainLine(p.name) || p.key,
        says: p.plan_says || null,
        levers: {
          ...base,
          monthly: num(p.levers.monthly) ?? base.monthly,
          raise: num(p.levers.raise_pct) ?? 0,
          saved: num(p.levers.raise_saved_pct) ?? 100,
          events: num(p.levers.jump_pct) ? [{ kind: 'jump', on: String(p.levers.jump_date || d.start.date), size: p.levers.jump_pct }] : [],
        },
      })),
  };
}

// ---------- things that can happen ----------
export const EVENTS = {
  jump: { name: 'Income jumps', unit: 'pct', size: 100, min: 10, max: 200, step: 10, after: 30, sign: '+' },
  crash: { name: 'Market crash', unit: 'pct', size: 35, min: 10, max: 60, step: 5, after: 12, sign: '−' },
  gap: { name: 'Out of work', unit: 'months', size: 6, min: 1, max: 24, step: 1, after: 18, sign: '' },
  cost: { name: 'Big expense', unit: 'usd', size: 20000, min: 1000, max: 100000, step: 1000, after: 24, sign: '−' },
  bonus: { name: 'Bonus or windfall', unit: 'usd', size: 10000, min: 1000, max: 100000, step: 1000, after: 12, sign: '+' },
};

export function newEvent(kind, from) {
  return { kind, on: monthAt(from, EVENTS[kind].after), size: EVENTS[kind].size };
}

export function sizeWords(e) {
  const k = EVENTS[e.kind];
  if (k.unit === 'pct') return `${k.sign}${e.size}%`;
  if (k.unit === 'months') return `${e.size} ${e.size === 1 ? 'month' : 'months'}`;
  return `${k.sign}${shortUsd(e.size)}`;
}

// ---------- a raise with inflation taken out ----------
export const realRaise = (raise, inflation) => Math.round(((1 + raise / 100) / (1 + inflation / 100) - 1) * 1000) / 10;

// ---------- what goes in each month, in today's dollars ----------
export function schedule(m, levers, months) {
  const cash = new Float64Array(months);
  const shock = new Map();
  const real = (1 + levers.raise / 100) / (1 + m.inflation / 100);
  const grows = levers.raise > 0;
  const firstDeposit = Math.max(0, monthsBetween(m.from, m.deposits.from) - 1);
  const laterAt = m.deposits.later ? Math.max(0, monthsBetween(m.from, m.deposits.later.from) - 1) : null;
  const events = levers.events.map((e) => ({ ...e, at: Math.max(0, monthsBetween(m.from, e.on) - 1) }));
  const jumps = events.filter((e) => e.kind === 'jump');
  const gaps = events.filter((e) => e.kind === 'gap');
  const gross = m.pay.gross || 0;
  const [, startMonth] = parts(m.from);
  let income = gross;
  for (let i = 0; i < months; i += 1) {
    const cal = ((startMonth + i) % 12) + 1;
    if (grows && cal === m.pay.raiseMonth) income *= real;
    const now = jumps.reduce((v, e) => (i >= e.at ? v * (1 + e.size / 100) : v), income);
    const extra = gross ? (levers.saved / 100) * m.pay.keep * Math.max(0, now - gross) / 12 : 0;
    const out = gaps.some((e) => i >= e.at && i < e.at + e.size);
    let c = 0;
    if (!out) {
      c = m.deposits.payroll + extra + (i >= firstDeposit ? levers.monthly : 0);
      if (laterAt != null && i >= laterAt) c += m.deposits.later.monthly;
    }
    cash[i] = c;
  }
  for (const e of events) {
    if (e.at >= months) continue;
    if (e.kind === 'cost') cash[e.at] -= e.size;
    if (e.kind === 'bonus') cash[e.at] += e.size;
    if (e.kind === 'crash') shock.set(e.at, (shock.get(e.at) || 1) * (1 - e.size / 100));
  }
  return { cash, shock };
}

// ---------- run every future ----------
export function run(m, levers, drawn, returns, months, { marks = [] } = {}) {
  const { out, blocks, block } = drawn;
  const { cash, shock } = schedule(m, levers, months);
  const goal = new Float64Array(months);
  const drift = (1 + m.inflation / 100) ** (1 / 12);
  let bar = levers.target;
  for (let i = 0; i < months; i += 1) {
    bar /= drift;
    goal[i] = bar;
  }
  const hit = shock.size ? Float64Array.from({ length: months }, (_, i) => shock.get(i) || 1) : null;
  const paths = drawn.paths;
  const first = new Int16Array(paths).fill(-1);
  const seen = marks.map(() => new Float64Array(paths));
  const last = marks.length ? marks[marks.length - 1] : -1;
  for (let p = 0; p < paths; p += 1) {
    let v = m.start;
    let mark = 0;
    for (let i = 0, b = 0; i < months && (first[p] < 0 || i <= last); b += 1) {
      const s = out[p * blocks + b];
      const end = Math.min(months, i + block);
      for (let k = 0; i < end; k += 1, i += 1) {
        v = v * returns[s + k] * (hit ? hit[i] : 1) + cash[i];
        if (v < 0) v = 0;
        if (first[p] < 0 && v >= goal[i]) first[p] = i;
        if (mark < marks.length && marks[mark] === i) {
          seen[mark][p] = v * drift ** (i + 1);
          mark += 1;
        }
      }
    }
  }
  return { first, seen, cash };
}

const at = (sorted, q) => sorted[Math.min(sorted.length - 1, Math.max(0, Math.round(q * (sorted.length - 1))))];

// ---------- the answer to one set of levers ----------
export function answer(m, levers, engine, { fast = false } = {}) {
  const from = performance.now();
  const months = engine.months;
  const returns = engine.returnsFor(levers.real, levers.stocks);
  const drawn = fast ? engine.quick : engine.full;
  const goalMonth = goalMonthOf(m, levers);
  const marks = [];
  for (let i = STEP - 1; i < Math.min(months, goalMonth + 1 + PAST); i += STEP) marks.push(i);
  const { first, seen, cash } = run(m, levers, drawn, returns, months, { marks });
  const n = first.length;
  let onTime = 0;
  let near = 0;
  const arrived = [];
  for (let p = 0; p < n; p += 1) {
    const f = first[p];
    if (f < 0) {
      arrived.push(months + 1);
    } else {
      if (f <= goalMonth) onTime += 1;
      else if (f <= goalMonth + 24) near += 1;
      arrived.push(f);
    }
  }
  const share = onTime / n;
  arrived.sort((a, b) => a - b);
  const when = (q) => {
    const f = at(arrived, q);
    return f > months ? null : { month: f + 1, date: monthAt(m.from, f + 1), age: ageAt(m.born, m.from, f + 1) };
  };
  const lines = marks.map((i, k) => {
    const s = Float64Array.from(seen[k]).sort();
    return { month: i + 1, date: monthAt(m.from, i + 1), p10: at(s, 0.1), p50: at(s, 0.5), p90: at(s, 0.9) };
  });
  if (!fast) engine.ms = performance.now() - from;
  return { share, near: near / n, paths: n, mid: when(0.5), early: when(0.25), late: when(0.75), lines, put: Array.from(cash.slice(0, Math.max(0, goalMonth + 1))).reduce((a, b) => a + b, 0) };
}

export function goalMonthOf(m, levers) {
  const [by, bm] = parts(m.born);
  const [y, mo] = parts(m.from);
  return Math.round(by * 12 + bm + levers.goalAge * 12) - (y * 12 + mo) - 1;
}

// ---------- the engine for one plan ----------
export function engineFor(m, { paths = PATHS, quick = QUICK_PATHS, years = YEARS } = {}) {
  const months = years * 12;
  const known = new Map();
  const returnsFor = (real, stocks) => {
    const key = `${real}|${stocks}`;
    if (!known.has(key)) {
      if (known.size > 40) known.clear();
      known.set(key, mixed(centred(m.months, real), stocks, m.safe));
    }
    return known.get(key);
  };
  const full = draws(m.months.length, months, m.block, paths);
  const few = Math.min(paths, quick);
  return { months, returnsFor, full, quick: { ...full, out: full.out.subarray(0, few * full.blocks), paths: few }, known: new Map() };
}

// ---------- when the futures pass each stop on the way, in one go ----------
function passing(m, levers, engine, targets) {
  const { out, blocks, block, paths } = engine.full;
  const months = engine.months;
  const returns = engine.returnsFor(levers.real, levers.stocks);
  const { cash, shock } = schedule(m, levers, months);
  const drift = (1 + m.inflation / 100) ** (1 / 12);
  const fade = Float64Array.from({ length: months }, (_, i) => drift ** -(i + 1));
  const hit = Float64Array.from({ length: months }, (_, i) => shock.get(i) || 1);
  const first = targets.map(() => new Float64Array(paths).fill(months + 1));
  for (let p = 0; p < paths; p += 1) {
    let v = m.start;
    let k = 0;
    for (let i = 0, b = 0; i < months && k < targets.length; b += 1) {
      const s = out[p * blocks + b];
      const end = Math.min(months, i + block);
      for (let j = 0; i < end; j += 1, i += 1) {
        v = v * returns[s + j] * hit[i] + cash[i];
        if (v < 0) v = 0;
        while (k < targets.length && v >= targets[k] * fade[i]) {
          first[k][p] = i;
          k += 1;
        }
      }
    }
  }
  return first;
}

export function brief(m, levers, engine, stops = []) {
  const targets = [...new Set([...stops, levers.target])].sort((a, b) => a - b);
  const key = JSON.stringify([signature(levers), targets]);
  if (engine.known.has(key)) return engine.known.get(key);
  const first = passing(m, levers, engine, targets);
  const goalMonth = goalMonthOf(m, levers);
  const mine = first[targets.indexOf(levers.target)];
  let on = 0;
  for (let p = 0; p < mine.length; p += 1) if (mine[p] <= goalMonth) on += 1;
  const out = { share: on / mine.length, stops: {} };
  targets.forEach((target, k) => {
    const sorted = first[k].sort();
    const when = (q) => {
      const f = at(sorted, q);
      return f > engine.months ? null : monthAt(m.from, f + 1);
    };
    out.stops[target] = { mid: when(0.5), early: when(0.25), late: when(0.75) };
  });
  out.mid = out.stops[levers.target].mid;
  if (engine.known.size > 200) engine.known.clear();
  engine.known.set(key, out);
  return out;
}

// ---------- a hundred futures as dots ----------
export function dots(a) {
  const on = points(a.share);
  const near = Math.min(100 - on, Math.round(a.near * 100));
  return Array.from({ length: 100 }, (_, i) => (i < on ? 'on' : i < on + near ? 'near' : 'late'));
}

// ---------- what one push on each lever is worth ----------
export function pushes(m, levers) {
  return [
    { key: 'monthly', text: '$500 more a month', to: { ...levers, monthly: levers.monthly + 500 } },
    m.pay.gross && levers.saved < 100 && levers.raise > 0 ? { key: 'saved', text: 'Invest all of each raise', to: { ...levers, saved: 100 } } : null,
    m.pay.gross ? { key: 'raise', text: 'Raises 2 points bigger', to: { ...levers, raise: levers.raise + 2 } } : null,
    { key: 'bonus', text: 'Put in $10K a year from now', to: { ...levers, events: [...levers.events, { kind: 'bonus', on: monthAt(m.from, 12), size: 10000 }] } },
    { key: 'age', text: 'Give it one more year', to: { ...levers, goalAge: levers.goalAge + 1 } },
  ].filter(Boolean);
}

export function nextStep(value, min, step, way) {
  const at = Math.round(((value - min) / step) * 1000) / 1000;
  return min + (way < 0 ? Math.ceil(at) - 1 : Math.floor(at) + 1) * step;
}

export const points = (share) => (share < 1 ? Math.min(99, Math.round(share * 100)) : 100);

export function gainOf(m, levers, engine, push) {
  return points(brief(m, push.to, engine).share) - points(brief(m, levers, engine).share);
}

// ---------- words ----------
export const ageWords = (a) => (a == null ? null : (Math.round(a * 10) / 10).toFixed(1).replace(/\.0$/, ''));

export function monthlyWords(v) {
  return v >= 1000 && v % 1000 ? `$${(v / 1000).toFixed(2).replace(/0$/, '')}K` : shortUsd(v);
}

export function label(levers, base) {
  const bits = [];
  if (levers.monthly !== base.monthly) bits.push(`${monthlyWords(levers.monthly)} a month`);
  if (levers.raise !== base.raise) bits.push(`${levers.raise}% raises`);
  if (levers.saved !== base.saved) bits.push(levers.saved === 100 ? 'all of each raise' : `${levers.saved}% of each raise`);
  if (levers.stocks !== base.stocks) bits.push(`${levers.stocks}% stocks`);
  if (levers.real !== base.real) bits.push(`${levers.real}% market`);
  levers.events.forEach((e) => bits.push(EVENTS[e.kind].name.toLowerCase()));
  if (levers.target !== base.target || levers.goalAge !== base.goalAge) bits.push(`${shortUsd(levers.target)} by ${ageWords(levers.goalAge)}`);
  if (!bits.length) return 'Your plan';
  const text = bits.join(', ');
  return text[0].toUpperCase() + text.slice(1);
}

const signature = (l) => [l.monthly, l.raise, l.saved, l.target, l.goalAge, l.real, l.stocks, l.events.map((e) => [e.kind, e.on, e.size])];

export function same(a, b) {
  return JSON.stringify(signature(a)) === JSON.stringify(signature(b));
}

// ---------- how far each lever goes ----------
export function reach(m) {
  const { monthly, target, goalAge } = m.base;
  const now = ageAt(m.born, m.from, 0);
  const step = target >= 400000 ? 50000 : 10000;
  return {
    monthly: { min: 0, max: Math.max(5000, Math.ceil((monthly * 3) / 1000) * 1000), step: 100 },
    raise: { min: 0, max: 25, step: 1 },
    saved: { min: 0, max: 100, step: 5 },
    stocks: { min: 0, max: 100, step: 5 },
    real: { min: 0, max: 10, step: 0.5 },
    target: { min: step, max: Math.ceil((target * 3) / step) * step, step },
    goalAge: { min: Math.ceil(now + 1), max: Math.max(goalAge + 15, Math.ceil(now + 1) + 15), step: 1 },
  };
}

export function lastMonth(m, levers) {
  return Math.max(12, goalMonthOf(m, levers) + PAST);
}

// ---------- the ones he keeps ----------
const KEEP = 'desk.whatif.kept';
export const KEEP_MAX = 6;

export function readKept(store = globalThis.localStorage) {
  try {
    const list = JSON.parse(store.getItem(KEEP) || '[]');
    return Array.isArray(list) ? list.filter((k) => k && k.id && k.levers && Array.isArray(k.levers.events) && ['monthly', 'raise', 'saved', 'target', 'goalAge', 'real', 'stocks'].every((key) => num(k.levers[key]) != null)) : [];
  } catch {
    return [];
  }
}

export function writeKept(list, store = globalThis.localStorage) {
  try {
    store.setItem(KEEP, JSON.stringify(list.slice(0, KEEP_MAX)));
  } catch {
    return false;
  }
  return true;
}
