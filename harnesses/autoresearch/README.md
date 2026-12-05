# autoresearch: one researcher, a keep-or-discard loop, a git ratchet

Built on [`basic`](../basic/) (the kit's `minimal` sample, our best so far at
0.179 on wind-diaphragm-shear), after Karpathy's autoresearch setup: one agent
changes one thing, a fixed evaluation scores it, better changes stay and worse
changes are thrown away.

## Procedure

| Step | Who | What |
|---|---|---|
| 0 setup | controller | research folder in the task container (`/tmp/autoresearch`: `calculations.md`, `results.md`, `calc_runner.py`); git repo in the serve container (`$HOME/autoresearch/<run>/ws`) |
| 1 rubric | fresh session | the validation set: 8-20 weighted rubric items from the task, frozen as `rubric.json` (tag `eval/v1`) |
| 2 research | researcher session | **inspect** (task, rubric, files, last evaluation) → loop **edit** calculations.md → **execute** (`run_calculations`) → **evaluate** against the task → **insight** (`add_insight`), until the iteration's time or cost budget is used |
| 3 evaluate | fresh evaluator session | opens the deliverables, scores every rubric item 0-1 → `val_score` (weighted mean); judges each new insight keep/discard |
| 4 decide | controller | `val_score` > best: **kept** (main moves, tag `best`). Otherwise **discarded**: calculations.md and deliverables reset to `best`, results.md keeps the whole path. Every attempt stays under `refs/attempts/<k>` |
| 5 budget | controller | no improvement in an iteration → next budget ×1.5 (time and cost). Start: 10 min, $1 |
| 6 publish | controller | best deliverables in place, `final_message` from the best evaluation |

Steps 2-5 repeat until the task time (minus reserve) or `AR_MAX_COST` runs out.

**val_score instead of val_bpb.** These tasks have no validation loss. The
analogue of Karpathy's fixed validation set is the rubric, written once and
frozen, which a fresh session scores each time. Higher is better. It is an
LLM's judgement, so it is noisier than val_bpb.

## Files the researcher works with

- `calculations.md`: one section per calculation, `## C<n>: title`, a
  `depends: C1, C2` line, the explanation, and a ```python block that sets
  `result = {...}`. `R` contains **only** the declared dependencies, so every
  reference is explicit. `calc_runner.py` runs them in dependency order and
  skips dependents of a failed calculation. It reports cycles and undeclared
  references.
- `results.md`: append-only. `### I<n>` insights (with the C refs they rest
  on) from the researcher, `### E<k>` verdicts (score, keep/discard per
  insight, weakest items, feedback) from the evaluator. The controller is the
  only writer: other edits are undone.
- git makes the files diff-based. `edit_file` makes exact small replacements,
  `show_diff` diffs against the best state, the evaluator sees the diffstat,
  and the next researcher sees the diff of the last discarded attempt
  ("do not repeat").

## Monitoring

Every event is a line `AUTORESEARCH {json}` in the serve log and in
`<work root>/<run>/metrics.jsonl` (phase, step, model_call with cumulative
cost, calc_run, insight, eval, budget, budget_increase).

```bash
uv run --no-project --with matplotlib python harnesses/autoresearch/plot.py <metrics.jsonl | serve.log | eval run dir> --out monitor.png
```

The plot shows val_score per iteration (green kept, red discarded) with the
best as a step line, and cumulative list-price cost below. The background
colour marks the step at each moment (rubric, inspect, edit, execute,
insight, evaluate, decide, publish). Dashed lines mark iteration starts with
their budget.

## Configuration (env in submission.yaml)

| Variable | Default | Meaning |
|---|---|---|
| `AR_START_SEC` | 600 | first iteration's time budget |
| `AR_START_COST` | 1.0 | first iteration's cost budget (USD, list price from `prices.json`) |
| `AR_GROWTH` | 1.5 | budget factor after a plateau |
| `AR_PLATEAU` | 1 | iterations without improvement before the budget grows |
| `AR_EVAL_SEC` / `AR_RUBRIC_SEC` | 300 / 300 | evaluator / rubric session |
| `AR_RESERVE_SEC` | 300 | kept free before the task deadline |
| `AR_MAX_COST` | 25 | USD for the whole run |
| `AR_MAX_ITERS` | 50 | |

Prompts and templates are in `prompts.py`, the loop is in `serve.py`, and the
model conversation is in `agent.py` (basic's loop with a deadline, a cost cap
and a "keep going" hook).

## Run and test

```bash
cd ~/ple && uv run python eval/run.py ../my-harness/harnesses/autoresearch --env-file local.env --tasks wind-diaphragm-shear
# offline test (fake task container, scripted model):
uv run --no-project --with-requirements harnesses/autoresearch/requirements.txt --with pytest python -m pytest harnesses/autoresearch/tests -q
```
