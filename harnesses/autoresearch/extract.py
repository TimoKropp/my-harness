"""Turns one project file into readable text (runs in the task container).

Usage: python3 extract.py PATH

Prints the text: tables cell by cell (xlsx), page text (pdf), layers, entity
counts and every text (dxf), entity counts and named elements with their
properties (ifc), header and point statistics (ply), paragraphs (docx),
the raw text otherwise. Every handler falls back to the raw bytes as text when
its library is missing. The first line names the method used.
"""

import collections
import re
import subprocess
import sys
import zipfile


def raw(path):
  data = open(path, "rb").read()
  text = data.decode("utf-8", "replace")
  if text.count("�") > len(text) / 20:  # binary
    out = subprocess.run(["file", "-b", path], capture_output=True, text=True).stdout.strip()
    strings = re.findall(rb"[\x20-\x7e]{6,}", data)
    return f"binary file ({out or 'unknown type'}); printable strings:\n" + "\n".join(
        s.decode() for s in strings)
  return text


def xlsx(path):
  import openpyxl
  wb = openpyxl.load_workbook(path, data_only=False)
  out = []
  for ws in wb.worksheets:
    out.append(f"## sheet {ws.title} ({ws.max_row} rows x {ws.max_column} cols)")
    for row in ws.iter_rows():
      cells = [f"{c.coordinate}={c.value}" for c in row if c.value not in (None, "")]
      if cells:
        out.append("  ".join(cells))
  return "\n".join(out)


def pdf(path):
  try:
    import pypdf
    reader = pypdf.PdfReader(path)
    return "\n".join(f"## page {i + 1}\n{p.extract_text() or ''}" for i, p in enumerate(reader.pages))
  except ImportError:
    pass
  try:
    import pdfplumber
    with pdfplumber.open(path) as doc:
      return "\n".join(f"## page {i + 1}\n{p.extract_text() or ''}" for i, p in enumerate(doc.pages))
  except ImportError:
    pass
  r = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True)
  if r.returncode == 0 and r.stdout.strip():
    return r.stdout
  raise ImportError("no pdf reader")


def docx(path):
  with zipfile.ZipFile(path) as z:
    xml = z.read("word/document.xml").decode("utf-8", "replace")
  paras = re.findall(r"<w:p[ >].*?</w:p>", xml, re.S)
  lines = ["".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, re.S)) for p in paras]
  return "\n".join(l for l in lines if l.strip())


def dxf(path):
  import ezdxf
  doc = ezdxf.readfile(path)
  msp = doc.modelspace()
  counts = collections.Counter(e.dxftype() for e in msp)
  out = [f"layers: {', '.join(l.dxf.name for l in doc.layers)}",
         f"entities: {dict(counts)}",
         f"blocks: {', '.join(b.name for b in doc.blocks if not b.name.startswith('*'))}"]
  for e in msp:
    t = e.dxftype()
    if t in ("TEXT", "MTEXT", "ATTRIB"):
      txt = e.plain_text() if t == "MTEXT" else e.dxf.text
      p = e.dxf.insert
      out.append(f"{t} [{e.dxf.layer}] ({p[0]:.2f},{p[1]:.2f}): {txt}")
    elif t == "INSERT":
      p = e.dxf.insert
      attrs = "; ".join(f"{a.dxf.tag}={a.dxf.text}" for a in e.attribs)
      out.append(f"INSERT {e.dxf.name} [{e.dxf.layer}] ({p[0]:.2f},{p[1]:.2f}) {attrs}")
    elif t == "LINE":
      s, d = e.dxf.start, e.dxf.end
      out.append(f"LINE [{e.dxf.layer}] ({s[0]:.2f},{s[1]:.2f})-({d[0]:.2f},{d[1]:.2f})")
    elif t == "LWPOLYLINE":
      pts = " ".join(f"({x:.2f},{y:.2f})" for x, y, *_ in e.get_points())
      out.append(f"LWPOLYLINE [{e.dxf.layer}] closed={e.closed} {pts}")
    elif t in ("CIRCLE", "ARC"):
      c = e.dxf.center
      out.append(f"{t} [{e.dxf.layer}] c=({c[0]:.2f},{c[1]:.2f}) r={e.dxf.radius:.2f}")
    elif t == "DIMENSION":
      out.append(f"DIMENSION [{e.dxf.layer}] {e.dxf.get('text', '')} {e.get_measurement()}")
  return "\n".join(out)


def ifc(path):
  import ifcopenshell
  import ifcopenshell.util.element as util
  model = ifcopenshell.open(path)
  counts = collections.Counter(e.is_a() for e in model)
  out = [f"schema {model.schema}", f"entity counts: {dict(counts.most_common(40))}"]
  for e in model.by_type("IfcProduct"):
    psets = util.get_psets(e)
    props = "; ".join(f"{ps}: " + ", ".join(f"{k}={v}" for k, v in d.items() if k != "id")
                      for ps, d in psets.items())
    out.append(f"{e.is_a()} #{e.id()} name={e.Name!r} type={getattr(e, 'ObjectType', None)!r} {props}")
  return "\n".join(out)


def ply(path):
  with open(path, "rb") as f:
    data = f.read()
  head, _, body = data.partition(b"end_header")
  header = head.decode("ascii", "replace")
  out = [header.strip()]
  if "format ascii" in header:
    rows = [l.split() for l in body.decode("ascii", "replace").splitlines() if l.strip()]
    nums = [[float(x) for x in r[:3]] for r in rows if len(r) >= 3]
    if nums:
      for i, axis in enumerate("xyz"):
        vals = [n[i] for n in nums]
        out.append(f"{axis}: min {min(vals):.3f} max {max(vals):.3f} mean {sum(vals) / len(vals):.3f}")
      out.append(f"{len(nums)} points; first rows:")
      out += [" ".join(r) for r in rows[:10]]
  return "\n".join(out)


HANDLERS = {".xlsx": xlsx, ".xlsm": xlsx, ".pdf": pdf, ".docx": docx, ".dxf": dxf,
            ".ifc": ifc, ".ply": ply}


def text_of(path):
  """(method line, text) for one file; falls back to the raw text."""
  ext = ("." + path.rsplit(".", 1)[-1].lower()) if "." in path.rsplit("/", 1)[-1] else ""
  handler = HANDLERS.get(ext)
  if handler:
    try:
      return f"[extracted with {handler.__name__}]", handler(path)
    except Exception as exc:  # noqa: BLE001  fall back to raw text
      return f"[{handler.__name__} failed: {type(exc).__name__}: {exc}; raw text follows]", raw(path)
  return "[raw text]", raw(path)


def main():
  how, text = text_of(sys.argv[1])
  print(how)
  print(text)


if __name__ == "__main__":
  main()
