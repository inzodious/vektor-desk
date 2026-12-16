import dataclasses
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse

from desk import jobrun, overnight
from desk.config import Config
from desk.runlock import run_dir

PROC = Path("/proc/meminfo")
ARC = Path("/proc/spl/kstat/zfs/arcstats")
CGROUP = Path("/sys/fs/cgroup")
LOW_MB = 1000
ROOMY_MB = 1500
TIGHT_MB = 1000
KILL_HOLD = timedelta(minutes=30)
MODES = ("auto", "on", "off")
PAUSED: tuple[str, ...] = ()
FRESH = timedelta(minutes=10)
HOST_FRESH = timedelta(minutes=15)
RECENT = timedelta(hours=48)
SAME_KILL = timedelta(minutes=3)
SAMPLE_EVERY = timedelta(minutes=5)
SAMPLE_SLACK = timedelta(seconds=30)
SAMPLE_KEEP = timedelta(hours=48)
SAMPLE_MAX = SAMPLE_KEEP // SAMPLE_EVERY
SAMPLE_JOBS = 12
KILLED = (-9, 137)
LOG_KEEP = 200
EARLIER_LIMITS = (("2026-12-16T21:01:00Z", {"api": 192, "cron": 544, "lab": 512, "eval": 1024, "tailscale": 128, "caddy": 64, "ntfy": 96}),)
LIMITS_KEEP = 20
SERVICES = {"cron": "scheduler", "api": "app", "lab": "lab", "eval": "eval session", "caddy": "web server", "ntfy": "phone alerts", "tailscale": "tailnet"}


# ---- Reading the box ----


def _arc(path: Path | None = None) -> int | None:
    try:
        for line in (path or ARC).read_text().splitlines():
            parts = line.split()
            if len(parts) == 3 and parts[0] == "size":
                return int(parts[2]) // 2**20
    except (OSError, ValueError):
        return None
    return None


def meminfo(path: Path | None = None, arc: Path | None = None) -> dict | None:
    try:
        rows = {}
        for line in (path or PROC).read_text().splitlines():
            key, _, rest = line.partition(":")
            rows[key.strip()] = int(rest.split()[0])
    except (OSError, ValueError, IndexError):
        return None
    if "MemTotal" not in rows or "MemAvailable" not in rows:
        return None
    return {
        "total_mb": rows["MemTotal"] // 1024,
        "available_mb": rows["MemAvailable"] // 1024,
        "swap_mb": rows.get("SwapTotal", 0) // 1024,
        "cache_mb": _arc(arc),
        "apps_mb": rows["AnonPages"] // 1024 if "AnonPages" in rows else None,
    }


def claude_processes(root: Path | None = None, binary: str | None = None) -> int | None:
    name = Path(binary or os.environ.get("DESK_CLAUDE_BIN", "claude")).name
    try:
        entries = [p for p in (root or PROC.parent).iterdir() if p.name.isdigit()]
    except OSError:
        return None
    count = 0
    for entry in entries:
        try:
            args = (entry / "cmdline").read_bytes().split(b"\0")[:2]
        except OSError:
            continue
        count += any(Path(arg.decode("utf-8", "replace")).name == name for arg in args if arg)
    return count


def _number(path: Path) -> int | None:
    try:
        text = path.read_text().strip()
    except OSError:
        return None
    return int(text) if text.isdigit() else None


def cgroup(root: Path | None = None) -> dict:
    root = root or CGROUP
    limit, used, peak = _number(root / "memory.max"), _number(root / "memory.current"), _number(root / "memory.peak")
    events: dict[str, int] = {}
    try:
        for line in (root / "memory.events").read_text().splitlines():
            key, _, value = line.partition(" ")
            events[key] = int(value)
    except (OSError, ValueError):
        events = {}
    return {
        "limit_mb": limit // 2**20 if limit else None,
        "used_mb": used // 2**20 if used is not None else None,
        "peak_mb": peak // 2**20 if peak is not None else None,
        "oom_kills": events.get("oom_kill"),
        "cap_hits": events.get("oom"),
    }


def kill_scope(before: dict | None, after: dict | None) -> str | None:
    if not before or not after or before.get("oom_kills") is None or after.get("oom_kills") is None:
        return None
    if after["oom_kills"] <= before["oom_kills"]:
        return None
    return "cap" if (after.get("cap_hits") or 0) > (before.get("cap_hits") or 0) else "box"


