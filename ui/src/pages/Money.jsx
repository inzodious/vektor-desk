import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { About } from '../components/About.jsx';
import { Combo } from '../components/Combo.jsx';
import { Icon } from '../components/Icon.jsx';
import { LineChart } from '../components/LineChart.jsx';
import { Tip } from '../components/Tip.jsx';
import { Caps } from '../lab/Caps.jsx';
import { splitValue, useLive } from '../live/context.js';
import { useApi } from '../lib/api.js';
import { useAsOf } from '../lib/asof.js';
import { PERIODS, dayLabel, dayWords } from '../lib/charts.js';
import { monthlyWords } from '../lib/whatif.js';
import { pct, usd } from '../lib/format.js';
import { against, blockFill, blocks, gapWords, holdings } from '../lib/money.js';
import { FIRST_RUN } from '../lib/start.js';
import { useWidth } from '../lib/useWidth.js';
import { EmptyState } from '../start/EmptyState.jsx';

const PAINT = [
  { v: 'day', t: 'Today' },
  { v: 'all', t: 'Since you bought' },
];
const FULL = { day: 0.02, all: 0.35 };

// ---------- against the index ----------
function Race() {
  const [period, setPeriod] = useState('YTD');
  const mine = useApi('/api/engine/series?id=value&scope=portfolio&scope_id=all');
  const index = useApi('/api/engine/series?id=value&scope=shadow&scope_id=sp500_shadow');
  const v = useMemo(() => against(mine.data, index.data, period), [mine.data, index.data, period]);
  const g = gapWords(v?.gap ?? null, period);
  return (
    <section className="card mo-race" data-testid="money-race">
      <div className="card-head">
        <span className="tag">You and the S&amp;P 500</span>
        <Combo label="Show" options={PERIODS} value={period} onChange={setPeriod} />
      </div>
      {v ? (
        <>
          {g ? (
            <p className="mo-gap" data-testid="money-gap" data-state={g.state}>
              <b className={g.state === 'ahead' ? 'up' : g.state === 'behind' ? 'dn' : ''}>{g.state === 'even' ? 'Even' : `${usd(Math.abs(v.gap))} ${g.big.toLowerCase()}`}</b> {g.text}
            </p>
          ) : null}
          <LineChart
            label="Your value against the same money in the S&P 500"
            height={230}
            x={v.x}
            series={[
              { name: 'You', color: 'var(--s1)', values: v.you, width: 3 },
              { name: 'Same money in the S&P 500', short: 'S&P 500', legend: 'Same money in the S&P 500', color: 'var(--s5)', values: v.them, dash: true },
            ]}
            fmtY={monthlyWords}
            fmtTip={(n) => usd(n)}
            endLabels
          />
          <About testid="money-about">
            <p>Both lines start from what you had on {dayLabel(v.from, true)} and get the same deposits on the same days, so the gap is what your picks added or cost.</p>
          </About>
        </>
      ) : (
        <p className="empty-hint">{mine.loading ? 'Drawing your history…' : 'Your history fills in after the first nightly run.'}</p>
      )}
    </section>
  );
}

