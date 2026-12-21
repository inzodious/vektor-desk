import json
import math
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from numba import njit, prange

MONTHS = 360
M35 = 78

# ---- Parameters ----

DEFAULTS = {
    "infl": 0.03,
    "infl_sd": 0.0,
    "real_ret": 0.035,
    "real_ret_sd": 0.0,
    "cash_only": 0.0,
    "gross": 90000.0,
    "raise_mode": 1.0,
    "raise_fixed": 0.10,
    "jump_month": -1.0,
    "jump_pct": 1.0,
    "merit_mean": 0.033,
    "merit_zero": 0.15,
    "merit_sd": 0.012,
    "promo_rate": 0.09,
    "promo_raise": 0.09,
    "promo_sd": 0.03,
    "move_rate": 0.13,
    "move_raise": 0.07,
    "move_sd": 0.08,
    "move_floor": -0.10,
    "layoff": 0.06,
    "out_median": 3.2,
    "out_logsd": 0.75,
    "reemp_mean": -0.03,
    "reemp_sd": 0.13,
    "crash_link": 4.0,
    "force_layoff_month": -1.0,
    "force_layoff_len": 0.0,
    "ui_week": 350.0,
    "ui_weeks": 12.0,
    "cobra": 550.0,
    "k401_pct": 0.06,
    "match_pct": 0.03,
    "k401_cap": 25500.0,
    "hsa_ee": 100.0,
    "hsa_er": 25.0,
    "hsa_cap": 4500.0,
    "other_check": 0.0,
    "nc": 0.0399,
    "fund_check": 200.0,
    "fund_target": 10000.0,
    "fund_start": 1000.0,
    "spend_now": 1.0,
    "spend_level": 2500.0,
    "spend_logsd": 0.094,
    "spend_block": 3.0,
    "rent": 1200.0,
    "util": 150.0,
    "rent_growth": 0.035,
    "policy": 0.0,
    "transfer": 1500.0,
    "transfer_index": 1.0,
    "save_share": 1.0,
    "buffer": 500.0,
    "apr": 0.24,
    "card_limit": 12000.0,
    "cash_start": 1000.0,
    "card_start": 0.0,
    "big_sell": 0.5,
    "big_trim_at": 0.15,
    "big_trim_to": 0.10,
    "big_dead": 0.0,
    "big_plan": 0.5,
    "big_sold_cost": 8000.0,
    "loss_cf": 0.0,
    "big_basis_x": 2.0,
    "cg": 0.19,
    "drag": 0.0022,
    "beta_big": 2.0,
    "vol_big": 0.8,
    "beta_theme": 1.15,
    "vol_theme": 0.27,
    "beta_co": 1.4,
    "vol_co": 0.36,
    "mkt_vol": 0.167,
    "goal": 1e6,
    "lump_month": -1.0,
    "lump": 0.0,
    "crash_month": -1.0,
    "crash_pct": 0.35,
    "cost_month": -1.0,
    "cost": 0.0,
}
NAMES = list(DEFAULTS)
P = {n: i for i, n in enumerate(NAMES)}
(
    P_INFL,
    P_INFL_SD,
    P_REAL,
    P_REAL_SD,
    P_CASH_ONLY,
    P_GROSS,
    P_RAISE_MODE,
    P_RAISE_FIXED,
    P_JUMP_M,
    P_JUMP,
    P_MERIT,
    P_MERIT_ZERO,
    P_MERIT_SD,
    P_PROMO,
    P_PROMO_R,
    P_PROMO_SD,
    P_MOVE,
    P_MOVE_R,
    P_MOVE_SD,
    P_MOVE_FLOOR,
    P_LAYOFF,
    P_OUT_MED,
    P_OUT_SD,
    P_RE_M,
    P_RE_SD,
    P_CRASH,
    P_FORCE_M,
    P_FORCE_L,
    P_UI,
    P_UI_W,
    P_COBRA,
    P_K401,
    P_MATCH,
    P_K401_CAP,
    P_HSA_EE,
    P_HSA_ER,
    P_HSA_CAP,
    P_OTHER,
    P_NC,
    P_FUND,
    P_FUND_T,
    P_FUND_START,
    P_SPEND_NOW,
    P_SPEND,
    P_SPEND_SD,
    P_BLOCK,
    P_RENT,
    P_UTIL,
    P_RENT_G,
    P_POLICY,
    P_TRANSFER,
    P_T_IDX,
    P_SAVE,
    P_BUFFER,
    P_APR,
    P_LIMIT,
    P_CASH,
    P_CARD,
    P_BIG_SELL,
    P_TRIM_AT,
    P_TRIM_TO,
    P_BIG_DEAD,
    P_BIG_PLAN,
    P_BIG_COST,
    P_LOSS,
    P_BIG_BASIS,
    P_CG,
    P_DRAG,
    P_B_BIG,
    P_V_BIG,
    P_B_THEME,
    P_V_THEME,
    P_B_CO,
    P_V_CO,
    P_MKT_VOL,
    P_GOAL,
    P_LUMP_M,
    P_LUMP,
    P_CRASH_M,
    P_CRASH_PCT,
    P_COST_M,
    P_COST,
) = range(len(DEFAULTS))
SLEEVES = ["US funds", "SCHD", "FTEC", "FTIHX", "BRK.B", "Companies", "Big stock", "Themes", "401(k) S&P", "401(k) tech", "HSA"]
OPENING = np.array([12000.0, 0.0, 2000.0, 2000.0, 1000.0, 1000.0, 5000.0, 2000.0, 3000.0, 1000.0, 1000.0])
FIRST = np.zeros(6)
SPLIT = np.array([0.64, 0.0, 0.08, 0.08, 0.10, 0.10, 0.0, 0.0])
BETA = np.array([1.0, 0.5, 1.52, 0.75, 0.37, 1.4, 2.61, 1.15, 1.0, 1.53, 1.0])
VOL = np.array([0.167, 0.141, 0.271, 0.158, 0.168, 0.36, 1.142, 0.27, 0.167, 0.277, 0.167])
GROUPS = ["market", "income", "spending", "single stocks", "job loss", "outlook"]
G_MKT, G_INC, G_SPEND, G_IDIO, G_JOB, G_WORLD = range(6)
OUT = [
    "hit",
    "hit_real",
    "at35",
    "at35_real",
    "at30",
    "at40",
    "short_months",
    "carry_months",
    "interest",
    "sent35",
    "laid_off35",
    "out_months35",
    "gross35",
    "forced_sale",
    "worst_dd",
    "peak_card",
    "real_ret",
    "planned35",
    "spend_ratio",
    "carried_first12",
    "open35",
    "locked35",
    "hsa35",
    "net35",
    "fund_low",
]
COL = {n: i for i, n in enumerate(OUT)}
NOUT = len(OUT)
(
    O_HIT,
    O_HITR,
    O_AT35,
    O_AT35R,
    O_AT30,
    O_AT40,
    O_SHORT,
    O_CARRY,
    O_INT,
    O_SENT,
    O_LAID,
    O_OUTM,
    O_GROSS35,
    O_FORCED,
    O_DD,
    O_PEAKC,
    O_REALR,
    O_PLANNED,
    O_SPENDR,
    O_CARRY12,
    O_OPEN,
    O_LOCKED,
    O_HSA,
    O_NET,
    O_FUND_LOW,
) = range(NOUT)


