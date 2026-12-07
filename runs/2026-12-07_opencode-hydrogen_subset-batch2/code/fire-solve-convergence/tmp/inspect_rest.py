import openpyxl
import fitz
import docx

for xp in [
    "/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Ops/CFDME-2025-041_budget_tracker.xlsx",
    "/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Contracts/CFDME-2025-041_change_order_log.xlsx",
    "/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Deliverables/CFDME-2025-041_deliverable_manifest.xlsx",
    "/filesystem/Firm/Ops/CFDME_staffing_assignments.xlsx",
    "/filesystem/Firm/HR/Billing/billing_by_engineer_2025.xlsx",
]:
    print(f"\n=== XLSX: {xp} ===")
    wb = openpyxl.load_workbook(xp, data_only=True)
    for sn in wb.sheetnames:
        print(f"Sheet: {sn}")
        ws = wb[sn]
        for row in ws.iter_rows(values_only=True):
            if any(v is not None for v in row):
                print("  ", row)

for pp in [
    "/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Reports/CFDME-2025-041_windload_basis_memo.pdf",
    "/filesystem/Firm/HR/CFDME_Remediation_Procedure_rev2.pdf",
]:
    print(f"\n=== PDF: {pp} ===")
    doc = fitz.open(pp)
    for i, page in enumerate(doc):
        print(f"--- Page {i+1} ---")
        print(page.get_text("text"))

print("\n=== DOCX: WO_draft_CPL_batch4.docx ===")
d = docx.Document("/filesystem/Firm/Ops/Mulshi/WO_draft_CPL_batch4.docx")
for p in d.paragraphs:
    if p.text.strip():
        print(p.text)
for t in d.tables:
    for r in t.rows:
        print(" | ".join(c.text.strip().replace("\n", " / ") for c in r.cells))
