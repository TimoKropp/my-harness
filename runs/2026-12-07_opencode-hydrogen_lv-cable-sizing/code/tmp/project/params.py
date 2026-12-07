"""Project P-4210 parameters and input data, each traced to its source."""
import csv
import math
import os

PROJECT_ROOT = "/filesystem/electrical__lv_cable_sizing__blind/project"

# ---------------------------------------------------------------------------
# 1. Codes of record & precedence (G-001; EDS-26 Rev 4 §1.1, §1.2; UFC 1-200-01)
# ---------------------------------------------------------------------------
CODES_OF_RECORD = {
    "nfpa70_edition": "2023",         # G-001 Note 3: NFPA 70 NEC 2023 edition
    "ibc_edition": "2024",            # G-001 Note 2 & UFC 1-200-01 §1-6.1 (Change 4, 17 Dec 2024)
    "adopted_by": "UFC 1-200-01",     # G-001 Note 1 & EDS-26 Rev 4 §1.1
    "precedence": "Most restrictive requirement governs where documents set different limits; where EDS-26 Rev 4 is silent, UFC governs.",  # G-001; EDS-26 Rev 4 §1.1
}

# ---------------------------------------------------------------------------
# 2. Environmental & thermal parameters
# ---------------------------------------------------------------------------
# NOAA daily normals 1991-2020, Yuma MCAS AZ (USW00003145)
_NOAA_PATH = os.path.join(PROJECT_ROOT, "site", "NOAA_daily_normals_1991-2020_USW00003145.csv")


def _compute_noaa_temps():
    tavg_f, tmax_f = [], []
    with open(_NOAA_PATH, newline="") as f:
        for row in csv.DictReader(f):
            tavg_f.append(float(row["DLY-TAVG-NORMAL"].strip()))
            tmax_f.append(float(row["DLY-TMAX-NORMAL"].strip()))
    mean_tavg_c = (sum(tavg_f) / len(tavg_f) - 32.0) * 5.0 / 9.0
    max_tmax_c = (max(tmax_f) - 32.0) * 5.0 / 9.0
    outdoor_db_c = math.ceil(max_tmax_c)          # EDS-26 Rev 4 §5.4: highest daily normal max, rounded up to next whole C -> 42 C
    roof_amb_c = outdoor_db_c + 4                 # EDS-26 Rev 4 §5.4: +4 K for equipment/raceways on roof -> 46 C
    earth_amb_c = mean_tavg_c + 3.0               # EDS-26 Rev 4 §5.3.2: annual mean of daily avg normals + 3 K -> 27.4464... C
    return outdoor_db_c, roof_amb_c, earth_amb_c


OUTDOOR_DESIGN_DRY_BULB_C, ROOF_AMBIENT_C, EARTH_AMBIENT_C = _compute_noaa_temps()

# M-501-C Ambient Temperature Coordination Memo (2 June 2026) & UFC 3-520-01 §3-6.3.2 (min 25 C)
AMBIENT_MECH_FP_C = 45.0   # M-501-C: Mechanical room 121 and fire pump room 105 (F-01, F-03, B-11..B-15)
AMBIENT_PLENUM_C = 40.0    # M-501-C: Ceiling cavity / return plenum & Bldg 4212 shop (all other E-611, E-612, E-616 circuits)
AMBIENT_MIN_FLOOR_C = 25.0 # UFC 3-520-01 §3-6.3.2: minimum ambient temperature floor (78 F / 25 C)

# GEO-4210-T Thermal Resistivity Investigation (28 April 2026)
SOIL_THERMAL_RESISTIVITY_NATIVE_K_M_W = 0.95       # GEO-4210-T §2.1: native SP-SM dryout design (REJECTED; thermal backfill surrounds DB)
SOIL_THERMAL_RESISTIVITY_K_M_W = 0.60              # GEO-4210-T §2.2: fluidised thermal backfill (sand-cement slurry, GOVERNS earth/mutual heating)
ENCASEMENT_THERMAL_RESISTIVITY_K_M_W = 0.55        # GEO-4210-T §2.3: red-dyed concrete encasement

