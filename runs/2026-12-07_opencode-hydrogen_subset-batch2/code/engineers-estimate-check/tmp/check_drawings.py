import pymupdf
doc = pymupdf.open('/filesystem/Design-Drafting/Phase 3/DSR_Ph3_Improvement_Plans_C1-C9.pdf')
for pno in range(10, 19):
    p = doc[pno]
    drws = p.get_drawings()
    print(f"Page {pno+1}: {len(drws)} drawings, text len={len(p.get_text())}")
