import ast
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from desk.db import connect
from desk.decisions import flightplan
from desk.engine import household, schema, whatif
from tests.engine.test_fiplan import market, plan
from tests.engine.test_preflight import NOW

LAB = Path(__file__).parents[2] / "research" / "household"
TODAY = "2026-12-22"
KEPT = {"version": 3, "saved_at": "2026-12-22T00:00:00+00:00"}


def defaults():
    tree = ast.parse((LAB / "household.py").read_text())
    return next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "DEFAULTS")


def body(**over):
    return {
        "written": "2026-12-20",
        "first_check": "2027-01-08",
        "values": {k: {"value": v, "source": "invented"} for k, v in defaults().items()},
        "opening": [1000.0] * 11,
        "beta": [1.0] * 11,
        "vol": [0.2] * 11,
        "split": [0.8, 0, 0, 0.2, 0, 0, 0, 0],
        "first_rent": [1000, 1500, 1200],
        "first_util": [100, 100, 100],
        "weekly_now": [300.0] * 8 + [600.0] * 4,
        "weekly_before": [250.0] * 10,
        "cases": {
            "spending": {"as_now": {"name": "As now", "spend_level": 2000.0}, "less": {"spend_level": 1500.0}},
            "income": {"steady": {"move_rate": 0.1}},
            "extra": {"cushion": 1000.0},
        },
        "opening_is": ["never kept"],
    } | over


def test_the_desk_asks_for_every_number_the_model_reads():
    assert set(household.KEYS) | set(household.EVENTS) == set(defaults())
    assert {k: defaults()[k] for k in household.EVENTS} == household.EVENTS


def test_a_file_from_before_the_events_still_loads():
    old = body(values={k: v for k, v in body()["values"].items() if k not in household.EVENTS})
    out = household.build(KEPT | household.check(old), plan(), market(), TODAY)
    assert {k: out["data"]["params"][k] for k in household.EVENTS} == household.EVENTS


def test_the_page_gets_the_numbers_its_loop_takes():
    out = household.build(KEPT | household.check(body()), plan(), market(), TODAY)
    d = out["data"]
    assert out["status"] == "ok" and out["note"] is None and (out["as_of"], out["starts"], out["version"]) == ("2026-12-20", "2027-01", 3)
    assert set(d) == {"us", "geo", "now", "old", "checks", "opening", "split", "beta", "vol", "first", "params", "mark", "age_months"}
    assert (d["mark"], d["age_months"], d["params"]["goal"]) == (96, 444, 500000.0)
    assert len(d["us"]) == 720 and sum(d["now"]) / 12 == pytest.approx(1) and d["now"][-1] == 1.5 and d["first"] == [1000, 1500, 1200, 100, 100, 100]
    assert len(d["checks"]) == 360 and d["checks"][:4] == [2, 2, 2, 3] and max(d["checks"]) == 3 and sum(d["checks"][:12]) == 26
    assert out["cases"]["spending"] == [
        {"key": "as_now", "name": "As now", "over": {"spend_level": 2000.0}},
        {"key": "less", "name": "less", "over": {"spend_level": 1500.0}},
    ]
    assert "opening_is" not in json.dumps(out) and "extra" not in out["cases"]


def test_old_numbers_are_named_as_old():
    out = household.build(KEPT | household.check(body(written="2026-10-01")), plan(), market(), TODAY)
    assert out["status"] == "ok" and out["note"] == household.OLD.format(day="2026-10-01")


@pytest.mark.parametrize(
    ("kept", "flight", "rows", "note"),
    [
        (None, plan(), market(), household.NOT_LOADED),
        (body(), None, market(), household.NO_GOAL),
        (body(), plan(person={}), market(), household.NO_GOAL),
        (body(), plan(), market(60), household.NO_HISTORY),
    ],
)
def test_it_says_what_it_waits_for(kept, flight, rows, note):
    out = household.build(kept and KEPT | household.check(kept), flight, rows, TODAY)
    assert out["status"] == "not_ready" and out["note"] == note and "data" not in out


@pytest.mark.parametrize(
    ("over", "says"),
    [
        ({"values": {}}, "values lacks infl"),
        ({"values": body()["values"] | {"gross": {"value": None}}}, "values.gross must be a number"),
        ({"values": body()["values"] | {"gross": float("nan")}}, "values.gross must be a number"),
        ({"opening": [1.0]}, "opening must be a list of 11"),
        ({"split": [0.5] + [0.0] * 7}, "split must add up to 1"),
        ({"weekly_now": [1.0]}, "weekly_now must be a list of at least 8"),
        ({"weekly_now": [0.0] * 9}, "above zero"),
        ({"first_check": "2027-02-05"}, "first payday of a January"),
        ({"written": None}, "written must be a date"),
        ({"cases": {"income": {"x": {"wage": 1.0}}}}, "unknown values: wage"),
    ],
)
def test_a_file_with_a_wrong_number_is_refused_with_the_reason(over, says):
    with pytest.raises(household.HouseholdError, match=says):
        household.check(body(**over))


