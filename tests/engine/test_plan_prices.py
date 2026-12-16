import sys
import types
from datetime import UTC, datetime

from desk.db import connect
from desk.decisions import flightplan
from desk.engine import backfill, estimates, french, market, rapid, schema
from tests.engine.test_market import FakeHttp, Res, bar

NOW = datetime(2026, 12, 16, 15, 0, tzinfo=UTC)

PLAN = {
    "plan": "Made-up flight plan",
    "written": "2026-12-01",
    "new_money": {"split": {"AAA": 80, "BBB": 10, "BRK.B": 5, "company_slot": 5}},
    "buckets": [{"key": "core", "target": 90, "symbols": ["AAA", "BBB"]}, {"key": "picks", "symbols": ["CCC"]}],
    "watchlist": [{"symbol": "DDD"}, {"symbol": "eee"}, {"name": "no symbol"}],
    "berkshire": {"symbol": "BRK.B"},
}
BOARD = {
    "ranked": [{"s": "FFF"}, {"s": "B7"}, {"symbol": "GGG"}],
    "holdings": [{"s": "HHH"}],
    "verdicts": [{"key": "basket7", "symbols": ["III", "JJJ"]}, {"key": "none"}],
}


def board_module(monkeypatch, load):
    mod = types.ModuleType("desk.decisions.strategyboard")
    mod.load = load
    monkeypatch.setitem(sys.modules, "desk.decisions.strategyboard", mod)


def test_plan_and_board_names_are_read_and_odd_entries_skipped(cfg, monkeypatch):
    flightplan.save(cfg, PLAN)
    board_module(monkeypatch, lambda c: BOARD)
    assert backfill.plan_symbols(cfg) == ["AAA", "BBB", "BRK.B", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH", "III", "JJJ"]


def test_missing_or_broken_loaders_give_nothing_quietly(cfg, monkeypatch):
    monkeypatch.setitem(sys.modules, "desk.decisions.strategyboard", None)
    assert backfill.plan_symbols(cfg) == []
    assert backfill.plan_symbols(None) == []

    def broken(c):
        raise RuntimeError("bad file")

    board_module(monkeypatch, broken)
    flightplan.save(cfg, PLAN)
    assert "AAA" in backfill.plan_symbols(cfg) and "FFF" not in backfill.plan_symbols(cfg)


def test_plan_names_join_the_daily_list_and_backfill_from_the_start(cfg, monkeypatch):
    flightplan.save(cfg, PLAN)
    board_module(monkeypatch, lambda c: BOARD)
    conn = connect(cfg.desk_db)
    schema.apply(conn)
    backfill.add_symbols(conn, ["DDD"], "gates", now=NOW)
    backfill.sync_roles(conn, NOW, cfg)
    roles = dict(conn.execute("SELECT symbol, role FROM market_symbols WHERE role='plan'"))
    assert {"AAA", "BRK.B", "DDD", "FFF", "III"} <= set(roles) and "B7" not in roles and "COMPANY_SLOT" not in roles
    due = {r["symbol"] for r in backfill.due(conn, NOW)}
    assert {"AAA", "BRK.B", "JJJ"} <= due
    assert backfill.start_date() <= "2020-12-16"
    conn.close()


def test_class_shares_go_on_the_wire_with_a_dash():
    assert market.wire("BRK.B") == "BRK-B" and market.wire("brk/b") == "BRK-B" and market.wire("AAPL") == "AAPL"
    assert rapid.wire is market.wire and estimates.rapid.wire is market.wire
    http = FakeHttp(bars={"BRK-B": [bar("2026-12-15", 500.0)]})
    got = market.tiingo_daily(http, "BRK.B", "k", "2026-12-01")
    assert "/daily/brk-b/" in http.calls[0][0] and len(got) == 1


def test_fmp_and_av_are_asked_for_the_dash_form(monkeypatch):
    asked = []

    def ask(http, src, path, params, key, symbol):
        asked.append((path, params.get("symbol")))
        return {}

    monkeypatch.setattr(rapid, "ask", ask)
    rapid.fmp_daily(None, "BRK.B", "k", "2026-12-01")
    rapid.av_daily(None, "BRK.B", "k", "2026-12-01", today=NOW.date())
    rapid.yh_daily(None, "BRK.B", "k", "2026-12-01")
    assert asked == [("/v3/historical-price-full/BRK-B", None), ("/query", "BRK-B"), ("/api/v1/markets/stock/history", "BRK-B")]
    assert Res(200, {}).json() == {}


def test_french_keeps_the_monthly_sets_factors_reads_and_refreshes_weekly():
    files = french.PORTFOLIO_FILES
    assert files["size_momentum_25_m"] == "25_Portfolios_ME_Prior_12_2_CSV.zip"
    assert files["size_profitability_25_m"] == "25_Portfolios_ME_OP_5x5_CSV.zip"
    assert files["earnings_price_m"] == "Portfolios_Formed_on_E-P_CSV.zip"
    assert files["long_reversal_m"] == "10_Portfolios_Prior_60_13_CSV.zip"
    assert files["momentum_breakpoints_m"] == "Prior_2-12_Breakpoints_CSV.zip"
    assert french.REFRESH_DAYS == 7
