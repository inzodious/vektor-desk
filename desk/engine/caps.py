import re
import sqlite3
from datetime import UTC, datetime

from desk.config import Config
from desk.db import connect
from desk.engine.cash import SHELTERED
from desk.engine.core import latest_plan, plan_targets, symbol_kinds
from desk.engine.lots import realized_rows
from desk.engine.market import et_day
from desk.engine.source import open_mirror
from desk.engine.tax import no_buy

OTHER = "unassigned"
NO_PLAN = "No flight plan is loaded yet, so there are no buckets or caps to check."
NO_HOLDINGS = "No holdings yet. The caps appear after the first engine run."


def norm(symbol: object) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(symbol or "").upper())


def _same(want: str, key: str) -> bool:
    w, k = want.lower().replace(" ", ""), key.lower().replace(" ", "")
    return bool(w) and (w in k or k in w)


# ---- Which account the plan's shares are shares of ----


def scope(rows: list[dict], plan: dict) -> tuple[list[dict], list[str]]:
    names = sorted({r["account"] for r in rows})
    want = str(plan.get("account") or "")
    picked = [a for a in names if _same(want, a)] if want else [a for a in names if not any(w in a.lower() for w in SHELTERED)]
    return [r for r in rows if r["account"] in picked], picked


# ---- Bucket shares ----


def capped(plan: dict) -> tuple[str | None, float | None, float | None]:
    own = plan.get("caps") if isinstance(plan.get("caps"), dict) else {}
    for key in sorted(own):
        stem = key[: -len("_trim_above_pct")]
        if key.endswith("_trim_above_pct") and isinstance(own[key], int | float) and isinstance(own.get(f"{stem}_pct"), int | float):
            return stem.upper(), float(own[f"{stem}_pct"]), float(own[key])
    rules = plan.get("breakthrough_rules") or {}
    for key in sorted(rules):
        if key.endswith("_cap") and isinstance(rules[key], int | float):
            stem = key[:-4]
            trim = rules.get(f"{stem}_trim_above")
            return stem.upper(), float(rules[key]), float(trim) if isinstance(trim, int | float) else None
    return None, None, None


def _berkshire(plan: dict) -> tuple[str | None, float | None]:
    b = plan.get("berkshire") or {}
    cap = b.get("cap_pct")
    return (str(b["symbol"]).upper(), float(cap)) if b.get("symbol") and isinstance(cap, int | float) else (None, None)


def _limits(plan: dict) -> tuple[float | None, float | None]:
    own = plan.get("caps") if isinstance(plan.get("caps"), dict) else {}
    cap, to = own.get("single_company_pct"), own.get("single_company_trim_to_pct")
    return float(cap) if isinstance(cap, int | float) else None, float(to) if isinstance(to, int | float) else None


def shares(rows: list[dict], plan: dict, kinds: dict[str, str]) -> dict:
    total = sum(r["value"] for r in rows)
    held: dict[str, float] = {}
    for r in rows:
        if not r["is_cash"]:
            held[r["symbol"]] = held.get(r["symbol"], 0.0) + r["value"]
    cash = sum(r["value"] for r in rows if r["is_cash"])
    listed = [b for b in plan.get("buckets") or [] if isinstance(b, dict) and b.get("key")]
    home = {norm(s): b["key"] for b in listed for s in b.get("symbols") or []}
    berkshire, _ = _berkshire(plan)
    companies = home.get(norm(berkshire)) if berkshire else None
    inside: dict[str, list[str]] = {b["key"]: [] for b in listed}
    stray = []
    for symbol in sorted(held, key=lambda s: -held[s]):
        key = home.get(norm(symbol)) or (companies if kinds.get(symbol) == "stock" else None)
        (inside[key] if key else stray).append(symbol)

    def pct(value: float) -> float | None:
        return round(value / total * 100, 2) if total > 0 else None

    def names(symbols: list[str]) -> list[dict]:
        return [{"symbol": s, "share_pct": pct(held[s]), "value": round(held[s], 2)} for s in symbols]

    out = []
    for b in listed:
        is_cash = "symbols" not in b
        value = cash if is_cash else sum(held[s] for s in inside[b["key"]])
        cap = float(b["cap"]) if isinstance(b.get("cap"), int | float) else None
        target = float(b["target"]) if isinstance(b.get("target"), int | float) else None
        share = pct(value)
        row = {"key": b["key"], "name": b.get("name") or b["key"], "share_pct": share, "value": round(value, 2), "target_pct": target, "cap_pct": cap}
        row |= {"status": "over" if cap is not None and share is not None and share > cap else "ok", "rule": b.get("rule")}
        out.append(row | {"symbols": [] if is_cash else names(inside[b["key"]])})
    if stray:
        value = sum(held[s] for s in stray)
        row = {"key": OTHER, "name": "Not in the plan", "share_pct": pct(value), "value": round(value, 2), "target_pct": None, "cap_pct": None}
        out.append(row | {"status": "ok", "rule": None, "symbols": names(stray)})
    units: dict[str, float] = {}
    for r in rows:
        if not r["is_cash"]:
            units[r["symbol"]] = units.get(r["symbol"], 0.0) + (r["shares"] or 0.0)
    return {"total": round(total, 2), "buckets": out, "weights": {s: pct(v) for s, v in held.items()}, "held": held, "units": units, "cash": round(cash, 2)}


