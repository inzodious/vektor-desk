import { describe, expect, it } from 'vitest';
import card from '../fixtures/decisions.flight-plan.card.json';
import bare from '../fixtures/decisions.flight-plan.card.bare.json';
import none from '../fixtures/decisions.flight-plan.card.fresh.json';
import list from '../fixtures/decisions.flight-plan.checkpoints.json';
import empty from '../fixtures/decisions.flight-plan.checkpoints.fresh.json';
import { actPath, checkpointRow, checkpoints, flightCard } from './flightplan.js';

const BASE = '/api/decisions/flight-plan/checkpoints/';

describe('checkpoints', () => {
  const view = checkpoints(list);

  it('puts what is due first, then what is ahead, and keeps the judged ones apart', () => {
    expect(view.open.map((r) => r.key)).toEqual(['sample-transfer', 'sample-trades', 'sample-spend', 'sample-tax', 'sample-income', 'sample-auto', 'sample-review']);
    expect(view.judged.map((r) => r.key)).toEqual(['sample-cap', 'sample-card']);
    expect(view).toMatchObject({ plan: 'Sample flight plan', due: 1, empty: false });
  });

  it('gives a row its date, name, state and the one number the desk has', () => {
    expect(view.open[2]).toMatchObject({ stamp: 'Nov 30', name: 'Monthly spending', chip: { t: 'Coming up', tone: '' }, value: '$640 so far', pass: 'At or under $2,000 outside rent', source: 'Transactions', mine: false });
    expect(view.open[0]).toMatchObject({ stamp: 'Nov 9', chip: { t: 'Due', tone: 'info' }, value: null, source: 'You judge this one', mine: true });
  });

  it('never words a checkpoint that was not met as missed or late', () => {
    const row = view.judged[0];
    expect(row.chip).toEqual({ t: 'Not met', tone: '' });
    expect(view.judged.map((r) => r.chip.t).join(' ')).not.toMatch(/missed|late|overdue|failed/i);
  });

  it('offers a verdict only on a checkpoint he judges, and only the undo once he has marked it', () => {
    expect(view.open[0]).toMatchObject({ done: `${BASE}sample-transfer/done`, passOn: `${BASE}sample-transfer/pass`, undo: null });
    expect(view.open[1]).toMatchObject({ done: null, passOn: null, undo: null });
    expect(view.judged[1]).toMatchObject({ done: null, passOn: null, undo: `${BASE}sample-card`, reason: 'You marked it passed.' });
  });

  it('follows only the desk’s own checkpoint routes', () => {
    expect(actPath({ method: 'POST', path: `${BASE}a/done` }, 'POST', 'done')).toBe(`${BASE}a/done`);
    expect(actPath({ method: 'DELETE', path: `${BASE}a` }, 'DELETE')).toBe(`${BASE}a`);
    expect(actPath({ method: 'POST', path: `${BASE}a/pass` }, 'POST', 'done')).toBeNull();
    expect(actPath({ method: 'DELETE', path: `${BASE}a/b` }, 'DELETE')).toBeNull();
    expect(actPath({ method: 'POST', path: '/api/box/actions/a/done' }, 'POST', 'done')).toBeNull();
    expect(actPath({ method: 'GET', path: `${BASE}a/done` }, 'POST', 'done')).toBeNull();
    expect(actPath(null, 'POST', 'done')).toBeNull();
  });

  it('reads a state it does not know as coming up, and shows nothing with no plan', () => {
    expect(checkpointRow({ key: 'x', name: 'Later', state: 'someday', date: 'soon' })).toMatchObject({ state: 'ahead', stamp: null, judged: false });
    expect(checkpoints(empty)).toMatchObject({ open: [], judged: [], empty: true });
    expect(checkpoints(null).empty).toBe(true);
  });
});

describe('the Bridge flight plan card', () => {
  it('names the next action with its date, the next checkpoint and the line he is tracking', () => {
    const v = flightCard(card);
    expect(v.plan).toBe('Sample flight plan');
    expect(v.action).toEqual({ text: 'Move $200 from Individual to the bank for the card', stamp: 'Nov 9', line: 'Due now · to Nov 12' });
    expect(v.point).toMatchObject({ key: 'sample-transfer', stamp: 'Nov 9', name: 'Automatic transfer cancelled', chip: { t: 'Due', tone: 'info' } });
    expect(v.scenario).toBe('Tracking line B, the spending plan');
  });

  it('keeps a step past its window on its date with no end day, and never calls it late', () => {
    const v = flightCard({ card: { ...card.card, next_action: { ...card.card.next_action, due_from: '2026-11-03', due_to: '2026-11-06' } } });
    expect(v.action).toEqual({ text: 'Move $200 from Individual to the bank for the card', stamp: 'Nov 3', line: 'Due now' });
  });

  it('drops the parts the desk does not have yet, and the whole card with no plan', () => {
    const v = flightCard(bare);
    expect(v.action).toBeNull();
    expect(v.scenario).toBeNull();
    expect(v.point.name).toBe('Automatic transfer cancelled');
    expect(flightCard(none)).toBeNull();
    expect(flightCard(null)).toBeNull();
    expect(flightCard({ card: { as_of: '2026-11-09', plan: { name: 'Sample flight plan' }, next_action: null, next_checkpoint: null, scenario: null } })).toBeNull();
  });
});
