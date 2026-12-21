import { describe, expect, it } from 'vitest';
import sent from '../fixtures/engine.what-if.json';
import nopay from '../fixtures/engine.what-if.nopay.json';
import empty from '../fixtures/engine.what-if.empty.json';
import { EVENTS, ageAt, answer, brief, centred, dots, engineFor, gainOf, goalMonthOf, label, mixed, monthAt, monthsBetween, monthlyWords, newEvent, nextStep, points, pushes, reach, readKept, realRaise, run, same, schedule, sizeWords, whatIf, writeKept } from './whatif.js';

const m = whatIf(sent);
const engine = engineFor(m, { paths: 2000 });
const flat = (over = {}) => whatIf({ ...sent, inflation_pct: 0, pay: null, levers: null, deposits: { monthly: 1000, from: '2026-12-01' }, ...over });

it('takes inflation out of a raise', () => {
  expect([realRaise(10, 3), realRaise(3, 3), realRaise(2, 3)]).toEqual([6.8, 0, -1]);
});

// ---------- the calendar ----------
describe('months and ages', () => {
  it('counts whole months and lands on the first of the month', () => {
    expect(monthsBetween('2026-11-09', '2027-11-09')).toBe(12);
    expect(monthsBetween('2026-11-09', '2026-12-01')).toBe(1);
    [1, 12, 30].forEach((n) => expect(monthsBetween('2026-11-09', monthAt('2026-11-09', n))).toBe(n));
    expect(monthAt('2026-11-09', 2)).toBe('2027-01-01');
    expect(monthAt('2026-12-31', 12)).toBe('2027-12-01');
  });

  it('knows how old he is and when the goal birthday is', () => {
    expect(ageAt('1989-07-01', '2026-07-01', 0)).toBeCloseTo(37, 2);
    expect(ageAt('1989-07-01', '2026-07-01', 18)).toBeCloseTo(38.5, 2);
    expect(monthAt(m.from, goalMonthOf(m, m.base) + 1)).toBe('2034-07-01');
  });
});

// ---------- the market ----------
describe('one step of a slider', () => {
  it('lands on even steps, also from a value in between', () => {
    expect([nextStep(3000, 1000, 50, -1), nextStep(3000, 1000, 50, 1)]).toEqual([2950, 3050]);
    expect([nextStep(3039, 1000, 50, -1), nextStep(3039, 1000, 50, 1)]).toEqual([3000, 3050]);
    expect(nextStep(3.5, 0, 0.5, 1)).toBe(4);
  });
});

describe('market months', () => {
  it('are moved to the yearly return he picks', () => {
    const g = centred(m.months, 6.5);
    const yearly = g.reduce((s, v) => s + Math.log(v), 0) / g.length;
    expect((Math.exp(yearly * 12) - 1) * 100).toBeCloseTo(6.5, 6);
  });

  it('keep the part out of stocks at the safe rate', () => {
    expect(mixed([1.1, 0.9], 0, 0)[0]).toBeCloseTo(1, 9);
    expect(mixed([1.1, 0.9], 50, 0)[0]).toBeCloseTo(1.05, 9);
    expect(mixed([1.1, 0.9], 100, 5)[1]).toBeCloseTo(0.9, 9);
  });
});

