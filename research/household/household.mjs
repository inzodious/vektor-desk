export const MONTHS = 360

const TOPS = [12400, 50400, 105700, 201775, 256225, 640600, 1e12]
const RATES = [0.1, 0.12, 0.22, 0.24, 0.32, 0.35, 0.37]

// ---- Random numbers: the same 32-bit hash as household.py ----

export function hash01(seed, path, step, stream) {
  let x = Math.imul(seed, 0x9e3779b1) >>> 0
  x = Math.imul(x ^ path, 0x85ebca77) >>> 0
  x = (x ^ (x >>> 15)) >>> 0
  x = (x + Math.imul(step, 0xc2b2ae3d)) >>> 0
  x = Math.imul(x, 0x27d4eb2f) >>> 0
  x = (x ^ (x >>> 13)) >>> 0
  x = Math.imul(x ^ Math.imul(stream, 0x165667b1), 0x85ebca77) >>> 0
  x = (x ^ (x >>> 16)) >>> 0
  x = Math.imul(x, 0xc2b2ae35) >>> 0
  x = (x ^ (x >>> 13)) >>> 0
  x = Math.imul(x, 0x9e3779b1) >>> 0
  x = (x ^ (x >>> 16)) >>> 0
  return (x + 0.5) / 4294967296
}

export function normInv(p) {
  if (p < 0.02425 || p > 0.97575) {
    const q = Math.sqrt(-2 * Math.log(p < 0.5 ? p : 1 - p))
    const top =
      ((((-7.784894002430293e-3 * q - 3.223964580411365e-1) * q - 2.400758277161838) * q - 2.549732539343734) * q + 4.374664141464968) * q +
      2.938163982698783
    const low = (((7.784695709041462e-3 * q + 3.224671290700398e-1) * q + 2.445134137142996) * q + 3.754408661907416) * q + 1
    return p < 0.5 ? top / low : -top / low
  }
  const q = p - 0.5
  const r = q * q
  return (
    ((((((-3.969683028665376e1 * r + 2.209460984245205e2) * r - 2.759285104469687e2) * r + 1.38357751867269e2) * r - 3.066479806614716e1) * r +
      2.506628277459239) *
      q) /
    (((((-5.447609879822406e1 * r + 1.615858368580409e2) * r - 1.556989798598866e2) * r + 6.680131188771972e1) * r - 1.328068155288572e1) * r + 1)
  )
}

// ---- Take-home pay ----

export function yearlyNet(gross, idx, k401, hsa, nc) {
  const base = Math.max(0, gross - k401 - hsa - 16100 * idx)
  let tax = 0
  let lo = 0
  for (let i = 0; i < 7 && base > lo; i++) {
    const hi = TOPS[i] * idx
    tax += (Math.min(base, hi) - lo) * RATES[i]
    lo = hi
  }
  const wage = gross - hsa
  const fica = 0.062 * Math.min(wage, 184500 * idx) + 0.0145 * wage + 0.009 * Math.max(0, wage - 200000)
  return gross - k401 - hsa - tax - fica - nc * Math.max(0, gross - k401 - hsa - 12750)
}

// ---- Luck: drawn once, shared by every setting ----

const SLEEVES = 11

