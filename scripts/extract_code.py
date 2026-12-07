#!/usr/bin/env python3
"""Rebuilds the code files a run archived (HARNESS_CODE_ARCHIVE=1) from its agent log.

Usage: extract_code.py RUN_DIR_OR_AGENT_LOG [OUT_DIR]   (a run with several tasks: one OUT_DIR/<task>/ each)

Reads the `harness: code: {...}` lines of the agent log (<run>/attempt*/jobs/dev/
<task>__*/agent/<name>.txt), writes every file's final text under OUT_DIR
(default <run>/code) at its task-container path, and OUT_DIR/manifest.json with
each file's version history ([t_sec, tool, bytes, lines, added, removed]) and
the archive summary.
"""
import glob
import json
import os
import sys

PREFIX = "harness: code: "


def logs(src: str) -> list[str]:
  if os.path.isfile(src):
    return [src]
  found = sorted(glob.glob(os.path.join(src, "attempt*/jobs/dev/*/agent/*.txt")))
  return [f for f in found if not f.endswith(("serve.log", "egress.log"))]


def main() -> None:
  src = sys.argv[1]
  out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
      src if os.path.isdir(src) else os.path.dirname(src), "code")
  found = logs(src)
  if len(found) == 1:
    extract(found[0], out)
    return
  for log in found:  # one folder per task: <out>/<task>/
    task = os.path.basename(os.path.dirname(os.path.dirname(log))).split("__")[0]
    extract(log, os.path.join(out, task))


def extract(log: str, out: str) -> None:
  files, summary = {}, None
  if True:
    with open(log, encoding="utf-8") as f:
      for line in f:
        if not line.startswith(PREFIX):
          continue
        rec = json.loads(line[len(PREFIX):])
        if "summary" in rec:
          summary = rec["summary"]
          continue
        e = files.setdefault(rec["path"], {"parts": {}, "history": None})
        if "history" in rec:
          e["history"] = rec["history"]
        if "text" in rec:
          e["parts"][rec["part"]] = rec["text"]
          e["n"] = rec["parts"]
        else:
          e["skipped"] = rec.get("skipped")
  manifest = {"summary": summary, "files": {}}
  for path, e in sorted(files.items()):
    complete = bool(e["parts"]) and len(e["parts"]) == e.get("n")
    if complete:
      dst = os.path.join(out, path.lstrip("/"))
      os.makedirs(os.path.dirname(dst), exist_ok=True)
      with open(dst, "w", encoding="utf-8") as f:
        f.write("".join(e["parts"][i] for i in sorted(e["parts"])))
    manifest["files"][path] = {"history": e["history"], "complete": complete,
                               **({"skipped": e["skipped"]} if e.get("skipped") else {})}
  os.makedirs(out, exist_ok=True)
  with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=1)
  print(f"{len(files)} files -> {out} (summary: {summary})")


if __name__ == "__main__":
  main()
