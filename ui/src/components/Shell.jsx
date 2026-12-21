import { Fragment, useEffect } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import { HealthWatch } from './HealthWatch.jsx';
import { MemoryStrip } from './MemoryStrip.jsx';
import { WorkerStrip } from './WorkerStrip.jsx';
import { Icon } from './Icon.jsx';
import { AREAS, FRONT, SETTINGS, WORKSHOP, frontOf } from '../lib/areas.js';
import { clockState } from '../lib/clock.js';
import { useApi } from '../lib/api.js';
import { useWaiting } from '../today/waiting.js';
import { useLive } from '../live/context.js';
import { etTime } from '../lib/format.js';
import { useTheme } from '../lib/theme.js';
import { useNow } from '../lib/useNow.js';
import { ConsoleButton } from '../research/Console.jsx';
import { SymbolSearch } from '../research/SymbolSearch.jsx';
import { setupChip } from '../lib/start.js';
import { WORKERS_EVENT, workerChip } from '../lib/workers.js';
import { StartBanner } from '../start/StartDesk.jsx';
import { useStart } from '../start/context.js';

// ---------- clock ----------
export function MarketClock() {
  const now = useNow();
  const { live } = useLive();
  const m = clockState(now, live);
  return (
    <span className="clock" title={m.hint} data-state={m.state} data-feed={m.feed} data-testid="market-clock">
      <i className={`pulse${m.feed === 'live' ? '' : m.feed === 'delayed' ? ' late' : ' off'}`} />
      <span className="lbl">{m.label}</span> <small>{etTime(now)} ET</small>
      <span className="sr">. {m.hint}</span>
    </span>
  );
}

// ---------- theme ----------
export function ThemeButton() {
  const [theme, setTheme] = useTheme();
  const dark = theme === 'dark';
  return (
    <button className="icon-btn" type="button" aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'} title={dark ? 'Light mode' : 'Dark mode'} onClick={() => setTheme(dark ? 'light' : 'dark')}>
      <Icon name={dark ? 'sun' : 'moon'} />
    </button>
  );
}

// ---------- settings ----------
export function SettingsButton() {
  return (
    <NavLink className="icon-btn gear-btn" to={SETTINGS.path} aria-label="Settings" title="Settings" data-testid="settings-open">
      <Icon name="gear" />
    </NavLink>
  );
}

// ---------- setup ----------
export function SetupChip() {
  const { setup, needs } = useStart();
  const chip = setupChip(setup, needs);
  if (!chip) return null;
  return (
    <Link className="setup-chip" to="/settings/first-run" aria-label={chip.label} title="Open the first-run checklist" data-testid="setup-chip" data-left={chip.left} data-needs={needs.length}>
      <Icon name="flag" />
      <span className="long">{chip.text}</span>
      <span className="short">{chip.short}</span>
    </Link>
  );
}

// ---------- worker ----------
function useWorkers() {
  const api = useApi('/api/workers', { every: 60000 });
  const reload = api.reload;
  useEffect(() => {
    window.addEventListener(WORKERS_EVENT, reload);
    return () => window.removeEventListener(WORKERS_EVENT, reload);
  }, [reload]);
  return api.data;
}

export function WorkerChip({ data, dot = false }) {
  const chip = workerChip(data);
  if (!chip) return null;
  return (
    <Link className={`${dot ? 'worker-dot' : 'worker-chip'} ${chip.tone}`} to={chip.to} aria-label={chip.label} title={chip.label} data-testid={dot ? 'worker-dot' : 'worker-chip'} data-state={chip.state}>
      {dot ? (
        chip.count || null
      ) : (
        <>
          <i className={`pulse${chip.state === 'online' ? '' : ' off'}`} />
          {chip.text}
        </>
      )}
    </Link>
  );
}

// ---------- the four pages ----------
function PageLink({ page, here, badge }) {
  return (
    <Link to={page.path} title={page.title} data-page={page.key} aria-current={here ? 'page' : undefined}>
      <Icon name={page.key} />
      <span>{page.title}</span>
      {badge ? (
        <span className="badge" data-testid="nav-badge">
          {badge}
          <span className="sr"> waiting</span>
        </span>
      ) : null}
    </Link>
  );
}

function PageLinks({ badge, withWorkshop = false }) {
  const { pathname } = useLocation();
  const at = frontOf(pathname);
  return (
    <>
      {FRONT.map((p) => (
        <PageLink key={p.key} page={p} here={at?.key === p.key} badge={p.key === 'today' ? badge : null} />
      ))}
      {withWorkshop ? <PageLink page={WORKSHOP} here={!at} /> : null}
    </>
  );
}

// ---------- the workshop's own bar ----------
function WorkshopBar({ workers }) {
  const { pathname } = useLocation();
  const index = pathname.replace(/\/+$/, '') === WORKSHOP.path;
  return (
    <div className="wbar" data-testid="workshop-bar">
      {index ? null : (
        <Link className="wbar-back" to={WORKSHOP.path} data-testid="workshop-back">
          <Icon name="workshop" />
          All of the Workshop
        </Link>
      )}
      {index ? null : (
        <nav className="wbar-areas" aria-label="Workshop areas">
          {AREAS.map((a) => (
            <NavLink key={a.key} to={a.path}>
              {a.title}
            </NavLink>
          ))}
        </nav>
      )}
      <div className="wbar-tools">
        <WorkerChip data={workers} />
        <SetupChip />
        <MarketClock />
        <ConsoleButton />
        <span className="gear-wrap">
          <SettingsButton />
          <WorkerChip data={workers} dot />
        </span>
      </div>
    </div>
  );
}

export function Shell() {
  const { view, epoch } = useStart();
  const { pathname } = useLocation();
  const workers = useWorkers();
  const waiting = useWaiting();
  const front = frontOf(pathname);
  const narrow = front || pathname.replace(/\/+$/, '') === WORKSHOP.path;
  const starting = view.mode === 'never' || view.mode === 'running';
  return (
    <>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header className="topbar">
        <Link className="brand" to="/" aria-label="Vektor Desk home">
          <img src="/logo-192.png" alt="" />
          <b>
            Vektor <em>Desk</em>
          </b>
        </Link>
        <nav className="nav pages" aria-label="Pages">
          <PageLinks badge={waiting} />
        </nav>
        <div className="tools">
          <SymbolSearch />
          <ThemeButton />
          <Link className={`shop-btn${front ? '' : ' on'}`} to={WORKSHOP.path} aria-current={front ? undefined : 'page'} data-testid="workshop-open">
            <Icon name="workshop" />
            <span>Workshop</span>
          </Link>
        </div>
      </header>
      <main className={`content${narrow ? ' front' : ''}`} id="main" tabIndex={-1}>
        {front ? null : <WorkshopBar workers={workers} />}
        <StartBanner />
        {pathname === '/bridge' ? <MemoryStrip /> : null}
        {pathname === '/bridge' ? <WorkerStrip data={workers} /> : null}
        {starting ? null : <HealthWatch />}
        <Fragment key={epoch}>
          <Outlet />
        </Fragment>
      </main>
      <nav className="nav dock" aria-label="Pages, phone">
        <PageLinks badge={waiting} withWorkshop />
      </nav>
    </>
  );
}
