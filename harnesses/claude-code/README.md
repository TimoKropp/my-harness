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

## Finish gate (requirements check)

Not part of Claude Code; added after wind trial 1 lost points on literal format rules (a 3-page
PDF where the specification asks for 4+, governing-scenario tables the grader could not parse).

- The first time the main agent tries to end, it is sent back with the checklist instructions
  (`prompts.FINISH_GATE`): list every literal requirement on the deliverables with its source,
  inspect the deliverables as they are on disk, write `/tmp/claude-code/requirements.md` as
  `- [x] requirement | source | how verified` / `- [ ] requirement | source | what is wrong`,
  fix the open items.
- `inspect_deliverables.py` (uploaded to `/tmp/claude-code/`) shows deliverables the way a strict
  parser sees them, zip members included: pdf pages and page size, xlsx sheets, headers and row
  counts, markdown headings and tables (with or without the separator line), docx headings, dxf
  layers. Generic, no task knowledge.
- The harness also runs the inspector on the deliverable folders itself and attaches its view to
  every gate message. Its WARNING lines count as open items: a PDF under 4 pages (a calculation
  package must show the work, not summarise it), blank or placeholder cells (TBD, N/A, ...) in
  spreadsheet data rows, markdown tables without the `|---|` line under the header. Added after
  wind trial 3 shipped a 2-page calculation PDF that its own checklist had passed.
- Registers: the system prompt asks for a ledger of every requirement applied
  (`/tmp/claude-code/ledger.md`: document id, clause, the requirement in its own words, value,
  units, what it binds), and the gate asks for registers and compliance tables built from it, one
  row per rule. Wind trial 3 satisfied 28 of 36 constraint families in a scenario but was credited
  for 7: the grader counts a family only when its governing clauses are in the register, and the
  register had 18 credited rows (14 more were genuine but unindexed clauses, 8 named the clause but
  not the requirement it sets).
- Register coverage: the harness records every document the agent opened (Read, or a path named
  in a Bash command; not the deliverables or its own scratch files) and the gate lists them, most
  used first, asking for one register row per applied clause of each. Wind trial 4: 24 credited
  rows, hard recall 0.48.
- When it tries to end again, the harness reads the checklist: all `[x]` lets it finish; a
  missing checklist or `[ ]` items send it back with those items, at most `GATE_ROUNDS` (2) times.
- If the agent has not tried to end `GATE_AT_SEC` (900 s) before the time limit, the
  instructions come as a reminder instead. No gate rounds within the last
  `WRAP_UP_SEC + 180` s; subagents are never gated.

## Scenarios tool

Not part of Claude Code; added after wind trial 1, whose own finite-element solver lost about
half of the north-wall reactions while its benchmark (VE-1) and mesh-convergence checks passed.
Generic: no task knowledge, the agent declares everything in `/tmp/claude-code/scenarios/spec.json`.

- `model`: a script that reads one case as JSON on stdin and prints its outputs as JSON;
  `cases`: every case the task names; `depends`: other files the model uses.
- `invariants`: Python expressions over `inp`, `out`, `ref` per case, with a kind
  (conservation, limit, monotonic, convergence, other).
- `reference` + `agree`: a deliberately simpler independent method and the tolerance within
  which the model must agree with it (catches errors by a factor, not small differences).
- `Scenarios(action="run")` runs the cases in parallel processes in the container
  (`scenarios.py`, standard library only), cached by a hash of the model files and the case, and
  writes `results.json`, `results.csv`, `governing.json` (largest magnitude per output and key,
  with its case) and `checks.json`; the report lists failures with the worst cases.
  `status` lists what is stale or failing; `case` shows one case in full.
- The finish gate adds every open Scenarios problem (not run, stale results, failing checks, no
  conservation invariant, no reference method) to the checklist's open items.
- The system prompt asks for the setup before deliverables are written, and for deliverables
  built by one script from `results.json` / `governing.json`.

## Cost stop

`CC_SOFT_USD` (2.3): once the run's list-price cost (all agents) reaches it, the main agent gets
a finish-now reminder, with the requirements check if it has not had it. `CC_HARD_USD` (2.7):
every agent wraps up at once (one call without tools for the summary). 0 turns either off.
Chosen below the $3 trial watchdog so a run ends graded.

## Scripts survive compaction

Every Bash command of 5 or more lines (inline `python3 -c`, heredocs) is saved before it runs as
`/tmp/claude-code/scripts/NNN.sh` (with a `cd` to the working directory at the time), and the
result names the file. After a compaction the summary lists the saved scripts (path, exit code,
first comment or line), and the compaction prompt asks to name the file behind every piece of
working code. Wind trial 2 ran about 50 inline scripts and lost them at its compaction.

## Tail stop

Not part of Claude Code; aims at the stretch after the deliverables are final (trial 1 spent
14 minutes and about $0.75 refining a finished package).

- Deliverable folders come from the task text: paths through an `output/`, `outputs/`,
  `deliverables/`, `submission/` or `out/` folder. Every 3 turns the harness fingerprints them
  (paths, sizes, modification times).
