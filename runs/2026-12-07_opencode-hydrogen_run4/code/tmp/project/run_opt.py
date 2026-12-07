import os
import json
import time
import random
import numpy as np
import params
import model
import optimize_design as opt

os.makedirs("/tmp/project/results", exist_ok=True)

decks_df, chords_df = model.load_catalogues()
deck_list = decks_df.to_dict("records")
chord_list = chords_df.to_dict("records")

# Quick sensitivity check: what makes E201 <= 14.0 kips?
# Notice E201 is at x=180, y=140..150 (in Z33 / Z43 junction).
# If we stiffen W side (Z11, Z12, Z13) and E side (Z41, Z42, Z43) and/or increase K-E2/C-E2,
# or stiffen Z43/Z42/Z41 to draw Y-shear to E instead of E2!
print("=== Testing stiffness redistribution for E201 <= 14.0 kips ===")
# Let's try stiff deck on E (Z41, Z42, Z43) and W (Z11, Z12, Z13) and check E201!
for test_name, d_map, c_map in [
    ("All D18-36/9-5, PL3x3/8", {z: 11 for z in params.DECK_ZONES}, {c: 0 for c in params.CHORD_LINES}),
    ("All D16-36/9-6, PL3x3/8", {z: 15 for z in params.DECK_ZONES}, {c: 0 for c in params.CHORD_LINES}),
    ("All D16-36/9-6, PL12x1", {z: 15 for z in params.DECK_ZONES}, {c: 9 for c in params.CHORD_LINES}),
    ("E&W stiff (D16-36/9-6), mid D22-36/4-2, PL3x3/8",
     {z: (15 if z.startswith(("Z1","Z4")) else 0) for z in params.DECK_ZONES}, {c: 0 for c in params.CHORD_LINES}),
    ("Only Z33 soft, E stiff, PL3x3/8",
     {z: (0 if z in ("Z21","Z22","Z23","Z31","Z32","Z33") else 10) for z in params.DECK_ZONES}, {c: 0 for c in params.CHORD_LINES}),
]:
    r = opt.evaluate_design(d_map, c_map)
    print(f"  {test_name}: feas={r['feasible']}, cost=${r['tot_cost']:.0f}, defl={r['max_defl']:.4f}, deck_r={r['max_deck_ratio']:.3f}, b1_r={r['max_b1_ratio']:.3f} {r['worst_b1']}, ties={r['n_tiedowns']}")

# Now run a greedy + local search optimizer!
# Objective: minimize tot_cost + huge penalty for constraint violations (with a tiny 1% safety margin on ratios!)
def score_state(z_idx, c_idx):
    r = opt.evaluate_design(z_idx, c_idx)
    pen = 0.0
    if r["n_decks"] > params.MAX_DECK_TYPES:
        pen += 1e7 * (r["n_decks"] - params.MAX_DECK_TYPES)
    if r["max_deck_ratio"] > 0.99:
        pen += 1e7 * (r["max_deck_ratio"] - 0.99)
    if r["max_chord_ratio"] > 0.99:
        pen += 1e7 * (r["max_chord_ratio"] - 0.99)
    if r["max_defl"] > params.MAX_DIAPHRAGM_DEFLECTION_IN - 0.005:
        pen += 1e7 * (r["max_defl"] - (params.MAX_DIAPHRAGM_DEFLECTION_IN - 0.005))
    if r["max_b1_ratio"] > 0.99:
        pen += 1e7 * (r["max_b1_ratio"] - 0.99)
    if r["tot_cost"] > params.COST_CAP_USD:
        pen += 1e7 * (r["tot_cost"] - params.COST_CAP_USD) / 1000.0
    return r["tot_cost"] + pen, r

# Start from an initial feasible-ish state and run coordinate descent + random 2-opt
t0 = time.time()
rng = random.Random(42)
best_global_cost = 1e18
best_global_state = None
best_global_res = None

zones = list(params.DECK_ZONES.keys())
chords = list(params.CHORD_LINES.keys())

