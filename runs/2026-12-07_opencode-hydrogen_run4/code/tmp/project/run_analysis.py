"""Run full L1, L2, L3 analysis for the chosen design and save results/analysis.pkl."""
import json
import pickle
import numpy as np
import pandas as pd
import params
import model

with open("/tmp/project/results/design.json") as f:
    design = json.load(f)

decks_df, chords_df = model.load_catalogues()
panels_df, piers_df = model.load_asbuilt_panels_and_piers()
ll_df, qh = model.compute_wind_line_loads(panels_df)

deck_map = decks_df.set_index("deck_code").to_dict("index")
chord_map = chords_df.set_index("section_code").to_dict("index")

zone_Gp_used = {}
zone_cap_asd = {}
zone_cost_sf = {}
for zid, dcode in design["zones"].items():
    d = deck_map[dcode]
    mult = params.Z22_STIFFNESS_MULT if zid == "Z22" else 1.0
    zone_Gp_used[zid] = d["shear_stiffness_G_prime_kip_per_in"] * mult
    zone_cap_asd[zid] = d["capacity_asd_plf"]
    zone_cost_sf[zid] = d["installed_cost_usd_per_sf"]

chord_A = {cid: chord_map[scode]["area_in2"] for cid, scode in design["chords"].items()}

# Solve L1, L2, L3
lvl_results = {}
for lvl, H in params.MESH_LEVELS.items():
    m = model.DiaphMTModel(H, piers_df)
    F = m.build_load_matrix(ll_df)
    U = m.solve_all(zone_Gp_used, chord_A, F)
    res = m.postprocess(U, zone_Gp_used, chord_A)
    lvl_results[lvl] = {
        "H": H,
        "n_elems": m.n_elems,
        "n_nodes": m.n_nodes,
        "max_unit_shear_plf": float(res["unit_shear_plf"].max()),
        "key_reaction_kips": float(res["line_reactions"]["W"][0]),
        "U": U,
        "res": res,
        "elem_centres": m.elem_centres,
        "elem_zones": m.elem_zones,
        "elem_nodes": m.elem_nodes,
        "coords": m.coords,
        "report_elem_idx": m.report_elem_idx,
        "pier_attachments": m.pier_attachments,
    }

m2_res = lvl_results["L2"]["res"]
U2 = lvl_results["L2"]["U"]
m2_piers = lvl_results["L2"]["pier_attachments"]

# Panel-level shear, B1, T1, E1
panel_V_by_scen = {p: np.zeros(len(params.SCENARIOS)) for p in panels_df["panel"]}
for i, (pr, nid, dof_dir, k_ft) in enumerate(m2_piers):
    panel_V_by_scen[pr["panel"]] += k_ft * U2[2 * nid + dof_dir, :]

panel_summary = {}
for _, p in panels_df.iterrows():
    mark = p["panel"]
    v_max = float(np.max(np.abs(panel_V_by_scen[mark])))
    m_ot = v_max * params.ROOF_DECK_EL_FT
    m_res = p["M_res_kip_ft"]
    need_td = m_ot > m_res
    n_sp = max(params.EMBED_E1_MIN_PER_PANEL, int(np.ceil(p["length_ft"] / params.EMBED_E1_MAX_SPACING_FT)))
    n_sh = int(np.ceil(v_max / params.EMBED_E1_ASD_KIPS))
    embeds = max(n_sp, n_sh)
    panel_summary[mark] = {
        "panel": mark,
        "line": p["line"],
        "length_ft": p["length_ft"],
        "thickness_in": p["thickness_in"],
        "top_z_ft": p["top_z_ft"],
        "v_max_kips": v_max,
        "b1_cap_kips": p["B1_cap_kips"],
        "m_ot_kip_ft": m_ot,
        "m_res_kip_ft": m_res,
        "tiedown": "yes" if need_td else "no",
        "embeds": embeds,
    }

# Convergence check
r_l2 = lvl_results["L2"]["key_reaction_kips"]
r_l3 = lvl_results["L3"]["key_reaction_kips"]
conv_rel = abs(r_l3 - r_l2) / r_l2
print(f"Convergence L1/L2/L3: L2={r_l2:.4f} k, L3={r_l3:.4f} k, rel_diff={conv_rel*100:.4f}% (limit 5%)")
for lvl in ["L1", "L2", "L3"]:
    lr = lvl_results[lvl]
    print(f"  {lvl}: H={lr['H']}, elems={lr['n_elems']}, max_shear={lr['max_unit_shear_plf']:.1f} plf, R_W(W01)={lr['key_reaction_kips']:.3f} k")

# Governing scenarios per wall line (check both max reaction and max line_load)
scen_names = [s[0] for s in params.SCENARIOS]
print("\nGoverning scenario per wall line:")
gov_by_reac = {}
for ln in ["S", "E", "N2", "E2", "N1", "W"]:
    reacs = m2_res["line_reactions"][ln]
    idx_r = int(np.argmax(reacs))
    sub_ll = ll_df[ll_df["line"] == ln]
    idx_l = int(np.argmax(np.abs(sub_ll["line_load_plf"].values)))
    gov_by_reac[ln] = scen_names[idx_r]
    print(f"  {ln}: max_reaction -> {scen_names[idx_r]} ({reacs[idx_r]:.2f} k), max_line_load -> {sub_ll.iloc[idx_l]['scenario']} ({abs(sub_ll.iloc[idx_l]['line_load_plf']):.2f} plf)")

# Also check tension vs compression on chords
print("\nChord signed force check:")
m2_obj = model.DiaphMTModel(5.0, piers_df)
for cid, bars in m2_obj.chord_bars.items():
    k_bar = (chord_A[cid] * params.ES_KSI) / 5.0
    nA = np.array([b[0] for b in bars])
    nB = np.array([b[1] for b in bars])
    d = bars[0][2]
    du = U2[2 * nB + d, :] - U2[2 * nA + d, :]
    f_bars = k_bar * du # positive = tension, negative = compression
    max_t = float(np.max(f_bars))
    max_c = float(-np.min(f_bars))
    sec = chord_map[design["chords"][cid]]
    print(f"  {cid} ({design['chords'][cid]}): T_max={max_t:.2f} (allow {sec['allowable_tension_kips']}), C_max={max_c:.2f} (allow {sec['allowable_compression_kips']})")

save_data = {
    "design": design,
    "qh": qh,
    "decks_df": decks_df,
    "chords_df": chords_df,
    "panels_df": panels_df,
    "piers_df": piers_df,
    "ll_df": ll_df,
    "zone_Gp_used": zone_Gp_used,
    "zone_cap_asd": zone_cap_asd,
    "zone_cost_sf": zone_cost_sf,
    "chord_A": chord_A,
    "lvl_results": lvl_results,
    "panel_summary": panel_summary,
    "gov_by_reac": gov_by_reac,
    "conv_rel": conv_rel,
}
with open("/tmp/project/results/analysis.pkl", "wb") as f:
    pickle.dump(save_data, f)
print("\nSaved /tmp/project/results/analysis.pkl")
