from datetime import UTC, date, datetime

import pytest

from desk.engine import estimates, rapid
from tests.engine.test_market import Res, ledger

NOW = datetime(2026, 12, 17, 1, 50, tzinfo=UTC)


class Rapid:
    def __init__(self, av=None, yh=None, refuse=False):
        self.av, self.yh, self.refuse = av or {}, yh or {}, refuse
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, dict(params or {})))
        if self.refuse:
            return Res(403, {"message": "You are not subscribed to this API."})
        if "alpha-vantage" in url:
            sym = params["symbol"]
            if sym not in self.av:
                return Res(200, {"Error Message": "Invalid API call."})
            return Res(200, {"Symbol": sym, "ForwardPE": self.av[sym], "PERatio": "30"})
        sym = params["ticker"]
        if sym not in self.yh:
            return Res(200, {"meta": {}, "body": None})
        pe, eps = self.yh[sym]
        return Res(200, {"meta": {}, "body": {"forwardPE": {"raw": pe, "fmt": str(pe)}, "forwardEps": {"raw": eps, "fmt": str(eps)}}})


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(rapid, "_sleep", lambda s: None)
    monkeypatch.setattr(rapid, "_last", {})
    monkeypatch.setenv("RAPIDAPI_KEY", "rk")


def close(conn, symbol, day, value):
    with conn:
        conn.execute("INSERT OR REPLACE INTO prices_daily (symbol, date, close, source) VALUES (?, ?, ?, ?)", (symbol, day, value, "tiingo"))


def hosts(http):
    return [c[0].split("//")[1].split(".")[0] for c in http.calls]


def test_names_are_held_plan_watch_and_berkshire_without_funds(cfg):
    conn = ledger(cfg, [("CPRT", "watch", "2026-12-16", None, None), ("FXAIX", "held", "2026-12-16", None, None), ("ASML", "held", "2026-12-16", None, None)])
    assert estimates.names(cfg, conn) == ["ASML", "CPRT", "BRK.B"]


def test_a_night_saves_forward_pe_and_derives_eps_from_the_desk_close(cfg):
    conn = ledger(cfg, [("CPRT", "watch", "2026-12-16", None, None), ("ASML", "held", "2026-12-16", None, None)])
    close(conn, "CPRT", "2026-12-16", 41.4)
    http = Rapid(av={"CPRT": "20.7", "ASML": "None", "BRK-B": "22.5"}, yh={"ASML": (24.0, 55.1)})
    out = estimates.run(conn, http, cfg, NOW)
    assert out["ok"] and out["day"] == "2026-12-16"
    assert out["loaded"] == ["ASML", "CPRT", "BRK.B"] and out["blank"] == [] and out["errors"] == []
    got = estimates.latest(cfg, ["CPRT", "ASML", "BRK.B", "NONE"], "2026-12-16", conn=conn)
    assert got["CPRT"] == {
        "day": "2026-12-16",
        "forward_pe": 20.7,
        "forward_eps": 2.0,
        "price": None,
        "price_from": "desk",
        "price_day": "2026-12-16",
        "source": "alphavantage",
        "age_days": 0,
    }
    assert got["ASML"]["source"] == "yhfinance" and got["ASML"]["forward_eps"] == 55.1 and got["ASML"]["price_from"] is None
    assert got["BRK.B"]["forward_pe"] == 22.5 and got["BRK.B"]["forward_eps"] is None
    assert "NONE" not in got
    assert hosts(http).count("yahoo-finance15") == 1


def test_rows_build_history_and_a_rerun_skips_names_done_today(cfg):
    conn = ledger(cfg, [("CPRT", "watch", "2026-12-16", None, None)])
    estimates.run(conn, Rapid(av={"CPRT": "20.7", "BRK.B": "22"}), cfg, NOW)
    again = Rapid(av={"CPRT": "21.0", "BRK.B": "22"})
    assert estimates.run(conn, again, cfg, NOW)["loaded"] == [] and again.calls == []
    estimates.run(conn, Rapid(av={"CPRT": "19.9", "BRK.B": "22"}), cfg, datetime(2026, 12, 18, 1, 50, tzinfo=UTC))
    assert [(r["day"], r["forward_pe"]) for r in estimates.history(cfg, "CPRT", conn=conn)] == [("2026-12-16", 20.7), ("2026-12-17", 19.9)]
    assert estimates.latest(cfg, ["CPRT"], date(2026, 12, 20), conn=conn)["CPRT"]["age_days"] == 3


def test_yh_is_asked_once_a_week_per_name(cfg):
    conn = ledger(cfg, [("ASML", "held", "2026-12-16", None, None)])
    http = Rapid(av={"BRK.B": "22"}, yh={"ASML": (24.0, 55.1)})
    estimates.run(conn, http, cfg, NOW)
    estimates.run(conn, http, cfg, datetime(2026, 12, 18, 1, 50, tzinfo=UTC))
    assert hosts(http).count("yahoo-finance15") == 1


def test_no_figure_anywhere_is_a_blank_row_not_a_pass(cfg):
    conn = ledger(cfg, [("ODD", "watch", "2026-12-16", None, None)])
    out = estimates.run(conn, Rapid(av={"ODD": "-", "BRK.B": "22"}), cfg, NOW)
    assert out["blank"] == ["ODD"] and "No forward figure for ODD" in out["detail"]
    assert "ODD" not in estimates.latest(cfg, ["ODD"], "2026-12-16", conn=conn)


def test_a_refused_key_stops_and_is_not_ok(cfg):
    conn = ledger(cfg, [("CPRT", "watch", "2026-12-16", None, None)])
    out = estimates.run(conn, Rapid(refuse=True), cfg, NOW)
    assert not out["ok"] and "refused the key" in out["stopped"]
    assert len(out["errors"]) == 1


def test_no_key_skips_quietly(cfg, monkeypatch):
    monkeypatch.delenv("RAPIDAPI_KEY")
    conn = ledger(cfg, [])
    out = estimates.run(conn, Rapid(), cfg, NOW)
    assert out["ok"] and "not set" in out["skipped"]


def test_readers_on_a_fresh_desk(cfg):
    assert estimates.latest(cfg, ["CPRT"]) == {} and estimates.history(cfg, "CPRT") == []


def test_job_runs_weekday_evenings_before_av_history(cfg):
    from desk.scheduler import package_jobs

    job = next(j for j in package_jobs(["engine"]) if j.title == "Forward P/E")
    assert job.timing == "50 20 * * 1-5" and not job.heavy
    assert job.command[-3:] == ["-m", "desk.engine", "estimates"]
