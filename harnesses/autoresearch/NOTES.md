# autoresearch notes

## Baseline (wind-diaphragm-shear, from ~/ple/runs, not re-run)

Model google-cloud/gemini-3.8-flash. Tokens are the eval's counts. Cost is
**not recorded** in results.json, so it is the list price computed from the
tokens (prices.json: $0.75 / $0.075 cached / $3.75 per M in / cache / out).

| Run (~/ple/runs) | Date | Score | Tokens in / cached / out | Cost (list, computed) | Time |
|---|---|---|---|---|---|
| **minimal-20261204-094531** (best so far; autoresearch is built on it) | 2026-12-04 10:33 | **0.179** | 20,019,290 / 19,200,043 / 261,780 | $3.04 | 47 min |
| plan-verify-wind-1 (last measured run) | 2026-12-04 13:25 | 0.137 | 35,426,921 / 33,522,082 / 417,122 | $5.51 | 90 min |
| lab-v1-wind-1 (last run, unmeasured: evaluator CancelledError) | 2026-12-04 15:38 | n/a | 14,941,440 / 11,546,900 / 392,064 | $4.88 | 87 min |

The last run in ~/ple/runs (lab-v1) has no score, so the baseline is
minimal (the best, and autoresearch's parent), with plan-verify as the last
measured run.

## autoresearch-wind-1 (2026-12-05, stopped after 17 min, not graded)

Commit 5366930. Rubric 17 items in 3.7 min; iteration 1: 60 inspect calls
(58 bash, 2 read_file), 0 edits, 0 insights, val_score 0.000; iteration 2
again inspect only (34 bash). $1.08 list price at 17 min. Fixed in 00ecc99
(inspection cap, project map, deliverables first).
