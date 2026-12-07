"""
Compare excavation slope interpretations, check CR-P4 closely, and enforce pad-level angular distortion.
"""
import math
import params as P
import model as M
from explore import optimize_footing_spread, optimize_footing_improved


def pad_spread_at_df(pad, df_in, fc_psi, slope_mode):
    df_ft = df_in / 12.0
    dew_days = M.pad_dewatering_days(pad, df_in)
    dew_cost = dew_days * P.DEWATERING_PRICE_PER_DAY
    # For each tag, collect candidate sizes (so we can satisfy angular distortion if needed)
    cands = {}
    for tag in P.FOUNDATION_TAGS:
        sta_ft = P.FOUNDATION_STATIONS_FT[tag]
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
                h_in, sres = M.min_compliant_thickness(tag, b, b, fc_psi, Pu)
                if h_in is None:
                    continue
                cost = M.footing_cost_usd(b, b, h_in, df_in, fc_psi, sres["rho_prov"], slope_mode=slope_mode)["total"]
                tag_cands.append((cost, b, b, h_in, s_in, bc["q_allow_net_min"], q_net))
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
                    h_in, sres = M.min_compliant_thickness(tag, b, L_in, fc_psi, Pu)
                    if h_in is None:
                        continue
                    stab = M.shear_wall_stability(pad, df_ft, B_ft, L_ft, h_in / 12.0)
                    if stab["eccentricity_in"] > stab["eccentricity_L_limit_in"]:
                        continue
                    if stab["sliding_fs"] < P.MIN_SLIDING_FS or stab["uplift_fs"] < P.MIN_UPLIFT_FS:
                        continue
                    cost = M.footing_cost_usd(b, L_in, h_in, df_in, fc_psi, sres["rho_prov"], slope_mode=slope_mode)["total"]
                    tag_cands.append((cost, b, L_in, h_in, s_in, bc["q_allow_net_min"], q_net))
                    break
        if not tag_cands:
            return None
        tag_cands.sort(key=lambda x: x[0])
        cands[tag] = tag_cands[:8]

    # DP along column line A to minimize cost subject to |s_i - s_{i+1}| / dist_in <= 0.002
    dp = {i: (cands["F1"][i][0], [i]) for i in range(len(cands["F1"]))}
    for k in range(1, 6):
        t_prev, t_curr = P.FOUNDATION_TAGS[k - 1], P.FOUNDATION_TAGS[k]
        dist_in = (P.FOUNDATION_STATIONS_FT[t_curr] - P.FOUNDATION_STATIONS_FT[t_prev]) * 12.0
        max_ds = P.MAX_ANGULAR_DISTORTION * dist_in
        new_dp = {}
        for j, cj in enumerate(cands[t_curr]):
            best = None
            for i, (ci_cost, path) in dp.items():
                si = cands[t_prev][i][4]
                if abs(si - cj[4]) <= max_ds + 1e-9:
                    tot = ci_cost + cj[0]
                    if best is None or tot < best[0]:
                        best = (tot, path + [j])
            if best is not None:
                new_dp[j] = best
        dp = new_dp
        if not dp:
            return None

    best_idx = min(dp.keys(), key=lambda j: dp[j][0])
    tot_cost, path = dp[best_idx]
    return dew_cost + tot_cost, [cands[P.FOUNDATION_TAGS[k]][path[k]] for k in range(6)]


