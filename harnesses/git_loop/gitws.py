"""The task workspace: a git repository whose `main` is the ratchet.

Rules this module enforces:
  - the work root must not lie inside a git repository (checked upwards)
  - every git call sets GIT_CEILING_DIRECTORIES to the work root and runs as
    `git -C <dir>`; no global or system config, no hooks, no prompts
  - workspaces never have remotes (checked before every merge and bundle)
  - candidates live in worktrees outside the workspace folder
"""

import os
import pathlib
import subprocess

GIT_ENV_DROP = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_COMMON_DIR")
GIT_OPTS = ("-c", "user.name=git-loop", "-c", "user.email=git-loop@localhost",
            "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false",
            "-c", "core.hooksPath=/dev/null", "-c", "init.defaultBranch=main",
            "-c", "advice.detachedHead=false")


class GitError(RuntimeError):
  pass


def inside_git_repo(path):
  """The first folder from `path` upwards that holds .git, or None."""
  p = pathlib.Path(path).resolve()
  for d in (p, *p.parents):
    if (d / ".git").exists():
      return d
  return None


def prepare_root(root):
  root = pathlib.Path(root).expanduser()
  root.mkdir(parents=True, exist_ok=True)
  repo = inside_git_repo(root)
  if repo is not None:
    raise GitError(f"work root {root} lies inside the git repository {repo}; refused")
  return root.resolve()


def default_root(env=None):
  """GITLOOP_WORK_ROOT, else /srv/ple-runs if writable, else $HOME/gitloop.

  In the evaluation the serve container's root is read-only, so the fallback
  to $HOME applies there.
  """
  env = os.environ if env is None else env
  if env.get("GITLOOP_WORK_ROOT"):
    return pathlib.Path(env["GITLOOP_WORK_ROOT"])
  srv = pathlib.Path("/srv/ple-runs")
  if srv.is_dir() and os.access(srv, os.W_OK):
    return srv
  return pathlib.Path(env.get("HOME", "/tmp")) / "gitloop"


def default_artifact_dir(env=None):
  env = os.environ if env is None else env
  if env.get("GITLOOP_ARTIFACT_DIR"):
    return pathlib.Path(env["GITLOOP_ARTIFACT_DIR"])
  srv = pathlib.Path("/srv/ple-artifacts")
  if srv.is_dir() and os.access(srv, os.W_OK):
    return srv
  return pathlib.Path(env.get("HOME", "/tmp")) / "gitloop-artifacts"


class Workspace:
  """<root>/<run_id>/ws is the repository, <root>/<run_id>/wt/* its worktrees."""

  def __init__(self, root, run_id):
    self.root = prepare_root(root)
    self.base = self.root / run_id
    self.path = self.base / "ws"
    self.wt_dir = self.base / "wt"
    self.env = {k: v for k, v in os.environ.items() if k not in GIT_ENV_DROP}
    self.env.update(GIT_CEILING_DIRECTORIES=str(self.root), GIT_CONFIG_NOSYSTEM="1",
                    GIT_CONFIG_GLOBAL="/dev/null", GIT_TERMINAL_PROMPT="0")

  # -- plumbing ---------------------------------------------------------------
  def git(self, *args, cwd=None, check=True):
    cmd = ["git", "-C", str(cwd or self.path), *GIT_OPTS, *args]
    r = subprocess.run(cmd, env=self.env, capture_output=True, text=True)
    if check and r.returncode != 0:
      raise GitError(f"git {' '.join(args)}: {r.stderr.strip() or r.stdout.strip()}")
    return r

  def out(self, *args, cwd=None):
    return self.git(*args, cwd=cwd).stdout.strip()

  def assert_no_remotes(self):
    remotes = self.out("remote")
    if remotes:
      raise GitError(f"workspace has remotes ({remotes}); refused")

  # -- setup ------------------------------------------------------------------
  def init(self, files):
    if self.path.exists():
      raise GitError(f"{self.path} exists already")
    self.path.mkdir(parents=True)
    self.wt_dir.mkdir()
    self.git("init", "-q", "-b", "main")
    self.write_files(self.path, files)
    self.commit(self.path, "init: task")
    self.assert_no_remotes()

  @staticmethod
  def write_files(where, files):
    for rel, content in files.items():
      p = pathlib.Path(where) / rel
      p.parent.mkdir(parents=True, exist_ok=True)
      p.write_bytes(content if isinstance(content, bytes) else content.encode())

  def commit(self, where, message):
    """Commits everything in `where`; returns the new HEAD or None if nothing changed."""
    self.git("add", "-A", cwd=where)
    if self.git("diff", "--cached", "--quiet", cwd=where, check=False).returncode == 0:
      return None
    self.git("commit", "-q", "-m", message, cwd=where)
    return self.head(where)

  def head(self, where=None, ref="HEAD"):
    return self.out("rev-parse", ref, cwd=where)

  def tag(self, name, ref="main"):
    self.git("tag", "-f", name, ref)

  # -- candidates -------------------------------------------------------------
  def worktree_add(self, name, ref="main"):
    path = self.wt_dir / name
    self.git("worktree", "add", "-q", "--detach", str(path), ref)
    return path

  def worktree_remove(self, path):
    self.git("worktree", "remove", "--force", str(path), check=False)

  def changed_files(self, a, b):
    return [l for l in self.out("diff", "--name-only", a, b).splitlines() if l]

  def unchanged(self, a, b, paths):
    """True if `paths` are the same in a and b (git diff --quiet a b -- paths)."""
    return self.git("diff", "--quiet", a, b, "--", *paths, check=False).returncode == 0

  def merge_ff(self, sha):
    self.assert_no_remotes()
    self.git("merge", "-q", "--ff-only", sha)
    return self.head()

  def keep_attempt(self, n, sha):
    self.git("update-ref", f"refs/attempts/{n}", sha)

  def files(self, ref="main", prefix=""):
    args = ["ls-tree", "-r", "--name-only", ref] + ([prefix] if prefix else [])
    return [l for l in self.out(*args).splitlines() if l]

  def read(self, path, ref="main"):
    r = self.git("show", f"{ref}:{path}", check=False)
    return r.stdout if r.returncode == 0 else None

  def bundle(self, dest):
    self.assert_no_remotes()
    dest = pathlib.Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    self.git("bundle", "create", "-q", str(dest), "--all")
    return dest
