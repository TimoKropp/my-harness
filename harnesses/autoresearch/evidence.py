"""Verifies the evaluator's evidence quotes against the deliverables (runs in the task container).

Usage: python3 evidence.py IN.json OUT.json

IN:  {"files": ["/abs/deliverable", ...],
      "evidence": {"R4": [{"file": "design_basis.md", "quote": "Exposure C per ..."}, ...]}}
OUT: {"R4": {"verified": 1, "total": 2, "missing": ["quote that was not found"]}}

Every deliverable is turned into text with extract.py; a zip is unpacked and each member
is extracted. `file` may be an absolute path, a file name or a zip member name; if it
matches nothing, the quote is searched in all deliverables. A quote counts as found if its
normalized text (lower case, whitespace and most punctuation collapsed) is a substring of
the file's normalized text, or if at least 90 % of its words of 3+ characters appear in one
window of the file's words (tables and PDFs break lines differently than the evaluator
quotes them).
"""

import json
import os
import re
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extract  # noqa: E402

WORD = re.compile(r"[a-z0-9][a-z0-9.\-/]*[a-z0-9]|[a-z0-9]")


def norm(text):
  return " ".join(WORD.findall((text or "").lower()))


def texts(files):
  """{name: normalized text} for every deliverable and every zip member."""
  out = {}
  tmp = tempfile.mkdtemp(prefix="evidence-")
  for path in files:
    if not os.path.isfile(path):
      continue
    if path.lower().endswith(".zip"):
      try:
        with zipfile.ZipFile(path) as z:
          for n, member in enumerate(z.namelist()):
            if member.endswith("/"):
              continue
            dest = os.path.join(tmp, str(n), os.path.basename(member))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
              f.write(z.read(member))
            out[member] = norm(extract.text_of(dest)[1])
      except zipfile.BadZipFile:
        out[path] = norm(extract.raw(path))
      continue
    out[path] = norm(extract.text_of(path)[1])
  return out


def found(quote, text, share=0.9):
  q = norm(quote)
  if not q:
    return False
  if q in text:
    return True
  words = [w for w in q.split() if len(w) >= 3]
  if len(words) < 3:
    return False
  hay = text.split()
  span = int(len(words) * 3) + 10  # the quoted words, spread over a table row or two
  need = share * len(words)
  for i in range(0, max(1, len(hay) - len(words) + 1)):
    window = set(hay[i:i + span])
    if sum(w in window for w in words) >= need:
      return True
  return False


def pick(name, docs):
  """The documents a quote's `file` refers to (all of them if it matches none)."""
  name = (name or "").strip()
  if name in docs:
    return [docs[name]]
  base = os.path.basename(name)
  hits = [t for k, t in docs.items() if base and os.path.basename(k) == base]
  return hits or list(docs.values())


def verify(evidence, docs):
  out = {}
  for rid, quotes in (evidence or {}).items():
    if isinstance(quotes, dict):
      quotes = [quotes]
    if not isinstance(quotes, list):
      quotes = []
    ok, missing = 0, []
    for q in quotes:
      if not isinstance(q, dict) or not isinstance(q.get("quote"), str):
        continue
      if any(found(q["quote"], t) for t in pick(q.get("file"), docs)):
        ok += 1
      else:
        missing.append(q["quote"][:200])
    out[rid] = {"verified": ok, "total": ok + len(missing), "missing": missing[:5]}
  return out


def main():
  src, dest = sys.argv[1:3]
  with open(src, encoding="utf-8") as f:
    job = json.load(f)
  result = verify(job.get("evidence", {}), texts(job.get("files", [])))
  with open(dest, "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False)
  print(json.dumps({k: f"{v['verified']}/{v['total']}" for k, v in result.items()}))


if __name__ == "__main__":
  main()
