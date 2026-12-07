"""
Exhaustive feasibility check and LCC optimization for CUP, ANNEX, and LAB.
Saves optimization results to /tmp/project/results/opt_results.json.
"""
import json
import math
import time
import numpy as np
import pandas as pd
import params
import weather
import model
import layout


def feasible_gpm_range(plant_key: str, model_name: str, n_cells: int):
    p = params.PLANTS[plant_key]
    m = params.TOWER_MODELS[model_name]
    n_ch = p["n_chillers"]
    nom = m["nom_gpm"]
    c_min = max(m["min_gpm"], params.YORKCALC_LIMITS["min_wfr"] * nom)
    c_max = min(m["max_gpm"], params.YORKCALC_LIMITS["max_wfr"] * nom)

    lo = max(n_ch * p["chiller_min_flow_gpm"], n_cells * c_min, (n_cells - 1) * c_min)
    hi = min(n_ch * p["chiller_max_flow_gpm"], n_cells * c_max, (n_cells - 1) * c_max)
    return (lo, hi) if lo <= hi + 1e-6 else None


def evaluate_candidate(
    plant_key: str,
    model_name: str,
    n_cells: int,
    gpm_total: float,
    cws_min_F: float,
    cws_offset_F: float,
    material: str,
    eliminator: str,
    coc_offset: float,  # e.g. 0.005 below max_allowable_coc, or exact rounded down to 0.01
    weather_info: dict,
    evap_method: str = "SATURATED-EXIT",
    motor_tier: str = "premium",
):
    p = params.PLANTS[plant_key]
    m = params.TOWER_MODELS[model_name]
    pb_Pa = weather_info["mean_pressure_Pa"]
    wb_des = weather_info["design_wb_F"]
    wb_red = weather_info["redundancy_wb_F"]
    db_peak = max(p["load_profile_db_F"])

    # 1. Design Point (preliminary with dummy coc=3.0 to get CWR_F, since CWR_F doesn't depend on COC)
    dp = model.simulate_operating_point(
        plant_key, model_name, n_cells, gpm_total, cws_min_F, cws_offset_F,
        eliminator, motor_tier, 3.0, evap_method,
        wb_des, db_peak, p["design_load_tons"], pb_Pa,
        force_all_chillers=True, cells_override=n_cells, force_full_fan=True,
    )
    if dp["CWS_F"] > p["chiller_max_ecwt_F"] or dp["CWS_F"] < p["chiller_min_ecwt_F"]:
        return {"feasible": False, "reason": f"DP CWS {dp['CWS_F']:.2f} out of bounds"}
    if dp["AvailCap_tons"] < p["design_load_tons"] - 1e-6:
        return {"feasible": False, "reason": f"DP AvailCap {dp['AvailCap_tons']:.1f} < {p['design_load_tons']}"}
    if not (2.0 <= dp["Range_F"] <= 40.0 and 2.0 <= dp["Approach_F"] <= 72.0):
        return {"feasible": False, "reason": f"DP Range/App out of bounds: {dp['Range_F']:.2f}, {dp['Approach_F']:.2f}"}
    if dp["LG_ratio"] > 8.0:
        return {"feasible": False, "reason": f"DP L/G {dp['LG_ratio']:.2f} > 8"}

    # Max allowable COC at DesignPoint CWR_F
    max_coc = model.max_allowable_coc(dp["CWR_F"])
    coc = math.floor((max_coc - coc_offset) * 100.0) / 100.0
    if coc < 1.5:
        return {"feasible": False, "reason": f"COC too low: {coc}"}

    # 2. Redundancy (n_cells - 1, wb_red, DesignLoad, full fan speed)
    red = model.simulate_operating_point(
        plant_key, model_name, n_cells, gpm_total, cws_min_F, cws_offset_F,
        eliminator, motor_tier, coc, evap_method,
        wb_red, db_peak, p["design_load_tons"], pb_Pa,
        force_all_chillers=True, cells_override=n_cells - 1, force_full_fan=True,
    )
    if red["CWS_F"] > p["chiller_max_ecwt_F"]:
        return {"feasible": False, "reason": f"Redundancy CWS {red['CWS_F']:.2f} > 95"}
    if red["AvailCap_tons"] < p["design_load_tons"] - 1e-6:
        return {"feasible": False, "reason": f"Redundancy Cap {red['AvailCap_tons']:.1f} < {p['design_load_tons']}"}
    if not (2.0 <= red["Range_F"] <= 40.0 and 2.0 <= (red["CWS_F"] - 80.0) <= 72.0):
        return {"feasible": False, "reason": f"Redundancy Range/App out of bounds"}

    # 3. Peak-day water check (24h at wb_des, db_peak, DesignLoad, controlled as scheduled)
    pk_day = model.simulate_operating_point(
        plant_key, model_name, n_cells, gpm_total, cws_min_F, cws_offset_F,
        eliminator, motor_tier, coc, evap_method,
        wb_des, db_peak, p["design_load_tons"], pb_Pa,
        force_all_chillers=False, cells_override=None, force_full_fan=False,
    )
    peak_day_makeup_gal = pk_day["Makeup_gpm"] * 60.0 * 24.0
    peak_day_bd_gal = pk_day["Blowdown_gpm"] * 60.0 * 24.0
    if peak_day_makeup_gal > p["peak_day_alloc_gal"] + 1e-6:
        return {"feasible": False, "reason": f"PeakDayMakeup {peak_day_makeup_gal:.0f} > {p['peak_day_alloc_gal']}"}
    if peak_day_bd_gal > p["blowdown_limit_gal_day"] + 1e-6:
        return {"feasible": False, "reason": f"PeakDayBD {peak_day_bd_gal:.0f} > {p['blowdown_limit_gal_day']}"}

    # 4. OffDesign scenario bins
    bins = weather_info["bins"]
    ann_ch_kwh = 0.0
    ann_fan_kwh = 0.0
    ann_pump_kwh = 0.0
    ann_tot_kwh = 0.0
    peak_kw = 0.0
    ann_evap_gal = 0.0
    ann_drift_gal = 0.0
    ann_bd_gal = 0.0
    ann_mu_gal = 0.0
    ann_mu_sat_gal = 0.0
    ann_bd_sat_gal = 0.0

    nom_gpm = m["nom_gpm"]
    for wb_b, db_b, hrs in zip(bins["WetBulb_F"], bins["DryBulb_F"], bins["Hours"]):
        ld = model.plant_block_load_tons(plant_key, db_b)
        r = model.simulate_operating_point(
            plant_key, model_name, n_cells, gpm_total, cws_min_F, cws_offset_F,
            eliminator, motor_tier, coc, evap_method,
            wb_b, db_b, ld, pb_Pa,
        )
        # Validity envelope checks (DC-02 6.8)
        if not (0.75 - 1e-6 <= r["WFR"] <= 1.25 + 1e-6):
            return {"feasible": False, "reason": f"Bin WFR {r['WFR']:.3f} out of [0.75, 1.25]"}
        if not (m["min_gpm"] - 1e-6 <= r["CellGPM"] <= m["max_gpm"] + 1e-6):
            return {"feasible": False, "reason": f"Bin CellGPM {r['CellGPM']:.1f} out of bounds"}
        if not (2.0 - 1e-4 <= r["Range_F"] <= 40.0 + 1e-4):
            return {"feasible": False, "reason": f"Bin Range {r['Range_F']:.2f} out of [2, 40]"}
        if not (2.0 - 1e-4 <= r["Approach_F"] <= 72.0 + 1e-4):
            return {"feasible": False, "reason": f"Bin Approach {r['Approach_F']:.2f} out of [2, 72]"}
        if r["FanPLR"] > 0.0 and r["AirFlowRatio"] > params.MIN_AIR_FLOW_RATIO + 1e-6 and r["LG_ratio"] > 8.0 + 1e-6:
            return {"feasible": False, "reason": f"Bin L/G {r['LG_ratio']:.2f} > 8"}

        ann_ch_kwh += r["ChillerkW"] * hrs
        ann_fan_kwh += r["FankW"] * hrs
        ann_pump_kwh += r["PumpkW"] * hrs
        ann_tot_kwh += r["TotalkW"] * hrs
        if r["TotalkW"] > peak_kw:
            peak_kw = r["TotalkW"]
        ann_evap_gal += r["Evap_gpm"] * 60.0 * hrs
        ann_drift_gal += r["Drift_gpm"] * 60.0 * hrs
        ann_bd_gal += r["Blowdown_gpm"] * 60.0 * hrs
        ann_mu_gal += r["Makeup_gpm"] * 60.0 * hrs
        ann_mu_sat_gal += r["Makeup_sat_gpm"] * 60.0 * hrs
        ann_bd_sat_gal += r["Blowdown_sat_gpm"] * 60.0 * hrs

    if peak_kw > p["mcc_spare_kW"] + 1e-6:
        return {"feasible": False, "reason": f"Peak kW {peak_kw:.2f} > MCC {p['mcc_spare_kW']:.2f}"}
    ann_mu_kgal = ann_mu_gal / 1000.0
    if ann_mu_kgal > p["annual_water_alloc_kgal"] + 1e-6:
        return {"feasible": False, "reason": f"Annual Makeup {ann_mu_kgal:.1f} > {p['annual_water_alloc_kgal']}"}

    lcc = model.calc_lcc(
        plant_key, model_name, n_cells, material, eliminator, motor_tier,
        ann_tot_kwh, peak_kw, ann_mu_sat_gal / 1000.0, ann_bd_sat_gal / 1000.0,
    )
    return {
        "feasible": True,
        "plant": plant_key,
        "model": model_name,
        "n_cells": n_cells,
        "gpm_total": gpm_total,
        "cws_min_F": cws_min_F,
        "cws_offset_F": cws_offset_F,
        "material": material,
        "eliminator": eliminator,
        "coc": coc,
        "max_coc": max_coc,
        "dp_cws_F": dp["CWS_F"],
        "dp_cwr_F": dp["CWR_F"],
        "dp_range_F": dp["Range_F"],
        "dp_approach_F": dp["Approach_F"],
        "dp_wfr": dp["WFR"],
        "red_cws_F": red["CWS_F"],
        "red_cap_tons": red["AvailCap_tons"],
        "peak_kw": peak_kw,
        "ann_tot_kwh": ann_tot_kwh,
        "ann_mu_kgal": ann_mu_kgal,
        "peak_day_makeup_gal": peak_day_makeup_gal,
        "peak_day_bd_gal": peak_day_bd_gal,
        "lcc_usd": lcc["LCC_USD"],
        "investment_usd": lcc["Investment_USD"],
        "pv_energy_usd": lcc["PVEnergy_USD"],
        "pv_water_usd": lcc["PVWater_USD"],
        "pv_om_usd": lcc["PVOM_USD"],
        "pv_rep_usd": lcc["PVReplacement_USD"],
        "pv_salv_usd": lcc["PVSalvage_USD"],
    }


