import { picksGate, picksRow } from './picks.mjs';

const row = (r) => ({ version: 1, kind: 'strategy', benchmark: 'IWM', as_of: '2026-11-06', open_positions: 0, account: null, reward_risk: null, backtest: null, young: r.days_live < 60, ...r });
const rr = (sharpe, sortino, days, source = 'sub_ledger') => ({ source, days, ann_return_pct: null, sharpe, sortino, max_drawdown_pct: null, calmar: null, hit_rate: null });
const acct = (value, cash, ret) => ({ as_of: '2026-11-06', sleeve: 1000, cash, value, return_pct: ret });
const verdict = (v) => ({ checkpoint: 182, retire_pts: -v.band_pts, events: null, ...v });
const gate = (g) => ({ luck_bar: 0.1, family_size: 1, luck_alone: g.luck, retire_pts: g.band_pts == null ? null : -g.band_pts, events: null, min_events: null, bars: null, checkpoints: g.verdict ? 1 : 0, verdict: null, ...g });
const check = (day, on, days) => ({ checkpoint_day: day, checkpoint_on: on, days_to_checkpoint: day == null ? null : day - days });
const live = (r) => ({ ...r, score: r.gate?.score ?? null, luck: r.gate?.luck ?? null, tracking_error_pct: r.gate?.tracking_error_pct ?? null, band_pts: r.gate?.band_pts ?? null });

