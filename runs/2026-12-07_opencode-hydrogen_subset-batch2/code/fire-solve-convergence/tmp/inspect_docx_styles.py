import docx

for path in [
    "/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Reports/CFDME-2025-041_scoping_memo_20251008.docx",
    "/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Reports/CFDME-2025-041_Phase1_report_revB.docx",
]:
    print(f"\n=== STYLING: {path} ===")
    d = docx.Document(path)
    for i, p in enumerate(d.paragraphs[:10]):
        runs_info = [(r.text[:35], r.bold, r.italic, r.font.name, r.font.size.pt if r.font.size else None, str(r.font.color.rgb) if r.font.color and r.font.color.rgb else None) for r in p.runs if r.text]
        print(f"P{i} (style={p.style.name}, align={p.alignment}): {runs_info}")
    print("--- Last 12 paragraphs ---")
    for i, p in enumerate(d.paragraphs[-12:]):
        runs_info = [(r.text[:35], r.bold, r.italic, r.font.name, r.font.size.pt if r.font.size else None, str(r.font.color.rgb) if r.font.color and r.font.color.rgb else None) for r in p.runs if r.text]
        print(f"P_end_{i}: {runs_info}")
