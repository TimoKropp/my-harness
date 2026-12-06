"""Claude Code's tool semantics against a local fake task container (no model calls)."""

import asyncio
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import tools as T  # noqa: E402


class FakeSession:
  def __init__(self, workdir, instruction="task", limit=3600):
    self.workdir = str(workdir)
    self.instruction = instruction
    self.final_message = ""
    self.deadline = time.monotonic() + limit
    self.logs, self.usages = [], []

  def time_left(self):
    return self.deadline - time.monotonic()

  async def exec(self, command, timeout_sec=120):
    r = subprocess.run(["bash", "-c", command], cwd=self.workdir, capture_output=True, text=True,
                       timeout=timeout_sec)
    return {"exit_code": r.returncode, "output": r.stdout + r.stderr}

  async def read_file(self, path):
    import taskbridge
    try:
      return pathlib.Path(path).read_bytes()
    except OSError as exc:
      raise taskbridge.TaskError(str(exc)) from exc

  async def write_file(self, path, data, append=False):
    p = pathlib.Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = data.encode() if isinstance(data, str) else data
    p.write_bytes(data)
    return len(data)

  async def log(self, text):
    self.logs.append(text)

  async def usage(self, *a):
    self.usages.append(a)


def run(coro):
  return asyncio.run(coro)


def make(tmp_path):
  (tmp_path / "specs").mkdir()
  (tmp_path / "specs" / "wind.md").write_text("Basic wind speed V = 115 mph\nExposure C\n")
  (tmp_path / "specs" / "notes.txt").write_text("\n".join(f"line {i}" for i in range(1, 3001)))
  return T.Tools(FakeSession(tmp_path))


def test_bash_keeps_its_working_directory(tmp_path):
  t = make(tmp_path)
  out = run(t.Bash("cd specs && pwd"))
  assert out.startswith("exit code 0") and out.rstrip().endswith("/specs")
  assert "wind.md" in run(t.Bash("ls"))  # still in specs
  assert run(t.Bash("exit 3")).startswith("exit code 3")
  assert len(run(t.Bash("python3 -c 'print(\"x\" * 50000)'"))) < 31_000  # truncated


def test_read_numbers_lines_and_pages(tmp_path):
  t = make(tmp_path)
  out = run(t.Read("specs/wind.md"))
  assert out.splitlines()[0] == "     1\tBasic wind speed V = 115 mph"
  big = run(t.Read("specs/notes.txt"))
  assert big.splitlines()[-1].startswith("[... 1000 more lines; Read again with offset=2001]")
  part = run(t.Read("specs/notes.txt", offset=2999, limit=5))
  assert part.splitlines() == ["  2999\tline 2999", "  3000\tline 3000"]
  assert "does not exist" in run(t.Read("nope.txt"))


def test_write_and_edit_need_a_fresh_read(tmp_path):
  t = make(tmp_path)
  assert "has not been read yet" in run(t.Write("specs/wind.md", "x"))
  assert "has not been read yet" in run(t.Edit("specs/wind.md", "115", "120"))
  assert run(t.Write("out/new.md", "a\nb\n")).startswith("Created")  # new file: no Read needed
  run(t.Read("specs/wind.md"))
  out = run(t.Edit("specs/wind.md", "115 mph", "120 mph"))
  assert "Edited" in out and "     1\tBasic wind speed V = 120 mph" in out
  assert "not found" in run(t.Edit("specs/wind.md", "999", "1"))
  time.sleep(1.1)
  (tmp_path / "specs" / "wind.md").write_text("changed by someone else\n")
  assert "modified since read" in run(t.Edit("specs/wind.md", "changed", "x"))


def test_edit_uniqueness_and_replace_all(tmp_path):
  t = make(tmp_path)
  (tmp_path / "a.txt").write_text("x = 1\nx = 1\n")
  run(t.Read("a.txt"))
  assert "Found 2 matches" in run(t.Edit("a.txt", "x = 1", "x = 2"))
  run(t.Edit("a.txt", "x = 1", "x = 2", replace_all=True))
  assert (tmp_path / "a.txt").read_text() == "x = 2\nx = 2\n"


def test_glob_grep_and_todos(tmp_path):
  t = make(tmp_path)
  files = run(t.Glob("**/*.md"))
  assert files.splitlines() == [str(tmp_path / "specs" / "wind.md")]
  assert run(t.Glob("**/*.xyz")) == "No files found"
  assert run(t.Grep("Exposure")).strip() == str(tmp_path / "specs" / "wind.md")
  content = run(t.Grep("exposure", output_mode="content", **{"-i": True}))
  assert "2:Exposure C" in content
  assert run(t.Grep("nothing-like-this")) == "No matches found"
  run(t.TodoWrite([{"content": "Read inputs", "status": "completed"},
                   {"content": "Compute loads", "status": "in_progress"}, {"bad": 1}]))
  assert t.todo_text() == "1. [x] Read inputs\n2. [~] Compute loads"


def test_unknown_tool_and_bad_args(tmp_path):
  t = make(tmp_path)
  assert "No such tool" in run(t.run("Delete", {}))
  assert "Invalid arguments" in run(t.run("Read", {"path": "x"}))
  args, err = T.parse_args({"arguments": "[1, 2]"})
  assert args is None and "not a JSON object" in err


def test_multiline_bash_is_saved_as_a_script(tmp_path, monkeypatch):
  monkeypatch.setattr(T, "SCRIPT_DIR", str(tmp_path / "scripts"))
  monkeypatch.setattr(T, "SCRIPTS", [])
  t = make(tmp_path)
  out = run(t.Bash("echo one"))
  assert "saved as" not in out and not T.SCRIPTS
  cmd = "python3 - <<'EOF'\n# wall reactions per scenario\nx = 2\ny = 3\nprint(x * y)\nEOF"
  out = run(t.Bash(cmd))
  path = str(tmp_path / "scripts" / "001.sh")
  assert "6" in out and f"[command saved as {path}; rerun it with: bash {path}]" in out
  assert T.SCRIPTS == [[path, "wall reactions per scenario", 0]]
  assert run(t.Bash(f"bash {path}")).startswith("exit code 0\n6")  # reruns as saved
  assert T.scripts_text() == f"{path} (exit 0): wall reactions per scenario"
  assert T.script_title('python3 -c "\nimport json\nrows = load()\n"') == "rows = load()"
