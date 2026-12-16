from datetime import date, datetime, timedelta

import pytest

from desk.decisions import approve, create_proposal, get, next_steps, pass_on, reminders
from desk.decisions import steps as listing
from desk.decisions.__main__ import night
from desk.decisions.given import PlanFileError, current, load, mark_done, read_file
from desk.decisions.plans import open_steps, save_plan
from desk.decisions.said import loose, read_date
from desk.decisions.store import session

PROFILE = """
deposits:
  - id: payday
    account: brokerage
    cadence: biweekly
    anchor: "2026-11-06"
    amount_usd: 500
rules:
  - id: no-margin-buys
    kind: no_margin_buys
  - id: drift-max
    kind: drift_max_pts
    params: {pts: 5}
"""
PLAN = {
    "role": "conviction",
    "thesis": "Made-up thesis for a test. A second sentence.",
    "steps": [
        {"id": "harvest", "kind": "harvest", "due": "2026-12-07", "until": "2026-12-15", "shares": 40, "lots": "highest_cost", "account": "Brokerage"},
        {"id": "repay", "kind": "repay", "due": "2026-11-18"},
        {"id": "add", "kind": "add", "when": "On a pullback below 20", "text": "Add on a pullback"},
        {"id": "far", "kind": "review", "due": "2027-06-01"},
    ],
}
HSA = """  - id: health
    account: hsa
    cadence: biweekly
    anchor: "2026-10-29"
    amount_usd: 150
"""
ROW = {"status": "tested", "outdated": False, "tested_at": "2026-11-08T05:00:00+00:00"}
LIBRARY = {
    "lib-margin-paydown": ROW
    | {"title": "Pay the margin debit first", "verdict": "within_noise", "line": "Helped: ahead in 86% of 120 start months.", "backs": "yes"},
    "lib-harvest": ROW | {"title": "Tax-loss harvesting", "verdict": "held_up", "line": "Helped: ahead in 70% of 120 start months.", "backs": "yes"},
    "lib-deposit-steering": ROW
    | {"title": "Steer deposits to what is behind", "verdict": "within_noise", "line": "No clear edge: behind in 94%.", "backs": "no"},
    "lib-margin-dip": ROW
    | {"title": "Borrow on margin to buy a dip", "verdict": "fell_short", "line": "Hurt: behind in 80% of 120 start months.", "backs": "no"},
}


@pytest.fixture
def lab(monkeypatch):
    rows = dict(LIBRARY)
    monkeypatch.setattr(listing, "_library", lambda cfg, ids: {k: v for k, v in rows.items() if k in ids})
    return rows


@pytest.fixture
def home(cfg, lab):
    (cfg.data_dir / "desk.yaml").write_text(PROFILE)
    return cfg


def debit(conn, day, value):
    conn.execute(
        "INSERT OR REPLACE INTO metric_values (metric_id, scope, scope_id, window, as_of, value, unit, n_obs, quality, engine_version) "
        "VALUES ('margin.debit', 'portfolio', 'all', 'now', ?, ?, 'usd', 1, 'ok', '1')",
        (day, value),
    )
    conn.commit()