// ---------- what goes in ----------
describe('schedule', () => {
  it('starts deposits in their month and adds the later ones', () => {
    const f = flat({ deposits: { monthly: 1000, from: '2027-02-01', payroll_monthly: 100, later: { monthly: 400, from: '2027-05-01' } } });
    const { cash } = schedule(f, f.base, 8);
    expect(Array.from(cash)).toEqual([100, 100, 1100, 1100, 1100, 1500, 1500, 1500]);
  });

  it('puts part of every raise to work, and all of a jump', () => {
    const one = whatIf({ ...sent, inflation_pct: 0, deposits: { monthly: 1000, from: '2026-11-09' }, pay: { gross_year: 120000, keep_on_raises: 0.5, raise_month: 4 }, levers: { raise_pct: 10, raise_saved_pct: 50 } });
    const { cash } = schedule(one, one.base, 24);
    expect(cash[0]).toBe(1000);
    expect(cash[4]).toBeCloseTo(1250, 6);
    const jumped = schedule(one, { ...one.base, raise: 0, saved: 100, events: [{ kind: 'jump', on: '2027-06-01', size: 100 }] }, 12).cash;
    expect(jumped[11] - jumped[0]).toBeCloseTo(5000, 6);
  });

  it('stops deposits while out of work, and takes and adds lump sums', () => {
    const f = flat({ deposits: { monthly: 1000, from: '2026-11-09' } });
    const on = '2027-03-01';
    const { cash } = schedule(f, { ...f.base, events: [{ kind: 'gap', on, size: 2 }] }, 8);
    expect(Array.from(cash).filter((v) => v === 0)).toHaveLength(2);
    const cost = schedule(f, { ...f.base, events: [{ kind: 'cost', on, size: 5000 }, { kind: 'bonus', on: '2027-05-01', size: 700 }] }, 8).cash;
    expect(Math.min(...cost)).toBe(-4000);
    expect(Math.max(...cost)).toBe(1700);
    const { shock } = schedule(f, { ...f.base, events: [{ kind: 'crash', on, size: 40 }] }, 8);
    expect([...shock.values()]).toEqual([0.6]);
  });
});

// ---------- the futures ----------
describe('run', () => {
  it('matches a sum done by hand when the market stands still', () => {
    const f = flat({ start: { date: '2026-11-01', value: 0 }, deposits: { monthly: 1000, from: '2026-11-01' }, target: 24000 });
    const still = engineFor({ ...f, months: f.months.map(() => 0) }, { paths: 20 });
    const { first } = run(f, { ...f.base, real: 0 }, still.full, new Float64Array(600).fill(1), still.months);
    expect(new Set(first)).toEqual(new Set([23]));
  });

  it('gives the same answer every time and on every page', () => {
    const again = engineFor(whatIf(sent), { paths: 2000 });
    expect(answer(m, m.base, engine).share).toBe(answer(m, m.base, again).share);
    expect(brief(m, m.base, engine).share).toBe(answer(m, m.base, engine).share);
    expect(brief(m, m.base, engine).mid).toBe(answer(m, m.base, engine).mid.date);
    expect(brief(m, m.base, engine, [35000, 70000]).share).toBe(brief(m, m.base, engine).share);
  });

  it('passes the stops in order', () => {
    const b = brief(m, m.base, engine, [35000, 70000, 175000, 350000]);
    const mids = [35000, 70000, 175000, 350000, 700000].map((t) => b.stops[t].mid);
    expect([...mids].sort()).toEqual(mids);
    expect(b.stops[35000].early <= b.stops[35000].late).toBe(true);
  });

  it('moves the right way for every lever', () => {
    const share = (over) => brief(m, { ...m.base, ...over }, engine).share;
    const now = share({});
    expect(now).toBeGreaterThan(0.1);
    expect(now).toBeLessThan(0.5);
    expect(share({ monthly: 3000 })).toBeGreaterThan(now);
    expect(share({ raise: 12 })).toBeGreaterThan(now);
    expect(share({ goalAge: 46 })).toBeGreaterThan(now);
    expect(share({ target: 900000 })).toBeLessThan(now);
    expect(share({ real: 3.5 })).toBeLessThan(now);
    expect(share({ stocks: 20 })).toBeLessThan(now);
    expect(share({ events: [newEvent('jump', m.from)] })).toBeGreaterThan(now);
    ['crash', 'gap', 'cost'].forEach((kind) => expect(share({ events: [newEvent(kind, m.from)] })).toBeLessThan(now));
  });

  it('draws a lucky, a middle and an unlucky line that never cross', () => {
    const a = answer(m, m.base, engine);
    expect(a.lines.length).toBeGreaterThan(10);
    a.lines.forEach((l) => expect(l.p10 <= l.p50 && l.p50 <= l.p90).toBe(true));
    expect(a.early.age).toBeLessThan(a.late.age);
    expect(dots(a)).toHaveLength(100);
    expect(dots(a).filter((d) => d === 'on')).toHaveLength(points(a.share));
  });

  it('never calls a future certain unless every one arrived', () => {
    expect(points(0.998)).toBe(99);
    expect(points(1)).toBe(100);
    expect(points(0.004)).toBe(0);
  });
});

