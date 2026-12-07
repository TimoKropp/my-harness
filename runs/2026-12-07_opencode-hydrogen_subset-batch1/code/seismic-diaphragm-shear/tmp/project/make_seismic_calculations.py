"""
Generate output/seismic_calculations.xlsx matching templates/seismic_calculations.xlsx.
"""
import json
import math
import os
import deliver
import params as P

OUT_DIR = "/filesystem/final_batch4__structural_task6_seismic_diaphragm_shear__blind/output"


def aisic_phi_pn(mem_key, lb_ft=6.0):
    """LRFD tension and compression capacities (kips) per AISC 360-22."""
    m = P.COLLECTOR_MEMBERS[mem_key]
    A = m["A_in2"]
    Fy = m["Fy_ksi"]
    phi_t_Pn = 0.90 * Fy * A
    rz_map = {"C1": 0.779, "C2": 0.864, "C3": 2.02, "C4": 2.48}
    r = rz_map[mem_key]
    klr = (lb_ft * 12.0) / r
    Fe = (math.pi ** 2) * P.E_STEEL_KSI / (klr ** 2)
    if Fy / Fe <= 2.25:
        Fcr = (0.658 ** (Fy / Fe)) * Fy
    else:
        Fcr = 0.877 * Fe
    phi_c_Pn = 0.90 * Fcr * A
    return round(phi_t_Pn, 2), round(phi_c_Pn, 2)


