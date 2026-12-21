import { useCallback, useDeferredValue, useEffect, useMemo, useState } from 'react';
import { About } from '../components/About.jsx';
import { Icon } from '../components/Icon.jsx';
import { LineChart } from '../components/LineChart.jsx';
import { monthYear, shortUsd } from '../lib/fi.js';
import { count, usd } from '../lib/format.js';
import { useWhatIf } from '../lib/useWhatIf.js';
import { EVENTS, KEEP_MAX, PATHS, SLOW_MS, ageWords, answer, brief, dots, gainOf, label, lastMonth, monthAt, monthsBetween, newEvent, points, pushes, reach, readKept, realRaise, same, sizeWords, writeKept } from '../lib/whatif.js';
import { Slider } from '../whatif/Slider.jsx';

const DOT_WORD = { on: 'On time', near: 'Within 2 years', late: 'Later' };
const EVENT_ICON = { jump: 'send', crash: 'bolt', gap: 'snooze', cost: 'coin', bonus: 'star' };

// ---------- the answer in one line ----------
function Verdict({ a, levers, plan, atPlan, onReset }) {
  const n = points(a.share);
  const gap = n - plan;
  return (
    <section className="wi-sum card" data-testid="whatif-answer" data-share={n}>
      <b className="wi-n" data-testid="whatif-n">
        {n}
      </b>
      <p>
        <span>of 100 futures reach</span>
        <strong>
          {shortUsd(levers.target)} by {ageWords(levers.goalAge)}
        </strong>
      </p>
      {atPlan ? (
        <span className="chip info">Your plan</span>
      ) : (
        <span className="wi-gap">
          <span className={`chip ${gap > 0 ? 'ok' : gap < 0 ? 'watch' : ''}`} data-testid="whatif-gap">
            {gap > 0 ? `+${gap}` : gap < 0 ? `−${Math.abs(gap)}` : 'Same'} {gap ? 'against your plan' : 'as your plan'}
          </span>
          <button className="link" type="button" onClick={onReset} data-testid="whatif-reset">
            Back to my plan
          </button>
        </span>
      )}
    </section>
  );
}

// ---------- a hundred futures ----------
function Dots({ a }) {
  const list = dots(a);
  const by = (k) => list.filter((d) => d === k).length;
  return (
    <div className="wi-dots-w">
      <div className="wi-dots" role="img" aria-label={`${by('on')} of 100 futures are on time, ${by('near')} within two years after, ${by('late')} later`}>
        {list.map((d, i) => (
          <i key={i} className={d} />
        ))}
      </div>
      <ul className="wi-key">
        {['on', 'near', 'late'].map((k) => (
          <li key={k}>
            <i className={k} />
            {DOT_WORD[k]} <b>{by(k)}</b>
          </li>
        ))}
      </ul>
    </div>
  );
}

// ---------- when he gets there ----------
function Arrival({ a, levers }) {
  const lo = a.early?.age;
  const mid = a.mid?.age;
  const hi = a.late?.age ?? null;
  if (mid == null) return <p className="empty-hint">Most of these futures do not get there within 25 years.</p>;
  const end = hi ?? mid + 6;
  const from = Math.floor(Math.min(lo ?? mid, levers.goalAge) - 1.5);
  const to = Math.ceil(Math.max(end, levers.goalAge) + 1.5);
  const X = (v) => `${((v - from) / (to - from)) * 100}%`;
  return (
    <div className="wi-arrive" data-testid="whatif-arrival">
      <p>
        Most likely age <b>{ageWords(mid)}</b>
        <small>
          half land between {ageWords(lo ?? mid)} and {hi == null ? 'past 25 years' : ageWords(hi)}
        </small>
      </p>
      <div className="wi-track" aria-hidden="true">
        <span className="wi-bar" style={{ left: X(lo ?? mid), width: `calc(${X(end)} - ${X(lo ?? mid)})` }} />
        <span className="wi-mid" style={{ left: X(mid) }} />
        <span className="wi-goal" style={{ left: X(levers.goalAge) }}>
          <small>goal</small>
        </span>
      </div>
    </div>
  );
}

