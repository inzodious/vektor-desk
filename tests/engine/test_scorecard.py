from datetime import date, timedelta

import pytest

from desk.db import connect
from desk.decisions import flightplan
from desk.engine import estimates, research, schema, scorecard
from tests.engine.test_preflight import NOW

TODAY = "2026-11-04"
YEARS = [f"{y}-12-31" for y in range(2020, 2026)]
GATES = [{"n": n, "short": f"Gate {n} in short", "rule": f"Gate {n} rule"} for n in range(1, 8)]
PLAN = {
    "plan": "Synthetic flight plan",
    "written": "2026-11-01",
    "disclosure": "Invented disclosure line.",
    "gates": GATES,
    "watchlist": [
        {"symbol": "GOODCO", "name": "Good Company", "status": "passes"},
        {"symbol": "DEBTCO", "name": "Debt Company", "status": "watch"},
        {"symbol": "SPLTCO", "name": "Split Company", "status": "watch"},
        {"symbol": "NEWCO", "name": "New Company", "status": "watch"},
        {"symbol": "FORCO", "name": "Foreign Company", "status": "held"},
    ],
    "berkshire": {"symbol": "BIG.B", "cap_pct": 6},
}
FORWARD = {s: {"day": "2026-11-03", "forward_pe": 20.0, "age_days": 1} for s in ("GOODCO", "DEBTCO", "SPLTCO", "NEWCO")}


@pytest.fixture
def desk(cfg):
    conn = connect(cfg.desk_db)
    schema.apply(conn)
    conn.executescript(estimates.SCHEMA)
    yield conn
    conn.close()


