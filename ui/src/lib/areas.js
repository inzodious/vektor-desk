// ---------- the four pages ----------
export const FRONT = [
  { key: 'today', title: 'Today', path: '/' },
  { key: 'money', title: 'Money', path: '/money' },
  { key: 'whatif', title: 'What if', path: '/what-if' },
  { key: 'ideas', title: 'Ideas', path: '/ideas' },
];

export const WORKSHOP = { key: 'workshop', title: 'Workshop', path: '/workshop' };

export function frontOf(pathname) {
  const at = String(pathname || '/').replace(/\/+$/, '') || '/';
  return FRONT.find((a) => a.path === at) || null;
}

// ---------- the workshop's areas ----------
export const AREAS = [
  { key: 'bridge', title: 'Bridge', short: 'Bridge', path: '/bridge', art: 'bridge' },
  { key: 'results', title: 'Results', short: 'Results', path: '/results', art: 'bridge' },
  { key: 'portfolio', title: 'Portfolio', short: 'Portfolio', path: '/portfolio', art: 'plan' },
  { key: 'strategies', title: 'Strategies', short: 'Strategies', path: '/strategies', art: 'lab' },
  { key: 'decisions', title: 'Decisions', short: 'Decide', path: '/decisions', art: 'decisions' },
  { key: 'research', title: 'Research', short: 'Research', path: '/research', art: 'research' },
];

export const SETTINGS = { key: 'settings', title: 'Settings', short: 'Settings', path: '/settings', art: 'settings' };

export const areaByKey = Object.fromEntries([...AREAS, SETTINGS].map((a) => [a.key, a]));

// ---------- subtabs ----------
export const PORTFOLIO_TABS = [
  { to: '/portfolio', label: 'Holdings', end: true },
  { to: '/portfolio/stocks', label: 'Stock plans' },
  { to: '/portfolio/risk', label: 'Risk' },
  { to: '/portfolio/tax', label: 'Tax' },
];

export const STRATEGY_TABS = [
  { to: '/strategies', label: 'Board', end: true },
  { to: '/strategies/mixes', label: 'Mixes' },
  { to: '/strategies/habits', label: 'My habits' },
  { to: '/strategies/gates', label: 'Seven gates' },
];

export const SETTINGS_TABS = [
  { to: '/settings', label: 'Desk', end: true },
  { to: '/settings/crew', label: 'Crew' },
  { to: '/settings/data', label: 'Data' },
  { to: '/settings/box', label: 'Box' },
  { to: '/settings/risk', label: 'Risk check' },
  { to: '/settings/first-run', label: 'First run' },
];

