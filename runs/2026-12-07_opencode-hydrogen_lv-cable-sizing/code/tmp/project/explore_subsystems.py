import itertools
import math
import sys
sys.path.insert(0, "/tmp/project")
import params as P
import model as M

print("=== CHECK JAM RATIO IN RSC & DUCT BANKS ===")
for sz in P.SIZES_ORDER:
    ref = P.CABLE_DATA[sz][3]
    ok, fill, jam = M.check_conduit_fill_and_jam(ref, 3, sz, "12")
    tr, fill2, jam2 = M.select_raceway_trade_in(3, sz, "12")
    flag = "STEP-UP!" if tr != ref else ""
    ok_d1, f_d1, j_d1 = M.check_duct_fill_and_jam(P.DB1_SPEC["did_in"], 3, sz, "4/0")
    ok_d2, f_d2, j_d2 = M.check_duct_fill_and_jam(P.DB2_SPEC["did_in"], 3, sz, "3")
    print(f"{sz:9s}: ref={ref:4.2f} (jam={jam:.3f}, fill={fill:.3f}) -> sel={tr:4.2f} {flag:8s} | DB1(jam={j_d1:.2f},ok={ok_d1}) DB2(jam={j_d2:.2f},ok={ok_d2})")

print("\n=== DB-2 (F-05) FEASIBLE OPTIONS ===")
for sets in range(1, 4):
    for mat in ("CU", "AL"):
        for sz in P.SIZES_ORDER:
            if mat == "AL" and M.size_index(sz) < M.size_index(P.MIN_ALUMINUM_SIZE):
                continue
            if sets > 1 and M.size_index(sz) < M.size_index(P.MIN_PARALLEL_SIZE):
                continue
            if M.size_index(sz) > M.size_index("600 kcmil"):
                continue
            ok_d, f_d, j_d = M.check_duct_fill_and_jam(P.DB2_SPEC["did_in"], 3, sz, "3")
            if not ok_d:
                continue
            ducts = ["E1", "E2", "E3"][:sets]
            # Try best subset of E1, E2, E3
            best_res = None
            for comb in itertools.combinations(["E1", "E2", "E3"], sets):
                assign = [{"circuit": "F-05", "duct": d, "size": sz, "material": mat, "op_current_per_set_a": 281.0 / sets, "term_c": 75} for d in comb]
                res = M.neher_mcgrath_bank(P.DB2_SPEC, assign)
                min_amp = min(r["corrected_ampacity_a"] for r in res) * sets
                max_dt = max(r["dt_m"] for r in res)
                if best_res is None or min_amp > best_res[0]:
                    best_res = (min_amp, max_dt, comb)
            if best_res[0] >= 400.0 - 1e-9:
                _, vd_pct, _, _ = M.voltage_drop(480, 3, 400.0, 716, sets, sz, mat, 0.89, "Duct bank DB-2")
                print(f"F-05: {sets}x {sz:9s} {mat} ducts={best_res[2]} amp={best_res[0]:6.1f}A dTm={best_res[1]:5.2f}K vd={vd_pct:.3f}%")

print("\n=== DB-1 (SE-1 + F-10) SAMPLE FEASIBLE OPTIONS ===")
# For SE-1 (2000 A, max 6x600 kcmil) and F-10 (600 A, max 2x500 kcmil)
# Let's check 4..6 sets for SE-1 and 1..2 sets for F-10 using top-row / outer ducts first
# Heuristic placement: place high-heat SE-1 in outer/top ducts, F-10 separated
se_opts = []
for sets_se in (4, 5, 6):
    for mat_se in ("CU", "AL"):
        for sz_se in P.SIZES_ORDER[8:18]:  # 1/0..600
            ok_d, _, _ = M.check_duct_fill_and_jam(P.DB1_SPEC["did_in"], 3, sz_se, "4/0")
            if ok_d:
                se_opts.append((sets_se, sz_se, mat_se))