def company(conn, symbol, *, years=YEARS, debt=None, shares=None, price_to_earnings=25.0, tax=True, da=True, items=()):
    debt = debt or {"long_term_debt": 300.0}
    rows, prices = [], []
    for i, end in enumerate(years):
        start = f"{int(end[:4]) - 1}-12-31"
        filed = (date.fromisoformat(end) + timedelta(days=45)).isoformat()
        revenue = 1000.0 * 1.1**i
        net = revenue * 0.22
        count = shares[i] if shares else 100.0 * 0.99**i
        flows = {"revenue": revenue, "operating_income": revenue * 0.3, "net_income": net, "operating_cash_flow": net + revenue * 0.05, "capex": revenue * 0.04}
        if tax:
            flows["income_tax"] = net / 3
        if da:
            flows["depreciation_amortization"] = revenue * 0.05
        rows += [(symbol, c, start, end, int(end[:4]), "FY", "10-K", filed, v, "USD") for c, v in flows.items()]
        rows += [(symbol, c, None, end, int(end[:4]), "FY", "10-K", filed, v, "USD") for c, v in ({"equity": 1200.0, "cash": 200.0} | debt).items()]
        cover = (date.fromisoformat(end) + timedelta(days=40)).isoformat()
        rows.append((symbol, "shares_outstanding", None, cover, int(end[:4]), "FY", "10-K", filed, count, "shares"))
        prices += [(symbol, day, price_to_earnings * net / count, None, "test") for day in (end, cover)]
    prices.append((symbol, TODAY, prices[-1][2], None, "test"))
    filings = [
        (f"{symbol}-{n}", symbol, 1, "8-K", day, None, "Current report", f"https://example.test/{symbol}/{n}", found) for n, (day, found) in enumerate(items)
    ]
    with conn:
        conn.executemany("INSERT INTO fundamentals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
        conn.executemany("INSERT OR REPLACE INTO prices_daily VALUES (?, ?, ?, ?, ?)", prices)
        conn.executemany(
            "INSERT INTO filings (accession, symbol, cik, form, filed, report_date, description, url, items) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", filings
        )


def world(conn):
    company(conn, "GOODCO", items=[("2026-10-20", "2.02,9.01")])
    company(conn, "DEBTCO", debt={"long_term_debt_noncurrent": 3000.0, "debt_current": 500.0}, items=[("2026-10-20", "2.02,9.01")])
    company(conn, "SPLTCO", shares=[100.0, 99.0, 98.0, 194.0, 192.0, 190.0], items=[("2026-10-20", "5.02,9.01"), ("2026-05-01", "4.01")])
    company(conn, "NEWCO", years=YEARS[-3:], items=[("2026-10-20", "8.01")])
    with conn:
        conn.execute("INSERT INTO lookthrough VALUES (?, 'GOODCO', 'Good Company', 1.2, 0.0, '{}')", (TODAY,))
        conn.execute("INSERT INTO lookthrough VALUES (?, 'FORCO', 'Foreign Company', 9.5, 5.5, '{}')", (TODAY,))


def rows_by(view):
    return {r["symbol"]: r for r in view["rows"]}


def lamps(row):
    return {g["n"]: g["status"] for g in row["gates"]}


# ---- The seven gates ----


def test_a_company_that_clears_every_gate_passes_today_and_ranks_first(desk):
    world(desk)
    view = scorecard.build(desk, PLAN, FORWARD, TODAY)
    assert (
        view["status"] == "ok"
        and view["disclosure"] == "Invented disclosure line."
        and view["gates"][4] == {"n": 5, "short": "Gate 5 in short", "rule": "Gate 5 rule"}
    )
    assert [r["symbol"] for r in view["rows"]] == ["GOODCO", "SPLTCO", "DEBTCO", "NEWCO", "FORCO"] and [r["rank"] for r in view["rows"]] == [1, 2, 3, 4, 5]
    good = rows_by(view)["GOODCO"]
    assert good["passes_today"] is True and good["verdict"] == "Passes today" and (good["passed"], good["of"]) == (7, 7)
    assert good["source"] == "plan" and good["plan_status"] == "passes" and good["held"] is False and good["fiscal_year_end"] == "2025-12-31"
    one, two, three, four, five, six, seven = good["gates"]
    assert one["line"] == "Return on capital averaged 20.1% over 5 years, lowest year 16.5%." and one["detail"]["years"][0]["tax_rate_pct"] == 25.0
    assert two["value"] == 0.18 and two["line"] == "Net debt is 0.2 times EBITDA."
    assert three["line"] == "Revenue +10.0% and net income +10.0% a year over 4 years."
    assert four["line"] == "Share count down 4.9% over 5 years." and four["detail"]["notes"] == []
    assert five["status"] == "pass" and five["line"] == "Trailing P/E 25.0 against a 25.0 five-year average." and five["value"] == 25.0
    detail = five["detail"]
    assert (detail["average_pe_kind"], detail["forward_pe"], detail["trailing_pe_now"], detail["median_pe"]) == ("trailing", 20.0, 25.0, 25.0)
    assert detail["years"][-1]["priced"] == "2026-02-09" and detail["shares_day"] == "2026-02-09" and detail["profit_year"] == "2025-12-31"
    assert any("fiscal year to Dec 31, 2025" in n for n in detail["notes"])
    assert six["line"] == "No auditor, restatement or leadership filing in the last 120 days."
    assert seven["value"] == 1.2 and seven["detail"]["as_of"] == TODAY
    assert view["counts"] == {"names": 5, "scored": 3, "passing": 1, "flagged": 1, "no_data": 2}
    assert view["headline"] == "1 of 3 fully scored pass today · 1 flagged · 2 short on data"
    assert good["scored"] == 7 and good["plan_says"] is None
    new = rows_by(view)["NEWCO"]
    assert new["scored"] < 7 and new["plan_says"] == "Plan says watch"
    assert scorecard.headline({"names": 2, "scored": 0, "passing": 0, "flagged": 1, "no_data": 2}) == "None fully scored yet · 1 flagged · 2 short on data"


def test_heavy_debt_fails_the_return_and_debt_gates_and_the_verdict_names_them(desk):
    world(desk)
    row = rows_by(scorecard.build(desk, PLAN, FORWARD, TODAY))["DEBTCO"]
    assert lamps(row) == {1: "fail", 2: "fail", 3: "pass", 4: "pass", 5: "pass", 6: "pass", 7: "pass"}
    assert row["verdict"] == "Fails gates 1 and 2" and row["passes_today"] is False and row["passed"] == 5
    assert row["gates"][1]["line"] == "Net debt is 5.9 times EBITDA." and row["gates"][1]["detail"]["debt"] == 3500.0


def test_a_share_split_is_not_read_as_new_shares(desk):
    world(desk)
    four = rows_by(scorecard.build(desk, PLAN, FORWARD, TODAY))["SPLTCO"]["gates"][3]
    assert four["status"] == "pass" and four["value"] == -5.0
    assert four["detail"]["notes"] == ["The 2.0x jump in shares in the year to 2023-12-31 is read as a 2-for-1 split."]


def test_missing_data_reads_no_data_and_never_pass(desk):
    world(desk)
    rows = rows_by(scorecard.build(desk, PLAN, {}, TODAY))
    new, foreign = rows["NEWCO"], rows["FORCO"]
    assert lamps(new) == {1: "no_data", 2: "pass", 3: "no_data", 4: "no_data", 5: "pass", 6: "pass", 7: "pass"}
    assert (
        new["verdict"] == "No data on gates 1, 3 and 4"
        and new["gates"][0]["line"] == "Only 3 of 5 years have operating income, equity and debt in the filings."
    )
    assert lamps(foreign) == {1: "no_data", 2: "no_data", 3: "no_data", 4: "no_data", 5: "no_data", 6: "no_data", 7: "fail"}
    assert foreign["verdict"] == "Fails gate 7" and foreign["gates"][6]["line"] == "4.0% of what you hold is already this company through the funds."
    stale = {"GOODCO": {"day": "2026-10-20", "forward_pe": 20.0, "age_days": 15}}
    kept = rows_by(scorecard.build(desk, PLAN, stale, TODAY))["GOODCO"]
    assert kept["verdict"] == "Passes today" and kept["gates"][4]["detail"]["forward_pe"] is None
    with desk:
        desk.execute("DELETE FROM prices_daily WHERE symbol='GOODCO' AND date=?", (TODAY,))
    five = rows_by(scorecard.build(desk, PLAN, FORWARD, TODAY))["GOODCO"]["gates"][4]
    assert five["status"] == "no_data"
    assert five["line"] == "Missing: today's trailing P/E and free cash flow against price (no share price in the last ten days)."


def test_the_price_gate_fails_only_when_both_measures_are_worse_than_their_own_average(desk):
    world(desk)

    def five():
        return rows_by(scorecard.build(desk, PLAN, FORWARD, TODAY))["GOODCO"]["gates"][4]

    with desk:
        desk.execute("UPDATE prices_daily SET close = close * 0.9 WHERE symbol='GOODCO' AND date=?", (TODAY,))
    cheap = five()
    assert cheap["status"] == "pass" and cheap["line"] == "Trailing P/E 22.5 against a 25.0 five-year average."
    with desk:
        desk.execute("UPDATE prices_daily SET close = close * 2 WHERE symbol='GOODCO' AND date=?", (TODAY,))
    dear = five()
    assert dear["status"] == "fail" and dear["value"] == 45.0
    assert dear["line"] == "Trailing P/E 45.0 is above its 25.0 average and the free-cash-flow yield 2.3% is below its 4.2%."
    assert dear["detail"]["forward_pe"] == 20.0
    with desk:
        desk.execute("UPDATE fundamentals SET value = value * 3 WHERE symbol='GOODCO' AND concept='operating_cash_flow' AND period_end=?", (YEARS[-1],))
    rich = five()
    assert rich["status"] == "pass" and rich["line"] == "Free-cash-flow yield 7.8% against a 6.1% average."


def test_a_split_between_the_year_end_and_the_share_count_does_not_double_the_multiple(desk):
    company(desk, "TWOFORCO", shares=[100.0, 99.0, 98.0, 194.0, 192.0, 190.0])
    with desk:
        desk.execute("UPDATE prices_daily SET close = close * 2 WHERE symbol='TWOFORCO' AND date=?", (YEARS[3],))
    five = scorecard.score(desk, {"symbol": "TWOFORCO"}, scorecard.LIMITS, None, TODAY, set())["gates"][4]
    assert [r["trailing_pe"] for r in five["detail"]["years"]] == [25.0] * 5 and five["detail"]["years"][2]["priced"] == "2024-02-09"
    assert five["status"] == "pass" and five["detail"]["average_pe"] == 25.0
    with desk:
        newer = ("TWOFORCO", "shares_outstanding", None, "2026-10-20", 2026, "Q3", "10-Q", "2026-10-25", 380.0, "shares")
        desk.execute("INSERT INTO fundamentals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", newer)
        desk.execute("UPDATE prices_daily SET close = close / 2 WHERE symbol='TWOFORCO' AND date=?", (TODAY,))
    again = scorecard.score(desk, {"symbol": "TWOFORCO"}, scorecard.LIMITS, None, TODAY, set())["gates"][4]
    assert again["detail"]["trailing_pe_now"] == 25.0 and again["detail"]["shares_day"] == "2026-10-20" and again["status"] == "pass"


def test_the_price_note_names_the_day_each_year_was_really_priced(desk):
    company(desk, "SOFTCO")
    company(desk, "EUROCO")
    with desk:
        desk.execute("DELETE FROM fundamentals WHERE symbol='EUROCO' AND concept='shares_outstanding'")
        counts = [("EUROCO", "shares_outstanding", None, y, int(y[:4]), "FY", "20-F", y, 100.0, "shares") for y in YEARS]
        desk.executemany("INSERT INTO fundamentals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", counts)

    def price(symbol):
        return scorecard.score(desk, {"symbol": symbol}, scorecard.LIMITS, None, TODAY, set())["gates"][4]["detail"]

    assert "a few weeks after the fiscal year end" in price("SOFTCO")["notes"][0]
    euro = price("EUROCO")
    assert [r["priced"] for r in euro["years"]] == [r["year"] for r in euro["years"]]
    assert "the last day of the fiscal year, so" in euro["notes"][0] and "weeks" not in euro["notes"][0]
    with desk:
        desk.execute("DELETE FROM fundamentals WHERE symbol='SOFTCO' AND concept='shares_outstanding' AND period_end > '2025-01-01'")
        desk.execute("INSERT INTO fundamentals VALUES ('SOFTCO', 'shares_outstanding', NULL, ?, 2025, 'FY', '10-K', ?, 95.0, 'shares')", (YEARS[-1], YEARS[-1]))
    assert "the last day of the fiscal year or a few weeks after the fiscal year end" in price("SOFTCO")["notes"][0]


def test_purchases_of_intangible_assets_count_as_capital_spending_and_the_note_says_so(desk):
    company(desk, "SOFTCO")
    plain = scorecard.score(desk, {"symbol": "SOFTCO"}, scorecard.LIMITS, None, TODAY, set())["gates"][4]["detail"]
    with desk:
        desk.execute(
            "INSERT INTO fundamentals SELECT symbol, 'capex_intangibles', start, period_end, fy, fp, form, filed, value, unit FROM fundamentals "
            "WHERE symbol='SOFTCO' AND concept='capex'"
        )
    counted = scorecard.score(desk, {"symbol": "SOFTCO"}, scorecard.LIMITS, None, TODAY, set())["gates"][4]["detail"]
    assert counted["average_fcf_yield_pct"] < plain["average_fcf_yield_pct"] and scorecard.INTANGIBLES_NOTE not in plain["notes"]
    assert counted["notes"][-1] == "Capital spending includes purchases of intangible assets, such as capitalised software."


def test_no_tax_or_depreciation_figure_is_said_and_never_flatters(desk):
    company(desk, "PLAINCO", tax=False, da=False)
    company(desk, "OWESCO", debt={"long_term_debt": 1700.0}, da=False)
    plan = PLAN | {"watchlist": [{"symbol": "PLAINCO"}, {"symbol": "OWESCO"}]}
    rows = rows_by(scorecard.build(desk, plan, {}, TODAY))
    one = rows["PLAINCO"]["gates"][0]
    assert one["detail"]["years"][0]["tax_rate_pct"] == 21.0 and "No tax figure for 5 of 5 years, so a flat 21% was used there." in one["detail"]["notes"]
    assert rows["PLAINCO"]["gates"][1]["line"] == "Net debt is 0.2 times operating income (no depreciation figure, so this overstates it)."
    owes = rows["OWESCO"]["gates"][1]
    assert owes["status"] == "no_data" and owes["value"] == 3.1


def test_negative_capital_reads_no_data_in_plain_words(desk):
    company(desk, "BUYBCO", debt={"long_term_debt": 300.0})
    with desk:
        desk.execute("UPDATE fundamentals SET value = -900.0 WHERE symbol='BUYBCO' AND concept='equity' AND period_end >= '2024-12-31'")
    one = rows_by(scorecard.build(desk, PLAN | {"watchlist": [{"symbol": "BUYBCO"}]}, {}, TODAY))["BUYBCO"]["gates"][0]
    assert one["status"] == "no_data" and one["line"] == (
        "In 1 of 5 years the company's equity plus debt is zero or less, usually because it bought back more stock than it had equity. "
        "A return on nothing cannot be stated, so this reads no data, not a pass."
    )


def test_limits_can_be_set_in_the_plan(desk):
    world(desk)
    strict = PLAN | {"gates": [GATES[0] | {"params": {"roic_avg_pct": 30}}, *GATES[1:]]}
    view = scorecard.build(desk, strict, FORWARD, TODAY)
    assert view["limits"]["roic_avg_pct"] == 30.0 and rows_by(view)["GOODCO"]["verdict"] == "Fails gate 1"
    assert scorecard.build(desk, None, FORWARD, TODAY)["note"] == scorecard.NO_PLAN
    assert scorecard.build(desk, PLAN | {"watchlist": []}, FORWARD, TODAY)["note"] == scorecard.NO_NAMES


# ---- Flags are his call ----


def test_a_flagged_filing_blocks_passes_today_until_he_clears_it(cfg, desk, app_client, monkeypatch):
    monkeypatch.setattr(scorecard, "et_day", lambda now=None: TODAY)
    world(desk)
    flightplan.save(cfg, PLAN, now=NOW)
    with desk:
        desk.executemany(
            "INSERT INTO forward_estimates (symbol, day, forward_pe, source, fetched_at) VALUES (?, '2026-11-03', 20.0, 'test', 'x')", [(s,) for s in FORWARD]
        )
    assert scorecard.run(desk, cfg, now=NOW) == {"ok": True, "names": 5, "passing": 1, "note": None}
    client = app_client(packages=["engine"])
    row = rows_by(client.get("/api/engine/gates").json())["SPLTCO"]
    six = row["gates"][5]
    assert row["verdict"] == "Flagged, your call" and row["passes_today"] is False and six["status"] == "flagged"
    assert six["line"] == "Flagged, your call: an officer or director change filed on 2026-10-20."
    assert [(f["accession"], f["items"], f["cleared"]) for f in six["detail"]["flags"]] == [("SPLTCO-0", ["5.02"], False)]
    assert client.post("/api/engine/gates/flag", json={"accession": "nope"}).status_code == 400
    assert client.post("/api/engine/gates/flag", json={"accession": "SPLTCO-0"}).json() == {"accession": "SPLTCO-0", "symbol": "SPLTCO", "cleared": True}
    row = rows_by(client.get("/api/engine/gates").json())["SPLTCO"]
    assert row["passes_today"] is True and row["gates"][5]["line"] == "1 flagged filing, all cleared by you."
    client.post("/api/engine/gates/flag", json={"accession": "SPLTCO-0", "cleared": False})
    assert rows_by(client.get("/api/engine/gates").json())["SPLTCO"]["verdict"] == "Flagged, your call"


# ---- Filings that say less than the gates ask ----


def test_an_auditor_change_or_withdrawn_statements_fail_gate_six_and_a_leadership_change_only_flags(desk):
    company(desk, "AUDITCO", items=[("2026-10-01", "4.01,9.01"), ("2026-09-15", "5.02")])
    company(desk, "LEADCO", items=[("2026-09-15", "5.02")])
    company(desk, "WITHCO", items=[("2026-10-10", "4.02"), ("2026-10-01", "4.01")])
    audit, lead, both = (scorecard.score(desk, {"symbol": s}, scorecard.LIMITS, None, TODAY, set()) for s in ("AUDITCO", "LEADCO", "WITHCO"))
    six = audit["gates"][5]
    assert six["status"] == "fail" and six["line"] == "A change of auditor filed on 2026-10-01." and audit["verdict"] == "Fails gate 6"
    assert [(f["items"], f["fails"]) for f in six["detail"]["flags"]] == [(["4.01"], True), (["5.02"], False)]
    assert lead["gates"][5]["status"] == "flagged" and lead["gates"][5]["line"] == "Flagged, your call: an officer or director change filed on 2026-09-15."
    assert both["gates"][5]["line"] == "A change of auditor and earlier statements withdrawn filed on 2026-10-10."
    with desk:
        desk.execute("INSERT INTO gate_flags (accession, symbol, cleared_at) VALUES ('AUDITCO-0', 'AUDITCO', 'x')")
    after = scorecard.score(desk, {"symbol": "AUDITCO"}, scorecard.LIMITS, None, TODAY, set())["gates"][5]
    assert after["status"] == "flagged" and after["detail"]["flags"][0]["cleared"] is True


def test_a_year_with_no_debt_line_reads_as_no_debt_unless_real_interest_was_paid(desk):
    company(desk, "FREECO", debt={"cash": 200.0})
    row = scorecard.score(desk, {"symbol": "FREECO"}, scorecard.LIMITS, FORWARD["GOODCO"], TODAY, set())
    one, two = row["gates"][0], row["gates"][1]
    assert one["status"] == "pass" and scorecard.NO_DEBT_NOTE in one["detail"]["notes"]
    assert two["line"] == "More cash than debt." and two["detail"]["debt"] == 0.0 and scorecard.NO_DEBT_NOTE in two["detail"]["notes"]
    with desk:
        desk.executemany(
            "INSERT INTO fundamentals VALUES ('FREECO', 'interest_expense', ?, ?, ?, 'FY', '10-K', ?, 40.0, 'USD')",
            [(f"{int(y[:4]) - 1}-12-31", y, int(y[:4]), y) for y in YEARS],
        )
    row = scorecard.score(desk, {"symbol": "FREECO"}, scorecard.LIMITS, FORWARD["GOODCO"], TODAY, set())
    assert row["gates"][0]["line"] == "Only 0 of 5 years have operating income, equity and debt in the filings."
    assert row["gates"][1]["line"] == "The latest annual filing gives no debt figure the desk can read."
    with desk:
        desk.execute("INSERT INTO fundamentals VALUES ('FREECO', 'debt_stand_in', NULL, ?, 2025, 'FY', '10-K', ?, 900.0, 'USD')", (YEARS[-1], YEARS[-1]))
    assert scorecard.score(desk, {"symbol": "FREECO"}, scorecard.LIMITS, None, TODAY, set())["gates"][1]["detail"]["debt"] == 900.0
    good = scorecard.score(desk, {"symbol": "GOODCO"}, scorecard.LIMITS, None, TODAY, set())
    assert scorecard.NO_DEBT_NOTE not in good["gates"][0]["detail"].get("notes", [])


def test_with_no_operating_income_line_pre_tax_income_plus_interest_stands_in(desk):
    company(desk, "PLAINCO")
    with desk:
        desk.execute("UPDATE fundamentals SET concept='pretax_income', value=value * 28 / 30 WHERE symbol='PLAINCO' AND concept='operating_income'")
        desk.execute(
            "INSERT INTO fundamentals SELECT symbol, 'interest_expense', start, period_end, fy, fp, form, filed, value / 14, unit"
            " FROM fundamentals WHERE symbol='PLAINCO' AND concept='pretax_income'"
        )
    one, two = scorecard.score(desk, {"symbol": "PLAINCO"}, scorecard.LIMITS, FORWARD["GOODCO"], TODAY, set())["gates"][:2]
    assert one["line"] == "Return on capital averaged 20.1% over 5 years, lowest year 16.5%." and scorecard.PRETAX_NOTE in one["detail"]["notes"]
    assert two["line"] == "Net debt is 0.2 times EBITDA." and scorecard.PRETAX_NOTE in two["detail"]["notes"]


def test_year_end_prices_come_from_the_full_history_and_foreign_currency_filings_are_not_priced_in_dollars(desk):
    company(desk, "BARCO")
    with desk:
        desk.execute("INSERT INTO price_bars (symbol, date, close) SELECT symbol, date, close FROM prices_daily WHERE symbol='BARCO'")
        desk.execute("DELETE FROM prices_daily WHERE symbol='BARCO'")
    five = scorecard.score(desk, {"symbol": "BARCO"}, scorecard.LIMITS, FORWARD["GOODCO"], TODAY, set())["gates"][4]
    assert five["status"] == "pass" and five["line"] == "Trailing P/E 25.0 against a 25.0 five-year average." and len(five["detail"]["years"]) == 5
    with desk:
        desk.execute("UPDATE fundamentals SET unit='EUR' WHERE symbol='BARCO' AND unit='USD'")
    row = scorecard.score(desk, {"symbol": "BARCO"}, scorecard.LIMITS, FORWARD["GOODCO"], TODAY, set())
    assert row["gates"][0]["status"] == "pass" and row["gates"][4]["status"] == "no_data"
    assert row["gates"][4]["line"] == "Missing: three years of trailing P/E and free cash flow against price (no EUR exchange rate for 5 of 5 fiscal years)."
    assert row["gates"][4]["detail"]["short"]["no_rate"] == YEARS[-5:]


def test_euro_filings_are_turned_into_dollars_at_each_fiscal_year_end(desk):
    company(desk, "EUROCO")
    with desk:
        desk.execute("UPDATE fundamentals SET unit='EUR' WHERE symbol='EUROCO' AND unit='USD'")
        desk.executemany("INSERT INTO macro_daily VALUES ('DEXUSEU', ?, 1.25)", [((date.fromisoformat(y) + timedelta(days=38)).isoformat(),) for y in YEARS])
        desk.execute("INSERT INTO macro_daily VALUES ('DEXUSEU', ?, 1.25)", (TODAY,))
    five = scorecard.score(desk, {"symbol": "EUROCO"}, scorecard.LIMITS, None, TODAY, set())["gates"][4]
    assert five["status"] == "pass" and five["line"] == "Trailing P/E 20.0 against a 20.0 five-year average."
    assert five["detail"]["currency"] == "EUR" and [r["trailing_pe"] for r in five["detail"]["years"]] == [20.0] * 5
    assert five["detail"]["notes"][-1] == scorecard.RATE_NOTE.format(money="EUR")
    assert scorecard.RATE_NOTE.startswith("The filings are in {money}. Each year's figures are turned into dollars at the rate on the day")
    with desk:
        desk.execute("DELETE FROM macro_daily WHERE date=?", (TODAY,))
        desk.execute("INSERT INTO macro_daily VALUES ('DEXUSEU', ?, 1.25)", ((date.fromisoformat(TODAY) - timedelta(days=30)).isoformat(),))
    late = scorecard.score(desk, {"symbol": "EUROCO"}, scorecard.LIMITS, FORWARD["GOODCO"], TODAY, set())["gates"][4]
    assert late["detail"]["fcf_yield_pct"] is None and late["detail"]["average_fcf_yield_pct"] is not None
    assert late["line"] == "Missing: today's trailing P/E and free cash flow against price (no EUR exchange rate this month)."


def test_the_price_gate_says_which_input_is_missing(desk):
    company(desk, "THINCO")
    with desk:
        desk.execute("DELETE FROM prices_daily WHERE symbol='THINCO' AND date < ?", (YEARS[-1],))
    five = scorecard.score(desk, {"symbol": "THINCO"}, scorecard.LIMITS, None, TODAY, set())["gates"][4]
    assert five["line"] == "Missing: three years of trailing P/E and free cash flow against price (no share price for 4 of 5 fiscal years)."
    assert five["detail"]["short"]["no_price"] == YEARS[-5:-1]
    company(desk, "NOCAPCO")
    with desk:
        desk.execute("DELETE FROM fundamentals WHERE symbol='NOCAPCO' AND concept='capex'")
    five = scorecard.score(desk, {"symbol": "NOCAPCO"}, scorecard.LIMITS, None, TODAY, set())["gates"][4]
    assert five["status"] == "pass"
    assert five["line"] == "Trailing P/E 25.0 against a 25.0 five-year average. Free cash flow cannot be set against price, so this rests on P/E alone."
    assert five["detail"]["short"]["no_capex"] == YEARS[-5:] and five["detail"]["short"]["no_operating_cash_flow"] == []
    with desk:
        desk.execute("UPDATE prices_daily SET close = close * 2 WHERE symbol='NOCAPCO' AND date=?", (TODAY,))
    five = scorecard.score(desk, {"symbol": "NOCAPCO"}, scorecard.LIMITS, None, TODAY, set())["gates"][4]
    assert five["status"] == "no_data"
    assert five["line"] == "Missing: free cash flow against price (the Desk reads capital spending for fewer than three of those years)."
    company(desk, "NOSHRCO")
    with desk:
        desk.execute("DELETE FROM fundamentals WHERE symbol='NOSHRCO' AND concept='shares_outstanding' AND period_end < '2025-06-01'")
    five = scorecard.score(desk, {"symbol": "NOSHRCO"}, scorecard.LIMITS, FORWARD["GOODCO"], TODAY, set())["gates"][4]
    assert five["line"] == "Missing: three years of trailing P/E and free cash flow against price (no share count for 4 of 5 fiscal years)."


def test_the_facts_reader_keeps_the_full_year_beside_a_quarter_and_prefers_the_main_tag():
    def fact(start, end, value, filed, fy=2025):
        return {"start": start, "end": end, "val": value, "fy": fy, "fp": "FY", "form": "10-K", "filed": filed}

    body = {
        "facts": {
            "us-gaap": {
                "Revenues": {"units": {"USD": [fact("2025-10-01", "2025-12-31", 30.0, "2026-02-10"), fact("2025-01-01", "2025-12-31", 100.0, "2026-02-10")]}},
                "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": [fact("2025-01-01", "2025-12-31", 90.0, "2027-02-10", 2026)]}},
                "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents": {"units": {"USD": [fact(None, "2025-12-31", 5.0, "2026-02-10")]}},
            },
            "ifrs-full": {"ProfitLossFromOperatingActivities": {"units": {"EUR": [fact("2025-01-01", "2025-12-31", 7.0, "2026-02-10")]}}},
        }
    }
    rows = {(r[1], r[2]): (r[8], r[9]) for r in research.parse_facts("ANYCO", body)}
    assert rows == {
        ("revenue", "2025-10-01"): (30.0, "USD"),
        ("revenue", "2025-01-01"): (100.0, "USD"),
        ("cash", None): (5.0, "USD"),
        ("operating_income", "2025-01-01"): (7.0, "EUR"),
    }
    assert {"pretax_income", "interest_expense", "capex_intangibles"} <= set(research.CONCEPTS.values())
    assert research.CONCEPTS[("us-gaap", "PaymentsToAcquireOtherPropertyPlantAndEquipment")] == "capex"


