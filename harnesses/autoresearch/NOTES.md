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

## autoresearch-wind-3 (2026-12-05, stopped after 14 min, not graded)

Commit fb8c8a2 (survey, finalize, 15 min iterations). Survey: 36/36 files in
1.4 min, ~$0.37. Rubric still read files itself (4.5 min). Stopped to enforce
the order read_summaries -> write_decisions -> files (6364a8d).

## autoresearch-wind-4 (2026-12-05, survey + enforced order + finalize)

Commit 6364a8d, `--no-export`, run dir /srv/ple-runs/autoresearch-wind-4.
Limits AR_MAX_SEC=3000, AR_MAX_COST=2.5, AR_START_SEC=900.

| | Baseline minimal | wind-2 (cap/map) | **wind-4** |
|---|---|---|---|
| Score (grader) | **0.179** | 0.000 | **0.143** |
| Tokens in / cached / out | 20.0M / 19.2M / 262k | 3.37M / 2.54M / 71k | 11.5M / 10.1M / 219k |
| Cost (list, computed) | $3.04 | $1.07 | $2.66 |
| Time | 47 min | 45 min | 43 min |
| CONDENSED / STUCK lines | - | 0 / 0 | 1 / 0 |

Grader detail: reward 0.143 = 0.4 p + 0.6 [h=1] O'; the feasibility gate
failed (feasible_all=False, min_h 0.27), so only the 0.4 p part paid
(O_raw 0.67 unpaid). grader_reward 0.051.

Timeline: survey 36/36 in 1.3 min; rubric from summaries only 0.6 min
(15 items, 1 deliverable: output/submission.zip); it1 (15 min): read_summaries
2.0, write_decisions 2.2 (D1: rubric items -> 5 zip members, 7 files to open,
plan), 42 inspect calls, finalize at 12.2 min with the zip missing -> the
generator script produced submission.zip with all 5 files at 16 min (no
placeholder needed); val_score 0.968, kept. it2: val_score 1.000, kept.
it3 started at the cost limit and ended after finalize. CONDENSED once
(120091->113920, step 1 only).

Findings:
- The enforced order and the finalize step turned 0.000 into a graded,
  complete package: the first real deliverable came out of the finalize step.
- val_score is far too lenient (1.000 internally vs 0.143 graded): the rubric
  misses the grader's feasibility gate (every design check must hold), so the
  ratchet cannot see the part of the score that matters most. Next: rubric
  items for each feasibility check, scored by recomputation, not by reading.
- Below the minimal baseline (0.179) at slightly lower cost.

## Why run 2 scored 0 (analysis 2026-12-05)

Grader: `nothing gradable (exec_status=ERR_NO_SUBMISSION)`: output/submission.zip
did not exist when the run ended, and the task states that a run with no file
scores 0. The chain:
1. Each iteration was a fresh 10-min session without summaries, so each one
   started by reading the folder again: 35, 23, 24 bash calls per iteration.
2. The researcher wrote generator scripts (generate_submission.py,
   build_full_package.py) in iterations 1-2 but never ran them to the end;
   nothing forced a result (the inspection cap only warned).
3. Every evaluation scored 0 (nothing to score), so nothing improved.
4. Iteration 3 finally ran solve_full_package.py and a zip step (t=41 min). It
   also scored 0, tied with the empty best state, and was discarded; the
   restore removed the 2 files it had created. The best state stayed empty and
   publish restored it.
Fixed since: survey + read_summaries/write_decisions order (no re-reading),
finalize step with placeholders (run 4 produced the full zip there), and the
tie-break below.

## Fixes after run 4

- Hard limits gate val_score. The rubric now has items of kind "check": one
  per acceptance criterion or design limit (drift, cost ceiling, capacity,
  counts, spacing), each naming how to recompute it. The evaluator must
  recompute every check from the deliverables with code and report
  value/limit/pass; a check it cannot recompute fails.
  val = 0.4 S + 0.6 S [all checks pass] (AR_GATE_WEIGHT=0.6), S = weighted
  mean. Why: run 4 scored 1.000 internally but 0.143 graded, because the
  grader pays its larger share only when every design check holds and our
  rubric did not check them, so the ratchet could not see what mattered.
  The E<k> block lists failed checks with value and limit for the next
  iteration. Evaluation time 300 -> 420 s (AR_EVAL_SEC) for the recomputation.