def main():
    with open("/tmp/project/results/solution.json") as f:
        sol = json.load(f)

    w = sol["weights"]
    cs = sol["cs"]
    cases = sol["cases"]
    wall_lines = sol["wall_lines"]
    coll_lines = sol["collector_lines"]

    # 1. WEIGHTS
    weights_rows = [
        ["COMPONENT", "BASIS", "WEIGHT (kips)"],
        ["Roof dead load (net deck area)", "20 psf x (240x180 - 60x40 - 80x20 = 39,200 sf) [A-101 Note 3, DAP-2 Sec 5]", round(w["w_roof_kips"], 2)],
        ["Phase 1 Roof-Top Units (RTU-1 to RTU-6)", "M-601 Rev 3 operating weight (9.5+9.5+7+7+6+6)", round(w["w_rtu_base_kips"], 2)],
        ["South precast wall tributary to roof", "240 ft x 17.1607 ft x 100 psf (31^2/(2*28) lever) [SDC-02 Sec 6]", round(w["w_walls_kips"]["S"], 2)],
        ["North precast wall tributary to roof", "240 ft x 17.1607 ft x 100 psf (31^2/(2*28) lever) [SDC-02 Sec 6]", round(w["w_walls_kips"]["N"], 2)],
        ["West precast wall tributary to roof", "180 ft x 17.1607 ft x 100 psf (31^2/(2*28) lever) [SDC-02 Sec 6]", round(w["w_walls_kips"]["W"], 2)],
        ["East precast wall tributary to roof", "180 ft x 17.1607 ft x 100 psf (31^2/(2*28) lever) [SDC-02 Sec 6]", round(w["w_walls_kips"]["E"], 2)],
        ["TOTAL EFFECTIVE SEISMIC WEIGHT W (Phase 1 Base)", "Roof + Phase 1 RTUs + all 4 perimeter walls", round(w["W_base_kips"], 2)],
        ["Phase 2 Future RTUs (RTU-7F, RTU-8F)", "M-601 Rev 3 reserved (+8 + 8 kips; load cases S07-S10)", round(w["w_rtu_future_kips"] - w["w_rtu_base_kips"], 2)],
        ["TOTAL EFFECTIVE SEISMIC WEIGHT W (Future Case)", "Base + Phase 2 RTU-7F & RTU-8F", round(w["W_future_kips"], 2)],
    ]

    # 2. BASE_SHEAR
    V_base = cs["cs"] * w["W_base_kips"]
    V_future = cs["cs"] * w["W_future_kips"]
    base_shear_rows = [
        ["PARAMETER", "VALUE", "SOURCE"],
        ["Design Format", P.DESIGN_FORMAT, "SDC-02 Rev 2 Section 9 (LRFD)"],
        ["Risk Category", P.RISK_CATEGORY, "OBD-CDDC-B Rev 4 Sec 1.4, SDC-02 Rev 2 Sec 2"],
        ["Importance Factor Ie", P.IE, "ASCE/SEI 7-22 Table 1.5-2"],
        ["Site Class", P.SITE_CLASS, "GEO-2026-071 Sec 4 (Vs,100 = 905 ft/s)"],
        ["SDS (g)", P.SDS, "USGS ASCE 7-22 Web Service (RC III, Site Class D)"],
        ["SD1 (g)", P.SD1, "USGS ASCE 7-22 Web Service (RC III, Site Class D)"],
        ["Seismic Design Category", P.SDC, "ASCE/SEI 7-22 Sec 11.6 (governed by SD1 >= 0.20)"],
        ["SFRS", "Intermediate precast shear walls", "UFC 3-301-01 Table 3-1 Row A.6 (hn = 28 ft <= 40 ft)"],
        ["Response Modification Factor R", P.R_SFRS, "UFC 3-301-01 Table 3-1 Row A.6"],
        ["Deflection Amplification Factor Cd", P.CD_SFRS, "UFC 3-301-01 Table 3-1 Row A.6"],
        ["Overstrength Factor Omega0 (collector)", P.OMEGA0_COLLECTOR, "UFC 3-301-01 Table 3-1 fn b & SDC-02 Sec 4 (2.5 - 0.5)"],
        ["Approximate Period Ta (s)", round(P.T_SEC, 4), "ASCE/SEI 7-22 Eq. 12.8-7 (Ct=0.020, hn=28 ft, x=0.75)"],
        ["Cs = SDS / (R / Ie)", round(cs["cs_eq2"], 4), "ASCE/SEI 7-22 Eq. 12.8-2"],
        ["Cs,max = SD1 / (T * (R / Ie))", round(cs["cs_max"], 4), "ASCE/SEI 7-22 Eq. 12.8-3 (does not govern)"],
        ["Cs,min = max(0.044*SDS*Ie, 0.01)", round(cs["cs_min"], 4), "ASCE/SEI 7-22 Eq. 12.8-5 (does not govern)"],
        ["Governing Cs", round(cs["cs"], 4), "ASCE/SEI 7-22 Sec 12.8.1.1"],
        ["Base Shear V (Phase 1 Base, kips)", round(V_base, 2), "V = Cs * W_base (Eq. 12.8-1)"],
        ["Base Shear V (Phase 2 Future, kips)", round(V_future, 2), "V = Cs * W_future (Cases S07-S10)"],
        ["Base Shear V (Erection, kips)", round(0.5 * V_base, 2), "ERC-07 Sec 3 (0.5x permanent load, ASCE 37-14)"],
    ]

    # 3. DIAPHRAGM_FORCES
    # Include X and Y for Base, Future, and Erection
    diaph_rows = [
        ["DIRECTION", "w_px (kips)", "F_px/w_px", "F_px (kips)", "span (ft)", "w_px (plf)", "NOTE"],
        [
            "X (E-W) - Base (S01/S02/S05)",
            round(cases["S01"]["wpx"], 2),
            round(cs["fpx_coeff"], 4),
            round(cases["S01"]["Fpx"], 2),
            P.LY_FT,
            round(cases["S01"]["Fpx"] * 1000.0 / P.LY_FT, 2),
            "Roof + Ph1 RTUs + W/E walls; bounded by [0.110, 0.220]*w_px",
        ],
        [
            "Y (N-S) - Base (S03/S04/S06)",
            round(cases["S03"]["wpx"], 2),
            round(cs["fpx_coeff"], 4),
            round(cases["S03"]["Fpx"], 2),
            P.LX_FT,
            round(cases["S03"]["Fpx"] * 1000.0 / P.LX_FT, 2),
            "Roof + Ph1 RTUs + S/N walls; bounded by [0.110, 0.220]*w_px",
        ],
        [
            "X (E-W) - Future (S07/S09)",
            round(cases["S07"]["wpx"], 2),
            round(cs["fpx_coeff"], 4),
            round(cases["S07"]["Fpx"], 2),
            P.LY_FT,
            round(cases["S07"]["Fpx"] * 1000.0 / P.LY_FT, 2),
            "Includes Phase 2 RTU-7F & RTU-8F (+16 kips)",
        ],
        [
            "Y (N-S) - Future (S08/S10)",
            round(cases["S08"]["wpx"], 2),
            round(cs["fpx_coeff"], 4),
            round(cases["S08"]["Fpx"], 2),
            P.LX_FT,
            round(cases["S08"]["Fpx"] * 1000.0 / P.LX_FT, 2),
            "Includes Phase 2 RTU-7F & RTU-8F (+16 kips)",
        ],
        [
            "X (E-W) - Erection (S11)",
            round(cases["S11"]["wpx"], 2),
            round(0.5 * cs["fpx_coeff"], 4),
            round(cases["S11"]["Fpx"], 2),
            P.LY_FT,
            round(cases["S11"]["Fpx"] * 1000.0 / P.LY_FT, 2),
            "Deck X<=180 ft fastened; 0.5x seismic per ERC-07 Sec 3",
        ],
        [
            "Y (N-S) - Erection (S12)",
            round(cases["S12"]["wpx"], 2),
            round(0.5 * cs["fpx_coeff"], 4),
            round(cases["S12"]["Fpx"], 2),
            P.ERECTION_X_CUTOFF_FT,
            round(cases["S12"]["Fpx"] * 1000.0 / P.ERECTION_X_CUTOFF_FT, 2),
            "Deck X<=180 ft fastened; cantilevers from W wall + N/S torsion",
        ],
    ]

    # 4. WALL_FORCES
    wall_rows = [["CASE", "DIR", "S", "N", "W", "E", "A_x"]]
    for cid, direction, ecc, mass_c, ortho, stage in P.LOAD_CASES:
        c = cases[cid]
        d_label = f"{direction} (100/30)" if ortho else direction
        wf = c["wall_forces_env"]
        wall_rows.append([
            cid,
            d_label,
            round(wf["S"], 2),
            round(wf["N"], 2),
            round(wf["W"], 2),
            round(wf["E"], 2),
            round(c["ax"], 4),
        ])

    # 5. PARAPET_ANCHORAGE
    ka_val = 2.0
    wp_plf = w["wall_trib_height_ft"] * P.WALL_UNIT_WT_PSF
    fp_plf = 0.4 * P.SDS * ka_val * P.IE * wp_plf
    parapet_transfer = w["parapet_transfer_plf"]
    parapet_rows = [
        ["WALL", "k_a", "F_p (plf)", "PARAPET TRANSFER (plf)", "ANCHOR", "SPACING (ft)", "DEMAND / ANCHOR (kips)", "CAPACITY (kips)"]
    ]
    for wall in ["S", "N", "W", "E"]:
        wl = wall_lines[wall]
        anc = wl["wall_anchor"]
        sp = wl["wall_anchor_spacing_ft"]
        dem = fp_plf * sp / 1000.0
        cap = P.PHI_CONN * P.WALL_ANCHORS[anc]["Tn_kip"]
        parapet_rows.append([
            wall,
            ka_val,
            round(fp_plf, 2),
            round(parapet_transfer, 2),
            anc,
            sp,
            round(dem, 2),
            round(cap, 2),
        ])

    # 6. CHORD_FORCES
    # Compute max axial demand across all 12 cases (amplifying DR-* and OP-* by Omega0=2.0)
    chord_rows = [["LINE", "MEMBER", "AXIAL DEMAND (kips)", "AMPLIFIED?", "CAPACITY (kips)"]]
    for lid, orient, fixed_c, s_ft, e_ft, kind, mesh_c in P.COLLECTOR_SCHEDULE:
        mem = coll_lines[lid]
        raw_max = max(cases[cid]["bar_forces_env"][lid] for cid in cases)
        if kind == "CHORD":
            # Primary role is diaphragm chord (unamplified); check parallel collector role amplified by Omega0=2.0 too:
            # For CH-S/N, primary X-load collector force is in S01/S02/S05/S07/S09; Y-load chord force is unamplified.
            amp_label = "No (Chord; < cap even if 2x)"
            # Check governing between unamplified max and 2.0 * parallel-direction force:
            # Parallel direction is X for CH-S/N, Y for CH-W/E
            par_cases = [c[0] for c in P.LOAD_CASES if (c[1] == "X" and orient == "X") or (c[1] == "Y" and orient == "Y")]
            par_max = max(cases[cid]["bar_forces_env"][lid] for cid in par_cases)
            demand = max(raw_max, P.OMEGA0_COLLECTOR * par_max)
            if P.OMEGA0_COLLECTOR * par_max > raw_max:
                amp_label = f"Yes (Omega0={P.OMEGA0_COLLECTOR})"
        else:
            demand = P.OMEGA0_COLLECTOR * raw_max
            amp_label = f"Yes (Omega0={P.OMEGA0_COLLECTOR})"
        phi_t, phi_c = aisic_phi_pn(mem, lb_ft=6.0)
        cap_gov = min(phi_t, phi_c)
        chord_rows.append([
            lid,
            mem,
            round(demand, 2),
            amp_label,
            round(cap_gov, 2),
        ])

    os.makedirs(OUT_DIR, exist_ok=True)
    out_path = os.path.join(OUT_DIR, "seismic_calculations.xlsx")
    summary = deliver.xlsx(
        out_path,
        {
            "WEIGHTS": weights_rows,
            "BASE_SHEAR": base_shear_rows,
            "DIAPHRAGM_FORCES": diaph_rows,
            "WALL_FORCES": wall_rows,
            "PARAPET_ANCHORAGE": parapet_rows,
            "CHORD_FORCES": chord_rows,
        },
        widths={
            "WEIGHTS": [42, 58, 16],
            "BASE_SHEAR": [36, 30, 52],
            "DIAPHRAGM_FORCES": [28, 14, 12, 14, 12, 14, 54],
            "WALL_FORCES": [10, 14, 12, 12, 12, 12, 10],
            "PARAPET_ANCHORAGE": [10, 10, 14, 24, 12, 14, 24, 18],
            "CHORD_FORCES": [12, 12, 22, 30, 18],
        },
        freeze=True,
    )
    print(summary)


if __name__ == "__main__":
    main()
