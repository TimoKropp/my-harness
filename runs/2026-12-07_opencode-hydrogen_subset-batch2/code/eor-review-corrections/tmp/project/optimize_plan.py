import csv
import json
import math
import itertools
from datetime import date, timedelta

with open("/tmp/project/results/extracted_sheets.json") as f:
    sheets_data = json.load(f)

sheet_meta = {}
for pkg in ["BP-2", "BP-3"]:
    sheet_meta[pkg] = {}
    for s in sheets_data[pkg]:
        sheet_meta[pkg][s["sheet_id"]] = s

index_data = {}
for pkg in ["BP-2", "BP-3"]:
    index_data[pkg] = {}
    with open(f"/filesystem/dc_structural__eor_revision__blind/project/index/sheet_index_export_{pkg}.csv") as f:
        for r in csv.DictReader(f):
            r["PLOT_PDF_MB"] = float(r["PLOT_PDF_MB"])
            index_data[pkg][r["SHEET_NUMBER"]] = r

# Build view-level reverse reference graph
def build_rev_graph(pkg):
    rev_edges = {}
    for s in sheets_data[pkg]:
        sid = s["sheet_id"]
        for db in s["drawing_blocks"]:
            vid = db["view_id"]
            joined = "\n".join(tb["text"] for tb in db["inner_text_blocks"])
            lines = [ln.strip() for ln in joined.splitlines() if ln.strip()]
            for i, ln in enumerate(lines):
                if ln in index_data[pkg] and i >= 1:
                    target_view = lines[i - 1]
                    rev_edges.setdefault((ln, target_view), set()).add((sid, vid))
    return rev_edges

def sweep_views(rev_edges, start_views):
    visited = set(start_views)
    stack = list(start_views)
    while stack:
        cur = stack.pop()
        for nxt in rev_edges.get(cur, ()):
            if nxt not in visited:
                visited.add(nxt)
                stack.append(nxt)
    return sorted({s for s, v in visited})

# Markup areas (exact inner_in2 and rect_in2)
import re, pymupdf, glob, os
annot_area_inner = {}
annot_area_rect = {}
for folder in ["bp2_current", "bp3_current"]:
    for p in sorted(glob.glob(f"/filesystem/dc_structural__eor_revision__blind/project/drawings/{folder}/*.pdf")):
        doc = pymupdf.open(p)
        for a in (doc[0].annots() or []):
            aid = a.info.get("id", "")
            if aid.startswith("MK-"):
                r = a.rect
                raw = doc.xref_object(a.xref)
                m = re.search(r"/RD\s*\[([^\]]+)\]", raw)
                rd = [float(x) for x in m.group(1).split()] if m else [0,0,0,0]
                annot_area_rect[aid] = (r.width / 72.0) * (r.height / 72.0)
                annot_area_inner[aid] = ((r.width - rd[0] - rd[2]) / 72.0) * ((r.height - rd[1] - rd[3]) / 72.0)

# Comments classification
bp2_directive = [
    ("EOR-2-001", "MK-2-001", [("S-101", "1")], []),
    ("EOR-2-004", "MK-2-004", [("S-502", "A")], []),
    ("EOR-2-006", "MK-2-006", [("M-101", "1")], []),
    ("EOR-2-009", "MK-2-009", [("C-101", "1")], []),
    ("EOR-2-023", "MK-2-023", [("M-401", "1")], ["M-503"]),
    ("EOR-2-025", "MK-2-025", [("S-101", "1")], ["S-202"]),
]
bp2_pref = [
    ("EOR-2-011", "MK-2-011", [("C-501", "A")]),
    ("EOR-2-013", "MK-2-013", [("E-001", "1")]),
    ("EOR-2-029", "MK-2-029", [("E-101", "1")]),
    ("EOR-2-031", "MK-2-031", [("M-301", "2")]),
]

