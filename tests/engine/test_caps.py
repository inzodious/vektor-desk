from datetime import date

from desk.db import connect
from desk.decisions import flightplan
from desk.engine import caps, flight
from desk.engine.__main__ import run_holdings
from desk.engine.preflight import load_context, preflight
from desk.engine.source import open_mirror
from desk.engine.tax import no_buy
from tests.engine.helpers import closes_doc, position, snapshot
from tests.engine.test_preflight import HSA, IND, NOW, add_lots, lights

PLAN = {
    "plan": "Synthetic flight plan",
    "written": "2026-11-01",
    "buckets": [
        {"key": "funds", "name": "Index funds", "symbols": ["FXAIX", "VXUS"], "after_december": 50, "target": 70, "rule": "Everything new goes here."},
        {"key": "sleeve", "name": "Company picks", "symbols": ["BIG.B", "NEWCO"], "after_december": 15, "cap": 15, "rule": "Seven gates first."},
        {"key": "breakthrough", "name": "Breakthrough names", "symbols": ["ROKT", "THEME"], "after_december": 12, "cap": 15, "rule": "No new money."},
        {"key": "cash", "name": "Cash", "after_december": 5, "target": 0, "rule": "Only what a trade needs."},
    ],
    "berkshire": {"symbol": "BIG.B", "cap_pct": 6},
    "caps": {"rokt_pct": 10, "rokt_trim_above_pct": 15, "single_company_pct": 6, "single_company_trim_to_pct": 4},
}
PRICES = {"FXAIX": 200.0, "ROKT": 16.0, "THEME": 40.0, "BIGB": 70.0, "ACME": 20.0}
KINDS = {"FXAIX": "mutual_fund", "ROKT": "stock", "THEME": "etf", "BIGB": "stock", "ACME": "stock"}
HELD = {"FXAIX": 25, "ROKT": 100, "THEME": 10, "BIGB": 10, "ACME": 40}
CALM = {"FXAIX": 40, "ROKT": 50, "THEME": 5, "BIGB": 5, "ACME": 10}


def seed(m, held=HELD, cash=500.0):
    m.put("plans", "p1", {"loadedAt": "2026-11-01T00:00:00Z", "plan": {"funds": [{"ticker": "FXAIX", "target_weight": 1.0}]}})
    total = sum(n * PRICES[s] for s, n in held.items()) + cash + 1000.0
    m.put("snapshots", 1, snapshot(1, "2026-11-02T08:00", total, len(held) + 2))
    for i, (symbol, n) in enumerate(held.items(), start=1):
        m.put("positions", i, position(i, 1, IND, symbol, n, n * PRICES[symbol], n * PRICES[symbol]))
    m.put("positions", 20, position(20, 1, IND, "SPAXX", cash, cash, cash=True))
    m.put("positions", 21, position(21, 1, HSA, "FXAIX", 5, 1000.0, 900.0))
    for symbol, kind in KINDS.items():
        m.put("priceProfiles", symbol, {"symbol": symbol, "kind": kind})
        price = PRICES[symbol]
        m.put(
            "priceCloses",
            f"{symbol}_2026",
            closes_doc(symbol, 2026, [["2026-11-02", price, price], ["2026-11-03", price, price], ["2026-11-04", price, price]]),
        )
    m.pull("2026-11-04T21:00:00+00:00")


def read_again(cfg, m, day, held=HELD, cash=500.0, sid=2):
    moved = {s: round(PRICES[s] * (1 + sid / 100), 4) for s in PRICES}
    m.put("snapshots", sid, snapshot(sid, f"{day}T21:30", sum(n * moved[s] for s, n in held.items()) + cash, len(held) + 1))
    for i, (symbol, n) in enumerate(held.items(), start=sid * 100):
        m.put("positions", i, position(i, sid, IND, symbol, n, n * moved[symbol], n * PRICES[symbol]))
    m.put("positions", sid * 100 + 50, position(sid * 100 + 50, sid, IND, "SPAXX", cash, cash, cash=True))
    for symbol, price in PRICES.items():
        old = [[d, price, price] for d in ("2026-11-02", "2026-11-03", "2026-11-04") if d < day]
        m.put("priceCloses", f"{symbol}_2026", closes_doc(symbol, 2026, [*old, [day, moved[symbol], moved[symbol]]]))
    m.pull(f"{day}T22:00:00+00:00")
    run_holdings(cfg)


