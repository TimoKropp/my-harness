import os, glob, pymupdf, openpyxl, docx

def search_text(txt, path):
    for name in ['Kessler', 'Braddock', 'Garrett', 'signature', 'memo', 'Memo']:
        if name.lower() in txt.lower():
            for line in txt.splitlines():
                if name.lower() in line.lower():
                    print(f"[{path}] ({name}): {line.strip()[:160]}")

for root, dirs, files in os.walk('/filesystem'):
    for f in files:
        p = os.path.join(root, f)
        if f.endswith('.eml'):
            with open(p, errors='replace') as fp:
                search_text(fp.read(), f)
        elif f.endswith('.docx'):
            doc = docx.Document(p)
            txt = "\n".join(para.text for para in doc.paragraphs)
            search_text(txt, f)
        elif f.endswith('.pdf'):
            doc = pymupdf.open(p)
            txt = "\n".join(page.get_text("text") for page in doc)
            search_text(txt, f)
        elif f.endswith('.xlsx'):
            wb = openpyxl.load_workbook(p, data_only=True)
            lines = []
            for s in wb.sheetnames:
                ws = wb[s]
                for row in ws.iter_rows(values_only=True):
                    vals = [str(v) for v in row if v is not None]
                    if vals:
                        lines.append(" | ".join(vals))
            search_text("\n".join(lines), f)
