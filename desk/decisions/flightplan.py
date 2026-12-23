import calendar
import hashlib
import json
import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from desk.config import Config
from desk.decisions import cardcheck, evmarks
from desk.decisions.plan import _today
from desk.decisions.records import DecisionError, _now, day_words, local_day, now_iso
from desk.decisions.said import passed
from desk.decisions.store import session

MAX_BYTES = 1024 * 1024
NAME_MAX = 120
LINE_MAX = 160
VALUE_MAX = 60
KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,59}$")
EVERY = re.compile(r"^every (\d{2})-(\d{2})$")
MONTHLY = "every month"
DESK_SOURCES = ("positions", "realized gains", "desk lab", "filing")
DESK_EXPECTS = ("deposit_usd_per_month", "total_usd_flat_market")
PATH = "/api/decisions/flight-plan/checkpoints"
STATES = ("ahead", "due", "passed", "missed")


class FlightPlanError(DecisionError):
    pass


# ---- Reading the file ----


def _day(value, where: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (TypeError, ValueError):
        raise FlightPlanError(f"{where} must be a date like 2026-12-16.", 400) from None


def _when(value, where: str, start=None) -> str:
    if value == MONTHLY:
        _day(start, f'{where.replace(" date", "")} "from"')
        return value
    found = EVERY.match(str(value or ""))
    if found:
        try:
            date(2028, int(found[1]), int(found[2]))
        except ValueError:
            raise FlightPlanError(f"{where} is not a real day of the year.", 400) from None
        return found[0]
    return _day(value, where)


def check(body) -> dict:
    if not isinstance(body, dict):
        raise FlightPlanError("The flight plan must be one JSON object.", 400)
    name = body.get("plan")
    if not isinstance(name, str) or not name.strip():
        raise FlightPlanError('The flight plan needs a "plan" name.', 400)
    if len(name) > NAME_MAX:
        raise FlightPlanError(f'"plan" is longer than {NAME_MAX} characters.', 400)
    _day(body.get("written"), '"written"')
    points = body.get("checkpoints", [])
    if not isinstance(points, list):
        raise FlightPlanError('"checkpoints" must be a list.', 400)
    keys: set[str] = set()
    for n, c in enumerate(points, 1):
        where = f"Checkpoint {n}"
        if not isinstance(c, dict):
            raise FlightPlanError(f"{where} must be an object.", 400)
        if not isinstance(c.get("key"), str) or not KEY.match(c["key"]):
            raise FlightPlanError(f"{where} key may hold letters, numbers, - and _ only.", 400)
        if c["key"] in keys:
            raise FlightPlanError(f"{where} repeats the key {c['key']}.", 400)
        keys.add(c["key"])
        _when(c.get("date"), f"{where} date", c.get("from"))
        if not isinstance(c.get("name"), str) or not c["name"].strip():
            raise FlightPlanError(f"{where} needs a name.", 400)
        if c.get("judged_by") not in (None, "desk", "you"):
            raise FlightPlanError(f'{where} judged_by must be "desk" or "you".', 400)
    return body


# ---- Storing it ----


def save(cfg: Config, body, *, now: datetime | None = None) -> dict:
    plan = check(body)
    raw = json.dumps(plan, sort_keys=True, ensure_ascii=False)
    if len(raw.encode()) > MAX_BYTES:
        raise FlightPlanError("The flight plan is larger than 1 MB.", 400)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    at = now_iso(_now(now))
    with session(cfg) as conn:
        last = conn.execute("SELECT version, sha256 FROM flight_plans ORDER BY version DESC LIMIT 1").fetchone()
        unchanged = bool(last and last["sha256"] == digest)
        if not unchanged:
            with conn:
                conn.execute(
                    "INSERT INTO flight_plans (name, written, sha256, body, loaded_at) VALUES (?, ?, ?, ?, ?)",
                    (plan["plan"].strip(), _day(plan["written"], "written"), digest, raw, at),
                )
        version = conn.execute("SELECT MAX(version) FROM flight_plans").fetchone()[0]
    return {
        "version": version,
        "name": plan["plan"].strip(),
        "written": plan["written"],
        "unchanged": unchanged,
        "checkpoints": len(plan.get("checkpoints", [])),
    }


def _newest(conn):
    return conn.execute("SELECT * FROM flight_plans ORDER BY version DESC LIMIT 1").fetchone()


def load(cfg: Config) -> dict | None:
    with session(cfg) as conn:
        row = _newest(conn)
    return json.loads(row["body"]) if row else None


def current(cfg: Config) -> dict:
    with session(cfg) as conn:
        row = _newest(conn)
        versions = [dict(r) for r in conn.execute("SELECT version, name, written, loaded_at FROM flight_plans ORDER BY version DESC")]
    if row is None:
        return {"version": None, "name": None, "written": None, "loaded_at": None, "plan": None, "versions": []}
    keep = {k: row[k] for k in ("version", "name", "written", "loaded_at")}
    return keep | {"plan": json.loads(row["body"]), "versions": versions}


# ---- Checkpoints ----


def _judge():
    try:
        from desk.engine.flight import judge
    except ImportError:
        return None
    return judge


def judged_by(c: dict) -> str:
    if c.get("judged_by") in ("desk", "you"):
        return c["judged_by"]
    if c.get("date") == MONTHLY and cardcheck.is_card(c):
        return "desk"
    if isinstance(c.get("expect"), dict) and any(k in c["expect"] for k in DESK_EXPECTS):
        return "desk"
    return "desk" if str(c.get("source") or "").strip().lower() in DESK_SOURCES else "you"


def _month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def _following(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)


def _months(c: dict, today: date) -> list[dict]:
    start = date.fromisoformat(str(c["from"]))
    at, last = (start.year, start.month), max((start.year, start.month), _following(today.year, today.month))
    out = []
    while at <= last:
        end = _month_end(*at)
        out.append(c | {"_key": f"{c['key']}-{end:%Y-%m}", "_date": end.isoformat(), "_month": f"{end:%Y-%m}"})
        at = _following(*at)
    return out


def _expand(points: list[dict], today: date) -> list[dict]:
    out = []
    for c in points:
        if c["date"] == MONTHLY:
            out += _months(c, today)
            continue
        found = EVERY.match(str(c["date"]))
        if not found:
            out.append(c | {"_key": c["key"], "_date": c["date"]})
            continue
        month, day = int(found[1]), int(found[2])
        year = today.year if (today.month, today.day) <= (month, day) else today.year + 1
        try:
            when = date(year, month, day)
        except ValueError:
            when = date(year, month, day - 1)
        out.append(c | {"_key": f"{c['key']}-{year}", "_date": when.isoformat()})
    return sorted(out, key=lambda c: c["_date"])


def _short(text: str | None, most: int) -> str | None:
    if not text:
        return None
    text = " ".join(str(text).split())
    return text if len(text) <= most else text[: most - 1].rstrip() + "…"


def _read(judge, cfg: Config, c: dict, today: date) -> dict | None:
    if judge is None:
        return None
    try:
        got = judge(cfg, {k: v for k, v in c.items() if not k.startswith("_")} | {"date": c["_date"]}, today)
    except Exception:  # noqa: BLE001
        return None
    return got if isinstance(got, dict) else None


def _marks(conn) -> dict[str, dict]:
    return {r["key"]: dict(r) for r in conn.execute("SELECT * FROM checkpoint_marks")}


def checkpoints(cfg: Config, *, now: datetime | None = None) -> dict:
    moment = _now(now)
    at = now_iso(moment)
    today = _today(cfg, moment)
    plan = load(cfg)
    points = _expand(plan.get("checkpoints", []) if plan else [], today)
    judge = _judge()
    items = []
    with session(cfg) as conn:
        marks = _marks(conn)
        ticked = evmarks.marks(conn)["checkpoints"]
        for c in points:
            key, when, by = c["_key"], c["_date"], judged_by(c)
            mark = marks.get(key)
            value = mark["value"] if mark else None
            ev = ticked.get(key)
            if ev and (not mark or mark["judged_by"] == "desk" or str(ev["at"] or "") > mark["judged_at"]):
                mark = {"state": ev["state"], "judged_by": "you", "value": None, "reason": evmarks.REASON, "judged_at": ev["at"] or at, "ev": True}
            if by == "desk" and not (mark and mark["judged_by"] == "you") and not (mark and mark["state"] == "passed"):
                got = cardcheck.judge(conn, c["_month"]) if c.get("_month") and cardcheck.is_card(c) else _read(judge, cfg, c, today)
                if got:
                    value = _short(got.get("value"), VALUE_MAX) or value
                    verdict = got.get("passed")
                    if when <= today.isoformat() and verdict in (True, False):
                        state = "passed" if verdict else "missed"
                        if not mark or mark["state"] != state:
                            row = {"key": key, "state": state, "judged_by": "desk", "value": value, "reason": None, "for_date": when, "judged_at": at}
                            with conn:
                                conn.execute(
                                    f"INSERT OR REPLACE INTO checkpoint_marks ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", tuple(row.values())
                                )
                            mark = row
                    elif when <= today.isoformat() and verdict is None and mark and mark["judged_by"] == "desk" and mark["state"] == "missed":
                        with conn:
                            conn.execute("DELETE FROM checkpoint_marks WHERE key=? AND judged_by='desk'", (key,))
                        mark = None
            state = mark["state"] if mark else "ahead" if when > today.isoformat() else "due"
            mine = by == "you" or state == "due" or bool(mark and mark["judged_by"] == "you")
            items.append(
                {
                    "key": key,
                    "date": when,
                    "name": c["name"].strip(),
                    "pass": c.get("pass"),
                    "source": c.get("source"),
                    "state": state,
                    "judged_by": mark["judged_by"] if mark else by,
                    "value": value,
                    "reason": mark["reason"] if mark else None,
                    "judged_at": mark["judged_at"] if mark else None,
                    "done": {"method": "POST", "path": f"{PATH}/{key}/done"} if mine else None,
                    "pass_on": {"method": "POST", "path": f"{PATH}/{key}/pass"} if mine else None,
                    "undo": {"method": "DELETE", "path": f"{PATH}/{key}"} if mark and mark["judged_by"] == "you" and not mark.get("ev") else None,
                }
            )
    following = next((i for i in items if i["state"] == "due"), None) or next((i for i in items if i["state"] == "ahead"), None)
    return {"as_of": today.isoformat(), "plan": plan.get("plan") if plan else None, "next": following, "items": items}


def _find(cfg: Config, key: str, now: datetime | None) -> dict:
    found = next((i for i in checkpoints(cfg, now=now)["items"] if i["key"] == key), None)
    if found is None:
        raise FlightPlanError("That checkpoint is not in your flight plan.", 404)
    return found


def mark(cfg: Config, key: str, verdict: bool, reason: str | None = None, *, now: datetime | None = None) -> dict:
    found = _find(cfg, key, now)
    said = "You marked it passed." if verdict else passed(reason).replace("You passed on it", "You marked it not met")
    row = {
        "key": key,
        "state": "passed" if verdict else "missed",
        "judged_by": "you",
        "value": None,
        "reason": said,
        "for_date": found["date"],
        "judged_at": now_iso(_now(now)),
    }
    with session(cfg) as conn, conn:
        conn.execute(f"INSERT OR REPLACE INTO checkpoint_marks ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", tuple(row.values()))
    return {"key": key, "state": row["state"], "reason": said}


def unmark(cfg: Config, key: str, *, now: datetime | None = None) -> dict:
    _find(cfg, key, now)
    with session(cfg) as conn, conn:
        gone = conn.execute("DELETE FROM checkpoint_marks WHERE key=? AND judged_by='you'", (key,)).rowcount
    if not gone:
        raise FlightPlanError("You have not marked that checkpoint.", 409)
    return {"key": key, "cleared": True}


# ---- Email line and Bridge card ----


def _last_weekday(day: date) -> date:
    day -= timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def checkpoint_line(cfg: Config, today: date | None = None, *, now: datetime | None = None) -> str | None:
    if now is None and today is not None:
        now = datetime.combine(today, time(12), ZoneInfo(cfg.timezone))
    out = checkpoints(cfg, now=now)
    day = date.fromisoformat(out["as_of"])
    since = _last_weekday(day).isoformat()
    tz = cfg.timezone
    line = None
    fresh = [i for i in out["items"] if i["judged_at"] and since < local_day(i["judged_at"], tz) <= day.isoformat()]
    if fresh:
        i = fresh[0]
        verdict = "passed" if i["state"] == "passed" else "not met"
        line = f"Checkpoint {verdict}: {i['name']}." + (f" {i['value']}." if i["value"] else "")
    else:
        today_iso = day.isoformat()
        hit = next((i for i in out["items"] if i["date"] == today_iso and i["state"] == "due"), None)
        hit = hit or next((i for i in out["items"] if i["state"] == "due" and i["done"]), None)
        if hit:
            head = "Checkpoint today" if hit["date"] == today_iso else f"Checkpoint from {day_words(hit['date'], tz)}"
            line = f"{head}: {hit['name']}." + (f" Pass when: {hit['pass'].rstrip('.')}." if hit["pass"] else "")
    return _short(line, LINE_MAX)


def _scenario():
    try:
        from desk.engine.flight import scenario_line
    except ImportError:
        return None
    return scenario_line


def flight_card(cfg: Config, today: date | None = None, *, now: datetime | None = None) -> dict | None:
    from desk.decisions.steps import reminders

    if now is None and today is not None:
        now = datetime.combine(today, time(12), ZoneInfo(cfg.timezone))
    with session(cfg) as conn:
        row = _newest(conn)
    if row is None:
        return None
    points = checkpoints(cfg, now=now)
    steps = reminders(cfg, now=now, days=366)["items"]
    action = next((s for s in steps if s["state"] == "now"), None) or (steps[0] if steps else None)
    nxt = points["next"]
    line = _scenario()
    scenario = None
    if line:
        try:
            scenario = _short(line(cfg, date.fromisoformat(points["as_of"])), 80)
        except Exception:  # noqa: BLE001
            scenario = None
    return {
        "as_of": points["as_of"],
        "plan": {"version": row["version"], "name": row["name"], "written": row["written"]},
        "next_action": {k: action[k] for k in ("id", "text", "due_from", "due_to", "state")} if action else None,
        "next_checkpoint": {k: nxt[k] for k in ("key", "name", "date", "pass", "state", "judged_by", "value")} if nxt else None,
        "scenario": scenario,
    }
