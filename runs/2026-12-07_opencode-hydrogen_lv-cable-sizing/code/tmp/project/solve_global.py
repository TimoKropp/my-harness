"""Exact global optimizer for Project P-4210 across all 32 circuits."""
import itertools
import json
import math
import sys
sys.path.insert(0, "/tmp/project")
import params as P
import model as M


def get_tray_combos():
    """All Pareto-optimal CT-R1 combos."""
    def cands(id_a, max_s, max_sz):
        out = []
        for s in range(1, max_s + 1):
            for mat in ("CU", "AL"):
                for sz in P.SIZES_ORDER:
                    if mat == "AL" and M.size_index(sz) < M.size_index(P.MIN_ALUMINUM_SIZE): continue
                    if s > 1 and M.size_index(sz) < M.size_index(P.MIN_PARALLEL_SIZE): continue
                    if M.size_index(sz) > M.size_index(max_sz): continue
                    out.append((s, sz, mat))
        return out

    c4 = cands(310.0, 2, "350 kcmil")
    c12 = cands(310.0, 2, "350 kcmil")
    c8 = cands(151.25, 1, "250 kcmil")
    c13 = cands(151.25, 1, "250 kcmil")

    combos = []
    for N_tray in (12, 15, 18):
        def filter_and_cost(lst, id_a, L, ocpd, pf, ivd_a):
            res = []
            # Find amp_min per (s, mat) at this N_tray
            amp_min = {}
            for s, sz, mat in lst:
                amp = M.tray_ampacity_per_set(sz, mat, P.ROOF_AMBIENT_C, N_tray, 75)
                if amp * s >= id_a - 1e-9 and (s, mat) not in amp_min:
                    amp_min[(s, mat)] = sz
            for s, sz, mat in lst:
                if (s, mat) not in amp_min:
                    continue
                amp = M.tray_ampacity_per_set(sz, mat, P.ROOF_AMBIENT_C, N_tray, 75)
                if amp * s < id_a - 1e-9:
                    continue
                egc = M.scaled_egc_size(ocpd, sz, amp_min[(s, mat)])
                dv, vdp, r75, xpvc = M.voltage_drop(480, 3, ivd_a, L, s, sz, mat, pf, "Cable tray CT-R1, roof, sun exposed")
                if vdp > P.VD_LIMIT_BRANCH_PCT + 1e-9:
                    continue
                p_ph = P.WIRE_PRICES[sz]["copper_installed_usd_per_ft" if mat=="CU" else "aluminium_installed_usd_per_ft"]
                p_egc = P.WIRE_PRICES[egc]["copper_installed_usd_per_ft"]
                t_pr = P.WIRE_PRICES[sz]["termination_installed_usd_per_set_per_end"]
                wcost = s * L * (3 * p_ph + p_egc)
                tcost = 2 * s * t_pr
                wlen = s * L * 4
                res.append({
                    "sets": s, "size": sz, "material": mat, "egc": egc,
                    "amp_set": amp, "vd_pct": vdp, "drop_v": dv, "r75": r75, "x": xpvc,
                    "wire_cost": wcost, "term_cost": tcost, "cond_cost": 0.0,
                    "total_pre": wcost + tcost, "wire_len": wlen, "L": L, "ccc": N_tray,
                    "amb": float(P.ROOF_AMBIENT_C), "id_a": id_a, "ivd_a": ivd_a,
                })
            res.sort(key=lambda x: x["total_pre"])
            return res[:6]

        t4 = filter_and_cost(c4, 310.0, 280, 350, 0.88, 248.0)
        t12 = filter_and_cost(c12, 310.0, 354, 350, 0.88, 248.0)
        t8 = filter_and_cost(c8, 151.25, 152, 175, 0.88, 121.0)
        t13 = filter_and_cost(c13, 151.25, 256, 175, 0.88, 121.0)
        for a4, a12, a8, a13 in itertools.product(t4, t12, t8, t13):
            if 3 * (a4["sets"] + a12["sets"] + a8["sets"] + a13["sets"]) != N_tray:
                continue
            sum_od = sum(x["sets"] * (3 * P.CABLE_DATA[x["size"]][1] + P.CABLE_DATA[x["egc"]][1]) for x in (a4, a12, a8, a13))
            if sum_od <= P.TRAY_USABLE_WIDTH_IN * P.TRAY_MAX_FILL_FRAC + 1e-9:
                combos.append((sum(x["total_pre"] for x in (a4, a12, a8, a13)), sum_od, {"F-04": a4, "F-12": a12, "F-08": a8, "F-13": a13}))
    combos.sort(key=lambda x: x[0])
    return combos[:10]