def test_one_ordered_list_from_the_plan_the_deposits_and_the_rules(home, now):
    save_plan(home, "ABCD", PLAN, approve=True, now=now)
    out = next_steps(home, now=now)
    assert (out["as_of"], out["days"], out["count"]) == ("2026-11-09", 90, 2)
    assert [(r["id"], r["date"], r["until"]) for r in out["items"]] == [
        ("deposit:payday:2026-11-20", "2026-11-20", None),
        ("plan:ABCD:harvest", "2026-12-07", "2026-12-15"),
    ]
    pay, sale = out["items"]
    assert pay["text"] == "Deposit of $500 lands and pays the margin debit" and pay["source"] == "deposit" and pay["completes"] == "desk"
    assert pay["why"] == "The debit costs about 12% a year, more than a deposit usually earns on the same money."
    assert pay["basis"] == "Your ABCD plan, version 1, approved Nov 9." and pay["ref"]["step_id"] == "repay" and pay["ref"]["deposit_id"] == "payday"
    assert pay["changes_if"].startswith("Retires by itself once the margin debit reads zero.")
    assert pay["backed"] == "yes" and pay["evidence"] == [
        {
            "row": "lib-margin-paydown",
            "title": "Pay the margin debit first",
            "sentence": "Helped: ahead in 86% of 120 start months.",
            "verdict": "within_noise",
            "tested_at": "2026-11-08T05:00:00+00:00",
            "stance": "for",
            "reading": "yes",
            "words": "The lab's test backs this.",
        }
    ]
    assert sale["text"] == "Sell 40 ABCD to harvest the loss" and sale["detail"] == "From Brokerage. Lots: Specific Shares, highest-cost lots."
    assert (sale["symbol"], sale["status"], sale["completes"], sale["backed"]) == ("ABCD", "upcoming", "broker", "yes")
    assert sale["changes_if"] == "No longer worth doing if ABCD is back above your cost."
    standing = {r["id"]: r for r in out["standing"]}
    assert list(standing) == ["nobuy:ABCD", "rule:no-margin-buys", "plan:ABCD:add"]
    assert standing["nobuy:ABCD"]["text"] == "No ABCD buys in any account until 31 days after the sale"
    rule = standing["rule:no-margin-buys"]
    assert rule["text"] == "No new buys on margin" and rule["evidence"][0]["stance"] == "against" and rule["backed"] == "yes"
    assert standing["plan:ABCD:add"]["when"] == "On a pullback below 20" and standing["plan:ABCD:add"]["why"] == "Made-up thesis for a test."
    assert all(r["date"] is None and r["status"] in (None, "waiting") for r in out["standing"])
    assert set(out["readings"]) == {"yes", "no_edge", "no", "untested"}


def test_a_route_the_lab_does_not_back_says_so_and_an_agreed_note_claims_the_deposit(home, preflight, now, desk_db, proposal):
    route = create_proposal(
        home, proposal(kind="deposit_route", funding="deposit", title="Route $500 to WXYZ", expires="2099-01-01"), "plan_keeper", "r1", now=now
    )
    first = next_steps(home, now=now)["items"]
    assert [r["id"] for r in first] == ["deposit:payday:2026-11-20"]
    assert first[0]["text"] == "Deposit of $500 lands. The Plan keeper's route for it is waiting in your queue: Route $500 to WXYZ"
    assert (first[0]["backed"], first[0]["completes"], first[0]["ref"]["decision_id"]) == ("no", "you", route["id"])
    assert first[0]["evidence"][0]["words"] == "The lab's test does not back this."
    approve(home, route["id"], now=now)
    after = next_steps(home, now=now)["items"][0]
    assert after["text"] == "Deposit of $500 lands: Route $500 to WXYZ" and after["basis"] == "You approved this route on Nov 9."
    note = create_proposal(
        home,
        proposal(kind="hold_off", symbol=None, subject="margin", title="Margin loan: let deposits pay it off first", invalidation="The debit is paid off."),
        "plan_keeper",
        "r1",
        now=now,
    )
    approve(home, note["id"], now=now)
    out = next_steps(home, now=now)
    assert out["items"][0]["text"] == "Deposit of $500 lands and goes to the margin debit first"
    assert out["items"][0]["basis"] == "You agreed to this Plan keeper note on Nov 9." and out["items"][0]["backed"] == "yes"
    agreed = out["standing"][0]
    assert (agreed["id"], agreed["source"], agreed["text"]) == (f"agreed:{note['id']}", "agreed", "Margin loan: let deposits pay it off first")
    assert agreed["changes_if"] == "The debit is paid off." and agreed["until"] is None and agreed["backed"] == "yes"
    debit(desk_db, "2026-11-10", 0.0)
    later = next_steps(home, now=now + timedelta(days=2))
    assert later["items"][0]["text"] == "Deposit of $500 lands: Route $500 to WXYZ"
    assert [r["id"] for r in later["standing"]] == ["rule:no-margin-buys"]
    assert next_steps(home, now=now + timedelta(days=40))["standing"][0]["id"] == "rule:no-margin-buys"


def owes(conn, day, account):
    conn.execute(
        "INSERT OR REPLACE INTO metric_values (metric_id, scope, scope_id, window, as_of, value, unit, n_obs, quality, engine_version) "
        "VALUES ('margin.call_drop', 'account', ?, 'now', ?, 40, 'pct', 1, 'modelled', '1')",
        (account, day),
    )
    conn.commit()