# ---- The four alerts ----


def _alert(aid: str, status: str, line: str, share: float | None, cap: float | None, symbols: list[str], **more) -> dict:
    return {"id": aid, "status": status, "line": line, "share_pct": share, "cap_pct": cap, "symbols": symbols} | more


def weight(view: dict, symbol: str) -> tuple[str, float]:
    for held, share in view["weights"].items():
        if norm(held) == norm(symbol):
            return held, share or 0.0
    return symbol, 0.0


def alerts(view: dict, plan: dict, kinds: dict[str, str]) -> list[dict]:
    out, total = [], view["total"]
    star, cap, trim = capped(plan)
    berkshire, b_cap = _berkshire(plan)
    if star and cap is not None:
        symbol, share = weight(view, star)
        if trim is not None and share > trim:
            usd = (share - cap) / 100 * total
            line = f"{symbol} is {share:.1f}% of the account, past {trim:g}%. Trim it back to {cap:g}%, about ${usd:,.0f}."
            out.append(_alert(f"{star.lower()}_cap", "act", line, share, cap, [symbol], trim_above_pct=trim, trim_usd=round(usd, 2)))
        elif share > cap:
            more = f" Trim if it passes {trim:g}%." if trim is not None else ""
            line = f"{symbol} is {share:.1f}% of the account, over its {cap:g}% cap. No new money to it.{more}"
            out.append(_alert(f"{star.lower()}_cap", "watch", line, share, cap, [symbol], trim_above_pct=trim, trim_usd=None))
        else:
            line = f"{symbol} is {share:.1f}% of the account, inside its {cap:g}% cap."
            out.append(_alert(f"{star.lower()}_cap", "ok", line, share, cap, [symbol], trim_above_pct=trim, trim_usd=None))
        bucket = next((b for b in view["buckets"] if any(norm(s) == norm(star) for s in _listed(plan, b["key"]))), None)
        if bucket and bucket["cap_pct"] is not None and bucket["share_pct"] is not None:
            b_share, limit = bucket["share_pct"], bucket["cap_pct"]
            if b_share > limit:
                clears = bucket["value"] / limit * 100
                line = f"{bucket['name']} are {b_share:.1f}% of the account, over the {limit:g}% cap. "
                line += f"No new money here until the account passes about ${clears:,.0f}."
                out.append(
                    _alert(f"{bucket['key']}_cap", "watch", line, b_share, limit, [s["symbol"] for s in bucket["symbols"]], clears_at_usd=round(clears, 2))
                )
            else:
                line = f"{bucket['name']} are {b_share:.1f}% of the account, inside the {limit:g}% cap."
                out.append(_alert(f"{bucket['key']}_cap", "ok", line, b_share, limit, [s["symbol"] for s in bucket["symbols"]], clears_at_usd=None))
    if berkshire and b_cap is not None:
        symbol, share = weight(view, berkshire)
        over = share > b_cap
        line = f"{symbol} is {share:.1f}% of the account, {'over' if over else 'inside'} its {b_cap:g}% cap.{' No new money to it.' if over else ''}"
        out.append(_alert("berkshire_cap", "watch" if over else "ok", line, share, b_cap, [symbol]))
    limit, back_to = _limits(plan)
    if limit is None:
        return out
    own_cap = {norm(star), norm(berkshire)} - {""}
    companies = {norm(s) for s in _listed(plan, _home(plan, berkshire))} if berkshire else set()
    single = {s: w for s, w in view["weights"].items() if w is not None and norm(s) not in own_cap and (kinds.get(s) == "stock" or norm(s) in companies)}
    over = sorted((s for s, w in single.items() if w > limit), key=lambda s: -single[s])
    if over:
        said = " and ".join(f"{s} {single[s]:.1f}%" for s in over[:3])
        verb = "is" if len(over) == 1 else "are"
        line = f"{said} {verb} over the {limit:g}% cap for one company." + (f" Trim back to {back_to:g}%." if back_to is not None else "")
        out.append(_alert("single_company", "watch", line, single[over[0]], limit, over, trim_to_pct=back_to))
    else:
        top = max(single, key=lambda s: single[s], default=None)
        out.append(
            _alert(
                "single_company",
                "ok",
                f"No single company is over {limit:g}% of the account.",
                single.get(top),
                limit,
                [top] if top else [],
                trim_to_pct=back_to,
            )
        )
    return out


