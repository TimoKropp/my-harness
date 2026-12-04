# Ideas log (git-loop)

Ideas for later versions, with the observation that led to them. Nothing here
is implemented unless marked.

- **Hold-out tests for eval.py.** eval.py is written by the same model family as
  the solution; a shared misreading of the task passes the gate. Idea: a second,
  independent Spec instance writes a few hidden checks the Workers never see.
- **Independence for agreement.** After iteration 1 the Workers start from main,
  so their values are not independent. Idea: keep one Worker per iteration that
  starts from an empty solution/ (fresh-start candidate).
- **Attack validation.** An attack that fails on every solution may be wrong
  itself. Idea: drop attacks that no gate-passing solution survives after two
  iterations, and log them.
- **Judge variance.** The judge decides only on ties of the first three parts but
  is a single sample. Idea: two samples, keep the minimum, cost permitting.
- **Learning across tasks** is out of scope for this version (no state outside
  the workspace).

## Iterative, importance-ranked spec and evals (user note, 2026-12-04) — implemented (specbook.py), except reuse across tasks

Observation: in run 2 the Spec role ran out of time before writing anything
(failure journal, 2026-12-04, spec phase), and in run 1 the Eval role left a
constant-false eval.py. Both write one big file at the end of the step.

Idea (from the user):
- Write specs and evals **iteratively and early**: the Spec role first writes a
  minimal spec and saves it immediately, then adds to it in small steps.
- Every spec item and every eval check carries an **importance label** (rank).
  The minimal spec is sorted by importance first; each new item is inserted into
  the list at its importance rank, so the list stays sorted.
- The sorted list doubles as a **runbook**: it orders the work (Workers fix the
  most important failed checks first, the checks tie-break can weight by
  importance) and can be reused as a template for later tasks of the same kind.
  Reuse across tasks is outside this version's scope (no state outside the
  workspace), so that part needs a decision on what may carry over.

Possible shape: spec.md items as `- [P1] <requirement> (check: <name>)`, eval.py
checks with `"importance": 1..3`, the controller re-sorts and commits after each
write; a step that times out still leaves the items written so far.

## 2026-12-04: finer score steps (implemented, not yet run)

Observation (runs 1–3): the lexicographic tuple moves in few, large steps (gate 0/1, whole
judge points, agreement and survived 0 all run), so most rounds tie and the internal score
says little about progress. Implemented: weighted scheme (gate, progress) with SCORE partial
credit, continuous agreement, half-point judge with criteria, min_gain against noise, and
`try` events for progress inside a worker step. Open: whether progress correlates with the
official grade better than the tuple; needs runs with both modes (`score.mode`).
