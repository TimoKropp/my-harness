"""Clean design evaluator and optimizer for Building A2."""
import os
import json
import time
import random
import numpy as np
import params
import model


def get_zone_areas(m2):
    areas = {}
    for zid in params.DECK_ZONES:
        cnt = sum(1 for z in m2.elem_zones if z == zid)
        areas[zid] = cnt * (m2.H ** 2)
    return areas


def get_chord_lengths():
    return {
        cid: float(np.hypot(x1 - x0, y1 - y0))
        for cid, (x0, y0, x1, y1, _) in params.CHORD_LINES.items()
    }


def evaluate_design(m2, F2, panels_df, panel_pier_indices, zone_areas, chord_lengths,
                    deck_list, chord_list, zone_deck_idx, chord_sec_idx, embed_mode="ceil"):
    zone_Gp = {}
    deck_cost = 0.0
    used_decks = set()
    for zid, d_i in zone_deck_idx.items():
        d = deck_list[d_i]
        used_decks.add(d["deck_code"])
        mult = params.Z22_STIFFNESS_MULT if zid == "Z22" else 1.0
        zone_Gp[zid] = d["shear_stiffness_G_prime_kip_per_in"] * mult
        deck_cost += zone_areas[zid] * d["installed_cost_usd_per_sf"]

    chord_A = {}
    chord_cost = 0.0
    for cid, c_i in chord_sec_idx.items():
        c = chord_list[c_i]
        chord_A[cid] = c["area_in2"]
        chord_cost += chord_lengths[cid] * c["weight_plf"] * params.CHORD_STEEL_RATE_USD_PER_LB

    U = m2.solve_all(zone_Gp, chord_A, F2)
    res = m2.postprocess(U, zone_Gp, chord_A)

    max_deck_ratio = 0.0
    for zid, d_i in zone_deck_idx.items():
        cap = deck_list[d_i]["capacity_asd_plf"]
        q = res["zone_max_shear"][zid]
        max_deck_ratio = max(max_deck_ratio, q / cap)

    max_chord_ratio = 0.0
    for cid, c_i in chord_sec_idx.items():
        cap = chord_list[c_i]["allowable_compression_kips"]
        f = float(res["chord_max_force"][cid].max())
        max_chord_ratio = max(max_chord_ratio, f / cap)

    max_defl = max(float(res["rel_defl_x_in"].max()), float(res["rel_defl_y_in"].max()))
    max_pier_drift = float(res["pier_disps_in"].max())

    max_b1_ratio = 0.0
    worst_b1 = None
    n_tiedowns = 0
    n_embeds = 0
    max_t1_ratio = 0.0
    panel_details = {}
    for _, p in panels_df.iterrows():
        mark = p["panel"]
        v_scen = np.zeros(len(params.SCENARIOS))
        for i, nid, dof_dir, k_ft in panel_pier_indices[mark]:
            v_scen += k_ft * U[2 * nid + dof_dir, :]
        v_max = float(np.max(np.abs(v_scen)))
        b1_r = v_max / p["B1_cap_kips"]
        if b1_r > max_b1_ratio:
            max_b1_ratio = b1_r
            worst_b1 = (mark, v_max, p["B1_cap_kips"])
        m_ot = v_max * params.ROOF_DECK_EL_FT
        m_res = p["M_res_kip_ft"]
        need_td = m_ot > m_res
        if need_td:
            n_tiedowns += 1
            t1_cap_m = m_res + params.TIEDOWN_T1_ASD_KIPS * p["length_ft"]
            max_t1_ratio = max(max_t1_ratio, m_ot / t1_cap_m)
        if embed_mode == "ceil":
            n_sp = max(2, int(np.ceil(p["length_ft"] / 8.0)))
        else:
            # 2 ft edge distance => ceil((L-4)/8) + 1 for L > 12, else 2
            n_sp = max(2, int(np.ceil((p["length_ft"] - 4.0) / 8.0)) + 1)
        n_sh = int(np.ceil(v_max / params.EMBED_E1_ASD_KIPS))
        emb = max(n_sp, n_sh)
        n_embeds += emb
        panel_details[mark] = {
            "v_max": v_max,
            "b1_cap": p["B1_cap_kips"],
            "m_ot": m_ot,
            "m_res": m_res,
            "tiedown": "yes" if need_td else "no",
            "embeds": emb,
        }

    conn_cost = n_embeds * params.EMBED_E1_COST_USD + n_tiedowns * params.TIEDOWN_T1_COST_USD
    tot_cost = deck_cost + chord_cost + conn_cost
    feasible = (
        len(used_decks) <= params.MAX_DECK_TYPES
        and max_deck_ratio <= 1.0
        and max_chord_ratio <= 1.0
        and max_defl <= params.MAX_DIAPHRAGM_DEFLECTION_IN
        and max_pier_drift <= params.ROOF_DECK_EL_FT * 12.0 * params.MAX_PIER_DRIFT_RATIO
        and max_b1_ratio <= 1.0
        and max_t1_ratio <= 1.0
        and tot_cost <= params.COST_CAP_USD
    )
    return {
        "feasible": feasible,
        "tot_cost": float(tot_cost),
        "deck_cost": float(deck_cost),
        "chord_cost": float(chord_cost),
        "conn_cost": float(conn_cost),
        "n_decks": len(used_decks),
        "max_deck_ratio": float(max_deck_ratio),
        "max_chord_ratio": float(max_chord_ratio),
        "max_defl": float(max_defl),
        "max_pier_drift": float(max_pier_drift),
        "max_b1_ratio": float(max_b1_ratio),
        "worst_b1": worst_b1,
        "max_t1_ratio": float(max_t1_ratio),
        "n_tiedowns": n_tiedowns,
        "n_embeds": n_embeds,
        "panel_details": panel_details,
        "U": U,
        "res": res,
    }


