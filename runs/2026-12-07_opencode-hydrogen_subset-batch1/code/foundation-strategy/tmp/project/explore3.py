"""
Inspect bearing methods, shear wall stability, and sensitivity to self-weight & Ra cap.
"""
import math
import params as P
import model as M


def check_pad_details(pad, df_in, improved_pad):
    _, _, fc = P.get_pad_concrete_requirements(pad)
    df_ft = df_in / 12.0
    print(f"\n=== {pad} (df={df_in}in, fc={fc}, improved={improved_pad}) ===")
    for tag in P.FOUNDATION_TAGS:
        sta = P.FOUNDATION_STATIONS_FT[tag]
        P_serv = P.REACTIONS[pad][tag]["SERVICE_D_PLUS_L"]["P"]
        Pu = P.REACTIONS[pad][tag]["STRENGTH_1.2D_1.6L"]["P"]
        if not improved_pad:
            # Find min cost spread
            if tag != "W1":
                for b in range(24, 600, 3):
                    B_ft = L_ft = b / 12.0
                    h_in, sres = M.min_compliant_thickness(tag, b, b, fc, Pu)
                    q_net = P_serv / (B_ft * L_ft)
                    q_net_wt = q_net + (P.GAMMA_CONCRETE_PCF - 118.0) / 1000.0 * (h_in / 12.0)
                    bc = M.spread_bearing_capacity(pad, sta, df_ft, B_ft, L_ft)
                    s_in = M.layered_elastic_settlement_in(pad, sta, df_ft, B_ft, L_ft, q_net)
                    if q_net_wt <= bc["q_allow_net_min"] and s_in <= 0.97:
                        print(f"  {tag}: {b}x{b}x{h_in} | q={q_net:.2f} (wt:{q_net_wt:.2f}) | M={bc['meyerhof']:.2f} H={bc['hansen']:.2f} V={bc['vesic']:.2f} | s={s_in:.3f}in | rho={sres['rho_prov']:.5f} #{sres['bar_size']}@{sres['bar_spacing_in']}")
                        break
            else:
                for L_in in [288, 294, 300, 312, 324]:
                    L_ft = L_in / 12.0
                    found = False
                    for b in range(21, L_in + 1, 3):
                        B_ft = b / 12.0
                        h_in, sres = M.min_compliant_thickness(tag, b, L_in, fc, Pu)
                        q_net = P_serv / (B_ft * L_ft)
                        q_net_wt = q_net + (P.GAMMA_CONCRETE_PCF - 118.0) / 1000.0 * (h_in / 12.0)
                        bc = M.spread_bearing_capacity(pad, sta, df_ft, B_ft, L_ft)
                        s_in = M.layered_elastic_settlement_in(pad, sta, df_ft, B_ft, L_ft, q_net)
                        stab = M.shear_wall_stability(pad, df_ft, B_ft, L_ft, h_in / 12.0)
                        if q_net_wt <= bc["q_allow_net_min"] and s_in <= 0.97 and stab["sliding_fs"] >= 2.0 and stab["eccentricity_in"] <= stab["eccentricity_L_limit_in"] and stab["uplift_fs"] >= 1.0:
                            print(f"  {tag}: {b}x{L_in}x{h_in} | q={q_net:.2f} (wt:{q_net_wt:.2f}) | M={bc['meyerhof']:.2f} H={bc['hansen']:.2f} V={bc['vesic']:.2f} | s={s_in:.3f}in | slid={stab['sliding_fs']:.2f}(base:{stab['sliding_base_only_fs']:.2f}) ecc={stab['eccentricity_in']:.2f}in up={stab['uplift_fs']:.2f}")
                            found = True
                            break
                    if found:
                        break
        else:
            # Improved
            best = None
            b_list = range(36, 204, 3) if tag != "W1" else range(36, 168, 3)
            L_fn = (lambda b: [b]) if tag != "W1" else (lambda b: [288, 294, 300, 312])
            for b in b_list:
                for L_in in L_fn(b):
                    if L_in < b:
                        continue
                    B_ft, L_ft = b / 12.0, L_in / 12.0
                    max_n, gkind = M.max_piers_in_footprint(B_ft, L_ft)
                    if max_n == 0:
                        continue
                    h_in, sres = M.min_compliant_thickness(tag, b, L_in, fc, Pu)
                    if h_in is None:
                        continue
                    q_net = P_serv / (B_ft * L_ft)
                    q_net_wt = q_net + (P.GAMMA_CONCRETE_PCF - 118.0) / 1000.0 * (h_in / 12.0)
                    if tag == "W1":
                        stab = M.shear_wall_stability(pad, df_ft, B_ft, L_ft, h_in / 12.0, improved=True)
                        if stab["sliding_fs"] < 2.0 or stab["eccentricity_in"] > stab["eccentricity_L_limit_in"] or stab["uplift_fs"] < 1.0:
                            continue
                    else:
                        stab = None
                    for n_p in range(1, max_n + 1):
                        Ra = n_p * P.RAP_PIER_AREA_SF / (B_ft * L_ft)
                        if Ra < 0.33 or Ra > 0.4627:
                            continue
                        for pd in range(8, 26):
                            imp = M.improved_pier_metrics(pad, sta, df_ft, B_ft, L_ft, q_net, n_p, pd)
                            imp_wt = M.improved_pier_metrics(pad, sta, df_ft, B_ft, L_ft, q_net_wt, n_p, pd)
                            if imp_wt["qg_psf"] <= 18000.0 and q_net_wt <= imp["q_allow_net_ksf"] and imp_wt["s_tot_in"] <= 1.0:
                                cost = M.footing_cost_usd(b, L_in, h_in, df_in, fc, sres["rho_prov"], n_p, pd)["total"]
                                if best is None or cost < best[0]:
                                    best = (cost, b, L_in, h_in, n_p, pd, Ra, imp, imp_wt, stab, gkind)
                                break
            if best:
                c, b, L_in, h_in, n_p, pd, Ra, imp, imp_wt, stab, gkind = best
                extra = f" | slid={stab['sliding_fs']:.2f}(base:{stab['sliding_base_only_fs']:.2f}) ecc={stab['eccentricity_in']:.2f}in up={stab['uplift_fs']:.2f}" if stab else ""
                print(f"  {tag}: {b}x{L_in}x{h_in} N={n_p}@{pd}ft ({gkind}) Ra={Ra:.3f} | qg={imp['qg_psf']:.0f}(wt:{imp_wt['qg_psf']:.0f}) | qa={imp['q_allow_net_ksf']:.2f} | s={imp['s_tot_in']:.3f}(wt:{imp_wt['s_tot_in']:.3f}) | ${c:,.0f}{extra}")


if __name__ == "__main__":
    for pad, imp in [("CR-P1", True), ("CR-P2", True), ("CR-P3", False), ("CR-P4", True), ("CR-P5", False), ("CR-P6", True)]:
        check_pad_details(pad, 42, imp)
EOF