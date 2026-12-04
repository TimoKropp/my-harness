"""Entry point of the git-loop approach: `python harnesses/git_loop/serve.py`.

Uses the repository's taskbridge.py (serve protocol). Configuration comes from
GITLOOP_CONFIG / GITLOOP_SET (see config.py); the model from MODEL_NAME.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import taskbridge  # noqa: E402

from harnesses.git_loop.controller import GitLoop  # noqa: E402


async def solve(session):
  return await GitLoop(session).solve()


if __name__ == "__main__":
  taskbridge.run(solve)