// ---------- every holding as a block ----------
function Blocks({ rows }) {
  const [paint, setPaint] = useState('day');
  const [list, setList] = useState(false);
  const [tip, setTip] = useState(null);
  const [ref, width] = useWidth();
  const height = width < 520 ? 380 : 340;
  const drawn = useMemo(() => blocks(rows, width, height), [rows, width, height]);
  return (
    <section className="card mo-own" data-testid="money-blocks">
      <div className="card-head">
        <span className="tag sky">What you own</span>
        <span className="acts">
          <Combo label="Color by" options={PAINT} value={paint} onChange={setPaint} />
          <button className="link" type="button" aria-pressed={list} onClick={() => setList((v) => !v)}>
            {list ? 'Block view' : 'Table view'}
          </button>
        </span>
      </div>
      <div ref={ref}>
        {list ? (
          <div className="tscroll">
            <table className="t">
              <thead>
                <tr>
                  <th scope="col">Holding</th>
                  <th scope="col" className="r">
                    Value
                  </th>
                  <th scope="col" className="r">
                    Share
                  </th>
                  <th scope="col" className="r">
                    Today
                  </th>
                  <th scope="col" className="r">
                    Since you bought
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.symbol} className="still">
                    <td>
                      {r.cash ? (
                        'Cash'
                      ) : (
                        <button type="button" className="link" data-sym={r.symbol}>
                          {r.symbol}
                        </button>
                      )}
                    </td>
                    <td className="r">{usd(r.value)}</td>
                    <td className="r">{pct(r.share, 1)}</td>
                    <td className="r">{r.day == null ? '—' : pct(r.day, 1, true)}</td>
                    <td className="r">{r.all == null ? '—' : pct(r.all, 0, true)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="mo-map" style={{ height }}>
            {drawn.map((r) => {
              const v = r[paint];
                const size = Math.min(r.wide / 4.4, r.tall / 3.2, 34);
              const Tag = r.cash ? 'div' : 'button';
              return (
                <Tag
                  key={r.symbol}
                  type={r.cash ? undefined : 'button'}
                  className={`mo-block${r.wide < 62 || r.tall < 46 ? ' tiny' : ''}${r.wide < 40 ? ' slim' : ''}`}
                  data-sym={r.cash ? undefined : r.symbol}
                  data-block={r.symbol}
                  style={{ left: r.x, top: r.y, width: Math.max(0, r.wide - 3), height: Math.max(0, r.tall - 3), background: r.cash || v == null ? 'var(--card-2)' : blockFill(v, FULL[paint]), '--fs': `${Math.max(11, size).toFixed(1)}px` }}
                  aria-label={`${r.name}, ${usd(r.value)}, ${pct(r.share, 1)} of what you own${v == null ? '' : `, ${pct(v, 1, true)} ${paint === 'day' ? 'today' : 'since you bought'}`}`}
                  onPointerMove={(e) => (e.pointerType === 'mouse' ? setTip({ r, at: { x: e.clientX, y: e.clientY } }) : null)}
                  onPointerLeave={() => setTip(null)}
                >
                  <b>{r.symbol}</b>
                  <span>{usd(r.value)}</span>
                  {v == null ? null : <em>{pct(v, paint === 'day' ? 1 : 0, true)}</em>}
                </Tag>
              );
            })}
          </div>
        )}
      </div>
      <p className="empty-hint mo-hint">Bigger block, more money. Tap one to look closer.</p>
      {tip && !list ? (
        <Tip
          at={tip.at}
          head={tip.r.name}
          rows={[
            { label: 'Value', value: usd(tip.r.value) },
            { label: 'Share', value: pct(tip.r.share, 1) },
            ...(tip.r.dayUsd == null ? [] : [{ label: 'Today', value: usd(tip.r.dayUsd, { sign: true }) }]),
            ...(tip.r.allUsd == null ? [] : [{ label: 'Since you bought', value: usd(tip.r.allUsd, { sign: true }) }]),
          ]}
          hint={tip.r.cash ? undefined : 'Tap for its chart and its plan'}
        />
      ) : null}
    </section>
  );
}

// ---------- page ----------
export default function Money() {
  const ctx = useLive();
  const clock = useAsOf();
  const rows = useMemo(() => holdings(ctx.symbols, ctx.cost, ctx.names, ctx.cash), [ctx.symbols, ctx.cost, ctx.names, ctx.cash]);
  const live = ctx.live;
  const value = clock?.headline?.value ?? live?.value ?? null;
  const accounts = useMemo(() => {
    const by = new Map();
    (live?.rows || []).forEach((r) => by.set(r.account, (by.get(r.account) || 0) + (r.value || 0)));
    return [...by].map(([account, v]) => ({ account, value: v }));
  }, [live]);
  const split = splitValue(accounts, value);
  const day = clock?.shown || live?.day || null;
  return (
    <div className="fr">
      <header className="fr-head">
        <h1>Money</h1>
        {value != null && rows.length ? (
          <p>
            <b className="fr-big" data-testid="money-value">
              {usd(value)}
            </b>
            <small>{[day ? dayWords(day) : null, split?.text].filter(Boolean).join(' · ')}</small>
          </p>
        ) : null}
      </header>
      {rows.length ? (
        <div className="mo">
          <Blocks rows={rows} />
          <Race />
          <Caps short />
          <nav className="mo-more" aria-label="More about your money">
            <Link className="btn ghost" to="/what-if">
              <Icon name="whatif" />
              Where this could go
            </Link>
            <Link className="btn ghost" to="/results/day">
              <Icon name="results" />
              How each month went
            </Link>
          </nav>
        </div>
      ) : ctx.loading ? (
        <div className="card wi-wait" aria-hidden="true" />
      ) : ctx.error && !live ? (
        <section className="card fr-empty" role="alert">
          <Icon name="money" />
          <h2>The desk did not answer</h2>
          <p>Your holdings come back as soon as it does.</p>
          <button className="btn sm ghost" type="button" onClick={ctx.reload}>
            <Icon name="swap" />
            Try again
          </button>
        </section>
      ) : (
        <section className="card">
          <EmptyState k="bridge.value" icon="money" title="No holdings to show yet" why="They arrive with the first account pull and the numbers that follow it." action={FIRST_RUN} />
        </section>
      )}
    </div>
  );
}