bp3_directive = [
    ("EOR-3-002", "MK-3-002", [("A-501", "A")], []),
    ("EOR-3-004", "MK-3-004", [("S-501", "A")], []),
    ("EOR-3-006", "MK-3-006", [("A-502", "A")], []),
    ("EOR-3-008", "MK-3-008", [("M-101", "1")], []),
    ("EOR-3-010", "MK-3-010", [("E-501", "A")], []),
    ("EOR-3-014", "MK-3-014", [("A-001", "2")], []),
    ("EOR-3-024", "MK-3-024", [("A-101", "1")], ["A-402"]),
    ("EOR-3-026", "MK-3-026", [("M-101", "1")], ["M-502"]),
]
bp3_pref = [
    ("EOR-3-028", "MK-3-028", [("A-201", "1")]),
    ("EOR-3-030", "MK-3-030", [("S-301", "1")]),
    ("EOR-3-032", "MK-3-032", [("M-301", "1")]),
    ("EOR-3-034", "MK-3-034", [("T-501", "B")]),
]

# Discipline grouping for bundling (cannot break up discipline sets, max 50 MB, max 50 sheets)
def disc_of(sid):
    if sid.startswith("GI") or sid.startswith("G-"):
        return "G"
    return sid.split("-")[0]

def min_bundles(pkg, reissued_sheets, added_sheets):
    by_disc = {}
    for sid in reissued_sheets:
        mb = index_data[pkg][sid]["PLOT_PDF_MB"]
        by_disc.setdefault(disc_of(sid), [0.0, 0, []])
        by_disc[disc_of(sid)][0] += mb
        by_disc[disc_of(sid)][1] += 1
        by_disc[disc_of(sid)][2].append(sid)
    for sid in added_sheets:
        mb = 5.5
        by_disc.setdefault(disc_of(sid), [0.0, 0, []])
        by_disc[disc_of(sid)][0] += mb
        by_disc[disc_of(sid)][1] += 1
        by_disc[disc_of(sid)][2].append(sid)

    items = [(d, v[0], v[1], v[2]) for d, v in sorted(by_disc.items())]
    # Exact min bins via backtracking/DP (<=6 disciplines!)
    best_bins = [None] * (len(items) + 1)
    def backtrack(idx, bins):
        if len(bins) >= len(best_bins):
            return
        if idx == len(items):
            if len(bins) < len(best_bins):
                best_bins[:] = [list(b) for b in bins]
            return
        d, mb, cnt, shs = items[idx]
        for b in bins:
            if b[0] + mb <= 50.0 + 1e-9 and b[1] + cnt <= 50:
                b[0] += mb
                b[1] += cnt
                b[2].append(d)
                backtrack(idx + 1, bins)
                b[0] -= mb
                b[1] -= cnt
                b[2].pop()
        bins.append([mb, cnt, [d]])
        backtrack(idx + 1, bins)
        bins.pop()
    backtrack(0, [])
    return len(best_bins), best_bins, by_disc

def eval_pkg(pkg, issue_state, directive_list, pref_list, pref_choices, overflow_opt, start_date, deadline_date, backcheck_days):
    rev_edges = build_rev_graph(pkg)
    reissued_existing = set(["GI-001"]) # GI-001 Drawing Index always re-issued when sheets are added/replaced
    added = set()
    inc_area = 0.0
    n_nc = 0

    for cid, mref, views, add_sh in directive_list:
        swept = sweep_views(rev_edges, views)
        reissued_existing.update(swept)
        added.update(add_sh)
        inc_area += annot_area_inner[mref]

    for (cid, mref, views), choice in zip(pref_list, pref_choices):
        if choice == "CONCUR":
            swept = sweep_views(rev_edges, views)
            reissued_existing.update(swept)
            inc_area += annot_area_inner[mref]
        else:
            n_nc += 1

    n_bundles, bins, by_disc = min_bundles(pkg, reissued_existing, added)
    n_existing = len(reissued_existing)
    n_added = len(added)
    n_total_sheets = n_existing + n_added

    # Costs
    bundles_usd = n_bundles * 4800
    sheets_usd = n_existing * 1150 + inc_area * 26.0
    added_sheets_usd = n_added * 6400

    if issue_state == "AMENDMENT":
        revision_marks_usd = n_total_sheets * 240
        # Overflow: sheets in reissued_existing with revs == 8
        overflow_sheets = [s for s in reissued_existing if len(sheet_meta[pkg][s]["rev_rows"]) >= 8]
        if overflow_opt == 1:
            overflow_usd = len(overflow_sheets) * 520
        elif overflow_opt == 2:
            overflow_usd = sum(880 for s in overflow_sheets if sheet_meta[pkg][s]["n_drawing_blocks"] >= 3)
        else:
            overflow_usd = 0
    else:
        revision_marks_usd = 0
        overflow_sheets = []
        overflow_usd = 0

    non_concurrence_usd = n_nc * 2400

    prod_days = math.ceil(n_total_sheets / 4.0) + n_bundles * 3 + n_nc * 1
    finish_date = start_date + timedelta(days=prod_days)
    # Wait: check both finish = start + prod_days and start + prod_days - 1
    req_finish = deadline_date - timedelta(days=backcheck_days)
    delay_days = max(0, (finish_date - req_finish).days)
    delay_usd = 2600 * delay_days + 140 * (delay_days ** 2)
    total_usd = bundles_usd + sheets_usd + added_sheets_usd + revision_marks_usd + overflow_usd + non_concurrence_usd + delay_usd
    return {
        "total_usd": total_usd,
        "pref_choices": pref_choices,
        "overflow_opt": overflow_opt,
        "n_existing": n_existing,
        "n_added": n_added,
        "n_total": n_total_sheets,
        "n_bundles": n_bundles,
        "n_nc": n_nc,
        "prod_days": prod_days,
        "finish_date": str(finish_date),
        "req_finish": str(req_finish),
        "delay_days": delay_days,
        "bundles_usd": bundles_usd,
        "sheets_usd": round(sheets_usd, 2),
        "added_sheets_usd": added_sheets_usd,
        "revision_marks_usd": revision_marks_usd,
        "overflow_usd": overflow_usd,
        "non_concurrence_usd": non_concurrence_usd,
        "delay_usd": delay_usd,
        "overflow_sheets": sorted(overflow_sheets),
        "reissued_existing": sorted(reissued_existing),
        "added": sorted(added),
        "bins": bins,
        "inc_area": round(inc_area, 4),
    }

