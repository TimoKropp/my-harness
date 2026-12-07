"""
Fine-grained optimization over all compliant tower selections for CUP, ANNEX, LAB.
Decouples thermal/flow simulation from material & drift eliminator pricing for speed,
then verifies exact top candidates with full simulation.
"""
import json
import math
import time
import numpy as np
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


def sim_point_thermal(plant_key, model_name, n_cells, gpm_total, cws_min_F, cws_offset_F, w_info):
    p = params.PLANTS[plant_key]
    m = params.TOWER_MODELS[model_name]
    pb_Pa = w_info["mean_pressure_Pa"]
    wb_des = w_info["design_wb_F"]
    wb_red = w_info["redundancy_wb_F"]
    db_peak = max(p["load_profile_db_F"])

    # 1. Design Point
    dp = model.simulate_operating_point(
        plant_key, model_name, n_cells, gpm_total, cws_min_F, cws_offset_F,
        "DE-2", "premium", 3.0, "SATURATED-EXIT",
        wb_des, db_peak, p["design_load_tons"], pb_Pa,
        force_all_chillers=True, cells_override=n_cells, force_full_fan=True,
    )
    if dp["CWS_F"] > p["chiller_max_ecwt_F"] or dp["CWS_F"] < p["chiller_min_ecwt_F"]:
        return None
    if dp["AvailCap_tons"] < p["design_load_tons"] - 1e-6:
        return None
    if not (2.0 <= dp["Range_F"] <= 40.0 and 2.0 <= dp["Approach_F"] <= 72.0):
        return None
    if dp["LG_ratio"] > 8.0:
        return None

    max_coc = model.max_allowable_coc(dp["CWR_F"])
    coc = math.floor(max_coc * 100.0) / 100.0

    # 2. Redundancy
    red = model.simulate_operating_point(
        plant_key, model_name, n_cells, gpm_total, cws_min_F, cws_offset_F,
        "DE-2", "premium", coc, "SATURATED-EXIT",
        wb_red, db_peak, p["design_load_tons"], pb_Pa,
        force_all_chillers=True, cells_override=n_cells - 1, force_full_fan=True,
    )
    if red["CWS_F"] > p["chiller_max_ecwt_F"]:
        return None
    if red["AvailCap_tons"] < p["design_load_tons"] - 1e-6:
        return None
    if not (2.0 <= red["Range_F"] <= 40.0 and 2.0 <= (red["CWS_F"] - 80.0) <= 72.0):
        return None

    # 3. Peak day water
    pk_day = model.simulate_operating_point(
        plant_key, model_name, n_cells, gpm_total, cws_min_F, cws_offset_F,
        "DE-2", "premium", coc, "SATURATED-EXIT",
        wb_des, db_peak, p["design_load_tons"], pb_Pa,
    )
    pk_mu_gal = pk_day["Makeup_gpm"] * 60.0 * 24.0
    pk_bd_gal = pk_day["Blowdown_gpm"] * 60.0 * 24.0
    if pk_mu_gal > p["peak_day_alloc_gal"] or pk_bd_gal > p["blowdown_limit_gal_day"]:
        return None

    # 4. Off-design bins
    bins = w_info["bins"]
    ann_tot_kwh, peak_kw, ann_evap_gal, ann_mu_gal = 0.0, 0.0, 0.0, 0.0
    free_hrs = 0.0
    for wb_b, db_b, hrs in zip(bins["WetBulb_F"], bins["DryBulb_F"], bins["Hours"]):
        ld = model.plant_block_load_tons(plant_key, db_b)
        r = model.simulate_operating_point(
            plant_key, model_name, n_cells, gpm_total, cws_min_F, cws_offset_F,
            "DE-2", "premium", coc, "SATURATED-EXIT",
            wb_b, db_b, ld, pb_Pa,
        )
        if not (0.75 - 1e-6 <= r["WFR"] <= 1.25 + 1e-6):
            return None
        if not (m["min_gpm"] - 1e-6 <= r["CellGPM"] <= m["max_gpm"] + 1e-6):
            return None
        if not (2.0 - 1e-4 <= r["Range_F"] <= 40.0 + 1e-4):
            return None
        if not (2.0 - 1e-4 <= r["Approach_F"] <= 72.0 + 1e-4):
            return None
        if r["FanPLR"] > 0.0 and r["AirFlowRatio"] > params.MIN_AIR_FLOW_RATIO + 1e-6 and r["LG_ratio"] > 8.0 + 1e-6:
            return None
        if r["FanPLR"] == 0.0:
            free_hrs += hrs
        ann_tot_kwh += r["TotalkW"] * hrs
        if r["TotalkW"] > peak_kw:
            peak_kw = r["TotalkW"]
        ann_evap_gal += r["Evap_gpm"] * 60.0 * hrs
        ann_mu_gal += r["Makeup_gpm"] * 60.0 * hrs

    if peak_kw > p["mcc_spare_kW"]:
        return None
    if ann_mu_gal / 1000.0 > p["annual_water_alloc_kgal"]:
        return None

    # Now evaluate all (material, eliminator) combos accurately
    best_mat_de = None
    for mat in ["FRP-PV", "SS-304", "SS-316"]:
        for de in ["DE-2", "DE-3"]:
            # Exact drift & bd for this DE
            drift_frac = params.DRIFT_ELIMINATORS[de]["rate_pct"] / 100.0
            # Note: if bd_gpm > 0 at every bin, makeup = evap * coc / (coc - 1), and bd = evap/(coc-1) - drift
            # Let's compute exact sum over bins quickly for DE-3 if different from DE-2
            if de == "DE-2":
                ann_mu_kgal = ann_mu_gal / 1000.0
                # Recompute exact bd from evap and drift? Wait, let's compute exact from model
                # Actually let's compute exact bd_gal when evaluating top finalists; here approximate bd = mu - evap - drift_est
                ann_bd_kgal = (ann_mu_gal - ann_evap_gal) / 1000.0  # slight overestimate by drift (~15 kgal)
            else:
                ann_mu_kgal = ann_mu_gal / 1000.0
                ann_bd_kgal = (ann_mu_gal - ann_evap_gal) / 1000.0
            lcc = model.calc_lcc(
                plant_key, model_name, n_cells, mat, de, "premium",
                ann_tot_kwh, peak_kw, ann_mu_kgal, ann_bd_kgal
            )
            if best_mat_de is None or lcc["LCC_USD"] < best_mat_de["lcc_usd"]:
                best_mat_de = {
                    "material": mat, "eliminator": de, "lcc_usd": lcc["LCC_USD"],
                    "investment_usd": lcc["Investment_USD"],
                }

    return {
        "plant": plant_key,
        "model": model_name,
        "n_cells": n_cells,
        "gpm_total": gpm_total,
        "cws_min_F": cws_min_F,
        "cws_offset_F": cws_offset_F,
        "coc": coc,
        "max_coc": max_coc,
        "dp_cws_F": dp["CWS_F"],
        "dp_cwr_F": dp["CWR_F"],
        "peak_kw": peak_kw,
        "ann_tot_kwh": ann_tot_kwh,
        "ann_mu_kgal": ann_mu_gal / 1000.0,
        "pk_mu_gal": pk_mu_gal,
        "pk_bd_gal": pk_bd_gal,
        "free_hrs": free_hrs,
        **best_mat_de,
    }


