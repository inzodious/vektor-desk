import { About } from '../components/About.jsx';
import { LineChart } from '../components/LineChart.jsx';
import { useApi } from '../lib/api.js';
import { monthYear, shortUsd } from '../lib/fi.js';
import { fiPlan, planTicks } from '../lib/fiplan.js';
import { usd } from '../lib/format.js';

// ---------- flight plan paths ----------
export function FiPlan() {
  const api = useApi('/api/engine/fi-plan', { every: 900000 });
  const v = fiPlan(api.data);
  if (v.state === 'none') return null;
  return (
    <div className="card c12 fpl" data-testid="fi-plan" data-state={v.state}>
      <div className="card-head">
        <span className="tag coral">Flight plan paths</span>
        <span className="acts">
          {v.which && v.state === 'ok' ? <span className="chip">{v.which}</span> : null}
          {v.plan ? <span className="chip">{v.plan}</span> : null}
        </span>
      </div>
      <div className="mini-kpis fpl-kpis">
        <div data-fpl="line" className="fpl-line">
          <small>Where you stand</small>
          <b>{v.line || v.note || 'The plan’s lines have not begun yet.'}</b>
        </div>
        <div data-fpl="balance">
          <small>Your balance</small>
          <b>{v.balance || '—'}</b>
          {v.balanceDay ? <span>As of {v.balanceDay}</span> : null}
        </div>
        <div data-fpl="progress">
          <small>Of the way</small>
          <b>{v.progress || '—'}</b>
          {v.goal ? <span>{v.goal}</span> : null}
        </div>
      </div>
      {v.chart ? (
        <LineChart
          label={`Your balance against the plan’s ${v.rows.length} lines`}
          height={280}
          x={v.chart.x}
          pos={v.chart.pos}
          series={v.chart.series}
          markers={v.chart.markers}
          ticksX={planTicks(v.chart.planDays)}
          tipHeadFmt={(day) => `${monthYear(day)}`}
          fmtY={shortUsd}
          fmtTip={(x) => usd(x)}
          endLabels
        />
      ) : v.state === 'not_ready' && v.line && v.note ? (
        <p className="empty-hint">{v.note}</p>
      ) : null}
      {v.rows.length ? (
        <div className="ns-list fpl-rows" data-testid="fpl-scenarios">
          {v.rows.map((r) => (
            <details className="ns-row undated" key={r.key} data-scenario={r.key} data-base={r.base ? 'yes' : 'no'}>
              <summary>
                <span className="fpl-name">
                  <i className={r.dash ? 'dash' : undefined} style={{ '--c': r.color }} />
                  <b>{r.tag ? `${r.tag} · ${r.name}` : r.name}</b>
                  {r.base ? <span className="chip info">Your line</span> : null}
                </span>
                <span className="fpl-num">
                  {r.number ? (
                    <>
                      <small>FI at</small> {r.number.toLowerCase()}
                    </>
                  ) : (
                    '—'
                  )}
                </span>
              </summary>
              {r.what || r.range || r.odds ? (
                <p className="cap-line">{[r.what && !/[.!?]$/.test(r.what) ? `${r.what}.` : r.what, r.range, r.odds ? `Odds: ${r.odds}` : null].filter(Boolean).join(' ')}</p>
              ) : null}
            </details>
          ))}
        </div>
      ) : null}
      {v.rerun ? (
        <details className="ns-standing" data-testid="fpl-rerun">
          <summary>
            <b>This month’s re-run</b>
            {v.rerun.line ? <small>{v.rerun.line}</small> : null}
          </summary>
          {v.rerun.note ? <p className="cap-line">{v.rerun.note}</p> : null}
          {v.rerun.method ? <p className="cap-line muted">{v.rerun.method}.</p> : null}
        </details>
      ) : null}
      {v.notes.length ? (
        <About testid="fpl-about">
          <ul className="lamp-notes">
            {v.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </About>
      ) : null}
    </div>
  );
}
