import { describe, expect, it } from 'vitest';
import sent from '../fixtures/engine.strategy-board.json';
import offers from '../fixtures/opportunities.json';
import buffer from '../fixtures/opportunities.buffer.json';
import waiting from '../fixtures/opportunities.wait.json';
import clear from '../fixtures/preflight.json';
import blocked from '../fixtures/preflight.margin.json';
import washed from '../fixtures/preflight.wash.json';
import { draftOf, fit, ideas, inAYear, lampWords, onSale, planHolds, readyWords, spendable, startAt } from './ideas.js';

describe('names worth a look', () => {
  const v = ideas(sent);

  it('keeps the order sent, without the baskets', () => {
    expect(v.rows.map((r) => r.symbol)).toEqual(['FXAIX', 'GOOD', 'STDY', 'SPLT', 'NOVA', 'QUAL', 'DEBT', 'ACME']);
    expect(v.rows[0]).toMatchObject({ bar: true, name: 'S&P 500 fund', beats: null });
    expect(v.rows[1]).toMatchObject({ name: 'Good Company', beats: 46, chip: { t: 'Passes', tone: 'ok' }, ceiling: { value: 120, under: true } });
    expect(v.rows[4].ceiling.under).toBe(false);
    expect(v.disclosure).toMatch(/not advice/);
  });

  it('is empty while the board is not ready', () => {
    expect(ideas(null)).toBeNull();
    expect(ideas({ status: 'not_ready' })).toBeNull();
  });

  it('marks the ones on sale', () => {
    expect(onSale(offers).QUAL).toBe('Worth buying now');
    expect(onSale(null)).toEqual({});
  });

  it('says when new money starts and why the plan holds a name', () => {
    const now = new Date('2026-11-09T16:42:00Z');
    expect(planHolds(offers, now)).toEqual({ starts: null, why: {} });
    expect(planHolds(waiting, now)).toEqual({
      starts: 'Dec 1',
      why: { QUAL: 'Your flight plan starts new money on Dec 1; until then spare cash follows your steps.', NOVA: 'Your flight plan sends new money only to FXAIX and VXUS.' },
    });
    expect(planHolds(waiting, new Date('2026-12-02T16:00:00Z')).starts).toBeNull();
    expect(planHolds(null)).toEqual({ starts: null, why: {} });
  });
});

describe('trying an amount', () => {
  it('turns the odds into dollars', () => {
    const y = inAYear({ range: [-20, 10, 50] }, 500);
    expect([y.lo, y.mid, y.hi]).toEqual([400, 550, 750]);
    expect(y.left < y.now && y.now < y.tick && y.left + y.width <= 100).toBe(true);
    expect(inAYear({ range: null }, 500)).toBeNull();
  });

  it('starts with cash he has', () => {
    expect(startAt(142)).toBe(100);
    expect(startAt(9000)).toBe(500);
    expect(startAt(0)).toBe(500);
    expect([spendable({ cash: { spendable_usd: 0, free_usd: 900 } }, 900), spendable({ cash: {} }, 142), spendable(null, null)]).toEqual([0, 142, 0]);
  });

  it('says the plan keeps the cash when none is left above the buffer', () => {
    expect(readyWords(buffer, spendable(buffer, 642))).toBe('None above the $700 your plan keeps');
    expect(readyWords({ cash: { keep_usd: 700 } }, 142)).toBe('$142 ready');
    expect([readyWords({ cash: { keep_usd: null } }, 0), readyWords(null, 0)]).toEqual(['None ready today', 'None ready today']);
  });

  it('reads the rules in plain words', () => {
    expect(fit(clear)).toMatchObject({ t: 'Fits your rules', tone: 'ok', loud: [] });
    expect(fit(blocked).loud.map((l) => l.name)).toEqual(['Cash', 'Rules']);
    expect(fit(blocked).loud[1].text).toBe('Breaks your rule: no margin buys.');
    expect(fit(washed)).toMatchObject({ t: 'Worth a second look', state: 'flagged' });
    expect(fit(washed).loud[0].text).toContain('Oct 20');
    expect(fit(null)).toBeNull();
    expect(lampWords(null)).toBe('');
  });

  it('writes the draft the queue expects', () => {
    expect(draftOf({ row: { symbol: 'GOOD' }, amount: 1250, account: 'individual-0001', funding: 'cash', thesis: ' Long-term hold ' })).toEqual({ kind: 'buy', symbol: 'GOOD', account: 'individual-0001', amount_usd: 1250, funding: 'cash', thesis: 'Long-term hold', title: 'Buy $1,250 of GOOD' });
  });
});
