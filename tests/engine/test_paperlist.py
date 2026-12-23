import json
from datetime import UTC, date, datetime, timedelta

import pytest

from desk.db import connect
from desk.decisions import flightplan
from desk.engine import backfill, board, leaderboard, paper_exec, paperlist, schema, scorecard
from desk.engine.lab.data import WORKER_ROLES
from desk.engine.market import trading_day
from tests.engine.test_scorecard import PLAN, TODAY, company, world

SAVED = datetime(2026, 11, 3, 23, 0, tzinfo=UTC)
START = "2026-11-04"
NAMES = ["AAAA", "BBBB", "CCCC", "DDDD"]


def body(**over):
    return {
        "id": "growth-2026-11",
        "name": "Growth picks, Nov 2",
        "family": "growth-companies",
        "rule": "Growing, profitable companies near their highs.",
        "picked": "2026-11-02",
        "hold_months": 36,
        "symbols": [{"symbol": "AAAA", "name": "First Company"}, "BBBB", "CCCC", "DDDD"],
        "gates": [{"symbol": "AAAA", "name": "First Company"}],
        "left_out": "One name is being bought.",
        "tested": {"from": 2011, "to": 2025, "ahead_pts": 1.6, "t": 1.3},
    } | over


def sessions(first: str, n: int) -> list[str]:
    out, d = [], date.fromisoformat(first)
    while len(out) < n:
        if trading_day(d):
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def bars(conn, symbol, days, daily, *, first=100.0):
    with conn:
        conn.executemany(
            "INSERT OR REPLACE INTO price_bars (symbol, date, close, adj_close) VALUES (?, ?, ?, ?)",
            [(symbol, d, 2 * first * (1 + daily) ** i, first * (1 + daily) ** i) for i, d in enumerate(days)],
        )


@pytest.fixture
def desk(cfg):
    conn = connect(cfg.desk_db)
    schema.apply(conn)
    yield conn
    conn.close()


def at(day: str) -> datetime:
    return datetime.fromisoformat(f"{day}T18:00:00-05:00")


# ---- Loading a list ----


@pytest.mark.parametrize(
    ("over", "said"),
    [
        ({"id": "Not A Slug"}, "id must be"),
        ({"name": ""}, "name is missing"),
        ({"symbols": ["AAAA"]}, "2 to 60"),
        ({"symbols": ["AAAA", "aaaa"]}, "names AAAA twice"),
        ({"symbols": ["AAAA", "not a ticker"]}, "not a ticker"),
        ({"symbols": ["AAAA", "IVV"]}, "measured against"),
        ({"hold_months": 0}, "hold_months"),
        ({"picked": "last week"}, "picked must be"),
        ({"tested": {"from": 2011}}, "tested needs"),
        ({"rule": "x" * 401}, "at most 400"),
    ],
)
def test_a_list_that_cannot_be_read_is_refused_in_words(cfg, client, over, said):
    got = client.put("/api/engine/paper-lists", json=body(**over))
    assert got.status_code == 400 and said in got.json()["detail"]
    assert client.get("/api/engine/paper-lists").json() == {"lists": [], "note": paperlist.EMPTY}


def test_a_list_starts_at_the_next_session_and_its_names_are_priced_daily(cfg, desk):
    assert paperlist.save(cfg, body(), now=SAVED) == {"ok": True, "id": "growth-2026-11", "names": 4, "starts": START}
    roles = {r[0]: (r[1], r[2]) for r in desk.execute("SELECT symbol, role, priority FROM market_symbols")}
    assert roles == dict.fromkeys(NAMES, ("paper", 2)) and WORKER_ROLES["paper"] == "universe"
    assert {r["symbol"] for r in backfill.due(desk, SAVED)} == set(NAMES)


def test_names_are_fixed_once_the_list_has_started(cfg, desk):
    paperlist.save(cfg, body(), now=SAVED)
    early = SAVED + timedelta(hours=1)
    assert paperlist.save(cfg, body(symbols=NAMES[:3]), now=early)["names"] == 3
    paperlist.save(cfg, body(), now=early)
    later = at("2026-11-05")
    with pytest.raises(paperlist.ListError, match="its names are fixed"):
        paperlist.save(cfg, body(symbols=NAMES[:3]), now=later)
    assert paperlist.save(cfg, body(name="Growth picks"), now=later)["starts"] == START
    with pytest.raises(paperlist.ListError, match="its record stays"):
        paperlist.remove(cfg, "growth-2026-11", now=later)
    assert [r["name"] for r in paperlist.lists(desk)] == ["Growth picks"]


