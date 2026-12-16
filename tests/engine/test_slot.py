import json
from datetime import date

import pytest

from desk.db import connect
from desk.engine import flight, schema, slot
from desk.engine.shadows import TotalReturn
from tests.engine.test_caps import PLAN as CAPS_PLAN
from tests.engine.test_caps import seed
from tests.engine.test_preflight import HSA, IND, NOW, add_lots

PLAN = CAPS_PLAN | {
    "watchlist": [{"symbol": "WTCH", "name": "Watched Company"}, {"symbol": "NEWCO", "name": "New Company"}],
    "new_money": {"split": {"FXAIX": 80, "company_slot": 20}},
    "breakthrough_rules": {"rokt_q4_revenue_floor_musd": 50.0, "rokt_q3_revenue_musd": 40.0},
}
KINDS = {"FXAIX": "fund", "ROKT": "stock", "BIGB": "stock", "ACME": "stock", "THEME": "fund"}


def book(**series):
    return TotalReturn({s: {d: (v, v) for d, v in days.items()} for s, days in series.items()})


def lot(symbol, acquired, cost, account=IND, **more):
    return {"account": account, "symbol": symbol, "acquired": acquired, "shares": 10.0, "cost": cost, "cost_per_share": cost / 10, "value": None} | more


@pytest.fixture
def desk(cfg):
    conn = connect(cfg.desk_db)
    schema.apply(conn)
    yield conn
    conn.close()


# ---- The slot against the S&P 500 ----


def test_each_slot_purchase_is_measured_against_the_same_dollars_in_the_sp500():
    tr = book(
        SPY={"2026-10-01": 100.0, "2026-12-01": 100.0, "2027-03-01": 110.0, "2027-06-01": 120.0},
        NEWCO={"2026-10-01": 50.0, "2026-12-01": 50.0, "2027-06-01": 65.0},
        WTCH={"2027-03-01": 20.0, "2027-06-01": 21.0},
        ACME={"2026-10-01": 10.0, "2027-06-01": 30.0},
        BIGB={"2026-10-01": 70.0, "2027-06-01": 90.0},
        ROKT={"2026-10-01": 16.0, "2027-06-01": 40.0},
    )
    lots = [
        lot("NEWCO", "2026-12-01", 1000.0),
        lot("WTCH", "2027-03-01", 1000.0),
        lot("ACME", "2026-10-01", 500.0),
        lot("BIG.B", "2026-12-01", 700.0),
        lot("ROKT", "2026-12-01", 160.0),
        lot("FXAIX", "2026-12-01", 2000.0),
        lot("NEWCO", "2026-12-01", 900.0, account=HSA),
    ]
    got = slot.read(lots, [], PLAN, KINDS, tr, "2027-06-01", "2027-06-01")
    assert [(p["symbol"], p["acquired"], p["return_pct"], p["bench_return_pct"]) for p in got["purchases"]] == [
        ("NEWCO", "2026-12-01", 30.0, 20.0),
        ("WTCH", "2027-03-01", 5.0, 9.09),
    ]
    assert (got["invested"], got["return_pct"], got["bench_return_pct"], got["gap_pts"]) == (2000.0, 17.5, 14.55, 2.95)
    assert (got["status"], got["verdict"], got["stops_new_money"], got["benchmark"]) == ("early", "Ahead of the S&P 500", False, "SPY")
    assert (got["first_purchase"], got["review_on"], got["years"]) == ("2026-12-01", "2029-12-01", 0.5)
    assert got["line"] == "The slot is 3.0 points ahead of the S&P 500 after 6 months. The plan's rule is read from 2029-12-01."
    assert got["rule"] == {"from": "2026-11-01", "behind_pts": 10.0, "after_years": 3.0, "per_paycheck_usd": 20.0}
    assert [(s["symbol"], s["gap_pts"], s["held"]) for s in got["symbols"]] == [("NEWCO", 10.0, True), ("WTCH", -4.09, True)]


