import { describe, expect, it } from 'vitest';
import steps from '../fixtures/decisions.next-steps.json';
import given from '../fixtures/decisions.next-steps.given.json';
import queue from '../fixtures/decisions.queue.json';
import journal from '../fixtures/decisions.journal.json';
import checks from '../fixtures/decisions.flight-plan.checkpoints.json';
import { deck, readCount, readLater, stampOf, tomorrow, writeCount, writeLater } from './deck.js';

const today = '2026-11-09';
const full = (over = {}) => deck({ steps, queue, placing: journal, checks, today, ...over });
const row = (over) => ({ id: 'plan:NOVA:a', symbol: 'NOVA', date: '2026-11-08', until: '2026-11-12', text: 'Sell 3 NOVA', source: 'plan', ref: { symbol: 'NOVA', step_id: 'a' }, completes: 'broker', ...over });
const box = () => {
  const kept = {};
  return { getItem: (k) => kept[k] ?? null, setItem: (k, v) => (kept[k] = v), kept };
};

describe('the stack', () => {
  it('puts what is ready to place first, then the nearest deadline, then yes or no questions', () => {
    const kinds = full().cards.map((c) => c.kind);
    expect(kinds[0]).toBe('place');
    expect(kinds[kinds.length - 1]).toBe('check');
    const ask = full().cards.filter((c) => c.kind === 'decide').map((c) => c.until);
    expect([...ask].sort()).toEqual(ask);
  });

  it('gives every card one main button and a way to put it off', () => {
    full({ steps: given }).cards.forEach((c) => {
      expect(c.title).toBeTruthy();
      expect(c.go.label).toBeTruthy();
      expect(c.go.path).toMatch(/^\/api\/decisions\//);
      expect(c.later).toBeTruthy();
      expect(c.due).not.toMatch(/miss|late|overdue/i);
    });
  });

  it('asks for a line of why only when a rule is lit, in plain words', () => {
    const lit = full().cards.find((c) => c.title === 'Buy $400 ACME');
    expect(lit).toMatchObject({ ask: true, where: 'Individual, on margin', skip: { label: 'Pass' } });
    expect(lit.warn.map((w) => w.name)).toEqual(['Cash', 'Rules']);
    expect(lit.warn[1].text).toBe('Breaks your rule: no margin buys.');
    const calm = full().cards.find((c) => c.kind === 'decide' && !c.ask);
    expect(calm.skip.label).toBe('No thanks');
  });

  it('shows a ticket only once he said yes', () => {
    full().cards.forEach((c) => expect(Boolean(c.ticket)).toBe(c.kind === 'place'));
  });

  it('can be closed from his own plan steps', () => {
    const { cards } = full({ steps: { items: [row({})] }, queue: null, placing: null, checks: null });
    expect(cards).toHaveLength(1);
    expect(cards[0]).toMatchObject({ kind: 'step', kick: 'Your plan', due: 'By Nov 12', go: { method: 'POST', path: '/api/decisions/plans/NOVA/steps/a/done' }, skip: null, broker: true });
  });

  it('says due now once the window is over, and last day on its last day', () => {
    const due = (until) => full({ steps: { items: [row({ until })] }, queue: null, placing: null, checks: null }).cards[0].due;
    expect(due('2026-11-08')).toBe('Due now');
    expect(due(today)).toBe('Last day');
  });

  it('leaves out what another step covers or the queue already asks', () => {
    const items = [row({ covered_by: 'given:1' }), row({ id: 'd', completes: 'you', done: '/x', ref: { decision_id: queue.items[0].id } })];
    expect(full({ steps: { items }, placing: null, checks: null }).cards.some((c) => c.kind === 'step')).toBe(false);
  });

  it('hides what was put off or just pressed', () => {
    const all = full().cards;
    const id = all[1].id;
    const off = full({ hidden: { [id]: '2026-11-10' } });
    expect(off.cards.some((c) => c.id === id)).toBe(false);
    expect(off.later).toBe(1);
    expect(full({ hidden: { [id]: today } }).cards).toHaveLength(all.length);
    expect(full({ gone: [id] }).cards).toHaveLength(all.length - 1);
  });

  it('does not ask about a checkpoint the desk is still reading, but lists it', () => {
    const paths = { done: { method: 'POST', path: '/api/decisions/flight-plan/checkpoints/trades/done' }, pass_on: { method: 'POST', path: '/api/decisions/flight-plan/checkpoints/trades/pass' } };
    const point = (over) => ({ key: 'trades', date: '2026-11-06', name: 'November trades done', pass: 'One lot sold', state: 'due', judged_by: 'desk', value: 'Waiting for Fidelity data after Nov 2', ...paths, ...over });
    const see = (over) => deck({ steps: null, queue: null, placing: null, checks: { items: [point(over)] }, today });
    expect(see({}).cards).toEqual([]);
    expect(see({}).ahead[0]).toMatchObject({ title: 'November trades done', why: 'One lot sold. Waiting for Fidelity data after Nov 2', card: null });
    expect(see({}).next).toBeNull();
    expect(see({ value: null }).cards).toHaveLength(1);
    expect(see({ judged_by: 'you' }).cards).toHaveLength(1);
    expect(see({ judged_by: 'you' }).ahead).toEqual([]);
  });

  it('lists what is coming by day, and copes with nothing at all', () => {
    const { ahead, next } = full();
    expect(ahead.map((r) => r.day)).toEqual(ahead.map((r) => r.day).sort());
    expect(ahead.every((r) => r.day >= today)).toBe(true);
    expect(next).toBe(ahead[0]);
    expect(deck({ steps: null, queue: null, placing: null, checks: null, today })).toEqual({ cards: [], later: 0, ahead: [], next: null });
  });
});

describe('what this device remembers', () => {
  it('brings a card back the next day', () => {
    const store = box();
    expect(tomorrow('2026-12-31')).toBe('2027-01-01');
    writeLater({ a: tomorrow(today) }, store);
    expect(readLater(today, store)).toEqual({ a: '2026-11-10' });
    expect(readLater('2026-11-10', store)).toEqual({});
  });

  it('counts what he did today and starts again tomorrow', () => {
    const store = box();
    writeCount(today, 3, store);
    expect(readCount(today, store)).toBe(3);
    expect(readCount('2026-11-10', store)).toBe(0);
    store.kept['desk.today.done'] = 'oops';
    expect(readCount(today, store)).toBe(0);
    expect(stampOf('2026-11-09')).toEqual({ mon: 'Nov', day: '9' });
  });
});