def _listed(plan: dict, key: str | None) -> list[str]:
    return next((list(b.get("symbols") or []) for b in plan.get("buckets") or [] if isinstance(b, dict) and b.get("key") == key), [])


def _home(plan: dict, symbol: str | None) -> str | None:
    return next((b["key"] for b in plan.get("buckets") or [] if isinstance(b, dict) and any(norm(s) == norm(symbol) for s in b.get("symbols") or [])), None)


# ---- The answer ----


def read(rows: list[dict], plan: dict | None, kinds: dict[str, str], sold: list[dict], day: str | None, today: str) -> dict:
    hsa = any("hsa" in str(r["account"]).lower() for r in rows)
    out = {"as_of": day, "today": today, "plan": None, "accounts": [], "total": None, "buckets": [], "alerts": [], "note": None}
    out["no_buy"] = no_buy(sold, today, hsa=hsa)
    if not rows:
        return out | {"note": NO_HOLDINGS}
    if not plan:
        return out | {"note": NO_PLAN}
    mine, accounts = scope(rows, plan)
    view = shares(mine, plan, kinds)
    out |= {"plan": {"name": plan.get("plan"), "written": plan.get("written")}, "accounts": accounts, "total": view["total"], "buckets": view["buckets"]}
    out["alerts"] = alerts(view, plan, kinds) if view["total"] > 0 else []
    return out


def _load(mirror: sqlite3.Connection | None, desk: sqlite3.Connection) -> tuple[list[dict], dict[str, str], list[dict], str | None]:
    if desk.execute("SELECT 1 FROM sqlite_master WHERE name='holdings_daily'").fetchone() is None:
        return [], {}, [], None
    day = desk.execute("SELECT max(date) FROM holdings_daily").fetchone()[0]
    rows = [dict(r) for r in desk.execute("SELECT * FROM holdings_daily WHERE date=?", (day,))] if day else []
    targets = plan_targets(latest_plan(mirror)) if mirror else {}
    kinds = symbol_kinds(mirror, targets, desk) if mirror else {}
    return rows, kinds, realized_rows(desk), day


def snapshot(cfg: Config, *, now: datetime | None = None) -> tuple[list[dict], dict[str, str], list[dict], str | None, str]:
    today = et_day(now or datetime.now(UTC))
    if not cfg.desk_db.exists():
        return [], {}, [], None, today
    mirror = open_mirror(cfg)
    desk = connect(cfg.desk_db, readonly=True)
    try:
        rows, kinds, sold, day = _load(mirror, desk)
    finally:
        desk.close()
        if mirror:
            mirror.close()
    return rows, kinds, sold, day, max(today, day or today)


def view(cfg: Config, plan: dict | None, *, now: datetime | None = None) -> dict:
    rows, kinds, sold, day, today = snapshot(cfg, now=now)
    return read(rows, plan, kinds, sold, day, today)