def loss(symbol, sold, lost, account=IND):
    return (account, symbol, "2025-01-10", sold, 4, 100.0, 100.0 + lost, -lost, "long")


def by_id(answer):
    return {a["id"]: a for a in answer["alerts"]}


# ---- Bucket shares and the four alerts ----


def test_bucket_shares_are_of_the_taxable_account_and_every_cap_has_one_alert(cfg, mirror):
    seed(mirror)
    add_lots(cfg, [(IND, "ACME", "2025-01-10", 40, 800.0)])
    answer = caps.view(cfg, PLAN, now=NOW)
    assert answer["as_of"] == "2026-11-04" and answer["accounts"] == [IND] and answer["total"] == 9000.0
    assert answer["plan"] == {"name": "Synthetic flight plan", "written": "2026-11-01"}
    got = {b["key"]: (b["share_pct"], b["status"]) for b in answer["buckets"]}
    assert got == {"funds": (55.56, "ok"), "sleeve": (16.67, "over"), "breakthrough": (22.22, "over"), "cash": (5.56, "ok")}
    assert [s["symbol"] for s in answer["buckets"][1]["symbols"]] == ["ACME", "BIGB"]
    alerts = by_id(answer)
    assert list(alerts) == ["rokt_cap", "breakthrough_cap", "berkshire_cap", "single_company"]
    assert alerts["rokt_cap"]["status"] == "act" and alerts["rokt_cap"]["share_pct"] == 17.78 and alerts["rokt_cap"]["trim_usd"] == 700.2
    assert alerts["rokt_cap"]["line"] == "ROKT is 17.8% of the account, past 15%. Trim it back to 10%, about $700."
    assert alerts["breakthrough_cap"]["status"] == "watch" and alerts["breakthrough_cap"]["clears_at_usd"] == 13333.33
    assert alerts["breakthrough_cap"]["symbols"] == ["ROKT", "THEME"]
    assert alerts["berkshire_cap"]["status"] == "watch" and alerts["berkshire_cap"]["symbols"] == ["BIGB"] and alerts["berkshire_cap"]["share_pct"] == 7.78
    assert alerts["single_company"]["status"] == "watch" and alerts["single_company"]["symbols"] == ["ACME"]
    assert alerts["single_company"]["line"] == "ACME 8.9% is over the 6% cap for one company. Trim back to 4%."


def test_inside_every_cap_reads_ok_and_over_the_cap_but_under_the_trim_line_only_stops_new_money(cfg, mirror):
    seed(mirror, held=CALM, cash=450.0)
    add_lots(cfg, [(IND, "ACME", "2025-01-10", 10, 200.0)])
    answer = caps.view(cfg, PLAN, now=NOW)
    assert answer["total"] == 10000.0 and {a["status"] for a in answer["alerts"]} == {"ok"}
    assert by_id(answer)["single_company"]["symbols"] == ["ACME"] and by_id(answer)["single_company"]["share_pct"] == 2.0
    rows = [{"account": IND, "symbol": s, "value": v, "shares": 1.0, "is_cash": int(s == "CASH")} for s, v in (("FXAIX", 880.0), ("ROKT", 120.0))]
    star = by_id(caps.read(rows, PLAN, {"ROKT": "stock", "FXAIX": "fund"}, [], "2026-11-04", "2026-11-04"))["rokt_cap"]
    assert star["status"] == "watch" and star["line"] == "ROKT is 12.0% of the account, over its 10% cap. No new money to it. Trim if it passes 15%."


def test_a_plan_can_name_its_account_and_a_symbol_outside_every_bucket_is_shown_apart():
    rows = [
        {"account": IND, "symbol": "FXAIX", "value": 600.0, "shares": 3.0, "is_cash": 0},
        {"account": IND, "symbol": "ODDFUND", "value": 400.0, "shares": 4.0, "is_cash": 0},
        {"account": "brokerage-3333", "symbol": "FXAIX", "value": 5000.0, "shares": 25.0, "is_cash": 0},
    ]
    answer = caps.read(rows, PLAN | {"account": "individual"}, {"FXAIX": "fund", "ODDFUND": "fund"}, [], "2026-11-04", "2026-11-04")
    assert answer["accounts"] == [IND] and answer["total"] == 1000.0
    assert [(b["key"], b["name"], b["share_pct"]) for b in answer["buckets"]][-1] == ("unassigned", "Not in the plan", 40.0)
    assert caps.read(rows, None, {}, [], "2026-11-04", "2026-11-04")["note"] == caps.NO_PLAN
    assert caps.read([], PLAN, {}, [], None, "2026-11-04")["note"] == caps.NO_HOLDINGS


