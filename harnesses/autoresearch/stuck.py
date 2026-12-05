"""Stuck detection over the last tool calls.

Each step is (tool name, arguments, first 200 characters of the result).
Stuck: the same step STUCK_REPEATS times in a row (A,A,A), or two steps
alternating with no new information (A,B,A,B for STUCK_REPEATS=3, i.e.
2*(STUCK_REPEATS-1) steps). The first detection nudges the model; a second
one within WRAP_WITHIN steps tells it to wrap up.
"""

import json
import os

STUCK_REPEATS = int(os.environ.get("STUCK_REPEATS", "3"))
WRAP_WITHIN = 10
NUDGE = ("You are repeating the same step without progress. Stop, explain in one sentence why it "
         "fails, then try a clearly different approach.")
WRAP = ("You are still repeating steps without progress. Stop now and reply with your best "
        "answer so far.")


class StuckDetector:
  def __init__(self, repeats=STUCK_REPEATS):
    self.repeats = max(2, repeats)
    self.steps = []
    self.count = 0  # tool calls seen
    self.last_hit = None  # self.count at the last detection

  def add(self, name, args, result):
    """Records one tool call; returns the pattern if the calls are stuck, else None."""
    self.count += 1
    self.steps.append((name, json.dumps(args, sort_keys=True, default=str), str(result)[:200]))
    self.steps = self.steps[-2 * self.repeats:]
    pattern = self.pattern()
    if pattern:
      self.steps.clear()  # the next detection needs fresh evidence
    return pattern

  def pattern(self):
    s, n = self.steps, self.repeats
    if len(s) >= n and len(set(s[-n:])) == 1:
      return f"{s[-1][0]} repeated {n}x with the same result"
    k = 2 * (n - 1)
    if len(s) >= k:
      a, b = s[-k], s[-k + 1]
      if a != b and all(x == (a, b)[i % 2] for i, x in enumerate(s[-k:])):
        return f"{a[0]} and {b[0]} alternating {n - 1}x with the same results"
    return None

  def message(self):
    """What to tell the model now: NUDGE, or WRAP if it was stuck within WRAP_WITHIN steps."""
    wrap = self.last_hit is not None and self.count - self.last_hit <= WRAP_WITHIN
    self.last_hit = self.count
    return WRAP if wrap else NUDGE
