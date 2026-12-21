import json

import pytest

from desk.db import connect
from desk.decisions import flightplan
from desk.engine import schema, whatif
from tests.engine.test_fiplan import START, market, plan
from tests.engine.test_preflight import NOW

NUMBERS = {
    "start_date": START,
    "start_usd": 10000,
    "inflation_pct": 3.0,
    "returns_real_pct": {"hist": 6.0, "fcst": 3.0},
    "history_from": "1950-01",
    "gross_pay_usd": 90000,
    "tax_keep_on_raises": 0.7,
    "raise_month": "April",
    "payroll_monthly_usd": 500,
    "savings_redirect": "$100 a month once the savings are full",
    "savings_redirect_usd": 100,
    "savings_redirect_from": "2028-06-30",
}
LEVERS = {"monthly": 400, "raise_pct": 10, "raise_saved_pct": 100, "jump_pct": 100, "jump_date": "2029-07-01"}


def full(**over):
    body = plan(simulation=NUMBERS, new_money={"starts": "2027-01-29", "per_month": 400})
    for s in body["scenarios"]:
        s["levers"] = LEVERS | ({"jump_pct": None, "jump_date": None} if s["key"] != "C" else {})
    return body | over


def test_the_page_gets_everything_its_own_loop_needs():
    out = whatif.build(full(), {"date": "2026-11-04", "value": 12345.0}, market(), "2026-11-05")
    assert out["status"] == "ok" and out["note"] is None and out["missing"] == []
    assert out["start"] == {"date": "2026-11-04", "value": 12345.0, "from": "holdings"} and out["plan_start"] == {"date": START, "value": 10000.0}
    assert (out["target"], out["goal_age"], out["goal_date"]) == (500000.0, 45.0, "2035-01-01")
    assert (out["inflation_pct"], out["block"], out["case"]) == (3.0, 12, "hist")
    assert [(c["key"], c["real_return_pct"]) for c in out["cases"]] == [("hist", 6.0), ("fcst", 3.0)]
    assert out["pay"] == {"gross_year": 90000.0, "keep_on_raises": 0.7, "raise_month": 4}
    assert out["deposits"]["later"] == {"monthly": 100.0, "from": "2028-06-30", "note": "$100 a month once the savings are full"}
    assert (out["deposits"]["monthly"], out["deposits"]["from"], out["deposits"]["payroll_monthly"]) == (400.0, "2027-01-29", 500.0)
    assert [p["key"] for p in out["presets"]] == ["A", "B", "C"] and [p["base"] for p in out["presets"]] == [False, True, False]
    assert out["levers"] == LEVERS | {"jump_pct": None, "jump_date": None} and out["presets"][2]["levers"] == LEVERS
    assert out["presets"][1]["plan_says"]["hist"]["med_age"] == 48.5 and "monthly" not in out["presets"][1]["plan_says"]["hist"]


def test_market_months_are_real_returns_before_any_recentring():
    rows = market()
    got = whatif.build(full(), None, rows, "2026-11-05")["market"]
    assert (got["from"], got["to"], len(got["months"])) == ("1950-01", "2009-12", 720)
    assert got["months"][7] == pytest.approx((1 + rows[7][1]) / 1.03 ** (1 / 12) - 1, abs=6e-6)
    later = whatif.build(full(simulation=NUMBERS | {"history_from": "1960-01"}), None, rows, "2026-11-05")["market"]
    assert later["from"] == "1960-01" and len(later["months"]) == 600


def test_numbers_the_plan_only_has_in_words_are_null_and_named():
    bare = {k: v for k, v in NUMBERS.items() if k not in ("gross_pay_usd", "savings_redirect_usd", "savings_redirect_from")}
    body = full(simulation=bare)
    for s in body["scenarios"]:
        s.pop("levers")
    out = whatif.build(body, None, market(), "2026-11-05")
    assert out["status"] == "ok" and out["pay"]["gross_year"] is None and out["levers"] is None and out["start"]["from"] == "plan"
    assert out["missing"] == ["pay.gross_year", "deposits.later.monthly", "deposits.later.from", "presets.A.levers", "presets.B.levers", "presets.C.levers"]
    assert "pay.gross_year" in out["note"]


@pytest.mark.parametrize(
    ("body", "rows", "note"),
    [
        (None, market(), whatif.fiplan.NO_PLAN),
        (full(simulation={}), market(), whatif.NO_NUMBERS),
        (full(), market(60), whatif.fiplan.NO_HISTORY),
        (full(simulation=NUMBERS | {"start_usd": None}), market(), whatif.fiplan.NO_HOLDINGS),
    ],
)
def test_it_says_what_it_waits_for(body, rows, note):
    out = whatif.build(body, None, rows, "2026-11-05")
    assert out["status"] == "not_ready" and out["note"] == note


def test_the_route_reads_the_stored_balance_and_history(cfg, app_client):
    client = app_client(packages=["engine"])
    assert client.get("/api/engine/what-if").json()["status"] == "not_ready"
    flightplan.save(cfg, full(), now=NOW)
    conn = connect(cfg.desk_db)
    schema.apply(conn)
    held = json.dumps({"balance": {"date": "2026-11-04", "value": 11000.0}})
    with conn:
        for day, total, rf in market():
            conn.executemany(
                "INSERT INTO factors_daily (series, date, value) VALUES (?, ?, ?)", [("mkt_rf_m", day, (total - rf) * 100), ("rf_m", day, rf * 100)]
            )
        conn.execute("INSERT OR REPLACE INTO engine_views VALUES ('fi_plan', '2026-11-04', ?)", (held,))
    conn.close()
    out = client.get("/api/engine/what-if").json()
    assert out["status"] == "ok" and out["start"] == {"date": "2026-11-04", "value": 11000.0, "from": "holdings"} and len(out["market"]["months"]) == 720