# EDS-26 Rev 4 §5.3 & §5.4 thermal constants
RHO_INSULATION_K_M_W = 3.5     # EDS-26 Rev 4 §5.3.1 & Cascadia §4.1: XHHW-2 insulation
RHO_PVC_K_M_W = 6.0            # EDS-26 Rev 4 §5.3.1 & Cascadia §4.1: rigid non-metallic duct wall
R_AIR_SPACE_K_M_W = 0.40       # EDS-26 Rev 4 §5.3.1 & Cascadia §4.1: air space between cable and duct
LOAD_FACTOR = 1.0              # EDS-26 Rev 4 §5.3 & UFC 3-501-01 §3-2.3.3: 100% load factor
TC_CONDUCTOR_C = 90.0          # EDS-26 Rev 4 §3.1: XHHW-2 rated 90 C wet and dry

FREE_AIR_H_W_M2_K = 14.0       # EDS-26 Rev 4 §5.4 & Cascadia §4.1: combined convection + radiation coefficient
SOLAR_ABSORPTIVITY = 0.6       # EDS-26 Rev 4 §5.4
SOLAR_IRRADIANCE_W_M2 = 1030.0 # EDS-26 Rev 4 §5.4
TRAY_USABLE_WIDTH_IN = 18.0    # Spec 26 05 33 §2.3: CT-R1 ladder cable tray 18 in usable width
TRAY_MAX_FILL_FRAC = 0.90      # EDS-26 Rev 4 §6.3.2: sum of cable ODs <= 90% of usable tray width

# ---------------------------------------------------------------------------
# 3. Routing, length, standardisation & voltage-drop parameters
# ---------------------------------------------------------------------------
TERMINATION_ALLOWANCE_FT = 8   # EDS-26 Rev 4 §4.2.4: 8 ft at each end (16 ft total per circuit)
MAX_CONDUIT_FILL = 0.40        # EDS-26 Rev 4 §6.1 & NFPA 70 Ch. 9: 40% max fill (>2 conductors)
JAM_RATIO_MIN = 2.8            # EDS-26 Rev 4 §6.1: jam ratio ID/OD must not fall in [2.8, 3.2]
JAM_RATIO_MAX = 3.2            # EDS-26 Rev 4 §6.1
MAX_PARALLEL_SETS = 6          # EDS-26 Rev 4 §3.4.4
MIN_PARALLEL_SIZE = "1/0"      # EDS-26 Rev 4 §3.4.4: < 1/0 AWG must not be run in parallel
MIN_BRANCH_SIZE = "12"         # UFC 3-520-01 §3-6.3.1 & EDS-26 Rev 4 §3.4.1: min #12 AWG
MIN_ALUMINUM_SIZE = "4"        # UFC 3-520-01 §3-6.3.1 & EDS-26 Rev 4 §3.2: #6 and smaller must be Cu; #4+ may be Al
MAX_DISTINCT_LARGE_SIZES = 5   # EDS-26 Rev 4 §3.4.2: max 5 distinct phase sizes > #1 AWG

VD_START_POINT = "T-1 secondary lugs"  # WRPU letter (12 April 2026) & UFC 3-501-01 §3-2.7.4.2 (point of government ownership)
VD_TRANSFORMER_RESET = False           # UFC 3-501-01 §3-2.7: only restarts when primary > 1000 V (K-13 & DP-3 are 480 V <= 1000 V)
VD_LIMIT_FEEDER_PCT = 3.0              # UFC 3-501-01 §3-2.7 (more restrictive than total 5%; EDS-26 §5.6)
VD_LIMIT_BRANCH_PCT = 3.0              # UFC 3-501-01 §3-2.7
VD_LIMIT_TOTAL_PCT = 5.0               # UFC 3-501-01 §3-2.7
VD_LIMIT_FP_RUN_PCT = 5.0              # EDS-26 Rev 4 §4.6.3 & NFPA 70 Art. 695: fire pump running FLA <= 5%
VD_LIMIT_FP_LRA_PCT = 15.0             # EDS-26 Rev 4 §4.6.3 & NFPA 70 Art. 695: fire pump locked rotor <= 15%