def main():
    t0 = time.time()
    w = weather.load_weather_summary()

    # Compute Basic Design LCC for all 3 plants
    basic_lcc = {}
    for pk in ["CUP", "ANNEX", "LAB"]:
        bd = params.PLANTS[pk]["basic_design"]
        bins = w["bins"]
        ann_tot_kwh, peak_kw, ann_mu_sat_gal, ann_bd_sat_gal = 0.0, 0.0, 0.0, 0.0
        for wb_b, db_b, hrs in zip(bins["WetBulb_F"], bins["DryBulb_F"], bins["Hours"]):
            ld = model.plant_block_load_tons(pk, db_b)
            r = model.simulate_operating_point(
                pk, bd["model"], bd["cells"], bd["gpm_total"],
                bd["cws_min_F"], bd["cws_offset_F"], bd["eliminator"], bd["motor_tier"], bd["coc"],
                "SATURATED-EXIT", wb_b, db_b, ld, w["mean_pressure_Pa"]
            )
            ann_tot_kwh += r["TotalkW"] * hrs
            peak_kw = max(peak_kw, r["TotalkW"])
            ann_mu_sat_gal += r["Makeup_sat_gpm"] * 60.0 * hrs
            ann_bd_sat_gal += r["Blowdown_sat_gpm"] * 60.0 * hrs
        lcc = model.calc_lcc(
            pk, bd["model"], bd["cells"], bd["material"], bd["eliminator"], bd["motor_tier"],
            ann_tot_kwh, peak_kw, ann_mu_sat_gal / 1000.0, ann_bd_sat_gal / 1000.0
        )
        basic_lcc[pk] = lcc["LCC_USD"]
        print(f"BasicDesign {pk}: LCC = ${lcc['LCC_USD']:,.2f}")

    best_per_plant = {}
    for pk in ["CUP", "ANNEX", "LAB"]:
        p = params.PLANTS[pk]
        n_ch = p["n_chillers"]
        print(f"\n=== Optimizing {pk} ===")
        candidates = []
        for mn in params.TOWER_MODELS:
            if params.TOWER_MODELS[mn]["sound"] > params.MAX_SOUND_LW_DBA:
                continue
            for mult in [1, 2, 3]:
                nc = n_ch * mult
                if nc < 2 or nc > 6:
                    continue
                lay = layout.find_valid_layout(pk, mn, nc)
                if lay is None:
                    continue
                gr = feasible_gpm_range(pk, mn, nc)
                if gr is None:
                    continue
                g_lo, g_hi = gr
                print(f"  Candidate {mn} x {nc}: GPM [{g_lo:.0f}, {g_hi:.0f}], struct_m={lay['struct_margin']:.4f}, roof_m={lay['roof_area_margin']:.4f}")
                # Coarse grid on GPM (5 pts), CWSMIN (3 pts), CWSOFFSET (3 pts)
                gpms = np.linspace(g_lo, g_hi, 5)
                cws_mins = sorted(set([p["chiller_min_ecwt_F"], max(p["chiller_min_ecwt_F"], 65.0), max(p["chiller_min_ecwt_F"], 75.0)]))
                offsets = [2.0, 5.0, 8.0]
                for g in gpms:
                    for cm in cws_mins:
                        for off in offsets:
                            # Test FRP-PV + DE-2 first (cheapest compliant material/DE) and SS-304 + DE-2
                            for mat in ["FRP-PV", "SS-304", "SS-316"]:
                                for de in ["DE-2", "DE-3"]:
                                    res = evaluate_candidate(
                                        pk, mn, nc, float(g), float(cm), float(off),
                                        mat, de, 0.0, w
                                    )
                                    if res["feasible"]:
                                        res["net_savings_usd"] = basic_lcc[pk] - res["lcc_usd"]
                                        candidates.append(res)

        candidates.sort(key=lambda x: x["lcc_usd"])
        print(f"  Found {len(candidates)} feasible coarse points. Top 5:")
        for c in candidates[:5]:
            print(
                f"    {c['model']} x{c['n_cells']} {c['material']} {c['eliminator']} | "
                f"GPM={c['gpm_total']:.0f} CWSmin={c['cws_min_F']:.1f} Off={c['cws_offset_F']:.1f} COC={c['coc']:.2f} | "
                f"LCC=${c['lcc_usd']:,.0f} NS=${c['net_savings_usd']:,.0f} Peak={c['peak_kw']:.1f}kW MU={c['ann_mu_kgal']:.0f}kgal"
            )
        best_per_plant[pk] = {
            "basic_lcc_usd": basic_lcc[pk],
            "top_coarse": candidates[:10],
        }

    with open("/tmp/project/results/coarse_opt.json", "w") as f:
        json.dump(best_per_plant, f, indent=2)
    print(f"\nDone in {time.time() - t0:.1f} s")


if __name__ == "__main__":
    main()
