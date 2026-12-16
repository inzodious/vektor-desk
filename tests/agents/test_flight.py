import json
from dataclasses import dataclass, field

import pytest

from desk.agents import advisor, briefs, discounts, flight, portfolio, store
from desk.agents.adapter import FakeAdapter
from desk.agents.pipeline import prepare, run_proposal_desk
from desk.agents.sources import NotReady, RealAdvisor
from tests.agents.agent_fakes import SLICE, FakeDecisions, FakeEngine, answer, m, proposal
from tests.agents.test_advisor import FakeAdvisor
from tests.agents.test_discounts import CASE, FakeScanner, Served, hit
from tests.agents.test_plans import fact as holding
from tests.agents.test_plans import go as plan_desk
from tests.agents.test_portfolio import analysis

LATER = "2099-04-09"
TODAY = "2099-02-10"
PLAN = {
    "plan": "Synthetic flight plan",
    "written": "2099-01-05",
    "buckets": [
        {"key": "funds", "name": "Index funds", "symbols": ["FUNDA", "FUNDB", "FUNDC"], "target": 80, "rule": "New money 80% here."},
        {"key": "sleeve", "name": "Company picks", "symbols": ["TICKA", "TICKB"], "cap": 15, "rule": "Seven gates first."},
        {"key": "moonshots", "name": "Moonshots", "symbols": ["ROKT"], "cap": 10, "rule": "No new money."},
    ],
    "caps": {"single_company_pct": 6, "moonshot_pct": 10, "stock_sleeve_pct": 15},
    "new_money": {
        "starts": LATER,
        "per_paycheck": 900,
        "split": {"FUNDA": 64, "FUNDB": 8, "FUNDC": 8, "TICKB": 10, "company_slot": 10},
        "gate": "Card paid in full.",
    },
    "breakthrough_rules": {"new_name": "Listed three years, cash-flow positive, at most 2%."},
    "holding_rules": ["No averaging down a company."],
    "checkpoints": [
        {"key": "trades", "date": "2099-02-20", "name": "Trades done", "pass": "ROKT under 10%", "source": "positions"},
        {"key": "birthday", "date": "every 07-12", "name": "Birthday check", "pass": "On the line", "source": "balances"},
        {"key": "old", "date": "2099-01-10", "name": "Already gone", "pass": "-", "source": "him"},
    ],
}
CAPS = {
    "as_of": TODAY,
    "total": 20000.0,
    "buckets": [
        {"key": "funds", "share_pct": 62.5, "value": 12500.0, "target_pct": 80.0, "cap_pct": None, "status": "under"},
        {"key": "sleeve", "share_pct": 12.5, "value": 2500.0, "target_pct": None, "cap_pct": 15.0, "status": "ok"},
        {"key": "moonshots", "share_pct": 25.0, "value": 5000.0, "target_pct": None, "cap_pct": 10.0, "status": "over"},
    ],
    "alerts": [
        {
            "id": "rokt_cap",
            "status": "act",
            "line": "ROKT is 25.0% of the account, past 10%.",
            "share_pct": 25.0,
            "cap_pct": 10.0,
            "symbols": ["ROKT"],
            "trim_usd": 3000.0,
        },
        {"id": "quiet", "status": "ok", "line": "Fine.", "share_pct": 1.0, "cap_pct": 6.0, "symbols": ["FUNDC"]},
    ],
    "no_buy": [{"symbol": "TICKB", "sold": "2099-01-20", "until": "2099-02-20", "line": "No TICKB buy until 2099-02-20."}],
}
STEPS = [
    {
        "id": "g1",
        "key": "card",
        "text": "Move $500 of cash to the bank and pay the card",
        "why": "The card costs more. Second sentence.",
        "symbol": None,
        "due": "2099-02-09",
        "until": "2099-02-12",
    },
    {
        "id": "g2",
        "key": "rokt-sell",
        "text": "Sell 300 ROKT by specific shares",
        "why": "Banks the loss.",
        "symbol": "ROKT",
        "due": "2099-02-21",
        "until": "2099-02-23",
    },
    {
        "id": "g3",
        "key": "rokt-proceeds",
        "text": "The same day ROKT sells, buy FUNDA $900 and FUNDB $100",
        "why": None,
        "symbol": None,
        "due": "2099-02-21",
        "until": "2099-02-23",
    },
    {"id": "g4", "key": "far", "text": "Ask for the yearly review", "why": None, "symbol": None, "due": "2099-12-01", "until": "2099-12-05"},
]


