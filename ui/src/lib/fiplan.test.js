import { describe, expect, it } from 'vitest';
import base from '../fixtures/engine.fi-plan.json';
import early from '../fixtures/engine.fi-plan.early.json';
import none from '../fixtures/engine.fi-plan.fresh.json';
import unheld from '../fixtures/engine.fi-plan.unheld.json';
import { linePath } from './charts.js';
import { fiPlan, planTicks } from './fiplan.js';

describe('the FI view against the flight plan', () => {
  const v = fiPlan(base);

  it('states the line, the balance and the share of the way at rest', () => {
    expect(v).toMatchObject({ state: 'ok', plan: 'Sample flight plan', line: 'Tracking The spending plan, $16.3K vs $16.1K', balance: '$16,308', balanceDay: 'Nov 9', progress: '2.3%', goal: 'to $700K by age 45', which: 'History returns' });
  });

  it('reads the scenarios and the base line from the answer, never by letter', () => {
    expect(v.rows.map((r) => [r.tag, r.name, r.number, r.base])).toEqual([
      ['A', 'Keep going as is', 'Age 52', false],
      ['B', 'The spending plan', 'Age 48.5', true],
      ['C', 'Plan plus a raise', 'Age 46', false],
      ['D', 'Plan plus side income', 'Age 44.5', false],
      ['E', 'Everything at once', 'Age 42', false],
    ]);
    const moved = fiPlan({ ...base, scenarios: base.scenarios.map((s) => ({ ...s, base: s.key === 'D' })), band: { ...base.band, key: 'D' } });
    expect(moved.rows.find((r) => r.base)).toMatchObject({ key: 'D', color: 'var(--s1)' });
    expect(moved.rows.find((r) => r.key === 'B').color).toBe('var(--s5)');
    expect(new Set(moved.rows.map((r) => r.color)).size).toBe(5);
    expect(fiPlan({ ...base, scenarios: [{ ...base.scenarios[0], name: 'Scenario A' }] }).rows[0].tag).toBeNull();
  });

  it('gives each scenario its own words, range and odds for the drill-down', () => {
    expect(v.rows[1]).toMatchObject({ what: 'Cut spending to the plan and invest the difference', range: 'Half of the paths arrive between ages 47 and 50.5.', odds: '1% by age 45, 71% by age 50.', color: 'var(--s1)' });
    expect(v.rows[0]).toMatchObject({ color: 'var(--ink-3)', dash: true });
  });

  it('draws his balance, every median and the base line’s band on one time axis', () => {
    const { x, pos, series, markers } = v.chart;
    expect(series.map((s) => s.name)).toEqual(['Your balance', 'Keep going as is', 'The spending plan', 'Plan plus a raise', 'Plan plus side income', 'Everything at once', 'The spending plan, high 1 in 10', 'The spending plan, low 1 in 10']);
    expect(x[0]).toBe('2026-11-02');
    expect(x).toContain('2026-11-06');
    expect(pos[1] - pos[0]).toBe(4 * 86400000);
    const you = series[0].values;
    expect(you.filter((n) => n != null)).toEqual([16000, 16394, 16308]);
    expect(series[2].values[x.indexOf('2026-11-06')]).toBeNull();
    expect(series[2]).toMatchObject({ connect: true, color: 'var(--s1)', short: 'B' });
    expect(series[6]).toMatchObject({ dash: true, end: false, legend: 'The spending plan, 8 in 10 paths' });
    expect(series[7].legend).toBe(false);
    expect(markers).toEqual([{ i: x.indexOf('2026-11-09'), label: 'Where you are', text: 'You', color: 'var(--ink)' }]);
    expect(planTicks(v.chart.planDays)(x, false).every((t) => v.chart.planDays.has(x[t.i]))).toBe(true);
  });

  it('bridges the days a line has no point, only when asked to', () => {
    const X = (i) => i * 10;
    const Y = (n) => n;
    expect(linePath([1, null, 3], X, Y, true)).toBe('M0.0 1.0L20.0 3.0');
    expect(linePath([1, null, 3], X, Y)).toBe('M0.0 1.0M20.0 3.0');
  });

  it('says why when the lines have not begun, and shows nothing with no plan', () => {
    expect(fiPlan(early)).toMatchObject({ state: 'ok', line: null, note: 'The plan’s lines begin on Jan 8, with the first planned deposit.' });
    expect(fiPlan(early).chart.markers).toEqual([]);
    expect(fiPlan(unheld)).toMatchObject({ state: 'not_ready', chart: null, rows: [], balance: null, note: 'No balances are loaded yet, so there is nothing to set against the plan.' });
    expect(fiPlan(none)).toEqual({ state: 'none' });
    expect(fiPlan(null)).toEqual({ state: 'none' });
  });

  it('keeps the monthly re-run and the caveats for the drill-down, each said once', () => {
    expect(v.rerun).toMatchObject({ line: 'At $880 a month held steady: $700.0K at age 48.8 (history case)', note: 'One week of deposits is a thin read; it firms up after Dec 1.' });
    expect(v.notes).toHaveLength(3);
  });
});
