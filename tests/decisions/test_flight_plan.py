import json
import sqlite3
import sys
import types
from datetime import date, timedelta

import pytest

from desk.decisions import checkpoint_line, create_proposal, flight_card, next_steps, pass_on, reminders
from desk.decisions import steps as listing
from desk.decisions.flightplan import FlightPlanError, check, checkpoints, current, load, mark, save
from desk.decisions.given import current as step_states
from desk.decisions.given import load as load_steps
from desk.mirror.store import SCHEMA as MIRROR_SCHEMA

PLAN = {
    "plan": "Made-up flight plan",
    "written": "2026-11-09",
    "account": "Brokerage",
    "buckets": [{"key": "funds", "target": 70}],
    "checkpoints": [
        {"key": "trades", "date": "2026-11-12", "name": "Trades done", "pass": "XYZ at or under 10%", "source": "positions"},
        {"key": "card", "date": "2026-11-10", "name": "Card near $0", "pass": "Balance under $100", "source": "card balance"},
        {"key": "tax", "date": "2026-11-20", "name": "Tax result", "pass": "Realized about -$1,000", "source": "realized gains"},
        {"key": "income", "date": "2026-11-20", "name": "Income check", "pass": "A raise or an offer", "source": "him"},
        {"key": "birthday", "date": "every 07-12", "name": "Birthday check", "pass": "Balance against the line", "source": "balances"},
    ],
}
STEPS = {
    "plan": "Made-up steps",
    "written": "2026-11-09",
    "steps": [
        {"key": "sell", "text": "Sell 2 XYZ", "from": "2026-11-10", "to": "2026-11-12", "symbol": "XYZ"},
        {"key": "proceeds", "text": "The same day, buy ABC with the proceeds", "from": "2026-11-10", "to": "2026-11-12"},
        {"key": "card", "text": "Pay the card", "from": "2026-11-09"},
    ],
}


@pytest.fixture(autouse=True)
def quiet_lab(monkeypatch):
    monkeypatch.setattr(listing, "_library", lambda cfg, ids: {})


@pytest.fixture
def engine(monkeypatch):
    readings = {}
    calls = []

    def judge(cfg, checkpoint, today):
        calls.append((checkpoint["key"], checkpoint["date"], today.isoformat(), checkpoint.get("account")))
        return readings.get(checkpoint["key"])

    fake = types.ModuleType("desk.engine.flight")
    fake.judge = judge
    fake.scenario_line = lambda cfg, today: "Tracking the B line"
    monkeypatch.setitem(sys.modules, "desk.engine.flight", fake)
    return readings, calls


def states(cfg, now):
    return {i["key"]: (i["state"], i["judged_by"], i["value"]) for i in checkpoints(cfg, now=now)["items"]}


# ---- The plan file ----


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ([], "The flight plan must be one JSON object."),
        ({"written": "2026-11-09"}, 'The flight plan needs a "plan" name.'),
        ({"plan": "x", "written": "soon"}, '"written" must be a date like 2026-12-16.'),
        ({"plan": "x", "written": "2026-11-09", "checkpoints": {}}, '"checkpoints" must be a list.'),
        ({"plan": "x", "written": "2026-11-09", "checkpoints": [{"key": "a b", "date": "2026-11-09", "name": "n"}]}, "Checkpoint 1 key may hold"),
        ({"plan": "x", "written": "2026-11-09", "checkpoints": [{"key": "a", "date": "every 02-30", "name": "n"}]}, "Checkpoint 1 date is not a real day"),
        ({"plan": "x", "written": "2026-11-09", "checkpoints": [{"key": "a", "date": "2026-11-09"}]}, "Checkpoint 1 needs a name."),
        ({"plan": "x", "written": "2026-11-09", "checkpoints": [{"key": "a", "date": "2026-11-09", "name": "n", "judged_by": "them"}]}, "judged_by must be"),
    ],
)
def test_a_bad_flight_plan_is_refused_with_a_plain_reason(body, error):
    with pytest.raises(FlightPlanError, match=error):
        check(body)


