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

Two schemes (config "score.mode"):
  lexicographic  the 5-tuple above, compared part by part. Coarse: most parts
                 are 0/1 or whole judge points, so most rounds tie.
  weighted       (gate, progress): the gate stays a hard first step; above and
                 below it, progress is a continuous weighted mean of
                 checks (with partial credit), agreement (continuous closeness),
                 survived and judge/10. A candidate must beat main's progress by
                 at least "min_gain" to be accepted, so the ratchet ignores noise.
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
  progress: float = 0.0  # weighted scheme only; set by Scheme.finish

  def key(self):
    return (self.gate, round(self.agreement, 2), round(self.survived, 2), round(self.judge, 1),
            round(self.checks, 2))

  def better_than(self, other):
    return self.key() > other.key()

  def as_dict(self):
    return dataclasses.asdict(self)


def close(a, b, rtol):
  return abs(a - b) <= rtol * max(abs(a), abs(b), 1e-12)


def closeness(a, b, rtol):
  """1 for equal values, 0.5 at a relative deviation of rtol, 0.25 at 2*rtol, ..."""
  rel = abs(a - b) / max(abs(a), abs(b), 1e-12)
  return 2.0 ** (-rel / rtol)


def agreement(values, others, rtol, continuous=False):
  """Share of `values` that agree with the median of the same key in `others`.

  `others` are the value dicts of the other gate-passing solutions. Keys no
  other solution reports do not count; with nothing to compare, 0. With
  continuous=True each key counts its closeness instead of 0/1.
  """
  counted = agreed = 0
  for k, v in values.items():
    if not isinstance(v, (int, float)) or isinstance(v, bool):
      continue
    ref = [o[k] for o in others if isinstance(o.get(k), (int, float)) and not isinstance(o.get(k), bool)]
    if not ref:
      continue
    counted += 1
    med = float(statistics.median(ref))
    agreed += closeness(float(v), med, rtol) if continuous else close(float(v), med, rtol)
  return agreed / counted if counted else 0.0


WEIGHT = {1: 3, 2: 2, 3: 1}


def credit(c, partial=False):
  """1 for a passed check, 0 for a failed one; with partial=True a printed SCORE (0..1) counts."""
  sc = c.get("score")
  if partial and isinstance(sc, (int, float)) and not isinstance(sc, bool):
    sc = min(1.0, max(0.0, float(sc)))
    return sc if c.get("ok") is True else min(sc, 0.99)  # a failed check never counts in full
  return 1.0 if c.get("ok") is True else 0.0


def checks_passed(checks, partial=False, importance=None):
  """Importance-weighted share of eval checks passed (P1 x3, P2 x2, P3 x1; 0 without checks)."""
  checks = [c for c in checks or [] if isinstance(c, dict)
            and (importance is None or c.get("importance") == importance)]
  w = [WEIGHT.get(c.get("importance"), 1) for c in checks]
  return sum(wi * credit(c, partial) for wi, c in zip(w, checks)) / sum(w) if checks else 0.0


def survived(results):
  """results: {attack: bool survived} -> share survived (0 without attacks)."""
  return sum(results.values()) / len(results) if results else 0.0


PARTS = ("checks", "agreement", "survived", "judge")


class Scheme:
  """Turns a Score into a comparable key, per config "score" and the switched-on components."""

  def __init__(self, cfg):
    sc = cfg["score"]
    self.mode = sc["mode"]
    self.min_gain = float(sc["min_gain"])
    on = cfg["components"]
    enabled = {"checks": on["checks_tiebreak"], "agreement": on["agreement"],
               "survived": on["critic"], "judge": on["judge"]}
    w = {p: float(sc["weights"].get(p, 0)) for p in PARTS if enabled[p]}
    total = sum(w.values())
    self.weights = {p: v / total for p, v in w.items()} if total > 0 else {}

  @property
  def weighted(self):
    return self.mode == "weighted"

  def progress(self, s):
    parts = {"checks": s.checks, "agreement": s.agreement, "survived": s.survived,
             "judge": s.judge / 10.0}
    return sum(w * parts[p] for p, w in self.weights.items())

  def finish(self, s):
    s.progress = round(self.progress(s), 4) if self.weighted else 0.0
    return s

  def key(self, s):
    if self.weighted:
      return (s.gate, round(s.progress, 3))
    return s.key()

  def better(self, a, b):
    """a beats b: lexicographic key, or (weighted) a higher gate or progress + min_gain."""
    if not self.weighted:
      return a.key() > b.key()
    if a.gate != b.gate:
      return a.gate > b.gate
    return a.progress >= b.progress + self.min_gain
