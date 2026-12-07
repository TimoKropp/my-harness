import numpy as np
import pandas as pd
import params
import model

decks_df, chords_df = model.load_catalogues()
panels_df, piers_df = model.load_asbuilt_panels_and_piers()
ll_df, qh = model.compute_wind_line_loads(panels_df)

# Test with a mid-range deck (say D20-36/7-4: G'=39.7, cap_asd=1076.6 plf) and PL6x1/2 (A=3.0 in2)
d_row = decks_df[decks_df["deck_code"] == "D20-36/7-4"].iloc[0]
zone_Gp = {
    zid: d_row["shear_stiffness_G_prime_kip_per_in"] * (params.Z22_STIFFNESS_MULT if zid == "Z22" else 1.0)
    for zid in params.DECK_ZONES
}
chord_A = {cid: 3.0 for cid in params.CHORD_LINES}

print("=== Mesh convergence test (D20-36/7-4 everywhere, PL6x1/2 everywhere) ===")
for lvl, H in params.MESH_LEVELS.items():
    m = model.DiaphMTModel(H, piers_df)
    F = m.build_load_matrix(ll_df)
    U = m.solve_all(zone_Gp, chord_A, F)
    res = m.postprocess(U, zone_Gp, chord_A)
    max_q = res["unit_shear_plf"].max()
    rw_w01 = res["line_reactions"]["W"][0]
    print(f"  {lvl} (H={H}): elems={m.n_elems}, nodes={m.n_nodes}, max_q={max_q:.1f} plf, R_W(W01)={rw_w01:.3f} kips")

# Detailed L2 results
m2 = model.DiaphMTModel(5.0, piers_df)
F2 = m2.build_load_matrix(ll_df)
U2 = m2.solve_all(zone_Gp, chord_A, F2)
res2 = m2.postprocess(U2, zone_Gp, chord_A)

print("\n=== Max unit shear per zone (L2, plf) ===")
for zid in sorted(params.DECK_ZONES):
    print(f"  {zid}: {res2['zone_max_shear'][zid]:.1f} plf")

print("\n=== Max chord force per line (L2, kips) ===")
for cid in params.CHORD_LINES:
    print(f"  {cid}: {res2['chord_max_force'][cid].max():.2f} kips")

print("\n=== Max relative diaphragm deflection (L2, in) ===")
print(f"  X: {res2['rel_defl_x_in'].max():.4f} in (limit {params.MAX_DIAPHRAGM_DEFLECTION_IN})")
print(f"  Y: {res2['rel_defl_y_in'].max():.4f} in (limit {params.MAX_DIAPHRAGM_DEFLECTION_IN})")
print(f"  Max pier drift: {res2['pier_disps_in'].max():.4f} in (limit {params.ROOF_DECK_EL_FT*12*params.MAX_PIER_DRIFT_RATIO:.4f} in)")

# Panel-level shear, B1, T1, E1
panel_max_V = {p: 0.0 for p in panels_df["panel"]}
for i, (pr, nid, dof_dir, k_ft) in enumerate(m2.pier_attachments):
    v_max = float(res2["pier_forces"][i, :].max())
    # Wait: panel shear per scenario is sum of its legs in that scenario!
panel_V_by_scen = {p: np.zeros(len(params.SCENARIOS)) for p in panels_df["panel"]}
for i, (pr, nid, dof_dir, k_ft) in enumerate(m2.pier_attachments):
    panel_V_by_scen[pr["panel"]] += k_ft * U2[2 * nid + dof_dir, :]

print("\n=== Panel checks (B1, T1, E1) ===")
tiedown_panels = []
b1_fails = []
total_embeds = 0
for _, p in panels_df.iterrows():
    mark = p["panel"]
    v_max = float(np.max(np.abs(panel_V_by_scen[mark])))
    b1_cap = p["B1_cap_kips"]
    if v_max > b1_cap:
        b1_fails.append((mark, v_max, b1_cap))
    m_ot = v_max * params.ROOF_DECK_EL_FT
    m_res = p["M_res_kip_ft"]
    if m_ot > m_res:
        tiedown_panels.append((mark, v_max, m_ot, m_res))
    # Embeds: spacing minimum vs shear count
    n_space_ceil = max(params.EMBED_E1_MIN_PER_PANEL, int(np.ceil(p["length_ft"] / params.EMBED_E1_MAX_SPACING_FT)))
    n_shear = int(np.ceil(v_max / params.EMBED_E1_ASD_KIPS))
    total_embeds += max(n_space_ceil, n_shear)

print(f"B1 failures: {b1_fails}")
print(f"Panels needing T1 tiedown ({len(tiedown_panels)}): {[x[0] for x in tiedown_panels]}")
for x in tiedown_panels[:10]:
    print(f"  {x[0]}: V_max={x[1]:.2f} k, Mot={x[2]:.1f} k-ft > Mres={x[3]:.1f} k-ft")
print(f"Total embeds (using ceil(L/8)): {total_embeds}")