def job_words(scope: str, limit_mb: int | None = None) -> str:
    if scope == "cap":
        return f"It needed more memory than the scheduler is allowed{f' ({limit_mb:,} MB)' if limit_mb else ''} and was stopped."
    return "The box ran out of memory and stopped it."


# ---- Low-memory mode ----


def mode_file(cfg: Config) -> Path:
    return run_dir(cfg) / "low-memory.mode.json"


def state_file(cfg: Config) -> Path:
    return run_dir(cfg) / "low-memory.state.json"


def waiting_file(cfg: Config) -> Path:
    return run_dir(cfg) / "waiting.json"


def history_file(cfg: Config) -> Path:
    return run_dir(cfg) / "memory-history.json"


def read_mode(cfg: Config) -> str:
    chosen = (jobrun._read(mode_file(cfg)) or {}).get("mode")
    if chosen in MODES:
        return chosen
    default = os.environ.get("DESK_LOW_MEMORY", "auto")
    return default if default in MODES else "auto"


def set_mode(cfg: Config, mode: str, client: str | None = None, now: datetime | None = None) -> dict:
    now = now or jobrun.now_utc()
    jobrun._write(mode_file(cfg), {"mode": mode, "set_at": jobrun.stamp(now), "client": client})
    jobrun.log_request(cfg, {"at": jobrun.stamp(now), "job": "low-memory", "client": client, "outcome": mode})
    return low_memory(cfg, now, trust=False)


def decide(mode: str, available_mb: int | None, was_on: bool, stopped: bool = False) -> tuple[bool, str | None]:
    if mode == "on":
        return True, "You switched it on."
    if mode == "off":
        return False, None
    if stopped:
        return True, f"Something was stopped for memory in the last {int(KILL_HOLD.total_seconds() // 60)} minutes."
    if available_mb is None:
        return was_on, "The box's memory can't be read, so it stays on." if was_on else None
    if available_mb < LOW_MB:
        return True, f"The box has {gb(available_mb)} free, under the {gb(LOW_MB)} floor."
    if was_on and available_mb < ROOMY_MB:
        return True, f"The box has {gb(available_mb)} free. It switches itself off at {gb(ROOMY_MB)}."
    return False, None


def box_short(event: dict) -> bool:
    return event.get("scope") != "cap" or event.get("kind") == "job" or event.get("name") == "cron"


def stopped_lately(cfg: Config, now: datetime) -> bool:
    rows = killed(cfg, now, host_report(cfg, now))
    return any(box_short(e) and timedelta(0) <= now - jobrun.parse_stamp(e["at"]) <= KILL_HOLD for e in counted(rows))


def low_memory(cfg: Config, now: datetime | None = None, trust: bool = True, info: dict | None = None) -> dict:
    now = now or jobrun.now_utc()
    mode = read_mode(cfg)
    last = jobrun._read(state_file(cfg)) or {}
    seen = jobrun.parse_stamp(last.get("checked_at"))
    if trust and last.get("mode") == mode and seen is not None and timedelta(0) <= now - seen <= FRESH:
        return last
    info = info or meminfo() or {}
    on, why = decide(mode, info.get("available_mb"), bool(last.get("on")), mode == "auto" and stopped_lately(cfg, now))
    since = None if not on else last.get("since") if last.get("on") and last.get("since") else jobrun.stamp(now)
    return {"on": on, "mode": mode, "why": why, "since": since, "checked_at": jobrun.stamp(now), "paused": list(PAUSED) if on else []}


def refresh(cfg: Config, now: datetime | None = None, info: dict | None = None, group: dict | None = None) -> dict:
    state = low_memory(cfg, now, trust=False, info=info)
    group = group if group is not None else cgroup()
    state["scheduler"] = {"limit_mb": group.get("limit_mb"), "used_mb": group.get("used_mb"), "peak_mb": group.get("peak_mb")}
    try:
        jobrun._write(state_file(cfg), state)
    except OSError:
        pass
    return state


# ---- What was stopped ----


def kills_file(cfg: Config) -> Path:
    return run_dir(cfg) / "oom.log"


