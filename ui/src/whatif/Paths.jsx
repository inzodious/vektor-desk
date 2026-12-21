import { LineChart } from '../components/LineChart.jsx';
import { monthYear, shortUsd } from '../lib/fi.js';
import { usd } from '../lib/format.js';

function years(days, narrow) {
  const every = narrow ? 4 : 2;
  const first = Number(days[0].slice(0, 4));
  const seen = new Set();
  return days
    .map((d, i) => ({ i, y: Number(d.slice(0, 4)) }))
    .filter((t) => t.i > 0 && (t.y - first) % every === 0 && !seen.has(t.y) && seen.add(t.y))
    .map((t) => ({ i: t.i, label: String(t.y) }));
}

// ---------- a lucky, a middle and an unlucky balance ----------
export function Paths({ lines, from, start, target, goalDay, goalName }) {
  const x = [from, ...lines.map((l) => l.date)];
  const pick = (k) => [start, ...lines.map((l) => l[k])];
  const g = x.findIndex((d) => d >= goalDay);
  return (
    <LineChart
      label="Balance over time in a lucky, a middle and an unlucky future"
      height={210}
      x={x}
      series={[
        { name: 'Lucky 1 in 10', short: 'Lucky', color: 'var(--s5)', values: pick('p90'), dash: true },
        { name: 'Middle', color: 'var(--s1)', values: pick('p50'), width: 3 },
        { name: 'Unlucky 1 in 10', short: 'Unlucky', color: 'var(--s4)', values: pick('p10'), dash: true },
      ]}
      refs={[{ y: target, label: shortUsd(target), start: true }]}
      vrefs={g > 0 ? [{ i: g, label: goalName }] : []}
      ticksX={years}
      tipHeadFmt={(d) => monthYear(d)}
      fmtY={shortUsd}
      fmtTip={(v) => usd(v)}
      endLabels
    />
  );
}
