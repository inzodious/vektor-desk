# Changelog

Notable changes to Vektor Desk. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html): each roadmap phase is a minor version, and fixes between phases are patches. Planned work is in [ROADMAP.md](ROADMAP.md).

## Unreleased

## 1.8.0 - 2026-12-21

Four simple pages. Joshua, 2026-12-21: "The design of this entire app needs simplification and enhancement as it is unusable today."

### Added

- The Desk opens on four pages. Today is one stack of actions with one button each, Money shows what you own against the S&P 500, What if moves the odds of your goal as you slide, and Ideas lets you try an amount before you commit. Every other page is behind Workshop ([#367])
- What if runs on your own household: drag spending, job moves and what you invest, and a hundred futures slide to the age they reach the goal; pick a life from the grid to set every slider at once ([#366], [#368], [#369], [#372], [#373], [#376])
- The household model runs in the browser, held to the Python version life by life; its numbers are kept on the desk, can be taken back, and take a market crash and a big expense ([#368], [#369])
- Economy data comes from Treasury, Labor Statistics and the Fed, with an economy read and recession odds ([#364])
- Seven gates lists candidate filing lines per figure, prices euro filers in dollars and names the version that scored each company ([#358], [#366])

### Changed

- Seven gates tests today's trailing P/E against its own 5-year average, prices each year on the day of its share count so a split cannot distort it, counts more capital spending lines, and fails on an auditor change or withdrawn statements ([#359], [#371])
- Buying opportunities size from the cash in the account that buys and follow your flight plan; a $0 size says the real reason ([#363])
- The next deposit comes from the flight plan when one is loaded ([#366])
- The sector momentum finding is withdrawn: it has no edge on the real sector funds ([#361], [#366])
- Auto-deploy builds at most 20 minutes after the first unbuilt merge, even on a busy day; caddy's memory limit is 256 MB ([#370])
- The desk's nightly copy records the nights it steps aside for the box backup; the eval session row says since when and why it is waiting ([#362])

### Fixed

- The daily numbers, which had stopped on Dec 18 because one loss was recorded twice ([#360])
- A false margin debit that came from a 401(k) payroll contribution; a sale that settles a day late no longer looks like borrowing ([#366])
- The 5-minute catch-up records a crash, so the desk's own repair still runs ([#366])
- Berkshire buys match the Berkshire holding, and its SEC lookups use BRK.B ([#362], [#365], [#366])
- The desk no longer asks for a lot export over sales made before the history starts ([#371])
- The buy and hold row no longer says a plan is missing ([#366])
- A day is final once every holding has its official close, even if an unheld fund's close is late ([#374])
- The economy numbers run waits for a source that is over its daily limit and says why, instead of failing ([#375])

## 1.7.0 - 2026-12-16

The desk is now built around one person's flight plan. Joshua, 2026-12-16: "this needs to be tailored to me and only me".

### Added

- Flight plan: your plan is stored on the desk with its checkpoints, judged by the desk where it can read them and marked by you otherwise; checkpoints can repeat every year or every month ([#325], [#327], [#335], [#349])
- The Bridge opens on your flight plan (next action, next checkpoint, the line you track) and Decisions lists the checkpoints beside your steps ([#333], [#343])
- Next steps: a plan of dated action items goes in as one file; steps can be marked done or passed; a tick in Escape Vektor counts on the desk ([#320], [#323], [#328], [#329])
- Daily brief: a weekday email at 6:50 AM ET with your action items, the checkpoint line and one lab line ([#322], [#339])
- Risk caps from the plan: bucket shares against their caps with one alert each, and a no-buy-until date after every loss sale that Preflight enforces in every account ([#330], [#338])
- FI view: your balance against the plan's scenario lines, with the base case's band and each scenario's FI age ([#331], [#340])
- Seven gates: a scorecard for the plan's companies (pass, fail, no data or flagged per gate), the company slot against the S&P 500 and the revenue floor read from the filing ([#332], [#334], [#342], [#343])
- Strategy board: Strategies opens on one board, with what the numbers favor, ranked names with odds, whether each holding is working for your own dollars, and the paper strategies; the library sits behind its count ([#347], [#348], [#349], [#353])
- The board's odds and ranges are recomputed weekly from the desk's own prices, the Ken French files and the nightly forward earnings ([#350], [#352])
- The lab trains every night: every tested strategy is followed forward daily, refit and retested weekly, a few new settings are tried each night against the luck bar, and two rows follow the strongest of the five theme funds ([#321], [#324])
- Forward P/E is loaded each weekday evening; every plan and board name is priced daily with full history ([#326], [#346])
- The monthly card-paid-in-full check, the monthly deposit and the six-month review are read by the desk ([#347], [#349])

### Changed

- The desks advise from the flight plan: they measure against its buckets and caps, follow the dated steps and drop anything the plan rules out ([#344])
- The Bridge splits the total into brokerage and retirement ([#345])
- Reminders put the nearest deadline first; a step the plan already covers stays on the list but leaves the email ([#336])
- The desk's containers get 8 GiB in total, so the API and the lab stop running short ([#337])
- The Box page leads with the hand paste until Apply compose has worked once, and the box script records why TrueNAS dropped a compose update ([#339], [#341], [#345])
- After an update the desk retries any repair it had slowed down on straight away ([#319])

### Fixed

- Seven gates fills as soon as a plan is loaded, reads more of each company's filings, no longer reads missing data as a failure, and leads with what is known when data is short ([#355], [#356])
- A comparison leaves out a series with no price history instead of failing, and the Risk scatter draws the rest ([#355], [#356])
- Memory stops under a service's earlier, lower limit no longer raise the memory banner; the eval session retries in place ([#354])
- The flight plan card shows up without a reload ([#345])
- Monthly French research sets can no longer be named as a lab strategy's universe ([#347])

## 1.6.1 - 2026-12-11

### Added

- Until the box's own nightly backup is switched on, the desk keeps a checked nightly copy of its data by itself, newest 3 kept ([#317])
- Memory use, peak and cap can be read for every service, not only the scheduler ([#317])
- The earnings history read shows how far back each measure reaches while the load is still running ([#315])

### Changed

- A held fund's newest close comes from the backup price sources when the main one is late, so a day does not sit on yesterday's fund prices all evening ([#317])
- Health says when Escape Vektor has not saved your accounts for more than three trading days, with the one step that fixes it, and no longer reports the last copy time as a fresh account read ([#316])
- A buy synced without a share count takes the broker's own count from the next account read, so the desk no longer asks for a lot export to settle it ([#316])
- One service reaching its own memory cap no longer slows the whole night ([#317])

### Fixed

- The wash-sale list shows the full amount bought on a day when a symbol was bought more than once; before, only the first buy counted ([#316])
- Comparing holdings no longer runs the app out of memory: it reads only the names asked ([#316])
- One filing excerpt that will not load no longer fails the nightly filings job; it is tried again the next night ([#316])
- The fund breakdown line no longer promises a refresh that cannot come: an old list is asked for again, and if nothing newer is published the line gives its date ([#316])
- Earnings history waits out Alpha Vantage's burst answers, retries errored names the next night, and the price backups stop re-asking names nobody can price ([#314])

## 1.6.0 - 2026-11-23

### Added

- Everything runs on the NAS again: the lab computes its whole night on the box, and work is offered to a worker only when that is switched on, which it is not by default ([#303])
- Two new library rows test the most profitable and the cheapest-by-earnings large companies against the S&P 500, using the nightly earnings history. They wait until every company is loaded, and the public stock list read shows how far the load has got ([#304], [#305])
- The desk takes its own nightly backup (22:30 to 01:00 Eastern, 7 kept) and runs the restore drill on it every night ([#310])
- The lab records how much memory each work night took and how many copies of its data it held, and anything stopped for memory stays visible for 48 hours ([#311], [#312])

### Changed

- A desk note about the margin debit clears itself once the book shows the debit paid off, and says so in Cleared ([#307])
- The price backups' calls and last error, and earnings errors by company, can be read from the box ([#308])
- Setup: the 32 GB row follows the NAS's shared 2.5 GiB rule ([#306])

### Fixed

- The nightly earnings load no longer quits after a few companies: it paces Alpha Vantage to its free plan's 5 calls a minute, waits out "slow down" answers and keeps going past one company's error ([#308])
- The lab no longer holds two copies of its data after its first work night, which could push it past its memory limit and restart it ([#309])

## 1.5.0 - 2026-11-20

### Added

- Next steps: Decisions opens with one dated list of what to do next across your plans, deposits, agreed notes, rules and your own words, each with why, what would change it and whether the lab's test backs it. A reason you type when you pass on a proposal becomes a dated step by itself, with an undo ([#275], [#281], [#283])
- Strategy library grows from 39 to 69 entries: classic mixes, trend and canary rules, theme funds, a pay-the-margin-first rule, four stock screens a person can follow and three rules shown as a spread of outcomes (averaging down, capping a big position, harvesting a loss and buying back). Every row names what it is measured against, and the luck bar counts every variant ([#236], [#250], [#251], [#282], [#284])
- A public stock list: stock screens pick from the 200 largest US companies as they stood in mid-2011, so their results no longer lean on hindsight ([#252], [#257], [#266], [#271], [#288])
- Buying opportunities say what would change each wait: the day the desk re-reads the case, the price that triggers a fresh one, or the condition the written case names. It never reads as a buy signal ([#273], [#276], [#278], [#279], [#280])
- Why it moved: Research explains why a holding moved hard today and whether the move looks overdone, real, sector-wide or unexplained ([#297])
- Sector leaders race on paper, and the safe mix follows the new plan of 80% FXAIX, 10% FTIHX, 10% FTEC. A long-history strategy study covers 100 years out of sample with costs and taxes ([#296], [#298])
- Prices keep coming when Tiingo cannot answer: Alpha Vantage, FMP and YH Finance fill in through RapidAPI. The desk keeps each company's quarterly earnings history, dated by the day it was reported ([#299], [#300])
- A 48-hour record of the box's memory, and every job run records its peak ([#262], [#263], [#293])
- The desk has its own app icon, a launch switch under a safety cover ([#292], [#295])
- Settings takes your own margin rate, lists keys by plain name, shows which names wait on a price and lists each service as up or down. A new desk sets its profile up from a button ([#245], [#247], [#248], [#249], [#255])

### Changed

- The desk refreshes its own data. The "Worth a look" banner and "Refresh data" are gone: a check the box can clear runs its own fix and reads as one plain sentence, only a blocking check shows on a page, and what needs you sits behind the Setup chip ([#253], [#254], [#256], [#258], [#259], [#261])
- Every page says less at rest: one line per item, with descriptions, figures, caveats and method notes behind a tap ([#239], [#285], [#286])
- Prices are asked for every hour, day and night, so official closes land the same evening and fund prices the next morning, and the pages say so ([#240], [#241], [#242], [#246])
- Nothing leaves the Decisions queue silently: snoozed items are listed, an out-of-date proposal says so on arrival, and a replaced line says what became of the newer one ([#265], [#269], [#272])
- The day's debrief is rewritten after the evening's last review, and Results warns only when a rewrite is late or failed ([#267], [#268], [#269])
- When Claude's limit is used up the desks wait and come back by themselves after the reset, most important first. A desk at its weekly cap says when it runs again, and Risk keeps a run for its Saturday check ([#274], [#289])
- Your plan's mix and anything that marks a name as yours stay on the NAS, and the worker keeps only the lab copy its current job uses ([#243], [#244])
- Every desk container fits the NAS's shared rules: 2.5 GiB of memory in total, capped logs, gentler jobs, one recycled API worker, and builds that take turns with the NAS's other apps ([#291])
- Health says plainly when the daily figures stop updating, and the desk retries a run the box stopped. Apply compose shows TrueNAS's reason when it refuses ([#293], [#301])
- A job's last line is kept field by field and counts notes apart from proposals ([#238], [#264])

### Fixed

- The daily figures run again: the daily pass no longer loads prices for the whole public stock list ([#294])
- A strategy with nothing to tune is judged on its results instead of failing the final check ([#270])
- The quotes job no longer fails on a fund with no market price, fund look-through finds funds in large trusts and reads SPY, and the flows note no longer asks for an upload that could not clear it ([#260])
- Health no longer flags a broker file taken on a day you bought, before the cash left ([#288], [#290])
- A deposit says it pays the margin debit only when it lands in the account that owes it ([#287])
- The Tax page no longer says the numbers haven't run when no wash-sale window is open, and tests no longer depend on today's date ([#237], [#243], [#277])

## 1.4.0 - 2026-11-12

### Added

- The overnight run: the desk does its night's work by itself, in order and one heavy job at a time, from 23:30 to 06:30 Eastern; it carries on after a deploy, and one alert at 06:45 says what is ready ([#196], [#203], [#216])
- Strategy library: 38 built-in strategies (old and tested, practical, novel) are simulated every night without an agent, and Strategies shows one out-of-sample table of which held up. With no plan loaded the S&P 500 row is the yardstick, and the library checks itself against it ([#197], [#204], [#215], [#217], [#223])
- Research holds a current analysis of every holding, refreshed overnight: what it is, the thesis, what changed, valuation, risks, fit with your plan and a plain verdict. Retirement-plan funds are known by name ([#195], [#213])
- Buying opportunities: one ranked list from the discount scanner, the written cases and Scout, in your holdings and outside them. Each row has why now, an entry zone, a size that respects your caps and never uses margin, what would make it wrong, and a written analysis. Rows are grouped into worth buying, could become a buy and not now ([#194], [#200], [#209], [#212], [#214], [#219], [#225])
- Navigation: the Bridge opens with This morning, three doors to the strategies tested, the holdings analysed and the buying opportunities. Strategies leads with the overnight table by kind, Research is organised by holding, and every page says what it is and where to go next ([#211])
- One "as of" for the whole desk (`/api/asof`), shown on every page with the day's change, cash ready and margin ([#198], [#202])
- Settings → Box data says which of the desk's services are running and, when the Tailscale address stops answering, the reason from its log ([#203])
- Read-only views of the last 10 runs of each job, of which fund prices answered, and of proposals the queue rule cleared ([#229], [#230], [#233])

### Changed

- The desk books today's prices within minutes of the close, and at any hour it finds itself behind. Every date is the desk's day in Eastern time. A day stays provisional while a fund price is on the way and is redone by itself when it lands ([#208], [#227])
- Every page leads with the newest quotes and today's change, not the day before ([#211])
- The Decisions queue holds only what is true today: a newer proposal replaces the older one on its subject, out-of-date ones expire with a plain reason in the journal, heads-up notes stay out, and a proposal that pulls against your approved plan is cleared overnight and at each sync ([#201], [#205], [#233], [#234])
- Research, Scout, Strategy, Discounts and Filings are on by default and were switched on once in an existing profile (recorded; switch any off in Settings → Crew). A default margin rate means interest cost always shows ([#193])
- The desks no longer suggest a buy the cash or the margin debit rules out. They know your planned steps for the next 60 days, so a proposal keeps your sale window and never sells to pay margin you already planned to repay ([#206], [#226])
- Desk notes read plainly: rounded percentages, one cash figure, no talk about the desk's own plumbing. Research valuations say whether a range is a price, a multiple or a percent ([#199], [#206])
- The Plan keeper checks your plan once per day however often the night restarts, and a desk that declines to run reads skipped with its reason ([#220], [#228], [#231])
- Low-memory mode switches itself on only when the box is really short and off again at 1.5 GB free; the memory strip speaks only when a job has really waited or was stopped ([#191], [#192], [#210])
- An overnight step shows a line on what it did, and every job run keeps its last line ([#221], [#228])
- Health checks say where in Settings to fix a problem instead of naming a command or a variable, and margin messages point to Settings ([#207], [#224])
- The discount scanner's quality list is priced every day and scanned again when new closes land ([#222])

### Fixed

- Lab strategies are invested from the first day of every test year instead of waiting in cash for a rebalance day, and a mix with a fund younger than the test no longer holds that fund's share in cash before it existed. The library was run again with both fixes ([#223], [#232])
- A held fund whose price arrives late is asked for every hour until noon instead of waiting a night, and a provider error no longer parks a name for a week ([#229])
- The hourly agents queue no longer loses its turn to the every-minute one ([#228])
- A failed health check marks every number stale, and the insider job keeps loading price history when the SEC has a bad night ([#207])
- A deposit rule that changed nothing no longer reads "worse in 100% of start months" ([#222])
- The "What changed" card no longer prints "as of undefined NaN"; on a phone a long label on a buying opportunity wraps inside its card; a fund with no valuation range shows its reason as text ([#192], [#218])

## 1.3.0 - 2026-11-11

### Added

- Start the desk: one button runs every job in order and says in plain words what stopped or was skipped; a desk that has never run opens on it with a live step list, and the top bar shows how many setup steps are left ([#175], [#176])
- Every empty section says why it is empty and carries the one button that fills it ([#175], [#176])
- Settings → Box shows the box's memory in plain words with a low-memory switch (Automatic, On, Off), what is waiting for a turn and what was stopped for memory; Jobs, Today's run and Start the desk say when something is waiting for its turn ([#177], [#180])
- A second machine can join the desk as a worker: it takes heavy jobs off the NAS, works on a downloaded copy of the lab's data and sends results back for the NAS to check and write. Accounts and holdings never leave the box ([#181])
- With a worker online, the strategy lab's simulations run there first, day and night; the NAS checks the answers and only computes what is missing ([#183], [#185])
- Settings → Box has a Workers card: add a machine and get its key once with the commands to start it, see whether it is online or asleep, test it, remove it, and see where each job sent to it is and why. The top bar shows how the worker is doing ([#184])
- A worker can build the desk's images so the NAS doesn't have to, once its key is listed on main and you tap Approve builder; the box checks the signature and the contents before loading, and builds for itself when the worker is off ([#186], [#187], [#188])

### Changed

- The strategy lab, its nightly export and the insider price-history load now fit the NAS's memory, with identical results: lab 3.1 GB to 184 MB and 30 times faster with three workers, export 695 MB to 54 MB, history load 1,055 MB to 134 MB ([#178])
- Lab simulations are cached by content, so a stopped experiment resumes without redoing work ([#179])
- The box builds one stage at a time, heavy jobs take turns in low-memory mode, and anything stopped for memory is named in plain words with one alert ([#177])
- A new version waits until main has been quiet for ten minutes, so several merges become one restart; Deploy now skips the wait ([#186])
- With no plan of your own loaded, the drift limit on Holdings reads "Not judged" and stays out of the rules count ([#173])

### Fixed

- A backup no longer fails on SQLite 3.40's false NULL report, the pre-deploy backup runs on the new build so a backup fix can deploy itself, and updating the box script retries a held-back deploy ([#174])

## 1.2.0 - 2026-11-11

### Changed

- The menu is regrouped into Bridge, Results, Portfolio, Strategies, Decisions and Research; Settings moves behind a gear with Desk, Crew, Data, Box, Risk check and First run; the Bridge fits one desktop screen and two phone screens with holdings, mix and discounts in drawers; "the plan" as a benchmark reads "the safe mix"; the Journal pages and filters. Old links redirect ([#168])
- With no plan of your own loaded, Holdings and the Bridge show drift as a plain comparison with the safe mix: no watch tone, no rebalance prompt ([#171])
- Briefs call the benchmark "the safe mix" ([#169])

### Fixed

- With no Escape Vektor plan loaded, the "vs the safe mix" card, drift and adherence are measured against the built-in safe mix instead of showing nothing; the drift rule is not judged against it ([#170])
- Phone alerts from the desks open the right page after the menu regroup ([#169])
- Plan and profile messages name the right screen, Settings → Risk check ([#167])

## 1.1.0 - 2026-11-10

### Added

- Results: the engine writes a review pack for each day, week, month and year (change, against the S&P 500 and each mix, movers, money in, trades, risk, decisions, paper race), and the Results page shows it with the desk's debrief and next steps ([#148], [#159])
- Value and holdings history from before the desk's first snapshot, rebuilt from the Fidelity history, so Month and Year results are real; the first evening run fetches missing prices itself ([#161], [#163])
- Stock plans: one versioned plan per holding with a thesis, band, add and trim rules and dated steps, drafted by the Plan desk and approved by you; planned harvests hold new buys through the wash-sale window ([#152], [#157])
- Plan facts per holding: lots with long-term dates, wash windows, 52-week range, add and trim zones, valuation, discount state, share of risk and band status ([#156])
- Plan → Stock plans gives every holding a plan card with forms to write a plan, add a step, approve a draft and mark steps done; the same block is on the Symbol sheet, and coming plan steps show on the Bridge and in the daily Brief ([#165], [#157])
- The Bridge shows today's run stage by stage (accounts, numbers, review, desks, paper), with what ran and what is still due ([#151])
- Replay: your own trades replayed under a size cap, an exit rule, no margin and a year-and-a-day hold, shown as "you versus the capped you" on Lab → Patterns → Replay ([#162])
- An FI goal can be set in the desk profile, and the FI forecast falls back to it ([#152], [#155])
- Settings → Box gains Deploy now ([#154])
- An outside review of the app at 1.0.9, with a rework gameplan ([#153])

### Changed

- The paper gate is a stored verdict at day 182 and every 91 days after, judged against a noise band with a minimum of 30 buys; each leaderboard row shows the chance its lead is luck, is ranked inside its own benchmark and is greyed under 60 days; deflated Sharpe counts trials across a whole strategy family. `/api/engine/lab/leaderboard` rows drop `days_to_eligible`, `eligible_on` and `waiting_on` and gain a per-row benchmark, `gate`, `score`, `luck`, `young` and `checkpoint_on` ([#160])
- Mixes leads with time to FI by monthly deposit, with a lower-returns switch; "As held" is modelled and papered as a drifting hold; every mix carries its fund fees; conviction positions get a hold, rebalance or trim view ([#164])
- Safe mix and dip-buy are built in and no longer depend on an Escape Vektor plan; market history loads on a new box without waiting for the monthly job ([#155])
- The Debrief desk writes week, month and year when they close and never refuses a quiet period ([#150])

### Fixed

- Backups pass again: the live quotes table no longer trips a false integrity error on the box's SQLite version ([#155])
- A failed backup no longer leaves a deploy half-applied, the alert says why it failed, and the eval debug log is no longer exported ([#154])
- The insider job survives malformed symbols and skips a refused batch instead of failing ([#155])
- A buy on margin, or one that has not settled, shows as margin debt instead of an invented deposit ([#158])
- A mover's return on a review comes from the same prices as its dollar contribution ([#155])

## 1.0.9 - 2026-11-10

### Added

- Conviction holds (ASTS) get their own band, are exempt from the single-stock band, and Preflight blocks buys past the band or on margin; a weekly trim alert fires only above the band ([#142], [#143])
- Conviction holds and the desk profile can be edited from the app, with no SSH ([#142], [#144])
- Debrief desk writes a short review of each day, week, month and year (what happened, why, what to watch, up to 3 next steps) with a phone alert; it starts once the period results land ([#147])
- The desk says when the day's results review didn't run, in `deploy.sh check`, in status and by phone alert ([#146])

## 1.0.8 - 2026-11-08

### Added

- Risk check: eight questions plus your FI horizon, savings rate and emergency fund set a risk band from 1 to 5, versioned, and the band replaces `risk_level` everywhere ([#125], [#132], [#137])
- Strategy catalog: safe mix, as held, aggressive tech tilt and dip-buy race side by side, each in its own Alpaca paper sleeve with ETF proxies ([#127])
- Lab → Mixes shows each mix's range of outcomes over 1 to 40 years, a bad year, its chance of reaching FI and how it fits your risk band ([#127], [#139])
- The leaderboard shows Sharpe, Sortino, max drawdown, Calmar and hit rate for each strategy, plus its backtest ([#133], [#139])
- Discount days: a scanner flags held, watchlist and quality names that fell hard, the research desk writes a buy, wait or avoid case for each, and the Bridge shows them ([#129], [#133], [#140])
- Settings → Box runs redeploy, status, check, backup, restore drill, logs and box script updates from buttons, and applies a changed compose file unless the change widens container access ([#126], [#128], [#134], [#135], [#138])
- Settings → Keys saves keys to the box without a terminal; values are sealed to the host, never shown back, and live Alpaca keys are refused ([#136], [#138])
- Broker exports upload straight into the inbox from Settings ([#130], [#134])
- A first-run checklist runs box setup from buttons, and the Symbol sheet shows the latest filing read ([#131], [#127])

### Changed

- Desks measure against your risk band and the strategy catalog, never one fixed plan ([#129])
- The strategy desk waits for the small-cap history before insider and drift nights, and registers filings lane variants (forward paper only) ([#122], [#123])

## 1.0.7 - 2026-11-08

### Added

- The lab can backtest insider-buying clusters in point-in-time small caps, built from SEC insider data since 2016 plus live Form 4s ([#118])
- The lab can backtest post-earnings drift in point-in-time small caps, using SEC first-filed EPS and 8-K release times ([#120])
- The leaderboard shows what each strategy's paper account did, and lists every filing-lane variant ([#117])

### Changed

- Small-cap lab verdicts count names without prices and stress-test delistings as total losses, so a strategy can't pass on survivors alone ([#119])

## 1.0.6 - 2026-11-08

### Added

- The engine paper-trades every lab strategy and the filings lane on the Alpaca paper account, each strategy in its own $1,000 sleeve with its own ledger; orders net into one day order per symbol, only on a paper account, and `DESK_PAPER_EXECUTE=0` stops them ([#115])
- The Strategy lab opens with a Race to live leaderboard of paper strategies against IWM, with the filings lane as one row ([#114], [#115])
- Settings › Desks switches each desk on or off and lifts the first-run guard, so no more editing desk.yaml ([#113], [#114])
- Strategy desk proposes one new variant a night, rotating through insider clusters, post-earnings drift and the filings lane ([#113])
- Alpaca free daily bars, a nightly small-cap universe ($50M–$2B with a liquidity floor) and an EDGAR new-filings feed for the filings lane ([#108])

### Fixed

- A snapshot that carries older closes is dated by those closes, so later trades roll forward on top: shares no longer revert, fake withdrawals are gone and margin debt stays ([#112])
- The FI forecast uses net deposits (money in minus money out) ([#112])
- 401(k) fund prices are spread between snapshots, so 1D and 1W returns have no snapshot-day jumps ([#112])
- History and flows checks warn only when something is actually wrong ([#112])

## 1.0.5 - 2026-11-08

### Added

- Settings has a Jobs panel with Run now for every scheduled job, and the health banner's Refresh data runs the job that fixes the failing check, so nothing needs SSH ([#102], [#107])
- The engine imports Fidelity's activity-and-orders history JSON: broker rows win over Escape Vektor's activity, tax lots and realized gains are rebuilt (FIFO for stocks and ETFs, average cost for mutual funds) with wash-sale disallowance, and margin interest is tracked ([#104])
- Filings desk scores up to 40 new small-cap SEC filings a night for the forward paper lane; advisory only, off by default ([#105])
- Alpaca paper keys can be set with `setup-truenas.sh set`, and `deploy.sh check` verifies the paper account; any non-paper Alpaca URL is refused ([#103])
- `setup-truenas.sh set KEY` changes one setting and redeploys, and `deploy.sh redeploy` re-reads env files ([#97])

### Changed

- Plan reads deposits from your activity, lists the rhythm it found and the money that came in, and shows irregular deposits as landed, never late ([#98], [#100])
- The FI forecast uses your average monthly deposits from the last 12 months of activity ([#99])
- Deposits, fills and unmatched trades read the imported broker history first ([#106])

## 1.0.4 - 2026-11-08

### Added

- `deploy.sh status` says when the installed compose is older than the checkout ([#92])

### Changed

- Deposits default to auto: the desk reads deposits from activity at each sync, predicts dates only for a clear pattern, and treats irregular cash as money-in that never reads as late or missed; `profile deposits-auto` switches an existing desk.yaml ([#95])

### Fixed

- Synced buys and sells without quantities roll forward correctly, so trades no longer show as losses, fake deposits or margin buys ([#94])
- Recomputed days drop triggers that no longer hold, stale broker snapshots are called out, and every missing key warns with one fix ([#94])
- Agent runs no longer fail on the Claude CLI rejecting the output schema ([#93])
- Transfers with EFT/ACH wording count as deposits or withdrawals in returns ([#90])
- The eval container takes sessions started from Claude projects and exports its redacted debug log ([#91])

## 1.0.3 - 2026-11-07

### Added

- `python -m desk.decisions.profile init --deposits` prints a deposits block to paste into an existing desk.yaml ([#88])

### Fixed

- Snapshot changes Escape Vektor didn't log (deposits, contributions, margin buys) count as money in or out, not return, and plan funds valued from snapshots no longer fire daily-move alerts ([#87])
- Deposit detection finds monthly brokerage transfers among one-off deposits, duplicate imports and transfer-coded rows, and the profile command runs without a warning ([#88])
- The eval container accepts its workspace trust and Remote Control prompts on its own ([#86])
- The TrueNAS app card's icon and Web UI button show without a manual refresh ([#85])

## 1.0.2 - 2026-11-07

### Changed

- The desk uses Escape Vektor's logo for its app icon, browser tab, phone home-screen icon and header mark ([#83])

## 1.0.1 - 2026-11-07

### Added

- Vektor Desk has its own logo: TrueNAS app icon, browser tab icon, phone home-screen icon and header mark ([#81])
- TrueNAS Apps shows the desk's icon and a Web UI button to the home-network address; `deploy.sh card` puts them back after YAML edits ([#80])

## 1.0.0 - 2026-11-07

Production-ready on the TrueNAS box with real data. Every roadmap phase is complete, every page passed a 480-shot sweep at three widths in both themes, and a backup restored cleanly.

### Added

- `python -m desk.decisions.profile init` drafts `desk.yaml` from the mirror (deposit cadence and amounts, accounts for wash-sale checks, plan sleeves and guardrails) and never overwrites; `/api/decisions/profile/status` shows which settings are still defaults ([#70])
- Settings shows the desk profile (version, what's still default, desks on, and a starter command when there is no desk.yaml) ([#76])
- Every page shows an engine health banner while checks fail or warn ([#75])
- The desk also answers at home at https://desk-lan.escape-vektor.com on a NAS LAN alias, with no router forward ([#79])
- Eval container lets a Claude Remote Control session QA the box read-only, with redacted service logs in data/run/logs ([#72])
- `python -m desk.engine daily --dry-run` and `python -m desk.agents dry-run <desk>` write nothing ([#71], [#73])

### Changed

- Agents refuse to run on failing engine health, start with only the Plan keeper and Tax desk, and hold their caps and queue under real cron timing ([#73])
- The plan keeper gets 10 runs a week, so trigger runs fit under the cap ([#74])

### Fixed

- Engine prices held symbols from Tiingo when Escape Vektor's closes lag, values snapshot days at the broker's price, classifies funds without Escape Vektor profiles, and gives every health problem a fix line ([#71])
- Departures board letters no longer render mirrored, long fund codes fit, and contrast passes across charts, tax badges and Preflight lamps ([#75])
- Deploys no longer refuse to run while the desk is idle ([#78])

## 0.11.0 - 2026-11-07

Foundation is done: the desk is live on the TrueNAS box over Tailscale, reading Escape Vektor's data through the read-only mirror. Every roadmap phase is now complete; 1.0 hardening is what's left.

### Added

- `deploy.sh restore-test` restore drill; Firestore errors now say why ([#67])

### Fixed

- The setup doc puts the reader account in the right project ([#67]) and says to open the desk in any browser with Tailscale connected ([#68])

## 0.10.0 - 2026-11-07

Scout and FI scenarios are done, so every planned phase is built. What remains for 1.0 is hardening on the box.

### Added

- Plan gains an FI path card (Monte Carlo fan, on-time odds, FI date range), and Lab Risk gains a factor exposure view with portfolio and per-holding loadings ([#65])

### Fixed

- The lab service no longer waits on a health check it can't pass ([#63])
- The setup doc warns against removing the locally built images when deleting the app ([#64])

## 0.9.0 - 2026-11-07

Flight record and Patterns are done: every decision is scored against following the plan, and each desk has a record you can judge it by.

### Added

- Flight record and Patterns pages; Journal rows show their latest score; plainer holdout copy on strategy pages ([#61])

### Fixed

- The setup script no longer stops when the checkout folder already exists, and it says where it stopped when something fails ([#60])

## 0.8.0 - 2026-11-07

The Strategy lab is done: strategies are specced, tested on history without seeing the future, and paper-traded for six months before any of them can inform a proposal.

### Added

- Strategy lab pages: stage rail, strategy tear sheets with verdict lamps and paper trading, and rule tests against never selling ([#58])
- Strategy detail carries the frozen spec, and list rows carry the hypothesis ([#57])

## 0.7.0 - 2026-11-07

Lab Compare and risk is done, which completes Tier 2 (phases 6 to 8). The engine is now complete through phase 11; the Strategy lab, Flight record and FI views come next.

### Added

- Lab Compare, Risk and Saved boards pages, with diverging bar, heatmap and scatter charts ([#55])
- FI Monte Carlo: 10,000 paths over US market history since 1926 using your Escape Vektor FI goal, plan mix, fees and deposits, with the FI date at the 10th, 50th and 90th percentile, the chance of reaching it on time and the return you'd need; factor exposure per holding for market, size, value, profitability, investment and momentum ([#54])

## 0.6.0 - 2026-11-07

Research is done, and phone alerts are complete with trigger hits. The Strategy lab and Flight record engines landed alongside; their views come next.

### Added

- Research views (dossiers, sources, watchlist, calendar), the Console popup, symbol search and dossiers in the symbol sheet ([#52])
- Research dossiers carry a verdict and today's value on the valuation strip ([#48])
- Strategy lab: spec parsing, a point-in-time simulator with costs, taxes and delistings, walk-forward with a locked two-year holdout, trial ledger, deflated Sharpe and PBO, nightly paper portfolios eligible after 182 days, and `/api/lab/strategies` ([#45])
- The lab runs on the box as its own no-network service, with overnight sweeps from 1 to 6 ET ([#47])
- Ken French industry, size and momentum portfolios back to 1963, a six-factor alpha check on every strategy, and backtests of your own rules (rebalance bands, deposit steering, harvest thresholds, margin on dips) over every start month; watchlist API ([#49])
- The Strategy desk works with the real lab, tests your plan rules and reads factor checks and French results plainly ([#48], [#50])
- Flight record engine: every decision scored at 30, 90 and 365 days against the plan, desk records, calibration, saves and the cost of off-plan trades; Patterns with base rates, drawdown recovery history and your own buying habits ([#51])

## 0.5.0 - 2026-11-07

Tier 1 is code complete: Bridge, Plan, Decisions with Preflight, and the Plan keeper and tax desk with their brief, crew tiles and tax calendar. It runs on demo data until the one-time box setup finishes phase 1. The Lab's compare and risk engine landed alongside.

### Added

- Today's brief on the Bridge; crew tiles with switches, kill switch, weekly usage and run log in Settings; tax calendar with wash-sale windows on the Plan page ([#44])
- Lab compare and risk engine: VaR/CVaR, beta, correlations, Sharpe/Sortino, capture, active share, scenario shocks, N-PORT look-through and sectors, plan adherence, after-tax account returns, and `/api/compare` ([#43])

## 0.4.0 - 2026-11-07

Decisions and Preflight are done: every proposal now shows its Preflight lights, an override needs a reason, and the Journal keeps score. The research data feeds for phase 6 landed alongside.

### Added

- Decisions page with the proposal queue, Preflight annunciator, override box and order ticket; Journal with the stamped ledger, discipline streak and unmatched trades; top three proposals on the Bridge ([#41])
- Nightly research data from SEC EDGAR, FRED and Finnhub (filings, company facts, earnings, insider trades, rates and VIX), with holding signals, macro metrics, an earnings trigger, and `/api/engine/research` and `/api/engine/macro` ([#40])

## 0.3.0 - 2026-11-07

Engine core and Plan are done. Preflight, desk brief slices and triggers from phases 4 and 5 landed alongside, so the Plan keeper and tax desk now run on real engine numbers.

### Added

- Bridge gets a 7-tile KPI row with drawers, value versus the plan and S&P 500 shadows, cockpit gauges and drift bullets; new Plan page with rules, funds and a modelled deposit split ([#37])
- Preflight for every trade idea (six lamps with before and after, margin cost in dollars, lot picks and short/long-term gain, wash-sale checks across accounts), plus realized and unrealized gains, harvestable losses and a wash-sale calendar (`POST /api/preflight`, `/api/engine/preflight`, `/api/engine/wash`) ([#35])
- Engine brief slices for each agent desk, daily triggers (margin debit, big moves, concentration, rule breaches, lot exports, landed deposits) with phone alerts the first day they appear, marginal tax rate from Escape Vektor's tax estimate, and harvest value ([#36])
- Rule breaches and landed deposits wake the Plan keeper, and the agents read the real engine brief ([#38])

## 0.2.0 - 2026-11-07

Bridge and Symbol sheet are live on demo data, the engine core behind phase 3 is in, and phone alerts are wired through every package.

### Added

- Bridge with the departures board, Symbol sheet, KPI tiles with drill drawers, a value chart with table view, and a market clock that follows the live feed ([#33])
- Engine core: flows, TWR and XIRR, plan and S&P 500 shadow portfolios, drift and rule checks, margin cost and call distance, concentration, drawdown and costs, with data health and `/api/engine/metrics`, `/series`, `/health`, `/prices` and `/api/live/intraday` ([#30])
- Phone alerts through a self-hosted ntfy server on the desk node: `desk.notify.publish()` for every package, alerts, research and ops topics, daily stale-mirror and token-renewal checks, and deploy and backup failure alerts ([#26])
- Decisions: phone alerts for new desk proposals, late deposits, trades without a decision record and wash-sale windows clearing, with an `alerts.min_priority` dial ([#27])
- Agents: phone alerts when a Console answer or research dossier is ready and when a desk run fails ([#28])
- One-time setup checklist ([docs/setup.md](docs/setup.md)) and `scripts/check.sh`, which runs every local check a PR needs; auto-deploy alerts the phone when a deploy needs a hand step ([#29])
- Compose check runs off the box ([#32])

## 0.1.0 - 2026-11-07

Foundation is code complete and runs on synthetic demo data; the box itself waits on the one-time setup. Early pieces of later phases landed alongside it.

### Added

- Infrastructure: compose stack for TrueNAS (Tailscale sidecar, Caddy with Porkbun DNS-01), read-only Firestore mirror with change history, scheduler, backups, deploy and setup scripts ([#5])
- Package seams: routers from `desk/*/api.py`, schemas from `desk/*/schema.py` applied to `desk.db` at startup, jobs from `desk/*/jobs.py` under run locks, and shared test fixtures ([#9])
- Synthetic demo data: `desk/demo.py` builds a two-year synthetic `mirror.db` for tests and demo mode (`DESK_DEMO=1`) ([#14])
- The image builds the web app from `ui/` and the API serves it with client-side route fallback ([#17])
- UI shell with pill nav, phone dock, market clock, light and graphite themes, and a Settings page showing mirror freshness and the Claude token ([#21])
- Engine: daily holdings rebuilt from the mirror's change history, with `/api/engine/holdings` and `/api/engine/value` ([#11])
- Engine: Fidelity lot and realized gain/loss export import from `inbox/fidelity/`, with `/api/engine/lots` ([#16])
- Engine: live quotes and `/api/live` (live value, day change, stale flag), market clock with NYSE holidays, and a capped Tiingo daily-history backfill ([#19])
- Decisions: desk profile from `desk.yaml` and versioned plan rules, every rule change logged as a decision record ([#12])
- Decisions: decision records with Preflight results, overrides and reasons; queue, order tickets, journal, unmatched-trade logging and coverage summary; Python API for the agents ([#20])
- Decisions: deposit schedule with landed, late and expected paydays, and a tax calendar of year-end dates, deposits, wash-sale clear dates and your own events ([#22])
- Agents runner: `claude -p` adapter on the subscription, fake adapter, run log, Settings switches, weekly caps and `/api/agents/status` ([#10])
- Plan keeper and tax desk on the engine brief, with a number check and proposals written to decision records; brief and run log endpoints ([#15])
- Research desk with dossiers, Skeptic counter-cases, risk desk, Console questions (run now or tonight), and engine triggers that wake the right desk ([#18])
- Strategy desk writing experiment requests for the lab, lab reviews, and Scout drawing on lab-eligible strategies ([#23])
- Cross-package integration tests: every package router mounted, every read endpoint answering on demo data, jobs discovered under run locks, and the plan keeper writing real decision records on demo data ([#24], [#25])

## 0.0.0 - 2026-11-07

Planning: concept, architecture, statistics, agents and design plans, roadmap and project plan ([#1], [#2], [#3], [#4], [#6]).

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
[#24]: https://github.com/inzodious/vektor-desk/pull/24
[#25]: https://github.com/inzodious/vektor-desk/pull/25
[#26]: https://github.com/inzodious/vektor-desk/pull/26
[#27]: https://github.com/inzodious/vektor-desk/pull/27
[#28]: https://github.com/inzodious/vektor-desk/pull/28
[#29]: https://github.com/inzodious/vektor-desk/pull/29
[#30]: https://github.com/inzodious/vektor-desk/pull/30
[#32]: https://github.com/inzodious/vektor-desk/pull/32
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
[#60]: https://github.com/inzodious/vektor-desk/pull/60
[#61]: https://github.com/inzodious/vektor-desk/pull/61
[#63]: https://github.com/inzodious/vektor-desk/pull/63
[#64]: https://github.com/inzodious/vektor-desk/pull/64
[#65]: https://github.com/inzodious/vektor-desk/pull/65
[#67]: https://github.com/inzodious/vektor-desk/pull/67
[#68]: https://github.com/inzodious/vektor-desk/pull/68
[#70]: https://github.com/inzodious/vektor-desk/pull/70
[#71]: https://github.com/inzodious/vektor-desk/pull/71
[#72]: https://github.com/inzodious/vektor-desk/pull/72
[#73]: https://github.com/inzodious/vektor-desk/pull/73
[#74]: https://github.com/inzodious/vektor-desk/pull/74
[#75]: https://github.com/inzodious/vektor-desk/pull/75
[#76]: https://github.com/inzodious/vektor-desk/pull/76
[#78]: https://github.com/inzodious/vektor-desk/pull/78
[#79]: https://github.com/inzodious/vektor-desk/pull/79
[#80]: https://github.com/inzodious/vektor-desk/pull/80
[#81]: https://github.com/inzodious/vektor-desk/pull/81
[#83]: https://github.com/inzodious/vektor-desk/pull/83
[#85]: https://github.com/inzodious/vektor-desk/pull/85
[#86]: https://github.com/inzodious/vektor-desk/pull/86
[#87]: https://github.com/inzodious/vektor-desk/pull/87
[#88]: https://github.com/inzodious/vektor-desk/pull/88
[#90]: https://github.com/inzodious/vektor-desk/pull/90
[#91]: https://github.com/inzodious/vektor-desk/pull/91
[#92]: https://github.com/inzodious/vektor-desk/pull/92
[#93]: https://github.com/inzodious/vektor-desk/pull/93
[#94]: https://github.com/inzodious/vektor-desk/pull/94
[#95]: https://github.com/inzodious/vektor-desk/pull/95
[#97]: https://github.com/inzodious/vektor-desk/pull/97
[#98]: https://github.com/inzodious/vektor-desk/pull/98
[#99]: https://github.com/inzodious/vektor-desk/pull/99
[#100]: https://github.com/inzodious/vektor-desk/pull/100
[#102]: https://github.com/inzodious/vektor-desk/pull/102
[#103]: https://github.com/inzodious/vektor-desk/pull/103
[#104]: https://github.com/inzodious/vektor-desk/pull/104
[#105]: https://github.com/inzodious/vektor-desk/pull/105
[#106]: https://github.com/inzodious/vektor-desk/pull/106
[#107]: https://github.com/inzodious/vektor-desk/pull/107
[#108]: https://github.com/inzodious/vektor-desk/pull/108
[#112]: https://github.com/inzodious/vektor-desk/pull/112
[#113]: https://github.com/inzodious/vektor-desk/pull/113
[#114]: https://github.com/inzodious/vektor-desk/pull/114
[#115]: https://github.com/inzodious/vektor-desk/pull/115
[#117]: https://github.com/inzodious/vektor-desk/pull/117
[#118]: https://github.com/inzodious/vektor-desk/pull/118
[#119]: https://github.com/inzodious/vektor-desk/pull/119
[#120]: https://github.com/inzodious/vektor-desk/pull/120
[#122]: https://github.com/inzodious/vektor-desk/pull/122
[#123]: https://github.com/inzodious/vektor-desk/pull/123
[#125]: https://github.com/inzodious/vektor-desk/pull/125
[#126]: https://github.com/inzodious/vektor-desk/pull/126
[#127]: https://github.com/inzodious/vektor-desk/pull/127
[#128]: https://github.com/inzodious/vektor-desk/pull/128
[#129]: https://github.com/inzodious/vektor-desk/pull/129
[#130]: https://github.com/inzodious/vektor-desk/pull/130
[#131]: https://github.com/inzodious/vektor-desk/pull/131
[#132]: https://github.com/inzodious/vektor-desk/pull/132
[#133]: https://github.com/inzodious/vektor-desk/pull/133
[#134]: https://github.com/inzodious/vektor-desk/pull/134
[#135]: https://github.com/inzodious/vektor-desk/pull/135
[#136]: https://github.com/inzodious/vektor-desk/pull/136
[#137]: https://github.com/inzodious/vektor-desk/pull/137
[#138]: https://github.com/inzodious/vektor-desk/pull/138
[#139]: https://github.com/inzodious/vektor-desk/pull/139
[#140]: https://github.com/inzodious/vektor-desk/pull/140
[#142]: https://github.com/inzodious/vektor-desk/pull/142
[#143]: https://github.com/inzodious/vektor-desk/pull/143
[#144]: https://github.com/inzodious/vektor-desk/pull/144
[#146]: https://github.com/inzodious/vektor-desk/pull/146
[#147]: https://github.com/inzodious/vektor-desk/pull/147
[#148]: https://github.com/inzodious/vektor-desk/pull/148
[#150]: https://github.com/inzodious/vektor-desk/pull/150
[#151]: https://github.com/inzodious/vektor-desk/pull/151
[#152]: https://github.com/inzodious/vektor-desk/pull/152
[#153]: https://github.com/inzodious/vektor-desk/pull/153
[#154]: https://github.com/inzodious/vektor-desk/pull/154
[#155]: https://github.com/inzodious/vektor-desk/pull/155
[#156]: https://github.com/inzodious/vektor-desk/pull/156
[#157]: https://github.com/inzodious/vektor-desk/pull/157
[#158]: https://github.com/inzodious/vektor-desk/pull/158
[#159]: https://github.com/inzodious/vektor-desk/pull/159
[#160]: https://github.com/inzodious/vektor-desk/pull/160
[#161]: https://github.com/inzodious/vektor-desk/pull/161
[#162]: https://github.com/inzodious/vektor-desk/pull/162
[#163]: https://github.com/inzodious/vektor-desk/pull/163
[#164]: https://github.com/inzodious/vektor-desk/pull/164
[#165]: https://github.com/inzodious/vektor-desk/pull/165
[#167]: https://github.com/inzodious/vektor-desk/pull/167
[#168]: https://github.com/inzodious/vektor-desk/pull/168
[#169]: https://github.com/inzodious/vektor-desk/pull/169
[#170]: https://github.com/inzodious/vektor-desk/pull/170
[#171]: https://github.com/inzodious/vektor-desk/pull/171
[#173]: https://github.com/inzodious/vektor-desk/pull/173
[#174]: https://github.com/inzodious/vektor-desk/pull/174
[#175]: https://github.com/inzodious/vektor-desk/pull/175
[#176]: https://github.com/inzodious/vektor-desk/pull/176
[#177]: https://github.com/inzodious/vektor-desk/pull/177
[#178]: https://github.com/inzodious/vektor-desk/pull/178
[#179]: https://github.com/inzodious/vektor-desk/pull/179
[#180]: https://github.com/inzodious/vektor-desk/pull/180
[#181]: https://github.com/inzodious/vektor-desk/pull/181
[#183]: https://github.com/inzodious/vektor-desk/pull/183
[#184]: https://github.com/inzodious/vektor-desk/pull/184
[#185]: https://github.com/inzodious/vektor-desk/pull/185
[#186]: https://github.com/inzodious/vektor-desk/pull/186
[#187]: https://github.com/inzodious/vektor-desk/pull/187
[#188]: https://github.com/inzodious/vektor-desk/pull/188
[#191]: https://github.com/inzodious/vektor-desk/pull/191
[#192]: https://github.com/inzodious/vektor-desk/pull/192
[#193]: https://github.com/inzodious/vektor-desk/pull/193
[#194]: https://github.com/inzodious/vektor-desk/pull/194
[#195]: https://github.com/inzodious/vektor-desk/pull/195
[#196]: https://github.com/inzodious/vektor-desk/pull/196
[#197]: https://github.com/inzodious/vektor-desk/pull/197
[#198]: https://github.com/inzodious/vektor-desk/pull/198
[#199]: https://github.com/inzodious/vektor-desk/pull/199
[#200]: https://github.com/inzodious/vektor-desk/pull/200
[#201]: https://github.com/inzodious/vektor-desk/pull/201
[#202]: https://github.com/inzodious/vektor-desk/pull/202
[#203]: https://github.com/inzodious/vektor-desk/pull/203
[#204]: https://github.com/inzodious/vektor-desk/pull/204
[#205]: https://github.com/inzodious/vektor-desk/pull/205
[#206]: https://github.com/inzodious/vektor-desk/pull/206
[#207]: https://github.com/inzodious/vektor-desk/pull/207
[#208]: https://github.com/inzodious/vektor-desk/pull/208
[#209]: https://github.com/inzodious/vektor-desk/pull/209
[#210]: https://github.com/inzodious/vektor-desk/pull/210
[#211]: https://github.com/inzodious/vektor-desk/pull/211
[#212]: https://github.com/inzodious/vektor-desk/pull/212
[#213]: https://github.com/inzodious/vektor-desk/pull/213
[#214]: https://github.com/inzodious/vektor-desk/pull/214
[#215]: https://github.com/inzodious/vektor-desk/pull/215
[#216]: https://github.com/inzodious/vektor-desk/pull/216
[#217]: https://github.com/inzodious/vektor-desk/pull/217
[#218]: https://github.com/inzodious/vektor-desk/pull/218
[#219]: https://github.com/inzodious/vektor-desk/pull/219
[#220]: https://github.com/inzodious/vektor-desk/pull/220
[#221]: https://github.com/inzodious/vektor-desk/pull/221
[#222]: https://github.com/inzodious/vektor-desk/pull/222
[#223]: https://github.com/inzodious/vektor-desk/pull/223
[#224]: https://github.com/inzodious/vektor-desk/pull/224
[#225]: https://github.com/inzodious/vektor-desk/pull/225
[#226]: https://github.com/inzodious/vektor-desk/pull/226
[#227]: https://github.com/inzodious/vektor-desk/pull/227
[#228]: https://github.com/inzodious/vektor-desk/pull/228
[#229]: https://github.com/inzodious/vektor-desk/pull/229
[#230]: https://github.com/inzodious/vektor-desk/pull/230
[#231]: https://github.com/inzodious/vektor-desk/pull/231
[#232]: https://github.com/inzodious/vektor-desk/pull/232
[#233]: https://github.com/inzodious/vektor-desk/pull/233
[#234]: https://github.com/inzodious/vektor-desk/pull/234
[#236]: https://github.com/inzodious/vektor-desk/pull/236
[#237]: https://github.com/inzodious/vektor-desk/pull/237
[#238]: https://github.com/inzodious/vektor-desk/pull/238
[#239]: https://github.com/inzodious/vektor-desk/pull/239
[#240]: https://github.com/inzodious/vektor-desk/pull/240
[#241]: https://github.com/inzodious/vektor-desk/pull/241
[#242]: https://github.com/inzodious/vektor-desk/pull/242
[#243]: https://github.com/inzodious/vektor-desk/pull/243
[#244]: https://github.com/inzodious/vektor-desk/pull/244
[#245]: https://github.com/inzodious/vektor-desk/pull/245
[#246]: https://github.com/inzodious/vektor-desk/pull/246
[#247]: https://github.com/inzodious/vektor-desk/pull/247
[#248]: https://github.com/inzodious/vektor-desk/pull/248
[#249]: https://github.com/inzodious/vektor-desk/pull/249
[#250]: https://github.com/inzodious/vektor-desk/pull/250
[#251]: https://github.com/inzodious/vektor-desk/pull/251
[#252]: https://github.com/inzodious/vektor-desk/pull/252
[#253]: https://github.com/inzodious/vektor-desk/pull/253
[#254]: https://github.com/inzodious/vektor-desk/pull/254
[#255]: https://github.com/inzodious/vektor-desk/pull/255
[#256]: https://github.com/inzodious/vektor-desk/pull/256
[#257]: https://github.com/inzodious/vektor-desk/pull/257
[#258]: https://github.com/inzodious/vektor-desk/pull/258
[#259]: https://github.com/inzodious/vektor-desk/pull/259
[#260]: https://github.com/inzodious/vektor-desk/pull/260
[#261]: https://github.com/inzodious/vektor-desk/pull/261
[#262]: https://github.com/inzodious/vektor-desk/pull/262
[#263]: https://github.com/inzodious/vektor-desk/pull/263
[#264]: https://github.com/inzodious/vektor-desk/pull/264
[#265]: https://github.com/inzodious/vektor-desk/pull/265
[#266]: https://github.com/inzodious/vektor-desk/pull/266
[#267]: https://github.com/inzodious/vektor-desk/pull/267
[#268]: https://github.com/inzodious/vektor-desk/pull/268
[#269]: https://github.com/inzodious/vektor-desk/pull/269
[#270]: https://github.com/inzodious/vektor-desk/pull/270
[#271]: https://github.com/inzodious/vektor-desk/pull/271
[#272]: https://github.com/inzodious/vektor-desk/pull/272
[#273]: https://github.com/inzodious/vektor-desk/pull/273
[#274]: https://github.com/inzodious/vektor-desk/pull/274
[#275]: https://github.com/inzodious/vektor-desk/pull/275
[#276]: https://github.com/inzodious/vektor-desk/pull/276
[#277]: https://github.com/inzodious/vektor-desk/pull/277
[#278]: https://github.com/inzodious/vektor-desk/pull/278
[#279]: https://github.com/inzodious/vektor-desk/pull/279
[#280]: https://github.com/inzodious/vektor-desk/pull/280
[#281]: https://github.com/inzodious/vektor-desk/pull/281
[#282]: https://github.com/inzodious/vektor-desk/pull/282
[#283]: https://github.com/inzodious/vektor-desk/pull/283
[#284]: https://github.com/inzodious/vektor-desk/pull/284
[#285]: https://github.com/inzodious/vektor-desk/pull/285
[#286]: https://github.com/inzodious/vektor-desk/pull/286
[#287]: https://github.com/inzodious/vektor-desk/pull/287
[#288]: https://github.com/inzodious/vektor-desk/pull/288
[#289]: https://github.com/inzodious/vektor-desk/pull/289
[#290]: https://github.com/inzodious/vektor-desk/pull/290
[#291]: https://github.com/inzodious/vektor-desk/pull/291
[#292]: https://github.com/inzodious/vektor-desk/pull/292
[#293]: https://github.com/inzodious/vektor-desk/pull/293
[#294]: https://github.com/inzodious/vektor-desk/pull/294
[#295]: https://github.com/inzodious/vektor-desk/pull/295
[#296]: https://github.com/inzodious/vektor-desk/pull/296
[#297]: https://github.com/inzodious/vektor-desk/pull/297
[#298]: https://github.com/inzodious/vektor-desk/pull/298
[#299]: https://github.com/inzodious/vektor-desk/pull/299
[#300]: https://github.com/inzodious/vektor-desk/pull/300
[#301]: https://github.com/inzodious/vektor-desk/pull/301
[#303]: https://github.com/inzodious/vektor-desk/pull/303
[#304]: https://github.com/inzodious/vektor-desk/pull/304
[#305]: https://github.com/inzodious/vektor-desk/pull/305
[#306]: https://github.com/inzodious/vektor-desk/pull/306
[#307]: https://github.com/inzodious/vektor-desk/pull/307
[#308]: https://github.com/inzodious/vektor-desk/pull/308
[#309]: https://github.com/inzodious/vektor-desk/pull/309
[#310]: https://github.com/inzodious/vektor-desk/pull/310
[#311]: https://github.com/inzodious/vektor-desk/pull/311
[#312]: https://github.com/inzodious/vektor-desk/pull/312
[#313]: https://github.com/inzodious/vektor-desk/pull/313
[#314]: https://github.com/inzodious/vektor-desk/pull/314
[#315]: https://github.com/inzodious/vektor-desk/pull/315
[#316]: https://github.com/inzodious/vektor-desk/pull/316
[#317]: https://github.com/inzodious/vektor-desk/pull/317
[#318]: https://github.com/inzodious/vektor-desk/pull/318
[#319]: https://github.com/inzodious/vektor-desk/pull/319
[#320]: https://github.com/inzodious/vektor-desk/pull/320
[#321]: https://github.com/inzodious/vektor-desk/pull/321
[#322]: https://github.com/inzodious/vektor-desk/pull/322
[#323]: https://github.com/inzodious/vektor-desk/pull/323
[#324]: https://github.com/inzodious/vektor-desk/pull/324
[#325]: https://github.com/inzodious/vektor-desk/pull/325
[#326]: https://github.com/inzodious/vektor-desk/pull/326
[#327]: https://github.com/inzodious/vektor-desk/pull/327
[#328]: https://github.com/inzodious/vektor-desk/pull/328
[#329]: https://github.com/inzodious/vektor-desk/pull/329
[#330]: https://github.com/inzodious/vektor-desk/pull/330
[#331]: https://github.com/inzodious/vektor-desk/pull/331
[#332]: https://github.com/inzodious/vektor-desk/pull/332
[#333]: https://github.com/inzodious/vektor-desk/pull/333
[#334]: https://github.com/inzodious/vektor-desk/pull/334
[#335]: https://github.com/inzodious/vektor-desk/pull/335
[#336]: https://github.com/inzodious/vektor-desk/pull/336
[#337]: https://github.com/inzodious/vektor-desk/pull/337
[#338]: https://github.com/inzodious/vektor-desk/pull/338
[#339]: https://github.com/inzodious/vektor-desk/pull/339
[#340]: https://github.com/inzodious/vektor-desk/pull/340
[#341]: https://github.com/inzodious/vektor-desk/pull/341
[#342]: https://github.com/inzodious/vektor-desk/pull/342
[#343]: https://github.com/inzodious/vektor-desk/pull/343
[#344]: https://github.com/inzodious/vektor-desk/pull/344
[#345]: https://github.com/inzodious/vektor-desk/pull/345
[#346]: https://github.com/inzodious/vektor-desk/pull/346
[#347]: https://github.com/inzodious/vektor-desk/pull/347
[#348]: https://github.com/inzodious/vektor-desk/pull/348
[#349]: https://github.com/inzodious/vektor-desk/pull/349
[#350]: https://github.com/inzodious/vektor-desk/pull/350
[#351]: https://github.com/inzodious/vektor-desk/pull/351
[#352]: https://github.com/inzodious/vektor-desk/pull/352
[#353]: https://github.com/inzodious/vektor-desk/pull/353
[#354]: https://github.com/inzodious/vektor-desk/pull/354
[#355]: https://github.com/inzodious/vektor-desk/pull/355
[#356]: https://github.com/inzodious/vektor-desk/pull/356
[#357]: https://github.com/inzodious/vektor-desk/pull/357
[#358]: https://github.com/inzodious/vektor-desk/pull/358
[#359]: https://github.com/inzodious/vektor-desk/pull/359
[#360]: https://github.com/inzodious/vektor-desk/pull/360
[#361]: https://github.com/inzodious/vektor-desk/pull/361
[#362]: https://github.com/inzodious/vektor-desk/pull/362
[#363]: https://github.com/inzodious/vektor-desk/pull/363
[#364]: https://github.com/inzodious/vektor-desk/pull/364
[#365]: https://github.com/inzodious/vektor-desk/pull/365
[#366]: https://github.com/inzodious/vektor-desk/pull/366
[#367]: https://github.com/inzodious/vektor-desk/pull/367
[#368]: https://github.com/inzodious/vektor-desk/pull/368
[#369]: https://github.com/inzodious/vektor-desk/pull/369
[#370]: https://github.com/inzodious/vektor-desk/pull/370
[#371]: https://github.com/inzodious/vektor-desk/pull/371
[#372]: https://github.com/inzodious/vektor-desk/pull/372
[#373]: https://github.com/inzodious/vektor-desk/pull/373
[#374]: https://github.com/inzodious/vektor-desk/pull/374
[#375]: https://github.com/inzodious/vektor-desk/pull/375
[#376]: https://github.com/inzodious/vektor-desk/pull/376
