import { describe, expect, it } from 'vitest';
import base from '../fixtures/engine.gates.json';
import cleared from '../fixtures/engine.gates.cleared.json';
import none from '../fixtures/engine.gates.fresh.json';
import now from '../fixtures/engine.gates.now.json';
import waiting from '../fixtures/engine.gates.unscored.json';
import { gates } from './gates.js';
import { guideFor } from './guide.js';

describe('the seven-gate scorecard', () => {
  const v = gates(base);

  it('ranks the names as sent: a name, a verdict and gates passed', () => {
    expect(v.rows.map((r) => [r.rank, r.name, r.verdict, r.count, r.tone])).toEqual([
      [1, 'Good Company (synthetic)', 'Passes today', '7 of 7 gates', 'ok'],
      [2, 'Split Company (synthetic)', 'Flagged, your call', '6 of 7 gates', 'watch'],
      [3, 'Nova Systems (synthetic)', 'Fails gate 5', '6 of 7 gates', ''],
      [4, 'Debt Company (synthetic)', 'Fails gates 1 and 2', '5 of 7 gates', ''],
      [5, 'New Company (synthetic)', 'No data on gates 1, 3 and 4', '4 of 4 scored', ''],
    ]);
    expect(v).toMatchObject({ state: 'ok', head: '1 of 4', sub: 'fully scored pass today · 1 flagged · 1 short on data', plan: 'Sample flight plan', scoredNote: null });
  });

  it('shows the headline as sent, and counts for itself only when none is sent', () => {
    const fresh = gates(now);
    expect([fresh.head, fresh.sub].join(' ')).toBe(now.headline);
    expect(fresh).toMatchObject({ head: 'None', sub: 'fully scored yet · 1 flagged · 5 short on data' });
    expect(gates({ ...base, headline: undefined })).toMatchObject({ head: '1 of 5', sub: 'pass today · 1 flagged · 1 name short on data' });
    expect(gates({ ...base, headline: '{"raw": 1}' }).head).toBe('1 of 5');
  });

  it('counts passed of the gates scored and says what the plan says only while a gate has no data', () => {
    expect(gates(now).rows.map((r) => [r.symbol, r.count, r.planSays])).toEqual([
      ['GOOD', '6 of 6 scored', 'Plan says passes'],
      ['SPLT', '5 of 6 scored', 'Plan says watch'],
      ['NOVA', '6 of 6 scored', 'Plan says fair value'],
      ['DEBT', '4 of 6 scored', 'Plan says watch'],
      ['NEWC', '3 of 3 scored', 'Plan says watch'],
    ]);
    expect(v.rows.map((r) => r.planSays)).toEqual([null, null, null, null, 'Plan says watch']);
    expect(gates({ ...base, rows: [{ ...base.rows[4], scored: undefined, plan_says: undefined }] }).rows[0]).toMatchObject({ count: '4 of 7 gates', planSays: null });
    expect(gates(now).scoredNote).toBe('Scored just now from the figures the Desk already holds. A gate with no figure yet fills in after the next research run.');
    expect(gates(waiting).scoredNote).toBeNull();
  });

  it('puts the plan’s word in the opened row, and first where the two disagree', () => {
    expect(v.rows.map((r) => [r.symbol, r.planWord, r.differs])).toEqual([
      ['GOOD', 'Plan says passes', false],
      ['SPLT', 'Plan says watch', false],
      ['NOVA', 'Plan says watch', false],
      ['DEBT', 'Plan says watch', false],
      ['NEWC', 'Plan says watch', false],
    ]);
    const one = (row) => gates({ ...base, rows: [row] }).rows[0];
    expect(one({ ...base.rows[3], plan_status: 'passes' }).differs).toBe(true);
    expect(one({ ...base.rows[4], plan_status: 'passes' }).differs).toBe(false);
    expect(one({ ...base.rows[0], plan_status: undefined })).toMatchObject({ planWord: null, differs: false });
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
    expect(gates({ ...base, rows: [{ ...base.rows[0], source: 'list' }] }).rows[0].source).toBe('On the growth picks list');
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