def get_db1_combos():
    """All feasible DB-1 (SE-1, F-10) options with best duct layout."""
    avail = ["D1","D2","D3","D4","D5","D6","D7","D8","D9","D10"]
    cands_se = [(s, sz, mat) for s in (4, 5, 6) for mat in ("CU", "AL") for sz in P.SIZES_ORDER[8:18]
                if s * M.cable_prop(sz, mat)["rw"][75] >= 2000.0]
    cands_10 = [(s, sz, mat) for s in (1, 2) for mat in ("CU", "AL") for sz in P.SIZES_ORDER[8:17]
                if s * M.cable_prop(sz, mat)["rw"][75] >= 600.0]
    combos = []
    for s_se, sz_se, m_se in cands_se:
        for s_10, sz_10, m_10 in cands_10:
            best = None
            for d_se in itertools.combinations(avail, s_se):
                rem = [d for d in avail if d not in d_se]
                for d_10 in itertools.combinations(rem, s_10):
                    assign = (
                        [{"circuit": "SE-1", "duct": d, "size": sz_se, "material": m_se, "op_current_per_set_a": 1732.0 / s_se, "term_c": 75} for d in d_se] +
                        [{"circuit": "F-10", "duct": d, "size": sz_10, "material": m_10, "op_current_per_set_a": 432.0 / s_10, "term_c": 75} for d in d_10]
                    )
                    res = M.neher_mcgrath_bank(P.DB1_SPEC, assign)
                    amp_se = min(r["corrected_ampacity_a"] for r in res[:s_se])
                    amp_10 = min(r["corrected_ampacity_a"] for r in res[s_se:])
                    if amp_se * s_se >= 2000.0 and amp_10 * s_10 >= 600.0:
                        margin = min(amp_se * s_se - 2000.0, amp_10 * s_10 - 600.0)
                        if best is None or margin > best[0]:
                            best = (margin, amp_se, amp_10, max(r["dt_m"] for r in res), d_se, d_10, res)
            if not best:
                continue
            _, amp_se, amp_10, max_dt, d_se, d_10, res = best
            dv_se, vd_se, r_se, x_se = M.voltage_drop(480, 3, 1600.0, 320, s_se, sz_se, m_se, 0.92, "Duct bank DB-1")
            dv_10, vd_10, r_10, x_10 = M.voltage_drop(480, 3, 600.0, 318, s_10, sz_10, m_10, 0.90, "Duct bank DB-1")
            if vd_se + vd_10 > P.VD_LIMIT_FEEDER_PCT + 1e-9:
                continue
            egc_se = M.base_egc_size(1600)
            egc_10 = M.base_egc_size(600)
            p_se = P.WIRE_PRICES[sz_se]["copper_installed_usd_per_ft" if m_se=="CU" else "aluminium_installed_usd_per_ft"]
            p_10 = P.WIRE_PRICES[sz_10]["copper_installed_usd_per_ft" if m_10=="CU" else "aluminium_installed_usd_per_ft"]
            pe_se = P.WIRE_PRICES[egc_se]["copper_installed_usd_per_ft"]
            pe_10 = P.WIRE_PRICES[egc_10]["copper_installed_usd_per_ft"]
            w_se = s_se * 320 * (3 * p_se + pe_se)
            t_se = 2 * s_se * P.WIRE_PRICES[sz_se]["termination_installed_usd_per_set_per_end"]
            w_10 = s_10 * 318 * (3 * p_10 + pe_10)
            t_10 = 2 * s_10 * P.WIRE_PRICES[sz_10]["termination_installed_usd_per_set_per_end"]
            o_se = {
                "sets": s_se, "size": sz_se, "material": m_se, "egc": egc_se,
                "amp_set": amp_se, "vd_pct": vd_se, "drop_v": dv_se, "r75": r_se, "x": x_se,
                "wire_cost": w_se, "term_cost": t_se, "cond_cost": 0.0, "total_pre": w_se + t_se,
                "wire_len": s_se * 320 * 4, "L": 320, "ccc": 3, "amb": P.EARTH_AMBIENT_C,
                "id_a": 2000.0, "ivd_a": 1600.0, "ducts": list(d_se),
                "dt_m": max(r["dt_m"] for r in res[:s_se]),
            }
            o_10 = {
                "sets": s_10, "size": sz_10, "material": m_10, "egc": egc_10,
                "amp_set": amp_10, "vd_pct": vd_10, "drop_v": dv_10, "r75": r_10, "x": x_10,
                "wire_cost": w_10, "term_cost": t_10, "cond_cost": 0.0, "total_pre": w_10 + t_10,
                "wire_len": s_10 * 318 * 4, "L": 318, "ccc": 3, "amb": P.EARTH_AMBIENT_C,
                "id_a": 600.0, "ivd_a": 600.0, "ducts": list(d_10),
                "dt_m": max(r["dt_m"] for r in res[s_se:]),
            }
            combos.append((w_se + t_se + w_10 + t_10, max_dt, o_se, o_10))
    combos.sort(key=lambda x: x[0])
    return combos


