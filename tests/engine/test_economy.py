import json
from datetime import UTC, date, datetime, timedelta

import pytest

from desk import jobrun
from desk.db import connect
from desk.engine import economy, schema
from desk.engine.__main__ import run_economy, run_holdings, run_research
from tests.engine.test_preflight import seed

WAITING = f"Waiting for prices and jobs: {economy.LABOR_LIMIT}. The next run asks again."
NOW = datetime(2026, 11, 6, 23, 30, tzinfo=UTC)
LATER = datetime(2026, 12, 4, 13, 50, tzinfo=UTC)
YIELD_HEAD = 'Date,"1 Mo","3 Mo","2 Yr","5 Yr","10 Yr","30 Yr"\n'
FX = (
    '"Series Description","Australian Dollar","Euro-Area Euro"\n"Unit:","Number","Number"\n"Time Period","RXI$US_N.B.AL","RXI$US_N.B.EU"\n'
    "2026-11-05,0.65,1.10\n2026-11-06,ND,ND\n"
)


def months(first: str, last: str) -> list[str]:
    out = [first]
    while out[-1] < last:
        out.append(economy.shift(out[-1], 1))
    return out


def grown(sid: str, m: str) -> float:
    base = {"CUSR0000SA0": 100.0, "CUSR0000SA0L1E": 100.0, "CES0500000003": 20.0, "CES0000000001": 100000.0, "JTS000000000000000JOL": 7000.0}
    return base[sid] * 1.0025 ** (int(m[:4]) * 12 + int(m[5:]) - 1987 * 12)


def saved() -> list[tuple[str, str, float]]:
    return [(name, f"{m}-01", 4.0 if name == "UNRATE" else grown(sid, m)) for sid, name in economy.LABOR.items() for m in months("1987-01", "2026-09")]


class Res:
    def __init__(self, body, status=200):
        self.status_code, self.body = status, body
        self.text = body if isinstance(body, str) else json.dumps(body)

    def json(self):
        if isinstance(self.body, str):
            raise ValueError("not JSON")
        return self.body


class Public:
    def __init__(self, last="2026-10", jobless=lambda m: 4.0, odds=lambda m: 0.12, short=4.0, gaps=()):
        self.last, self.jobless, self.odds, self.short, self.gaps, self.calls, self.down = last, jobless, odds, short, set(gaps), [], set()

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, params))
        if any(word in url for word in self.down):
            return Res("", 503)
        if "treasury.gov" in url:
            year = url.split("csv/")[1][:4]
            if year == "2027":
                return Res("<!doctype html>", 404)
            return Res(YIELD_HEAD + f"11/05/{year},4.1,{self.short},4.0,4.1,4.5,4.8\n11/04/{year},4.1,{self.short},4.0,4.1,4.4,\n")
        if "newyorkfed" in url:
            return Res(
                {
                    "refRates": [
                        {"effectiveDate": "2026-11-05", "percentRate": 4.14, "targetRateFrom": 4.0, "targetRateTo": 4.25},
                        {"effectiveDate": "2005-11-04", "percentRate": 4.0, "targetRateFrom": 4.0},
                    ]
                }
            )
        if "datadownload" in url:
            return Res(FX if params["lastobs"] or params["to"] else "")
        rows = [f"{m}-01,{1 + ((i + 10) % 24) / 24},0.1,{self.odds(m)}" for i, m in enumerate(months("1989-01", self.last))]
        return Res("date,gz_spread,ebp,est_prob\n" + "\n".join(rows))

    def post(self, url, json=None, timeout=None):
        self.calls.append((url, json))
        if "bls.gov" in self.down:
            return Res({"status": "REQUEST_NOT_PROCESSED", "message": ["daily threshold reached"], "Results": {}})
        assert int(json["endyear"]) - int(json["startyear"]) < 10 and len(json["seriesid"]) <= 25
        span = [m for m in months("1987-01", self.last) if json["startyear"] <= m[:4] <= json["endyear"]]
        series = []
        for sid in json["seriesid"]:
            data = [{"year": m[:4], "period": "M13", "value": "9"} for m in span[:1]]
            for m in span:
                v = self.jobless(m) if sid == "LNS14000000" else grown(sid, m)
                data.append({"year": m[:4], "period": f"M{m[5:]}", "value": "-" if m in self.gaps else f"{v:.4f}"})
            series.append({"seriesID": sid, "data": data[::-1]})
        return Res({"status": "REQUEST_SUCCEEDED", "message": [], "Results": {"series": series}})