def test_facts_read_by_an_older_reader_are_fetched_again(desk):
    import json

    with desk:
        research._log(desk, "sec", "ANYCO", True, NOW)
    assert not research._facts_fresh(desk, "ANYCO", NOW)
    waiting = research.tags(desk, "anyco")
    assert waiting == {"symbol": "ANYCO", "as_of": None, "status": "not_ready", "reader": research.READER, "note": research.NO_TAGS, "figures": {}}
    old = research.tag_census("ANYCO", {}, TODAY) | {"reader": research.READER - 1}
    with desk:
        desk.execute("INSERT OR REPLACE INTO engine_views VALUES (?, ?, ?)", (research.TAGS_VIEW + "ANYCO", TODAY, json.dumps(old)))
    assert not research._facts_fresh(desk, "ANYCO", NOW)
    new = json.dumps(old | {"reader": research.READER})
    with desk:
        desk.execute("INSERT OR REPLACE INTO engine_views VALUES (?, ?, ?)", (research.TAGS_VIEW + "ANYCO", TODAY, new))
    assert research._facts_fresh(desk, "ANYCO", NOW)
    assert not research._facts_fresh(desk, "ANYCO", NOW + timedelta(hours=research.REFRESH_HOURS + 1))


def test_the_tag_list_names_every_candidate_line_for_a_figure_and_which_the_desk_reads():
    def fact(start, end, value, form="10-K"):
        return {"start": start, "end": end, "val": value, "fy": int(end[:4]), "fp": "FY", "form": form, "filed": f"{int(end[:4]) + 1}-02-10"}

    def years(first, last, value):
        return [fact(f"{y}-01-01", f"{y}-12-31", value + y) for y in range(first, last + 1)]

    proxy = fact("2025-01-01", "2025-12-31", 99.0, "DEF 14A")
    body = {
        "facts": {
            "us-gaap": {
                "NetIncomeLoss": {"label": "Net Income", "units": {"USD": years(2013, 2015, 10.0) + [proxy]}},
                "NetIncomeLossAvailableToCommonStockholdersBasic": {"label": "Net Income Available to Common", "units": {"USD": years(2016, 2025, 50.0)}},
                "PaymentsToAcquireOddAssets": {"label": "Odd capital spending", "units": {"USD": years(2021, 2025, 7.0)}},
                "PaymentsToAcquireBusinessesNetOfCashAcquired": {"units": {"USD": [fact("2025-07-01", "2025-09-30", 3.0, "10-Q")]}},
                "Goodwill": {"units": {"USD": [fact(None, "2025-12-31", 1.0)]}},
            }
        }
    }
    got = research.tag_census("ANYCO", body, TODAY)
    assert got["status"] == "ok" and got["reader"] == research.READER and set(got["figures"]) == set(research.TAG_LIKE)
    net = got["figures"]["net_income"]
    assert [(r["tag"], r["reads_as"], r["years"], r["first"], r["last"], r["value"]) for r in net] == [
        ("us-gaap:NetIncomeLossAvailableToCommonStockholdersBasic", "net_income", 10, "2016-12-31", "2025-12-31", 2075.0),
        ("us-gaap:NetIncomeLoss", "net_income", 3, "2013-12-31", "2015-12-31", 2025.0),
    ]
    assert got["figures"]["capex"] == [
        {
            "tag": "us-gaap:PaymentsToAcquireOddAssets",
            "label": "Odd capital spending",
            "reads_as": None,
            "years": 5,
            "first": "2021-12-31",
            "last": "2025-12-31",
            "value": 2032.0,
            "unit": "USD",
        }
    ]
    rows = {(r[1], r[3]): r[8] for r in research.parse_facts("ANYCO", body) if r[6] == "10-K"}
    assert rows[("net_income", "2015-12-31")] == 2025.0 and rows[("net_income", "2025-12-31")] == 2075.0


