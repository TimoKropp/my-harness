import csv
import json
import math
import xml.etree.ElementTree as ET
from datetime import date, timedelta

# Load extracted sheets
with open("/tmp/project/results/extracted_sheets.json") as f:
    sheets_data = json.load(f)

# Load sheet index exports
index_data = {}
for pkg in ["BP-2", "BP-3"]:
    index_data[pkg] = {}
    with open(f"/filesystem/dc_structural__eor_revision__blind/project/index/sheet_index_export_{pkg}.csv") as f:
        for r in csv.DictReader(f):
            r["PLOT_PDF_MB"] = float(r["PLOT_PDF_MB"])
            r["SORT_ORDER"] = int(r["SORT_ORDER"])
            index_data[pkg][r["SHEET_NUMBER"]] = r

# Build view-level reverse reference graph per package
# Edge: target (sheet, view_id) -> list of referencing (sheet, view_id)
def build_ref_graph(pkg):
    rev_edges = {} # (target_sheet, target_view) -> set of (src_sheet, src_view)
    sheet_blocks = {}
    for s in sheets_data[pkg]:
        sid = s["sheet_id"]
        sheet_blocks[sid] = {}
        for db in s["drawing_blocks"]:
            vid = db["view_id"]
            sheet_blocks[sid][vid] = db
            # parse callouts from inner_text_blocks
            # In our extract, callout text appears as e.g. ['A', 'C-501', 'DETA\n1', 'C-301', 'SECT']
            # Wait: let's parse at word/block level cleanly by joining inner_text_blocks with '\n' and regex matching!
            joined = "\n".join(tb["text"] for tb in db["inner_text_blocks"])
            lines = [ln.strip() for ln in joined.splitlines() if ln.strip()]
            for i, ln in enumerate(lines):
                # look for sheet id pattern like A-501, C-301, S-502, etc.
                if ln in index_data[pkg] and i >= 1:
                    target_view = lines[i - 1]
                    rev_edges.setdefault((ln, target_view), set()).add((sid, vid))
    return rev_edges, sheet_blocks

for pkg in ["BP-2", "BP-3"]:
    rev_edges, sheet_blocks = build_ref_graph(pkg)
    print(f"=== {pkg} REVERSE CALLOUT GRAPH ===")
    for k, v in sorted(rev_edges.items()):
        print(f"  {k[0]}({k[1]}) <-- referenced by {sorted(v)}")
