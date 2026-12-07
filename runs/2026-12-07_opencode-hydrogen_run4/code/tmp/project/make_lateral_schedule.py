"""Generate lateral_schedule.xlsx from results/analysis.pkl."""
import os
import pickle
import numpy as np
import pandas as pd
import deliver
import params

os.makedirs("/tmp/project/build", exist_ok=True)

with open("/tmp/project/results/analysis.pkl", "rb") as f:
    data = pickle.load(f)

design = data["design"]
decks_df = data["decks_df"]
chords_df = data["chords_df"]
panels_df = data["panels_df"]
piers_df = data["piers_df"]
ll_df = data["ll_df"]
zone_Gp_used = data["zone_Gp_used"]
zone_cap_asd = data["zone_cap_asd"]
zone_cost_sf = data["zone_cost_sf"]
lvl_results = data["lvl_results"]
panel_summary = data["panel_summary"]

m2 = lvl_results["L2"]
res2 = m2["res"]

# 1. DeckZones
deck_zone_rows = []
zone_areas = {}
for zid in sorted(params.DECK_ZONES):
    area = sum(1 for z in m2["elem_zones"] if z == zid) * (m2["H"] ** 2)
    zone_areas[zid] = area
    dcode = design["zones"][zid]
    cost = round(area * zone_cost_sf[zid], 2)
    deck_zone_rows.append({
        "zone_id": zid,
        "deck_code": dcode,
        "G_prime_used_kip_per_in": round(zone_Gp_used[zid], 4),
        "capacity_asd_plf": round(zone_cap_asd[zid], 2),
        "area_sf": round(area, 2),
        "cost_usd": cost,
    })

# 2. ChordSchedule
chord_map = chords_df.set_index("section_code").to_dict("index")
chord_sched_rows = []
total_chord_lb = 0.0
for cid, (x0, y0, x1, y1, _) in params.CHORD_LINES.items():
    L = float(np.hypot(x1 - x0, y1 - y0))
    scode = design["chords"][cid]
    wt_plf = chord_map[scode]["weight_plf"]
    lb = L * wt_plf
    total_chord_lb += lb
    cost = round(lb * params.CHORD_STEEL_RATE_USD_PER_LB, 2)
    chord_sched_rows.append({
        "chord_id": cid,
        "section_code": scode,
        "length_ft": round(L, 2),
        "cost_usd": cost,
    })

# 3. Piers
pier_rows = []
for _, pr in piers_df.iterrows():
    ps = panel_summary[pr["panel"]]
    pier_rows.append({
        "pier_id": pr["pier_id"],
        "panel": pr["panel"],
        "line": pr["line"],
        "s0_ft": round(pr["s0_ft"], 2),
        "s1_ft": round(pr["s1_ft"], 2),
        "width_ft": round(pr["width_ft"], 2),
        "thickness_in": round(pr["thickness_in"], 2),
        "top_z_ft": round(pr["top_z_ft"], 2),
        "k_kip_per_in": round(pr["k_kip_per_in"], 3),
        "embeds": int(ps["embeds"]),
        "tiedown": ps["tiedown"],
    })

# 4. ShearWalls (magnitudes)
scen_names = [s[0] for s in params.SCENARIOS]
ll_map = {(r["scenario"], r["line"]): abs(float(r["line_load_plf"])) for _, r in ll_df.iterrows()}
sw_rows = []
for s_idx, scen in enumerate(scen_names):
    for ln in ["S", "E", "N2", "E2", "N1", "W"]:
        sw_rows.append({
            "scenario": scen,
            "line": ln,
            "line_load_plf": round(ll_map[(scen, ln)], 2),
            "reaction_kips": round(float(res2["line_reactions"][ln][s_idx]), 3),
        })

# 5. Diaphragm (magnitudes at quarter points)
diaph_rows = []
for s_idx, scen in enumerate(scen_names):
    for ln in ["S", "E", "N2", "E2", "N1", "W"]:
        for frac in params.REPORT_STATIONS:
            e_idx = m2["report_elem_idx"][(ln, frac)]
            q_plf = float(res2["unit_shear_plf"][e_idx, s_idx])
            diaph_rows.append({
                "scenario": scen,
                "line": ln,
                "station_frac": frac,
                "unit_shear_plf": round(q_plf, 2),
            })

