import { dayLabel } from './charts.js';
import { monthYear, shortUsd } from './fi.js';
import { pct, usd } from './format.js';
import { plainLine } from './jobs.js';
import { plainDays } from './caps.js';

const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const CASE = { hist: 'History returns', fcst: 'Forecast returns' };
const LINES = [
  { color: 'var(--ink-3)', dash: true },
  { color: 'var(--s1)' },
  { color: 'var(--s2)' },
  { color: 'var(--s5)' },
  { color: 'var(--s4)' },
  { color: 'var(--s3)' },
];
const OTHER = { color: 'var(--s-other)', dash: true };
const age = (v) => (num(v) == null ? null : (Math.round(v * 10) / 10).toFixed(1).replace(/\.0$/, ''));
const stamp = (day) => Date.parse(`${day}T00:00:00Z`);

// ---------- which line wears which colour ----------
function paint(scenarios) {
  const looks = scenarios.map((_, i) => LINES[i] || OTHER);
  const base = scenarios.findIndex((s) => s.base);
  const teal = looks.findIndex((l) => l.color === 'var(--s1)');
  if (base >= 0 && teal >= 0 && base !== teal) [looks[base], looks[teal]] = [looks[teal], looks[base]];
  return looks;
}

// ---------- one scenario ----------
function scenarioRow(s, look, which) {
  const r = s.results?.[which] || {};
  const mid = age(r.median_age);
  const lo = age(r.age_p25);
  const hi = age(r.age_p75);
  const odds = Object.entries(r.chance_by && typeof r.chance_by === 'object' ? r.chance_by : {})
    .filter(([, v]) => num(v) != null)
    .sort(([a], [b]) => Number(a) - Number(b))
    .map(([by, v]) => `${pct(v, 0)} by age ${by}`);
  return {
    key: s.key,
    name: plainLine(s.name) || `Scenario ${s.key}`,
    tag: s.key.length <= 3 && !new RegExp(`\\b${s.key.replace(/[^\w]/g, '')}\\b`).test(plainLine(s.name) || s.key) ? s.key : null,
    what: plainLine(s.what),
    base: Boolean(s.base),
    ...look,
    number: mid ? `Age ${mid}` : null,
    range: lo && hi ? `Half of the paths arrive between ages ${lo} and ${hi}.` : null,
    odds: odds.length ? `${odds.join(', ')}.` : null,
  };
}

// ---------- the chart: his balance, the medians and the base line's band ----------
function chart(d, rows, which) {
  const lines = d.scenarios.map((s) => (Array.isArray(s.lines?.[which]) ? s.lines[which] : []).filter((p) => p && typeof p.date === 'string' && num(p.p50) != null));
  const band = (Array.isArray(d.band?.cases?.[which]) ? d.band.cases[which] : []).filter((p) => p && typeof p.date === 'string');
  const history = (Array.isArray(d.history) ? d.history : []).filter((p) => p && typeof p.date === 'string' && num(p.value) != null);
  const planDays = new Set(lines.flatMap((l) => l.map((p) => p.date)));
  if (planDays.size < 2) return null;
  const first = [...planDays].sort()[0];
  const mine = history.filter((p) => p.date >= first);
  const x = [...new Set([...planDays, ...mine.map((p) => p.date)])].sort();
  const at = (points, key) => {
    const by = new Map(points.map((p) => [p.date, num(p[key])]));
    return x.map((day) => by.get(day) ?? null);
  };
  const baseAt = rows.findIndex((r) => r.base);
  const base = rows[baseAt];
  const you = { name: 'Your balance', values: at(mine, 'value'), color: 'var(--ink)', width: 3, connect: true, end: false };
  const medians = rows.map((r, i) => ({ name: r.name, short: r.key.length <= 3 ? r.key : r.name, values: at(lines[i], 'p50'), color: r.color, dash: r.dash, width: r.base ? 2.5 : 2, connect: true }));
  const edges =
    base && d.band?.key === base.key && band.length
      ? [
          { name: `${base.name}, high 1 in 10`, legend: `${base.name}, 8 in 10 paths`, values: at(band, 'p90'), color: base.color, dash: true, width: 1.5, connect: true, end: false },
          { name: `${base.name}, low 1 in 10`, legend: false, values: at(band, 'p10'), color: base.color, dash: true, width: 1.5, connect: true, end: false },
        ]
      : [];
  const last = mine.length ? x.indexOf(mine[mine.length - 1].date) : -1;
  return { x, pos: x.map(stamp), series: [you, ...medians, ...edges], markers: last >= 0 ? [{ i: last, label: 'Where you are', text: 'You', color: 'var(--ink)' }] : [], planDays };
}

export function planTicks(planDays) {
  return (x, narrow) => {
    const span = stamp(x[x.length - 1]) - stamp(x[0]);
    const room = span / (narrow ? 3 : 6);
    const out = [];
    x.forEach((day, i) => {
      if (!planDays.has(day)) return;
      if (out.length && stamp(day) - stamp(x[out[out.length - 1].i]) < room) return;
      out.push({ i, label: monthYear(day) });
    });
    return out.slice(1);
  };
}

// ---------- the whole answer ----------
export function fiPlan(d) {
  if (!d || !d.plan) return { state: 'none' };
  const which = typeof d.case === 'string' ? d.case : 'hist';
  const scenarios = (Array.isArray(d.scenarios) ? d.scenarios : []).filter((s) => s && typeof s.key === 'string');
  const looks = paint(scenarios);
  const goalAge = num(d.goal_age);
  const rows = scenarios.map((s, i) => scenarioRow(s, looks[i], which));
  const ready = d.status === 'ok' && rows.length > 0;
  const balance = num(d.balance?.value);
  const target = num(d.target);
  const progress = num(d.progress_pct);
  const notes = [...new Set([...(Array.isArray(d.caveats) ? d.caveats : []), ...(Array.isArray(d.balance?.notes) ? d.balance.notes : [])].map(plainLine).filter(Boolean))];
  const rerun = d.rerun && typeof d.rerun === 'object' ? { line: plainDays(d.rerun.line), note: plainDays(d.rerun.note), method: plainLine(d.rerun.method) } : null;
  return {
    state: ready ? 'ok' : 'not_ready',
    plan: plainLine(d.plan.name),
    note: plainDays(d.note),
    line: plainLine(d.line),
    which: CASE[which] || null,
    balance: balance != null ? usd(balance) : null,
    balanceDay: dayLabel(d.balance?.date || '') || null,
    progress: progress != null ? pct(progress / 100, 1) : null,
    goal: [target != null ? `to ${shortUsd(target)}` : null, goalAge != null ? `by age ${age(goalAge)}` : null].filter(Boolean).join(' ') || null,
    target,
    rows,
    chart: ready ? chart({ ...d, scenarios }, rows, which) : null,
    rerun: rerun && (rerun.line || rerun.note) ? rerun : null,
    notes,
  };
}
