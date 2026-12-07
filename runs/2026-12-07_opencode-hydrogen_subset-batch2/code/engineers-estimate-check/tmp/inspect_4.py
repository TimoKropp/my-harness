import openpyxl, pymupdf

for path in [
    '/filesystem/Design-Drafting/Phase 3/DSR_Ph3_QAQC_Checklist.xlsx',
    '/filesystem/Correspondence/DSR_Ph3_Resubmittal_Tracker.xlsx',
]:
    print(f"=== {path} ===")
    wb = openpyxl.load_workbook(path, data_only=True)
    for name in wb.sheetnames:
        print(f"--- {name} ---")
        ws = wb[name]
        for r in range(1, ws.max_row+1):
            vals = [f"{c}:{repr(ws.cell(r,c).value)}" for c in range(1, ws.max_column+1) if ws.cell(r,c).value is not None]
            if vals:
                print(f"R{r:02d}: " + " | ".join(vals))

print("\n=== CC-PW_1stReview_Comments_10092026.pdf ===")
doc = pymupdf.open('/filesystem/Correspondence/Agency/CC-PW_1stReview_Comments_10092026.pdf')
for i, p in enumerate(doc):
    print(f"--- Page {i+1} ---")
    print(p.get_text("text"))