f10_opts = []
for sets_10 in (1, 2):
    for mat_10 in ("CU", "AL"):
        for sz_10 in P.SIZES_ORDER[8:17]:  # 1/0..500
            if sets_10 == 1 and M.size_index(sz_10) > M.size_index("500 kcmil"):
                continue
            ok_d, _, _ = M.check_duct_fill_and_jam(P.DB1_SPEC["did_in"], 3, sz_10, "1")
            if ok_d:
                f10_opts.append((sets_10, sz_10, mat_10))

# Quick heuristic test: place SE-1 on D1,D4,D2,D3,D5,D8 and F-10 on D9,D10 (or vice versa)
avail = ["D1","D2","D3","D4","D5","D6","D7","D8","D9","D10"]
# Use greedy/swap or fixed good layouts for fast scan
good_se_layouts = {
    4: ("D1", "D4", "D9", "D8"),
    5: ("D1", "D4", "D2", "D8", "D9"),
    6: ("D1", "D2", "D3", "D4", "D5", "D8"),
}
good_10_layouts = {
    1: ("D10",),
    2: ("D9", "D10"),
}
for sets_se, sz_se, mat_se in se_opts:
    for sets_10, sz_10, mat_10 in f10_opts:
        # Quick check: max possible ampacity <= sets * rw75
        if sets_se * M.cable_prop(sz_se, mat_se)["rw"][75] < 2000.0:
            continue
        if sets_10 * M.cable_prop(sz_10, mat_10)["rw"][75] < 600.0:
            continue
        # Test a couple spread layouts
        d_se = good_se_layouts[sets_se]
        rem = [d for d in avail if d not in d_se]
        d_10 = rem[-sets_10:]
        assign = (
            [{"circuit": "SE-1", "duct": d, "size": sz_se, "material": mat_se, "op_current_per_set_a": 1732.0 / sets_se, "term_c": 75} for d in d_se] +
            [{"circuit": "F-10", "duct": d, "size": sz_10, "material": mat_10, "op_current_per_set_a": 432.0 / sets_10, "term_c": 75} for d in d_10]
        )
        res = M.neher_mcgrath_bank(P.DB1_SPEC, assign)
        amp_se = min(r["corrected_ampacity_a"] for r in res[:sets_se]) * sets_se
        amp_10 = min(r["corrected_ampacity_a"] for r in res[sets_se:]) * sets_10
        if amp_se >= 2000.0 and amp_10 >= 600.0:
            _, vd_se, _, _ = M.voltage_drop(480, 3, 1600.0, 320, sets_se, sz_se, mat_se, 0.92, "Duct bank DB-1")
            _, vd_10, _, _ = M.voltage_drop(480, 3, 600.0, 318, sets_10, sz_10, mat_10, 0.90, "Duct bank DB-1")
            if vd_se + vd_10 <= 3.0:
                print(f"SE-1={sets_se}x{sz_se:9s}{mat_se} ({amp_se:.0f}A, vd={vd_se:.2f}%) | F-10={sets_10}x{sz_10:9s}{mat_10} ({amp_10:.0f}A, vd={vd_10:.2f}%)")
                break  # print cheapest F-10 for this SE-1

print("\n=== ROOF CABLE TRAY CT-R1 ===")
# Test N = 12, 15, 18, 21
for N_tray in (12, 15, 18):
    print(f"--- N_tray = {N_tray} ---")
    for name, id_a, max_s, max_sz in [("F-04/12 (CH)", 310.0, 2, "350 kcmil"), ("F-08/13 (RTU)", 151.25, 1, "250 kcmil")]:
        opts = []
        for s in range(1, max_s + 1):
            for mat in ("CU", "AL"):
                for sz in P.SIZES_ORDER:
                    if mat == "AL" and M.size_index(sz) < M.size_index(P.MIN_ALUMINUM_SIZE): continue
                    if s > 1 and M.size_index(sz) < M.size_index(P.MIN_PARALLEL_SIZE): continue
                    if M.size_index(sz) > M.size_index(max_sz): continue
                    amp = M.tray_ampacity_per_set(sz, mat, P.ROOF_AMBIENT_C, N_tray, 75)
                    if amp * s >= id_a - 1e-9:
                        opts.append((s, sz, mat, round(amp * s, 1)))
                        break
        print(f"  {name}: {opts}")
