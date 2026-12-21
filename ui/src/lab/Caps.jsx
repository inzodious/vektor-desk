import { useState } from 'react';
import { Icon } from '../components/Icon.jsx';
import { Tip } from '../components/Tip.jsx';
import { useApi } from '../lib/api.js';
import { caps } from '../lib/caps.js';
import { pct, usd } from '../lib/format.js';

const P = (v) => pct(v / 100, 1);

// ---------- one bucket ----------
function Bucket({ b, top, onHover }) {
  const X = (v) => `${(Math.min(Math.max(0, v), top) / top) * 100}%`;
  return (
    <details className="cap-row" data-bucket={b.key} data-status={b.status}>
      <summary>
        <b className="cap-name">{b.name}</b>
        <span className={`cap-track${b.status === 'over' ? ' over' : ''}`} aria-hidden="true">
          <span className="cap-bar" style={{ width: X(b.share) }}>
            {b.parts.map((p) => (
              <i key={p.symbol} style={{ flexGrow: Math.max(p.share, 0.01) }} onPointerMove={(e) => onHover({ b, p, at: { x: e.clientX, y: e.clientY } })} onPointerLeave={() => onHover(null)} />
            ))}
          </span>
          {b.target != null ? <span className="cap-tick target" style={{ left: X(b.target) }} /> : null}
          {b.cap != null ? <span className="cap-tick" style={{ left: X(b.cap) }} /> : null}
        </span>
        <span className="cap-num">
          {b.number}
          {b.against ? <small>{b.against}</small> : null}
        </span>
        <span className={`chip ${b.chip.tone}`} data-testid="cap-state">
          {b.chip.t}
        </span>
      </summary>
      <div className="cap-more">
        {b.rule ? <p>{b.rule}</p> : null}
        {b.listed ? (
          <table className="t cap-table">
            <thead>
              <tr>
                <th scope="col">Holding</th>
                <th scope="col" className="r">
                  Share
                </th>
                <th scope="col" className="r">
                  Value
                </th>
              </tr>
            </thead>
            <tbody>
              {b.parts.map((p) => (
                <tr key={p.symbol} className="still">
                  <td>{p.symbol}</td>
                  <td className="r">{P(p.share)}</td>
                  <td className="r">{p.value != null ? usd(p.value) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : b.value ? (
          <p className="muted">{b.value} held.</p>
        ) : null}
      </div>
    </details>
  );
}

// ---------- the card ----------
export function Caps({ short = false }) {
  const api = useApi('/api/engine/caps', { every: 300000 });
  const [hover, setHover] = useState(null);
  const v = caps(api.data);
  if (v.empty && !v.note) return null;
  const alerts = short ? v.alerts.filter((a) => a.status !== 'ok' && !a.bucket) : v.alerts;
  const head = short ? v.allHead : v.head;
  const over = short ? v.allOver : v.over;
  return (
    <section className="card caps" data-testid="caps">
      <div className="card-head">
        <span className="tag">{short ? 'Is any part too big?' : 'Buckets against their caps'}</span>
        <span className="acts">
          {head ? <span className={`chip${over ? ' watch' : ''}`}>{head}</span> : null}
          {v.plan && !short ? <span className="chip">{v.plan}</span> : null}
        </span>
      </div>
      {v.note ? <p className="empty-hint">{v.note}</p> : null}
      {v.buckets.length ? (
        <>
          <div className="cap-list" data-testid="cap-buckets">
            {v.buckets.map((b) => (
              <Bucket b={b} key={b.key} top={v.top} onHover={setHover} />
            ))}
          </div>
          <div className="legend cap-legend">
            <span>
              <i className="dot" style={{ '--c': 'var(--s1)' }} />
              Share of the account
            </span>
            <span>
              <i className="dot" style={{ '--c': 'var(--mustard)' }} />
              Over its cap
            </span>
            <span>
              <i style={{ '--c': 'var(--ink)', width: 2, height: 12 }} />
              Cap
            </span>
            <span>
              <i className="cap-key-target" />
              Target
            </span>
          </div>
        </>
      ) : null}
      {alerts.length ? (
        <div className="cap-alerts" data-testid="cap-alerts">
          <span className="kicker">Alerts</span>
          <div className="ns-list">
            {alerts.map((a) => (
              <details className="ns-row undated" key={a.id} data-alert={a.id} data-status={a.status}>
                <summary>
                  <span className="ns-main">
                    <b>{a.name}</b>
                    <small className="ns-meta">{[a.kind, a.number].filter(Boolean).join(' · ')}</small>
                  </span>
                  <span className={`chip ${a.chip.tone}`}>{a.chip.t}</span>
                </summary>
                {a.line ? <p className="cap-line">{a.line}</p> : null}
              </details>
            ))}
          </div>
        </div>
      ) : null}
      {v.noBuy.map((n) => (
        <details className="cap-guard" key={n.symbol} data-testid="wash-guard" data-symbol={n.symbol}>
          <summary>
            <Icon name="shield" />
            <b>{n.text}</b>
            {n.days ? <span className="chip">{n.days}</span> : null}
          </summary>
          {n.line ? <p className="cap-line">{n.line}</p> : null}
        </details>
      ))}
      {hover ? (
        <Tip
          at={hover.at}
          head={hover.p.symbol}
          rows={[
            { color: hover.b.status === 'over' ? 'var(--mustard)' : 'var(--s1)', label: 'Share of the account', value: P(hover.p.share) },
            ...(hover.p.value != null ? [{ label: 'Value', value: usd(hover.p.value) }] : []),
            ...(hover.b.cap != null ? [{ label: `${hover.b.name} cap`, value: P(hover.b.cap) }] : hover.b.target != null ? [{ label: `${hover.b.name} target`, value: P(hover.b.target) }] : []),
          ]}
        />
      ) : null}
    </section>
  );
}
