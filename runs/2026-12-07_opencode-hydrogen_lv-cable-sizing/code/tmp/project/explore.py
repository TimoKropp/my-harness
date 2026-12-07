import sys
sys.path.insert(0, "/tmp/project")
import params as P
import model as M

print(f"outdoor_db={P.OUTDOOR_DESIGN_DRY_BULB_C} C, roof_amb={P.ROOF_AMBIENT_C} C, earth_amb={P.EARTH_AMBIENT_C:.4f} C")
print("\n=== CIRCUIT SUMMARY ===")
for row in P.CIRCUITS:
    c, desc, frm, to, cclass, vsys, ph, ocpd, conn, pf, inst, sheet, cont, plan_ft, rise_ft = row
    L = M.circuit_length_ft(plan_ft, rise_ft)
    amb = M.circuit_ambient_c(c, inst)
    term_c = M.termination_temp_c(frm, to, ocpd)
    id_a = M.design_current_a(cclass, ocpd, conn, to)
    ivd_a = M.vd_load_a(cclass, ocpd, conn, se_mode="ocpd")
    max_sz = P.EQUIPMENT[to][3]
    max_sets = P.EQUIPMENT[to][4]
    # Check from_eq terminal limit if from_eq is T-1 or K-13 or similar
    print(f"{c:4s} | {frm:5s}->{to:6s} | L={L:3d} | amb={amb:5.2f} | Tc={term_c} | OCPD={ocpd:4d} | Id={id_a:7.2f} | Ivd={ivd_a:7.2f} | max={max_sets}x{max_sz:9s} | {inst}")
    if "Raceway" in inst:
        opts = []
        for mat in ("CU", "AL"):
            for sets in range(1, max_sets + 1):
                for sz in P.SIZES_ORDER:
                    if mat == "AL" and M.size_index(sz) < M.size_index(P.MIN_ALUMINUM_SIZE):
                        continue
                    if sets > 1 and M.size_index(sz) < M.size_index(P.MIN_PARALLEL_SIZE):
                        continue
                    if M.size_index(sz) > M.size_index(max_sz):
                        continue
                    amp = M.raceway_ampacity_per_set(sz, mat, amb, 3 if ph == 3 else 2, term_c)
                    if amp * sets >= id_a - 1e-9:
                        opts.append((sets, sz, mat, round(amp * sets, 2)))
                        break
        print("     min amp opts:", opts[:6])
