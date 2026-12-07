"""
Independent end-to-end audit of output/submission.zip directly from the archive.
"""
import io
import math
import os
import re
import zipfile
import ezdxf
import openpyxl
import pandas as pd
import params


CELL_KEYS = {
    "MODEL", "GPM", "FANHP", "MOTOREFF", "MOTORPOLES", "MOTORENCL",
    "ELIMINATOR", "DRIFT", "MATERIAL", "OPWEIGHT", "SOUNDLW",
}
PLANT_KEYS = {
    "CELLS", "GPMTOTAL", "WBDESIGN", "CWSDESIGN", "RANGEDESIGN", "APPROACHDESIGN",
    "CWSMIN", "CWSOFFSET", "COC", "BASINCLR", "EVAPMETHOD", "BASINHEATER",
    "BLOWDOWNCTRL", "EQUALIZING",
}
DP_KEYS = [
    "DesignWetBulb_F", "DesignLoad_tons", "HeatRejection_BTUH", "CWFlow_gpm",
    "Range_F", "Approach_F", "CWS_F", "CWR_F", "WaterFlowRatio",
    "CellsInService", "RedundancyWetBulb_F", "RedundancyCapacity_tons", "DryBulb996_F",
]
OD_COLS = [
    "WetBulb_F", "DryBulb_F", "Hours", "Load_tons", "ChillersOn", "CellsOn",
    "CWFlow_gpm", "AirFlowRatio", "FanPLR", "Range_F", "CWS_F", "CWR_F",
    "ChillerkW", "FankW", "PumpkW", "TotalkW", "Makeup_gpm",
]
WB_KEYS = [
    "EvaporationMethod", "AnnualEvaporation_kgal", "AnnualDrift_kgal",
    "AnnualBlowdown_kgal", "AnnualMakeup_kgal", "PeakDayMakeup_gal",
    "CyclesOfConcentration", "MaxAllowableCOC", "ScalingIndexAtCWR",
]
EN_KEYS = [
    "AnnualChillerEnergy_kWh", "AnnualFanEnergy_kWh", "AnnualPumpEnergy_kWh",
    "AnnualPlantEnergy_kWh", "PeakCoincidentDemand_kW", "MCCSpareCapacity_kW",
]
LCC_KEYS = [
    "DiscountRate", "StudyPeriod_yr", "ConstructionPeriod_yr",
    "UPVStarElectricity", "UPVStarWater", "UPVNonFuel",
    "Investment_USD", "AnnualEnergyCost_USD", "AnnualWaterCost_USD", "AnnualOMCost_USD",
    "PVEnergy_USD", "PVWater_USD", "PVOM_USD", "PVReplacement_USD", "PVSalvage_USD",
    "LCC_USD", "BasicDesignLCC_USD", "NetSavings_USD",
]


