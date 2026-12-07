"""Generate diaphragm_plan.dxf from templates/diaphragm_plan_template.dxf and results/analysis.pkl."""
import os
import pickle
import numpy as np
import ezdxf
import deliver
import params

os.makedirs("/tmp/project/build", exist_ok=True)

with open("/tmp/project/results/analysis.pkl", "rb") as f:
    data = pickle.load(f)

design = data["design"]
m2 = data["lvl_results"]["L2"]
res2 = m2["res"]
ll_df = data["ll_df"]
zone_cap_asd = data["zone_cap_asd"]

tpl_path = f"{params.RAW_DIR}/templates/diaphragm_plan_template.dxf"
doc = ezdxf.readfile(tpl_path)
doc.header["$INSUNITS"] = 2  # feet
msp = doc.modelspace()

# Clear template placeholder text
for e in list(msp):
    msp.delete_entity(e)

# Ensure all required layers exist with clean distinct colors
layer_colors = {
    "S-GRID": 8,       # gray
    "S-DIAP-ZONE": 3,  # green
    "S-CHRD": 1,       # red
    "S-COLL": 6,       # magenta
    "S-DIAP-SHEAR": 4, # cyan
    "S-WALL-REAC": 2,  # yellow
    "S-ANNO-TEXT": 7,  # white/black
}
for lname, col in layer_colors.items():
    if lname not in doc.layers:
        doc.layers.add(lname, color=col)
    else:
        doc.layers.get(lname).dxf.color = col

scen_names = [s[0] for s in params.SCENARIOS]
ll_map = {(r["scenario"], r["line"]): abs(float(r["line_load_plf"])) for _, r in ll_df.iterrows()}

# Identify governing scenario for TRANSVERSE (N-S wind: W01, W05, W09, W10) and LONGITUDINAL (E-W wind: W03, W07, W11, W12)
trans_scens = ["W01", "W05", "W09", "W10"]
long_scens = ["W03", "W07", "W11", "W12"]

