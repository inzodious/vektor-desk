import { describe, expect, it, vi } from 'vitest';
import sent from '../fixtures/engine.household.json';
import { ask, house } from './house.js';
import { household, readBrief, writeBrief } from './houseEngine.js';

const m = house(sent);

function fake() {
  const seen = [];
  let reply = null;
  const open = vi.fn((data, lives, onReply) => {
    reply = onReply;
    return { run: (job) => seen.push(job), stop: vi.fn() };
  });
  return { open, seen, answer: (more = {}) => reply({ id: seen.at(-1).id, answer: { of: seen.at(-1).over.x }, ...more }) };
}

// ---------- the line ----------
describe('the line of questions', () => {
  it('runs one at a time, the most urgent first', async () => {
    const f = fake();
    const e = household({}, { open: f.open });
    const first = e.ask({ over: { x: 1 } }, { rank: 3 });
    e.ask({ over: { x: 2 } }, { rank: 3 });
    const live = e.ask({ over: { x: 3 } }, { rank: 0 });
    expect(f.seen.map((j) => j.over.x)).toEqual([1]);
    f.answer();
    expect(await first.answer).toEqual({ of: 1 });
    expect(f.seen.at(-1).over.x).toBe(3);
    f.answer();
    expect(await live.answer).toEqual({ of: 3 });
    expect(f.open).toHaveBeenCalledTimes(1);
    e.close();
  });

  it('skips a question that was dropped, and answers a known one at once', async () => {
    const f = fake();
    const e = household({}, { open: f.open });
    const a = e.ask({ over: { x: 1 } });
    e.ask({ over: { x: 2 } }).drop();
    f.answer();
    await a.answer;
    expect(f.seen).toHaveLength(1);
    expect(e.ask({ over: { x: 1 } }).now).toEqual({ of: 1 });
    expect(e.ask({ over: { x: 1 } }, { count: 10 }).now).toBeNull();
    e.close();
  });

  it('fails the question when the simulator stops, then starts again', async () => {
    const f = fake();
    const e = household({}, { open: f.open });
    const a = e.ask({ over: { x: 1 } });
    f.answer({ id: null, error: 'gone' });
    await expect(a.answer).rejects.toThrow('gone');
    const b = e.ask({ over: { x: 2 } });
    f.answer();
    expect(await b.answer).toEqual({ of: 2 });
    expect(f.open).toHaveBeenCalledTimes(2);
    e.close();
  });

  it('works on the page where there is no worker', async () => {
    const e = household(m.data, { lives: 200 });
    const a = await e.ask(ask(m, m.base)).answer;
    expect(a.arrive).toHaveLength(100);
    expect(a.paths).toBe(200);
    await expect(e.ask({ over: { nonsense: 1 } }).answer).rejects.toThrow('nonsense');
    e.close();
  });
});

// ---------- between visits ----------
it('remembers his way there until the numbers change', () => {
  const box = {};
  const store = { getItem: (k) => box[k] ?? null, setItem: (k, v) => (box[k] = v) };
  expect(readBrief(m, store)).toBeNull();
  writeBrief(m, { share: 0.1 }, store);
  expect(readBrief(m, store)).toEqual({ share: 0.1 });
  expect(readBrief(house({ ...sent, version: 2 }), store)).toBeNull();
});