def test_a_list_can_be_taken_back_before_it_starts(cfg, desk, client):
    paperlist.save(cfg, body(), now=SAVED)
    paperlist.rebuild(desk, 1000.0, now=SAVED)
    row = desk.execute("SELECT * FROM paper_portfolios").fetchone()
    assert (row["started"], row["days"], row["return_pct"], row["excess_pts"], row["status"]) == (START, 0, None, None, "paper")
    assert paperlist.remove(cfg, "growth-2026-11", now=SAVED) == {"ok": True, "removed": "growth-2026-11"}
    assert desk.execute("SELECT count(*) FROM paper_portfolios").fetchone()[0] == 0
    assert client.delete("/api/engine/paper-lists/growth-2026-11").status_code == 404


def test_a_list_cannot_take_the_id_of_another_paper_strategy(cfg, desk):
    with desk:
        desk.execute("INSERT INTO paper_portfolios VALUES ('growth-2026-11', 1, 'Else', '2026-10-01', '2026-10-02', 1, 1, 0, 0, 'paper', '{}')")
    with pytest.raises(paperlist.ListError, match="already uses this id"):
        paperlist.save(cfg, body(), now=SAVED)


# ---- The record ----


def test_equal_parts_are_bought_once_and_held(cfg, desk, client):
    days = sessions(START, 80)
    before = sessions("2026-10-20", 5)
    bars(desk, "IVV", before + days, 0.0005)
    for sym, daily in zip(NAMES, (0.002, 0.001, 0.0, -0.001), strict=True):
        bars(desk, sym, before + days, daily)
    paperlist.save(cfg, body(), now=SAVED)
    paperlist.rebuild(desk, 1000.0, now=at(days[-1]))
    row = desk.execute("SELECT * FROM paper_portfolios").fetchone()
    n = len(days) - 1
    own = (sum((1 + d) ** n for d in (0.002, 0.001, 0.0, -0.001)) / 4 * (1 - paperlist.COST) - 1) * 100
    ref = (1.0005**n - 1) * 100
    assert row["return_pct"] == pytest.approx(own, abs=1e-3) and row["excess_pts"] == pytest.approx(own - ref, abs=1e-3)
    said = json.loads(row["summary"])
    assert (said["kind"], said["ends"], said["names_ahead"], said["waiting"], said["stopped"]) == ("list", "2029-11-04", 2, [], [])
    assert said["gate"]["next_checkpoint"] == {"day": 1096, "on": "2029-11-04"} and said["gate"]["bars"] is False
    assert said["to_prove_pts"] == pytest.approx(1.2816 * said["gate"]["tracking_error_pct"] * 3**0.5, abs=0.1)
    ledger = desk.execute("SELECT date, value FROM paper_ledger_daily ORDER BY date").fetchall()
    assert (len(ledger), ledger[0]["date"], ledger[0]["value"], ledger[-1]["date"]) == (80, START, 1000.0, days[-1])
    pos = {r["symbol"]: r["value"] / r["shares"] for r in desk.execute("SELECT * FROM paper_positions")}
    assert pos["CCCC"] == pytest.approx(200.0, rel=1e-3)
    shown = client.get("/api/engine/paper-lists").json()["lists"][0]
    assert [r["symbol"] for r in shown["rows"]] == NAMES and shown["rows"][0]["name"] == "First Company"
    assert shown["excess_pts"] == row["excess_pts"] and shown["rows"][3]["ahead_pts"] < 0


def test_a_split_or_a_name_that_stops_trading_does_not_break_the_record(cfg, desk):
    days = sessions(START, 40)
    bars(desk, "IVV", days, 0.0)
    for sym in NAMES[:2]:
        bars(desk, sym, days, 0.0)
    bars(desk, "CCCC", days[:10], 0.02)
    paperlist.save(cfg, body(), now=SAVED)
    paperlist.rebuild(desk, 1000.0, now=at(days[11]))
    assert desk.execute("SELECT as_of FROM paper_portfolios").fetchone()[0] == days[-1]
    said = json.loads(desk.execute("SELECT summary FROM paper_portfolios").fetchone()[0])
    assert said["stopped"] == ["CCCC"] and said["waiting"] == ["DDDD"]
    want = ((3 + 1.02**9) / 4 * (1 - paperlist.COST) - 1) * 100
    assert desk.execute("SELECT return_pct FROM paper_portfolios").fetchone()[0] == pytest.approx(want, abs=1e-3)
    bars(desk, "DDDD", days, 0.01)
    paperlist.rebuild(desk, 1000.0, now=at(days[-1]))
    want = ((2 + 1.02**9 + 1.01**39) / 4 * (1 - paperlist.COST) - 1) * 100
    assert desk.execute("SELECT return_pct FROM paper_portfolios").fetchone()[0] == pytest.approx(want, abs=1e-3)


