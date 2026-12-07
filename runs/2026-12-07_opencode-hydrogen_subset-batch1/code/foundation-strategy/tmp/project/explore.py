"""
Explore spread-only vs improved-spread solutions across all 6 pads and bearing depths.
"""
import math
import params as P
import model as M


def optimize_footing_spread(pad, tag, df_in, fc_psi):
    df_ft = df_in / 12.0
    sta_ft = P.FOUNDATION_STATIONS_FT[tag]
    P_serv = P.REACTIONS[pad][tag]["SERVICE_D_PLUS_L"]["P"]
    Pu = P.REACTIONS[pad][tag]["STRENGTH_1.2D_1.6L"]["P"]

    if tag != "W1":
        # Square footing B = L >= 24 in
        b = P.MIN_COL_FOOTING_WIDTH_IN
        while b <= 480:
            B_ft = L_ft = b / 12.0
            h_in, sres = M.min_compliant_thickness(tag, b, b, fc_psi, Pu)
            if h_in is None:
                b += 3
                continue
            q_net = P_serv / (B_ft * L_ft)
            bc = M.spread_bearing_capacity(pad, sta_ft, df_ft, B_ft, L_ft)
            s_in = M.layered_elastic_settlement_in(pad, sta_ft, df_ft, B_ft, L_ft, q_net)
            if q_net <= bc["q_allow_net_min"] and s_in <= P.MAX_TOTAL_SETTLEMENT_IN:
                cost = M.footing_cost_usd(b, b, h_in, df_in, fc_psi, sres["rho_prov"])
                return {
                    "B_in": b, "L_in": b, "h_in": h_in,
                    "q_net": q_net, "q_allow": bc["q_allow_net_min"],
                    "s_in": s_in, "stratum": bc["stratum"],
                    "rho": sres["rho_prov"], "bar": (sres["bar_size"], sres["bar_spacing_in"]),
                    "cost": cost["total"],
                    "bc": bc, "sres": sres,
                }
            b += 3
    else:
        # Shear wall W1: L_in >= 288 in, B_in >= 21 in (B <= L)
        best = None
        for L_in in [288, 294, 300, 312, 324, 336]:
            L_ft = L_in / 12.0
            b = P.MIN_WALL_FOOTING_WIDTH_IN
            while b <= L_in:
                B_ft = b / 12.0
                h_in, sres = M.min_compliant_thickness(tag, b, L_in, fc_psi, Pu)
                if h_in is None:
                    b += 3
                    continue
                h_ft = h_in / 12.0
                stab = M.shear_wall_stability(pad, df_ft, B_ft, L_ft, h_ft)
                # Check middle-third along L (direction of wall shear Hx)
                # Also check B_eff/L_eff under SERVICE_D_PLUS_L (My=0) and SERVICE_D_PLUS_L_PLUS_W
                if stab["eccentricity_in"] > stab["eccentricity_L_limit_in"]:
                    b += 3
                    continue
                if stab["sliding_fs"] < P.MIN_SLIDING_FS or stab["uplift_fs"] < P.MIN_UPLIFT_FS:
                    b += 3
                    continue
                q_net = P_serv / (B_ft * L_ft)
                bc = M.spread_bearing_capacity(pad, sta_ft, df_ft, B_ft, L_ft)
                s_in = M.layered_elastic_settlement_in(pad, sta_ft, df_ft, B_ft, L_ft, q_net)
                if q_net <= bc["q_allow_net_min"] and s_in <= P.MAX_TOTAL_SETTLEMENT_IN:
                    cost = M.footing_cost_usd(b, L_in, h_in, df_in, fc_psi, sres["rho_prov"])
                    if best is None or cost["total"] < best["cost"]:
                        best = {
                            "B_in": b, "L_in": L_in, "h_in": h_in,
                            "q_net": q_net, "q_allow": bc["q_allow_net_min"],
                            "s_in": s_in, "stratum": bc["stratum"],
                            "rho": sres["rho_prov"], "bar": (sres["bar_size"], sres["bar_spacing_in"]),
                            "cost": cost["total"],
                            "bc": bc, "sres": sres, "stab": stab,
                        }
                    break
                b += 3
        return best
    return None


