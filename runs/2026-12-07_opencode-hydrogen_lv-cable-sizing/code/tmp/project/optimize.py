"""Global cost optimizer for Project P-4210 (32 circuits)."""
import itertools
import math
import sys
sys.path.insert(0, "/tmp/project")
import params as P
import model as M


def build_circuit_options():
    """Generate feasible local options per circuit (for raceway circuits) and subsystems."""
    circ_map = {r[0]: r for r in P.CIRCUITS}
    rw_opts = {}

    for row in P.CIRCUITS:
        c, desc, frm, to, cclass, vsys, ph, ocpd, conn, pf, inst, sheet, cont, plan_ft, rise_ft = row
        if "Raceway" not in inst:
            continue
        L = M.circuit_length_ft(plan_ft, rise_ft)
        amb = M.circuit_ambient_c(c, inst)
        tc = M.termination_temp_c(frm, to, ocpd)
        id_a = M.design_current_a(cclass, ocpd, conn, to)
        ivd_a = M.vd_load_a(cclass, ocpd, conn)
        max_sz_to = P.EQUIPMENT[to][3]
        max_sets_to = P.EQUIPMENT[to][4]
        # Also check from_eq terminal max_sz for F-07 (K-13 -> LP-1) and F-06 (DP-2 -> K-13)
        max_sz_from = P.EQUIPMENT[frm][3]
        max_sz = max_sz_to if M.size_index(max_sz_to) <= M.size_index(max_sz_from) else max_sz_from
        max_sets = max_sets_to
        if c in ("F-06", "F-07"):
            max_sets = min(max_sets_to, P.EQUIPMENT[frm][4])
        n_ph = 3 if ph == 3 else 2

        # Determine ampacity-only minimum size for each (sets, mat) to apply 250.122(B)
        # Note EDS-26 5.7: "smallest size ADMISSIBLE ON THAT CIRCUIT under 3.2, 3.3, 3.4 whose corrected ampacity carries the design current"
        amp_min_by_sm = {}
        global_min_cmil = None
        for sets in range(1, max_sets + 1):
            for mat in ("CU", "AL"):
                for sz in P.SIZES_ORDER:
                    if mat == "AL" and M.size_index(sz) < M.size_index(P.MIN_ALUMINUM_SIZE):
                        continue
                    if sets > 1 and M.size_index(sz) < M.size_index(P.MIN_PARALLEL_SIZE):
                        continue
                    if M.size_index(sz) > M.size_index(max_sz):
                        continue
                    amp_set = M.raceway_ampacity_per_set(sz, mat, amb, n_ph, tc)
                    if amp_set * sets >= id_a - 1e-9:
                        amp_min_by_sm[(sets, mat)] = sz
                        cmil_tot = sets * P.CABLE_DATA[sz][0]
                        if global_min_cmil is None or cmil_tot < global_min_cmil:
                            global_min_cmil = cmil_tot
                        break

        opts = []
        for sets in range(1, max_sets + 1):
            for mat in ("CU", "AL"):
                if (sets, mat) not in amp_min_by_sm:
                    continue
                amp_min_sz = amp_min_by_sm[(sets, mat)]
                for sz in P.SIZES_ORDER[M.size_index(amp_min_sz):]:
                    if M.size_index(sz) > M.size_index(max_sz):
                        continue
                    amp_set = M.raceway_ampacity_per_set(sz, mat, amb, n_ph, tc)
                    if amp_set * sets < id_a - 1e-9:
                        continue
                    egc = M.scaled_egc_size(ocpd, sz, amp_min_sz)
                    trade_in, fill_f, jam_r = M.select_raceway_trade_in(ph, sz, egc)
                    drop_v, vd_pct, r75, x_val = M.voltage_drop(vsys, ph, ivd_a, L, sets, sz, mat, pf, inst)
                    if M.is_branch_for_vd(cclass) and vd_pct > P.VD_LIMIT_BRANCH_PCT + 1e-9:
                        continue
                    if cclass in ("Feeder", "Transformer primary feeder", "Transformer secondary feeder") and vd_pct > P.VD_LIMIT_FEEDER_PCT + 1e-9:
                        continue
                    # Cost components (pre-discount)
                    p_ph = P.WIRE_PRICES[sz]["copper_installed_usd_per_ft" if mat == "CU" else "aluminium_installed_usd_per_ft"]
                    p_egc = P.WIRE_PRICES[egc]["copper_installed_usd_per_ft"]
                    t_pr = P.WIRE_PRICES[sz]["termination_installed_usd_per_set_per_end"]
                    c_pr = P.CONDUIT_PRICES[trade_in][2]
                    wire_cost = sets * L * (n_ph * p_ph + p_egc)
                    term_cost = 2 * sets * t_pr
                    cond_cost = sets * L * c_pr
                    wire_len = sets * L * (n_ph + 1)
                    opts.append({
                        "circuit": c, "sets": sets, "size": sz, "material": mat, "egc": egc,
                        "amp_min_sz": amp_min_sz, "trade_in": trade_in,
                        "amp_set": amp_set, "vd_pct": vd_pct, "drop_v": drop_v,
                        "r75": r75, "x": x_val, "L": L, "amb": amb, "ccc": n_ph,
                        "id_a": id_a, "ivd_a": ivd_a,
                        "wire_cost": wire_cost, "term_cost": term_cost, "cond_cost": cond_cost,
                        "total_pre": wire_cost + term_cost + cond_cost,
                        "wire_len": wire_len,
                    })
        # Prune dominated options for same (sets, size_if_large_else_small, vd_pct)
        # Keep Pareto front in (total_pre, vd_pct) per large-size key
        opts.sort(key=lambda o: (o["total_pre"], o["vd_pct"]))
        rw_opts[c] = opts
    return rw_opts


