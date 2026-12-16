import pytest

from desk.decisions.strategyboard import StrategyBoardError, check, current, load, save

BOARD = {
    "written": "2026-11-09",
    "prices_through": "2026-11-06",
    "is": "A statistical forecast, not a recommendation.",
    "fields": {"r12": "Chance of a gain in 12 months"},
    "verdicts": [{"key": "index", "name": "Index fund", "verdict": "The bar", "number": "60%"}],
    "ranked": [{"s": "AAA", "n": "Made-up Co", "k": "stock", "st": "passing", "r12": 0.6}],
    "holdings": [{"s": "BBB", "n": "Other Co", "rel": -0.1, "pl": -10}],
    "method": {"market_expected": 0.07},
    "paper": [{"id": "x"}],
}


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ([], "The strategy board must be one JSON object."),
        ({"prices_through": "2026-11-06"}, '"written" must be a date'),
        ({"written": "2026-11-09", "prices_through": "today"}, '"prices_through" must be a date'),
        (BOARD | {"ranked": {}}, '"ranked" must be a list of objects.'),
        (BOARD | {"holdings": [1]}, '"holdings" must be a list of objects.'),
        (BOARD | {"method": []}, '"method" must be an object.'),
    ],
)
def test_a_bad_board_is_refused_with_a_plain_reason(body, error):
    with pytest.raises(StrategyBoardError, match=error):
        check(body)


def test_the_board_is_kept_whole_with_its_versions(cfg, now, app_client):
    assert load(cfg) is None and current(cfg)["board"] is None
    client = app_client(packages=["decisions"])
    first = client.put("/api/decisions/strategy-board", json=BOARD).json()
    assert first == {"version": 1, "written": "2026-11-09", "prices_through": "2026-11-06", "unchanged": False, "ranked": 1, "holdings": 1, "verdicts": 1}
    assert client.put("/api/decisions/strategy-board", json=BOARD).json()["unchanged"] is True
    assert save(cfg, BOARD | {"prices_through": "2026-11-09"}, now=now)["version"] == 2
    assert load(cfg)["paper"] == [{"id": "x"}] and load(cfg)["prices_through"] == "2026-11-09"
    got = client.get("/api/decisions/strategy-board").json()
    assert (got["version"], got["written"], got["prices_through"], [v["version"] for v in got["versions"]]) == (2, "2026-11-09", "2026-11-09", [2, 1])
    assert got["board"]["ranked"][0]["s"] == "AAA"
    assert client.put("/api/decisions/strategy-board", content=b"{").json()["detail"] == "That is not JSON."
    assert client.put("/api/decisions/strategy-board", json={"written": "x"}).status_code == 400
    assert client.put("/api/decisions/strategy-board", content=b" " * (1024 * 1024 + 1)).status_code == 400
