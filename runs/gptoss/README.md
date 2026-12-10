# gpt-oss-120b on both harnesses (2026-12-10)

Cross-model check for the write-up (§4). Copies of the entry harness and the baseline wrapper with only
`name`, `model_api: google-cloud/gpt-oss-120b`, `BUDGET_PRICES` ($0.09 / $0.36 per 1M tokens, Vertex
list price) and `CONTEXT_TOKENS: 131072` changed (`~/ple-variants/`), run with `--no-export` on the 24 of
the 27 paired dev tasks whose images still built. backfeed-energization-reply, permission-to-operate-memo
and pre-application-capacity-response failed to build: the PostgreSQL apt key used by the Nextcloud tool
install no longer verifies. Not part of the entry.

Runs: ~/ple/runs/opencode-gptoss-20261210-* and ~/ple/runs/opencode-plain-gptoss-20261210-* (judge Gemini 4 Carbon).
`gptoss_runs.csv`: one row per task and harness (score, list-price cost, tool calls, minutes, continue
rounds, how the run ended, start of the final result).

| | Baseline wrapper | Our harness |
|---|---|---|
| Mean score (24 tasks) | 0.001 | 0.001 |
| Tool calls / minutes per task | 3.2 / 0.3 | 3.0 / 1.1 |
| First session ended by a tool call written as text (harmony format, read as the answer) | 16 | 13 |
| First session ended with an empty reply (silent exit) | 7 | 10 |
| Real final answer | 1 | 1 |
| Cost, 24 tasks | $0.09 | $0.09 |

Our continue gate resumed all 10 silent exits (3 rounds each); every resumed request was rejected by the
Vertex endpoint with HTTP 400 "Failed to convert messages to harmony tokens" (120 times), so no resumed
session made a tool call. The one score above 0 per harness: ours cooling-water-flush-plan 0.033,
baseline roof-deck-design 0.029.
