import gc
import gzip
import json
import os
import random
import sqlite3
import weakref
from array import array
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from desk import scheduler
from desk.agents.sources import RealLab
from desk.db import connect
from desk.engine import gate, kinds, lab, schema
from desk.engine.__main__ import run_holdings, run_lab_export
from desk.engine.backfill import add_symbols
from desk.engine.lab import __main__ as lab_main
from desk.engine.lab import data as lab_data
from desk.engine.lab import fund, paper, runner, shelf, sim, simcache, stats
from desk.engine.lab import library as features
from desk.engine.lab.data import EXPORT_SCHEMA, Series, data_path, export, held_path, ledger_path, load, own_path, plan_path
from desk.engine.lab.runner import ledger, process_queue
from desk.engine.lab.sim import _year_tax, pick, simulate
from desk.engine.lab.spec import SETS, SpecError, local_only, parse, resolve, variants
from desk.engine.market import QUALITY
from desk.worker import registry, snapshots, store
from desk.worker.__main__ import apply as worker_apply
from tests.engine.test_preflight import seed

NOW = datetime(2025, 1, 2, 7, 0, tzinfo=UTC)
SECTORS = SETS["sector_etfs"]
SPEC = {
    "id": "sector-momentum",
    "version": 1,
    "parent_id": None,
    "title": "Sector momentum",
    "hypothesis": "Sectors that led over six months keep leading for a month.",
    "predicted_effect": "+1 point a year",
    "universe": {"type": "fund_list", "rule": "US sector ETFs listed before each start date"},
    "signals": [{"metric_id": "ret", "window": "{lookback}d", "transform": "rank"}],
    "entry": "top {top_n} by rank",
    "exit": "falls out of top 5",
    "rebalance": "monthly",
    "sizing": "equal",
    "params": {"top_n": {"min": 1, "max": 4, "default": 3}, "lookback": {"min": 21, "max": 252, "default": 126}},
    "constraints": {"long_only": True, "margin": False, "max_position_pct": 100, "max_turnover": 30},
    "success_criteria": {"excess_vs_plan_pts": 0.0, "max_drawdown_pct": 60},
    "horizons": [3, 5],
}


def weekdays(start: str, end: str) -> list[str]:
    out, d, e = [], date.fromisoformat(start), date.fromisoformat(end)
    while d <= e:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def market(end="2024-12-31", seed_=11, trend=0.0009):
    rng = random.Random(seed_)
    days = weekdays("2012-01-02", end)
    paths = {}
    for k, sym in enumerate(("SPY", *SECTORS)):
        px, rows, drift = 100.0, [], 0.0
        for i, d in enumerate(days):
            if i % 126 == 0:
                drift = rng.choice((-trend, 0.0, trend)) if sym != "SPY" else 0.0003
            r = drift + rng.gauss(0, 0.01)
            op = px * (1 + rng.gauss(0, 0.002))
            px *= 1 + r
            rows.append((sym, d, op, px, px, 1e6))
        paths[sym] = rows
        if k == 0:
            continue
    return days, paths


def write_lab_db(cfg, end="2024-12-31", drop=()):
    days, paths = market(end)
    path = data_path(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(EXPORT_SCHEMA)
    for sym, rows in paths.items():
        rows = rows[: len(rows) - 400] if sym in drop else rows
        conn.executemany("INSERT INTO bars VALUES (?, ?, ?, ?, ?, ?)", rows)
        conn.execute("INSERT INTO symbols VALUES (?, 'fund', 'benchmark', ?, ?)", (sym, rows[0][1], rows[-1][1]))
    conn.executemany("INSERT INTO macro VALUES ('DGS3MO', ?, 2.0)", [(d,) for d in days[::5]])
    conn.execute("INSERT INTO settings VALUES ('marginal_rate_pct', '24')")
    conn.commit()
    conn.close()
    return days


def queue(cfg, body, name):
    folder = cfg.data_dir / "lab" / "queue"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps(body))


def experiment(spec=SPEC, grid=None, **over):
    return {
        "request": "experiment",
        "spec": spec,
        "grid": grid if grid is not None else {"top_n": [1, 3], "lookback": [63, 126]},
        "date_range": {"start": "2012-01-02", "end": "2024-12-31"},
        "seed": 7,
        "trial_budget": 50,
        "analyses": ["param_sensitivity", "regime_split", "turnover_cost", "factor_regression"],
        "model": "opus",
        "written_at": "2026-11-07T12:00:00+00:00",
    } | over


# ---- Features ----


def test_features_by_hand():
    adj = [100.0, 110.0, 99.0, 121.0, 120.0, 132.0]
    s = Series([f"d{i}" for i in range(6)], adj, adj, [None] * 6)
    assert features.value("ret", s, 5, 5) == pytest.approx(0.32)
    assert features.value("ret", s, 4, 5) is None
    assert features.value("dd", s, 4, 3) == pytest.approx(120 / 121 - 1)
    assert features.value("range_52w", s, 5, 5) == pytest.approx(1.0)
    assert features.value("ma_gap", s, 5, 2) == pytest.approx(132 / 126 - 1)
    assert features.value("vol", s, 5, 5) > 0
    assert features.window_days("6m") == 126 and features.window_days("1y") == 252
    with pytest.raises(ValueError):
        features.window_days("tomorrow")
    assert features.transform("rank", {"a": 3.0, "b": 1.0}) == {"b": 0.5, "a": 1.0}
    assert features.transform("inverse_rank", {"a": 3.0, "b": 1.0}) == {"a": 0.5, "b": 1.0}
    assert {f["metric_id"] for f in lab.features(None)} >= {"ret", "vol", "ret_skip"}


# ---- Specs ----


def test_desk_style_spec_parses_and_resolves(cfg):
    write_lab_db(cfg)
    data = load(data_path(cfg))
    spec = parse(SPEC, data, model="opus")
    assert spec.universe["symbols"] == list(SECTORS) and spec.rebalance == "M" and spec.taxable
    v = resolve(spec, {"top_n": 2, "lookback": 63})
    assert (v.top_n, v.hold_rank, v.windows) == (2, 5, [63])
    picks = variants(spec, {"top_n": [1, 2, 3, 4], "lookback": [21, 63, 126]}, 5, seed=3)
    assert len(picks) == 5 and picks == variants(spec, {"top_n": [1, 2, 3, 4], "lookback": [21, 63, 126]}, 5, seed=3)
    with pytest.raises(SpecError):
        variants(spec, {"top_n": [9]}, 10, 1)


def test_bad_specs_are_rejected_with_reasons(cfg):
    write_lab_db(cfg)
    data = load(data_path(cfg))
    bad = SPEC | {
        "universe": {"type": "fund_list", "symbols": ["NVDA", "XLK"]},
        "signals": [{"metric_id": "astrology", "window": "63d", "transform": "rank"}],
        "constraints": SPEC["constraints"] | {"margin": True},
    }
    with pytest.raises(SpecError) as e:
        parse(bad, data)
    text = " ".join(e.value.problems)
    assert "NVDA" in text and "astrology" in text and "margin" in text


# ---- Simulator ----


def test_simulator_trades_next_open_with_costs_taxes_and_delisting(cfg):
    write_lab_db(cfg, drop=("XLE",))
    data = load(data_path(cfg))
    spec = parse(SPEC | {"exit": "rebalance"}, data)
    res = simulate(data, spec, resolve(spec, {"top_n": 3, "lookback": 63}), "2014-01-02", "2018-12-31")
    first = res.trades[0]
    assert first[0] == res.days[0] == "2014-01-02" and first[4] == pytest.approx(
        data.series[first[1]].open_adj[data.series[first[1]].index[first[0]]], abs=1e-4
    )
    assert first[5] == pytest.approx(first[3] * first[4] * 5 / 10_000, abs=1e-4)
    bought = sum(t[3] * t[4] for t in res.trades if t[0] == res.days[0])
    assert bought == pytest.approx(10_000, rel=0.01) and res.values[0] == pytest.approx(10_000, rel=0.05)
    waits = simulate(data, spec, resolve(spec, {"top_n": 3, "lookback": 63}), "2014-01-02", "2018-12-31", enter=False)
    signal_day = max(d for d in data.calendar if d < waits.trades[0][0])
    assert signal_day[:7] != waits.trades[0][0][:7] and waits.values[5] == pytest.approx(10_000, rel=1e-3)
    assert res.rebalances == waits.rebalances + 1
    early = simulate(data, spec, resolve(spec, {"top_n": 3, "lookback": 63}), data.calendar[0], data.calendar[40])
    assert early.trades == [] or early.trades[0][0] > data.calendar[0]
    assert res.costs > 0 and res.taxes > 0 and res.rebalances > 40
    late = simulate(data, spec, resolve(spec, {"top_n": 11, "lookback": 21}), "2022-06-01", "2024-12-31")
    assert "XLE" in late.delisted
    assert _year_tax({"st": 1000.0, "lt": -400.0}, 0.0, 0.24) == (pytest.approx(144.0), 0.0)
    assert _year_tax({"st": -500.0, "lt": 0.0}, -100.0, 0.24) == (0.0, -600.0)


