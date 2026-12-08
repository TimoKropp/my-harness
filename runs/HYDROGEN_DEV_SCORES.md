# Gemini 4 Hydrogen + opencode harness: dev-set scores (local)

Harness commit 9d0759a, one run per task, list-price cost from the harness ledger. Judge for `rubric` and
`checks + judge` tasks: Gemini 3.8 Flash at run time, regraded 2026-12-08 with **Gemini 4 Carbon** (`eval/run.py --regrade`
on copies of the run folders, deliverables unchanged, no reruns). The official leaderboard judge, Claude Opus 5.5, was
not reachable (Vertex quota 429 for `anthropic-claude-opus`). Not run: `pre-application-capacity-response` (its image did
not build within 3600 s). Pure `checks` tasks call no judge, so both columns are equal there.

| Task | Domain | Grading | Score (Flash judge) | **Score (Carbon judge)** | Cost | Min | Score per $ |
|---|---|---|---|---|---|---|---|
| lv-cable-sizing | Electrical | checks + judge | 0.891 | **0.891** | $2.12 | 27 | 0.420 |
| engineers-estimate-check | Civil | rubric | 1.000 | **1.000** | $2.65 | 23 | 0.377 |
| fire-solve-convergence | Mechanical | rubric | 0.426 | **0.419** | $1.31 | 12 | 0.320 |
| wind-diaphragm-shear | Structural | checks | 0.278 | **0.278** | $1.93 | 28 | 0.144 |
| heat-rejection-life-cycle-cost | Mechanical | checks | 0.386 | **0.386** | $3.00 | 29 | 0.129 |
| eor-review-corrections | Structural | checks + judge | 0.335 | **0.335** | $2.81 | 18 | 0.119 |
| foundation-strategy | Civil | checks + judge | 0.341 | **0.341** | $2.94 | 33 | 0.116 |
| mv-conveyance-study | Electrical | checks | 0.343 | **0.343** | $3.30 | 24 | 0.104 |
| seismic-diaphragm-shear | Structural | checks | 0.306 | **0.306** | $3.28 | 24 | 0.093 |
| data-hall-mep-routing | Mechanical | checks | 0.000 | **0.000** | $1.84 | 29 | 0.000 |
| **10 tasks** | | | 0.431 | **0.430** | $2.52 | | **0.171** |

| Domain | Tasks | Ø score (Carbon) | Ø $/task | Score per $ |
|---|---|---|---|---|
| Civil | 2 | 0.670 | $2.79 | 0.240 |
| Electrical | 2 | 0.617 | $2.71 | 0.228 |
| Mechanical | 3 | 0.268 | $2.05 | 0.131 |
| Structural | 3 | 0.306 | $2.67 | 0.115 |

| Grading | Tasks | Ø score (Carbon) | Ø $/task | Score per $ |
|---|---|---|---|---|
| rubric | 2 | 0.710 | $1.98 | 0.358 |
| checks + judge | 3 | 0.522 | $2.62 | 0.199 |
| checks | 5 | 0.263 | $2.67 | 0.098 |

Official dev leaderboard for comparison (ple-bench.com/leaderboard?set=dev, 29 tasks, 3 runs, judge Claude Opus 5.5):
Gemini 4 Hydrogen + opencode 0.501 at $3.64/task = 0.138 per $ (best score per $ of all pairs scoring >= 0.3).