def test_the_plan_is_kept_whole_with_its_versions(cfg, now, app_client):
    assert load(cfg) is None and current(cfg)["plan"] is None and flight_card(cfg, now=now) is None
    client = app_client(packages=["decisions"])
    first = client.put("/api/decisions/flight-plan", json=PLAN).json()
    assert first == {"version": 1, "name": "Made-up flight plan", "written": "2026-11-09", "unchanged": False, "checkpoints": 5}
    assert client.put("/api/decisions/flight-plan", json=PLAN).json()["unchanged"] is True
    assert save(cfg, PLAN | {"written": "2026-11-10"}, now=now)["version"] == 2
    assert load(cfg)["account"] == "Brokerage" and load(cfg)["buckets"] == [{"key": "funds", "target": 70}]
    got = client.get("/api/decisions/flight-plan").json()
    assert (got["version"], got["written"], [v["version"] for v in got["versions"]]) == (2, "2026-11-10", [2, 1])
    assert client.put("/api/decisions/flight-plan", content=b"{").json()["detail"] == "That is not JSON."
    assert client.put("/api/decisions/flight-plan", json={"plan": ""}).status_code == 400
    assert load(cfg)["written"] == "2026-11-10"


# ---- Checkpoints ----


def test_the_desk_judges_what_it_reads_and_he_marks_the_rest(cfg, now, engine, app_client):
    readings, calls = engine
    save(cfg, PLAN, now=now)
    readings["trades"] = {"value": "XYZ 12.1%", "passed": False, "as_of": "2026-11-09"}
    out = checkpoints(cfg, now=now)
    assert [i["key"] for i in out["items"]] == ["card", "trades", "tax", "income", "birthday-2027"]
    assert out["next"]["key"] == "card" and out["items"][4]["date"] == "2027-07-12"
    assert states(cfg, now) == {
        "card": ("ahead", "you", None),
        "trades": ("ahead", "desk", "XYZ 12.1%"),
        "tax": ("ahead", "desk", None),
        "income": ("ahead", "you", None),
        "birthday-2027": ("ahead", "you", None),
    }
    assert calls[0] == ("trades", "2026-11-12", "2026-11-09", None)
    later = now + timedelta(days=3)
    assert states(cfg, later)["trades"] == ("missed", "desk", "XYZ 12.1%")
    assert checkpoint_line(cfg, now=later) == "Checkpoint not met: Trades done. XYZ 12.1%."
    readings["trades"] = {"value": "XYZ 9.8%", "passed": True, "as_of": "2026-11-13"}
    assert states(cfg, later + timedelta(days=1))["trades"] == ("passed", "desk", "XYZ 9.8%")
    readings["trades"] = {"value": "XYZ 11%", "passed": False, "as_of": "2026-11-14"}
    assert states(cfg, later + timedelta(days=2))["trades"] == ("passed", "desk", "XYZ 9.8%")
    card = next(i for i in checkpoints(cfg, now=later)["items"] if i["key"] == "card")
    assert card["state"] == "due" and card["done"]["path"] == "/api/decisions/flight-plan/checkpoints/card/done"
    client = app_client(packages=["decisions"])
    said = client.post("/api/decisions/flight-plan/checkpoints/card/pass", json={"reason": "Paid half."}).json()
    assert said == {"key": "card", "state": "missed", "reason": "You marked it not met. Your reason: Paid half."}
    assert client.post("/api/decisions/flight-plan/checkpoints/card/done").json()["state"] == "passed"
    assert client.delete("/api/decisions/flight-plan/checkpoints/card").json() == {"key": "card", "cleared": True}
    assert client.delete("/api/decisions/flight-plan/checkpoints/card").status_code == 409
    assert client.post("/api/decisions/flight-plan/checkpoints/nothing/done").status_code == 404
    assert client.get("/api/decisions/flight-plan/checkpoints").json()["plan"] == "Made-up flight plan"


def test_his_mark_wins_over_the_desk(cfg, now, engine):
    readings, _ = engine
    save(cfg, PLAN, now=now)
    readings["tax"] = {"value": "-$900", "passed": False, "as_of": "2026-11-20"}
    mark(cfg, "tax", True, now=now)
    assert states(cfg, now + timedelta(days=12))["tax"] == ("passed", "you", None)


def test_a_reading_without_a_verdict_is_his_to_judge_on_the_date(cfg, now, engine):
    readings, _ = engine
    save(cfg, PLAN, now=now)
    readings["tax"] = {"value": "2026 realized -$180", "passed": None, "as_of": "2026-11-09"}
    before = next(i for i in checkpoints(cfg, now=now)["items"] if i["key"] == "tax")
    assert (before["state"], before["value"], before["done"]) == ("ahead", "2026 realized -$180", None)
    due = next(i for i in checkpoints(cfg, now=now + timedelta(days=11))["items"] if i["key"] == "tax")
    assert (due["state"], due["judged_by"], due["done"]["path"]) == ("due", "desk", "/api/decisions/flight-plan/checkpoints/tax/done")
    mark(cfg, "tax", True, now=now + timedelta(days=11))
    assert states(cfg, now + timedelta(days=11))["tax"] == ("passed", "you", None)


