// ---------- one synthetic list of picks, bought once and held on paper ----------
const BENCH = 3;
const START = '2026-08-04';
const END = '2029-08-04';
const DAYS = 94;
const PRICED_DAYS = 66;
const LAST = '2026-11-06';
const NAME = 'Made-up picks, Aug 3';
const ID = 'made-up-picks-2026-08';

const pick = (symbol, name, ret, state = 'held') => ({ symbol, name: `${name} (synthetic)`, state, return_pct: ret, ahead_pts: ret == null ? null : Number((ret - BENCH).toFixed(4)) });
const rows = [
  pick('GOOD', 'Good Company', 24.6),
  pick('NOVA', 'Nova Systems', 17.2),
  pick('STDY', 'Steady Holdings', 11.9),
  pick('SPLT', 'Split Company', 9.1),
  pick('QUAL', 'Quality Works', 6.3),
  pick('DEBT', 'Debt Company', 2.4),
  pick('KITE', 'Kite Supply', -1.9),
  pick('LUMA', 'Luma Instruments', -6.4),
  pick('PINE', 'Pine Freight', -13.8, 'stopped trading'),
  pick('WAIT', 'Waiting Company', null, 'waiting for prices'),
];
const priced = rows.filter((r) => r.return_pct != null);
const ret = Number((priced.reduce((a, r) => a + r.return_pct, 0) / priced.length).toFixed(4));
const ahead = Number((ret - BENCH).toFixed(4));
const typical = priced.map((r) => r.return_pct).sort((a, b) => a - b)[Math.floor(priced.length / 2)];

export const picksRow = {
  id: ID,
  kind: 'list',
  name: NAME,
  benchmark: 'IVV',
  status: 'paper',
  started: START,
  days_live: DAYS,
  checkpoint_day: 1096,
  checkpoint_on: END,
  days_to_checkpoint: 1096 - DAYS,
  return_pct: ret,
  bench_return_pct: BENCH,
  excess_pts: ahead,
  max_drawdown_pct: -5.2,
  trades: 0,
  open_positions: 8,
};
export const picksGate = { score: 0.58, luck: 0.28, tracking_error_pct: 8.4, band_pts: 5.5, obs: PRICED_DAYS, bars: false, next_checkpoint: { day: 1096, on: END } };
export const picksRun = { id: ID, name: NAME, kind: 'list', benchmark: 'IVV', started: START, as_of: LAST, ahead_pts: Number(ahead.toFixed(1)), days: DAYS, trading_days: PRICED_DAYS, young: true, chip: 'Too young', tone: 'plain' };

export function picksFixtures() {
  const list = {
    id: ID,
    name: NAME,
    family: 'growth-companies',
    rule: 'Companies with fast sales growth, a profit and little debt, bought once in equal parts and held for three years.',
    picked: '2026-08-03',
    hold_months: 36,
    left_out: 'One company was left out because it is being bought.',
    tested: { from: 2011, to: 2025, ahead_pts: 1.6, t: 1.3 },
    saved_at: '2026-08-03T23:00:00+00:00',
    starts: START,
    ends: END,
    as_of: LAST,
    return_pct: ret,
    excess_pts: ahead,
    benchmark: 'IVV',
    benchmark_return_pct: BENCH,
    names_ahead: priced.filter((r) => r.ahead_pts > 0).length,
    typical_pct: typical,
    to_prove_pts: 18.7,
    rows,
  };
  return { 'engine.paper-lists': { lists: [list], note: null }, 'engine.paper-lists.fresh': { lists: [], note: 'No list of picks has been saved yet.' } };
}