def margin_note(cfg, proposal, now):
    note = create_proposal(
        cfg,
        proposal(kind="hold_off", symbol=None, subject="margin", title="Margin loan: let deposits pay it off first", invalidation="The debit is paid off."),
        "plan_keeper",
        "r1",
        now=now,
    )
    approve(cfg, note["id"], now=now)
    return note


@pytest.mark.parametrize("known", [True, False])
def test_only_a_deposit_into_the_account_that_owes_goes_to_the_margin_debit(home, preflight, now, desk_db, proposal, known):
    (home.data_dir / "desk.yaml").write_text(PROFILE.replace("rules:", HSA + "rules:"))
    if known:
        debit(desk_db, "2026-11-09", 900.0)
        owes(desk_db, "2026-11-09", "Brokerage")
    margin_note(home, proposal, now)
    out = next_steps(home, now=now)["items"]
    assert [(r["id"], r["text"], r["detail"]) for r in out] == [
        ("deposit:health:2026-11-12", "Deposit of $150 lands. Nothing is planned for it yet", "Into hsa."),
        ("deposit:payday:2026-11-20", "Deposit of $500 lands and goes to the margin debit first", "Into brokerage."),
    ]
    assert (out[0]["evidence"], out[0]["backed"], out[0]["completes"]) == ([], None, "desk")
    assert "decision_id" not in out[0]["ref"] and out[1]["backed"] == "yes"


def test_a_plan_repay_and_a_route_each_go_to_the_deposit_they_fit(home, preflight, now, desk_db, proposal):
    (home.data_dir / "desk.yaml").write_text(PROFILE.replace("rules:", HSA + "rules:"))
    debit(desk_db, "2026-11-09", 900.0)
    owes(desk_db, "2026-11-09", "Brokerage")
    save_plan(home, "ABCD", PLAN, approve=True, now=now)
    route = create_proposal(
        home,
        proposal(kind="deposit_route", funding="deposit", title="Route $150 to WXYZ", account="HSA", expires="2099-01-01"),
        "plan_keeper",
        "r1",
        now=now,
    )
    out = next_steps(home, now=now)["items"]
    assert [(r["id"], r["text"]) for r in out[:2]] == [
        ("deposit:health:2026-11-12", "Deposit of $150 lands. The Plan keeper's route for it is waiting in your queue: Route $150 to WXYZ"),
        ("deposit:payday:2026-11-20", "Deposit of $500 lands and pays the margin debit"),
    ]
    assert out[0]["ref"]["decision_id"] == route["id"] and out[1]["ref"]["step_id"] == "repay"


def test_a_schedule_name_the_broker_does_not_use_still_reaches_the_debit(home, preflight, now, desk_db, proposal):
    debit(desk_db, "2026-11-09", 900.0)
    owes(desk_db, "2026-11-09", "Individual 1")
    margin_note(home, proposal, now)
    assert next_steps(home, now=now)["items"][0]["text"] == "Deposit of $500 lands and goes to the margin debit first"
    assert listing._can_owe({"account": "Health 2", "mode": listing.AUTO}, {"Individual 1"}, False) is False
    assert [listing._can_owe({"account": a, "mode": "set"}, set(), False) for a in ("Health Savings Account", "Roth IRA", "Individual", None)] == [
        False,
        False,
        True,
        True,
    ]
    assert listing._can_owe({"account": "Individual 1", "mode": listing.AUTO}, {"Individual 1"}, False) is True


def test_a_deposit_with_nothing_planned_shows_once_and_a_late_one_never(home, now):
    out = next_steps(home, now=now)
    assert [(r["id"], r["text"], r["basis"]) for r in out["items"]] == [
        ("deposit:payday:2026-11-20", "Deposit of $500 lands. Nothing is planned for it yet", "From your deposit schedule.")
    ]
    assert out["items"][0]["evidence"] == [] and out["items"][0]["backed"] is None
    assert next_steps(home, days=5, now=now)["items"] == []


