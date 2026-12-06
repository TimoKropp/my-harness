# opencode: OpenCode CLI wrapper

Wraps [OpenCode](https://github.com/anomalyco/opencode) `1.19.6` (the `opencode-linux-x64`
npm package, sha512-checked) as a harness on `google-cloud/gemini-3.8-flash`, next to
[`hermes`](../hermes/) (Hermes Agent wrapper) and our own loops. Structure after the PLE sample
`agy-gemini` (a CLI agent whose tools reach the task container through MCP); cost and time stop as
in `hermes`.

## How it works

For each task, `serve.py`:

1. Writes an `opencode.json` into a fresh home directory (`OPENCODE_CONFIG`, `HOME` and `XDG_*`
   point there):
   - the task model as a custom provider `task` with OpenCode's bundled
     `@ai-sdk/openai-compatible` on `MODEL_BASE_URL` (list prices as `cost`, 1M context,
     `MAX_OUTPUT_TOKENS` output);
   - OpenCode's built-in tools denied (`bash`, `read`, `edit`/`write`/`apply_patch`, `glob`, `grep`,
     `list`, `task`, `webfetch`, `websearch`, `codesearch`, `skill`, `lsp`, `question`): they act on
     the serve container or need the internet, and a denied tool is hidden from the model.
     `todowrite` stays;
   - MCP: `task` = `task_mcp.py` (stdio) with `shell`, `read_file`, `write_file`, `edit_file` in the
     task container through `taskbridge.Relay` (the model sees `task_shell` etc.); each task MCP
     server as a remote server on the relay. Request timeout 900 s (OpenCode's default is 5 s);
   - no autoupdate, sharing, snapshots, formatters, LSP; `OPENCODE_DISABLE_*` for models.dev
     fetch, default plugins, Claude Code compatibility, external skills, project config.
2. Runs `opencode run --format json --auto --model task/<model> "<preamble + instruction>"`. The
   preamble says where the task's files are and that only the `task_*` tools reach them.
3. Reads the JSON events: `step_finish` (tokens per model step) for the cost ledger, `text` for the
   final message (the text after the last tool call).

## Cost and time stop

| Where | What |
|---|---|
| `serve.py` | prices every `step_finish` (uncached and cache-write input, cached input, output + reasoning) and writes the total to `budget.json` |
| `task_mcp.py` | from the soft limit (`BUDGET_SOFT_USD` or `BUDGET_SOFT_SEC`) appends a `<budget>` note to every tool result; from the hard limit (`BUDGET_HARD_USD` or `BUDGET_HARD_SEC`) refuses every tool call, telling the model to answer now |
| `serve.py` watchdog | stops OpenCode `BUDGET_KILL_GRACE_SEC` after the hard limit |

Defaults as `hermes` and `claude-code`: $2.3/$2.7, 50/60 min, 300 s grace. The ledger (logged at the
end as `budget: {...}`) is also the usage report. Not counted: OpenCode's session-title call (one
short call per run); subagents are off (`task` denied), and compaction runs in the same session, so
its steps are counted.

| File | Purpose |
|---|---|
| `submission.yaml` | Model, build and serve commands, budget settings |
| `install.sh` | Downloads the pinned OpenCode binary (sha512 check), creates the Python venv |
| `serve.py` | Per-task config, runs `opencode run`, cost ledger, watchdog |
| `task_mcp.py` | Stdio MCP server for the task container (copy of agy-gemini's, plus the budget stop) |
| `taskbridge.py` | Serve protocol and local HTTP relay (kit copy, do not edit) |

## Run

```bash
cd ~/ple && uv run python -m kit check ~/my-harness/harnesses/opencode --env-file ~/ple/local.env
uv run python eval/run.py ../my-harness/harnesses/opencode --env-file local.env --tasks wind-diaphragm-shear --no-export
```
