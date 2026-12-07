"""
Local coordinate refinement and full constraint/margin audit for CUP, ANNEX, LAB.
Saves final verified selections to /tmp/project/results/selected_designs.json.
"""
import json
import math
import time
import numpy as np
import params
import weather
import model
import layout
from optimize import evaluate_candidate
from optimize_fine import feasible_gpm_range


def refine_plant(pk: str, init_best: dict, basic_lcc: float, w: dict) -> dict:
    p = params.PLANTS[pk]
    mn = init_best["model"]
    nc = init_best["n_cells"]
    mat = init_best["material"]
    de = init_best["eliminator"]
    g_lo, g_hi = feasible_gpm_range(pk, mn, nc)

    cur = init_best
    # Coordinate search on (gpm, cws_min, cws_offset)
    for step_g, step_t in [(20.0, 0.5), (5.0, 0.2), (1.0, 0.1)]:
        improved = True
        while improved:
            improved = False
            g0, cm0, off0 = cur["gpm_total"], cur["cws_min_F"], cur["cws_offset_F"]
            trials = [
                (g0 + dg, cm0, off0) for dg in (-step_g, step_g) if g_lo - 1e-6 <= g0 + dg <= g_hi + 1e-6
            ] + [
                (g0, cm0 + dt, off0) for dt in (-step_t, step_t) if p["chiller_min_ecwt_F"] - 1e-6 <= cm0 + dt <= 90.0
            ] + [
                (g0, cm0, off0 + dt) for dt in (-step_t, step_t) if 2.0 - 1e-6 <= off0 + dt <= 25.0
            ]
            for g, cm, off in trials:
                g = round(g, 2)
                cm = round(cm, 2)
                off = round(off, 2)
                ev = evaluate_candidate(pk, mn, nc, g, cm, off, mat, de, 0.0, w)
                if ev["feasible"]:
                    ev["net_savings_usd"] = basic_lcc - ev["lcc_usd"]
                    if ev["lcc_usd"] < cur["lcc_usd"] - 1e-4:
                        cur = ev
                        improved = True
    return cur


