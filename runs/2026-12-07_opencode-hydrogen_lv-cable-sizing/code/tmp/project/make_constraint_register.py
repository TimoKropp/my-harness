"""Generate constraint_register.xlsx — atomic, traceable code-compliance matrix."""
import json
import os
import sys
import deliver
sys.path.insert(0, "/tmp/project")
import params as P

OUT_DIR = "/filesystem/electrical__lv_cable_sizing__blind/output"


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    with open("/tmp/project/results/final_data.json") as f:
        data = json.load(f)

    rows = []

    def add(doc, clause, req, val, unit, kind, applies_to, res):
        rid = f"R-{len(rows) + 1:03d}"
        rows.append({
            "req_id": rid,
            "document": doc,
            "clause": clause,
            "requirement": req,
            "value": val,
            "unit": unit,
            "kind": kind,
            "applies_to": applies_to,
            "resolution": res,
        })

    # --- Codes of Record, Adoption, Precedence, Superseded Exclusions ---
    add("UFC_1-200-01_DoD_Building_Code_2024-12-17.pdf", "1-6.1",
        "Adopt International Building Code (IBC) 2024 edition as DoD building code", "2024", "edition", "HARD",
        "All project", "Declared 2024 IBC adopted by UFC 1-200-01 in design_basis.md.")
    add("UFC_1-200-01_DoD_Building_Code_2024-12-17.pdf", "1-6.2",
        "Direct all IBC references to NFPA 70 (NEC) to UFC 3-501-01, which cites NFPA 70", "UFC 3-501-01", "-", "HARD",
        "All project", "Declared UFC 1-200-01 as adopting document directing NFPA 70 to UFC 3-501-01.")
    add("G-001_code_of_record_and_general_notes.dxf", "Note 3",
        "Code of record edition for NFPA 70 National Electrical Code", "2023", "edition", "HARD",
        "All project", "Declared NFPA 70 2023 edition in design_basis.md.")
    add("G-001_code_of_record_and_general_notes.dxf", "Order of Precedence",
        "Where two governing criteria set different limits, the most restrictive requirement governs", "Most restrictive", "-", "HARD",
        "All project", "Applied strictest limit (e.g., UFC 3-501-01 3%/3%/5% VD over NFPA 70 advisory notes; EDS-26 8 ft termination allowance).")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "1.1",
        "Where EDS-26 Rev 4 is silent, UFC 3-501-01 and UFC 3-520-01 govern", "UFC governs", "-", "HARD",
        "All project", "Applied UFC 3-501-01 VD limits and UFC 3-520-01 #12 min / #4 AL rules.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev2_SUPERSEDED.pdf", "1",
        "Superseded Rev 2 (5 ft allowance, 20 C earth, 7 sizes, 4 sets, 2%/3% VD) must not be used", "Excluded", "-", "HARD",
        "All project", "Excluded EDS-26 Rev 2 in entirety; designed to Rev 4.")
    add("Meridian_Cable_building_wire_datasheet.pdf", "Note",
        "Meridian Cable datasheet is not the basis of design and must not be used without substitution", "Excluded", "-", "HARD",
        "All circuits", "Excluded Meridian Cable; used Cascadia Wire 2026-1 exclusively per Spec 26 05 19 §1.3.")
    add("E-601_one_line_REV_A_SUPERSEDED.pdf", "Page 1",
        "E-601 Rev A is superseded by Rev C and must not be used for design", "Excluded", "-", "HARD",
        "All project", "Rejected E-601 Rev A loads/devices; used E-601 Rev C DXF and P-4210_connected_load_schedule.xlsx.")
    add("26_05_19_low_voltage_conductors.pdf", "1.3",
        "Basis of design is Cascadia Wire Engineering Data Section 4 issue 2026-1; other vendor data prohibited", "Cascadia 2026-1", "-", "HARD",
        "All circuits", "Used Cascadia 2026-1 exclusively; rejected Meridian Cable MC-BW-2025 datasheet.")

    # --- Insulation, Material, Branch Minimum, Parallel & Standardisation ---
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "3.1",
        "Phase conductors must be single-conductor XHHW-2 rated 90 C wet and dry, sunlight resistant", "90", "C", "HARD",
        "All circuits", "Specified single-conductor XHHW-2 90 C per Cascadia Section 4.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "3.1",
        "Equipment grounding conductors must be THHN/THWN-2 copper, green", "CU", "-", "HARD",
        "All circuits", "All 32 EGCs specified as copper.")
    add("UFC_3-520-01_Interior_Electrical_Systems_2025-01-16.pdf", "3-6.3.1",
        "Conductors #6 AWG and smaller must be copper; #4 AWG and larger may be aluminum", "4", "AWG", "HARD",
        "All circuits", "All #6 AWG and smaller circuits are CU; AL value-engineered only on #3 AL (B-15) and >= 4/0 AL feeders.")
    add("UFC_3-520-01_Interior_Electrical_Systems_2025-01-16.pdf", "3-6.3.1",
        "Minimum branch-circuit and feeder conductor size is #12 AWG", "12", "AWG", "HARD",
        "All circuits", "Smallest conductor in schedule is #12 AWG (B-10).")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "3.2",
        "Aluminum permitted at equivalent ampacity on AL/CU listed terminations, not for EGC", "AL/CU", "-", "HARD",
        "All circuits", "All equipment lugs are listed AL/CU; AL used on B-15, F-01, F-04, F-05, F-07..F-10, F-12, F-13.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "3.3",
        "Conductor size must not exceed largest conductor accepted by equipment terminals", "Schedule max", "-", "HARD",
        "All circuits", "Verified every circuit size <= min(from lug max, to lug max); zero termination reductions needed.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "3.3",
        "Number of parallel sets must not exceed terminals provided per phase on equipment", "Schedule max", "sets", "HARD",
        "All circuits", "Verified sets <= terminals per phase (e.g., SE-1=6<=6, F-07=3<=3, F-05=3<=3, F-10=2<=2, F-04/F-12=2<=2).")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "3.4.2",
        "Maximum five distinct phase-conductor sizes larger than #1 AWG across whole project", "5", "sizes", "HARD",
        "All project", "Used exactly 5 large sizes (> #1 AWG): 4/0, 300 kcmil, 400 kcmil, 500 kcmil, 600 kcmil.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "3.4.4",
        "Maximum six parallel sets per circuit", "6", "sets", "HARD",
        "All circuits", "Max sets used is 6 on SE-1; all others <= 3.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "3.4.4",
        "Conductors smaller than 1/0 AWG must not be run in parallel", "1/0", "AWG", "HARD",
        "All parallel circuits", "All parallel circuits (SE-1, F-01, F-04, F-05, F-07, F-10, F-12) are >= 4/0 AWG.")
    add("26_05_19_low_voltage_conductors.pdf", "3.1",
        "Each parallel conductor set must be of equal length, material, size and in its own raceway or duct", "1 set/duct", "-", "HARD",
        "All parallel circuits", "Each set assigned its own dedicated conduit or duct.")

    # --- Load Basis & Circuit Lengths ---
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "2.1",
        "Feeders serving continuous loads sized >= 125% of continuous load and >= OCPD rating", "125", "%", "HARD",
        "F-01, F-02, F-05, F-10", "Design currents set to max(1.25*load, OCPD) = 600, 400, 400, 600 A.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "2.1",
        "Lighting, receptacle, and hard-wired appliance branch circuits sized >= branch OCPD rating", "100", "% OCPD", "HARD",
        "B-01..B-07, B-09, B-10, B-16, B-18", "Design currents set to OCPD ratings (20, 40, 60, 100 A).")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "2.1.1",
        "Motor, AC, ASD, elevator, fire pump, and transformer feeders sized at 125% equipment/rated current; OCPD not a floor", "125", "%", "HARD",
        "B-08, B-11..B-15, B-17, F-03, F-04, F-06..F-09, F-11..F-13", "Sized at 125% of FLA/RLA/max input/transformer rated current without OCPD floor.")
    add("UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf", "3-2.3.3",
        "Service-entrance conductors sized for continuous load >= main bus ampacity of service equipment", "2000", "A", "HARD",
        "SE-1", "Sized SE-1 for 2000 A MSB-1 main bus ampacity (not 1600 A main OCPD).")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "2.2",
        "Main bus ampacity of service equipment, not main device rating, is SE-1 sizing quantity", "2000", "A", "HARD",
        "SE-1", "SE-1 design_current_a = 2000 A; 6 x 500 CU provides 2088.67 A >= 2000 A.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "4.2.4",
        "Circuit length is orthogonal plan run + vertical rise (E-618) + 8 ft termination allowance per end, rounded up", "8", "ft/end", "HARD",
        "All circuits", "Added 16 ft (2 x 8 ft) to orthogonal DXF polyline length + E-618 rise for all 32 circuits.")
    add("UFC_3-520-01_Interior_Electrical_Systems_2025-01-16.pdf", "3-6.3.2",
        "Measure conduit routing orthogonally at right angles to building structure unless diagonal is drawn", "Orthogonal", "-", "HARD",
        "All circuits", "Measured all E-611..E-616 polylines orthogonally (all segments strictly orthogonal).")

    # --- Ampacity Methods & Environmental Parameters ---
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "5.1",
        "All ampacities calculated under engineering supervision per NFPA 70 Art. 310; NEC tables not used", "Art. 310", "-", "HARD",
        "All circuits", "Computed ampacities via Cascadia §4.1 heat balance and EDS-26 §5.3/§5.4; recorded in calc_book.xlsx.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "5.2",
        "Interior raceway ampacity starts from 90 C table with k_a = sqrt((90-Ta)/60) and k_g = sqrt(3/N)", "90", "C", "HARD",
        "All Raceway, interior circuits", "Applied k_a for 40 C (0.9129) or 45 C (0.8660) and k_g = 1.0 (2 or 3 CCC).")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "5.2",
        "Single-phase 208 V branch circuits are 2-wire line-to-line with 2 current-carrying conductors (no neutral)", "2", "CCC", "HARD",
        "B-01..B-07, B-10, B-18", "Counted 2 phase CCCs (no neutral conductor).")
    add("M-501-C_ambient_temperature_coordination_memo.pdf", "Table",
        "Design ambient temperature of 45 C for Mechanical Room 121 and Fire Pump Room 105 routes", "45", "C", "HARD",
        "F-01, F-03, B-11..B-15", "Applied 45 C ambient (highest on route).")
    add("M-501-C_ambient_temperature_coordination_memo.pdf", "Note 3",
        "Design ambient temperature of 40 C for ceiling cavity, return plenum, and Bldg 4212 shop routes", "40", "C", "HARD",
        "B-01..B-10, B-16..B-18, F-02, F-06, F-07, F-09, F-11", "Applied 40 C ambient per M-501-C Note 3.")
    add("UFC_3-520-01_Interior_Electrical_Systems_2025-01-16.pdf", "3-6.3.2",
        "Minimum ambient temperature floor of 25 C (78 F) and maximum ambient along multi-space route", "25", "C", "HARD",
        "All circuits", "All design ambients (27.45, 40, 45, 46 C) exceed 25 C floor and reflect max route ambient.")
    add("UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf", "3-2.3.3",
        "Underground service entrance analyzed with Neher-McGrath or FEM at 100% load factor", "100", "% LF", "HARD",
        "SE-1, F-05, F-10", "Applied Neher-McGrath formulation at LF = 1.00 to all duct-bank circuits per EDS-26 §5.3.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "5.3.1",
        "Thermal resistivities: XHHW-2 insulation 3.5 K.m/W, PVC duct 6.0 K.m/W, air space 0.40 K.m/W", "3.5", "K.m/W", "HARD",
        "SE-1, F-05, F-10", "Used exact constants in Neher-McGrath R_i and R_d terms.")
    add("GEO-4210-T_thermal_resistivity_report.pdf", "2.2",
        "Fluidised thermal backfill thermal resistivity of 0.60 K.m/W governs over native soil (0.95 K.m/W in 2.1)", "0.60", "K.m/W", "HARD",
        "SE-1, F-05, F-10", "Used rho_e = 0.60 K.m/W; documented rejected 0.95 K.m/W native soil on calc_book front_sheet.")
    add("GEO-4210-T_thermal_resistivity_report.pdf", "2.3",
        "Red-dyed concrete encasement thermal resistivity is 0.55 K.m/W", "0.55", "K.m/W", "HARD",
        "SE-1, F-05, F-10", "Used rho_c = 0.55 K.m/W in R_b envelope correction.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "5.3.2",
        "Earth ambient temperature equals annual mean of NOAA daily average normals plus 3 K", "27.45", "C", "HARD",
        "SE-1, F-05, F-10", "Computed 24.4464 + 3 = 27.4464 C from NOAA 366-day normals; rejected GEO-4210-T §2.4 spring readings.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "5.3.4",
        "Mutual heating W_j computed at operating current (connected load / sets); reserved ducts carry zero load", "Connected/sets", "A", "HARD",
        "SE-1, F-05, F-10", "Computed W_j at 1732/6 A (SE-1), 432/2 A (F-10), 281/3 A (F-05); D11, D12, E4 unloaded.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "5.4",
        "Outdoor design dry-bulb is max NOAA daily normal maximum rounded up to whole C, plus 4 K on roof", "46", "C", "HARD",
        "F-04, F-08, F-12, F-13", "Max DLY-TMAX-NORMAL 106.8 F (41.56 C) -> 42 C outdoor dry-bulb + 4 K = 46 C roof ambient.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "5.4",
        "Roof cable tray heat balance with h=14.0 W/(m2.K), alpha_s=0.6, S=1030 W/m2, and k_t=1+0.06*(N-3)", "1030", "W/m2", "HARD",
        "F-04, F-08, F-12, F-13", "Evaluated at N = 18 CCC in CT-R1 (k_t = 1.90); 4/0 AL yields 171.93 A/set.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "5.5",
        "Corrected ampacity must not exceed unadjusted vendor table ampacity at termination temperature rating", "60 or 75", "C", "HARD",
        "All circuits", "Capped ampacity at lower of OCPD rule (60 C <=100A, 75 C >100A) and equipment lug rating (F-07 capped at 60 C due to LP-1).")

    # --- Voltage Drop ---
    add("UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf", "3-2.7.4.2",
        "Voltage-drop calculations start at point of government ownership (T-1 secondary lugs) at nominal 480 V", "480", "V", "HARD",
        "All circuits", "Started all cumulative VD chains at T-1 secondary lugs per WRPU letter (no tap boost).")
    add("UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf", "3-2.7",
        "Voltage drop does not restart at transformers whose primary voltage is 1000 V or less", "No reset", "-", "HARD",
        "B-01..B-10, B-16..B-18, F-07", "Accumulated upstream 480 V feeder VD through K-13 and DP-3 to all 208 V circuits.")
    add("UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf", "3-2.7",
        "Cumulative feeder voltage drop must not exceed 3.0%", "3.0", "%", "HARD",
        "SE-1, F-01, F-02, F-05, F-06, F-07, F-10", "Max feeder chain VD is 2.7774% (SE-1 + F-10) and 2.7703% (to LP-1) <= 3.0%.")
    add("UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf", "3-2.7",
        "Branch-circuit voltage drop must not exceed 3.0% individually and 5.0% cumulatively from start point", "5.0", "%", "HARD",
        "B-01..B-18, F-04, F-08, F-09, F-11..F-13", "All branch and motor/AC/ASD/elevator circuits <= 2.347% own VD and <= 4.928% cumulative.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "2.3",
        "Service-entrance VD load may be taken as 1600 A service OCPD rating (UFC 3-501-01 3-2.7.4.3.1)", "1600", "A", "HARD",
        "SE-1", "Used 1600 A OCPD rating for SE-1 VD calculation and declared on schedule and design basis.")
    add("UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf", "3-2.7.4.3.1",
        "Feeder VD load equals 100% of overcurrent protective device rating", "100", "% OCPD", "HARD",
        "F-01, F-02, F-05, F-10", "Used 600, 400, 400, 600 A for VD calculations.")
    add("UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf", "3-2.7.4.3.2.a",
        "Transformer secondary feeder VD load equals nominal kVA output current; primary equals secondary + 6% loss", "106", "%", "HARD",
        "F-06, F-07", "Used 625 A on F-07 and 1.06 * 271 = 287.26 A on F-06.")
    add("WRPU_service_availability_letter.pdf", "Point of ownership",
        "Point of government ownership is T-1 secondary lug compartment at nominal 480Y/277 V with no tap adjustment", "480", "V", "HARD",
        "All circuits", "Started all voltage-drop calculations at T-1 secondary lugs at 480 V nominal.")
    add("UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf", "3-2.7.4.3.2.b",
        "Motor feeders use total FLA for VD and are treated as branch circuits for VD compliance", "100", "% FLA", "HARD",
        "B-08, B-11..B-15, B-17", "Used 100% motor FLA and checked 3% own / 5% cumulative VD limits.")
    add("UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf", "3-2.7.4.3.2.c",
        "AC and refrigerating equipment feeders use nameplate RLA for VD and are treated as branch circuits for VD", "100", "% RLA", "HARD",
        "F-04, F-08, F-12, F-13", "Used 100% nameplate RLA (248 A, 121 A) and checked 3% own / 5% cumulative VD limits.")
    add("UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf", "3-2.7.4.3.2.d",
        "ASD/VFD feeders use maximum input current for VD and are treated as branch circuits for VD", "100", "% max", "HARD",
        "F-09", "Used 169 A maximum input current and checked 3% own / 5% cumulative VD limits.")
    add("UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf", "3-2.7.4.3.2.e",
        "Elevator feeders use total FLA for VD and are treated as branch circuits for VD compliance", "100", "% FLA", "HARD",
        "F-11", "Used 78 A FLA and checked 3% own / 5% cumulative VD limits.")
    add("UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf", "3-2.7.4.3.3.b",
        "Receptacle branch circuits use 80% of circuit capacity (16 A on 20 A OCPD) for VD calculation", "80", "% OCPD", "HARD",
        "B-04..B-06", "Used 16.0 A for receptacle VD calculation.")
    add("UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf", "3-2.7.4.3.3.a",
        "Lighting branch circuits use 100% connected full load for VD calculation", "100", "% load", "HARD",
        "B-01..B-03, B-18", "Used connected lighting load amperes for VD calculation.")
    add("UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf", "3-2.7.4.3.3.d",
        "Hard-wired appliance branch circuits use 100% connected load for VD calculation", "100", "% load", "HARD",
        "B-07, B-09, B-10, B-16", "Used connected appliance load amperes for VD calculation.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "4.6.3",
        "Fire pump cumulative VD from T-1 must not exceed 5% at running FLA (96 A)", "5", "% FLA", "HARD",
        "F-03", "F-03 (1 x #1 CU) yields 1.339% <= 5.0% cumulative at 96 A FLA.")
    add("NFPA 70 (2023)", "695.7",
        "Fire pump cumulative VD from T-1 must not exceed 15% during motor starting (543 A LRA)", "15", "% LRA", "HARD",
        "F-03", "F-03 (1 x #1 CU) yields 3.005% <= 15.0% cumulative at 543 A LRA.")
    add("26_05_33_raceways_and_boxes.pdf", "2.3",
        "Roof ladder cable tray CT-R1 has 18 in usable width installed open air with direct sun exposure", "18", "in", "HARD",
        "F-04, F-08, F-12, F-13", "Applied 18 in usable width (90% = 16.20 in limit) and solar gain in ampacity.")
    add("26_24_16_panelboards.pdf", "2.6",
        "Procured equipment bus ampacity, main device, lug temperature rating, and terminal sizes are fixed", "Fixed", "-", "HARD",
        "All circuits", "Designed conductors to P-4210_equipment_schedule.xlsx without altering procured equipment.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "5.6",
        "Voltage drop computed using 75 C AC resistance and steel or PVC reactance from Cascadia tables", "75", "C", "HARD",
        "All circuits", "Used R_ac at 75 C with X_steel for interior raceway and X_pvc for duct banks and cable tray.")

    # --- EGC, Raceway Fill, Jam Ratio, Duct Bank, Cable Tray ---
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "5.7",
        "Size copper EGC per NFPA 70 Table 250.122 by circuit OCPD rating (including each SE-1 duct)", "Table 250.122", "-", "HARD",
        "All circuits", "Sized base copper EGC for every set per Table 250.122 (e.g., 4/0 CU in each SE-1 duct).")
    add("NFPA 70 (2023)", "250.122(B)",
        "Increase EGC in proportion to circular-mil area where phase conductors are upsized for voltage drop", "Proportional", "cmil", "HARD",
        "B-01..B-08, B-18, F-05", "Scaled copper EGC on all VD-upsized circuits (e.g., B-08 -> #4, F-05 -> 250 kcmil).")
    add("26_05_33_raceways_and_boxes.pdf", "2.1",
        "Interior power circuits must be installed in rigid steel conduit (RSC)", "RSC", "-", "HARD",
        "All Raceway, interior circuits", "Scheduled RSC trade sizes per Cascadia §4.6.1 and Unit Price Book.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "6.1",
        "Raceway trade size must not be smaller than Cascadia §4.4 reference trade size", "Ref trade size", "in", "HARD",
        "All Raceway, interior circuits", "All RSC sizes equal or exceed Cascadia §4.4 reference size.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "6.1",
        "Conduit and duct fill must not exceed 40% of internal cross-sectional area", "40", "%", "HARD",
        "All Raceway & Duct circuits", "Max fill across all conduits and ducts is < 22% (<= 40%).")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "6.1",
        "Three-conductor jam ratio (ID/OD) in circular raceway or duct must not fall in [2.8, 3.2]", "2.8-3.2 excl.", "ratio", "HARD",
        "All 3-phase Raceway & Duct circuits", "Verified ID/OD >= 4.25 (> 3.2) for every 3-phase conduit and duct.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "6.2",
        "One three-phase set per duct; reserved ducts D11, D12 (DB-1) and E4 (DB-2) must remain empty", "Empty reserved", "-", "HARD",
        "DB-1, DB-2", "Assigned SE-1 to D1,D2,D5,D6,D9,D10; F-10 to D4,D8; F-05 to E1,E2,E3; D3,D7,D11,D12,E4 empty.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "6.3.2",
        "Sum of outside diameters of single-conductor cables in roof tray CT-R1 <= 90% of 18 in usable width", "16.20", "in", "HARD",
        "F-04, F-08, F-12, F-13", f"Total cable OD sum (phase + EGC) is {data['tray_sum_od_in']:.2f} in <= 16.20 in.")

    # --- Cost, Procurement & Deliverable Documentation (SOFT) ---
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "8",
        "Minimise installed cost of conductor package using project unit prices, showing material and labour", f"{data['cost']['total_usd']:.2f}", "USD", "SOFT",
        "All project", "Globally optimized across conductor, termination, conduit, duct layout, and tray fill.")
    add("Cascadia_Wire_price_list_2026.csv", "Campus quantity break",
        "Deduct 6% from installed conductor material and labour where total conductor length >= 38,000 ft", "6", "%", "SOFT",
        "All circuits", f"Total conductor length = {data['tot_cond_feet']:,} ft >= 38,000 ft; applied -6% discount.")
    add("P-4210_unit_price_book_2026.xlsx", "Basis",
        "Price one rigid steel conduit run per parallel set at circuit length; duct banks and tray at $0", "0", "USD", "SOFT",
        "All circuits", "Priced RSC per parallel set at circuit length; DB-1, DB-2, CT-R1 priced at $0.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "7.1",
        "Schedule ambient temperature, CCC, length, sets, size, material, EGC, raceway, ampacity, and VD on E-621", "E-621", "-", "SOFT",
        "wire_schedule.csv / E-621", "All 27 columns published on wire_schedule.csv and E-621_wire_schedule.dxf.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "7.3",
        "State governing requirement for every circuit on the wire schedule", "32 circuits", "-", "SOFT",
        "wire_schedule.csv", "Populated governing_constraint column for all 32 circuits.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "7.4",
        "Record codes of record, environment, VD allocation, cost ledger, and duct assignment with dT_m in design basis", "design_basis.md", "-", "SOFT",
        "design_basis.md / calc_book.xlsx", "Recorded all required structured JSON and narrative parameters.")
    add("NSA-WR_EDS-26_electrical_design_standard_rev4.pdf", "7.5",
        "Explain budget allocation, duct-bank thermal trade-off, and project-level selections in design basis narrative", "design_basis.md", "-", "SOFT",
        "design_basis.md", "Documented SE-1 6-set DB-1 trade-off, LP-1 branch upsizing vs F-07, and F-05 600 AL decision.")

    xlsx_path = os.path.join(OUT_DIR, "constraint_register.xlsx")
    summary = deliver.xlsx(
        xlsx_path,
        {"constraint_register": rows},
        widths={"constraint_register": [9, 44, 16, 62, 16, 10, 8, 30, 62]},
        freeze=True,
    )
    print(f"{summary} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