def vector(**over):
    bad = set(over) - set(DEFAULTS)
    if bad:
        raise KeyError(bad)
    return np.array([float({**DEFAULTS, **over}[n]) for n in NAMES])


def paychecks():
    out, day = np.zeros(MONTHS), date(2027, 1, 15)
    while True:
        m = (day.year - 2027) * 12 + day.month - 1
        if m >= MONTHS:
            return out
        out[m] += 1
        day += timedelta(days=14)


CHECKS = paychecks()


# ---- Random numbers: one 32-bit hash per (seed, path, month, stream) ----


@njit(inline="always")
def hash01(seed, path, step, stream):
    m = np.uint64(0xFFFFFFFF)
    x = np.uint64(seed) * np.uint64(0x9E3779B1) & m
    x = (x ^ np.uint64(path)) * np.uint64(0x85EBCA77) & m
    x = x ^ (x >> np.uint64(15))
    x = (x + np.uint64(step) * np.uint64(0xC2B2AE3D)) & m
    x = x * np.uint64(0x27D4EB2F) & m
    x = x ^ (x >> np.uint64(13))
    x = (x ^ (np.uint64(stream) * np.uint64(0x165667B1) & m)) * np.uint64(0x85EBCA77) & m
    x = x ^ (x >> np.uint64(16))
    x = x * np.uint64(0xC2B2AE35) & m
    x = x ^ (x >> np.uint64(13))
    x = x * np.uint64(0x9E3779B1) & m
    x = x ^ (x >> np.uint64(16))
    return (float(x) + 0.5) / 4294967296.0