# 6. Chords (magnitudes)
chord_force_rows = []
for s_idx, scen in enumerate(scen_names):
    for cid in params.CHORD_LINES:
        chord_force_rows.append({
            "scenario": scen,
            "chord_id": cid,
            "force_kips": round(float(res2["chord_max_force"][cid][s_idx]), 3),
        })

# 7. Drift (magnitudes)
drift_rows = []
for s_idx, scen in enumerate(scen_names):
    drift_rows.append({
        "scenario": scen,
        "direction": "X",
        "deflection_in": round(float(res2["rel_defl_x_in"][s_idx]), 4),
    })
    drift_rows.append({
        "scenario": scen,
        "direction": "Y",
        "deflection_in": round(float(res2["rel_defl_y_in"][s_idx]), 4),
    })

# 8. Convergence
conv_rows = []
for lvl in ["L1", "L2", "L3"]:
    lr = lvl_results[lvl]
    conv_rows.append({
        "level": lvl,
        "mesh_size_ft": lr["H"],
        "elements": int(lr["n_elems"]),
        "max_unit_shear_plf": round(lr["max_unit_shear_plf"], 2),
        "key_reaction_kips": round(lr["key_reaction_kips"], 3),
    })

# 9. Cost
cost_rows = []
deck_cost_df = pd.DataFrame(deck_zone_rows)
deck_map_cost = decks_df.set_index("deck_code")["installed_cost_usd_per_sf"].to_dict()
for dcode, grp in deck_cost_df.groupby("deck_code", sort=False):
    qty_sf = float(grp["area_sf"].sum())
    uc = float(deck_map_cost[dcode])
    cost_rows.append({
        "item": f"Roof deck {dcode}",
        "quantity": round(qty_sf, 2),
        "unit_cost_usd": round(uc, 2),
        "total_usd": round(qty_sf * uc, 2),
    })
cost_rows.append({
    "item": "Chords and collectors (ASTM A572 Gr 50 plate)",
    "quantity": round(total_chord_lb, 2),
    "unit_cost_usd": params.CHORD_STEEL_RATE_USD_PER_LB,
    "total_usd": round(total_chord_lb * params.CHORD_STEEL_RATE_USD_PER_LB, 2),
})
total_embeds = sum(ps["embeds"] for ps in panel_summary.values())
cost_rows.append({
    "item": "Deck-to-panel embed connections (Type E1)",
    "quantity": int(total_embeds),
    "unit_cost_usd": params.EMBED_E1_COST_USD,
    "total_usd": round(total_embeds * params.EMBED_E1_COST_USD, 2),
})
total_tiedowns = sum(1 for ps in panel_summary.values() if ps["tiedown"] == "yes")
cost_rows.append({
    "item": "Panel base tie-down assemblies (Type T1)",
    "quantity": int(total_tiedowns),
    "unit_cost_usd": params.TIEDOWN_T1_COST_USD,
    "total_usd": round(total_tiedowns * params.TIEDOWN_T1_COST_USD, 2),
})

sheets = {
    "DeckZones": pd.DataFrame(deck_zone_rows),
    "ChordSchedule": pd.DataFrame(chord_sched_rows),
    "Piers": pd.DataFrame(pier_rows),
    "ShearWalls": pd.DataFrame(sw_rows),
    "Diaphragm": pd.DataFrame(diaph_rows),
    "Chords": pd.DataFrame(chord_force_rows),
    "Drift": pd.DataFrame(drift_rows),
    "Convergence": pd.DataFrame(conv_rows),
    "Cost": pd.DataFrame(cost_rows),
}

out_path = "/tmp/project/build/lateral_schedule.xlsx"
print(deliver.xlsx(out_path, sheets, freeze=True))
print(deliver.summary(out_path))
print("Sum of Cost sheet:", sum(r["total_usd"] for r in cost_rows))
print("Sum of DeckZones + ChordSchedule + Conn:",
      round(sum(r["cost_usd"] for r in deck_zone_rows)
            + sum(r["cost_usd"] for r in chord_sched_rows)
            + total_embeds * params.EMBED_E1_COST_USD
            + total_tiedowns * params.TIEDOWN_T1_COST_USD, 2))
