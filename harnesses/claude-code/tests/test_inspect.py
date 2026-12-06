"""The deliverable inspector's warnings, and the finish gate counting them as open items."""

import asyncio
import pathlib
import subprocess
import sys
import zipfile

import pytest

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tests"))
from test_loop import fresh_serve  # noqa: E402
from test_tools import FakeSession  # noqa: E402

INSPECT = HERE / "inspect_deliverables.py"
MD = "# Basis\n\n| item | value |\n| Kzt | 1.19 |\n\n| line | case |\n|---|---|\n| S | W05 |\n"


def inspect(*paths):
  return subprocess.run([sys.executable, str(INSPECT), *map(str, paths)], capture_output=True,
                        text=True).stdout


def test_markdown_table_without_separator(tmp_path):
  (tmp_path / "basis.md").write_text(MD)
  out = inspect(tmp_path / "basis.md")
  assert "table (1 rows, no separator line): | item | value |" in out
  assert "table (1 rows, with separator line): | line | case |" in out
  assert out.count("WARNING: table without the |---| separator") == 1


def test_short_pdf_and_placeholders_inside_a_zip(tmp_path):
  openpyxl = pytest.importorskip("openpyxl")
  pypdf = pytest.importorskip("pypdf")
  wb = openpyxl.Workbook()
  ws = wb.active
  ws.title = "Register"
  ws.append(["document", "clause", "value"])
  ws.append(["Spec", "1.6", "TBD"])
  ws.append(["Spec", None, 3])
  wb.save(tmp_path / "register.xlsx")
  w = pypdf.PdfWriter()
  for _ in range(2):
    w.add_blank_page(612, 792)
  w.write(tmp_path / "calc.pdf")
  with zipfile.ZipFile(tmp_path / "submission.zip", "w") as z:
    for f in ("register.xlsx", "calc.pdf"):
      z.write(tmp_path / f, f)
  out = inspect(tmp_path / "submission.zip")
  assert "WARNING [Register]: 1 blank cell(s)" in out
  assert "WARNING [Register]: 1 placeholder value(s)" in out
  assert "pages: 2" in out and "WARNING: only 2 page(s)" in out


def test_gate_counts_inspector_warnings(tmp_path, monkeypatch):
  serve = fresh_serve(monkeypatch)
  monkeypatch.setattr(serve, "INSPECT", str(INSPECT))
  monkeypatch.setattr(serve, "REQ_FILE", str(tmp_path / "requirements.md"))
  monkeypatch.setattr(serve.T, "SCENARIO_DIR", str(tmp_path / "none"))
  out = tmp_path / "output"
  out.mkdir()
  (out / "basis.md").write_text(MD)
  agent = serve.Agent(FakeSession(tmp_path), "sys", "task", serve.MAIN_TOOLS, None)
  agent.deliv = [str(out)]
  first = asyncio.run(agent.gate())
  assert "Before you finish" in first and "The harness inspected the deliverables" in first
  assert "no separator line" in first
  (tmp_path / "requirements.md").write_text("- [x] basis.md exists | task | listed\n")
  back = asyncio.run(agent.gate())  # checklist all ticked, but the inspector still warns
  assert "- [ ] Deliverables: table without the |---| separator" in back
  (out / "basis.md").write_text(MD.replace("| item | value |\n", "| item | value |\n|---|---|\n"))
  assert asyncio.run(agent.gate()) is None
