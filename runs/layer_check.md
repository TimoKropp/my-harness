# Do the four layers work the same on Gemma and gpt-oss as on Hydrogen? (2026-12-11)

`scripts/layer_check.py` → `layer_check.csv`: the same per-layer measures for the three model pairs (our harness vs
baseline wrapper, same tasks): Hydrogen = the trials behind both artifacts manifests (27 tasks), Gemma 4 26B and
gpt-oss-120b = the `--no-export` runs (24 tasks, `runs/gemma/`, `runs/gptoss/`).

**Setup failure (all models, task-dependent):** on some task images the harness cannot write to `/opt/harness`
("prepare: wheel install failed: Permission denied"). It then runs without document extraction, `deliver.py` and the
project folder (layers 1 and the project part of 2); the rules, tool feedback and gate still run. Affected: 10 of the
27 paired Hydrogen tasks (12 of 29 entry tasks), 7 of 24 Gemma/gpt-oss tasks, always the same tasks
(emergency-spillway-check, engineers-estimate-check, fill-compaction-acceptance, fire-solve-convergence,
footing-settlement-verification, les-mesh-resolution, shoring-design-verification, ...). The baseline is compared on
the same task subsets.

Per task means; "ok" = tasks where the setup worked, "failed" = where it did not.

| Layer | Measure | Hydrogen base → ours (ok tasks) | Hydrogen (failed tasks) | Gemma base → ours (ok tasks) | Gemma (failed tasks) |
|---|---|---|---|---|---|
| 1 | commands parsing the originals | 15.8 → 2.9 | 20.2 → 6.2 | 30.2 → 4.6 | 8.4 → 8.6 |
| 1 | reads of the extracted text | 0 → 11.1 | 0 → 0 | 0 → 23.3 | 0 → 0 |
| 1 | share of cost reading inputs | 34 % → 20 % | 48 % → 38 % | 59 % → 43 % | 65 % → 33 % |
| 2 | analysis scripts written as files | 0.1 → 21.1 | 0 → 12.5 | 0.1 → 4.1 | 0 → 1.3 |
| 2 | inline `python -c` runs | 28.1 → 16.1 | 22.8 → 8.3 | 26.6 → 32.8 | 12.7 → 36.4 |
| 2 | `params.py` written | – → 100 % | – | – → 12 % | – |
| 2 | first deliverable write (% of tool calls) | 92 → 78 | 73 → 69 | 58 → 94 | 78 → 89 |
| 3 | commands ≥ 120 s (slow note) | 0.8 → 0.2 | 0.2 → 0.2 | 0 → 0.3 | 0 → 0 |
| 3 | outputs that trigger the `<repeat>` note | 2.1 → 0.7 | 0.1 → 0.3 | 2.4 → 2.2 | 2.4 → 1.6 |
| 4 | runs with a final answer | 75 % → 100 % | 100 % → 100 % | 88 % → 94 % | 100 % → 100 % |
| | mean score | 0.32 → 0.38 (p = 0.41) | 0.44 → 0.46 (p = 0.92) | 0.002 → 0.010 | 0.047 → 0.038 |

(Baseline: the note would have fired on those outputs; it does not exist there.) gpt-oss makes ~3 tool calls per
task in both harnesses, so layers 1–3 never come into play; only the gate fires (1.2 rounds per task, 0 rescues).

Findings:
- **Layer 1 works the same on Gemma.** Where the setup ran, Gemma reads the extracted text (23 reads per task, twice
  Hydrogen's) and parses the originals 85 % less (Hydrogen 82 % less); its share of cost on reading drops by
  16 points (Hydrogen 14). Where the setup failed, Gemma's parsing does not drop at all.
- **Layer 2 mostly does not carry over.** Hydrogen follows the rules: 21 script files per task, `params.py` in every
  run with a project folder, half the inline runs. Gemma writes 4 files, still runs more inline Python than the
  baseline, writes `params.py` in 2 of 17 runs, and writes deliverables later, not earlier.
- **Layer 3 is mostly idle on Gemma.** Gemma runs no long commands (runs are short; the 50 %/75 % time notes almost
  never fire). The `<repeat>` note fires about twice per task but the repeats do not drop (2.4 → 2.2), on Hydrogen
  they drop by two thirds. The note is read but not acted on.
- **Layer 4 is specific to Hydrogen's failure.** On Hydrogen it fired in 2 runs and rescued one (engineers-estimate-check,
  1.0). On Gemma the runs end on text (plans, context summaries), which the gate takes as an answer; on gpt-oss and
  in Gemma's one firing the endpoint rejected every resumed request.
- **The Hydrogen gain sits on the tasks where the setup ran:** +0.068 there, +0.014 where it failed (n = 16 / 9, both
  not significant).

Measurement fix: `cost_over_runtime` counts the harness's setup probe `cd / && python3 -c 'import deliver'` as the
model's first deliverable step (its SETUP_RE is matched against the JSON of the arguments, so the anchored pattern
misses). In runs where the setup worked, "first deliverable (% of runtime)" is therefore ~3 %, in the others 100 %;
the 38 % in the write-up (§2.1) is the mean of the two. `layer_check.py` measures the first write of a delivered file
instead (% of tool calls): baseline 81 %, ours 74 % on Hydrogen. With the setup probe filtered (fixed
2026-12-11), the runtime-based measure gives ours 65 %, baseline 54 %: our harness writes its first deliverable later.
