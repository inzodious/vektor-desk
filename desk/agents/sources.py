import importlib
import sqlite3
from dataclasses import dataclass
from typing import Protocol

from desk.config import Config


class NotReady(RuntimeError):
    pass


class Engine(Protocol):
    def desk_slice(self, cfg: Config, desk: str) -> dict: ...


class Lab(Protocol):
    def grammar(self) -> dict: ...

    def features(self, cfg: Config) -> list[dict]: ...

    def desk_view(self, cfg: Config, strategy_id: str) -> dict: ...

    def pending_reviews(self, cfg: Config) -> list[dict]: ...

    def eligible(self, cfg: Config) -> list[dict]: ...


class Decisions(Protocol):
    def profile(self, cfg: Config) -> tuple[str, dict]: ...

    def history(self, cfg: Config, desk: str, limit: int) -> list[dict]: ...

    def create(self, cfg: Config, proposal: dict, desk: str, run_id: str) -> dict: ...

    def reject(self, cfg: Config, proposal: dict, desk: str, reason: str, run_id: str) -> dict: ...

    def attach_skeptic(self, cfg: Config, decision_id: object, verdict: str | None, counter_case: str | None) -> object: ...


BAND_KINDS = ("conviction_hold", "single_stock_band", "drift_max_pts")


def _module(name: str):
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as e:
        if e.name and name.startswith(e.name):
            raise NotReady(f"{name} isn't built yet") from None
        raise


def _fn(name: str, attr: str):
    fn = getattr(_module(name), attr, None)
    if fn is None:
        raise NotReady(f"{name}.{attr} isn't built yet")
    return fn


@dataclass
class RealEngine:
    def desk_slice(self, cfg: Config, desk: str) -> dict:
        brief = _module("desk.engine.brief")
        if not hasattr(brief, "desk_slice"):
            raise NotReady("desk.engine.brief.desk_slice isn't built yet")
        try:
            return brief.desk_slice(cfg, desk)
        except brief.NotReady as e:
            raise NotReady(str(e) or "no engine run yet") from None


@dataclass
class RealDecisions:
    def profile(self, cfg: Config) -> tuple[str, dict]:
        p = _fn("desk.decisions.profile", "active_profile")(cfg)
        return str(p.version), dict(p.data)

    def history(self, cfg: Config, desk: str, limit: int) -> list[dict]:
        return list(_fn("desk.decisions", "desk_history")(cfg, desk, limit=limit))

    def standing(self, cfg: Config) -> list[dict]:
        keys = ("origin", "kind", "symbol", "subject", "title")
        queue = _fn("desk.decisions", "queue")(cfg)
        return [{k: i.get(k) for k in keys} for i in [*(queue.get("items") or ()), *(queue.get("snoozed_items") or ())]]

    def create(self, cfg: Config, proposal: dict, desk: str, run_id: str) -> dict:
        return _fn("desk.decisions", "create_proposal")(cfg, proposal, desk, run_id=run_id)

    def reject(self, cfg: Config, proposal: dict, desk: str, reason: str, run_id: str) -> dict:
        return _fn("desk.decisions", "reject_proposal")(cfg, proposal, desk, reason, run_id=run_id)

    def attach_skeptic(self, cfg: Config, decision_id: object, verdict: str | None, counter_case: str | None) -> object:
        return _fn("desk.decisions", "attach_skeptic")(cfg, decision_id, verdict, counter_case)


@dataclass
class RealTriggers:
    def today(self, cfg: Config) -> list[dict]:
        return list(_fn("desk.engine.triggers", "today")(cfg))


@dataclass
class RealLab:
    def _lab(self):
        mod = _module("desk.engine.lab")
        return mod, getattr(mod, "NotReady", None) or getattr(_module("desk.engine.brief"), "NotReady", NotReady)

    def _call(self, fn: str, *args):
        mod, not_ready = self._lab()
        if not hasattr(mod, fn):
            raise NotReady(f"desk.engine.lab.{fn} isn't built yet")
        try:
            return getattr(mod, fn)(*args)
        except not_ready as e:
            raise NotReady(str(e) or "lab not ready") from None

    def grammar(self) -> dict:
        return dict(self._call("grammar"))

    def features(self, cfg: Config) -> list[dict]:
        return list(self._call("features", cfg))

    def desk_view(self, cfg: Config, strategy_id: str) -> dict:
        return dict(self._call("desk_view", cfg, strategy_id))

    def pending_reviews(self, cfg: Config) -> list[dict]:
        return list(self._call("pending_reviews", cfg))

    def eligible(self, cfg: Config) -> list[dict]:
        return list(self._call("eligible", cfg))

    def strategies(self, cfg: Config) -> list[dict]:
        return list(self._call("strategies", cfg))

    def universe_ready(self, cfg: Config, kind: str) -> bool:
        mod, _ = self._lab()
        if not hasattr(mod, "universe_ready"):
            return False
        return bool(self._call("universe_ready", cfg, kind))