@dataclass
class Planned(FakeAdvisor):
    plan: dict | None = field(default_factory=lambda: PLAN)
    caps: dict = field(default_factory=lambda: CAPS)
    given: list = field(default_factory=lambda: STEPS)
    bands: list = field(default_factory=lambda: ["conviction-rokt"])

    def flight_plan(self, cfg):
        return self._maybe("flight_plan", self.plan)

    def flight_caps(self, cfg, plan):
        return self._maybe("caps", self.caps)

    def flight_steps(self, cfg):
        return self._maybe("steps", self.given)

    def band_rules(self, cfg):
        return self._maybe("band_rules", self.bands)


@pytest.fixture
def day(monkeypatch):
    monkeypatch.setattr(flight, "today", lambda cfg: TODAY)
    return TODAY


def planned_slice() -> dict:
    sections = dict(SLICE["sections"])
    sections["rules"] = [
        m("plan.rules", "conviction-rokt", "now", 1, "flag") | {"scope": "rule"},
        m("plan.rules", "no-margin-buys", "now", 1, "flag") | {"scope": "rule"},
        m("plan.single_stock", "all", "now", 31.0, "pct"),
    ]
    return SLICE | {"sections": sections}


# ---- Reading the plan ----


def test_the_plan_replaces_bands_catalog_and_old_weights_in_the_brief(cfg, day):
    prep = prepare(cfg, "plan_keeper", engine=FakeEngine(planned_slice()), decisions=FakeDecisions(), advice=Planned())
    sections = prep.slice_["sections"]
    assert "drift" not in sections and [i["scope_id"] for i in sections["rules"]] == ["no-margin-buys", "all"]
    idx = briefs.index(prep.slice_)
    assert idx["flight.bucket_share_pct:moonshots:now"] == 25.0 and idx["flight.bucket_target_pct:funds:now"] == 80.0
    assert idx["flight.alert_trim_usd:rokt_cap:now"] == 3000.0 and "flight.alert_share_pct:quiet:now" not in idx
    assert idx["flight.cap:stock_sleeve_pct:now"] == 15 and idx["flight.new_money_share:FUNDA:now"] == 64
    assert idx["flight.account_usd:all:now"] == 20000.0 and idx["flight.new_money_per_paycheck_usd:all:now"] == 900
    assert not any(k.startswith(("risk.", "catalog.")) for k in idx)
    shown = advisor.summary(prep.view)
    assert (shown["risk_band"], shown["catalog"], shown["convictions"]) == (None, [], [])
    plan = shown["flight"]
    assert plan["plan"] == {"name": "Synthetic flight plan", "written": "2099-01-05"} and plan["today"] == TODAY
    assert [b["status"] for b in plan["buckets"]] == ["under", "ok", "over"] and plan["buckets"][2]["rule"] == "No new money."
    assert [a["id"] for a in plan["alerts"]] == ["rokt_cap"] and plan["no_buy"][0]["symbol"] == "TICKB"
    assert plan["new_money"]["starts"] == LATER and plan["new_money"]["split"]["company_slot"] == 10
    assert [(s["id"], s["state"]) for s in plan["steps"]] == [("given:g1", "now"), ("given:g2", "ahead"), ("given:g3", "ahead")]
    assert plan["steps"][0]["why"] == "The card costs more."
    assert [c["key"] for c in plan["checkpoints"]] == ["trades", "birthday"] and plan["checkpoints"][1]["date"] == "2099-07-12"
    assert "His flight plan" in briefs.system_prompt("plan_keeper") and "With a flight plan" in briefs.prompt_file("plan_keeper")


def test_without_a_plan_the_desks_work_as_before(cfg, day):
    prep = prepare(cfg, "plan_keeper", engine=FakeEngine(planned_slice()), decisions=FakeDecisions(), advice=Planned(plan=None))
    assert "drift" in prep.slice_["sections"] and len(prep.slice_["sections"]["rules"]) == 3
    shown = advisor.summary(prep.view)
    assert shown["flight"] is None and shown["risk_band"]["band"] == 4 and shown["convictions"]
    assert prep.view["flight"] is None and advisor.gather(cfg, FakeAdvisor())["flight"] is None


def test_a_missing_piece_leaves_the_rest_of_the_plan(cfg, day):
    fv = advisor.gather(cfg, Planned(broken={"caps", "band_rules"}))["flight"]
    assert fv["missing"] == ["caps", "band_rules"] and fv["steps"] and fv["caps"] == {}
    assert flight.brief(fv)["buckets"][0] == {"key": "funds", "name": "Index funds", "symbols": ["FUNDA", "FUNDB", "FUNDC"], "rule": "New money 80% here."} | {
        "share_pct": None,
        "target_pct": None,
        "cap_pct": None,
        "status": None,
    }
    assert advisor.gather(cfg, Planned(broken={"flight_plan"}))["flight"] is None