# ---- No buy until ----


def test_a_loss_sale_sets_one_no_buy_date_per_symbol_for_31_days_in_every_account():
    sold = [
        {"account": IND, "symbol": "ROKT", "sold": "2026-10-25", "gain": -300.0},
        {"account": IND, "symbol": "ROKT", "sold": "2026-10-28", "gain": -200.0},
        {"account": HSA, "symbol": "ROKT", "sold": "2026-10-20", "gain": -50.0},
        {"account": IND, "symbol": "ACME", "sold": "2026-10-30", "gain": 40.0},
        {"account": IND, "symbol": "OLD", "sold": "2026-10-01", "gain": -90.0},
    ]
    rows = no_buy(sold, "2026-11-04", hsa=True)
    assert [(r["symbol"], r["sold"], r["until"], r["days_left"], r["loss"], r["sold_in"]) for r in rows] == [
        ("ROKT", "2026-10-28", "2026-11-28", 24, 550.0, [HSA, IND])
    ]
    assert rows[0]["line"] == "No ROKT buy in any account, the HSA included, until 2026-11-28: it would wash the $550 loss from 2026-10-28."
    assert "HSA" not in no_buy(sold, "2026-11-04")[0]["line"]
    assert no_buy(sold, "2026-11-28") == []


def test_preflight_refuses_the_buy_in_the_hsa_too_even_when_the_profile_lists_fewer_accounts(cfg, mirror):
    seed(mirror)
    add_lots(cfg, [(IND, "ROKT", "2025-01-10", 100, 3000.0)], realized=[loss("ROKT", "2026-10-25", 300.0)])
    mirror_conn, desk = open_mirror(cfg), connect(cfg.desk_db)
    try:
        ctx = load_context(cfg, mirror_conn, desk, now=NOW)
    finally:
        desk.close()
        mirror_conn.close()
    ctx.wash_accounts = ["hsa"]
    for account in (HSA, IND):
        result = preflight(ctx, {"kind": "buy", "symbol": "ROKT", "amount_usd": 100, "account": account})
        lamp = lights(result)["wash_sales"]
        assert result["status"] == "blocked" and lamp["status"] == "act" and result["tax"]["wash_clear_date"] == "2026-11-25"
        assert lamp["detail"] == "ROKT was sold at a $300 loss on 2026-10-25. A buy in any account before 2026-11-25 washes it."
    assert lights(preflight(ctx, {"kind": "buy", "symbol": "FXAIX", "amount_usd": 100, "account": HSA}))["wash_sales"]["status"] == "ok"


def test_the_caps_route_carries_the_no_buy_list_with_or_without_a_plan(cfg, mirror, app_client, monkeypatch):
    seed(mirror)
    add_lots(cfg, [(IND, "ROKT", "2025-01-10", 100, 3000.0)], realized=[loss("ROKT", "2026-10-25", 300.0)])
    monkeypatch.setattr(caps, "et_day", lambda now=None: "2026-11-04")
    client = app_client(packages=["engine"])
    bare = client.get("/api/engine/caps").json()
    assert bare["note"] == caps.NO_PLAN and bare["alerts"] == [] and [r["until"] for r in bare["no_buy"]] == ["2026-11-25"]
    assert "the HSA included" in bare["no_buy"][0]["line"]
    monkeypatch.setattr(flight, "plan", lambda cfg: PLAN)
    full = client.get("/api/engine/caps").json()
    assert full["note"] is None and len(full["alerts"]) == 4 and full["today"] == "2026-11-04"
    assert set(full) == {"as_of", "today", "plan", "accounts", "total", "buckets", "alerts", "note", "no_buy"}


# ---- Readings for the plan's checkpoints ----


