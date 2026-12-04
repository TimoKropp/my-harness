# Failure journal (git-loop)

One entry per observed failure: date, run/cell, what happened, evidence
(metrics event or file), cause if known, follow-up. Unknown = n/a, not guessed.

| Date | Cell | Phase | What happened | Evidence | Cause | Follow-up |
|---|---|---|---|---|---|---|
| 2026-12-04 | tests (fake) | loop | Shell syntax: `VAR=x for ...` is not valid bash; attacks never ran (survived = 0 for all) | test_full_loop: survived 0.0 instead of 0.5 | env prefix before a compound command | `export` in `TaskBox.env`; attack exit code taken before the pipe |
