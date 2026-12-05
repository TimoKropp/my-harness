# autoresearch: one researcher, a keep-or-discard loop, a git ratchet

Built on [`basic`](../basic/) (the kit's `minimal` sample, our best so far at
0.179 on wind-diaphragm-shear), after Karpathy's autoresearch setup: one agent
changes one thing, a fixed evaluation scores it, better changes stay and worse
changes are thrown away.

## Procedure

| Step | Who | What |
|---|---|---|
| 0 setup | controller | research folder in the task container (`/tmp/autoresearch`: `calculations.md`, `results.md`, `calc_runner.py`); git repo in the serve container (`$HOME/autoresearch/<run>/ws`) |
| 0b survey | controller + one model call per file | **every project file is read once**: `extract.py` turns it into text in the task container (xlsx cells, pdf pages, dxf layers/entities/texts, ifc elements with property sets, ply statistics over all points, docx paragraphs, raw text otherwise). Text over 60k characters is split into parts that are summarized in parallel and merged. Result: `summaries.md`, one block per file with its path, size and a summary of at most min(6000, size/2) characters, so **strictly smaller than the file**. Not time-boxed by the iteration budget; only a safety limit at 40 % of the run time (`AR_SURVEY_SHARE`) lists unfinished files as such |
| 1 rubric | fresh session, no tools | the validation set: 8-20 weighted rubric items from the task and the summaries only, frozen as `rubric.json` (tag `eval/v1`), plus the list of deliverable paths |
| 2 research | researcher session | **fixed order, enforced**: `read_summaries` first (every other tool is refused), then `write_decisions` (rubric items to work on, files to open and why, plan; appended to results.md as `### D<k>`), only then all other tools. **No re-reading**: folder listings of the project (`ls`, `find`, `tree`, `du`, `os.walk`, `glob`) are refused (summaries.md lists every file; the output folder and the research folder may be listed), and a project file can be opened (`read_file` or a bash command naming it) only once this iteration's decisions name it; another `write_decisions` adds files (`access.py`) → loop **edit** calculations.md → **execute** (`run_calculations`) → **evaluate** against the task → **insight** (`add_insight`). Time-boxed |
| 2b finalize | same session, the last max(5 min, 20 % of the iteration) (`AR_FINALIZE_MIN_SEC`, `AR_FINALIZE_SHARE`), never more than the iteration | **a result is enforced**: `read_file` is refused, the missing deliverables are named, the researcher is sent back until every deliverable exists; if one is still missing at the end the loop writes a placeholder (zip with README, or a note for md/txt/csv/json) so the evaluation can always score |
| 3 evaluate | fresh evaluator session | opens the deliverables, scores every rubric item 0-1 → `val_score` (weighted mean); judges each new insight keep/discard |
| 4 decide | controller | `val_score` > best: **kept** (main moves, tag `best`). Otherwise **discarded**: calculations.md and deliverables reset to `best`, results.md keeps the whole path. Every attempt stays under `refs/attempts/<k>` |
| 5 budget | controller | no improvement in an iteration → next budget ×1.5 (time and cost). Start: 10 min, $1 |
| 6 publish | controller | best deliverables in place, `final_message` from the best evaluation |

Steps 2-5 repeat until the task time (minus reserve) or `AR_MAX_COST` runs out.

**Continuous val_score.** `val = 0.4 S + 0.6 S G O` (`AR_GATE_WEIGHT`), mirroring the
grader's `0.4 p + 0.6 [all hard checks hold] O'` without its jumps:

- **Checks** (rubric kind `check`) are the task's hard limits. The evaluator saves Python code
  per check with the `write_check` tool (`/tmp/autoresearch/checks/<id>.py`; a tool argument, so
  no code escaped inside the JSON reply) that recomputes the value from the deliverables and
  sets `result = {"value", "limit", "sense"}`. It runs at once and the verdict goes back to the
  evaluator. The files stay across iterations, so every attempt is checked by the same code.
  Pass/fail and the signed margin come from the numbers (`margin` = relative slack, < 0 = over).
- **G**, the soft gate: geometric mean of the check credits, credit 1 for a check that holds and
  `exp(margin / τ)` for one that does not (`AR_GATE_TAU` 0.1: 10 % over -> 0.37, 50 % over
  -> 0.007; no working code counts as 50 % over). G is 1 only if every check holds, and every
  step closer to a limit raises it.
- **O**, the objective: one optional rubric item of kind `objective` (e.g. installed cost),
  code returns `{"value", "target", "sense": "min"|"max"}`, `O = target / value` (min), at most 1.
  Without an objective item O = 1.
- **S**: weighted mean of all items; check items count with their credit, the objective with O,
  the rest (text domain: method, values, format, consistency) with the reviewer's score in
  steps of 0.25 against **fixed levels** the rubric wrote once per item (what 1, 0.5 and 0
  look like). Every score above 0 needs **evidence**: a file and an exact quote. `evidence.py`
  extracts the deliverables' text in the task container (zip members, xlsx cells, pdf, dxf
  texts via extract.py) and searches each quote (normalized; tolerant to line breaks); an
  item without a quote that is found scores 0. So text items are judged, but grounded.
- **Keep rule**: keep if `val > best + ε` (`AR_KEEP_EPS` 0.005); within ε it is a tie and the
  newer attempt is kept unless it has fewer required deliverables.

The E<k> block in results.md lists S, G, O and the failed checks worst-first with value, limit
and margin, so the next iteration knows which limit to work on.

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
- **Modular, independent calculations** (`calc_runner.py`): each block runs in
  its own process with its own timeout (`timeout: N`, default 120 s), so a
  crash or a hang stops only that block and its dependents. Each result is an
  **intermediate result** in `intermediate/C<n>.json`, keyed by a hash of the
  block's code, its inputs and `lib/`; an unchanged block is reused (shown as
  `cached`), so each run (and each new iteration) only redoes what changed.
  `run_calculations(refs)` forces the given blocks and their dependents. A
  block has at most 300 code lines (`AR_CALC_MAX_LINES`; split bigger steps); shared helpers live
  in `lib/*.py`, which is versioned with calculations.md and reset on a
  discard. A block that writes a deliverable lists it in `result["files"]`
  and runs again when the file is missing. Standalone `.py` scripts outside
  `lib/` are refused, and no `.py` file is run directly from bash (only the
  loop's `calc_runner.py` and `extract.py`): code lives in blocks.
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