@pytest.mark.parametrize(
    ("row", "backs"),
    [
        ({"verdict": "within_noise", "rule": {"share_better": 0.86, "share_worse": 0.1}}, "yes"),
        ({"verdict": "within_noise", "rule": {"share_better": 0.04, "share_worse": 0.94}}, "no"),
        ({"verdict": "within_noise", "rule": {"share_better": 0.4, "share_worse": 0.4}}, "no_edge"),
        ({"verdict": "held_up", "rule": None}, "yes"),
        ({"verdict": "fell_short", "rule": None}, "no"),
        ({"verdict": "inconclusive", "rule": None}, None),
        ({"verdict": "held_up", "rule": None, "outdated": True}, None),
        ({"verdict": None, "status": "waiting"}, None),
    ],
)
def test_which_results_count_as_backing(row, backs):
    assert listing._backs({"status": "tested", "outdated": False} | row) == backs


def test_a_missing_row_reads_untested_and_the_route_answers(home, lab, now, app_client):
    lab.clear()
    save_plan(home, "ABCD", PLAN, approve=True, now=now)
    body = app_client(packages=["decisions"]).get("/api/decisions/next-steps?days=366").json()
    assert set(body) == {"as_of", "days", "count", "items", "standing", "readings"} and body["days"] == 366
    cited = [r for r in body["items"] + body["standing"] if r["evidence"]]
    assert cited and all(r["backed"] == "untested" and r["evidence"][0]["words"] == "The lab has not judged this yet." for r in cited)
    assert set(body["items"][0]) == {
        "id",
        "symbol",
        "date",
        "until",
        "text",
        "detail",
        "why",
        "basis",
        "changes_if",
        "source",
        "ref",
        "status",
        "completes",
        "when",
        "evidence",
        "backed",
        "read",
        "undo",
        "done",
        "pass",
        "covered_by",
    }


# ---- His own words ----

SAID = "I will sell enough to harvest tax losses after Dec 6"


@pytest.mark.parametrize(
    ("text", "found"),
    [
        (SAID, ("2026-12-07", None, "after Dec 6")),
        ("Paying margin off on Nov 18", ("2026-11-18", None, "Nov 18")),
        ("Will do it by December 15th.", ("2026-11-12", "2026-12-15", "by December 15th")),
        ("before 12/31", ("2026-11-12", "2026-12-30", "before 12/31")),
        ("Revisit in January", ("2027-01-01", "2027-01-31", "in January")),
        ("Jan 15 is better", ("2027-01-15", None, "Jan 15")),
        ("after the 6th of December", ("2026-12-07", None, "after the 6th of December")),
        ("on 2026-12-01", ("2026-12-01", None, "2026-12-01")),
        ("next week", ("2026-11-16", "2026-11-20", "next week")),
        ("tomorrow morning", ("2026-11-13", None, "tomorrow")),
        ("in 2 weeks", ("2026-11-26", None, "in 2 weeks")),
        ("by year end", ("2026-11-12", "2026-12-31", "by year end")),
        ("Sell 1/2 now and the rest later", None),
        ("Already sold some on Nov 3", None),
        ("sell 10 may be later", None),
        ("Too expensive", None),
        ("", None),
    ],
)
def test_reading_a_date_from_his_words(text, found):
    read = read_date(text, date(2026, 11, 12))
    assert (read and (read["date"], read["until"], read["phrase"])) == found


def test_a_pass_reason_with_a_date_becomes_a_step_without_a_second_tap(home, preflight, now, proposal, monkeypatch, app_client):
    trim = create_proposal(home, proposal(kind="trim", title="Trim ABCD", shares=10, amount_usd=None, expires="2099-01-01"), "risk", "k1", now=now)
    passed = pass_on(home, trim["id"], SAID + ".", now=now)
    step = passed["step"]
    assert (step["source"], step["symbol"], step["text"], step["date"], step["until"]) == ("you", "ABCD", SAID + ".", "2026-12-07", "2026-12-31")
    assert step["read"] == {"date": "2026-12-07", "until": "2026-12-31", "phrase": "after Dec 6"}
    assert step["basis"] == "Your words on Nov 9, when you passed on “Trim ABCD”." and step["completes"] == "broker" and step["backed"] == "yes"
    assert step["changes_if"].startswith("Completes itself when the broker shows the sale, and leaves the list after Dec 31 if there is none.")
    assert step["undo"] == {"method": "DELETE", "path": f"/api/decisions/next-steps/{step['ref']['step_id']}"}
    assert [r["id"] for r in next_steps(home, now=now)["items"]] == ["deposit:payday:2026-11-20", step["id"]]
    seen = [s for s in open_steps(home, days=60, now=now) if s["symbol"] == "ABCD"]
    assert [(s["kind"], s["status"], s["due"], s["by"]) for s in seen] == [("harvest", "upcoming", "2026-12-07", "you")]
    assert seen[0]["line"] == f"ABCD: {SAID}. Window 2026-12-07 to 2026-12-31 (upcoming)."
    again = create_proposal(home, proposal(kind="trim", title="Trim ABCD again", shares=10, amount_usd=None, expires="2099-01-01"), "risk", "k2", now=now)
    monkeypatch.setattr("desk.decisions.records._now", lambda _=None: now)
    night(home)
    assert get(home, again["id"])["status_reason"] == "Your plan already times this sale for Dec 7 to 31."
    client = app_client(packages=["decisions"])
    assert client.delete(step["undo"]["path"]).json() == {"removed": step["ref"]["step_id"]}
    assert client.delete(step["undo"]["path"]).status_code == 409 and client.delete("/api/decisions/next-steps/nope").status_code == 404
    assert [e["event"] for e in get(home, trim["id"])["events"]][-3:] == ["passed", "step_added", "step_removed"]
    assert [r["id"] for r in next_steps(home, now=now)["items"]] == ["deposit:payday:2026-11-20"]


