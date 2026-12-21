import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Icon } from '../components/Icon.jsx';
import { usd } from '../lib/format.js';
import { curve, curvePath } from '../lib/journey.js';

const PLANETS = [
  { fill: 'var(--mint)', band: 'var(--teal)' },
  { fill: 'var(--sky)', band: 'var(--sky-ink)', ring: true },
  { fill: 'var(--mustard)', band: 'var(--mustard-ink)' },
  { fill: 'var(--lilac)', band: 'var(--s3)', ring: true },
  { fill: 'var(--coral)', band: 'var(--coral-ink)', ring: true },
];

// ---------- one stop ----------
function Planet({ look, done }) {
  return (
    <svg viewBox="0 0 60 60" aria-hidden="true">
      <circle cx="30" cy="30" r="17" fill={look.fill} stroke="var(--ink)" strokeWidth="2.2" />
      <path d="M15 26c6 3 23 3 30 0M16 36c7 2 21 2 28 0" fill="none" stroke={look.band} strokeWidth="2.4" strokeLinecap="round" opacity=".75" />
      {look.ring ? <path d="M8 38C3 44 14 42 30 33S59 15 52 21" fill="none" stroke="var(--ink)" strokeWidth="2.6" strokeLinecap="round" /> : null}
      {done ? (
        <g>
          <circle cx="44" cy="16" r="10" fill="var(--ok)" />
          <path d="M39.5 16l3 3 5.5-6" fill="none" stroke="var(--card)" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
        </g>
      ) : null}
    </svg>
  );
}

function Rocket() {
  return (
    <svg viewBox="0 0 60 60" aria-hidden="true">
      <path className="fp-flame" d="M26 45c0 7 4 12 4 12s4-5 4-12z" fill="var(--mustard)" stroke="var(--coral)" strokeWidth="2" />
      <path d="M20 34l-8 9 1 6 9-4zM40 34l8 9-1 6-9-4z" fill="var(--coral)" stroke="var(--rocket-line)" strokeWidth="2.2" strokeLinejoin="round" />
      <path d="M30 4c10 9 13 21 9 41H21C17 25 20 13 30 4z" fill="var(--rocket-body)" stroke="var(--rocket-line)" strokeWidth="2.4" strokeLinejoin="round" />
      <circle cx="30" cy="23" r="5.5" fill="var(--teal)" stroke="var(--rocket-line)" strokeWidth="2.2" />
    </svg>
  );
}

function caption(j, i, goal, waiting) {
  const s = j.stops[i];
  if (s.done) return { head: `${s.name} is behind you`, text: 'Passed. Tap a planet ahead to see when you reach it.' };
  const last = i === j.stops.length - 1;
  const when = s.when ? `about ${s.when}` : waiting ? 'working it out' : 'not in view yet';
  const span = s.early && s.late && s.early !== s.late ? `Half of the futures land between ${s.early} and ${s.late}.` : null;
  return { head: `${s.name}: ${when}`, text: [last && goal ? `The goal${goal}.` : null, i === j.next ? `${usd(j.left)} to go.` : null].filter(Boolean).join(' '), span };
}

// ---------- the scene ----------
export function FlightPath({ j, goal, waiting = false }) {
  const [pick, setPick] = useState(null);
  const at = pick ?? j.next ?? j.stops.length - 1;
  const ship = curve(j.at);
  const ahead = curve(Math.min(j.stops.length, j.at + 0.15));
  const back = curve(Math.max(0, j.at - 0.15));
  const tilt = (Math.atan2((ahead.x - back.x) * 5.2, (back.y - ahead.y) * 2.2) * 180) / Math.PI;
  const paths = useMemo(() => ({ flown: curvePath(0, j.at), left: curvePath(j.at, j.stops.length) }), [j]);
  const say = caption(j, at, goal, waiting);
  return (
    <div className="fpath" data-testid="flight-path" data-at={j.at.toFixed(2)}>
      <div className="fpath-sky">
        <svg className="fpath-art" viewBox="0 0 1000 220" preserveAspectRatio="none" aria-hidden="true">
          {Array.from({ length: 26 }, (_, i) => (
            <circle key={i} cx={(i * 97 + 31) % 1000} cy={8 + ((i * 53) % 120)} r={i % 3 ? 1.2 : 2} fill="var(--fp-star)" />
          ))}
          <path d="M0 176C130 158 250 186 400 176S720 158 1000 186V220H0Z" fill="var(--hill-a)" />
          <path d="M0 196C180 184 340 204 520 196S820 188 1000 204V220H0Z" fill="var(--hill-b)" />
          <path d={paths.left} className="fpath-left" />
          <path d={paths.flown} className="fpath-flown" />
        </svg>
        {j.stops.map((s, i) => {
          const p = curve(i + 1);
          return (
            <button key={s.value} type="button" className={`fpath-stop${i === at ? ' on' : ''}${s.done ? ' done' : ''}`} style={{ left: `${p.x}%`, top: `${p.y}%`, '--z': 0.8 + i * 0.11 }} aria-pressed={i === at} data-stop={s.value} onClick={() => setPick(i)}>
              <Planet look={PLANETS[i % PLANETS.length]} done={s.done} />
              <b>{s.name}</b>
              <small>{s.done ? 'Passed' : s.when || (waiting ? '\u00a0' : 'Later')}</small>
            </button>
          );
        })}
        <span className="fpath-ship" style={{ left: `${ship.x}%`, top: `${ship.y}%`, '--tilt': `${tilt.toFixed(1)}deg` }} aria-hidden="true">
          <Rocket />
        </span>
      </div>
      <div className="fpath-say" aria-live="polite" data-testid="flight-say">
        <span>
          <b>{say.head}</b>
          <small>
            {say.text} {say.span ? <span>{say.span}</span> : null}
          </small>
        </span>
        <Link className="btn sm ghost" to="/what-if">
          <Icon name="whatif" />
          Get there sooner
        </Link>
      </div>
    </div>
  );
}
