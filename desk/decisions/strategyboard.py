import hashlib
import json
from datetime import date, datetime

from desk.config import Config
from desk.decisions.records import DecisionError, _now, now_iso
from desk.decisions.store import session

MAX_BYTES = 1024 * 1024
LISTS = ("ranked", "holdings", "verdicts")


class StrategyBoardError(DecisionError):
    pass


# ---- Reading the file ----


def _day(value, where: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (TypeError, ValueError):
        raise StrategyBoardError(f"{where} must be a date like 2026-12-16.", 400) from None


def check(body) -> dict:
    if not isinstance(body, dict):
        raise StrategyBoardError("The strategy board must be one JSON object.", 400)
    _day(body.get("written"), '"written"')
    _day(body.get("prices_through"), '"prices_through"')
    for field in LISTS:
        rows = body.get(field, [])
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise StrategyBoardError(f'"{field}" must be a list of objects.', 400)
    for field in ("fields", "method"):
        if not isinstance(body.get(field, {}), dict):
            raise StrategyBoardError(f'"{field}" must be an object.', 400)
    return body


# ---- Storing it ----


def save(cfg: Config, body, *, now: datetime | None = None) -> dict:
    board = check(body)
    raw = json.dumps(board, sort_keys=True, ensure_ascii=False)
    if len(raw.encode()) > MAX_BYTES:
        raise StrategyBoardError("The strategy board is larger than 1 MB.", 400)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    written, through = _day(board["written"], "written"), _day(board["prices_through"], "prices_through")
    with session(cfg) as conn:
        last = conn.execute("SELECT sha256 FROM strategy_boards ORDER BY version DESC LIMIT 1").fetchone()
        unchanged = bool(last and last["sha256"] == digest)
        if not unchanged:
            with conn:
                conn.execute(
                    "INSERT INTO strategy_boards (written, prices_through, sha256, body, loaded_at) VALUES (?, ?, ?, ?, ?)",
                    (written, through, digest, raw, now_iso(_now(now))),
                )
        version = conn.execute("SELECT MAX(version) FROM strategy_boards").fetchone()[0]
    return {"version": version, "written": written, "prices_through": through, "unchanged": unchanged} | {f: len(board.get(f, [])) for f in LISTS}


def _newest(conn):
    return conn.execute("SELECT * FROM strategy_boards ORDER BY version DESC LIMIT 1").fetchone()


def load(cfg: Config) -> dict | None:
    with session(cfg) as conn:
        row = _newest(conn)
    return json.loads(row["body"]) if row else None


def current(cfg: Config) -> dict:
    with session(cfg) as conn:
        row = _newest(conn)
        versions = [dict(r) for r in conn.execute("SELECT version, written, prices_through, loaded_at FROM strategy_boards ORDER BY version DESC")]
    if row is None:
        return {"version": None, "written": None, "prices_through": None, "loaded_at": None, "board": None, "versions": []}
    keep = {k: row[k] for k in ("version", "written", "prices_through", "loaded_at")}
    return keep | {"board": json.loads(row["body"]), "versions": versions}
