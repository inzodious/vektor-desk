import { describe, expect, it } from 'vitest';
import sent from '../fixtures/engine.household.json';
import waits from '../fixtures/engine.household.plan.json';
import { engineFor } from '../../../research/household/household.mjs';
import { PAST, ageText, ask, askFar, briefAsks, briefOf, caseOf, course, facts, gap, gapWords, grid, house, label, landing, lastAge, movesWords, pastView, pushes, reach, readKept, same, setSpend, settings, told, withCase, writeKept } from './house.js';
import { newEvent } from './whatif.js';

const m = house(sent);
const engine = engineFor(m.data, { paths: 600, past: PAST });
const run = (levers) => {
  const q = ask(m, levers);
  return told(m, engine.answer(q.over, 600, q.age));
};
const over = (more) => ({ ...m.base, over: { ...m.base.over, ...more } });

// ---------- reading the answer ----------
describe('his numbers', () => {
  it('starts from the file, with the card paid first', () => {
    expect(m.state).toBe('ok');
    expect(m.base.over).toMatchObject({ spend_level: 3100, transfer: 2000, policy: 1, goal: 700000 });
    expect(m.base.goalAge).toBe(45);
    expect(m.base.events).toEqual([]);
    expect(m.start).toBe(16308);
    expect(Object.keys(m.base.over).some((k) => k.startsWith('jump'))).toBe(false);
  });

  it('waits with the reason when nothing is loaded or a number is missing', () => {
    expect(house(waits)).toEqual({ state: 'not_ready', note: 'Your income, spending and card numbers are not loaded on the desk yet.' });
    expect(house(null).state).toBe('none');
    expect(house({ ...sent, data: { ...sent.data, params: { ...sent.data.params, spend_level: null } } }).state).toBe('not_ready');
    expect(house({ ...sent, data: { ...sent.data, us: [] } }).state).toBe('not_ready');
  });

  it('shows two spending levels that are nearly the same as one', () => {
    expect(m.spending.map((c) => c.key)).toEqual(['today', 'halfway', 'less']);
  });

  it('asks only for settings the model has', () => {
    const every = { ...m.base, events: m.kinds.map((k) => newEvent(k, m.from)) };
    expect(m.kinds).toEqual(['jump', 'crash', 'gap', 'cost', 'bonus']);
    Object.keys(settings(m, every)).forEach((k) => expect(k in m.data.params, k).toBe(true));
    const old = house({ ...sent, data: { ...sent.data, params: Object.fromEntries(Object.entries(sent.data.params).filter(([k]) => !/^(crash_month|crash_pct|cost)/.test(k))) } });
    expect(old.kinds).toEqual(['jump', 'gap', 'bonus']);
  });
});

// ---------- levers ----------
describe('levers', () => {
  it('put an event in its month and its size in the model’s own units', () => {
    const s = settings(m, { ...m.base, events: [{ kind: 'crash', on: '2028-01-01', size: 35 }, { kind: 'gap', on: '2027-06-01', size: 6 }, { kind: 'jump', on: '2026-01-01', size: 80 }] });
    expect(s).toMatchObject({ crash_month: 12, crash_pct: 0.35, force_layoff_month: 5, force_layoff_len: 6, jump_month: 0, jump_pct: 0.8, cost_month: -1, lump_month: -1 });
  });

  it('move the answer the right way', () => {
    const now = run(m.base).mid.month;
    expect(run(over({ spend_level: 2100 })).mid.month).toBeLessThan(now);
    expect(run(over({ move_rate: 0.4 })).mid.month).toBeLessThan(now);
    expect(run(over({ move_raise: 0.2 })).mid.month).toBeLessThan(now);
    expect(run(over({ goal: 900000 })).mid.month).toBeGreaterThan(now);
    expect(run({ ...m.base, events: [newEvent('jump', m.from)] }).mid.month).toBeLessThan(now);
    ['crash', 'gap', 'cost'].forEach((kind) => expect(run({ ...m.base, events: [newEvent(kind, m.from)] }).mid.month, kind).toBeGreaterThan(now));
    expect(run({ ...m.base, goalAge: 48 }).share).toBeGreaterThan(run(m.base).share);
    expect(run({ ...m.base, goalAge: 48 }).mid.month).toBe(now);
  });

  it('pay the card first by default, which carries it for fewer months than a fixed transfer', () => {
    expect(run(m.base).carried).toBeLessThan(run(over({ policy: 0 })).carried);
  });

  it('keep his own values inside each slider', () => {
    const r = reach(m);
    const o = m.base.over;
    [['spend', o.spend_level], ['transfer', o.transfer], ['moves', o.move_rate * 100], ['lift', o.move_raise * 100], ['raise', o.raise_fixed * 100], ['saved', o.save_share * 100], ['real', o.real_ret * 100], ['goal', o.goal], ['goalAge', m.base.goalAge]].forEach(([k, v]) => {
      expect(v >= r[k].min && v <= r[k].max, k).toBe(true);
    });
  });
});

