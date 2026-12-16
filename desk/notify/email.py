import html
import importlib
import logging
import os
import re
import time
from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from desk.config import Config
from desk.engine import KEYS_AT
from desk.jobrun import _read, _write, now_utc, parse_stamp, stamp
from desk.runlock import run_dir

log = logging.getLogger("desk.notify.email")

# ---- Settings ----

KEY = "RESEND_API_KEY"
TO = "DESK_EMAIL_TO"
SENDER = "Vektor Desk <onboarding@resend.dev>"
API = "https://api.resend.com/emails"
NO_TO = f"{TO} isn't set, so the desk doesn't know where to send the Daily brief"
STALE_DAYS = 4
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
AMOUNT = re.compile(r"[-+]?\$\s?\d[\d,]*(?:\.\d+)?(?:\s?[kKmMbB]\b)?")
LONG_NUMBER = re.compile(r"\b\d{6,}\b")
TIMEOUT = 15
TRIES = 2
RETRY_WAIT = 30
MAX_ITEMS = 8
LINE_MAX = 160
LAB_MAX = 200
SHOWN = ("now", "soon")
SCHEDULE = "Weekdays 6:50 AM ET"
FEEDS = {
    "reminders": ("desk.decisions.steps", "reminders"),
    "lab": ("desk.engine.lab", "daily"),
}


def state_file(cfg: Config) -> Path:
    return run_dir(cfg) / "email.json"


# ---- Feeds ----


def _feed(name: str, *args) -> tuple[dict | None, str | None]:
    module, attr = FEEDS[name]
    try:
        fn = getattr(importlib.import_module(module), attr, None)
    except ImportError:
        fn = None
    if fn is None:
        return None, None
    try:
        out = fn(*args)
    except Exception as e:  # noqa: BLE001
        log.warning("email: %s feed failed: %s", name, e)
        return None, f"{name}: {type(e).__name__}"
    return (out if isinstance(out, dict) else None), None


