import json
import sys
import types
from datetime import date

from desk.db import connect
from desk.engine import board, fiplan, flight, schema
from desk.engine.lab import shelf
from desk.engine.shadows import TotalReturn
from tests.engine.test_caps import PLAN, read_again, seed
from tests.engine.test_preflight import HSA, IND, NOW, add_lots

BOARD = {
    "written": "2026-11-04",
    "prices_through": "2026-11-04",
    "is": "An invented forecast line.",
    "fields": {"rel": "This year against the S&P 500, points"},
    "method": {"range": "invented"},
    "verdicts": [
        {"key": "sp500", "name": "S&P 500 fund", "verdict": "The bar", "number": "60% chance of a gain"},
        {"key": "single", "name": "Any one stock", "verdict": "Below a coin flip", "number": "30 to 45%"},
        {"key": "star", "name": "ROKT", "verdict": "Not working", "number": "20% to beat the S&P", "tone": "alarm"},
    ],
    "ranked": [
        {"s": "SPY", "n": "S&P 500 fund (FXAIX)", "k": "ref", "st": "The bar", "b5": None},
        {"s": "NEWCO", "n": "New Company", "k": "name", "st": "Passes", "b5": 47.0, "ceiling": 120.0, "price": 100.0},
        {"s": "WTCH", "n": "Watched Company", "k": "name", "st": "Watch", "b5": 40.0},
    ],
    "holdings": [
        {"s": "SPY", "n": "S&P 500 fund (FXAIX)", "k": "hold", "st": "", "rel": 0.0, "pl": 1},
        {"s": "ROKT", "n": "ROKT", "k": "hold", "st": "", "rel": -9.9, "pl": -999},
        {"s": "ACME", "n": "ACME", "k": "hold", "st": "", "rel": 1.5, "pl": 7},
        {"s": "BIG.B", "n": "Big Holdings", "k": "hold", "st": "Ballast", "rel": 2.0, "pl": None},
        {"s": "GONE", "n": "Gone Fund", "k": "hold", "st": "", "rel": -3.0, "pl": None},
        {"s": "THEME", "n": "Theme Fund", "k": "hold", "st": "", "rel": 1.0, "pl": None},
    ],
    "paper": [{"id": "stale", "days": 1, "ahead_pts": 99.0}],
    "library": {"tested": 999},
}


def prices(cfg, rows):
    desk = connect(cfg.desk_db)
    with desk:
        desk.executemany("INSERT OR REPLACE INTO prices_daily VALUES (?, ?, ?, ?, 'test')", [(s, d, v, v) for s, d, v in rows])
    desk.close()


def by(rows, key="s"):
    return {r[key]: r for r in rows}


# ---- The stored board with live holdings numbers ----


def test_with_no_board_stored_the_route_still_answers_with_its_live_parts(cfg, client):
    assert board.stored(cfg) is None
    got = client.get("/api/engine/strategy-board").json()
    assert (got["status"], got["source"], got["note"]) == ("not_ready", None, board.NO_BOARD)
    assert got["verdicts"] == got["ranked"] == got["holdings"] == [] and got["paper"]["rows"] == [] and got["paper"]["young_days"] == 126
    assert got["library"]["tested"] == 0 and got["library"]["total"] == len(shelf.LIBRARY) and got["library"]["rows_at"] == "/api/lab/library"


def test_the_stored_board_comes_through_the_decisions_store(cfg, monkeypatch):
    monkeypatch.setitem(sys.modules, "desk.decisions.strategyboard", types.SimpleNamespace(load=lambda cfg: BOARD))
    assert board.stored(cfg) == BOARD
    got = board.view(cfg, now=NOW)
    assert (got["status"], got["source"], got["written"], got["prices_through"], got["year"]) == ("ok", "file", "2026-11-04", "2026-11-04", 2026)
    assert (got["is"], got["fields"], got["method"]) == (BOARD["is"], BOARD["fields"], BOARD["method"])
    assert [(v["key"], v["tone"]) for v in got["verdicts"]] == [("sp500", "plain"), ("single", "watch"), ("star", "alarm")]
    assert [(r["s"], r["chip"], r["tone"]) for r in got["ranked"]] == [("SPY", "The bar", "plain"), ("NEWCO", "Passes", "good"), ("WTCH", "Watch", "watch")]
    assert got["ranked"][1]["ceiling"] == 120.0 and got["paper"]["rows"] == [] and got["library"]["tested"] == 0
    monkeypatch.setitem(sys.modules, "desk.decisions.strategyboard", types.SimpleNamespace(load=lambda cfg: None))
    assert board.view(cfg, now=NOW)["status"] == "not_ready"


