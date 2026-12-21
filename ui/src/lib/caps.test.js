import { describe, expect, it } from 'vitest';
import base from '../fixtures/engine.caps.json';
import calm from '../fixtures/engine.caps.calm.json';
import none from '../fixtures/engine.caps.fresh.json';
import unheld from '../fixtures/engine.caps.unheld.json';
import { caps, plainDays } from './caps.js';

describe('buckets against their caps', () => {
  const v = caps(base);

  it('gives each bucket a name, a verdict and one number', () => {
    expect(v.buckets.map((b) => [b.name, b.chip.t, b.number, b.against])).toEqual([
      ['Index funds', 'Inside', '83.7%', 'target 80%'],
      ['Company picks', 'Inside', '3.0%', 'cap 15%'],
      ['Breakthrough names', 'Over its cap', '12.4%', 'cap 10%'],
      ['Cash', 'Inside', '0.9%', 'target 0%'],
    ]);
    expect(v.head).toBe('1 over its cap');
    expect(v.allHead).toBe('2 over their caps');
    expect(v.plan).toBe('Sample flight plan');
  });

  it('splits a bar by holding, and draws a bucket with none as one piece', () => {
    expect(v.buckets[0].parts.map((p) => p.symbol)).toEqual(['FXAIX', 'VXUS', 'BND']);
    expect(v.buckets[0].listed).toBe(true);
    expect(v.buckets[3].parts).toEqual([{ symbol: 'Cash', share: 0.9, value: 146.77 }]);
    expect(v.buckets[3].listed).toBe(false);
    expect(v.top).toBeGreaterThan(83.7);
  });

  it('draws whatever alerts the desk sends, named by bucket or holding', () => {
    expect(v.alerts.map((a) => [a.name, a.kind, a.chip.t, a.number])).toEqual([
      ['ACME', 'Its own cap', 'Act', '12.4% against 8%'],
      ['Breakthrough names', 'Bucket cap', 'Watch', '12.4% against 10%'],
      ['BIGB', 'Its own cap', 'Inside', '0.0% against 6%'],
      ['NOVA', 'One-company cap', 'Inside', '3.0% against 6%'],
    ]);
    expect(v.open).toBe(2);
    expect(caps(calm).alerts).toHaveLength(3);
    expect(caps(calm)).toMatchObject({ head: 'All inside', over: 0, open: 0, noBuy: [] });
  });

  it('states the wash guard as one line with the day a buy is safe again', () => {
    expect(v.noBuy).toEqual([{ symbol: 'ACME', text: 'No ACME buys until Dec 4', days: '25 days left', line: 'No ACME buy in any account, the HSA included, until Dec 4: it would wash the $310 loss from Nov 3.' }]);
    expect(plainDays('Safe from 2026-12-04.')).toBe('Safe from Dec 4.');
    expect(plainDays('{"raw": 1}')).toBeNull();
  });

  it('shows nothing with no plan, a line with no holdings, and the guard either way', () => {
    expect(caps(none)).toMatchObject({ empty: true, note: null, head: null });
    expect(caps(null).empty).toBe(true);
    expect(caps(unheld)).toMatchObject({ empty: false, buckets: [], note: 'No holdings are loaded yet, so the buckets have nothing to measure.' });
    expect(caps(unheld).noBuy).toHaveLength(1);
    expect(caps({ ...none, no_buy: base.no_buy })).toMatchObject({ empty: false, note: null });
  });

  it('reads a status it does not know as inside, never as an alarm', () => {
    const odd = caps({ ...base, buckets: [{ ...base.buckets[0], status: 'unknown' }], alerts: [{ id: 'new_rule', status: 'later', line: 'A new rule.', share_pct: 1, cap_pct: null, symbols: [] }] });
    expect(odd.buckets[0].chip.t).toBe('Inside');
    expect(odd.alerts[0]).toMatchObject({ name: 'New rule', chip: { t: 'Inside', tone: '' }, number: '1.0%' });
  });
});
