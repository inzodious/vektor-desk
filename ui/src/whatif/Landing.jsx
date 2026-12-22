import { ageWords } from '../lib/whatif.js';
import { ageText, landing } from '../lib/house.js';

const ROWS = 13;

// ---------- a hundred futures, dropped on the age they arrive ----------
export function Landing({ m, a, goalAge }) {
  const v = landing(m, a, goalAge);
  const n = v.last + 1;
  const squeeze = Math.min(1, (ROWS - 1) / Math.max(1, v.top - 1));
  const by = (k) => v.dots.filter((d) => d.kind === k).length;
  const word = { on: `By ${ageWords(goalAge)}`, near: `${ageWords(goalAge)} to ${ageWords(goalAge + 2)}`, late: 'Later' };
  const ticks = Array.from({ length: Math.floor((v.hi - v.lo) / 2) + 1 }, (_, i) => v.lo + i * 2).filter((age) => age < v.hi - 1);
  return (
    <div className="wi-land" data-testid="whatif-landing">
      <p>
        <b>Where 100 futures land</b>
        <small>
          Half arrive between {ageText(m, a.early)} and {ageText(m, a.late)}
        </small>
      </p>
      <div className="wi-field" style={{ '--n': n, '--rows': ROWS }} role="img" aria-label={`Of 100 futures, ${by('on')} get there by ${ageWords(goalAge)}, ${by('near')} within two years after and ${by('late')} later`}>
        <span className="wi-flag" style={{ '--x': v.goal }}>
          <small>{ageWords(goalAge)}</small>
        </span>
        {v.dots.map((d, i) => (
          <i key={i} className={d.kind} style={{ '--x': d.x, '--y': d.y * squeeze }} />
        ))}
        {ticks.map((age) => (
          <small key={age} className="wi-age" style={{ '--x': (age - v.lo) * 2 }}>
            {age}
          </small>
        ))}
        <small className="wi-age end">{v.hi}+</small>
      </div>
      <ul className="wi-key">
        {['on', 'near', 'late'].map((k) => (
          <li key={k}>
            <i className={k} />
            {word[k]} <b>{by(k)}</b>
          </li>
        ))}
      </ul>
    </div>
  );
}
