import { readFileSync } from 'node:fs'
import { MONTHS, engineFor } from './household.mjs'

const CLOSE = 5e-6

const want = JSON.parse(readFileSync(new URL('./parity.json', import.meta.url)))
const engine = engineFor(want.data, { paths: want.paths, months: MONTHS })
const wrong = []
const same = (where, v, got, room = 0.01) => Math.abs(got - v) > Math.max(room, Math.abs(v) * CLOSE) && wrong.push([...where, v, got])
for (const [name, { over, says, rows }] of Object.entries(want.scenes)) {
  const got = engine.rows(over)
  for (const [key, values] of Object.entries(rows)) values.forEach((v, i) => same([name, i, key], v, got[i][key]))
  const said = engine.answer(over)
  same([name, 'share'], says.chance * 100, said.share * 100)
  same([name, 'age'], says.med_age ?? 0, said.mid?.age ?? 0, 0.011)
}
console.log(JSON.stringify({ scenes: Object.keys(want.scenes).length, wrong: wrong.length, first: wrong.slice(0, 5) }))
process.exit(wrong.length ? 1 : 0)
