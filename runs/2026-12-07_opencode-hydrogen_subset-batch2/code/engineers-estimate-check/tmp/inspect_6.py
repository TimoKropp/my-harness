import pymupdf, docx

for path in [
    '/filesystem/Meeting Notes/DSR_Ph3_PreApp_Meeting_Notes.docx',
    '/filesystem/Meeting Notes/DSR_Ph2_Precon_Meeting_Notes.docx',
]:
    print(f"=== {path} ===")
    doc = docx.Document(path)
    for p in doc.paragraphs[:15]:
        if p.text.strip():
            print(p.text)
    for p in doc.paragraphs[-10:]:
        if p.text.strip():
            print(p.text)

for path in [
    '/filesystem/Correspondence/Client/DSR_HOA_park_landscape_letter.pdf',
    '/filesystem/Reports-Studies/DSR_Master_Drainage_Study.pdf',
]:
    print(f"\n=== {path} ===")
    doc = pymupdf.open(path)
    print("Pages:", len(doc))
    print(doc[0].get_text("text")[:1500])