def test_a_holding_is_judged_by_his_own_dollars_against_the_sp500_from_his_buy_dates(cfg, mirror, monkeypatch):
    seed(mirror)
    add_lots(cfg, [(IND, "ACME", "2025-01-10", 40, 800.0), (IND, "ROKT", "2025-06-02", 100, 2500.0)])
    prices(
        cfg,
        [("SPY", "2025-01-10", 400.0), ("SPY", "2025-06-02", 440.0), ("SPY", "2025-12-31", 500.0), ("SPY", "2026-11-04", 550.0)]
        + [("ROKT", "2025-06-02", 20.0), ("ACME", "2025-01-10", 16.0), ("BIGB", "2025-12-31", 50.0), ("THEME", "2025-12-31", 32.0)]
        + [("GONE", "2025-12-31", 50.0), ("GONE", "2026-10-01", 70.0)],
    )
    plan = PLAN | {"disclosure": "Invented disclosure line.", "new_money": {"split": {"FXAIX": 70, "THEME": 10, "BIG.B": 10, "company_slot": 10}}}
    monkeypatch.setattr(board, "stored", lambda cfg: BOARD)
    monkeypatch.setattr(flight, "plan", lambda cfg: plan)
    got = board.view(cfg, now=NOW)
    rows = by(got["holdings"])

    def read(symbol):
        r = rows[symbol]
        return r["chip"], r["tone"], r["gap_pts"], r["gap_from"], r["rel"], r["live"]

    assert (got["as_of"], got["disclosure"]) == ("2026-11-04", "Invented disclosure line.")
    assert read("SPY") == ("The bar", "plain", 0.0, None, 0.0, ["rel", "pl"])
    assert read("ROKT") == ("Not working", "bad", -45.0, "lots", -30.0, ["rel", "pl", "gap"])
    assert (rows["ROKT"]["invested"], rows["ROKT"]["first_buy"], rows["ROKT"]["pl"], rows["ROKT"]["held"]) == (2500.0, "2025-06-02", 0, True)
    assert read("ACME") == ("Not working", "bad", -12.5, "lots", 15.0, ["rel", "pl", "gap"])
    assert read("BIG.B") == ("Ballast", "plain", 30.0, "year", 30.0, ["rel", "pl"])
    assert read("THEME") == ("Core", "plain", 15.0, "year", 15.0, ["rel", "pl"])
    assert read("GONE") == ("Not working", "bad", -3.0, "year", -3.0, []) and (rows["GONE"]["pl"], rows["GONE"]["held"]) == (None, False)
    assert all(HSA not in json.dumps(r) for r in got["holdings"])


def test_a_lot_with_no_date_or_no_price_history_falls_back_to_the_year_and_says_so():
    tr = TotalReturn({"SPY": {"2025-01-10": (400.0, 400.0), "2026-11-04": (550.0, 550.0)}, "ACME": {"2025-01-10": (16.0, 16.0), "2026-11-04": (24.0, 24.0)}})
    lot = {"account": IND, "symbol": "ACME", "acquired": "2025-01-10", "shares": 40.0, "cost": 800.0, "value": None}
    assert board.against_bar([lot], tr, "2026-11-04") == {"gap_pts": 12.5, "invested": 800.0, "first_buy": "2025-01-10", "benchmark": "SPY"}
    assert board.against_bar([lot, lot | {"acquired": None}], tr, "2026-11-04") is None
    assert board.against_bar([lot | {"symbol": "NOPRICE"}], tr, "2026-11-04") is None
    assert board.against_bar([lot | {"symbol": "NOPRICE", "value": 1000.0}], tr, "2026-11-04")["gap_pts"] == -12.5
    assert board.against_bar([lot | {"acquired": "2024-01-10"}], tr, "2026-11-04") is None and board.against_bar([], tr, "2026-11-04") is None
    assert board.core({"new_money": {"split": {"FXAIX": 64, "BIG.B": 10, "company_slot": 10, "OFF": 0}}}) == {"BIGB"}


