import random
from datetime import date

import pytest

from desk.db import connect
from desk.decisions import flightplan
from desk.engine import fiplan, flight
from tests.engine.test_core import computed
from tests.engine.test_preflight import HSA, IND, NOW, seed

START = "2026-10-01"
YEARLY = {"A": [12000, 16000, 21000], "B": [13000, 20000, 29000], "C": [14000, 24000, 38000]}
MONTHLY = {"A": [10300, 10600], "B": [10900, 11800], "C": [11500, 13000]}
MED_AGE = {"A": 52.0, "B": 48.5, "C": 46.0}


def results(key, monthly=True, shift=0.0):
    out = {
        "med_age": MED_AGE[key] + shift,
        "age_p25": MED_AGE[key] + shift - 1.5,
        "age_p75": MED_AGE[key] + shift + 2.0,
        "p45": 0.1,
        "p50": 0.6,
        "median_path_k": YEARLY[key],
        "p10_path_k": [v * 0.9 for v in YEARLY[key]],
        "p90_path_k": [v * 1.1 for v in YEARLY[key]],
    }
    if monthly:
        out["monthly"] = [{"date": d, "p10": v * 0.97, "p50": v, "p90": v * 1.03} for d, v in zip(("2026-10-31", "2026-11-30"), MONTHLY[key], strict=True)]
    return out


def plan(monthly=True, **over):
    body = {
        "plan": "Synthetic flight plan",
        "written": START,
        "horizon": {"from": START, "to": "2027-04-01"},
        "person": {
            "born": "1990-01-01",
            "fi_target": 500000,
            "fi_goal_age": 45,
            "paydays": ["2026-10-09", "2026-10-23", "2026-11-06"],
            "pay_cadence": "biweekly Friday",
            "payroll_investing_per_check": {"401k_with_match": 300.0, "hsa": 50.0},
        },
        "scenario_notes": {"base_case": "B"},
        "simulation": {
            "start_date": START,
            "start_usd": 10000,
            "inflation_pct": 3.0,
            "returns_real_pct": {"hist": 6.0, "fcst": 3.0},
            "history_from": "1950-01",
        },
        "new_money": {"starts": "2027-01-08", "per_paycheck": 400},
        "scenarios": [
            {"key": k, "name": f"Scenario {k}", "what": "Invented", "results": {"hist": results(k, monthly), "fcst": results(k, monthly, 1.0)}} for k in "ABC"
        ],
    }
    return body | over


def held(day_values):
    return {day: [{"account": IND, "value": ind}, {"account": HSA, "value": hsa}] for day, (ind, hsa) in day_values.items()}


HOLDINGS = held({START: (9000.0, 500.0), "2026-10-30": (9400.0, 600.0), "2026-11-04": (9600.0, 650.0)})
FLOWS = [
    {"date": "2026-10-15", "account": IND, "amount": 500.0, "external_portfolio": 1},
    {"date": "2026-10-20", "account": HSA, "amount": 150.0, "external_portfolio": 1},
    {"date": "2026-10-21", "account": IND, "amount": 900.0, "external_portfolio": 0},
    {"date": "2026-09-20", "account": IND, "amount": 700.0, "external_portfolio": 1},
]


def market(months=720, seed_=3):
    rng = random.Random(seed_)
    return [(f"{1950 + i // 12}-{i % 12 + 1:02d}-01", rng.gauss(0.009, 0.043), 0.003) for i in range(months)]


@pytest.fixture(autouse=True)
def few_paths(monkeypatch):
    monkeypatch.setenv("DESK_MC_PATHS", "400")


# ---- Lines ----


def test_lines_start_at_the_plans_start_follow_its_monthly_points_and_then_one_point_a_year():
    sim = fiplan.settings(plan())
    assert sim["base"] == "B" and sim["target"] == 500000.0 and sim["first_point"] == "2027-04-01" and sim["returns"] == {"hist": 6.0, "fcst": 3.0}
    mid = fiplan.lines(plan(), sim, "hist")["B"]["p50"]
    assert mid == [
        (START, 10000.0),
        ("2026-10-31", 10900.0),
        ("2026-11-30", 11800.0),
        ("2027-04-01", 13000.0),
        ("2028-04-01", 20000.0),
        ("2029-04-01", 29000.0),
    ]
    assert fiplan.at(mid, "2026-10-16") == pytest.approx(10450.0) and fiplan.at(mid, "2026-09-30") is None and fiplan.at(mid, "2029-04-02") is None
    bare = fiplan.lines(plan(monthly=False), fiplan.settings(plan(monthly=False)), "hist")["B"]["p50"]
    assert bare[0] == ("2027-04-01", 13000.0) and len(bare) == 3
    assert fiplan.settings(plan(scenario_notes={}))["base"] == "A"


# ---- His balance ----


