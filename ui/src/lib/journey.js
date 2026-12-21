import { monthYear, shortUsd } from './fi.js';

const STEPS = [0.05, 0.1, 0.25, 0.5, 1];
const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);

// ---------- when the plan's middle line passes a value ----------
export function crossing(points, value) {
  const line = (Array.isArray(points) ? points : []).filter((p) => p && typeof p.date === 'string' && num(p.p50) != null);
  for (let i = 0; i < line.length; i += 1) {
    if (line[i].p50 < value) continue;
    if (!i) return line[0].date;
    const a = line[i - 1];
    const b = line[i];
    const part = (value - a.p50) / (b.p50 - a.p50 || 1);
    const t = Date.parse(a.date) + part * (Date.parse(b.date) - Date.parse(a.date));
    return new Date(t).toISOString().slice(0, 10);
  }
  return null;
}

export function baseLine(d) {
  const which = typeof d?.case === 'string' ? d.case : 'hist';
  const list = Array.isArray(d?.scenarios) ? d.scenarios : [];
  const base = list.find((s) => s?.base) || list.find((s) => s?.key === d?.base);
  return Array.isArray(base?.lines?.[which]) ? base.lines[which] : [];
}

// ---------- the stops on the way to the goal ----------
export const stopsTo = (target) => STEPS.map((s) => (s === 1 ? target : Math.round((target * s) / 1000) * 1000));

export function journey({ value, target, when = () => null }) {
  if (num(value) == null || !num(target)) return null;
  const stops = stopsTo(target).map((at) => {
    const w = value >= at ? null : when(at);
    const span = w && typeof w === 'object' ? w : { mid: w };
    return { value: at, name: shortUsd(at), done: value >= at, date: span.mid || null, when: monthYear(span.mid) || null, early: monthYear(span.early) || null, late: monthYear(span.late) || null };
  });
  const k = stops.findIndex((s) => !s.done);
  if (k < 0) return { stops, at: STEPS.length, next: null, left: 0, share: 1, arrived: true };
  const from = k ? stops[k - 1].value : 0;
  const part = Math.min(1, Math.max(0, (value - from) / (stops[k].value - from)));
  return { stops, at: k + part, next: k, left: stops[k].value - value, share: part, arrived: false };
}

// ---------- the curve the rocket flies, in percent of the scene ----------
export function curve(t) {
  const u = Math.min(1, Math.max(0, t / STEPS.length));
  return { x: 5 + u * 88, y: 80 - 56 * u ** 1.25 };
}

export function curvePath(from, to, steps = 40) {
  const out = [];
  for (let i = 0; i <= steps; i += 1) {
    const p = curve(from + ((to - from) * i) / steps);
    out.push(`${i ? 'L' : 'M'}${(p.x * 10).toFixed(1)} ${(p.y * 2.2).toFixed(1)}`);
  }
  return out.join('');
}

export function goalWords(target, age) {
  return target ? `${shortUsd(target)}${age ? ` by ${age}` : ''}` : null;
}