def record_kill(cfg: Config, name: str, title: str, scope: str, now: datetime | None = None) -> None:
    path = kills_file(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        lines = path.read_text().splitlines()[-LOG_KEEP:]
    except OSError:
        lines = []
    lines.append(json.dumps({"at": jobrun.stamp(now or jobrun.now_utc()), "name": name, "title": title, "scope": scope}))
    path.write_text("\n".join(lines) + "\n")


def host_report(cfg: Config, now: datetime) -> dict | None:
    report = jobrun._read(run_dir(cfg) / "box" / "memory.json")
    seen = jobrun.parse_stamp((report or {}).get("checked_at"))
    if report is None or seen is None:
        return None
    return report | {"fresh": now - seen <= HOST_FRESH}


def _job_kills(cfg: Config) -> list[dict]:
    out = []
    try:
        lines = kills_file(cfg).read_text().splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict) or jobrun.parse_stamp(row.get("at")) is None:
            continue
        what = str(row.get("title") or row.get("name") or "A job")
        why = "it needed more memory than the scheduler is allowed" if row.get("scope") == "cap" else "the box ran out of memory"
        out.append(
            {"at": row["at"], "kind": "job", "name": str(row.get("name") or ""), "scope": row.get("scope") or "box", "words": f"{what} was stopped: {why}."}
        )
    return out


def _host_kills(host: dict | None, jobs: list[dict]) -> list[dict]:
    out = []
    times = [jobrun.parse_stamp(j["at"]) for j in jobs]
    for row in (host or {}).get("kills") or []:
        at = jobrun.parse_stamp(row.get("at")) if isinstance(row, dict) else None
        if at is None:
            continue
        service = str(row.get("service") or "")
        if service == "cron" and any(t is not None and abs(t - at) <= SAME_KILL for t in times):
            continue
        process = jobrun.plain(str(row.get("process") or "")) or "a program"
        where = f"the desk's {SERVICES.get(service, service)}" if service else None
        if row.get("scope") == "cap" and where:
            words = f"{where[0].upper()}{where[1:]} needed more memory than it is allowed, and {process} was stopped."
        elif where:
            words = f"The box ran out of memory and stopped {process} in {where}."
        else:
            words = f"The box ran out of memory and stopped {process}, a program outside the desk."
        out.append(
            {"at": row["at"], "kind": "service" if service else "outside", "name": service or process, "scope": row.get("scope") or "box", "words": words}
        )
    return out


def killed(cfg: Config, now: datetime, host: dict | None = None) -> list[dict]:
    jobs = _job_kills(cfg)
    rows = jobs + _host_kills(host, jobs)
    recent = [e for e in rows if timedelta(0) <= now - jobrun.parse_stamp(e["at"]) <= RECENT]
    limits, log = current_limits(cfg, host), (jobrun._read(limits_file(cfg)) or {}).get("services") or {}
    for e in recent:
        service = "cron" if e["kind"] == "job" else e["name"] if e["kind"] == "service" else None
        then = limit_then(log, service, jobrun.parse_stamp(e["at"])) if e["scope"] == "cap" and service else None
        now_mb = limits.get(service) if service else None
        e["earlier_limit"] = then is not None and now_mb is not None and then < now_mb
        if e["earlier_limit"]:
            e["words"] += f" That was under its earlier limit of {gb(then)}; it has {gb(now_mb)} now."
    return sorted(recent, key=lambda e: jobrun.parse_stamp(e["at"]), reverse=True)[:20]


def counted(events: list[dict]) -> list[dict]:
    return [e for e in events if not e.get("earlier_limit")]


# ---- Limits over time ----


def limits_file(cfg: Config) -> Path:
    return run_dir(cfg) / "memory-limits.json"


def current_limits(cfg: Config, host: dict | None) -> dict[str, int]:
    return {name: row["limit_mb"] for name, row in services(cfg, host).items() if row and isinstance(row.get("limit_mb"), int)}


def track_limits(cfg: Config, host: dict | None, now: datetime) -> dict:
    log = (jobrun._read(limits_file(cfg)) or {}).get("services") or {}
    changed = False
    for name, mb in current_limits(cfg, host).items():
        rows = log.get(name) if isinstance(log.get(name), list) else []
        if not rows or rows[-1].get("limit_mb") != mb:
            log[name] = [*rows, {"since": jobrun.stamp(now), "limit_mb": mb}][-LIMITS_KEEP:]
            changed = True
    if changed:
        try:
            jobrun._write(limits_file(cfg), {"services": log})
        except OSError:
            pass
    return log


def limit_then(log: dict, service: str, at: datetime | None) -> int | None:
    if at is None:
        return None
    seen = [r for r in log.get(service) or [] if isinstance(r, dict) and (jobrun.parse_stamp(r.get("since")) or at) <= at]
    if seen and isinstance(seen[-1].get("limit_mb"), int):
        return seen[-1]["limit_mb"]
    for until, limits in EARLIER_LIMITS:
        if at < jobrun.parse_stamp(until):
            return limits.get(service)
    return None