function draws(d, paths, months, seeds, from) {
  const [sm, si, ss, sx, sj, sw] = seeds
  const years = Math.ceil(months / 12)
  const start = new Uint16Array(paths * years)
  const chance = new Float32Array(paths * months * 3)
  const inflation = new Float64Array(paths)
  const market = new Float64Array(paths)
  const habit = new Float64Array(paths)
  for (let i = 0; i < paths; i++) {
    const path = from + i
    inflation[i] = normInv(hash01(sw, path, 0, 1))
    market[i] = normInv(hash01(sw, path, 0, 2))
    habit[i] = normInv(hash01(ss, path, 0, 3))
    for (let y = 0; y < years; y++) start[i * years + y] = Math.floor(hash01(sm, path, y * 12, 10) * (d.us.length - 12))
    for (let m = 0, at = i * months * 3; m < months; m++, at += 3) {
      chance[at] = hash01(sj, path, m, 40)
      chance[at + 1] = hash01(si, path, m, 32)
      chance[at + 2] = hash01(si, path, m, 34)
    }
  }
  const kept = { weeks: new Map(), wobble: new Map() }

  const weeks = (name, pool, block) =>
    keep(kept.weeks, `${name}|${block}`, 2, () => {
      const out = new Float32Array(paths * months)
      const unit = new Float64Array(5)
      for (let i = 0, at = 0; i < paths; i++)
        for (let m = 0; m < months; m++, at++) {
          let sum = 0
          for (let w = 0; w < 5; w++) {
            const n = m * 5 + w
            if (w === 0 || n % block === 0) unit[w] = hash01(ss, from + i, Math.floor(n / block), 50)
            else unit[w] = unit[w - 1]
            sum += pool[(Math.trunc(unit[w] * pool.length) + (n % block)) % pool.length] * (w < 4 ? 1 : 52.1786 / 12 - 4)
          }
          out[at] = sum
        }
      return out
    })

  const wobble = (spread) =>
    keep(kept.wobble, spread.join(), 1, () => {
      const loud = [...spread.keys()].filter((k) => spread[k] > 0)
      const out = new Float32Array(paths * months * loud.length)
      for (let i = 0, at = 0; i < paths; i++)
        for (let m = 0; m < months; m++) {
          const tech = normInv(hash01(sx, from + i, m, 20))
          for (const k of loud) {
            const z = k === 2 || k === 9 ? tech : normInv(hash01(sx, from + i, m, 21 + k))
            out[at++] = Math.exp(spread[k] * z - 0.5 * spread[k] * spread[k])
          }
        }
      return { loud, out }
    })

  return { from, months, years, seeds, start, chance, inflation, market, habit, weeks, wobble }
}

function keep(map, key, most, make) {
  if (!map.has(key)) {
    if (map.size >= most) map.delete(map.keys().next().value)
    map.set(key, make())
  }
  return map.get(key)
}

// ---- What stays the same for every life under one setting ----

function prepared(p, d, luck) {
  const beta = Float64Array.from(d.beta)
  const spread = new Float64Array(SLEEVES)
  const own = { 5: [p.beta_co, p.vol_co], 6: [p.beta_big, p.vol_big], 7: [p.beta_theme, p.vol_theme] }
  for (let k = 0; k < SLEEVES; k++) {
    let v = d.vol[k]
    if (own[k]) [beta[k], v] = own[k]
    const alone = Math.max(0, v * v - beta[k] * beta[k] * p.mkt_vol * p.mkt_vol)
    spread[k] = k > 7 || d.opening[k] > 0 || d.split[k] > 0 ? Math.sqrt(Math.log(1 + alone / 12)) : 0
  }
  const opening = Float64Array.from(d.opening)
  const basis = Float64Array.from(d.opening.slice(0, 8))
  basis[6] = d.opening[6] * p.big_basis_x
  basis[7] = d.opening[7] * 1.15
  const share = p.big_sell / p.big_plan
  const sold = d.opening[6] * p.big_sell
  if (sold > 0) {
    opening[6] -= sold
    basis[6] = Math.max(0, basis[6] - p.big_sold_cost * share)
    opening[0] += sold
    basis[0] += sold
  }
  if (p.big_dead > 0) opening[6] = 0
  const steady = p.infl_sd === 0 ? new Float64Array(luck.months) : null
  if (steady) {
    const step = 1 + ((1 + p.infl) ** (1 / 12) - 1)
    for (let m = 0, idx = 1; m < luck.months; m++) {
      idx *= step
      steady[m] = atFirstPay(p, idx)
    }
  }
  return {
    beta,
    opening,
    basis,
    steady,
    lossCf: p.loss_cf * share,
    mean: d.us.reduce((a, r) => a + r, 0) / d.us.length,
    hazard: 1 - (1 - p.layoff) ** (1 / 12),
    weeks: luck.weeks(p.spend_now > 0 ? 'now' : 'old', p.spend_now > 0 ? d.now : d.old, Math.trunc(p.spend_block)),
    wobble: luck.wobble(spread),
    b: new Float64Array(SLEEVES),
    paid: new Float64Array(8),
  }
}

const atFirstPay = (p, idx) => yearlyNet(p.gross * idx, idx, Math.min(p.k401_pct * p.gross * idx, p.k401_cap * idx), p.hsa_ee * 26 * idx, p.nc)

// ---- One life ----

