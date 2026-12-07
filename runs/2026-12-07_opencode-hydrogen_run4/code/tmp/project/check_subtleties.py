import numpy as np
import pandas as pd
import params
import model

decks_df, chords_df = model.load_catalogues()
panels_df, piers_df = model.load_asbuilt_panels_and_piers()
ll_df, qh = model.compute_wind_line_loads(panels_df)

m2 = model.DiaphMTModel(5.0, piers_df)
F2 = m2.build_load_matrix(ll_df)

d_row = decks_df[decks_df["deck_code"] == "D20-36/7-4"].iloc[0]
zone_Gp = {
    zid: d_row["shear_stiffness_G_prime_kip_per_in"] * (params.Z22_STIFFNESS_MULT if zid == "Z22" else 1.0)
    for zid in params.DECK_ZONES
}
chord_A = {cid: 3.0 for cid in params.CHORD_LINES}
U2 = m2.solve_all(zone_Gp, chord_A, F2)
res2 = m2.postprocess(U2, zone_Gp, chord_A)

print("=== 1. Report station sensitivity (left vs right adjacent element at L2) ===")
max_lr_diff = 0.0
for ln, info in params.WALL_LINES.items():
    L_line = info["s1"] - info["s0"]
    e_pool = m2.line_edge_elems[ln]
    for frac in params.REPORT_STATIONS:
        s_target = info["s0"] + frac * L_line
        if info["dir"] == "X":
            dists = np.abs(m2.elem_centres[e_pool, 0] - s_target)
        else:
            dists = np.abs(m2.elem_centres[e_pool, 1] - s_target)
        order = np.argsort(dists)
        e0, e1 = e_pool[order[0]], e_pool[order[1]]
        q0 = res2["unit_shear_plf"][e0, :]
        q1 = res2["unit_shear_plf"][e1, :]
        diff = np.max(np.abs(q0 - q1))
        if diff > max_lr_diff:
            max_lr_diff = diff
        print(f"  {ln} frac={frac:.2f} (s={s_target:.1f}): e0_c={m2.elem_centres[e0]}, e1_c={m2.elem_centres[e1]}, max_diff={diff:.2f} plf (q0_max={q0.max():.1f}, q1_max={q1.max():.1f})")
print(f"Max left-vs-right diff across all stations/scenarios: {max_lr_diff:.2f} plf")

print("\n=== 2. Check all 12 deck zones & chord lines in CDS-B36 and KRS-CH ===")
print(decks_df[["deck_code", "gauge", "nominal_shear_strength_plf", "capacity_asd_plf", "shear_stiffness_G_prime_kip_per_in", "installed_cost_usd_per_sf"]].to_string(index=False))
print()
print(chords_df.to_string(index=False))
