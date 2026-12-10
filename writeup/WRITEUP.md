# Fewer silent exits, more engineering structure: a thin extension of OpenCode for PLE

**Entry:** OpenCode 1.19.6 wrapped as a PLE harness, model `google-cloud/gemini-4-hydrogen`.
**Dev score (local):** 0.437 over 29 tasks at $2.13 and 22 min per task (list prices).

## 1. What we built, and what we compared it with

OpenCode is a general coding agent that works until it decides it is done. Our harness keeps it unchanged
and adds four thin layers around it (Figure 1):

1. **Prepared container.** Before the model starts, every PDF, DXF and spreadsheet in the task folder is
   extracted to text. The harness also creates a project folder (`/tmp/project`) and installs a small
   `deliver.py` helper plus pandas.
2. **Working rules in the preamble.** Each value once, with its source, in `params.py`; calculations in
   files; reuse results; deliverables early.
3. **Tool feedback.** Notes on tool results: command runtime (hint from 120 s), time used at 50 % and
   75 %, repeated output, and a one-time refusal to rewrite a file of 8 kB or more.
4. **Continue gate.** If OpenCode exits without a final answer, the harness resumes the same session
   ("You stopped without a final answer … Continue where you left off"), up to three times.

The cost and time limits ($3.50 soft / $4.00 hard, 50 / 60 min) are the same for both harnesses.

As reference we ran a **baseline wrapper**: the same kit wrapper of the OpenCode CLI (task tools, limits)
without the four layers, with the same model, judge and tasks.

## 2. Insight and failure analysis

### 2.1 Where the baseline wrapper fails, and the layer each failure led to

Reading the baseline wrapper's trajectories (single tasks first, then the 25 dev tasks where both
harnesses got model responses), we found four recurring failures. Each led to one layer:

| Failure in the baseline's trajectories | Baseline | Our harness | Layer |
|---|---|---|---|
| Ends without a final answer, mid-work | 4 of 25 runs | 0 of 27 | 4 Continue gate |
| Re-parses the original PDFs, sheets and drawings | 15.8 of 37 commands; 39 % of cost reading inputs | 5.3; 26 % | 1 Prepared container |
| Throwaway analysis: inline `python -c`, nothing kept | 26 inline runs, 0.1 files; first deliverable at 54 % of runtime | 14 runs, 17 files; 38 % | 2 Working rules |
| Blind long commands | 15 commands ≥ 120 s (95 min), several hitting the 600 s timeout | 6 (39 min) | 3 Tool feedback |

**Silent exits** cost the most score. OpenCode treats any reply without tool calls as "done", even an
empty one. On lv-cable-sizing the baseline stopped after 38 tool calls without a deliverable (score 0;
ours 0.89). Fisher's exact test gives p = 0.047 for 4/25 vs 0/27 (0.055 with six reruns of the baseline,
which stopped once more). The exits are not tied to a task: on rerun, lv-cable-sizing answered
(0.77), and so did data-hall-mep-routing-offset.

**Re-parsing** costs the most money: the baseline opens the same files with pymupdf, openpyxl or ezdxf
command after command. The prepared container extracts every document to text once.

**Throwaway analysis** leaves nothing to build on: 24 % of the baseline's final numbers never appear in
any tool output before the deliverable (ours 18 %).

**Blind long commands.** On heat-rejection-life-cycle-cost the baseline spent 42 minutes in six such
commands and hit the hard limit; the model never sees how long a command took. The repeated-output note
and rewrite guard came from single-task runs, where scripts recomputed on import and 115 kB were rewritten
instead of edited.

### 2.2 Ablations: how the layers were added

We added the layers one at a time on wind-diaphragm-shear, starting from the baseline wrapper:

| Build (wind-diaphragm-shear) | Score | Reading |
|---|---|---|
| Baseline wrapper, Gemini 3.8 Flash | 0.163 | Soft limit reached, 130 tool calls |
| + extracts, pandas, rewrite guard, notes (layers 1, 3) | 0 | Silent exit after 23 min: led to layer 4 |
| + continue gate (layer 4) | 0.137 | No exit |
| Same layers (guard simplified), three runs | 0.137 / 0.197 / 0.113 | **Single-task noise is as large as any effect** |
| Layers 1, 3, 4 on Gemini 4 Hydrogen, two runs | 0.260 / 0.213 | Second run: 8-min scripts, limits reached |
| + runtime feedback (3), reuse rules (2) | 0.211 | Scripts 0–27 s, no recomputation |
| + project folder, `deliver.py` (1), `params.py` rule (2): the entry's run | 0.278 | No limit reached |
| All four layers vs baseline wrapper, 27 dev tasks, Hydrogen | 0.335 → 0.406 | +0.071, paired sign-flip p = 0.23 |

Only the last row compares on more than one task. Split by subset:

| Subset | n | Our harness | Baseline | Difference | p |
|---|---|---|---|---|---|
| All tasks | 27 | 0.406 | 0.335 | +0.071 | 0.23 |
| Without the two runs with no model response (rate limit) | 25 | 0.410 | 0.361 | +0.049 | 0.43 |
| Both gave a final answer | 21 | 0.417 | 0.430 | −0.013 | 0.82 |

**When both harnesses answer, they score the same.** The measurable gain comes from the runs that the
baseline abandons. The added structure changes *how* the model works (§3), not measurably the grade.

### 2.3 Failed ideas and pitfalls

- **Skills.** Check skills (sign conventions, unit consistency, symbolic simplification) fit how an
  engineer works, but the model ignored them when they were optional. When enforced, they cost time and
  lowered the score. They are off in the entry.
- **One-task tuning.** Our early iterations used wind-diaphragm-shear, whose grader loads notch face E2
  with the outward normal opposite to the drawings, so a run that follows the drawings fails three hard
  checks. Repeated builds spread over 0.11–0.20. We stopped tuning on single tasks.
- **Failed calls that are not failures.** Our harness shows 11 failed file calls per task (baseline 0.2):
  OpenCode reads each file before creating it ("no such file"), and the rules create 17 files per task. A
  naive error rate would have flagged our harness as worse.
- **Infrastructure zeros.** Vertex AI rate limits produced two $0, 0-call runs graded 0. They stay in the
  entry, as the rules require; statistics are also reported without them.

## 3. Engineering reasoning: one trajectory against an engineer's workflow

**Task:** lv-cable-sizing. Size 32 low-voltage circuits for a facility (conductor, parallel sets,
equipment grounding conductor, raceway) to owner standard EDS-26, UFC criteria and the drawings. Then issue
a wire schedule, a calculation book, a design basis and a constraint register. **Our score: 0.891.** All 25
hard check families pass. Package cost is $150,568 against a reference of $150,679. The judge did not
accept one justification (the service-entrance conductors).

| Engineer's step | What the model did (101 steps, 27 min, $2.12) |
|---|---|
| Collect the design criteria | Read the extracted owner standard, UFC sections, general notes and power plans. Parsed run lengths from the DXF drawings and computed outdoor/roof/earth design temperatures from the NOAA 1991–2020 climate normals file |
| Write a design basis with sources | `params.py`: every input once, most with a source comment (e.g. "M-501-C: mechanical room 121 … 45 °C", "UFC 3-520-01 §3-6.3.2: 25 °C floor") |
| Set up the calculation method | `model.py`: ampacity with temperature and grouping corrections, voltage drop, conduit fill and jam. First checked the documents' ampacity formula against five table values |
| Size and optimise | `explore.py` → `optimize.py` → `solve_global.py`: per-circuit options, then a global choice under the limits on large sizes and lug sizes, revised twice |
| Issue the deliverables | One generator script per deliverable, all reading the same `params.py`/`model.py` |
| Independent check | `audit_submission.py` re-tests every row of the issued schedule: ampacity ≥ design current, lug and terminal limits, Al/Cu rules, conduit fill, 3 % / 5 % voltage-drop limits, row and column counts |

The trajectory has the order of a design office: criteria, basis, method, sizing, issue, check. Values
stay traceable because the basis is one file. The independent check tests the *issued* deliverable, not
the working variables. The baseline on the same task (first run) spent 59 % of its cost on inline
`python -c` analysis, wrote no files and exited after 17 minutes without an answer.

