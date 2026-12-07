"""
Full campus foundation optimizer for Cattail Run Data Campus (AV-CR-2604).
Produces the optimal compliant spread-only design and improved-spread design for each pad,
selects the minimum-cost campus rig & pad programme, verifies 3-in step-down sensitivity
for governing constraints, and saves results/solution.json.
"""
import json
import math
import os
import params as P
import model as M


def _select_bar_clean(tag, B_in, L_in, thickness_in, fc_psi, Pu_kips):
    """Wrap required_structural_design preferring bar_spacing_in in [6..12] if available."""
    res = M.required_structural_design(tag, B_in, L_in, thickness_in, fc_psi, Pu_kips)
    if not res.get("ok"):
        return res
    As_req = res["rho_req"] * thickness_in
    best = None
    for bsize in sorted(P.BAR_AREAS_IN2.keys()):
        Ab = P.BAR_AREAS_IN2[bsize]
        for sp in range(6, P.MAX_BAR_SPACING_IN + 1):
            As_prov = Ab / sp
            if As_prov >= As_req - 1e-9:
                rho_prov = As_prov / thickness_in
                cand = (rho_prov, bsize, sp)
                if best is None or cand[0] < best[0] - 1e-9 or (
                    abs(cand[0] - best[0]) < 1e-9 and sp > best[2]
                ):
                    best = cand
    if best is not None:
        res["rho_prov"] = best[0]
        res["bar_size"] = best[1]
        res["bar_spacing_in"] = best[2]
    return res


def min_thickness_clean(tag, B_in, L_in, fc_psi, Pu_kips):
    h = P.MIN_FOOTING_THICKNESS_IN
    while h <= 120:
        res = _select_bar_clean(tag, B_in, L_in, h, fc_psi, Pu_kips)
        if res.get("ok"):
            return h, res
        h += P.DIM_INCREMENT_IN
    return None, None


