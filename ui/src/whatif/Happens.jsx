import { Icon } from '../components/Icon.jsx';
import { monthYear } from '../lib/fi.js';
import { EVENTS, monthAt, monthsBetween, newEvent, sizeWords } from '../lib/whatif.js';
import { Slider } from './Slider.jsx';

const EVENT_ICON = { jump: 'send', crash: 'bolt', gap: 'snooze', cost: 'coin', bonus: 'star' };

// ---------- things that can happen ----------
export function Happens({ kinds, from, first = 1, most, events, onChange, onHold, once = false }) {
  const change = (i, next) => onChange(events.map((e, k) => (k === i ? { ...e, ...next } : e)));
  const free = once ? kinds.filter((k) => !events.some((e) => e.kind === k)) : kinds;
  return (
    <div className="wi-happens">
      <h2>Then something happens</h2>
      {events.map((e, i) => {
        const k = EVENTS[e.kind];
        const at = Math.min(most, Math.max(first, monthsBetween(from, e.on)));
        return (
          <div className="wi-event" key={`${e.kind}-${i}`} data-event={e.kind}>
            <header>
              <Icon name={EVENT_ICON[e.kind]} />
              <b>{k.name}</b>
              <button type="button" className="icon-btn sm" aria-label={`Take out: ${k.name}`} onClick={() => onChange(events.filter((_, x) => x !== i))}>
                <Icon name="x" />
              </button>
            </header>
            <Slider small name="How big" value={e.size} words={sizeWords(e)} min={k.min} max={k.max} step={k.step} onChange={(size) => change(i, { size })} onHold={onHold} />
            <Slider small name="When" value={at} words={monthYear(e.on)} min={first} max={most} step={1} onChange={(n) => change(i, { on: monthAt(from, n) })} onHold={onHold} />
          </div>
        );
      })}
      <div className="wi-add">
        {free.map((k) => (
          <button key={k} type="button" className="chip chip-btn" data-add={k} disabled={events.length >= 6} onClick={() => onChange([...events, newEvent(k, from)])}>
            <Icon name="plus" />
            {EVENTS[k].name}
          </button>
        ))}
      </div>
    </div>
  );
}
