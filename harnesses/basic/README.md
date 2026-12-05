# basic: new starting point from the kit's `minimal` sample

`minimal` scored best so far on wind-diaphragm-shear (0.179, run
`2026-12-04_minimal_baseline`), ahead of plan-verify (0.137) and git-loop
(0.137 / 0.078). This directory starts over from it: the files are an unchanged
copy of `~/ple/sample_submissions/minimal/` (only `name:` in `submission.yaml`
is `basic`), so the first commit is the baseline and every later diff is an
edit of our own.

Self-contained entry: the kit stages only this directory, so `taskbridge.py` is
a copy (identical to the root one).

| File | Purpose |
|---|---|
| `serve.py` | Agent loop, system prompt (`SYSTEM`), tools, time budget (`WRAP_UP_SEC`), retries |
| `taskbridge.py` | Serve protocol (kit copy, do not edit) |
| `requirements.txt` | Pinned `openai` and `websockets` |
| `submission.yaml` | Model (`google-cloud/gemini-3.8-flash`), install, serve |

## Run

```bash
cd ~/ple
uv run python -m kit validate ../my-harness/harnesses/basic
uv run python eval/run.py ../my-harness/harnesses/basic --env-file local.env --tasks wind-diaphragm-shear
```

Compare with the baseline: `diff -u ~/ple/sample_submissions/minimal/serve.py serve.py`.