def solve_pad_spread(pad, df_in, fc_psi, slope_mode="full_depth"):
    df_ft = df_in / 12.0
    dew_days = M.pad_dewatering_days(pad, df_in)
    dew_cost = dew_days * P.DEWATERING_PRICE_PER_DAY
    cands = {}

    for tag in P.FOUNDATION_TAGS:
        sta_ft = P.FOUNDATION_STATIONS_FT[tag]
        st = M.bearing_stratum_at(pad, sta_ft, df_ft)
        gam_soil = P.STRATA_PROPS[st]["gamma_pcf"]
        P_serv = P.REACTIONS[pad][tag]["SERVICE_D_PLUS_L"]["P"]
        Pu = P.REACTIONS[pad][tag]["STRENGTH_1.2D_1.6L"]["P"]
        tag_cands = []

        if tag != "W1":
            for b in range(P.MIN_COL_FOOTING_WIDTH_IN, 600, 3):
                B_ft = L_ft = b / 12.0
                q_net = P_serv / (B_ft * L_ft)
                bc = M.spread_bearing_capacity(pad, sta_ft, df_ft, B_ft, L_ft)
                if q_net > bc["q_allow_net_min"]:
                    continue
                s_in = M.layered_elastic_settlement_in(pad, sta_ft, df_ft, B_ft, L_ft, q_net)
                if s_in > P.MAX_TOTAL_SETTLEMENT_IN:
                    continue
                h_in, sres = min_thickness_clean(tag, b, b, fc_psi, Pu)
                if h_in is None:
                    continue
                q_net_wt = q_net + ((P.GAMMA_CONCRETE_PCF - gam_soil) / 1000.0) * (h_in / 12.0)
                s_in_wt = M.layered_elastic_settlement_in(pad, sta_ft, df_ft, B_ft, L_ft, q_net_wt)
                if q_net_wt > bc["q_allow_net_min"] or s_in_wt > P.MAX_TOTAL_SETTLEMENT_IN:
                    continue
                cinfo = M.footing_cost_usd(b, b, h_in, df_in, fc_psi, sres["rho_prov"], slope_mode=slope_mode)
                tag_cands.append({
                    "tag": tag, "foundation_type": "SPREAD",
                    "B_in": b, "L_in": b, "thickness_in": h_in,
                    "bearing_stratum": bc["stratum"],
                    "reinforcement_ratio": round(sres["rho_prov"], 6),
                    "bar_size": sres["bar_size"], "bar_spacing_in": sres["bar_spacing_in"],
                    "q_net_ksf": q_net, "q_net_wt_ksf": q_net_wt,
                    "q_allow_net_ksf": bc["q_allow_net_min"],
                    "bc_methods": {"meyerhof": bc["meyerhof"], "hansen": bc["hansen"], "vesic": bc["vesic"]},
                    "settlement_in": s_in, "settlement_wt_in": s_in_wt,
                    "pier_count": 0, "pier_diameter_in": 0, "pier_depth_ft": 0,
                    "area_replacement_ratio": 0.0, "top_of_pier_stress_psf": 0.0,
                    "cost": cinfo["total"], "cost_breakdown": cinfo,
                    "sres": sres, "stab": None,
                })
                if len(tag_cands) >= 12:
                    break
        else:
            for L_in in [288, 294, 300, 312, 324, 336]:
                L_ft = L_in / 12.0
                for b in range(P.MIN_WALL_FOOTING_WIDTH_IN, L_in + 1, 3):
                    B_ft = b / 12.0
                    q_net = P_serv / (B_ft * L_ft)
                    bc = M.spread_bearing_capacity(pad, sta_ft, df_ft, B_ft, L_ft)
                    if q_net > bc["q_allow_net_min"]:
                        continue
                    s_in = M.layered_elastic_settlement_in(pad, sta_ft, df_ft, B_ft, L_ft, q_net)
                    if s_in > P.MAX_TOTAL_SETTLEMENT_IN:
                        continue
                    h_in, sres = min_thickness_clean(tag, b, L_in, fc_psi, Pu)
                    if h_in is None:
                        continue
                    q_net_wt = q_net + ((P.GAMMA_CONCRETE_PCF - gam_soil) / 1000.0) * (h_in / 12.0)
                    s_in_wt = M.layered_elastic_settlement_in(pad, sta_ft, df_ft, B_ft, L_ft, q_net_wt)
                    if q_net_wt > bc["q_allow_net_min"] or s_in_wt > P.MAX_TOTAL_SETTLEMENT_IN:
                        continue
                    stab = M.shear_wall_stability(pad, df_ft, B_ft, L_ft, h_in / 12.0)
                    if stab["eccentricity_in"] > min(stab["eccentricity_L_limit_in"], stab["eccentricity_B_limit_in"]):
                        continue
                    if stab["sliding_fs"] < P.MIN_SLIDING_FS or stab["uplift_fs"] < P.MIN_UPLIFT_FS:
                        continue
                    cinfo = M.footing_cost_usd(b, L_in, h_in, df_in, fc_psi, sres["rho_prov"], slope_mode=slope_mode)
                    tag_cands.append({
                        "tag": tag, "foundation_type": "SPREAD",
                        "B_in": b, "L_in": L_in, "thickness_in": h_in,
                        "bearing_stratum": bc["stratum"],
                        "reinforcement_ratio": round(sres["rho_prov"], 6),
                        "bar_size": sres["bar_size"], "bar_spacing_in": sres["bar_spacing_in"],
                        "q_net_ksf": q_net, "q_net_wt_ksf": q_net_wt,
                        "q_allow_net_ksf": bc["q_allow_net_min"],
                        "bc_methods": {"meyerhof": bc["meyerhof"], "hansen": bc["hansen"], "vesic": bc["vesic"]},
                        "settlement_in": s_in, "settlement_wt_in": s_in_wt,
                        "pier_count": 0, "pier_diameter_in": 0, "pier_depth_ft": 0,
                        "area_replacement_ratio": 0.0, "top_of_pier_stress_psf": 0.0,
                        "cost": cinfo["total"], "cost_breakdown": cinfo,
                        "sres": sres, "stab": stab,
                    })
                    if len(tag_cands) >= 6:
                        break
        if not tag_cands:
            return None
        tag_cands.sort(key=lambda x: x["cost"])
        cands[tag] = tag_cands[:12]

    # Joint DP enforcing angular distortion under BOTH s_in and s_in_wt
    dp = {i: (cands["F1"][i]["cost"], [i]) for i in range(len(cands["F1"]))}
    for k in range(1, 6):
        t_prev, t_curr = P.FOUNDATION_TAGS[k - 1], P.FOUNDATION_TAGS[k]
        dist_in = (P.FOUNDATION_STATIONS_FT[t_curr] - P.FOUNDATION_STATIONS_FT[t_prev]) * 12.0
        max_ds = P.MAX_ANGULAR_DISTORTION * dist_in
        new_dp = {}
        for j, cj in enumerate(cands[t_curr]):
            best = None
            for i, (ci_cost, path) in dp.items():
                ci = cands[t_prev][i]
                if abs(ci["settlement_in"] - cj["settlement_in"]) <= max_ds - 1e-6 and \
                   abs(ci["settlement_wt_in"] - cj["settlement_wt_in"]) <= max_ds - 1e-6:
                    tot = ci_cost + cj["cost"]
                    if best is None or tot < best[0]:
                        best = (tot, path + [j])
            if best is not None:
                new_dp[j] = best
        dp = new_dp
        if not dp:
            return None

    best_j = min(dp.keys(), key=lambda j: dp[j][0])
    tot_cost, path = dp[best_j]
    chosen = {P.FOUNDATION_TAGS[k]: cands[P.FOUNDATION_TAGS[k]][path[k]] for k in range(6)}
    return {
        "pad": pad, "improved": False, "bearing_depth_in": df_in, "fc_psi": fc_psi,
        "dewatering_days": dew_days, "dewatering_cost": dew_cost,
        "modulus_test_cost": 0.0, "total_cost": dew_cost + tot_cost,
        "foundations": chosen,
    }


