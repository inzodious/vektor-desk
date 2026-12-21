import { readFileSync } from 'node:fs'
import { run, summary } from './household.mjs'

const want = JSON.parse(readFileSync(new URL('./parity.json', import.meta.url)))
const wrong = []
for (const [name, { over, says, rows }] of Object.entries(want.scenes)) {
  const got = run(want.data, over, { paths: want.paths })
  const said = summary(got, want.data)
  if (Math.abs(said.chance - says.chance) > 1e-9 || Math.abs((said.med_age ?? 0) - (says.med_age ?? 0)) > 0.0101) wrong.push([name, 'summary', says, said.chance, said.med_age])
  says.at_goal.forEach((v, i) => Math.abs(said.at_goal[i] - v) > 0.01 && wrong.push([name, 'at_goal', i, v, said.at_goal[i]]))
  for (const [key, values] of Object.entries(rows))
    values.forEach((v, i) => {
      if (Math.abs(got[i][key] - v) > Math.max(0.01, Math.abs(v) * 1e-6)) wrong.push([name, i, key, v, got[i][key]])
    })
}
console.log(JSON.stringify({ scenes: Object.keys(want.scenes).length, wrong: wrong.length, first: wrong.slice(0, 5) }))
process.exit(wrong.length ? 1 : 0)
