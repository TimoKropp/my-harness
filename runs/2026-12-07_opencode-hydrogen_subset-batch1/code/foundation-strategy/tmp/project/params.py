"""
Master parameters for Cattail Run Data Campus Phase 1 Foundation Strategy (AV-CR-2604).
Every value cites its authoritative source document, section, table, or equation.
"""
import csv
import math
import os
import openpyxl

PROJECT_ROOT = "/filesystem/dc_structural__foundation_strategy__blind/project"

# ==============================================================================
# 1. FROST & CLIMATE PARAMETERS
# ==============================================================================
# Source: Loudoun_County_AHJ_amendment_letter_LC-BD-26-0774.pdf, Amendment 3 (2026-08-14);
#         AV-CR-2604_RFI_log.xlsx, RFI-007.
AFI_STATION_ID = "USC00444909"
AFI_STATION_NAME = "LINCOLN, VA"
# Source: NOAA_NCEI_AFI_1981-2010_rtp_tavg_afzndx.txt, row USC00444909, last column (100-yr RP)
AFI_100YR_F_DAYS = 556
AFI_PRODUCT_PERIOD = "1981-2010"
# Source: NOAA_NCEI_AFI_return_periods_1951-1980.xls, sheet AFI-pubreturn2, row 2847 (SUPERSEDED)
SUPERSEDED_AFI_100YR_F_DAYS = 416
SUPERSEDED_PRODUCT_PERIOD = "1951-1980"
# Source: Loudoun_County_AHJ_amendment_letter_LC-BD-26-0774.pdf, Amendment 3 (> 500 F-days -> 42 in)
FROST_DEPTH_IN = 42
FROST_DEPTH_FT = FROST_DEPTH_IN / 12.0  # 3.5 ft

# ==============================================================================
# 2. DIMENSIONING, GEOMETRIC & CODE LIMITS
# ==============================================================================
# Source: AV-CR-2604_Basis_of_Design_Structural_Rev3.docx, Sec. 4
DIM_INCREMENT_IN = 3
MAX_BEARING_DEPTH_FT = 15.0
MAX_BEARING_DEPTH_IN = 180
MIN_FOOTING_THICKNESS_IN = 12
# Source: UFC_3-220-01_Geotechnical_Engineering_2012_c3.pdf, para 2-4.7.1 (1808.2) & 2-4.8.1 (1809.4)
MIN_COL_FOOTING_WIDTH_IN = 24
WALL_THICKNESS_IN = 12  # Source: AV-CR-2604_column_grid.dxf
# Continuous wall footing min width = max(18 in, wall_t + 8 in = 20 in) -> 21 in on 3-in grid
MIN_WALL_FOOTING_WIDTH_RAW_IN = max(18, WALL_THICKNESS_IN + 8)  # 20 in
MIN_WALL_FOOTING_WIDTH_IN = 21  # rounded up to nearest 3 in
WALL_LENGTH_FT = 24.0
WALL_LENGTH_IN = 288  # Source: AV-CR-2604_column_grid.dxf & base_reactions.csv
MIN_FOOTING_DEPTH_UFC_IN = 18  # UFC 3-220-01 para 2-4.8.1 (governed by 42 in frost depth)

# Source: UFC_3-220-01_Geotechnical_Engineering_2012_c3.pdf, para 2-4.7.1 (1808.2)
MAX_TOTAL_SETTLEMENT_IN = 1.0  # 25.4 mm
MAX_ANGULAR_DISTORTION = 1.0 / 500.0  # 0.002 rad

# Source: UFC_3-220-01_Geotechnical_Engineering_2012_c3.pdf, para 2-4.6.3 (1807.2.3)
MIN_SLIDING_FS = 2.0
# Source: AV-CR-2604_load_combination_memo.docx, Sec. 2 & 3 (D+L+W resultant in middle third)
MAX_ECCENTRICITY_RATIO = 1.0 / 6.0
# Source: AV-CR-2604_load_combination_memo.docx, Sec. 3 & EM_1110-1-1905 Eq. 4-15
MIN_UPLIFT_FS = 1.0  # 0.6*(Wf + Ws + D) / |UPLIFT_W| >= 1.0 (note ASCE 7 0.6D already factored)

