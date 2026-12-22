import { useMemo } from 'react';
import { LineChart } from '../components/LineChart.jsx';
import { monthYear, shortUsd } from '../lib/fi.js';
import { usd } from '../lib/format.js';
import { ageText, askFar, course, oneAge, pastView } from '../lib/house.js';
import { useAnswer } from '../lib/useWhatIf.js';
import { useWidth } from '../lib/useWidth.js';
import { ageWords } from '../lib/whatif.js';

// ---------- a lucky, a middle and an unlucky balance, by age, until half are there ----------
export function Course({ m, a: said, levers, count }) {
  const target = levers.over.goal;
  const { goalAge } = levers;
  const { a: far } = useAnswer(m, askFar(m, levers, said), { count });
  const a = useMemo(() => (far && pastView(said) ? { ...said, lines: far.lines } : said), [said, far]);
  const [ref, width] = useWidth();
  const narrow = width < 520;
  const v = useMemo(() => course(m, a, target, goalAge), [m, a, target, goalAge]);
  const words = (d) => `${monthYear(d)}, age ${oneAge(v.ages[v.x.indexOf(d)])}`;
  return (
    <div className="wi-course" ref={ref} data-testid="whatif-course" data-half={v.half == null ? '' : ageText(m, a.mid)}>
      <p>
        <b>How the money grows</b>
      </p>
      <LineChart
        label="Balance by age in a lucky, a middle and an unlucky future"
        height={narrow ? 260 : 360}
        x={v.x}
        frame={v.frame}
        series={[
          { name: 'Lucky 1 in 10', color: 'var(--s5)', values: v.lucky, dash: true },
          { name: 'Middle', color: 'var(--s1)', values: v.middle, width: 3 },
          { name: 'Unlucky 1 in 10', color: 'var(--s4)', values: v.unlucky, dash: true },
        ]}
        refs={[{ y: target, label: shortUsd(target), start: true }]}
        vrefs={[{ i: v.goal, label: `Goal ${ageWords(goalAge)}` }, ...(v.half == null ? [] : [{ i: v.half, label: `${narrow ? 'Half by' : 'Half there by'} ${ageText(m, a.mid)}`, tone: 'half', low: true, dot: target }])]}
        ticksX={() => v.ticks}
        tipHeadFmt={words}
        fmtY={shortUsd}
        fmtTip={(n) => usd(n)}
      />
    </div>
  );
}