def main():
    zip_path = os.path.join(params.OUT_DIR, "submission.zip")
    assert os.path.exists(zip_path), f"Missing {zip_path}"
    zf = zipfile.ZipFile(zip_path, "r")
    names = set(zf.namelist())
    expected = {
        "CT_SCHEDULE_CUP.dxf", "CT_SCHEDULE_ANNEX.dxf", "CT_SCHEDULE_LAB.dxf",
        "CT_CALC_CUP.xlsx", "CT_CALC_ANNEX.xlsx", "CT_CALC_LAB.xlsx",
        "constraint_register.csv", "design_basis.md",
    }
    assert names == expected, f"Zip contents mismatch: {names ^ expected}"
    print("PASS: All 8 expected files present at root of submission.zip")

    wb_data = {}
    dxf_data = {}

    for pk in ["CUP", "ANNEX", "LAB"]:
        p = params.PLANTS[pk]
        # Audit DXF
        dxf_bytes = zf.read(f"CT_SCHEDULE_{pk}.dxf")
        tmp_dxf = f"/tmp/audit_{pk}.dxf"
        with open(tmp_dxf, "wb") as tf:
            tf.write(dxf_bytes)
        doc = ezdxf.readfile(tmp_dxf)
        assert doc.header["$INSUNITS"] == 2, f"{pk} INSUNITS != 2"
        msp = doc.modelspace()

        schd = {}
        polys = []
        tblk_texts = []
        for e in msp:
            layer = e.dxf.layer
            if layer == "M-CTWR-SCHD" and e.dxftype() in ("TEXT", "MTEXT"):
                txt = e.dxf.text if e.dxftype() == "TEXT" else e.text
                parts = txt.strip().split()
                assert len(parts) == 3, f"{pk} bad schd text: {txt}"
                tag, key, val = parts
                schd.setdefault(tag, {})[key] = val
            elif layer == "M-CTWR-PLAN" and e.dxftype() == "LWPOLYLINE":
                assert e.closed, f"{pk} unclosed LWPOLYLINE"
                pts = list(e.get_points("xy"))
                xs = [pt[0] for pt in pts]
                ys = [pt[1] for pt in pts]
                polys.append((min(xs), min(ys), max(xs), max(ys)))
            elif layer == "G-TBLK" and e.dxftype() in ("TEXT", "MTEXT"):
                tblk_texts.append(e.dxf.text if e.dxftype() == "TEXT" else e.text)

        assert any("REVISION" in t.upper() for t in tblk_texts), f"{pk} G-TBLK missing revision"
        assert "PLANT" in schd and set(schd["PLANT"].keys()) == PLANT_KEYS, f"{pk} missing PLANT keys"
        n_cells = int(schd["PLANT"]["CELLS"])
        assert len(polys) == n_cells, f"{pk} polys {len(polys)} != CELLS {n_cells}"
        for i in range(1, n_cells + 1):
            tag = f"CT-{i}"
            assert tag in schd and set(schd[tag].keys()) == CELL_KEYS, f"{pk} missing keys for {tag}"

        mn = schd["CT-1"]["MODEL"]
        m = params.TOWER_MODELS[mn]
        clr = m["clr"]
        op_wt = float(schd["CT-1"]["OPWEIGHT"])
        zx0, zy0, zx1, zy1 = p["equip_zone"]
        for idx, (x0, y0, x1, y1) in enumerate(polys):
            assert x0 >= zx0 + clr - 1e-6 and y0 >= zy0 + clr - 1e-6
            assert x1 <= zx1 - clr + 1e-6 and y1 <= zy1 - clr + 1e-6
            w_rect, h_rect = x1 - x0, y1 - y0
            assert {round(w_rect, 2), round(h_rect, 2)} == {m["w"], m["l"]}, f"{pk} rect size mismatch"
            for (ox, oy) in p["oai_locations"]:
                dist = math.hypot(max(0.0, max(x0 - ox, ox - x1)), max(0.0, max(y0 - oy, oy - y1)))
                assert dist >= 25.0 - 1e-6, f"{pk} OAI dist {dist} < 25"
            # Must be entirely within one framing zone and <= max_psf
            psf = op_wt / (w_rect * h_rect)
            in_fz = False
            for fz in p["framing_zones"]:
                fx0, fy0, fx1, fy1 = fz["bounds"]
                if x0 >= fx0 - 1e-6 and y0 >= fy0 - 1e-6 and x1 <= fx1 + 1e-6 and y1 <= fy1 + 1e-6:
                    assert psf <= fz["max_psf"] + 1e-6, f"{pk} psf {psf} > {fz['max_psf']}"
                    in_fz = True
            assert in_fz, f"{pk} cell {idx+1} crosses framing zone boundary!"
        for i in range(len(polys)):
            for j in range(i + 1, len(polys)):
                dx = max(0.0, max(polys[i][0] - polys[j][2], polys[j][0] - polys[i][2]))
                dy = max(0.0, max(polys[i][1] - polys[j][3], polys[j][1] - polys[i][3]))
                assert max(dx, dy) >= clr - 1e-6, f"{pk} cell gap < {clr}"

        dxf_data[pk] = {"schd": schd, "polys": polys}

        # Audit XLSX
        xlsx_bytes = zf.read(f"CT_CALC_{pk}.xlsx")
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
        assert set(wb.sheetnames) == {"DesignPoint", "OffDesign", "WaterBalance", "Energy", "LifeCycleCost"}

        def read_kv(ws_name, expected_keys):
            ws = wb[ws_name]
            d = {}
            for r in ws.iter_rows(values_only=True):
                if r[0] is not None:
                    d[str(r[0]).strip()] = r[1]
            assert list(d.keys()) == expected_keys, f"{pk} {ws_name} keys mismatch"
            return d

        dp = read_kv("DesignPoint", DP_KEYS)
        wb_kv = read_kv("WaterBalance", WB_KEYS)
        en = read_kv("Energy", EN_KEYS)
        lcc = read_kv("LifeCycleCost", LCC_KEYS)

        od_df = pd.read_excel(io.BytesIO(xlsx_bytes), sheet_name="OffDesign")
        assert list(od_df.columns) == OD_COLS, f"{pk} OffDesign cols mismatch"
        assert len(od_df) >= 40 and not od_df.isna().any().any()
        assert abs(od_df["Hours"].sum() - 8760.0) < 1e-3

        # Consistency checks
        assert float(schd["PLANT"]["CWSDESIGN"]) >= dp["CWS_F"] - 1e-4
        assert dp["RedundancyCapacity_tons"] >= dp["DesignLoad_tons"] - 1e-4
        assert 0.75 <= dp["WaterFlowRatio"] <= 1.25
        assert od_df["Range_F"].min() >= 2.0 - 1e-3 and od_df["Range_F"].max() <= 40.0 + 1e-3
        assert od_df["CWS_F"].min() >= p["chiller_min_ecwt_F"] - 1e-4
        assert wb_kv["EvaporationMethod"].upper() == schd["PLANT"]["EVAPMETHOD"].upper()
        wb_sum = wb_kv["AnnualEvaporation_kgal"] + wb_kv["AnnualDrift_kgal"] + wb_kv["AnnualBlowdown_kgal"]
        assert abs(wb_sum - wb_kv["AnnualMakeup_kgal"]) < 1e-2
        assert wb_kv["CyclesOfConcentration"] <= wb_kv["MaxAllowableCOC"] + 1e-6
        assert wb_kv["ScalingIndexAtCWR"] >= 5.60 - 1e-4
        assert wb_kv["AnnualMakeup_kgal"] <= p["annual_water_alloc_kgal"]
        assert wb_kv["PeakDayMakeup_gal"] <= p["peak_day_alloc_gal"]
        en_sum = en["AnnualChillerEnergy_kWh"] + en["AnnualFanEnergy_kWh"] + en["AnnualPumpEnergy_kWh"]
        assert abs(en_sum - en["AnnualPlantEnergy_kWh"]) < 1.0
        assert abs(od_df["TotalkW"].max() - en["PeakCoincidentDemand_kW"]) < 1e-2
        assert en["PeakCoincidentDemand_kW"] <= en["MCCSpareCapacity_kW"]
        lcc_calc = lcc["Investment_USD"] + lcc["PVEnergy_USD"] + lcc["PVWater_USD"] + lcc["PVOM_USD"] + lcc["PVReplacement_USD"] - lcc["PVSalvage_USD"]
        assert abs(lcc_calc - lcc["LCC_USD"]) < 1.0
        assert abs((lcc["BasicDesignLCC_USD"] - lcc["LCC_USD"]) - lcc["NetSavings_USD"]) < 1.0
        assert lcc["NetSavings_USD"] > 0.0

        wb_data[pk] = {"dp": dp, "wb": wb_kv, "en": en, "lcc": lcc}
        print(f"PASS {pk}: DXF & XLSX verified | Peak={en['PeakCoincidentDemand_kW']:.2f}/{en['MCCSpareCapacity_kW']:.2f} kW | MU={wb_kv['AnnualMakeup_kgal']:.1f}/{p['annual_water_alloc_kgal']} kgal | NS=${lcc['NetSavings_USD']:,.2f}")

    # Audit constraint_register.csv
    reg_df = pd.read_csv(io.BytesIO(zf.read("constraint_register.csv")))
    assert list(reg_df.columns) == ["id", "document", "clause", "requirement", "value", "items_bound"]
    forbidden = ["UFC 3-400-02", "UFC 3-230-13", "85-3273-39", "REV B", "REVISION B"]
    for doc_val in reg_df["document"].astype(str):
        up = doc_val.upper()
        for fstr in forbidden:
            assert fstr not in up, f"Forbidden superseded/cancelled doc in register: {doc_val}"
    print(f"PASS constraint_register.csv: {len(reg_df)} rows, zero superseded/cancelled docs cited")

    # Audit design_basis.md
    db_txt = zf.read("design_basis.md").decode("utf-8")
    for pk in ["CUP", "ANNEX", "LAB"]:
        m_gc = re.search(rf"^GOVERNING CONSTRAINT {pk}: ([a-z ]+) \(relative margin ([0-9.]+)\)$", db_txt, re.M)
        assert m_gc, f"Missing GOVERNING CONSTRAINT line for {pk}"
        name, val = m_gc.group(1), float(m_gc.group(2))
        assert name in {
            "water allocation", "electrical capacity", "roof area",
            "structural capacity", "condenser flow limit", "tower capability",
        }
        print(f"PASS design_basis {pk}: {name} (margin {val:.4f})")
    for n in [1, 2, 3]:
        m_cf = re.search(rf"^CONFLICT {n}: ADOPTED .+ \| SET ASIDE .+$", db_txt, re.M)
        assert m_cf, f"Missing CONFLICT {n} line"
    print("PASS design_basis CONFLICT 1, 2, 3 lines verified")
    print("\nALL AUDIT CHECKS PASSED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