@njit(inline="always")
def norm_inv(p):
    if p < 0.02425:
        q = math.sqrt(-2 * math.log(p))
        return (
            ((((-7.784894002430293e-03 * q - 3.223964580411365e-01) * q - 2.400758277161838) * q - 2.549732539343734) * q + 4.374664141464968) * q
            + 2.938163982698783
        ) / ((((7.784695709041462e-03 * q + 3.224671290700398e-01) * q + 2.445134137142996) * q + 3.754408661907416) * q + 1)
    if p > 0.97575:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(
            ((((-7.784894002430293e-03 * q - 3.223964580411365e-01) * q - 2.400758277161838) * q - 2.549732539343734) * q + 4.374664141464968) * q
            + 2.938163982698783
        ) / ((((7.784695709041462e-03 * q + 3.224671290700398e-01) * q + 2.445134137142996) * q + 3.754408661907416) * q + 1)
    q = p - 0.5
    r = q * q
    return (
        (
            ((((-3.969683028665376e01 * r + 2.209460984245205e02) * r - 2.759285104469687e02) * r + 1.383577518672690e02) * r - 3.066479806614716e01) * r
            + 2.506628277459239
        )
        * q
        / (((((-5.447609879822406e01 * r + 1.615858368580409e02) * r - 1.556989798598866e02) * r + 6.680131188771972e01) * r - 1.328068155288572e01) * r + 1)
    )


# ---- Take-home pay: 2026 brackets, moved up with prices ----


@njit
def yearly_net(gross, idx, k401, hsa_ee, nc):
    fed_base = max(0.0, gross - k401 - hsa_ee - 16100.0 * idx)
    tax = 0.0
    lo = 0.0
    tops = (12400.0, 50400.0, 105700.0, 201775.0, 256225.0, 640600.0, 1e12)
    rates = (0.10, 0.12, 0.22, 0.24, 0.32, 0.35, 0.37)
    for i in range(7):
        hi = tops[i] * idx
        if fed_base > lo:
            tax += (min(fed_base, hi) - lo) * rates[i]
        lo = hi
    wage = gross - hsa_ee
    fica = 0.062 * min(wage, 184500.0 * idx) + 0.0145 * wage + 0.009 * max(0.0, wage - 200000.0)
    state = nc * max(0.0, gross - k401 - hsa_ee - 12750.0)
    return gross - k401 - hsa_ee - tax - fica - state


# ---- One path ----