AMPACITY_BASIS = "Calculated under engineering supervision (Cascadia Wire Section 4 heat balance for raceway/tray; EDS-26 Rev 4 §5.3 Neher-McGrath for duct banks), per NFPA 70 Art. 310"

# ---------------------------------------------------------------------------
# 4. Cascadia Wire engineering data & price list (Section 4, issue 2026-1)
# ---------------------------------------------------------------------------
ALPHA_CU = 0.00393  # Cascadia §4.1: temperature coefficient of resistance (/K)
ALPHA_AL = 0.00403  # Cascadia §4.1

SIZES_ORDER = [
    "12", "10", "8", "6", "4", "3", "2", "1",
    "1/0", "2/0", "3/0", "4/0",
    "250 kcmil", "300 kcmil", "350 kcmil", "400 kcmil", "500 kcmil", "600 kcmil", "750 kcmil",
]

# Cascadia §4.2 (Cu) and §4.3 (Al) & §4.4 (ref trade size) & §4.7 (insulation wall mils)
# Tuple: (area_cmil, od_in, ins_mils, ref_trade_in,
#         cu_r75, x_pvc, x_steel, cu_rw60, cu_rw75, cu_rw90, cu_fa60, cu_fa75, cu_fa90,
#         al_r75, al_rw60, al_rw75, al_rw90, al_fa60, al_fa75, al_fa90)
CABLE_DATA = {
    "12":        (6530,   0.142, 30, 0.75, 1.9316, 0.0364, 0.0509, 22,  26,  30,  23,  30,  35,  3.1842, 17,  21,  23,  18,  23,  27),
    "10":        (10383,  0.164, 30, 0.75, 1.2148, 0.0348, 0.0493, 28,  34,  38,  31,  40,  47,  2.0026, 22,  26,  29,  24,  31,  36),
    "8":         (16510,  0.191, 30, 1.0,  0.7640, 0.0332, 0.0477, 40,  48,  54,  42,  55,  64,  1.2595, 31,  37,  42,  33,  42,  50),
    "6":         (26251,  0.255, 45, 1.25, 0.4806, 0.0316, 0.0461, 54,  65,  73,  62,  79,  93,  0.7923, 42,  51,  57,  48,  62,  72),
    "4":         (41741,  0.298, 45, 1.5,  0.3024, 0.0299, 0.0444, 74,  88,  99,  84,  108, 126, 0.4985, 57,  69,  77,  65,  84,  98),
    "3":         (52635,  0.323, 45, 1.5,  0.2399, 0.0291, 0.0436, 83,  99,  112, 98,  127, 148, 0.3955, 65,  77,  87,  77,  99,  115),
    "2":         (66371,  0.372, 45, 2.0,  0.1904, 0.0283, 0.0428, 102, 122, 138, 118, 153, 178, 0.3138, 80,  95,  107, 92,  119, 139),
    "1":         (83693,  0.404, 55, 2.0,  0.1511, 0.0275, 0.0420, 115, 138, 155, 138, 179, 208, 0.2491, 90,  107, 121, 108, 139, 162),
    "1/0":       (105535, 0.440, 55, 2.0,  0.1200, 0.0267, 0.0412, 130, 155, 175, 162, 209, 244, 0.1979, 101, 121, 136, 126, 163, 190),
    "2/0":       (133077, 0.481, 55, 2.5,  0.0954, 0.0259, 0.0404, 157, 187, 211, 190, 245, 286, 0.1573, 122, 146, 164, 148, 191, 223),
    "3/0":       (167806, 0.527, 55, 2.5,  0.0760, 0.0251, 0.0396, 177, 211, 238, 223, 287, 335, 0.1253, 138, 164, 185, 174, 224, 261),
    "4/0":       (211600, 0.578, 55, 3.0,  0.0607, 0.0243, 0.0388, 209, 250, 282, 261, 337, 393, 0.1000, 163, 195, 220, 203, 262, 306),
    "250 kcmil": (250000, 0.639, 65, 3.0,  0.0517, 0.0237, 0.0382, 226, 270, 304, 297, 384, 448, 0.0853, 176, 210, 237, 232, 299, 349),
    "300 kcmil": (300000, 0.687, 65, 3.0,  0.0436, 0.0230, 0.0375, 247, 295, 333, 336, 434, 506, 0.0718, 193, 230, 259, 262, 338, 394),
    "350 kcmil": (350000, 0.732, 65, 3.5,  0.0378, 0.0225, 0.0370, 278, 332, 374, 372, 480, 561, 0.0623, 216, 258, 291, 290, 374, 436),
    "400 kcmil": (400000, 0.773, 65, 3.5,  0.0336, 0.0220, 0.0365, 295, 353, 398, 406, 524, 612, 0.0553, 230, 275, 310, 317, 408, 476),
    "500 kcmil": (500000, 0.849, 65, 4.0,  0.0278, 0.0212, 0.0357, 338, 403, 455, 468, 604, 705, 0.0457, 263, 314, 354, 365, 470, 549),
    "600 kcmil": (600000, 0.948, 80, 4.0,  0.0240, 0.0206, 0.0351, 361, 431, 486, 531, 685, 800, 0.0396, 281, 336, 378, 414, 534, 623),
    "750 kcmil": (750000, 1.041, 80, 5.0,  0.0206, 0.0198, 0.0343, 413, 493, 556, 601, 776, 906, 0.0340, 322, 384, 433, 469, 604, 705),
}

