"""The lexicographic score tuple and its parts.

  1. gate      1 if eval.py passes, 0 if it fails, -1 for "no solution yet"
  2. agreement share of the solution's key values that agree (within rtol)
               with the median of the other gate-passing solutions
  3. survived  share of the Critic's attacks the solution survives
  4. judge     LLM judge score 0..10 on a fixed rubric
  5. checks    share of eval.py checks passed: only a tie-break (with gate 1
               all checks normally pass); it ranks candidates that all fail
               the gate, which otherwise tie at (0, 0, 0, 0)

A part whose component is switched off is 0 for every solution, so it never
decides a comparison. Parts are rounded before comparing, so noise below the
rounding does not count as an improvement.
"""

import dataclasses
import statistics


@dataclasses.dataclass
class Score:
  gate: int = -1
  agreement: float = 0.0
  survived: float = 0.0
  judge: float = 0.0
  checks: float = 0.0

  def key(self):
    return (self.gate, round(self.agreement, 2), round(self.survived, 2), round(self.judge, 1),
            round(self.checks, 2))

  def better_than(self, other):
    return self.key() > other.key()

  def as_dict(self):
    return dataclasses.asdict(self)


def close(a, b, rtol):
  return abs(a - b) <= rtol * max(abs(a), abs(b), 1e-12)


def agreement(values, others, rtol):
  """Share of `values` that agree with the median of the same key in `others`.

  `others` are the value dicts of the other gate-passing solutions. Keys no
  other solution reports do not count; with nothing to compare, 0.
  """
  counted = agreed = 0
  for k, v in values.items():
    if not isinstance(v, (int, float)) or isinstance(v, bool):
      continue
    ref = [o[k] for o in others if isinstance(o.get(k), (int, float)) and not isinstance(o.get(k), bool)]
    if not ref:
      continue
    counted += 1
    agreed += close(float(v), float(statistics.median(ref)), rtol)
  return agreed / counted if counted else 0.0


WEIGHT = {1: 3, 2: 2, 3: 1}


def checks_passed(checks):
  """Importance-weighted share of eval checks passed (P1 x3, P2 x2, P3 x1; 0 without checks)."""
  checks = [c for c in checks or [] if isinstance(c, dict)]
  w = [WEIGHT.get(c.get("importance"), 1) for c in checks]
  return sum(wi for wi, c in zip(w, checks) if c.get("ok") is True) / sum(w) if checks else 0.0


def survived(results):
  """results: {attack: bool survived} -> share survived (0 without attacks)."""
  return sum(results.values()) / len(results) if results else 0.0