# ---- What the app sees ----


def gb(mb: int) -> str:
    return f"{mb / 1024:.1f} GB" if mb >= 1024 else f"{mb:,} MB"


def waiting(cfg: Config) -> list[dict]:
    rows = jobrun._read(waiting_file(cfg)) or {}
    out = [{"job": name, "title": jobrun.job_title(name), "since": row.get("since")} for name, row in rows.items() if isinstance(row, dict)]
    return sorted(out, key=lambda w: str(w["since"]))


def night_on(cfg: Config) -> bool:
    try:
        return overnight.active(cfg)
    except Exception:  # noqa: BLE001
        return False


def turns(cfg: Config) -> tuple[list[dict], list[dict]]:
    queue = waiting(cfg)
    return ([], queue) if queue and night_on(cfg) else (queue, [])


def waiting_for(cfg: Config) -> str:
    return "night" if night_on(cfg) else "memory"


def note(info: dict | None, low: dict, queue: list[dict], events: list[dict]) -> str:
    if info is None:
        words = "The box's memory can't be read from here."
    else:
        words = f"The box has {gb(info['available_mb'])} of {gb(info['total_mb'])} free" + ("" if info["swap_mb"] else ", and no swap") + "."
        if (info.get("cache_mb") or 0) >= 1024:
            words += f" Its ZFS file cache holds {gb(info['cache_mb'])}, which it hands back under pressure, but slowly."
    if low["on"]:
        words += " Low-memory mode is on: heavy jobs run one at a time."
        if low.get("paused"):
            words += f" Paused: {', '.join(SERVICES.get(p, p) for p in low['paused'])}."
    if queue:
        words += f" Waiting for a turn: {', '.join(w['title'] for w in queue[:4])}{' and more' if len(queue) > 4 else ''}."
    if events:
        words += f" Stopped for memory in the last two days: {len(events)}. Latest: {events[0]['words']}"
    return words


def _mb(row: dict, key: str) -> int | None:
    value = row.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def services(cfg: Config, host: dict | None) -> dict:
    out: dict[str, dict | None] = dict.fromkeys(SERVICES)
    seen = (host or {}).get("services") if (host or {}).get("fresh") else None
    for name, row in (seen or {}).items() if isinstance(seen, dict) else []:
        if name in out and isinstance(row, dict):
            out[name] = {k: _mb(row, k) for k in ("used_mb", "peak_mb", "limit_mb")} | {"from": "box", "at": host.get("checked_at")}
    own = (jobrun._read(state_file(cfg)) or {}).get("scheduler")
    if out["cron"] is None and isinstance(own, dict):
        out["cron"] = {k: _mb(own, k) for k in ("used_mb", "peak_mb", "limit_mb")} | {"from": "scheduler", "at": None}
    return out


def status(cfg: Config, now: datetime | None = None, info: dict | None = None) -> dict:
    now = now or jobrun.now_utc()
    info = info if info is not None else meminfo()
    low = low_memory(cfg, now, info=info)
    host = host_report(cfg, now)
    track_limits(cfg, host, now)
    events = killed(cfg, now, host)
    queue, night = turns(cfg)
    state = "unknown" if info is None else "tight" if info["available_mb"] < TIGHT_MB else "ok"
    return {
        "state": state,
        "total_mb": (info or {}).get("total_mb"),
        "available_mb": (info or {}).get("available_mb"),
        "swap_mb": (info or {}).get("swap_mb"),
        "cache_mb": (info or {}).get("cache_mb"),
        "scheduler": (jobrun._read(state_file(cfg)) or {}).get("scheduler"),
        "services": services(cfg, host),
        "low_memory": {k: low.get(k) for k in ("on", "mode", "why", "since", "paused")} | {"low_mb": LOW_MB, "roomy_mb": ROOMY_MB},
        "waiting": queue,
        "queued_for_night": night,
        "killed": events,
        "host_seen": host is not None and bool(host.get("fresh")),
        "note": note(info, low, queue, events),
    }


# ---- The last two days ----


def history(cfg: Config, now: datetime | None = None) -> list[dict]:
    now = now or jobrun.now_utc()
    rows = (jobrun._read(history_file(cfg)) or {}).get("samples")
    kept = []
    for row in rows if isinstance(rows, list) else []:
        seen = jobrun.parse_stamp(row.get("at")) if isinstance(row, dict) else None
        if seen is not None and now - SAMPLE_KEEP <= seen <= now:
            kept.append(row)
    return kept[-SAMPLE_MAX:]


