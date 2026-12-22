import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { WhyMovedDrawer } from '../agents/WhyMoved.jsx';
import { Icon } from '../components/Icon.jsx';
import { useLive } from '../live/context.js';
import { useApi } from '../lib/api.js';
import { useAsOf } from '../lib/asof.js';
import { board } from '../lib/board.js';
import { dayWords } from '../lib/charts.js';
import { AHEAD_SHOWN } from '../lib/deck.js';
import { pct, usd } from '../lib/format.js';
import { baseLine, crossing, goalWords, journey } from '../lib/journey.js';
import { useMetrics, val } from '../lib/metrics.js';
import { movesEvery } from '../lib/moves.js';
import { useWay } from '../lib/useWhatIf.js';
import { oneAge } from '../lib/house.js';
import { ageWords, points } from '../lib/whatif.js';
import { EmptyState } from '../start/EmptyState.jsx';
import { FIRST_RUN } from '../lib/start.js';
import { Deck } from '../today/Deck.jsx';
import { FlightPath } from '../today/FlightPath.jsx';
import { useDeck } from '../today/context.js';

// ---------- where he is on the way ----------
function useJourney(value) {
  const way = useWay();
  const known = way.target != null;
  const fallback = useApi(way.state === 'none' ? '/api/engine/fi-plan' : null);
  const target = known ? way.target : (fallback.data?.target ?? null);
  const age = known ? way.goalAge : (fallback.data?.goal_age ?? null);
  const { stops } = way;
  const j = useMemo(() => {
    const line = baseLine(fallback.data);
    return journey({ value, target, when: (at) => (known ? stops?.[at] : crossing(line, at)) });
  }, [value, target, known, stops, fallback.data]);
  return { j, target, age, way };
}

// ---------- coming up ----------
function Ahead({ rows, onEarly }) {
  const [all, setAll] = useState(false);
  const shown = all ? rows : rows.slice(0, AHEAD_SHOWN);
  return (
    <section className="card ahead" data-testid="ahead">
      <div className="card-head">
        <span className="tag sky">Coming up</span>
      </div>
      {rows.length ? (
        <div className="ahead-list">
          {shown.map((r) => (
            <details key={r.id} className="ahead-row" data-ahead={r.id}>
              <summary>
                <span className="ahead-day">
                  <small>{r.stamp.mon}</small>
                  <b>{r.stamp.day}</b>
                </span>
                <span className="ahead-t">{r.title}</span>
              </summary>
              <div className="ahead-more">
                {r.why ? <p>{r.why}</p> : null}
                {r.card ? (
                  <button className="btn sm ghost" type="button" onClick={() => onEarly(r.card)} data-testid="ahead-early">
                    <Icon name="bolt" />
                    Do it now
                  </button>
                ) : (
                  <p className="muted">The desk watches this one for you.</p>
                )}
              </div>
            </details>
          ))}
        </div>
      ) : (
        <p className="empty-hint">Nothing on the calendar for the next 90 days.</p>
      )}
      {rows.length > AHEAD_SHOWN ? (
        <button className="link ahead-all" type="button" onClick={() => setAll((v) => !v)} aria-expanded={all}>
          {all ? 'Show fewer' : `Show all ${rows.length}`}
        </button>
      ) : null}
    </section>
  );
}

// ---------- three ways on ----------
function Door({ to, icon, name, big, line }) {
  return (
    <Link className={`way w-${icon}`} to={to} data-door={icon}>
      <span className="way-ico">
        <Icon name={icon} />
      </span>
      <span className="way-t">
        <small>{name}</small>
        <b>{big}</b>
        <span>{line}</span>
      </span>
      <Icon name="right" />
    </Link>
  );
}

function whatIfDoor(way, target, age) {
  if (way.state !== 'ok') return { big: 'Move the sliders', line: 'See what gets you there sooner' };
  if (way.kind === 'plan') return { big: `${points(way.share)} in 100`, line: `futures make ${goalWords(target, ageWords(age))}` };
  return { big: way.age ? `Age ${oneAge(way.age)}` : 'Move the sliders', line: `for ${goalWords(target)} if nothing changes. Move it closer` };
}