def optimize_footing_improved(pad, tag, df_in, fc_psi):
    df_ft = df_in / 12.0
    sta_ft = P.FOUNDATION_STATIONS_FT[tag]
    P_serv = P.REACTIONS[pad][tag]["SERVICE_D_PLUS_L"]["P"]
    Pu = P.REACTIONS[pad][tag]["STRENGTH_1.2D_1.6L"]["P"]

    best = None
    if tag != "W1":
        b_list = range(36, 240, 3)
        L_fn = lambda b: [b]
    else:
        b_list = range(36, 180, 3)
        L_fn = lambda b: [288, 294, 300, 312]

    for b in b_list:
        for L_in in L_fn(b):
            if L_in < b:
                continue
            B_ft = b / 12.0
            L_ft = L_in / 12.0
            max_n, grid_kind = M.max_piers_in_footprint(B_ft, L_ft)
            if max_n == 0:
                continue
            q_net = P_serv / (B_ft * L_ft)
            # Minimum pier count needed for Ra >= 0.33 and q_g <= 18000 psf
            min_n_ra = int(math.ceil(P.RAP_MIN_REPLACEMENT_RATIO * (B_ft * L_ft) / P.RAP_PIER_AREA_SF))
            # q_g <= 18000 => 10*q_net / (1 + 9*Ra) <= 18.0 => 1 + 9*Ra >= 10*q_net/18
            if q_net > 18.0:
                continue
            req_ra_stress = max(0.0, (10.0 * q_net / 18.0 - 1.0) / 9.0)
            min_n_stress = int(math.ceil(req_ra_stress * (B_ft * L_ft) / P.RAP_PIER_AREA_SF))
            min_n = max(min_n_ra, min_n_stress)
            if min_n > max_n:
                continue

            h_in, sres = M.min_compliant_thickness(tag, b, L_in, fc_psi, Pu)
            if h_in is None:
                continue
            h_ft = h_in / 12.0
            if tag == "W1":
                stab = M.shear_wall_stability(pad, df_ft, B_ft, L_ft, h_ft, improved=True)
                if stab["eccentricity_in"] > stab["eccentricity_L_limit_in"]:
                    continue
                if stab["sliding_fs"] < P.MIN_SLIDING_FS or stab["uplift_fs"] < P.MIN_UPLIFT_FS:
                    continue
            else:
                stab = None

            # Try min_n (and up to max_n if helpful for settlement) and pier_depth_ft 8..25
            for n_p in range(min_n, min(max_n, min_n + 4) + 1):
                for pd in range(P.RAP_MIN_DEPTH_FT, P.RAP_MAX_DEPTH_FT + 1):
                    imp = M.improved_pier_metrics(pad, sta_ft, df_ft, B_ft, L_ft, q_net, n_p, pd)
                    if imp["Ra"] < P.RAP_MIN_REPLACEMENT_RATIO - 1e-9:
                        continue
                    if imp["qg_psf"] > P.RAP_MAX_TOP_STRESS_PSF + 1e-6:
                        continue
                    if q_net > imp["q_allow_net_ksf"] + 1e-9:
                        continue
                    if imp["s_tot_in"] <= P.MAX_TOTAL_SETTLEMENT_IN:
                        cost = M.footing_cost_usd(b, L_in, h_in, df_in, fc_psi, sres["rho_prov"], n_p, pd)
                        if best is None or cost["total"] < best["cost"]:
                            best = {
                                "B_in": b, "L_in": L_in, "h_in": h_in,
                                "q_net": q_net, "q_allow": imp["q_allow_net_ksf"],
                                "s_in": imp["s_tot_in"], "stratum": M.bearing_stratum_at(pad, sta_ft, df_ft),
                                "rho": sres["rho_prov"], "bar": (sres["bar_size"], sres["bar_spacing_in"]),
                                "pier_count": n_p, "pier_depth_ft": pd,
                                "Ra": imp["Ra"], "qg_psf": imp["qg_psf"],
                                "cost": cost["total"], "imp": imp, "sres": sres, "stab": stab,
                                "grid": grid_kind,
                            }
                        break  # deeper pier only costs more
    return best