class Lane(Protocol):
    def register(self, cfg: Config, strategy_id: str, title: str, params: dict, hypothesis: str | None) -> dict: ...


@dataclass
class RealLane:
    def register(self, cfg: Config, strategy_id: str, title: str, params: dict, hypothesis: str | None) -> dict:
        return dict(_fn("desk.engine.lane", "register_variant")(cfg, strategy_id, title, params, hypothesis=hypothesis))


class Filings(Protocol):
    def pending(self, cfg: Config, limit: int) -> list[dict]: ...

    def record(self, cfg: Config, accession: str, result: dict) -> object: ...


@dataclass
class RealFilings:
    def _call(self, fn: str, *args):
        mod = _module("desk.engine.filings")
        if not hasattr(mod, fn):
            raise NotReady(f"desk.engine.filings.{fn} isn't built yet")
        not_ready = getattr(mod, "NotReady", NotReady)
        try:
            return getattr(mod, fn)(*args)
        except not_ready as e:
            raise NotReady(str(e) or "filings not ready") from None

    def pending(self, cfg: Config, limit: int) -> list[dict]:
        return list(self._call("pending", cfg, limit))

    def record(self, cfg: Config, accession: str, result: dict) -> object:
        return self._call("record", cfg, accession, result)


class Advisor(Protocol):
    def risk(self, cfg: Config) -> dict | None: ...

    def catalog(self, cfg: Config) -> list[dict]: ...

    def convictions(self, cfg: Config) -> list[dict]: ...

    def actions(self, cfg: Config) -> list[str]: ...


def _guarded(name: str, attr: str, *args):
    fn = _fn(name, attr)
    not_ready = getattr(_module(name), "NotReady", NotReady)
    try:
        return fn(*args)
    except not_ready as e:
        raise NotReady(str(e) or f"{name} not ready") from None


@dataclass
class RealAdvisor:
    def risk(self, cfg: Config) -> dict | None:
        found = _guarded("desk.decisions.risk", "current", cfg)
        return dict(found) if found else None

    def catalog(self, cfg: Config) -> list[dict]:
        return [dict(r) for r in _guarded("desk.engine.bands", "catalog", cfg)]

    def convictions(self, cfg: Config) -> list[dict]:
        return [dict(r) for r in _guarded("desk.decisions.risk", "convictions", cfg)]

    def actions(self, cfg: Config) -> list[str]:
        return [str(line) for line in _guarded("desk.decisions.plans", "steps_today", cfg)]

    def no_buy(self, cfg: Config) -> dict:
        return {str(k).upper(): dict(v) for k, v in dict(_guarded("desk.decisions.plans", "no_buy", cfg)).items()}

    def steps(self, cfg: Config, days: int) -> list[dict]:
        fn = _fn("desk.decisions.plans", "open_steps")
        not_ready = getattr(_module("desk.decisions.plans"), "NotReady", NotReady)
        try:
            rows = fn(cfg, days=days)
        except not_ready as e:
            raise NotReady(str(e) or "stock plans not ready") from None
        keys = ("symbol", "kind", "due", "until", "status")
        return [{k: s.get(k) for k in keys} | {"purpose": s.get("text") or s.get("note")} for s in rows]

    def flight_plan(self, cfg: Config) -> dict | None:
        found = _guarded("desk.decisions.flightplan", "load", cfg)
        return dict(found) if found else None

    def flight_caps(self, cfg: Config, plan: dict) -> dict:
        return dict(_guarded("desk.engine.caps", "view", cfg, plan))

    def flight_steps(self, cfg: Config) -> list[dict]:
        return [dict(s) for s in _guarded("desk.decisions.given", "open_steps", cfg)]

    def band_rules(self, cfg: Config) -> list[str]:
        _, rules = _guarded("desk.decisions.rules", "active_rules", cfg)
        return [str(r.get("id")) for r in rules if r.get("kind") in BAND_KINDS]


class Discounts(Protocol):
    def pending(self, cfg: Config, limit: int) -> list[dict]: ...

    def record(self, cfg: Config, signal_id: str, case: dict) -> object: ...


@dataclass
class RealDiscounts:
    def _call(self, fn: str, *args):
        mod = _module("desk.engine.discounts")
        if not hasattr(mod, fn):
            raise NotReady(f"desk.engine.discounts.{fn} isn't built yet")
        not_ready = getattr(mod, "NotReady", NotReady)
        try:
            return getattr(mod, fn)(*args)
        except not_ready as e:
            raise NotReady(str(e) or "discount scanner not ready") from None

    def pending(self, cfg: Config, limit: int) -> list[dict]:
        return list(self._call("pending", cfg, limit))

    def record(self, cfg: Config, signal_id: str, case: dict) -> object:
        return self._call("record", cfg, signal_id, case)


class Reviews(Protocol):
    def pending(self, cfg: Config) -> list[dict]: ...

    def record(self, cfg: Config, kind: str, end: str, result: dict) -> object: ...

    def view(self, cfg: Config, kind: str, end: str | None = None) -> dict: ...


