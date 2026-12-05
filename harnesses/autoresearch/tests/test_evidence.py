"""Evidence quotes are verified against the deliverables' text (no model calls)."""

import json
import os
import pathlib
import subprocess
import sys
import zipfile

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
os.environ.setdefault("MODEL_NAME", "m")

import evidence  # noqa: E402


def make_zip(tmp_path):
  z = tmp_path / "submission.zip"
  with zipfile.ZipFile(z, "w") as f:
    f.writestr("design_basis.md", "# Design basis\nExposure C per ASCE 7-22 Sec. 26.7.\n"
               "Basic wind speed V = 115 mph (Risk Category II).\n")
    f.writestr("notes.txt", "Diaphragm   shear\n  v = 412 plf\n  at grid line A")
  return z


def test_quotes_found_in_zip_members_with_relaxed_whitespace(tmp_path):
  docs = evidence.texts([str(make_zip(tmp_path))])
  assert set(docs) == {"design_basis.md", "notes.txt"}
  out = evidence.verify({
      "R1": [{"file": "design_basis.md", "quote": "Exposure C per ASCE 7-22 Sec. 26.7"}],
      "R2": [{"file": "notes.txt", "quote": "Diaphragm shear v = 412 plf"}],  # other line breaks
      "R3": [{"file": "design_basis.md", "quote": "Exposure D per ASCE 7-16"}],  # not there
      "R4": [{"file": "missing.md", "quote": "Basic wind speed V = 115 mph"}],  # any file
  }, docs)
  assert out["R1"]["verified"] == 1 and out["R2"]["verified"] == 1
  assert out["R3"] == {"verified": 0, "total": 1, "missing": ["Exposure D per ASCE 7-16"]}
  assert out["R4"]["verified"] == 1


def test_cli(tmp_path):
  job = tmp_path / "in.json"
  job.write_text(json.dumps({"files": [str(make_zip(tmp_path))],
                             "evidence": {"R1": [{"file": "notes.txt", "quote": "412 plf"}]}}))
  subprocess.run([sys.executable, str(HERE / "evidence.py"), str(job), str(tmp_path / "out.json")],
                 check=True, capture_output=True)
  assert json.loads((tmp_path / "out.json").read_text())["R1"]["verified"] == 1


def test_scores_without_found_evidence_are_cut(monkeypatch):
  monkeypatch.syspath_prepend(str(HERE))
  sys.modules.pop("serve", None)
  import serve
  rubric = [{"id": "R1", "weight": 1, "kind": "method", "text": "x"},
            {"id": "R2", "weight": 1, "kind": "value", "text": "y"},
            {"id": "R3", "weight": 3, "kind": "check", "text": "z"},
            {"id": "R4", "weight": 1, "kind": "format", "text": "w"}]
  scores = {"R1": 1, "R2": 0.75, "R3": 1, "R4": 0}
  found = {"R1": {"verified": 1, "total": 1}, "R2": {"verified": 0, "total": 2}}
  out, cut = serve.apply_evidence(rubric, scores, found)
  assert out == {"R1": 1, "R2": 0.0, "R3": 1, "R4": 0} and cut == ["R2"]  # checks untouched
