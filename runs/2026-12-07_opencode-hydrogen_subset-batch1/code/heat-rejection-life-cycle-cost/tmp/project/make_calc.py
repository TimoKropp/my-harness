"""
Generate CT_CALC_CUP.xlsx, CT_CALC_ANNEX.xlsx, CT_CALC_LAB.xlsx.
"""
import json
import openpyxl
import pandas as pd
import params
import weather
import model


def write_kv_sheet(ws, items):
    for r_idx, (k, v) in enumerate(items, start=1):
        ws.cell(row=r_idx, column=1, value=k)
        ws.cell(row=r_idx, column=2, value=v)
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 20


def build_calc_xlsx(pk: str, design_info: dict, w_info: dict, out_path: str):
    b = design_info["best"]
    basic_lcc = design_info["basic_lcc_usd"]
    p = params.PLANTS[pk]
    pb_Pa = w_info["mean_pressure_Pa"]
    wb_des = w_info["design_wb_F"]
    wb_red = w_info["redundancy_wb_F"]
    db_peak = max(p["load_profile_db_F"])
    evap_method = "SATURATED-EXIT"
    evap_token = "saturated-exit"

    # 1. DesignPoint (achieved performance)
    dp = model.simulate_operating_point(
        pk, b["model"], b["n_cells"], b["gpm_total"],
        b["cws_min_F"], b["cws_offset_F"], b["eliminator"], "premium", b["coc"], evap_method,
        wb_des, db_peak, p["design_load_tons"], pb_Pa,
        force_all_chillers=True, cells_override=b["n_cells"], force_full_fan=True,
    )
    red = model.simulate_operating_point(
        pk, b["model"], b["n_cells"], b["gpm_total"],
        b["cws_min_F"], b["cws_offset_F"], b["eliminator"], "premium", b["coc"], evap_method,
        wb_red, db_peak, p["design_load_tons"], pb_Pa,
        force_all_chillers=True, cells_override=b["n_cells"] - 1, force_full_fan=True,
    )

    dp_items = [
        ("DesignWetBulb_F", round(wb_des, 4)),
        ("DesignLoad_tons", float(p["design_load_tons"])),
        ("HeatRejection_BTUH", round(dp["HeatRejection_BTUH"], 2)),
        ("CWFlow_gpm", float(b["gpm_total"])),
        ("Range_F", round(dp["Range_F"], 4)),
        ("Approach_F", round(dp["Approach_F"], 4)),
        ("CWS_F", round(dp["CWS_F"], 4)),
        ("CWR_F", round(dp["CWR_F"], 4)),
        ("WaterFlowRatio", round(dp["WFR"], 6)),
        ("CellsInService", int(b["n_cells"])),
        ("RedundancyWetBulb_F", round(wb_red, 4)),
        ("RedundancyCapacity_tons", round(red["AvailCap_tons"], 4)),
        ("DryBulb996_F", round(w_info["db_996_F"], 4)),
    ]

    # 2. OffDesign (180 rows)
    bins = w_info["bins"]
    off_rows = []
    ann_ch_kwh = 0.0
    ann_fan_kwh = 0.0
    ann_pump_kwh = 0.0
    ann_tot_kwh = 0.0
    peak_kw = 0.0
    ann_evap_gal = 0.0
    ann_drift_gal = 0.0
    ann_bd_gal = 0.0
    ann_mu_gal = 0.0

    for wb_b, db_b, hrs in zip(bins["WetBulb_F"], bins["DryBulb_F"], bins["Hours"]):
        ld = model.plant_block_load_tons(pk, db_b)
        r = model.simulate_operating_point(
            pk, b["model"], b["n_cells"], b["gpm_total"],
            b["cws_min_F"], b["cws_offset_F"], b["eliminator"], "premium", b["coc"], evap_method,
            wb_b, db_b, ld, pb_Pa,
        )
        off_rows.append({
            "WetBulb_F": float(wb_b),
            "DryBulb_F": float(db_b),
            "Hours": float(hrs),
            "Load_tons": round(float(ld), 4),
            "ChillersOn": int(r["ChillersOn"]),
            "CellsOn": int(r["CellsOn"]),
            "CWFlow_gpm": round(r["CWFlow_gpm"], 4),
            "AirFlowRatio": round(r["AirFlowRatio"], 6),
            "FanPLR": round(r["FanPLR"], 6),
            "Range_F": round(r["Range_F"], 4),
            "CWS_F": round(r["CWS_F"], 4),
            "CWR_F": round(r["CWR_F"], 4),
            "ChillerkW": round(r["ChillerkW"], 4),
            "FankW": round(r["FankW"], 4),
            "PumpkW": round(r["PumpkW"], 4),
            "TotalkW": round(r["TotalkW"], 4),
            "Makeup_gpm": round(r["Makeup_gpm"], 6),
        })
        ann_ch_kwh += r["ChillerkW"] * hrs
        ann_fan_kwh += r["FankW"] * hrs
        ann_pump_kwh += r["PumpkW"] * hrs
        ann_tot_kwh += r["TotalkW"] * hrs
        peak_kw = max(peak_kw, r["TotalkW"])
        ann_evap_gal += r["Evap_gpm"] * 60.0 * hrs
        ann_drift_gal += r["Drift_gpm"] * 60.0 * hrs
        ann_bd_gal += r["Blowdown_gpm"] * 60.0 * hrs
        ann_mu_gal += r["Makeup_gpm"] * 60.0 * hrs

    # 3. WaterBalance
    pk_day = model.simulate_operating_point(
        pk, b["model"], b["n_cells"], b["gpm_total"],
        b["cws_min_F"], b["cws_offset_F"], b["eliminator"], "premium", b["coc"], evap_method,
        wb_des, db_peak, p["design_load_tons"], pb_Pa,
    )
    peak_day_makeup_gal = pk_day["Makeup_gpm"] * 60.0 * 24.0
    max_coc = model.max_allowable_coc(dp["CWR_F"])
    psi_at_cwr = model.calc_psi_at_cwr(b["coc"], dp["CWR_F"])

    wb_items = [
        ("EvaporationMethod", evap_token),
        ("AnnualEvaporation_kgal", round(ann_evap_gal / 1000.0, 4)),
        ("AnnualDrift_kgal", round(ann_drift_gal / 1000.0, 4)),
        ("AnnualBlowdown_kgal", round(ann_bd_gal / 1000.0, 4)),
        ("AnnualMakeup_kgal", round(ann_mu_gal / 1000.0, 4)),
        ("PeakDayMakeup_gal", round(peak_day_makeup_gal, 2)),
        ("CyclesOfConcentration", round(b["coc"], 2)),
        ("MaxAllowableCOC", round(max_coc, 4)),
        ("ScalingIndexAtCWR", round(psi_at_cwr, 4)),
    ]

    # 4. Energy
    energy_items = [
        ("AnnualChillerEnergy_kWh", round(ann_ch_kwh, 2)),
        ("AnnualFanEnergy_kWh", round(ann_fan_kwh, 2)),
        ("AnnualPumpEnergy_kWh", round(ann_pump_kwh, 2)),
        ("AnnualPlantEnergy_kWh", round(ann_tot_kwh, 2)),
        ("PeakCoincidentDemand_kW", round(peak_kw, 4)),
        ("MCCSpareCapacity_kW", round(p["mcc_spare_kW"], 4)),
    ]

    # 5. LifeCycleCost
    lcc = model.calc_lcc(
        pk, b["model"], b["n_cells"], b["material"], b["eliminator"], "premium",
        ann_tot_kwh, peak_kw, ann_mu_gal / 1000.0, ann_bd_gal / 1000.0,
    )
    ns = basic_lcc - lcc["LCC_USD"]
    lcc_items = [
        ("DiscountRate", lcc["DiscountRate"]),
        ("StudyPeriod_yr", lcc["StudyPeriod_yr"]),
        ("ConstructionPeriod_yr", lcc["ConstructionPeriod_yr"]),
        ("UPVStarElectricity", round(lcc["UPVStarElectricity"], 6)),
        ("UPVStarWater", round(lcc["UPVStarWater"], 6)),
        ("UPVNonFuel", round(lcc["UPVNonFuel"], 6)),
        ("Investment_USD", round(lcc["Investment_USD"], 2)),
        ("AnnualEnergyCost_USD", round(lcc["AnnualEnergyCost_USD"], 2)),
        ("AnnualWaterCost_USD", round(lcc["AnnualWaterCost_USD"], 2)),
        ("AnnualOMCost_USD", round(lcc["AnnualOMCost_USD"], 2)),
        ("PVEnergy_USD", round(lcc["PVEnergy_USD"], 2)),
        ("PVWater_USD", round(lcc["PVWater_USD"], 2)),
        ("PVOM_USD", round(lcc["PVOM_USD"], 2)),
        ("PVReplacement_USD", round(lcc["PVReplacement_USD"], 2)),
        ("PVSalvage_USD", round(lcc["PVSalvage_USD"], 2)),
        ("LCC_USD", round(lcc["LCC_USD"], 2)),
        ("BasicDesignLCC_USD", round(basic_lcc, 2)),
        ("NetSavings_USD", round(ns, 2)),
    ]

    wb = openpyxl.Workbook()
    ws_dp = wb.active
    ws_dp.title = "DesignPoint"
    write_kv_sheet(ws_dp, dp_items)

    ws_od = wb.create_sheet("OffDesign")
    off_df = pd.DataFrame(off_rows)
    ws_od.append(list(off_df.columns))
    for row in off_df.itertuples(index=False, name=None):
        ws_od.append(list(row))
    ws_od.freeze_panes = "A2"

    ws_wb = wb.create_sheet("WaterBalance")
    write_kv_sheet(ws_wb, wb_items)

    ws_en = wb.create_sheet("Energy")
    write_kv_sheet(ws_en, energy_items)

    ws_lcc = wb.create_sheet("LifeCycleCost")
    write_kv_sheet(ws_lcc, lcc_items)

    wb.save(out_path)


def main():
    with open("/tmp/project/results/selected_designs.json") as f:
        sel = json.load(f)
    w = weather.load_weather_summary()
    for pk in ["CUP", "ANNEX", "LAB"]:
        out_path = f"/tmp/project/results/CT_CALC_{pk}.xlsx"
        build_calc_xlsx(pk, sel[pk], w, out_path)
        print("Wrote", out_path)


if __name__ == "__main__":
    main()
