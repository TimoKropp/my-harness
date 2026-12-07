import docx
import openpyxl
import pandas as pd
import fitz

print("=== SCOPING MEMO FULL ===")
doc = docx.Document("/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Reports/CFDME-2025-041_scoping_memo_20251008.docx")
for p in doc.paragraphs:
    if p.text.strip():
        print(f"[{p.style.name}] {p.text}")
for ti, t in enumerate(doc.tables):
    print(f"--- Table {ti+1} ---")
    for r in t.rows:
        print(" | ".join(c.text.strip().replace("\n", " / ") for c in r.cells))

print("\n=== DOCX HEADERS/FOOTERS/STYLES INSPECTION ===")
for path in [
    "/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Reports/CFDME-2025-041_scoping_memo_20251008.docx",
    "/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Reports/CFDME-2025-041_Phase1_report_revB.docx",
    "/filesystem/Firm/QA/Reviews/CFDME-2025-041_peer_review_checklist.docx",
]:
    print(f"\n--- {path} ---")
    d = docx.Document(path)
    for si, s in enumerate(d.sections):
        print(f"Section {si}: page_w={s.page_width.inches:.2f}, page_h={s.page_height.inches:.2f}, margins=({s.top_margin.inches:.2f}, {s.bottom_margin.inches:.2f}, {s.left_margin.inches:.2f}, {s.right_margin.inches:.2f})")
        hdr = " / ".join(p.text.strip() for p in s.header.paragraphs if p.text.strip())
        ftr = " / ".join(p.text.strip() for p in s.footer.paragraphs if p.text.strip())
        print(f"  Header paras: {hdr}")
        for t in s.header.tables:
            for r in t.rows:
                print("  Header table:", " | ".join(c.text.strip().replace("\n", " / ") for c in r.cells))
        print(f"  Footer paras: {ftr}")
        for t in s.footer.tables:
            for r in t.rows:
                print("  Footer table:", " | ".join(c.text.strip().replace("\n", " / ") for c in r.cells))

print("\n=== HPC CSV ===")
df = pd.read_csv("/filesystem/Firm/Ops/HPC/cluster_job_accounting_2025Q3.csv")
print(df.to_string())

print("\n=== BUDGET & CO & MANIFEST & STAFFING XLSX ===")
for xp in [
    "/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Ops/CFDME-2025-041_budget_tracker.xlsx",
    "/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Contracts/CFDME-2025-041_change_order_log.xlsx",
    "/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Deliverables/CFDME-2025-041_deliverable_manifest.xlsx",
    "/filesystem/Firm/Ops/CFDME_staffing_assignments.xlsx",
]:
    print(f"\n--- {xp} ---")
    wb = openpyxl.load_workbook(xp, data_only=True)
    for sn in wb.sheetnames:
        print(f"Sheet: {sn}")
        ws = wb[sn]
        for row in ws.iter_rows(values_only=True):
            if any(v is not None for v in row):
                print("  ", row)