# ==============================================================================
# 3. CONCRETE, REINFORCEMENT & MATERIAL PARAMETERS
# ==============================================================================
# Source: AV-CR-2604_Basis_of_Design_Structural_Rev3.docx, Sec. 3
FY_PSI = 60000.0
MIN_RHO_PROJECT = 0.0018  # shrinkage & temp in each direction
# Source: UFC_3-220-01 para 2-4.7.7 (1808.8.7) & UFC_3-301-01 para 2-6.1 (1808.8.2.1)
MIN_RHO_THICK_3FT = 0.0015  # for footings > 3 ft (36 in) thick; 0.0018 > 0.0015 governs
MIN_BAR_SIZE = 4  # #4 min
MAX_BAR_SPACING_IN = 12  # 12 in max
# Source: AV-CR-2604_Basis_of_Design_Structural_Rev3.docx, Sec. 3
EFFECTIVE_DEPTH_DEDUCTION_IN = 4.0  # d = thickness_in - 4 in (3 in cover + 1 db)
GAMMA_CONCRETE_PCF = 150.0
GAMMA_STEEL_PCF = 490.0
GAMMA_WATER_PCF = 62.4  # Source: AV-CR-2604_Geotechnical_Data_Report_Rev2.pdf, Sec. 2

# Bar areas (in^2) per ASTM A615
BAR_AREAS_IN2 = {
    4: 0.20,
    5: 0.31,
    6: 0.44,
    7: 0.60,
    8: 0.79,
    9: 1.00,
    10: 1.27,
    11: 1.56,
}

# ACI 318-19 strength reduction factors (UFC 3-301-01 adopts ACI 318-19)
PHI_FLEXURE = 0.90
PHI_SHEAR = 0.75

# Source: UFGS_03_30_00_Cast-in-Place_Concrete.pdf, Sec. 2.5.2.2, 2.5.2.3, 2.5.2.4, 2.5.2.6
EXPOSURE_CLASS_LIMITS = {
    "F0": (None, 2500),
    "F1": (0.55, 3500),
    "F2": (0.45, 4500),
    "F3": (0.40, 5000),  # reinforced concrete (plain is 0.45 / 4500)
    "W0": (None, 2500),
    "W1": (0.50, 4000),
    "W2": (0.50, 4000),
    "C0": (None, 2500),
    "C1": (None, 2500),
    "C2": (0.40, 5000),
    "S0": (None, 2500),
    "S1": (0.50, 4000),
    "S2": (0.45, 4500),
    "S3": (0.45, 4500),
}

# ==============================================================================
# 4. PAD METADATA, OCCUPANCY, EXPOSURE, GROUNDWATER, GEOTECH PROPERTIES
# ==============================================================================
# Source: AV-CR-2604_Basis_of_Design_Structural_Rev3.docx, Sec. 2, Table 1
# Source: UFC_3-220-01_Geotechnical_Engineering_2012_c3.pdf, Table 2-3 (FS)
PADS = ["CR-P1", "CR-P2", "CR-P3", "CR-P4", "CR-P5", "CR-P6"]

PAD_BUILDINGS = {
    "CR-P1": "Data Hall 1",
    "CR-P2": "Data Hall 2",
    "CR-P3": "Electrical Yard Building",
    "CR-P4": "Administration and Operations Building",
    "CR-P5": "Logistics and Spares Warehouse",
    "CR-P6": "Data Hall 3",
}

