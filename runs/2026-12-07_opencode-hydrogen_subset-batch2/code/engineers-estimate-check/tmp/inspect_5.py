import pymupdf, openpyxl

doc = pymupdf.open('/filesystem/Design-Drafting/Phase 3/DSR_Ph3_Improvement_Plans_C1-C9.pdf')
for i, p in enumerate(doc):
    imgs = p.get_images()
    drws = p.get_drawings()
    if imgs or len(drws) > 5:
        print(f"Page {i+1}: {len(imgs)} images, {len(drws)} drawings")

for path in [
    '/filesystem/Reports-Studies/DSR_Ph3_Detention_Calc_prelim.xlsx',
    '/filesystem/Reports-Studies/DSR_Ph3_Hydrology_Worksheet.xlsx',
]:
    print(f"\n=== {path} ===")
    wb = openpyxl.load_workbook(path, data_only=True)
    for name in wb.sheetnames:
        print(f"--- {name} ---")
        ws = wb[name]
        for r in range(1, min(ws.max_row+1, 80)):
            vals = [f"{c}:{repr(ws.cell(r,c).value)}" for c in range(1, ws.max_column+1) if ws.cell(r,c).value is not None]
            if vals:
                print(f"R{r:02d}: " + " | ".join(vals))

print("\n=== DSR_Ph2_SIA_and_Bond.pdf (first 5 pages) ===")
doc2 = pymupdf.open('/filesystem/Tenders-Contracts/DSR_Ph2_SIA_and_Bond.pdf')
print("Pages:", len(doc2))
for i in range(min(5, len(doc2))):
    print(f"--- Page {i+1} ---")
    print(doc2[i].get_text("text")[:1500])

print("\n=== DSR_Ph2_AsBuilts.pdf (all pages) ===")
doc3 = pymupdf.open('/filesystem/Design-Drafting/Phase 2 As-Builts/DSR_Ph2_AsBuilts.pdf')
print("Pages:", len(doc3))
for i, p in enumerate(doc3):
    txt = p.get_text("text")
    if 'storm' in txt.lower() or 'stub' in txt.lower() or 'outfall' in txt.lower() or '30' in txt.lower() or 'basin' in txt.lower():
        print(f"--- Page {i+1} ---")
        print(txt[:2000])
