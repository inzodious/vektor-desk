# Roadmap

Each phase is one pull request (or one short series) and one minor version: phase 3 ships as 0.3.0. Status: ✅ done, 🚧 in progress, ⏭️ next, 📋 planned. Areas and tiers come from [docs/concept.md](docs/concept.md).

Planning merged November 7, 2026. Building now; several workstreams build their pieces of a phase in parallel.

## Phases

| # | Phase | Tier | Status | Depends on |
|---|---|---|---|---|
| 0 | Planning docs | | ✅ | |
| 1 | Foundation | 1 | ✅ | 0 |
| 2 | Bridge and Symbol sheet | 1 | ✅ | 1 |
| 3 | Engine core and Plan | 1 | ✅ | 2 |
| 4 | Decisions and Preflight | 1 | ✅ | 3 |
| 5 | Plan keeper and tax desk | 1 | ✅ | 4 |
| 6 | Research | 2 | ✅ | 4 |
| 7 | Lab: Compare and risk | 2 | ✅ | 3 |
| 8 | Phone alerts | 2 | ✅ | 5 |
| 9 | Strategy lab | 3 | ✅ | 3, 6 |
| 10 | Flight record and Patterns | 3 | ✅ | 30 days of decision records |
| 11 | Scout and FI scenarios | 3 | ✅ | 10 |
| 1.0 | Hardening | | ✅ | 11 |

Phases 6 and 7 can run in parallel with 5 once their dependencies land, and phase 9 can run beside 7, 8 and 10. Start the Strategy lab as early as its dependencies allow: six months of forward paper trading is its graduation bar. The agent runner and its fake adapter are built alongside phases 3 and 4, so phase 5 only wires them to real engine outputs.

**Who builds what inside a phase.** Preflight's checks are deterministic engine code (Statistics); Design renders them; agents call them. The decision record's fields come from the concept; agents write proposals into it.

## December target

Concept's success measure is that December's loss-sale plan comes from the desk. That needs Tier 1 (phases 1 to 5) merged and running by **December 6**. It is a target, not a gate: year-end tax moves do not wait on the desk, and the Nov 17–21 quiet window takes a week out of the schedule.

## Phase detail

### 0. Planning docs ✅

