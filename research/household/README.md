# Household simulator

Simulates one household month by month: pay by paycheck, taxes, raises, job loss, spending drawn from real weeks, the card, the emergency fund, the transfer rule and a mix of holdings. It answers "when do I reach the goal, and what moves that date".

Runs on a desktop, not in the Desk's image. Needs Python 3.12+, numpy and numba (scipy for the sweep).

| File | What it does |
|---|---|
| `household.py` | The model. One path is one plain loop, so it can be ported line for line to the browser. Random draws are a hash of (seed, path, month, stream), so two scenarios share the same luck |
| `study.py` | Named studies: `grid`, `held` (the big single stock kept or sold), `mixes`, `deferral`, `income_check`, `largest_transfer`, `job_loss`, `levers`, `attribution` |
| `sweep.py` | A wide sweep over 17 inputs at once; saves every 1,000 and resumes |

| Step | Command |
|---|---|
| Studies | `python study.py DATA OUT [names]` |
| Sweep | `python sweep.py DATA OUT 65536 20000` |

`DATA` holds two files that never go in this repo:

| File | Content |
|---|---|
| `us_market_monthly.csv` | `month,total`: the US market's total return each month, from 1950 or earlier |
| `inputs.json` | `values` (any key of `household.DEFAULTS`), `opening`, `split`, `first_rent`, `first_util`, `weekly_now`, `weekly_before`, `cases` |

The defaults in the code are invented. Every holding earns the market's average return unless told otherwise, so no pick is assumed to win.
