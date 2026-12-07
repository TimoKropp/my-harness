import openpyxl
import pymupdf
import docx

wb = openpyxl.load_workbook('/filesystem/Cost Estimates/DSR_Ph3_Engineers_Estimate.xlsx', data_only=False)
wb_val = openpyxl.load_workbook('/filesystem/Cost Estimates/DSR_Ph3_Engineers_Estimate.xlsx', data_only=True)

print("=== Estimate rows 140..end ===")
ws = wb['Estimate']
ws_v = wb_val['Estimate']
for r in range(140, ws.max_row + 1):
    row_vals = []
    for c in range(1, ws.max_column + 1):
        v = ws.cell(r, c).value
        vv = ws_v.cell(r, c).value
        if v is not None:
            if isinstance(v, str) and v.startswith('='):
                row_vals.append(f"{openpyxl.utils.get_column_letter(c)}{r}: {v} [={vv}]")
            else:
                row_vals.append(f"{openpyxl.utils.get_column_letter(c)}{r}: {repr(v)}")
    if row_vals:
        print(f"Row {r:02d}: " + " | ".join(row_vals))

print("\n=== Summary sheet ===")
ws = wb['Summary']
ws_v = wb_val['Summary']
for r in range(1, ws.max_row + 1):
    row_vals = []
    for c in range(1, ws.max_column + 1):
        v = ws.cell(r, c).value
        vv = ws_v.cell(r, c).value
        if v is not None:
            if isinstance(v, str) and v.startswith('='):
                row_vals.append(f"{openpyxl.utils.get_column_letter(c)}{r}: {v} [={vv}]")
            else:
                row_vals.append(f"{openpyxl.utils.get_column_letter(c)}{r}: {repr(v)}")
    if row_vals:
        print(f"Row {r:02d}: " + " | ".join(row_vals))

print("\n=== CC_Unit_Cost_Schedule.pdf ===")
doc = pymupdf.open('/filesystem/Cost Estimates/CC_Unit_Cost_Schedule.pdf')
print("Pages:", len(doc))
for i, page in enumerate(doc):
    print(f"\n--- Page {i+1} ---")
    print(page.get_text("text"))
