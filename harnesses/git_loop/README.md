# git-loop: a generic git-based autoresearch loop

The approach applies a change, evaluates it, and keeps or discards it, once per
candidate. Every task gets its own git repository (the *workspace*). That
repository's `main` is the ratchet: a candidate reaches `main` only if its score
tuple is higher than main's. The approach builds on the kit's `plan-verify`
sample, which is the root `serve.py` on `master`, tagged `baseline/verify`. The
root `serve.py`, lab-v1 and the kit stay unchanged.

![architecture](analysis/figures/fig1_architecture.png)

## Phases

| Phase | Role(s) | Writes | Result |
|---|---|---|---|
| Spec | Spec, Spec-Review | `spec.md` | deliverables (` ```deliverables ` block), requirements, key values, inputs; Spec-Review answers APPROVE or lists issues, then Spec revises once |
| Eval | Spec | `eval.py`, `tests/` | gate and key values from the outputs; checked against an empty output folder; frozen as tag `eval/v1` |
| Loop | Critic, Worker ×W, Judge | `attacks/`, `solution/` | per iteration: Critic attacks main; each Worker builds a candidate in its own worktree; the controller scores the candidates and main and fast-forwards main or keeps the candidate under `refs/attempts/<n>` |
| Refine | Refiner, Judge | `solution/` | one more candidate aimed at main's known weaknesses, judged the same way |

After every accepted candidate (`early_publish`) and at the end, the controller
copies main's outputs to the deliverable paths.

### Workspace

```
task.md  spec.md  eval.py  tests/  solution/  attacks/  notes.md  results.tsv
```

- `solution/run.py` writes each deliverable to `$OUT_DIR/<absolute target path>`.
  It reads the project files from `$PROJECT_DIR`.
- `eval.py` prints one JSON line: `{"gate": bool, "checks": [...], "values": {...}}`.
- `notes.md` and `results.tsv` are written by the controller only, which commits
  them between iterations.

### Score tuple (lexicographic)

1. gate: `eval.py` passes (1) or fails (0). Main starts at -1, which means no solution yet.
2. agreement: the share of the solution's key values that lie within `agree_rtol`
   of the median of the other gate-passing solutions.
3. survived: the share of the Critic's attacks the outputs withstand (exit 0).
4. judge: an LLM judge score from 0 to 10 on a fixed rubric (`prompts.JUDGE_RUBRIC`),
   cached per commit.
5. checks: the share of `eval.py` checks passed. This part only breaks ties. With gate 1
   every check normally passes, so it ranks candidates that all fail the gate, which
   would otherwise tie at (0, 0, 0, 0). Added after the first smoke run; switch:
   `components.checks_tiebreak`.

A part whose component is switched off is 0 for everyone. Parts are rounded
before comparison.

## Rules the controller enforces

- A work root inside a git repository is refused (checked upwards).
- Every git call runs as `git -C <dir>` with `GIT_CEILING_DIRECTORIES=<work root>`,
  without global or system config, hooks or prompts.
- Workspaces have no remotes. This is checked before every merge and every bundle.
- Write permissions per role: `ws_write` only accepts the role's prefixes
  (Spec: `spec.md`; Eval: `eval.py`, `tests/`; Worker/Refiner: `solution/`;
  Critic: `attacks/`; Spec-Review and Judge: nothing).
- Integrity per candidate: `git diff --quiet eval/v1 <cand> -- task.md spec.md eval.py`,
  and only `solution/` may change. Otherwise the candidate is `invalid`.
- Agents see only the workspace and the task container. They do not see reference
  solutions, graders, harness code or earlier runs. Nothing carries over from one
  task to the next.
- Harness code contains no task IDs and no task-specific special cases.

## Where things live

| What | Local (host tools, tests) | In the evaluation (serve container) |
|---|---|---|
| Workspaces | `GITLOOP_WORK_ROOT`, default `/srv/ple-runs` | `$HOME/gitloop` (root is read-only) |
| Bundle per task | `GITLOOP_ARTIFACT_DIR`, default `/srv/ple-artifacts/<run>/workspace.bundle` | `$HOME/gitloop-artifacts`, and also as `GITLOOP_BUNDLE` lines in the serve log; the runner rebuilds it from them |
| Metrics | `<workspace>/../metrics.jsonl` | `GITLOOP {json}` lines in the serve log |
| Candidate runs | `<task_tmp>/<run>/<label>/` in the task container (default `/tmp/gitloop`) | same |

Git runs in the serve container. Python and the project files are in the task
container, so the controller copies each candidate there to run it.

## Configuration and ablation

`config.py` holds the defaults. You can override them with `GITLOOP_CONFIG` (JSON or
a path) and `GITLOOP_SET` (`"a.b=v;c=v"`). The `config_hash` (sha256, 12
characters) identifies the resolved config.

| Key | Default | Meaning |
|---|---|---|
| `workers` | 2 | candidates per iteration |
| `max_iterations` / `patience` | 8 / 3 | upper bound / iterations without improvement |
| `refine_rounds` | 1 | |
| `critic_k` | 3 | new attacks per Critic round |
| `budget_usd` | 6.0 | list-price cap per task; with no known price, only time limits the run |
| `reserve_sec` | 1200 | no new iteration once less time than this remains |
| `models.<role>` | `null` = `MODEL_NAME` | applies only with `submission_mode: false` (local) |
| `worker_max_turns` | 60 | turn limit per Worker/Refiner step |
| `components.*` | all `true` | `spec`, `spec_review`, `llm_eval`, `critic`, `agreement`, `judge`, `checks_tiebreak`, `refine`, `ratchet`, `early_publish` |

The preset `{"preset": "all_off"}` switches every component off and sets 1 worker,
1 iteration and 0 refine rounds. The result is a single pass: one worker writes
`solution/`, it is run, and it is published (tested in `tests/test_loop.py`).

Models: in submission mode (the default), every role calls `MODEL_NAME`. In the
evaluation the key only works for the declared model, and `docs/rules.md` requires
`model_api` to match the model that is called. Different models per role or run
are for local experiments only: set `submission_mode: false` and `models.<role>`,
or put several models in the matrix.

## Running

```bash
# tests (fake task container, scripted model)
python -m pytest -q harnesses/git_loop/tests

# experiment matrix (commit first; the runner builds entries from HEAD)
python harnesses/git_loop/experiments/run_matrix.py harnesses/git_loop/experiments/smoke.json \
    --env-file ~/ple/local.env --record          # --dry-run shows the cells

# analysis
python harnesses/git_loop/analysis/plots.py --out harnesses/git_loop/analysis/figures \
    /srv/ple-runs/experiments/<exp>/cells/*
python harnesses/git_loop/analysis/trajectory.py /srv/ple-runs/experiments/<exp>/cells/<cell>
```

The runner writes everything outside the repository: entries (worktree plus
`submission.yaml`), run folders, `metrics.jsonl` and `cell.json` go under
`--out`, bundles under `--artifacts`. It resumes: finished cells are skipped. With
`--record`, every finished cell becomes a row in `runs/runs.csv` and `runs/RUNS.md`
(approach, model, config hash, commit hash).

To use git-loop as the submission, set `serve:` in `submission.yaml` to
`harnesses/git_loop/serve.py`. This is not done on this branch. The runner
generates that file for each cell.

## Files

| File | Purpose |
|---|---|
| `serve.py` | entry point (`taskbridge.run`) |
| `controller.py` | phases, tools, write rules, integrity, ratchet, publishing |
| `gitws.py` | workspace repository, worktrees, attempts, bundle |
| `taskbox.py` | copying, running, evaluating and publishing in the task container |
| `llm.py` | agent loop per role (from plan-verify), ledger and metrics per call |
| `prompts.py` | role prompts and the judge rubric |
| `score.py` | score tuple, agreement, survived |
| `config.py` | defaults, overrides, presets, hash |
| `metrics.py` | JSONL metrics, list-price cost ledger, bundle in the log |
| `experiments/run_matrix.py` | matrix runner with resume |
| `analysis/plots.py` | fig 1 architecture, fig 2 cost by role, fig 3 cost over time |
| `analysis/trajectory.py` | per-candidate trajectory as Markdown |
| `analysis/failure_journal.md`, `analysis/ideas_log.md` | observations and ideas |
