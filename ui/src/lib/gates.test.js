import { describe, expect, it } from 'vitest';
import base from '../fixtures/engine.gates.json';
import cleared from '../fixtures/engine.gates.cleared.json';
import none from '../fixtures/engine.gates.fresh.json';
import waiting from '../fixtures/engine.gates.unscored.json';
import { gates } from './gates.js';
import { guideFor } from './guide.js';

describe('the seven-gate scorecard', () => {
  const v = gates(base);

  it('ranks the names as sent: a name, a verdict and gates passed', () => {
    expect(v.rows.map((r) => [r.rank, r.name, r.verdict, r.number, r.tone])).toEqual([
      [1, 'Good Company (synthetic)', 'Passes today', '7 of 7', 'ok'],
      [2, 'Split Company (synthetic)', 'Flagged, your call', '6 of 7', 'watch'],
      [3, 'Nova Systems (synthetic)', 'Fails gate 5', '6 of 7', ''],
      [4, 'Debt Company (synthetic)', 'Fails gates 1 and 2', '5 of 7', ''],
      [5, 'New Company (synthetic)', 'No data on gates 1, 3 and 4', '4 of 7', ''],
    ]);
    expect(v).toMatchObject({ state: 'ok', head: '1 of 5', sub: 'pass today · 1 flagged · 1 name short on data', plan: 'Sample flight plan' });
  });

  it('keeps no data and flagged as their own states, never pass or fail', () => {
    const split = v.rows[1].gates[5];
    expect(split).toMatchObject({ n: 6, status: 'flagged', chip: { t: 'Flagged, your call', tone: 'watch' }, short: 'Nothing odd in the filings', line: 'Flagged, your call: an officer or director change filed on Oct 20.' });
    expect(split.flags).toEqual([{ accession: 'SPLT-0001', filed: 'Oct 20, 2026', what: 'an officer or director change', url: 'https://example.test/SPLT/0001', cleared: false }]);
    expect(v.rows[4].gates[0]).toMatchObject({ status: 'no_data', chip: { t: 'No data', tone: '' } });
    expect(gates({ ...base, rows: [{ ...base.rows[1], passes_today: true }] }).rows[0]).toMatchObject({ passes: false, tone: 'watch' });
    expect(gates({ ...base, rows: [{ ...base.rows[0], gates: [{ n: 1, status: 'maybe', line: 'x' }] }] }).rows[0].gates[0].status).toBe('no_data');
  });

  it('reads a cleared flag as cleared, with the way back', () => {
    const row = gates(cleared).rows[1];
    expect(row).toMatchObject({ verdict: 'Passes today', tone: 'ok', passes: true });
    expect(row.gates[5].flags[0].cleared).toBe(true);
  });

  it('carries the plan’s own disclosure and gate words, and writes none itself', () => {
    expect(v.disclosure).toBe(base.disclosure);
    expect(v.defs).toHaveLength(7);
    expect(v.defs[0]).toEqual({ n: 1, short: 'Earns well on its capital', rule: 'Return on capital of 15% on average over 5 years, and never under 10%.' });
    expect(gates({ ...base, disclosure: null }).disclosure).toBeNull();
    expect(v.rows[2].source).toBe('On your watchlist · held');
    expect(v.rows[0].figures).toBe('Figures from the year ending Dec 31, 2025, filed Feb 14, 2026.');
  });

  it('draws an empty state until a night of research has run, and with no plan', () => {
    expect(gates(waiting)).toMatchObject({ state: 'empty', note: 'The scorecard fills in after one night of research on the plan’s companies.', rows: [] });
    expect(gates(none)).toMatchObject({ state: 'empty', disclosure: null });
    expect(gates(null).state).toBe('none');
  });

  it('has its own page guide', () => {
    expect(guideFor('/strategies/gates').what).toBe('The companies on your plan’s list, scored against its seven gates.');
    expect(guideFor('/strategies/sector-momentum').what).toBe('One strategy: its rule, its test and its paper record.');
  });
});