if __name__ == "__main__":
    for pad in P.PADS:
        _, _, fc = P.get_pad_concrete_requirements(pad)
        print(f"\n================ {pad} ({P.PAD_BUILDINGS[pad]}, GW={P.PAD_GW_DEPTH_FT[pad]} ft, fc={fc}, FS={P.PAD_FS_BEARING[pad]}) ================")
        for df_in in [42, 48, 60, 66, 72, 84, 96, 108, 120, 144, 168]:
            dew_days = M.pad_dewatering_days(pad, df_in)
            dew_cost = dew_days * P.DEWATERING_PRICE_PER_DAY
            # Spread only at df_in
            sp_tot = dew_cost
            sp_s = []
            sp_ok = True
            for tag in P.FOUNDATION_TAGS:
                r = optimize_footing_spread(pad, tag, df_in, fc)
                if r is None:
                    sp_ok = False
                    break
                sp_tot += r["cost"]
                sp_s.append((tag, r["B_in"], r["L_in"], r["h_in"], round(r["s_in"], 3), r["stratum"], round(r["q_net"], 2), round(r["q_allow"], 2)))
            # Check angular distortion for spread
            if sp_ok:
                max_ang = 0.0
                for t1, t2 in zip(P.FOUNDATION_TAGS[:-1], P.FOUNDATION_TAGS[1:]):
                    i1 = P.FOUNDATION_TAGS.index(t1)
                    i2 = P.FOUNDATION_TAGS.index(t2)
                    dist_in = (P.FOUNDATION_STATIONS_FT[t2] - P.FOUNDATION_STATIONS_FT[t1]) * 12.0
                    ang = abs(sp_s[i1][4] - sp_s[i2][4]) / dist_in
                    max_ang = max(max_ang, ang)
                print(f"  SPREAD df={df_in:3d}in ({df_in/12:.2f}ft) dew={dew_days}d: cost=${sp_tot:,.0f}, max_ang={max_ang:.5f} ({'OK' if max_ang<=0.002 else 'FAIL'})")
                if df_in in (42, 66, 84, 96, 120):
                    for x in sp_s:
                        print(f"     {x[0]}: {x[1]}x{x[2]}x{x[3]} s={x[4]}in st={x[5]} q={x[6]}/{x[7]}")
            else:
                print(f"  SPREAD df={df_in:3d}in: INFEASIBLE")

        # Also check IMPROVED at df=42 in
        im_tot = P.RAP_MODULUS_TEST_PRICE_USD
        im_s = []
        im_ok = True
        for tag in P.FOUNDATION_TAGS:
            r = optimize_footing_improved(pad, tag, 42, fc)
            if r is None:
                im_ok = False
                break
            im_tot += r["cost"]
            im_s.append((tag, r["B_in"], r["L_in"], r["h_in"], r["pier_count"], r["pier_depth_ft"], round(r["Ra"], 3), round(r["qg_psf"], 0), round(r["s_in"], 3)))
        if im_ok:
            max_ang = 0.0
            for i in range(5):
                t1, t2 = P.FOUNDATION_TAGS[i], P.FOUNDATION_TAGS[i+1]
                dist_in = (P.FOUNDATION_STATIONS_FT[t2] - P.FOUNDATION_STATIONS_FT[t1]) * 12.0
                max_ang = max(max_ang, abs(im_s[i][8] - im_s[i+1][8]) / dist_in)
            print(f"  IMPRVD df= 42in (ex-mob): cost=${im_tot:,.0f}, max_ang={max_ang:.5f} ({'OK' if max_ang<=0.002 else 'FAIL'})")
            for x in im_s:
                print(f"     {x[0]}: {x[1]}x{x[2]}x{x[3]} N={x[4]}@{x[5]}ft Ra={x[6]} qg={x[7]} s={x[8]}in")