@njit
def one(path, p, seeds, us, geo, pool_now, pool_old, checks, opening, split, beta, vol, alpha, first, series, keep, out):
    sm, si, ss, sx, sj, sw = seeds[0], seeds[1], seeds[2], seeds[3], seeds[4], seeds[5]
    infl_y = p[P_INFL] + p[P_INFL_SD] * norm_inv(hash01(sw, path, 0, 1))
    real_y = p[P_REAL] + p[P_REAL_SD] * norm_inv(hash01(sw, path, 0, 2))
    infl_m = (1 + infl_y) ** (1 / 12) - 1
    adj = ((1 + real_y) / (1 + geo)) ** (1 / 12)
    mean_m = 0.0
    n = len(us)
    for i in range(n):
        mean_m += (1 + us[i]) * adj * (1 + infl_m) - 1
    mean_m /= n
    spend_mult = math.exp(p[P_SPEND_SD] * norm_inv(hash01(ss, path, 0, 3)))
    b = np.empty(11)
    basis = np.empty(8)
    for k in range(11):
        b[k] = opening[k]
    for k in range(8):
        basis[k] = opening[k]
    basis[6] = opening[6] * p[P_BIG_BASIS]
    basis[7] = opening[7] * 1.15
    share = p[P_BIG_SELL] / p[P_BIG_PLAN]
    loss_cf = p[P_LOSS] * share
    sold = opening[6] * p[P_BIG_SELL]
    if sold > 0:
        b[6] -= sold
        basis[6] = max(0.0, basis[6] - p[P_BIG_COST] * share)
        b[0] += sold
        basis[0] += sold
    if p[P_BIG_DEAD] > 0:
        b[6] = 0.0
    bt = np.empty(11)
    rs = np.empty(11)
    mv = p[P_MKT_VOL]
    for k in range(11):
        bt[k] = beta[k]
        v = vol[k]
        if k == 6:
            bt[k], v = p[P_B_BIG], p[P_V_BIG]
        elif k == 7:
            bt[k], v = p[P_B_THEME], p[P_V_THEME]
        elif k == 5:
            bt[k], v = p[P_B_CO], p[P_V_CO]
        rv = math.sqrt(max(0.0, v * v - bt[k] * bt[k] * mv * mv))
        rs[k] = math.sqrt(math.log(1 + rv * rv / 12))
    gross = p[P_GROSS]
    fund, checking, card = p[P_FUND_START], p[P_CASH], p[P_CARD]
    out_left, ui_left = 0, 0.0
    idx, rent_idx = 1.0, 1.0
    peak_mkt, mkt = 1.0, 1.0
    y401 = yhsa = 0.0
    hit = hit_real = MONTHS
    short = carry = 0
    interest = sent = 0.0
    laid = 0
    out_months = 0
    forced = 0.0
    worst = 0.0
    peak_card = card
    carried12 = 0
    planned = 0.0
    peak_v = 0.0
    n_now, n_old = len(pool_now), len(pool_old)
    start = 0
    out[path, O_AT30] = out[path, O_AT35] = out[path, O_AT35R] = out[path, O_AT40] = 0.0
    for m in range(MONTHS):
        moy = m % 12
        if moy == 0:
            y401 = yhsa = 0.0
        idx *= 1 + infl_m
        if m > 3 and moy == 3:
            rent_idx *= 1 + p[P_RENT_G] + (infl_y - 0.03)

        # returns on what is already there
        if m % 12 == 0:
            start = int(hash01(sm, path, m, 10) * (n - 12))
        r_us = (1 + us[start + m % 12]) * adj * (1 + infl_m) - 1
        mkt *= 1 + r_us
        peak_mkt = max(peak_mkt, mkt)
        tech = norm_inv(hash01(sx, path, m, 20))
        for k in range(11):
            z = tech if (k == 2 or k == 9) else (0.0 if rs[k] == 0.0 else norm_inv(hash01(sx, path, m, 21 + k)))
            r = mean_m + bt[k] * (r_us - mean_m)
            r = (1 + max(r, -0.95)) * math.exp(rs[k] * z - 0.5 * rs[k] * rs[k]) - 1
            if k < 8:
                r -= p[P_DRAG] / 12
            b[k] *= 1 + r + alpha[k] / 12
        if m == int(p[P_CRASH_M]):
            mkt *= 1 - p[P_CRASH_PCT]
            for k in range(11):
                b[k] *= (1 - p[P_CRASH_PCT]) ** bt[k]

        # job
        event = False
        if out_left == 0:
            dd = 1 - mkt / peak_mkt
            haz = 1 - (1 - p[P_LAYOFF]) ** (1 / 12)
            haz *= (1 + p[P_CRASH] * dd) / (1 + p[P_CRASH] * 0.09)
            u = hash01(sj, path, m, 40)
            if m == int(p[P_FORCE_M]):
                out_left = int(p[P_FORCE_L])
                event = True
            elif u < haz:
                out_left = max(1, int(round(math.exp(math.log(p[P_OUT_MED]) + p[P_OUT_SD] * norm_inv(hash01(sj, path, m, 41))))))
                event = True
            if event:
                ui_left = p[P_UI_W]
                if m <= 78:
                    laid += 1
        working = out_left == 0
        if working:
            if p[P_RAISE_MODE] == 0:
                if moy == 3:
                    gross *= 1 + p[P_RAISE_FIXED]
            else:
                if moy == 3 and hash01(si, path, m, 30) >= p[P_MERIT_ZERO]:
                    gross *= 1 + max(0.0, p[P_MERIT] / (1 - p[P_MERIT_ZERO]) + p[P_MERIT_SD] * norm_inv(hash01(si, path, m, 31)))
                if hash01(si, path, m, 32) < p[P_PROMO] / 12:
                    gross *= 1 + max(0.0, p[P_PROMO_R] + p[P_PROMO_SD] * norm_inv(hash01(si, path, m, 33)))
                if hash01(si, path, m, 34) < p[P_MOVE] / 12:
                    gross *= 1 + max(p[P_MOVE_FLOOR], p[P_MOVE_R] + p[P_MOVE_SD] * norm_inv(hash01(si, path, m, 35)))
            if m == int(p[P_JUMP_M]):
                gross *= 1 + p[P_JUMP]

        # pay
        k401 = hsa = 0.0
        base_year = p[P_GROSS] * idx
        k401_y = min(p[P_K401] * gross, p[P_K401_CAP] * idx)
        hsa_y = p[P_HSA_EE] * 26 * idx
        if working:
            c = checks[m]
            net = (yearly_net(gross, idx, k401_y, hsa_y, p[P_NC]) / 26 - p[P_OTHER] * idx) * c
            k401 = min((p[P_K401] * gross / 26) * c, max(0.0, p[P_K401_CAP] * idx - y401))
            y401 += k401
            k401 += p[P_MATCH] * gross / 26 * c
            hsa = min((p[P_HSA_EE] + p[P_HSA_ER]) * idx * c, max(0.0, p[P_HSA_CAP] * idx - yhsa))
            yhsa += hsa
            b[8] += 0.8 * k401
            b[9] += 0.2 * k401
            b[10] += hsa
            net_smooth = yearly_net(gross, idx, k401_y, hsa_y, p[P_NC]) / 12
        else:
            weeks = min(ui_left, 52 / 12)
            net = weeks * p[P_UI]
            ui_left -= weeks
            net_smooth = 0.0
            if m <= 78:
                out_months += 1
        base_net = yearly_net(base_year, idx, min(p[P_K401] * base_year, p[P_K401_CAP] * idx), hsa_y, p[P_NC]) / 12
        extra = net_smooth - base_net if working else 0.0
        if moy == 3 and loss_cf > 0:
            used = min(3000.0, loss_cf)
            loss_cf -= used
            net += used * (0.22 + p[P_NC])

        # emergency fund
        to_fund = 0.0
        redirect = 0.0
        if working:
            want = p[P_FUND] * checks[m]
            to_fund = min(want, max(0.0, p[P_FUND_T] - fund))
            redirect = want - to_fund
        fund = fund * (1 + 0.03 / 12) + to_fund

        # spending
        rent = p[P_RENT] * rent_idx
        util = p[P_UTIL] * idx
        if m < 3 and first[m] > 0:
            rent, util = first[m], first[m + 3]
        weeks_sum = 0.0
        bl = int(p[P_BLOCK])
        for w in range(5):
            at = m * 5 + w
            block = at // bl
            u = hash01(ss, path, block, 50)
            x = pool_now[(int(u * n_now) + at % bl) % n_now] if p[P_SPEND_NOW] > 0 else pool_old[(int(u * n_old) + at % bl) % n_old]
            weeks_sum += x * (1.0 if w < 4 else 52.1786 / 12 - 4)
        spend = p[P_SPEND] * spend_mult * weeks_sum / (52.1786 / 12) * idx
        if extra > 0:
            spend += (1 - p[P_SAVE]) * extra
        if not working:
            spend = spend * 0.8 + p[P_COBRA] * idx
        if m == int(p[P_COST_M]):
            spend += p[P_COST] * idx

        # cash
        planned_transfer = p[P_TRANSFER] * (idx if p[P_T_IDX] > 0 else 1.0) + p[P_SAVE] * extra + redirect
        planned_transfer = max(0.0, planned_transfer)
        send = 0.0
        if p[P_CASH_ONLY] > 0:
            send = planned_transfer if working else 0.0
        else:
            fee = card * p[P_APR] / 12
            if m <= 78:
                interest += fee
            checking += net - to_fund - rent - util - spend - fee
            spare = checking - p[P_BUFFER] - card
            if working:
                if p[P_POLICY] == 0:
                    send = planned_transfer
                elif p[P_POLICY] == 1:
                    send = min(planned_transfer, max(0.0, spare))
                else:
                    send = max(0.0, spare)
                checking -= send
            if checking > p[P_BUFFER] and card > 0:
                pay = min(card, checking - p[P_BUFFER])
                card -= pay
                checking -= pay
            if checking < 0:
                need = -checking
                checking = 0.0
                if not working:
                    use = min(fund, need)
                    fund -= use
                    need -= use
                if working:
                    room = max(0.0, p[P_LIMIT] * idx - card)
                    put = min(room, need)
                    card += put
                    need -= put
                if need > 0:
                    use = min(fund, need)
                    fund -= use
                    need -= use
                if need > 0:
                    tot = 0.0
                    for k in range(8):
                        tot += b[k]
                    sell = min(tot, need)
                    if tot > 0:
                        gain = 0.0
                        f = sell / tot
                        for k in range(8):
                            gain += f * (b[k] - basis[k])
                            b[k] *= 1 - f
                            basis[k] *= 1 - f
                        if gain < 0:
                            loss_cf -= gain
                        else:
                            cut = min(gain, loss_cf)
                            loss_cf -= cut
                            checking -= (gain - cut) * p[P_CG]
                    if m <= 78:
                        forced += sell
                    need -= sell
                    if need > 0:
                        card += need
            if card > 1.0:
                if m <= 78:
                    carry += 1
                if m < 12:
                    carried12 += 1
            peak_card = max(peak_card, card) if m <= 78 else peak_card
        if m == int(p[P_LUMP_M]):
            send += p[P_LUMP] * idx
        if m <= 78:
            sent += send
            planned += planned_transfer if working else 0.0
            if working and send < 0.98 * planned_transfer:
                short += 1
        for k in range(8):
            b[k] += send * split[k]
            basis[k] += send * split[k]

        # the trim rule for the big single stock
        total = 0.0
        for k in range(11):
            total += b[k]
        if total > 0 and p[P_TRIM_AT] > 0 and b[6] / total > p[P_TRIM_AT]:
            cut = b[6] - p[P_TRIM_TO] * total
            f = cut / b[6]
            gain = f * (b[6] - basis[6])
            basis[6] *= 1 - f
            b[6] -= cut
            b[0] += cut
            basis[0] += cut
            if gain < 0:
                loss_cf -= gain
            else:
                use = min(gain, loss_cf)
                loss_cf -= use
                checking -= (gain - use) * p[P_CG]
        peak_v = max(peak_v, total)
        if peak_v > 0 and m <= 78:
            worst = max(worst, 1 - total / peak_v)
        if keep:
            series[path, m] = total
        if total >= p[P_GOAL] and hit == MONTHS:
            hit = m
        if total >= p[P_GOAL] * idx and hit_real == MONTHS:
            hit_real = m
        if m == 18:
            out[path, O_AT30] = total
        if m == 78:
            out[path, O_AT35] = total
            out[path, O_AT35R] = total / idx
            out[path, O_GROSS35] = gross
            for k in range(8):
                out[path, O_OPEN] += b[k]
            out[path, O_LOCKED] = b[8] + b[9]
            out[path, O_HSA] = b[10]
            out[path, O_NET] = total + checking + fund - card
        if m == 138:
            out[path, O_AT40] = total
        if not working and out_left > 0:
            out_left -= 1
            if out_left == 0:
                gross *= 1 + max(-0.5, p[P_RE_M] + p[P_RE_SD] * norm_inv(hash01(sj, path, m, 42)))
    out[path, O_HIT] = hit
    out[path, O_HITR] = hit_real
    out[path, O_SHORT] = short
    out[path, O_CARRY] = carry
    out[path, O_INT] = interest
    out[path, O_SENT] = sent
    out[path, O_LAID] = laid
    out[path, O_OUTM] = out_months
    out[path, O_FORCED] = forced
    out[path, O_DD] = worst
    out[path, O_PEAKC] = peak_card
    out[path, O_REALR] = real_y
    out[path, O_PLANNED] = planned
    out[path, O_SPENDR] = spend_mult
    out[path, O_CARRY12] = carried12


