"""Generate calc_book.xlsx with front_sheet, duct_assignment, and cost_ledger."""
import json
import os
import sys
import deliver
sys.path.insert(0, "/tmp/project")
import params as P
import model as M

OUT_DIR = "/filesystem/electrical__lv_cable_sizing__blind/output"


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    with open("/tmp/project/results/final_data.json") as f:
        data = json.load(f)

    # 1. cost_ledger rows (compute first so exact total_usd is guaranteed identical)
    ledger_rows = []
    # Phase conductors & EGCs (pre-discount, grouped by size/material/role)
    pre_mat_sum = 0.0
    pre_lab_sum = 0.0
    for wg in data["wire_groups"]:
        sz, mat, role, ft = wg["size"], wg["material"], wg["role"], wg["feet"]
        wp = P.WIRE_PRICES[sz]
        m_ft = wp["copper_material_usd_per_ft" if mat == "CU" else "aluminium_material_usd_per_ft"]
        l_ft = wp["copper_labor_usd_per_ft" if mat == "CU" else "aluminium_labor_usd_per_ft"]
        m_usd = round(ft * m_ft, 2)
        l_usd = round(ft * l_ft, 2)
        amt = round(m_usd + l_usd, 2)
        pre_mat_sum += m_usd
        pre_lab_sum += l_usd
        label = f"Conductor XHHW-2 {sz} {mat} ({'phase' if role == 'phase' else 'EGC - Cu'})"
        ledger_rows.append({
            "line": label,
            "quantity": ft,
            "unit": "ft",
            "material_usd": m_usd,
            "labor_usd": l_usd,
            "amount_usd": amt,
        })

    # Campus quantity break (-6% on all conductor material & labor when total conductor ft >= 38,000 ft)
    disc_m = round(-P.VOLUME_DISCOUNT_RATE * pre_mat_sum, 2)
    disc_l = round(-P.VOLUME_DISCOUNT_RATE * pre_lab_sum, 2)
    disc_amt = round(disc_m + disc_l, 2)
    ledger_rows.append({
        "line": "Campus quantity break (-6% on installed conductor >= 38,000 ft)",
        "quantity": data["tot_cond_feet"],
        "unit": "ft",
        "material_usd": disc_m,
        "labor_usd": disc_l,
        "amount_usd": disc_amt,
    })

    # Terminations
    for tg in data["term_groups"]:
        sz, ends = tg["size"], tg["ends"]
        wp = P.WIRE_PRICES[sz]
        m_usd = round(ends * wp["termination_material_usd_per_set_per_end"], 2)
        l_usd = round(ends * wp["termination_labor_usd_per_set_per_end"], 2)
        amt = round(m_usd + l_usd, 2)
        ledger_rows.append({
            "line": f"Compression termination, {sz} (per set per end)",
            "quantity": ends,
            "unit": "set-end",
            "material_usd": m_usd,
            "labor_usd": l_usd,
            "amount_usd": amt,
        })

    # Interior Rigid Steel Conduit
    for rg in data["rw_groups"]:
        tr, ft = rg["trade_in"], rg["feet"]
        cm, cl, _ = P.CONDUIT_PRICES[tr]
        m_usd = round(ft * cm, 2)
        l_usd = round(ft * cl, 2)
        amt = round(m_usd + l_usd, 2)
        ledger_rows.append({
            "line": f"Rigid steel conduit, {tr} in trade size, interior",
            "quantity": ft,
            "unit": "ft",
            "material_usd": m_usd,
            "labor_usd": l_usd,
            "amount_usd": amt,
        })

    # Existing duct banks and roof cable tray (zero cost in this scope)
    ledger_rows.append({
        "line": "Concrete-encased duct banks DB-1 and DB-2 (existing)",
        "quantity": 1,
        "unit": "ls",
        "material_usd": 0.0,
        "labor_usd": 0.0,
        "amount_usd": 0.0,
    })
    ledger_rows.append({
        "line": "Roof cable tray CT-R1 (existing)",
        "quantity": 1,
        "unit": "ls",
        "material_usd": 0.0,
        "labor_usd": 0.0,
        "amount_usd": 0.0,
    })

    tot_mat = round(sum(r["material_usd"] for r in ledger_rows), 2)
    tot_lab = round(sum(r["labor_usd"] for r in ledger_rows), 2)
    tot_amt = round(sum(r["amount_usd"] for r in ledger_rows), 2)
    assert round(tot_mat + tot_lab, 2) == tot_amt, (tot_mat, tot_lab, tot_amt)

    ledger_rows.append({
        "line": "Total",
        "quantity": "",
        "unit": "",
        "material_usd": tot_mat,
        "labor_usd": tot_lab,
        "amount_usd": tot_amt,
    })

    # 2. front_sheet rows
    front_rows = [
        {"parameter": "outdoor_design_dry_bulb_c", "value": P.OUTDOOR_DESIGN_DRY_BULB_C, "unit": "C",
         "source_document": "NOAA_daily_normals_1991-2020_USW00003145.csv / NSA-WR_EDS-26_rev4", "clause": "DLY-TMAX-NORMAL max 106.8 F (41.56 C) rounded up / 5.4"},
        {"parameter": "roof_ambient_c", "value": P.ROOF_AMBIENT_C, "unit": "C",
         "source_document": "NSA-WR_EDS-26_electrical_design_standard_rev4.pdf / M-501-C", "clause": "5.4 (outdoor dry-bulb + 4 K) / Table Note 2"},
        {"parameter": "earth_ambient_c", "value": round(P.EARTH_AMBIENT_C, 2), "unit": "C",
         "source_document": "NOAA_daily_normals_1991-2020_USW00003145.csv / NSA-WR_EDS-26_rev4", "clause": "5.3.2 (annual mean DLY-TAVG-NORMAL 76.00 F = 24.45 C + 3 K)"},
        {"parameter": "soil_thermal_resistivity_k_m_w", "value": P.SOIL_THERMAL_RESISTIVITY_K_M_W, "unit": "K.m/W",
         "source_document": "GEO-4210-T_thermal_resistivity_report.pdf", "clause": "2.2 (fluidised thermal backfill governs DB-1 & DB-2)"},
        {"parameter": "soil_thermal_resistivity_native_rejected_k_m_w", "value": P.SOIL_THERMAL_RESISTIVITY_NATIVE_K_M_W, "unit": "K.m/W",
         "source_document": "GEO-4210-T_thermal_resistivity_report.pdf", "clause": "2.1 (native SP-SM dryout design rejected; thermal backfill used per 2.2)"},
        {"parameter": "encasement_thermal_resistivity_k_m_w", "value": P.ENCASEMENT_THERMAL_RESISTIVITY_K_M_W, "unit": "K.m/W",
         "source_document": "GEO-4210-T_thermal_resistivity_report.pdf", "clause": "2.3 (red-dyed encasement concrete)"},
        {"parameter": "solar_irradiance_w_m2", "value": P.SOLAR_IRRADIANCE_W_M2, "unit": "W/m2",
         "source_document": "NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "clause": "5.4"},
        {"parameter": "load_factor", "value": P.LOAD_FACTOR, "unit": "ratio",
         "source_document": "UFC_3-501-01_Electrical_Engineering / NSA-WR_EDS-26_rev4", "clause": "3-2.3.3 / 5.3 (100% LF)"},
        {"parameter": "termination_allowance_ft", "value": P.TERMINATION_ALLOWANCE_FT, "unit": "ft/end",
         "source_document": "NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "clause": "4.2.4 (8 ft each end = 16 ft total per circuit)"},
        {"parameter": "vd_start_point", "value": P.VD_START_POINT, "unit": "-",
         "source_document": "UFC_3-501-01_Electrical_Engineering / WRPU_service_availability_letter.pdf", "clause": "3-2.7.4.2 / Point of government ownership"},
        {"parameter": "vd_limit_feeder_pct", "value": P.VD_LIMIT_FEEDER_PCT, "unit": "%",
         "source_document": "UFC_3-501-01_Electrical_Engineering", "clause": "3-2.7 (Permitted Voltage Drop, cumulative)"},
        {"parameter": "vd_limit_branch_pct", "value": P.VD_LIMIT_BRANCH_PCT, "unit": "%",
         "source_document": "UFC_3-501-01_Electrical_Engineering", "clause": "3-2.7 (Permitted Voltage Drop)"},
        {"parameter": "vd_limit_total_pct", "value": P.VD_LIMIT_TOTAL_PCT, "unit": "%",
         "source_document": "UFC_3-501-01_Electrical_Engineering", "clause": "3-2.7 (Permitted Voltage Drop, cumulative)"},
        {"parameter": "fire_pump_vd_limit_running_pct", "value": P.VD_LIMIT_FP_RUN_PCT, "unit": "%",
         "source_document": "NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "clause": "4.6.3 (NFPA 70 Art. 695, at 96 A FLA from T-1)"},
        {"parameter": "fire_pump_vd_limit_lra_pct", "value": P.VD_LIMIT_FP_LRA_PCT, "unit": "%",
         "source_document": "NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "clause": "4.6.3 (NFPA 70 Art. 695, at 543 A LRA from T-1)"},
        {"parameter": "mutual_heating_rise_k", "value": data["max_dt_m_db1"], "unit": "K",
         "source_document": "NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "clause": "5.3 / 5.3.4 (max dT_m in DB-1 across SE-1 & F-10)"},
        {"parameter": "mutual_heating_rise_db2_k", "value": data["max_dt_m_db2"], "unit": "K",
         "source_document": "NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "clause": "5.3 / 5.3.4 (max dT_m in DB-2 for F-05)"},
        {"parameter": "tray_sum_od_in", "value": data["tray_sum_od_in"], "unit": "in",
         "source_document": "NSA-WR_EDS-26_rev4 / 26_05_33_raceways_and_boxes.pdf", "clause": "6.3.2 / 2.3 (<= 90% of 18 in = 16.20 in)"},
        {"parameter": "distinct_large_sizes", "value": len(data["distinct_large_sizes"]), "unit": "count",
         "source_document": "NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "clause": "3.4.2 (<= 5 sizes > #1 AWG: 4/0, 300, 400, 500, 600 kcmil)"},
        {"parameter": "total_conductor_length_ft", "value": data["tot_cond_feet"], "unit": "ft",
         "source_document": "Cascadia_Wire_price_list_2026.csv", "clause": "Campus quantity break (>= 38,000 ft triggers -6%)"},
        {"parameter": "ampacity_basis", "value": P.AMPACITY_BASIS, "unit": "-",
         "source_document": "NSA-WR_EDS-26_rev4 / Cascadia_Wire_engineering_data_2026.pdf", "clause": "5.1 (NFPA 70 Art. 310 engineering supervision)"},
        {"parameter": "total_usd", "value": tot_amt, "unit": "USD",
         "source_document": "Cascadia_Wire_price_list_2026.csv / P-4210_unit_price_book_2026.xlsx", "clause": "EDS-26 8 & cost_ledger Total"},
    ]

    # 3. duct_assignment rows
    duct_rows = []
    for r in data["rows"]:
        if r["duct_ids"]:
            ducts = [d.strip() for d in r["duct_ids"].split(",")]
            for idx, d in enumerate(ducts, start=1):
                duct_rows.append({
                    "circuit": r["circuit"],
                    "set": idx,
                    "duct": d,
                })

    xlsx_path = os.path.join(OUT_DIR, "calc_book.xlsx")
    summary = deliver.xlsx(
        xlsx_path,
        {
            "front_sheet": front_rows,
            "duct_assignment": duct_rows,
            "cost_ledger": ledger_rows,
        },
        widths={"front_sheet": [38, 22, 10, 48, 52], "duct_assignment": [12, 8, 10], "cost_ledger": [56, 12, 10, 14, 14, 14]},
        freeze=True,
    )
    print(summary)
    print(f"Exact ledger total: material=${tot_mat:,.2f}, labor=${tot_lab:,.2f}, total=${tot_amt:,.2f}")


if __name__ == "__main__":
    main()
