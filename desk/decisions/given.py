import hashlib
import re
from datetime import date, datetime

from desk.config import Config
from desk.decisions import evmarks
from desk.decisions.plan import _today
from desk.decisions.records import DecisionError, _now, day_words, now_iso
from desk.decisions.said import DONE, passed
from desk.decisions.store import session

MAX_STEPS = 60
TEXT_MAX = 200
WHY_MAX = 240
NAME_MAX = 80
KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,59}$")
SYMBOL = re.compile(r"^[A-Z][A-Z0-9.]{0,9}$")
OPEN = "open"
ORDER = "seq IS NULL, seq, rowid"


class PlanFileError(DecisionError):
    pass


# ---- Reading the file ----


def _day(value, where: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (TypeError, ValueError):
        raise PlanFileError(f"{where} must be a date like 2026-12-16.", 400) from None


def _text(value, where: str, most: int, *, needed: bool = True) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        if needed:
            raise PlanFileError(f"{where} is missing.", 400)
        return None
    if not isinstance(value, str):
        raise PlanFileError(f"{where} must be text.", 400)
    value = " ".join(value.split())
    if len(value) > most:
        raise PlanFileError(f"{where} is longer than {most} characters.", 400)
    return value


def read_file(body, today: str) -> dict:
    if not isinstance(body, dict) or not isinstance(body.get("steps"), list):
        raise PlanFileError('The file needs a "steps" list.', 400)
    if not 1 <= len(body["steps"]) <= MAX_STEPS:
        raise PlanFileError(f"A plan holds 1 to {MAX_STEPS} steps.", 400)
    plan = {
        "plan": _text(body.get("plan"), "plan", NAME_MAX, needed=False) or "Your plan",
        "written": _day(body["written"], "written") if body.get("written") else today,
        "steps": [],
    }
    keys: set[str] = set()
    for n, s in enumerate(body["steps"], 1):
        where = f"Step {n}"
        if not isinstance(s, dict):
            raise PlanFileError(f"{where} must be an object.", 400)
        text = _text(s.get("text"), f"{where} text", TEXT_MAX)
        due = _day(s.get("from"), f"{where} from")
        until = _day(s["to"], f"{where} to") if s.get("to") else due
        if until < due:
            raise PlanFileError(f"{where} ends before it starts.", 400)
        key = s.get("key")
        if key is not None and (not isinstance(key, str) or not KEY.match(key)):
            raise PlanFileError(f"{where} key may hold letters, numbers, - and _ only.", 400)
        key = key or hashlib.sha256(f"{text.lower()}|{due}".encode()).hexdigest()[:16]
        if key in keys:
            raise PlanFileError(f"{where} repeats a key already used in this file.", 400)
        keys.add(key)
        symbol = s.get("symbol")
        if symbol is not None and (not isinstance(symbol, str) or not SYMBOL.match(symbol.strip().upper())):
            raise PlanFileError(f"{where} symbol is not a ticker.", 400)
        plan["steps"].append(
            {
                "key": key,
                "text": text.rstrip("."),
                "why": _text(s.get("why"), f"{where} why", WHY_MAX, needed=False),
                "symbol": symbol.strip().upper() if symbol else None,
                "due": due,
                "until": until,
            }
        )
    return plan


# ---- Storing it ----


def _id(key: str) -> str:
    return "g_" + hashlib.sha256(key.encode()).hexdigest()[:12]


def load(cfg: Config, body, *, now: datetime | None = None) -> dict:
    moment = _now(now)
    at = now_iso(moment)
    plan = read_file(body, _today(cfg, moment).isoformat())
    replaced = f"Your plan of {day_words(plan['written'], cfg.timezone)} replaced it."
    counts = {"added": 0, "updated": 0, "kept": 0, "replaced": 0}
    with session(cfg) as conn:
        have = {r["key"]: dict(r) for r in conn.execute("SELECT * FROM given_steps")}
        with conn:
            for seq, s in enumerate(plan["steps"]):
                fields = {**s, "plan": plan["plan"], "plan_date": plan["written"], "seq": seq, "updated_at": at}
                old = have.get(s["key"])
                if old is None:
                    row = {"id": _id(s["key"]), **fields, "status": OPEN, "status_reason": None, "created_at": at}
                    conn.execute(f"INSERT INTO given_steps ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", tuple(row.values()))
                    counts["added"] += 1
                elif old["status"] in ("done", "passed"):
                    counts["kept"] += 1
                else:
                    fields |= {"status": OPEN, "status_reason": None}
                    conn.execute(f"UPDATE given_steps SET {', '.join(f'{k}=?' for k in fields)} WHERE id=?", (*fields.values(), old["id"]))
                    counts["updated"] += 1
            keep = [s["key"] for s in plan["steps"]]
            gone = conn.execute(
                f"UPDATE given_steps SET status='replaced', status_reason=?, updated_at=? WHERE status=? AND key NOT IN ({', '.join('?' * len(keep))})",
                (replaced, at, OPEN, *keep),
            )
            counts["replaced"] = gone.rowcount
    return {"plan": plan["plan"], "written": plan["written"], **counts, "steps": current(cfg, now=moment)["steps"]}


def current(cfg: Config, *, now: datetime | None = None) -> dict:
    with session(cfg) as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM given_steps WHERE status != 'replaced' ORDER BY due, " + ORDER)]
        ticked = evmarks.marks(conn)["steps"]
    for r in rows:
        if r["status"] == OPEN and r["key"] in ticked:
            r |= {"status": ticked[r["key"]]["state"], "status_reason": evmarks.REASON}
    newest = max(rows, key=lambda r: (r["plan_date"], r["updated_at"]), default=None)
    keep = ("id", "key", "text", "why", "symbol", "due", "until", "status", "status_reason")
    return {
        "plan": newest["plan"] if newest else None,
        "written": newest["plan_date"] if newest else None,
        "steps": [{k: r[k] for k in keep} for r in rows],
    }


def open_steps(cfg: Config) -> list[dict]:
    with session(cfg) as conn:
        ticked = evmarks.marks(conn)["steps"]
        return [dict(r) for r in conn.execute("SELECT * FROM given_steps WHERE status=? ORDER BY due, " + ORDER, (OPEN,)) if r["key"] not in ticked]


def close(cfg: Config, step_id: str, status: str, reason: str, *, now: datetime | None = None) -> dict:
    at = now_iso(_now(now))
    with session(cfg) as conn:
        row = conn.execute("SELECT * FROM given_steps WHERE id=?", (step_id,)).fetchone()
        if row is None:
            raise PlanFileError("That step is not on your list.", 404)
        if row["status"] != OPEN:
            raise PlanFileError("That step has already left your list.", 409)
        with conn:
            conn.execute("UPDATE given_steps SET status=?, status_reason=?, updated_at=? WHERE id=?", (status, reason, at, step_id))
    return {status: step_id, "status_reason": reason}


def mark_done(cfg: Config, step_id: str, *, now: datetime | None = None) -> dict:
    return close(cfg, step_id, "done", DONE, now=now)


def pass_step(cfg: Config, step_id: str, reason: str | None = None, *, now: datetime | None = None) -> dict:
    return close(cfg, step_id, "passed", passed(reason), now=now)