def test_the_balance_is_the_plans_start_plus_what_his_accounts_changed_plus_payroll_the_desk_cannot_see():
    sim = fiplan.settings(plan())
    bal = fiplan.balance(HOLDINGS, plan(), sim)
    assert bal["date"] == "2026-11-04" and bal["start_value"] == 10000.0 and bal["accounts"] == [HSA, IND]
    assert bal["assumed"] == [{"name": "401k_with_match", "per_check": 300.0, "checks": 2, "usd": 600.0}]
    assert bal["value"] == 10000.0 + (10250.0 - 9500.0) + 600.0
    assert bal["history"] == [{"date": "2026-10-30", "value": 11100.0}, {"date": "2026-11-04", "value": 11350.0}]
    assert bal["notes"] == ["The desk sees no 401k account, so it is counted at the plan's $300.00 a paycheck with no market moves."]
    with_401k = {d: [*rows, {"account": "401k-3333", "value": 2000.0}] for d, rows in HOLDINGS.items()}
    seen = fiplan.balance(with_401k, plan(), sim)
    assert seen["assumed"] == [] and seen["value"] == 10750.0 and seen["notes"] == []
    assert fiplan.paydays(plan(), "2026-10-01", "2026-12-05") == 5
    no_start = fiplan.balance(HOLDINGS, plan(), fiplan.settings(plan(simulation={"start_date": START})))
    assert no_start["start_value"] == 9500.0 and no_start["value"] == 10850.0 and "no start value" in no_start["notes"][0]


# ---- Which line ----


def test_the_balance_is_held_against_the_five_lines_and_the_base_cases_band():
    view = fiplan.run(plan(), HOLDINGS, FLOWS, market())
    track = view["tracking"]["hist"]
    assert track["lines_now"] == {"A": 10340.0, "B": 11020.0, "C": 11700.0} and track["key"] == "B" and track["same_line"] == ["B"]
    assert track["line"] == view["line"] == "Tracking scenario B line, $11.3K vs $11.0K"
    assert track["band_now"] == {"p10": 10689.4, "p50": 11020.0, "p90": 11350.6} and track["in_band"] is True
    assert track["gap_usd"] == 330.0 and track["clear_from"] == "2026-10-31" and track["too_early"] is False
    assert (
        view["base"] == "B"
        and view["band"]["key"] == "B"
        and view["band"]["cases"]["hist"][1]
        == {
            "date": "2026-10-31",
            "age": 36.83,
            "p10": 10573.0,
            "p50": 10900.0,
            "p90": 11227.0,
        }
    )
    assert [s["key"] for s in view["scenarios"]] == ["A", "B", "C"] and [s["base"] for s in view["scenarios"]] == [False, True, False]
    assert view["scenarios"][2]["results"]["fcst"] == {"median_age": 47.0, "age_p25": 45.5, "age_p75": 49.0, "chance_by": {"45": 0.1, "50": 0.6}}
    assert view["target"] == 500000.0 and view["goal_date"] == "2035-01-01" and view["progress_pct"] == 2.27 and view["history"][-1]["value"] == 11350.0
    low = fiplan.run(plan(), held({START: (9000.0, 500.0), "2026-11-04": (7000.0, 650.0)}), FLOWS, market())
    assert low["line"] == "Below scenario A line, $8.8K vs $10.3K" and low["tracking"]["hist"]["in_band"] is False
    high = fiplan.run(plan(), held({START: (9000.0, 500.0), "2026-11-04": (12000.0, 650.0)}), FLOWS, market())
    assert high["line"] == "Ahead of scenario C line, $13.8K vs $11.7K"


def test_lines_that_have_not_split_yet_are_not_told_apart():
    same = plan()
    for s in same["scenarios"]:
        for case in s["results"].values():
            case["monthly"] = [{"date": d, "p10": v * 0.97, "p50": v, "p90": v * 1.03} for d, v in (("2026-10-31", 10900), ("2026-11-30", 11800))]
    view = fiplan.run(same, HOLDINGS, FLOWS, market())
    track = view["tracking"]["hist"]
    assert track["same_line"] == ["A", "B", "C"] and track["key"] == "B" and track["too_early"] is True and track["clear_from"] == "2028-04-01"
    assert view["line"] == "On the plan's line, $11.3K vs $11.0K. Too early to tell A to C apart" and len(view["line"]) <= fiplan.LINE_MAX
    behind = fiplan.run(same, held({START: (9000.0, 500.0), "2026-11-04": (7000.0, 650.0)}), FLOWS, market())
    assert behind["line"] == "Below the plan's line, $8.8K vs $11.0K. Too early to tell A to C apart"


def test_with_no_monthly_points_there_is_no_verdict_before_the_first_yearly_point():
    view = fiplan.run(plan(monthly=False), HOLDINGS, FLOWS, market())
    assert view["status"] == "ok" and view["line"] is None and view["tracking"] == {"hist": None, "fcst": None}
    assert view["note"] == "The plan's lines start on 2027-04-01. Until then there is a balance but no line to hold it against."
    assert view["balance"]["value"] == 11350.0 and len(view["scenarios"][0]["lines"]["hist"]) == 3
    assert fiplan.run(None, HOLDINGS, FLOWS, market())["note"] == fiplan.NO_PLAN
    assert fiplan.run(plan(scenarios=[]), HOLDINGS, FLOWS, market())["note"] == fiplan.NO_PATHS
    assert fiplan.run(plan(), {}, FLOWS, market())["note"] == fiplan.NO_HOLDINGS


