# Gemma 4 26B on both harnesses (2026-12-10)

Second cross-model check for the write-up (§4), after gpt-oss-120b (`runs/gptoss/`). Copies of the entry
harness and the baseline wrapper with only `name`, `model_api: google-cloud/gemma-4-26b`, `BUDGET_PRICES`
($0.15 / $0.015 cached / $0.60 per 1M tokens, Vertex list price) and `CONTEXT_TOKENS: 131072` changed
(`~/ple-variants/opencode-gemma`, `~/ple-variants/opencode-plain-gemma`), run with `--no-export` on the same 24
tasks as gpt-oss (three Nextcloud tasks no longer build). Not part of the entry.

Runs: ~/ple/runs/opencode-gemma-20261210-151859 and ~/ple/runs/opencode-plain-gemma-20261210-151902 (judge
Gemini 4 Carbon). `gemma_runs.csv` (from `scripts/collect_gemma.py`): one row per task and harness (score,
list-price cost, tool calls, minutes, continue rounds, deliverable files, how the run ended, start of the
final result).

| 24 tasks | Baseline wrapper | Our harness |
|---|---|---|
| Mean score | 0.015 | 0.019 (0.0185; paired diff +0.004, sign-flip p = 0.69) |
| Tasks scoring > 0 | 6 | 6 |
| Cost | $13.19 | $9.93 |
| Tool calls / minutes per task | 83 / 12.3 | 63 / 12.9 |
| Identical repeated tool calls (same command or file) | 460 of 1388 (33 %) | 267 of 1031 (26 %) |
| Ended on OpenCode's context summary (after compaction) | 7 | 7 |
| Ended on a plan or progress note ("I have analyzed…", "I will now…", "The task requires…") | 5 | 5 |
| Ended because Vertex rejected the request (HTTP 400) | 2 | 1 |
| Ended on a completion message | 10 | 11 |
| Tasks with no file the grader reads (kit export check) | 9 | 12 |

Findings:
- Both harnesses sit at the floor (published OpenCode on Gemma: 0.040); the score difference is noise.
- Fewer re-reads carry over: the worst baseline run (footing-settlement-verification, 318 tool calls, 184 of
  them repeats, $2.82) took 72 calls and $0.43 in our harness. Our harness cost 25 % less over the 24 tasks.
- The continue gate does not carry over. It fires only when OpenCode ends on an empty reply (Hydrogen's
  failure mode). Gemma ends on text: a plan, or the context summary OpenCode writes when the 131k window
  fills, which the gate accepts as a final answer. It fired once (fire-test-validation-memo, 3 rounds): Vertex
  rejected every resumed request ("Grayscale images are not supported"), the same image being resent each time.
- Endpoint limits of Gemma on Vertex end runs in both harnesses: at most 4 images per request
  (data-hall-device-takeoff, baseline) and no grayscale images (fire-test-validation-memo, both).
- Our harness left more tasks without a gradable file (12 vs 9).

"Plan or progress note" was classified by reading the start of each final message; the other classes come
from `scripts/collect_gemma.py`.