# ---- A loaded plan is scored on request until the run has scored it ----


def test_a_loaded_plan_is_scored_on_request_and_never_reads_as_no_plan(cfg, desk, app_client, monkeypatch):
    monkeypatch.setattr(scorecard, "et_day", lambda now=None: TODAY)
    client = app_client(packages=["engine"])
    assert client.get("/api/engine/gates").json()["note"] == scorecard.NO_PLAN
    world(desk)
    flightplan.save(cfg, PLAN, now=NOW)
    now = client.get("/api/engine/gates").json()
    assert now["status"] == "ok" and now["scored"] == "now" and now["note"] == scorecard.SCORED_NOW and now["as_of"] == TODAY
    assert set(rows_by(now)) == {"GOODCO", "DEBTCO", "SPLTCO", "NEWCO", "FORCO"} and rows_by(now)["GOODCO"]["gates"][0]["status"] == "pass"
    assert desk.execute("SELECT count(*) FROM engine_views WHERE name='gates'").fetchone()[0] == 0
    scorecard.run(desk, cfg, now=NOW)
    ran = client.get("/api/engine/gates").json()
    assert ran["scored"] == "run" and ran["note"] is None and set(rows_by(ran)) == set(rows_by(now))
    more = PLAN | {"watchlist": [*PLAN["watchlist"], {"symbol": "LATECO", "name": "Late Company", "status": "watch"}]}
    flightplan.save(cfg, more, now=NOW)
    again = client.get("/api/engine/gates").json()
    assert again["scored"] == "now" and "LATECO" in rows_by(again) and rows_by(again)["LATECO"]["passes_today"] is False
    assert {g["status"] for g in rows_by(again)["LATECO"]["gates"]} <= {"no_data", "pass"}