def test_the_december_trades_checkpoint_reads_the_shares_and_says_the_failing_part_first(cfg, mirror):
    seed(mirror)
    add_lots(cfg, [(IND, "ACME", "2025-01-10", 40, 800.0)])
    point = {"key": "december-trades", "date": "2026-11-02", "source": "positions"}
    got = flight.judge(cfg, point, date(2026, 11, 4), the_plan=PLAN)
    assert got == {"value": "ROKT 17.8%, funds 55.6%", "passed": False, "as_of": "2026-11-04"}
    exact = point | {"expect": {"shares": {"ROKT": 100, "BIG.B": 10}, "cash_usd": 520, "value_usd": {"FXAIX": 5200}}}
    assert flight.judge(cfg, exact, date(2026, 11, 4), the_plan=PLAN) == {
        "value": "ROKT 17.8%, ROKT 100 sh, BIG.B 10 sh",
        "passed": False,
        "as_of": "2026-11-04",
    }
    sold = exact | {"expect": {"shares": {"ROKT": 60}}}
    assert flight.judge(cfg, sold, date(2026, 11, 4), the_plan=PLAN)["value"] == "ROKT 17.8%, ROKT 100 sh"
    assert flight.judge(cfg, point, date(2026, 11, 4), the_plan=None) is None
    assert flight.judge(cfg, point | {"source": "bank"}, date(2026, 11, 4), the_plan=PLAN) is None


def test_a_miss_waits_for_a_broker_read_that_reaches_the_checkpoints_day(cfg, mirror):
    seed(mirror)
    add_lots(cfg, [(IND, "ACME", "2025-01-10", 40, 800.0)])
    point = {"key": "december-trades", "date": "2026-11-05", "source": "positions", "expect": {"shares": {"ROKT": 40}, "cash_usd": 1480}}
    ahead = flight.judge(cfg, point, date(2026, 11, 4), the_plan=PLAN)
    assert ahead["value"] == "ROKT 17.8%, ROKT 100 sh, cash $500" and ahead["as_of"] == "2026-11-04"
    waiting = {"value": "Waiting for Fidelity data after Nov 2", "passed": None, "as_of": "2026-11-02"}
    assert len(waiting["value"]) <= flight.VALUE_MAX
    assert flight.judge(cfg, point, date(2026, 11, 5), the_plan=PLAN) == waiting
    assert flight.judge(cfg, point, date(2026, 11, 9), the_plan=PLAN) == waiting
    read_again(cfg, mirror, "2026-11-05")
    assert flight.judge(cfg, point, date(2026, 11, 9), the_plan=PLAN) == {
        "value": "ROKT 17.8%, ROKT 100 sh, cash $500",
        "passed": False,
        "as_of": "2026-11-05",
    }
    read_again(cfg, mirror, "2026-11-06", held=HELD | {"ROKT": 40}, cash=1480.0, sid=3)
    assert flight.judge(cfg, point, date(2026, 11, 9), the_plan=PLAN)["passed"] is True


def test_a_weekend_checkpoint_is_judged_on_fridays_book(cfg, mirror):
    seed(mirror)
    add_lots(cfg, [(IND, "ACME", "2025-01-10", 40, 800.0)])
    read_again(cfg, mirror, "2026-11-06")
    point = {"key": "december-trades", "date": "2026-11-08", "source": "positions"}
    assert flight.judge(cfg, point, date(2026, 11, 8), the_plan=PLAN)["passed"] is False
    assert flight.judge(cfg, point | {"date": "2026-11-09"}, date(2026, 11, 9), the_plan=PLAN)["passed"] is None


def test_a_pass_already_in_the_book_never_waits(cfg, mirror):
    seed(mirror, held=CALM, cash=450.0)
    add_lots(cfg, [(IND, "ACME", "2025-01-10", 10, 200.0)])
    point = {"key": "december-trades", "date": "2026-11-05", "source": "positions", "expect": {"shares": {"ROKT": 50}}}
    assert flight.judge(cfg, point, date(2026, 11, 5), the_plan=PLAN) == {"value": "ROKT 8.0%, ROKT 50 sh", "passed": True, "as_of": "2026-11-04"}


def test_the_december_trades_checkpoint_passes_once_the_account_matches_the_plan(cfg, mirror):
    seed(mirror, held=CALM, cash=450.0)
    add_lots(cfg, [(IND, "ACME", "2025-01-10", 10, 200.0)])
    plan = PLAN | {"buckets": [b | {"after_december": want} for b, want in zip(PLAN["buckets"], (80, 5.5, 10, 4.5), strict=True)]}
    got = flight.judge(cfg, {"key": "december-trades", "source": "positions"}, date(2026, 11, 4), the_plan=plan)
    assert got["passed"] is True and got["value"] == "ROKT 8.0%, funds 80.0%, sleeve 5.5%" and len(got["value"]) <= flight.VALUE_MAX


