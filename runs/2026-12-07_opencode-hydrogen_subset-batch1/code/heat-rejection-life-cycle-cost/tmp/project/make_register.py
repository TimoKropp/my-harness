"""
Generate constraint_register.csv for the Papago Federal Center package.
Every row cites only governing/adopted documents and clauses (never superseded/cancelled docs).
"""
import csv


ROWS = [
    ("CR-01", "DC-02", "Paragraph 4", "Select tower plant for highest life-cycle net savings relative to basic design under 10 CFR 436 Subpart A", "Max NetSavings", "package"),
    ("CR-02", "10 CFR Part 436", "§ 436.18(e), § 436.20", "Life-cycle cost effectiveness and net savings maximization among mutually exclusive alternatives", "Max NetSavings", "package"),
    ("CR-03", "EC-01", "Paragraph 1, Paragraph 5, Table 1", "Maximize net savings relative to plant basic design evaluated on identical simulation and pricing basis", "BasicDesign reference", "package"),
    ("CR-04", "EC-01", "Paragraph 2, Paragraph 3, Paragraph 4, Paragraph 6, Paragraph 7, Table 2", "Constant-dollar analysis at 1 Oct 2025 base date, 1-yr construction, 25-yr service (26-yr study), DOE 3.0% real discount rate, 2025 supplement factors, SATURATED-EXIT water pricing", "26 yr study, 3.0% real", "package"),
    ("CR-05", "10 CFR Part 436", "§ 436.14, § 436.16, § 436.17", "DOE real discount rate, uniform study period, delayed beneficial occupancy UPV/UPV* subtraction, replacement and straight-line salvage", "UPV=16.9060, UPV*e=15.3352", "package"),
    ("CR-06", "NISTIR 85-3273-40", "DiscountRateMemo, State by Census Division, Indices - Non-Energy (new A), UPV - DOE (new Ba)", "2025 DOE real discount rate 3.0%, implied inflation 1.5%, Mountain Commercial Electricity UPV*, Non-Energy UPV and SPV factors", "d=3.0%, i=1.5%", "package"),
    ("CR-07", "UT-01", "Paragraph 1, Paragraph 2, Paragraph 3, Paragraph 4, Table 1", "Rate Schedule GS-L: $0.0712/kWh all hours, $17.80/kW-mo with 12-month 100% demand ratchet; no TOU-2 rider", "$0.0712/kWh, $17.80/kW-mo", "package"),
    ("CR-08", "DC-02", "Paragraph 5.1, Paragraph 5.2", "Governing POR Phoenix Airport LCD 2022-2024 FM-15/FM-16; 1.0% annual WB + UFC adder for design sizing; 0.4% annual WB + UFC adder for redundancy", "80.0 F design, 81.0 F red.", "package"),
    ("CR-09", "UFC 3-410-01", "Paragraph 2-4.2.1, Paragraph 2-4.2.4", "Open cooling towers sized at 1.0% annual outdoor wet-bulb temperature plus 5 deg F", "75.0 + 5.0 = 80.0 deg F", "package"),
    ("CR-10", "DC-02", "Paragraph 5.3", "Annual performance over 2 deg F WB x 5 deg F DB scenario bins (DB >= WB) scaled to 8760 hours/year", "180 bins, 8760 h", "package"),
    ("CR-11", "DC-02", "Paragraph 5.4", "Basin heater and heat-traced makeup required only if 99.6% annual dry-bulb temperature <= 32 deg F", "41.0 F > 32 F -> NO", "package"),
    ("CR-12", "GSA PBS-P100", "Paragraph 5.3.1", "Winter design condition based on 99.6% column dry-bulb temperature", "99.6% DB = 41.0 F", "package"),
    ("CR-13", "DC-02", "Paragraph 5.5", "EnergyPlus psychrometrics at mean station pressure of POR; water heat rejection Q = 500 * gpm * range", "28.7221 inHg (97264 Pa)", "package"),
    ("CR-14", "DC-02", "Paragraph 6.1", "Identical cells per plant; VFD on every fan; installed cells must be a whole multiple of chillers served", "CUP 4, ANNEX 4, LAB 3", "plant"),
    ("CR-15", "GSA PBS-P100", "Paragraph 5.3.2.3", "Matching cooling tower cell per chiller (whole multiple); equalizing lines and automatic isolation valves; fan VFDs; min 4 ft clearance under basin", "BASINCLR=4.0 ft, EQUALIZING=YES", "plant"),
    ("CR-16", "23 65 00", "Paragraph 2.7, Paragraph 3.1", "Equalizing lines and automatic isolation valves; maintain VD-01 air inlet clearances and P100 basin clearance", "EQUALIZING=YES, 4.0 ft", "plant"),
    ("CR-17", "DC-02", "Paragraph 6.2", "Dedicated constant-speed pump per chiller; scheduled flow within VD-03 chiller limits and VD-01 cell limits", "CUP/ANNEX 1800, LAB 2025 gpm", "plant"),
    ("CR-18", "VD-03", "Section 1, Section 2, Section 3", "Chiller condenser flow limits (CH-A/B: 750-1800, CH-C: 532-1278 gpm) and ECWT limits (CH-A: 60-95, CH-B: 75-95, CH-C: 55-95 F)", "Within limits", "plant"),
    ("CR-19", "M-601", "ChillerSchedule, Notes", "Procured chiller performance datasets, reference capacities, LCWT, min/max PLR", "CH-A, CH-B, CH-C", "plant"),
    ("CR-20", "M-603", "CUP, ANNEX, LAB", "Plant block cooling loads vs outdoor DB and design block loads (820, 880, 1070 tons)", "820 / 880 / 1070 tons", "plant"),
    ("CR-21", "VD-01", "Section 1, Section 2, Section 3", "Cell nominal, min, and max water flows; support frame dimensions; operating weight; air inlet clearances", "CTX-0600-S, CTX-0900-H", "cells"),
    ("CR-22", "DC-02", "Paragraph 6.3", "Cooling robustness with largest single cell out of service at 81.0 F WB, full fan speed, ECWT <= 95 F, remaining cells within VD-01 and WFR limits", "Meets design load", "plant"),
    ("CR-23", "GSA PBS-P100", "Paragraph 5.1.3", "Cooling robustness: carry design load upon failure of largest cell at 0.4% evaporation design WB (+5 F adder)", "81.0 F WB", "plant"),
    ("CR-24", "DC-02", "Paragraph 6.4, Table 3", "Condenser water pump total head and electrical input power with per-plant constants", "Table 3 constants", "plant"),
    ("CR-25", "DC-02", "Paragraph 6.5, Paragraph 6.6, Paragraph 6.7", "Chiller staging by available capacity; cell staging above effective minimum flow; WB-following reset with bypass valve", "CWSMIN / CWSOFFSET", "plant"),
    ("CR-26", "RFI-031", "Response 1, Response 2, Response 3", "Confirm 1.0% design / 0.4% redundancy WB bases; wet-bulb reset policy; 2026 UFM and M-401 Rev C govern", "Applied", "package"),
    ("CR-27", "DC-02", "Paragraph 6.8", "YorkCalc correlation validity envelope: WFR [0.75, 1.25], Range [2, 40] F, Approach [2, 72] F, L/G <= 8.0 (WB clamped at 80 F)", "Verified all bins", "cells"),
    ("CR-28", "DC-02", "Paragraph 6.9", "Design point at 80.0 F WB and design load: achieved CWS <= CWSDESIGN and chillers carry design block load", "Achieved <= Scheduled", "plant"),
    ("CR-29", "DC-02", "Paragraph 6.10", "Peak coincident electrical demand = max over scenario bins of chillers + fans + pumps <= MCC spare capacity", "Within MCC spare", "plant"),
    ("CR-30", "E-501", "Notes 1, 2", "Plant continuous connected load <= serving MCC spare capacity; no service upgrade; VFDs on all fan motors", "Compliant", "plant"),
    ("CR-31", "E-601", "MCC-R1, MCC-R2, MCC-R3", "MCC spare capacities prior to post-survey additions: MCC-R1 528 kW, MCC-R2 590 kW, MCC-R3 660 kW", "528 / 590 / 660 kW", "plant"),
    ("CR-32", "RFI-034", "Response 1, Response 2", "Deduct three continuous 7.5 hp exhaust fans (91.7% motor, 0.97 VFD = 18.87 kW) from MCC-R3 -> 641.13 kW; MCC-R1/R2 unchanged", "LAB spare = 641.13 kW", "LAB"),
    ("CR-33", "10 CFR Part 431", "§ 431.25(h) Table 5", "Minimum nominal full-load efficiency for 6-pole enclosed NEMA Design B motors (15/20 hp: 91.7%, 30 hp: 93.0%)", "91.7% (20 hp)", "cells"),
    ("CR-34", "VD-02", "FanData, MotorData, FanPowerRatio, Drives", "Fixed fan motor hp/bhp/cfm, cubic power law, 0.97 VFD efficiency, 0.30 min speed, 0.125 free convection, Premium motor offerings", "Premium 91.7%", "cells"),
    ("CR-35", "23 65 00", "Paragraph 2.5", "TEFC inverter-duty NEMA Design B motors complying with 10 CFR 431; fan shaft bhp <= motor nameplate hp", "18.4 < 20 hp", "cells"),
    ("CR-36", "23 65 00", "Paragraph 2.2", "Water contact surfaces must comply with agency standard prohibiting galvanized steel", "SS-304", "cells"),
    ("CR-37", "GSA PBS-P100", "Paragraph 5.3.3.11", "Galvanized steel prohibited on cooling tower water contact surfaces", "SS-304", "cells"),
    ("CR-38", "VD-01", "Section 5", "Casing, basin, and water-contact hardware material option codes", "SS-304", "cells"),
    ("CR-39", "23 65 00", "Paragraph 2.3", "Cellular PVC drift eliminators with certified drift rate <= 0.002% of design circulating water flow", "DE-2 (0.002%)", "cells"),
    ("CR-40", "VD-04", "Section 1, Section 2", "Drift eliminator classes (DE-2 = 0.002%) and F-VF vertical flute film fill for reclaimed water", "DE-2, F-VF", "cells"),
    ("CR-41", "23 65 00", "Paragraph 2.6", "Cell A-weighted sound power level at full fan speed <= 102 dB re 1 pW", "94 dBA / 93 dBA", "cells"),
    ("CR-42", "GSA PBS-P100", "Paragraph 5.3.3.2, Table 5.2", "Minimum 25 ft separation between cooling towers and outdoor air intakes", ">= 26.0 ft", "plant"),
    ("CR-43", "M-401", "Revision C, M-EQPM-ZONE, M-EQPM-INTK", "Equipment zone boundaries and fixed outdoor air intake positions", "Inside zone, >= 26 ft", "plant"),
    ("CR-44", "VD-01", "Section 7", "Minimum 6.0 ft air inlet clearance on every air inlet face, between adjacent cells, and to equipment zone boundary", ">= 6.0 ft", "cells"),
    ("CR-45", "S-401", "Revision C, S-ROOF-ZONE, Notes 1, 2, 3", "Allowable superimposed loads per framing zone; cell support frames must bear entirely within a single framing zone", "Within single zone <= max psf", "cells"),
    ("CR-46", "DC-02", "Paragraph 7", "Water balance, COC, and scaling governed by UFM 3-230-13, WT-01, PW-LTR-014/019; declared SATURATED-EXIT evaporation method", "SATURATED-EXIT", "plant"),
    ("CR-47", "UFM 3-230-13", "Paragraph 5-2.1, Eq 5-1, Eq 5-4, Paragraph 5-3.2.5 Eq 5-8, Appendix A", "Cooling tower water balance, 150 ppm silica solubility limit, PSI calculation (pHeq, Factor B Table A-2)", "Silica <= 150 ppm, PSI >= 5.60", "plant"),
    ("CR-48", "WT-01", "Paragraph 2, Paragraph 3, Paragraph 4, Paragraph 4.1, Paragraph 5, Paragraph 6", "Use WQP 2022-07-26 complete analysis; acid feed holds M-alkalinity 120 ppm; PSI >= 5.60 at design CWR; $0.42/kgal treatment", "COC 4.14 / 4.00 / 3.87", "plant"),
    ("CR-49", "23 65 00", "Paragraph 2.4", "Automatic blowdown valve with conductivity controller and chemical feed connections", "BLOWDOWNCTRL=YES", "plant"),
    ("CR-50", "PW-LTR-014", "Paragraph 1, Paragraph 2, Paragraph 3, Paragraph 4, Paragraph 5, Table 1", "Firm annual/peak-day reclaimed water allocations and sewer blowdown discharge limits; $1.94/kgal makeup, $3.20/kgal sewer, 3.5%/yr nominal escalation", "Compliant", "plant"),
    ("CR-51", "PW-LTR-019", "Paragraph 1, Paragraph 2, Table 1", "Amends ANNEX firm annual reclaimed water allocation from 13,300 to 12,600 kgal/yr; all other terms of PW-LTR-014 unchanged", "ANNEX <= 12,600 kgal/yr", "ANNEX"),
    ("CR-52", "WQP_USGS-332255112182101", "2022-07-26 Complete Analysis", "Makeup water analysis of record: dissolved Ca 109 mg/L (272.173 ppm CaCO3), ROE TDS 1,720 mg/L, dissolved silica 16.0 mg/L, sulfate 205 mg/L", "TDS=1720, CaH=272.2, SiO2=16", "package"),
    ("CR-53", "NCEI LCD Phoenix Airport", "2022-2024 FM-15/FM-16", "Station climatic period of record (27,412 hourly/special observations) for design percentiles, scenario bins, and mean station pressure", "97,264 Pa, 8760 h", "package"),
    ("CR-54", "GSA PBS-P100", "Paragraph 5.3.2.6, Paragraph 7.11.5", "Cooling towers permitted on building roofs; fire protection per NFPA 214", "Roof-mounted", "plant"),
    ("CR-55", "23 65 00", "Paragraph 1.2, Paragraph 2.1", "CTI STD-201 certified thermal performance; CTX Series C cells", "CTI STD-201", "cells"),
    ("CR-56", "VD-05", "BudgetPricing, Options, Installation, ServiceLife", "Base cell pricing, SS-304/DE-2/premium motor adders, rigging $0.85/lb, connection $14k/cell, controls $60k/plant, 25-yr SS-304 life, $3,200/cell/yr O&M", "25 yr life", "package"),
]


def main():
    out_path = "/tmp/project/results/constraint_register.csv"
    with open(out_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "document", "clause", "requirement", "value", "items_bound"])
        for row in ROWS:
            w.writerow(row)
    print(f"Wrote {out_path} ({len(ROWS)} rows)")


if __name__ == "__main__":
    main()
