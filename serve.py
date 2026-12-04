"""lab-v1: Labor-Harness (Planner -> Scientists -> Integrator -> Verifier) with a
unit and code register as gate. The logic lives in lab/; prompts in lab/prompts.py."""

import taskbridge
from lab.lab import solve

if __name__ == "__main__":
  taskbridge.run(solve)
