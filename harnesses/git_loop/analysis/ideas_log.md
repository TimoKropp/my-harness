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
