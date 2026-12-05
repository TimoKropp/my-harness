"""The serve-side git repository: `main` is the ratchet (the best state so far).

Adapted from git_loop/gitws.py: no global config, no hooks, no remotes, and the
repository must not lie inside another git repository.
"""

import os
import pathlib
import subprocess
import tempfile

GIT_OPTS = ("-c", "user.name=autoresearch", "-c", "user.email=autoresearch@localhost",
            "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false",
            "-c", "core.hooksPath=/dev/null", "-c", "init.defaultBranch=main")
DROP = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_COMMON_DIR")


class GitError(RuntimeError):
  pass


def inside_git_repo(path):
  p = pathlib.Path(path).resolve()
  return next((d for d in (p, *p.parents) if (d / ".git").exists()), None)


def default_root():
  """AR_WORK_ROOT, else $HOME/autoresearch, else a temp folder (never inside a repo)."""
  for cand in (os.environ.get("AR_WORK_ROOT"),
               str(pathlib.Path(os.environ.get("HOME", "/tmp")) / "autoresearch")):
    if not cand:
      continue
    p = pathlib.Path(cand).expanduser()
    try:
      p.mkdir(parents=True, exist_ok=True)
    except OSError:
      continue
    if os.access(p, os.W_OK) and inside_git_repo(p) is None:
      return p.resolve()
  return pathlib.Path(tempfile.mkdtemp(prefix="autoresearch-"))


class Workspace:
  def __init__(self, path):
    self.path = pathlib.Path(path)
    if inside_git_repo(self.path.parent) is not None:
      raise GitError(f"{self.path} lies inside a git repository; refused")
    self.env = {k: v for k, v in os.environ.items() if k not in DROP}
    self.env.update(GIT_CEILING_DIRECTORIES=str(self.path.parent), GIT_CONFIG_NOSYSTEM="1",
                    GIT_CONFIG_GLOBAL="/dev/null", GIT_TERMINAL_PROMPT="0")

  def git(self, *args, check=True, binary=False):
    r = subprocess.run(["git", "-C", str(self.path), *GIT_OPTS, *args], env=self.env,
                       capture_output=True, text=not binary)
    if check and r.returncode != 0:
      err = r.stderr if not binary else r.stderr.decode(errors="replace")
      raise GitError(f"git {' '.join(args)}: {err.strip()}")
    return r

  def out(self, *args):
    return self.git(*args).stdout.strip()

  def init(self, files):
    self.path.mkdir(parents=True)
    self.git("init", "-q", "-b", "main")
    self.write(files)
    return self.commit("init: task and templates")

  def write(self, files):
    for rel, content in files.items():
      p = self.path / rel
      p.parent.mkdir(parents=True, exist_ok=True)
      p.write_bytes(content if isinstance(content, bytes) else content.encode())

  def remove_except(self, prefix, keep):
    """Deletes files under `prefix` whose relative path is not in `keep`."""
    base = self.path / prefix
    if base.is_dir():
      for p in base.rglob("*"):
        if p.is_file() and p.relative_to(self.path).as_posix() not in keep:
          p.unlink()

  def commit(self, message):
    """Commits everything; returns HEAD (unchanged if there was nothing to commit)."""
    self.git("add", "-A")
    if self.git("diff", "--cached", "--quiet", check=False).returncode != 0:
      self.git("commit", "-q", "-m", message)
    return self.out("rev-parse", "HEAD")

  def tag(self, name, ref="HEAD"):
    self.git("tag", "-f", name, ref)

  def update_ref(self, name, sha):
    self.git("update-ref", name, sha)

  def reset_hard(self, ref):
    self.git("reset", "-q", "--hard", ref)
    self.git("clean", "-q", "-fd")

  def read(self, path, ref="HEAD"):
    r = self.git("show", f"{ref}:{path}", check=False, binary=True)
    return r.stdout if r.returncode == 0 else None

  def files(self, ref="HEAD", prefix=""):
    args = ["ls-tree", "-r", "--name-only", ref] + ([prefix] if prefix else [])
    return [l for l in self.out(*args).splitlines() if l]

  def diff(self, *args):
    return self.git("diff", *args, check=False).stdout
