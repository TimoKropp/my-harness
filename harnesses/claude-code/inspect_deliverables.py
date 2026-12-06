"""Shows the shape of deliverables, the way a strict parser sees them (runs in the task container).

Usage: python3 inspect_deliverables.py PATH [PATH ...]

For each file (zip archives are opened and each member shown): type and size; pdf: pages,
page size in points and inches, the first lines of each page; xlsx: every sheet with its
header row, number of data rows and the first data row; csv: header and row count; md/txt:
headings and every table's header row with its row count; docx: headings; dxf: layers with
entity counts and text count. A library that is missing is reported, not fatal.

WARNING lines flag what strict readers commonly reject: a PDF too short to show the work (fewer
than SHORT_PDF_PAGES pages), blank or placeholder cells (TBD, N/A, TODO, ...) in data rows, and
markdown tables without the separator line under the header.
"""

import csv
import io
import os
import re
import sys
import tempfile
import zipfile

SHORT_PDF_PAGES = 4
PLACEHOLDERS = {"tbd", "n/a", "na", "todo", "tba", "?", "xxx", "placeholder", "-", "--", "none"}


def pdf(path):
  try:
    import pypdf
  except ImportError:
    return ["pypdf missing"]
  r = pypdf.PdfReader(path)
  out = [f"pages: {len(r.pages)}"]
  if len(r.pages) < SHORT_PDF_PAGES:
    out.append(f"WARNING: only {len(r.pages)} page(s): a calculation package or report must show "
               "the work (inputs, method, equations, intermediate and final values) for every "
               "required section; a summary this short is often rejected as incomplete")
  for n, page in enumerate(r.pages[:40], 1):
    box = page.mediabox
    w, h = float(box.width), float(box.height)
    lines = [l.strip() for l in (page.extract_text() or "").splitlines() if l.strip()][:3]
    out.append(f"  p{n}: {w:.0f}x{h:.0f} pt ({w / 72:.2f}x{h / 72:.2f} in) | "
               + " / ".join(l[:60] for l in lines))
  return out


def xlsx(path):
  try:
    import openpyxl
  except ImportError:
    return ["openpyxl missing"]
  wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
  out = [f"sheets: {wb.sheetnames}"]
  for ws in wb.worksheets:
    rows = [r for r in ws.iter_rows(values_only=True) if any(v is not None for v in r)]
    if not rows:
      out.append(f"  [{ws.title}] empty")
      continue
    out.append(f"  [{ws.title}] header: {list(rows[0])}")
    out.append(f"  [{ws.title}] data rows: {len(rows) - 1}; first: {list(rows[1]) if len(rows) > 1 else None}")
    width = len(rows[0])
    empty = sum(1 for r in rows[1:] for v in list(r)[:width] if v is None or str(v).strip() == "")
    holders = sum(1 for r in rows[1:] for v in r
                  if isinstance(v, str) and v.strip().lower() in PLACEHOLDERS)
    if empty:
      out.append(f"  WARNING [{ws.title}]: {empty} blank cell(s) in data rows")
    if holders:
      out.append(f"  WARNING [{ws.title}]: {holders} placeholder value(s) (TBD, N/A, ...)")
  return out


def table_text(text):
  out = [f"heading: {l.strip()}" for l in text.splitlines() if re.match(r"\s*#{1,6} ", l)]
  lines = text.splitlines()
  n = 0
  while n < len(lines):
    if not lines[n].strip().startswith("|"):
      n += 1
      continue
    block = []
    while n < len(lines) and lines[n].strip().startswith("|"):
      block.append(lines[n].strip())
      n += 1
    sep = len(block) > 1 and re.match(r"\|?\s*:?-{3,}", block[1]) is not None
    rows = len(block) - (2 if sep else 1)
    out.append(f"table ({rows} rows, {'with' if sep else 'no'} separator line): {block[0]}"
               + (f" | first row: {block[2 if sep else 1]}" if rows > 0 else ""))
    if not sep and len(block) > 1:
      out.append("WARNING: table without the |---| separator line under its header: markdown "
                 "readers do not parse it as a table")
  return out


def csvfile(path):
  rows = list(csv.reader(io.StringIO(open(path, encoding="utf-8", errors="replace").read())))
  return [f"header: {rows[0] if rows else None}", f"data rows: {max(0, len(rows) - 1)}"]


def docx(path):
  try:
    import docx as d
  except ImportError:
    return ["python-docx missing"]
  doc = d.Document(path)
  out = [f"{p.style.name}: {p.text[:80]}" for p in doc.paragraphs if p.style.name.startswith("Heading")]
  out.append(f"tables: {len(doc.tables)}")
  return out


def dxf(path):
  try:
    import ezdxf
  except ImportError:
    return ["ezdxf missing"]
  doc = ezdxf.readfile(path)
  counts = {}
  texts = 0
  for e in doc.modelspace():
    counts[e.dxf.layer] = counts.get(e.dxf.layer, 0) + 1
    texts += e.dxftype() in ("TEXT", "MTEXT")
  return [f"layers with entities: {counts}", f"texts: {texts}"]


HANDLERS = {".pdf": pdf, ".xlsx": xlsx, ".xlsm": xlsx, ".csv": csvfile, ".docx": docx,
            ".dxf": dxf, ".md": lambda p: table_text(open(p, errors="replace").read()),
            ".txt": lambda p: table_text(open(p, errors="replace").read())}


def show(path, name=None, depth=0):
  name = name or path
  pad = "  " * depth
  print(f"{pad}== {name} ({os.path.getsize(path)} bytes)")
  ext = os.path.splitext(name)[1].lower()
  if ext == ".zip" or (ext not in HANDLERS and zipfile.is_zipfile(path) and ext not in (
      ".xlsx", ".xlsm", ".docx")):
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as tmp:
      members = [m for m in z.namelist() if not m.endswith("/")]
      print(f"{pad}members: {members}")
      for m in members:
        target = z.extract(m, tmp)
        show(target, m, depth + 1)
    return
  handler = HANDLERS.get(ext)
  if handler is None:
    print(f"{pad}(no structure view for {ext or 'this type'})")
    return
  try:
    for line in handler(path):
      print(f"{pad}{line}")
  except Exception as exc:  # noqa: BLE001 - a broken file is a finding, not a crash
    print(f"{pad}could not open: {type(exc).__name__}: {exc}")


def main():
  if len(sys.argv) < 2:
    print(__doc__)
    return 1
  for p in sys.argv[1:]:
    if not os.path.exists(p):
      print(f"== {p}: does not exist")
    else:
      show(p)
  return 0


if __name__ == "__main__":
  sys.exit(main())