// ---------- his named cases ----------
describe('cases', () => {
  const income = (key) => m.income.find((c) => c.key === key);

  it('are recognised, and forgotten once a slider leaves them', () => {
    expect(caseOf(m, m.base, 'income').key).toBe('typical');
    expect(caseOf(m, m.base, 'spending').key).toBe('today');
    expect(caseOf(m, over({ move_rate: 0.2 }), 'income')).toBeNull();
  });

  it('bring everything they carry and put back what the last one changed', () => {
    const steady = withCase(m, m.base, income('steady'), 'income');
    expect(steady.over).toMatchObject({ raise_mode: 0, raise_fixed: 0.1 });
    const active = withCase(m, steady, income('active'), 'income');
    expect(active.over).toMatchObject({ raise_mode: 1, move_rate: 0.4, move_raise: 0.11, move_floor: 0 });
    expect(same(withCase(m, active, income('typical'), 'income'), m.base)).toBe(true);
  });

  it('a pay jump arrives as an event he can move, and leaves with the case', () => {
    const jump = withCase(m, { ...m.base, events: [newEvent('crash', m.from)] }, income('double'), 'income');
    expect(jump.events).toEqual([{ kind: 'jump', on: '2029-07-01', size: 100 }, newEvent('crash', m.from)]);
    expect(withCase(m, jump, income('typical'), 'income').events).toEqual([newEvent('crash', m.from)]);
  });

  it('a spending slider that lands on a case takes the whole case', () => {
    expect(caseOf(m, setSpend(m, m.base, 2100), 'spending').key).toBe('less');
    expect(setSpend(m, m.base, 2450).over.spend_level).toBe(2450);
  });

  it('fill a grid whose cells are the levers they load', () => {
    const g = grid(m, m.base);
    expect(g).toHaveLength(6);
    expect(g[0].cells.map((c) => c.key)).toEqual(['today', 'halfway', 'less']);
    expect(same(g[1].cells[0].levers, m.base)).toBe(true);
    const good = grid(m, over({ real_ret: 0.065 }));
    expect(good[2].cells[2].levers.over).toMatchObject({ real_ret: 0.065, spend_level: 2100, move_rate: 0.4 });
  });
});

// ---------- a hundred futures ----------
describe('landing', () => {
  it('drops a hundred dots, those on time left of the goal', () => {
    const v = landing(m, run(over({ spend_level: 2100, move_rate: 0.5, move_raise: 0.15 })), 45);
    expect(v.dots).toHaveLength(100);
    const on = v.dots.filter((d) => d.kind === 'on');
    expect(on.length).toBeGreaterThan(5);
    on.forEach((d) => expect(d.x).toBeLessThan(v.goal));
    v.dots.filter((d) => d.kind === 'late').forEach((d) => expect(d.x).toBeGreaterThanOrEqual(v.goal + 3));
    expect(new Set(v.dots.map((d) => `${d.x}-${d.y}`)).size).toBe(100);
  });

  it('puts the ones that never arrive in the last pile', () => {
    const v = landing(m, { arrive: Array.from({ length: 100 }, () => null) }, 45);
    expect(new Set(v.dots.map((d) => d.x))).toEqual(new Set([v.last]));
    expect(v.dots.every((d) => d.kind === 'late')).toBe(true);
  });
});

// ---------- the balance by age ----------
describe('the balance by age', () => {
  const at = (v, i) => v.ages[0] + i * 0.5;

  it('runs on past the goal until half the futures are there', () => {
    const quick = over({ spend_level: 2100 });
    const a = run(quick);
    const v = course(m, a, quick.over.goal, quick.goalAge);
    expect(at(v, v.half)).toBeCloseTo(a.mid.age, 1);
    expect(at(v, v.goal)).toBeCloseTo(45, 0);
    expect(v.half).toBeLessThan(v.x.length - 1);
    expect(v.middle[Math.floor(v.half)]).toBeGreaterThan(quick.over.goal * 0.7);
    v.ticks.forEach((t) => expect(at(v, t.i)).toBeCloseTo(Number(t.label), 6));
  });

  it('keeps one frame while the money moves, and only opens it for real debt', () => {
    const plain = run(m.base);
    const v = course(m, plain, 700000, 45);
    const w = course(m, run(over({ spend_level: 2100 })), 700000, 45);
    expect(v.frame).toEqual([0, 1050000]);
    expect(w.frame).toEqual(v.frame);
    expect(w.ages).toEqual(v.ages);
    const deep = { ...plain, lines: plain.lines.map((l) => ({ ...l, p10: -200000 })) };
    expect(course(m, deep, 700000, 45).frame).toEqual([-200000, 1050000]);
  });

  it('watches the same lives to the last month when they are slow', () => {
    const slow = over({ spend_level: 4000, move_rate: 0 });
    const a = run(slow);
    expect(pastView(a)).toBe(true);
    const q = askFar(m, slow, a);
    const far = told(m, engine.answer(q.over, 600, q.age));
    expect(far.lines.at(-1).month).toBe(239);
    expect(far.lines.slice(0, a.lines.length)).toEqual(a.lines);
    expect(far.mid).toEqual(a.mid);
    expect(askFar(m, over({ spend_level: 2100 }), run(over({ spend_level: 2100 })))).toEqual(ask(m, over({ spend_level: 2100 })));
  });

  it('leaves the half-way mark out when it falls outside the picture', () => {
    const a = run(m.base);
    expect(course(m, { ...a, mid: null }, 700000, 45).half).toBe(null);
    expect(course(m, { ...a, mid: { month: 239, age: 60 } }, 700000, 45).half).toBe(null);
  });
});

