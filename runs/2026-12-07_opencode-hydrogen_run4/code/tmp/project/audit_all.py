import json
import pickle
import numpy as np
import fitz
import params
import model
import optimize_design as opt

with open("/tmp/project/results/analysis.pkl", "rb") as f:
    data = pickle.load(f)

decks_df = data["decks_df"]
chords_df = data["chords_df"]
panels_df = data["panels_df"]
piers_df = data["piers_df"]
ll_df = data["ll_df"]
design = data["design"]

# 1. Check Z22 EAy sensitivity (13920 vs 17400 in Z22)
m2 = model.DiaphMTModel(5.0, piers_df)
F2 = m2.build_load_matrix(ll_df)
U_base = data["lvl_results"]["L2"]["U"]

# Build modified K_frame with EAy=17400 in Z22
Ke_f_std, _ = model.build_q4_Ke_split(5.0, params.EAX_KIP_PER_FT, params.EAY_KIP_PER_FT)
Ke_f_z22, _ = model.build_q4_Ke_split(5.0, params.EAX_KIP_PER_FT, 2.4 / 4.0 * 29000.0)
import scipy.sparse as sp
import scipy.sparse.linalg as spla
fr, fc, fv = [], [], []
for c_ids, zid in zip(m2.elem_nodes, m2.elem_zones):
    dofs = []
    for n in c_ids:
        dofs.extend([2*n, 2*n+1])
    Ke = Ke_f_z22 if zid == "Z22" else Ke_f_std
    for a in range(8):
        for b in range(8):
            if Ke[a, b] != 0.0:
                fr.append(dofs[a]); fc.append(dofs[b]); fv.append(Ke[a, b])
K_alt = sp.csc_matrix((fv, (fr, fc)), shape=(m2.n_dofs, m2.n_dofs)) + m2.K_springs
for zid, gp in data["zone_Gp_used"].items():
    K_alt = K_alt + (12.0 * gp) * m2.K_zone_unit[zid]
for cid, area in data["chord_A"].items():
    K_alt = K_alt + (area * params.ES_KSI) * m2.K_chord_unit[cid]
U_alt = spla.spsolve(K_alt.tocsc(), F2)
res_base = data["lvl_results"]["L2"]["res"]
res_alt = m2.postprocess(U_alt, data["zone_Gp_used"], data["chord_A"])
max_q_diff = np.max(np.abs(res_alt["unit_shear_plf"] - res_base["unit_shear_plf"]))
max_r_diff = max(np.max(np.abs(res_alt["line_reactions"][ln] - res_base["line_reactions"][ln])) for ln in params.WALL_LINES)
max_d_diff = max(np.max(np.abs(res_alt["rel_defl_x_in"] - res_base["rel_defl_x_in"])),
                 np.max(np.abs(res_alt["rel_defl_y_in"] - res_base["rel_defl_y_in"])))
print(f"Z22 EAy sensitivity: max shear diff={max_q_diff:.2f} plf, max reac diff={max_r_diff:.3f} k, max defl diff={max_d_diff:.5f} in")

# 2. Check 2-opt search from current optimal design
deck_list = decks_df.to_dict("records")
chord_list = chords_df.to_dict("records")
code_to_didx = {d["deck_code"]: i for i, d in enumerate(deck_list)}
code_to_cidx = {c["section_code"]: i for i, c in enumerate(chord_list)}
panel_pier_indices = {p: [] for p in panels_df["panel"]}
for i, (pr, nid, dof_dir, k_ft) in enumerate(m2.pier_attachments):
    panel_pier_indices[pr["panel"]].append((i, nid, dof_dir, k_ft))
zone_areas = opt.get_zone_areas(m2)
chord_lengths = opt.get_chord_lengths()

cur_z = {z: code_to_didx[c] for z, c in design["zones"].items()}
cur_c = {c: code_to_cidx[s] for c, s in design["chords"].items()}
r0 = opt.evaluate_design(m2, F2, panels_df, panel_pier_indices, zone_areas, chord_lengths,
                         deck_list, chord_list, cur_z, cur_c)
print(f"Current design cost=${r0['tot_cost']:,.2f}, b1={r0['max_b1_ratio']:.4f}, defl={r0['max_defl']:.4f}, deck={r0['max_deck_ratio']:.4f}")

# Try 1-zone + chord C-E2/K-E2 pairs
best_cost = r0["tot_cost"]
best_pair = None
zones = list(params.DECK_ZONES.keys())
for z in zones:
    for d_i in range(len(deck_list)):
        tz = dict(cur_z); tz[z] = d_i
        if len(set(tz.values())) > params.MAX_DECK_TYPES:
            continue
        for ce2 in range(len(chord_list)):
            tc = dict(cur_c); tc["C-E2"] = ce2
            rr = opt.evaluate_design(m2, F2, panels_df, panel_pier_indices, zone_areas, chord_lengths,
                                     deck_list, chord_list, tz, tc)
            if rr["feasible"] and rr["max_b1_ratio"] <= 0.985 and rr["max_defl"] <= 0.545 and rr["tot_cost"] < best_cost - 1.0:
                best_cost = rr["tot_cost"]
                best_pair = (z, deck_list[d_i]["deck_code"], chord_list[ce2]["section_code"], rr)

if best_pair:
    print("Found better pair:", best_pair[0], best_pair[1], best_pair[2], f"${best_pair[3]['tot_cost']:,.2f}")
else:
    print("No better 2-change found around current optimum.")

# 3. Render first 2 pages and last page of calculations.pdf to check visual layout
pdf = fitz.open("/tmp/project/build/calculations.pdf")
print(f"PDF pages: {len(pdf)}")
for pno in range(len(pdf)):
    pix = pdf[pno].get_pixmap(dpi=120)
    pix.save(f"/tmp/project/results/figs/calc_p{pno+1}.png")