def test_the_real_advisor_reads_the_stored_plan_and_steps(cfg):
    from desk.decisions import flightplan, given

    assert RealAdvisor().flight_plan(cfg) is None
    flightplan.save(cfg, {"plan": "Synthetic", "written": "2099-01-05", "checkpoints": [], "new_money": {"starts": LATER}})
    given.load(cfg, {"plan": "Synthetic", "written": "2099-01-05", "steps": [{"text": "Sell 3 ROKT", "from": "2099-02-21", "symbol": "ROKT"}]})
    fv = flight.gather(cfg, RealAdvisor(), TODAY)
    assert fv["plan"]["plan"] == "Synthetic" and [s["text"] for s in fv["steps"]] == ["Sell 3 ROKT"]
    assert fv["caps"].get("buckets") == [] and "band_rules" in fv["missing"] + ["band_rules"]


# ---- What the plan rules out ----


def test_plan_keeper_proposals_the_plan_rules_out_or_a_step_covers_never_reach_the_queue(cfg, day):
    route = proposal(numbers_used=[])
    rokt_trim = proposal(kind="trim", title="Trim ROKT back under its cap", symbol="ROKT", funding=None, numbers_used=[], order_ticket=None)
    rokt_alert = proposal(kind="alert", title="ROKT is past its cap", symbol="ROKT", funding=None, numbers_used=[], order_ticket=None)
    swap = proposal(kind="buy", title="Buy FUNDA with the ROKT proceeds", funding="sale_proceeds", numbers_used=[], order_ticket=None)
    margin = proposal(kind="hold_off", title="Hold off on buys while the debit is open", symbol=None, funding=None, numbers_used=[], order_ticket=None)
    decisions = FakeDecisions()
    fake = FakeAdapter({"plan_keeper": answer(route, rokt_trim, rokt_alert, swap, margin)})
    report = run_proposal_desk(cfg, "plan_keeper", engine=FakeEngine(planned_slice()), decisions=decisions, adapter=fake, advice=Planned(), trigger="console")
    assert report.status == "ok" and [p["title"] for _, _, p in decisions.created] == ["Hold off on buys while the debit is open"]
    assert [r[1] for r in decisions.rejected] == [
        "Your flight plan starts new money on Apr 9; until then spare cash follows your steps, next: Move $500 of cash to the bank and pay the card.",
        "Your flight plan already has this step: Sell 300 ROKT by specific shares (Feb 21 to 23).",
        "Your flight plan already has this step: Sell 300 ROKT by specific shares (Feb 21 to 23).",
        "Your flight plan already has this step: The same day ROKT sells, buy FUNDA $900 and FUNDB $100 (Feb 21 to 23).",
    ]
    payload = json.loads(fake.calls[0]["prompt"].split("\n\n", 1)[1])
    assert payload["advisor"]["flight"]["alerts"][0]["id"] == "rokt_cap" and payload["advisor"]["convictions"] == []
    assert "drift" not in payload["brief"]["sections"]


@pytest.mark.parametrize(
    ("p", "why"),
    [
        (proposal(symbol="ROKT"), "ROKT is past its cap in your flight plan, so no new money goes to it."),
        (proposal(kind="buy", symbol="TICKB", funding="cash"), "No TICKB buy until Feb 20: it would wash the loss from Jan 20."),
        (proposal(kind="buy", symbol="NEWCO", order_ticket=None), "Your flight plan sends new money only to FUNDA, TICKB, FUNDB and FUNDC."),
        (
            proposal(kind="deposit_route", symbol="FUNDC", funding="deposit"),
            "Your flight plan starts new money on Apr 9; until then spare cash follows your steps.",
        ),
        (proposal(kind="buy", symbol="FUNDC", funding="sale_proceeds", order_ticket=None), None),
        (proposal(kind="sell", symbol="TICKA", order_ticket=None), None),
        (proposal(kind="memo", symbol="NEWCO", order_ticket=None), None),
    ],
)
def test_each_rule_of_the_plan(p, why):
    fv = {"plan": PLAN, "today": "2099-02-15", "caps": CAPS, "steps": STEPS[1:], "band_rules": []}
    assert flight.problem(p, fv, "2099-02-15") == why
    assert flight.problem(p, None, "2099-02-15") is None


def test_after_new_money_starts_a_route_to_the_split_goes_through(cfg):
    fv = {"plan": PLAN | {"new_money": PLAN["new_money"] | {"starts": "2000-01-01"}}, "today": TODAY, "caps": CAPS, "steps": [], "band_rules": []}
    assert flight.problem(proposal(symbol="fundb"), fv, TODAY) is None
    assert flight.problem(proposal(symbol="FUNDB", order_ticket={"action": "buy", "symbol": "FUNDB"}), fv, TODAY) is None
    assert flight.no_add(fv, "NEWCO", TODAY) == "Your flight plan sends new money only to FUNDA, TICKB, FUNDB and FUNDC."
    assert flight.no_add(fv, "FUNDA", TODAY) is None and flight.no_add(None, "NEWCO", TODAY) is None