def test_a_filing_checkpoint_is_judged_by_the_desk_once_it_is_read(cfg, now, engine):
    readings, _ = engine
    plan = PLAN | {"checkpoints": [{"key": "q4", "date": "2026-11-12", "name": "XYZ Q4 revenue", "pass": "At least $60M", "source": "filing"}]}
    save(cfg, plan, now=now)
    readings["q4"] = {"value": "XYZ Q4 revenue not filed yet", "passed": None, "as_of": "2026-11-12"}
    item = checkpoints(cfg, now=now + timedelta(days=3))["items"][0]
    assert (item["state"], item["judged_by"], item["value"], bool(item["done"])) == ("due", "desk", "XYZ Q4 revenue not filed yet", True)
    readings["q4"] = {"value": "XYZ Q4 revenue $63.2M", "passed": True, "as_of": "2026-11-13"}
    assert states(cfg, now + timedelta(days=4))["q4"] == ("passed", "desk", "XYZ Q4 revenue $63.2M")


def test_without_the_engine_a_desk_checkpoint_waits_as_due(cfg, now, monkeypatch):
    monkeypatch.setitem(sys.modules, "desk.engine.flight", None)
    save(cfg, PLAN, now=now)
    assert states(cfg, now + timedelta(days=4))["trades"] == ("due", "desk", None)


# ---- Email line and Bridge card ----


def test_the_email_line_names_one_checkpoint_in_one_short_line(cfg, now, engine):
    readings, _ = engine
    save(cfg, PLAN, now=now)
    assert checkpoint_line(cfg, today=date(2026, 11, 9)) is None
    assert checkpoint_line(cfg, today=date(2026, 11, 10)) == "Checkpoint today: Card near $0. Pass when: Balance under $100."
    assert checkpoint_line(cfg, today=date(2026, 11, 11)) == "Checkpoint from Nov 10: Card near $0. Pass when: Balance under $100."
    mark(cfg, "card", True, now=now + timedelta(days=2))
    assert checkpoint_line(cfg, today=date(2026, 11, 11)) == "Checkpoint passed: Card near $0."
    assert checkpoint_line(cfg, today=date(2026, 11, 12)) == "Checkpoint today: Trades done. Pass when: XYZ at or under 10%."
    long = PLAN | {"checkpoints": [{"key": "k", "date": "2026-11-09", "name": "N" * 100, "pass": "P" * 100, "source": "him"}]}
    save(cfg, long, now=now)
    line = checkpoint_line(cfg, today=date(2026, 11, 9))
    assert len(line) == 160 and line.endswith("…")


def test_the_bridge_card_gives_the_next_action_and_checkpoint(cfg, now, engine):
    save(cfg, PLAN, now=now)
    load_steps(cfg, STEPS, now=now)
    card = flight_card(cfg, today=date(2026, 11, 9))
    assert card["plan"] == {"version": 1, "name": "Made-up flight plan", "written": "2026-11-09"}
    assert card["next_action"]["text"] == "Pay the card" and card["next_action"]["state"] == "now"
    assert card["next_checkpoint"] == {
        "key": "card",
        "name": "Card near $0",
        "date": "2026-11-10",
        "pass": "Balance under $100",
        "state": "ahead",
        "judged_by": "you",
        "value": None,
    }
    assert card["scenario"] == "Tracking the B line"


def test_a_buy_with_the_proceeds_stays_below_its_sale(cfg, now):
    load_steps(cfg, STEPS, now=now)
    out = reminders(cfg, today=date(2026, 11, 10))
    assert [r["text"] for r in out["items"]] == ["Pay the card", "Sell 2 XYZ", "The same day, buy ABC with the proceeds"]


# ---- Ticks from Escape Vektor ----


def ticks(cfg, value, at="2026-11-11T14:00:00Z"):
    conn = sqlite3.connect(cfg.mirror_db)
    conn.executescript(MIRROR_SCHEMA)
    body = json.dumps({"key": "flightMarks", "value": value})
    conn.execute("INSERT OR REPLACE INTO rows (tbl, id, json, at) VALUES ('prefs', 'enc', ?, ?)", (body, at))
    conn.commit()
    conn.close()