- Settled: deliverables exist and have not changed for `PLATEAU_TURNS / 2` turns, and the
  requirements check has not been asked for yet: it is asked for now.
- Ready: checklist all `[x]` and no open Scenarios problems. The deliverables are saved
  (`tar`, `/tmp/claude-code/snapshots/`) and the agent gets a finish proposal: fix only what is
  materially wrong, otherwise finish. A later state that is still ready replaces the copy.
- After ready the agent is stopped (summary without tools) when the deliverables have not
  changed for `PLATEAU_TURNS` (8) turns, or when it has spent `POLISH_FRAC` (0.25) of the cost at
  ready since then (at least $0.25).
- Deliverables first: while no deliverable file exists, the agent is told to write a complete
  first version once it has spent `FIRST_USD` ($0.80, list price) or `FIRST_SEC` (1500 s), and
  again, more firmly, at twice either. Wind trial 4 wrote its package at step ~350 of 366; a run
  stopped earlier (trial 2) had none.
- At the end, if the deliverables changed after the last copy and are missing or no longer pass
  the checklist and Scenarios, the copy is restored.

## Results (wind-diaphragm-shear)

| Run | Score | Notes |
|---|---|---|
| wind-1 (2026-12-05) | 0.159 (graded offline) | Stopped by the $3 watchdog at 50 min, before Harbor graded it. The captured `submission.zip` was graded with `eval/run.py --artifacts` on a scratch entry. Register: precision 0.87, hard recall 0.70, 39 rows, 5 wrong. Design not feasible everywhere (mean h 0.42), so the 0.6·O' term paid 0. 134+ main-agent calls, no subagents; package complete at ~36 min, then kept refining. |
| wind-2 (2026-12-06) | not graded | Stopped by hand at 36 min (~$1.30): no deliverables. ~50 inline `python3 -c` scripts, compaction at 34 min lost them; model latency 60-110 s per call for the first 15 min. Led to the script auto-save and the tail stop. |
| wind-3 (2026-12-06) | 0.078 | Ended by itself at ~50 min, $2.40 (time limit raised to 90 min for slow model calls). Scenarios used (12 cases, equilibrium + drift + reference on total reactions, all pass); one compaction survived via saved scripts; ready at $2.35, finish gate passed (21 requirements), ended $0.05 later. Lost points: the same north-wall error as wind-1 (N1 reaction 8.2 vs 17.4 kips; agreement checks compared only totals, so it passed); 2-page PDF (4+ required) not caught by the checklist; register 18 rows (precision 1.0, hard recall 0.36). |
| wind-4 (2026-12-06) | 0.125 | Ended by itself at 73 min, $2.51 (time limit lifted; $3 cap). Ledger used (41 rows by minute 15); no Scenarios; two compactions; package written only after about 350 of 366 steps, ready at $2.49, finish gate passed (30 requirements). PDF 4 pages (G13 passes), register 50 rows: 24 credited, 14 neutral, 0 wrong, hard recall 0.48 (trial 3: 18, 0.36); W02 satisfied 30/36, credited 11. Still the E2 load direction (agreement checks 1/36); with the geometric E2 normal ~0.133. |
| wind-5 (2026-12-06) | 0.010 (graded offline) | Stopped by the 60-min watchdog at $1.44, before Harbor graded it; package salvaged from the container and graded locally. Only 77 tool calls in 60 min (slow model calls). Package written at 23 min, before the deliverables-first reminder was due (it never fired), then left unchanged: the agent started the real finite-element model only after the settled check (~50 min) and was cut off before rebuilding. The early package fails geometry checks (G1 footprint, G2 parapet, G3 piers, G12 DXF) and all agreement checks, hard rate 0. Register 24 judged, 1 wrong, hard recall 0.45; PDF 7 pages. |

For comparison, the same task: minimal 0.179; autoresearch 0.143 / 0.103 / 0.059 / 0.000 (runs 4–7).
Open issue: no internal cost or time stop, so the agent never ends once the deliverables exist.

### Root cause of the north-wall reactions (wind-1, wind-3)

Not a solver bug. Both runs apply the wind on the notch face E2 (x = 180, y 140-180) along the
geometric inward normal (-x): the building lies west of that face (footprint), WT-2026-07 6.1
says positive Cp acts toward the surface, and criteria 6.5 says the line load acts along the
wall's inward normal. The grader's truth gives E2 the outward normal (-1, 0), i.e. it loads that
face in the opposite direction; its Cp data also treats E2 as west-facing (positive pressure and
a +1.5 "windward" parapet under wind from the west), against the study's own 6.2 ("amplified
suction on the two notch elevations at every azimuth"). Flipping the E2 load in the grader's
model reproduces both claude-code runs' reported reactions to 0.8-0.9 kips (3.1-3.2 kips with
the grader as is). With the geometric normal, the agreement checks pass for cc1 (20/36) and fail
for minimal (0/36); scores (0.4 * mean_p) become minimal ~0.148, cc1 ~0.197, cc3 ~0.081.
The harness is not changed for this: matching a sign inconsistency in one task would not carry
over to other tasks.