def test_ten_points_behind_stops_new_money_only_once_three_years_have_passed():
    def at(day, newco):
        tr = book(SPY={"2026-12-01": 100.0, day: 150.0}, NEWCO={"2026-12-01": 50.0, day: newco})
        return slot.read([lot("NEWCO", "2026-12-01", 1000.0)], [], PLAN, KINDS, tr, day, day)

    early = at("2028-12-01", 60.0)
    assert (early["status"], early["verdict"], early["gap_pts"], early["stops_new_money"]) == ("early", "Behind the S&P 500", -30.0, False)
    late = at("2029-12-01", 60.0)
    assert (late["status"], late["verdict"], late["stops_new_money"]) == ("stop", "Stop new money", True)
    assert late["line"] == "The slot is 30.0 points behind the S&P 500 after 3.0 years. Past 10 points behind after 3 years, the plan stops new money to it."
    close = at("2029-12-01", 71.0)
    assert (close["status"], close["verdict"], close["gap_pts"], close["stops_new_money"]) == ("ok", "Keeps its money", -8.0, False)
    assert close["line"] == "The slot is 8.0 points behind the S&P 500 after 3.0 years, inside the plan's 10-point limit."
    own = PLAN | {"slot": {"behind_pts": 5, "after_years": 2, "from": "2026-12-01"}}
    tr = book(SPY={"2026-12-01": 100.0, "2028-12-01": 150.0}, NEWCO={"2026-12-01": 50.0, "2028-12-01": 71.0})
    tighter = slot.read([lot("NEWCO", "2026-12-01", 1000.0)], [], own, KINDS, tr, "2028-12-01", "2028-12-01")
    assert (tighter["status"], tighter["review_on"], tighter["rule"]["behind_pts"]) == ("stop", "2028-12-01", 5.0)


def test_a_sold_lot_counts_to_its_sale_day_and_missing_history_is_said():
    tr = book(SPY={"2026-12-01": 100.0, "2027-03-01": 110.0, "2027-06-01": 121.0}, NEWCO={"2026-12-01": 50.0, "2027-03-01": 44.0, "2027-06-01": 99.0})
    sold = [lot("NEWCO", "2026-12-01", 1000.0, sold="2027-03-01", proceeds=870.0)]
    lots = [lot("WTCH", "2027-03-01", 500.0, value=600.0), lot("ACME", "2027-03-01", 300.0), lot("NEWCO", None, 200.0)]
    got = slot.read(lots, sold, PLAN, KINDS, tr, "2027-06-01", "2027-06-01")
    assert [(p["symbol"], p["sold"], p["return_pct"], p["bench_return_pct"]) for p in got["purchases"]] == [
        ("NEWCO", "2027-03-01", -12.0, 10.0),
        ("WTCH", None, 20.0, 10.0),
    ]
    assert got["notes"] == [
        "1 company lot has no purchase date or cost, so the desk cannot tell whether it belongs to the slot.",
        "ACME bought 2027-03-01 has no price history yet, so it is left out of the comparison.",
        "WTCH: no dividend history, so the result is price only.",
    ]
    assert (got["invested"], got["gap_pts"]) == (1500.0, -11.33)
    assert [s["held"] for s in got["symbols"]] == [False, True]


def test_no_plan_and_no_purchase_read_plainly():
    none = slot.read([], [], None, {}, book(), None, "2026-11-04")
    assert (none["status"], none["note"], none["purchases"]) == ("not_ready", slot.NO_PLAN, [])
    old = slot.read([lot("NEWCO", "2025-03-01", 1000.0)], [], PLAN, KINDS, book(), "2026-11-04", "2026-11-04")
    assert (old["status"], old["verdict"], old["line"], old["gap_pts"]) == ("empty", "No purchase yet", slot.NO_BUY, None)