if __name__ == "__main__":
    os.makedirs("/tmp/project/results", exist_ok=True)
    decks_df, chords_df = model.load_catalogues()
    panels_df, piers_df = model.load_asbuilt_panels_and_piers()
    ll_df, _ = model.compute_wind_line_loads(panels_df)
    m2 = model.DiaphMTModel(5.0, piers_df)
    F2 = m2.build_load_matrix(ll_df)
    panel_pier_indices = {p: [] for p in panels_df["panel"]}
    for i, (pr, nid, dof_dir, k_ft) in enumerate(m2.pier_attachments):
        panel_pier_indices[pr["panel"]].append((i, nid, dof_dir, k_ft))
    zone_areas = get_zone_areas(m2)
    chord_lengths = get_chord_lengths()
    deck_list = decks_df.to_dict("records")
    chord_list = chords_df.to_dict("records")
    code_to_didx = {d["deck_code"]: i for i, d in enumerate(deck_list)}
    code_to_cidx = {c["section_code"]: i for i, c in enumerate(chord_list)}

    zones = list(params.DECK_ZONES.keys())
    chords = list(params.CHORD_LINES.keys())

    def eval_fn(zi, ci):
        return evaluate_design(m2, F2, panels_df, panel_pier_indices, zone_areas, chord_lengths,
                               deck_list, chord_list, zi, ci)

    def score_fn(zi, ci):
        r = eval_fn(zi, ci)
        pen = 0.0
        if r["n_decks"] > params.MAX_DECK_TYPES:
            pen += 1e7 * (r["n_decks"] - params.MAX_DECK_TYPES)
        if r["max_deck_ratio"] > 0.985:
            pen += 1e7 * (r["max_deck_ratio"] - 0.985)
        if r["max_chord_ratio"] > 0.985:
            pen += 1e7 * (r["max_chord_ratio"] - 0.985)
        if r["max_defl"] > 0.545:
            pen += 1e7 * (r["max_defl"] - 0.545)
        if r["max_b1_ratio"] > 0.985:
            pen += 1e7 * (r["max_b1_ratio"] - 0.985)
        if r["tot_cost"] > params.COST_CAP_USD:
            pen += 1e7 * (r["tot_cost"] - params.COST_CAP_USD) / 1000.0
        return r["tot_cost"] + pen, r

    # Start from previous best and do multi-start + swap search
    seed_z = {
        "Z11": code_to_didx["D22-36/4-2"],
        "Z12": code_to_didx["D22-36/7-4"],
        "Z13": code_to_didx["D22-36/7-4"],
        "Z21": code_to_didx["D22-36/4-2"],
        "Z22": code_to_didx["D22-36/4-2"],
        "Z23": code_to_didx["D22-36/4-2"],
        "Z31": code_to_didx["D22-36/7-4"],
        "Z32": code_to_didx["D22-36/4-2"],
        "Z33": code_to_didx["D22-36/7-4"],
        "Z41": code_to_didx["D20-36/7-4"],
        "Z42": code_to_didx["D16-36/9-6"],
        "Z43": code_to_didx["D22-36/4-2"],
    }
    seed_c = {c: 0 for c in chords}
    seed_c["C-E2"] = code_to_cidx["PL8x1/2"]

    t0 = time.time()
    rng = random.Random(123)
    best_cost = 1e18
    best_state = None
    best_r = None

    for restart in range(10):
        if restart == 0:
            cur_z, cur_c = dict(seed_z), dict(seed_c)
        else:
            cur_z = dict(best_state[0]) if best_state else dict(seed_z)
            cur_c = dict(best_state[1]) if best_state else dict(seed_c)
            # Perturb 2-3 zones randomly
            for z in rng.sample(zones, 3):
                cur_z[z] = rng.randint(0, len(deck_list) - 1)
            # Keep at most 4 deck types by mapping excess to most common
            while len(set(cur_z.values())) > params.MAX_DECK_TYPES:
                vals = list(cur_z.values())
                least = min(set(vals), key=vals.count)
                most = max(set(vals), key=vals.count)
                for z in zones:
                    if cur_z[z] == least:
                        cur_z[z] = most

        cur_sc, cur_r = score_fn(cur_z, cur_c)
        improved = True
        while improved and (time.time() - t0) < 40.0:
            improved = False
            for z in zones:
                orig = cur_z[z]
                best_d = orig
                for d_i in range(len(deck_list)):
                    if d_i == orig:
                        continue
                    trial_set = set(cur_z.values())
                    cur_z[z] = d_i
                    if len(set(cur_z.values())) > params.MAX_DECK_TYPES:
                        cur_z[z] = orig
                        continue
                    sc, r = score_fn(cur_z, cur_c)
                    if sc < cur_sc - 1e-6:
                        cur_sc, cur_r, best_d = sc, r, d_i
                        improved = True
                cur_z[z] = best_d

            for c in chords:
                orig = cur_c[c]
                best_ci = orig
                for c_i in range(len(chord_list)):
                    if c_i == orig:
                        continue
                    cur_c[c] = c_i
                    sc, r = score_fn(cur_z, cur_c)
                    if sc < cur_sc - 1e-6:
                        cur_sc, cur_r, best_ci = sc, r, c_i
                        improved = True
                cur_c[c] = best_ci

        if cur_r["feasible"] and cur_r["tot_cost"] < best_cost and cur_sc < 1e6:
            best_cost = cur_r["tot_cost"]
            best_state = (dict(cur_z), dict(cur_c))
            best_r = cur_r
        print(f"Restart {restart}: feas={cur_r['feasible']} cost=${cur_r['tot_cost']:,.2f} b1={cur_r['max_b1_ratio']:.4f} defl={cur_r['max_defl']:.4f} deck={cur_r['max_deck_ratio']:.4f}")

    bz, bc = best_state
    out_json = {
        "zones": {z: deck_list[bz[z]]["deck_code"] for z in sorted(zones)},
        "chords": {c: chord_list[bc[c]]["section_code"] for c in chords},
    }
    with open("/tmp/project/results/design.json", "w") as f:
        json.dump(out_json, f, indent=2)
    print("\nSaved optimal design to /tmp/project/results/design.json:")
    print(json.dumps(out_json, indent=2))
    print(f"Total cost: ${best_r['tot_cost']:,.2f}")
