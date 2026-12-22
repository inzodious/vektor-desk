import { useId } from 'react';
import { Icon } from '../components/Icon.jsx';
import { nextStep } from '../lib/whatif.js';

const tidy = (v) => Math.round(v * 1000) / 1000;

export function Slider({ name, value, words, min, max, step, marks = [], onChange, onHold, testid, small = false }) {
  const id = useId();
  const at = (v) => Math.min(1, Math.max(0, (v - min) / (max - min || 1))).toFixed(4);
  const spots = marks.map((m) => Number(at(m.at)));
  const low = spots[1] < spots[0] ? 1 : 0;
  const pair = spots.length === 2 && spots[low] > 0.25 && Math.abs(spots[0] - spots[1]) < 0.4;
  const set = (v) => onChange(tidy(Math.min(max, Math.max(min, v))));
  return (
    <div className={`sl${small ? ' small' : ''}`} data-testid={testid}>
      <label htmlFor={id}>{name}</label>
      <output htmlFor={id}>{words}</output>
      <button type="button" className="sl-step" aria-label={`Less: ${name}`} disabled={value <= min} onClick={() => set(nextStep(value, min, step, -1))}>
        <Icon name="minus" />
      </button>
      <span className="sl-run" style={{ '--at': at(value) }}>
        <input
          id={id}
          type="range"
          min={min}
          max={max}
          step={step}
          value={value}
          aria-valuetext={words}
          onChange={(e) => set(Number(e.target.value))}
          onPointerDown={() => onHold?.(true)}
          onPointerUp={() => onHold?.(false)}
          onPointerCancel={() => onHold?.(false)}
          onBlur={() => onHold?.(false)}
        />
        {marks.map((m, i) => (
          <button key={m.name} type="button" className={`sl-mark${pair ? (i === low ? ' lo' : ' hi') : ''}`} style={{ '--at': at(m.at) }} title={`${m.name}: ${m.words}`} aria-label={`Set ${name} to ${m.name}, ${m.words}`} onClick={() => set(m.at)}>
            <span>{m.name}</span>
          </button>
        ))}
      </span>
      <button type="button" className="sl-step" aria-label={`More: ${name}`} disabled={value >= max} onClick={() => set(nextStep(value, min, step, 1))}>
        <Icon name="plus" />
      </button>
    </div>
  );
}
