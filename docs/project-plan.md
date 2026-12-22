# Project plan

## Goal

A decision instrument for one investor: every buy, sell, rebalance or deliberate pass is checked against the plan before it happens, recorded with its reasoning, and scored afterwards against simply following the plan. Statistics, live tracking, research and agents feed that loop.

## What 1.0 means

The concept's success measures are the bar:

1. Every trade at Fidelity matches a decision record (at least 95 percent after three months).
2. No rule break goes through without a logged override.
3. The daily check takes under three minutes on a phone.
4. December's loss-sale plan comes from the desk (Tier 1 by December 6; see `ROADMAP.md`).
5. After six months the Flight record says which desks beat following the plan, and the rest are switched off.

Plus the usual bar: numbers match the brokerage on a spot check, and every page works at 1920, 1440 and 390 wide in light and dark.

## Workstreams

Each workstream is its own project thread and owns its files. Nobody edits another workstream's files; changes go to the owner by message.

| Workstream | Owns | Delivers first |
|---|---|---|
| Lead (roadmap and plan) | `README.md`, `ROADMAP.md`, `CHANGELOG.md`, `CLAUDE.md`, `.github/`, `docs/project-plan.md` | This plan and the roadmap |
| Concept | `docs/concept.md` | Purpose, areas, loops, tiers (PR #1) |
| Infrastructure | `docs/architecture.md`, `deploy/`, the mirror, scheduler, backup and status code in `desk/`, and the shared Python scaffold (`pyproject.toml`, `desk/config.py`, `desk/db.py`, `tests/conftest.py`) | Stack, network, mirror, secrets (PR #5) |
| Statistics | `docs/statistics.md`, later the engine (Python) and Preflight | Metric catalogue and the engine's output contract (PR #4) |
| AI agents | `docs/agents.md`, later the agent runner and prompts | Desks, schedules, guardrails, usage budget, proposal contract (PR #2) |
| Dashboards and design | `docs/design.md`, `mockups/`, later the web app's look | Look, navigation, 12 clickable mockups (PR #6) |

## How the workstreams fit together

```
Concept ──► every other doc (what we are building and why)
Infrastructure ──► mirror tables ──► Statistics engine ──► output contract
                                                         ├──► AI agents read it, write proposals
                                                         └──► Dashboards render it
```

- **The output contract is the seam.** Statistics publishes metric ids, SQLite tables and the JSON shape. Agents and Dashboards build against it, not against each other's internals. Changes to it go through the Statistics thread.
- **The mirror schema is the second seam.** Infrastructure publishes the mirrored table names and columns; Statistics builds on them.
- **The decision record is the third.** Concept defines its fields; AI agents write proposals into it; Statistics scores it; Dashboards design Decisions and Bridge around it.
- **Phase and dependency notes go to Lead**, who folds them into `ROADMAP.md`.

## Working rules

- Each phase is built by the workstreams that own its pieces, one PR per workstream per phase, into `main`. Lead cuts the phase's version once all its pieces are in.
- Branch from the latest `main`; re-merge `main` before asking for review. A thread pushes only its own branch.
- No CI minutes: every PR is validated locally (lint, tests, build, and Playwright screenshots at 1920, 1440 and 390 in light and dark for anything visual), and the PR says what ran.
- Lead validates and merges (Joshua's go-ahead of November 7 to implement everything). Validation: re-merged on the latest `main`, lint and the full test suite green, UI build green, screenshots checked for anything visual. Joshua can still merge or revert anything himself.
- Docs are short, plain and scannable: tables over paragraphs, no walls of text.
- Synthetic fixtures only. Real data never leaves the TrueNAS box.

## Code layout

Parallel workstreams stay conflict-free by owning packages, not files scattered across the tree.

| Path | Owner |
|---|---|
| `desk/api/app.py`, `desk/config.py`, `desk/db.py`, `desk/mirror/`, `desk/scheduler.py`, `desk/backup.py`, `desk/status.py`, `deploy/`, `Dockerfile`, `tests/fakes.py` | Infrastructure |
| `desk/engine/` (metrics, market data, lots, Preflight, lab) | Statistics |
| `desk/decisions/` (decision records, queue, overrides, order tickets, rules and desk profile) | Concept |
| `desk/agents/` (runner, adapters, prompts, desks) | AI agents |
| `desk/opportunities/` (buying opportunities list, night step) | Opportunities thread |
| `ui/` (the whole web app) | Dashboards and design |
| `tests/<package>/` | The package's owner |
| `tests/integration/` (cross-package wiring) | Lead |

Shared seams, so nobody edits another owner's code:

- **Routes.** Each package exposes `router` in `desk/<package>/api.py`; `app.py` includes every package router it finds. Path owners: Infrastructure `/api/health`, `/api/status`, `/api/positions`; Statistics `/api/live`, `/api/preflight`, `/api/compare`, `/api/engine/...`; Concept `/api/decisions/...`; AI agents `/api/agents/...`. A new prefix is claimed in the owner's doc first.
- **Tables.** Each package declares its own tables in `desk/<package>/schema.py`; startup applies them in `desk.db`. Only the owner writes its tables; others read through the owner's functions or published views.
- **Jobs.** Each package lists scheduled jobs in `desk/<package>/jobs.py`; the scheduler picks them up.
- **Dependencies.** Add your own lines to `pyproject.toml` or `ui/package.json`; never reorder or remove others'. Re-merge `main` before review.
- **Synthetic demo data.** Infrastructure publishes one synthetic `mirror.db` builder that every package's tests and the UI's demo mode use.

## Decisions so far

| Date | Decision |
|---|---|
| 2026-11-07 | Self-host on TrueNAS as a Docker Compose app; Escape Vektor stays on Netlify and DNS stays at Porkbun |
| 2026-11-07 | Private: Tailscale only, `desk.escape-vektor.com` points at the Tailscale sidecar's address; certificate through Porkbun's DNS API |
| 2026-11-07 | Read-only Firestore mirror into SQLite; the desk never writes to Escape Vektor |
| 2026-11-07 | Agents run the Claude Code CLI (`claude -p`) on a `claude setup-token` token; no paid API, no Agent SDK with subscription login |
| 2026-11-07 | Advisory only: no broker credentials, no trade execution |
| 2026-11-08 | Alpaca paper trading allowed for the Strategy lab; a live $1,000 Alpaca sandbox only after a strategy survives 6 months of paper, with hard caps and a kill switch. Fidelity stays advisory |
| 2026-11-08 | No single target plan: Plan v3 is one safe mix in a strategy catalog. A risk profile sets the bands. ASTS is a held-conviction position with its own band (tax-loss sale Dec 7–15, rebuy after 31 days). Never buy single stocks on margin. Every box chore becomes a button |
| 2026-11-10 | Results reviews for day, week, month and year with a debrief, and one plan per holding, running on the box by 2026-11-11 |
| 2026-11-10 | The December ASTS loss sale keeps its planned size and has no rebuy step: the November 5 buys are the replacement shares. It is a stock plan step he approves in the app |
| 2026-11-10 | Rework threads from the outside review (`docs/review-2026-11.md`) may edit engine and interface files across workstreams for their listed items. Every PR still goes through Lead, and workstreams re-merge `main` after each lands |
| 2026-11-11 | Horizon is the default for heavy work until the NAS gets more RAM (his call). Only the lab's data may be sent to a worker; accounts, holdings and the Escape Vektor copy never leave the box without his decision. No broker keys on a worker |
| 2026-11-11 | An image built off the box is loaded only when its builder's key fingerprint is listed on main and he tapped Approve builder. Lead adds the fingerprint; the tap is his |
| 2026-11-11 | Research, Scout, Strategy, Discounts and Filings desks are on by default, by his message; an existing profile was switched on once, and the switch is recorded |
| 2026-11-11 | Prices on every page are the newest the desk has. Only cash, share counts and deposits may wait on the bank sync. Labelling a page "behind" is not a fix |
| 2026-11-11 | Buying opportunities are their own package, `desk/opportunities/` with `/api/opportunities`, owned by the Opportunities thread |
| 2026-11-12 | No merges from 23:00 to 03:00 Eastern: a build that goes live before 03:00 restarts the night from the top and reruns its steps; after 03:00 it only carries on. Night fixes are batched into one merge |
| 2026-11-12 | The Plan keeper checks once per book day; a restarted night never spends a second paid run on the same day |
| 2026-11-12 | A desk proposal that pulls against a plan step he approved is cleared by the queue rule with its reason, without a model call |
| 2026-11-12 | Builds on Horizon stay parked until he taps Approve builder; the NAS builds for itself meanwhile |
| 2026-11-12 | The desk never shows a data warning it can clear by itself and never tells him to run a job. Only what needs his hands shows, in one plain sentence, and the action named must really clear it |
| 2026-11-12 | "Holdings never leave the box" also covers weights and labels derived from his holdings or plan. The plan mix and his other single stocks stay in box-only data, and the lab file marks no name as his |
| 2026-11-13 | Stock screens test on a public list (the 200 largest US companies at mid-2011), never on names picked with hindsight |
| 2026-11-13 | At rest a row shows a name, a verdict and one number; explanations, benchmarks and caveats open on a tap (his feedback) |
| 2026-11-13 | Threads are paced on his subscription: one PR per item, one full check per head, merges batched into few deploys. The desks' night work comes first |
| 2026-11-15 | The NAS has 32 GB and every feature comes back to it. Every desk container keeps a hard memory limit, 2.5 GiB in total, under the NAS's shared rules |
| 2026-11-15 | A thread merges its own finished PR and tells him only the one step left for him, outside 23:00 to 03:00 Eastern (his call) |
| 2026-11-16 | Plan mix is 80% FXAIX, 10% FTIHX, 10% FTEC, and Sector leaders runs on Alpaca paper (his "Go all") |
| 2026-11-17 | Keys are entered by a terminal command on his machine, never through a page field, and box config is handed over as the file itself (his calls of 2026-11-17 and 2026-11-18) |
| 2026-11-20 | The NAS runs the lab's night itself; a worker is offered work only by a switch that is off by default. The lab stays at 3 workers and 512 MB: more width would cost him a compose paste |
| 2026-11-23 | The desk backs itself up every night and checks the restore itself; the paper race needs 182 unbroken days |
| 2026-12-10 | Faults a box read finds are fixed and merged the same night without asking (Joshua: auto-approve everything found tonight, and merge) |
| 2026-12-10 | The broker read is only as fresh as Escape Vektor's last save; health says its age, and the daily save belongs to Escape Vektor's server pull |
| 2026-12-16 | The desk is tailored to Joshua alone, around his flight plan; the user-agnostic approach is dropped. Plan figures live on the box, never in the repo |
| 2026-12-16 | The lab trains and tests every night with no model calls; a weekday email lists his action items |
| 2026-12-16 | Threads merge their own PRs for good (Joshua: auto permission, forever), still not 23:00 to 03:00 ET |
| 2026-12-16 | The desk's memory total goes from 2,560 MiB to 8 GiB (Joshua: memory keeps falling short) |
| 2026-12-16 | Orders and transfers are placed by Joshua. The desk and its threads prepare, check and remind; nothing places a trade |
| 2026-12-16 | A holding is judged by his own dollars against the same dollars in the S&P 500 fund; a forecast is shown as a forecast, not a recommendation |
| 2026-12-21 | The Desk opens on four pages (Today, Money, What if, Ideas); everything else sits behind Workshop and nothing is deleted (Joshua: unusable, simplify) |
| 2026-12-21 | What if runs on his own household numbers, kept on the box and never in the repo |
| 2026-12-21 | Gate 5 compares like with like: today's trailing P/E against its own 5-year average (the advisor's rule) |
| 2026-12-21 | On a busy day the lead calls merge slots, so the box can build between them |
| 2026-11-07 | Free services only beyond what is already paid for |
| 2026-11-07 | Design borrows Escape Vektor's look with a single investing focus |
| 2026-11-07 | Engine is Python; Preflight is engine code that agents call and Design renders |
| 2026-11-07 | The Claude CLI runs in the cron service (Hemline's pattern); desks get no file, shell or MCP tools |
| 2026-11-07 | Web app is Vite and React with Escape Vektor's tokens; charts are hand-rolled SVG, no chart library |
| 2026-11-07 | Joshua: implement everything; Lead validates and merges |
| 2026-11-07 | Four services: Tailscale sidecar, Caddy, api (serves the built UI), cron; phone alerts through self-hosted ntfy |

## Risks

| Risk | Mitigation |
|---|---|
| Agent runs eat the subscription limits shared with development (every desk runs on Opus) | Frequency is the lever: overnight schedules, `--max-turns` caps, a usage budget per desk in `docs/agents.md` |
| Subscription terms for scripted use change | All model calls go through one runner, so switching to the API or a local model is a one-file change |
| Agents sound confident and are wrong | Engine computes every number; proposals cite sources; the scorecard decides which desks stay on |
| Prompt injection from web pages during research | Tight tool allow-lists, no shell, proposals checked by a second run that sees only the numbers |
| Brokerage feed gives positions without tax lots | Lot export import in Track; tax desk refuses to pick lots without it |
| Scope: five areas plus agents is a lot | Tier 1 ships first and is useful alone; Tiers 2 and 3 follow |
| Tier 1 misses December 6 | Year-end tax moves do not wait on the desk; whatever has landed (lot import, wash-sale check) is used as a cross-check |

## Open questions

None open. New questions go to the owning workstream; Lead records the answer here.
