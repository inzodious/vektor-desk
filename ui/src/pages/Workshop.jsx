import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Icon } from '../components/Icon.jsx';
import { findPages } from '../lib/areas.js';

export default function Workshop() {
  const [text, setText] = useState('');
  const benches = useMemo(() => findPages(text), [text]);
  return (
    <div className="ws" data-testid="workshop">
      <header className="fr-head">
        <h1>Workshop</h1>
        <p>Every tool and table the desk has. You never need these to know what to do next.</p>
      </header>
      <span className="field ws-find">
        <input aria-label="Find a page" placeholder="Find a page, like tax or watchlist" value={text} onChange={(e) => setText(e.target.value)} data-testid="workshop-find" />
      </span>
      {benches.length ? (
        benches.map((b) => (
          <section key={b.key} data-bench={b.key} aria-label={b.title}>
            <h2>{b.title}</h2>
            <ul className="ws-list">
              {b.pages.map((p) => (
                <li key={p.to}>
                  <Link className="ws-page" to={p.to}>
                    <Icon name={p.icon} />
                    <span>
                      <b>{p.t}</b>
                      <small>{p.what}</small>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        ))
      ) : (
        <p className="empty-hint">No page by that name.</p>
      )}
    </div>
  );
}