PAD_OCCUPANCY = {
    "CR-P1": "Light Industrial, Public",
    "CR-P2": "Light Industrial, Public",
    "CR-P3": "Light Industrial, Public",
    "CR-P4": "Apartments, Office",
    "CR-P5": "Warehouse",
    "CR-P6": "Light Industrial, Public",
}

PAD_FS_BEARING = {
    "CR-P1": 3.5,  # UFC 3-220-01 Table 2-3: Light Industrial, Public
    "CR-P2": 3.5,
    "CR-P3": 3.5,
    "CR-P4": 3.0,  # UFC 3-220-01 Table 2-3: Apartments, Office
    "CR-P5": 2.5,  # UFC 3-220-01 Table 2-3: Warehouse (2.5*)
    "CR-P6": 3.5,
}

PAD_BASE_EXPOSURES = {
    "CR-P1": ("F1", "W1", "C1"),
    "CR-P2": ("F1", "W1", "C1"),
    "CR-P3": ("F1", "W1", "C1"),
    "CR-P4": ("F1", "W1", "C1"),
    "CR-P5": ("F3", "W1", "C1"),
    "CR-P6": ("F1", "W1", "C1"),
}

# Source: AV-CR-2604_grading_and_groundwater_record.pdf, Sec. 2 & 3
PAD_GW_DEPTH_FT = {
    "CR-P1": 8.0,
    "CR-P2": 9.0,
    "CR-P3": 19.0,
    "CR-P4": 8.0,
    "CR-P5": 21.0,
    "CR-P6": 8.5,
}
DEWATERING_DAYS_PER_FT = 3.0  # rounded up
OPEN_CUT_SLOPE_THRESHOLD_FT = 4.0
OPEN_CUT_SLOPE_H_PER_V = 1.5
EXCAVATION_WORKING_ROOM_FT = 1.0  # per side

# Source: AV-CR-2604_Geotechnical_Data_Report_Rev2.pdf, Sec. 2
STRATA_PROPS = {
    "I":   {"gamma_pcf": 118.0, "phi_deg": 26.0, "c_ksf": 0.25},
    "II":  {"gamma_pcf": 126.0, "phi_deg": 33.0, "c_ksf": 0.00},
    "III": {"gamma_pcf": 132.0, "phi_deg": 38.0, "c_ksf": 0.00},
}

ES_BY_PAD_KSF = {
    "CR-P1": {"I": 110.0, "II": 1500.0, "III": 3500.0},
    "CR-P2": {"I":  85.0, "II": 1400.0, "III": 3400.0},
    "CR-P3": {"I": 210.0, "II": 1700.0, "III": 3700.0},
    "CR-P4": {"I": 130.0, "II": 1600.0, "III": 3600.0},
    "CR-P5": {"I": 250.0, "II": 1800.0, "III": 3800.0},
    "CR-P6": {"I":  95.0, "II": 1450.0, "III": 3450.0},
}

# Source: AV-CR-2604_Geotechnical_Data_Report_Rev2.pdf, Sec. 3 & 4
# (z_I_A at sta 0.0, z_I_B at sta 77.0, thickness_II)
PAD_STRATIGRAPHY = {
    "CR-P1": (6.0, 12.5, 14.0),
    "CR-P2": (13.5, 9.0, 12.0),
    "CR-P3": (5.5, 7.0, 16.0),
    "CR-P4": (6.0, 9.5, 15.0),
    "CR-P5": (4.5, 5.5, 18.0),
    "CR-P6": (14.0, 6.5, 13.0),
}
BORING_A_STA_FT = 0.0
BORING_B_STA_FT = 77.0

# Source: AV-CR-2604_column_grid.dxf & AV-CR-2604_base_reactions.csv
FOUNDATION_TAGS = ["F1", "F2", "F3", "F4", "F5", "W1"]
FOUNDATION_STATIONS_FT = {
    "F1": 0.0,
    "F2": 24.0,
    "F3": 44.0,
    "F4": 60.0,
    "F5": 72.0,
    "W1": 77.0,
}
COL_DIM_IN = {
    "F1": 24,
    "F2": 26,
    "F3": 28,
    "F4": 26,
    "F5": 22,
}