print("=== BP-2 OPTIMIZATION (AMENDMENT, start=2026-08-31, bid_open=2026-09-28, backcheck=15d) ===")
bp2_res = []
for ov in [1, 2]:
    for choices in itertools.product(["CONCUR", "NON_CONCUR"], repeat=4):
        r = eval_pkg("BP-2", "AMENDMENT", bp2_directive, bp2_pref, choices, ov, date(2026,8,31), date(2026,9,28), 15)
        bp2_res.append(r)
bp2_res.sort(key=lambda x: x["total_usd"])
for r in bp2_res[:8]:
    print(f"  ${r['total_usd']:9.2f} | ov={r['overflow_opt']} | nc={r['n_nc']} {r['pref_choices']} | sh={r['n_existing']}+{r['n_added']}={r['n_total']} | bnd={r['n_bundles']} | days={r['prod_days']} fin={r['finish_date']} (req={r['req_finish']}) del={r['delay_days']} (${r['delay_usd']}) | ov$={r['overflow_usd']}")

print("\n=== BP-3 OPTIMIZATION (PRE_ADVERTISEMENT_REISSUE, start=2026-08-31, ad=2026-11-09, backcheck=30d) ===")
bp3_res = []
for choices in itertools.product(["CONCUR", "NON_CONCUR"], repeat=4):
    r = eval_pkg("BP-3", "PRE_ADVERTISEMENT_REISSUE", bp3_directive, bp3_pref, choices, "NONE", date(2026,8,31), date(2026,11,9), 30)
    bp3_res.append(r)
bp3_res.sort(key=lambda x: x["total_usd"])
for r in bp3_res[:8]:
    print(f"  ${r['total_usd']:9.2f} | nc={r['n_nc']} {r['pref_choices']} | sh={r['n_existing']}+{r['n_added']}={r['n_total']} | bnd={r['n_bundles']} | days={r['prod_days']} fin={r['finish_date']} (req={r['req_finish']}) del={r['delay_days']} (${r['delay_usd']})")

print("\n=== BP-3 ALTERNATIVE (AMENDMENT, ad=2026-11-09, bid_open=2026-11-12, backcheck=15d) ===")
r_alt = eval_pkg("BP-3", "AMENDMENT", bp3_directive, bp3_pref, ("CONCUR",)*4, 1, date(2026,11,9), date(2026,11,12), 15)
print(f"  ${r_alt['total_usd']:9.2f} | days={r_alt['prod_days']} fin={r_alt['finish_date']} (req={r_alt['req_finish']}) del={r_alt['delay_days']} (${r_alt['delay_usd']})")
