# Plain opencode stop-rate rerun (2026-12-10)

Supporting material for the write-up. These are **plain opencode** runs (TimoKropp/ple-opencode-plain,
the same harness and model as its first dev run), not the submitted harness. They ran with `--no-export`
and are not in any entry's `artifacts/`. Collected with `scripts/collect_stoprate.py`.

## Question

In its first dev run, plain opencode ended 4 of 25 tasks without a final answer. Two more tasks had no
model response at all (Vertex 429) and are not counted. The submission ended 0 of 27 without one. Is
that a property of plain opencode, or chance?

## Selection

- The 4 tasks with no final answer in the first run: data-hall-mep-routing-offset,
  division-26-specifications, fire-test-validation-memo, lv-cable-sizing.
- 4 tasks drawn from the tasks the first run answered, with `random.Random(20261210).sample`, so that
  the stop rate isn't measured only on tasks already known to be hard: roof-deck-design,
  footing-settlement-verification, mv-conveyance-study, shoring-design-verification.
- The Nextcloud tasks were excluded because their image did not build (Collabora HTTP 500).

## Valid trials (`summary.csv`, one folder per task)

| task | picked because | final answer | score | first run | submission |
|---|---|---|---|---|---|
| data-hall-mep-routing-offset | stopped in first run | yes | 0.00 | 0.00 (no answer) | 0.00 |
| fire-test-validation-memo | stopped in first run | **no** | 0.55 | 0.00 (no answer) | 0.60 |
| lv-cable-sizing | stopped in first run | yes | 0.77 | 0.00 (no answer) | 0.89 |
| footing-settlement-verification | random draw | yes | 0.31 | 0.31 | 0.39 |
| mv-conveyance-study | random draw | yes | 0.33 | 0.32 | 0.34 |
| shoring-design-verification | random draw | yes | 0.36 | 0.30 | 0.27 |

Each folder holds `result.json`, `agent/` (trajectory, opencode log, egress log), `verifier/` and
`deliverables/` (including `final_message.md` where the agent wrote one).

## Trials that do not count (`invalid_trials.csv`)

The Vertex AI project hit its spend cap at about 09:25 UTC. Every model call after that got a 403.
- No model response at all: mv-conveyance-study, lv-cable-sizing (first attempt each).
- Cut off mid-run, so their missing final answer comes from the cap, not from the agent:
  - roof-deck-design (26 min, 47 tool calls);
  - division-26-specifications (33 min, 66 tool calls).
- Cancelled before the agent started when the queue was stopped: footing-settlement-verification,
  shoring-design-verification.

The tasks rerun after the cap was raised were mv-conveyance-study, lv-cable-sizing, footing and
shoring. roof-deck-design and division-26-specifications were not rerun.

## Result

- Stops without a final answer, counting only runs that got a model response:

  | | stops | Fisher exact (two-sided) vs submission 0 / 27 |
  |---|---|---|
  | plain, first run | 4 / 25 | p = 0.047 |
  | plain, first run + valid reruns | 5 / 31 | p = 0.055 |

- The stops are not tied to particular tasks. Of the 3 first-run stops rerun validly, only
  fire-test-validation-memo stopped again. lv-cable-sizing and data-hall-mep-routing-offset gave a
  final answer.
- Where both runs of plain opencode answered, the scores repeat closely (footing 0.31/0.31, mv 0.33/0.32,
  shoring 0.36/0.30).
- So the difference to the submission comes mainly from plain opencode sometimes ending without an
  answer. The continue gate addresses exactly that.
- The evidence is borderline (p ≈ 0.05) and the rerun selection is not random for the first group.
  Read it as consistent with the gate's purpose, not as proof.
- Cost of the valid reruns: $12.73. The invalid ones added about $4.80 before the cap.
