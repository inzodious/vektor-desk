import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { About } from '../components/About.jsx';
import { Combo } from '../components/Combo.jsx';
import { Icon } from '../components/Icon.jsx';
import { accountLabel, useLive } from '../live/context.js';
import { postJson, useApi } from '../lib/api.js';
import { economy } from '../lib/economy.js';
import { usd } from '../lib/format.js';
import { AMOUNT, FUNDING, WHY, draftOf, fit, ideas, inAYear, onSale, planHolds, spendable, startAt } from '../lib/ideas.js';
import { cleanSymbol } from '../lib/research.js';
import { useConsole } from '../research/consoleContext.js';
import { useDeck } from '../today/context.js';
import { Slider } from '../whatif/Slider.jsx';

// ---------- the rules, asked as he drags ----------
function useFit(trade) {
  const key = JSON.stringify(trade);
  const [got, setGot] = useState({ key: null, data: null, error: null });
  useEffect(() => {
    let live = true;
    const id = setTimeout(() => {
      postJson('/api/preflight', JSON.parse(key))
        .then((data) => (live ? setGot({ key, data, error: null }) : null))
        .catch((e) => (live ? setGot({ key, data: null, error: e.message }) : null));
    }, 250);
    return () => {
      live = false;
      clearTimeout(id);
    };
  }, [key]);
  return { fit: useMemo(() => fit(got.data), [got.data]), error: got.key === key ? got.error : null, stale: got.key !== key };
}

// ---------- the lights ----------
function Lamps({ v, error, stale }) {
  if (error) {
    return (
      <p className="act-err" role="alert">
        {error}
      </p>
    );
  }
  if (!v) return <p className="empty-hint">Checking your rules…</p>;
  return (
    <div className={`id-fit${stale ? ' stale' : ''}`} data-testid="try-fit" data-state={v.state} aria-live="polite">
      <div className="id-fit-h">
        <span className={`chip ${v.tone}`}>{v.t}</span>
        <span className="id-lamps" role="list" aria-label="Checks">
          {v.lights.map((l) => (
            <span key={l.id} role="listitem" className={l.ok ? 'on' : 'off'} title={l.text}>
              <i />
              {l.name}
              <span className="sr">{l.ok ? ', fine' : ', look here'}</span>
            </span>
          ))}
        </span>
      </div>
      {v.loud.map((l) => (
        <p key={l.id}>
          <b>{l.name}.</b> {l.text}
        </p>
      ))}
    </div>
  );
}

// ---------- a year from now ----------
function YearBar({ row, amount }) {
  const y = inAYear(row, amount);
  if (!y) return <p className="empty-hint">The desk has not run the odds on this one.</p>;
  return (
    <div className="id-year" data-testid="try-year">
      <p>
        <b>{usd(amount)} a year from now</b>
        {row.up != null ? <small>{Math.round(row.up)} in 100 it is worth more than today</small> : null}
      </p>
      <div className="wi-track" aria-hidden="true">
        <span className="wi-bar" style={{ left: `${y.left}%`, width: `${y.width}%` }} />
        <span className="wi-mid" style={{ left: `${y.tick}%` }} />
        <span className="wi-goal" style={{ left: `${y.now}%` }}>
          <small>today</small>
        </span>
      </div>
      <ul className="id-ends">
        <li>
          Bad year <b data-testid="try-low">{usd(y.lo)}</b>
        </li>
        <li>
          Middle <b>{usd(y.mid)}</b>
        </li>
        <li>
          Great year <b>{usd(y.hi)}</b>
        </li>
      </ul>
    </div>
  );
}