def test_the_route_stores_the_file_and_keeps_the_last_ones(cfg, app_client):
    client = app_client(packages=["engine"])
    url = "/api/engine/household"
    assert client.get(url).json()["note"] == household.NOT_LOADED
    assert client.put(url, json=body(opening=[])).status_code == 400 and client.put(url, json=body() | {"pad": "x" * household.MAX_BYTES}).status_code == 400
    for n in range(household.KEEP + 2):
        saved = client.put(url, json=body(opening=[1000.0 + n] * 11))
        assert saved.status_code == 200 and saved.json()["version"] == n + 1
    flightplan.save(cfg, plan(), now=NOW)
    conn = connect(cfg.desk_db)
    schema.apply(conn)
    with conn:
        for day, total, rf in market():
            conn.executemany(
                "INSERT INTO factors_daily (series, date, value) VALUES (?, ?, ?)", [("mkt_rf_m", day, (total - rf) * 100), ("rf_m", day, rf * 100)]
            )
    assert conn.execute("SELECT COUNT(*) FROM household_inputs").fetchone()[0] == household.KEEP
    conn.close()
    out = client.get(url).json()
    assert out["status"] == "ok" and out["data"]["opening"][0] == 1000.0 + household.KEEP + 1
    assert out["data"]["us"] == whatif.market(market(), 3.0, household.SINCE)["months"]


def test_a_load_can_be_taken_back(cfg, app_client):
    client = app_client(packages=["engine"])
    url = "/api/engine/household"
    assert client.delete(url).status_code == 404
    client.put(url, json=body())
    client.put(url, json=body(written="2026-12-21"))
    first, second = client.delete(url).json(), client.delete(url).json()
    assert (first["removed"], first["serving"]["version"], first["serving"]["written"]) == (2, 1, "2026-12-20")
    assert (second["removed"], second["serving"]) == (1, None)
    assert client.delete(url).status_code == 404 and client.get(url).json()["note"] == household.NOT_LOADED


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_browser_version_lives_the_same_lives_as_the_model():
    ran = subprocess.run(["node", str(LAB / "parity.mjs")], capture_output=True, text=True, timeout=120, check=False)
    assert ran.returncode == 0, ran.stdout + ran.stderr
    assert json.loads(ran.stdout) == {"scenes": 8, "wrong": 0, "first": []}


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_browser_version_runs_on_what_the_route_answers(tmp_path):
    sent = tmp_path / "answer.json"
    sent.write_text(json.dumps(household.build(KEPT | household.check(body()), plan(), market(), TODAY)))
    code = (
        f"import {{ engineFor }} from {json.dumps((LAB / 'household.mjs').as_uri())};import {{ readFileSync }} from 'node:fs';"
        f"const {{ data, cases }} = JSON.parse(readFileSync({json.dumps(str(sent))}));const engine = engineFor(data, {{ paths: 400 }});"
        "const said = cases.spending.map((c) => engine.answer({ ...c.over, policy: 1 }));let odd = '';"
        "try { engine.answer({ wage: 1 }) } catch (e) { odd = e.message }"
        "const [sooner, later] = [44, 46].map((age) => engine.answer({ ...cases.spending[0].over, policy: 1 }, 400, age));"
        "console.log(JSON.stringify({ said, sooner, later, odd, few: engine.answer({ ...cases.spending[0].over, policy: 1 }, 100).paths }))"
    )
    ran = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, timeout=120, check=False)
    assert ran.returncode == 0, ran.stderr
    out = json.loads(ran.stdout)
    now, less = out["said"]
    assert (now["paths"], out["few"], out["odd"]) == (400, 100, "The model has no wage.")
    assert less["share"] >= now["share"] and less["mid"]["age"] < now["mid"]["age"] and less["net"] > now["net"]
    assert now["early"]["month"] <= now["mid"]["month"] and 37 < now["mid"]["age"] < 57
    came = [m for m in now["arrive"] if m is not None]
    assert len(now["arrive"]) == 100 and came == sorted(came) and now["arrive"][: len(came)] == came and came[49] <= now["mid"]["month"] <= came[50]
    assert abs(sum(m <= 96 for m in came) - 100 * now["share"]) <= 1
    assert out["sooner"]["share"] <= now["share"] <= out["later"]["share"] and out["sooner"]["arrive"] == now["arrive"]
    assert [line["month"] for line in now["lines"][:2]] == [5, 11] and now["lines"][-1]["month"] >= 96 + 30
    assert all(line["p10"] <= line["p50"] <= line["p90"] for line in now["lines"])
