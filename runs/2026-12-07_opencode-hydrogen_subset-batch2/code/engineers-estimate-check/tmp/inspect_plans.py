import pymupdf, os

pdf_path = '/filesystem/Design-Drafting/Phase 3/DSR_Ph3_Improvement_Plans_C1-C9.pdf'
doc = pymupdf.open(pdf_path)
print("Total pages:", len(doc))
for i, page in enumerate(doc):
    print(f"\n================ PAGE {i+1} ================")
    print(page.get_text("text"))