def test_older_passes_are_read_once_and_only_intent_without_a_date_stands(home, preflight, now, proposal):
    made = {}
    reasons = {"dated": SAID, "wait": "I'll wait for earnings first", "no": "Too expensive", "old": "Selling on Dec 1"}
    for i, (key, reason) in enumerate(reasons.items()):
        at = now - timedelta(days=90 if key == "old" else 3)
        d = create_proposal(home, proposal(kind="trim", symbol=f"AAA{i}", shares=5, amount_usd=None, expires="2099-01-01"), "risk", f"k{i}", now=at)
        made[key] = pass_on(home, d["id"], reason, now=at)
    with session(home) as conn:
        conn.execute("DELETE FROM loose_steps")
        conn.commit()
    out = next_steps(home, now=now)
    mine = {r["ref"]["decision_id"]: r for r in out["items"] + out["standing"] if r["source"] == "you"}
    assert set(mine) == {made["dated"]["id"], made["wait"]["id"]}
    assert mine[made["dated"]["id"]]["basis"].startswith("Your words on Nov 6") and mine[made["dated"]["id"]]["date"] == "2026-12-07"
    wait = mine[made["wait"]["id"]]
    assert (wait["date"], wait["read"], wait["text"], wait["changes_if"]) == (None, None, "I'll wait for earnings first", "Yours to take off the list.")
    assert wait in out["standing"]
    with session(home) as conn:
        counts = [tuple(r) for r in conn.execute("SELECT status, COUNT(*) FROM loose_steps GROUP BY status ORDER BY status")]
        assert counts == [("open", 1), ("skipped", 1), ("standing", 1)]
        conn.execute("UPDATE loose_steps SET status='removed' WHERE status='open'")
        conn.commit()
    assert [r["source"] for r in next_steps(home, now=now)["items"]] == ["deposit"]


def test_his_step_completes_from_the_fill_retires_after_its_window_and_hides_behind_a_plan(home, preflight, now, proposal, mirror):
    ids = {}
    for sym in ("ABCD", "WXYZ", "EFGH"):
        d = create_proposal(home, proposal(kind="trim", symbol=sym, shares=10, amount_usd=None, expires="2099-01-01"), "risk", f"k-{sym}", now=now)
        ids[sym] = pass_on(home, d["id"], SAID, now=now)["id"]
    save_plan(home, "EFGH", {"role": "core", "thesis": "Made-up.", "steps": [{"id": "trim", "kind": "trim", "due": "2026-12-10"}]}, approve=True, now=now)
    listed = [r["id"] for r in next_steps(home, now=now)["items"] if r["symbol"]]
    assert [i.split(":")[0] for i in listed] == ["you", "you", "plan"] and "plan:EFGH:trim" in listed
    assert [s["id"] for s in open_steps(home, days=60, now=now) if s["symbol"] == "EFGH"] == ["trim"]
    mirror("s1", date="2026-12-09", accountKey="individual-1", kind="sell", symbol="ABCD", quantity=-40, amount=800)
    later = datetime(2027, 1, 2, 15, 0, tzinfo=now.tzinfo)
    assert [r["symbol"] for r in next_steps(home, now=later)["items"] if r["source"] == "you"] == []
    done, gone = get(home, ids["ABCD"])["events"][-1], get(home, ids["WXYZ"])["events"][-1]
    assert (done["event"], done["reason"]) == ("step_done", "Sold 40 ABCD by Dec 9.")
    assert (gone["event"], gone["reason"]) == ("step_retired", "Its window ended on Dec 31 with no sale.")