# ==============================================================================
# 5. GROUND IMPROVEMENT (RAMMED AGGREGATE PIERS)
# ==============================================================================
# Source: FHWA_GEC13_Vol1_Ground_Modification_Methods.pdf, Sec. 4.2.1 (p. 5-43) & RFI-011
RAP_STRESS_RATIO_NS = 10.0
RAP_MIN_REPLACEMENT_RATIO = 0.33  # HITEC (Collin 2007) via GEC 13 Sec. 4.2.1
# Source: Kettleridge_Ground_Systems_budget_proposal.pdf (KGS-26-0917, 2026-08-14)
RAP_PIER_DIAMETER_IN = 30
RAP_PIER_DIAMETER_FT = 30.0 / 12.0  # 2.5 ft
RAP_PIER_AREA_SF = math.pi * (RAP_PIER_DIAMETER_FT / 2.0) ** 2  # 4.9087385 sf
RAP_MIN_CLEAR_SPACING_FT = 1.0
RAP_MIN_CC_SPACING_FT = RAP_PIER_DIAMETER_FT + RAP_MIN_CLEAR_SPACING_FT  # 3.5 ft
RAP_MIN_DEPTH_FT = 8
RAP_MAX_DEPTH_FT = 25
RAP_MAX_TOP_STRESS_PSF = 18000.0
RAP_MOB_PER_RIG_USD = 40000.0
RAP_MAX_PADS_PER_RIG = 2
RAP_PRICE_PER_LF_USD = 28.00
RAP_PLATFORM_PRICE_PER_SY_USD = 2.40
RAP_MODULUS_TEST_PRICE_USD = 9500.0  # 1 per improved pad

RAP_STIFFNESS_MODULUS_PCI = {
    "CR-P1": 165.0,
    "CR-P2": 140.0,
    "CR-P3": 210.0,
    "CR-P4": 195.0,
    "CR-P5": 230.0,
    "CR-P6": 155.0,
}

# Settlement discretization per RFI-019
SETTLEMENT_DZ_FT = 0.25
SETTLEMENT_MIN_DEPTH_FT = 40.0
SETTLEMENT_B_FACTOR = 4.0

# ==============================================================================
# 6. BID SCHEDULE & LAB DATA LOADERS
# ==============================================================================
def load_bid_prices():
    """Load unit prices from AV-CR-2604_bid_schedule_Rev1.xlsx."""
    wb = openpyxl.load_workbook(
        os.path.join(PROJECT_ROOT, "cost/AV-CR-2604_bid_schedule_Rev1.xlsx"),
        data_only=True,
    )
    ws = wb["unit_prices"]
    prices = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[0]:
            prices[str(row[0]).strip()] = float(row[3])
    return prices


BID_PRICES = load_bid_prices()
CONCRETE_OPTIONS_PSI = [3000, 4000, 4500, 5000]
CONCRETE_PRICE_PER_CY = {
    3000: BID_PRICES["03-30-3000"],
    4000: BID_PRICES["03-30-4000"],
    4500: BID_PRICES["03-30-4500"],
    5000: BID_PRICES["03-30-5000"],
}
REBAR_PRICE_PER_LB = BID_PRICES["03-20-01"]
EXCAVATION_PRICE_PER_CY = BID_PRICES["31-23-16"]
BACKFILL_PRICE_PER_CY = BID_PRICES["31-23-23"]
DEWATERING_PRICE_PER_DAY = BID_PRICES["31-23-19"]


