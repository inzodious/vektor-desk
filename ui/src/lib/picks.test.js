import { describe, expect, it } from 'vitest';
import sample from '../fixtures/engine.paper-lists.json';
import fresh from '../fixtures/engine.paper-lists.fresh.json';
import race from '../fixtures/engine.lab.leaderboard.json';
import { pickList } from './picks.js';

const [list] = sample.lists;
const only = (over) => pickList({ lists: [{ ...list, ...over }] }, list.id);

describe('a list of picks, opened', () => {
  const v = pickList(sample, list.id);

  it('says when it was bought, when it ends and how many companies are ahead', () => {
    expect(v.rule).toMatch(/^Companies with fast sales growth/);
    expect(v.facts).toEqual([
      ['Bought', 'Aug 4, 2026'],
      ['Held until', 'Aug 4, 2029'],
      ['Companies ahead', '5 of 9'],
      ['Typical company', '+6.3%'],
    ]);
  });

  it('keeps the total it must finish ahead apart from the yearly figure of the test', () => {
    expect(v.notes).toEqual(['Needs to finish about 19 points ahead on Aug 4, 2029 to rule out luck.', 'The rule was 1.6 points a year ahead when tested on 2011 to 2025, which could still be luck.', 'One company was left out because it is being bought.']);
    expect(only({ to_prove_pts: null }).notes[0]).toMatch(/^The rule was/);
    expect(only({ tested: { from: 2011, to: 2025, ahead_pts: 4.2, t: 2.6 } }).notes[1]).toBe('The rule was 4.2 points a year ahead when tested on 2011 to 2025.');
    expect(only({ tested: { ahead_pts: -0.4, t: -0.2 }, left_out: null }).notes[1]).toBe('The rule was 0.4 points a year behind when tested, which could still be luck.');
    expect(only({ tested: null, to_prove_pts: null, left_out: null }).notes).toEqual([]);
  });

  it('gives each company its lead, its return and a word when it has no price or stopped trading', () => {
    expect(v.rows[0]).toEqual({ symbol: 'GOOD', name: 'Good Company (synthetic)', ret: '+24.6%', ahead: '+21.6 pts', up: true, state: null });
    expect(v.rows.find((r) => r.symbol === 'PINE')).toMatchObject({ up: false, state: 'Stopped trading' });
    expect(v.rows.find((r) => r.symbol === 'WAIT')).toMatchObject({ ret: null, ahead: null, up: false, state: 'Waiting for prices' });
    expect(v.more).toBe('Show all 10 companies');
    expect(only({ rows: list.rows.slice(0, 8) }).more).toBeNull();
  });

  it('matches its row in the race, and stays quiet when the list is not there', () => {
    expect(race.rows.find((r) => r.kind === 'list')).toMatchObject({ id: list.id, excess_pts: list.excess_pts, checkpoint_on: list.ends });
    expect([pickList(fresh, list.id), pickList(null, list.id), pickList({ lists: 'x' }, list.id)]).toEqual([null, null, null]);
    expect(only({ starts: null, ends: null, names_ahead: null, typical_pct: null, rows: null })).toMatchObject({ facts: [], rows: [], more: null });
  });
});
