import { describe, expect, it } from 'vitest';
import { accountGroup, accountLabel, groupLive, priceStatus, sessionWord, splitValue } from './context.js';
import live from '../fixtures/live.json';
import closed from '../fixtures/live.closed.json';
import stale from '../fixtures/live.stale.json';
import { clockState } from '../lib/clock.js';

describe('live grouping', () => {
  it('merges accounts per symbol and pulls cash out', () => {
    const { symbols, cash } = groupLive(live.rows);
    const ftec = symbols.find((s) => s.symbol === 'FTEC');
    expect(ftec.accounts).toHaveLength(2);
    expect(ftec.value).toBeCloseTo(live.rows.filter((r) => r.symbol === 'FTEC').reduce((a, r) => a + r.value, 0));
    expect(symbols.some((s) => s.symbol === 'SPAXX')).toBe(false);
    expect(cash).toBeCloseTo(live.rows.filter((r) => r.source === 'cash').reduce((a, r) => a + r.value, 0));
    expect(cash).toBeGreaterThan(0);
    expect(symbols[0].value).toBeGreaterThanOrEqual(symbols[1].value);
  });

  it('names accounts plainly', () => {
    expect(accountLabel('individual-0001')).toBe('Individual');
    expect(accountLabel('hsa-0002')).toBe('HSA');
    expect(accountLabel('401k-9')).toBe('401(k)');
    expect(accountLabel('crypto')).toBe('Crypto');
  });

  it('sorts accounts into brokerage and retirement by the kind in their id', () => {
    expect(accountGroup('individual-0001')).toBe('brokerage');
    expect(accountGroup('joint-7')).toBe('brokerage');
    expect(accountGroup('hsa-0002')).toBe('retirement');
    expect(accountGroup('401k-9')).toBe('retirement');
    expect(accountGroup('roth-3')).toBe('retirement');
    expect(accountGroup(null)).toBe('brokerage');
  });

  it('splits the headline into two parts that add up to it', () => {
    const accounts = [
      { account: 'individual-0001', value: 13626.43 },
      { account: 'hsa-0002', value: 2681.41 },
      { account: '401k-9', value: 500.4 },
    ];
    expect(splitValue(accounts)).toEqual({ brokerage: 13626, retirement: 3182, text: 'Brokerage $13,626 · Retirement $3,182' });
    const s = splitValue(accounts, 16810);
    expect(s.brokerage + s.retirement).toBe(16810);
    expect(splitValue(accounts.slice(0, 1))).toBeNull();
    expect(splitValue(accounts.slice(1))).toBeNull();
    expect(splitValue(accounts, 20000)).toBeNull();
    expect(splitValue([])).toBeNull();
  });

  it('labels price freshness', () => {
    const row = (src) => ({ source: src });
    expect(priceStatus(live, row('finnhub')).text).toBe('Live');
    expect(priceStatus(stale, row('finnhub')).text).toBe('Quotes delayed');
    expect(priceStatus(closed, row('holdings')).text).toBe('Close Nov 6');
  });
});

describe('session cell without ticks', () => {
  it('says no ticks only while the market can still trade', () => {
    expect(sessionWord('finnhub', 'open')).toBe('No ticks yet');
    expect(sessionWord('finnhub', 'pre')).toBe('No ticks yet');
    expect(sessionWord('holdings', 'open')).toBe('Prices at 4 PM');
  });
  it('names the closing figure after the bell', () => {
    for (const state of ['after', 'closed', undefined]) {
      expect(sessionWord('finnhub', state)).toBe('Closing quote');
      expect(sessionWord('close', state)).toBe('Closing quote');
    }
    expect(sessionWord('holdings', 'after')).toBe('Prior close');
    expect(sessionWord('holdings', 'closed')).toBe('Last close');
  });
});

describe('clock with the live feed', () => {
  const monday = new Date('2026-11-09T16:42:00Z');
  it('shows live when quotes are fresh', () => {
    expect(clockState(monday, live)).toMatchObject({ state: 'open', feed: 'live' });
  });
  it('shows delayed when quotes are stale', () => {
    expect(clockState(monday, stale)).toMatchObject({ state: 'open', feed: 'delayed', label: 'Quotes delayed' });
  });
  it('falls back to the local clock when the server day differs', () => {
    expect(clockState(new Date('2026-11-07T16:00:00Z'), live)).toMatchObject({ state: 'closed', feed: 'off' });
  });
});