def test_a_tick_in_escape_vektor_counts_on_the_desk(cfg, now, engine):
    save(cfg, PLAN, now=now)
    load_steps(cfg, STEPS, now=now)
    ticks(cfg, {"card": True, "sell": {"state": "skipped", "at": "2026-11-11T15:00:00Z"}, "proceeds": False, "cp:card": "done", "cp:income": {"done": False}})
    out = reminders(cfg, today=date(2026, 11, 11))
    assert [r["text"] for r in out["items"]] == ["The same day, buy ABC with the proceeds"]
    seen = {s["key"]: (s["status"], s["status_reason"]) for s in step_states(cfg)["steps"]}
    assert seen == {"card": ("done", "Ticked in Escape Vektor."), "sell": ("passed", "Ticked in Escape Vektor."), "proceeds": ("open", None)}
    items = {i["key"]: i for i in checkpoints(cfg, now=now + timedelta(days=2))["items"]}
    assert (items["card"]["state"], items["card"]["judged_by"], items["card"]["reason"], items["card"]["undo"]) == (
        "passed",
        "you",
        "Ticked in Escape Vektor.",
        None,
    )
    assert items["income"]["state"] == "ahead"
    assert checkpoint_line(cfg, today=date(2026, 11, 11)) == "Checkpoint passed: Card near $0."
    mark(cfg, "card", False, "Not yet.", now=now + timedelta(days=3))
    assert states(cfg, now + timedelta(days=3))["card"] == ("missed", "you", None)
    ticks(cfg, {"cp:trades": "missed"}, at="2026-11-13T14:00:00Z")
    engine[0]["trades"] = {"value": "XYZ 9%", "passed": True, "as_of": "2026-11-13"}
    assert states(cfg, now + timedelta(days=4))["trades"] == ("missed", "you", None)
    assert [r["text"] for r in reminders(cfg, today=date(2026, 11, 11))["items"]][0] == "Pay the card"


# ---- His own step beside the plan ----


def test_the_nearest_deadline_comes_first_and_a_step_the_plan_covers_steps_aside(cfg, now, preflight, proposal):
    trim = create_proposal(cfg, proposal(kind="trim", symbol="XYZ", expires="2099-01-01"), "risk", "k1", now=now)
    pass_on(cfg, trim["id"], "I will sell enough to harvest tax losses after Nov 9", now=now)
    other = create_proposal(cfg, proposal(kind="trim", symbol="QQQ", expires="2099-01-01"), "risk", "k1", now=now)
    pass_on(cfg, other["id"], "I will trim this after Nov 9", now=now)
    load_steps(cfg, STEPS | {"steps": [*STEPS["steps"], {"key": "cancel", "text": "Cancel the transfer", "from": "2026-11-11", "to": "2026-11-12"}]}, now=now)
    mine = {r["symbol"]: r for r in next_steps(cfg, now=now)["items"] if r["source"] == "you"}
    sell = next(r for r in next_steps(cfg, now=now)["items"] if r["text"] == "Sell 2 XYZ")
    assert mine["XYZ"]["covered_by"] == {"id": sell["id"], "text": "Sell 2 XYZ", "date": "2026-11-10"}
    assert mine["XYZ"]["changes_if"] == "Covered by your plan's step on Nov 10. Yours to take off the list."
    assert mine["QQQ"]["covered_by"] is None
    out = reminders(cfg, today=date(2026, 11, 11))["items"]
    assert [(r["text"], r["due_to"]) for r in out] == [
        ("Pay the card", "2026-11-09"),
        ("Sell 2 XYZ", "2026-11-12"),
        ("The same day, buy ABC with the proceeds", "2026-11-12"),
        ("Cancel the transfer", "2026-11-12"),
        ("I will trim this after Nov 9", "2026-12-10"),
    ]
    assert flight_card(cfg, today=date(2026, 11, 11)) is None


# ---- The monthly card check ----

MONTHLY = {
    "key": "card-full",
    "name": "Card paid in full",
    "date": "every month",
    "from": "2026-11-30",
    "pass": "The last card statement is paid in full after the $500 transfer",
}
FLAG = PLAN | {"checkpoints": [*PLAN["checkpoints"], MONTHLY]}
LINE = "Checkpoint today: Card paid in full. Pass when: The last card statement is paid in full after the $500 transfer."


