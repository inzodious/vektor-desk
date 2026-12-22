import { Icon } from '../components/Icon.jsx';
import { dayLabel } from '../lib/charts.js';
import { useWhatIf } from '../lib/useWhatIf.js';
import { HousePlay } from '../whatif/House.jsx';
import { PlanPlay } from '../whatif/Plan.jsx';

// ---------- page ----------
export default function WhatIf() {
  const { h, m, engine, loading, error, reload } = useWhatIf();
  return (
    <div className="fr">
      <header className="fr-head">
        <h1>What if</h1>
        <p>
          Move anything. The odds move with you.
          {h?.state === 'ok' && h.asOf ? <small data-testid="whatif-asof">Your numbers from {dayLabel(h.asOf)}</small> : null}
        </p>
      </header>
      {h?.state === 'ok' ? (
        <HousePlay key={h.sig} m={h} markets={m?.state === 'ok' ? m.cases : []} />
      ) : engine ? (
        <PlanPlay m={m} engine={engine} soon={h?.state === 'not_ready'} />
      ) : loading ? (
        <div className="card wi-wait" aria-hidden="true" />
      ) : (
        <section className="card fr-empty" data-testid="whatif-wait" role="status">
          <Icon name="whatif" />
          <h2>{error ? 'The desk did not answer' : 'Not ready yet'}</h2>
          <p>{error ? 'The simulator needs the desk’s numbers first.' : m?.note || 'The desk is still working out the starting numbers for this page.'}</p>
          <button className="btn sm ghost" type="button" onClick={reload}>
            <Icon name="swap" />
            Try again
          </button>
        </section>
      )}
    </div>
  );
}
