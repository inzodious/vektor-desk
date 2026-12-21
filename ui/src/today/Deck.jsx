import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Icon } from '../components/Icon.jsx';
import { useApi } from '../lib/api.js';
import { dayWords } from '../lib/charts.js';
import { REASONS } from '../lib/deck.js';
import { QuickTicket } from './QuickTicket.jsx';
import { useDeck } from './context.js';

const FIDELITY = 'https://digital.fidelity.com/ftgw/digital/portfolio/summary';

// ---------- the ticket, once it is a trade ----------
function CardTicket({ path }) {
  const api = useApi(path);
  const t = api.data?.fields?.length ? api.data : null;
  if (!t) return null;
  return <QuickTicket ticket={t} />;
}

// ---------- one line of why, or a quick reason ----------
function Reason({ card, mode, value, onChange, onPick, inputRef }) {
  return (
    <div className="dk-reason" data-testid="deck-reason">
      <label htmlFor="deck-why">{mode === 'go' ? 'Going against a light. One line on why?' : 'One line on why you pass?'}</label>
      {mode === 'skip' ? (
        <div className="dk-chips">
          {REASONS.map((r) => (
            <button key={r} type="button" className="chip chip-btn" onClick={() => onPick(r)}>
              {r}
            </button>
          ))}
        </div>
      ) : null}
      <div className="field">
        <input id="deck-why" ref={inputRef} value={value} maxLength={300} placeholder={mode === 'go' ? 'Because…' : 'Or write your own'} onChange={(e) => onChange(e.target.value)} onKeyDown={(e) => (e.key === 'Enter' && value.trim() ? onPick(value.trim()) : null)} aria-describedby={`dk-${card.kind}`} />
      </div>
    </div>
  );
}