function Doors({ way, target, age }) {
  const m = useMetrics('bm.excess');
  const spx = val(m.get('bm.excess', { scope: 'shadow', scopeId: 'sp500_shadow', window: 'YTD' }));
  const ideas = useApi('/api/engine/strategy-board');
  const top = useMemo(() => board(ideas.data)?.names?.find((r) => r.kind === 'name') || null, [ideas.data]);
  return (
    <nav className="ways" aria-label="Go further">
      <Door to="/money" icon="money" name="Money" big={spx == null ? 'What you own' : usd(spx, { sign: true })} line={spx == null ? 'Every holding, tap to look closer' : 'against the S&P 500 this year'} />
      <Door to="/what-if" icon="whatif" name="What if" {...whatIfDoor(way, target, age)} />
      <Door to="/ideas" icon="ideas" name="Ideas" big={top ? top.name.replace(/\s*\(.*\)$/, '') : 'Names worth a look'} line={top ? 'leads the list. Try an amount' : 'Try an amount before you buy'} />
    </nav>
  );
}

// ---------- page ----------
export default function Today() {
  const ctx = useLive();
  const clock = useAsOf();
  const { ahead } = useDeck();
  const [early, setEarly] = useState(null);
  const [why, setWhy] = useState(false);
  const live = ctx.live;
  const head = clock?.headline || (live ? { value: live.value, change: live.day_change, pct: live.day_change_pct, when: 'today' } : null);
  const has = Boolean(live?.rows?.length);
  const { j, target, age, way } = useJourney(has ? head?.value : null);
  const moves = useApi('/api/agents/moves', { every: movesEvery });
  const day = clock?.shown || live?.day || null;
  const goal = target && age ? ` ${goalWords(target, ageWords(age)).replace(/^\S+ /, '')}` : '';

  return (
    <div className="today">
      <section className="card hello" data-testid="hello">
        <div className="hello-t">
          <h1>Today</h1>
          <small className="hello-day">{day ? dayWords(day) : 'Checking the desk…'}</small>
          {has ? (
            <>
              <b className="hello-v" data-testid="today-value">
                {usd(head.value)}
              </b>
              {head.change != null ? (
                <button type="button" className={`hello-c ${head.change >= 0 ? 'up' : 'dn'}`} onClick={() => setWhy(true)} data-testid="today-change">
                  {usd(head.change, { sign: true })}
                  {head.pct != null ? ` (${pct(head.pct / 100, 2, true)})` : ''} {head.when}
                  <span>Why?</span>
                </button>
              ) : null}
            </>
          ) : null}
        </div>
        {j ? (
          <FlightPath j={j} goal={goal} waiting={way.state === 'loading' || way.state === 'counting'} />
        ) : has || ctx.loading ? (
          <div className="fpath wait" aria-hidden="true" />
        ) : ctx.error && !live ? (
          <div className="hello-off" role="alert">
            <p>
              <b>The desk API didn&apos;t answer.</b> Your value comes back as soon as it does.
            </p>
            <button className="btn sm" type="button" onClick={ctx.reload}>
              <Icon name="swap" />
              Retry
            </button>
          </div>
        ) : (
          <EmptyState k="bridge.value" icon="bridge" title="No holdings to show yet" why="They arrive with the first account pull and the numbers that follow it." action={FIRST_RUN} />
        )}
      </section>
      <div className="today-main">
        <Deck early={early} onBack={() => setEarly(null)} />
        <div className="today-side">
          <Ahead
            rows={ahead}
            onEarly={(card) => {
              setEarly(card);
              document.querySelector('[data-testid="deck"]')?.scrollIntoView({ block: 'center', behavior: 'smooth' });
            }}
          />
          <Doors way={way} target={target} age={age} />
        </div>
      </div>
      <WhyMovedDrawer open={why} onClose={() => setWhy(false)} api={moves} />
    </div>
  );
}