def bank(cfg, versions):
    conn = sqlite3.connect(cfg.mirror_db)
    conn.executescript(MIRROR_SCHEMA)
    for n, (value, at) in enumerate(versions):
        body = json.dumps({"key": "bank", "value": value})
        conn.execute("INSERT INTO row_history (tbl, id, json, at, pulled_at, op) VALUES ('prefs', 'bank', ?, ?, ?, 'upsert')", (body, at, at))
        if n == len(versions) - 1:
            conn.execute("INSERT OR REPLACE INTO rows (tbl, id, json, at) VALUES ('prefs', 'bank', ?, ?)", (body, at))
    conn.commit()
    conn.close()


def card(debt, balance=-900.0, on="2026-11-20", others=(), mapping=None):
    visa = {"id": "V", "name": "Sample Visa", "balance": balance, "balanceDate": on, "debt": {"kind": "card"} | debt}
    return {"accounts": [visa, *others], "mapping": mapping or {}}


STATEMENT = {"statementDate": "2026-10-29", "statementBalance": 800, "dueDate": "2026-11-25"}


def test_an_every_month_checkpoint_comes_once_a_month_from_its_start(cfg, now):
    with pytest.raises(FlightPlanError, match='Checkpoint 1 "from" must be a date'):
        check({"plan": "x", "written": "2026-11-09", "checkpoints": [MONTHLY | {"from": None}]})
    save(cfg, FLAG, now=now)
    keys = [(i["key"], i["date"]) for i in checkpoints(cfg, now=now)["items"] if i["key"].startswith("card-full")]
    assert keys == [("card-full-2026-11", "2026-11-30"), ("card-full-2026-12", "2026-12-31")]
    later = [i["key"] for i in checkpoints(cfg, now=now + timedelta(days=90))["items"] if i["key"].startswith("card-full")]
    assert later == ["card-full-2026-11", "card-full-2026-12", "card-full-2027-01", "card-full-2027-02", "card-full-2027-03"]
    save(cfg, FLAG | {"checkpoints": [MONTHLY | {"from": "2027-03-31"}]}, now=now)
    assert [i["key"] for i in checkpoints(cfg, now=now)["items"]] == ["card-full-2027-03"]


def test_without_a_card_reading_the_check_is_his_to_mark(cfg, now, engine):
    save(cfg, FLAG, now=now)
    load_steps(cfg, STEPS, now=now)
    before = [r["text"] for r in reminders(cfg, today=date(2026, 11, 30))["items"]]
    items = {i["key"]: i for i in checkpoints(cfg, now=now)["items"]}
    assert (items["card-full-2026-11"]["state"], items["card-full-2026-11"]["judged_by"], items["card-full-2026-11"]["done"]) == ("ahead", "desk", None)
    month_end = now + timedelta(days=21)
    item = next(i for i in checkpoints(cfg, now=month_end)["items"] if i["key"] == "card-full-2026-11")
    assert item["state"] == "due" and item["done"]["path"].endswith("/card-full-2026-11/done")
    assert checkpoint_line(cfg, today=date(2026, 11, 30)) == LINE
    mark(cfg, "card-full-2026-11", True, now=month_end)
    assert states(cfg, month_end)["card-full-2026-11"] == ("passed", "you", None)
    assert [r["text"] for r in reminders(cfg, today=date(2026, 11, 30))["items"]] == before
    ticks(cfg, {"cp:card-full-2026-12": {"state": "missed", "at": "2027-01-02T14:00:00Z"}})
    assert states(cfg, now + timedelta(days=54))["card-full-2026-12"] == ("missed", "you", None)


def test_the_desk_judges_the_card_from_its_statement(cfg, now, engine):
    save(cfg, FLAG, now=now)
    bank(cfg, [(card(STATEMENT | {"lastPaid": 300, "lastPaidOn": "2026-11-10"}), "2026-11-10T13:00:00Z")])
    assert states(cfg, now + timedelta(days=6))["card-full-2026-11"] == ("ahead", "desk", "Paid $300 of $800 so far")
    assert states(cfg, now + timedelta(days=21))["card-full-2026-11"] == ("due", "desk", "Paid $300 of $800 so far")
    bank(cfg, [(card(STATEMENT | {"lastPaid": 500, "lastPaidOn": "2026-11-20"}), "2026-11-20T13:00:00Z")])
    assert states(cfg, now + timedelta(days=21))["card-full-2026-11"] == ("passed", "desk", "Paid in full")
    assert states(cfg, now + timedelta(days=21))["card-full-2026-12"] == ("ahead", "desk", None)
    assert not [k for k, *_ in engine[1] if k.startswith("card-full")]


