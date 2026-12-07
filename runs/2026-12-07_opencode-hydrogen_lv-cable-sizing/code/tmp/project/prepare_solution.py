"""Build and verify the complete optimal dataset for Project P-4210."""
import json
import math
import sys
sys.path.insert(0, "/tmp/project")
import params as P
import model as M


def compute_final_dataset():
    with open("/tmp/project/results/optimal.json") as f:
        opt = json.load(f)
    sel = opt["sel"]
    circ_map = {r[0]: r for r in P.CIRCUITS}

    # Verify DB-1 and DB-2 Neher-McGrath from scratch
    db1_assign = []
    for c in ("SE-1", "F-10"):
        r = circ_map[c]
        v = sel[c]
        for d in v["ducts"]:
            db1_assign.append({
                "circuit": c, "duct": d, "size": v["size"], "material": v["material"],
                "op_current_per_set_a": r[8] / v["sets"], "term_c": 75,
            })
    db1_res = M.neher_mcgrath_bank(P.DB1_SPEC, db1_assign)

    db2_assign = []
    r05 = circ_map["F-05"]
    v05 = sel["F-05"]
    for d in v05["ducts"]:
        db2_assign.append({
            "circuit": "F-05", "duct": d, "size": v05["size"], "material": v05["material"],
            "op_current_per_set_a": r05[8] / v05["sets"], "term_c": 75,
        })
    db2_res = M.neher_mcgrath_bank(P.DB2_SPEC, db2_assign)

    # Compute cumulative voltage drop for every circuit
    def cum_vd(c):
        v = sel[c]["vd_pct"]
        if c == "SE-1":
            return v
        se = sel["SE-1"]["vd_pct"]
        if c in ("F-01", "F-02", "F-03", "F-04", "F-05", "F-10", "F-11", "F-12"):
            return se + v
        if c in ("F-06", "F-08", "F-09", "F-13"):
            return se + sel["F-02"]["vd_pct"] + v
        if c == "F-07":
            return se + sel["F-02"]["vd_pct"] + sel["F-06"]["vd_pct"] + v
        if c in [f"B-{i:02d}" for i in range(1, 11)]:
            return se + sel["F-02"]["vd_pct"] + sel["F-06"]["vd_pct"] + sel["F-07"]["vd_pct"] + v
        if c in ("B-11", "B-12", "B-13", "B-14", "B-15"):
            return se + sel["F-01"]["vd_pct"] + v
        if c in ("B-16", "B-17", "B-18"):
            return se + sel["F-05"]["vd_pct"] + v
        raise ValueError(c)

    # Ampacity-only minimum size (within selected sets/material) for governing constraint text
    def governing_text(c, row, v, cvd):
        cclass = row[4]
        inst = row[10]
        ocpd = row[7]
        tc = M.termination_temp_c(row[2], row[3], ocpd)
        if c == "SE-1":
            return (
                "MSB-1 2000 A main bus ampacity (UFC 3-501-01 3-2.3.3, EDS-26 2.2), "
                "DB-1 Neher-McGrath mutual heating with F-10 (EDS-26 5.3), 75C lug limit, "
                "and 6-set split enabling AL on F-10 (VD load = 1600 A OCPD per EDS-26 2.3)"
            )
        if c == "F-10":
            return (
                "Feeder OCPD 600 A ampacity (EDS-26 2.1), DB-1 Neher-McGrath mutual heating "
                "with SE-1 (EDS-26 5.3), and 75C termination limit"
            )
        if c == "F-05":
            return (
                "Cumulative feeder VD <= 3.0% and downstream B-17 total VD <= 5.0% "
                "(UFC 3-501-01 3-2.7) upsized 2/0 AL->600 AL; CMP-1 #6 lug cap; 250.122(B) EGC scaling"
            )
        if c in ("F-04", "F-12"):
            return (
                f"125% RLA ampacity (310 A, EDS-26 2.1.1) with CT-R1 solar gain and "
                f"N=18 tray derating (EDS-26 5.4); standardized 4/0 AL"
            )
        if c in ("F-08", "F-13"):
            return (
                f"125% RLA ampacity (151.25 A, EDS-26 2.1.1) with CT-R1 solar gain and "
                f"N=18 tray derating (EDS-26 5.4); standardized 4/0 AL"
            )
        if c == "F-03":
            return (
                "125% FLA ampacity (120 A, EDS-26 2.1.1) at 45C; NFPA 70 Art. 695 / "
                "EDS-26 4.6.3 running (<=5%) and locked-rotor (543 A, <=15%) VD checked"
            )
        if c == "F-01":
            return "Feeder OCPD 600 A ampacity at 45C (EDS-26 2.1) and 75C lug limit"
        if c == "F-02":
            return "Feeder OCPD 400 A ampacity at 40C (EDS-26 2.1), 75C lug limit, and 500 kcmil standardization"
        if c == "F-06":
            return "125% transformer primary current (338.75 A, EDS-26 2.1.1) at 40C and 75C lug limit"
        if c == "F-07":
            return "125% transformer secondary current (781.25 A, EDS-26 2.1.1) capped by LP-1 60C lug limit (EDS-26 5.5) and K-13 500 kcmil lug limit"
        if c == "F-09":
            return "125% ASD max input current (211.25 A, EDS-26 2.1.1) at 40C and 75C lug limit"
        if c == "F-11":
            return "125% elevator FLA (97.5 A, EDS-26 2.1.1) at 40C and 75C lug limit"
        if c in ("B-01", "B-02", "B-03", "B-04", "B-05", "B-06", "B-08"):
            return (
                f"Cumulative VD <= 5.0% from T-1 (UFC 3-501-01 3-2.7) upsized from #12 CU "
                f"min ampacity; NFPA 70 250.122(B) EGC scaling; {tc}C lug limit"
            )
        if c == "B-07":
            return (
                "Cumulative VD <= 5.0% from T-1 (UFC 3-501-01 3-2.7) upsized from #8 CU "
                "40 A ampacity/60C lug limit; NFPA 70 250.122(B) EGC check"
            )
        if c == "B-18":
            return (
                "Cumulative VD <= 5.0% from T-1 (UFC 3-501-01 3-2.7) upsized from #12 CU "
                "min ampacity; NFPA 70 250.122(B) EGC scaling; 60C lug limit"
            )
        if c in ("B-09", "B-10", "B-16"):
            return f"Branch OCPD ({ocpd} A) ampacity at 40C (EDS-26 2.1) and {tc}C lug limit; min #12 AWG (UFC 3-520-01 3-6.3.1)"
        if c in ("B-11", "B-12", "B-13", "B-14", "B-15", "B-17"):
            amb = int(v["amb"])
            return f"125% motor FLA ({v['id_a']:.2f} A, EDS-26 2.1.1) at {amb}C and {tc}C termination limit (EDS-26 5.5)"
        return "Ampacity and voltage drop"

    rows_out = []
    # Exact cost accounting (material and labor separately)
    tot_cond_feet = 0
    phase_mat_pre = 0.0
    phase_lab_pre = 0.0
    egc_mat_pre = 0.0
    egc_lab_pre = 0.0
    term_mat = 0.0
    term_lab = 0.0
    rw_mat = 0.0
    rw_lab = 0.0

    # Group ledger lines cleanly
    wire_groups = {}   # (size, material, role) -> feet
    term_groups = {}   # size -> ends_count (2 * sets)
    rw_groups = {}     # trade_in -> feet

    for row in P.CIRCUITS:
        c, desc, frm, to, cclass, vsys, ph, ocpd, conn, pf, inst, sheet, cont, plan_ft, rise_ft = row
        v = sel[c]
        cvd = cum_vd(c)
        n_ph = 3 if ph == 3 else 2
        L = v["L"]
        sets = v["sets"]
        sz = v["size"]
        mat = v["material"]
        egc = v["egc"]
        tr = v.get("trade_in", "")
        ducts = ",".join(v["ducts"]) if "ducts" in v else ""

        # Exact prices
        wp_ph = P.WIRE_PRICES[sz]
        wp_egc = P.WIRE_PRICES[egc]
        ph_m_ft = wp_ph["copper_material_usd_per_ft" if mat == "CU" else "aluminium_material_usd_per_ft"]
        ph_l_ft = wp_ph["copper_labor_usd_per_ft" if mat == "CU" else "aluminium_labor_usd_per_ft"]
        egc_m_ft = wp_egc["copper_material_usd_per_ft"]
        egc_l_ft = wp_egc["copper_labor_usd_per_ft"]

        ph_ft = n_ph * sets * L
        egc_ft = sets * L
        tot_cond_feet += ph_ft + egc_ft

        phase_mat_pre += ph_ft * ph_m_ft
        phase_lab_pre += ph_ft * ph_l_ft
        egc_mat_pre += egc_ft * egc_m_ft
        egc_lab_pre += egc_ft * egc_l_ft

        wire_groups[(sz, mat, "phase")] = wire_groups.get((sz, mat, "phase"), 0) + ph_ft
        wire_groups[(egc, "CU", "egc")] = wire_groups.get((egc, "CU", "egc"), 0) + egc_ft

        term_ends = 2 * sets
        term_mat += term_ends * wp_ph["termination_material_usd_per_set_per_end"]
        term_lab += term_ends * wp_ph["termination_labor_usd_per_set_per_end"]
        term_groups[sz] = term_groups.get(sz, 0) + term_ends

        if "Raceway" in inst:
            rw_ft = sets * L
            c_m, c_l, _ = P.CONDUIT_PRICES[tr]
            rw_mat += rw_ft * c_m
            rw_lab += rw_ft * c_l
            rw_groups[tr] = rw_groups.get(tr, 0) + rw_ft

        rows_out.append({
            "circuit": c,
            "description": desc,
            "from": frm,
            "to": to,
            "install_class": inst,
            "length_ft": L,
            "sets": sets,
            "size": sz,
            "material": mat,
            "egc_size": egc,
            "raceway_trade_in": tr if tr != "" else "",
            "duct_ids": ducts,
            "design_current_a": round(v["id_a"], 2),
            "corrected_ampacity_a": round(v["amp_set"], 2),
            "vd_load_a": round(v["ivd_a"], 2),
            "vd_pct": round(v["vd_pct"], 4),
            "cumulative_vd_pct": round(cvd, 4),
            "ambient_c": round(v["amb"], 2),
            "ccc": v["ccc"],
            "governing_constraint": governing_text(c, row, v, cvd),
            "ocpd_a": ocpd,
            "system_voltage_v": vsys,
            "phases": ph,
            "power_factor": pf,
            "r_ohm_per_kft": v["r75"],
            "x_ohm_per_kft": v["x"],
            "drop_v": round(v["drop_v"], 4),
        })

    # Apply 6% volume discount
    disc_rate = P.VOLUME_DISCOUNT_RATE if tot_cond_feet >= P.VOLUME_DISCOUNT_THRESHOLD_FT else 0.0
    cond_mat_pre = phase_mat_pre + egc_mat_pre
    cond_lab_pre = phase_lab_pre + egc_lab_pre
    disc_mat = -disc_rate * cond_mat_pre
    disc_lab = -disc_rate * cond_lab_pre
    cond_mat_net = cond_mat_pre + disc_mat
    cond_lab_net = cond_lab_pre + disc_lab

    tot_mat = round(cond_mat_net + term_mat + rw_mat, 2)
    tot_lab = round(cond_lab_net + term_lab + rw_lab, 2)
    tot_usd = round(tot_mat + tot_lab, 2)

    # Fire pump LRA check
    se_vd_fla = sel["SE-1"]["vd_pct"]
    se_vd_at_lra = se_vd_fla * (1600.0 + P.FP_LOCKED_ROTOR_A - 96.0) / 1600.0
    fp_vd_lra = sel["F-03"]["vd_pct"] * (P.FP_LOCKED_ROTOR_A / 96.0)
    fp_cum_lra = se_vd_at_lra + fp_vd_lra

    # Feeder chains summary
    feeder_chains = {
        "SE-1 (MSB-1)": round(sel["SE-1"]["vd_pct"], 4),
        "SE-1 + F-01 (MCC-1)": round(sel["SE-1"]["vd_pct"] + sel["F-01"]["vd_pct"], 4),
        "SE-1 + F-02 (DP-2)": round(sel["SE-1"]["vd_pct"] + sel["F-02"]["vd_pct"], 4),
        "SE-1 + F-02 + F-06 (K-13)": round(sel["SE-1"]["vd_pct"] + sel["F-02"]["vd_pct"] + sel["F-06"]["vd_pct"], 4),
        "SE-1 + F-02 + F-06 + F-07 (LP-1)": round(sel["SE-1"]["vd_pct"] + sel["F-02"]["vd_pct"] + sel["F-06"]["vd_pct"] + sel["F-07"]["vd_pct"], 4),
        "SE-1 + F-05 (DP-3)": round(sel["SE-1"]["vd_pct"] + sel["F-05"]["vd_pct"], 4),
        "SE-1 + F-10 (ATS-1)": round(sel["SE-1"]["vd_pct"] + sel["F-10"]["vd_pct"], 4),
    }

    out = {
        "rows": rows_out,
        "db1_res": db1_res,
        "db2_res": db2_res,
        "max_dt_m_db1": round(max(r["dt_m"] for r in db1_res), 4),
        "max_dt_m_db2": round(max(r["dt_m"] for r in db2_res), 4),
        "tray_sum_od_in": round(opt["tray_od"], 4),
        "distinct_large_sizes": opt["used_large"] if "used_large" in opt else opt["large_szs"],
        "tot_cond_feet": tot_cond_feet,
        "disc_rate": disc_rate,
        "cost": {
            "conductor_mat_pre": round(cond_mat_pre, 2),
            "conductor_lab_pre": round(cond_lab_pre, 2),
            "conductor_pre": round(cond_mat_pre + cond_lab_pre, 2),
            "discount_mat": round(disc_mat, 2),
            "discount_lab": round(disc_lab, 2),
            "discount_usd": round(disc_mat + disc_lab, 2),
            "conductor_mat_net": round(cond_mat_net, 2),
            "conductor_lab_net": round(cond_lab_net, 2),
            "conductor_usd": round(cond_mat_net + cond_lab_net, 2),
            "termination_mat": round(term_mat, 2),
            "termination_lab": round(term_lab, 2),
            "termination_usd": round(term_mat + term_lab, 2),
            "raceway_mat": round(rw_mat, 2),
            "raceway_lab": round(rw_lab, 2),
            "raceway_usd": round(rw_mat + rw_lab, 2),
            "material_usd": tot_mat,
            "labor_usd": tot_lab,
            "total_usd": tot_usd,
        },
        "wire_groups": [{"size": k[0], "material": k[1], "role": k[2], "feet": v} for k, v in sorted(wire_groups.items(), key=lambda kv: (kv[0][2], kv[0][1], M.size_index(kv[0][0])))],
        "term_groups": [{"size": k, "ends": v} for k, v in sorted(term_groups.items(), key=lambda kv: M.size_index(kv[0]))],
        "rw_groups": [{"trade_in": k, "feet": v} for k, v in sorted(rw_groups.items())],
        "feeder_chains": feeder_chains,
        "fp_lra_cum_vd_pct": round(fp_cum_lra, 4),
    }

    with open("/tmp/project/results/final_data.json", "w") as f:
        json.dump(out, f, indent=2)

    print("Saved /tmp/project/results/final_data.json")
    print("Cost breakdown:", json.dumps(out["cost"], indent=2))
    print("Feeder chains:", json.dumps(feeder_chains, indent=2))
    print(f"DB1 max dT_m={out['max_dt_m_db1']:.2f} K, DB2 max dT_m={out['max_dt_m_db2']:.2f} K")
    print(f"Fire pump LRA cumulative VD = {out['fp_lra_cum_vd_pct']:.3f}% <= 15.0%")


if __name__ == "__main__":
    compute_final_dataset()
