"""
Generate CT_SCHEDULE_CUP.dxf, CT_SCHEDULE_ANNEX.dxf, CT_SCHEDULE_LAB.dxf.
"""
import json
import os
import ezdxf
import params
import weather


def build_schedule_dxf(pk: str, design_info: dict, w_info: dict, out_path: str):
    b = design_info["best"]
    lay = design_info["layout"]
    m = params.TOWER_MODELS[b["model"]]
    _, _, prem_eff, _, _ = params.MOTOR_DATA[m["motor_hp"]]
    poles, encl, _, _, _ = params.MOTOR_DATA[m["motor_hp"]]
    drift_pct = params.DRIFT_ELIMINATORS[b["eliminator"]]["rate_pct"]

    cws_sched = design_info["cws_design_sched_F"]
    wb_des = w_info["design_wb_F"]
    app_sched = round(cws_sched - wb_des, 2)
    rng_sched = round(b["dp_range_F"], 2)

    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 2  # feet

    for lname, color in [
        ("M-CTWR-PLAN", 3),
        ("M-CTWR-SCHD", 7),
        ("G-TBLK", 7),
        ("M-EQPM-ZONE", 4),
        ("M-EQPM-INTK", 1),
        ("A-ROOF-OTLN", 8),
    ]:
        if lname not in doc.layers:
            doc.layers.add(lname, color=color)

    msp = doc.modelspace()

    # Reference equipment zone boundary on M-EQPM-ZONE (for context)
    zx0, zy0, zx1, zy1 = params.PLANTS[pk]["equip_zone"]
    msp.add_lwpolyline([(zx0, zy0), (zx1, zy0), (zx1, zy1), (zx0, zy1)], close=True, dxfattribs={"layer": "M-EQPM-ZONE"})
    for ox, oy in params.PLANTS[pk]["oai_locations"]:
        msp.add_circle((ox, oy), 2.0, dxfattribs={"layer": "M-EQPM-INTK"})

    # M-CTWR-PLAN: exactly one closed LWPOLYLINE per installed cell
    for (x0, y0, x1, y1) in lay["rects"]:
        msp.add_lwpolyline(
            [(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
            close=True,
            dxfattribs={"layer": "M-CTWR-PLAN"},
        )

    # M-CTWR-SCHD: one TEXT entity per scheduled field '<TAG> <KEY> <VALUE>'
    # Place schedule block neatly to the right of the plan (x = 125)
    x_schd = 125.0
    y_cursor = zy1 + 20.0
    dy = -2.2

    gpm_per_cell = b["gpm_total"] / b["n_cells"]
    cell_fields = [
        ("MODEL", b["model"]),
        ("GPM", f"{gpm_per_cell:.2f}".rstrip("0").rstrip(".")),
        ("FANHP", f"{m['motor_hp']}"),
        ("MOTOREFF", f"{prem_eff:.1f}"),
        ("MOTORPOLES", f"{poles}"),
        ("MOTORENCL", encl),
        ("ELIMINATOR", b["eliminator"]),
        ("DRIFT", f"{drift_pct:.4f}".rstrip("0").rstrip(".")),
        ("MATERIAL", b["material"]),
        ("OPWEIGHT", f"{int(m['op_wt'])}"),
        ("SOUNDLW", f"{int(m['sound'])}"),
    ]
    for idx in range(1, b["n_cells"] + 1):
        tag = f"CT-{idx}"
        for k, v in cell_fields:
            msp.add_text(
                f"{tag} {k} {v}",
                height=1.2,
                dxfattribs={"layer": "M-CTWR-SCHD", "insert": (x_schd, y_cursor)},
            )
            y_cursor += dy
        y_cursor += -1.0

    plant_fields = [
        ("CELLS", f"{b['n_cells']}"),
        ("GPMTOTAL", f"{b['gpm_total']:.2f}".rstrip("0").rstrip(".")),
        ("WBDESIGN", f"{wb_des:.1f}"),
        ("CWSDESIGN", f"{cws_sched:.1f}"),
        ("RANGEDESIGN", f"{rng_sched:.2f}"),
        ("APPROACHDESIGN", f"{app_sched:.2f}"),
        ("CWSMIN", f"{b['cws_min_F']:.1f}"),
        ("CWSOFFSET", f"{b['cws_offset_F']:.1f}"),
        ("COC", f"{b['coc']:.2f}"),
        ("BASINCLR", "4.0"),
        ("EVAPMETHOD", "SATURATED-EXIT"),
        ("BASINHEATER", "NO"),
        ("BLOWDOWNCTRL", "YES"),
        ("EQUALIZING", "YES"),
    ]
    for k, v in plant_fields:
        msp.add_text(
            f"PLANT {k} {v}",
            height=1.2,
            dxfattribs={"layer": "M-CTWR-SCHD", "insert": (x_schd, y_cursor)},
        )
        y_cursor += dy

    # G-TBLK: title block with revision
    msp.add_lwpolyline(
        [(-10.0, -70.0), (180.0, -70.0), (180.0, -26.0), (-10.0, -26.0)],
        close=True,
        dxfattribs={"layer": "G-TBLK"},
    )
    tblk_lines = [
        "PAPAGO FEDERAL CENTER - CONDENSER WATER HEAT REJECTION REPLACEMENT",
        "Sandoval Klee Mechanical Engineers, PC",
        f"SHEET CT_SCHEDULE_{pk}",
        f"COOLING TOWER SCHEDULE AND ROOF LAYOUT - {pk} ({params.PLANTS[pk]['building']})",
        "REVISION C   DATE 2026-08-14   PLAN UNITS: FEET",
    ]
    ty = -32.0
    for line in tblk_lines:
        msp.add_text(line, height=2.0, dxfattribs={"layer": "G-TBLK", "insert": (-7.0, ty)})
        ty -= 4.5

    doc.saveas(out_path)


def main():
    with open("/tmp/project/results/selected_designs.json") as f:
        sel = json.load(f)
    w = weather.load_weather_summary()
    for pk in ["CUP", "ANNEX", "LAB"]:
        out_path = f"/tmp/project/results/CT_SCHEDULE_{pk}.dxf"
        build_schedule_dxf(pk, sel[pk], w, out_path)
        print("Wrote", out_path)


if __name__ == "__main__":
    main()
