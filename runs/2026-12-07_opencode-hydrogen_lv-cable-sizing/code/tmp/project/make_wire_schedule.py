"""Generate wire_schedule.csv and E-621_wire_schedule.dxf."""
import csv
import json
import os
import sys
import ezdxf
sys.path.insert(0, "/tmp/project")
import params as P

OUT_DIR = "/filesystem/electrical__lv_cable_sizing__blind/output"

CSV_COLUMNS = [
    "circuit", "description", "from", "to", "install_class", "length_ft",
    "sets", "size", "material", "egc_size", "raceway_trade_in", "duct_ids",
    "design_current_a", "corrected_ampacity_a", "vd_load_a", "vd_pct",
    "cumulative_vd_pct", "ambient_c", "ccc", "governing_constraint",
    "ocpd_a", "system_voltage_v", "phases", "power_factor",
    "r_ohm_per_kft", "x_ohm_per_kft", "drop_v",
]

# Abbreviated column headers matching exact CSV_COLUMNS order
DXF_HEADERS = [
    "CIRCUIT", "DESCRIPTION", "FROM", "TO", "INST_CLS", "LEN_FT",
    "SETS", "SIZE", "MAT", "EGC", "RSC_IN", "DUCTS",
    "IDES_A", "IAMP_A", "IVD_A", "VD_%",
    "CUM_%", "AMB_C", "CCC", "GOVERNING_CONSTRAINT",
    "OCPD_A", "VOLT_V", "PH", "PF",
    "R_KFT", "X_KFT", "DROP_V",
]

# Column X positions (wide engineering sheet 900 x 320 ft-units)
COL_WIDTHS = [
    14, 58, 14, 16, 26, 13,
    10, 18, 9, 18, 12, 30,
    15, 15, 15, 13,
    13, 12, 9, 75,
    13, 13, 7, 10,
    13, 13, 13,
]