# ---- The monthly re-run ----


def test_the_rerun_uses_his_real_deposits_and_is_kept_for_the_month():
    view = fiplan.run(plan(), HOLDINGS, FLOWS, market())
    run = view["rerun"]
    assert run["status"] == "ok" and run["month"] == "2026-11" and run["paths"] == 400 and run["start_value"] == 11350.0
    assert run["savings"] == {"since": START, "days": 34, "deposits": 650.0, "assumed": 600.0, "monthly": 1119.03}
    hist, fcst = run["cases"]["hist"], run["cases"]["fcst"]
    assert 36.9 < hist["age_p25"] <= hist["median_age"] <= hist["age_p75"] and hist["median_age"] < fcst["median_age"]
    assert set(hist["chance_by"]) == {"45", "50"} and hist["chance_by"]["45"] <= hist["chance_by"]["50"]
    assert hist["plan_median_age"] == MED_AGE and hist["nearest"] in MED_AGE and fcst["plan_median_age"]["B"] == 49.5
    assert run["line"] == f"At $1.1K a month held steady: $500.0K at age {hist['median_age']:.1f} (history case)"
    assert run["note"] == "The plan's own deposits start on 2027-01-08, so this run reads behind by design until then."
    again = fiplan.run(plan(), HOLDINGS | held({"2026-11-20": (9900.0, 700.0)}), FLOWS, market(seed_=9), {"rerun": run | {"kept": True}})
    assert again["rerun"]["kept"] is True and again["balance"]["date"] == "2026-11-20"
    december = fiplan.run(plan(), HOLDINGS | held({"2026-12-02": (9900.0, 700.0)}), FLOWS, market(), {"rerun": run | {"kept": True}})
    assert "kept" not in december["rerun"] and december["rerun"]["month"] == "2026-12" and december["rerun"]["savings"]["assumed"] == 1200.0
    replanned = fiplan.run(plan(written="2026-10-02"), HOLDINGS, FLOWS, market(), {"rerun": run | {"kept": True}})
    assert "kept" not in replanned["rerun"]


def test_the_rerun_waits_for_four_weeks_of_deposits_and_for_the_plans_return_cases():
    early = fiplan.run(plan(), held({START: (9000.0, 500.0), "2026-10-20": (9300.0, 550.0)}), FLOWS, market())
    assert early["rerun"]["status"] == "waiting" and early["rerun"]["note"] == "The first re-run is on 2026-10-29, once four weeks of deposits are in."
    assert early["line"] is not None
    bare = fiplan.run(plan(simulation={"start_date": START, "start_usd": 10000}), HOLDINGS, FLOWS, market())
    assert bare["rerun"]["status"] == "not_ready" and bare["rerun"]["note"] == fiplan.NO_CASES and bare["line"] is not None
    assert fiplan.run(plan(), HOLDINGS, FLOWS, market(months=60))["rerun"]["note"] == fiplan.NO_HISTORY


def test_a_higher_return_case_and_a_bigger_deposit_both_arrive_sooner():
    months = [r for _, r, _ in market()]
    slow = fiplan.centred(months, 3.0, 3.0)
    fast = fiplan.centred(months, 6.0, 3.0)
    grown = 1.0
    for r in fast:
        grown *= 1 + r
    assert grown ** (12 / len(fast)) - 1 == pytest.approx(0.06, abs=1e-6)

    def median(rets, deposit):
        return fiplan._pick(fiplan.ages(rets, start=10000.0, deposit=deposit, target=500000.0, inflation_pct=3.0, months=600, paths=400), 0.5)

    assert median(fast, 1000.0) < median(slow, 1000.0) and median(fast, 2000.0) < median(fast, 1000.0)
    assert fiplan.ages(fast, start=10.0, deposit=0.0, target=1e12, inflation_pct=3.0, months=24, paths=5) == [None] * 5


# ---- Stored nightly, served, and said in one line ----


def test_the_nightly_run_stores_the_view_and_the_card_gets_its_line(cfg, mirror, app_client):
    seed(mirror)
    assert flight.scenario_line(cfg, date(2026, 11, 4)) is None
    client = app_client(packages=["engine"])
    assert client.get("/api/engine/fi-plan").json()["status"] == "not_ready"
    flightplan.save(cfg, plan(), now=NOW)
    computed(cfg)
    view = client.get("/api/engine/fi-plan").json()
    assert view["status"] == "ok" and view["as_of"] == "2026-11-04" and view["balance"]["accounts"] == [IND]
    assert view["balance"]["counted_from"] > START and "first day of holdings" in view["caveats"][2]
    assert view["line"].startswith("Tracking scenario") or view["line"].startswith(("Below", "Ahead"))
    assert flight.scenario_line(cfg, date(2026, 11, 4)) == view["line"] and len(view["line"]) <= 80
    with connect(cfg.desk_db) as desk:
        assert desk.execute("SELECT as_of FROM engine_views WHERE name='fi_plan'").fetchone()[0] == "2026-11-04"