# ---- His plan file and reminders ----

FILE = {
    "plan": "Next six paychecks",
    "written": "2026-11-09",
    "steps": [
        {
            "key": "card",
            "text": "Move $1,000 from the brokerage to the bank for the card.",
            "from": "2026-11-09",
            "to": "2026-11-12",
            "why": "Made-up why. A second sentence.",
        },
        {"key": "rebalance", "text": "Rebalance before year end", "from": "2026-12-01", "to": "2026-12-31"},
        {"text": "Review the plan", "from": "2026-11-13", "symbol": "abcd"},
        {"key": "far", "text": "Far away", "from": "2027-05-01"},
    ],
}


def ids(out):
    return [r["id"] for r in out["items"]]


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ({}, 'The file needs a "steps" list.'),
        ({"steps": []}, "A plan holds 1 to 60 steps."),
        ({"steps": [{"from": "2026-11-09"}]}, "Step 1 text is missing."),
        ({"steps": [{"text": "x", "from": "Nov 9"}]}, "Step 1 from must be a date like 2026-12-16."),
        ({"steps": [{"text": "x", "from": "2026-11-09", "to": "2026-11-01"}]}, "Step 1 ends before it starts."),
        ({"steps": [{"text": "x", "from": "2026-11-09", "key": "a b"}]}, "Step 1 key may hold letters, numbers, - and _ only."),
        (
            {"steps": [{"text": "x", "from": "2026-11-09", "key": "a"}, {"text": "y", "from": "2026-11-09", "key": "a"}]},
            "Step 2 repeats a key already used in this file.",
        ),
        ({"steps": [{"text": "x", "from": "2026-11-09", "symbol": "not a ticker"}]}, "Step 1 symbol is not a ticker."),
    ],
)
def test_a_bad_file_is_refused_with_a_plain_reason(body, error):
    with pytest.raises(PlanFileError, match=error.replace("(", r"\(").replace(")", r"\)")):
        read_file(body, "2026-11-09")


def test_the_plan_lands_on_the_list_and_a_revision_replaces_it(home, now, app_client):
    out = load(home, FILE, now=now)
    assert (out["plan"], out["written"], out["added"], out["replaced"]) == ("Next six paychecks", "2026-11-09", 4, 0)
    listed = next_steps(home, now=now)
    mine = [r for r in listed["items"] if r["id"].startswith("given:")]
    assert [(r["text"], r["date"], r["until"], r["status"]) for r in mine] == [
        ("Move $1,000 from the brokerage to the bank for the card", "2026-11-09", "2026-11-12", "open"),
        ("Review the plan", "2026-11-13", None, "upcoming"),
        ("Rebalance before year end", "2026-12-01", "2026-12-31", "upcoming"),
    ]
    card = mine[0]
    assert (card["source"], card["completes"], card["why"]) == ("agreed", "you", "Made-up why.")
    assert card["basis"] == "Your plan of Nov 9: Next six paychecks."
    sid = card["ref"]["step_id"]
    assert card["done"] == {"method": "POST", "path": f"/api/decisions/next-steps/{sid}/done"}
    assert card["undo"] == {"method": "DELETE", "path": f"/api/decisions/next-steps/{sid}"}
    assert mine[1]["symbol"] == "ABCD"
    client = app_client(packages=["decisions"])
    assert client.post(f"/api/decisions/next-steps/{sid}/done").json() == {"done": sid, "status_reason": "You marked it done."}
    assert client.post(f"/api/decisions/next-steps/{sid}/done").status_code == 409
    revised = FILE | {"written": "2026-11-10", "steps": [FILE["steps"][0], {"key": "rebalance", "text": "Rebalance in December", "from": "2026-12-02"}]}
    put = client.put("/api/decisions/next-steps/plan", json=revised)
    assert put.status_code == 200 and (put.json()["kept"], put.json()["updated"], put.json()["replaced"]) == (1, 1, 2)
    after = [r for r in next_steps(home, now=now)["items"] if r["id"].startswith("given:")]
    assert [(r["text"], r["date"]) for r in after] == [("Rebalance in December", "2026-12-02")]
    got = client.get("/api/decisions/next-steps/plan").json()
    assert (got["plan"], got["written"]) == ("Next six paychecks", "2026-11-10")
    assert [(s["key"], s["status"]) for s in got["steps"]] == [("card", "done"), ("rebalance", "open")]
    assert client.put("/api/decisions/next-steps/plan", content=b"not json").status_code == 400
    assert client.put("/api/decisions/next-steps/plan", json={"steps": []}).json()["detail"] == "A plan holds 1 to 60 steps."


