import { describe, expect, it } from 'vitest';
import sent from '../fixtures/engine.economy.json';
import waiting from '../fixtures/engine.economy.fresh.json';
import { economy, gaugeValue } from './economy.js';

describe('the economy in one line', () => {
  it('reads the badge, the odds and the gauges as sent', () => {
    const e = economy(sent);
    expect(e).toMatchObject({ badge: 'Steady', tone: 'ok', odds: 12, asOf: 'Nov 6', note: 'Past its line: Inflation, 1 year.' });
    expect(e.rows.map((r) => r.value)).toEqual(['12%', '3.50%', '4.10%', '0.55 pts', '3.40%', '4.20%', '84,000']);
    expect(e.rows.filter((r) => r.loud).map((r) => r.key)).toEqual(['inflation']);
    expect(e.next[0]).toMatchObject({ name: 'Inflation report', day: 'Nov 13' });
    expect(economy({ ...sent, tone: 'watch', badge: 'Stress', note: sent.line })).toMatchObject({ badge: 'Stress', tone: 'watch', note: null });
  });

  it('stays away until the numbers are in', () => {
    expect(economy(null)).toBeNull();
    expect(economy(waiting)).toBeNull();
    expect(economy({ status: 'ok', badge: null })).toBeNull();
    expect(gaugeValue(null, 'pct')).toBeNull();
    expect(gaugeValue(-0.4, 'pts')).toBe('−0.40 pts');
    expect(gaugeValue(-12000, 'count')).toBe('−12,000');
  });
});