- Tie-break: on an equal val_score the state with more required deliverables
  present is kept (run 2, step 4).

## No re-reading, modular calculations (after run 4)

Why: in runs 2 and 4 each iteration started by listing and reading the
project folder again (run 4: 42 inspect calls in iteration 1), and the work
lived in big generator scripts that either ran completely or not at all, so
an iteration that ran out of time left nothing reusable.
- Every iteration starts from summaries.md (read_summaries, write_decisions).
  Folder listings of the project are refused; a project file opens only after
  this iteration's decisions name it (access.py). Listing output/ and the
  research folder is allowed.
- calc_runner: one process per block with its own timeout, results saved in
  intermediate/C<n>.json and reused while code, inputs and lib/ are
  unchanged; run_calculations(refs) reruns selected blocks and dependents;
  120-line limit per block; lib/*.py helpers (versioned, reset on discard);
  standalone .py scripts outside lib/ refused. A deliverable is built by its
  own block, so later iterations rebuild only what changed.
- Tests: tests/test_modular.py (cache, refs, timeout, crash, line limit, lib,
  missing deliverable rerun, CLI, listing/file/script refusals).

## autoresearch-wind-5 (2026-12-05, no re-reading + modular calculations)

Commit d7b6929, `--no-export`, run dir /srv/ple-runs/autoresearch-wind-5.
Limits AR_MAX_SEC=3000, AR_MAX_COST=2.5, AR_START_SEC=900.

| | Baseline minimal | wind-4 | **wind-5** |
|---|---|---|---|
| Score (grader) | **0.179** | 0.143 | **0.103** |
| Tokens in / cached / out | 20.0M / 19.2M / 262k | 11.5M / 10.1M / 219k | 10.5M / 9.2M / 227k |
| Cost (list, computed) | $3.04 | $2.66 | $2.53 |
| Time | 47 min | 43 min | 37 min |

Grader: 0.4 p + 0.6 [h=1] O'; p 0.26, feasibility gate failed (min_h 0.18;
W02 fails G11 embed spacing, G12 DXF, G13 PDF, F4 pier base, F6 overturning,
F7 diaphragm drift, F9/F10/F12 agreement), O_raw 0.73 unpaid. Register
precision 0.88, recall 0.42.

Timeline: survey 2.1 min, rubric 1.5 min. it1 (15 min): access rules fired 4x
(2 folder listings, 2 files before decisions), 3 write_decisions; but the
researcher wrote 18 scripts into lib/ and ran them with bash, never
run_calculations; the zip came from generate_submission.py in finalize.
val_score 1.000, kept. it2: used the modular path as intended: 14
calculations, reruns mostly cached (12/12, 12/13, 13/14 cached, refs C13,
C14); val_score 1.000, tie, discarded, so it1's script-built package was
published. Stopped at $2.53 (no room for it3: 220 s < 386 s needed).

Findings:
- lib/ is a loophole: scripts are allowed there and run directly with bash.
  Next: refuse executing lib/*.py from bash (helpers are only imported by
  blocks).
- The internal evaluator still saturates at 1.000 with every check "passing"
  while the grader's gate fails on 9 checks: the evaluator does not really
  recompute (or the rubric's checks miss the grader's). With val at 1.0 the
  ratchet cannot see any improvement; it2's tie went to the older state.

## Continuous val_score (after run 5)

Why: in runs 4 and 5 val_score sat at 1.000 while the grader's feasibility gate failed
(run 5: 9 failed checks, 0.103), so the ratchet could not tell attempts apart. Since then:
checks run as code (write_check -> checks/<id>.py, reused across iterations), and
val = 0.4 S + 0.6 S G O with G = geometric mean of exp(margin / 0.1) over the checks and
O = target / value of an optional objective item (cost). Run 5's state would have scored
S ~ G ~ low instead of 1.000: its grader O_raw 0.73 is exactly what O measures.

## autoresearch-wind-6 (2026-12-05, continuous score, code checks, 300-line blocks)

Commit 23db783, `--no-export`, run dir /srv/ple-runs/autoresearch-wind-6.

| | Minimal | wind-4 | wind-5 | **wind-6** |
|---|---|---|---|---|
| Score (grader) | **0.179** | 0.143 | 0.103 | **0.059** |
| Cost (list) | $3.04 | $2.66 | $2.53 | $2.61 |
| Time | 47 min | 43 min | 37 min | 42 min |
| Internal val (best) | - | 1.000 | 1.000 | **0.335** |

Grader: p 0.15 (wind-5: 0.26), feasibility gate failed in all 7 scenarios, O_raw 0.67
unpaid (installed $257k vs bound $171k). Failed in every scenario: G1 footprint, G2 parapet
height, G3 piers, G11 embed spacing, G13 PDF, G15 GCi, F5/F6, F9-F13 agreement, D1
governing. Register precision 0.89, recall 0.46.

Loop: it1 5 blocks C1-C5 through run_calculations (no direct scripts; but a 32 KB
lib/generate_deliverables.py holds the deliverable logic), zip built by C5 in finalize;
evaluator saved NO check code (inspected with bash for 7 min) -> G 0.007, val 0.162.
it2: added C6; first cache reuse on wind (5/6 cached); evaluator wrote checks this time:
G 0.37 (2 of 11 failed), S 0.84, val 0.335, kept. Stopped at $2.61.

Findings:
- The internal score now moves and is no longer pinned at 1.000, but S 0.84 vs grader p
  0.15: the text/value items are still judged far too leniently -> evidence quotes and
  fixed levels (b9cba70). Our 11 checks pass where the grader's fail: the rubric's checks
  do not cover the grader's geometry checks (footprint, parapet, piers).
- Evaluator skipped write_check in it1 -> checks-first nudges (19850da).
- lib/ monoliths: a size cap for lib modules and per-module cache invalidation are open.

## autoresearch-wind-7 (2026-12-05, evidence quotes, fixed levels, checks first, survey high)

Commit f5cac9d, `--no-export`, run dir /srv/ple-runs/autoresearch-wind-7.

| | Minimal | wind-5 | wind-6 | **wind-7** |
|---|---|---|---|---|
| Score (grader) | **0.179** | 0.103 | 0.059 | **0.000** |
| Cost (list) | $3.04 | $2.53 | $2.61 | $2.33 |
| Time | 47 min | 37 min | 42 min | 36 min |
| Internal val (best) | - | 1.000 | 0.335 | 0.255 |

Grader: "register voided (precision<0.6)": constraint_register.xlsx had 36 rows, 32 wrong
(precision 0.11). The task states it: precision = 1 - wrong/claimed, below 0.60 the whole
register is voided and every family counts as unregistered -> p 0 in every scenario. Installed
cost $352k vs bound $171k (O_raw 0.49).

Loop: survey with high reasoning 11.7 min, $1.31 (run 6, low: 1.8 min, ~$0.35); rubric 21
items with levels, 2.5 min; it1 15 min: zip only in finalize (C4); evaluator saved check code
for every check (R01 cost 360871 vs 310000, margin -0.16; R02 drift 0.43 vs 0.55 pass; 5
failed) -> G 0.09; evidence 10 of 11 judged items verified, R11 cut to 0; S 0.64, val 0.255.
No room for it2 (cost limit after the survey).

Findings:
- The new evaluation works: checks from code with real margins, evidence found/cut. But the
  internal score could not see the register rule that zeroed the grade: no rubric item checks
  that each register row's document and clause exist in the corpus.
- High reasoning for the survey cost a full iteration ($1.31, 12 min) for no visible gain.