def test_the_record_waits_for_the_slowest_name(cfg, desk):
    days = sessions(START, 6)
    bars(desk, "IVV", days, 0.001)
    for sym in NAMES:
        bars(desk, sym, days[:5] if sym == "BBBB" else days, 0.001)
    paperlist.save(cfg, body(), now=SAVED)
    assert paperlist.rebuild(desk, 1000.0, now=at(days[-1]))[0]["as_of"] == days[4]


def test_the_record_ends_with_the_holding_time(cfg, desk):
    days = sessions(START, 60)
    for sym in ("IVV", *NAMES):
        bars(desk, sym, days, 0.001)
    paperlist.save(cfg, body(hold_months=1), now=SAVED)
    paperlist.rebuild(desk, 1000.0, now=at(days[-1]))
    row = desk.execute("SELECT * FROM paper_portfolios").fetchone()
    assert (row["status"], row["as_of"]) == ("retired", "2026-12-04")
    assert json.loads(row["summary"])["gate"]["next_checkpoint"] is None
    assert desk.execute("SELECT count(*) FROM paper_positions").fetchone()[0] == 0


@pytest.mark.parametrize(("start", "months", "end"), [("2026-11-30", 3, "2027-02-28"), ("2026-12-28", 36, "2029-12-28"), ("2026-12-31", 12, "2027-12-31")])
def test_the_last_day(start, months, end):
    assert paperlist.end_day(start, months) == end


# ---- Beside the other strategies ----


def test_a_list_races_on_the_board_and_never_sends_an_order(cfg, desk):
    days = sessions(START, 30)
    for sym in ("IVV", *NAMES):
        bars(desk, sym, days, 0.001 if sym == "IVV" else 0.002)
    paperlist.save(cfg, body(), now=SAVED)
    paperlist.save(cfg, body(id="growth-2027-03", name="Growth picks, Mar 1"), now=at(days[-1]))
    paperlist.rebuild(desk, 1000.0, now=at(days[-1]))
    assert paper_exec.books(desk, 1000.0) == {}
    built = leaderboard.build(desk, 1000.0, now=at(days[-1]))
    row = next(r for r in built["rows"] if r["id"] == "growth-2026-11")
    assert (row["kind"], row["benchmark"], row["account"], row["checkpoint_day"], row["gate"]["family_size"]) == ("list", "IVV", None, 1096, 2)
    assert row["reward_risk"]["source"] == "sub_ledger" and row["open_positions"] == 4
    live = {r["id"]: r for r in board.paper(desk, now=at(days[-1]))["rows"]}
    assert live["growth-2026-11"]["chip"] == "Too young" and live["growth-2026-11"]["trading_days"] == 29 and live["growth-2026-11"]["ahead_pts"] > 0
    assert live["growth-2027-03"]["ahead_pts"] is None


def test_the_newest_lists_names_are_scored_against_the_seven_gates(cfg, desk):
    world(desk)
    company(desk, "AAAA", items=[("2026-10-20", "2.02")])
    flightplan.save(cfg, PLAN)
    assert "AAAA" not in scorecard.names(cfg)
    paperlist.save(cfg, body(gates=[{"symbol": "AAAA", "name": "First Company"}, "GOODCO", "BIG.B"]), now=SAVED)
    assert scorecard.names(cfg).count("GOODCO") == 1 and scorecard.names(cfg).count("BIG.B") == 1
    rows = {r["symbol"]: r for r in scorecard.build(desk, PLAN, {}, TODAY)["rows"]}
    assert (rows["AAAA"]["source"], rows["AAAA"]["name"], rows["GOODCO"]["source"]) == ("list", "First Company", "plan")
    paperlist.save(cfg, body(id="growth-2027-03", gates=[]), now=SAVED + timedelta(days=90))
    assert "AAAA" not in scorecard.names(cfg)
