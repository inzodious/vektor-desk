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
  for (let i = 0; i < 7; i++) {
    const hi = TOPS[i] * idx
    if (base > lo) tax += (Math.min(base, hi) - lo) * RATES[i]
    lo = hi
  }
  const wage = gross - hsa
  const fica = 0.062 * Math.min(wage, 184500 * idx) + 0.0145 * wage + 0.009 * Math.max(0, wage - 200000)
  return gross - k401 - hsa - tax - fica - nc * Math.max(0, gross - k401 - hsa - 12750)
}

// ---- One life ----

export function one(path, p, seeds, d, horizon = MONTHS) {
  const [sm, si, ss, sx, sj, sw] = seeds
  const { us, geo, checks, split, first, mark } = d
  const n = us.length
  const infl = p.infl + p.infl_sd * normInv(hash01(sw, path, 0, 1))
  const real = p.real_ret + p.real_ret_sd * normInv(hash01(sw, path, 0, 2))
  const inflM = (1 + infl) ** (1 / 12) - 1
  const adj = ((1 + real) / (1 + geo)) ** (1 / 12)
  let sum = 0
  for (let i = 0; i < n; i++) sum += us[i]
  const meanM = (1 + sum / n) * adj * (1 + inflM) - 1
  const spendMult = Math.exp(p.spend_logsd * normInv(hash01(ss, path, 0, 3)))
  const b = Float64Array.from(d.opening)
  const basis = Float64Array.from(d.opening.slice(0, 8))
  basis[6] = d.opening[6] * p.big_basis_x
  basis[7] = d.opening[7] * 1.15
  const share = p.big_sell / p.big_plan
  let lossCf = p.loss_cf * share
  const sold = d.opening[6] * p.big_sell
  if (sold > 0) {
    b[6] -= sold
    basis[6] = Math.max(0, basis[6] - p.big_sold_cost * share)
    b[0] += sold
    basis[0] += sold
  }
  if (p.big_dead > 0) b[6] = 0
  const bt = Float64Array.from(d.beta)
  const rs = new Float64Array(11)
  const own = { 5: [p.beta_co, p.vol_co], 6: [p.beta_big, p.vol_big], 7: [p.beta_theme, p.vol_theme] }
  for (let k = 0; k < 11; k++) {
    let v = d.vol[k]
    if (own[k]) [bt[k], v] = own[k]
    const rv2 = Math.max(0, v * v - bt[k] * bt[k] * p.mkt_vol * p.mkt_vol)
    rs[k] = Math.sqrt(Math.log(1 + rv2 / 12))
  }
  const pool = p.spend_now > 0 ? d.now : d.old
  const bl = Math.trunc(p.spend_block)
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
  const r = { hit: MONTHS, atGoal: 0, netAtGoal: 0, openAtGoal: 0, lockedAtGoal: 0, carry: 0, interest: 0, sent: 0, sold: 0, laidOff: 0, worst: 0, peakCard: card, grossAtGoal: 0, yearly: [] }
  for (let m = 0; m < horizon; m++) {
    const moy = m % 12
    if (moy === 0) y401 = yhsa = 0
    idx *= 1 + inflM
    if (m > 3 && moy === 3) rentIdx *= 1 + p.rent_growth + (infl - 0.03)

    // ---- Returns ----
    if (moy === 0) start = Math.floor(hash01(sm, path, m, 10) * (n - 12))
    const rUs = (1 + us[start + moy]) * adj * (1 + inflM) - 1
    mkt *= 1 + rUs
    peakMkt = Math.max(peakMkt, mkt)
    const tech = normInv(hash01(sx, path, m, 20))
    for (let k = 0; k < 11; k++) {
      const z = k === 2 || k === 9 ? tech : rs[k] === 0 ? 0 : normInv(hash01(sx, path, m, 21 + k))
      let g = meanM + bt[k] * (rUs - meanM)
      g = (1 + Math.max(g, -0.95)) * Math.exp(rs[k] * z - 0.5 * rs[k] * rs[k]) - 1
      if (k < 8) g -= p.drag / 12
      b[k] *= 1 + g
    }

    // ---- Job ----
    if (outLeft === 0) {
      const dd = 1 - mkt / peakMkt
      const haz = ((1 - (1 - p.layoff) ** (1 / 12)) * (1 + p.crash_link * dd)) / (1 + p.crash_link * 0.09)
      let event = false
      if (m === Math.trunc(p.force_layoff_month)) {
        outLeft = Math.trunc(p.force_layoff_len)
        event = true
      } else if (hash01(sj, path, m, 40) < haz) {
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
        if (hash01(si, path, m, 32) < p.promo_rate / 12) gross *= 1 + Math.max(0, p.promo_raise + p.promo_sd * normInv(hash01(si, path, m, 33)))
        if (hash01(si, path, m, 34) < p.move_rate / 12)
          gross *= 1 + Math.max(p.move_floor, p.move_raise + p.move_sd * normInv(hash01(si, path, m, 35)))
      }
      if (m === Math.trunc(p.jump_month)) gross *= 1 + p.jump_pct
    }

    // ---- Pay ----
    const cap = p.k401_cap * idx
    const hsaY = p.hsa_ee * 26 * idx
    const c = checks[m]
    let net
    let extra = 0
    if (working) {
      const year = yearlyNet(gross, idx, Math.min(p.k401_pct * gross, cap), hsaY, p.nc)
      net = (year / 26 - p.other_check * idx) * c
      let k401 = Math.min(((p.k401_pct * gross) / 26) * c, Math.max(0, cap - y401))
      y401 += k401
      k401 += ((p.match_pct * gross) / 26) * c
      const hsa = Math.min((p.hsa_ee + p.hsa_er) * idx * c, Math.max(0, p.hsa_cap * idx - yhsa))
      yhsa += hsa
      b[8] += 0.8 * k401
      b[9] += 0.2 * k401
      b[10] += hsa
      const then = p.gross * idx
      extra = year / 12 - yearlyNet(then, idx, Math.min(p.k401_pct * then, cap), hsaY, p.nc) / 12
    } else {
      const weeks = Math.min(uiLeft, 52 / 12)
      net = weeks * p.ui_week
      uiLeft -= weeks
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
    let weeksSum = 0
    for (let w = 0; w < 5; w++) {
      const at = m * 5 + w
      const u = hash01(ss, path, Math.floor(at / bl), 50)
      weeksSum += pool[(Math.trunc(u * pool.length) + (at % bl)) % pool.length] * (w < 4 ? 1 : 52.1786 / 12 - 4)
    }
    let spend = ((p.spend_level * spendMult * weeksSum) / (52.1786 / 12)) * idx
    if (extra > 0) spend += (1 - p.save_share) * extra
    if (!working) spend = spend * 0.8 + p.cobra * idx

    // ---- The card and the transfer ----
    const planned = Math.max(0, p.transfer * (p.transfer_index > 0 ? idx : 1) + p.save_share * extra + redirect)
    let send = 0
    if (p.cash_only > 0) send = working ? planned : 0
    else {
      const fee = (card * p.apr) / 12
      if (m <= mark) r.interest += fee
      checking += net - toFund - rent - util - spend - fee
      const spare = checking - p.buffer - card
      if (working) {
        send = p.policy === 0 ? planned : p.policy === 1 ? Math.min(planned, Math.max(0, spare)) : Math.max(0, spare)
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
        r.peakCard = Math.max(r.peakCard, card)
      }
    }
    if (m === Math.trunc(p.lump_month)) send += p.lump * idx
    if (m <= mark) r.sent += send
    let total = 0
    for (let k = 0; k < 11; k++) {
      if (k < 8) {
        b[k] += send * split[k]
        basis[k] += send * split[k]
      }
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
    peakV = Math.max(peakV, total)
    if (peakV > 0 && m <= mark) r.worst = Math.max(r.worst, 1 - total / peakV)
    if (total >= p.goal && r.hit === MONTHS) r.hit = m
    if (moy === 11) r.yearly.push(total)
    if (m === mark) {
      r.atGoal = total
      r.grossAtGoal = gross
      for (let k = 0; k < 8; k++) r.openAtGoal += b[k]
      r.lockedAtGoal = b[8] + b[9]
      r.netAtGoal = total + checking + fund - card
    }
    if (!working && outLeft > 0) {
      outLeft--
      if (outLeft === 0) gross *= 1 + Math.max(-0.5, p.reemp_mean + p.reemp_sd * normInv(hash01(sj, path, m, 42)))
    }
  }
  return r
}

// ---- Runs ----

export function run(d, over = {}, { paths = 2000, seed = 11, from = 0, horizon = MONTHS } = {}) {
  const p = { ...d.params, ...over }
  const seeds = Array.isArray(seed) ? seed : Array(6).fill(seed)
  return Array.from({ length: paths }, (_, i) => one(from + i, p, seeds, d, horizon))
}

const middle = (rows, key, at = 0.5) => {
  const v = rows.map((r) => r[key]).sort((a, b) => a - b)
  const x = at * (v.length - 1)
  const i = Math.floor(x)
  return v[i] + (v[Math.min(i + 1, v.length - 1)] - v[i]) * (x - i)
}

export function summary(rows, d) {
  const by = (month) => rows.filter((r) => r.hit <= month).length / rows.length
  const hit = rows.map((r) => r.hit).sort((a, b) => a - b)[Math.ceil(0.5 * (rows.length - 1))]
  const years = rows.map((r) => r.yearly)
  return {
    chance: by(d.mark),
    later: [12, 24, 36].map((months) => by(d.mark + months)),
    med_month: hit >= MONTHS ? null : hit,
    med_age: hit >= MONTHS ? null : Math.round(((d.age_months + 0.5 + hit) / 12) * 100) / 100,
    at_goal: [0.1, 0.5, 0.9].map((q) => middle(rows, 'atGoal', q)),
    net_at_goal: middle(rows, 'netAtGoal'),
    carry_months: middle(rows, 'carry'),
    interest: middle(rows, 'interest'),
    sent_month: rows.reduce((a, r) => a + r.sent, 0) / rows.length / (d.mark + 1),
    fan: years[0].map((_, y) => [0.1, 0.5, 0.9].map((q) => middle(years, y, q))),
  }
}