def draw_plan_view(ox, oy, title_label, scen_code, wind_desc):
    s_idx = scen_names.index(scen_code)

    # 1. Grid (S-GRID)
    x_grids = [(0, "A"), (40, "B"), (80, "C"), (120, "D"), (160, "E"), (200, "F"), (240, "G")]
    y_grids = [(0, "1"), (40, "2"), (80, "3"), (120, "4"), (160, "5"), (180, "6")]
    for gx, glbl in x_grids:
        msp.add_line((ox + gx, oy - 12), (ox + gx, oy + 192), dxfattribs={"layer": "S-GRID"})
        msp.add_text(glbl, height=4.0, dxfattribs={"layer": "S-GRID", "insert": (ox + gx - 1.5, oy - 18)})
    for gy, glbl in y_grids:
        msp.add_line((ox - 12, oy + gy), (ox + 252, oy + gy), dxfattribs={"layer": "S-GRID"})
        msp.add_text(glbl, height=4.0, dxfattribs={"layer": "S-GRID", "insert": (ox - 19, oy + gy - 1.5)})

    # 2. Roof outline, mechanical opening, and 12 deck zones (S-DIAP-ZONE)
    outline = [(0, 0), (240, 0), (240, 140), (180, 140), (180, 180), (0, 180)]
    msp.add_lwpolyline([(ox + x, oy + y) for x, y in outline], close=True, dxfattribs={"layer": "S-DIAP-ZONE"})
    opening = [(100, 100), (140, 100), (140, 130), (100, 130)]
    msp.add_lwpolyline([(ox + x, oy + y) for x, y in opening], close=True, dxfattribs={"layer": "S-DIAP-ZONE"})

    for zid, (x0, x1, y0, y1) in params.DECK_ZONES.items():
        pts = [(ox + x0, oy + y0), (ox + x1, oy + y0), (ox + x1, oy + y1), (ox + x0, oy + y1)]
        msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "S-DIAP-ZONE"})
        cx, cy = ox + 0.5 * (x0 + x1), oy + 0.5 * (y0 + y1)
        if zid in ("Z22", "Z32"):
            cy -= 12.0
        elif zid in ("Z23", "Z33"):
            cy += 12.0
        dcode = design["zones"][zid]
        q_max = res2["zone_max_shear"][zid]
        cap = zone_cap_asd[zid]
        msp.add_text(f"{zid}: {dcode}", height=2.8, dxfattribs={"layer": "S-ANNO-TEXT", "insert": (cx - 18, cy + 2)})
        msp.add_text(f"v={q_max:.0f}/{cap:.0f} plf", height=2.5, dxfattribs={"layer": "S-ANNO-TEXT", "insert": (cx - 18, cy - 3)})

    # 3. Chords (S-CHRD) and Collectors (S-COLL)
    for cid, (x0, y0, x1, y1, axis) in params.CHORD_LINES.items():
        layer = "S-CHRD" if cid.startswith("C-") else "S-COLL"
        msp.add_line((ox + x0, oy + y0), (ox + x1, oy + y1), dxfattribs={"layer": layer})
        f_k = float(res2["chord_max_force"][cid][s_idx])
        scode = design["chords"][cid]
        mx, my = ox + 0.5 * (x0 + x1), oy + 0.5 * (y0 + y1)
        if axis == "X":
            msp.add_text(f"{cid} {scode} ({f_k:.1f}k)", height=2.4, dxfattribs={"layer": "S-ANNO-TEXT", "insert": (mx - 12, my + 2.0)})
        else:
            msp.add_text(f"{cid} {scode} ({f_k:.1f}k)", height=2.4, dxfattribs={"layer": "S-ANNO-TEXT", "insert": (mx + 2.0, my)})

    # 4. Diaphragm Unit Shear Distribution along wall lines (S-DIAP-SHEAR)
    # Draw shear profile diagram offset outside each wall line & label station unit shears
    scale = 0.035  # ft per plf for shear diagram bars
    H_m = m2["H"]
    for ln, info in params.WALL_LINES.items():
        nx_in, ny_in = info["normal"]
        # Outward normal = (-nx_in, -ny_in)
        ox_n, oy_n = -nx_in, -ny_in
        # Edge elements along this line
        e_idxs = []
        for e_i, (xc_e, yc_e) in enumerate(m2["elem_centres"]):
            if info["dir"] == "X":
                if abs(abs(yc_e - info["coord"]) - 0.5 * H_m) < 1e-6 and info["s0"] < xc_e < info["s1"]:
                    e_idxs.append(e_i)
            else:
                if abs(abs(xc_e - info["coord"]) - 0.5 * H_m) < 1e-6 and info["s0"] < yc_e < info["s1"]:
                    e_idxs.append(e_i)
        e_idxs = np.array(e_idxs, dtype=int)
        pts_diag = []
        if info["dir"] == "X":
            order = np.argsort(m2["elem_centres"][e_idxs, 0])
            base_c = info["coord"]
            for idx in e_idxs[order]:
                xc = m2["elem_centres"][idx, 0]
                q = float(res2["unit_shear_plf"][idx, s_idx])
                pts_diag.append((ox + xc, oy + base_c + oy_n * (2.0 + q * scale)))
            msp.add_lwpolyline(
                [(ox + info["s0"], oy + base_c + oy_n * 2.0)] + pts_diag + [(ox + info["s1"], oy + base_c + oy_n * 2.0)],
                close=False,
                dxfattribs={"layer": "S-DIAP-SHEAR"},
            )
        else:
            order = np.argsort(m2["elem_centres"][e_idxs, 1])
            base_c = info["coord"]
            for idx in e_idxs[order]:
                yc = m2["elem_centres"][idx, 1]
                q = float(res2["unit_shear_plf"][idx, s_idx])
                pts_diag.append((ox + base_c + ox_n * (2.0 + q * scale), oy + yc))
            msp.add_lwpolyline(
                [(ox + base_c + ox_n * 2.0, oy + info["s0"])] + pts_diag + [(ox + base_c + ox_n * 2.0, oy + info["s1"])],
                close=False,
                dxfattribs={"layer": "S-DIAP-SHEAR"},
            )

        # Label quarter-point station unit shears
        L_line = info["s1"] - info["s0"]
        for frac in params.REPORT_STATIONS:
            e_idx = m2["report_elem_idx"][(ln, frac)]
            q = float(res2["unit_shear_plf"][e_idx, s_idx])
            s_val = info["s0"] + frac * L_line
            if info["dir"] == "X":
                tx = ox + s_val - 4.0
                ty = oy + info["coord"] + oy_n * (5.0 + q * scale)
            else:
                tx = ox + info["coord"] + ox_n * (6.0 + q * scale)
                ty = oy + s_val
            msp.add_text(f"{q:.0f}", height=2.2, dxfattribs={"layer": "S-ANNO-TEXT", "insert": (tx, ty)})

    # 5. Shear Wall Reactions (S-WALL-REAC)
    for ln, info in params.WALL_LINES.items():
        R_k = float(res2["line_reactions"][ln][s_idx])
        w_plf = ll_map[(scen_code, ln)]
        mid_s = 0.5 * (info["s0"] + info["s1"])
        if info["dir"] == "X":
            p0 = (ox + mid_s - 10, oy + info["coord"] - info["normal"][1] * 14)
            p1 = (ox + mid_s + 10, oy + info["coord"] - info["normal"][1] * 14)
            msp.add_line(p0, p1, dxfattribs={"layer": "S-WALL-REAC"})
            msp.add_text(f"{ln}: R={R_k:.1f}k (w={w_plf:.0f} plf)", height=2.8,
                         dxfattribs={"layer": "S-ANNO-TEXT", "insert": (ox + mid_s - 22, oy + info["coord"] - info["normal"][1] * 21)})
        else:
            p0 = (ox + info["coord"] - info["normal"][0] * 14, oy + mid_s - 10)
            p1 = (ox + info["coord"] - info["normal"][0] * 14, oy + mid_s + 10)
            msp.add_line(p0, p1, dxfattribs={"layer": "S-WALL-REAC"})
            msp.add_text(f"{ln}: R={R_k:.1f}k (w={w_plf:.0f} plf)", height=2.8,
                         dxfattribs={"layer": "S-ANNO-TEXT", "insert": (ox + info["coord"] - info["normal"][0] * 28, oy + mid_s)})

    # Plan view title & labels
    msp.add_text(f"{title_label} WIND PLAN ({scen_code} - {wind_desc})", height=6.0,
                 dxfattribs={"layer": "S-ANNO-TEXT", "insert": (ox, oy + 206)})
    msp.add_text("ALL LOADS, UNIT SHEARS (PLF), FORCES & REACTIONS (KIPS) SHOWN ARE ASD (0.6W)", height=3.5,
                 dxfattribs={"layer": "S-ANNO-TEXT", "insert": (ox, oy + 199)})
    msp.add_text("MECHANICAL WELL OPENING", height=2.5,
                 dxfattribs={"layer": "S-ANNO-TEXT", "insert": (ox + 102, oy + 114)})
    msp.add_text("GENERATOR YARD (NO ROOF)", height=2.5,
                 dxfattribs={"layer": "S-ANNO-TEXT", "insert": (ox + 184, oy + 158)})

