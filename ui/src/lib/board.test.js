import { describe, expect, it } from 'vitest';
import { board, scale, signedPct, splitNumber } from './board.js';
import sample from '../fixtures/engine.strategy-board.json';
import none from '../fixtures/engine.strategy-board.fresh.json';

describe('strategy board', () => {
  it('is nothing until a board is stored', () => {
    expect(board(null)).toBeNull();
    expect(board(none)).toBeNull();
    expect(board({ ranked: [], verdicts: [] })).toBeNull();
    expect(board({ ...sample, status: 'not_ready' })).toBeNull();
  });

  it('carries the forecast line, the price day and the library count', () => {
    const v = board(sample);
    expect(v.line).toBe('A statistical forecast, not a recommendation.');
    expect(v.through).toBe('Prices through Nov 6');
    expect(v.library).toEqual({ tested: 24, held: 5, text: '24 tested, 5 held up' });
    expect(v.disclosure).toBe(sample.disclosure);
    expect(v.notes).toEqual(['Not licensed advice. You place every order.', 'Ranges: lognormal on each name’s 3-year daily volatility.', 'Not counted: dividends, taxes, company news.', '1 retired paper run left out.']);
    expect(board({ ...sample, is: null }).line).toBe('A statistical forecast, not a recommendation.');
  });

  it('gives each verdict card a name, a verdict and one number', () => {
    const v = board(sample);
    expect(v.cards.map((c) => [c.name, c.verdict, c.big])).toEqual([
      ['S&P 500 fund', 'The bar', '67%'],
      ['Three-name basket', 'Coin flip, plus', '51%'],
      ['Any one stock', 'Below a coin flip', '31 to 46%'],
      ['Sector momentum', 'Paper only', '3 of 9'],
      ['ACME', 'Not working', '22%'],
    ]);
    expect(v.cards[1].more).toEqual(['Names: GOOD, SPLT, QUAL.']);
    expect(v.cards[3].more).toEqual(['Leading now: XLE, XLV, XLK.']);
    expect(v.cards.map((c) => c.tone)).toEqual(['', '', 'watch', '', 'watch']);
    expect(board({ ...sample, verdicts: [{ key: 'x', name: 'X', verdict: 'Fine', tone: 'good', big: '9', line: 'things' }] }).cards[0]).toMatchObject({ big: '9', line: 'things', tone: 'ok' });
  });

  it('splits a number sentence without losing words', () => {
    expect(splitNumber('66% chance of a gain in 12 months')).toEqual({ big: '66%', line: 'chance of a gain in 12 months', more: null });
    expect(splitNumber('33 to 47%')).toEqual({ big: '33 to 47%', line: null, more: null });
    expect(splitNumber('Ahead in 2 of 9 years on real funds (a note)')).toEqual({ big: '2 of 9', line: 'Ahead in 2 of 9 years on real funds', more: 'a note' });
    expect(splitNumber('No number here')).toEqual({ big: null, line: 'No number here', more: null });
    expect(splitNumber(null)).toEqual({ big: null, line: null, more: null });
  });

  it('ranks the names as sent, with odds, ranges on one scale and the gate reading', () => {
    const v = board(sample);
    expect(v.names.map((r) => r.symbol)).toEqual(['SPY', 'B3', 'GOOD', 'STDY', 'SPLT', 'NOVA', 'QUAL', 'DEBT', 'ACME']);
    expect(v.names[0]).toMatchObject({ status: 'The bar', odds: '—', edge: null, gate: null });
    const good = v.names[2];
    expect(good).toMatchObject({ status: 'Passes', tone: 'ok', odds: '46%', gain: '60%', edge: '+0.6 pts a year' });
    expect(good.year.text).toBe('−19% to +41%');
    expect(good.year.mid).toBe('+7%');
    expect(good.five.text).toBe('−5% to +20% a year');
    expect(good.gate).toEqual({ text: '$101.50 against a ceiling of $120.00', chip: { t: 'Under the ceiling', tone: 'ok' } });
    expect(v.names[5].gate.chip).toEqual({ t: 'Over the ceiling', tone: 'watch' });
    expect(v.names[3].gate).toBeNull();
    expect(v.names[7].note).toBe('Keeps the advisor’s numbers: the Desk has 120 days of its prices and needs 253.');
    expect(good.note).toBeNull();
    const acme = v.names[8];
    expect(acme.year.left).toBe(0);
    expect(Math.round(acme.year.left + acme.year.width)).toBe(100);
    expect(good.year.zero).toBeCloseTo(acme.year.zero);
  });

  it('gives each holding one number at rest: its dollars against the same dollars in the S&P 500', () => {
    const v = board(sample);
    expect(v.holdings.map((h) => [h.symbol, h.gap, h.chip.t, h.chip.tone, h.mark])).toEqual([
      ['FTEC', '+4.4 pts', 'Working', 'ok', null],
      ['FXAIX', '0.0 pts', 'The bar', '', null],
      ['STDY', '+1.2 pts', 'Core', '', 'this year only'],
      ['VXUS', '−1.6 pts', 'Core', '', null],
      ['BND', '−6.2 pts', 'Not working', 'watch', null],
      ['ACME', '−58.3 pts', 'Not working', 'watch', null],
    ]);
    expect(v.holdings[5].share).toBe(50);
    expect(v.holdings[4].note).toBe('Keeps the advisor’s numbers: its newest price here is from 2026-10-30.');
    expect(board({ ...sample, model: { status: 'stale', note: 'The Desk last recomputed these on Oct 30.' } }).notes).toContain('The Desk last recomputed these on Oct 30.');
    expect(v.holdings[0].facts).toEqual([
      ['Put in', '$2,100'],
      ['First bought', 'Feb 3, 2025'],
      ['This year against the S&P 500', '+6.4 pts'],
      ['Open gain or loss', '+$412'],
    ]);
    expect(v.holdings[2].facts).toEqual([
      ['This year against the S&P 500', '+1.2 pts'],
      ['On the desk', 'No position seen'],
    ]);
    const older = board({ ...sample, holdings: [{ s: 'X', n: 'X', rel: -3, pl: -10, chip: null }] }).holdings[0];
    expect(older).toMatchObject({ gap: '−3.0 pts', mark: 'this year only', chip: null });
  });

  it('lists the paper strategies by name with points ahead, trading days and the desk’s chip', () => {
    const v = board(sample);
    expect(v.paper.map((p) => [p.name, p.ahead, p.days, p.chip.t])).toEqual([
      ['As held', '+2.4 pts', '25 trading days', 'Too young'],
      ['Tech tilt', '+1.1 pts', '25 trading days', 'Too young'],
      ['Sector leaders', '−0.6 pts', '20 trading days', 'Too young'],
      ['Made-up picks, Aug 3', '+2.5 pts', '66 trading days', 'Too young'],
    ]);
    expect(v.paper.filter((p) => p.picks).map((p) => p.name)).toEqual(['Made-up picks, Aug 3']);
    const rows = [
      { id: 'a', name: 'Lane A', days: 200, trading_days: 138, young: false, chip: 'Ahead', tone: 'good', ahead_pts: 3.1 },
      { id: 'b', days: 200, trading_days: 100, ahead_pts: 1 },
      { id: 'c', days: 10, ahead_pts: null },
    ];
    expect(board({ ...sample, paper: { young_days: 126, rows } }).paper.map((p) => [p.name, p.ahead, p.days, p.chip])).toEqual([
      ['Lane A', '+3.1 pts', '138 trading days', { t: 'Ahead', tone: 'ok' }],
      ['b', '+1.0 pts', '100 trading days', { t: 'Too young', tone: '' }],
      ['c', '—', '10 days', null],
    ]);
  });

  it('formats and scales', () => {
    expect(signedPct(7)).toBe('+7%');
    expect(signedPct(-13)).toBe('−13%');
    expect(signedPct(0)).toBe('0%');
    expect(signedPct(null)).toBe('—');
    expect(scale([])).toBeNull();
    const s = scale([{ lo: -50, mid: 0, hi: 50 }]);
    expect([s.at(-50), s.at(0), s.at(50), s.at(999)]).toEqual([0, 50, 100, 100]);
  });
});