// ---------- try it before he commits ----------
function Try({ row, amount, setAmount, account, setAccount, accounts, funding, setFunding, holds, ready, watched, onWatched }) {
  const { openConsole } = useConsole();
  const { reload } = useDeck();
  const v = useFit({ kind: 'buy', side: 'buy', symbol: row.symbol, amount_usd: amount, account, funding });
  const [step, setStep] = useState('look');
  const [why, setWhy] = useState('');
  const [note, setNote] = useState(null);
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);
  const input = useRef(null);
  useEffect(() => {
    if (step === 'why') input.current?.focus({ preventScroll: true });
  }, [step]);

  const add = async (thesis) => {
    setBusy(true);
    setErr(null);
    try {
      await postJson('/api/decisions', draftOf({ row, amount, account, funding, thesis }));
      setStep('done');
      reload?.();
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };
  const watch = async () => {
    setErr(null);
    try {
      await postJson('/api/engine/watchlist', { symbol: row.symbol });
      setNote(`The desk now watches ${row.symbol}.`);
      onWatched();
    } catch (e) {
      setErr(e.message);
    }
  };

  return (
    <div className="card id-try" data-testid="try" data-symbol={row.symbol}>
      <div className="id-try-h">
        <h2>{row.name}</h2>
        <button type="button" className="chip chip-btn" data-sym={row.symbol}>
          {row.symbol} chart
        </button>
      </div>
      <Slider testid="try-amount" name="Put in" value={amount} words={usd(amount)} min={AMOUNT.min} max={AMOUNT.max} step={AMOUNT.step} onChange={setAmount} />
      <div className="id-with">
        <Combo label="Pay with" options={FUNDING} value={funding} onChange={setFunding} />
        {accounts.length > 1 ? <Combo label="In" options={accounts} value={account} onChange={setAccount} /> : null}
        {funding === 'cash' ? <small className="muted">{ready > 0 ? `${usd(ready)} ready` : 'None ready today'}</small> : null}
      </div>
      <YearBar row={row} amount={amount} />
      <Lamps v={v.fit} error={v.error} stale={v.stale} />
      {holds ? (
        <p className="id-holds" data-testid="try-holds">
          <Icon name="flag" />
          {holds}
        </p>
      ) : null}
      {row.ceiling ? (
        <p className="id-ceil">
          {row.ceiling.under ? 'Under' : 'Over'} the most your plan would pay, {usd(row.ceiling.value, { cents: true })}.
        </p>
      ) : null}
      {step === 'done' ? (
        <div className="id-done" role="status" data-testid="try-done">
          <Icon name="check" />
          <p>
            <b>It is on Today.</b> Nothing is bought until you approve it and place it yourself.
          </p>
          <Link className="btn sm" to="/">
            Go to Today
          </Link>
        </div>
      ) : step === 'why' ? (
        <div className="dk-reason" data-testid="try-why">
          <label htmlFor="try-why">Why this one? You will thank yourself later.</label>
          <div className="dk-chips">
            {WHY.map((w) => (
              <button key={w} type="button" className="chip chip-btn" disabled={busy} onClick={() => add(w)}>
                {w}
              </button>
            ))}
          </div>
          <form
            className="id-why"
            onSubmit={(e) => {
              e.preventDefault();
              if (why.trim()) add(why);
            }}
          >
            <span className="field">
              <input id="try-why" ref={input} value={why} maxLength={300} placeholder="Or write your own" onChange={(e) => setWhy(e.target.value)} />
            </span>
            <button className="btn sm" type="submit" disabled={busy || !why.trim()}>
              Add it
            </button>
            <button className="btn sm ghost" type="button" onClick={() => setStep('look')}>
              Never mind
            </button>
          </form>
        </div>
      ) : (
        <div className="dk-acts">
          <button className="btn dk-go" type="button" data-testid="try-add" disabled={Boolean(v.error)} onClick={() => setStep('why')}>
            <Icon name="today" />
            Put it on Today
          </button>
          {watched ? (
            <span className="chip info">Watching</span>
          ) : (
            <button className="btn ghost" type="button" data-testid="try-watch" onClick={watch}>
              <Icon name="eye" />
              Just watch it
            </button>
          )}
          <button className="btn ghost" type="button" data-testid="try-dive" onClick={() => openConsole({ desk: 'research', symbol: row.symbol, question: `Deep dive on ${row.symbol}. Is it worth ${usd(amount)} now?` })}>
            <Icon name="telescope" />
            Look into it for me
          </button>
        </div>
      )}
      {note ? (
        <p className="act-note" role="status">
          <Icon name="check" />
          {note}
        </p>
      ) : null}
      {err ? (
        <p className="act-err" role="alert">
          {err}
        </p>
      ) : null}
    </div>
  );
}

// ---------- one name ----------
function Row({ row, on, sale, onPick }) {
  return (
    <li>
      <button type="button" className={`id-row${on ? ' on' : ''}`} aria-pressed={on} data-idea={row.symbol} onClick={onPick}>
        <span className="id-row-n">
          <b>{row.name}</b>
          {row.symbol === row.name ? null : <small>{row.symbol}</small>}
        </span>
        {sale ? <span className="chip ok">{sale}</span> : row.chip && !row.bar ? <span className={`chip ${row.chip.tone}`}>{row.chip.t}</span> : <span />}
        <span className="id-row-v">{row.bar ? <small>the one to beat</small> : row.beats == null ? <small>not run yet</small> : <b>{Math.round(row.beats)}</b>}</span>
      </button>
    </li>
  );
}

// ---------- the economy, in one line ----------
function Economy() {
  const api = useApi('/api/engine/economy', { every: 3600000 });
  const e = useMemo(() => economy(api.data), [api.data]);
  if (!e) return null;
  return (
    <details className="id-eco" data-testid="economy">
      <summary>
        <b>The economy</b>
        <span className={`chip ${e.tone}`}>{e.badge}</span>
        {e.odds != null ? <span className="muted">{e.odds} in 100 odds of a recession within a year</span> : null}
      </summary>
      <div className="id-eco-in">
        {e.line ? <p>{e.line}</p> : null}
        {e.note ? <p>{e.note}</p> : null}
        <ul data-testid="gauges">
          {e.rows.map((r) => (
            <li key={r.key} className={r.loud ? 'loud' : undefined}>
              <span>
                <b>{r.name}</b>
                {r.line ? <small>{r.line}</small> : null}
              </span>
              <strong>{r.value}</strong>
            </li>
          ))}
        </ul>
        {e.next.length ? (
          <p className="muted">
            Next: {e.next.map((n) => `${n.name} ${n.day}`).join(' · ')}
          </p>
        ) : null}
      </div>
    </details>
  );
}