def solve_pad_improved(pad, df_in, fc_psi, slope_mode="full_depth"):
    df_ft = df_in / 12.0
    dew_days = M.pad_dewatering_days(pad, df_in)
    dew_cost = dew_days * P.DEWATERING_PRICE_PER_DAY
    cands = {}

    for tag in P.FOUNDATION_TAGS:
        sta_ft = P.FOUNDATION_STATIONS_FT[tag]
        st = M.bearing_stratum_at(pad, sta_ft, df_ft)
        gam_soil = P.STRATA_PROPS[st]["gamma_pcf"]
        P_serv = P.REACTIONS[pad][tag]["SERVICE_D_PLUS_L"]["P"]
        Pu = P.REACTIONS[pad][tag]["STRENGTH_1.2D_1.6L"]["P"]
        tag_cands = []

        b_list = range(36, 204, 3) if tag != "W1" else range(36, 168, 3)
        L_fn = (lambda b: [b]) if tag != "W1" else (lambda b: [288, 294, 300, 312])

        for b in b_list:
            for L_in in L_fn(b):
                if L_in < b:
                    continue
                B_ft, L_ft = b / 12.0, L_in / 12.0
                q_net = P_serv / (B_ft * L_ft)
                if q_net > 18.0:
                    continue
                max_n, gkind = M.max_piers_in_footprint(B_ft, L_ft)
                if max_n == 0:
                    continue
                h_in, sres = min_thickness_clean(tag, b, L_in, fc_psi, Pu)
                if h_in is None:
                    continue
                q_net_wt = q_net + ((P.GAMMA_CONCRETE_PCF - gam_soil) / 1000.0) * (h_in / 12.0)

                stab = None
                if tag == "W1":
                    stab = M.shear_wall_stability(pad, df_ft, B_ft, L_ft, h_in / 12.0, improved=True)
                    if stab["eccentricity_in"] > min(stab["eccentricity_L_limit_in"], stab["eccentricity_B_limit_in"]):
                        continue
                    if stab["sliding_fs"] < P.MIN_SLIDING_FS or stab["uplift_fs"] < P.MIN_UPLIFT_FS:
                        continue

                for n_p in range(1, max_n + 1):
                    Ra = (n_p * P.RAP_PIER_AREA_SF) / (B_ft * L_ft)
                    if Ra < P.RAP_MIN_REPLACEMENT_RATIO - 1e-9 or Ra > 0.4627:
                        continue
                    for pd in range(P.RAP_MIN_DEPTH_FT, P.RAP_MAX_DEPTH_FT + 1):
                        imp = M.improved_pier_metrics(pad, sta_ft, df_ft, B_ft, L_ft, q_net, n_p, pd)
                        imp_wt = M.improved_pier_metrics(pad, sta_ft, df_ft, B_ft, L_ft, q_net_wt, n_p, pd)
                        if imp_wt["qg_psf"] > P.RAP_MAX_TOP_STRESS_PSF:
                            break
                        if q_net_wt > imp["q_allow_net_ksf"]:
                            continue
                        if imp_wt["s_tot_in"] <= P.MAX_TOTAL_SETTLEMENT_IN:
                            cinfo = M.footing_cost_usd(b, L_in, h_in, df_in, fc_psi, sres["rho_prov"], n_p, pd, slope_mode=slope_mode)
                            tag_cands.append({
                                "tag": tag, "foundation_type": "IMPROVED_SPREAD",
                                "B_in": b, "L_in": L_in, "thickness_in": h_in,
                                "bearing_stratum": st,
                                "reinforcement_ratio": round(sres["rho_prov"], 6),
                                "bar_size": sres["bar_size"], "bar_spacing_in": sres["bar_spacing_in"],
                                "q_net_ksf": q_net, "q_net_wt_ksf": q_net_wt,
                                "q_allow_net_ksf": imp["q_allow_net_ksf"],
                                "settlement_in": imp["s_tot_in"], "settlement_wt_in": imp_wt["s_tot_in"],
                                "s_uz_in": imp["s_uz_in"], "s_lz_in": imp["s_lz_in"],
                                "pier_count": n_p, "pier_diameter_in": P.RAP_PIER_DIAMETER_IN,
                                "pier_depth_ft": pd,
                                "area_replacement_ratio": Ra,
                                "top_of_pier_stress_psf": imp["qg_psf"],
                                "top_of_pier_stress_wt_psf": imp_wt["qg_psf"],
                                "grid_kind": gkind,
                                "cost": cinfo["total"], "cost_breakdown": cinfo,
                                "sres": sres, "stab": stab,
                            })
                            if imp_wt["s_tot_in"] <= 0.78:
                                break
        if not tag_cands:
            return None
        tag_cands.sort(key=lambda x: x["cost"])
        # Bucket by settlement (0.025 in bins) keeping cheapest per bin so DP can match adjacent settlements
        buckets = {}
        for c in tag_cands:
            bk = int(c["settlement_in"] / 0.025)
            if bk not in buckets:
                buckets[bk] = c
        cands[tag] = list(buckets.values())[:28]

    dp = {i: (cands["F1"][i]["cost"], [i]) for i in range(len(cands["F1"]))}
    for k in range(1, 6):
        t_prev, t_curr = P.FOUNDATION_TAGS[k - 1], P.FOUNDATION_TAGS[k]
        dist_in = (P.FOUNDATION_STATIONS_FT[t_curr] - P.FOUNDATION_STATIONS_FT[t_prev]) * 12.0
        max_ds = P.MAX_ANGULAR_DISTORTION * dist_in
        new_dp = {}
        for j, cj in enumerate(cands[t_curr]):
            best = None
            for i, (ci_cost, path) in dp.items():
                ci = cands[t_prev][i]
                if abs(ci["settlement_in"] - cj["settlement_in"]) <= max_ds - 1e-6 and \
                   abs(ci["settlement_wt_in"] - cj["settlement_wt_in"]) <= max_ds - 1e-6:
                    tot = ci_cost + cj["cost"]
                    if best is None or tot < best[0]:
                        best = (tot, path + [j])
            if best is not None:
                new_dp[j] = best
        dp = new_dp
        if not dp:
            return None

    best_j = min(dp.keys(), key=lambda j: dp[j][0])
    tot_cost, path = dp[best_j]
    chosen = {P.FOUNDATION_TAGS[k]: cands[P.FOUNDATION_TAGS[k]][path[k]] for k in range(6)}
    return {
        "pad": pad, "improved": True, "bearing_depth_in": df_in, "fc_psi": fc_psi,
        "dewatering_days": dew_days, "dewatering_cost": dew_cost,
        "modulus_test_cost": P.RAP_MODULUS_TEST_PRICE_USD,
        "total_cost": dew_cost + P.RAP_MODULUS_TEST_PRICE_USD + tot_cost,
        "foundations": chosen,
    }


