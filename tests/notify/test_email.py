import json
import sys
import types
from datetime import UTC, date, datetime, timedelta

import pytest
import requests

from desk.jobrun import _write
from desk.notify import email
from desk.notify.__main__ import main
from desk.notify.email import compose, send_brief, state_file

NOW = datetime(2026, 12, 17, 11, 50, tzinfo=UTC)
KEYS = {"RESEND_API_KEY": "re_test", "DESK_EMAIL_TO": "me@example.org"}


class Res:
    def __init__(self, status, body):
        self.status_code = status
        self.text = json.dumps(body)
        self.content = self.text.encode()
        self._body = body

    def json(self):
        return self._body


class FakeResend:
    def __init__(self, *answers):
        self.answers = list(answers) or [Res(200, {"id": "em_1"})]
        self.sent = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.sent.append((url, json, headers))
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


def _feeds(monkeypatch, reminders=None, lab=None, broken=False):
    steps = types.ModuleType("desk.decisions.steps")
    lab_mod = types.ModuleType("desk.engine.lab")
    if reminders is not None:
        steps.reminders = lambda cfg, today: reminders
    if broken:

        def boom(cfg):
            raise RuntimeError("no lab")

        lab_mod.daily = boom
    elif lab is not None:
        lab_mod.daily = lambda cfg: lab
    monkeypatch.setitem(sys.modules, "desk.decisions.steps", steps)
    monkeypatch.setitem(sys.modules, "desk.engine.lab", lab_mod)


REMINDERS = {
    "as_of": "2026-12-17",
    "items": [
        {"id": "a", "text": "Move $1,000 to checking for the card", "due_from": "2026-12-17", "due_to": "2026-12-17", "days_left": 0, "state": "now"},
        {"id": "b", "text": "Sell 105 ASTS for the tax loss", "due_from": "2026-12-21", "due_to": "2026-12-31", "days_left": 4, "state": "soon"},
        {"id": "c", "text": "Rebalance FTEC", "due_from": "2027-01-05", "due_to": "2027-01-09", "days_left": 19, "state": "later"},
        {"id": "d", "text": "Check account 123456789", "due_from": None, "due_to": "2026-12-19", "days_left": 2, "state": "now"},
        {"id": "e", "text": "Review the plan", "due_from": "2026-12-10", "due_to": "2026-12-12", "days_left": -5, "state": "now"},
    ],
}
LAB = {"night": "2026-12-16", "tracked": 12, "retested": 3, "tried": 5, "leader": "Sector momentum", "verdict": "holds up", "words": None}


def test_compose_lists_now_then_soon_with_dates(cfg, monkeypatch):
    _feeds(monkeypatch, REMINDERS, LAB)
    mail = compose(cfg, date(2026, 12, 17))
    assert mail["subject"] == "Desk: 3 to do today"
    assert mail["text"].splitlines() == [
        "- Review the plan · overdue since Sat Dec 12",
        "- Move $1,000 to checking for the card · today",
        "- Check account … · by Sat Dec 19",
        "- Sell 105 ASTS for the tax loss · from Mon Dec 21",
        "",
        "Lab: leader Sector momentum, holds up; 5 tried; 3 retested",
        "",
        "Open the desk: https://desk.escape-vektor.com/",
    ]
    assert "Rebalance" not in mail["text"]
    assert mail["items"] == 4 and mail["lab"] and mail["feeds"] == {"reminders": True, "lab": True}
    assert "<li" in mail["html"] and "Open the desk" in mail["html"]


def test_compose_works_with_no_feeds_and_a_broken_one(cfg, monkeypatch):
    _feeds(monkeypatch)
    mail = compose(cfg, date(2026, 12, 17))
    assert mail["subject"] == "Desk: nothing to do today"
    assert mail["text"].splitlines()[0] == "Nothing to do today."
    assert mail["feeds"] == {"reminders": False, "lab": False}
    _feeds(monkeypatch, {"items": []}, broken=True)
    mail = compose(cfg, date(2026, 12, 17))
    assert mail["subject"] == "Desk: nothing to do today"
    assert mail["feed_errors"] == ["lab: RuntimeError"]


def test_lab_words_hide_amounts_and_html_is_escaped(cfg, monkeypatch):
    _feeds(
        monkeypatch,
        {"items": [{"text": "<b>Buy</b> FXAIX", "state": "soon", "due_from": "2026-12-22"}]},
        {"words": "Momentum beat the plan by $2,400 over 10 years."},
    )
    mail = compose(cfg, date(2026, 12, 17))
    assert mail["subject"] == "Desk: 1 coming up"
    assert "Lab: Momentum beat the plan by $… over 10 years." in mail["text"]
    assert "&lt;b&gt;Buy&lt;/b&gt;" in mail["html"] and "<b>Buy" not in mail["html"]


def test_send_once_a_day(cfg, monkeypatch):
    _feeds(monkeypatch, REMINDERS, LAB)
    resend = FakeResend()
    state = send_brief(cfg, KEYS, resend, NOW)
    assert state["status"] == "sent" and state["id"] == "em_1" and state["sent_day"] == "2026-12-17"
    url, body, headers = resend.sent[0]
    assert url == email.API and headers == {"Authorization": "Bearer re_test"}
    assert body["to"] == ["me@example.org"] and body["from"] == email.SENDER and body["subject"] == "Desk: 3 to do today"
    assert send_brief(cfg, KEYS, resend, NOW)["status"] == "already"
    assert len(resend.sent) == 1
    assert send_brief(cfg, KEYS, resend, NOW, force=True)["status"] == "sent"
    assert len(resend.sent) == 2
    saved = json.loads(state_file(cfg).read_text())
    assert "me@example.org" not in json.dumps(saved) and "re_test" not in json.dumps(saved)


