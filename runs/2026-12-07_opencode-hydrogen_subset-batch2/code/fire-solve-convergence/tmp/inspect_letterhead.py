import docx

d = docx.Document("/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Reports/CFDME-2025-041_scoping_memo_20251008.docx")
for i, p in enumerate(d.paragraphs[:8]):
    print(f"P{i}: '{p.text}'")
    pPr = p._p.pPr
    if pPr is not None:
        print("  pPr xml:", pPr.xml[:400])
print("Tables count:", len(d.tables))
for ti, t in enumerate(d.tables):
    print(f"Table {ti}: {len(t.rows)}x{len(t.columns)}")
    for r in t.rows[:2]:
        print("  row:", [c.text.strip() for c in r.cells])
