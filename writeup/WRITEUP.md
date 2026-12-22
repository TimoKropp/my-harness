# Lean by engineering workflow: an OpenCode harness that finishes what it starts

- Repo: https://github.com/TimoKropp/my-harness (harness: `harnesses/opencode`)
- Commit SHA: 12c313a72ebef482903e1f17f741bf66b85cfd3c (tag `submission-v1`; same harness tree as entry commit 0bbbdf5)
- Primary model_api: google-cloud/gemini-4-hydrogen
- Other models tested: google-cloud/gemma-4-26b, google-cloud/gpt-oss-120b
- Dev score (29 tasks): 0.437 | $2.13/task | 22 min/task

**Highlights.** Our engineering wrapper adds four thin layers around an unchanged OpenCode 1.19.6 (no
task-specific logic):
- **Continue gate: no abandoned runs.** 0 of 27 runs end without an answer, vs 4 of 25 for the baseline
  wrapper (p = 0.047).
- **Prepared container: less re-parsing.** Parsing commands drop from 17.4 to 4.1 per task, reading cost
  from 39 % to 26 %; this carries over to Gemma 4 26B (30.2 to 4.6).
- **Working rules: reusable analysis.** 18 saved scripts per task instead of 0.1; inline `python -c` halved.
- **Tool feedback: fewer blind long commands.** 6 instead of 15 (39 vs 95 min).
- **Result:** the baseline ran 27 of the 29 tasks; on those, 0.406 vs 0.335 at the same score per dollar.
  Single runs vary as much as the gain (p = 0.23).

## 1. Insights & Failures

The **baseline wrapper** is the kit's OpenCode wrapper (task tools, limits) without our layers; same model,
judge, tasks and limits ($3.50 soft / $4.00 hard, 50 / 60 min). Its trajectories (25 dev tasks with model
responses) show four recurring failures; each led to one layer:

- **Silent exits (layer 4, continue gate).** OpenCode treats any reply without tool calls as "done", even
  an empty one. On lv-cable-sizing the baseline stopped after 38 tool calls without a deliverable (score 0;
  ours 0.89). The gate resumes the same session, up to three times.
- **Re-parsing (layer 1, prepared container).** The baseline opens the same PDFs, sheets and drawings with
  pymupdf, openpyxl or ezdxf command after command. We extract every document to text before the model
  starts, and set up `/tmp/project` with a `deliver.py` helper.
- **Throwaway analysis (layer 2, working rules).** Inline `python -c`, nothing kept: 24 % of the baseline's
  final numbers never appear in any tool output (ours 20 %). The preamble asks for each value once, with
  its source, in `params.py`; calculations in files; batch reads; edit, not rewrite; deliverables early.
- **Blind long commands (layer 3, tool feedback).** On heat-rejection-life-cycle-cost the baseline spent 42
  minutes in six commands and hit the hard limit; the model never sees how long a command took. Tool results
  now carry the runtime, time used at 50 % and 75 %, a repeated-output note and a one-time refusal to
  rewrite a file of 8 kB or more.

### 1.1 Failure Breakdown

| Failure in the trajectories | Baseline | Our harness |
|---|---|---|
| Ends without a final answer, mid-work | 4 of 25 runs | 0 of 27 |
| Re-parses the originals | 17.4 commands per task; 39 % of cost reading | 4.1; 26 % |
| Throwaway analysis | 26 inline runs, 0.1 files | 13 runs, 18 files |
| Long commands ≥ 120 s | 15 (95 min) | 6 (39 min) |

Figure 1 splits the outcomes. Ours has no unanswered or rate-limited run; partial scores dominate both.
The graders are task-specific, so failures cannot be typed uniformly (drawing misread, clause error);
we classify outcomes instead.

