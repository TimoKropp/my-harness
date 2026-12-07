import os, pymupdf, openpyxl

for root, dirs, files in os.walk('/filesystem'):
    for f in sorted(files):
        p = os.path.join(root, f)
        if f.endswith('.pdf'):
            doc = pymupdf.open(p)
            for i, page in enumerate(doc):
                for line in page.get_text("text").splitlines():
                    low = line.lower()
                    if any(k in low for k in ['8.02', '10,000', '10000', '10,325', '12,939', 'structural volume', '2,859.20', '2859.20', '2,851.00', '2851.00', 'parcel "e"', "parcel 'e'", 'parcel e']):
                        print(f"[{f} p.{i+1}]: {line.strip()}")
        elif f.endswith('.xlsx'):
            wb = openpyxl.load_workbook(p, data_only=True)
            for s in wb.sheetnames:
                ws = wb[s]
                for r in range(1, ws.max_row+1):
                    row_s = " | ".join(str(ws.cell(r,c).value) for c in range(1, ws.max_column+1) if ws.cell(r,c).value is not None)
                    if any(k in row_s.lower() for k in ['8.02', '10000', '10,000', '10325', '12939', 'excav', '2859.2', '2851']):
                        print(f"[{f} {s} R{r}]: {row_s}")