// ---------- pushes ----------
describe('what helps most', () => {
  it('is measured from the same futures as the headline', () => {
    const more = pushes(m, m.base).find((p) => p.key === 'monthly');
    expect(gainOf(m, m.base, engine, more)).toBe(points(answer(m, more.to, engine).share) - points(answer(m, m.base, engine).share));
  });

  it('leaves the raise pushes out when the desk does not know his pay', () => {
    const plain = whatIf(nopay);
    expect(plain.state).toBe('ok');
    expect(pushes(plain, plain.base).map((p) => p.key)).toEqual(['monthly', 'bonus', 'age']);
  });
});

// ---------- not ready ----------
describe('reading the answer', () => {
  it('waits with the reason when there is no plan or no history', () => {
    expect(whatIf(empty)).toEqual({ state: 'not_ready', note: 'The flight plan does not carry your pay and raises yet.' });
    expect(whatIf(null).state).toBe('none');
    expect(whatIf({ ...sent, market: { months: [0.01] } }).state).toBe('not_ready');
  });

  it('carries the plan presets on the same base', () => {
    expect(m.presets.map((p) => p.key)).toEqual(['A', 'B', 'C', 'D']);
    expect(same(m.presets[1].levers, m.base)).toBe(true);
    expect(m.presets[3].levers.events).toEqual([{ kind: 'jump', on: '2029-07-01', size: 80 }]);
  });

  it('keeps his own values inside each slider', () => {
    const r = reach(m);
    ['monthly', 'raise', 'saved', 'stocks', 'real', 'target', 'goalAge'].forEach((k) => expect(m.base[k] >= r[k].min && m.base[k] <= r[k].max).toBe(true));
  });
});

// ---------- words and what he keeps ----------
describe('names', () => {
  it('says only what differs from the plan', () => {
    expect(label(m.base, m.base)).toBe('Your plan');
    expect(label({ ...m.base, monthly: 2500, goalAge: 46, events: [newEvent('crash', m.from)] }, m.base)).toBe('$2.5K a month, market crash, $700K by 46');
    expect(monthlyWords(12500)).toBe('$12.5K');
    expect(monthlyWords(2000)).toBe('$2K');
    expect(sizeWords({ kind: 'gap', size: 1 })).toBe('1 month');
    expect(sizeWords({ kind: 'cost', size: 20000 })).toBe('−$20K');
    expect(Object.keys(EVENTS)).toEqual(['jump', 'crash', 'gap', 'cost', 'bonus']);
  });

  it('keeps six at most and drops anything it cannot read', () => {
    const box = {};
    const store = { getItem: (k) => box[k] ?? null, setItem: (k, v) => (box[k] = v) };
    writeKept(Array.from({ length: 8 }, (_, i) => ({ id: `k${i}`, levers: m.base })), store);
    expect(readKept(store)).toHaveLength(6);
    box['desk.whatif.kept'] = JSON.stringify([{ id: 'bad', levers: { events: [] } }, { id: 'ok', levers: m.base }, null]);
    expect(readKept(store).map((k) => k.id)).toEqual(['ok']);
    box['desk.whatif.kept'] = '{oops';
    expect(readKept(store)).toEqual([]);
  });
});
