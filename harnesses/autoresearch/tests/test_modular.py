"""Modular calculations (calc_runner) and the read rules (access), without model calls."""

import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import access  # noqa: E402
import calc_runner  # noqa: E402


def block(ref, depends, code, extra=""):
  return f"## {ref}: {ref.lower()}\ndepends: {depends}\n{extra}```python\n{code}\n```\n"


def setup_rd(tmp_path, text):
  rd = tmp_path / "rd"
  (rd / "lib").mkdir(parents=True)
  (rd / "calculations.md").write_text(text)
  return rd


def run(rd, refs=None):
  return calc_runner.run((rd / "calculations.md").read_text(), str(rd), rd=str(rd), refs=refs)


def status(data):
  return {r: ("cached" if c["cached"] else c["status"]) for r, c in data["calcs"].items()}


def test_cache_reuses_unchanged_blocks_and_reruns_dependents(tmp_path):
  text = (block("C1", "-", 'result = {"a": 2}') + block("C2", "C1", 'result = {"b": R["C1"]["a"] * 3}')
          + block("C3", "-", 'result = {"c": 1}'))
  rd = setup_rd(tmp_path, text)
  assert status(run(rd)) == {"C1": "ok", "C2": "ok", "C3": "ok"}
  assert json.loads((rd / "intermediate" / "C2.json").read_text())["result"] == {"b": 6}
  assert status(run(rd)) == {"C1": "cached", "C2": "cached", "C3": "cached"}
  # change C1: C1 and its dependent C2 run again, C3 stays cached
  (rd / "calculations.md").write_text(text.replace('"a": 2', '"a": 5'))
  data = run(rd)
  assert status(data) == {"C1": "ok", "C2": "ok", "C3": "cached"}
  assert data["calcs"]["C2"]["result"] == {"b": 15}
  # refs force a block and its dependents
  assert status(run(rd, refs=["C1"])) == {"C1": "ok", "C2": "ok", "C3": "cached"}
  assert status(run(rd, refs=["C3"])) == {"C1": "cached", "C2": "cached", "C3": "ok"}


def test_lib_helpers_are_importable_and_invalidate_the_cache(tmp_path):
  rd = setup_rd(tmp_path, block("C1", "-", 'from helpers import f\nresult = {"x": f(2)}'))
  (rd / "lib" / "helpers.py").write_text("def f(x):\n  return x + 1\n")
  assert run(rd)["calcs"]["C1"]["result"] == {"x": 3}
  (rd / "lib" / "helpers.py").write_text("def f(x):\n  return x * 10\n")
  data = run(rd)
  assert not data["calcs"]["C1"]["cached"] and data["calcs"]["C1"]["result"] == {"x": 20}


def test_isolation_timeout_crash_and_line_limit(tmp_path):
  big = "\n".join(f"v{i} = {i}" for i in range(calc_runner.MAX_LINES + 1)) + "\nresult = {}"
  text = (block("C1", "-", "import time\ntime.sleep(5)\nresult = {}", extra="timeout: 1\n")
          + block("C2", "C1", 'result = {"never": 1}')
          + block("C3", "-", "import os\nos._exit(3)")
          + block("C4", "-", big)
          + block("C5", "-", 'print("hello")\nresult = {"ok": True}'))
  data = run(setup_rd(tmp_path, text))
  c = data["calcs"]
  assert c["C1"]["status"] == "error" and "timed out after 1 s" in c["C1"]["error"]
  assert c["C2"]["status"] == "skipped"
  assert c["C3"]["status"] == "error" and "crashed" in c["C3"]["error"]
  assert c["C4"]["status"] == "error" and "split it" in c["C4"]["error"]
  assert c["C5"]["result"] == {"ok": True} and "hello" in c["C5"]["stdout"]


def test_deliverable_block_reruns_when_its_file_is_missing(tmp_path):
  out = tmp_path / "answer.txt"
  rd = setup_rd(tmp_path, block("C1", "-", f'open({str(out)!r}, "w").write("42")\n'
                                            f'result = {{"files": [{str(out)!r}]}}'))
  run(rd)
  assert run(rd)["calcs"]["C1"]["cached"]
  out.unlink()
  assert not run(rd)["calcs"]["C1"]["cached"] and out.read_text() == "42"


def test_cli_with_refs(tmp_path):
  rd = setup_rd(tmp_path, block("C1", "-", 'result = {"a": 1}'))
  cmd = [sys.executable, str(HERE / "calc_runner.py"), str(rd / "calculations.md"),
         str(rd / "calc_results.json"), str(tmp_path)]
  assert "1/1 calculations ok (0 cached)" in subprocess.run(cmd, capture_output=True, text=True).stdout
  assert "(1 cached)" in subprocess.run(cmd, capture_output=True, text=True).stdout
  assert "(0 cached)" in subprocess.run(cmd + ["C1"], capture_output=True, text=True).stdout