def _clip(text: str, limit: int) -> str:
    text = " ".join(LONG_NUMBER.sub("…", str(text or "")).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _day(value) -> str | None:
    try:
        d = date.fromisoformat(str(value)[:10])
    except ValueError:
        return None
    return f"{d:%a} {d:%b} {d.day}"


def _when(item: dict) -> str:
    left = item.get("days_left")
    due_to, due_from = _day(item.get("due_to")), _day(item.get("due_from"))
    if item.get("state") == "now":
        if isinstance(left, int) and left < 0 and due_to:
            return f"overdue since {due_to}"
        if left == 0:
            return "today"
        return f"by {due_to}" if due_to else "today"
    if due_from:
        return f"from {due_from}"
    return f"by {due_to}" if due_to else "soon"


def _items(feed: dict | None) -> list[dict]:
    rows = [i for i in (feed or {}).get("items") or [] if isinstance(i, dict) and i.get("state") in SHOWN and i.get("text")]
    rows.sort(key=lambda i: (SHOWN.index(i["state"]), i.get("days_left") if isinstance(i.get("days_left"), int) else 999))
    return [{"text": _clip(i["text"], LINE_MAX), "when": _when(i), "state": i["state"]} for i in rows[:MAX_ITEMS]]


def _lab_line(feed: dict | None) -> str | None:
    if not feed:
        return None
    words = feed.get("words")
    if isinstance(words, str) and words.strip():
        return _clip(AMOUNT.sub("$…", words), LAB_MAX)
    leader, verdict = feed.get("leader"), feed.get("verdict")
    if not leader and not verdict:
        return None
    parts = [f"{feed[k]} {k}" for k in ("tried", "retested") if isinstance(feed.get(k), int)]
    head = f"leader {leader}" + (f", {verdict}" if verdict else "") if leader else str(verdict)
    return _clip(AMOUNT.sub("$…", "; ".join([head, *parts])), LAB_MAX)


# ---- Compose ----


def _subject(items: list[dict]) -> str:
    now = sum(i["state"] == "now" for i in items)
    if now:
        return f"Desk: {now} to do today"
    if items:
        return f"Desk: {len(items)} coming up"
    return "Desk: nothing to do today"


def _html(subject: str, items: list[dict], lab: str | None, link: str) -> str:
    e = html.escape
    rows = (
        "".join(f'<li style="margin:0 0 6px">{e(i["text"])} <span style="color:#6b7280">· {e(i["when"])}</span></li>' for i in items)
        or '<li style="margin:0 0 6px">Nothing to do today.</li>'
    )
    lab_row = f'<p style="margin:14px 0 0"><b>Lab:</b> {e(lab)}</p>' if lab else ""
    return (
        '<div style="font-family:system-ui,-apple-system,Segoe UI,sans-serif;font-size:15px;line-height:1.45;color:#1f2937;max-width:560px">'
        f'<p style="margin:0 0 10px;font-weight:600">{e(subject.removeprefix("Desk: "))}</p>'
        f'<ul style="margin:0;padding-left:18px">{rows}</ul>{lab_row}'
        f'<p style="margin:16px 0 0"><a href="{e(link)}" style="color:#2B2D42">Open the desk</a></p>'
        "</div>"
    )


def compose(cfg: Config, today: date | None = None) -> dict:
    today = today or datetime.now(ZoneInfo(cfg.timezone)).date()
    reminders, r_err = _feed("reminders", cfg, today)
    lab_feed, l_err = _feed("lab", cfg)
    items = _items(reminders)
    lab = _lab_line(lab_feed)
    subject = _subject(items)
    link = cfg.public_url + "/"
    lines = [f"- {i['text']} · {i['when']}" for i in items] or ["Nothing to do today."]
    if lab:
        lines += ["", f"Lab: {lab}"]
    lines += ["", f"Open the desk: {link}"]
    return {
        "day": today.isoformat(),
        "subject": subject,
        "text": "\n".join(lines),
        "html": _html(subject, items, lab, link),
        "items": len(items),
        "lab": lab is not None,
        "feeds": {"reminders": reminders is not None, "lab": lab_feed is not None},
        "feed_errors": [e for e in (r_err, l_err) if e],
    }


# ---- Send ----


def _mask(text: str) -> str:
    return EMAIL.sub("…@…", str(text))[:300]


def _post(session, key: str, body: dict):
    return (session or requests).post(API, json=body, headers={"Authorization": f"Bearer {key}"}, timeout=TIMEOUT)


def _send(session, key: str, to: str, mail: dict, sleep: Callable[[float], None]) -> tuple[str | None, str | None]:
    body = {"from": SENDER, "to": [to], "subject": mail["subject"], "text": mail["text"], "html": mail["html"]}
    error = None
    for n in range(TRIES):
        try:
            res = _post(session, key, body)
            if res.status_code < 300:
                data = res.json() if res.content else {}
                return (data.get("id") if isinstance(data, dict) else None), None
            error = f"Resend answered {res.status_code}: {_mask(res.text)}"
            if res.status_code < 500 and res.status_code != 429:
                break
        except requests.RequestException as e:
            error = _mask(e)
        if n + 1 < TRIES:
            sleep(RETRY_WAIT)
    return None, error


def send_brief(
    cfg: Config,
    env: Mapping[str, str] | None = None,
    session=None,
    now: datetime | None = None,
    force: bool = False,
    sleep: Callable[[float], None] | None = None,
) -> dict:
    env = os.environ if env is None else env
    now = now or now_utc()
    day = now.astimezone(ZoneInfo(cfg.timezone)).date()
    before = _read(state_file(cfg)) or {}
    out = {"tried": stamp(now), "day": day.isoformat()}
    key, to = env.get(KEY, "").strip(), env.get(TO, "").strip()
    if cfg.demo:
        out |= {"status": "demo"}
    elif not force and before.get("sent_day") == day.isoformat():
        return before | {"status": "already", "tried": stamp(now)}
    elif not key:
        out |= {"status": "off", "why": f"{KEY} isn't set"}
    elif not to:
        out |= {"status": "failed", "error": NO_TO}
    else:
        mail = compose(cfg, day)
        sent_id, error = _send(session, key, to, mail, sleep or time.sleep)
        out |= {"subject": mail["subject"], "items": mail["items"], "lab": mail["lab"], "feed_errors": mail["feed_errors"]}
        if sent_id is not None or error is None:
            out |= {"status": "sent", "id": sent_id, "sent": stamp(now), "sent_day": day.isoformat(), "error": None}
        else:
            out |= {"status": "failed", "error": error}
    keep = {k: before[k] for k in ("sent", "sent_day", "subject", "id") if k in before and k not in out}
    state = keep | out
    _write(state_file(cfg), state)
    return state


def health(cfg: Config, env: Mapping[str, str] | None = None, now: datetime | None = None) -> dict | None:
    env = os.environ if env is None else env
    if cfg.demo or not env.get(KEY, "").strip():
        return None
    now = now or now_utc()
    state = _read(state_file(cfg)) or {}
    fix = f"Fix: add {TO}, the address to send it to, in {KEYS_AT}."
    if not env.get(TO, "").strip():
        return {
            "status": "warn",
            "detail": f"{NO_TO}. {fix}",
            "say": "Your morning email isn't going out: the desk doesn't know which address to send it to.",
        }
    sent = parse_stamp(state.get("sent"))
    if state.get("status") == "failed":
        return {
            "status": "warn",
            "detail": f"The Daily brief failed on {state.get('day')}: {state.get('error')}",
            "say": "Your morning email didn't go out. The desk tries again on the next weekday.",
        }
    if state.get("tried") and (sent is None or now - sent > timedelta(days=STALE_DAYS)):
        return {
            "status": "warn",
            "detail": f"No Daily brief has gone out in {STALE_DAYS} days (last {state.get('sent') or 'never'}).",
            "say": "Your morning email hasn't gone out lately.",
        }
    if sent is None:
        return {
            "status": "ok",
            "detail": "The first Daily brief goes out on the next weekday at 6:50 AM ET.",
            "say": "Your morning email starts on the next weekday.",
        }
    return {"status": "ok", "detail": f"Daily brief sent {state.get('sent')}.", "say": "Your morning email is going out."}


def describe(cfg: Config, keys: Mapping[str, str]) -> dict:
    state = _read(state_file(cfg)) or {}
    return {
        "on": KEY in keys and TO in keys and not cfg.demo,
        "key_set": KEY in keys,
        "to_set": TO in keys,
        "schedule": SCHEDULE,
        "sender": SENDER,
        "last_tried": state.get("tried"),
        "last_status": state.get("status"),
        "last_sent": state.get("sent"),
        "last_subject": state.get("subject"),
        "last_error": state.get("error") or state.get("why"),
    }