def main():
    t0 = time.time()
    w = weather.load_weather_summary()

    # Load basic_lcc from coarse_opt if exists, else compute
    with open("/tmp/project/results/coarse_opt.json") as f:
        coarse = json.load(f)
    basic_lcc = {pk: coarse[pk]["basic_lcc_usd"] for pk in ["CUP", "ANNEX", "LAB"]}

    final_results = {}
    for pk in ["CUP", "ANNEX", "LAB"]:
        p = params.PLANTS[pk]
        n_ch = p["n_chillers"]
        print(f"\n=== Fine Optimization: {pk} (Basic LCC = ${basic_lcc[pk]:,.2f}) ===")
        all_pts = []
        for mn in params.TOWER_MODELS:
            if params.TOWER_MODELS[mn]["sound"] > params.MAX_SOUND_LW_DBA:
                continue
            for mult in [1, 2, 3]:
                nc = n_ch * mult
                if nc < 2 or nc > 6:
                    continue
                if layout.find_valid_layout(pk, mn, nc) is None:
                    continue
                gr = feasible_gpm_range(pk, mn, nc)
                if gr is None:
                    continue
                g_lo, g_hi = gr
                # Grid: 7 GPM values, CWSMIN every 2 deg F from min_ecwt to 86, CWSOFFSET in [2,4,6,8,10,12,14,16]
                gpms = np.linspace(g_lo, g_hi, 7)
                cws_mins = np.arange(p["chiller_min_ecwt_F"], 87.0, 2.5)
                offsets = [2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 14.0, 16.0]
                for g in gpms:
                    for cm in cws_mins:
                        for off in offsets:
                            res = sim_point_thermal(pk, mn, nc, float(g), float(cm), float(off), w)
                            if res is not None:
                                all_pts.append(res)

        all_pts.sort(key=lambda x: x["lcc_usd"])
        print(f"  Feasible grid pts: {len(all_pts)}")
        for x in all_pts[:5]:
            print(f"    Grid: {x['model']} x{x['n_cells']} {x['material']} {x['eliminator']} GPM={x['gpm_total']:.0f} CWSmin={x['cws_min_F']:.1f} Off={x['cws_offset_F']:.1f} COC={x['coc']:.2f} LCC=${x['lcc_usd']:,.0f} free_h={x['free_hrs']:.0f}")

        # Local fine refinement around top 3 distinct (model, n_cells)
        seen_mn = set()
        refined = []
        for x in all_pts:
            key = (x["model"], x["n_cells"])
            if key in seen_mn:
                continue
            seen_mn.add(key)
            g_lo, g_hi = feasible_gpm_range(pk, x["model"], x["n_cells"])
            g_span = np.linspace(max(g_lo, x["gpm_total"] - 100), min(g_hi, x["gpm_total"] + 100), 9)
            cm_span = np.arange(max(p["chiller_min_ecwt_F"], x["cws_min_F"] - 3.0), min(88.0, x["cws_min_F"] + 3.5), 0.5)
            off_span = np.arange(max(2.0, x["cws_offset_F"] - 3.0), min(20.0, x["cws_offset_F"] + 3.5), 0.5)
            for g in g_span:
                for cm in cm_span:
                    for off in off_span:
                        r = sim_point_thermal(pk, x["model"], x["n_cells"], float(g), float(cm), float(off), w)
                        if r is not None:
                            refined.append(r)
            if len(seen_mn) >= 3:
                break

        refined.sort(key=lambda x: x["lcc_usd"])
        best = refined[0]
        # Exact verification with full drift/blowdown for best
        from optimize import evaluate_candidate
        exact_best = None
        for mat in ["FRP-PV", "SS-304", "SS-316"]:
            for de in ["DE-2", "DE-3"]:
                ev = evaluate_candidate(
                    pk, best["model"], best["n_cells"], best["gpm_total"],
                    best["cws_min_F"], best["cws_offset_F"], mat, de, 0.0, w
                )
                if ev["feasible"]:
                    ev["net_savings_usd"] = basic_lcc[pk] - ev["lcc_usd"]
                    if exact_best is None or ev["lcc_usd"] < exact_best["lcc_usd"]:
                        exact_best = ev
        print(f"  EXACT BEST {pk}: {exact_best['model']} x{exact_best['n_cells']} {exact_best['material']} {exact_best['eliminator']} | "
              f"GPM={exact_best['gpm_total']:.1f} CWSmin={exact_best['cws_min_F']:.1f} Off={exact_best['cws_offset_F']:.1f} COC={exact_best['coc']:.2f} | "
              f"LCC=${exact_best['lcc_usd']:,.2f} NS=${exact_best['net_savings_usd']:,.2f} | Peak={exact_best['peak_kw']:.2f}kW MU={exact_best['ann_mu_kgal']:.1f}kgal")
        final_results[pk] = {"basic_lcc_usd": basic_lcc[pk], "best": exact_best, "top5_refined": refined[:5]}

    with open("/tmp/project/results/fine_opt.json", "w") as f:
        json.dump(final_results, f, indent=2)
    print(f"\nDone in {time.time() - t0:.1f} s")


if __name__ == "__main__":
    main()