def pad_improved_at_df(pad, df_in, fc_psi, slope_mode, allow_mixed_spread=False):
    df_ft = df_in / 12.0
    dew_days = M.pad_dewatering_days(pad, df_in)
    dew_cost = dew_days * P.DEWATERING_PRICE_PER_DAY
    cands = {}
    for tag in P.FOUNDATION_TAGS:
        sta_ft = P.FOUNDATION_STATIONS_FT[tag]
        P_serv = P.REACTIONS[pad][tag]["SERVICE_D_PLUS_L"]["P"]
        Pu = P.REACTIONS[pad][tag]["STRENGTH_1.2D_1.6L"]["P"]
        tag_cands = []
        if tag != "W1":
            b_list = range(36, 204, 3)
            L_fn = lambda b: [b]
        else:
            b_list = range(36, 168, 3)
            L_fn = lambda b: [288, 294, 300, 312]

        for b in b_list:
            for L_in in L_fn(b):
                if L_in < b:
                    continue
                B_ft, L_ft = b / 12.0, L_in / 12.0
                q_net = P_serv / (B_ft * L_ft)
                if q_net <= 18.0:
                    max_n, grid_kind = M.max_piers_in_footprint(B_ft, L_ft)
                    min_n = max(
                        int(math.ceil(P.RAP_MIN_REPLACEMENT_RATIO * B_ft * L_ft / P.RAP_PIER_AREA_SF)),
                        int(math.ceil(max(0.0, (10.0 * q_net / 18.0 - 1.0) / 9.0) * B_ft * L_ft / P.RAP_PIER_AREA_SF)),
                    )
                    if max_n >= min_n >= 1:
                        h_in, sres = M.min_compliant_thickness(tag, b, L_in, fc_psi, Pu)
                        if h_in is not None:
                            stab_ok = True
                            if tag == "W1":
                                stab = M.shear_wall_stability(pad, df_ft, B_ft, L_ft, h_in / 12.0, improved=True)
                                if stab["eccentricity_in"] > stab["eccentricity_L_limit_in"] or stab["sliding_fs"] < P.MIN_SLIDING_FS or stab["uplift_fs"] < P.MIN_UPLIFT_FS:
                                    stab_ok = False
                            if stab_ok:
                                for n_p in range(min_n, min(max_n, min_n + 2) + 1):
                                    for pd in range(P.RAP_MIN_DEPTH_FT, P.RAP_MAX_DEPTH_FT + 1):
                                        imp = M.improved_pier_metrics(pad, sta_ft, df_ft, B_ft, L_ft, q_net, n_p, pd)
                                        if imp["Ra"] >= P.RAP_MIN_REPLACEMENT_RATIO - 1e-9 and imp["qg_psf"] <= P.RAP_MAX_TOP_STRESS_PSF + 1e-6 and q_net <= imp["q_allow_net_ksf"] + 1e-9 and imp["s_tot_in"] <= P.MAX_TOTAL_SETTLEMENT_IN:
                                            cost = M.footing_cost_usd(b, L_in, h_in, df_in, fc_psi, sres["rho_prov"], n_p, pd, slope_mode=slope_mode)["total"]
                                            tag_cands.append((cost, "IMPROVED_SPREAD", b, L_in, h_in, imp["s_tot_in"], n_p, pd, imp["Ra"], imp["qg_psf"]))
                                            if imp["s_tot_in"] <= 0.85:
                                                break
        if allow_mixed_spread:
            r_sp = optimize_footing_spread(pad, tag, df_in, fc_psi)
            if r_sp is not None:
                cost = M.footing_cost_usd(r_sp["B_in"], r_sp["L_in"], r_sp["h_in"], df_in, fc_psi, r_sp["rho"], slope_mode=slope_mode)["total"]
                tag_cands.append((cost, "SPREAD", r_sp["B_in"], r_sp["L_in"], r_sp["h_in"], r_sp["s_in"], 0, 0, 0.0, 0.0))

        if not tag_cands:
            return None
        # Keep Pareto front in (cost, s_in) + cheapest
        tag_cands.sort(key=lambda x: x[0])
        kept = []
        # bucket by 0.05 in settlement
        buckets = {}
        for c in tag_cands:
            bk = int(c[5] / 0.04)
            if bk not in buckets:
                buckets[bk] = c
        kept = list(buckets.values())[:20]
        cands[tag] = kept

    dp = {i: (cands["F1"][i][0], [i]) for i in range(len(cands["F1"]))}
    for k in range(1, 6):
        t_prev, t_curr = P.FOUNDATION_TAGS[k - 1], P.FOUNDATION_TAGS[k]
        dist_in = (P.FOUNDATION_STATIONS_FT[t_curr] - P.FOUNDATION_STATIONS_FT[t_prev]) * 12.0
        max_ds = P.MAX_ANGULAR_DISTORTION * dist_in
        new_dp = {}
        for j, cj in enumerate(cands[t_curr]):
            best = None
            for i, (ci_cost, path) in dp.items():
                si = cands[t_prev][i][5]
                if abs(si - cj[5]) <= max_ds + 1e-9:
                    tot = ci_cost + cj[0]
                    if best is None or tot < best[0]:
                        best = (tot, path + [j])
            if best is not None:
                new_dp[j] = best
        dp = new_dp
        if not dp:
            return None

    best_idx = min(dp.keys(), key=lambda j: dp[j][0])
    tot_cost, path = dp[best_idx]
    chosen = [cands[P.FOUNDATION_TAGS[k]][path[k]] for k in range(6)]
    has_imp = any(x[1] == "IMPROVED_SPREAD" for x in chosen)
    mod_cost = P.RAP_MODULUS_TEST_PRICE_USD if has_imp else 0.0
    return dew_cost + mod_cost + tot_cost, chosen


if __name__ == "__main__":
    for slope_mode in ["above_4ft", "full_depth"]:
        print(f"\n==================== SLOPE MODE: {slope_mode} ====================")
        for pad in P.PADS:
            _, _, fc = P.get_pad_concrete_requirements(pad)
            best_sp = None
            for df_in in range(42, 181, 6):
                res = pad_spread_at_df(pad, df_in, fc, slope_mode)
                if res is not None:
                    if best_sp is None or res[0] < best_sp[0]:
                        best_sp = (res[0], df_in, res[1])
            im_42 = pad_improved_at_df(pad, 42, fc, slope_mode, allow_mixed_spread=False)
            im_42_mix = pad_improved_at_df(pad, 42, fc, slope_mode, allow_mixed_spread=True)
            sp_str = f"${best_sp[0]:,.0f} @ df={best_sp[1]}in" if best_sp else "INFEAS"
            im_str = f"${im_42[0]:,.0f}" if im_42 else "INFEAS"
            mix_str = f"${im_42_mix[0]:,.0f}" if im_42_mix else "INFEAS"
            print(f"  {pad}: best SPREAD={sp_str} | IMPRV(42in, ex-mob)={im_str} | MIX(42in)={mix_str}")
            if pad == "CR-P4" and im_42:
                print("    CR-P4 IMPRV details:", [(P.FOUNDATION_TAGS[i], x[1], f"{x[2]}x{x[3]}x{x[4]}", f"s={x[5]:.3f}", f"N={x[6]}@{x[7]}") for i, x in enumerate(im_42[1])])
                if im_42_mix:
                    print("    CR-P4 MIX   details:", [(P.FOUNDATION_TAGS[i], x[1], f"{x[2]}x{x[3]}x{x[4]}", f"s={x[5]:.3f}", f"N={x[6]}@{x[7]}") for i, x in enumerate(im_42_mix[1])])