# Cascadia §4.6.1 Rigid Steel Conduit dimensions (trade_in: (id_in, area_sq_in))
RSC_DIMS = {
    0.75: (0.824, 0.533),
    1.0:  (1.049, 0.864),
    1.25: (1.380, 1.496),
    1.5:  (1.610, 2.036),
    2.0:  (2.067, 3.356),
    2.5:  (2.469, 4.788),
    3.0:  (3.068, 7.393),
    3.5:  (3.548, 9.887),
    4.0:  (4.026, 12.730),
    5.0:  (5.047, 20.006),
    6.0:  (6.065, 28.890),
}
RSC_TRADES = sorted(RSC_DIMS.keys())

# Price lists
def _load_cascadia_prices():
    p = os.path.join(PROJECT_ROOT, "vendor", "Cascadia_Wire_price_list_2026.csv")
    prices = {}
    with open(p, newline="") as f:
        lines = [ln for ln in f if not ln.lstrip().startswith("#") and not ln.lstrip().startswith('"#')]
        for row in csv.DictReader(lines):
            prices[row["size"]] = {k: float(v) for k, v in row.items() if k != "size"}
    return prices


WIRE_PRICES = _load_cascadia_prices()
VOLUME_DISCOUNT_THRESHOLD_FT = 38000.0  # Cascadia price list: 6% off installed conductor price when total length >= 38,000 ft
VOLUME_DISCOUNT_RATE = 0.06

# P-4210_unit_price_book_2026.xlsx (Unit prices sheet)
CONDUIT_PRICES = {
    0.75: (1.89, 2.31, 4.20),
    1.0:  (2.29, 2.81, 5.10),
    1.25: (3.06, 3.74, 6.80),
    1.5:  (3.60, 4.40, 8.00),
    2.0:  (4.59, 5.61, 10.20),
    2.5:  (6.25, 7.65, 13.90),
    3.0:  (7.88, 9.62, 17.50),
    3.5:  (9.45, 11.55, 21.00),
    4.0:  (11.02, 13.48, 24.50),
    5.0:  (14.85, 18.15, 33.00),
    6.0:  (18.45, 22.55, 41.00),
}

# NFPA 70 (2023) Table 250.122 Copper EGC sizes by OCPD rating
EGC_TABLE_250_122 = [
    (20, "12"),
    (60, "10"),
    (100, "8"),
    (200, "6"),
    (300, "4"),
    (400, "3"),
    (500, "2"),
    (600, "1"),
    (800, "1/0"),
    (1000, "2/0"),
    (1200, "3/0"),
    (1600, "4/0"),
    (2000, "250 kcmil"),
]

