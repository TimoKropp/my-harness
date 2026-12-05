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

## autoresearch-wind-2 (2026-12-05, trial with condenser + stuck detection)

Commit 2a69a82, `--no-export`, run dir /srv/ple-runs/autoresearch-wind-2.
Trial limits AR_MAX_SEC=3000, AR_MAX_COST=2.5 (within the 60 min / $3 cap).

| | Baseline minimal | autoresearch-wind-2 |
|---|---|---|
| Score | **0.179** | **0.000** (status ok, graded) |
| Tokens in / cached / out | 20,019,290 / 19,200,043 / 261,780 | 3,370,103 / 2,544,470 / 70,545 |
| Cost (list, computed) | $3.04 | $1.07 |
| Time | 47 min | 45 min (harness stopped itself: no room for iteration 4) |
| CONDENSED lines | (feature absent) | 0 |
| STUCK lines | (feature absent) | 0 |

Iterations: rubric 13 items (4.5 min); it1 10 min val_score 0 (kept: no best
yet), it2 10 min 0 (discarded), it3 8.4 min 0 (discarded). Output folder
empty at the end: the researcher wrote a project map and generator scripts
but never produced a deliverable. The inspection cap fired at 25 %/50 % in
every iteration without changing behaviour (inspect steps per iteration:
37, 23, ~20; edits 1, 1, ~1).

Why condenser/stuck never fired: each research conversation lasts at most
10 min, so prompts stay far below 120k tokens (whole run: 3.4M input over
143 calls, ~24k per call); the researcher read many different files rather
than repeating calls.

Findings:
- Short, fresh sessions are the main loss against minimal: one long
  conversation eventually writes files; 10-min sessions on a five-deliverable
  task restart reading each time.
- A warning is not enough for Gemini Flash. Next: the controller writes
  skeleton deliverables itself in setup (so the score cannot be 0 for
  "missing"), and from 50 % without a change the inspection tools are
  withdrawn instead of only warned about.