# Draw TRANSVERSE at building grid origin (0, 0) and LONGITUDINAL offset +340 ft east
draw_plan_view(0.0, 0.0, "TRANSVERSE", "W01", "NORTH-SOUTH, AZIMUTH 000 DEG")
draw_plan_view(340.0, 0.0, "LONGITUDINAL", "W07", "EAST-WEST, AZIMUTH 270 DEG")

# General Notes & Title Block
notes = [
    "NORTHERN DIVIDE DATA CAMPUS - BUILDING A2 - ROOF DIAPHRAGM & SHEAR WALL PLAN (ASD)",
    "1. COORDINATES ON BUILDING GRID IN FEET; ORIGIN (0,0) AT SW CORNER, X EAST, Y NORTH.",
    "2. DIAPHRAGM ANALYSIS PER DIAPH-MT 1.0 SEMI-RIGID MODEL AT LEVEL L2 (H = 5.0 FT).",
    "3. ALL LOADS, UNIT SHEARS, CHORD/COLLECTOR FORCES, AND REACTIONS SHOWN ARE ASD (0.6W).",
    "4. DECK: CDS-B36 1-1/2\" WIDE RIB (MAX 4 DECK TYPES); ZONE Z22 G' ADJUSTED x1.15 FOR 4'-0\" SPAN.",
    "5. CHORDS & COLLECTORS: ASTM A572 GR 50 PLATE PER KRS-CH; CONNECTIONS PER KRS-CN.",
]
for i, txt in enumerate(notes):
    msp.add_text(txt, height=3.2, dxfattribs={"layer": "S-ANNO-TEXT", "insert": (0, -35 - i * 6)})

out_path = "/tmp/project/build/diaphragm_plan.dxf"
doc.saveas(out_path)
print("Saved", out_path)
print(deliver.summary(out_path))