def load_sulfate_data():
    """Load max Stratum I water-soluble sulfate % per pad from lab summary xlsx.
    Source: AV-CR-2604_laboratory_test_summary.xlsx & EM 1110-2-2000 Table 2-2.
    """
    wb = openpyxl.load_workbook(
        os.path.join(PROJECT_ROOT, "geotech/lab/AV-CR-2604_laboratory_test_summary.xlsx"),
        data_only=True,
    )
    ws = wb["lab_results"]
    max_so4 = {p: 0.0 for p in PADS}
    for row in ws.iter_rows(min_row=2, values_only=True):
        pad, boring, depth, uscs, ll, pi, p200, moist, uw, so4, method = row
        if pad in max_so4 and so4 is not None and so4 != "":
            max_so4[pad] = max(max_so4[pad], float(so4))
    return max_so4


PAD_SULFATE_PCT = load_sulfate_data()


def get_sulfate_class(pct):
    """EM 1110-2-2000 Table 2-2 & UFGS 03 30 00 Sec. 2.5.2.4."""
    if pct < 0.10:
        return "S0"
    elif pct <= 0.20:
        return "S1"
    else:
        return "S2"


PAD_SULFATE_CLASS = {p: get_sulfate_class(PAD_SULFATE_PCT[p]) for p in PADS}


def get_pad_concrete_requirements(pad):
    """Most restrictive max w/cm and min f'c across all assigned exposure classes (BoD Sec. 3)."""
    f_cls, w_cls, c_cls = PAD_BASE_EXPOSURES[pad]
    s_cls = PAD_SULFATE_CLASS[pad]
    classes = [f_cls, s_cls, w_cls, c_cls]
    wcm_vals = [EXPOSURE_CLASS_LIMITS[c][0] for c in classes if EXPOSURE_CLASS_LIMITS[c][0] is not None]
    fc_vals = [EXPOSURE_CLASS_LIMITS[c][1] for c in classes]
    max_wcm = min(wcm_vals)
    min_fc = max(fc_vals)
    avail_fc = min(f for f in CONCRETE_OPTIONS_PSI if f >= min_fc)
    return classes, max_wcm, avail_fc


def load_reactions():
    """Load base reactions from AV-CR-2604_base_reactions.csv."""
    rx = {p: {t: {} for t in FOUNDATION_TAGS} for p in PADS}
    path = os.path.join(PROJECT_ROOT, "structural/AV-CR-2604_base_reactions.csv")
    with open(path, newline="") as f:
        lines = [ln for ln in f if not ln.lstrip().lstrip('"').startswith("#") and ln.strip()]
    reader = csv.DictReader(lines)
    for row in reader:
        p = row["pad"].strip()
        t = row["foundation_tag"].strip()
        lc = row["load_case"].strip()
        rx[p][t][lc] = {
            "P": float(row["P_kips"]),
            "Hx": float(row["Hx_kips"]),
            "My": float(row["My_kipft"]),
        }
    return rx


REACTIONS = load_reactions()


def stratum_depths_at_station(pad, sta_ft):
    """Return (z_base_I_ft, z_base_II_ft) at station sta_ft per Geotech Data Report Sec. 4."""
    zA, zB, tII = PAD_STRATIGRAPHY[pad]
    if sta_ft <= BORING_A_STA_FT:
        zI = zA
    elif sta_ft >= BORING_B_STA_FT:
        zI = zB
    else:
        frac = (sta_ft - BORING_A_STA_FT) / (BORING_B_STA_FT - BORING_A_STA_FT)
        zI = round(zA + frac * (zB - zA), 1)
    return zI, round(zI + tII, 1)


if __name__ == "__main__":
    print("Sulfate:", PAD_SULFATE_PCT, PAD_SULFATE_CLASS)
    for p in PADS:
        cls, wcm, fc = get_pad_concrete_requirements(p)
        print(f"{p}: classes={cls}, max_wcm={wcm}, fc_min_avail={fc}, FS={PAD_FS_BEARING[p]}, GW={PAD_GW_DEPTH_FT[p]}")
    print("Bid prices:", BID_PRICES)