@pytest.fixture(autouse=True)
def synthetic_history(monkeypatch):
    monkeypatch.setattr(economy, "saved_labor", saved)


@pytest.fixture
def conn(cfg):
    c = connect(cfg.desk_db)
    schema.apply(c)
    yield c
    c.close()


def load(conn, http, now=NOW, **kw):
    return economy.run(conn, http, now=now, sleep=lambda s: None, **kw)


def spans(conn):
    return {r[0]: (r[1], r[2]) for r in conn.execute("SELECT series, min(date), max(date) FROM macro_daily GROUP BY series")}


# ---- Loading ----


def test_first_load_replaces_what_fred_left_and_keeps_the_names(conn):
    with conn:
        conn.executemany(
            "INSERT INTO macro_daily VALUES (?, ?, ?)", [("DGS10", "1999-01-04", 9.9), ("VIXCLS", "2026-01-02", 20.0), ("BAMLH0A0HYM2", "2026-01-02", 3.0)]
        )
        for metric in economy.RETIRED_METRICS:
            conn.execute("INSERT INTO metric_values VALUES (?, 'macro', 'x', 'now', '2026-11-03', 1.0, 'pct', NULL, 'ok', 'x')", (metric,))
    http = Public(gaps=("2025-10",))
    got = load(conn, http)
    assert got == {"ok": True, "loaded": "yields, labor, policy, euro, credit", "badge": "Steady", "missed": "none"}
    have = spans(conn)
    assert "VIXCLS" not in have and "BAMLH0A0HYM2" not in have and have["DGS10"] == ("1990-11-04", "2026-11-05")
    assert have["DEXUSEU"] == ("2026-11-05", "2026-11-05") and have["CPIAUCSL"] == ("1987-01-01", "2026-10-01")
    assert conn.execute("SELECT count(*) FROM metric_values").fetchone()[0] == 0
    assert dict(conn.execute("SELECT date, value FROM macro_daily WHERE series='DFEDTARU'")) == {"2005-11-04": 4.0, "2026-11-05": 4.25}
    assert conn.execute("SELECT count(*) FROM economy_prints").fetchone()[0] == 0
    calls = len(http.calls)
    assert load(conn, http)["loaded"] == "nothing new" and len(http.calls) == calls


def test_no_call_goes_to_fred_or_carries_a_key(conn, monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "synthetic")
    http = Public()
    load(conn, http)
    assert not [c for c in http.calls if "stlouisfed" in c[0] or "synthetic" in json.dumps(c)]


def test_a_top_up_asks_for_little_and_records_new_months(conn):
    load(conn, Public())
    http = Public(last="2026-11", jobless=lambda m: 4.2 if m == "2026-11" else 4.0)
    assert load(conn, http, now=LATER, hours=4)["ok"]
    assert len([c for c in http.calls if "treasury" in c[0]]) == 1 and len([c for c in http.calls if "bls.gov" in c[0]]) == 1
    seen = {(r[0], r[1]): (r[2], r[3]) for r in conn.execute("SELECT * FROM economy_prints")}
    assert seen[("UNRATE", "2026-11-01")] == (4.2, "2026-12-04") and {p for _, p in seen} == {"2026-11-01"}
    new = {r["name"]: r for r in economy.view(conn, "2026-12-04")["changed"]}
    assert new["Unemployment"] == {"name": "Unemployment", "for": "2026-11-01", "value": 4.2, "before": 4.0, "unit": "pct", "seen_on": "2026-12-04"}
    assert new["Inflation, 1 year"]["value"] == pytest.approx(3.04) and new["Jobs added in the month"]["unit"] == "count"
    assert economy.view(conn, "2026-12-30")["changed"] == []