# ---- Stock screens on the public stock list ----

SCREEN = SPEC | {
    "id": "public-momentum",
    "universe": {"type": "screen", "min_history_days": 252, "min_price": 1},
    "signals": [{"metric_id": "ret", "window": "126d", "transform": "rank"}],
    "entry": {"top_n": "param:top_n"},
    "exit": "rebalance",
    "params": {"top_n": {"min": 3, "max": 6, "default": 6}},
    "benchmark": "SPY",
}
LISTED = {"as_of": "2011-06-30", "tests_from": "2012-01-03", "listed": 6, "priced": 6, "loading": 0, "missing": 0, "stopped": 2, "pct": 100.0, "enough": True}


def public_lab(cfg, behind=3):
    days = write_lab_db(cfg)
    rng = random.Random(3)
    ends = {"P0": behind, "P1": behind, "P2": 0, "P3": behind, "BOUGHT": 200, "FAILED": 300, "MINE": 0}
    conn = sqlite3.connect(data_path(cfg))
    for sym, cut in ends.items():
        kept = days[: len(days) - cut]
        px, rows = 100.0, []
        for i, d in enumerate(kept):
            px *= 1 + rng.gauss(0.0003, 0.01)
            if sym == "FAILED" and len(kept) - i <= 60:
                px *= 0.975
            rows.append((sym, d, px, px, px, 5e6))
        conn.executemany("INSERT INTO bars VALUES (?, ?, ?, ?, ?, ?)", rows)
        conn.execute("INSERT INTO symbols VALUES (?, 'stock', ?, ?, ?)", (sym, "universe" if sym == "MINE" else "public", kept[0], kept[-1]))
    conn.execute("INSERT INTO settings VALUES ('public_coverage', ?)", (json.dumps(LISTED),))
    conn.commit()
    conn.close()
    return days, load(data_path(cfg))


def test_a_screen_picks_only_from_the_public_stock_list_and_starts_when_the_list_was_knowable(cfg):
    days, data = public_lab(cfg)
    spec = parse(SCREEN, data)
    assert spec.start == "2012-01-03" and spec.caveats[0].startswith("Tested on the 6 largest US companies of mid-2011")
    day = days[600]
    assert sorted(sim.universe(data, spec, day)) == ["BOUGHT", "FAILED", "P0", "P1", "P2", "P3"]
    assert data.calendar[-1] == days[-1] and data.calendar_for("screen")[-1] == data.end_for("screen") == days[-4]
    assert data.calendar_for("fund_list") == data.calendar and runner.windows(data, {}, "screen")["holdout_start"] == "2022-12-26"
    queue(cfg, experiment(SCREEN, grid={"top_n": [6]}, date_range={"start": "2005-01-03"}), "001-screen.json")
    assert len(process_queue(cfg, now=NOW)["done"]) == 1
    led = sqlite3.connect(ledger_path(cfg))
    body = json.loads(led.execute("SELECT body FROM lab_results WHERE strategy_id='public-momentum' AND kind='experiment'").fetchone()[0])
    led.close()
    assert body["windows"]["start"] == "2012-01-03" and body["public_coverage"] == LISTED and body["caveats"][0] == spec.caveats[0]
    conn = sqlite3.connect(data_path(cfg))
    with conn:
        conn.execute("UPDATE symbols SET role='universe' WHERE role='public'")
    conn.close()
    assert sim.universe(load(data_path(cfg)), spec, day) == [] and lab.universe_ready(cfg, "screen") is False


def test_a_name_a_few_days_behind_is_not_gone_and_a_bought_out_name_leaves_at_its_last_price(cfg):
    days, data = public_lab(cfg)
    spec = parse(SCREEN, data)
    v = resolve(spec, {"top_n": 6})
    res = simulate(data, spec, v, "2022-06-01", days[-1])
    assert res.days[-1] == days[-4] and res.delisted == ["FAILED", "BOUGHT"]
    assert sim.exit_haircut(data, "BOUGHT") == 0.0 and sim.exit_haircut(data, "FAILED") == sim.exit_haircut(data, "XLE") == sim.DELIST_HAIRCUT
    assert sim.exit_haircut(data, "BOUGHT", 1.0) == 1.0
    kind, harsh = (simulate(data, spec, v, "2022-06-01", days[-1], delist_haircut=x) for x in (0.0, sim.DELIST_HAIRCUT))
    assert harsh.values[-1] < res.values[-1] < kind.values[-1]
    _, wide = public_lab(cfg, behind=10)
    assert wide.end_for("screen") == days[-11] and simulate(wide, spec, v, "2022-06-01", days[-1]).delisted == ["FAILED", "BOUGHT"]
    _, stalled = public_lab(cfg, behind=25)
    late = simulate(stalled, spec, v, "2022-06-01", days[-1])
    assert stalled.end_for("screen") == late.days[-1] == days[-26] and late.delisted == ["FAILED", "BOUGHT"]
    conn = sqlite3.connect(data_path(cfg))
    with conn:
        conn.execute("DELETE FROM bars WHERE symbol='P1' AND date > ?", (days[-40],))
    conn.close()
    straggler = load(data_path(cfg))
    assert straggler.end_for("screen") == days[-26] and simulate(straggler, spec, v, "2022-06-01", days[-1]).delisted == ["FAILED", "BOUGHT", "P1"]
    funds = parse(SPEC | {"exit": "rebalance"}, data)
    path = data_path(cfg)
    for cut, gone in ((5, False), (11, True)):
        write_lab_db(cfg)
        conn = sqlite3.connect(path)
        with conn:
            conn.execute("DELETE FROM bars WHERE symbol='XLU' AND date > ?", (days[-1 - cut],))
        conn.close()
        late = simulate(load(path), funds, resolve(funds, {"top_n": 11, "lookback": 21}), "2024-06-03", days[-1])
        assert ("XLU" in late.delisted) is gone


def test_a_pass_on_a_thinly_covered_list_is_research_and_never_goes_to_paper(cfg, monkeypatch):
    public_lab(cfg)
    monkeypatch.setattr(runner, "_bars", lambda *a, **k: {"excess_interval": True, "deflated_sharpe": True, "pbo": True, "factor": None, "holdout": True})

    def finalized(sid, cover):
        conn = sqlite3.connect(data_path(cfg))
        with conn:
            conn.execute("UPDATE settings SET value=? WHERE key='public_coverage'", (json.dumps(LISTED | cover),))
        conn.close()
        queue(cfg, experiment(SCREEN | {"id": sid}, grid={"top_n": [6]}), f"001-{sid}.json")
        queue(cfg, {"request": "finalize", "strategy_id": sid, "version": 1}, f"002-{sid}.json")
        process_queue(cfg, now=NOW)
        return lab.desk_view(cfg, sid)

    thin = finalized("thin-list", {"priced": 5, "missing": 1, "pct": 83.3, "enough": False})
    assert thin["final"]["verdict"] == "pass" and thin["status"] == "research" and thin["final"]["paper_start"] is None
    assert thin["tear_sheet"]["caveats"][0].endswith("That is under 90%, so this stays research only.")
    full = finalized("full-list", {})
    assert full["status"] == "paper" and full["final"]["paper_start"] == load(data_path(cfg)).end_for("screen")


YOUNG = "2016-01-04"


