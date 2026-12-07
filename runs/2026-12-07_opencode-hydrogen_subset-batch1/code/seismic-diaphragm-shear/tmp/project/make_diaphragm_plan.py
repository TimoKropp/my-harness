"""
Generate output/diaphragm_plan.dxf with E-W and N-S loading roof plans in feet.
"""
import json
import os
import ezdxf
import params as P

OUT_DIR = "/filesystem/final_batch4__structural_task6_seismic_diaphragm_shear__blind/output"


def add_rect(msp, x0, y0, x1, y1, layer):
    msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": layer})


def add_text(msp, text, x, y, layer, height=3.2, rotation=0, halign=0):
    t = msp.add_text(
        text,
        dxfattribs={"layer": layer, "height": height, "rotation": rotation},
    )
    t.dxf.insert = (x, y)
    return t


def draw_plan(msp, ox, direction, sol):
    cases = sol["cases"]
    deck_zones = sol["deck_zones"]
    coll_lines = sol["collector_lines"]

    # Determine governing cases for this direction
    if direction == "EW":
        # Pure X: S01/S02/S07; 100/30 X: S05/S09
        pure_cases = ["S01", "S02", "S07"]
        all_dir_cases = ["S01", "S02", "S05", "S07", "S09"]
        wpx_plf = cases["S07"]["Fpx"] * 1000.0 / P.LY_FT  # Future governing (or Base S01)
        wpx_base_plf = cases["S01"]["Fpx"] * 1000.0 / P.LY_FT
        plan_title = "E-W SEISMIC LOADING PLAN (X-DIR, GOVERNING S09 100/30 & S07)"
        gov_case = "S09"
    else:
        pure_cases = ["S03", "S04", "S08"]
        all_dir_cases = ["S03", "S04", "S06", "S08", "S10"]
        wpx_plf = cases["S08"]["Fpx"] * 1000.0 / P.LX_FT
        wpx_base_plf = cases["S03"]["Fpx"] * 1000.0 / P.LX_FT
        plan_title = "N-S SEISMIC LOADING PLAN (Y-DIR, GOVERNING S10 100/30 & S08)"
        gov_case = "S10"

    # Title above plan
    add_text(msp, plan_title, ox, 200.0, "TITLE", height=4.8)

    # 1. GRID lines & bubbles (Grids 1..9 at 30 ft X, A..G at 30 ft Y)
    for i in range(9):
        gx = ox + i * 30.0
        msp.add_line((gx, -8.0), (gx, 188.0), dxfattribs={"layer": "GRID"})
        msp.add_circle((gx, 194.0), 4.0, dxfattribs={"layer": "GRID"})
        add_text(msp, str(i + 1), gx - 1.2, 192.5, "GRID", height=3.2)
    for j, lbl in enumerate(["A", "B", "C", "D", "E", "F", "G"]):
        gy = j * 30.0
        msp.add_line((ox - 8.0, gy), (ox + 248.0, gy), dxfattribs={"layer": "GRID"})
        msp.add_circle((ox - 14.0, gy), 4.0, dxfattribs={"layer": "GRID"})
        add_text(msp, lbl, ox - 15.5, gy - 1.5, "GRID", height=3.2)

    # Building perimeter outline & roof openings on GRID
    add_rect(msp, ox, 0.0, ox + 240.0, 180.0, "GRID")
    for ro_id, rx0, rx1, ry0, ry1 in P.ROOF_OPENINGS:
        add_rect(msp, ox + rx0, ry0, ox + rx1, ry1, "GRID")
        msp.add_line((ox + rx0, ry0), (ox + rx1, ry1), dxfattribs={"layer": "GRID"})
        msp.add_line((ox + rx0, ry1), (ox + rx1, ry0), dxfattribs={"layer": "GRID"})
        add_text(msp, f"{ro_id} OPENING", ox + rx0 + 4.0, 0.5 * (ry0 + ry1) - 1.5, "GRID", height=2.8)

    # 2. DECK_ZONE boundaries & pattern + DIAPHRAGM_SHEAR unit shear per zone
    for zid, (zx0, zx1, zy0, zy1) in P.ZONES.items():
        add_rect(msp, ox + zx0, zy0, ox + zx1, zy1, "DECK_ZONE")
        pat = deck_zones[zid]
        cap = P.PHI_DECK * P.DECK_PATTERNS[pat]["Sn_plf"]
        # Max zone shear in this direction's cases (and overall max)
        v_dir = max(cases[c]["zone_shears_env"][zid] for c in all_dir_cases)
        cx, cy = ox + 0.5 * (zx0 + zx1), 0.5 * (zy0 + zy1)
        # Avoid sitting directly inside RO-1 / RO-2 text
        if zid == "Z10":
            cy = 165.0
        elif zid == "Z11":
            cy = 165.0
        elif zid == "Z2":
            cy = 18.0
        add_text(msp, f"{zid}: {pat}", cx - 14.0, cy + 3.0, "DECK_ZONE", height=3.4)
        add_text(msp, f"v={v_dir:.0f} plf (cap {cap:.0f})", cx - 22.0, cy - 3.5, "DIAPHRAGM_SHEAR", height=2.8)

    # Distributed diaphragm load w_px label & arrows on DIAPHRAGM_SHEAR
    if direction == "EW":
        add_text(
            msp,
            f"w_px = {wpx_base_plf:.0f} plf (Base) / {wpx_plf:.0f} plf (Future)  E-W (F_px={cases['S01']['Fpx']:.1f}/{cases['S07']['Fpx']:.1f} k)",
            ox + 20.0,
            -18.0,
            "DIAPHRAGM_SHEAR",
            height=3.2,
        )
        for ay in [18.0, 74.0, 162.0]:
            msp.add_line((ox + 8.0, ay), (ox + 22.0, ay), dxfattribs={"layer": "DIAPHRAGM_SHEAR"})
            msp.add_line((ox + 18.0, ay + 2.5), (ox + 22.0, ay), dxfattribs={"layer": "DIAPHRAGM_SHEAR"})
            msp.add_line((ox + 18.0, ay - 2.5), (ox + 22.0, ay), dxfattribs={"layer": "DIAPHRAGM_SHEAR"})
    else:
        add_text(
            msp,
            f"w_px = {wpx_base_plf:.0f} plf (Base) / {wpx_plf:.0f} plf (Future)  N-S (F_px={cases['S03']['Fpx']:.1f}/{cases['S08']['Fpx']:.1f} k)",
            ox + 20.0,
            -18.0,
            "DIAPHRAGM_SHEAR",
            height=3.2,
        )
        for ax in [45.0, 100.0, 140.0, 195.0]:
            msp.add_line((ox + ax, 6.0), (ox + ax, 16.0), dxfattribs={"layer": "DIAPHRAGM_SHEAR"})
            msp.add_line((ox + ax - 2.2, 12.0), (ox + ax, 16.0), dxfattribs={"layer": "DIAPHRAGM_SHEAR"})
            msp.add_line((ox + ax + 2.2, 12.0), (ox + ax, 16.0), dxfattribs={"layer": "DIAPHRAGM_SHEAR"})

    # 3. WALL_FORCE on all 4 exterior walls
    wf_gov = cases[gov_case]["wall_forces_env"]
    wf_pure = cases[pure_cases[-1]]["wall_forces_env"]  # S07 or S08
    add_text(
        msp,
        f"WALL S: F_x = {wf_gov['S']:.1f} k ({gov_case}) [{wf_pure['S']:.1f} k pure]",
        ox + 55.0,
        -10.5,
        "WALL_FORCE",
        height=3.2,
    )
    add_text(
        msp,
        f"WALL N: F_x = {wf_gov['N']:.1f} k ({gov_case}) [{wf_pure['N']:.1f} k pure]",
        ox + 55.0,
        186.5,
        "WALL_FORCE",
        height=3.2,
    )
    add_text(
        msp,
        f"WALL W: F_x = {wf_gov['W']:.1f} k ({gov_case}) [{wf_pure['W']:.1f} k pure]",
        ox - 6.0,
        55.0,
        "WALL_FORCE",
        height=3.2,
        rotation=90,
    )
    add_text(
        msp,
        f"WALL E: F_x = {wf_gov['E']:.1f} k ({gov_case}) [{wf_pure['E']:.1f} k pure]",
        ox + 246.0,
        55.0,
        "WALL_FORCE",
        height=3.2,
        rotation=90,
    )

    # 4. CHORD and COLLECTOR runs with design axial forces
    for lid, orient, fixed_c, s_ft, e_ft, kind, mesh_c in P.COLLECTOR_SCHEDULE:
        mem = coll_lines[lid]
        layer = "COLLECTOR" if kind == "DRAG" else "CHORD"
        raw_max = max(cases[c]["bar_forces_env"][lid] for c in all_dir_cases)
        # Design demand: chords unamplified (unless parallel drag exceeds); drag/opening amplified by Omega0=2.0
        if kind == "CHORD":
            is_par = (direction == "EW" and orient == "X") or (direction == "NS" and orient == "Y")
            val = P.OMEGA0_COLLECTOR * raw_max if is_par else raw_max
            lbl = f"{lid} ({mem}): {val:.1f}k" + (" [2x]" if is_par else "")
        else:
            val = P.OMEGA0_COLLECTOR * raw_max
            lbl = f"{lid} ({mem}): {val:.1f}k [2x]"

        if orient == "X":
            y_pos = fixed_c
            msp.add_line((ox + s_ft, y_pos), (ox + e_ft, y_pos), dxfattribs={"layer": layer})
            x_txt = ox + 0.5 * (s_ft + e_ft) - 18.0
            y_off = 2.0 if kind == "CHORD" else -4.0
            if lid == "CH-N":
                y_off = -4.0
            if lid in ("DR-N1", "DR-N2"):
                y_off = 2.0
            if lid == "OP-1S":
                y_off = -4.0
            elif lid == "OP-1N":
                y_off = 2.0
            elif lid == "OP-2S":
                y_off = -4.0
            elif lid == "OP-2N":
                y_off = 2.0
            add_text(msp, lbl, x_txt, y_pos + y_off, layer, height=2.5)
        else:
            x_pos = ox + fixed_c
            msp.add_line((x_pos, s_ft), (x_pos, e_ft), dxfattribs={"layer": layer})
            y_txt = 0.5 * (s_ft + e_ft) - 12.0
            x_off = 2.5 if kind == "CHORD" else -4.0
            if lid == "CH-E":
                x_off = -3.0
            if lid in ("DR-E1", "DR-E2"):
                x_off = 3.0
            if lid == "OP-1W":
                x_off = -3.5
            elif lid == "OP-1E":
                x_off = 2.5
            elif lid == "OP-2W":
                x_off = -3.5
            elif lid == "OP-2E":
                x_off = 2.5
            add_text(msp, lbl, x_pos + x_off, y_txt, layer, height=2.5, rotation=90)


