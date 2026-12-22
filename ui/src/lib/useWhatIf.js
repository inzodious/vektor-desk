import { useEffect, useMemo, useState } from 'react';
import { useApi } from './api.js';
import { briefAsks, briefOf, house, told } from './house.js';
import { engineOf, readBrief, writeBrief } from './houseEngine.js';
import { stopsTo } from './journey.js';
import { brief, engineFor, whatIf } from './whatif.js';

const EVERY = { every: 900000 };

// ---------- his household when it is loaded, else the plan ----------
export function useWhatIf() {
  const home = useApi('/api/engine/household', EVERY);
  const plan = useApi('/api/engine/what-if', EVERY);
  const homeWaits = home.loading && !home.data;
  const planWaits = plan.loading && !plan.data;
  const h = useMemo(() => (homeWaits ? null : house(home.data)), [home.data, homeWaits]);
  const m = useMemo(() => (planWaits ? null : whatIf(plan.data)), [plan.data, planWaits]);
  const full = h?.state === 'ok';
  const engine = useMemo(() => (h && !full && m?.state === 'ok' ? engineFor(m) : null), [h, full, m]);
  const reload = () => {
    home.reload();
    plan.reload();
  };
  return { h, m, engine, loading: homeWaits || (!full && planWaits), error: plan.error?.status === 404 ? null : plan.error, reload };
}

// ---------- one answer from the household model ----------
export function useAnswer(m, ask, { count, rank = 0, delay = 0 } = {}) {
  const key = JSON.stringify([m.sig, ask, count]);
  const [got, setGot] = useState({ key: null, a: null, error: null });
  useEffect(() => {
    const [, want] = JSON.parse(key);
    let live = true;
    let job = null;
    const go = () => {
      job = engineOf(m).ask(want, { count, rank });
      job.answer.then((a) => (live ? setGot({ key, a: told(m, a), error: null }) : null)).catch((e) => (live ? setGot((was) => ({ ...was, key, error: e.message })) : null));
    };
    const id = delay ? setTimeout(go, delay) : null;
    if (!delay) go();
    return () => {
      live = false;
      clearTimeout(id);
      job?.drop();
    };
  }, [key, m, count, rank, delay]);
  return { a: got.a, error: got.error, stale: got.key !== key };
}

// ---------- many answers, filling in one at a time ----------
export function useAnswers(m, asks, { rank = 2, delay = 250 } = {}) {
  const key = JSON.stringify([m.sig, asks]);
  const [got, setGot] = useState({ key: null, by: {} });
  useEffect(() => {
    const [, list] = JSON.parse(key);
    let live = true;
    let jobs = [];
    const id = setTimeout(() => {
      jobs = list.map((q) => ({ id: q.id, job: engineOf(m).ask(q, { rank }) }));
      jobs.forEach(({ id: name, job }) =>
        job.answer
          .then((a) => (live ? setGot((was) => ({ key, by: { ...(was.key === key ? was.by : {}), [name]: a } })) : null))
          .catch(() => null),
      );
    }, delay);
    return () => {
      live = false;
      clearTimeout(id);
      jobs.forEach(({ job }) => job.drop());
    };
  }, [key, m, rank, delay]);
  return { by: got.by, stale: got.key !== key, done: got.key === key && Object.keys(got.by).length >= asks.length };
}

// ---------- his way there, the same on every page ----------
export function useWay() {
  const { h, m, engine, loading } = useWhatIf();
  const [found, setFound] = useState(null);
  const mine = h?.state === 'ok' ? h : null;
  const kept = useMemo(() => (mine ? readBrief(mine) : null), [mine]);
  useEffect(() => {
    if (!mine || kept) return undefined;
    let live = true;
    const jobs = briefAsks(mine).map((q) => ({ stop: q.stop, job: engineOf(mine).ask(q, { rank: 1 }) }));
    Promise.all(jobs.map(({ stop, job }) => job.answer.then((a) => ({ stop, a }))))
      .then((answers) => {
        const b = briefOf(mine, answers);
        writeBrief(mine, b);
        if (live) setFound({ of: mine, b });
      })
      .catch(() => (live ? setFound({ of: mine, b: null }) : null));
    return () => (live = false);
  }, [mine, kept]);
  const planned = useMemo(() => {
    if (!engine) return null;
    const b = brief(m, m.base, engine, stopsTo(m.base.target));
    return { share: b.share, stops: b.stops };
  }, [m, engine]);
  if (loading) return { state: 'loading' };
  if (mine) {
    const tried = found?.of === mine;
    const b = kept || (tried ? found.b : null);
    if (tried && !b) return { state: 'none' };
    return { state: b ? 'ok' : 'counting', kind: 'house', target: mine.base.over.goal, goalAge: mine.base.goalAge, ...b };
  }
  if (planned) return { state: 'ok', kind: 'plan', target: m.base.target, goalAge: m.base.goalAge, ...planned };
  return { state: 'none' };
}