function Paths({ a, m, levers }) {
  const x = [m.from, ...a.lines.map((l) => l.date)];
  const pick = (k) => [m.start, ...a.lines.map((l) => l[k])];
  const goalDay = monthAt(m.from, lastMonth(m, levers) - 36);
  const g = x.findIndex((d) => d >= goalDay);
  const ticks = (days, narrow) => {
    const every = narrow ? 4 : 2;
    const seen = new Set();
    return days
      .map((d, i) => ({ i, y: Number(d.slice(0, 4)) }))
      .filter((t) => t.i > 0 && (t.y - Number(days[0].slice(0, 4))) % every === 0 && !seen.has(t.y) && seen.add(t.y))
      .map((t) => ({ i: t.i, label: String(t.y) }));
  };
  return (
    <LineChart
      label="Balance over time in a lucky, a middle and an unlucky future"
      height={210}
      x={x}
      series={[
        { name: 'Lucky 1 in 10', short: 'Lucky', color: 'var(--s5)', values: pick('p90'), dash: true },
        { name: 'Middle', color: 'var(--s1)', values: pick('p50'), width: 3 },
        { name: 'Unlucky 1 in 10', short: 'Unlucky', color: 'var(--s4)', values: pick('p10'), dash: true },
      ]}
      refs={[{ y: levers.target, label: shortUsd(levers.target), start: true }]}
      vrefs={g > 0 ? [{ i: g, label: `Age ${ageWords(levers.goalAge)}` }] : []}
      ticksX={ticks}
      tipHeadFmt={(d) => monthYear(d)}
      fmtY={shortUsd}
      fmtTip={(v) => usd(v)}
      endLabels
    />
  );
}

// ---------- things that can happen ----------
function Happens({ m, levers, set, hold }) {
  const kinds = Object.keys(EVENTS).filter((k) => k !== 'jump' || m.pay.gross);
  const most = lastMonth(m, levers);
  const change = (i, next) => set({ events: levers.events.map((e, k) => (k === i ? { ...e, ...next } : e)) });
  return (
    <div className="wi-happens">
      <h2>Then something happens</h2>
      {levers.events.map((e, i) => {
        const k = EVENTS[e.kind];
        const at = Math.min(most, Math.max(1, monthsBetween(m.from, e.on)));
        return (
          <div className="wi-event" key={`${e.kind}-${i}`} data-event={e.kind}>
            <header>
              <Icon name={EVENT_ICON[e.kind]} />
              <b>{k.name}</b>
              <button type="button" className="icon-btn sm" aria-label={`Take out: ${k.name}`} onClick={() => set({ events: levers.events.filter((_, x) => x !== i) })}>
                <Icon name="x" />
              </button>
            </header>
            <Slider small name="How big" value={e.size} words={sizeWords(e)} min={k.min} max={k.max} step={k.step} onChange={(size) => change(i, { size })} onHold={hold} />
            <Slider small name="When" value={at} words={monthYear(e.on)} min={1} max={most} step={1} onChange={(n) => change(i, { on: monthAt(m.from, n) })} onHold={hold} />
          </div>
        );
      })}
      <div className="wi-add">
        {kinds.map((k) => (
          <button key={k} type="button" className="chip chip-btn" data-add={k} disabled={levers.events.length >= 6} onClick={() => set({ events: [...levers.events, newEvent(k, m.from)] })}>
            <Icon name="plus" />
            {EVENTS[k].name}
          </button>
        ))}
      </div>
    </div>
  );
}

