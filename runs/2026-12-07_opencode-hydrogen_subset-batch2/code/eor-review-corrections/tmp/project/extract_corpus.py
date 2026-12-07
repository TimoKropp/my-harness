import json
import os
import re
import glob
import pymupdf

BASE = "/filesystem/dc_structural__eor_revision__blind/project/drawings"

def parse_sheet(pdf_path):
    doc = pymupdf.open(pdf_path)
    page = doc[0]
    fname = os.path.basename(pdf_path)
    m_fn = re.match(r"74213_BP-\d_(.+)\.pdf", fname)
    fn_sheet_id = m_fn.group(1) if m_fn else fname

    blocks = page.get_text("blocks")
    drawings = page.get_drawings()

    ttl_blocks = [b for b in blocks if b[0] >= 2160]
    ttl_text = "\n".join(b[4].strip() for b in sorted(ttl_blocks, key=lambda b: (b[1], b[0])))

    def find_field(pat):
        m = re.search(pat, ttl_text, re.MULTILINE)
        return m.group(1).strip() if m else ""

    sheet_id = ""
    for b in sorted(ttl_blocks, key=lambda b: b[1]):
        txt = b[4].strip()
        if "SHEET ID" in txt:
            lines = [x.strip() for x in txt.splitlines() if x.strip()]
            if len(lines) > 1:
                sheet_id = lines[-1]
            else:
                for b2 in sorted(ttl_blocks, key=lambda x: x[1]):
                    if b2[1] > b[1] and b2[1] < b[1] + 100:
                        t2 = b2[4].strip()
                        if "NAVFAC" not in t2 and "STATUS" not in t2:
                            sheet_id = t2
                            break
            break
    if not sheet_id:
        sheet_id = fn_sheet_id

    designed_by = find_field(r"DESIGNED BY:\s*(.+)")
    drawn_by = find_field(r"DRAWN BY:\s*(.+)")
    checked_by = find_field(r"CHECKED BY:\s*(.+)")
    submitted_by = find_field(r"SUBMITTED BY:\s*(.+)")
    seal_line = find_field(r"REGISTERED PROFESSIONAL\s*-\s*(.+)")
    status_line = find_field(r"STATUS:\s*(.+)")

    # Revision block entries: between y=138 and y=280, x>=2165
    rev_rows = []
    for b in sorted(ttl_blocks, key=lambda b: -b[1]):
        if 138 <= b[1] <= 280 and b[0] >= 2165:
            parts = [p.strip() for p in b[4].strip().splitlines() if p.strip()]
            if parts and parts[0] != "MARK":
                rev_rows.append({
                    "y": round(b[1], 2),
                    "parts": parts,
                    "raw": b[4].strip()
                })

    # Real drawing blocks: rects in drawing area that have a view title right below y1
    d_rects = []
    for d in drawings:
        r = d["rect"]
        if r.x0 < 2160 and r.x1 < 2160 and r.width > 300 and r.height > 250:
            tup = (round(r.x0, 1), round(r.y0, 1), round(r.x1, 1), round(r.y1, 1))
            if tup not in d_rects:
                d_rects.append(tup)

    drawing_blocks = []
    for x0, y0, x1, y1 in sorted(d_rects, key=lambda t: (t[1], t[0])):
        title_candidates = []
        for b in blocks:
            if b[0] >= x0 - 5 and b[0] <= x1 and y1 - 2 <= b[1] <= y1 + 35:
                txt = b[4].strip()
                if "SCALE:" not in txt:
                    title_candidates.append((b[1], b[0], txt))
        if not title_candidates:
            continue
        title_candidates.sort()
        txt = title_candidates[0][2]
        lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
        view_id = lines[0] if len(lines) >= 2 else ""
        view_title = " ".join(lines[1:]) if len(lines) >= 2 else txt

        inner_blocks = []
        for b in blocks:
            cx = (b[0] + b[2]) / 2
            cy = (b[1] + b[3]) / 2
            if x0 <= cx <= x1 and y0 <= cy <= y1:
                inner_blocks.append({
                    "bbox": [round(b[0], 1), round(b[1], 1), round(b[2], 1), round(b[3], 1)],
                    "text": b[4].strip()
                })
        drawing_blocks.append({
            "rect": [x0, y0, x1, y1],
            "view_id": view_id,
            "view_title": view_title,
            "inner_text_blocks": inner_blocks,
        })

    # Annotations
    annots_out = []
    for a in (page.annots() or []):
        r = a.rect
        w_in = r.width / 72.0
        h_in = r.height / 72.0
        verts = None
        try:
            verts = a.vertices
        except Exception:
            verts = None
        acx = (r.x0 + r.x1) / 2
        acy = (r.y0 + r.y1) / 2
        in_block = None
        for db in drawing_blocks:
            bx0, by0, bx1, by1 = db["rect"]
            if bx0 <= acx <= bx1 and by0 <= acy <= by1:
                in_block = db["view_id"] + " " + db["view_title"]
        annots_out.append({
            "type": a.type,
            "info": a.info,
            "colors": a.colors,
            "rect": [round(r.x0, 2), round(r.y0, 2), round(r.x1, 2), round(r.y1, 2)],
            "w_in": round(w_in, 4),
            "h_in": round(h_in, 4),
            "area_in2": round(w_in * h_in, 4),
            "vertices": verts,
            "in_block": in_block,
        })

    return {
        "file": fname,
        "sheet_id": sheet_id,
        "fn_sheet_id": fn_sheet_id,
        "designed_by": designed_by,
        "drawn_by": drawn_by,
        "checked_by": checked_by,
        "submitted_by": submitted_by,
        "seal": seal_line,
        "status": status_line,
        "rev_rows": rev_rows,
        "n_drawing_blocks": len(drawing_blocks),
        "drawing_blocks": drawing_blocks,
        "annots": annots_out,
    }

def main():
    out = {}
    for pkg, folder in [("BP-2", "bp2_current"), ("BP-3", "bp3_current")]:
        paths = sorted(glob.glob(os.path.join(BASE, folder, "*.pdf")))
        out[pkg] = [parse_sheet(p) for p in paths]

    os.makedirs("/tmp/project/results", exist_ok=True)
    with open("/tmp/project/results/extracted_sheets.json", "w") as f:
        json.dump(out, f, indent=2)

    for pkg in ["BP-2", "BP-3"]:
        print(f"================ {pkg} ({len(out[pkg])} sheets) ================")
        for s in out[pkg]:
            print(f"{s['sheet_id']:6s} ({s['fn_sheet_id']:6s}) | DES={s['designed_by']:4s} DRW={s['drawn_by']:4s} CHK={s['checked_by']:4s} | SEAL={s['seal']:18s} | revs={len(s['rev_rows'])} | blks={s['n_drawing_blocks']} | annots={len(s['annots'])}")
            for a in s["annots"]:
                print(f"   ANNOT id={a['info'].get('id')} type={a['type'][1]} author={a['info'].get('title')} date={a['info'].get('creationDate')} subj={a['info'].get('subject')} color={a['colors'].get('stroke')} area={a['area_in2']:.2f}in2 verts={len(a['vertices']) if a['vertices'] else 0} blk={a['in_block']} content={a['info'].get('content')!r}")
            for db in s["drawing_blocks"]:
                txts = [tb["text"].replace("\n", " / ") for tb in db["inner_text_blocks"]]
                print(f"   BLK {db['view_id']} - {db['view_title']} :: {txts}")

if __name__ == "__main__":
    main()
