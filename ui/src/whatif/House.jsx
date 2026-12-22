import { useCallback, useMemo, useState } from 'react';
import { About } from '../components/About.jsx';
import { Combo } from '../components/Combo.jsx';
import { Icon } from '../components/Icon.jsx';
import { shortUsd } from '../lib/fi.js';
import { count, usd } from '../lib/format.js';
import { HELD_LIVES, KEEP_MAX, LIVES, POLICIES, ageText, ask, caseOf, facts, gap, gapWords, grid, label, lastMonth, movesWords, points, pushes, reach, readKept, same, setSpend, withCase, writeKept } from '../lib/house.js';
import { useWidth } from '../lib/useWidth.js';
import { useAnswer, useAnswers } from '../lib/useWhatIf.js';
import { ageWords } from '../lib/whatif.js';
import { Course } from './Course.jsx';
import { Happens } from './Happens.jsx';
import { Landing } from './Landing.jsx';
import { Slider } from './Slider.jsx';

const OWN = 'own';
const WIDE = 960;
const whole = (v) => Math.round(v * 100);

// ---------- the answer in one line ----------
function Verdict({ m, a, now, levers, atNow, stale, onReset }) {
  const sooner = now ? gap(now.mid, a.mid) : 0;
  const words = gapWords(sooner);
  return (
    <section className="wi-sum card" data-testid="whatif-answer" data-share={points(a.share)} data-ready={stale ? 'no' : 'yes'}>
      <b className="wi-n" data-testid="whatif-n">
        {ageText(m, a.mid)}
      </b>
      <p>
        <span>Most likely age</span>
        <strong>for {shortUsd(levers.over.goal)}</strong>
        <small data-testid="whatif-odds">
          {points(a.share)} in 100 by {ageWords(levers.goalAge)}
          <span>, {points(a.share + a.near)} by {ageWords(levers.goalAge + 2)}</span>
        </small>
      </p>
      {atNow ? (
        <span className="chip info">If nothing changes</span>
      ) : (
        <span className="wi-gap">
          <span className={`chip ${words ? (sooner > 0 ? 'ok' : 'watch') : ''}`} data-testid="whatif-gap">
            {words ? `${words} ${sooner > 0 ? 'sooner' : 'later'}` : 'About the same'}
          </span>
          <button className="link" type="button" onClick={onReset} data-testid="whatif-reset">
            Start over
          </button>
        </span>
      )}
    </section>
  );
}

function Facts({ m, levers, a }) {
  return (
    <dl className="wi-facts" data-testid="whatif-facts">
      {facts(m, levers, a).map((f) => (
        <div key={f.key} data-fact={f.key}>
          <dt>{f.name}</dt>
          <dd>{f.value}</dd>
          <small>{f.more}</small>
        </div>
      ))}
    </dl>
  );
}

