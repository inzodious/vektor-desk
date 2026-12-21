import { useState } from 'react';
import { About } from '../components/About.jsx';
import { LabHero } from '../lab/parts.jsx';
import { Slot } from '../lab/Slot.jsx';
import { useApi } from '../lib/api.js';
import { gates, setFlag } from '../lib/gates.js';

// ---------- one gate ----------
function Gate({ g, busy, onFlag }) {
  return (
    <div className="gate" data-gate={g.n} data-status={g.status}>
      <span className="gate-n">{g.n}</span>
      <span className="gate-main">
        <b>{g.short}</b>
        {g.line ? <small>{g.line}</small> : null}
        {g.flags.map((f) => (
          <span className="gate-flag" key={f.accession} data-flag={f.accession}>
            <small>
              {f.what}
              {f.filed ? `, filed ${f.filed}` : ''}
              {f.cleared ? ' · cleared by you' : ''}
            </small>
            {f.url ? (
              <a className="link" href={f.url} target="_blank" rel="noreferrer noopener">
                Read the filing
              </a>
            ) : null}
            <button className="btn sm ghost" type="button" disabled={busy} data-testid="gate-flag" onClick={() => onFlag(f.accession, !f.cleared)}>
              {f.cleared ? 'Put the flag back' : 'Clear the flag'}
            </button>
          </span>
        ))}
      </span>
      <span className={`chip ${g.chip.tone}`}>{g.chip.t}</span>
    </div>
  );
}

// ---------- one company ----------
function Company({ r, busy, onFlag }) {
  return (
    <details className="ns-row gate-row" data-company={r.symbol} data-passes={r.passes ? 'yes' : 'no'}>
      <summary>
        <span className="gate-rank" aria-label={r.rank ? `Rank ${r.rank}` : undefined}>
          {r.rank ?? '—'}
        </span>
        <span className="ns-main">
          <b>{r.name}</b>
          <small className="ns-meta">
            {[r.symbol !== r.name ? r.symbol : null, r.count].filter(Boolean).join(' · ')}
            {r.planSays ? <span data-testid="gate-plan-says">{` · ${r.planSays}`}</span> : null}
          </small>
        </span>
        <span className={`chip ${r.tone}`} data-testid="gate-verdict">
          {r.verdict}
        </span>
      </summary>
      <div className="gate-more">
        {r.differs ? (
          <p className="gate-differs" data-testid="gate-plan-word">
            <b>{r.planWord}.</b> The desk reads it differently today: {r.verdict.charAt(0).toLowerCase() + r.verdict.slice(1)}.
          </p>
        ) : null}
        {r.gates.map((g) => (
          <Gate g={g} key={g.n} busy={busy} onFlag={onFlag} />
        ))}
        {r.source || r.figures || r.planWord ? (
          <p className="muted gate-foot">{[r.source ? `${r.source}.` : null, r.planWord && !r.differs ? `${r.planWord}.` : null, r.figures].filter(Boolean).join(' ')}</p>
        ) : null}
      </div>
    </details>
  );
}

// ---------- the page ----------
export default function Gates() {
  const api = useApi('/api/engine/gates', { every: 900000 });
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  const v = gates(api.data);
  const flag = async (accession, cleared) => {
    setBusy(true);
    setMsg(null);
    try {
      setMsg({ ok: true, text: await setFlag(accession, cleared) });
      api.reload();
    } catch (e) {
      setMsg({ ok: false, text: e.message });
    } finally {
      setBusy(false);
    }
  };
  const big =
    v.state === 'ok' ? (
      <>
        <b>{v.head}</b>
        <span className="muted">{v.sub}</span>
      </>
    ) : (
      <b>{api.loading && !api.data ? 'Checking…' : 'Warming up'}</b>
    );
  return (
    <>
      <LabHero kicker="Seven gates" title="Seven gates" big={big} />
      {v.state === 'ok' ? (
        <section className="card ns gates" data-testid="gates">
          <div className="card-head">
            <span className="tag mint">Scorecard</span>
            <span className="acts">{v.plan ? <span className="chip">{v.plan}</span> : null}</span>
          </div>
          {msg ? (
            <p className={msg.ok ? 'act-note' : 'act-err'} role={msg.ok ? 'status' : 'alert'} data-testid="gate-msg">
              {msg.text}
            </p>
          ) : null}
          <div className="ns-list" data-testid="gate-rows">
            {v.rows.map((r) => (
              <Company r={r} key={r.symbol} busy={busy} onFlag={flag} />
            ))}
          </div>
          {v.disclosure ? (
            <p className="gate-disclosure" data-testid="disclosure">
              {v.disclosure}
            </p>
          ) : null}
          {v.defs.length || v.caveats.length || v.scoredNote ? (
            <About testid="gates-about" label="The seven gates">
              {v.scoredNote ? (
                <p className="muted" data-testid="gates-note">
                  {v.scoredNote}
                </p>
              ) : null}
              <ol className="gate-defs">
                {v.defs.map((g) => (
                  <li key={g.n}>
                    <b>{g.short}.</b> {g.rule}
                  </li>
                ))}
              </ol>
              <ul className="lamp-notes">
                {v.caveats.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            </About>
          ) : null}
        </section>
      ) : (
        <section className="card" data-testid="gates-empty">
          <p className="empty-hint">
            {api.loading && !api.data
              ? 'Reading the scorecard…'
              : api.error && !api.data
                ? api.error.status === 404
                  ? 'The scorecard switches on with the next engine update.'
                  : 'The scorecard didn’t load. It comes back with the desk API.'
                : v.note || 'The scorecard fills in once your flight plan is loaded and one night of research has run.'}
          </p>
          {v.disclosure ? (
            <p className="gate-disclosure" data-testid="disclosure">
              {v.disclosure}
            </p>
          ) : null}
        </section>
      )}
      <Slot />
    </>
  );
}