- [x] README, ROADMAP, project plan, repo conventions (Lead, [#3])
- [x] Concept: purpose, areas, loops, tiers (Concept, [#1])
- [x] Architecture: stack, network, mirror, storage, secrets, alerts (Infrastructure, [#5])
- [x] Statistics: metric catalogue, methods, engine output contract (Statistics, [#4])
- [x] Agents: desks, schedules, tools, guardrails, usage budget, proposal record (AI agents, [#2])
- [x] Design: look, navigation, page and board mockups (Dashboards and design, [#6])

Done when all six are merged and agree with each other.

### 1. Foundation ✅

- [x] Compose stack on TrueNAS: Tailscale sidecar, Caddy, api (serves the built UI), cron (scheduler, engine and agents) ([#5])
- [x] `desk.escape-vektor.com` resolves on the tailnet with a valid certificate ([#5], [#29], [#60], [#63], [#64], [#67], [#68]; live on the box 2026-11-07)
- [x] Read-only mirror of every `lockIn/{uid}` collection into SQLite, incremental by change time with a weekly full pass, with change history ([#5])
- [x] `holdings_daily` built from the mirror history from day one (Statistics) ([#11])
- [x] Claude Code CLI in the cron service (Hemline's pattern), token in a root-only env file, smoke run with `deploy.sh check` (no `--bare`) ([#5]); desks get the brief on stdin and no file, shell or MCP tools, web tools only for Research and Scout ([#10])
- [x] Backups of the desk database ([#5])
- [x] App shell in the Escape Vektor look: tokens in `ui/src/styles`, pill nav and phone dock, light and graphite dark ([#21])
- [x] Settings: data freshness and token card (`/api/status` in [#5]; page by Design) ([#21])
- [x] Local lint, test and build scripts; synthetic fixtures ([#14], [#17])

Done when a phone on Tailscale opens the desk and sees the mirror's last run. **Live on the box 2026-11-07 (0.11.0):** `deploy.sh check` passed, and the first mirror run pulled 15 tables.

### 2. Bridge and Symbol sheet ✅

- [x] Live price feed during market hours, last close outside them (live quotes table, `/api/live`) ([#19])
- [x] Bridge: departures-board holdings strip, KPI tiles, market clock states ([#33])
- [x] Symbol sheet from any symbol chip: price, position across accounts, cost basis, lots ([#33])
- [x] Line and spark charts (hand-rolled SVG, no chart library) ([#33])
- [x] Fidelity lot export parser and lots table (Dec 6 risk) ([#16])

### 3. Engine core and Plan ✅

- [x] Engine (Python): flow classifier, reconciliation and `data_health`, value and flows, TWR and XIRR ([#30])
- [x] Shadow portfolios: plan mix and S&P 500 ([#30])
- [x] Drift and rules, margin (interest in dollars, price drop to a call), costs, basic concentration and drawdown ([#30])
- [x] Output contract v1 ([#30])
- [x] Background backfill for the Strategy lab starts here: Tiingo prices at about 400 new symbols a month under the free cap shared with Escape Vektor (ETFs first, then large caps including delisted ones), SEC bulk financial statement and insider data in one import ([#19])
- [x] Bridge KPI row complete, drift bullets, gauges ([#37])
- [x] Plan page: target mix and bands, drift, rules (versioned), deposit routing ([#12], [#22], [#30], [#37])

### 4. Decisions and Preflight ✅

- [x] Decision records for every action and deliberate pass; logging starts here so scoring has history later ([#20])
- [x] Preflight lights (engine, `preflight(holdings, trade)`): concentration, drift, funding and margin interest, wash sales across all accounts, lots and realized gain or loss, rule breaks ([#35])
- [x] Tax lots, wash-sale calendar, realized gain and loss ([#16], [#35])
- [x] Preflight annunciator (`POST /api/preflight`) and override box with a one-line reason ([#35], [#41])
- [x] Order tickets, marked placed, confirmed by the mirror ([#20])
- [x] Queue with proposal cards; Journal as a stamped ledger ([#20], [#41])

### 5. Plan keeper and tax desk ✅

- [x] Agent proposal record, written into the queue ([#15], [#20])
- [x] Engine: per-desk brief slices, triggers table, marginal tax rate ([#36])
- [x] Plan keeper: daily brief, payday split, rule breach flags ([#15], [#36], [#38])
- [x] Tax desk: harvest candidates, lot picks, wash-sale windows, tax calendar ([#15], [#22], [#35], [#36])
- [x] Brief card; crew tiles with agent status, run log and usage per run ([#10], [#15], [#44])
- [x] Tax calendar view ([#44])

Tier 1 code complete: 0.5.0. Live on real data from 0.11.0.

### 6. Research ✅

- [x] Dossiers per symbol and theme, with sources and "what would change the call" ([#18], [#48], [#52])
- [x] Research desk, on request (overnight by default) and on a weekly rotation, with a skeptic run checking each dossier ([#18])
- [x] Dossier and sources views; Console to request research and talk to the desks ([#18], [#52])
- [x] Watchlist and engine triggers into the queue: big daily move, band crossed, margin debit appears, earnings date, new lot export ([#36], [#38], [#40], [#49], [#52])
- [x] Source library: SEC EDGAR filings, insider trades, earnings dates, FRED series ([#40], [#52]); 13F moved to the backlog
- [x] Engine: EDGAR, FRED and Finnhub fetchers and holding signals ([#40])

### 7. Lab: Compare and risk ✅

- [x] Compare two to five items over a period, with fund overlap (N-PORT look-through) ([#43], [#55])
- [x] Risk and statistics: concentration, exposure, scenario shocks, margin stress; heatmap and scatter views ([#43], [#55])
- [x] Saved boards shell (`/api/compare`) ([#43], [#55])
- [x] Risk desk weekly report ([#18])

### 8. Phone alerts ✅

- [x] Self-hosted ntfy on the box, relaying through ntfy.sh for phone delivery: rule breach, trigger hit, wash-sale window, stale mirror, research ready ([#26], [#27], [#28], [#36])

### 9. Strategy lab ✅

Research hypotheses become strategies, tested on history without seeing the future, then paper-traded forward before any of them can inform a proposal.

- [x] Feature library and strategy spec validation ([#45])
- [x] Walk-forward runner over 3, 5 and 10 year windows, point-in-time data only; ETF and Ken French universes first ([#45], [#49])
- [x] Trial ledger: every strategy tried is recorded, so overfitting tests count them all ([#45])
- [x] Deflated Sharpe and overfitting tests ([#45], [#49])
- [x] Strategy desk: turns research desk hypotheses into specs, reads results ([#23], [#48], [#50])
- [x] Forward paper portfolios; a strategy is eligible only after six months of forward results ([#45], [#47])
- [x] Rule backtests for the plan's own rules ([#49], [#50])
- [x] Strategy lab views ([#57], [#58])

### 10. Flight record and Patterns ✅

- [x] Every decision scored at 30, 90 and 365 days against following the plan (next-close baseline, bootstrap intervals, Brier score) ([#51], [#61])
- [x] Summaries by origin, type, and overrides versus clean Preflights ([#51], [#61])
- [x] Patterns: market and his own behavior ([#51], [#61])
- [x] Saved boards complete ([#55])

### 11. Scout and FI scenarios ✅

- [x] Scout desk: monthly ideas within the desk profile, each argued against first ([#23])
- [x] FI path card and scenarios (Monte Carlo percentiles) ([#54], [#65])
- [x] Factor exposure ([#54], [#65])

### 1.0 Hardening ✅

- [x] Restore from backup tested (`deploy.sh restore-test`, [#67], [#72])
- [x] Every page checked at 1920, 1440 and 390 in light and dark, with a contrast audit and first-day states ([#75], [#76])
- [x] Real-data hardening: fresh held prices, health fix lines and banner, desks gated on health with a first-run guard, desk.yaml starter, sealed eval container ([#70]–[#74])

## After 1.0

| When | Check |
|---|---|
| After a week of green health | Lift the agents' first-run guard; turn on Research and Skeptic |
| Early February 2027 (three months) | At least 95% of Fidelity trades match a decision record |
| May 2027 (six months) | Flight record review: desks that don't beat following the plan are switched off |

## Next: Filings lane

Brief: Claude reads new small-cap filings nightly, and the lab paper-trades the signal forward from day one (no backtest is possible, because the model knows pre-cutoff history).

| Item | Owner | Status |
|---|---|---|
| Fidelity 5-year history importer (real shares, lots, flows) | Statistics | ✅ |
| Run-now jobs in Settings, refresh on the health banner | Infra + Design | ✅ |
| Alpaca free market data as the lab and universe price source | Statistics | ✅ |
| Small-cap universe ($50M–$2B, liquidity floor) and EDGAR new-filings fetch | Statistics | ✅ |
| Filings desk: scores each filing (direction, confidence, event) | Agents | ✅ |
| Filings strategy family, forward paper only, 182-day graduation | Statistics | ✅ |
| Alpaca paper executor (paper URL only) and keys | Statistics + Infra | ✅ |
| Filings lane card in the Lab, filing chip on the Symbol sheet | Design | ✅ |
| Insider-buying clusters and post-earnings drift families, backtested from 2016 with survivorship checks, then paper | Statistics | ✅ history loads over the first nights |
| Live $1,000 Alpaca sandbox, only for a graduated strategy (cash account, per-trade and daily loss caps, kill switch) | Lead decision | Gated |

## Results and stock plans ✅

Day, week, month and year results with a written debrief, and one plan per holding. Shipped as 1.1.0 on 2026-11-10.

| Item | Owner | Status |
|---|---|---|
| Period packs for day, week, month, year: change, vs S&P and each mix, movers, flows, trades, risk, decisions, paper race (`/api/engine/reviews`) | Statistics | ✅ |
| Value history rebuilt from the Fidelity import so Month and Year are real | Statistics | ✅ |
| Debrief desk: what happened, why, what to watch, next steps, per period | Agents | ✅ |
| Results page: Day / Week / Month / Year with a period stepper | Design | ✅ |
| Plan record per holding: role, band, add and trim rules, exits, tax notes, steps (`/api/decisions/plans`) | Concept | ✅ |
| Plan facts per holding: lots, levels, zones, valuation, risk share (`/api/engine/planfacts`) | Statistics | ✅ |
| Plan desk drafts and refreshes each plan; Plan keeper lists the steps live today | Agents | ✅ |
| Plan → Stock plans cards, and the same block on the Symbol sheet | Design | ✅ |
| "Today's run" strip on the Bridge; new jobs in Run now and in health | Design + Infra | ✅ |

## Start the desk, low memory and the Horizon worker ✅

One button fills the app, the NAS copes with little memory, and Horizon takes the heavy work until the NAS gets more RAM. Shipped as 1.3.0 on 2026-11-11.

| Item | Owner | Status |
|---|---|---|
| Box unblock: backup false alarm, backup on the new build, held deploy retries | Infra | ✅ (#174) |
| Start the desk chain and a readiness map for every page section (`/api/start`, `/api/readiness`) | Infra | ✅ (#175) |
| Start banner, shared empty state with one action, setup chip | Design | ✅ (#176) |
| H0: staged builds, memory and out-of-memory kills in plain words, low-memory mode (`/api/memory`) | Infra + Design | ✅ (#177, #180) |
| Lab, lab export and insider history load fit the NAS; lab simulations cached by content | Statistics | ✅ (#178, #179) |
| H1: worker key, heartbeat, leased jobs, lab data copy, checked results (`/api/workers`); only lab.db leaves the box | Infra | ✅ (#181, #182) |
| Lab simulations as the first worker kind, offered day and night | Statistics | ✅ (#183, #185) |
| Workers card and worker chip | Design | ✅ (#184) |
| H1.7: images built on the worker, signed, pinned by fingerprint on main plus Approve builder; deploys settle ten minutes | Infra + Design | ✅ (#186 to #189); not switched on until he approves a builder |

## The overnight run ✅

He wakes to a full desk: strategies simulated, every holding analysed, buying opportunities, one day on every page and a clear way through it (Joshua, 2026-11-11). Shipped as 1.4.0 on 2026-11-12; the first full night ran by itself on 2026-11-11.

| Item | Owner | Status |
|---|---|---|
| The night's work in order, one heavy job at a time, 23:30 to 06:30 Eastern, with a 06:45 alert (`/api/overnight`) | Infra | ✅ (#196, #203, #216, #221, #228) |
| X1: low-memory mode only under real pressure; the strip speaks only when a job waited | Infra + Design | ✅ (#191, #192, #210) |
| X2: one "as of" on every page; the book catches up within minutes of the close; a day waits for its fund prices (`/api/asof`) | Day thread + Design | ✅ (#198, #202, #208, #227) |
| X3, X4: desk text reads plainly; one ready-cash figure; margin rate default; desks never propose a buy the cash rules out | Agents + Concept + Statistics | ✅ (#193, #199, #206, #207) |
| X5: queue rule. Newer replaces older, stale expires with a reason, proposals against his plan are cleared | Concept + Agents | ✅ (#201, #205, #226, #233, #234) |
| Strategy library: 38 built-in strategies simulated on the worker each night, one out-of-sample table, self-check against the S&P 500 row (`/api/lab/library`) | Statistics | ✅ (#197, #204, #215, #217, #223, #232) |
| Nightly analysis of every holding in Research; Plan keeper once per day | Agents | ✅ (#195, #213, #220, #231) |
| Buying opportunities list with a written case on every row, grouped by what could be bought (`/api/opportunities`) | Opportunities thread | ✅ (#194, #200, #209, #212, #214, #219, #225) |
| Navigation: This morning doors, Strategies by kind, Research by holding, live-led pages | Design | ✅ (#211, #218) |
| Fund prices that arrive late land the same morning; scanner quality list priced daily (`/api/engine/backfill`) | Statistics | ✅ (#222, #229) |
| Health lines point to Settings; job runs keep their last line and a short history | Statistics + Infra | ✅ (#224, #228, #230) |
| "As held" from position sizes in the library | Statistics | ✅ (#236) |
| Not now fold on Buying opportunities, margin rate field in Settings, job lines on the Jobs page | Design | ✅ (#239, #245) |

## Self-repair, the public stock list and next steps ✅

The desk clears its own data warnings, tests stock ideas on a list picked without hindsight, and turns results into one dated list of next steps (Joshua, 2026-11-12 and 2026-11-13). Shipped as 1.5.0 on 2026-11-20.

| Item | Owner | Status |
|---|---|---|
| Self-repair: a check the box can clear runs its own fix; only a blocking check shows on a page (`/api/engine/health` kinds) | Statistics + Infra + Design | ✅ (#253, #254, #256, #258 to #261) |
| Library 39 to 69 rows, each with its benchmark; permanent row ids and one shared "does the test back this" answer | Statistics | ✅ (#250, #251, #270, #278, #282, #284) |
| Public stock list: 200 largest US companies at mid-2011, sizes checked, prices loaded in the evening (`/api/engine/public-stocks`) | Statistics | ✅ (#257, #266, #271, #288) |
| Next steps: one dated list with why, evidence and what would change it; pass reasons become steps (`/api/decisions/next-steps`) | Concept + Design | ✅ (#275, #281, #283, #287) |
| Buying opportunities say what would change a wait; written cases carry the condition to buy on | Opportunities thread + Agents | ✅ (#273, #276, #279, #280) |
| Queue: nothing leaves silently; debrief rewritten after the last review | Concept + Agents + Design | ✅ (#264, #265, #267 to #269, #272) |
| Desks wait out Claude's limit and say when a weekly cap frees (`/api/agents/usage`) | Agents | ✅ (#274, #289) |
| Worker privacy: plan mix and anything marking a name as his stay on the NAS | Statistics + Infra | ✅ (#236, #243, #244, #252) |
| One line per item at rest on every page | Design | ✅ (#239, #285, #286) |
| NAS shared rules (2.5 GiB in total), memory record with each job's peak, daily run fixed | Infra | ✅ (#262, #263, #291, #293, #294) |
| Why it moved; Sector leaders on paper; long-history study; plan mix 80/10/10 | Research threads | ✅ (#296 to #298) |
| RapidAPI price backups and quarterly earnings history (`av_quarters`) | Infra | ✅ (#299, #300) |

## Everything back on the NAS ✅

The NAS has 32 GB, so the desk does all of its own work again inside the NAS's shared 2.5 GiB rule (Joshua, 2026-11-15). Shipped as 1.6.0 on 2026-11-23.

| Item | Owner | Status |
|---|---|---|
| The NAS computes the lab's night itself by default; the worker is optional (`DESK_LAB_TO_WORKER`) | Statistics | ✅ (#303) |
| The lab lets go of a night's data; each work night's peak and data copies are recorded (`/api/lab/library` `nights`) | Statistics | ✅ (#309, #312) |
| Profitability and earnings-yield screens from quarterly earnings; coverage on `/api/engine/public-stocks` | Statistics | ✅ built (#304, #305); first results once the earnings load finishes |
| Earnings load paced to the free plan and resilient to one company's error; backup providers' state on `/api/engine/backfill` | Infra | ✅ (#308) |
| Nightly backup and restore drill run by the desk (`/api/box` `nightly`); memory kills kept 48 hours | Infra | ✅ (#310, #311); live after Update box script |
| Margin notes clear from the queue once the debit is paid | Concept | ✅ (#307) |

## Next: Review rework

From the outside review at 1.0.9 ([docs/review-2026-11.md](docs/review-2026-11.md), Gameplan). Rework threads may edit engine and interface files for their items; every PR goes through Lead.

| Items | What | Owner | Status |
|---|---|---|---|
| F1, F2, F3, F5, F8 | Paper gate as a stored verdict against a noise band; family-wide trial count; leaderboard rows ranked inside their own benchmark | Gate and leaderboard thread | ✅ (#160) |
| F4, F6, N6 | "As held" as a drifting hold; fees and a lower-returns case on every mix; Mixes leads with time to FI by monthly deposit | Bands and FI thread | ✅ (#164) |
| N4 | Conviction position: hold, rebalance and trim views | Bands and FI thread | ✅ on Mixes (#164); ⏳ on the stock plan card |
| N1 to N3 | Replay of his own trades under a size cap, an exit rule, no margin and a minimum hold | Replay thread | ✅ (#162) |
| U1 to U5 | Menu regroup, Settings behind a gear, Bridge diet, single-plan wording retired, Journal paging | Menu thread | ✅ (#168) |
| F7, N5 | Event study and placebo for every lane and family | Statistics, Agents | ⏳ |
| N7, T1, C3 | Two new catalog mixes, a tax lens feeding stock plans, a ceiling and exit rule for conviction holds | Concept, Statistics | ⏳ |
| C1 | Each desk reports the decisions it changed in the last 30 days | Agents, Lead | ⏳ |
| C2 | No new strategy families until F1 to F3 land | Lead | ✅ lifted by #160 |

## Faults from the December 10 box read ✅

Joshua, 2026-12-10: fix everything the night's box read found, and merge. Shipped as 1.6.1 on 2026-12-11.

| Item | Owner | Status |
|---|---|---|
| Wash-sale amounts count every buy of a day | Statistics | ✅ (#316) |
| Compare reads only the names asked (435 MB down to about 60 MB) | Statistics | ✅ (#316) |
| Health tells the age of the broker read; estimated lots settle to the broker's count; fund breakdown and filings repair themselves | Statistics | ✅ (#316) |
| Late fund closes asked from the backup sources | Infra | ✅ (#317); first evening shows whether a backup carries them |
| Memory per service; a service cap no longer triggers low-memory mode | Infra | ✅ (#317) |
| The desk's own nightly copy until the box backup is on (`/api/box` `desk_nightly`) | Infra | ✅ (#317) |
| Earnings load finishes in about three nights; history depth per measure | Infra, Statistics | ✅ (#314, #315) |
| A daily broker read without opening Escape Vektor (its server pull saves the snapshot) | Escape Vektor | ✅ (fin-dashboard #158); proof is the anchor date moving at the next box read |

## Tailored to his flight plan ✅

Joshua, 2026-12-16: daily training and testing, emails with his action items, and both apps "tailored to me and only me" around the advisor's plan. Shipped as 1.7.0 on 2026-12-16.

| Item | Owner | Status |
|---|---|---|
| Daily forward track, weekly refits, nightly challenger sweep, theme-fund rows | Statistics | ✅ (#321, #324) |
| Weekday email of his action items | Infra, Concept | ✅ (#320, #322, #339); first scheduled send 2026-12-17 |
| Plan store, checkpoints, Escape Vektor ticks, monthly card check | Concept | ✅ (#325, #327, #328, #335, #336, #349) |
| Caps and wash guard, FI view, seven gates, company slot, checkpoint readings | Statistics | ✅ (#330, #331, #332, #334, #347, #355) |
| Strategy board: route, own-dollars chip, weekly recompute | Statistics | ✅ (#347, #348, #352); compare the desk's edges with the advisor's on the box |
| Bridge card, checkpoints, Risk bars, FI lines, Seven gates, Board | Design | ✅ (#333, #338, #340, #342, #343, #345, #353, #356) |
| Desks advise from the plan | Agents | ✅ (#344); first Plan keeper brief under it 2026-12-17 |
| Forward P/E, plan and board prices, French sets, prefs pulls | Infra | ✅ (#326, #329, #346, #350) |
| Memory to 8 GiB, banner for old caps, eval retries | Infra | ✅ (#337, #354); applied by hand paste, Apply compose has never worked on this box |
| Why Apply compose is killed | Infra | logging in (#339, #341); cause still open |

## Four simple pages ✅

Joshua, 2026-12-21: the Desk is unusable, too much going on, nothing feels interactive. Shipped as 1.8.0 on 2026-12-21.

| Item | Owner | Status |
|---|---|---|
| Today, Money, What if, Ideas; everything else behind Workshop | Design | ✅ (#367) |
| What if on his own household, in the browser | Statistics, Design | ✅ (#366, #368, #369, #372, #373, #376) |
| Opportunities follow the flight plan and the buying account | Opportunities | ✅ (#363) |
| Economy data from its publishers, with a read | Infra | ✅ (#364) |
| Seven gates on live filings: like-for-like price test, split-safe, euro filers | Statistics | ✅ (#358, #359, #366, #371) |
| Faults from the December 21 box read: daily numbers, false margin debit, Berkshire spelling, old sales | Statistics, Infra | ✅ (#360, #362, #365, #366, #371, #374, #375) |
| Deploy ceiling of 20 minutes, caddy 256 MB | Infra | merged (#370); needs Update box script and the compose paste on the box |
| The same simplification on Escape Vektor | Design | next, in fin-dashboard |

## Next: Advisor foundation

There is no single target plan. Each strategy is measured against his risk profile and the others (2026-11-08). Brief: owners and contracts per item.

| Item | Owner | Status |
|---|---|---|
| Risk profile: questionnaire plus capacity, giving bands 1–5 (replaces `risk_level`) | Concept + Design | ✅ |
| Held-conviction positions with their own band (ASTS); never buy single stocks on margin | Concept | ✅ |
| One-off actions: the ASTS tax-loss sale Dec 7–15 and the 11-18 margin repay are stock plan steps he adds and approves (no rebuy step) | Concept + Design | ✅ |
| Strategy catalog racing side by side: Safe mix, As held, Aggressive tech tilt, Dip-buy, plus the filings, insider and drift families | Statistics | ✅ |
| Probability bands: Monte Carlo p10–p90 at 1–40 years, chance of loss, drawdown, CVaR, chance of FI, fit to his risk band | Statistics + Design | ✅ |
| Reward-to-risk on the leaderboard (Sharpe, Sortino, max drawdown, Calmar) | Statistics + Design | ✅ |
| Discount-day scanner with a research case per hit | Statistics + Agents + Design | ✅ |
| Briefs measure against the risk band and the catalog, not one plan | Agents | ✅ |

## Next: No more SSH

Every box chore becomes a button in the app. SSH stays only for true one-time installs (Joshua, 2026-11-08).

| Chore today | Becomes | Owner | Status |
|---|---|---|---|
| `engine daily`, `backfill` | Run now in Settings → Jobs | Infra + Design | ✅ (#102, #107) |
| `sed` on desk.yaml for agents and desks | Settings → Desks toggles | Agents + Design | ✅ |
| `profile init`, profile edits | Settings → Profile and Risk editor | Concept + Design | ✅ |
| `scp` into the inbox | Upload button for broker exports and lot CSVs | Infra + Design | ✅ |
| `deploy.sh redeploy / status / check / backup / restore-test / logs` | Settings → Box buttons with last result, through a host-side request queue | Infra + Design | ✅ |
| `setup-truenas.sh set KEY` | Masked, write-only Keys form, or stays one-time | Infra | ✅ Keys form |
| Re-pinning deploy.sh | Update box script button | Infra | ✅ |
| Compose paste after compose changes | Applied by the host, or one banner with a copy button | Infra | ✅ |
| Command lists in docs | First-run checklist page | Design | ✅ |

## Key dates

| Date | What |
|---|---|
| 2026-11-07 | Repo created, planning starts |
| Nov 17–21 | Quiet window, no merges expected |
| Dec 6 | Tier 1 target |
| Dec 12–16 | Quiet window, no merges expected |

## Backlog

- Options and crypto, if he starts holding them
- 13F institutional holders per holding: quarterly SEC data sets keyed by CUSIP with no free ticker map, 45 to 135 days stale, little decision value for an index-heavy desk (Statistics, 2026-11-07)

[#1]: https://github.com/inzodious/vektor-desk/pull/1
[#2]: https://github.com/inzodious/vektor-desk/pull/2
[#3]: https://github.com/inzodious/vektor-desk/pull/3
[#4]: https://github.com/inzodious/vektor-desk/pull/4
[#5]: https://github.com/inzodious/vektor-desk/pull/5
[#6]: https://github.com/inzodious/vektor-desk/pull/6
[#9]: https://github.com/inzodious/vektor-desk/pull/9
[#10]: https://github.com/inzodious/vektor-desk/pull/10
[#11]: https://github.com/inzodious/vektor-desk/pull/11
[#12]: https://github.com/inzodious/vektor-desk/pull/12
[#14]: https://github.com/inzodious/vektor-desk/pull/14
[#15]: https://github.com/inzodious/vektor-desk/pull/15
[#16]: https://github.com/inzodious/vektor-desk/pull/16
[#17]: https://github.com/inzodious/vektor-desk/pull/17
[#18]: https://github.com/inzodious/vektor-desk/pull/18
[#19]: https://github.com/inzodious/vektor-desk/pull/19
[#20]: https://github.com/inzodious/vektor-desk/pull/20
[#21]: https://github.com/inzodious/vektor-desk/pull/21
[#22]: https://github.com/inzodious/vektor-desk/pull/22
[#23]: https://github.com/inzodious/vektor-desk/pull/23
[#26]: https://github.com/inzodious/vektor-desk/pull/26
[#27]: https://github.com/inzodious/vektor-desk/pull/27
[#28]: https://github.com/inzodious/vektor-desk/pull/28
[#30]: https://github.com/inzodious/vektor-desk/pull/30
[#33]: https://github.com/inzodious/vektor-desk/pull/33
[#35]: https://github.com/inzodious/vektor-desk/pull/35
[#36]: https://github.com/inzodious/vektor-desk/pull/36
[#37]: https://github.com/inzodious/vektor-desk/pull/37
[#38]: https://github.com/inzodious/vektor-desk/pull/38
[#40]: https://github.com/inzodious/vektor-desk/pull/40
[#41]: https://github.com/inzodious/vektor-desk/pull/41
[#43]: https://github.com/inzodious/vektor-desk/pull/43
[#44]: https://github.com/inzodious/vektor-desk/pull/44
[#45]: https://github.com/inzodious/vektor-desk/pull/45
[#47]: https://github.com/inzodious/vektor-desk/pull/47
[#48]: https://github.com/inzodious/vektor-desk/pull/48
[#49]: https://github.com/inzodious/vektor-desk/pull/49
[#50]: https://github.com/inzodious/vektor-desk/pull/50
[#51]: https://github.com/inzodious/vektor-desk/pull/51
[#52]: https://github.com/inzodious/vektor-desk/pull/52
[#54]: https://github.com/inzodious/vektor-desk/pull/54
[#55]: https://github.com/inzodious/vektor-desk/pull/55
[#57]: https://github.com/inzodious/vektor-desk/pull/57
[#58]: https://github.com/inzodious/vektor-desk/pull/58
[#61]: https://github.com/inzodious/vektor-desk/pull/61
[#65]: https://github.com/inzodious/vektor-desk/pull/65
[#29]: https://github.com/inzodious/vektor-desk/pull/29
[#60]: https://github.com/inzodious/vektor-desk/pull/60
[#63]: https://github.com/inzodious/vektor-desk/pull/63
[#64]: https://github.com/inzodious/vektor-desk/pull/64
[#67]: https://github.com/inzodious/vektor-desk/pull/67
[#68]: https://github.com/inzodious/vektor-desk/pull/68
[#70]: https://github.com/inzodious/vektor-desk/pull/70
[#71]: https://github.com/inzodious/vektor-desk/pull/71
[#72]: https://github.com/inzodious/vektor-desk/pull/72
[#73]: https://github.com/inzodious/vektor-desk/pull/73
[#74]: https://github.com/inzodious/vektor-desk/pull/74
[#75]: https://github.com/inzodious/vektor-desk/pull/75
[#76]: https://github.com/inzodious/vektor-desk/pull/76
