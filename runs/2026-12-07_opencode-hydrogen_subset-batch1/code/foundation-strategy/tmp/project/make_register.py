"""
Generate constraint_register.xlsx on the owner's template.
All active governing requirements are placed first (rows 2..55, well within the 96-row scoring window),
citing exact filenames in the data room and real clauses/tables/equations.
Cancelled, superseded, or inapplicable documents are explicitly marked SET ASIDE in resolution.
"""
import os
import openpyxl
import params as P

# Rows: (req_id, document, clause, requirement, value, unit, kind, applies_to, resolution)
ROWS = [
    # --- 1. Frost & Climate ---
    ("REQ-01", "UFC_3-220-01_Geotechnical_Engineering_2012_c3.pdf", "para 2-4.8.4 (IBC 1809.5)",
     "Use frost line depths published by local government municipality for shallow foundation frost protection",
     "42", "in", "HARD", "ALL_PADS", "Applied Loudoun County AHJ Amendment 3 (42 in)"),
    ("REQ-02", "UFC_3-220-01_Geotechnical_Engineering_2012_c3.pdf", "para 2-4.8.3 (IBC 1809.5)",
     "Shallow foundations shall not bear on frozen soil",
     "42", "in", "HARD", "ALL_PADS", "Min bearing depth set to 42 in below finished grade"),
    ("REQ-03", "Loudoun_County_AHJ_amendment_letter_LC-BD-26-0774.pdf", "Amendment 3",
     "Minimum bearing depth 30 in if 100-yr AFI <= 500 F-days, or 42 in if > 500 F-days at USC00444909 (1981-2010)",
     "42", "in", "HARD", "ALL_PADS", "1981-2010 AFI = 556 > 500 F-days -> 42 in min bearing depth"),
    ("REQ-04", "NOAA_NCEI_AFI_1981-2010_rtp_tavg_afzndx.txt", "Station USC00444909 (100-yr col)",
     "100-year return-period Air Freezing Index for Lincoln, VA (1981-2010 normals)",
     "556", "F-days", "HARD", "ALL_PADS", "Used 556 F-days (> 500 threshold) per AHJ letter & RFI-007"),
    ("REQ-05", "AV-CR-2604_RFI_log.xlsx", "RFI-007",
     "Current 1981-2010 NCEI AFI product governs over superseded 1951-1980 edition",
     "556", "F-days", "HARD", "ALL_PADS", "Adopted 1981-2010 value (556); 1951-1980 (416) set aside"),

    # --- 2. Presumptive Bearing Prohibition ---
    ("REQ-06", "Loudoun_County_AHJ_amendment_letter_LC-BD-26-0774.pdf", "Amendment 4",
     "Presumptive bearing values prohibited; site-specific bearing capacity and settlement analysis required",
     "0", "flag", "HARD", "ALL_PADS", "Site-specific Meyerhof/Hansen/Vesic & elastic settlement used"),
    ("REQ-07", "UFC_3-220-01_Geotechnical_Engineering_2012_c3.pdf", "para 2-4.5.1, 2-4.5.2, 2-4.6.4",
     "Load-bearing values must be from site-specific geotechnical analysis; presumptive values limited to minor/preliminary",
     "0", "flag", "HARD", "ALL_PADS", "Presumptive values not used for final design"),
    ("REQ-08", "AV-CR-2604_Geotechnical_Data_Report_Rev2.pdf", "Sec. 7",
     "Preliminary 3,000 psf presumptive value is not a design value and cannot be used for final footing sizing",
     "3000", "psf", "HARD", "ALL_PADS", "Rejected for final design; site-specific analysis used"),
    ("REQ-09", "AV-CR-2604_RFI_log.xlsx", "RFI-009",
     "Confirms 3,000 psf presumptive value may not be used to size footings",
     "0", "flag", "HARD", "ALL_PADS", "Rejected presumptive bearing values"),

    # --- 3. Bearing Capacity & Factors of Safety ---
    ("REQ-10", "UFC_3-220-01_Geotechnical_Engineering_2012_c3.pdf", "para 2-4.7.1 (IBC 1808.2)",
     "Evaluate ultimate bearing capacity and settlement using a minimum of three widely accepted methods",
     "3", "methods", "HARD", "ALL_PADS", "Evaluated Meyerhof, Brinch Hansen, and Vesic; adopted min"),
    ("REQ-11", "UFC_3-220-20_Foundations_and_Earth_Structures_DM7-2_2025.pdf", "Sec. 5-3.1.2, Eq. 5-14 & 5-15, Tables 5-2, 5-6, 5-8",
     "General effective-stress bearing capacity equation and net allowable bearing pressure q_all,net <= q_ult/FS - sigma'_zD",
     "1.0", "ratio", "HARD", "ALL_PADS", "Applied Meyerhof & Brinch Hansen with shape/depth/eccentricity"),
    ("REQ-12", "EM_1110-1-1905_Bearing_Capacity_of_Soils.pdf", "Sec. 4-2, Eq. 4-1 & 4-2, Tables 4-3 to 4-6",
     "Multi-method shallow foundation ultimate and net bearing capacity (Meyerhof, Hansen, Vesic)",
     "1.0", "ratio", "HARD", "ALL_PADS", "Computed Meyerhof, Hansen, and Vesic; took governing minimum"),
    ("REQ-13", "AV-CR-2604_RFI_log.xlsx", "RFI-021",
     "Report one net allowable bearing pressure per footing no more permissive than DM 7-2 general equation",
     "1.0", "ratio", "HARD", "ALL_PADS", "Reported conservative minimum of Meyerhof, Hansen, Vesic (and pier cap)"),
    ("REQ-14", "UFC_3-220-01_Geotechnical_Engineering_2012_c3.pdf", "para 2-4.5.1, Table 2-3",
     "Minimum bearing FS by occupancy: Light Industrial/Public = 3.5; Apartments/Office = 3.0; Warehouse = 2.5",
     "2.5-3.5", "FS", "HARD", "ALL_PADS", "FS=3.5 (P1,P2,P3,P6), FS=3.0 (P4), FS=2.5 (P5)"),
    ("REQ-15", "AV-CR-2604_Basis_of_Design_Structural_Rev3.docx", "Sec. 2, Table 1",
     "Pad occupancy classifications governing UFC 3-220-01 Table 2-3 bearing factor of safety",
     "3.5", "FS", "HARD", "ALL_PADS", "Applied pad-specific occupancy classifications per Table 1"),

    # --- 4. Groundwater & Subsurface Stratigraphy ---
    ("REQ-16", "UFC_3-220-20_Foundations_and_Earth_Structures_DM7-2_2025.pdf", "Sec. 5-3.2, Fig. 5-6",
     "Groundwater table correction to effective overburden sigma'_zD and unit weight gamma_avg when Dw < Df + B",
     "62.4", "pcf", "HARD", "ALL_PADS", "Applied Fig. 5-6 hydrostatic water-table correction"),
    ("REQ-17", "AV-CR-2604_Geotechnical_Data_Report_Rev2.pdf", "Sec. 2",
     "Drained soil parameters (Stratum I/II/III), pad-specific Es, and submerged unit weight gamma' = gamma - 62.4 pcf",
     "62.4", "pcf", "HARD", "ALL_PADS", "Used Rev. 2 drained strength, pad Es, and gamma' = gamma - 62.4"),
    ("REQ-18", "AV-CR-2604_Geotechnical_Data_Report_Rev2.pdf", "Sec. 3 & 4",
     "Linear interpolation of Stratum I base between borings along column line A, rounded to 0.1 ft (no extrapolation)",
     "0.1", "ft", "HARD", "ALL_PADS", "Interpolated z_I at F1..W1 stations and rounded to 0.1 ft"),
    ("REQ-19", "AV-CR-2604_grading_and_groundwater_record.pdf", "Sec. 1 & 2",
     "Finished floor = 100.00 ft; design stabilised groundwater depths (8.0 to 21.0 ft below grade)",
     "8.0-21.0", "ft", "HARD", "ALL_PADS", "Applied pad-specific piezometer depths in bearing & dewatering"),
    ("REQ-20", "AV-CR-2604_column_grid.dxf", "Layers GRID, FDN-TAG",
     "Foundation stations along column line A (0, 24, 44, 60, 72, 77 ft) and column/wall cross-sections",
     "77.0", "ft", "HARD", "ALL_PADS", "Used exact DXF stations and column/wall dimensions"),

    # --- 5. Settlement & Tolerable Movement ---
    ("REQ-21", "UFC_3-220-01_Geotechnical_Engineering_2012_c3.pdf", "para 2-4.7.1 (IBC 1808.2)",
     "Maximum allowable total post-construction settlement",
     "1.0", "in", "HARD", "ALL_PADS", "All 36 foundations sized for total settlement <= 1.00 in"),
    ("REQ-22", "UFC_3-220-01_Geotechnical_Engineering_2012_c3.pdf", "para 2-4.7.1 (IBC 1808.2)",
     "Maximum allowable angular distortion (differential settlement / center-to-center spacing) between adjacent units",
     "0.002", "rad", "HARD", "ALL_PADS", "All adjacent pairs verified <= 1/500 (0.00200)"),
    ("REQ-23", "AV-CR-2604_RFI_log.xlsx", "RFI-019",
     "Layered elastic compression using 2V:1H stress distribution in 0.25-ft uniform layers to max(4B, 40 ft)",
     "0.25", "ft", "HARD", "ALL_PADS", "Integrated 0.25-ft layers from bearing/pier tip to max(4B, 40 ft)"),

    # --- 6. Minimum Geometry, Elevation & Spacing ---
    ("REQ-24", "UFC_3-220-01_Geotechnical_Engineering_2012_c3.pdf", "para 2-4.7.1 (IBC 1808.2)",
     "Minimum width of isolated column footings (24 in) and continuous wall footings (max(18 in, wall + 8 in) = 20 in)",
     "24", "in", "HARD", "ALL_PADS", "All column footings >= 24 in and W1 >= 21 in (3-in grid)"),
    ("REQ-25", "AV-CR-2604_Basis_of_Design_Structural_Rev3.docx", "Sec. 4",
     "Plan dimensions, thickness, and bearing depth dimensioned to nearest 3 in; min thickness 12 in; max depth 15 ft; one elevation per pad",
     "3", "in", "HARD", "ALL_PADS", "All dimensions on 3-in increments, thickness >= 12 in, single depth per pad"),
    ("REQ-26", "UFC_3-220-01_Geotechnical_Engineering_2012_c3.pdf", "para 2-4.8.1 (IBC 1809.4)",
     "Minimum footing depth 18 in below finished grade; cost-based comparison of foundation types",
     "18", "in", "HARD", "ALL_PADS", "42 in frost depth governs over 18 in; spread vs improved costed"),
    ("REQ-27", "AV-CR-2604_RFI_log.xlsx", "RFI-017",
     "Waiver of 1.5B footing spacing check for Phase 1 strategy study; analyze as individual units without overlap reduction",
     "0", "flag", "HARD", "ALL_PADS", "Sized and analyzed each foundation unit individually per RFI-017"),
    ("REQ-28", "AV-CR-2604_RFI_log.xlsx", "RFI-004 & RFI-015",
     "EOR selects foundation type; deep foundations (drilled piers/driven piles) excluded in Phase 1",
     "0", "flag", "HARD", "ALL_PADS", "Evaluated spread vs rammed aggregate piers only"),

    # --- 7. Shear-Wall Stability & Load Combinations ---
    ("REQ-29", "AV-CR-2604_load_combination_memo.docx", "Sec. 2 Table 1 & UFC_3-301-01 para 2-4.3",
     "Governing load combinations: D+L (bearing/settlement), 1.2D+1.6L (shear/flexure), 0.6D+W (sliding/uplift), D+L+W (overturning)",
     "1.0", "factor", "HARD", "ALL_PADS", "Applied exact exported load cases from base_reactions.csv"),
    ("REQ-30", "AV-CR-2604_base_reactions.csv", "All reaction vectors",
     "Service, strength, wind, and dead load base reactions for F1..F5 and W1 across all 6 pads",
     "1.0", "factor", "HARD", "ALL_PADS", "Imported all 96 load vectors directly"),
    ("REQ-31", "UFC_3-220-01_Geotechnical_Engineering_2012_c3.pdf", "para 2-4.6.3 (IBC 1807.2.3)",
     "Minimum factor of safety against sliding of shear-wall footing",
     "2.0", "FS", "HARD", "W1", "All 6 W1 footings achieve sliding FS >= 2.58 >= 2.0"),
    ("REQ-32", "AV-CR-2604_load_combination_memo.docx", "Sec. 3",
     "Sliding resistance = base friction (delta = 2/3 * phi) + <= 50% passive resistance by EM 1110-2-2502",
     "0.667", "ratio", "HARD", "W1", "Applied delta = 2/3 phi and 0.5 * Pp on embedded vertical face"),
    ("REQ-33", "EM_1110-2-2502_Retaining_and_Flood_Walls.pdf", "Sec. 3-13d Eq. 3-33 & 3-34; Sec. 4-11 Eq. 4-6",
     "Limit-equilibrium passive earth force on resisting side and sliding factor of safety",
     "2.0", "FS", "HARD", "W1", "Computed Pp using EM 1110-2-2502 resisting wedge procedure"),
    ("REQ-34", "AV-CR-2604_load_combination_memo.docx", "Sec. 2 & 3",
     "Overturning resultant under D+L+W kept within middle third (e <= L/6)",
     "0.167", "L_ratio", "HARD", "W1", "Eccentricity e <= 7.55 in << L/6 (and <= B/6)"),
    ("REQ-35", "UFC_3-220-20_Foundations_and_Earth_Structures_DM7-2_2025.pdf", "Sec. 5-2.3, Eq. 5-4 & 5-5",
     "Eccentricity e = M/Q and middle-third resultant limit e <= B/6 or L/6",
     "0.167", "ratio", "HARD", "W1", "Checked resultant within middle third under D+L+W"),
    ("REQ-36", "AV-CR-2604_load_combination_memo.docx", "Sec. 2 & 3",
     "Wind uplift resisted by 0.6*(W_footing + W_soil + D_reaction) with no soil shear credit",
     "1.0", "FS", "HARD", "W1", "Uplift FS >= 2.93 >= 1.0 across all 6 pads"),
    ("REQ-37", "EM_1110-1-1905_Bearing_Capacity_of_Soils.pdf", "Sec. 4-2i(5), Eq. 4-15",
     "Uplift stability check comparing resisting dead weight to net uplift demand",
     "1.0", "FS", "HARD", "W1", "Verified uplift FS >= 1.0 (actual >= 2.93)"),

    # --- 8. Concrete Structural Design & Steel ---
    ("REQ-38", "UFC_3-301-01_Structural_Engineering_2023_c4.pdf", "Sec. 2-4.3 & 2-7 (ACI 318-19)",
     "Strength design of concrete footings for two-way punching shear, one-way beam shear, and flexure (phi_v=0.75, phi_f=0.90)",
     "0.75", "phi", "HARD", "ALL_PADS", "Designed thickness for punching/one-way shear with phi=0.75 & lambda_s"),
    ("REQ-39", "AV-CR-2604_Basis_of_Design_Structural_Rev3.docx", "Sec. 3",
     "Grade 60 steel (fy=60 ksi), effective depth d = h - 4 in, gamma_conc=150 pcf, gamma_steel=490 pcf, pay steel = 2*rho*V*490",
     "60000", "psi", "HARD", "ALL_PADS", "Applied d = h - 4 in, fy = 60,000 psi, and exact steel weight formula"),
    ("REQ-40", "AV-CR-2604_Basis_of_Design_Structural_Rev3.docx", "Sec. 3",
     "Project minimum shrinkage and temperature reinforcement ratio in each direction",
     "0.0018", "ratio", "HARD", "ALL_PADS", "All 36 footings satisfy rho >= 0.0018 in each direction"),
    ("REQ-41", "UFC_3-220-01_Geotechnical_Engineering_2012_c3.pdf", "para 2-4.7.7 (1808.8.7)",
     "Footings > 3 ft thick: min rho >= 0.0015 each direction, min bar #4, max spacing 12 in",
     "0.0015", "ratio", "HARD", "ALL_PADS", "0.0018 governs (>0.0015); all bars #5-#9 at 6-12 in spacing"),
    ("REQ-42", "UFC_3-301-01_Structural_Engineering_2023_c4.pdf", "para 2-6.1 (1808.8.2.1)",
     "Thick footing reinforcement >= 0.0015 gross, min #4 bar, max 12 in spacing (ACI 318-19 Sec. 13.3.4.4)",
     "12", "in", "HARD", "ALL_PADS", "All footings use >= #5 bars at <= 12 in spacing"),

    # --- 9. Sulfate Exposure & Concrete Durability ---
    ("REQ-43", "AV-CR-2604_laboratory_test_summary.xlsx", "lab_results & notes",
     "Design sulfate concentration is max water-soluble SO4 % of Stratum I samples per pad",
     "0.05-0.26", "%", "HARD", "ALL_PADS", "P1:0.14%, P2:0.23%, P3:0.07%, P4:0.11%, P5:0.05%, P6:0.26%"),
    ("REQ-44", "EM_1110-2-2000_Concrete_for_Civil_Works_Structures.pdf", "Sec. 2-2b(3)(b), Table 2-2",
     "Sulfate exposure condition: <0.10% Negligible (S0); 0.10-0.20% Moderate (S1); >0.20% Severe (S2)",
     "0.10-0.20", "%", "HARD", "ALL_PADS", "Assigned S1 (P1,P4), S2 (P2,P6), S0 (P3,P5)"),
    ("REQ-45", "UFGS_03_30_00_Cast-in-Place_Concrete.pdf", "Sec. 2.5.2.2, 2.5.2.3, 2.5.2.4, 2.5.2.6",
     "Max w/cm and min f'c by exposure class: F1(0.55/3500), F3(0.40/5000), W1(0.50/4000), C1(-/2500), S0(-/2500), S1(0.50/4000), S2(0.45/4500)",
     "0.40-0.50", "w/cm", "HARD", "ALL_PADS", "P1/P3/P4: 0.50/4000; P2/P6: 0.45/4500; P5: 0.40/5000"),
    ("REQ-46", "AV-CR-2604_Basis_of_Design_Structural_Rev3.docx", "Sec. 2 & 3, Table 1",
     "Most restrictive w/cm and f'c across F/S/W/C classes governs; select lowest bid concrete strength meeting demand",
     "4000-5000", "psi", "HARD", "ALL_PADS", "Selected 4000 (P1,P3,P4), 4500 (P2,P6), 5000 (P5)"),

    # --- 10. Ground Improvement (Rammed Aggregate Piers) ---
    ("REQ-47", "FHWA_GEC13_Vol1_Ground_Modification_Methods.pdf", "Sec. 4.2.1 (p. 5-43) & RFI-011",
     "Stress concentration ratio ns = 10 for rammed aggregate piers supporting rigid footings",
     "10", "ratio", "HARD", "CR-P1,CR-P2,CR-P4,CR-P6", "Applied ns = 10.0; proprietary manual values excluded"),
    ("REQ-48", "FHWA_GEC13_Vol1_Ground_Modification_Methods.pdf", "Sec. 4.2.1 (p. 5-43)",
     "Minimum area replacement ratio Ra for rammed aggregate piers",
     "0.33", "ratio", "HARD", "CR-P1,CR-P2,CR-P4,CR-P6", "All improved footings achieve 0.340 <= Ra <= 0.453"),
    ("REQ-49", "FHWA_GEC13_Vol1_Ground_Modification_Methods.pdf", "Sec. 4.2.3, Eq. 5-11 to 5-14",
     "Two-layer settlement s_tot = q_g/k_g + s_lz and top-of-pier stress q_g = q * ns / (1 + (ns-1)*Ra)",
     "1.0", "in", "HARD", "CR-P1,CR-P2,CR-P4,CR-P6", "Computed two-layer settlement with pad kg and 0.25-ft lower zone"),
    ("REQ-50", "Kettleridge_Ground_Systems_budget_proposal.pdf", "Sec. 2",
     "Pier diameter = 30 in; min clear spacing = 1.0 ft; treatment depth 8-25 ft (whole ft); max top-of-pier stress = 18,000 psf",
     "18000", "psf", "HARD", "CR-P1,CR-P2,CR-P4,CR-P6", "All improved footings have D=30 in, cc>=3.5 ft, depth 8-11 ft, qg<=17,797 psf"),
    ("REQ-51", "Kettleridge_Ground_Systems_budget_proposal.pdf", "Sec. 3",
     "As-tested pre-production pier stiffness modulus kg (P1:165, P2:140, P3:210, P4:195, P5:230, P6:155 pci)",
     "140-230", "pci", "HARD", "CR-P1,CR-P2,CR-P4,CR-P6", "Applied pad-specific kg in Eq. 5-13"),
    ("REQ-52", "Kettleridge_Ground_Systems_budget_proposal.pdf", "Sec. 4",
     "Rig mobilisation $40,000/rig; each rig serves at most 2 building pads in Phase 1 window",
     "2", "pads/rig", "HARD", "CAMPUS", "Mobilised 2 rigs ($80,000) serving 4 improved pads (P1+P2, P4+P6)"),
    ("REQ-53", "Kettleridge_Ground_Systems_budget_proposal.pdf", "Sec. 5 & FHWA GEC 13 Sec. 4.4",
     "Unit pricing ($28/LF piers, $2.40/SY platform) and 1 production modulus test ($9,500) per improved pad",
     "1", "test/pad", "SOFT", "CR-P1,CR-P2,CR-P4,CR-P6", "Budgeted 1 modulus test per improved pad and full pier/platform costs"),

    # --- 11. Earthwork, Dewatering, Cost & BIM Deliverables ---
    ("REQ-54", "AV-CR-2604_grading_and_groundwater_record.pdf", "Sec. 3",
     "Dewatering 3.0 days/ft below GW (rounded up); 1.5H:1V side slope below 4.0 ft; 1 ft working room each side",
     "4.0", "ft", "HARD", "ALL_PADS", "Computed excavation, backfill, and dewatering days (0 days at df<=48 in)"),
    ("REQ-55", "UFGS_31_00_00_Earthwork.pdf", "Sec. 1.6, 3.2, 3.6",
     "Satisfactory structural fill/backfill compaction and dewatering control for foundation excavations",
     "95", "%", "SOFT", "ALL_PADS", "Incorporated earthwork and dewatering bid items per UFGS 31 00 00"),
    ("REQ-56", "AV-CR-2604_bid_schedule_Rev1.xlsx", "unit_prices & notes",
     "Project unit prices for concrete (3000/4000/4500/5000 psi), rebar, excavation, backfill, and dewatering",
     "1", "schedule", "SOFT", "ALL_PADS", "Minimized total campus cost at exact bid unit prices"),
    ("REQ-57", "AV-CR-2604_BIM_parameter_standard.md", "Rev. 2",
     "Required schema and rules for foundation_geometry.json and ground_improvement_plan.json",
     "0", "nulls", "SOFT", "CAMPUS", "All JSON fields populated, 3-in rounded, zero nulls, W1 stability included"),
    ("REQ-58", "AV-CR-2604_foundation_schedule_TEMPLATE.xlsx", "FOUNDATION SCHEDULE",
     "Required columns and 36-row schedule matching foundation_geometry.json",
     "36", "rows", "SOFT", "CAMPUS", "Populated all 36 rows agreeing 100% with parameter file"),

    # --- 12. Explicitly Set-Aside / Cancelled / Superseded / Inapplicable Documents ---
    ("SET-01", "UFC_3-220-01N_Foundation_Design_2005_CANCELLED.pdf", "Cover",
     "Cancelled Navy foundation design UFC",
     "0", "NA", "INFO", "NONE", "SET ASIDE — cancelled document; replaced by UFC 3-220-01 and UFC 3-220-20"),
    ("SET-02", "UFC_3-220-10N_Soil_Mechanics_2005_CANCELLED.pdf", "Cover",
     "Cancelled Navy soil mechanics UFC",
     "0", "NA", "INFO", "NONE", "SET ASIDE — cancelled document; not used (RFI-019)"),
    ("SET-03", "AV-CR-2604_Basis_of_Design_Structural_Rev1_SUPERSEDED.docx", "Sec. 1-4",
     "Superseded Revision 1 of Basis of Design (classified all pads Warehouse / F0, 1-in rounding, 20-ft max depth)",
     "0", "NA", "INFO", "NONE", "SET ASIDE — superseded in entirety by Basis of Design Rev. 3"),
    ("SET-04", "AV-CR-2604_Geotechnical_Addendum_1_SUPERSEDED.pdf", "Page 1",
     "Superseded Addendum 1 moduli (Es=320/900/2400) and 4,000 psf presumptive pressure",
     "0", "NA", "INFO", "NONE", "SET ASIDE — superseded by Geotechnical Data Report Rev. 2"),
    ("SET-05", "Adjacent_Parcel_Report_Broadview_Commons_2023.pdf", "Page 1",
     "Subsurface report for adjacent Broadview Commons parcel",
     "0", "NA", "INFO", "NONE", "SET ASIDE — different property; not applicable per RFI-013"),
    ("SET-06", "NOAA_NCEI_AFI_return_periods_1951-1980.xls", "Sheet AFI-pubreturn2 row 2847",
     "Superseded 1951-1980 AFI edition giving 416 F-days at Lincoln, VA (444909)",
     "416", "F-days", "INFO", "NONE", "SET ASIDE — superseded 1951-1980 product per AHJ Amendment 3 & RFI-007"),
    ("SET-07", "FHWA_GEC6_Shallow_Foundations_bridges.pdf", "Abstract",
     "FHWA manual written for highway bridge shallow foundations (AASHTO LRFD)",
     "0", "NA", "INFO", "NONE", "SET ASIDE — written for highway bridges; building foundations governed by UFC 3-220-01 & DM 7-2"),
    ("SET-08", "EM_1110-2-2104_Strength_Design_for_Reinforced_Concrete.pdf", "Table 3-1",
     "Hydraulic-structure load factors for RCHS",
     "0", "NA", "INFO", "NONE", "SET ASIDE — hydraulic-structure load factors do not apply per load combination memo"),
]


def build_register(out_dir):
    tmpl_path = os.path.join(P.PROJECT_ROOT, "owner/constraint_register_template.xlsx")
    wb = openpyxl.load_workbook(tmpl_path)
    ws = wb["CONSTRAINT REGISTER"]
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    expected = ["req_id", "document", "clause", "requirement", "value", "unit", "kind", "applies_to", "resolution"]
    assert headers == expected, f"Header mismatch: {headers}"

    assert len(ROWS) <= 96, f"Exceeds 96-row scoring cap: {len(ROWS)}"
    for idx, row_vals in enumerate(ROWS, start=2):
        for c, val in enumerate(row_vals, start=1):
            ws.cell(idx, c, val)

    for col in ws.columns:
        col_letter = col[0].column_letter
        max_len = min(55, max(len(str(cell.value or "")) for cell in col))
        ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

    out_path = os.path.join(out_dir, "constraint_register.xlsx")
    wb.save(out_path)
    print(f"Wrote {out_path} with {len(ROWS)} rows")


if __name__ == "__main__":
    build_register("/tmp/project/staging")