// ---------- what helps most ----------
function Helps({ m, levers, onTry }) {
  const list = useMemo(() => pushes(m, levers), [m, levers]);
  const { by, done } = useAnswers(m, [{ id: 'now', ...ask(m, levers) }, ...list.map((p) => ({ id: p.key, ...ask(m, p.to) }))], { rank: 2, delay: 300 });
  const rows = list
    .filter((p) => by.now && by[p.key])
    .map((p) => ({ ...p, gain: gap(by.now.mid, by[p.key].mid) }))
    .filter((p) => p.gain > 0)
    .sort((x, y) => y.gain - x.gain)
    .slice(0, 4);
  if (done && !rows.length) return null;
  return (
    <section className={`card wi-helps${done ? '' : ' stale'}`} data-testid="whatif-helps" data-ready={done ? 'yes' : 'no'}>
      <div className="card-head">
        <span className="tag mint">What gets you there sooner</span>
      </div>
      <ul>
        {(done ? rows : []).map((p) => (
          <li key={p.key}>
            <span>{p.text}</span>
            <b>{gapWords(p.gain)}</b>
            <button className="btn sm ghost" type="button" data-try={p.key} onClick={() => onTry(p.to)}>
              Try it
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

// ---------- each way to spend against each way to earn ----------
function Level({ s }) {
  return (
    <>
      <b>{usd(s.over.spend_level)}</b>
      <small>{s.name}</small>
    </>
  );
}

function Grid({ m, levers, kept, onLoad, onKeep, onDrop }) {
  const [ref, width] = useWidth(globalThis.innerWidth || 600);
  const rows = useMemo(() => grid(m, levers), [m, levers]);
  const asks = [...rows.flatMap((r) => r.cells.map((c) => ({ id: `${r.key}|${c.key}`, ...ask(m, c.levers) }))), ...kept.map((k) => ({ id: k.id, ...ask(m, k.levers) }))];
  const { by, stale } = useAnswers(m, asks, { rank: 3, delay: 500 });
  const plain = useMemo(() => grid(m, m.base).flatMap((r) => r.cells), [m]);
  const known = [...kept, ...plain].some((k) => same(k.levers, levers));
  const wide = width >= WIDE;
  const shade = (a) => (a?.mid ? Math.round(6 + 44 * Math.min(1, Math.max(0, 1 - (a.mid.age - levers.goalAge) / 8))) : 0);
  const cell = (r, c) => {
    const a = by[`${r.key}|${c.key}`];
    const on = same(c.levers, levers);
    return (
      <td key={`${r.key}|${c.key}`}>
        <button type="button" className={on ? 'on' : ''} style={{ '--t': `${shade(a)}%` }} data-pay={r.key} data-spend={c.key} aria-pressed={on} aria-label={`${r.name}, ${c.name}: ${a ? `age ${ageText(m, a.mid)}` : 'working it out'}`} onClick={() => onLoad(c.levers)}>
          {a ? ageText(m, a.mid) : <span className="wi-dot3" />}
        </button>
      </td>
    );
  };
  return (
    <section className="card wi-compare" data-testid="whatif-compare" data-ready={asks.every((q) => by[q.id]) && !stale ? 'yes' : 'no'}>
      <div className="card-head">
        <span className="tag lilac">Pick a life</span>
        {known ? null : (
          <button className="btn sm" type="button" onClick={onKeep} disabled={kept.length >= KEEP_MAX} data-testid="whatif-keep">
            <Icon name="pin" />
            {kept.length >= KEEP_MAX ? 'List is full' : 'Keep this one'}
          </button>
        )}
      </div>
      {rows.length && m.spending.length ? (
        <div className="wi-scroll" ref={ref}>
          <table className={`wi-grid${stale ? ' stale' : ''}${wide ? ' wide' : ''}`}>
            <caption className="sr">The most likely age for each way to spend and earn</caption>
            <thead>
              <tr>
                <th scope="col">Spend a month</th>
                {wide
                  ? rows.map((r) => (
                      <th key={r.key} scope="col">
                        {r.name}
                      </th>
                    ))
                  : m.spending.map((s) => (
                      <th key={s.key} scope="col">
                        <Level s={s} />
                      </th>
                    ))}
              </tr>
            </thead>
            <tbody>
              {wide
                ? m.spending.map((s, i) => (
                    <tr key={s.key}>
                      <th scope="row">
                        <Level s={s} />
                      </th>
                      {rows.map((r) => cell(r, r.cells[i]))}
                    </tr>
                  ))
                : rows.map((r) => (
                    <tr key={r.key}>
                      <th scope="row">{r.name}</th>
                      {r.cells.map((c) => cell(r, c))}
                    </tr>
                  ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {kept.length ? (
        <ul className="wi-kept">
          {kept.map((k) => {
            const on = same(k.levers, levers);
            return (
              <li key={k.id} className={on ? 'on' : ''}>
                <button type="button" className="wi-row two" onClick={() => onLoad(k.levers)} aria-pressed={on}>
                  <span className="wi-row-n">{label(m, k.levers)}</span>
                  <b>{by[k.id] ? ageText(m, by[k.id].mid) : <span className="wi-dot3" />}</b>
                </button>
                <button type="button" className="icon-btn sm" aria-label={`Remove ${label(m, k.levers)}`} onClick={() => onDrop(k.id)}>
                  <Icon name="x" />
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
      <p className="empty-hint">The most likely age for each mix. Tap one to load it.</p>
    </section>
  );
}

// ---------- the levers ----------
function Levers({ m, levers, a, markets, change, onHold, onLoad }) {
  const far = useMemo(() => reach(m), [m]);
  const o = levers.over;
  const b = m.base.over;
  const put = (over) => change({ over: { ...o, ...over } });
  const earn = caseOf(m, levers, 'income');
  const back = (value, base, words) => (value === base ? [] : [{ name: 'now', at: base, words }]);
  const share = (key, k, name, words = (v) => `${v}%`) => <Slider testid={`lever-${key}`} name={name} value={whole(o[k])} words={words(whole(o[k]))} {...far[key]} marks={back(whole(o[k]), whole(b[k]), words(whole(b[k])))} onChange={(v) => put({ [k]: v / 100 })} onHold={onHold} />;
  const pays = [...m.income.map((c) => ({ v: c.key, t: c.name })), ...(earn ? [] : [{ v: OWN, t: 'Your own mix', off: true }])];
  return (
    <section className="card wi-levers" data-testid="whatif-levers">
      <h2>If you do this</h2>
      <Slider testid="lever-spend" name="Spend each month, besides rent" value={o.spend_level} words={usd(o.spend_level)} {...far.spend} marks={back(o.spend_level, b.spend_level, usd(b.spend_level))} onChange={(v) => onLoad(setSpend(m, levers, v))} onHold={onHold} />
      {o.policy === 2 ? null : <Slider testid="lever-transfer" name={o.policy === 0 ? 'Invest each month' : 'Invest each month, up to'} value={o.transfer} words={usd(o.transfer)} {...far.transfer} marks={back(o.transfer, b.transfer, usd(b.transfer))} onChange={(v) => put({ transfer: v })} onHold={onHold} />}
      <div className="wi-pick" data-testid="lever-policy">
        <span>When to invest</span>
        <Combo label="When to invest" options={POLICIES} value={o.policy} onChange={(v) => put({ policy: v })} />
      </div>
      {o.policy === 1 && a && a.sent < o.transfer * 0.95 ? (
        <p className="empty-hint" data-testid="whatif-room">
          About {usd(Math.round(a.sent / 10) * 10)} a month gets through at this spending.
        </p>
      ) : null}
      <div className="wi-pay">
        <div className="wi-pick" data-testid="lever-pay">
          <h2>Your pay</h2>
          {m.income.length ? <Combo label="How your pay grows" options={pays} value={earn?.key || OWN} onChange={(k) => onLoad(withCase(m, levers, m.income.find((c) => c.key === k), 'income'))} /> : null}
        </div>
        {o.raise_mode === 0 ? (
          share('raise', 'raise_fixed', 'Raise each year')
        ) : (
          <>
            {share('moves', 'move_rate', 'Change jobs', (v) => movesWords(v / 100))}
            {share('lift', 'move_raise', 'Raise at each move', (v) => `+${v}%`)}
          </>
        )}
      </div>
      <details className="wi-more" data-testid="whatif-more">
        <summary>
          <b>Goal and market</b>
          <small>
            {shortUsd(o.goal)} by {ageWords(levers.goalAge)} · {Math.round(o.real_ret * 1000) / 10}% a year
          </small>
        </summary>
        <Slider testid="lever-goal" name="The goal" value={o.goal} words={shortUsd(o.goal)} {...far.goal} marks={back(o.goal, b.goal, shortUsd(b.goal))} onChange={(v) => put({ goal: v })} onHold={onHold} />
        <Slider testid="lever-goalAge" name="By age" value={levers.goalAge} words={ageWords(levers.goalAge)} {...far.goalAge} marks={back(levers.goalAge, m.base.goalAge, ageWords(m.base.goalAge))} onChange={(v) => change({ goalAge: v })} onHold={onHold} />
        <Slider testid="lever-real" name="Stocks return, after inflation" value={Math.round(o.real_ret * 1000) / 10} words={`${Math.round(o.real_ret * 1000) / 10}% a year`} {...far.real} marks={markets.map((c) => ({ name: c.name, at: c.real, words: `${c.real}% a year` }))} onChange={(v) => put({ real_ret: v / 100 })} onHold={onHold} />
        {share('saved', 'save_share', 'Invest this much of each raise')}
      </details>
      <Happens once kinds={m.kinds} from={m.from} first={0} most={lastMonth(m, levers)} events={levers.events} onChange={(events) => change({ events })} onHold={onHold} />
    </section>
  );
}

// ---------- the page on his own numbers ----------
export function HousePlay({ m, markets }) {
  const [moved, setMoved] = useState(null);
  const [held, setHeld] = useState(false);
  const [kept, setKept] = useState(() => readKept(m));
  const levers = moved || m.base;
  const lives = held ? HELD_LIVES : LIVES;
  const { a, error, stale } = useAnswer(m, ask(m, levers), { count: lives });
  const { a: now } = useAnswer(m, ask(m, m.base), { count: lives, rank: 1 });
  const [rest, setRest] = useState(levers);
  if (!held && rest !== levers) setRest(levers);
  const change = useCallback((next) => setMoved((was) => ({ ...(was || m.base), ...next })), [m]);
  const save = (next) => {
    setKept(next);
    writeKept(next);
  };
  return (
    <div className="wi" data-testid="whatif" data-kind="household" data-held={held ? 'yes' : 'no'}>
      <div className="wi-l">
        <Levers m={m} levers={levers} a={a} markets={markets} change={change} onHold={setHeld} onLoad={setMoved} />
        {a ? <Helps m={m} levers={rest} onTry={setMoved} /> : null}
      </div>
      <div className="wi-r">
        {a ? (
          <>
            <Verdict m={m} a={a} now={now} stale={stale} levers={levers} atNow={same(levers, m.base)} onReset={() => setMoved(null)} />
            <section className="card wi-out">
              <Landing m={m} a={a} goalAge={levers.goalAge} />
              <Facts m={m} levers={levers} a={a} />
              <Course m={m} a={a} target={levers.over.goal} goalAge={levers.goalAge} />
              <About label="How this is worked out" testid="whatif-about">
                <p>
                  {count(LIVES)} lives, month by month: your pay after tax, raises, job moves and gaps, rent, spending, the card and what you own. Markets are random twelve-month stretches of real history{m.span.length === 2 ? `, ${m.span[0]} to ${m.span[1]}` : ''}, shifted to the return you set.
                </p>
                <p data-testid="whatif-prices">Prices, rent and your spending rise about {m.inflation}% a year. The goal is in the dollars of the day you reach it. A future counts from the first month it touches the goal, so the middle line crosses a little later.</p>
                <p>How often you change jobs is a guess, not a measurement. It shows what could happen, not what will.</p>
              </About>
              {m.note ? <p className="empty-hint">{m.note}</p> : null}
            </section>
          </>
        ) : error ? (
          <section className="card fr-empty" role="alert">
            <Icon name="whatif" />
            <h2>The simulator stopped</h2>
            <p>Reload the page to start it again.</p>
          </section>
        ) : (
          <div className="card wi-wait" aria-hidden="true" />
        )}
      </div>
      {a ? <Grid m={m} levers={rest} kept={kept} onLoad={setMoved} onKeep={() => save([...kept, { id: `k${Date.now()}`, levers }].slice(-KEEP_MAX))} onDrop={(id) => save(kept.filter((k) => k.id !== id))} /> : null}
    </div>
  );
}
