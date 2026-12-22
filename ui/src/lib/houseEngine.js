import workerUrl from './house.worker.js?worker&url';
import { LIVES, PAST } from './house.js';

const IDLE_MS = 180000;

// ---------- where the lives are run ----------
function inWorker(data, lives, onReply) {
  const worker = new Worker(workerUrl, { type: 'module' });
  worker.onmessage = (e) => onReply(e.data);
  worker.onerror = () => onReply({ id: null, error: 'The simulator stopped.' });
  worker.postMessage({ load: data, lives, past: PAST });
  return { run: (job) => worker.postMessage(job), stop: () => worker.terminate() };
}

function onPage(data, lives, onReply) {
  let live = true;
  const ready = import('../../../research/household/household.mjs').then(({ engineFor }) => engineFor(data, { paths: lives, past: PAST }));
  const run = (job) =>
    ready
      .then((engine) => ({ id: job.id, answer: engine.answer(job.over, job.count, job.age) }))
      .catch((e) => ({ id: job.id, error: e.message }))
      .then((reply) => (live ? onReply(reply) : null));
  return { run, stop: () => (live = false) };
}

const start = typeof Worker === 'undefined' ? onPage : inWorker;

// ---------- one line of questions, the most urgent first ----------
export function household(data, { lives = LIVES, open = start } = {}) {
  const known = new Map();
  let line = [];
  let busy = null;
  let runner = null;
  let idle = null;
  let id = 0;

  const reply = ({ id: from, answer, error }) => {
    const job = busy;
    if (!job || (from != null && from !== job.id)) return;
    busy = null;
    if (error) {
      if (from == null) close();
      job.fail(new Error(error));
    } else {
      if (known.size > 400) known.clear();
      known.set(job.key, answer);
      job.done(answer);
    }
    next();
  };

  const close = () => {
    clearTimeout(idle);
    runner?.stop();
    runner = null;
  };

  const next = () => {
    if (busy) return;
    if (!line.length) {
      clearTimeout(idle);
      idle = setTimeout(close, IDLE_MS);
      return;
    }
    clearTimeout(idle);
    line.sort((a, b) => a.rank - b.rank || a.id - b.id);
    busy = line.shift();
    if (known.has(busy.key)) {
      const job = busy;
      busy = null;
      job.done(known.get(job.key));
      next();
      return;
    }
    runner ||= open(data, lives, reply);
    runner.run({ id: busy.id, over: busy.over, count: busy.count, age: busy.age });
  };

  const ask = ({ over, age }, { count = lives, rank = 1 } = {}) => {
    const key = JSON.stringify([count, age, Object.entries(over).sort(([a], [b]) => (a < b ? -1 : 1))]);
    if (known.has(key)) return { now: known.get(key), answer: Promise.resolve(known.get(key)), drop: () => {} };
    id += 1;
    const job = { id, key, over, age, count, rank };
    const answer = new Promise((done, fail) => Object.assign(job, { done, fail }));
    line.push(job);
    next();
    return { now: null, answer, drop: () => (line = line.filter((j) => j !== job)) };
  };

  return { ask, close };
}

// ---------- the same engine on every page ----------
let shared = null;

export function engineOf(m) {
  if (shared?.sig !== m.sig) {
    shared?.engine.close();
    shared = { sig: m.sig, engine: household(m.data) };
  }
  return shared.engine;
}

// ---------- his way there, remembered between visits ----------
const BRIEF = 'desk.whatif.brief';
const stamp = (m) => `${workerUrl}|${m.sig}`;

export function readBrief(m, store = globalThis.localStorage) {
  try {
    const kept = JSON.parse(store.getItem(BRIEF) || 'null');
    return kept?.stamp === stamp(m) ? kept.brief : null;
  } catch {
    return null;
  }
}

export function writeBrief(m, brief, store = globalThis.localStorage) {
  try {
    store.setItem(BRIEF, JSON.stringify({ stamp: stamp(m), brief }));
  } catch {
    return false;
  }
  return true;
}