# -- access ------------------------------------------------------------------------
W, RD = "/proj", "/tmp/autoresearch"
FILES = [f"{W}/specs/wind.pdf", f"{W}/drawings/plan.dxf", f"{W}/README.md"]


def acc():
  return access.Access(W, RD, FILES, allowed_dirs=[f"{W}/output"])


def test_folder_listings_of_the_project_are_refused():
  a = acc()
  for cmd in ("ls", "ls -la", f"find {W} -name '*.pdf'", "tree .", f"du -sh {W}/specs",
              "python3 -c \"import os; print(list(os.walk('.')))\"", "ls -R / | head"):
    assert a.bash(cmd), cmd
  for cmd in ("ls output", f"ls -la {W}/output/", f"find {RD}/lib -name '*.py'", "ls /usr/lib",
              f"cd {RD} && python3 calc_runner.py calculations.md x.json {W}", "echo hi"):
    assert a.bash(cmd) is None, cmd


def test_project_files_need_a_decision():
  a = acc()
  assert a.read(f"{W}/specs/wind.pdf") and a.read("specs/wind.pdf")
  assert a.bash(f"python3 {RD}/extract.py {W}/specs/wind.pdf | head")
  assert a.read(f"{W}/output/x.txt") is None and a.read(f"{RD}/calculations.md") is None
  a.decide("open wind.pdf for the gust factor table")
  assert a.read(f"{W}/specs/wind.pdf") is None
  assert a.bash(f"python3 {RD}/extract.py {W}/specs/wind.pdf | head") is None
  assert "plan.dxf" in a.bash(f"head {W}/drawings/plan.dxf")
  a.decide(f"also {W}/drawings/plan.dxf: diaphragm geometry")
  assert a.read(f"{W}/drawings/plan.dxf") is None
  a.new_iteration()  # every iteration decides again
  assert a.read(f"{W}/specs/wind.pdf")


def test_no_standalone_scripts():
  a = acc()
  assert a.script(f"{W}/output/build.py") and a.script(f"{RD}/generate.py")
  assert a.script(f"{RD}/lib/helpers.py") is None and a.script(f"{W}/output/a.md") is None
  assert a.bash(f"cat > {RD}/solve.py <<'EOF'\nprint(1)\nEOF")
  assert a.bash(f"cat > {RD}/lib/geo.py <<'EOF'\nX = 1\nEOF") is None


def test_python_files_are_not_run_directly():
  a = acc()
  for cmd in (f"python3 {RD}/lib/solve.py", f"cd {RD}/lib && python3 gen.py > out.txt",
              "python3 -u lib/full_analysis.py", f"python {W}/output/build.py", "python3 -m solve_a2"):
    assert a.bash(cmd), cmd
  for cmd in (f"cd {RD} && python3 calc_runner.py calculations.md x.json {W}",
              f"python3 {RD}/extract.py {W}/output/a.pdf", "python3 -c 'import math; print(1)'",
              "python3 -m json.tool x.json", "python3 -m pip list"):
    assert a.bash(cmd) is None, cmd


def test_line_limit_is_configurable(tmp_path):
  code = "\n".join(f"v{i} = {i}" for i in range(250)) + "\nresult = {'n': 250}"
  rd = setup_rd(tmp_path, block("C1", "-", code))
  assert run(rd)["calcs"]["C1"]["status"] == "ok"  # 251 lines fit the default of 300
  cmd = [sys.executable, str(HERE / "calc_runner.py"), str(rd / "calculations.md"),
         str(rd / "calc_results.json"), str(tmp_path), "C1"]
  out = subprocess.run(cmd, capture_output=True, text=True, env={"CALC_MAX_LINES": "100"}).stdout
  assert "251 code lines (max 100)" in out


def test_results_without_numbers_or_files_are_flagged(tmp_path):
  text = (block("C1", "-", 'result = {"status": "done"}') + block("C2", "-", 'result = {"q_kpa": 1.2}')
          + block("C3", "-", 'result = {"files": ["/tmp/x.txt"], "ok": True}'))
  data = run(setup_rd(tmp_path, text))
  flagged = [p for p in data["problems"] if "no verifiable result" in p]
  assert len(flagged) == 1 and flagged[0].startswith("C1 ")
  assert data["calcs"]["C1"]["status"] == "ok"  # flagged, still run
