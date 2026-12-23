import { useState } from 'react';
import { useApi } from '../lib/api.js';
import { PICKS_SHOWN, pickList } from '../lib/picks.js';

export function PicksChip() {
  return <span className="chip lilac">Picks</span>;
}

function Company({ r }) {
  return (
    <li className="pk-row" data-pick={r.symbol}>
      <span className="pk-name">
        <button type="button" className="chip chip-btn" data-sym={r.symbol}>
          {r.symbol}
        </button>
        <span>{r.name}</span>
      </span>
      {r.state ? <small className="pk-state">{r.state}</small> : null}
      {r.ahead ? (
        <span className="pk-num">
          <b data-up={String(r.up)}>{r.ahead}</b>
          <small>{r.ret}</small>
        </span>
      ) : null}
    </li>
  );
}

// ---------- what is on a list, read when it is opened ----------
export function Picks({ id }) {
  const api = useApi('/api/engine/paper-lists');
  const [all, setAll] = useState(false);
  const v = pickList(api.data, id);
  if (!v) return <p className="muted pk-empty">{api.loading ? 'Getting the companies…' : 'The companies on this list aren’t here yet.'}</p>;
  return (
    <div className="pk" data-testid="picks" data-list={id}>
      {v.rule ? <p className="pk-rule">{v.rule}</p> : null}
      <dl className="pk-facts">
        {v.facts.map(([k, val]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{val}</dd>
          </div>
        ))}
      </dl>
      <ul className="pk-list">
        {(all ? v.rows : v.rows.slice(0, PICKS_SHOWN)).map((r) => (
          <Company r={r} key={r.symbol} />
        ))}
      </ul>
      {v.more ? (
        <button className="link pk-all" type="button" onClick={() => setAll((x) => !x)} aria-expanded={all}>
          {all ? 'Show fewer' : v.more}
        </button>
      ) : null}
      {v.notes.map((t) => (
        <p className="muted pk-note" key={t}>
          {t}
        </p>
      ))}
    </div>
  );
}
