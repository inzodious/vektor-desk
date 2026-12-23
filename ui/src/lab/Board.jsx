import { useState } from 'react';
import { About } from '../components/About.jsx';
import { Picks, PicksChip } from './Picks.jsx';

// ---------- a range: a bar with a median tick ----------
function Range({ label, r }) {
  if (!r) return null;
  return (
    <div className="sb-range" data-testid="sb-range">
      <small>{label}</small>
      <span className="sb-track" role="img" aria-label={`${label}: ${r.text}, typical ${r.mid}`} title={`${r.text}, typical ${r.mid}`}>
        <i className="sb-zero" style={{ left: `${r.zero}%` }} />
        <i className="sb-bar" style={{ left: `${r.left}%`, width: `${r.width}%` }} />
        <i className="sb-tick" style={{ left: `${r.tick}%` }} />
      </span>
      <span className="sb-read">
        <b>{r.text}</b>
        <small>typical {r.mid}</small>
      </span>
    </div>
  );
}

// ---------- verdict cards ----------
function Card({ c }) {
  return (
    <div className="sb-card" data-verdict={c.key}>
      <div className="sb-card-head">
        <b>{c.name}</b>
        {c.verdict ? <span className={`chip ${c.tone}`}>{c.verdict}</span> : null}
      </div>
      {c.big ? <span className="sb-big">{c.big}</span> : null}
      {c.line ? <span className="sb-line">{c.line}</span> : null}
      {c.more.length ? (
        <details className="job-more sb-more">
          <summary>Detail</summary>
          {c.more.map((t) => (
            <small key={t}>{t}</small>
          ))}
        </details>
      ) : null}
    </div>
  );
}

// ---------- ranked names ----------
function Name({ r }) {
  return (
    <details className="ns-row sb-row" data-name={r.symbol} data-kind={r.kind}>
      <summary>
        <span className="ns-main">
          <b>{r.name}</b>
        </span>
        {r.status ? <span className={`chip ${r.tone}`}>{r.status}</span> : <span />}
        <span className="sb-odds" data-testid="sb-odds">
          {r.odds}
        </span>
      </summary>
      <div className="sb-detail">
        <Range label="Next 12 months" r={r.year} />
        <Range label="5 years, a year" r={r.five} />
        <dl className="sb-facts">
          {r.gain ? (
            <div>
              <dt>Chance of a gain in 12 months</dt>
              <dd>{r.gain}</dd>
            </div>
          ) : null}
          {r.edge ? (
            <div>
              <dt>Measured edge over the market</dt>
              <dd>{r.edge}</dd>
            </div>
          ) : null}
          {r.gate ? (
            <div data-testid="sb-gate">
              <dt>Price against the gate</dt>
              <dd>
                {r.gate.text} <span className={`chip ${r.gate.chip.tone}`}>{r.gate.chip.t}</span>
              </dd>
            </div>
          ) : null}
        </dl>
        {r.note ? (
          <p className="muted sb-note" data-testid="sb-model-note">
            {r.note}
          </p>
        ) : null}
      </div>
    </details>
  );
}

// ---------- one paper run; a list of picks opens to its companies ----------
function Paper({ p }) {
  const [open, setOpen] = useState(false);
  const line = (
    <>
      <span className="sb-paper-n">
        <b>{p.name}</b>
        {p.picks ? <PicksChip /> : null}
      </span>
      {p.chip ? <span className={`chip ${p.chip.tone}`}>{p.chip.t}</span> : <span />}
      <span className="sb-num">
        {p.ahead}
        {p.days ? <small>{p.days}</small> : null}
      </span>
    </>
  );
  if (!p.picks) {
    return (
      <div className="sb-paper" data-paper={p.id}>
        {line}
      </div>
    );
  }
  return (
    <details className="sb-picks" data-paper={p.id} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className="sb-paper">{line}</summary>
      {open ? <Picks id={p.id} /> : null}
    </details>
  );
}

// ---------- the board ----------
export function StrategyBoard({ v }) {
  return (
    <>
      <section className="card sb" data-testid="board">
        <div className="card-head">
          <span className="tag coral">What the numbers favor</span>
          <span className="acts">{v.through ? <span className="chip">{v.through}</span> : null}</span>
        </div>
        <p className="sb-is" data-testid="board-line">
          {v.line}
        </p>
        {v.cards.length ? (
          <div className="sb-cards" data-testid="board-verdicts">
            {v.cards.map((c) => (
              <Card c={c} key={c.key} />
            ))}
          </div>
        ) : null}
      </section>
      {v.names.length ? (
        <section className="card ns sb" data-testid="board-names">
          <div className="card-head">
            <span className="tag mint">Ranked names</span>
            <span className="acts">
              <small className="sb-col">Chance of beating the S&amp;P 500 over 5 years</small>
            </span>
          </div>
          <div className="ns-list">
            {v.names.map((r) => (
              <Name r={r} key={r.symbol} />
            ))}
          </div>
          {v.disclosure ? (
            <p className="gate-disclosure" data-testid="disclosure">
              {v.disclosure}
            </p>
          ) : null}
        </section>
      ) : null}
      <div className="sb-pair">
        {v.holdings.length ? (
          <section className="card ns sb" data-testid="board-holdings">
            <div className="card-head">
              <span className="tag">What you hold</span>
              <span className="acts">
                <small className="sb-col">Against the same dollars in the S&amp;P 500</small>
              </span>
            </div>
            <div className="ns-list">
              {v.holdings.map((h) => (
                <details className="ns-row sb-hold" key={h.symbol} data-holding={h.symbol} data-ahead={String(h.ahead)}>
                  <summary>
                    <span className="ns-main">
                      <b>{h.name}</b>
                    </span>
                    {h.chip ? <span className={`chip ${h.chip.tone}`}>{h.chip.t}</span> : <span />}
                    <span className="sb-rel" aria-hidden="true">
                      <i style={h.ahead ? { left: '50%', width: `${h.share}%` } : { right: '50%', width: `${h.share}%` }} />
                    </span>
                    <span className="sb-num">
                      {h.gap}
                      {h.mark ? <small>{h.mark}</small> : null}
                    </span>
                  </summary>
                  {h.facts.length ? (
                    <dl className="sb-facts sb-hold-facts">
                      {h.facts.map(([k, val]) => (
                        <div key={k}>
                          <dt>{k}</dt>
                          <dd>{val}</dd>
                        </div>
                      ))}
                    </dl>
                  ) : null}
                  {h.note ? (
                    <p className="muted sb-note sb-hold-facts" data-testid="sb-model-note">
                      {h.note}
                    </p>
                  ) : null}
                </details>
              ))}
            </div>
          </section>
        ) : null}
        {v.paper.length ? (
          <section className="card ns sb" data-testid="board-paper">
            <div className="card-head">
              <span className="tag lilac">Paper strategies</span>
              <span className="acts">
                <small className="sb-col">Ahead of the S&amp;P 500 fund</small>
              </span>
            </div>
            <div className="ns-list">
              {v.paper.map((p) => (
                <Paper p={p} key={p.id} />
              ))}
            </div>
          </section>
        ) : null}
      </div>
      {v.notes.length ? (
        <About label="About these numbers" testid="board-about">
          {v.notes.map((t) => (
            <p key={t}>{t}</p>
          ))}
        </About>
      ) : null}
    </>
  );
}