def test_a_buy_step_covers_only_while_its_window_is_open():
    fv = {"plan": PLAN, "today": TODAY, "caps": {}, "steps": STEPS, "band_rules": []}
    assert flight.no_add(fv, "FUNDA", "2099-02-22") is None
    assert flight.no_add(fv, "FUNDA", "2099-02-24").startswith("Your flight plan starts new money on Apr 9")


# ---- The other advising desks ----


def test_the_holdings_pass_holds_instead_of_adding_when_the_plan_says_no(cfg, day):
    view = advisor.gather(cfg, Planned())
    item = portfolio.Item("ROKT", holding("ROKT", kind="stock", band={"status": "inside", "weight_pct": 25.0}), ["weekly"])
    out, problem = portfolio.clean(analysis(verdict="add", verdict_line="Add. Cheap.", symbol="ROKT"), item, view, TODAY)
    assert problem is None and (out["verdict"], out["verdict_line"]) == ("hold", "Hold. ROKT is past its cap in your flight plan, so no new money goes to it.")
    prompt = json.loads(portfolio.build_prompt(item, None, view, TODAY).split("\n\n", 1)[1])
    assert "band" not in prompt["holding"] and prompt["advisor"]["flight"]["plan"]["name"] == "Synthetic flight plan"
    bare = portfolio.Item("TICKB", holding("TICKB", kind="stock", band={"status": "over", "weight_pct": 12.5}), ["weekly"])
    out, _ = portfolio.clean(analysis(verdict="add", verdict_line="Add.", symbol="TICKB"), bare, advisor.gather(cfg, FakeAdvisor()), TODAY)
    assert out["verdict"] == "hold" and "above its band" in out["verdict_line"]


def test_a_written_case_that_says_buy_waits_when_the_plan_rules_it_out(cfg, day):
    box = FakeScanner([hit(1, "NEWCO", "watchlist"), hit(2, "FUNDA", "held")])
    fake = Served({"discounts": CASE | {"verdict": "buy", "case": "Cheap for a reason that looks temporary."}})
    report = discounts.run_discount_desk(cfg, discounts=box, decisions=FakeDecisions(profile_data={}), adapter=fake, advice=Planned())
    assert report.status == "ok"
    first, second = box.recorded["2026-11-07:NEWCO:1"], box.recorded["2026-11-07:FUNDA:2"]
    assert first["verdict"] == "wait" and first["case"].startswith("Your flight plan sends new money only to FUNDA, TICKB, FUNDB and FUNDC. Cheap")
    assert second["verdict"] == "wait" and second["case"].startswith("Your flight plan starts new money on Apr 9")
    assert "His flight plan" in fake.calls[0]["system"] and fake.calls[0]["system"].rstrip().endswith("nothing else.")


def test_the_plan_desk_drops_add_steps_the_plan_rules_out(cfg, day):
    report, book, _ = plan_desk(cfg, rows=[holding("ROKT")], advice=Planned())
    assert report.status == "ok" and report.drafted == ["ROKT"]
    kinds = [s["kind"] for s in book.drafts[0]["plan"]["steps"]]
    assert "add" not in kinds and "hold" in kinds
    report, book, _ = plan_desk(cfg, rows=[holding("ROKT")], advice=Planned(plan=None))
    assert [s["kind"] for s in book.drafts[0]["plan"]["steps"]].count("add") >= 1


def test_store_keeps_nothing_new(cfg):
    with store.db(cfg) as conn:
        assert not [r for r in conn.execute("SELECT name FROM sqlite_master WHERE name LIKE '%flight%'")]


def test_not_ready_parts_are_named(cfg, day):
    class Broken(Planned):
        def flight_steps(self, cfg):
            raise NotReady("given steps not built")

    assert advisor.gather(cfg, Broken())["flight"]["missing"] == ["steps"]


def test_a_buy_step_reaches_past_a_ticker_with_a_dot():
    swap = {"id": "g9", "text": "After the sale fills, buy TICKB.A $300 and FUNDB $50, then put the rest in FUNDC", "symbol": None}
    fv = {"plan": PLAN, "today": TODAY, "caps": {}, "steps": [swap | {"due": TODAY, "until": TODAY}], "band_rules": []}
    assert flight.covering(fv, "FUNDC", "buy", TODAY, now_only=True) and flight.covering(fv, "TICKB.A", "buy", TODAY)
    assert flight.covering(fv, "FUNDA", "buy", TODAY) is None and flight.covering(fv, "FUNDC", "sell", TODAY) is None
