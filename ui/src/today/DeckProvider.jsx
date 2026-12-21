import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { postJson, useApi } from '../lib/api.js';
import { deck, readCount, readLater, tomorrow, writeCount, writeLater } from '../lib/deck.js';
import { todayEt } from '../lib/tax.js';
import { useNow } from '../lib/useNow.js';
import { DeckContext } from './context.js';

export const UNDO_MS = 6000;
const EVERY = 120000;

export function DeckProvider({ children }) {
  const steps = useApi('/api/decisions/next-steps?days=90', { every: EVERY, onReturn: true });
  const queue = useApi('/api/decisions/queue', { every: EVERY, onReturn: true });
  const placing = useApi('/api/decisions/journal?status=approved&limit=20', { every: EVERY });
  const checks = useApi('/api/decisions/flight-plan/checkpoints', { every: EVERY });
  const now = useNow(60000);
  const today = todayEt(now);
  const [hidden, setHidden] = useState(() => readLater(today));
  const [count, setCount] = useState(() => ({ day: today, n: readCount(today) }));
  const [gone, setGone] = useState([]);
  const [pending, setPending] = useState(null);
  const [fail, setFail] = useState(null);
  const waiting = useRef(null);

  const reloads = [steps.reload, queue.reload, placing.reload, checks.reload];
  const reload = useRef(() => {});
  useEffect(() => {
    reload.current = () => reloads.forEach((r) => r());
  });

  // ---------- one stack, once every list has answered ----------
  const ready = [steps, queue, placing, checks].every((r) => r.data || r.error);
  const view = useMemo(() => {
    if (!ready) return deck({ today });
    const left = gone.filter((g) => g.day === today).map((g) => g.id);
    return deck({ steps: steps.data, queue: queue.data, placing: placing.data, checks: checks.data, today, hidden, gone: left });
  }, [ready, steps.data, queue.data, placing.data, checks.data, today, hidden, gone]);

  // ---------- send what was pressed, once the undo window has passed ----------
  const send = useCallback(async (job, { leaving = false } = {}) => {
    if (!job || job.sent) return;
    job.sent = true;
    clearTimeout(job.timer);
    if (waiting.current === job) waiting.current = null;
    setPending((p) => (p?.id === job.id ? null : p));
    try {
      await postJson(job.path, job.body, { method: job.method, keepalive: leaving });
    } catch (e) {
      if (e.status !== 404) {
        if (e.status !== 409) setGone((g) => g.filter((x) => x.id !== job.card.id));
        setCount((c) => {
          const n = Math.max(0, c.n - job.counts);
          writeCount(c.day, n);
          return { ...c, n };
        });
        setFail({ title: job.card.title, text: e.message });
        if (e.status !== 409) return;
      }
    }
    reload.current();
  }, []);

  useEffect(() => {
    const flush = () => send(waiting.current, { leaving: true });
    window.addEventListener('pagehide', flush);
    return () => window.removeEventListener('pagehide', flush);
  }, [send]);

  const bump = useCallback(
    (by) => {
      setCount((c) => {
        const n = Math.max(0, (c.day === today ? c.n : 0) + by);
        writeCount(today, n);
        return { day: today, n };
      });
    },
    [today],
  );

  const start = useCallback(
    (card, what, body, counts) => {
      send(waiting.current);
      setFail(null);
      const job = { id: `${card.id}:${Date.now()}`, card, said: what.said, method: what.method, path: what.path, body, counts };
      job.timer = setTimeout(() => send(job), UNDO_MS);
      waiting.current = job;
      setGone((g) => [...g, { id: card.id, day: today }]);
      setPending({ id: job.id, said: what.said, title: card.title });
      if (counts) bump(counts);
    },
    [send, bump, today],
  );

  const act = useCallback(
    (card, which, reason) => {
      const what = card[which];
      if (!what) return;
      const body = reason ? { ...(what.body || {}), reason } : what.body;
      start(card, what, body, 1);
    },
    [start],
  );

  const putOff = useCallback(
    (card) => {
      if (card.later?.path) {
        start(card, card.later, card.later.body, 0);
        return;
      }
      send(waiting.current);
      setFail(null);
      const next = { ...readLater(today), [card.id]: tomorrow(today) };
      writeLater(next);
      setHidden(next);
      setPending({ id: `later:${card.id}`, said: 'Back tomorrow', title: card.title, local: card.id });
    },
    [send, start, today],
  );

  const undo = useCallback(() => {
    if (pending?.local) {
      const next = { ...readLater(today) };
      delete next[pending.local];
      writeLater(next);
      setHidden(next);
      setPending(null);
      return;
    }
    const job = waiting.current;
    if (!job) return;
    clearTimeout(job.timer);
    waiting.current = null;
    job.sent = true;
    setGone((g) => g.filter((x) => x.id !== job.card.id));
    if (job.counts) bump(-job.counts);
    setPending(null);
  }, [pending, today, bump]);

  const localId = pending?.local ? pending.id : null;
  useEffect(() => {
    if (!localId) return undefined;
    const id = setTimeout(() => setPending((p) => (p?.id === localId ? null : p)), UNDO_MS);
    return () => clearTimeout(id);
  }, [localId]);

  const bringBack = useCallback(() => {
    writeLater({});
    setHidden({});
  }, []);

  const value = useMemo(
    () => ({
      ...view,
      today,
      done: count.day === today ? count.n : 0,
      loading: !ready,
      error: steps.error && queue.error && !steps.data && !queue.data ? queue.error : null,
      pending,
      fail,
      act,
      putOff,
      undo,
      bringBack,
      reload: () => reload.current(),
    }),
    [view, today, count, ready, steps, queue, pending, fail, act, putOff, undo, bringBack],
  );
  return <DeckContext.Provider value={value}>{children}</DeckContext.Provider>;
}