def main():
    t0 = time.time()
    w = weather.load_weather_summary()
    with open("/tmp/project/results/fine_opt.json") as f:
        fine = json.load(f)

    out = {}
    for pk in ["CUP", "ANNEX", "LAB"]:
        p = params.PLANTS[pk]
        basic_lcc = fine[pk]["basic_lcc_usd"]
        best = refine_plant(pk, fine[pk]["best"], basic_lcc, w)
        m = params.TOWER_MODELS[best["model"]]
        lay = layout.find_valid_layout(pk, best["model"], best["n_cells"])

        # Find max CWS at which chillers still carry design block load
        max_cws_chiller = best["dp_cws_F"]
        for t_try in np.arange(best["dp_cws_F"], 95.1, 0.1):
            avail = p["n_chillers"] * model.chiller_avail_cap_tons(pk, p["design_lcwt_F"], t_try)
            if avail >= p["design_load_tons"]:
                max_cws_chiller = float(round(t_try, 1))
            else:
                break

        # Choose a clean conservative CWSDESIGN (e.g. 0.5 to 1.0 deg F above achieved, within max_cws_chiller)
        # Wait: let's check both exact vs conservative!
        cws_sched = round(min(max_cws_chiller, math.ceil((best["dp_cws_F"] + 0.5) * 2.0) / 2.0), 1)
        if cws_sched < best["dp_cws_F"]:
            cws_sched = round(best["dp_cws_F"] + 0.05, 2)
        app_sched = cws_sched - w["design_wb_F"]
        range_sched = best["dp_range_F"]  # or round? Let's keep exact/clean

        # Compute all 6 margins (DC-02 Table 4)
        m_water = (p["annual_water_alloc_kgal"] - best["ann_mu_kgal"]) / p["annual_water_alloc_kgal"]
        m_elec = (p["mcc_spare_kW"] - best["peak_kw"]) / p["mcc_spare_kW"]
        m_roof = lay["roof_area_margin"]
        m_struct = lay["struct_margin"]
        gpm_ch = best["gpm_total"] / p["n_chillers"]
        gpm_cell = best["gpm_total"] / best["n_cells"]
        m_flow = min(
            (gpm_ch - p["chiller_min_flow_gpm"]) / p["chiller_min_flow_gpm"],
            (p["chiller_max_flow_gpm"] - gpm_ch) / p["chiller_max_flow_gpm"],
            (gpm_cell - m["min_gpm"]) / m["min_gpm"],
            (m["max_gpm"] - gpm_cell) / m["max_gpm"],
        )
        m_tower = (app_sched - best["dp_approach_F"]) / app_sched

        margins = {
            "water allocation": m_water,
            "electrical capacity": m_elec,
            "roof area": m_roof,
            "structural capacity": m_struct,
            "condenser flow limit": m_flow,
            "tower capability": m_tower,
        }
        gov_name = min(margins, key=margins.get)
        gov_val = margins[gov_name]

        print(f"\n=== {pk} REFINED OPTIMUM ===")
        print(f"  Model: {best['model']} x {best['n_cells']} | Mat: {best['material']} | DE: {best['eliminator']}")
        print(f"  GPMTOTAL: {best['gpm_total']:.1f} (per cell {gpm_cell:.2f}, per chiller {gpm_ch:.2f})")
        print(f"  Reset: CWSMIN={best['cws_min_F']:.1f} F, CWSOFFSET={best['cws_offset_F']:.1f} F, COC={best['coc']:.2f} (max {best['max_coc']:.4f})")
        print(f"  Achieved DP: CWS={best['dp_cws_F']:.3f} F, App={best['dp_approach_F']:.3f} F, Range={best['dp_range_F']:.3f} F, CWR={best['dp_cwr_F']:.3f} F, WFR={best['dp_wfr']:.4f}")
        print(f"  Max CWS chiller can carry DesignLoad: {max_cws_chiller:.1f} F | Candidate CWSDESIGN={cws_sched:.1f} F")
        print(f"  Redundancy: CWS={best['red_cws_F']:.3f} F, Cap={best['red_cap_tons']:.2f} tons (req {p['design_load_tons']})")
        print(f"  Peak kW: {best['peak_kw']:.2f} (MCC {p['mcc_spare_kW']:.2f}) | Ann kWh: {best['ann_tot_kwh']:,.1f}")
        print(f"  Ann Makeup: {best['ann_mu_kgal']:.2f} kgal (alloc {p['annual_water_alloc_kgal']}) | PeakDay MU={best['peak_day_makeup_gal']:.0f}/{p['peak_day_alloc_gal']:.0f}, BD={best['peak_day_bd_gal']:.0f}/{p['blowdown_limit_gal_day']:.0f}")
        print(f"  LCC: ${best['lcc_usd']:,.2f} | Basic LCC: ${basic_lcc:,.2f} | Net Savings: ${best['net_savings_usd']:,.2f}")
        print("  6 Margins:")
        for k, v in sorted(margins.items(), key=lambda kv: kv[1]):
            print(f"    {k:22s}: {v:.6f}")
        print(f"  GOVERNING CONSTRAINT {pk}: {gov_name} (relative margin {gov_val:.4f})")

        out[pk] = {
            "basic_lcc_usd": basic_lcc,
            "best": best,
            "cws_design_sched_F": cws_sched,
            "max_cws_chiller_F": max_cws_chiller,
            "layout": lay,
            "margins": margins,
            "governing_constraint": gov_name,
            "governing_margin": gov_val,
        }

    with open("/tmp/project/results/selected_designs.json", "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nDone in {time.time() - t0:.1f} s")


if __name__ == "__main__":
    main()