def young_lab(cfg):
    days = weekdays("2008-01-02", "2024-12-31")
    path = data_path(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(EXPORT_SCHEMA)
    px = 100.0
    for d in days:
        px *= 1.0004
        conn.execute("INSERT INTO bars VALUES ('SPY', ?, ?, ?, ?, 1e6)", (d, px, px, px))
        if d >= YOUNG:
            conn.execute("INSERT INTO bars VALUES ('NEWF', ?, ?, ?, ?, 1e6)", (d, px, px, px))
    conn.execute("INSERT INTO symbols VALUES ('SPY', 'etf', 'benchmark', ?, ?)", (days[0], days[-1]))
    conn.execute("INSERT INTO symbols VALUES ('NEWF', 'etf', 'universe', ?, ?)", (YOUNG, days[-1]))
    conn.executemany("INSERT INTO macro VALUES ('DGS3MO', ?, 2.0)", [(d,) for d in days[::5]])
    conn.commit()
    conn.close()
    return load(path)


def mix(weights, **more):
    base = {"id": "young-mix", "version": 1, "title": "A mix with a newer fund", "universe": {"type": "fund_list", "symbols": list(weights)}}
    return base | {"sizing": {"method": "fixed", "weights": weights}, "rebalance": "monthly", "exit": "rebalance", "horizons": [5], "benchmark": "SPY"} | more


def test_a_fixed_mix_holds_no_cash_for_a_fund_that_has_not_started_trading(cfg):
    data = young_lab(cfg)
    spec = parse(mix({"SPY": 95, "NEWF": 5}, account="ira"), data)
    v = resolve(spec, {})
    assert pick(data, spec, v, "2011-06-01", set()) == {"SPY": pytest.approx(1.0)}
    assert pick(data, spec, v, "2018-06-01", set()) == {"SPY": pytest.approx(0.95), "NEWF": pytest.approx(0.05)}
    early = simulate(data, spec, v, "2011-01-03", "2011-12-30")
    assert early.cash < 50 and early.values[-1] / early.values[0] == pytest.approx(early.bench[-1] / early.bench[0], abs=2e-3)
    assert spec.start == data.calendar[0] and spec.caveats == ["NEWF started trading later; until each one lists, the rest of the mix carries its share."]
    four = parse(mix({"SPY": 50, "NEWF": 50}) | {"signals": [{"metric_id": "ret", "window": "21d"}], "entry": {"top_n": 2}, "sizing": "equal"}, data)
    assert pick(data, four, resolve(four, {}), "2011-06-01", set()) == {"SPY": pytest.approx(1.0)}
    assert sum(pick(data, four, resolve(four, {}), "2018-06-01", set()).values()) == pytest.approx(1.0)


def test_a_fixed_mix_is_tested_from_the_day_most_of_it_was_trading(cfg):
    data = young_lab(cfg)
    spec = parse(mix({"SPY": 70, "NEWF": 30}), data)
    assert spec.start == YOUNG and spec.caveats == [f"Uses prices from {YOUNG} on, the first day funds making up at least 90% of the mix were trading."]
    conn = ledger(cfg)
    asked = {"request": "experiment", "spec": spec.raw, "grid": {}, "date_range": {"start": "2009-01-02"}, "seed": 7, "trial_budget": 4, "analyses": []}
    body = runner.run_experiment(None, conn, data, asked, now=NOW)
    assert body["kind"] == "experiment" and body["windows"]["start"] == YOUNG and body["folds"][0]["train_window"][0] == YOUNG
    assert body["walk_forward"]["excess_pts"] == pytest.approx(0.0, abs=0.1)
    whole = runner.run_experiment(None, conn, data, asked | {"spec": mix({"SPY": 100}) | {"id": "old-only"}}, now=NOW)
    assert whole["windows"]["start"] == "2009-01-02"
    conn.close()


# ---- Statistics ----


def test_deflated_sharpe_and_pbo():
    assert stats.deflated_sharpe(0.1, 2, 0.001, 1000, 0, 3) > stats.deflated_sharpe(0.1, 200, 0.001, 1000, 0, 3)
    rng = random.Random(5)
    noise = [[rng.gauss(0, 0.01) for _ in range(500)] for _ in range(12)]
    assert 0.2 < stats.pbo(noise) < 0.9
    strong = [[0.002 + x for x in noise[0]]] + noise[1:]
    assert stats.pbo(strong) < 0.1
    assert stats.pbo(noise[:1]) is None


# ---- The loop ----


def test_experiment_finalize_paper_and_views(cfg, app_client):
    write_lab_db(cfg)
    queue(cfg, experiment(), "001-sector-momentum-v1-experiment.json")
    queue(cfg, experiment(spec=SPEC | {"universe": {"type": "fund_list", "symbols": ["NVDA"]}, "id": "pick-nvda"}), "002-pick-nvda-v1-experiment.json")
    done = process_queue(cfg, now=NOW)["done"]
    assert [d["status"] for d in done] == ["experiment", "rejected"]
    assert process_queue(cfg, now=NOW)["done"] == []
    view = lab.desk_view(cfg, "sector-momentum")
    assert view["status"] == "lab" and len(view["folds"]) >= 5 and "final" not in view
    sheet = view["tear_sheet"]
    assert sheet["variants"] == 4 and sheet["trials_family"] == 4 and sheet["windows"]["holdout_start"] == "2022-12-31"
    assert 0 <= sheet["pbo"] <= 1 and sheet["deflated_sharpe"] is not None
    assert {h["years"] for h in sheet["horizons"]} == {3, 5}
    assert set(view["analyses"]) == {"param_sensitivity", "regime_split", "turnover_cost", "factor_regression"}
    assert all("holdout" not in json.dumps(f) for f in view["folds"])
    assert lab.desk_view(cfg, "pick-nvda")["rejected"]
    reviews = lab.pending_reviews(cfg, now=NOW)
    assert {(r["strategy_id"], r["kind"]) for r in reviews} == {("sector-momentum", "experiment"), ("pick-nvda", "rejected")}
    assert RealLab().features(cfg) and RealLab().desk_view(cfg, "sector-momentum")["version"] == 1

    changed = SPEC | {"title": "Sector momentum, edited"}
    queue(cfg, experiment(spec=changed), "003-sector-momentum-v1-experiment.json")
    queue(cfg, {"request": "finalize", "strategy_id": "sector-momentum", "version": 1}, "004-sector-momentum-v1-finalize.json")
    queue(cfg, {"request": "finalize", "strategy_id": "sector-momentum", "version": 1}, "005-sector-momentum-v1-finalize.json")
    done = process_queue(cfg, now=NOW)["done"]
    assert [d["status"] for d in done] == ["rejected", "finalize", "rejected"]
    final = lab.desk_view(cfg, "sector-momentum")["final"]
    assert final["verdict"] in ("pass", "fail", "inconclusive") and final["holdout"]["start"] >= "2022-12-30"
    assert final["post_cutoff"]["cutoff"] == "2026-06-30" and final["post_cutoff"]["days"] == 0
    assert final["bars"]["factor"] is None and set(final["bars"]) >= {"excess_interval", "deflated_sharpe", "pbo", "holdout"}
    conn = ledger(cfg)
    kinds = {r[0] for r in conn.execute("SELECT DISTINCT kind FROM strategy_trials")}
    conn.close()
    assert kinds == {"train", "test", "full", "holdout"}

    client = app_client(packages=["engine"])
    listed = client.get("/api/lab/strategies").json()
    assert [s["id"] for s in listed["strategies"]] == ["sector-momentum"] and listed["grammar"]["entry"]
    assert listed["strategies"][0]["hypothesis"] == SPEC["hypothesis"] and "spec" not in listed["strategies"][0]
    detail = client.get("/api/lab/strategies/sector-momentum").json()
    assert detail["final"]["verdict"] == final["verdict"] and set(detail["spec"]) == {*lab.SPEC_FIELDS, "written_at", "model"}
    assert (
        detail["spec"]["title"] == SPEC["title"] and detail["spec"]["predicted_effect"] == SPEC["predicted_effect"] and detail["spec"]["entry"] == SPEC["entry"]
    )
    assert detail["spec"]["model"] and detail["spec"]["written_at"]
    assert lab.desk_view(cfg, "pick-nvda")["spec"] is None
    assert client.get("/api/lab/strategies/nobody").status_code == 404


FIXED = SPEC | {"id": "fixed-three", "signals": [{"metric_id": "ret", "window": "126d", "transform": "rank"}], "entry": "top 3 by rank", "params": {}}
NO_VARIANT = "No variant met the constraints in any fold."


def test_a_strategy_with_nothing_to_tune_is_judged_on_its_numbers(cfg):
    write_lab_db(cfg)
    queue(cfg, experiment(spec=FIXED, grid={}), "001-fixed-three-v1-experiment.json")
    queue(cfg, {"request": "finalize", "strategy_id": "fixed-three", "version": 1}, "002-fixed-three-v1-finalize.json")
    queue(cfg, experiment(spec=SPEC | {"id": "never-fits", "constraints": SPEC["constraints"] | {"max_turnover": 0.0001}}), "003-never-fits-v1-experiment.json")
    queue(cfg, {"request": "finalize", "strategy_id": "never-fits", "version": 1}, "004-never-fits-v1-finalize.json")
    done = process_queue(cfg, now=NOW)["done"]
    assert [d["status"] for d in done] == ["experiment", "finalize", "experiment", "finalize"]
    view = lab.desk_view(cfg, "fixed-three")
    assert view["tear_sheet"]["variants"] == 1 and all(f["params"] == {} for f in view["folds"])
    final = view["final"]
    assert final["params"] == {} and final["note"] != NO_VARIANT and final["verdict"] in ("pass", "fail", "inconclusive")
    assert final["holdout"]["start"] >= "2022-12-30" and set(final["bars"]) >= {"excess_interval", "deflated_sharpe", "pbo", "holdout"}
    never = lab.desk_view(cfg, "never-fits")
    assert all(f["params"] is None for f in never["folds"])
    assert (never["final"]["verdict"], never["final"]["note"], never["final"]["bars"], never["status"]) == ("fail", NO_VARIANT, {}, "failed")


def test_paper_portfolio_steps_and_graduates(cfg, monkeypatch):
    write_lab_db(cfg)
    conn = ledger(cfg)
    conn.close()
    queue(cfg, experiment(grid={"top_n": [3], "lookback": [126]}), "001-exp.json")
    queue(cfg, {"request": "finalize", "strategy_id": "sector-momentum", "version": 1}, "002-fin.json")
    process_queue(cfg, now=NOW)
    led = connect(ledger_path(cfg))
    with led:
        led.execute("UPDATE strategies SET status='paper'")
        row = led.execute("SELECT result_at, body FROM lab_results WHERE kind='finalize'").fetchone()
        body = json.loads(row["body"]) | {"paper_start": "2024-12-31", "params": {"top_n": 3, "lookback": 126}}
        led.execute("UPDATE lab_results SET body=? WHERE kind='finalize'", (json.dumps(body),))
    led.close()
    write_lab_db(cfg, end="2025-07-31")
    desk = connect(cfg.desk_db)
    schema.apply(desk)
    first = paper.run(cfg, desk)["paper"][0]
    rows = desk.execute("SELECT count(*) FROM paper_trades").fetchone()[0]
    stored = [dict(r) for r in desk.execute("SELECT * FROM paper_verdicts")]
    assert first["days"] == 212 and rows > 0
    assert [(v["checkpoint"], v["as_of"]) for v in stored] == [(182, "2025-07-01")] and stored[0]["events"] == paper._buys(
        [tuple(r)[2:] for r in desk.execute("SELECT * FROM paper_trades")], "2025-07-01"
    )
    assert first["status"] == gate.STATUS[stored[0]["verdict"]]
    view = lab.desk_view(cfg, "sector-momentum")
    summary = json.loads(view["paper"]["summary"])
    assert view["paper"]["status"] == first["status"] and summary["benchmark"] == "SPY"
    upcoming = None if first["status"] == "retired" else {"day": 273, "on": "2025-09-30"}
    assert summary["gate"]["verdict"]["checkpoint"] == 182 and summary["gate"]["next_checkpoint"] == upcoming
    assert summary["gate"]["min_events"] == 30 and summary["gate"]["family_size"] == 1 and summary["gate"]["bars"] is (body["verdict"] == "pass")
    assert [e["strategy_id"] for e in lab.eligible(cfg)] == (["sector-momentum"] if first["status"] == "eligible" else [])
    write_lab_db(cfg, end="2025-08-29")
    again = paper.run(cfg, desk)["paper"][0]
    assert again["days"] == 241 and again["status"] == first["status"]
    assert [dict(r) for r in desk.execute("SELECT * FROM paper_verdicts")] == stored
    desk.close()


def test_trials_count_across_a_family_and_across_nights(cfg):
    write_lab_db(cfg)
    grid = {"top_n": [1, 3], "lookback": [63, 126]}
    queue(cfg, experiment(spec=SPEC | {"id": "drift-one"}, grid=grid), "001-drift-one.json")
    queue(cfg, experiment(), "002-sector-momentum.json")
    process_queue(cfg, now=NOW)
    queue(cfg, experiment(spec=SPEC | {"id": "drift-two", "rebalance": "quarterly"}, grid=grid), "003-drift-two.json")
    queue(
        cfg,
        experiment(spec=SPEC | {"id": "slow-drift", "parent_id": "drift-two", "rebalance": "weekly"}, grid={"top_n": [3], "lookback": [126]}),
        "004-slow.json",
    )
    process_queue(cfg, now=NOW + timedelta(days=1))
    sheets = {sid: lab.desk_view(cfg, sid)["tear_sheet"] for sid in ("drift-one", "drift-two", "slow-drift", "sector-momentum")}
    assert [sheets[sid]["trials_family"] for sid in ("drift-one", "drift-two", "slow-drift", "sector-momentum")] == [4, 8, 9, 4]
    conn = ledger(cfg)
    parents = {r["id"]: r["parent_id"] for r in conn.execute("SELECT id, parent_id FROM strategies")}
    assert parents == {"drift-one": None, "drift-two": "drift-one", "slow-drift": "drift-two", "sector-momentum": None}
    assert runner.family_ids(conn, "drift-one") == ["drift-one", "drift-two", "slow-drift"] and runner.family_ids(conn, "sector-momentum") == [
        "sector-momentum"
    ]
    assert runner.family_trials(conn, "insider-new") == 0 and runner.family_parent(conn, "insider-new") is None
    wide = runner.family_sharpe_var(conn, "drift-two")
    conn.close()
    assert wide > 0
    alone = SPEC | {"id": "solo-two", "rebalance": "quarterly"}
    queue(cfg, experiment(spec=alone, grid=grid), "005-solo.json")
    process_queue(cfg, now=NOW + timedelta(days=2))
    solo = lab.desk_view(cfg, "solo-two")["tear_sheet"]
    assert solo["trials_family"] == 4 and solo["deflated_sharpe"] >= sheets["drift-two"]["deflated_sharpe"]


def test_engine_export_writes_the_lab_copy(cfg, mirror):
    seed(mirror)
    run_holdings(cfg)
    desk = connect(cfg.desk_db)
    with desk:
        desk.executemany(
            "INSERT INTO price_bars (symbol, date, open, close, adj_close) VALUES ('SPY', ?, 99, 100, 100)", [(d,) for d in ("2026-11-02", "2026-11-03")]
        )
    desk.close()
    result = run_lab_export(cfg)
    assert result["ok"] and result["paper"] == []
    data = load(data_path(cfg))
    assert data.kinds["FXAIX"] == "fund" and data.kinds["ACME"] == "stock" and data.plan_mix == {"FXAIX": 0.8, "VXUS": 0.2}
    assert data.series["SPY"].open_adj[0] == 99 and data.end == "2026-11-03"
    assert result["held_mix"] == 2 and data.held_mix == {"FXAIX": 0.8333, "ACME": 0.1667}
    assert data.settings["held_mix_covered"] == "1.0" and data.settings["held_mix_as_of"] == "2026-11-04"
    assert json.loads(held_path(cfg).read_text()) == {"as_of": "2026-11-04", "covered": 1.0, "weights": {"ACME": 0.1667, "FXAIX": 0.8333}}


def served_to_a_worker(cfg, tmp_path) -> sqlite3.Connection:
    assert snapshots.sources(cfg) == {"lab": data_path(cfg)}
    taken = snapshots.take(cfg, "lab")
    target = tmp_path / "worker" / "lab.db"
    target.parent.mkdir()
    snapshots.unpack(snapshots.path_of(cfg, taken["sha256"]), target, taken["sha256"])
    assert [p.name for p in target.parent.iterdir()] == ["lab.db"]
    return sqlite3.connect(target)


def test_nothing_about_what_is_held_or_planned_is_in_the_file_a_worker_downloads(cfg, mirror, tmp_path):
    seed(mirror)
    funds = [{"ticker": "FXAIX", "target_weight": 0.6125}, {"ticker": "ACME", "target_weight": 0.3875}]
    mirror.put("plans", "p2", {"loadedAt": "2026-11-05T00:00:00Z", "plan": {"funds": funds}})
    mirror.pull("2026-11-05T13:00:00Z")
    run_holdings(cfg)
    desk = connect(cfg.desk_db)
    add_symbols(desk, ["FXAIX"], "held")
    add_symbols(desk, ["ACME"], "plan")
    add_symbols(desk, ["NEWCO"], "watch")
    add_symbols(desk, ["VXUS"], "past")
    add_symbols(desk, ["BIGCO", "MSFT"], "held")
    with desk:
        days = ("2026-11-02", "2026-11-03", "2026-11-04")
        for sym in ("BIGCO", "OTHERCO", "MSFT"):
            desk.executemany("INSERT INTO price_bars (symbol, date, open, close, adj_close) VALUES (?, ?, 50, 51, 51)", [(sym, d) for d in days])
        listed = (
            "INSERT INTO public_stocks VALUES (?, ?, ?, 5e10, '2011-06-30', '', ?, 'sec_list', '2005-01-03', '2026-11-04', ?, 1, '2026-11-05T15:30:00+00:00')"
        )
        desk.executemany(listed, [(1, 11, "Big Co", "BIGCO", "priced"), (2, 12, "Other Co", "OTHERCO", "priced"), (3, 13, "Lost Co", "LOSTCO", "missing")])
        reported = (("2025-12-31", "2026-01-28"), ("2026-03-31", "2026-04-28"), ("2026-06-30", "2026-07-28"), ("2026-09-30", "2026-11-03"))
        for sym in ("BIGCO", "ACME", "FXAIX", "NEWCO"):
            desk.executemany("INSERT INTO av_quarters VALUES (?, ?, ?, 0.51, 0.5, 100, 40, 20, 15)", [(sym, end, day) for end, day in reported])
            desk.execute("INSERT INTO av_fetches VALUES (?, '2026-11-04T02:10:00+00:00', 4, NULL)", (sym,))
    desk.close()
    result = run_lab_export(cfg)
    assert result["held_mix"] == 2 and held_path(cfg).exists() and result["public_stocks"] == 2 and result["kept_on_box"] == 2
    assert json.loads(plan_path(cfg).read_text()) == {"weights": {"ACME": 0.3875, "FXAIX": 0.6125}}
    out = served_to_a_worker(cfg, tmp_path)
    tables = [r[0] for r in out.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    columns = [c[1] for t in tables for c in out.execute(f"PRAGMA table_info({t})")]
    assert not any(word in name for word in ("held", "plan", "weight") for name in (*tables, *columns))
    symbols = {r[0]: (r[1], r[2]) for r in out.execute("SELECT symbol, kind, role FROM symbols")}
    assert symbols["FXAIX"] == ("fund", "universe") and symbols["VXUS"] == ("fund", "benchmark") and symbols["MSFT"][1] == "universe"
    assert not {"held", "watch", "past", "plan"} & {role for _, role in symbols.values()}
    assert symbols["BIGCO"] == symbols["OTHERCO"] == ("stock", "public")
    assert not {"ACME", "NEWCO"} & (set(symbols) | {r[0] for r in out.execute("SELECT DISTINCT symbol FROM bars")})
    lists = {"BIGCO", "OTHERCO"} | set(QUALITY) | {r[0] for r in out.execute("SELECT symbol FROM smallcap")}
    assert {s for s, (kind, _) in symbols.items() if kind not in ("fund", "etf")} <= lists
    assert {r[0] for r in out.execute("SELECT DISTINCT symbol FROM bars")} == set(symbols)
    cover = json.loads(out.execute("SELECT value FROM settings WHERE key='public_coverage'").fetchone()[0])
    assert cover == {
        "as_of": "2011-06-30",
        "tests_from": "2012-01-03",
        "listed": 3,
        "priced": 2,
        "loading": 0,
        "missing": 1,
        "stopped": 0,
        "pct": 66.7,
        "enough": False,
    }
    assert out.execute("SELECT * FROM fundamentals").fetchall() == [("BIGCO", "2026-11-03", 0.04, 0.2)] and result["public_figures"] == 1
    figures = json.loads(out.execute("SELECT value FROM settings WHERE key=?", (fund.COVERAGE,)).fetchone()[0])
    assert (figures["listed"], figures["asked"], figures["loading"]) == (2, 1, 0) and figures[fund.MARGIN] == {
        "have": 1,
        "from": None,
        "earliest": "2026-11-03",
        "median": "2026-11-03",
    }
    sizes = json.loads(out.execute("SELECT value FROM settings WHERE key='public_sizes'").fetchone()[0])
    assert sizes == {"BIGCO": [5e10, "2011-06-30"], "OTHERCO": [5e10, "2011-06-30"]}
    words = " ".join(str(v) for t in tables if t != "bars" for r in out.execute(f"SELECT * FROM {t}") for v in r)
    out.close()
    assert not any(word in words for word in ("held", "plan", "individual", "0.8333", "0.1667", "0.6125", "0.3875"))
    worker_side = load(tmp_path / "worker" / "lab.db")
    assert worker_side.held_mix == {} and worker_side.plan_mix == {} and "held_mix_as_of" not in worker_side.settings
    box = load(data_path(cfg))
    assert box.plan_mix == {"ACME": 0.3875, "FXAIX": 0.6125} and own_path(cfg).exists()
    assert set(box.series) - set(worker_side.series) == {"ACME", "NEWCO"} and box.kinds["ACME"] == "stock" and set(box.held_mix) == {"FXAIX", "ACME"}
    assert box.series["BIGCO"].adj == worker_side.series["BIGCO"].adj and box.calendar == worker_side.calendar
    assert box.calendar_for("screen") == worker_side.calendar_for("screen")
    for sid, why in (("lib-as-held", "no held mix"), ("lib-plan-mix", "no plan mix")):
        request = shelf.request(next(e for e in shelf.LIBRARY if e["id"] == sid), "2026-11-12T00:00:00+00:00")
        with pytest.raises(SpecError, match=why):
            parse(request["spec"], worker_side)
        assert runner.sims(tmp_path / "worker" / "lab.db", request)["status"] == "nothing_to_simulate"


def test_with_a_plan_loaded_a_test_judged_against_it_stays_on_the_box(cfg):
    write_lab_db(cfg)
    own = experiment(spec=SPEC | {"id": "against-the-plan"})
    named = experiment(spec=SPEC | {"id": "against-spy", "benchmark": "SPY"})
    assert "benchmark" not in own["spec"] and not local_only(own["spec"]) and local_only(own["spec"], plan=True)
    assert not local_only(named["spec"], plan=True) and not local_only({"universe": {"type": "french", "set": "size_10"}}, plan=True)
    queue(cfg, own, "001-own.json")
    queue(cfg, named, "002-named.json")
    made = store.add_worker(cfg, "Horizon")
    store.beat(cfg, made["id"], {}, now=NOW)
    plan_path(cfg).write_text(json.dumps({"weights": {"XLK": 0.5, "XLE": 0.5}}))
    assert kinds.offer_queue(cfg, now=NOW) == {"offered": 1, "wait_minutes": 10.0}
    assert list(simcache.read_offers(cfg)["files"]) == ["002-named.json"]
    plan_path(cfg).unlink()
    assert kinds.offer_queue(cfg, now=NOW)["offered"] == 1 and sorted(simcache.read_offers(cfg)["files"]) == ["001-own.json", "002-named.json"]


def test_the_held_mix_leaves_out_what_nothing_prices_and_goes_when_nothing_is_held(cfg, mirror):
    seed(mirror)
    run_holdings(cfg)
    desk = connect(cfg.desk_db)
    with desk:
        desk.execute("DELETE FROM prices_daily WHERE symbol='ACME'")
    desk.close()
    run_lab_export(cfg)
    data = load(data_path(cfg))
    assert data.held_mix == {"FXAIX": 1.0} and data.settings["held_mix_covered"] == "0.83"
    desk = connect(cfg.desk_db)
    with desk:
        desk.execute("DELETE FROM holdings_daily WHERE is_cash=0")
    desk.close()
    assert run_lab_export(cfg)["held_mix"] == 0 and not held_path(cfg).exists()
    assert load(data_path(cfg)).held_mix == {}


def test_a_held_mix_experiment_is_never_offered_and_runs_on_the_box(cfg):
    write_lab_db(cfg)
    held_path(cfg).write_text(json.dumps({"as_of": "2024-12-31", "covered": 1.0, "weights": {"SPY": 0.6, "XLK": 0.4}}))
    as_held = shelf.request(next(e for e in shelf.LIBRARY if e["id"] == "lib-as-held"), "2025-01-02T00:00:00+00:00")
    queue(cfg, experiment(), "001-exp.json")
    queue(cfg, as_held, "002-lib-as-held-v1-experiment.json")
    made = store.add_worker(cfg, "Horizon")
    store.beat(cfg, made["id"], {}, now=NOW)
    assert kinds.offer_queue(cfg, now=NOW) == {"offered": 1, "wait_minutes": 10.0}
    assert list(simcache.read_offers(cfg)["files"]) == ["001-exp.json"]
    assert [j["inputs"]["spec"]["id"] for j in store.in_state(cfg, "queued")] == ["sector-momentum"]
    refused = runner.sims(data_path(cfg), as_held)
    assert refused["status"] == "nothing_to_simulate" and refused["rows"] == []
    worker_round(cfg)
    out = process_queue(cfg, now=NOW + timedelta(minutes=2))
    assert [(d["file"], d["status"]) for d in out["done"]] == [("001-exp.json", "experiment"), ("002-lib-as-held-v1-experiment.json", "experiment")]
    assert out["cache"]["computed"] > 0 and shelf.view(cfg)["counts"]["hindsight"] == 1


def test_lab_views_before_anything_ran(cfg):
    assert lab.strategies(cfg) == [] and lab.pending_reviews(cfg) == [] and lab.eligible(cfg) == []
    with pytest.raises(lab.NotReady):
        lab.desk_view(cfg, "x")
    with pytest.raises(lab.NotReady):
        process_queue_needs_data(cfg)


def process_queue_needs_data(cfg):
    folder = cfg.data_dir / "lab" / "queue"
    folder.mkdir(parents=True, exist_ok=True)
    return process_queue(cfg)


# ---- Memory: compact series, shared workers, streamed export ----


def test_loaded_series_are_compact_and_find_days_like_a_dict(cfg):
    days = write_lab_db(cfg, drop=("XLK",))
    conn = sqlite3.connect(data_path(cfg))
    conn.execute("DELETE FROM bars WHERE symbol='XLE' AND date=?", (days[10],))
    conn.commit()
    conn.close()
    data = load(data_path(cfg))
    spy, xle, xlk = data.series["SPY"], data.series["XLE"], data.series["XLK"]
    assert isinstance(spy.adj, array) and isinstance(spy.open_adj, array) and isinstance(spy.volume, array)
    assert spy.dates == days and spy.dates[5] is xle.dates[5] and len(spy.index) == len(days)
    assert spy.index[days[10]] == 10 and spy.index.get(days[-1]) == len(days) - 1 and days[3] in spy.index
    assert xle.index.get(days[10]) is None and xle.index[days[11]] == 10 and days[10] not in xle.index and len(xle.index) == len(days) - 1
    assert xlk.index.get(days[-1]) is None and xlk.index.get("1999-01-04") is None and xlk.index.get(days[-401]) == len(days) - 401
    assert list(xle.index) == xle.dates
    with pytest.raises(KeyError):
        xle.index[days[10]]


def test_workers_share_the_loaded_data_and_match_one_worker(cfg, monkeypatch):
    write_lab_db(cfg)
    data = load(data_path(cfg))
    spec = parse(SPEC, data)
    jobs = [({"top_n": n, "lookback": k}, "2015-01-02", "2017-12-29", 1.0) for n in (1, 2, 3) for k in (63, 126)]
    alone = runner._run_many(cfg, data, spec, jobs)
    monkeypatch.setenv("DESK_LAB_WORKERS", "3")
    monkeypatch.setattr(runner, "load", lambda path: pytest.fail("a worker reloaded the lab data"))
    assert runner._run_many(cfg, data, spec, jobs) == alone


def test_the_lab_lets_go_of_a_night_s_data_so_the_next_night_never_loads_beside_it(cfg, monkeypatch):
    write_lab_db(cfg)
    jobs = [({"top_n": n, "lookback": k}, "2015-01-02", "2017-12-29", 1.0) for n in (1, 2, 3) for k in (63, 126)]
    for workers in ("1", "3"):
        monkeypatch.setenv("DESK_LAB_WORKERS", workers)
        data = load(data_path(cfg))
        seen = weakref.ref(data)
        assert len(runner._run_many(cfg, data, parse(SPEC, data), jobs)) == 6
        assert runner._DATA is None and runner._SPEC is None
        del data
        gc.collect()
        assert seen() is None
    data = load(data_path(cfg))
    with pytest.raises(KeyError):
        runner._compute(data, parse(SPEC, data), [({"top_n": 1}, "2015-01-02", "2017-12-29", 1.0)])
    assert runner._DATA is None and runner._SPEC is None


def test_each_work_night_records_its_own_peak_and_how_many_copies_of_the_data_it_held(cfg, app_client):
    write_lab_db(cfg)
    assert "memory" not in process_queue(cfg, now=NOW) and shelf.nights(cfg) == []
    gc.collect()
    before = lab_data.copies()
    queue(cfg, experiment(), "001-sector-momentum-v1-experiment.json")
    first = process_queue(cfg, now=NOW)
    assert (
        first["memory"]["copies"] == before + 1
        and first["memory"]["peak_mb"] > 0
        and set(first["memory"]) == {"peak_mb", "copies", "group_peak_mb", "limit_mb"}
    )
    assert "memory" not in process_queue(cfg, now=NOW + timedelta(hours=1))
    kept = load(data_path(cfg))
    queue(cfg, experiment(spec=SPEC | {"id": "sector-momentum-two"}), "002-sector-momentum-two-v1-experiment.json")
    second = process_queue(cfg, now=NOW + timedelta(days=1))
    assert second["memory"]["copies"] == before + 2
    del kept
    gc.collect()
    assert lab_data.copies() == before
    rows = shelf.nights(cfg)
    assert [(r["at"][:10], r["files"], r["copies"] - before) for r in rows] == [("2025-01-03", 1, 2), ("2025-01-02", 1, 1)]
    assert all(r["peak_mb"] > 0 and r["seconds"] >= 0 for r in rows) and shelf.nights(cfg, limit=1) == rows[:1]
    assert app_client(packages=["engine"]).get("/api/lab/library").json()["nights"] == rows
    led = ledger(cfg)
    with led:
        led.executemany(
            "INSERT INTO lab_nights VALUES (?, 1, 1.0, 100, 1, NULL, NULL)",
            [(f"2024-{m:02d}-{d:02d}T06:00:00+00:00",) for m in range(1, 4) for d in range(1, 26)],
        )
    runner._night(led, NOW + timedelta(days=2), 3, 2.0, {"peak_mb": 120, "copies": 1, "group_peak_mb": 300, "limit_mb": 512})
    kept_rows = led.execute("SELECT count(*), min(at) FROM lab_nights").fetchone()
    led.close()
    assert (
        kept_rows[0] == runner.NIGHTS_KEPT
        and kept_rows[1] > "2024-01-18"
        and shelf.nights(cfg)[0] | {"at": ""}
        == {
            "at": "",
            "files": 3,
            "seconds": 2.0,
            "peak_mb": 120,
            "copies": 1,
            "group_peak_mb": 300,
            "limit_mb": 512,
        }
    )


def test_export_keeps_the_first_source_for_a_bar(cfg):
    desk = connect(cfg.desk_db)
    schema.apply(desk)
    with desk:
        desk.execute("INSERT INTO price_bars (symbol, date, open, close, adj_close, volume) VALUES ('IWM', '2026-11-02', 1, 2, 2, 10)")
        desk.execute("INSERT INTO prices_daily VALUES ('IWM', '2026-11-02', 9, 9, 'mirror')")
        desk.execute("INSERT INTO prices_daily VALUES ('IWM', '2026-11-03', 3, 3, 'mirror')")
        desk.executemany("INSERT INTO alpaca_bars VALUES ('IWM', ?, 7, 7, 7, 7, 7, 70, 7)", [("2026-11-03",), ("2026-11-04",)])
        desk.execute("INSERT INTO smallcap_months VALUES ('SMOL', '2026-11', 1e9, 1e6)")
        desk.execute("INSERT INTO alpaca_bars VALUES ('SMOL', '2026-11-04', 5, 5, 5, 5, 5, 50, 5)")
    result = export(cfg, desk, {}, {})
    desk.close()
    assert result["bars"] == 4 and result["small_caps"] == 1
    out = sqlite3.connect(data_path(cfg))
    got = out.execute("SELECT symbol, date, open, close, volume FROM bars ORDER BY symbol, date").fetchall()
    out.close()
    assert got == [
        ("IWM", "2026-11-02", 1.0, 2.0, 10.0),
        ("IWM", "2026-11-03", None, 3.0, None),
        ("IWM", "2026-11-04", 7.0, 7.0, 70.0),
        ("SMOL", "2026-11-04", 5.0, 5.0, 50.0),
    ]


# ---- Simulations as a repeatable job ----


def cached(cfg) -> list[str]:
    conn = sqlite3.connect(simcache.cache_path(cfg))
    try:
        return [r[0] for r in conn.execute("SELECT DISTINCT snapshot FROM sim_cache")]
    finally:
        conn.close()


def test_a_second_run_of_an_experiment_reuses_every_simulation(cfg, monkeypatch):
    write_lab_db(cfg)
    queue(cfg, experiment(), "001-exp.json")
    first = process_queue(cfg, now=NOW)
    assert first["cache"]["computed"] > 0
    conn = ledger(cfg)
    body = conn.execute("SELECT body FROM lab_results WHERE kind='experiment'").fetchone()[0]
    trials = conn.execute("SELECT count(*) FROM strategy_trials").fetchone()[0]
    conn.execute("DELETE FROM queue_done")
    conn.commit()
    conn.close()
    monkeypatch.setattr(runner, "_job", lambda args: pytest.fail("a cached simulation was run again"))
    again = process_queue(cfg, now=NOW)
    assert again["cache"] == {"hits": first["cache"]["hits"] + first["cache"]["computed"], "computed": 0}
    conn = ledger(cfg)
    assert conn.execute("SELECT body FROM lab_results WHERE kind='experiment'").fetchone()[0] == body
    assert conn.execute("SELECT count(*) FROM strategy_trials").fetchone()[0] == trials
    conn.close()


def test_a_worker_result_is_checked_then_fills_the_cache(cfg, monkeypatch):
    write_lab_db(cfg)
    request = experiment()
    result = runner.sims(data_path(cfg), request)
    assert result["kind"] == "lab.sims" and result["status"] == "experiment" and result == runner.sims(data_path(cfg), request)
    assert not ledger_path(cfg).exists()
    assert all(simcache.problems(r, result["snapshot"], parse(SPEC).hash) is None for r in result["rows"])
    staged = simcache.stage(cfg, result)
    assert staged["ok"] and staged["rows"] == len(result["rows"]) and simcache.stage(cfg, result)["file"] == staged["file"]
    queue(cfg, request, "001-exp.json")
    calls = []
    real = runner._job
    monkeypatch.setattr(runner, "_job", lambda args: calls.append(args) or real(args))
    out = process_queue(cfg, now=NOW)
    assert out["sims"] == [{"file": staged["file"], "status": "stored", "rows": len(result["rows"]), "new": len(result["rows"])}]
    assert len(calls) == simcache.SPOT_CHECKS and out["cache"]["computed"] == 0 and out["cache"]["hits"] >= len(result["rows"])
    assert simcache.staged(cfg) == []
    conn = ledger(cfg)
    assert json.loads(conn.execute("SELECT body FROM lab_results WHERE kind='experiment'").fetchone()[0])["status"] == "ok"
    conn.close()


def test_worker_results_that_do_not_check_out_are_dropped(cfg):
    write_lab_db(cfg)
    request = experiment()
    good = runner.sims(data_path(cfg), request)
    bent = json.loads(json.dumps(good))
    bent["rows"][0]["rets"][3] += 0.01
    relabelled = json.loads(json.dumps(good))
    relabelled["rows"][0]["params"] = {"top_n": 4, "lookback": 21}
    for bad in (bent | {"rows": bent["rows"][:1]}, relabelled, good | {"snapshot": "0" * 64}, good | {"rows": [{"key": "x"}]}):
        assert simcache.stage(cfg, bad)["ok"]
    assert simcache.stage(cfg, {"kind": "other"}) == {"ok": False, "error": "not a lab.sims result"}
    (simcache.queue_dir(cfg) / "sims-junk.json.gz").write_bytes(b"not gzip")
    out = process_queue(cfg, now=NOW)
    assert sorted(s["status"] for s in out["sims"]) == ["mismatch", "rejected", "rejected", "stale", "unreadable"]
    assert cached(cfg) == []


def test_the_cache_is_dropped_when_the_lab_data_changes(cfg):
    write_lab_db(cfg)
    queue(cfg, experiment(), "001-exp.json")
    process_queue(cfg, now=NOW)
    assert len(cached(cfg)) == 1
    write_lab_db(cfg, end="2025-01-03")
    queue(cfg, experiment(spec=SPEC | {"id": "other"}, grid={"top_n": [3], "lookback": [126]}), "002-exp.json")
    out = process_queue(cfg, now=NOW)
    assert out["cache"]["computed"] > 0 and cached(cfg) == [simcache.snapshot_hash(data_path(cfg))]
    assert not sqlite3.connect(ledger_path(cfg)).execute("SELECT 1 FROM sqlite_master WHERE name='sim_cache'").fetchone()


# ---- A worker on another machine ----


def worker_round(cfg):
    known = registry()
    job = store.lease(cfg, store.workers(cfg)[0]["id"], set(known))
    out = known[job["kind"]].run(job["inputs"], {"lab": data_path(cfg)})
    path = store.result_path(cfg, job["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(out, f)
    assert store.returned(cfg, job["id"], True, 1.0, 100, None) == "returned"
    return job, worker_apply(cfg)


def test_queued_experiments_go_to_an_online_worker_and_come_back_checked(cfg, monkeypatch):
    write_lab_db(cfg)
    queue(cfg, experiment(), "001-exp.json")
    queue(cfg, {"request": "finalize", "strategy_id": "sector-momentum", "version": 1}, "002-fin.json")
    assert kinds.offer_queue(cfg, now=NOW)["offered"] == 0 and not simcache.offers_path(cfg).exists()
    made = store.add_worker(cfg, "Horizon")
    store.beat(cfg, made["id"], {}, now=NOW)
    assert kinds.offer_queue(cfg, now=NOW) == {"offered": 1, "wait_minutes": 10.0}
    assert kinds.offer_queue(cfg, now=NOW + timedelta(seconds=30))["offered"] == 0 and len(store.in_state(cfg, "queued")) == 1
    held = process_queue(cfg, now=NOW + timedelta(minutes=1))
    assert held == {"ok": True, "done": [], "waiting_for_worker": ["001-exp.json", "002-fin.json"]}
    job, applied = worker_round(cfg)
    assert applied["saved"] == 1 and store.get(cfg, job["id"])["state"] == "done" and len(simcache.staged(cfg)) == 1
    real, calls = runner._job, []
    monkeypatch.setattr(runner, "_job", lambda args: calls.append(args) or real(args))
    out = process_queue(cfg, now=NOW + timedelta(minutes=2))
    assert [d["status"] for d in out["done"]] == ["experiment", "finalize"] and out["sims"][0]["status"] == "stored" and "job" not in out["sims"][0]
    assert out["cache"]["computed"] == 0 and len(calls) == simcache.SPOT_CHECKS and "waiting_for_worker" not in out


def test_the_lab_stops_waiting_for_a_worker_that_never_answers(cfg):
    write_lab_db(cfg)
    queue(cfg, experiment(), "001-exp.json")
    made = store.add_worker(cfg, "Horizon")
    store.beat(cfg, made["id"], {}, now=NOW)
    assert kinds.offer_queue(cfg, now=NOW)["offered"] == 1
    assert process_queue(cfg, now=NOW + timedelta(minutes=9))["waiting_for_worker"] == ["001-exp.json"]
    out = process_queue(cfg, now=NOW + timedelta(minutes=10))
    assert [d["status"] for d in out["done"]] == ["experiment"] and out["cache"]["computed"] > 0 and "waiting_for_worker" not in out


def test_offering_again_keeps_the_first_offer_time_and_adds_new_files(cfg):
    write_lab_db(cfg)
    queue(cfg, experiment(), "001-exp.json")
    made = store.add_worker(cfg, "Horizon")
    store.beat(cfg, made["id"], {}, now=NOW)
    assert kinds.offer_queue(cfg, now=NOW)["offered"] == 1
    queue(cfg, experiment(seed=8), "002-exp.json")
    for minute in range(1, 10):
        store.beat(cfg, made["id"], {}, now=NOW + timedelta(minutes=minute))
        assert kinds.offer_queue(cfg, now=NOW + timedelta(minutes=minute))["offered"] == (1 if minute == 1 else 0)
    body = simcache.read_offers(cfg)
    assert body["online_at"] == (NOW + timedelta(minutes=9)).isoformat(timespec="seconds") and len(store.in_state(cfg, "queued")) == 2
    assert [e["at"] for e in body["files"].values()] == [NOW.isoformat(timespec="seconds"), (NOW + timedelta(minutes=1)).isoformat(timespec="seconds")]
    assert process_queue(cfg, now=NOW + timedelta(minutes=9, seconds=30))["waiting_for_worker"] == ["001-exp.json", "002-exp.json"]
    out = process_queue(cfg, now=NOW + timedelta(minutes=10))
    assert [d["file"] for d in out["done"]] == ["001-exp.json"] and out["waiting_for_worker"] == ["002-exp.json"]
    assert list(simcache.open_offers(cfg, simcache.snapshot_hash(data_path(cfg)), NOW + timedelta(minutes=10))) == ["002-exp.json"]


def stamp(cfg, name, at):
    os.utime(cfg.data_dir / "lab" / "queue" / name, (at.timestamp(), at.timestamp()))


def test_the_lab_holds_a_just_queued_experiment_while_a_worker_is_around(cfg, monkeypatch):
    write_lab_db(cfg)
    made = store.add_worker(cfg, "Horizon")
    store.beat(cfg, made["id"], {}, now=NOW)
    assert kinds.offer_queue(cfg, now=NOW) == {"offered": 0, "wait_minutes": 10.0} and simcache.worker_seen(cfg, NOW + timedelta(minutes=5))
    queue(cfg, experiment(), "001-exp.json")
    queue(cfg, {"request": "finalize", "strategy_id": "sector-momentum", "version": 1}, "002-fin.json")
    stamp(cfg, "001-exp.json", NOW + timedelta(seconds=20))
    stamp(cfg, "002-fin.json", NOW + timedelta(seconds=20))
    held = process_queue(cfg, now=NOW + timedelta(seconds=40))
    assert held == {"ok": True, "done": [], "waiting_for_worker": ["001-exp.json", "002-fin.json"]}
    store.beat(cfg, made["id"], {}, now=NOW + timedelta(minutes=1))
    assert kinds.offer_queue(cfg, now=NOW + timedelta(minutes=1))["offered"] == 1
    worker_round(cfg)
    real, calls = runner._job, []
    monkeypatch.setattr(runner, "_job", lambda args: calls.append(args) or real(args))
    out = process_queue(cfg, now=NOW + timedelta(minutes=2))
    assert [d["status"] for d in out["done"]] == ["experiment", "finalize"] and out["sims"][0]["status"] == "stored"
    assert out["cache"]["computed"] == 0 and len(calls) == simcache.SPOT_CHECKS


def test_the_short_hold_ends_by_itself_and_needs_a_worker(cfg, monkeypatch):
    write_lab_db(cfg)
    queue(cfg, experiment(), "001-exp.json")
    stamp(cfg, "001-exp.json", NOW)
    assert [d["status"] for d in process_queue(cfg, now=NOW + timedelta(seconds=30))["done"]] == ["experiment"]
    made = store.add_worker(cfg, "Horizon")
    store.beat(cfg, made["id"], {}, now=NOW)
    kinds.offer_queue(cfg, now=NOW)
    queue(cfg, experiment(seed=8), "002-exp.json")
    queue(cfg, {"request": "finalize", "strategy_id": "sector-momentum", "version": 1}, "003-fin.json")
    stamp(cfg, "002-exp.json", NOW + timedelta(minutes=1))
    stamp(cfg, "003-fin.json", NOW + timedelta(minutes=1))
    assert process_queue(cfg, now=NOW + timedelta(minutes=3, seconds=59))["waiting_for_worker"] == ["002-exp.json", "003-fin.json"]
    monkeypatch.setenv(simcache.WAIT_ENV, "0")
    assert not simcache.just_queued(cfg.data_dir / "lab" / "queue" / "002-exp.json", NOW + timedelta(minutes=1))
    monkeypatch.delenv(simcache.WAIT_ENV)
    out = process_queue(cfg, now=NOW + timedelta(minutes=4))
    assert [d["status"] for d in out["done"]] == ["experiment", "finalize"] and "waiting_for_worker" not in out
    queue(cfg, experiment(seed=9), "004-exp.json")
    stamp(cfg, "004-exp.json", NOW + timedelta(minutes=7))
    assert not simcache.worker_seen(cfg, NOW + timedelta(minutes=7)) and len(process_queue(cfg, now=NOW + timedelta(minutes=7))["done"]) == 1
    queue(cfg, {"request": "finalize", "strategy_id": "sector-momentum", "version": 1}, "005-fin.json")
    stamp(cfg, "005-fin.json", NOW + timedelta(minutes=8))
    kinds.offer_queue(cfg, now=NOW + timedelta(minutes=8))
    assert "waiting_for_worker" not in process_queue(cfg, now=NOW + timedelta(minutes=8))


def test_a_wait_that_straddles_the_end_of_the_lab_hours_is_finished(cfg, monkeypatch):
    inside, outside = datetime(2025, 1, 2, 5, 59, tzinfo=ZoneInfo(cfg.timezone)), datetime(2025, 1, 2, 6, 3, tzinfo=ZoneInfo(cfg.timezone))
    answers = iter(
        [
            {"ok": True, "done": [], "waiting_for_worker": ["001-exp.json"]},
            {"ok": True, "done": [], "waiting_for_worker": ["001-exp.json"]},
            {"ok": True, "done": [{}]},
        ]
    )
    monkeypatch.setattr(lab_main, "once", lambda cfg: next(answers))
    assert lab_main.tick(cfg, False, outside) == (None, False)
    result, holding = lab_main.tick(cfg, False, inside)
    assert holding and result["waiting_for_worker"]
    assert lab_main.tick(cfg, holding, outside)[1] is True
    assert lab_main.tick(cfg, True, outside) == ({"ok": True, "done": [{}]}, False)
    assert lab_main.tick(cfg, False, outside) == (None, False)


def test_the_offer_job_is_light_and_runs_through_the_lab_hours(cfg):
    from desk.engine import __main__ as engine_main
    from desk.engine.jobs import JOBS

    (entry,) = [e for e in JOBS if isinstance(e, dict) and e["command"].endswith("lab-offer")]
    assert entry == {"schedule": "* 1-5 * * *", "command": "python -m desk.engine lab-offer", "heavy": False, "title": "Lab work to the worker"}
    assert engine_main.run_lab_offer(cfg) == {
        "ok": True,
        "library": {"queued": len(shelf.LIBRARY), "of": len(shelf.LIBRARY), "challengers": 0},
        "offered": 0,
        "note": "No worker is online, so the lab runs its queue itself.",
    }
    assert engine_main.run_lab_offer(cfg) == {"ok": True, "offered": 0, "note": "No worker is online, so the lab runs its queue itself."}
    (job,) = [j for j in scheduler.package_jobs(["engine"]) if j.name == "engine-lab-offer"]
    assert job.heavy is False and job.title == "Lab work to the worker"


def test_by_default_the_lab_keeps_its_whole_night_and_nothing_is_offered(cfg, monkeypatch):
    from desk.engine import __main__ as engine_main

    monkeypatch.delenv(kinds.TO_WORKER)
    write_lab_db(cfg)
    queue(cfg, experiment(), "001-exp.json")
    made = store.add_worker(cfg, "Horizon")
    store.beat(cfg, made["id"], {}, now=NOW)
    assert any(w["state"] == "online" for w in store.workers(cfg, NOW)) and not kinds.to_worker()
    assert kinds.offer_queue(cfg, now=NOW) == {"offered": 0, "note": kinds.ON_THIS_BOX}
    assert not store.in_state(cfg, "queued") and not simcache.offers_path(cfg).exists() and not simcache.worker_seen(cfg, NOW)
    out = engine_main.run_lab_offer(cfg)
    assert out["offered"] == 0 and out["note"] == kinds.ON_THIS_BOX and "DESK_" not in out["note"]
    ran = process_queue(cfg, now=NOW)
    assert "waiting_for_worker" not in ran and "001-exp.json" in [d["file"] for d in ran["done"]]
    for word, on in (("1", True), ("on", True), ("0", False), ("", False), ("off", False)):
        monkeypatch.setenv(kinds.TO_WORKER, word)
        assert kinds.to_worker() is on


def test_a_worker_result_is_staged_by_path_without_being_read(cfg, tmp_path):
    write_lab_db(cfg)
    result = tmp_path / "result.json.gz"
    with gzip.open(result, "wt", encoding="utf-8") as f:
        json.dump(runner.sims(data_path(cfg), experiment()), f)
    out = simcache.stage_file(cfg, result)
    assert out["ok"] and out["bytes"] == result.stat().st_size and [p.name for p in simcache.staged(cfg)] == [out["file"]] and result.exists()
    plain = tmp_path / "plain.json"
    plain.write_text("{}")
    assert simcache.stage_file(cfg, plain) == {"ok": False, "error": "the result is not a gzip file"}
    assert not simcache.stage_file(cfg, tmp_path / "missing.gz")["ok"]
    with pytest.raises(ValueError, match="not a gzip file"):
        kinds.accept(cfg, {}, plain)
    assert process_queue(cfg, now=NOW)["sims"][0]["status"] == "stored"


def test_a_large_worker_answer_is_cut_to_what_fits(cfg, monkeypatch):
    write_lab_db(cfg)
    whole = runner.sims(data_path(cfg), experiment())
    monkeypatch.setattr(simcache, "MAX_DAYS", 5000)
    part = runner.sims(data_path(cfg), experiment())
    assert part["partial"] and 0 < len(part["rows"]) < len(whole["rows"]) and "partial" not in whole
    assert sum(len(r["days"]) for r in part["rows"]) <= 5000 and all(r in whole["rows"] for r in part["rows"])