# ---- Paper strategies and the library, live ----


def paper(conn, sid, title, started, excess, status="paper", sessions=0):
    with conn:
        conn.execute(
            "INSERT INTO paper_portfolios VALUES (?, 1, ?, ?, '2026-11-04', 30, 1000.0, ?, ?, ?, ?)",
            (sid, title, started, (excess or 0.0) + 2.0, excess, status, json.dumps({"benchmark": "SPY"})),
        )
        days = [date.fromordinal(date(2026, 1, 1).toordinal() + i).isoformat() for i in range(sessions + 1)] if sessions else []
        conn.executemany("INSERT INTO paper_ledger_daily VALUES (?, 1, ?, 0, 1000, 1000)", [(sid, d) for d in days])


def test_paper_rows_are_too_young_until_126_trading_days(cfg):
    conn = connect(cfg.desk_db)
    schema.apply(conn)
    paper(conn, "old-hand", "Old hand", "2026-04-01", -1.26, sessions=126)
    paper(conn, "leader", "Leader", "2026-04-01", 4.04, sessions=200)
    paper(conn, "newcomer", "Newcomer", "2026-10-26", 9.8)
    paper(conn, "dropped", "Dropped", "2026-01-01", -20.0, status="retired", sessions=150)
    got = board.paper(conn, now=NOW)
    conn.close()
    assert [(r["id"], r["ahead_pts"], r["trading_days"], r["chip"], r["tone"]) for r in got["rows"]] == [
        ("newcomer", 9.8, 7, "Too young", "plain"),
        ("leader", 4.0, 200, "Ahead", "good"),
        ("old-hand", -1.3, 126, "Behind", "bad"),
    ]
    assert (got["retired"], got["as_of"], got["note"]) == (1, "2026-11-04", None)
    assert got["rows"][0] | {"name": "Newcomer", "benchmark": "SPY", "young": True, "days": 30} == got["rows"][0]


def test_the_library_is_one_count_and_the_closest_three(cfg, monkeypatch):
    def row(i, status, verdict, ahead, **more):
        base = {"id": f"lib-{i}", "title": f"Row {i}", "status": status, "verdict": verdict, "line": f"Line {i}.", "reason": None}
        return base | {"out_of_sample": None if ahead is None else {"excess_pts": ahead}, "yardstick": False, "hindsight": False} | more

    rows = [
        row(1, "tested", "within_noise", 3.94),
        row(2, "tested", "fell_short", -4.0),
        row(3, "tested", "within_noise", 2.1),
        row(4, "tested", "held_up", 5.0),
        row(5, "tested", "within_noise", 9.0, yardstick=True),
        row(6, "tested", "within_noise", 8.0, hindsight=True),
        row(7, "not_run", None, None, reason="Company earnings history is still loading. This runs once that finishes."),
        row(8, "tested", "within_noise", 2.0),
    ]
    counts = {"total": 8, "tested": 7, "held_up": 1, "within_noise": 5, "fell_short": 1, "inconclusive": 0, "waiting": 0, "not_run": 1}
    monkeypatch.setattr(shelf, "view", lambda cfg: {"as_of": "2026-11-04T05:00:00Z", "counts": counts, "rows": rows})
    got = board.library(cfg)
    assert (got["tested"], got["held_up"], got["within_noise"], got["fell_short"]) == (7, 1, 5, 1)
    assert [(r["id"], r["ahead_pts"]) for r in got["closest"]] == [("lib-1", 3.9), ("lib-3", 2.1), ("lib-8", 2.0)]
    assert [r["id"] for r in got["held_up_rows"]] == ["lib-4"]
    assert got["not_run"] == [{"id": "lib-7", "name": "Row 7", "reason": "Company earnings history is still loading. This runs once that finishes."}]


# ---- The two checkpoints with a number to hold him to ----


