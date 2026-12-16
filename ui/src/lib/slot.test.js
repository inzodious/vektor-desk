import { describe, expect, it } from 'vitest';
import empty from '../fixtures/engine.slot.json';
import early from '../fixtures/engine.slot.bought.json';
import none from '../fixtures/engine.slot.fresh.json';
import stop from '../fixtures/engine.slot.stop.json';
import { slot } from './slot.js';

describe('the company slot against the S&P 500', () => {
  it('reads no purchase yet as its own calm state, with no number', () => {
    expect(slot(empty)).toMatchObject({ state: 'empty', verdict: 'No purchase yet', tone: '', number: null, line: 'The company slot has no purchase yet. The S&P 500 comparison starts with the first one.', symbols: [] });
  });

  it('states the verdict and the points against the index, negative when behind', () => {
    expect(slot(early)).toMatchObject({ state: 'early', verdict: 'Ahead of the S&P 500', tone: '', number: '+1.3 pts', line: 'The slot is 1.3 points ahead of the S&P 500 after 6 months. The plan’s rule is read from May 4.', bench: 'SPY' });
    expect(slot(stop)).toMatchObject({ state: 'stop', verdict: 'Stop new money', tone: 'watch', number: '−12.4 pts' });
  });

  it('keeps each company and anything left out for the drill-down', () => {
    const v = slot(early);
    expect(v.symbols).toEqual([
      { symbol: 'GOOD', first: 'May 4, 2026', cost: '$1,000', own: '+12.0%', bench: '+7.5%', gap: '+4.5 pts', held: true },
      { symbol: 'NOVA', first: 'Aug 3, 2026', cost: '$490', own: '−2.0%', bench: '+3.1%', gap: '−5.1 pts', held: true },
    ]);
    expect(v.notes).toHaveLength(1);
  });

  it('shows nothing with no plan', () => {
    expect(slot(none)).toEqual({ state: 'none' });
    expect(slot(null)).toEqual({ state: 'none' });
  });
});