![Figure 1](https://raw.githubusercontent.com/TimoKropp/my-harness/master/writeup/figures/fig1_failure_breakdown.png)
*Figure 1. Run outcomes and lost score per harness; Gemma run endings.*

### 1.2 Ablations

| Config | Dev (29) | Str (4) | Civ (9) | Elec (9) | Mech (7) | $/task |
|---|---|---|---|---|---|---|
| Baseline wrapper (27 tasks; Elec 7) | 0.335 | 0.217 | 0.574 | 0.321 | 0.108 | 1.84 |
| + all four layers, same 27 tasks | 0.406 | 0.297 | 0.540 | 0.420 | 0.280 | 2.20 |
| **Submitted** (all 29) | **0.437** | 0.297 | 0.540 | 0.517 | 0.280 | 2.13 |

The baseline missed the two solar (electrical) tasks; ours scored 0.81 and 0.91.
Gains sit in structural, electrical and mechanical; civil is slightly lower. The layers were added one by one on
wind-diaphragm-shear, but the same build scored 0.260 and 0.213 there: **single-task noise is as large as
any layer's effect**, so per-layer score rows would mislead. Paired subsets:

| Subset | n | Ours | Baseline | Difference | p |
|---|---|---|---|---|---|
| All tasks | 27 | 0.406 | 0.335 | +0.071 | 0.23 |
| Without the two rate-limited runs | 25 | 0.410 | 0.361 | +0.049 | 0.43 |
| Both gave a final answer | 21 | 0.417 | 0.430 | −0.013 | 0.82 |
| Harness setup worked | 16 | 0.384 | 0.316 | +0.068 | 0.41 |
| Task image blocked the setup | 9 | 0.457 | 0.443 | +0.014 | 0.92 |

**What surprised us.** When both harnesses answer, they score the same: the gain comes from runs the
baseline abandons and from tasks where the setup ran. The structure changes *how* the model works (§2),
not measurably the grade. And "deliverables early" failed: ours writes its first deliverable later (65 %
vs 54 % of runtime). One-task tuning also misled us: wind-diaphragm-shear's grader loads notch face E2
opposite to the drawings, so following the drawings fails three hard checks.

## 2. Architecture & Reasoning

Figure 2 shows the harness. `serve.py` speaks the PLE WebSocket protocol and runs `opencode run` against a
local MCP server (`task_mcp.py`) whose tools relay exec, read and write into the task container.

![Figure 2](https://raw.githubusercontent.com/TimoKropp/my-harness/master/writeup/figures/fig2_architecture.png)
*Figure 2. Baseline wrapper vs our four layers.*

- **Control loop.** OpenCode's own agent loop; when it exits without a final answer, the continue gate
  resumes the same session (at most three rounds, only below the soft limits).
- **Context compaction.** OpenCode's automatic compaction, with the model's context window set explicitly.
- **Timeout and cancel recovery.** A budget ledger prices every model step. At the soft limit tools add a
  note to finish; at the hard limit they refuse; 300 s later a watchdog stops OpenCode and the harness
  still answers. MCP calls get a 15-minute timeout (OpenCode's default is 5 s). A
  `cancel` frame or closed socket stops all pending requests.
- **Tools.** Text extracts of PDF, DXF and spreadsheet inputs (pymupdf, ezdxf, openpyxl), pandas, the
  `deliver.py` helper and the task's own tools over MCP.

**Walkthrough: lv-cable-sizing.** Size 32 low-voltage circuits (conductor, parallel sets, grounding
conductor, raceway) to owner standard EDS-26, UFC criteria and the drawings, then issue a wire schedule,
calculation book, design basis and constraint register. **Score 0.891:** all 25 hard check families pass;
package cost $150,568 against a reference of $150,679; the judge rejected one justification.

| Engineer's step | What the model did (101 steps, 27 min, $2.12) |
|---|---|
| Collect the design criteria | Read the extracted owner standard, UFC sections, notes and power plans; run lengths from the DXF drawings; design temperatures from NOAA normals |
| Write a design basis with sources | `params.py`: every input once, most with a source ("M-501-C: mechanical room 121 … 45 °C", "UFC 3-520-01 §3-6.3.2: 25 °C floor") |
| Set up the method | `model.py`: ampacity with temperature and grouping corrections, voltage drop, conduit fill and jam; first checked the documents' ampacity formula against five table values |
| Size and optimise | `explore.py` → `optimize.py` → `solve_global.py`: per-circuit options, then a global choice under size and lug limits, revised twice |
| Issue the deliverables | One generator script per deliverable, all reading `params.py`/`model.py` |
| Independent check | `audit_submission.py` re-tests every issued row: ampacity, lugs, Al/Cu rules, fill, voltage drop |

The order is a design office's: criteria, basis, method, sizing, issue, check. Values stay traceable
because the basis is one file, and the check tests the *issued* deliverable. The baseline's first run on
this task spent 59 % of its cost on inline `python -c`, wrote no files and exited without an answer.

**Where the model is not yet an engineer.** It checks what it thinks of checking. On data-hall-mep-routing
both harnesses score 0: our routes connect every row but have 20 hard clashes, 16 of them clear-height
violations. A coordinating engineer would never skip that check.

## 3. Cross-Model Generalizability

Both harnesses ran unchanged on two more model families; only `model_api`, prices and a 131k context
changed. Gemma and gpt-oss ran the 24 paired tasks that still build.

| model_api | Baseline | Ours | Delta | Tokens in/out/cached (ours, per task) | $/task (ours) |
|---|---|---|---|---|---|
| google-cloud/gemini-4-hydrogen | 0.335 | 0.406 | +0.071 | 8.25 M / 110 k / 7.72 M | 2.20 |
| google-cloud/gemma-4-26b | 0.015 | 0.019 | +0.004 | 2.89 M / 16 k / 0.22 M | 0.41 |
| google-cloud/gpt-oss-120b | 0.001 | 0.001 | 0.000 | 0.04 M / 2 k / 0 | < 0.01 |

Gemma's scores stay at the floor (p = 0.69; published OpenCode: 0.040), so we compare what each layer
does where the setup worked:

| Layer, measure (per task) | Hydrogen: baseline → ours | Gemma: baseline → ours |
|---|---|---|
| 1: commands parsing the originals | 15.8 → 2.9 | 30.2 → 4.6 |
| 1: cost share reading inputs | 34 % → 20 % | 59 % → 43 % |
| 2: analysis scripts kept as files | 0.1 → 21 | 0.1 → 4 |
| 2: runs writing `params.py` | 0 → 100 % | 0 → 12 % |
| 3: outputs triggering the `<repeat>` note | 2.1 → 0.7 | 2.4 → 2.2 |
| 4: runs ending with an answer | 75 % → 100 % | 88 % → 94 % |

- **Layer 1 helps all models;** Gemma reads the extracted text twice as often as Hydrogen.
- **Layers 2 and 3 need a model that follows instructions;** Gemma ignores rules and notes.
- **Layer 4 is Hydrogen-specific.** It fires on empty replies; Gemma stops on text that passes as an
  answer (plans, or OpenCode's context summary in 7 runs).
- **gpt-oss-120b** stops after about 3 tool calls in both harnesses (tool calls written as text, then HTTP
  400 on resume) and tests no layer.

## 4. Efficiency & Scaling

| | Score | $ / task | min / task | Score per $ |
|---|---|---|---|---|
| Published OpenCode harness (3 runs, Opus judge) | 0.501 | 3.64 | 32 | 0.138 |
| Baseline wrapper (27 tasks) | 0.335 | 1.84 | 20.3 | 0.182 |
| **Our harness** (same 27 tasks) | **0.406** | **2.20** | **22.4** | **0.185** |

**Score vs cost (Figure 3).** Both our runs exceed the best published pair through shared setup (limits,
judge, run count), not our layers. Under the same conditions the harnesses are level: score per dollar
+0.003 [−0.050, +0.057] on all 27 tasks, −0.017 [−0.067, +0.023] when both answered (95 % bootstrap
CIs). The layers add 0.071 score for $0.36 more per task (+20 %). The baseline spent $5.99, 12 % of its
total, on four runs that ended without an answer; ours nothing.

![Figure 3](https://raw.githubusercontent.com/TimoKropp/my-harness/master/writeup/figures/fig3_score_vs_cost.png)
*Figure 3. Score vs cost: landscape, paired comparison, wasted spend.*

**Plateau.** More compute does not buy score: score and cost are negatively rank-correlated across tasks
(Spearman −0.35), because hard tasks run long and still score low. Only 3 of 29 runs reached the soft
limit. A 5× cheaper model does not trade off either: Gemma costs $0.41 per task and scores 0.019.

**The 6 h limit.** We use about a sixth of it on purpose: 50 / 60 min and $3.50 / $4.00 soft and hard,
because the plateau shows no return on longer runs. Figure 4 shows where the money goes: reading inputs
25 % (46 % in the first 5 minutes), writing and running analysis code 63 %, deliverables 9 %.

![Figure 4](https://raw.githubusercontent.com/TimoKropp/my-harness/master/writeup/figures/fig4_cost_over_runtime.png)
*Figure 4. Cost over runtime by activity, 29 tasks; the last step can pass the $4 limit.*

## 5. Reproducibility

- On the entry commit, `uv run python -m kit check` passes ("ready to submit") and `uv run python -m kit artifacts` reports 28 of 29 tasks usable. division-26-specifications is empty: no file the grader reads (score 0).
- `artifacts/manifest.json` records no commit (the kit warns): the 29 tasks were merged from seven runs
  of the entry harness. Each task's trajectory is in `harnesses/opencode/artifacts/`.
- Our own evaluation, one run per task, judge Gemini 4 Carbon (published scores use Claude Opus 5.5). Our
  0.406 comes near the 0.501 published for OpenCode on Hydrogen: plausible, not statistically verified.
- On 12 of 29 tasks the task image blocked the harness setup (no extraction, no project folder). Two
  Nextcloud tasks did not build for the baseline. Two baseline runs were rate-limited ($0, 0 calls) and stay
  in as 0.
- Scripts: `scripts/compare_plain.py`, `scripts/layer_check.py`, `scripts/cross_model_table.py`,
  `runs/charts/*.py` in this repo.