function live(i, p, d, luck, set, r, watch) {
  const { us, checks, split, first } = d
  const { mark } = set
  const { b, paid: basis, beta, weeks } = set
  const { loud, out: noise } = set.wobble
  const { from, months, chance } = luck
  const [, si, , , sj] = luck.seeds
  const path = from + i
  const infl = p.infl + p.infl_sd * luck.inflation[i]
  const real = p.real_ret + p.real_ret_sd * luck.market[i]
  const inflM = (1 + infl) ** (1 / 12) - 1
  const adj = ((1 + real) / (1 + d.geo)) ** (1 / 12)
  const meanM = (1 + set.mean) * adj * (1 + inflM) - 1
  const spendMult = Math.exp(p.spend_logsd * luck.habit[i])
  const drag = p.drag / 12
  const last = watch ? watch.last : months
  b.set(set.opening)
  basis.set(set.basis)
  let lossCf = set.lossCf
  let gross = p.gross
  let fund = p.fund_start
  let checking = p.cash_start
  let card = p.card_start
  let outLeft = 0
  let uiLeft = 0
  let idx = 1
  let rentIdx = 1
  let peakMkt = 1
  let mkt = 1
  let y401 = 0
  let yhsa = 0
  let start = 0
  let peakV = 0
  let noiseAt = i * months * loud.length
  r.hit = MONTHS
  r.atGoal = r.netAtGoal = r.openAtGoal = r.lockedAtGoal = r.grossAtGoal = 0
  r.carry = r.interest = r.sent = r.sold = r.laidOff = r.worst = 0
  r.peakCard = card
  for (let m = 0; m < months && (r.hit === MONTHS || m <= last); m++) {
    const moy = m % 12
    if (moy === 0) y401 = yhsa = 0
    idx *= 1 + inflM
    if (m > 3 && moy === 3) rentIdx *= 1 + p.rent_growth + (infl - 0.03)

    // ---- Returns ----
    if (moy === 0) start = luck.start[i * luck.years + m / 12]
    const rUs = (1 + us[start + moy]) * adj * (1 + inflM) - 1
    mkt *= 1 + rUs
    if (mkt > peakMkt) peakMkt = mkt
    for (let k = 0, next = 0; k < SLEEVES; k++) {
      const g = Math.max(meanM + beta[k] * (rUs - meanM), -0.95)
      const own = loud[next] === k ? noise[noiseAt + next++] : 1
      b[k] *= (1 + g) * own - (k < 8 ? drag : 0)
    }
    noiseAt += loud.length
    if (m === Math.trunc(p.crash_month)) {
      mkt *= 1 - p.crash_pct
      for (let k = 0; k < SLEEVES; k++) b[k] *= (1 - p.crash_pct) ** beta[k]
    }

    // ---- Job ----
    const luckAt = (i * months + m) * 3
    if (outLeft === 0) {
      let event = false
      if (m === Math.trunc(p.force_layoff_month)) {
        outLeft = Math.trunc(p.force_layoff_len)
        event = true
      } else if (chance[luckAt] < (set.hazard * (1 + p.crash_link * (1 - mkt / peakMkt))) / (1 + p.crash_link * 0.09)) {
        outLeft = Math.max(1, Math.round(Math.exp(Math.log(p.out_median) + p.out_logsd * normInv(hash01(sj, path, m, 41)))))
        event = true
      }
      if (event) {
        uiLeft = p.ui_weeks
        if (m <= mark) r.laidOff++
      }
    }
    const working = outLeft === 0
    if (working) {
      if (p.raise_mode === 0) {
        if (moy === 3) gross *= 1 + p.raise_fixed
      } else {
        if (moy === 3 && hash01(si, path, m, 30) >= p.merit_zero)
          gross *= 1 + Math.max(0, p.merit_mean / (1 - p.merit_zero) + p.merit_sd * normInv(hash01(si, path, m, 31)))
        if (chance[luckAt + 1] < p.promo_rate / 12) gross *= 1 + Math.max(0, p.promo_raise + p.promo_sd * normInv(hash01(si, path, m, 33)))
        if (chance[luckAt + 2] < p.move_rate / 12)
          gross *= 1 + Math.max(p.move_floor, p.move_raise + p.move_sd * normInv(hash01(si, path, m, 35)))
      }
      if (m === Math.trunc(p.jump_month)) gross *= 1 + p.jump_pct
    }

    // ---- Pay ----
    const c = checks[m]
    let net
    let extra = 0
    if (working) {
      const cap = p.k401_cap * idx
      const year = yearlyNet(gross, idx, Math.min(p.k401_pct * gross, cap), p.hsa_ee * 26 * idx, p.nc)
      net = (year / 26 - p.other_check * idx) * c
      let k401 = Math.min(((p.k401_pct * gross) / 26) * c, Math.max(0, cap - y401))
      y401 += k401
      k401 += ((p.match_pct * gross) / 26) * c
      const hsa = Math.min((p.hsa_ee + p.hsa_er) * idx * c, Math.max(0, p.hsa_cap * idx - yhsa))
      yhsa += hsa
      b[8] += 0.8 * k401
      b[9] += 0.2 * k401
      b[10] += hsa
      extra = (year - (set.steady ? set.steady[m] : atFirstPay(p, idx))) / 12
    } else {
      const paidWeeks = Math.min(uiLeft, 52 / 12)
      net = paidWeeks * p.ui_week
      uiLeft -= paidWeeks
    }
    if (moy === 3 && lossCf > 0) {
      const used = Math.min(3000, lossCf)
      lossCf -= used
      net += used * (0.22 + p.nc)
    }
    let toFund = 0
    let redirect = 0
    if (working) {
      const want = p.fund_check * c
      toFund = Math.min(want, Math.max(0, p.fund_target - fund))
      redirect = want - toFund
    }
    fund = fund * (1 + 0.03 / 12) + toFund

    // ---- Spending ----
    let rent = p.rent * rentIdx
    let util = p.util * idx
    if (m < 3 && first[m] > 0) {
      rent = first[m]
      util = first[m + 3]
    }
    let spend = ((p.spend_level * spendMult * weeks[i * months + m]) / (52.1786 / 12)) * idx
    if (extra > 0) spend += (1 - p.save_share) * extra
    if (!working) spend = spend * 0.8 + p.cobra * idx
    if (m === Math.trunc(p.cost_month)) spend += p.cost * idx

    // ---- The card and the transfer ----
    const planned = Math.max(0, p.transfer * (p.transfer_index > 0 ? idx : 1) + p.save_share * extra + redirect)
    let send = 0
    if (p.cash_only > 0) send = working ? planned : 0
    else {
      const fee = (card * p.apr) / 12
      if (m <= mark) r.interest += fee
      checking += net - toFund - rent - util - spend - fee
      if (working) {
        const spare = Math.max(0, checking - p.buffer - card)
        send = p.policy === 0 ? planned : p.policy === 1 ? Math.min(planned, spare) : spare
        checking -= send
      }
      if (checking > p.buffer && card > 0) {
        const pay = Math.min(card, checking - p.buffer)
        card -= pay
        checking -= pay
      }
      if (checking < 0) {
        let need = -checking
        checking = 0
        if (!working) {
          const use = Math.min(fund, need)
          fund -= use
          need -= use
        } else {
          const put = Math.min(Math.max(0, p.card_limit * idx - card), need)
          card += put
          need -= put
        }
        if (need > 0) {
          const use = Math.min(fund, need)
          fund -= use
          need -= use
        }
        if (need > 0) {
          let tot = 0
          for (let k = 0; k < 8; k++) tot += b[k]
          const sell = Math.min(tot, need)
          if (tot > 0) {
            let gain = 0
            const f = sell / tot
            for (let k = 0; k < 8; k++) {
              gain += f * (b[k] - basis[k])
              b[k] *= 1 - f
              basis[k] *= 1 - f
            }
            if (gain < 0) lossCf -= gain
            else {
              const cut = Math.min(gain, lossCf)
              lossCf -= cut
              checking -= (gain - cut) * p.cg
            }
          }
          if (m <= mark) r.sold += sell
          need -= sell
          if (need > 0) card += need
        }
      }
      if (m <= mark) {
        if (card > 1) r.carry++
        if (card > r.peakCard) r.peakCard = card
      }
    }
    if (m === Math.trunc(p.lump_month)) send += p.lump * idx
    if (m <= mark) r.sent += send
    let total = b[8] + b[9] + b[10]
    for (let k = 0; k < 8; k++) {
      b[k] += send * split[k]
      basis[k] += send * split[k]
      total += b[k]
    }

    // ---- The trim rule for the big single stock ----
    if (total > 0 && p.big_trim_at > 0 && b[6] / total > p.big_trim_at) {
      const cut = b[6] - p.big_trim_to * total
      const f = cut / b[6]
      const gain = f * (b[6] - basis[6])
      basis[6] *= 1 - f
      b[6] -= cut
      b[0] += cut
      basis[0] += cut
      if (gain < 0) lossCf -= gain
      else {
        const use = Math.min(gain, lossCf)
        lossCf -= use
        checking -= (gain - use) * p.cg
      }
    }
    if (total >= p.goal && r.hit === MONTHS) r.hit = m
    if (m <= mark) {
      if (total > peakV) peakV = total
      if (peakV > 0 && 1 - total / peakV > r.worst) r.worst = 1 - total / peakV
      if (m === mark) {
        r.atGoal = total
        r.grossAtGoal = gross
        for (let k = 0; k < 8; k++) r.openAtGoal += b[k]
        r.lockedAtGoal = b[8] + b[9]
        r.netAtGoal = total + checking + fund - card
      }
    }
    if (watch && watch.slot[m] >= 0) watch.seen[watch.slot[m] * watch.paths + i] = total
    if (!working && outLeft > 0) {
      outLeft--
      if (outLeft === 0) gross *= 1 + Math.max(-0.5, p.reemp_mean + p.reemp_sd * normInv(hash01(sj, path, m, 42)))
    }
  }
  return r
}