def test_pass_takes_a_step_off_with_his_reason_and_the_old_button_still_works(home, now, app_client):
    load(home, FILE, now=now)
    first, second, *_ = [r["ref"]["step_id"] for r in next_steps(home, now=now)["items"] if r["id"].startswith("given:")]
    client = app_client(packages=["decisions"])
    said = client.post(f"/api/decisions/next-steps/{first}/pass", json={"reason": "Paid it from savings instead."}).json()
    assert said == {"passed": first, "status_reason": "You passed on it. Your reason: Paid it from savings instead."}
    assert client.delete(f"/api/decisions/next-steps/{second}").json()["status_reason"] == "You passed on it."
    assert client.post("/api/decisions/next-steps/g_nothing/pass").status_code == 404
    assert not [r for r in next_steps(home, now=now)["items"] if r["ref"] and r["ref"].get("step_id") in (first, second)]
    assert {s["status"] for s in current(home)["steps"] if s["id"] in (first, second)} == {"passed"}


def test_his_own_step_can_be_marked_done_or_passed(home, preflight, now, proposal, app_client):
    d = create_proposal(home, proposal(kind="trim", symbol="WXYZ", expires="2099-01-01"), "risk", "k1", now=now)
    pass_on(home, d["id"], "I will review this on Nov 20", now=now)
    step = loose(home, now=now)[0]
    client = app_client(packages=["decisions"])
    assert client.post(f"/api/decisions/next-steps/{step['id']}/done").json()["status_reason"] == "You marked it done."
    assert loose(home, now=now) == []
    with session(home) as conn:
        assert conn.execute("SELECT status FROM loose_steps WHERE id=?", (step["id"],)).fetchone()[0] == "done"


def test_reminders_list_only_what_he_does_himself_until_it_is_done(home, now, desk_db):
    save_plan(home, "ABCD", PLAN, approve=True, now=now)
    load(home, FILE, now=now)
    out = reminders(home, now=now)
    assert out["as_of"] == "2026-11-09"
    assert [(r["id"].split(":")[0], r["text"], r["state"], r["due_from"], r["due_to"], r["days_left"]) for r in out["items"]] == [
        ("given", "Move $1,000 from the brokerage to the bank for the card", "now", "2026-11-09", "2026-11-12", 3),
        ("given", "Review the plan", "soon", "2026-11-13", "2026-11-13", 4),
        ("given", "Rebalance before year end", "later", "2026-12-01", "2026-12-31", 52),
        ("plan", "Sell 40 ABCD to harvest the loss", "later", "2026-12-07", "2026-12-15", 36),
    ]
    assert out["items"][0]["why"] == "Made-up why." and out["items"][3]["why"] == "A sale below your cost books the loss against this year's taxes."
    assert set(out["items"][0]) == {"id", "text", "due_from", "due_to", "days_left", "state", "why"}
    assert any(r["source"] == "deposit" for r in next_steps(home, now=now)["items"])
    late = reminders(home, today=date(2026, 11, 16))["items"]
    assert (late[0]["text"], late[0]["state"], late[0]["days_left"]) == ("Move $1,000 from the brokerage to the bank for the card", "now", -4)
    mark_done(home, out["items"][0]["id"].split(":")[1], now=now)
    assert [r["text"] for r in reminders(home, today=date(2026, 11, 17))["items"]][:1] == ["Review the plan"]
    assert [r["text"] for r in reminders(home, today=date(2026, 11, 17), days=0)["items"]] == ["Review the plan"]
