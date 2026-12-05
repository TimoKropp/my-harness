# claude-code: Claude Code's harness architecture, rebuilt

Not a wrapper around the Claude Code CLI: its design rebuilt as our own harness on
[`basic`](../basic/)'s loop, on the same model as our other harnesses
(`google-cloud/gemini-3.8-flash`), so that the harness design can be compared with `minimal`
(0.179) and `autoresearch` on wind-diaphragm-shear.

| Claude Code | Here |
|---|---|
| Tools Bash, Read, Write, Edit, Glob, Grep | `tools.py`, run in the task container. Bash keeps its working directory between calls and truncates output at 30k characters; Read numbers lines (`cat -n`), takes offset/limit, reads pdf/xlsx/docx/dxf/ifc as extracted text (`extract.py`); Edit replaces one exact, unique string (or all); Glob is newest first; Grep uses ripgrep, else grep |
| Read before Write/Edit; "modified since read" | per-file modification time; refusals as `<tool_use_error>` |
| TodoWrite | same schema (content, status, activeForm); shown again in a reminder after 8 turns without an update; a nudge to plan if the list is still empty at turn 3 |
| Task (subagents) | nested agent loop with its own context: `explore` (Read, Glob, Grep, Bash; read-only by brief) and `general` (all but Task); only the final report returns; at most `SUBAGENT_SEC` |
| Parallel tool calls | consecutive Read/Glob/Grep/Task calls in a turn run concurrently, writes in order |
| `<system-reminder>` | appended to the last tool result: todo list, plan nudge, minutes left |
| Auto-compact | above `COMPACT_AT_TOKENS` (160k) the conversation becomes a structured summary (request, facts, files, errors, results, pending, current work, next step) plus the todo list and the recently read files |
| System prompt | Claude Code's working principles in our own words (`prompts.py`): understand, plan with todos, dedicated tools, compute with code, verify, be concise, do not stop early |

From `basic`: retries with backoff, context-full trimming, cut-off replies continued, a
wrap-up 4 min before the time limit, usage reporting, Gemini thought signatures kept.

| File | Purpose |
|---|---|
| `serve.py` | `Agent` loop (main agent and subagents), Task, reminders, compaction |
| `tools.py` | The tools and their schemas |
| `prompts.py` | System prompt, subagent prompts, compaction prompt, reminders |
| `extract.py` | Document text extraction (copy of autoresearch's), uploaded to the task container |
| `taskbridge.py` | Serve protocol (kit copy, do not edit) |

## Run and test

```bash
cd ~/ple && uv run python -m kit check ~/my-harness/harnesses/claude-code --env-file ~/ple/local.env
uv run python eval/run.py ../my-harness/harnesses/claude-code --env-file local.env --tasks wind-diaphragm-shear --no-export
# offline tests (fake task container, scripted model):
uv run --no-project --with-requirements harnesses/claude-code/requirements.txt --with pytest pytest harnesses/claude-code/tests -q
```

## Results (wind-diaphragm-shear)

| Run | Score | Notes |
|---|---|---|
| wind-1 (2026-12-05) | 0.159 (graded offline) | Stopped by the $3 watchdog at 50 min, before Harbor graded it. The captured `submission.zip` was graded with `eval/run.py --artifacts` on a scratch entry. Register: precision 0.87, hard recall 0.70, 39 rows, 5 wrong. Design not feasible everywhere (mean h 0.42), so the 0.6·O' term paid 0. 134+ main-agent calls, no subagents; package complete at ~36 min, then kept refining. |

For comparison, the same task: minimal 0.179; autoresearch 0.143 / 0.103 / 0.059 / 0.000 (runs 4–7).
Open issue: no internal cost or time stop, so the agent never ends once the deliverables exist.