for restart in range(6):
    if restart == 0:
        cur_z = {z: 10 for z in zones} # D18-36/9-4
        cur_c = {c: 0 for c in chords}
    elif restart == 1:
        cur_z = {z: 15 for z in zones} # D16-36/9-6
        cur_c = {c: 0 for c in chords}
    else:
        pool = sorted(rng.sample(range(len(deck_list)), 4))
        cur_z = {z: rng.choice(pool) for z in zones}
        cur_c = {c: rng.randint(0, 3) for c in chords}

    cur_score, cur_r = score_state(cur_z, cur_c)
    improved = True
    while improved and (time.time() - t0) < 45.0:
        improved = False
        # Try changing each zone to any of the already-used decks, or cheapest decks, or stiffer decks
        used_set = set(cur_z.values())
        cand_decks = list(range(len(deck_list)))
        for z in zones:
            orig = cur_z[z]
            best_d = orig
            for d_i in cand_decks:
                if d_i == orig:
                    continue
                if len(used_set | {d_i}) > params.MAX_DECK_TYPES and len(set(cur_z.values()) - {orig} | {d_i}) > params.MAX_DECK_TYPES:
                    continue
                cur_z[z] = d_i
                sc, r = score_state(cur_z, cur_c)
                if sc < cur_score - 1e-6:
                    cur_score, cur_r, best_d = sc, r, d_i
                    improved = True
            cur_z[z] = best_d
            used_set = set(cur_z.values())

        for c in chords:
            orig = cur_c[c]
            best_ci = orig
            for c_i in range(len(chord_list)):
                if c_i == orig:
                    continue
                cur_c[c] = c_i
                sc, r = score_state(cur_z, cur_c)
                if sc < cur_score - 1e-6:
                    cur_score, cur_r, best_ci = sc, r, c_i
                    improved = True
            cur_c[c] = best_ci

    if cur_r["feasible"] and cur_r["tot_cost"] < best_global_cost:
        best_global_cost = cur_r["tot_cost"]
        best_global_state = (dict(cur_z), dict(cur_c))
        best_global_res = cur_r
    print(f"Restart {restart}: feasible={cur_r['feasible']}, cost=${cur_r['tot_cost']:.2f}, score={cur_score:.1f}, b1_r={cur_r['max_b1_ratio']:.4f}, defl={cur_r['max_defl']:.4f}, deck_r={cur_r['max_deck_ratio']:.4f}")

if best_global_state is not None:
    bz, bc = best_global_state
    print("\n=== BEST FEASIBLE DESIGN FOUND ===")
    print(f"Total Cost: ${best_global_res['tot_cost']:,.2f} (Deck=${best_global_res['deck_cost']:,.2f}, Chord=${best_global_res['chord_cost']:,.2f}, Conn=${best_global_res['conn_cost']:,.2f})")
    print(f"Max deck ratio: {best_global_res['max_deck_ratio']:.4f}")
    print(f"Max chord ratio: {best_global_res['max_chord_ratio']:.4f}")
    print(f"Max defl: {best_global_res['max_defl']:.4f} in (limit 0.55)")
    print(f"Max B1 ratio: {best_global_res['max_b1_ratio']:.4f} {best_global_res['worst_b1']}")
    print(f"Tiedowns: {best_global_res['n_tiedowns']}, Embeds(ceil): {best_global_res['n_embeds_ceil']}, Embeds(edge): {best_global_res['n_embeds_edge']}")
    print("Zones:")
    for z in sorted(zones):
        d = deck_list[bz[z]]
        print(f"  {z}: {d['deck_code']} (cap={d['capacity_asd_plf']:.1f}, shear={best_global_res['res']['zone_max_shear'][z]:.1f})")
    print("Chords:")
    for c in chords:
        ch = chord_list[bc[c]]
        print(f"  {c}: {ch['section_code']} (allow_c={ch['allowable_compression_kips']}, force={best_global_res['res']['chord_max_force'][c].max():.2f})")

    out_json = {
        "zones": {z: deck_list[bz[z]]["deck_code"] for z in sorted(zones)},
        "chords": {c: chord_list[bc[c]]["section_code"] for c in chords},
    }
    with open("/tmp/project/results/design.json", "w") as f:
        json.dump(out_json, f, indent=2)