// ---------- the card on top ----------
export function TopCard({ card, early = false, onBack }) {
  const { act, putOff } = useDeck();
  const [mode, setMode] = useState(null);
  const [why, setWhy] = useState('');
  const input = useRef(null);
  useEffect(() => {
    if (mode) input.current?.focus({ preventScroll: true });
  }, [mode]);

  const press = (which, reason) => {
    if (card.ask && !reason) {
      if (mode === which && why.trim()) {
        act(card, which, why.trim());
        onBack?.();
        return;
      }
      setMode(which);
      setWhy('');
      return;
    }
    act(card, which, reason);
    onBack?.();
  };

  return (
    <article className={`dk-card ${card.kind}`} data-testid="deck-card" data-card={card.id} data-kind={card.kind}>
      <header>
        <span className="dk-kick" id={`dk-${card.kind}`}>
          {card.kick}
        </span>
        <span className={`chip${/^(Due now|Last day)/.test(card.due) ? ' watch' : ''}`} data-testid="deck-due">
          {card.due}
        </span>
      </header>
      <h2>{card.title}</h2>
      {card.where ? <p className="dk-where">{card.where}</p> : null}
      {card.why ? <p className="dk-why">{card.why}</p> : null}
      {card.warn?.length ? (
        <ul className="dk-warn" data-testid="deck-warn">
          {card.warn.map((w) => (
            <li key={w.id} data-tone={w.tone}>
              <Icon name="info" />
              <span>
                <b>{w.name}.</b> {w.text}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
      {card.ticket ? <CardTicket path={card.ticket} /> : null}
      {mode ? <Reason card={card} mode={mode} value={why} onChange={setWhy} onPick={(r) => press(mode, r)} inputRef={input} /> : null}
      <div className="dk-acts">
        {card.go ? (
          <button className={`btn dk-go${card.ask && mode !== 'go' ? ' ghost' : ''}`} type="button" data-testid="deck-go" onClick={() => press('go')} disabled={mode === 'go' && !why.trim()}>
            <Icon name="check" />
            {card.ask && mode === 'go' ? 'Go ahead anyway' : card.ask ? 'Do it anyway' : card.go.label}
          </button>
        ) : null}
        {card.skip ? (
          <button className={`btn${card.ask && mode !== 'go' ? '' : ' ghost'}`} type="button" data-testid="deck-skip" onClick={() => press('skip')} disabled={mode === 'skip' && !why.trim()}>
            <Icon name="x" />
            {card.skip.label}
          </button>
        ) : null}
        {early ? (
          <button className="btn ghost" type="button" data-testid="deck-back" onClick={onBack}>
            <Icon name="undo" />
            Not yet
          </button>
        ) : (
          <button className="btn ghost" type="button" data-testid="deck-later" onClick={() => putOff(card)}>
            <Icon name="snooze" />
            {card.later?.label || 'Tomorrow'}
          </button>
        )}
        {card.broker ? (
          <a className="btn ghost" href={FIDELITY} target="_blank" rel="noreferrer noopener" data-testid="deck-fidelity">
            <Icon name="out" />
            Open Fidelity
          </a>
        ) : null}
      </div>
      {card.symbol || card.against || card.more?.length || card.open ? (
        <footer>
          {card.symbol ? (
            <button type="button" className="chip chip-btn" data-sym={card.symbol}>
              {card.symbol} chart
            </button>
          ) : null}
          {card.against || card.more?.length ? (
            <details className="dk-more">
              <summary>{card.against ? 'The case against' : 'Where this comes from'}</summary>
              <p>{card.against || card.more.join(' ')}</p>
            </details>
          ) : null}
          {card.open ? (
            <Link className="link" to={card.open}>
              Full detail
            </Link>
          ) : null}
        </footer>
      ) : null}
    </article>
  );
}

// ---------- nothing left ----------
function Clear({ next, done }) {
  return (
    <div className="dk-clear" data-testid="deck-clear">
      <svg viewBox="0 0 120 120" aria-hidden="true">
        <circle cx="60" cy="60" r="52" fill="var(--mint-soft)" />
        <path className="dk-tick" d="M36 62l16 16 32-36" fill="none" stroke="var(--ok)" strokeWidth="9" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <h2>All clear</h2>
      <p>
        {done ? `${done} done today. ` : ''}
        {next ? `Nothing needs you until ${dayWords(next.day)}.` : 'Nothing needs you.'}
      </p>
      <Link className="btn" to="/what-if">
        <Icon name="whatif" />
        Play with your future
      </Link>
    </div>
  );
}

// ---------- the stack ----------
export function Deck({ early, onBack }) {
  const { cards, later, next, done, loading, error, pending, fail, undo, bringBack, reload } = useDeck();
  const top = early || cards[0] || null;
  const left = cards.length;
  const total = done + left;
  return (
    <section className="card dk" data-testid="deck" data-left={left}>
      <div className="dk-head">
        <h2 className="dk-title">{left ? `${left} ${left === 1 ? 'thing needs' : 'things need'} you` : loading ? 'Looking…' : 'Nothing needs you'}</h2>
        {total ? (
          <span className="dk-track" role="img" aria-label={`${done} of ${total} done today`} data-testid="deck-track">
            {Array.from({ length: Math.min(total, 12) }, (_, i) => (
              <i key={i} className={i < Math.round((done / total) * Math.min(total, 12)) ? 'on' : ''} />
            ))}
          </span>
        ) : null}
        {later ? (
          <button className="link" type="button" onClick={bringBack} data-testid="deck-later-back">
            {later} put off, bring back
          </button>
        ) : null}
      </div>
      {fail ? (
        <p className="act-err" role="alert" data-testid="deck-fail">
          “{fail.title}” did not save: {fail.text}
        </p>
      ) : null}
      {error ? (
        <div className="dk-clear" role="alert">
          <h2>The desk did not answer</h2>
          <button className="btn" type="button" onClick={reload}>
            <Icon name="swap" />
            Try again
          </button>
        </div>
      ) : top ? (
        <div className={`dk-stack${left > 1 && !early ? ' deep' : ''}`}>
          <TopCard key={top.id} card={top} early={Boolean(early)} onBack={onBack} />
        </div>
      ) : loading ? (
        <div className="dk-stack">
          <div className="dk-card ghost" aria-hidden="true" />
        </div>
      ) : (
        <Clear next={next} done={done} />
      )}
      {cards.length > 1 && !early ? (
        <ol className="dk-next" aria-label="After this one" data-testid="deck-next">
          {cards.slice(1, 4).map((c) => (
            <li key={c.id}>
              <span>{c.title}</span>
              <small>{c.due}</small>
            </li>
          ))}
          {cards.length > 4 ? <li className="more">and {cards.length - 4} more</li> : null}
        </ol>
      ) : null}
      {pending ? (
        <div className="dk-toast" role="status" data-testid="deck-toast">
          <span>
            <b>{pending.said}.</b> {pending.title}
          </span>
          <button type="button" onClick={undo} data-testid="deck-undo">
            <Icon name="undo" />
            Undo
          </button>
        </div>
      ) : null}
    </section>
  );
}