// ---------- everything in the workshop ----------
export const BENCHES = [
  {
    key: 'portfolio',
    title: 'Your money, in depth',
    pages: [
      { to: '/bridge', t: 'Bridge', what: 'The old front page: every headline number and what ran overnight', icon: 'bridge' },
      { to: '/results/day', t: 'Results', what: 'How a day, week, month or year went, and why', icon: 'results' },
      { to: '/portfolio', t: 'Holdings', what: 'Every holding against its target, and the next deposit', icon: 'portfolio' },
      { to: '/portfolio/stocks', t: 'Stock plans', what: 'A written plan for each single stock', icon: 'plan' },
      { to: '/portfolio/risk', t: 'Risk', what: 'How rough it could get, buckets and caps', icon: 'shield' },
      { to: '/portfolio/tax', t: 'Tax', what: 'Gains, losses and wash-sale windows', icon: 'coin' },
    ],
  },
  {
    key: 'decisions',
    title: 'Decisions and their record',
    pages: [
      { to: '/decisions', t: 'Decisions', what: 'Every open proposal with its full reasoning', icon: 'decisions' },
      { to: '/decisions/journal', t: 'Journal', what: 'Every decision made, with the reason at the time', icon: 'book' },
      { to: '/decisions/flight', t: 'Flight record', what: 'How past calls turned out', icon: 'gauge' },
    ],
  },
  {
    key: 'strategies',
    title: 'Strategy lab',
    pages: [
      { to: '/strategies', t: 'Strategy board', what: 'What works, ranked names and the tested library', icon: 'lab' },
      { to: '/strategies/mixes', t: 'Mixes', what: 'Whole portfolios compared over the same history', icon: 'layers' },
      { to: '/strategies/habits', t: 'My habits', what: 'Your own trading, replayed under different rules', icon: 'user' },
      { to: '/strategies/gates', t: 'Seven gates', what: 'Companies on your list scored against the plan', icon: 'flag' },
    ],
  },
  {
    key: 'research',
    title: 'Research',
    pages: [
      { to: '/research', t: 'Research', what: 'One analysis per holding', icon: 'research' },
      { to: '/research/opportunities', t: 'Opportunities', what: 'Names under their usual price, with an entry zone', icon: 'bolt' },
      { to: '/research/watchlist', t: 'Watchlist', what: 'Names you follow but do not hold', icon: 'eye' },
      { to: '/research/calendar', t: 'Calendar', what: 'Earnings, filings and other dates', icon: 'calendar' },
      { to: '/research/compare', t: 'Compare', what: 'Funds and stocks side by side', icon: 'swap' },
      { to: '/research/boards', t: 'Saved boards', what: 'Comparisons you kept', icon: 'pin' },
      { to: '/research/sources', t: 'Sources', what: 'Every source the research cites', icon: 'telescope' },
    ],
  },
  {
    key: 'settings',
    title: 'The desk itself',
    pages: [
      { to: '/settings', t: 'Settings', what: 'Your profile, rules and how the desk is set up', icon: 'gear' },
      { to: '/settings/crew', t: 'Crew', what: 'The desks that work for you and when they run', icon: 'compass' },
      { to: '/settings/data', t: 'Data', what: 'Accounts, uploads and keys', icon: 'layers' },
      { to: '/settings/box', t: 'Box', what: 'The machine it runs on: jobs, memory, workers', icon: 'settings' },
      { to: '/settings/risk', t: 'Risk check', what: 'Ten questions that set your risk level', icon: 'info' },
      { to: '/settings/first-run', t: 'First run', what: 'The start-up checklist', icon: 'check' },
    ],
  },
];

export function findPages(text) {
  const q = String(text || '').trim().toLowerCase();
  if (!q) return BENCHES;
  return BENCHES.map((b) => ({ ...b, pages: b.pages.filter((p) => `${p.t} ${p.what} ${b.title}`.toLowerCase().includes(q)) })).filter((b) => b.pages.length);
}

// ---------- moved pages ----------
const MOVED = [
  ['/plan/stocks', '/portfolio/stocks'],
  ['/plan', '/portfolio'],
  ['/lab/risk', '/portfolio/risk'],
  ['/lab/mixes', '/strategies/mixes'],
  ['/lab/strategies', '/strategies'],
  ['/lab/patterns/replay', '/strategies/habits/replay'],
  ['/lab/patterns', '/strategies/habits'],
  ['/lab/boards', '/research/boards'],
];

const SETTINGS_HASH = { '#jobs': '/settings/box', '#box': '/settings/box', '#token': '/settings/box', '#inbox': '/settings/data', '#keys': '/settings/data', '#crew': '/settings/crew' };

export function movedPath(pathname, search = '', { board = false } = {}) {
  if (pathname === '/lab' || pathname === '/lab/') return board || /[?&](ids|w)=/.test(search) ? '/research/compare' : '/strategies';
  for (const [from, to] of MOVED) {
    if (pathname === from || pathname.startsWith(`${from}/`)) return `${to}${pathname.slice(from.length)}`;
  }
  return null;
}

export function settingsTabFor(hash) {
  return SETTINGS_HASH[hash] || null;
}