def test_the_tax_checkpoint_reads_the_year_and_only_judges_against_a_target_it_was_given(cfg, mirror):
    seed(mirror)
    realized = [loss("ROKT", "2026-10-25", 300.0), (IND, "ACME", "2026-01-10", "2026-06-01", 4, 520.0, 400.0, 120.0, "short"), loss("OLD", "2025-06-01", 900.0)]
    add_lots(cfg, [(IND, "ROKT", "2025-01-10", 100, 3000.0)], realized=realized)
    point = {"key": "tax-2026", "date": "2026-12-31", "source": "realized gains"}
    assert flight.judge(cfg, point, date(2026, 11, 4)) == {"value": "2026 realized -$180", "passed": None, "as_of": "2026-11-04"}
    assert flight.judge(cfg, point | {"expect": {"realized_usd": -200, "within_usd": 50}}, date(2026, 11, 4))["passed"] is True
    assert flight.judge(cfg, point | {"expect": {"realized_usd": 1000}}, date(2026, 11, 4))["passed"] is False
    assert flight.judge(cfg, point | {"expect": {"realized_usd": -150, "within_pct": 10}}, date(2026, 11, 4))["passed"] is False
    assert flight.judge(cfg, point | {"expect": {"realized_usd": -150, "within_pct": 25}}, date(2026, 11, 4))["passed"] is True
    assert flight.judge(cfg, point | {"date": "2027-12-31"}, date(2026, 11, 4)) is None
    off = point | {"expect": {"realized_usd": -5000}}
    assert flight.judge(cfg, off, date(2026, 12, 31)) == {"value": "Waiting for Fidelity data after Nov 2", "passed": None, "as_of": "2026-11-02"}
    read_again(cfg, mirror, "2026-12-31")
    assert flight.judge(cfg, off, date(2027, 1, 4)) == {"value": "2026 realized -$180", "passed": False, "as_of": "2026-12-31"}


def test_the_stored_plan_reaches_the_readings_and_the_checkpoint_list(cfg, mirror):
    seed(mirror)
    add_lots(cfg, [(IND, "ACME", "2025-01-10", 40, 800.0)])
    assert flight.plan(cfg) is None
    point = {"key": "december-trades", "date": "2026-11-04", "name": "December trades done", "pass": "ROKT at or under 10%", "source": "positions"}
    flightplan.save(cfg, PLAN | {"checkpoints": [point]}, now=NOW)
    assert flight.plan(cfg)["buckets"] == PLAN["buckets"]
    assert flight.judge(cfg, point, date(2026, 11, 3))["value"] == "ROKT 17.8%, funds 55.6%"
    early = flightplan.checkpoints(cfg, now=NOW)["items"][0]
    assert (early["judged_by"], early["value"], early["state"]) == ("desk", "Waiting for Fidelity data after Nov 2", "due")
    read_again(cfg, mirror, "2026-11-04")
    listed = flightplan.checkpoints(cfg, now=NOW)["items"][0]
    assert (listed["judged_by"], listed["value"], listed["state"]) == ("desk", "ROKT 17.8%, funds 55.6%", "missed")


def test_limits_come_from_the_plan_alone_and_the_older_rule_names_still_work():
    rows = [{"account": IND, "symbol": s, "value": v, "shares": 1.0, "is_cash": 0} for s, v in (("FXAIX", 800.0), ("ROKT", 120.0), ("ACME", 80.0))]
    kinds = {"ROKT": "stock", "ACME": "stock", "FXAIX": "fund"}
    older = {k: v for k, v in PLAN.items() if k != "caps"} | {"breakthrough_rules": {"rokt_cap": 11, "rokt_trim_above": 20}}
    alerts = by_id(caps.read(rows, older, kinds, [], "2026-11-04", "2026-11-04"))
    assert list(alerts) == ["rokt_cap", "breakthrough_cap", "berkshire_cap"] and alerts["rokt_cap"]["cap_pct"] == 11.0
    assert alerts["rokt_cap"]["line"] == "ROKT is 12.0% of the account, over its 11% cap. No new money to it. Trim if it passes 20%."
    tighter = PLAN | {"caps": PLAN["caps"] | {"single_company_pct": 7.5, "single_company_trim_to_pct": 5}}
    one = by_id(caps.read(rows, tighter, kinds, [], "2026-11-04", "2026-11-04"))["single_company"]
    assert one["status"] == "watch" and one["line"] == "ACME 8.0% is over the 7.5% cap for one company. Trim back to 5%."