def test_missing_key_is_quietly_off(cfg, monkeypatch, capsys):
    _feeds(monkeypatch)
    resend = FakeResend()
    state = send_brief(cfg, {}, resend, NOW)
    assert state["status"] == "off" and resend.sent == []
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.setenv("DESK_DATA_DIR", str(cfg.data_dir))
    assert main(["email"]) == 0
    assert capsys.readouterr().out.startswith("off: RESEND_API_KEY isn't set")


def test_a_key_without_a_recipient_is_a_failure_he_can_see(cfg, monkeypatch, capsys):
    _feeds(monkeypatch)
    resend = FakeResend()
    state = send_brief(cfg, {"RESEND_API_KEY": "re_test"}, resend, NOW)
    assert state["status"] == "failed" and "DESK_EMAIL_TO isn't set" in state["error"] and resend.sent == []
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.delenv("DESK_EMAIL_TO", raising=False)
    monkeypatch.setenv("DESK_DATA_DIR", str(cfg.data_dir))
    assert main(["email"]) == 1
    assert capsys.readouterr().out.startswith("failed: DESK_EMAIL_TO isn't set")


def test_health_reads_the_email_state(cfg, monkeypatch):
    _feeds(monkeypatch)
    assert email.health(cfg, {}) is None
    missing = email.health(cfg, {"RESEND_API_KEY": "re_test"})
    assert missing["status"] == "warn" and "doesn't know which address" in missing["say"] and "Settings, Data, Keys" in missing["detail"]
    assert email.health(cfg, KEYS, NOW)["say"] == "Your morning email starts on the next weekday."
    send_brief(cfg, KEYS, FakeResend(Res(422, {"message": "bad from"})), NOW, sleep=lambda s: None)
    assert email.health(cfg, KEYS, NOW)["status"] == "warn"
    send_brief(cfg, KEYS, FakeResend(), NOW, force=True)
    assert email.health(cfg, KEYS, NOW)["status"] == "ok"
    assert email.health(cfg, KEYS, NOW + timedelta(days=5))["status"] == "warn"


@pytest.mark.parametrize(
    ("answers", "tries"),
    [
        ([Res(500, {"message": "down"}), Res(500, {"message": "down"})], 2),
        ([requests.ConnectionError("no route to me@example.org"), requests.ConnectionError("no route")], 2),
        ([Res(403, {"message": "You can only send testing emails to your own email address (owner@example.net)."})], 1),
    ],
)
def test_failures_retry_once_and_mask_addresses(cfg, monkeypatch, answers, tries):
    _feeds(monkeypatch)
    resend = FakeResend(*answers)
    waits = []
    state = send_brief(cfg, KEYS, resend, NOW, sleep=waits.append)
    assert state["status"] == "failed" and len(resend.sent) == tries
    assert waits == [email.RETRY_WAIT] * (tries - 1)
    assert "@example" not in state["error"]
    assert send_brief(cfg, KEYS, FakeResend(), NOW, sleep=waits.append)["status"] == "sent"


def test_retry_succeeds(cfg, monkeypatch):
    _feeds(monkeypatch)
    resend = FakeResend(Res(429, {"message": "slow"}), Res(200, {"id": "em_3"}))
    assert send_brief(cfg, KEYS, resend, NOW, sleep=lambda s: None)["id"] == "em_3"


def test_demo_sends_nothing(cfg, monkeypatch):
    import dataclasses

    _feeds(monkeypatch)
    resend = FakeResend()
    assert send_brief(dataclasses.replace(cfg, demo=True), KEYS, resend, NOW)["status"] == "demo"
    assert resend.sent == []


def test_routes(cfg, app_client, monkeypatch):
    _feeds(monkeypatch, REMINDERS, LAB)
    client = app_client(packages=["notify"])
    body = client.get("/api/notify/email").json()
    assert body == {
        "on": False,
        "key_set": False,
        "to_set": False,
        "schedule": email.SCHEDULE,
        "sender": email.SENDER,
        "last_tried": None,
        "last_status": None,
        "last_sent": None,
        "last_subject": None,
        "last_error": None,
    }
    _write(cfg.data_dir / "run" / "box" / "keys.json", {"present": [{"name": "RESEND_API_KEY", "file": "desk.env"}]})
    send_brief(cfg, KEYS, FakeResend(), NOW)
    body = client.get("/api/notify/email").json()
    assert not body["on"] and body["key_set"] and not body["to_set"]
    assert body["last_status"] == "sent" and body["last_subject"] == "Desk: 3 to do today"
    preview = client.get("/api/notify/email/preview").json()
    assert preview["subject"] == "Desk: 3 to do today" and preview["items"] == 4


def test_daily_brief_job_is_light_and_weekdays(cfg):
    from desk.scheduler import package_jobs

    job = next(j for j in package_jobs(["notify"]) if j.title == "Daily brief")
    assert job.timing == "50 6 * * 1-5" and not job.heavy
    assert job.command[-3:] == ["-m", "desk.notify", "email"]


def test_real_reminders_feed_loads(cfg):
    mail = compose(cfg, date(2026, 12, 17))
    assert mail["feeds"]["reminders"] is True and mail["feed_errors"] == []
    assert mail["subject"] == "Desk: nothing to do today"