def test_the_slot_answer_reads_his_lots_and_the_desks_prices(cfg, mirror, client):
    seed(mirror)
    add_lots(cfg, [(IND, "ACME", "2026-11-02", 40, 800.0), (IND, "ACME", "2025-01-10", 5, 50.0)])
    desk = connect(cfg.desk_db)
    with desk:
        rows = [("ACME", "2026-11-02", 20.0), ("ACME", "2026-11-04", 23.0), ("SPY", "2026-11-02", 500.0), ("SPY", "2026-11-04", 505.0)]
        desk.executemany("INSERT OR REPLACE INTO prices_daily VALUES (?, ?, ?, ?, 'test')", [(s, d, v, v) for s, d, v in rows])
    desk.close()
    got = slot.view(cfg, PLAN, now=NOW)
    assert (got["as_of"], got["invested"], got["return_pct"], got["bench_return_pct"], got["gap_pts"]) == ("2026-11-04", 800.0, 15.0, 1.0, 14.0)
    assert [p["acquired"] for p in got["purchases"]] == ["2026-11-02"]
    assert client.get("/api/engine/slot").json()["note"] == slot.NO_PLAN
    assert client.get("/api/engine/revenue-floors").json() == {"plan": None, "rows": [], "note": slot.NO_PLAN}


# ---- A quarter's revenue against the plan's floor ----


def facts(conn, symbol, rows):
    with conn:
        conn.executemany(
            "INSERT INTO fundamentals VALUES (?, 'revenue', ?, ?, ?, ?, ?, ?, ?, 'USD')",
            [(symbol, start, end, int(end[:4]), fp, form, filed, value) for start, end, fp, form, filed, value in rows],
        )


FILED = [
    ("2025-01-01", "2025-09-30", "Q3", "10-Q", "2025-11-10", 60e6),
    ("2025-01-01", "2025-12-31", "FY", "10-K", "2026-03-02", 90e6),
    ("2026-01-01", "2026-03-31", "Q1", "10-Q", "2026-05-11", 20e6),
    ("2026-01-01", "2026-06-30", "Q2", "10-Q", "2026-08-10", 45e6),
    ("2026-04-01", "2026-06-30", "Q2", "10-Q", "2026-08-10", 25e6),
    ("2026-01-01", "2026-09-30", "Q3", "10-Q", "2026-11-09", 85e6),
]


def test_the_fourth_quarter_is_the_year_less_nine_months_and_waits_for_the_filing(desk):
    facts(desk, "ROKT", FILED)
    floor = slot.floors(PLAN)
    assert floor == [{"symbol": "ROKT", "quarter": 4, "floor_musd": 50.0, "prior_musd": 40.0}]
    assert [(q["period_end"], q["revenue"]) for q in slot.quarters(desk, "ROKT", 4)] == [("2025-12-31", 30e6)]
    waiting = slot.floor_reading(desk, floor[0], "2026-11-01")
    assert (waiting["status"], waiting["verdict"], waiting["revenue_musd"]) == ("waiting", "Not filed yet", None)
    assert waiting["line"] == "ROKT fourth-quarter revenue is not in a filing the desk has read yet. The floor is $50M."
    facts(desk, "ROKT", [("2026-01-01", "2026-12-31", "FY", "10-K", "2027-03-01", 140e6), ("2026-01-01", "2026-12-31", "FY", "10-K/A", "2027-04-01", 137.5e6)])
    got = slot.floor_reading(desk, floor[0], "2026-11-01")
    assert (got["status"], got["revenue_musd"], got["period_end"], got["filed"]) == ("pass", 52.5, "2026-12-31", "2027-04-01")
    assert got["line"] == "ROKT fourth-quarter revenue was $52.5M, at or above the plan's $50M floor."
    assert got["from"] == "the year less the first nine months"
    higher = slot.floor_reading(desk, floor[0] | {"floor_musd": 61.5}, "2026-11-01")
    assert (higher["status"], higher["verdict"]) == ("fail", "Under the floor")
    assert higher["line"] == "ROKT fourth-quarter revenue was $52.5M, under the plan's $61.5M floor."


def test_other_quarters_come_from_the_year_to_date_or_the_quarter_as_filed(desk):
    facts(desk, "ROKT", FILED)
    assert [(q["period_end"], q["revenue"], q["from"]) for q in slot.quarters(desk, "ROKT", 1)] == [("2026-03-31", 20e6, "the quarter as filed")]
    assert [(q["period_end"], q["revenue"]) for q in slot.quarters(desk, "ROKT", 2)] == [("2026-06-30", 25e6)]
    assert [(q["period_end"], q["revenue"], q["from"]) for q in slot.quarters(desk, "ROKT", 3)] == [
        ("2026-09-30", 40e6, "the year to date less the first six months")
    ]
    assert slot.quarters(desk, "NONE", 4) == []