// ---- The engine: draw the luck once, then ask as often as a slider moves ----

export const ageAt = (d, month) => Math.round(((d.age_months + 0.5 + month) / 12) * 100) / 100

const at = (sorted, q) => sorted[Math.round(q * (sorted.length - 1))]

export function engineFor(d, { paths = 4000, months = 240, step = 6, past = 36, seed = 11, from = 0 } = {}) {
  const luck = draws(d, paths, months, Array.isArray(seed) ? seed : Array(6).fill(seed), from)
  const ready = (over, age) => {
    const odd = Object.keys(over).filter((k) => !(k in d.params))
    if (odd.length) throw new RangeError(`The model has no ${odd.join(', ')}.`)
    const mark = age === undefined ? d.mark : Math.trunc(age * 12) - d.age_months
    if (!(mark > 0 && mark < months)) throw new RangeError('The goal age is outside the years this engine covers.')
    const p = { ...d.params, ...over }
    return [p, { ...prepared(p, d, luck), mark }]
  }

  const rows = (over = {}, count = paths) => {
    const [p, set] = ready(over)
    return Array.from({ length: count }, (_, i) => live(i, p, d, luck, set, {}, null))
  }

  const answer = (over = {}, count = paths, age = undefined) => {
    const [p, set] = ready(over, age)
    const { mark } = set
    const marks = []
    for (let m = step - 1; m <= Math.min(months - 1, mark + past); m += step) marks.push(m)
    const slot = new Int16Array(months).fill(-1)
    marks.forEach((m, k) => (slot[m] = k))
    const seen = new Float32Array(marks.length * count)
    const watch = { slot, seen, paths: count, last: Math.max(mark, marks.at(-1) ?? 0) }
    const hits = new Int16Array(count)
    const ends = new Float32Array(count)
    const sum = { carry: 0, interest: 0, sent: 0 }
    const r = {}
    for (let i = 0; i < count; i++) {
      live(i, p, d, luck, set, r, watch)
      hits[i] = r.hit
      ends[i] = r.netAtGoal
      for (const k in sum) sum[k] += r[k]
    }
    hits.sort()
    const by = (month) => hits.reduce((n, h) => n + (h <= month ? 1 : 0), 0) / count
    const when = (q) => {
      const month = at(hits, q)
      return month >= MONTHS ? null : { month, age: ageAt(d, month) }
    }
    const share = by(mark)
    return {
      paths: count,
      share,
      near: by(mark + 24) - share,
      early: when(0.25),
      mid: when(0.5),
      late: when(0.75),
      arrive: Array.from({ length: 100 }, (_, i) => hits[Math.floor(((i + 0.5) / 100) * count)]).map((month) => (month >= MONTHS ? null : month)),
      lines: marks.map((month, k) => {
        const s = seen.subarray(k * count, (k + 1) * count).sort()
        return { month, p10: at(s, 0.1), p50: at(s, 0.5), p90: at(s, 0.9) }
      }),
      net: at(ends.sort(), 0.5),
      sent: sum.sent / count / (mark + 1),
      carried: sum.carry / count,
      interest: sum.interest / count,
    }
  }

  return { rows, answer, paths, months }
}