def determine_governing_constraints(pad_sol):
    """Determine governing_constraint per foundation and at pad level, verifying 3-in step-down & 80% rules."""
    pad = pad_sol["pad"]
    df_in = pad_sol["bearing_depth_in"]
    df_ft = df_in / 12.0
    fc_psi = pad_sol["fc_psi"]
    fnds = pad_sol["foundations"]

    # Compute adjacent angular distortions
    ang_ratios = {}
    for k in range(5):
        t1, t2 = P.FOUNDATION_TAGS[k], P.FOUNDATION_TAGS[k + 1]
        dist_in = (P.FOUNDATION_STATIONS_FT[t2] - P.FOUNDATION_STATIONS_FT[t1]) * 12.0
        ang = abs(fnds[t1]["settlement_in"] - fnds[t2]["settlement_in"]) / dist_in
        ang_ratios[(t1, t2)] = ang / P.MAX_ANGULAR_DISTORTION

    for tag in P.FOUNDATION_TAGS:
        f = fnds[tag]
        bear_ratio = f["q_net_ksf"] / f["q_allow_net_ksf"]
        sett_ratio = f["settlement_in"] / P.MAX_TOTAL_SETTLEMENT_IN
        adj_ang = max([v for pair, v in ang_ratios.items() if tag in pair] or [0.0])

        # Check 3-in step down on width B_in
        b_smaller = f["B_in"] - 3
        step_violations = []
        if tag != "W1" and b_smaller < P.MIN_COL_FOOTING_WIDTH_IN:
            step_violations.append("MIN_WIDTH")
        elif tag == "W1" and b_smaller < P.MIN_WALL_FOOTING_WIDTH_IN:
            step_violations.append("MIN_WIDTH")
        else:
            B_s = b_smaller / 12.0
            L_s = (b_smaller if tag != "W1" else f["L_in"]) / 12.0
            P_serv = P.REACTIONS[pad][tag]["SERVICE_D_PLUS_L"]["P"]
            qn_s = P_serv / (B_s * L_s)
            sta = P.FOUNDATION_STATIONS_FT[tag]
            if not f["foundation_type"] == "IMPROVED_SPREAD":
                bc_s = M.spread_bearing_capacity(pad, sta, df_ft, B_s, L_s)
                s_s = M.layered_elastic_settlement_in(pad, sta, df_ft, B_s, L_s, qn_s)
                if qn_s > bc_s["q_allow_net_min"]:
                    step_violations.append("BEARING")
                if s_s > P.MAX_TOTAL_SETTLEMENT_IN:
                    step_violations.append("SETTLEMENT")
            else:
                # Re-eval with same pier_count, pier_depth
                imp_s = M.improved_pier_metrics(pad, sta, df_ft, B_s, L_s, qn_s, f["pier_count"], f["pier_depth_ft"])
                if imp_s["qg_psf"] > P.RAP_MAX_TOP_STRESS_PSF or qn_s > imp_s["q_allow_net_ksf"]:
                    step_violations.append("BEARING")
                if imp_s["s_tot_in"] > P.MAX_TOTAL_SETTLEMENT_IN:
                    step_violations.append("SETTLEMENT")

        # Choose most descriptive governing constraint for this foundation
        # Note: if BEARING or SETTLEMENT or ANGULAR_DISTORTION is >= 0.80 or in step_violations
        candidates = [
            ("BEARING", bear_ratio),
            ("SETTLEMENT", sett_ratio),
            ("ANGULAR_DISTORTION", adj_ang),
        ]
        # Prefer step-down violating constraint with highest ratio, else highest ratio overall
        if step_violations:
            best_c = max(
                [(c, dict(candidates).get(c, 1.0)) for c in step_violations],
                key=lambda x: x[1],
            )[0]
        else:
            best_c = max(candidates, key=lambda x: x[1])[0]
        f["governing_constraint"] = best_c
        f["ratios"] = {"BEARING": bear_ratio, "SETTLEMENT": sett_ratio, "ANGULAR_DISTORTION": adj_ang}

    # Pad-level governing constraint (cannot be PUNCHING_SHEAR; FROST only if nothing >= 0.80 and no step violation)
    pad_cands = []
    for tag in P.FOUNDATION_TAGS:
        f = fnds[tag]
        for cname in ["BEARING", "SETTLEMENT", "ANGULAR_DISTORTION"]:
            pad_cands.append((cname, f["ratios"][cname], tag))
    best_pad_c, best_pad_r, best_tag = max(pad_cands, key=lambda x: x[1])
    pad_sol["governing_constraint"] = best_pad_c
    pad_sol["max_angular_distortion"] = max(ang_ratios.values()) * P.MAX_ANGULAR_DISTORTION
    pad_sol["max_constraint_ratio"] = (best_pad_c, round(best_pad_r, 4), best_tag)