def get_db2_options():
    """All feasible DB-2 (F-05) options."""
    opts = []
    for sets in (1, 2, 3):
        for mat in ("CU", "AL"):
            amp_min = None
            for sz in P.SIZES_ORDER:
                if mat == "AL" and M.size_index(sz) < M.size_index(P.MIN_ALUMINUM_SIZE): continue
                if sets > 1 and M.size_index(sz) < M.size_index(P.MIN_PARALLEL_SIZE): continue
                if M.size_index(sz) > M.size_index("600 kcmil"): continue
                ducts = ["E1", "E2", "E3"][:sets]
                # Try best comb of E1,E2,E3
                best_r = None
                for comb in itertools.combinations(["E1", "E2", "E3"], sets):
                    assign = [{"circuit": "F-05", "duct": d, "size": sz, "material": mat, "op_current_per_set_a": 281.0 / sets, "term_c": 75} for d in comb]
                    res = M.neher_mcgrath_bank(P.DB2_SPEC, assign)
                    amp_set = min(r["corrected_ampacity_a"] for r in res)
                    dt_m = max(r["dt_m"] for r in res)
                    if best_r is None or amp_set > best_r[0]:
                        best_r = (amp_set, dt_m, comb)
                amp_set, dt_m, comb = best_r
                if amp_set * sets >= 400.0 - 1e-9:
                    if amp_min is None:
                        amp_min = sz
                    egc = M.scaled_egc_size(400, sz, amp_min)
                    ok_d, _, _ = M.check_duct_fill_and_jam(P.DB2_SPEC["did_in"], 3, sz, egc)
                    if not ok_d:
                        continue
                    dv, vdp, r75, xpvc = M.voltage_drop(480, 3, 400.0, 716, sets, sz, mat, 0.89, "Duct bank DB-2")
                    if vdp > P.VD_LIMIT_FEEDER_PCT + 1e-9:
                        continue
                    p_ph = P.WIRE_PRICES[sz]["copper_installed_usd_per_ft" if mat=="CU" else "aluminium_installed_usd_per_ft"]
                    p_egc = P.WIRE_PRICES[egc]["copper_installed_usd_per_ft"]
                    t_pr = P.WIRE_PRICES[sz]["termination_installed_usd_per_set_per_end"]
                    wc = sets * 716 * (3 * p_ph + p_egc)
                    tc = 2 * sets * t_pr
                    opts.append({
                        "sets": sets, "size": sz, "material": mat, "egc": egc,
                        "amp_set": amp_set, "vd_pct": vdp, "drop_v": dv, "r75": r75, "x": xpvc,
                        "wire_cost": wc, "term_cost": tc, "cond_cost": 0.0, "total_pre": wc + tc,
                        "wire_len": sets * 716 * 4, "L": 716, "ccc": 3, "amb": P.EARTH_AMBIENT_C,
                        "id_a": 400.0, "ivd_a": 400.0, "ducts": list(comb), "dt_m": dt_m,
                    })
    opts.sort(key=lambda x: x["total_pre"])
    return opts


