import openpyxl
import fitz
import docx
import os

print("=== DSR_Ph3_Engineers_Estimate.xlsx ===")
wb = openpyxl.load_workbook('/filesystem/Cost Estimates/DSR_Ph3_Engineers_Estimate.xlsx', data_only=False)
wb_val = openpyxl.load_workbook('/filesystem/Cost Estimates/DSR_Ph3_Engineers_Estimate.xlsx', data_only=True)
print("Sheets:", wb.sheetnames)
for name in wb.sheetnames:
    print(f"\n--- Sheet: {name} ---")
    ws = wb[name]
    ws_v = wb_val[name]
    for r in range(1, ws.max_row + 1):
        row_vals = []
        has_val = False
        for c in range(1, ws.max_column + 1):
            v = ws.cell(r, c).value
            vv = ws_v.cell(r, c).value
            if v is not None:
                has_val = True
                if isinstance(v, str) and v.startswith('='):
                    row_vals.append(f"{openpyxl.utils.get_column_letter(c)}{r}: {v} [={vv}]")
                else:
                    row_vals.append(f"{openpyxl.utils.get_column_letter(c)}{r}: {repr(v)}")
        if has_val:
            print(f"Row {r:02d}: " + " | ".join(row_vals))

print("\n=== DSR_Ph3_StormDrain_HGL.xlsx ===")
wb2 = openpyxl.load_workbook('/filesystem/Reports-Studies/DSR_Ph3_StormDrain_HGL.xlsx', data_only=False)
wb2_val = openpyxl.load_workbook('/filesystem/Reports-Studies/DSR_Ph3_StormDrain_HGL.xlsx', data_only=True)
print("Sheets:", wb2.sheetnames)
for name in wb2.sheetnames:
    print(f"\n--- Sheet: {name} ---")
    ws = wb2[name]
    ws_v = wb2_val[name]
    for r in range(1, ws.max_row + 1):
        row_vals = []
        has_val = False
        for c in range(1, ws.max_column + 1):
            v = ws.cell(r, c).value
            vv = ws_v.cell(r, c).value
            if v is not None:
                has_val = True
                if isinstance(v, str) and v.startswith('='):
                    row_vals.append(f"{openpyxl.utils.get_column_letter(c)}{r}: {v} [={vv}]")
                else:
                    row_vals.append(f"{openpyxl.utils.get_column_letter(c)}{r}: {repr(v)}")
        if has_val:
            print(f"Row {r:02d}: " + " | ".join(row_vals))