def solve():
    rw_opts = build_circuit_options()
    print("Independent min-cost option for each raceway circuit:")
    for c in sorted(rw_opts.keys()):
        o = rw_opts[c][0]
        print(f"  {c:4s}: {o['sets']}x {o['size']:9s} {o['material']} EGC={o['egc']:4s} RSC={o['trade_in']:4.2f}in | amp={o['amp_set']*o['sets']:6.1f}/{o['id_a']:6.1f} | vd={o['vd_pct']:.3f}% | ${o['total_pre']:8.2f}")

    # Check Roof Cable Tray CT-R1 options
    tray_circuits = ["F-04", "F-08", "F-12", "F-13"]
    # Enumerate combinations of (s4, sz4, m4), (s8, sz8, m8), (s12, sz12, m12), (s13, sz13, m13)
    # Note F-04 & F-12 max 2x350 kcmil; F-08 & F-13 max 1x250 kcmil
    def tray_cands(c, id_a, ivd_a, ocpd, max_s, max_sz, L):
        res = []
        for s in range(1, max_s + 1):
            for mat in ("CU", "AL"):
                for sz in P.SIZES_ORDER:
                    if mat == "AL" and M.size_index(sz) < M.size_index(P.MIN_ALUMINUM_SIZE): continue
                    if s > 1 and M.size_index(sz) < M.size_index(P.MIN_PARALLEL_SIZE): continue
                    if M.size_index(sz) > M.size_index(max_sz): continue
                    res.append((s, sz, mat))
        return res

    c4 = tray_cands("F-04", 310.0, 248.0, 350, 2, "350 kcmil", 280)
    c12 = tray_cands("F-12", 310.0, 248.0, 350, 2, "350 kcmil", 354)
    c8 = tray_cands("F-08", 151.25, 121.0, 175, 1, "250 kcmil", 152)
    c13 = tray_cands("F-13", 151.25, 121.0, 175, 1, "250 kcmil", 256)

    print("\nScanning CT-R1 feasible combos...")
    tray_combos = []
    # Pre-evaluate by total N_tray in {12, 15, 18}
    for N_tray in (12, 15, 18):
        valid_4 = [x for x in c4 if M.tray_ampacity_per_set(x[1], x[2], P.ROOF_AMBIENT_C, N_tray, 75)*x[0] >= 310.0]
        valid_12 = [x for x in c12 if M.tray_ampacity_per_set(x[1], x[2], P.ROOF_AMBIENT_C, N_tray, 75)*x[0] >= 310.0]
        valid_8 = [x for x in c8 if M.tray_ampacity_per_set(x[1], x[2], P.ROOF_AMBIENT_C, N_tray, 75)*x[0] >= 151.25]
        valid_13 = [x for x in c13 if M.tray_ampacity_per_set(x[1], x[2], P.ROOF_AMBIENT_C, N_tray, 75)*x[0] >= 151.25]
        # Keep cheapest 3 per sets for each
        def top_k(lst, L, ocpd):
            out = []
            for s, sz, mat in lst:
                egc = M.base_egc_size(ocpd)
                p_ph = P.WIRE_PRICES[sz]["copper_installed_usd_per_ft" if mat=="CU" else "aluminium_installed_usd_per_ft"]
                p_egc = P.WIRE_PRICES[egc]["copper_installed_usd_per_ft"]
                t_pr = P.WIRE_PRICES[sz]["termination_installed_usd_per_set_per_end"]
                cost = s * L * (3 * p_ph + p_egc) + 2 * s * t_pr
                out.append((cost, s, sz, mat, egc))
            out.sort()
            return out[:8]
        t4 = top_k(valid_4, 280, 350)
        t12 = top_k(valid_12, 354, 350)
        t8 = top_k(valid_8, 152, 175)
        t13 = top_k(valid_13, 256, 175)
        for a4, a12, a8, a13 in itertools.product(t4, t12, t8, t13):
            if 3*(a4[1]+a12[1]+a8[1]+a13[1]) != N_tray:
                continue
            sum_od = sum(x[1]*(3*P.CABLE_DATA[x[2]][1] + P.CABLE_DATA[x[4]][1]) for x in (a4,a12,a8,a13))
            if sum_od <= P.TRAY_USABLE_WIDTH_IN * P.TRAY_MAX_FILL_FRAC + 1e-9:
                tot = a4[0]+a12[0]+a8[0]+a13[0]
                tray_combos.append((tot, N_tray, sum_od, a4, a12, a8, a13))
    tray_combos.sort(key=lambda x: x[0])
    print("Top 5 cheapest CT-R1 combos:")
    for tc in tray_combos[:5]:
        print(f"  cost=${tc[0]:8.2f} N={tc[1]} sum_OD={tc[2]:.2f}in | F4={tc[3][1:4]} F12={tc[4][1:4]} F8={tc[5][1:4]} F13={tc[6][1:4]}")

if __name__ == "__main__":
    solve()