@njit(parallel=True)
def _run(paths, first, p, seeds, us, geo, pool_now, pool_old, checks, opening, split, beta, vol, alpha, keep):
    out = np.zeros((paths, NOUT))
    series = np.zeros((paths if keep else 1, MONTHS), dtype=np.float32)
    for i in prange(paths):
        one(i, p, seeds, us, geo, pool_now, pool_old, checks, opening, split, beta, vol, alpha, first, series, keep, out)
    return out, series


# ---- Runs ----

_DATA = {}


def load(folder):
    global OPENING, SPLIT, FIRST
    rows = [line.split(",") for line in Path(folder, "us_market_monthly.csv").read_text().splitlines()[1:]]
    real = np.array([(1 + float(r[1])) / 1.03 ** (1 / 12) - 1 for r in rows if r[0] >= "1950-01"])
    mine = json.loads(Path(folder, "inputs.json").read_text())
    DEFAULTS.update({k: v["value"] for k, v in mine["values"].items() if k in DEFAULTS})
    OPENING, SPLIT = np.array(mine["opening"], dtype=float), np.array(mine["split"], dtype=float)
    FIRST = np.array(mine["first_rent"] + mine["first_util"], dtype=float)
    now, old = np.array(mine["weekly_now"], dtype=float), np.array(mine["weekly_before"], dtype=float)
    _DATA.update(us=real, geo=float(np.prod(1 + real) ** (12 / len(real)) - 1), now=now / now.mean(), old=old / old.mean(), cases=mine["cases"])
    return _DATA


