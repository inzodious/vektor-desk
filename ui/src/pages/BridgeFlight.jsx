import { Link } from 'react-router-dom';
import { useApi } from '../lib/api.js';
import { flightCard } from '../lib/flightplan.js';

// ---------- flight plan ----------
export function FlightPlan() {
  const api = useApi('/api/decisions/flight-plan/card', { every: (d) => (flightCard(d) ? 300000 : 30000), onReturn: true });
  const v = flightCard(api.data);
  if (!v) return null;
  return (
    <section className="card fp" data-testid="flight-plan">
      <div className="card-head">
        <span className="tag coral">Flight plan</span>
        <span className="acts">{v.plan ? <span className="chip">{v.plan}</span> : null}</span>
      </div>
      <div className="fp-tiles">
        {v.action ? (
          <Link className="fp-tile" to="/decisions" data-testid="fp-action">
            <small>Next action</small>
            <span className="fp-main">
              {v.action.stamp ? <span className="stamp-day fp-stamp">{v.action.stamp}</span> : null}
              <b>{v.action.text}</b>
            </span>
            {v.action.line ? <span className="fp-line">{v.action.line}</span> : null}
          </Link>
        ) : null}
        {v.point ? (
          <Link className="fp-tile" to="/decisions#checkpoints" data-testid="fp-checkpoint" data-state={v.point.state}>
            <small>Next checkpoint</small>
            <span className="fp-main">
              {v.point.stamp ? <span className="stamp-day fp-stamp">{v.point.stamp}</span> : null}
              <b>{v.point.name}</b>
            </span>
            <span className="fp-line">
              <span className={`chip ${v.point.chip.tone}`}>{v.point.chip.t}</span>
              {v.point.value ? <span>{v.point.value}</span> : null}
            </span>
          </Link>
        ) : null}
        {v.scenario ? (
          <div className="fp-tile" data-testid="fp-scenario">
            <small>Your line</small>
            <span className="fp-main">
              <b>{v.scenario}</b>
            </span>
          </div>
        ) : null}
      </div>
    </section>
  );
}