# ---------------------------------------------------------------------------
# 5. Duct bank geometry from E-619
# ---------------------------------------------------------------------------
# DB-1: 5 in EPC-40, 12 ducts (D1..D10 available, D11..D12 reserved), 39.6 in W x 29.6 in D, cover 30 in -> L_center = 44.8 in
DB1_SPEC = {
    "name": "DB-1",
    "did_in": 5.047,
    "dod_in": 5.563,
    "width_in": 39.6,
    "depth_in": 29.6,
    "cover_in": 30.0,
    "center_depth_in": 44.8,  # 30 + 29.6 / 2
    "ducts": {
        "D1":  (6.3,  36.0, True),
        "D2":  (15.3, 36.0, True),
        "D3":  (24.3, 36.0, True),
        "D4":  (33.3, 36.0, True),
        "D5":  (6.3,  45.0, True),
        "D6":  (15.3, 45.0, True),
        "D7":  (24.3, 45.0, True),
        "D8":  (33.3, 45.0, True),
        "D9":  (6.3,  54.0, True),
        "D10": (15.3, 54.0, True),
        "D11": (24.3, 54.0, False),  # Reserved: owner spare
        "D12": (33.3, 54.0, False),  # Reserved: existing site lighting feeder
    },
}

# DB-2: 4 in EPC-40, 4 ducts (E1..E3 available, E4 reserved), 19.5 in W x 19.5 in D, cover 30 in -> L_center = 39.75 in
DB2_SPEC = {
    "name": "DB-2",
    "did_in": 4.026,
    "dod_in": 4.500,
    "width_in": 19.5,
    "depth_in": 19.5,
    "cover_in": 30.0,
    "center_depth_in": 39.75,  # 30 + 19.5 / 2
    "ducts": {
        "E1": (5.75,  35.5, True),
        "E2": (13.75, 35.5, True),
        "E3": (5.75,  43.5, True),
        "E4": (13.75, 43.5, False),  # Reserved: communications
    },
}

# ---------------------------------------------------------------------------
# 6. Equipment schedule & Circuit schedule (from Excel & DXFs)
# ---------------------------------------------------------------------------
# Equipment: designation -> (bus_a, main_ocpd_a, lug_temp_c, max_size, terminals_per_phase)
EQUIPMENT = {
    "T-1":    (None,  None, 75, "600 kcmil", 6),
    "MSB-1":  (2000,  1600, 75, "600 kcmil", 6),
    "MCC-1":  (600,   None, 75, "500 kcmil", 2),
    "DP-2":   (400,   None, 75, "500 kcmil", 2),
    "K-13":   (None,  None, 75, "500 kcmil", 3),
    "LP-1":   (800,   None, 60, "600 kcmil", 3),
    "DP-3":   (400,   None, 75, "600 kcmil", 3),
    "FP-1":   (200,   None, 75, "250 kcmil", 1),
    "ATS-1":  (600,   None, 75, "500 kcmil", 2),
    "CH-1":   (None,  None, 75, "350 kcmil", 2),
    "CH-2":   (None,  None, 75, "350 kcmil", 2),
    "RTU-1":  (None,  None, 75, "250 kcmil", 1),
    "RTU-2":  (None,  None, 75, "250 kcmil", 1),
    "VFD-1":  (None,  None, 75, "350 kcmil", 1),
    "EL-1":   (None,  None, 75, "4/0",       1),
    "AHU-1":  (None,  None, 75, "1/0",       1),
    "AHU-2":  (None,  None, 75, "1/0",       1),
    "CWP-1":  (None,  None, 75, "2",         1),
    "CWP-2":  (None,  None, 75, "2",         1),
    "CT-1":   (None,  None, 75, "1",         1),
    "WH-1":   (None,  None, 60, "4",         1),
    "KEF-1":  (None,  None, 75, "6",         1),
    "DW-1":   (None,  None, 60, "4",         1),
    "SEC-1":  (None,  None, 60, "6",         1),
    "WLD-1":  (None,  None, 75, "2",         1),
    "CMP-1":  (None,  None, 75, "6",         1),
    "LTG-1A": (None,  None, 60, "4",         1),
    "LTG-1B": (None,  None, 60, "4",         1),
    "LTG-2A": (None,  None, 60, "4",         1),
    "LTG-4A": (None,  None, 60, "4",         1),
    "RCP-1A": (None,  None, 60, "4",         1),
    "RCP-2A": (None,  None, 60, "4",         1),
    "RCP-2B": (None,  None, 60, "4",         1),
}