def run(paths=20000, seeds=11, keep=False, opening=None, split=None, beta=None, vol=None, alpha=None, **over):
    d = _DATA
    p = vector(**over)
    s = np.full(6, seeds, dtype=np.int64) if np.isscalar(seeds) else np.array(seeds, dtype=np.int64)
    picked = [mine if given is None else given for given, mine in ((opening, OPENING), (split, SPLIT), (beta, BETA), (vol, VOL), (alpha, np.zeros(11)))]
    return _run(paths, FIRST, p, s, d["us"], d["geo"], d["now"], d["old"], CHECKS, *picked, keep)


def age_of(hit):
    return 28 + (6.5 + hit) / 12


def summary(out):
    def q(name, at=(10, 50, 90)):
        return [float(x) for x in np.percentile(out[:, COL[name]], at)]

    hit = out[:, COL["hit"]]
    med = [None if h >= MONTHS else round(float(age_of(h)), 2) for h in np.percentile(hit, (25, 50, 75), method="higher")]
    return {
        "p35": float((hit <= M35).mean()),
        "p36": float((hit <= M35 + 12).mean()),
        "p37": float((hit <= M35 + 24).mean()),
        "p38": float((hit <= M35 + 36).mean()),
        "p40": float((hit <= M35 + 60).mean()),
        "p45": float((hit <= M35 + 120).mean()),
        "p35_real": float((out[:, COL["hit_real"]] <= M35).mean()),
        "age_p25": med[0],
        "med_age": med[1],
        "age_p75": med[2],
        "at35": q("at35"),
        "net35": q("net35"),
        "open35": q("open35"),
        "locked35": q("locked35"),
        "at35_real": q("at35_real"),
        "at30": q("at30"),
        "sent_share": float(out[:, COL["sent35"]].sum() / max(1.0, out[:, COL["planned35"]].sum())),
        "sent_month": float(out[:, COL["sent35"]].mean() / 79),
        "carry_months": q("carry_months"),
        "p_carry_any12": float((out[:, COL["carried_first12"]] > 0).mean()),
        "interest": q("interest"),
        "short_months": q("short_months"),
        "laid_off": float((out[:, COL["laid_off35"]] > 0).mean()),
        "gross35": q("gross35"),
        "forced_sale": float((out[:, COL["forced_sale"]] > 0).mean()),
        "worst_dd": q("worst_dd"),
        "peak_card": q("peak_card"),
    }