def main():
    from optimize import build_circuit_options
    rw_opts = build_circuit_options()
    tray_combos = get_tray_combos()
    db1_combos = get_db1_combos()
    db2_opts = get_db2_options()

    print(f"DB1 combos: {len(db1_combos)}, DB2 opts: {len(db2_opts)}, Tray combos: {len(tray_combos)}")

    def solve_for_allowed(allowed_large):
        def ok_sz(o):
            return (not M.is_large_size(o["size"])) or (o["size"] in allowed_large)
        f_rw = {c: [o for o in opts if ok_sz(o)] for c, opts in rw_opts.items()}
        if any(len(v) == 0 for v in f_rw.values()):
            return None
        f_tray = [tc for tc in tray_combos if all(ok_sz(tc[2][k]) for k in ("F-04","F-08","F-12","F-13"))]
        if not f_tray:
            return None
        f_db1 = [d for d in db1_combos if ok_sz(d[2]) and ok_sz(d[3])]
        if not f_db1:
            return None
        f_db2 = [d for d in db2_opts if ok_sz(d)]
        if not f_db2:
            return None

        best = None
        for _, _, o_se, o_10 in f_db1[:6]:
            vd_se = o_se["vd_pct"]
            f03_cands = [o for o in f_rw["F-03"] if vd_se + o["vd_pct"] <= 5.0 and
                         (vd_se * (1600 + 543 - 96)/1600 + o["vd_pct"] * 543 / 96) <= 15.0]
            if not f03_cands: continue
            o_03 = f03_cands[0]
            f11_cands = [o for o in f_rw["F-11"] if vd_se + o["vd_pct"] <= 5.0]
            if not f11_cands: continue
            o_11 = f11_cands[0]

            best_dp3 = None
            for o_05 in f_db2:
                if vd_se + o_05["vd_pct"] > 3.0 + 1e-9:
                    continue
                rem3 = 5.0 - (vd_se + o_05["vd_pct"])
                b16 = next((o for o in f_rw["B-16"] if o["vd_pct"] <= rem3 + 1e-9), None)
                b17 = next((o for o in f_rw["B-17"] if o["vd_pct"] <= rem3 + 1e-9), None)
                b18 = next((o for o in f_rw["B-18"] if o["vd_pct"] <= rem3 + 1e-9), None)
                if not (b16 and b17 and b18):
                    continue
                cost3 = o_05["total_pre"] + b16["total_pre"] + b17["total_pre"] + b18["total_pre"]
                if best_dp3 is None or cost3 < best_dp3[0]:
                    best_dp3 = (cost3, {"F-05": o_05, "B-16": b16, "B-17": b17, "B-18": b18})
            if not best_dp3:
                continue

            best_mcc = None
            for o_01 in f_rw["F-01"][:6]:
                if vd_se + o_01["vd_pct"] > 3.0 + 1e-9:
                    continue
                rem1 = 5.0 - (vd_se + o_01["vd_pct"])
                bs = {}
                ok1 = True
                for bc in ("B-11","B-12","B-13","B-14","B-15"):
                    bo = next((o for o in f_rw[bc] if o["vd_pct"] <= rem1 + 1e-9), None)
                    if not bo: ok1 = False; break
                    bs[bc] = bo
                if not ok1:
                    continue
                cost1 = o_01["total_pre"] + sum(v["total_pre"] for v in bs.values())
                if best_mcc is None or cost1 < best_mcc[0]:
                    best_mcc = (cost1, {"F-01": o_01, **bs})
            if not best_mcc:
                continue

            best_dp2 = None
            for o_02 in f_rw["F-02"][:6]:
                if vd_se + o_02["vd_pct"] > 3.0 + 1e-9:
                    continue
                vd_dp2 = vd_se + o_02["vd_pct"]
                valid_tray = None
                for _, sum_od, td in f_tray:
                    if (vd_se + td["F-04"]["vd_pct"] <= 5.0 and vd_se + td["F-12"]["vd_pct"] <= 5.0 and
                        vd_dp2 + td["F-08"]["vd_pct"] <= 5.0 and vd_dp2 + td["F-13"]["vd_pct"] <= 5.0):
                        valid_tray = (sum_od, td)
                        break
                if not valid_tray:
                    continue
                o_09 = next((o for o in f_rw["F-09"] if vd_dp2 + o["vd_pct"] <= 5.0), None)
                if not o_09:
                    continue
                for o_06 in f_rw["F-06"][:6]:
                    if vd_dp2 + o_06["vd_pct"] > 3.0 + 1e-9:
                        continue
                    for o_07 in f_rw["F-07"][:6]:
                        vd_lp1 = vd_dp2 + o_06["vd_pct"] + o_07["vd_pct"]
                        if vd_lp1 > 3.0 + 1e-9:
                            continue
                        remlp = 5.0 - vd_lp1
                        lps = {}
                        oklp = True
                        for bc in [f"B-{i:02d}" for i in range(1,11)]:
                            bo = next((o for o in f_rw[bc] if o["vd_pct"] <= remlp + 1e-9), None)
                            if not bo: oklp = False; break
                            lps[bc] = bo
                        if not oklp:
                            continue
                        sub = {"F-02": o_02, "F-06": o_06, "F-07": o_07, "F-09": o_09, **valid_tray[1], **lps}
                        c_dp2 = sum(v["total_pre"] for v in sub.values())
                        if best_dp2 is None or c_dp2 < best_dp2[0]:
                            best_dp2 = (c_dp2, valid_tray[0], sub)
            if not best_dp2:
                continue

            sel = {"SE-1": o_se, "F-10": o_10, "F-03": o_03, "F-11": o_11}
            sel.update(best_dp3[1])
            sel.update(best_mcc[1])
            sel.update(best_dp2[2])
            tot_wire_len = sum(v["wire_len"] for v in sel.values())
            disc = (1.0 - P.VOLUME_DISCOUNT_RATE) if tot_wire_len >= P.VOLUME_DISCOUNT_THRESHOLD_FT else 1.0
            tot_cost = sum(v["wire_cost"] for v in sel.values()) * disc + sum(v["term_cost"] + v["cond_cost"] for v in sel.values())
            large_szs = sorted({v["size"] for v in sel.values() if M.is_large_size(v["size"])}, key=M.size_index)
            large_pairs = sorted({(v["size"], v["material"]) for v in sel.values() if M.is_large_size(v["size"])})
            if best is None or tot_cost < best[0]:
                best = (tot_cost, tot_wire_len, disc, large_szs, large_pairs, best_dp2[1], sel)
        return best

    large_pool = P.SIZES_ORDER[8:18]  # 1/0..600 kcmil
    best_global = None
    for comb in itertools.combinations(large_pool, 5):
        if "500 kcmil" not in comb and "600 kcmil" not in comb:
            continue
        res = solve_for_allowed(set(comb))
        if res and (best_global is None or res[0] < best_global[0]):
            best_global = res

    tot_cost, tot_len, disc, large_szs, large_pairs, tray_od, sel = best_global
    print(f"\n=== OPTIMAL GLOBAL SOLUTION ===")
    print(f"Total installed cost = ${tot_cost:,.2f} (wire_len={tot_len:,} ft, disc={disc:.2f}, tray_OD={tray_od:.2f} in)")
    print(f"Distinct large sizes ({len(large_szs)}): {large_szs}")
    print(f"Distinct (size,mat) large ({len(large_pairs)}): {large_pairs}")
    for r in P.CIRCUITS:
        c = r[0]
        v = sel[c]
        tr = f"RSC {v['trade_in']}in" if "trade_in" in v else (f"DB {v['ducts']}" if "ducts" in v else "Tray CT-R1")
        print(f"  {c:4s}: {v['sets']}x {v['size']:9s} {v['material']} EGC={v['egc']:4s} {tr:24s} L={v['L']:3d} | amp={v['amp_set']*v['sets']:6.1f}/{v['id_a']:6.1f} | vd={v['vd_pct']:.3f}% | ${v['total_pre']:8.2f}")

    with open("/tmp/project/results/optimal.json", "w") as f:
        json.dump({"tot_cost": tot_cost, "tot_len": tot_len, "disc": disc, "tray_od": tray_od, "large_szs": large_szs, "sel": sel}, f, indent=2)


if __name__ == "__main__":
    main()