def test_one_source_down_leaves_the_rest_and_the_old_rows(conn):
    with conn:
        conn.execute("INSERT INTO macro_daily VALUES ('DGS10', '1999-01-04', 9.9)")
    http = Public()
    http.down = {"treasury.gov", "bls.gov"}
    got = load(conn, http)
    assert got["ok"] and got["loaded"] == "policy, euro, credit" and got["missed"] == "yields, labor" and got["badge"] == "Steady"
    assert got["detail"] == f"Waiting for Treasury yields and prices and jobs: Treasury 503; {economy.LABOR_LIMIT}. The next run asks again."
    v = json.loads(conn.execute("SELECT body FROM engine_views WHERE name='economy'").fetchone()[0])
    assert spans(conn)["DGS10"] == ("1999-01-04", "1999-01-04") and (v["status"], v["tone"], v["waiting_for"]) == ("ok", "plain", ["the yield curve"])
    assert v["line"] == "None of the 5 gauges that are in is past its line." and v["note"] == f"Not in yet: the yield curve. {got['detail']}"
    http.down = set()
    assert load(conn, http)["loaded"] == "yields, labor" and spans(conn)["DGS10"][0] == "1990-11-04"


def test_a_page_instead_of_a_table_is_an_error_not_an_empty_load(conn, monkeypatch):
    http = Public()
    monkeypatch.setattr(http, "get", lambda url, **k: Res("<!doctype html><p>Sorry</p>"))
    got = load(conn, http)
    assert got["loaded"] == "labor" and got["missed"] == "yields, policy, euro, credit" and "something other than the yield table" in got["detail"]


def test_new_year_before_the_new_table_exists(conn):
    load(conn, Public())
    http = Public()
    got = load(conn, http, now=datetime(2027, 1, 1, 14, 0, tzinfo=UTC))
    assert "yields" in got["loaded"] and [c[0].split("csv/")[1][:4] for c in http.calls if "treasury" in c[0]] == ["2026", "2027"]


def test_labor_history_ships_with_the_desk_so_one_ask_is_enough(conn):
    with conn:
        conn.executemany("INSERT INTO macro_daily VALUES ('CPIAUCSL', ?, 9.9)", [("2000-01-01",), ("1986-01-01",)])
    http = Public()
    http.down = {"bls.gov"}
    got = load(conn, http)
    asks = [c for c in http.calls if "bls.gov" in c[0]]
    assert len(asks) == 1 and asks[0][1]["startyear"] == "2017" and asks[0][1]["endyear"] == "2026"
    assert got == {"ok": True, "loaded": "yields, policy, euro, credit", "badge": "Steady", "missed": "labor", "detail": WAITING}
    v = economy.view(conn, "2026-11-06")
    assert v["status"] == "ok" and v["waiting_for"] == [] and {"jobs", "payrolls", "inflation"} <= {r["key"] for r in v["rows"]}
    assert spans(conn)["CPIAUCSL"] == ("1987-01-01", "2026-09-01")
    http.down = set()
    assert load(conn, http)["loaded"] == "labor" and spans(conn)["CPIAUCSL"] == ("1987-01-01", "2026-10-01")
    assert conn.execute("SELECT count(*) FROM economy_prints").fetchone()[0] == 0 and len([c for c in http.calls if "bls.gov" in c[0]]) == 2


def test_the_days_free_asks_running_out_waits_and_then_fails_after_three_days(conn):
    http = Public()
    http.down = {"bls.gov"}
    assert load(conn, http)["ok"]
    again = load(conn, http, now=NOW + timedelta(hours=1), hours=4)
    assert again["ok"] and again["loaded"] == "nothing new" and again["detail"] == WAITING
    late = load(conn, http, now=NOW + timedelta(days=4))
    assert not late["ok"] and late["error"] == f"No new prices and jobs for more than 3 days: {economy.LABOR_LIMIT}." and "detail" not in late
    http.down = set()
    fixed = load(conn, http, now=NOW + timedelta(days=4, hours=1))
    assert fixed["ok"] and fixed["loaded"] == "labor" and "detail" not in fixed