def test_a_card_at_zero_passes_and_past_due_does_not(cfg, now, engine):
    save(cfg, FLAG, now=now)
    other = {"id": "W", "name": "Old card", "balance": -50, "debt": {"kind": "card", "statementBalance": 50, "dueDate": "2026-11-20", "overdue": True}}
    bank(cfg, [(card(STATEMENT, balance=0, on="2026-11-21", others=[other], mapping={"W": "ignore"}), "2026-11-21T13:00:00Z")])
    assert states(cfg, now + timedelta(days=21))["card-full-2026-11"] == ("passed", "desk", "Paid in full")
    bank(cfg, [(card(STATEMENT | {"dueDate": "2026-12-25", "overdue": True}), "2026-12-27T13:00:00Z")])
    assert states(cfg, now + timedelta(days=52))["card-full-2026-12"] == ("missed", "desk", "A card shows past due")
    assert checkpoint_line(cfg, today=date(2026, 12, 31)) == "Checkpoint not met: Card paid in full. A card shows past due."


def test_a_checkpoint_the_engine_can_answer_is_judged_by_the_desk(cfg, now, engine):
    readings, calls = engine
    deposits = {"key": "auto", "date": "2026-11-27", "name": "Monthly deposits", "source": "bank activity", "expect": {"deposit_usd_per_month": 500}}
    review = {"key": "review", "date": "2026-12-01", "name": "Review", "source": "balances", "expect": {"total_usd_flat_market": 9000}}
    save(cfg, PLAN | {"checkpoints": [deposits, review, {"key": "other", "date": "2026-12-01", "name": "Other", "source": "balances"}]}, now=now)
    readings["auto"] = {"value": "Nov deposits $500 of $500", "passed": True, "as_of": "2026-12-04"}
    assert states(cfg, now) == {"auto": ("ahead", "desk", "Nov deposits $500 of $500"), "review": ("ahead", "desk", None), "other": ("ahead", "you", None)}
    assert states(cfg, now + timedelta(days=25))["auto"] == ("passed", "desk", "Nov deposits $500 of $500")
    assert {k for k, *_ in calls} == {"auto", "review"}


def test_a_desk_miss_goes_back_to_due_when_the_newest_reading_cannot_judge(cfg, now, engine):
    readings, _ = engine
    save(cfg, PLAN, now=now)
    readings["trades"] = {"value": "XYZ 12.1%", "passed": False}
    later = now + timedelta(days=3)
    assert states(cfg, later)["trades"] == ("missed", "desk", "XYZ 12.1%")
    readings["trades"] = {"value": "Waiting for broker data after Nov 10", "passed": None}
    item = next(i for i in checkpoints(cfg, now=later)["items"] if i["key"] == "trades")
    assert (item["state"], item["judged_by"], item["value"], item["judged_at"]) == ("due", "desk", "Waiting for broker data after Nov 10", None)
    assert item["done"] is not None
    readings["trades"] = {"value": "XYZ 9%", "passed": True}
    assert states(cfg, later)["trades"] == ("passed", "desk", "XYZ 9%")


def test_his_miss_and_a_tick_stay_when_the_reading_cannot_judge(cfg, now, engine):
    readings, _ = engine
    save(cfg, PLAN, now=now)
    later = now + timedelta(days=3)
    mark(cfg, "trades", False, "Not done.", now=later)
    readings["trades"] = {"value": "Waiting", "passed": None}
    assert states(cfg, later)["trades"] == ("missed", "you", None)
    readings["tax"] = {"value": "Waiting", "passed": None}
    ticks(cfg, {"cp:tax": "missed"}, at="2026-11-21T14:00:00Z")
    assert states(cfg, now + timedelta(days=12))["tax"][:2] == ("missed", "you")


def test_a_card_once_past_due_stays_not_met_after_a_part_payment(cfg, now, engine):
    save(cfg, FLAG, now=now)
    bank(cfg, [(card(STATEMENT | {"overdue": True}), "2026-11-26T13:00:00Z")])
    assert states(cfg, now + timedelta(days=21))["card-full-2026-11"] == ("missed", "desk", "A card shows past due")
    bank(cfg, [(card(STATEMENT | {"overdue": False, "lastPaid": 300, "lastPaidOn": "2026-11-20"}), "2026-11-28T13:00:00Z")])
    assert states(cfg, now + timedelta(days=21))["card-full-2026-11"] == ("missed", "desk", "A card shows past due")