def test_the_filing_checkpoint_reads_the_floor_and_is_due_until_the_filing_lands(cfg, desk):
    facts(desk, "ROKT", FILED)
    point = {"key": "rokt-q4", "date": "2027-03-08", "name": "ROKT Q4 revenue", "pass": "At least $50M", "source": "filing"}
    assert flight.judge(cfg, point, date(2027, 3, 1), the_plan=PLAN) == {"value": "ROKT Q4 revenue not filed yet", "passed": None, "as_of": "2027-03-01"}
    facts(desk, "ROKT", [("2026-01-01", "2026-12-31", "FY", "10-K", "2027-03-05", 130e6)])
    assert flight.judge(cfg, point, date(2027, 3, 8), the_plan=PLAN) == {"value": "ROKT Q4 revenue $45.0M", "passed": False, "as_of": "2027-03-05"}
    assert flight.judge(cfg, point | {"key": "other", "name": "Some other filing"}, date(2027, 3, 8), the_plan=PLAN) is None
    assert flight.judge(cfg, point | {"key": "x", "name": "x", "expect": {"symbol": "ROKT"}}, date(2027, 3, 8), the_plan=PLAN)["passed"] is False
    assert flight.judge(cfg, point, date(2027, 3, 8), the_plan=None) is None


# ---- The paper checkpoint ----


def paper(conn, sid, title, days, excess, status="paper", bench="SPY"):
    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO paper_portfolios VALUES (?, 1, ?, '2026-11-17', '2027-05-18', ?, 1000.0, ?, ?, ?, ?)",
            (sid, title, days, excess + 4.0, excess, status, json.dumps({"benchmark": bench})),
        )


def test_the_paper_checkpoint_reads_the_sector_momentum_run_against_its_benchmark(cfg, desk):
    point = {"key": "paper-score", "date": "2027-05-18", "source": "Desk lab", "pass": "Only if it is still ahead"}
    assert flight.judge(cfg, point, date(2027, 5, 18)) is None
    paper(desk, "lib-low-vol", "Calm stocks", 182, 9.0)
    assert flight.judge(cfg, point, date(2027, 5, 18)) is None
    paper(desk, "lib-sector-momentum-12-1", "12-1 momentum across sectors", 150, 2.64)
    got = flight.judge(cfg, point, date(2027, 4, 16))
    assert got == {"value": "Paper +2.6 pts vs SPY, day 150 of 182", "passed": True, "as_of": "2027-05-18"} and len(got["value"]) <= flight.VALUE_MAX
    paper(desk, "lib-sector-momentum-12-1", "12-1 momentum across sectors", 182, 2.64, status="eligible")
    assert flight.judge(cfg, point, date(2027, 5, 18))["value"] == "Paper +2.6 pts vs SPY, past the gate"
    paper(desk, "lib-sector-momentum-12-1", "12-1 momentum across sectors", 182, -1.2)
    assert flight.judge(cfg, point, date(2027, 5, 18)) == {"value": "Paper -1.2 pts vs SPY, not past luck", "passed": False, "as_of": "2027-05-18"}
    paper(desk, "lib-sector-momentum-12-1", "12-1 momentum across sectors", 10, 0.4)
    assert flight.judge(cfg, point, date(2026, 11, 27))["passed"] is None
    assert flight.judge(cfg, point | {"strategy": "lib-low-vol"}, date(2027, 5, 18))["value"] == "Paper +9.0 pts vs SPY, not past luck"
    paper(desk, "lib-sector-momentum-12-1", "12-1 momentum across sectors", 200, 3.0, status="retired")
    paper(desk, "lib-momentum-calm", "Sector momentum that stands down in rough markets", 190, 1.0)
    assert flight.judge(cfg, point, date(2027, 5, 18))["value"] == "Paper +1.0 pts vs SPY, not past luck"
