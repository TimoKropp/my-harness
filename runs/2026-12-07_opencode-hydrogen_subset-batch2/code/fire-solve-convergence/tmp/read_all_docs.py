import fitz
import docx
import openpyxl
import os

def dump_pdf(path):
    print(f"\n==================== PDF: {path} ====================")
    doc = fitz.open(path)
    for i, page in enumerate(doc):
        print(f"--- Page {i+1} ---")
        print(page.get_text("text"))

def dump_docx(path):
    print(f"\n==================== DOCX: {path} ====================")
    doc = docx.Document(path)
    for p in doc.paragraphs:
        if p.text.strip():
            print(f"[{p.style.name}] {p.text}")
    for ti, table in enumerate(doc.tables):
        print(f"--- Table {ti+1} ---")
        for row in table.rows:
            print(" | ".join(c.text.strip().replace("\n", " / ") for c in row.cells))

pdfs = [
    "/filesystem/Firm/Standards/CFDME_Modeling_Standards_Fire_rev4.pdf",
    "/filesystem/Firm/Standards/CFDME_Standards_Digest_rev1.pdf",
    "/filesystem/Firm/Standards/CFDME_Units_SOP_rev2.pdf",
    "/filesystem/Firm/QA/CFDME_QA_Verification_Standard_rev3.pdf",
    "/filesystem/Firm/QA/CFDME_Validation_Procedure_rev2.pdf",
    "/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Contracts/CFDME-2025-041_SOW_signed_20251008.pdf",
]

docxs = [
    "/filesystem/Firm/QA/Reviews/CFDME-2025-041_peer_review_checklist.docx",
    "/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Reports/CFDME-2025-041_scoping_memo_20251008.docx",
    "/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Reports/CFDME-2025-041_interim_summary_draft.docx",
    "/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Reports/CFDME-2025-041_Phase1_report_revB.docx",
]

for p in pdfs:
    if os.path.exists(p):
        dump_pdf(p)
for d in docxs:
    if os.path.exists(d):
        dump_docx(d)