@dataclass
class RealReviews:
    def view(self, cfg: Config, kind: str, end: str | None = None) -> dict:
        show = _fn("desk.engine.review", "review_view")
        if not cfg.desk_db.exists():
            return dict(show(None, kind, end))
        conn = _module("desk.db").connect(cfg.desk_db, readonly=True)
        try:
            return dict(show(conn, kind, end))
        finally:
            conn.close()

    def pending(self, cfg: Config) -> list[dict]:
        return [dict(r) for r in _guarded("desk.engine.review", "pending", cfg)]

    def record(self, cfg: Config, kind: str, end: str, result: dict) -> object:
        return _guarded("desk.engine.review", "record", cfg, kind, end, result)


class Plans(Protocol):
    def list_plans(self, cfg: Config) -> list[dict]: ...

    def save_draft(self, cfg: Config, symbol: str, plan: dict, *, run_id: int, model: str, summary: str) -> dict: ...


@dataclass
class RealPlans:
    def list_plans(self, cfg: Config) -> list[dict]:
        return [dict(r) for r in _guarded("desk.decisions.plans", "list_plans", cfg)]

    def save_draft(self, cfg: Config, symbol: str, plan: dict, *, run_id: int, model: str, summary: str) -> dict:
        fn = _fn("desk.decisions.plans", "save_draft")
        not_ready = getattr(_module("desk.decisions.plans"), "NotReady", NotReady)
        try:
            return dict(fn(cfg, symbol, plan, run_id=str(run_id), model=model, summary=summary) or {})
        except not_ready as e:
            raise NotReady(str(e) or "stock plans not ready") from None


class PlanFacts(Protocol):
    def facts(self, cfg: Config, symbol: str | None = None) -> list[dict]: ...


@dataclass
class RealPlanFacts:
    def facts(self, cfg: Config, symbol: str | None = None) -> list[dict]:
        rows = [dict(r) for r in _guarded("desk.engine.planfacts", "facts", cfg, symbol)]
        book = self.book(cfg)
        for row in rows:
            known = book.get(str(row.get("symbol") or "").upper()) or {}
            row["name"] = row.get("name") or known.get("name")
            if known.get("held_in"):
                row["held_in"] = known["held_in"]
        return rows

    def book(self, cfg: Config) -> dict[str, dict]:
        try:
            source = _module("desk.engine.source")
            mirror = source.open_mirror(cfg)
        except (NotReady, sqlite3.Error):
            return {}
        if mirror is None:
            return {}
        try:
            snaps = {s.get("id"): s for s in source.current_rows(mirror, "snapshots")}
            positions = list(source.current_rows(mirror, "positions"))
        except sqlite3.Error:
            return {}
        finally:
            mirror.close()
        return book_names(snaps, positions)


def book_names(snaps: dict, positions: list[dict]) -> dict[str, dict]:
    def stamp(p: dict) -> str:
        return str((snaps.get(p.get("snapshotId")) or {}).get("asOf") or "")

    out: dict[str, dict] = {}
    for p in sorted(positions, key=stamp):
        symbol = str(p.get("symbol") or "").strip().upper()
        if not symbol or p.get("isCash"):
            continue
        at = stamp(p)
        entry = out.setdefault(symbol, {"name": None, "held_in": [], "at": at})
        if entry["at"] != at:
            entry["at"], entry["held_in"] = at, []
        name = " ".join(str(p.get("description") or "").split())[:120]
        entry["name"] = name or entry["name"]
        accounts = (snaps.get(p.get("snapshotId")) or {}).get("accounts") or ()
        account = next((a for a in accounts if isinstance(a, dict) and a.get("key") == p.get("accountKey")), None) or {}
        label = {k: str(account[k])[:60] for k in ("name", "kind") if account.get(k)}
        if label and label not in entry["held_in"]:
            entry["held_in"].append(label)
    return {s: {"name": e["name"], "held_in": e["held_in"]} for s, e in out.items()}


class Moves(Protocol):
    def day(self, cfg: Config) -> dict: ...

    def names(self, cfg: Config) -> dict[str, str]: ...


@dataclass
class RealMoves:
    def day(self, cfg: Config) -> dict:
        live = _module("desk.engine.live")
        db = _module("desk.db")
        if not cfg.desk_db.exists():
            raise NotReady("no engine database yet")
        conn = db.connect(cfg.desk_db, readonly=True)
        try:
            have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE name IN ('holdings_daily', 'quotes_live')")}
            if len(have) < 2:
                raise NotReady("no live quotes yet")
            return dict(live.live_view(conn))
        except sqlite3.Error as e:
            raise NotReady(f"live quotes unreadable: {e}") from None
        finally:
            conn.close()

    def names(self, cfg: Config) -> dict[str, str]:
        return {s: str(v["name"]) for s, v in RealPlanFacts().book(cfg).items() if v.get("name")}
