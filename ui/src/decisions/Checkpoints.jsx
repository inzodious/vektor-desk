import { useEffect, useRef, useState } from 'react';
import { useApi } from '../lib/api.js';
import { CHECKPOINTS_SHOWN, checkpoints, markCheckpoint } from '../lib/flightplan.js';

// ---------- one checkpoint ----------
function Point({ r, busy, onMark }) {
  return (
    <details className={`ns-row cp-row${r.stamp ? '' : ' undated'}`} data-checkpoint={r.key} data-state={r.state}>
      <summary>
        {r.stamp ? <span className="stamp-day ns-stamp">{r.stamp}</span> : null}
        <span className="ns-main">
          <b>{r.name}</b>
          {r.value ? (
            <small className="ns-meta" data-testid="cp-value">
              {r.value}
            </small>
          ) : null}
        </span>
        <span className={`chip ${r.chip.tone}`} data-testid="cp-state">
          {r.chip.t}
        </span>
      </summary>
      <dl className="ns-more">
        {r.pass ? (
          <div>
            <dt>Passes when</dt>
            <dd>{r.pass}</dd>
          </div>
        ) : null}
        {r.source ? (
          <div>
            <dt>Read from</dt>
            <dd>{r.source}</dd>
          </div>
        ) : null}
        {r.value ? (
          <div data-testid="cp-reading">
            <dt>The desk reads</dt>
            <dd>{r.value}</dd>
          </div>
        ) : null}
        {r.reason ? (
          <div data-testid="cp-reason">
            <dt>What was said</dt>
            <dd>{r.reason}</dd>
          </div>
        ) : null}
        {r.done || r.passOn || r.undo ? (
          <div data-testid="cp-judge">
            <dt>Yours to judge</dt>
            <dd className="ns-acts">
              {r.done ? (
                <button className="btn sm" type="button" disabled={busy} data-testid="cp-done" onClick={() => onMark('done', r.done)}>
                  It passed
                </button>
              ) : null}
              {r.passOn ? (
                <button className="btn sm ghost" type="button" disabled={busy} data-testid="cp-pass" onClick={() => onMark('pass', r.passOn)}>
                  Not met
                </button>
              ) : null}
              {r.undo ? (
                <button className="btn sm ghost" type="button" disabled={busy} data-testid="cp-undo" onClick={() => onMark('undo', r.undo)}>
                  Clear my mark
                </button>
              ) : null}
            </dd>
          </div>
        ) : null}
      </dl>
    </details>
  );
}

// ---------- the list ----------
export function Checkpoints() {
  const api = useApi('/api/decisions/flight-plan/checkpoints', { every: (d) => (d?.items?.length ? 300000 : 30000), onReturn: true });
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  const [all, setAll] = useState(false);
  const card = useRef(null);
  const view = checkpoints(api.data);
  const ready = !view.empty;
  useEffect(() => {
    if (ready && window.location.hash === '#checkpoints') card.current?.scrollIntoView({ block: 'start' });
  }, [ready]);
  if (!ready) return null;
  const mark = async (kind, path) => {
    setBusy(true);
    setMsg(null);
    try {
      setMsg({ ok: true, text: await markCheckpoint(kind, path) });
      api.reload();
    } catch (e) {
      setMsg({ ok: false, text: e.message });
    } finally {
      setBusy(false);
    }
  };
  const shown = all ? view.open : view.open.slice(0, CHECKPOINTS_SHOWN);
  return (
    <section className="card ns cp" id="checkpoints" data-testid="checkpoints" ref={card}>
      <div className="card-head">
        <span className="tag mustard">Checkpoints</span>
        <span className={`chip${view.due ? ' info' : ''}`}>{view.due ? `${view.due} due` : view.open.length ? `${view.open.length} ahead` : 'All judged'}</span>
      </div>
      {msg ? (
        <p className={msg.ok ? 'act-note' : 'act-err'} role={msg.ok ? 'status' : 'alert'} data-testid="cp-msg">
          {msg.text}
        </p>
      ) : null}
      {shown.length ? (
        <div className="ns-list" data-testid="cp-open">
          {shown.map((r) => (
            <Point r={r} key={r.key} busy={busy} onMark={mark} />
          ))}
        </div>
      ) : null}
      {view.open.length > CHECKPOINTS_SHOWN ? (
        <button className="link cp-all" type="button" aria-expanded={all} onClick={() => setAll((v) => !v)}>
          {all ? 'Show fewer' : `Show all ${view.open.length}`}
        </button>
      ) : null}
      {view.judged.length ? (
        <details className="ns-standing" data-testid="cp-judged">
          <summary>
            <b>Judged</b>
            <span className="chip">{view.judged.length}</span>
          </summary>
          <div className="ns-list">
            {view.judged.map((r) => (
              <Point r={r} key={r.key} busy={busy} onMark={mark} />
            ))}
          </div>
        </details>
      ) : null}
    </section>
  );
}