// ---------- what helps most ----------
function useHelps(m, engine, levers) {
  const key = JSON.stringify(levers);
  const [got, setGot] = useState({ key: null, rows: [] });
  useEffect(() => {
    const now = JSON.parse(key);
    const list = pushes(m, now);
    const rows = [];
    let id = null;
    const step = () => {
      const push = list[rows.length];
      rows.push({ ...push, gain: gainOf(m, now, engine, push) });
      if (rows.length < list.length) id = setTimeout(step, 0);
      else setGot({ key, rows: rows.filter((r) => r.gain > 0).sort((a, b) => b.gain - a.gain).slice(0, 4) });
    };
    id = setTimeout(step, 80);
    return () => clearTimeout(id);
  }, [key, m, engine]);
  return { list: got.rows, stale: got.key !== key, first: got.key == null };
}

function Helps({ m, engine, levers, onTry }) {
  const { list, stale, first } = useHelps(m, engine, levers);
  if (!list.length && !first) return null;
  return (
    <section className={`card wi-helps${stale ? ' stale' : ''}`} data-testid="whatif-helps" data-ready={stale ? 'no' : 'yes'}>
      <div className="card-head">
        <span className="tag mint">What helps most</span>
      </div>
      <ul>
        {list.map((n) => (
          <li key={n.key}>
            <span>{n.text}</span>
            <b>+{n.gain}</b>
            <button className="btn sm ghost" type="button" data-try={n.key} disabled={stale} onClick={() => onTry(n.to)}>
              Try it
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

// ---------- side by side ----------
function Compare({ m, engine, levers, kept, onLoad, onKeep, onDrop }) {
  const rows = useMemo(
    () =>
      [...m.presets.map((p) => ({ id: p.key, name: p.name, levers: p.levers, mine: false })), ...kept.map((k) => ({ ...k, name: label(k.levers, m.base), mine: true }))].map((r) => {
        const b = brief(m, r.levers, engine);
        return { ...r, n: points(b.share), mid: b.mid };
      }),
    [m, engine, kept],
  );
  const known = rows.some((r) => same(r.levers, levers));
  return (
    <section className="card wi-compare" data-testid="whatif-compare">
      <div className="card-head">
        <span className="tag lilac">Side by side</span>
        <button className="btn sm" type="button" onClick={onKeep} disabled={known || kept.length >= KEEP_MAX} data-testid="whatif-keep">
          <Icon name="pin" />
          {known ? 'Already here' : kept.length >= KEEP_MAX ? 'List is full' : 'Keep this one'}
        </button>
      </div>
      <ul>
        {rows.map((r) => (
          <li key={r.id} data-row={r.id} className={same(r.levers, levers) ? 'on' : ''}>
            <button type="button" className="wi-row" onClick={() => onLoad(r.levers)} aria-pressed={same(r.levers, levers)}>
              <span className="wi-row-n">{r.name}</span>
              <span className="wi-row-bar" aria-hidden="true">
                <i style={{ width: `${r.n}%` }} />
              </span>
              <b>{r.n}</b>
              <small>{r.mid ? monthYear(r.mid) : 'Not in view'}</small>
            </button>
            {r.mine ? (
              <button type="button" className="icon-btn sm" aria-label={`Remove ${r.name}`} onClick={() => onDrop(r.id)}>
                <Icon name="x" />
              </button>
            ) : null}
          </li>
        ))}
      </ul>
      <p className="empty-hint">Futures out of 100 that arrive on time, and the most likely month. Tap one to load it.</p>
    </section>
  );
}

// ---------- the page, once the numbers are in ----------
function Play({ m, engine }) {
  const [moved, setMoved] = useState(null);
  const [held, setHeld] = useState(false);
  const [kept, setKept] = useState(() => readKept());
  const levers = moved || m.base;
  const calm = useDeferredValue(levers);
  const fast = useDeferredValue(held);
  const a = useMemo(() => answer(m, calm, engine, { fast: fast && engine.ms > SLOW_MS }), [m, calm, engine, fast]);
  const plan = useMemo(() => points(brief(m, m.base, engine).share), [m, engine]);
  const settled = useDeferredValue(held ? null : levers) || calm;
  const far = useMemo(() => reach(m), [m]);
  const atPlan = same(levers, m.base);
  const set = useCallback((next) => setMoved((was) => ({ ...(was || m.base), ...next })), [m]);
  const keep = () => {
    const next = [...kept, { id: `k${Date.now()}`, levers }].slice(-KEEP_MAX);
    setKept(next);
    writeKept(next);
  };
  const drop = (id) => {
    const next = kept.filter((k) => k.id !== id);
    setKept(next);
    writeKept(next);
  };
  const lever = (key, name, words, more = {}) => <Slider testid={`lever-${key}`} name={name} value={levers[key]} words={words} {...far[key]} marks={same({ ...levers, [key]: m.base[key] }, levers) ? [] : [{ name: 'plan', at: m.base[key], words: 'your plan' }]} onChange={(v) => set({ [key]: v })} onHold={setHeld} {...more} />;

  return (
    <div className="wi" data-testid="whatif" data-held={held ? 'yes' : 'no'}>
      <div className="wi-l">
        <section className="card wi-levers" data-testid="whatif-levers">
          <h2>If you do this</h2>
          {lever('monthly', 'Invest each month', usd(levers.monthly))}
          {m.pay.gross ? lever('raise', 'Raise each year', `${levers.raise}%`) : null}
          {m.pay.gross ? lever('saved', 'Invest this much of each raise', `${levers.saved}%`) : null}
          <details className="wi-more" data-testid="whatif-more">
            <summary>
              <b>Goal and market</b>
              <small>
                {shortUsd(levers.target)} by {ageWords(levers.goalAge)} · {levers.stocks}% stocks · {levers.real}% a year
              </small>
            </summary>
            {lever('target', 'The goal', shortUsd(levers.target))}
            {lever('goalAge', 'By age', ageWords(levers.goalAge))}
            {lever('stocks', 'Kept in stocks', `${levers.stocks}%`)}
            {lever('real', 'Stocks return, after inflation', `${levers.real}% a year`, { marks: m.cases.map((c) => ({ name: c.name, at: c.real, words: `${c.real}% a year` })) })}
          </details>
          <Happens m={m} levers={levers} set={set} hold={setHeld} />
        </section>
        <Helps m={m} engine={engine} levers={settled} onTry={setMoved} />
      </div>
      <div className="wi-r">
        <Verdict a={a} levers={calm} plan={plan} atPlan={atPlan} onReset={() => setMoved(null)} />
        <section className="card wi-out">
          <div className="wi-two">
            <Dots a={a} />
            <Arrival a={a} levers={calm} />
          </div>
          <Paths a={a} m={m} levers={calm} />
          <About label="How this is worked out" testid="whatif-about">
            <p>
              {count(PATHS)} futures, each built from random twelve-month stretches of real market history{m.span.length === 2 ? `, ${m.span[0]} to ${m.span[1]}` : ''}, shifted to the return you set. The goal is in the dollars of that day.
            </p>
            <p data-testid="whatif-prices">
              Prices rise {m.inflation}% a year here, and your monthly amount rises with them.{m.pay.gross && levers.raise ? ` Raises are before inflation, so ${levers.raise}% is ${realRaise(levers.raise, m.inflation)}% after it.` : ''}
            </p>
            <p>It starts from {usd(m.start)}. It shows what could happen, not what will.</p>
          </About>
        </section>
        <Compare m={m} engine={engine} levers={levers} kept={kept} onLoad={setMoved} onKeep={keep} onDrop={drop} />
      </div>
    </div>
  );
}

// ---------- page ----------
export default function WhatIf() {
  const { m, engine, loading, error, reload } = useWhatIf();
  return (
    <div className="fr">
      <header className="fr-head">
        <h1>What if</h1>
        <p>Move anything. The odds move with you.</p>
      </header>
      {engine ? (
        <Play m={m} engine={engine} />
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