// ---------- words ----------
describe('words', () => {
  it('count months and years the way he would', () => {
    expect([0, 1, 7, 12, 19, 24, -30].map(gapWords)).toEqual([null, '1 month', '7 months', '1 year', '1.6 years', '2 years', '2.5 years']);
    expect([0, 0.05, 0.13, 0.4, 0.5, 0.6, 1].map(movesWords)).toEqual(['Never', 'Every 20 years', 'Every 8 years', 'Every 2.5 years', 'Every 2 years', 'Every 1.7 years', 'Every year']);
    expect(ageText(m, { age: 48.02 })).toBe('48.0');
    expect(ageText(m, null)).toBe(`${lastAge(m)}+`);
    expect(gap({ month: 100 }, { month: 80 })).toBe(20);
    expect(gap(null, { month: 200 })).toBe(40);
  });

  it('name a mix by what differs from today', () => {
    expect(label(m, m.base)).toBe('If nothing changes');
    expect(label(m, grid(m, m.base)[2].cells[1].levers)).toBe('Halfway, Active job moves');
    expect(label(m, { ...over({ spend_level: 2450, move_rate: 0.25, policy: 0, transfer: 1500 }), events: [newEvent('gap', m.from)] })).toBe('$2.45K spending, job moves every 4 years for +7%, the same amount no matter what, $1.5K a month, out of work 6 months');
  });

  it('say what the card did', () => {
    const a = { sent: 1218, net: 294000, carried: 18.2, interest: 2477 };
    expect(facts(m, m.base, a).map((f) => [f.name, f.value, f.more])).toEqual([
      ['Invested a month', '$1,220', 'on average'],
      ['Worth at 45', '$294K', 'after the card'],
      ['With card debt', '18 months', 'of 91, $2,477 interest'],
    ]);
    expect(facts(m, m.base, { ...a, carried: 0.2 })[2]).toMatchObject({ value: 'Never', more: 'paid in full' });
  });
});

// ---------- pushes, Today and what he keeps ----------
describe('beside the page', () => {
  it('offers only pushes that fit how he is paid and pays', () => {
    expect(pushes(m, m.base).map((p) => p.key)).toEqual(['spend', 'moves', 'lift', 'send', 'bonus']);
    expect(pushes(m, over({ raise_mode: 0, policy: 0, save_share: 0.5 })).map((p) => p.key)).toEqual(['spend', 'raise', 'policy', 'send', 'saved', 'bonus']);
    expect(pushes(m, { ...over({ policy: 2 }), events: [newEvent('bonus', m.from)] }).map((p) => p.key)).toEqual(['spend', 'moves', 'lift']);
  });

  it('gives Today the same age and odds as the page', () => {
    const b = briefOf(m, briefAsks(m).map((q) => ({ stop: q.stop, a: engine.answer(q.over, 600, q.age) })));
    const a = run(m.base);
    expect(b.share).toBe(a.share);
    expect(b.age).toBe(a.mid.age);
    const mids = [35000, 70000, 175000, 350000, 700000].map((s) => b.stops[s].mid);
    expect([...mids].sort()).toEqual(mids);
  });

  it('keeps six mixes and drops any the model can no longer read', () => {
    const box = {};
    const store = { getItem: (k) => box[k] ?? null, setItem: (k, v) => (box[k] = v) };
    writeKept(Array.from({ length: 8 }, (_, i) => ({ id: `k${i}`, levers: m.base })), store);
    expect(readKept(m, store).map((k) => k.id)).toEqual(['k2', 'k3', 'k4', 'k5', 'k6', 'k7']);
    const [key] = Object.keys(box);
    box[key] = JSON.stringify([{ id: 'old', levers: { over: { spend_level: 1 }, events: [], goalAge: 45 } }, { id: 'odd', levers: { ...m.base, events: [{ kind: 'meteor' }] } }, { id: 'ok', levers: m.base }, null]);
    expect(readKept(m, store).map((k) => k.id)).toEqual(['ok']);
    box[key] = '{oops';
    expect(readKept(m, store)).toEqual([]);
  });
});