# Circuits from P-4210_connected_load_schedule.xlsx + DXF plan lengths + E-618 rises
# Fields: circuit, description, from, to, cclass, v_sys, phases, ocpd_a, conn_a, pf, install_raw, sheet, continuous, plan_ft, rise_ft
CIRCUITS = [
    ("B-01", "Lighting branch circuit, level 1 west", "LP-1", "LTG-1A", "Lighting branch circuit", 208, 1, 20, 13.4, 0.98, "Raceway, interior", "E-611", True, 165, 12),
    ("B-02", "Lighting branch circuit, level 1 east", "LP-1", "LTG-1B", "Lighting branch circuit", 208, 1, 20, 14.8, 0.98, "Raceway, interior", "E-611", True, 213, 12),
    ("B-03", "Lighting branch circuit, level 2 north", "LP-1", "LTG-2A", "Lighting branch circuit", 208, 1, 20, 12.1, 0.98, "Raceway, interior", "E-612", True, 185, 26),
    ("B-04", "Receptacle branch circuit, level 1 admin", "LP-1", "RCP-1A", "Receptacle branch circuit", 208, 1, 20, 16.0, 0.95, "Raceway, interior", "E-611", False, 117, 12),
    ("B-05", "Receptacle branch circuit, level 2 west", "LP-1", "RCP-2A", "Receptacle branch circuit", 208, 1, 20, 16.0, 0.95, "Raceway, interior", "E-612", False, 105, 26),
    ("B-06", "Receptacle branch circuit, level 2 east", "LP-1", "RCP-2B", "Receptacle branch circuit", 208, 1, 20, 16.0, 0.95, "Raceway, interior", "E-612", False, 247, 26),
    ("B-07", "Electric water heater WH-1", "LP-1", "WH-1", "Hard-wired appliance branch circuit", 208, 1, 40, 28.8, 1.00, "Raceway, interior", "E-611", True, 115, 14),
    ("B-08", "Kitchen exhaust fan KEF-1", "LP-1", "KEF-1", "Motor feeder", 208, 3, 30, 14.2, 0.84, "Raceway, interior", "E-611", True, 165, 26),
    ("B-09", "Dishwasher and booster heater DW-1", "LP-1", "DW-1", "Hard-wired appliance branch circuit", 208, 3, 60, 44.0, 0.95, "Raceway, interior", "E-611", True, 161, 12),
    ("B-10", "Security head-end rack SEC-1", "LP-1", "SEC-1", "Hard-wired appliance branch circuit", 208, 1, 20, 11.2, 0.98, "Raceway, interior", "E-611", True, 37, 26),
    ("B-11", "Air handling unit AHU-1", "MCC-1", "AHU-1", "Motor feeder", 480, 3, 110, 65.0, 0.85, "Raceway, interior", "E-611", True, 40, 24),
    ("B-12", "Air handling unit AHU-2", "MCC-1", "AHU-2", "Motor feeder", 480, 3, 110, 65.0, 0.85, "Raceway, interior", "E-611", True, 58, 24),
    ("B-13", "Chilled water pump CWP-1", "MCC-1", "CWP-1", "Motor feeder", 480, 3, 70, 40.0, 0.86, "Raceway, interior", "E-611", True, 22, 10),
    ("B-14", "Chilled water pump CWP-2", "MCC-1", "CWP-2", "Motor feeder", 480, 3, 70, 40.0, 0.86, "Raceway, interior", "E-611", True, 32, 10),
    ("B-15", "Cooling tower fan CT-1", "MCC-1", "CT-1", "Motor feeder", 480, 3, 90, 52.0, 0.85, "Raceway, interior", "E-611", True, 116, 46),
    ("B-16", "Welding receptacle panel WLD-1, Building 4212", "DP-3", "WLD-1", "Hard-wired appliance branch circuit", 208, 3, 100, 74.0, 0.90, "Raceway, interior", "E-616", True, 112, 12),
    ("B-17", "Shop air compressor CMP-1, Building 4212", "DP-3", "CMP-1", "Motor feeder", 208, 3, 60, 34.6, 0.84, "Raceway, interior", "E-616", True, 162, 12),
    ("B-18", "Lighting branch circuit, Building 4212", "DP-3", "LTG-4A", "Lighting branch circuit", 208, 1, 20, 13.9, 0.98, "Raceway, interior", "E-616", True, 164, 14),
    ("F-01", "Feeder, MSB-1 to motor control centre MCC-1", "MSB-1", "MCC-1", "Feeder", 480, 3, 600, 455.0, 0.86, "Raceway, interior", "E-611", True, 216, 14),
    ("F-02", "Feeder, MSB-1 to distribution panel DP-2", "MSB-1", "DP-2", "Feeder", 480, 3, 400, 296.0, 0.90, "Raceway, interior", "E-612", True, 8, 38),
    ("F-03", "Fire pump feeder, MSB-1 to controller FP-1", "MSB-1", "FP-1", "Fire pump feeder", 480, 3, 200, 96.0, 0.87, "Raceway, interior", "E-611", True, 30, 10),
    ("F-04", "Feeder, MSB-1 to air-cooled chiller CH-1", "MSB-1", "CH-1", "Air-conditioning equipment feeder", 480, 3, 350, 248.0, 0.88, "Cable tray CT-R1, roof, sun exposed", "E-613", True, 218, 46),
    ("F-05", "Feeder, MSB-1 to Building 4212 distribution panel DP-3", "MSB-1", "DP-3", "Feeder", 480, 3, 400, 281.0, 0.89, "Duct bank DB-2", "E-615", True, 684, 16),
    ("F-06", "Transformer primary feeder, DP-2 to K-13", "DP-2", "K-13", "Transformer primary feeder", 480, 3, 400, 271.0, 0.95, "Raceway, interior", "E-612", True, 12, 8),
    ("F-07", "Transformer secondary feeder, K-13 to panelboard LP-1", "K-13", "LP-1", "Transformer secondary feeder", 208, 3, 800, 625.0, 0.95, "Raceway, interior", "E-612", True, 95, 16),
    ("F-08", "Feeder, DP-2 to packaged rooftop unit RTU-1", "DP-2", "RTU-1", "Air-conditioning equipment feeder", 480, 3, 175, 121.0, 0.88, "Cable tray CT-R1, roof, sun exposed", "E-613", True, 106, 30),
    ("F-09", "Feeder, DP-2 to adjustable-speed drive VFD-1", "DP-2", "VFD-1", "Adjustable-speed drive feeder", 480, 3, 225, 169.0, 0.96, "Raceway, interior", "E-612", True, 154, 30),
    ("F-10", "Feeder, MSB-1 to standby transfer switch ATS-1", "MSB-1", "ATS-1", "Feeder", 480, 3, 600, 432.0, 0.90, "Duct bank DB-1", "E-615", True, 284, 18),
    ("F-11", "Feeder, MSB-1 to elevator controller EL-1", "MSB-1", "EL-1", "Elevator feeder", 480, 3, 125, 78.0, 0.85, "Raceway, interior", "E-611", True, 114, 52),
    ("F-12", "Feeder, MSB-1 to air-cooled chiller CH-2", "MSB-1", "CH-2", "Air-conditioning equipment feeder", 480, 3, 350, 248.0, 0.88, "Cable tray CT-R1, roof, sun exposed", "E-613", True, 292, 46),
    ("F-13", "Feeder, DP-2 to packaged rooftop unit RTU-2", "DP-2", "RTU-2", "Air-conditioning equipment feeder", 480, 3, 175, 121.0, 0.88, "Cable tray CT-R1, roof, sun exposed", "E-613", True, 210, 30),
    ("SE-1", "Service entrance, T-1 secondary to MSB-1 main bus", "T-1", "MSB-1", "Service entrance", 480, 3, 1600, 1732.0, 0.92, "Duct bank DB-1", "E-615", True, 292, 12),
]

FP_LOCKED_ROTOR_A = 543.0  # P-4210_motor_schedule.xlsx: FP-1 LRA = 543 A
K13_KVA = 225.0            # P-4210_equipment_schedule.xlsx: K-13 225 kVA
