import re
import sqlite3
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from desk.agents import checks
from desk.agents.sources import NotReady
from desk.config import Config

FAILS = (NotReady, ValueError, TypeError, KeyError, OSError, sqlite3.Error)
LIVE = ("act", "watch")
STEP_DAYS = 60
CHECKPOINTS = 3
WHY_MAX = 160
BAND_KINDS = ("conviction_hold", "single_stock_band", "drift_max_pts")
BAND_IDS = ("single-stock-band", "drift-max")
OLD_SECTIONS = ("drift",)
OLD_MEASURES = ("plan.weight", "plan.target", "plan.drift", "plan.drift_max", "plan.in_mix", "plan.next_deposit", "plan.adherence")
RULE_METRICS = ("plan.rules", "plan.rule_breaks")
BUY_KINDS = ("buy", "deposit_route")
CASH = ("cash", "deposit")
TICKER = re.compile(r"^[A-Z][A-Z0-9.]{0,9}$")
EVERY = re.compile(r"^every (\d{2})-(\d{2})$")
SELL_WORD = re.compile(r"\b(sell|trim|harvest)\b", re.I)
BUY_WORD = re.compile(r"\b(buy|add)\b", re.I)
CASH_WORD = re.compile(r"\b(cash|card|bank|paycheck|rent)\b", re.I)
BUCKET_NUMBERS = (("share_pct", "pct"), ("value", "usd"), ("target_pct", "pct"), ("cap_pct", "pct"))
ALERT_NUMBERS = (("share_pct", "pct"), ("cap_pct", "pct"), ("trim_above_pct", "pct"), ("trim_to_pct", "pct"), ("trim_usd", "usd"), ("clears_at_usd", "usd"))


def today(cfg: Config) -> str:
    return datetime.now(ZoneInfo(cfg.timezone)).date().isoformat()


# ---- Reading it ----


def gather(cfg: Config, source: object, day: str | None = None) -> dict | None:
    if not hasattr(source, "flight_plan"):
        return None
    try:
        plan = source.flight_plan(cfg)
    except FAILS:
        return None
    if not isinstance(plan, dict) or not plan:
        return None
    out: dict = {"plan": plan, "today": day or today(cfg), "caps": {}, "steps": [], "band_rules": [], "missing": []}
    parts = (
        ("caps", lambda: dict(source.flight_caps(cfg, plan) or {})),
        ("steps", lambda: [dict(s) for s in source.flight_steps(cfg) or ()]),
        ("band_rules", lambda: [str(r) for r in source.band_rules(cfg) or ()]),
    )
    for name, fn in parts:
        try:
            out[name] = fn()
        except FAILS:
            out["missing"].append(name)
    return out


def key(symbol: object) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(symbol or "").upper())


def _num(v: object) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool)


def _day(v: object) -> date | None:
    try:
        return date.fromisoformat(str(v or "")[:10])
    except ValueError:
        return None


def _first(text: object) -> str | None:
    words = " ".join(str(text or "").split())
    if not words:
        return None
    one = re.split(r"(?<=[.!?])\s", words, maxsplit=1)[0]
    return one if len(one) <= WHY_MAX else one[: WHY_MAX - 1].rstrip() + "…"