def _abbrev_install(s: str) -> str:
    if "Raceway" in s:
        return "RW-INT"
    if "Cable tray" in s:
        return "CT-R1"
    if "DB-1" in s:
        return "DB-1"
    if "DB-2" in s:
        return "DB-2"
    return s


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    with open("/tmp/project/results/final_data.json") as f:
        data = json.load(f)
    rows = data["rows"]

    # 1. Write wire_schedule.csv
    csv_path = os.path.join(OUT_DIR, "wire_schedule.csv")
    with open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"Wrote {csv_path} ({len(rows)} rows)")

    # 2. Write E-621_wire_schedule.dxf
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 2
    msp = doc.modelspace()
    for lname in ("G-BORD", "G-TTLB", "G-NOTE", "E-TEXT", "E-GRID"):
        if lname not in doc.layers:
            doc.layers.add(lname)

    sheet_w = sum(COL_WIDTHS) + 20
    sheet_h = 340
    # Border
    msp.add_lwpolyline(
        [(0, 0), (sheet_w, 0), (sheet_w, sheet_h), (0, sheet_h), (0, 0)],
        dxfattribs={"layer": "G-BORD"},
    )
    # Title block
    msp.add_text("Naval Support Activity Whitmore Ridge - Consolidated Support Facility",
                 dxfattribs={"layer": "G-TTLB", "height": 4.0, "insert": (4, sheet_h - 8)})
    msp.add_text("LOW-VOLTAGE WIRE SCHEDULE - SHEET E-621",
                 dxfattribs={"layer": "G-TTLB", "height": 4.0, "insert": (4, sheet_h - 15)})
    msp.add_text("SHEET E-621   PROJECT P-4210   ISSUED FOR CONSTRUCTION 12 June 2026   GOVERNING DATA: CASCADIA WIRE 2026-1",
                 dxfattribs={"layer": "G-TTLB", "height": 3.0, "insert": (4, 4)})

    # Column x-offsets
    col_x = []
    cur_x = 10.0
    for w_c in COL_WIDTHS:
        col_x.append(cur_x)
        cur_x += w_c

    y_hdr = sheet_h - 32.0
    # Table header
    for cx, hdr in zip(col_x, DXF_HEADERS):
        msp.add_text(hdr, dxfattribs={"layer": "E-TEXT", "height": 2.2, "insert": (cx, y_hdr)})

    # Horizontal divider
    msp.add_line((8, y_hdr - 2.0), (cur_x, y_hdr - 2.0), dxfattribs={"layer": "E-GRID"})

    # 32 circuit rows
    row_dy = 7.0
    for idx, r in enumerate(rows):
        ry = y_hdr - 7.5 - idx * row_dy
        vals = [
            r["circuit"],
            r["description"][:36],
            r["from"],
            r["to"],
            _abbrev_install(r["install_class"]),
            str(r["length_ft"]),
            str(r["sets"]),
            r["size"],
            r["material"],
            r["egc_size"],
            str(r["raceway_trade_in"]) if r["raceway_trade_in"] != "" else "-",
            r["duct_ids"] if r["duct_ids"] != "" else "-",
            f"{r['design_current_a']:.2f}",
            f"{r['corrected_ampacity_a']:.2f}",
            f"{r['vd_load_a']:.2f}",
            f"{r['vd_pct']:.3f}",
            f"{r['cumulative_vd_pct']:.3f}",
            f"{r['ambient_c']:.2f}",
            str(r["ccc"]),
            r["governing_constraint"][:52],
            str(r["ocpd_a"]),
            str(r["system_voltage_v"]),
            str(r["phases"]),
            f"{r['power_factor']:.2f}",
            f"{r['r_ohm_per_kft']:.4f}",
            f"{r['x_ohm_per_kft']:.4f}",
            f"{r['drop_v']:.3f}",
        ]
        for cx, val in zip(col_x, vals):
            msp.add_text(val, dxfattribs={"layer": "E-TEXT", "height": 2.0, "insert": (cx, ry)})

    # Abbreviations & general notes block below table
    y_note = y_hdr - 7.5 - len(rows) * row_dy - 8.0
    notes = [
        "ABBREVIATIONS: INST_CLS=Installation Class (RW-INT=Interior Rigid Steel Conduit; CT-R1=Roof Sun-Exposed Cable Tray; DB-1/DB-2=Concrete-Encased Duct Bank);",
        "LEN_FT=Calc Length (Plan+Rise+16ft); MAT=Material (CU=Copper, AL=Aluminium); EGC=Equipment Grounding Conductor (CU); RSC_IN=Rigid Steel Conduit Trade Size (in);",
        "IDES_A=Design Current (A); IAMP_A=Corrected Ampacity Per Set (A); IVD_A=VD Calc Load (A); VD_%=Circuit VD (%); CUM_%=Cumulative VD from T-1 Secondary Lugs (%);",
        "AMB_C=Design Ambient (C); CCC=Current-Carrying Conductors; OCPD_A=Overcurrent Device (A); R_KFT=Rac at 75C (ohm/kft); X_KFT=Reactance (ohm/kft); DROP_V=Circuit Drop (V).",
        "NOTES: 1. Conductor basis: Cascadia Wire Section 4 (2026-1), single-conductor XHHW-2 90C. 2. Codes: 2024 IBC & 2023 NFPA 70 adopted by UFC 1-200-01; UFC 3-501-01; UFC 3-520-01; EDS-26 Rev 4.",
        "3. SE-1 VD load = 1600 A OCPD rating per EDS-26 Rev 4 §2.3 & UFC 3-501-01 §3-2.7.4.3.1. 4. No VD reset at 480V-208V transformers K-13 or DP-3 (UFC 3-501-01 §3-2.7).",
    ]
    for i, line in enumerate(notes):
        msp.add_text(line, dxfattribs={"layer": "G-NOTE", "height": 2.0, "insert": (10, y_note - i * 4.5)})

    dxf_path = os.path.join(OUT_DIR, "E-621_wire_schedule.dxf")
    doc.saveas(dxf_path)
    print(f"Wrote {dxf_path}")


if __name__ == "__main__":
    main()