def sample(cfg: Config, now: datetime | None = None, low: bool = False, running: list[str] | None = None, reading: dict | None = None) -> dict | None:
    now = now or jobrun.now_utc()
    rows = history(cfg, now)
    last = jobrun.parse_stamp(rows[-1]["at"]) if rows else None
    if last is not None and now - last < SAMPLE_EVERY - SAMPLE_SLACK:
        return None
    seen = reading if reading is not None else (meminfo() or {}) | {"scheduler_mb": cgroup().get("used_mb"), "claude_processes": claude_processes()}
    row = {
        "at": jobrun.stamp(now),
        "free_mb": seen.get("available_mb"),
        "cache_mb": seen.get("cache_mb"),
        "apps_mb": seen.get("apps_mb"),
        "scheduler_mb": seen.get("scheduler_mb"),
        "claude_processes": seen.get("claude_processes"),
        "low": bool(low),
        "running": [str(name) for name in (running or [])[:SAMPLE_JOBS]],
    }
    jobrun._write(history_file(cfg), {"samples": [*rows, row][-SAMPLE_MAX:]})
    return row


def history_block(cfg: Config, now: datetime | None = None) -> dict:
    return {"every_minutes": SAMPLE_EVERY // timedelta(minutes=1), "keeps_hours": SAMPLE_KEEP // timedelta(hours=1), "samples": history(cfg, now)}


# ---- Pausing a service while the mode is on ----


def hold(command: list[str], name: str, cfg: Config, every: float = 30.0, grace: float = 20.0) -> int:
    child: subprocess.Popen | None = None
    stopping = False

    def stop(*_) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    def end() -> None:
        nonlocal child
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=grace)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        child = None

    paused = None
    while not stopping:
        on = bool(low_memory(cfg).get("on"))
        if on and paused is not True:
            print(f"low-memory mode is on: {name} is paused", flush=True)
            end()
        if not on and child is None:
            print(f"starting {name}" if paused is None else f"low-memory mode is off: starting {name}", flush=True)
            child = subprocess.Popen(command)  # noqa: S603
        paused = on
        waited = 0.0
        while waited < every and not stopping:
            if child is not None and child.poll() is not None:
                return child.returncode if child.returncode >= 0 else 128 - child.returncode
            time.sleep(min(1.0, every))
            waited += 1.0
    end()
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(json.dumps(status(Config.from_env()), indent=2))
        return 0
    if argv == ["line"]:
        print(status(Config.from_env())["note"])
        return 0
    if argv[0] == "hold" and "--" in argv:
        split = argv.index("--")
        opts, command = argv[1:split], argv[split + 1 :]
        name = opts[opts.index("--name") + 1] if "--name" in opts[:-1] else "this service"
        cfg = Config.from_env()
        if "--data" in opts[:-1]:
            cfg = dataclasses.replace(cfg, data_dir=Path(opts[opts.index("--data") + 1]))
        if command:
            return hold(command, name, cfg)
    print("usage: python -m desk.memory [line | hold [--name NAME] [--data DIR] -- COMMAND...]", file=sys.stderr)
    return 2


# ---- API ----

router = APIRouter()
NO_STORE = {"Cache-Control": "no-store"}


@router.get("/api/memory")
def get_memory(request: Request, history: bool = False) -> JSONResponse:
    cfg = request.app.state.cfg
    body = status(cfg) | ({"history": history_block(cfg)} if history else {})
    own = cgroup()
    if own.get("limit_mb") is not None or own.get("used_mb") is not None:
        body["services"]["api"] = {k: own.get(k) for k in ("used_mb", "peak_mb", "limit_mb")} | {"from": "api", "at": jobrun.stamp(jobrun.now_utc())}
    return JSONResponse(body, headers=NO_STORE)


@router.put("/api/memory/low")
def put_low(request: Request, body: dict = Body(default_factory=dict)) -> JSONResponse:  # noqa: B008
    cfg = request.app.state.cfg
    mode = body.get("mode") if isinstance(body, dict) else None
    if mode not in MODES:
        return JSONResponse({"ok": False, "error": "bad_mode", "message": "Mode is auto, on or off."}, status_code=422, headers=NO_STORE)
    set_mode(cfg, mode, request.client.host if request.client else None)
    return JSONResponse({"ok": True} | status(cfg), headers=NO_STORE)


if __name__ == "__main__":
    sys.exit(main())