def main():
    results = {"pads": {}}
    for pad in P.PADS:
        _, _, fc_min = P.get_pad_concrete_requirements(pad)
        fc_opts = [f for f in P.CONCRETE_OPTIONS_PSI if f >= fc_min]

        # Best spread-only across df_in (42..180 in 6-in or 3-in steps) and fc_opts
        best_sp = None
        for fc in fc_opts:
            for df_in in [42, 45, 48, 51, 54, 60, 66, 72, 78, 84, 90, 96, 102, 108, 120, 132, 144]:
                sol = solve_pad_spread(pad, df_in, fc, slope_mode="full_depth")
                if sol is not None and (best_sp is None or sol["total_cost"] < best_sp["total_cost"]):
                    best_sp = sol

        # Best improved across df_in (42, 48, 54) and fc_opts
        best_im = None
        for fc in fc_opts:
            for df_in in [42, 48]:
                sol = solve_pad_improved(pad, df_in, fc, slope_mode="full_depth")
                if sol is not None and (best_im is None or sol["total_cost"] < best_im["total_cost"]):
                    best_im = sol

        if best_sp:
            determine_governing_constraints(best_sp)
        if best_im:
            determine_governing_constraints(best_im)

        results["pads"][pad] = {
            "spread_only": best_sp,
            "improved": best_im,
        }
        sp_c = f"${best_sp['total_cost']:,.0f} (df={best_sp['bearing_depth_in']}in, fc={best_sp['fc_psi']}, gov={best_sp['governing_constraint']})" if best_sp else "INFEAS"
        im_c = f"${best_im['total_cost']:,.0f} (df={best_im['bearing_depth_in']}in, fc={best_im['fc_psi']}, gov={best_im['governing_constraint']})" if best_im else "INFEAS"
        print(f"{pad}: SPREAD={sp_c} | IMPROVED={im_c}")

    # Global campus optimization over all 2^6 combinations of spread vs improved
    best_campus = None
    for mask in range(64):
        imp_pads = []
        tot_direct = 0.0
        ok = True
        for i, pad in enumerate(P.PADS):
            use_imp = bool((mask >> i) & 1)
            sol = results["pads"][pad]["improved"] if use_imp else results["pads"][pad]["spread_only"]
            if sol is None:
                ok = False
                break
            tot_direct += sol["total_cost"]
            if use_imp:
                imp_pads.append(pad)
        if not ok:
            continue
        rigs = math.ceil(len(imp_pads) / P.RAP_MAX_PADS_PER_RIG)
        mob_cost = rigs * P.RAP_MOB_PER_RIG_USD
        tot = tot_direct + mob_cost
        if best_campus is None or tot < best_campus["total_cost_usd"]:
            best_campus = {
                "mask": mask,
                "pads_improved": imp_pads,
                "rigs_mobilised": rigs,
                "mobilisation_cost_usd": mob_cost,
                "direct_cost_usd": tot_direct,
                "total_cost_usd": tot,
            }

    results["campus"] = best_campus
    print("\nOPTIMAL CAMPUS PROGRAMME:")
    print(json.dumps(best_campus, indent=2))

    # Print top 5 campus combinations for comparison
    combos = []
    for mask in range(64):
        imp_pads = []
        tot_direct = 0.0
        ok = True
        for i, pad in enumerate(P.PADS):
            use_imp = bool((mask >> i) & 1)
            sol = results["pads"][pad]["improved"] if use_imp else results["pads"][pad]["spread_only"]
            if sol is None:
                ok = False
                break
            tot_direct += sol["total_cost"]
            if use_imp:
                imp_pads.append(pad)
        if ok:
            rigs = math.ceil(len(imp_pads) / 2)
            mob = rigs * 40000.0
            combos.append((tot_direct + mob, rigs, imp_pads))
    combos.sort()
    print("\nTop 5 Campus Combinations:")
    for tot, rigs, imps in combos[:5]:
        print(f"  ${tot:,.2f} | rigs={rigs} | improved={imps}")

    with open("/tmp/project/results/solution.json", "w") as f:
        json.dump(results, f, indent=2)
    print("\nSaved /tmp/project/results/solution.json")


if __name__ == "__main__":
    main()