def joined(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def split(fv: dict) -> dict:
    found = (fv["plan"].get("new_money") or {}).get("split")
    return {str(k): v for k, v in found.items()} if isinstance(found, dict) else {}


def funds(fv: dict) -> list[str]:
    found = split(fv)
    return sorted((k for k in found if TICKER.match(k)), key=lambda k: (-found[k] if _num(found[k]) else 0, k))


def starts(fv: dict) -> str | None:
    found = _day((fv["plan"].get("new_money") or {}).get("starts"))
    return found.isoformat() if found else None


def alerts(fv: dict) -> list[dict]:
    rows = (fv.get("caps") or {}).get("alerts") or ()
    return [{k: a.get(k) for k in ("id", "status", "line", "symbols")} for a in rows if isinstance(a, dict) and a.get("status") in LIVE]


def no_buy(fv: dict, day: str) -> list[dict]:
    rows = (fv.get("caps") or {}).get("no_buy") or ()
    return [{k: w.get(k) for k in ("symbol", "sold", "until", "line")} for w in rows if isinstance(w, dict) and str(w.get("until") or "")[:10] >= day]


def buckets(fv: dict) -> list[dict]:
    live = {b.get("key"): b for b in (fv.get("caps") or {}).get("buckets") or () if isinstance(b, dict)}
    out = []
    for b in fv["plan"].get("buckets") or ():
        if not isinstance(b, dict):
            continue
        now = live.get(b.get("key"), {})
        row = {"key": b.get("key"), "name": b.get("name"), "symbols": b.get("symbols") or [], "rule": b.get("rule")}
        row |= {k: now.get(k) for k in ("share_pct", "target_pct", "cap_pct", "status")}
        out.append(row)
    return out


def steps(fv: dict, day: str) -> list[dict]:
    end = (date.fromisoformat(day) + timedelta(days=STEP_DAYS)).isoformat()
    out = []
    for s in fv.get("steps") or ():
        due = str(s.get("due") or "")[:10]
        until = str(s.get("until") or due)[:10]
        if not due or due > end:
            continue
        state = "late" if until < day else "now" if due <= day else "ahead"
        out.append(
            {"id": f"given:{s['id']}" if s.get("id") else None, "text": s.get("text"), "why": _first(s.get("why")), "symbol": s.get("symbol")}
            | {
                "from": due,
                "to": until,
                "state": state,
            }
        )
    return out


def _when(value: object, day: date) -> date | None:
    found = EVERY.match(str(value or ""))
    if not found:
        return _day(value)
    month, mday = int(found[1]), int(found[2])
    for year in (day.year, day.year + 1, day.year + 2):
        try:
            hit = date(year, month, mday)
        except ValueError:
            continue
        if hit >= day:
            return hit
    return None


def checkpoints(fv: dict, day: str) -> list[dict]:
    d = date.fromisoformat(day)
    found = []
    for c in fv["plan"].get("checkpoints") or ():
        when = _when(c.get("date"), d) if isinstance(c, dict) else None
        if when and when >= d:
            found.append({"key": c.get("key"), "date": when.isoformat(), "name": c.get("name"), "pass": c.get("pass")})
    return sorted(found, key=lambda c: c["date"])[:CHECKPOINTS]


def brief(fv: dict) -> dict:
    plan, day = fv["plan"], fv["today"]
    money = plan.get("new_money") or {}
    return {
        "plan": {"name": plan.get("plan"), "written": plan.get("written")},
        "today": day,
        "buckets": buckets(fv),
        "alerts": alerts(fv),
        "no_buy": no_buy(fv, day),
        "caps": plan.get("caps") or {},
        "new_money": {"starts": starts(fv), "split": split(fv), "gate": money.get("gate"), "raise_rule": money.get("raise_rule")},
        "new_company": (plan.get("breakthrough_rules") or {}).get("new_name"),
        "holding_rules": plan.get("holding_rules") or [],
        "steps": steps(fv, day),
        "checkpoints": checkpoints(fv, day),
        "missing": fv.get("missing") or [],
    }


# ---- Its numbers in the brief ----


def _item(metric_id: str, scope: str, scope_id: str, value: object, unit: str) -> dict:
    return {"metric_id": metric_id, "scope": scope, "scope_id": scope_id, "window": "now", "value": value, "unit": unit, "quality": "ok"}


def items(fv: dict) -> list[dict]:
    out = []
    caps = fv.get("caps") or {}
    if _num(caps.get("total")):
        out.append(_item("flight.account_usd", "portfolio", "all", caps["total"], "usd"))
    for b in caps.get("buckets") or ():
        for field, unit in BUCKET_NUMBERS:
            if isinstance(b, dict) and b.get("key") and _num(b.get(field)):
                out.append(_item(f"flight.bucket_{field}", "bucket", str(b["key"]), b[field], unit))
    for a in caps.get("alerts") or ():
        for field, unit in ALERT_NUMBERS:
            if isinstance(a, dict) and a.get("id") and a.get("status") in LIVE and _num(a.get(field)):
                out.append(_item(f"flight.alert_{field}", "alert", str(a["id"]), a[field], unit))
    for name, v in sorted((fv["plan"].get("caps") or {}).items()):
        if _num(v):
            out.append(_item("flight.cap", "rule", str(name), v, "pct" if str(name).endswith("_pct") else "level"))
    for sym, v in split(fv).items():
        if _num(v):
            out.append(_item("flight.new_money_share", "symbol", sym, v, "level"))
    money = fv["plan"].get("new_money") or {}
    for field in ("per_paycheck", "per_year"):
        if _num(money.get(field)):
            out.append(_item(f"flight.new_money_{field}_usd", "portfolio", "all", money[field], "usd"))
    return out


def trim(sections: dict, fv: dict) -> dict:
    band = set(fv.get("band_rules") or ()) | set(BAND_IDS)
    out = {}
    for name, rows in sections.items():
        if name in OLD_SECTIONS:
            continue
        out[name] = [
            i
            for i in rows or ()
            if not (isinstance(i, dict) and (i.get("metric_id") in OLD_MEASURES or (i.get("metric_id") in RULE_METRICS and i.get("scope_id") in band)))
        ]
    return out


# ---- What it rules out ----


def side(p: dict) -> str | None:
    ticket = p.get("order_ticket") if isinstance(p.get("order_ticket"), dict) else {}
    if checks.is_sell(p):
        return "sell"
    return "buy" if p.get("kind") in BUY_KINDS or ticket.get("action") == "buy" else None


def _symbol(p: dict) -> str:
    ticket = p.get("order_ticket") if isinstance(p.get("order_ticket"), dict) else {}
    return str(p.get("symbol") or ticket.get("symbol") or "").strip().upper()


def _aims(text: str, word: re.Pattern, symbol: str) -> bool:
    sym = re.escape(symbol.strip().upper())
    return any(re.search(rf"{word.pattern}[^;]*?(?<![A-Za-z0-9.]){sym}(?![A-Za-z0-9])", part, re.I) for part in re.split(r"(?<=[.;])\s", text))


def covering(fv: dict, symbol: str, way: str, day: str, *, now_only: bool = False) -> dict | None:
    if not symbol:
        return None
    word = SELL_WORD if way == "sell" else BUY_WORD
    for s in fv.get("steps") or ():
        text = str(s.get("text") or "")
        due, until = str(s.get("due") or "")[:10], str(s.get("until") or s.get("due") or "")[:10]
        if not ((key(s.get("symbol")) == key(symbol) and word.search(text)) or _aims(text, word, symbol)):
            continue
        if way == "sell" or (until >= day and (due <= day or not now_only)):
            return s
    return None


def window(s: dict) -> str:
    return checks.plain_window(s.get("due"), s.get("until"))


def covered(p: dict, fv: dict | None, day: str) -> str | None:
    way = (side(p) or ("sell" if p.get("kind") == "alert" else None)) if fv else None
    if way == "buy" and (p.get("kind") == "deposit_route" or p.get("funding") in CASH):
        way = None
    found = covering(fv, _symbol(p), way, day) if way else None
    return f"Your flight plan already has this step: {str(found['text']).rstrip('.')} ({window(found)})." if found else None


def _cash_step(fv: dict, day: str) -> dict | None:
    live = (s for s in fv.get("steps") or () if str(s.get("due") or "") <= day <= str(s.get("until") or s.get("due") or ""))
    return next((s for s in live if not s.get("symbol") and CASH_WORD.search(str(s.get("text") or ""))), None)


def _hits(symbols: Iterable[object], symbol: str) -> bool:
    return any(key(s) == key(symbol) for s in symbols or ())


def ruled_out(p: dict, fv: dict | None, day: str) -> str | None:
    if not fv or side(p) != "buy":
        return None
    symbol = _symbol(p)
    if symbol:
        if any(_hits(a.get("symbols"), symbol) for a in alerts(fv)):
            return f"{symbol} is past its cap in your flight plan, so no new money goes to it."
        wash = next((w for w in no_buy(fv, day) if key(w.get("symbol")) == key(symbol)), None)
        if wash:
            return f"No {symbol} buy until {checks.plain_day(wash.get('until'))}: it would wash the loss from {checks.plain_day(wash.get('sold'))}."
        named = funds(fv)
        if named and not _hits(named, symbol):
            return f"Your flight plan sends new money only to {joined(named)}."
    begin = starts(fv)
    if begin and day < begin and p.get("funding") != "sale_proceeds":
        step = _cash_step(fv, day)
        nxt = f", next: {str(step['text']).rstrip('.')}." if step else "."
        return f"Your flight plan starts new money on {checks.plain_day(begin)}; until then spare cash follows your steps{nxt}"
    return None


def problem(p: dict, fv: dict | None, day: str) -> str | None:
    return covered(p, fv, day) or ruled_out(p, fv, day)


def no_add(fv: dict | None, symbol: object, day: str) -> str | None:
    sym = str(symbol or "").strip().upper()
    if not fv or not sym or covering(fv, sym, "buy", day, now_only=True):
        return None
    return ruled_out({"kind": "buy", "symbol": sym}, fv, day)
