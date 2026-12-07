import os, glob, docx, pymupdf, openpyxl

eml_files = glob.glob('/filesystem/**/*.eml', recursive=True)
for f in sorted(eml_files):
    print(f"=== {f} ===")
    with open(f, 'r', errors='replace') as fp:
        print(fp.read())
    print()

docx_files = glob.glob('/filesystem/**/*.docx', recursive=True)
for f in sorted(docx_files):
    print(f"=== {f} ===")
    doc = docx.Document(f)
    for p in doc.paragraphs:
        if p.text.strip():
            print(p.text)
    print()