def flows(cfg, rows):
    desk = connect(cfg.desk_db)
    with desk:
        desk.executemany("INSERT INTO cash_flows (date, account, amount, kind, external_account, external_portfolio) VALUES (?, ?, ?, 'deposit', 1, ?)", rows)
    desk.close()


def test_the_monthly_deposit_checkpoint_counts_what_landed_and_waits_for_the_month_to_close(cfg, mirror):
    seed(mirror)
    add_lots(cfg, [(IND, "ACME", "2025-01-10", 40, 800.0)])
    point = {"key": "auto-invest", "date": "2026-11-27", "source": "bank activity", "expect": {"deposit_usd_per_month": 3000}}
    assert flight.judge(cfg, point, date(2026, 11, 27), the_plan=PLAN) == {"value": "Nov deposits $0 of $3,000", "passed": None, "as_of": "2026-11-27"}
    flows(
        cfg,
        [
            ("2026-11-03", IND, 900.0, 1),
            ("2026-11-27", IND, 1000.0, 1),
            ("2026-12-02", IND, 2000.0, 1),
            ("2026-11-28", HSA, 5000.0, 1),
            ("2026-11-28", IND, 700.0, 0),
        ],
    )
    assert flight.judge(cfg, point, date(2026, 11, 28), the_plan=PLAN) == {"value": "Nov deposits $1,000 of $3,000", "passed": None, "as_of": "2026-11-28"}
    assert flight.judge(cfg, point, date(2026, 12, 2), the_plan=PLAN) == {"value": "Nov deposits $3,000 of $3,000", "passed": True, "as_of": "2026-12-02"}
    more = point | {"expect": {"deposit_usd_per_month": 4000}}
    waiting = flight.judge(cfg, more, date(2026, 12, 9), the_plan=PLAN)
    assert waiting == {"value": "Waiting for Fidelity data after Nov 2", "passed": None, "as_of": "2026-11-02"}
    assert flight.judge(cfg, point | {"expect": {}}, date(2026, 12, 2), the_plan=PLAN) is None
    read_again(cfg, mirror, "2026-12-03")
    assert flight.judge(cfg, more, date(2026, 12, 9), the_plan=PLAN)["passed"] is None
    read_again(cfg, mirror, "2026-12-04", sid=3)
    assert flight.judge(cfg, more, date(2026, 12, 9), the_plan=PLAN) == {"value": "Nov deposits $3,000 of $4,000", "passed": False, "as_of": "2026-12-09"}


def test_the_review_checkpoint_holds_his_deposits_to_the_flat_market_total(cfg, mirror):
    point = {"key": "review", "date": "2026-11-20", "source": "balances", "expect": {"total_usd_flat_market": 12000}}
    assert flight.judge(cfg, point, date(2026, 11, 20)) is None
    seed(mirror)
    add_lots(cfg, [(IND, "ACME", "2025-01-10", 40, 800.0)])
    balance = {"date": "2026-11-04", "value": 99999.0, "start_value": 9000.0, "counted_from": "2026-11-02", "accounts": [IND], "assumed": [{"usd": 500.0}]}
    desk = connect(cfg.desk_db)
    with desk:
        desk.execute("INSERT OR REPLACE INTO engine_views VALUES (?, '2026-11-04', ?)", (fiplan.NAME, json.dumps({"balance": balance})))
    desk.close()
    flows(cfg, [("2026-11-02", IND, 800.0, 1), ("2026-11-03", IND, 2000.0, 1), ("2026-11-04", IND, -200.0, 1), ("2026-11-04", HSA, 900.0, 1)])
    early = flight.judge(cfg, point, date(2026, 11, 4))
    assert early == {"value": "Flat market $11,300 of $12,000", "passed": None, "as_of": "2026-11-04"}
    assert flight.judge(cfg, point, date(2026, 11, 20))["value"] == "Waiting for Fidelity data after Nov 2"
    read_again(cfg, mirror, "2026-11-20")
    assert flight.judge(cfg, point, date(2026, 11, 20))["passed"] is False
    assert flight.judge(cfg, point | {"expect": {"total_usd_flat_market": 11500}}, date(2026, 11, 4))["passed"] is True
    assert flight.judge(cfg, point | {"expect": {"total_usd_flat_market": 12000, "within_pct": 10}}, date(2026, 11, 20))["passed"] is True
