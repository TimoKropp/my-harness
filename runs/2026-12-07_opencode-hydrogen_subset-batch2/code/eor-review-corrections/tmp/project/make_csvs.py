"""Generate the four CSV deliverables from /tmp/project/results/plan.json."""
import csv
import json
import os

import params

OUT_DIR = "/tmp/project/results/deliverables"


def write_csv(filename, columns, rows):
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, filename)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in columns})
    return path


def make_all_csvs():
    with open("/tmp/project/results/plan.json") as f:
        plan = json.load(f)

    with open("/tmp/project/results/extracted_sheets.json") as f:
        sheets_data = json.load(f)
    sheet_meta = {
        pkg: {s["sheet_id"]: s for s in sheets_data[pkg]}
        for pkg in ("BP-2", "BP-3")
    }

    # 1. disposition_register.csv
    disp_cols = [
        "PACKAGE", "COMMENT_ID", "AUTHOR", "SIGNIFICANCE", "VALIDITY", "VOID_REASON",
        "RESPONSE", "RESOLUTION", "PRIMARY_SHEET", "PRIMARY_VIEW", "CHANGE_KIND",
        "SHEETS_CHANGED", "SHEETS_IMPACTED", "CLOSURE",
    ]
    disp_rows = []
    for c in plan["comments"]:
        disp_rows.append({
            "PACKAGE": c["pkg"],
            "COMMENT_ID": c["comment_id"],
            "AUTHOR": c["author"],
            "SIGNIFICANCE": c["significance"],
            "VALIDITY": c["validity"],
            "VOID_REASON": c["void_reason"],
            "RESPONSE": c["response"],
            "RESOLUTION": c["resolution"],
            "PRIMARY_SHEET": c["PRIMARY_SHEET"] if "PRIMARY_SHEET" in c else c["primary_sheet"],
            "PRIMARY_VIEW": c["primary_view"],
            "CHANGE_KIND": c["change_kind"],
            "SHEETS_CHANGED": ";".join(c["sheets_changed"]),
            "SHEETS_IMPACTED": ";".join(c["sheets_impacted"]),
            "CLOSURE": c["closure"],
        })
    write_csv("disposition_register.csv", disp_cols, disp_rows)

    # 2. sheet_index.csv
    idx_cols = [
        "PACKAGE", "INDEX_ORDER", "SHEET_NUMBER", "SHEET_NAME",
        "CURRENT_REVISION", "ISSUE_ACTION", "IN_THIS_ISSUE",
    ]
    idx_rows = []
    for pkg in ("BP-2", "BP-3"):
        for r in plan["sheet_indices"][pkg]:
            idx_rows.append({
                "PACKAGE": r["PACKAGE"],
                "INDEX_ORDER": r["INDEX_ORDER"],
                "SHEET_NUMBER": r["SHEET_NUMBER"],
                "SHEET_NAME": r["SHEET_NAME"],
                "CURRENT_REVISION": r["CURRENT_REVISION"],
                "ISSUE_ACTION": r["ISSUE_ACTION"],
                "IN_THIS_ISSUE": r["IN_THIS_ISSUE"],
            })
    write_csv("sheet_index.csv", idx_cols, idx_rows)

    # 3. revision_log.csv
    rev_cols = [
        "PACKAGE", "SHEET_NUMBER", "MARK", "DESCRIPTION",
        "DATE", "ROW_POSITION", "OVERFLOW_OPTION",
    ]
    rev_rows = []
    for pkg in ("BP-2", "BP-3"):
        p = plan["packages"][pkg]
        idx_map = {r["SHEET_NUMBER"]: r for r in plan["sheet_indices"][pkg]}
        # Order sheets in package index order
        issued_sheets = [r["SHEET_NUMBER"] for r in plan["sheet_indices"][pkg] if r["IN_THIS_ISSUE"] == "YES"]
        for sid in issued_sheets:
            if p["issue_state"] == "AMENDMENT":
                n_prior = len(sheet_meta[pkg][sid]["rev_rows"]) if sid in sheet_meta[pkg] else 0
                row_pos = n_prior + 1  # Option 2 spills directly above row 8 -> row 9
                rev_rows.append({
                    "PACKAGE": pkg,
                    "SHEET_NUMBER": sid,
                    "MARK": str(int(p["change_number"])),
                    "DESCRIPTION": f"REVISED IN ACCORDANCE WITH AMDT {p['change_number']}",
                    "DATE": "SEP 2026",
                    "ROW_POSITION": row_pos,
                    "OVERFLOW_OPTION": p["overflow_option"],
                })
            else:
                rev_rows.append({
                    "PACKAGE": pkg,
                    "SHEET_NUMBER": sid,
                    "MARK": "",
                    "DESCRIPTION": "NO REVISION ENTRY - PRE-ADVERTISEMENT REISSUE",
                    "DATE": "",
                    "ROW_POSITION": "",
                    "OVERFLOW_OPTION": "NONE",
                })
    write_csv("revision_log.csv", rev_cols, rev_rows)

    # 4. issue_plan.csv
    iss_cols = [
        "PACKAGE", "BUNDLE_ID", "BUNDLE_FILE", "SHEET_NUMBER",
        "DISCIPLINE_DESIGNATOR", "PLOT_PDF_MB", "BUNDLE_SEQ",
    ]
    iss_rows = []
    for pkg in ("BP-2", "BP-3"):
        p = plan["packages"][pkg]
        idx_map = {r["SHEET_NUMBER"]: r for r in plan["sheet_indices"][pkg]}
        n_bnd = p["n_bundles"]
        for b in p["bundles"]:
            bid = b["bundle_id"]
            if p["issue_state"] == "AMENDMENT":
                bfile = f"{params.WORK_ORDER}Amend{p['change_number']}dwg{bid}of{n_bnd}.pdf"
            else:
                bfile = f"{params.WORK_ORDER}dwg{bid}of{n_bnd}.pdf"
            # Order sheets inside bundle per Table 2-3 index order
            b_sh_sorted = sorted(b["sheets"], key=lambda t: idx_map[t[0]]["INDEX_ORDER"])
            for seq, (sid, mb) in enumerate(b_sh_sorted, start=1):
                iss_rows.append({
                    "PACKAGE": pkg,
                    "BUNDLE_ID": bid,
                    "BUNDLE_FILE": bfile,
                    "SHEET_NUMBER": sid,
                    "DISCIPLINE_DESIGNATOR": idx_map[sid]["DISCIPLINE_DESIGNATOR"],
                    "PLOT_PDF_MB": f"{mb:.1f}",
                    "BUNDLE_SEQ": seq,
                })
    write_csv("issue_plan.csv", iss_cols, iss_rows)
    print("Generated 4 CSVs in", OUT_DIR)


if __name__ == "__main__":
    make_all_csvs()