// ---------- page ----------
export default function Ideas() {
  const api = useApi('/api/engine/strategy-board');
  const sales = useApi('/api/opportunities');
  const watch = useApi('/api/engine/watchlist');
  const { live, cash } = useLive();
  const v = useMemo(() => ideas(api.data), [api.data]);
  const sale = useMemo(() => onSale(sales.data), [sales.data]);
  const plan = useMemo(() => planHolds(sales.data), [sales.data]);
  const accounts = useMemo(() => [...new Set((live?.rows || []).map((r) => r.account))].map((a) => ({ v: a, t: accountLabel(a) })), [live]);
  const [extra, setExtra] = useState([]);
  const [picked, setPicked] = useState(null);
  const [set, setAmount] = useState(null);
  const [paid, setFunding] = useState(null);
  const [chosen, setChosen] = useState(null);
  const [typed, setTyped] = useState('');
  const [bad, setBad] = useState(false);
  const rows = useMemo(() => [...extra, ...(v?.rows || [])], [extra, v]);
  const sel = rows.find((r) => r.key === picked) || rows[0] || null;
  const funding = paid ?? (plan.starts ? 'deposit' : 'cash');
  const ready = spendable(sales.data, cash);
  const amount = set ?? startAt(ready);
  const account = chosen || accounts[0]?.v || 'individual';
  const watched = new Set((watch.data?.symbols || []).map((s) => s.symbol));

  const type = (e) => {
    e.preventDefault();
    const s = cleanSymbol(typed);
    setBad(!s);
    if (!s) return;
    const known = rows.find((r) => r.symbol === s);
    if (!known) setExtra((list) => [{ key: `mine:${s}`, symbol: s, name: s, bar: false, chip: { t: 'You added', tone: 'info' }, beats: null, up: null, range: null, price: null, ceiling: null, note: null }, ...list].slice(0, 5));
    setPicked(known ? known.key : `mine:${s}`);
    setTyped('');
  };

  return (
    <div className="fr">
      <header className="fr-head">
        <h1>Ideas</h1>
        <p>Pick a name, slide an amount, see what could happen.</p>
      </header>
      <form className="id-any" onSubmit={type}>
        <span className={`field${bad ? ' bad' : ''}`}>
          <input aria-label="Try any ticker" placeholder="Try any ticker" value={typed} maxLength={10} onChange={(e) => setTyped(e.target.value.toUpperCase())} data-testid="ideas-any" />
        </span>
        <button className="btn ghost" type="submit">
          Try it
        </button>
        {bad ? (
          <small className="muted" role="alert">
            Use a ticker, like FXAIX.
          </small>
        ) : null}
      </form>
      <Economy />
      {plan.starts && rows.length ? (
        <p className="id-starts" data-testid="ideas-starts">
          <Icon name="flag" />
          <span>
            <b>New money starts {plan.starts}.</b> Until then your steps on Today cover every buy, so play with these all you like.
          </span>
        </p>
      ) : null}
      {rows.length ? (
        <>
          <p className="id-cap">
            <span>Names, best odds first</span>
            <span>Times in 100 it beats the S&amp;P 500</span>
          </p>
          <ul className="id-list" data-testid="ideas" style={{ '--n': rows.length }}>
            {rows.map((r) => [
              <Row key={r.key} row={r} on={r === sel} sale={sale[r.symbol]} onPick={() => setPicked(r.key)} />,
              r === sel ? (
                <li key="try" className="id-side">
                  <Try key={r.key} row={r} amount={amount} setAmount={setAmount} account={account} setAccount={setChosen} accounts={accounts} funding={funding} setFunding={setFunding} holds={plan.why[r.symbol]} ready={ready} watched={watched.has(r.symbol)} onWatched={watch.reload} />
                </li>
              ) : null,
            ])}
          </ul>
          {v ? (
            <About label="Where these come from" testid="ideas-about">
              <p>{v.line}</p>
              {v.through ? <p>{v.through}.</p> : null}
              {v.disclosure ? <p>{v.disclosure}</p> : null}
              <p>
                <Link to="/strategies">The full board</Link> has every number behind this list.
              </p>
            </About>
          ) : null}
        </>
      ) : api.loading ? (
        <div className="card wi-wait" aria-hidden="true" />
      ) : (
        <section className="card fr-empty" data-testid="ideas-wait">
          <Icon name="ideas" />
          <h2>{api.error && api.error.status !== 404 ? 'The desk did not answer' : 'No ranked names yet'}</h2>
          <p>The list fills in after the nightly run. You can still try any ticker above.</p>
        </section>
      )}
    </div>
  );
}