def test_too_few_gauges_is_not_ready_and_the_note_says_what_it_waits_for(conn, monkeypatch):
    monkeypatch.setattr(economy, "saved_labor", list)
    http = Public()
    http.down = {"bls.gov", "feds-notes"}
    got = load(conn, http)
    v = json.loads(conn.execute("SELECT body FROM engine_views WHERE name='economy'").fetchone()[0])
    assert v["status"] == "not_ready" and v["badge"] is None and v["rows"] == [] and v["note"] == got["detail"]


def test_known_gauges_show_when_labor_is_missing(conn, monkeypatch):
    monkeypatch.setattr(economy, "saved_labor", lambda: [r for r in saved() if r[0] == "CPIAUCSL"])
    http = Public(odds=lambda m: 0.35)
    http.down = {"bls.gov"}
    load(conn, http)
    v = json.loads(conn.execute("SELECT body FROM engine_views WHERE name='economy'").fetchone()[0])
    assert (v["status"], v["badge"], v["tone"], v["recession_odds_pct"]) == ("ok", "Watch", "watch", 35)
    assert {r["key"] for r in v["rows"]} == {"recession_odds", "policy_rate", "y10", "curve", "inflation", "credit"}
    assert v["waiting_for"] == ["unemployment", "jobs added"] and v["line"] == "Past its line: Recession odds, read from 4 of 6 gauges."
    assert v["note"] == f"Not in yet: unemployment and jobs added. {WAITING}"


def test_the_saved_history_is_real_labor_data_in_order():
    body = json.loads(economy.LABOR_SAVED.read_text())
    assert set(body["series"]) == set(economy.LABOR.values()) and date.fromisoformat(body["retrieved"]) and "Labor Statistics" in body["source"]
    for name, s in body["series"].items():
        known = [v for v in s["values"] if v is not None]
        last = economy.shift(s["from"], len(s["values"]) - 1)
        assert last >= "2026-10" and len(s["values"]) - len(known) <= 1 and min(known) > 0, name
    assert all(3 <= v <= 15 for v in body["series"]["UNRATE"]["values"] if v is not None)


def test_a_source_that_worked_before_gets_three_days_from_its_last_good_load(conn):
    http = Public()
    load(conn, http)
    http.down = {"bls.gov"}
    assert load(conn, http, now=NOW + timedelta(days=2))["ok"]
    got = load(conn, http, now=NOW + timedelta(days=3, hours=1))
    assert not got["ok"] and got["badge"] == "Steady" and got["error"].startswith("No new prices and jobs for more than 3 days")


def test_nothing_answering_fails_at_once_with_the_reason_in_the_result_line(conn):
    http = Public()
    http.down = {"treasury.gov", "bls.gov", "newyorkfed", "federalreserve"}
    got = load(conn, http)
    assert not got["ok"] and "Treasury 503" in got["error"]
    said = jobrun.last_words(json.dumps(got))
    assert said["error"].startswith("Waiting for Treasury yields, prices and jobs") and "missed: yields, labor, policy, euro, credit" in said["said"]


# ---- Reading ----


def test_view_has_the_agreed_shape(conn):
    load(conn, Public())
    v = economy.view(conn, "2026-11-06")
    assert {"status", "note", "as_of", "badge", "tone", "recession_odds_pct", "line", "rows"} <= set(v) == set(economy.EMPTY)
    assert (v["status"], v["badge"], v["tone"], v["recession_odds_pct"], v["as_of"]) == ("ok", "Steady", "good", 12, "2026-11-05")
    assert v["note"] == "None of the 6 gauges is past its line."
    rows = {r["key"]: r for r in v["rows"]}
    assert set(rows) == {"recession_odds", "policy_rate", "y10", "curve", "inflation", "core_inflation", "pay", "jobs", "payrolls", "credit"}
    for r in rows.values():
        assert {"key", "name", "value", "unit", "as_of", "line"} <= set(r) and r["line"].endswith(".") and r["unit"] in {"pct", "pts", "count"}
        date.fromisoformat(r["as_of"])
    assert rows["policy_rate"]["line"].startswith("The Fed's target range is 4.00% to 4.25%") and rows["curve"]["value"] == 0.5
    assert [r["name"] for r in v["next"]] == ["Jobs report", "Inflation report", "Fed rate decision"]
    json.dumps(v)


