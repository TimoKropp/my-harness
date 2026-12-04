# Failure journal (git-loop)

One entry per observed failure: date, run/cell, what happened, evidence
(metrics event or file), cause if known, follow-up. Unknown = n/a, not guessed.

| Date | Cell | Phase | What happened | Evidence | Cause | Follow-up |
|---|---|---|---|---|---|---|
| 2026-12-04 | tests (fake) | loop | Shell syntax: `VAR=x for ...` is not valid bash; attacks never ran (survived = 0 for all) | test_full_loop: survived 0.0 instead of 0.5 | env prefix before a compound command | `export` in `TaskBox.env`; attack exit code taken before the pipe |
| 2026-12-04 | smoke-wind default s1 | eval | The Eval role left a scratch eval.py (prints spec.md headings, then a constant `{"gate": false, "checks": []}`). It passed validation (valid JSON, gate false on empty output), so no candidate could ever pass the gate: iterations 1–2 all scored (0, 0, 0, 0) | workspace eval.py (9 lines), no tests/; candidate events | validation too weak: a constant false gate looks like a correct one on an empty folder | `eval_works` now also requires $OUT_DIR in eval.py, every deliverable's file name, and at least one failed check on the empty folder; else the Spec role retries, then the default gate (test_constant_false_eval_falls_back_to_default_gate) |
| 2026-12-04 | smoke-wind default s1 | loop | Workers used all 40 turns, 33 of them on bash exploration of the task files; run.py stayed a 13-line stub | tool counts per label; worker replies describe inputs only | worker re-discovers what spec.md already lists; turn limit hits before coding | fixed after OK: spec.md is in the Worker's message, the prompt asks for a first run.py within 10 turns, worker_max_turns 40 → 60 |
| 2026-12-04 | smoke-wind default s1 | loop | With gate 0 for every candidate the tuple ties at (0, 0, 0, 0); ties are discarded, so the loop has no gradient below the gate | candidate events iteration 2 | judge and attacks only count with gate 1 | fixed after OK: 5th tuple part `checks` (share of eval checks passed), tie-break only |