The same pattern holds across the dev set (§2.1).

**Where the model is not yet an engineer.** It checks what it thinks of checking. On data-hall-mep-routing
both harnesses score 0. Our routes connect every row, but they have 20 hard clashes, mostly clear-height
violations (16). Clash and clearance checking is the step a coordinating engineer would never skip, and
the model did not do it. Self-checks test consistency with the model's own reading of the criteria. They
do not test the reading itself, or the rules the model did not think to check.

## 4. Cross-model generalizability

*[To be completed with the gpt-oss-120b runs of both harnesses, which are under way.]*

- **Gemini 3.8 Flash vs Gemini 4 Hydrogen, same layers, one task:** 0.11–0.20 vs 0.21–0.28 on
  wind-diaphragm-shear. The layers run unchanged on both, and the model matters more than the layers.
- **Reproducibility:** our baseline wrapper (0.335) does **not** reproduce the 0.501 published for the
  same pair (judge, run count and budget differ). All our claims therefore rest on our own paired run.
- The layers are model-agnostic by construction: they act on files, tool results and the session, never
  on the model's API. The silent exit the gate addresses appeared with both Gemini models.

## 5. Efficiency and scaling

| | Score | $ / task | min / task | Score per $ |
|---|---|---|---|---|
| Published OpenCode harness (3 runs, Opus judge) | 0.501 | 3.64 | 32 | 0.138 |
| Baseline wrapper | 0.335 | 1.84 | 20.3 | 0.182 |
| **Our harness** | **0.406** | **2.20** | **22.4** | **0.185** |

Our two runs are compared on the 27 tasks both scored (the entry over all 29: 0.437 at $2.13).

**Score per dollar (Figure 3).** The best published pair scoring at least 0.3 reaches 0.138 score per dollar
(published OpenCode harness, Hydrogen). Both our runs exceed it. The reason is the setup
the two runs share, not our layers: the $3.50/$4.00 and 50/60 min limits, plus a different judge and
run count. On the same tasks under the same conditions, the two harnesses are level:

| Paired tasks | Ours | Baseline | Difference, 95 % bootstrap CI |
|---|---|---|---|
| All (27) | 0.185 | 0.182 | +0.003 [−0.050, +0.057] |
| Both answered (21) | 0.190 | 0.207 | −0.017 [−0.067, +0.023] |

The layers buy score at the harness's average rate: +0.05 score for +$0.25 per task (+12 %, mostly
extra file writes and read-backs). The difference is in *where* the money goes. The baseline
spent $5.99 (12 %) on four runs that ended without an answer and scored 0. Our harness spent
nothing that way. Spend becomes predictable: every dollar ends in a graded deliverable.

**Plateau.** Within our limits, more compute does not buy score. Across tasks, score and cost are
negatively rank-correlated (Spearman −0.35; vs runtime −0.40), because hard tasks run long and still
score low. Only 3 of 29 runs reached the soft limit. The published configuration spends 70 % more
($3.64) for +0.064, about 0.04 score per extra dollar, a sign of diminishing returns. The binding
constraint is the model's judgement, not the budget.

**Where the cost goes (Figure 2).** Half the cost of the first 5 minutes is reading inputs; deliverables
take 10 % of the total.

**Headroom.** Per-task differences between the harnesses have a standard deviation of 0.30, so showing
+0.05 at 80 % power needs about 280 paired task runs (≈ $1,200). The cheaper gains are the failure modes
above: abandoned runs (fixed), unchecked clearance and sign bases, and judge-facing justifications.

## 6. Limitations

- One run per task; local judge Gemini 4 Carbon (leaderboard: Claude Opus 5.5).
- Two Nextcloud tasks did not build for the baseline.
- The stop-rate reruns of the baseline are not used for any score.
- Per-layer ablations ran on single tasks (noisy).

**Figures**
1. Architecture: baseline wrapper vs our four layers (`runs/charts/architecture.png`)
2. Cost over runtime by activity, 29 tasks (`runs/charts/cost_over_runtime.png`)
3. Score per dollar: leaderboard landscape, paired comparison, money on runs without an answer (`runs/charts/score_per_dollar.png`)
