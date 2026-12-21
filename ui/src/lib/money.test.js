import { describe, expect, it } from 'vitest';
import mine from '../fixtures/engine.series.all.json';
import spx from '../fixtures/engine.series.sp500_shadow.json';
import metrics from '../fixtures/engine.metrics.json';
import { against, blockFill, blocks, gapWords, holdings } from './money.js';

const excess = (window) => (metrics.rows || metrics.metrics || metrics).find((r) => r.metric_id === 'bm.excess' && r.scope_id === 'sp500_shadow' && r.window === window).value;

// ---------- against the index ----------
describe('against', () => {
  it('agrees with the desk’s own number for the year', () => {
    expect(against(mine, spx, 'YTD').gap).toBeCloseTo(excess('YTD'), 2);
    expect(against(mine, spx, 'MAX').gap).toBeCloseTo(excess('ITD'), 2);
  });

  it('starts both lines from the same point', () => {
    const v = against(mine, spx, '3M');
    expect(v.them[0]).toBeCloseTo(v.you[0], 6);
    expect(v.x).toHaveLength(v.you.length);
    expect(v.from).toBe(v.x[0]);
  });

  it('draws his line alone while the index is missing', () => {
    const v = against(mine, null, '1M');
    expect(v.gap).toBeNull();
    expect(v.them.every((x) => x == null)).toBe(true);
    expect(against({ rows: [] }, spx, '1M')).toBeNull();
    expect(against(null, null, '1M')).toBeNull();
  });

  it('says it in words', () => {
    expect(gapWords(-672, 'YTD')).toEqual({ state: 'behind', big: 'Behind', text: 'the S&P 500 this year' });
    expect(gapWords(12, '1M').state).toBe('ahead');
    expect(gapWords(0.4, 'MAX')).toMatchObject({ state: 'even', big: 'Even' });
    expect(gapWords(null, 'YTD')).toBeNull();
  });
});

// ---------- the blocks ----------
describe('holdings', () => {
  const rows = holdings([{ symbol: 'BIG', value: 800, day_change: 8, change_pct: 0.01 }, { symbol: 'NIL', value: 0 }, { symbol: 'SML', value: 5, day_change: 0, change_pct: null }], { BIG: 400 }, { BIG: 'Big Fund' }, 195);

  it('carry value, share, and both gains', () => {
    expect(rows.map((r) => r.symbol)).toEqual(['BIG', 'Cash', 'SML']);
    expect(rows[0]).toMatchObject({ name: 'Big Fund', share: 0.8, day: 0.01, all: 1, allUsd: 400 });
    expect(rows[1]).toMatchObject({ cash: true, day: null });
    expect(rows[2].all).toBeNull();
    expect(holdings([], {}, {}, 0)).toEqual([]);
  });

  it('fill the space without overlapping, and stay big enough to tap', () => {
    [[1100, 340], [330, 380]].forEach(([w, h]) => {
      const drawn = blocks(rows, w, h);
      expect(drawn.reduce((s, b) => s + b.wide * b.tall, 0)).toBeCloseTo(w * h, 3);
      drawn.forEach((b) => {
        expect(b.x >= -0.01 && b.y >= -0.01 && b.x + b.wide <= w + 0.01 && b.y + b.tall <= h + 0.01).toBe(true);
        expect(Math.min(b.wide, b.tall)).toBeGreaterThan(24);
      });
      drawn.forEach((a, i) => drawn.slice(i + 1).forEach((b) => expect(a.x + a.wide <= b.x + 0.01 || b.x + b.wide <= a.x + 0.01 || a.y + a.tall <= b.y + 0.01 || b.y + b.tall <= a.y + 0.01).toBe(true)));
    });
    expect(blocks([], 100, 100)).toEqual([]);
  });

  it('take a stronger color the bigger the move', () => {
    expect(blockFill(0, 0.02)).toContain('0%');
    expect(blockFill(0.5, 0.02)).toContain('var(--up) 58%');
    expect(blockFill(-0.01, 0.02)).toContain('var(--dn) 29%');
  });
});