@pytest.mark.parametrize(
    ("http", "badge", "off"),
    [
        (Public(short=5.0), "Watch", "10-year minus 3-month"),
        (Public(odds=lambda m: 0.35), "Watch", "Recession odds"),
        (Public(odds=lambda m: 0.55), "Stress", "Recession odds"),
        (Public(jobless=lambda m: 4.4 if m >= "2026-08" else 4.0), "Watch", "Unemployment"),
        (Public(jobless=lambda m: 4.6 if m >= "2026-08" else 4.0), "Stress", "Unemployment"),
    ],
)
def test_badge_moves_when_a_gauge_crosses_its_line(conn, http, badge, off):
    load(conn, http)
    v = economy.view(conn, "2026-11-06")
    assert (v["badge"], v["tone"], v["note"]) == (badge, "watch", f"Past its line: {off}.")


def test_judge_needs_two_stress_gauges_unless_jobs_or_odds_say_so():
    assert economy.judge({"credit": 2}) == "Watch" and economy.judge({"credit": 2, "jobs": 2}) == "Stress"
    assert economy.judge({"jobs": 2}) == "Stress" and economy.judge({"recession_odds": 2}) == "Stress" and economy.judge({"curve": 0}) == "Steady"


def test_missing_months_do_not_break_the_yearly_or_the_jobs_gauge(conn, monkeypatch):
    monkeypatch.setattr(economy, "saved_labor", lambda: [r for r in saved() if r[1] != "2025-10-01"])
    load(conn, Public(last="2026-10", gaps=("2025-10",)))
    b = economy.book(conn, "2026-11-06")
    assert economy.yearly(b, "CPIAUCSL", "2026-10")[0] == "2026-09" and economy.sahm(b, "2026-10") == 0
    assert economy.sahm(b, "2025-10") == 0


def test_past_months_use_only_what_was_out_and_count_spells(conn):
    load(conn, Public(odds=lambda m: 0.6 if "2008-01" <= m <= "2008-12" else 0.1))
    with conn:
        for m in months("1989-01", "2026-09"):
            down = "2008-02" <= m <= "2009-01"
            conn.executemany("INSERT INTO factors_daily VALUES (?, ?, ?)", [("mkt_rf_m", f"{m}-01", -3.0 if down else 1.0), ("rf_m", f"{m}-01", 0.1)])
    v = economy.view(conn, "2026-11-06")
    stress = v["record"]["badges"]["Stress"]
    assert stress["months"] == 12 and stress["spells"] == 1 and stress["higher_pct"] < v["record"]["all"]["higher_pct"]
    assert v["line"].startswith("US stocks were higher a year later after ")


def test_release_dates_are_real_dates_in_order():
    for name, (url, days) in economy.RELEASES.items():
        got = [date.fromisoformat(d) for d in days.split()]
        assert got == sorted(got) and all(d.weekday() < 5 for d in got) and url.startswith("https://www."), name
    assert economy.ahead("2028-01-01") == []


# ---- Job and route ----


def test_job_route_and_filtered_series(cfg, mirror, app_client, monkeypatch):
    client = app_client(packages=["engine"])
    assert client.get("/api/engine/economy").json()["status"] == "not_ready"
    seed(mirror)
    run_holdings(cfg)
    monkeypatch.setattr(economy, "GAP", 0)
    dry = Public()
    dry.down = {"bls.gov", "treasury.gov"}
    night = run_research(cfg, dry)
    assert night["ok"] and night["detail"].startswith("Waiting for Treasury yields and prices and jobs")
    early = client.get("/api/engine/economy").json()
    assert early["status"] == "ok" and early["waiting_for"] == ["the yield curve"] and early["note"].endswith(night["detail"])
    assert run_economy(cfg, Public())["loaded"] == "yields, labor"
    body = client.get("/api/engine/economy").json()
    assert body["status"] == "ok" and body["badge"] == "Steady"
    some = client.get("/api/engine/macro", params={"series": "dgs10, UNRATE", "start": "2026-01-01"}).json()["series"]
    assert set(some) == {"DGS10", "UNRATE"} and some["DGS10"][-1] == {"date": "2026-11-05", "value": 4.5}