// ---------- synthetic paper leaderboard until the engine serves real rows ----------
export function leaderboardFixtures() {
  const base = { as_of: '2026-11-06', benchmark: 'IWM', gate_days: 182, step_days: 91, young_days: 60, luck_bar: 0.1, note: null };
  const rows = [
    row({ id: 'insider-cluster-3', name: 'Insider clusters: three buyers in ten days', status: 'paper', started: '2026-08-02', days_live: 96, ...check(182, '2027-01-31', 96), return_pct: 9.6, bench_return_pct: 3.4, excess_pts: 6.2, max_drawdown_pct: -6.9, trades: 22, open_positions: 6, account: acct(1088.2, 310.4, 8.8), reward_risk: rr(1.41, 2.02, 66), gate: gate({ score: 1.05, luck: 0.27, luck_alone: 0.147, family_size: 2, tracking_error_pct: 11.6, band_pts: 9.6, obs: 66, events: 14, min_events: 30, bars: true, next_checkpoint: { day: 182, on: '2027-01-31' } }) }),
    row({ id: 'drift-surprise', name: 'Post-earnings drift: top surprises, hold a month', status: 'paper', started: '2026-06-09', days_live: 150, ...check(182, '2026-12-08', 150), return_pct: 6.3, bench_return_pct: 4.2, excess_pts: 2.1, max_drawdown_pct: -8.8, trades: 41, open_positions: 8, account: acct(1055.9, 96.1, 5.6), reward_risk: rr(0.74, 1.01, 104), gate: gate({ score: 0.23, luck: 0.65, luck_alone: 0.409, family_size: 2, tracking_error_pct: 14.2, band_pts: 14.9, obs: 104, events: 27, min_events: 30, bars: true, next_checkpoint: { day: 182, on: '2026-12-08' } }) }),
    row({ id: 'filings-lane', kind: 'lane', name: 'Filings lane: buy small caps Claude scores +1 or better', status: 'paper', started: '2026-10-05', days_live: 32, ...check(182, '2027-04-05', 32), return_pct: 4.1, bench_return_pct: 1.2, excess_pts: 2.9, max_drawdown_pct: -3.4, trades: 3, open_positions: 1, account: acct(1012.0, 905.5, 1.2), gate: gate({ score: 0.81, luck: 0.37, luck_alone: 0.209, family_size: 2, tracking_error_pct: 12.1, band_pts: 5.9, obs: 24, events: 2, min_events: 30, next_checkpoint: { day: 182, on: '2027-04-05' } }) }),
    row({ id: 'filings-lane-strong', kind: 'lane', name: 'Filings lane: +2 scores only, hold 10 sessions', status: 'paper', started: '2026-10-20', days_live: 17, ...check(182, '2027-04-20', 17), return_pct: 1.6, bench_return_pct: 0.4, excess_pts: 1.2, max_drawdown_pct: -1.1, trades: 1, open_positions: 1, account: acct(1004.8, 899.0, 0.5), gate: gate({ score: 0.52, luck: 0.51, luck_alone: 0.302, family_size: 2, tracking_error_pct: 10.4, band_pts: 3.8, obs: 13, events: 1, min_events: 30, next_checkpoint: { day: 182, on: '2027-04-20' } }) }),
    row({ id: 'low-vol-sectors', name: 'Calm sectors', benchmark: 'Plan mix', status: 'eligible', started: '2026-04-20', days_live: 200, ...check(273, '2027-01-18', 200), return_pct: 6.8, bench_return_pct: 3.1, excess_pts: 3.7, max_drawdown_pct: -4.2, trades: 38, open_positions: 3, account: acct(1061.4, 212.3, 6.1), reward_risk: rr(1.12, 1.58, 200), backtest: { source: 'lab_holdout', start: '2023-01-01', end: '2025-12-31', ann_return_pct: 9.4, sharpe: 0.98, sortino: 1.37, max_drawdown_pct: -8.1, calmar: 1.1, hit_rate: null }, gate: gate({ score: 1.52, luck: 0.064, tracking_error_pct: 3.3, band_pts: 3.1, obs: 139, events: 31, min_events: 30, bars: true, next_checkpoint: { day: 273, on: '2027-01-18' }, verdict: verdict({ as_of: '2026-10-19', verdict: 'eligible', reason: 'ahead', excess_pts: 3.9, band_pts: 3.0, luck: 0.048, events: 30 }) }) }),
    row({ id: 'sector-momentum', name: 'Sector momentum', benchmark: 'Plan mix', status: 'paper', started: '2026-06-30', days_live: 129, ...check(182, '2026-12-29', 129), return_pct: 0.9, bench_return_pct: 5.2, excess_pts: -4.3, max_drawdown_pct: -5.0, trades: 23, open_positions: 4, reward_risk: rr(0.3, 0.45, 94, 'forward_record'), gate: gate({ score: -1.02, luck: 0.846, tracking_error_pct: 6.9, band_pts: 5.4, obs: 93, events: 13, min_events: 30, bars: true, next_checkpoint: { day: 182, on: '2026-12-29' } }) }),
    row({ id: 'dip-buyer', name: 'Buy the deepest dip', benchmark: 'Plan mix', status: 'retired', started: '2026-05-01', days_live: 189, ...check(null, null, 189), return_pct: -7.9, bench_return_pct: 2.0, excess_pts: -9.9, max_drawdown_pct: -14.2, trades: 31, gate: gate({ score: -1.71, luck: 0.956, tracking_error_pct: 11.4, band_pts: 7.4, obs: 134, events: 16, min_events: 30, bars: true, next_checkpoint: null, verdict: verdict({ as_of: '2026-10-30', verdict: 'retired', reason: 'behind', excess_pts: -9.6, band_pts: 7.3, luck: 0.954, events: 16 }) }) }),
    row({ ...picksRow, reward_risk: rr(0.61, 0.83, 66), gate: gate({ ...picksGate, luck_alone: 0.28 }) }),
    row({ id: 'tech-tilt', kind: 'mix', name: 'Aggressive tech tilt', benchmark: 'IVV', status: 'paper', started: '2026-11-03', days_live: 4, ...check(182, '2027-05-04', 4), return_pct: 0.6, bench_return_pct: 0.2, excess_pts: 0.4, max_drawdown_pct: -0.8, trades: 4, open_positions: 4, account: acct(1006.1, 3.2, 0.6), backtest: { source: 'bands', start: '2016-11', end: '2026-10', ann_return_pct: 10.5, sharpe: 0.62, sortino: 0.87, max_drawdown_pct: -32.3, calmar: 0.5, hit_rate: 0.6 }, gate: gate({ score: null, luck: null, tracking_error_pct: null, band_pts: null, obs: 2, next_checkpoint: { day: 182, on: '2027-05-04' } }) }),
  ].map(live);
  const groups = [
    { benchmark: 'IWM', rows: 4, racing: 4 },
    { benchmark: 'Plan mix', rows: 3, racing: 2 },
    { benchmark: 'IVV', rows: 2, racing: 2 },
  ];
  const early = live(row({ id: 'filings-lane', kind: 'lane', name: 'Filings lane: buy small caps Claude scores +1 or better', status: 'paper', started: '2026-11-05', days_live: 2, ...check(182, '2027-05-06', 2), return_pct: null, bench_return_pct: null, excess_pts: null, max_drawdown_pct: null, trades: 1, open_positions: 1, gate: gate({ score: null, luck: null, tracking_error_pct: null, band_pts: null, obs: 0, events: 1, min_events: 30, next_checkpoint: { day: 182, on: '2027-05-06' } }) }));
  const empty = { ...base, as_of: null, groups: [], rows: [], note: 'No strategies are paper trading yet. The filings lane starts the morning after the first filing is scored.' };
  return {
    'engine.lab.leaderboard': { ...base, groups, rows },
    'engine.lab.leaderboard.early': { ...base, groups: [{ benchmark: 'IWM', rows: 1, racing: 1 }], rows: [early] },
    'engine.lab.leaderboard.empty': empty,
    'engine.lab.leaderboard.fresh': empty,
  };
}
