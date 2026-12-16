import { useApi } from '../lib/api.js';
import { slot } from '../lib/slot.js';

// ---------- the company slot, one line ----------
export function Slot() {
  const api = useApi('/api/engine/slot', { every: 900000 });
  const v = slot(api.data);
  if (v.state === 'none') return null;
  return (
    <section className="card ns coslot" data-testid="slot" data-state={v.state}>
      <details className="ns-row undated">
        <summary>
          <span className="ns-main">
            <b>Company slot against the S&amp;P 500</b>
            {v.number ? (
              <small className="ns-meta" data-testid="slot-gap">
                {v.number}
              </small>
            ) : null}
          </span>
          <span className={`chip ${v.tone}`} data-testid="slot-verdict">
            {v.verdict}
          </span>
        </summary>
        <div className="coslot-more">
          {v.line ? <p className="cap-line">{v.line}</p> : null}
          {v.symbols.length ? (
            <div className="coslot-rows" data-testid="slot-rows">
              {v.symbols.map((s) => (
                <div className="coslot-row" key={s.symbol} data-symbol={s.symbol}>
                  <span className="ns-main">
                    <b>
                      {s.symbol}
                      {s.held ? '' : ' · sold'}
                    </b>
                    <small className="ns-meta">
                      First bought {s.first} · {s.cost} in
                    </small>
                  </span>
                  <span className="coslot-num">
                    {s.gap}
                    <small>
                      {s.own} against {s.bench}
                    </small>
                  </span>
                </div>
              ))}
              <p className="muted coslot-key">Each return is set against {v.bench} over the same days.</p>
            </div>
          ) : null}
          {v.notes.map((n) => (
            <p className="cap-line muted" key={n}>
              {n}
            </p>
          ))}
        </div>
      </details>
    </section>
  );
}