# ---- Which names, and what gets fetched for them ----


def test_the_plans_watchlist_and_his_own_watchlist_are_scored_and_fetched(cfg, desk):
    assert scorecard.names(cfg) == []
    flightplan.save(cfg, PLAN, now=NOW)
    with desk:
        desk.executemany("INSERT INTO market_symbols (symbol, role, priority, added_at) VALUES (?, 'watch', 2, 'x')", [("WTCHCO",), ("FUNDX",), ("GOODCO",)])
        desk.execute("INSERT INTO sec_funds (symbol, cik, series_id, fetched_at) VALUES ('FUNDX', 1, 'S1', 'x')")
    assert scorecard.names(cfg) == ["GOODCO", "DEBTCO", "SPLTCO", "NEWCO", "FORCO", "WTCHCO", "BIG.B"]
    assert estimates.names(cfg, desk) == ["GOODCO", "DEBTCO", "SPLTCO", "NEWCO", "FORCO", "WTCHCO", "BIG.B"]
    scorecard.run(desk, cfg, now=NOW)
    roles = dict(desk.execute("SELECT symbol, role FROM market_symbols"))
    assert roles["DEBTCO"] == "gates" and roles["BIG.B"] == "gates" and roles["WTCHCO"] == "watch"
    view = desk.execute("SELECT body FROM engine_views WHERE name='gates'").fetchone()[0]
    assert '"source": "watchlist"' in view and "FUNDX" not in view


def test_filings_keep_their_item_numbers_and_the_new_figures_are_read():
    body = {
        "filings": {
            "recent": {
                "accessionNumber": ["a-1", "a-2"],
                "filingDate": ["2026-10-20", "2026-09-01"],
                "reportDate": ["2026-10-19", ""],
                "form": ["8-K", "10-Q"],
                "primaryDocument": ["x.htm", "y.htm"],
                "primaryDocDescription": ["8-K", "10-Q"],
                "items": ["5.02,9.01", ""],
            }
        }
    }
    rows = research.parse_filings("GOODCO", 7, body, TODAY)
    assert [(r[0], r[3], r[8]) for r in rows] == [("a-1", "8-K", "5.02,9.01"), ("a-2", "10-Q", "")]
    wanted = {"income_tax", "depreciation_amortization", "capex", "debt_current", "long_term_debt_noncurrent", "short_term_borrowings", "debt_total"}
    assert wanted <= set(research.CONCEPTS.values())
