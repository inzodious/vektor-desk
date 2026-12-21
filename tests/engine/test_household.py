import importlib
import json
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("numba")
sys.path.insert(0, str(Path(__file__).parents[2] / "research" / "household"))
h = importlib.import_module("household")

INPUTS = {
    "values": {"gross": {"value": 90000.0}},
    "opening": [10000.0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    "split": [1.0, 0, 0, 0, 0, 0, 0, 0],
    "first_rent": [0, 0, 0],
    "first_util": [0, 0, 0],
    "weekly_now": [500.0],
    "weekly_before": [400.0],
    "cases": {},
}


@pytest.fixture
def lab(tmp_path):
    rows = ["month,total"] + [f"{1950 + i // 12}-{i % 12 + 1:02d},{0.006 + 0.03 * ((i * 7) % 5 - 2):.4f}" for i in range(600)]
    (tmp_path / "us_market_monthly.csv").write_text("\n".join(rows))
    (tmp_path / "inputs.json").write_text(json.dumps(INPUTS))
    h.load(tmp_path)


def test_draws_are_a_hash_so_two_scenarios_share_their_luck(lab):
    draws = [h.hash01(11, p, 0, 3) for p in range(4000)]
    assert abs(sum(draws) / 4000 - 0.5) < 0.02 and draws == [h.hash01(11, p, 0, 3) for p in range(4000)]
    a, _ = h.run(500)
    b, _ = h.run(500)
    assert (a == b).all()


def test_only_what_is_left_is_sent_so_the_card_is_never_carried(lab):
    calm = dict(layoff=0.0, spend_logsd=0.0, cash_start=3000.0, spend_level=2000.0, transfer=9000.0)
    fixed, guarded = (h.summary(h.run(500, policy=p, **calm)[0]) for p in (0, 1))
    assert fixed["carry_months"][1] > 60 and guarded["carry_months"] == [0.0, 0.0, 0.0] and guarded["sent_month"] < 9000


def test_more_spending_and_job_loss_both_push_the_date_back(lab):
    def age(**over):
        return h.summary(h.run(2000, policy=1, **over)[0])["med_age"]

    assert age(spend_level=1500.0) < age(spend_level=2500.0)
    assert age(layoff=0.0) <= age(layoff=0.0, force_layoff_month=8, force_layoff_len=12)


def test_a_crash_and_a_big_bill_each_cost_time(lab):
    calm, crash, bill = (h.run(1500, policy=1, **over)[0] for over in ({}, {"crash_month": 40, "crash_pct": 0.5}, {"cost_month": 40, "cost": 30000.0}))
    at = h.COL["at35"]
    assert np.median(crash[:, at]) < np.median(calm[:, at]) and np.median(bill[:, at]) < np.median(calm[:, at])
    assert (h.run(300, policy=1, crash_month=-1, cost_month=-1)[0] == h.run(300, policy=1)[0]).all()


def test_the_wide_run_reads_each_row_and_names_its_answers(lab):
    sweep = importlib.import_module("sweep")
    rng = np.random.default_rng(3)
    low, high = (np.array([d[i] for d in sweep.DIMS.values()]) for i in (0, 1))
    x = low + (high - low) * rng.random((60, len(low)))
    y = np.array([sweep.one(row, 60) for row in x])
    assert y.shape == (60, len(sweep.KEYS)) and (y[:, 0] <= y[:, 3]).all() and (y[:, 3] <= y[:, 4]).all()
    out = sweep.summary(x, y)
    assert out["scenarios"] == 60 and any(k.endswith("a month") for k in out["card_by_transfer"])


def test_a_kept_stock_is_a_case_of_its_own(lab):
    study = importlib.import_module("study")
    study.SPEND.update(a={"spend_level": 2000.0})
    study.INCOME.update(b={"move_rate": 0.1})
    study.N = 60
    assert {r["big_stock"] for r in study.held()} == set(study.HELD)


def test_the_numbers_the_browser_version_is_checked_against_are_current():
    fresh = json.loads(json.dumps(importlib.import_module("parity").made()))
    kept = json.loads((Path(h.__file__).parent / "parity.json").read_text())
    assert fresh["data"].keys() == kept["data"].keys() and fresh["data"]["params"] == kept["data"]["params"]
    for name, scene in kept["scenes"].items():
        for key, values in scene["rows"].items():
            assert fresh["scenes"][name]["rows"][key] == pytest.approx(values, rel=1e-6, abs=0.01), (name, key)
