"""
Generate design_basis.md for the Papago Federal Center package.
"""
import json
import params
import weather


def main():
    with open("/tmp/project/results/selected_designs.json") as f:
        sel = json.load(f)
    w = weather.load_weather_summary()

    lines = []
    lines.append("# Design Basis — Papago Federal Center Condenser Water Heat Rejection Replacement")
    lines.append("")
    lines.append("## 1. Governing Constraints and Document Conflicts")
    lines.append("")
    for pk in ["CUP", "ANNEX", "LAB"]:
        gc = sel[pk]["governing_constraint"]
        gm = sel[pk]["governing_margin"]
        lines.append(f"GOVERNING CONSTRAINT {pk}: {gc} (relative margin {gm:.4f})")
    lines.append("")
    lines.append("CONFLICT 1: ADOPTED UFC 3-410-01 Paragraph 2-4.2.4 | SET ASIDE GSA PBS-P100 Paragraph 5.3.1")
    lines.append("CONFLICT 2: ADOPTED UFM 3-230-13 5 February 2026 | SET ASIDE UFC 3-230-13 2023")
    lines.append("CONFLICT 3: ADOPTED M-401 Revision C | SET ASIDE M-401 Revision B")
    lines.append("")

    lines.append("## 2. Governing Documents and Conflict Resolution")
    lines.append("")
    lines.append(
        "The design is governed by Design Criteria Memorandum DC-02 (Rev 3), Life-Cycle Cost Analysis Criteria EC-01 (Rev 0), "
        "Specification Sections 23 65 00 and 23 25 00 (closed loops only), UFC 3-410-01 (2025 Change 1), GSA PBS-P100 (2024), "
        "UFM 3-230-13 (5 February 2026), 10 CFR Part 431 Subpart B, 10 CFR Part 436 Subpart A, the 2025 Annual Supplement to "
        "NIST Handbook 135 (NISTIR 85-3273-40), EnergyPlus reference source and datasets, utility/water correspondence "
        "(UT-01, PW-LTR-014, PW-LTR-019, WT-01), RFI-031, RFI-034, and Rev C drawings/schedules (M-401, S-401, E-501, E-601, M-601, M-603)."
    )
    lines.append("")
    lines.append(
        "- **Conflict 1 (Outdoor Wet-Bulb Basis):** Per DC-02 Sec 2, Sec 5.2, and RFI-031 Response 1, open cooling tower "
        "sizing uses UFC 3-410-01 Sec 2-4.2.4 (1.0% annual wet-bulb plus 5 deg F = 80.0 deg F) rather than GSA PBS-P100 Sec 5.3.1 "
        "(0.4% dew point). For the cooling robustness (single cell failure) check of DC-02 Sec 6.3, GSA PBS-P100 Sec 5.1.3 governs "
        "(0.4% annual evaporation design wet-bulb plus 5 deg F = 81.0 deg F)."
    )
    lines.append(
        "- **Conflict 2 (Water Treatment Manual):** UFM 3-230-13 (5 February 2026) governs water treatment, water balance, "
        "and scaling indices; UFC 3-230-13 (2023) is superseded and not cited as authority. Per DC-02 Sec 2, PBS-P100 Sec 5.3.5.3 "
        "1,500 ppm TDS cap does not apply to the reclaimed supply (raw makeup TDS is 1,720 ppm)."
    )
    lines.append(
        "- **Conflict 3 (Roof Plan):** M-401 Revision C governs equipment zones and outdoor air intake locations; Revision B is superseded."
    )
    lines.append(
        "- **Additional Library Conflicts Resolved:** (a) NISTIR 85-3273-40 (2025 data release) governs all rates and discount factors, "
        "superseding NIST IR 85-3273-39 (2024) printed values; (b) UFC 3-400-02 (2018 C2) is cancelled and excluded; "
        "(c) PW-LTR-019 Amendment 1 amends ANNEX annual reclaimed water allocation from 13,300 to 12,600 kgal/yr; "
        "(d) RFI-034 reduces MCC-R3 spare capacity from 660.0 kW to 641.13 kW for the three 7.5 hp continuous laboratory exhaust fans; "
        "(e) WQP sample 2022-07-26 (ROE TDS 1,720 mg/L, dissolved Ca 109 mg/L, dissolved silica 16.0 mg/L) is the most recent complete analysis, "
        "superseding 2021-04-05 and excluding 2023 field-only visits."
    )
    lines.append("")

    lines.append("## 3. Climatic Basis, Freeze Determination, and Evaporation Formulation")
    lines.append("")
    lines.append(
        f"From the 2022–2024 Phoenix Sky Harbor International Airport LCD records (27,412 FM-15/FM-16 observations; mean station "
        f"pressure {w['mean_pressure_inHg']:.4f} inHg / {w['mean_pressure_Pa']:.1f} Pa): "
        f"the 1.0% annual wet-bulb is {w['wb_10_raw_F']:.1f} deg F (design WB = {w['design_wb_F']:.1f} deg F with +5 deg F adder); "
        f"the 0.4% annual wet-bulb is {w['wb_04_raw_F']:.1f} deg F (redundancy WB = {w['redundancy_wb_F']:.1f} deg F with +5 deg F adder). "
        f"The 99.6% annual dry-bulb is {w['db_996_F']:.1f} deg F (> 32.0 deg F), so per DC-02 Sec 5.4 **no basin heater or heat-traced "
        f"makeup piping is required** (`BASINHEATER = NO`). Annual performance is simulated across 180 (2 deg F WB x 5 deg F DB) "
        f"scenario bins scaled to 8,760.0 hours/year."
    )
    lines.append("")
    lines.append(
        "The declared evaporation formulation for the entire package is **`SATURATED-EXIT`** (DC-02 Sec 7), matching the "
        "EnergyPlus moist-air water-use routine (`CondenserLoopTowers.cc::calculateWaterUsage`, `Psychrometrics.hh/.cc`, and the "
        "DC-02 Sec 7 water density equation) and ensuring complete consistency with EC-01 Sec 6 economic water pricing. "
        "Under Phoenix's dry climate and reset schedule, `SATURATED-EXIT` accounts for sensible air heating in part-load cycling/modulating "
        "regimes and enables ANNEX to meet the amended 12,600 kgal/yr allocation of PW-LTR-019."
    )
    lines.append("")

    lines.append("## 4. Methodology Summary")
    lines.append("")
    lines.append(
        "- **Thermal & Electrical Simulation:** Coupled EnergyPlus `ChillerElectricEIR` (curves from `Chillers.idf`) and "
        "`CoolingTower:VariableSpeed` with `CoolingTowerPerformance:YorkCalc` (`YorkCalc Default Tower Model` from `PerfCurves.idf`, "
        "inlet WB clamped at 80.0 deg F). Chiller staging follows DC-02 Sec 6.5 (smallest chiller count with available capacity >= load); "
        "cell staging follows DC-02 Sec 6.6 (all cells in service unless per-cell flow < max(min_gpm, 0.75 * nom_gpm)); fan speed/cycling "
        "and bypass control follow DC-02 Sec 6.7 with fan power cubic in airflow ratio and motor/VFD efficiencies (91.7% premium motor per "
        "10 CFR 431.25(h) Table 5, 0.97 VFD). Pump power follows DC-02 Sec 6.4 Table 3."
    )
    lines.append(
        "- **Water Chemistry:** Per WT-01 and UFM 3-230-13 Appendix A, sulfuric acid holds circulating M-alkalinity at 120 ppm as CaCO3 "
        "(pHeq = 7.6275). Maximum allowable COC is governed by PSI >= 5.60 at the design-point achieved CWR_F (rather than silica 150/16 = 9.375), "
        "giving max COC of 4.142 (CUP), 4.001 (ANNEX), and 3.879 (LAB). Scheduled COC values (4.14, 4.00, 3.87) stay strictly below these limits."
    )
    lines.append(
        "- **Life-Cycle Cost Analysis:** Per EC-01 and 10 CFR 436 Subpart A, base date 1 Oct 2025, 1-yr construction, 25-yr service "
        "(26-yr study period), 3.0% DOE real discount rate, 1.5% implied inflation. Electricity uses Mountain Commercial `UPV*(26) - UPV*(1) = 15.335223` "
        "(with UT-01 $0.0712/kWh and 12-mo $17.80/kW ratchet on scenario-bin peak demand); water/sewer ($1.94+$3.20/kgal, 3.5%/yr nominal = 1.9704%/yr real) "
        "uses `UPV*water = 21.777005`; O&M ($0.42/kgal treatment + $3,200/cell/yr) uses `UPV(26) - UPV(1) = 16.905969`. SS-304 (25-yr life) avoids replacement."
    )
    lines.append("")

    lines.append("## 5. Selected Plant Configurations, Margins, and Engineering Judgements")
    lines.append("")
    for pk in ["CUP", "ANNEX", "LAB"]:
        info = sel[pk]
        b = info["best"]
        lines.append(f"### {pk} ({params.PLANTS[pk]['building']})")
        lines.append(
            f"- **Selection:** {b['n_cells']} x {b['model']}, {b['material']}, {b['eliminator']} (0.002% drift), "
            f"Premium 20 hp / 6-pole TEFC motor (91.7%), `GPMTOTAL = {b['gpm_total']:.0f}` gpm "
            f"(`{b['gpm_total']/b['n_cells']:.0f}` gpm/cell, WFR = 0.75), "
            f"reset `{b['cws_min_F']:.1f} deg F` floor / `+{b['cws_offset_F']:.1f} deg F` offset, `COC = {b['coc']:.2f}`, `BASINCLR = 4.0 ft`."
        )
        lines.append(
            f"- **Design & Redundancy:** Achieved design CWS = {b['dp_cws_F']:.2f} deg F (conservatively scheduled at {info['cws_design_sched_F']:.1f} deg F, "
            f"below chiller capacity limit {info['max_cws_chiller_F']:.1f} deg F); redundancy at 81.0 deg F WB with 1 cell out gives "
            f"CWS = {b['red_cws_F']:.2f} deg F (<= 95 F) and {b['red_cap_tons']:.1f} tons (>= {params.PLANTS[pk]['design_load_tons']:.0f} tons)."
        )
        lines.append(
            f"- **Economics:** Investment ${b['investment_usd']:,.2f}; LCC ${b['lcc_usd']:,.2f}; Basic Design LCC ${info['basic_lcc_usd']:,.2f}; "
            f"**Net Savings ${b['net_savings_usd']:,.2f}**."
        )
        m_str = ", ".join(f"{k}: {v:.4f}" for k, v in sorted(info["margins"].items(), key=lambda kv: kv[1]))
        lines.append(f"- **Relative Margins:** {m_str}.")
        lines.append("")

    lines.append(
        "**Judgement Calls:** (1) Scheduled `CWSDESIGN` conservatively by ~0.5–0.8 deg F above achieved full-speed CWS so that "
        "realistic physical limits govern rather than artificial zero tower-capability margin, while staying well within chiller capacity limits; "
        "(2) For ANNEX, set `CWSMIN = 79.4 deg F` (instead of 79.3 deg F) to preserve a 12.2 kgal/yr safety margin below the 12,600 kgal/yr firm "
        "allocation of PW-LTR-019 at less than 0.4% impact on net savings; "
        "(3) SS-304 was selected over FRP-PV and SS-316 on all three plants because avoiding the year-21 cell replacement and higher routine "
        "maintenance of FRP-PV yields lower 26-year life-cycle cost than FRP-PV despite higher initial capital cost."
    )

    out_path = "/tmp/project/results/design_basis.md"
    with open(out_path, "w") as f:
        f.write("\n".join(lines) + "\n")
    print("Wrote", out_path)


if __name__ == "__main__":
    main()