def main():
    with open("/tmp/project/results/solution.json") as f:
        sol = json.load(f)

    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 2  # feet

    layer_colors = {
        "DIAPHRAGM_SHEAR": 1,  # red
        "WALL_FORCE": 3,       # green
        "CHORD": 5,            # blue
        "COLLECTOR": 6,        # magenta
        "DECK_ZONE": 4,        # cyan
        "GRID": 8,             # dark gray
        "TITLE": 7,            # white/black
    }
    for lname, col in layer_colors.items():
        if lname not in doc.layers:
            doc.layers.add(lname, color=col)

    msp = doc.modelspace()
    draw_plan(msp, 0.0, "EW", sol)
    draw_plan(msp, 330.0, "NS", sol)

    # Title block & Revision block at bottom (below plans)
    add_rect(msp, 0.0, -78.0, 570.0, -32.0, "TITLE")
    add_text(
        msp,
        "CONTINENTAL DIVIDE DATA CENTER - BUILDING B | DELEGATED LATERAL DESIGN - ROOF DIAPHRAGM & SHEAR WALL PLAN",
        6.0,
        -42.0,
        "TITLE",
        height=4.5,
    )
    add_text(
        msp,
        "DESIGN FORMAT: LRFD (ASCE/SEI 7-22, 2024 IBC, ACI 318-19, AISI S310, AISC 360-22) | SFRS: INTERMEDIATE PRECAST SHEAR WALLS (R=4, Cd=4, Omega0=2.0)",
        6.0,
        -50.0,
        "TITLE",
        height=3.5,
    )
    add_text(
        msp,
        "ANALYSIS BASIS: DAP-2 REV 1 ENVELOPE (FLEXIBLE, RIGID, SEMI-RIGID) ON AS-BUILT GEOMETRY (RFI-041 / ERL-2026-08 / SCAN B); UNITS: FEET, KIPS, PLF",
        6.0,
        -57.0,
        "TITLE",
        height=3.2,
    )
    add_text(
        msp,
        "WALL SYSTEM: JC0 (ISOLATED PIERS); BASE TIE-DOWNS: BA1 (N), BA2 (S/W/E); WALL ANCHORS: WA1 @ 8' (S/N), WA1 @ 6' (W/E); INSTALLED COST: $322,276",
        6.0,
        -64.0,
        "TITLE",
        height=3.2,
    )
    add_text(
        msp,
        "REV 0  |  DATE: 2026-08-20  |  ISSUED FOR DELEGATED DESIGN SUBMITTAL  |  SHEET LD-101  |  SCALE: 1\" = 1' (MODEL UNITS = FEET)",
        6.0,
        -72.0,
        "TITLE",
        height=3.5,
    )

    os.makedirs(OUT_DIR, exist_ok=True)
    out_path = os.path.join(OUT_DIR, "diaphragm_plan.dxf")
    doc.saveas(out_path)
    print("Wrote", out_path)


if __name__ == "__main__":
    main()
