"""Central parameter definitions for Building A2 lateral package.
Every input value is defined once with its document and clause/sheet/cell source.
"""
import math

RAW_DIR = "/filesystem/final_batch4__structural_task5_wind_diaphragm_shear__blind"
IFC_EXTRACT = "/tmp/doc_extract/final_batch4__structural_task5_wind_diaphragm_shear__blind/project/20_survey/NDDC-A2_Federated_Model_2026.ifc.txt"
CP_CSV = f"{RAW_DIR}/project/40_wind/WT-2026-07_Cp_by_azimuth.csv"
CDS_XLSX = f"{RAW_DIR}/project/70_procurement/CDS-B36_Diaphragm_Design_Manual.xlsx"
KRS_CH_XLSX = f"{RAW_DIR}/project/70_procurement/KRS-CH_Chord_and_Collector_Schedule.xlsx"
PLY_FILE = f"{RAW_DIR}/project/20_survey/Roof_Line_Scan_2026-08-14.ply"

# Wind & Site Parameters
V_MPH = 115.0                      # NDDC-AHJ-014 Sec 2; EOR-NDDC-A2-S01 Rev 2 Sec 4.2
RISK_CATEGORY = "III"              # NDDC-AHJ-014 Sec 2; EOR-NDDC-A2-S01 Rev 2 Sec 2
EXPOSURE = "C"                     # NDDC-AHJ-014 Sec 2; EOR-NDDC-A2-S01 Rev 2 Sec 4.1
KD = 0.85                          # NDDC-AHJ-014 Sec 2; EOR-NDDC-A2-S01 Rev 2 Sec 4.2
KZT = 1.19                         # TS-2026-02 Sec 4; EOR-NDDC-A2-S01 Rev 2 Sec 4.3
ZG_FT = 3940.0                     # ALTA-2025-77 Sec 1 (FF-A2 elevation, NAVD 88)
KE = math.exp(-0.0000362 * ZG_FT)  # EOR-NDDC-A2-S01 Rev 2 Sec 4.4
ASD_WIND_FACTOR = 0.6              # EOR-NDDC-A2-S01 Rev 2 Sec 3.3 (0.6W)
ASD_DEAD_FACTOR = 0.6              # EOR-NDDC-A2-S01 Rev 2 Sec 5.8 (0.6D + 0.6W)

# Building & Roof Geometry (building grid in feet, origin at SW corner)
ROOF_DECK_EL_FT = 28.0             # SR-2026-118 Sec 3; IFC TopOfDeckElevationFt = 28.0
TYP_PARAPET_TOP_FT = 31.0          # SR-2026-118 Sec 4; IFC TopElevationMm = 9448.8 mm
SCREEN_WALL_TOP_FT = 36.0          # SR-2026-118 Sec 5.2; IFC TopElevationMm = 10972.8 mm (N108..N111)
BBOX_X_FT = 240.0                  # A-101 Rev C; S-201 Rev C
BBOX_Y_FT = 180.0                  # A-101 Rev C; S-201 Rev C
NOTCH_X0_FT = 180.0                # A-101 Rev C; S-201 Rev C (Generator yard notch)
NOTCH_Y0_FT = 140.0                # A-101 Rev C; S-201 Rev C
OPEN_X0_FT = 100.0                 # A-101 Rev C; S-201 Rev C (Mechanical well opening)
OPEN_X1_FT = 140.0
OPEN_Y0_FT = 100.0
OPEN_Y1_FT = 130.0

# Wall line definitions: (line_id, axis_of_wall, fixed_coord_ft, start_s_ft, end_s_ft, inward_normal_xy)
WALL_LINES = {
    "S":  {"dir": "X", "coord": 0.0,   "s0": 0.0,   "s1": 240.0, "normal": (0.0,  1.0)},
    "E":  {"dir": "Y", "coord": 240.0, "s0": 0.0,   "s1": 140.0, "normal": (-1.0, 0.0)},
    "N2": {"dir": "X", "coord": 140.0, "s0": 180.0, "s1": 240.0, "normal": (0.0, -1.0)},
    "E2": {"dir": "Y", "coord": 180.0, "s0": 140.0, "s1": 180.0, "normal": (-1.0, 0.0)},
    "N1": {"dir": "X", "coord": 180.0, "s0": 0.0,   "s1": 180.0, "normal": (0.0, -1.0)},
    "W":  {"dir": "Y", "coord": 0.0,   "s0": 0.0,   "s1": 180.0, "normal": (1.0,  0.0)},
}

# Precast Concrete Panel Properties (EOR-NDDC-A2-S01 Rev 2 Sec 5)
FC_PSI = 5000.0                    # Sec 5.2
EC_KSI = 4030.0                    # Sec 5.2
GC_KSI = 0.40 * EC_KSI             # Sec 5.2
CONC_UNIT_WEIGHT_PCF = 150.0       # Sec 5.2
MIN_LEG_WIDTH_FT = 2.0             # Sec 5.4

# Framing & Steel Properties (SJ-201; EOR-NDDC-A2-S01 Rev 2 Sec 9.2)
ES_KSI = 29000.0                   # Sec 9.2, 9.3
GIRDER_CHORD_AREA_IN2 = 4.0        # SJ-201 Framing row 3 (W24x62)
GIRDER_SPACING_FT = 40.0           # SJ-201 Framing row 3
JOIST_CHORD_AREA_IN2 = 2.4         # SJ-201 Framing row 2 (26K9)
JOIST_SPACING_FT = 5.0             # SJ-201 Framing row 2
EAX_KIP_PER_FT = (GIRDER_CHORD_AREA_IN2 / GIRDER_SPACING_FT) * ES_KSI  # 2900.0 kip/ft
EAY_KIP_PER_FT = (JOIST_CHORD_AREA_IN2 / JOIST_SPACING_FT) * ES_KSI    # 13920.0 kip/ft

# Deck Span Adjustment (CDS-B36 Notes; SJ-201 Notes; EOR-NDDC-A2-S01 Rev 2 Sec 7.3)
OMEGA_D = 2.35                     # CDS-B36 Notes Note 2
Z22_STIFFNESS_MULT = 1.15          # CDS-B36 Notes Note 4; SJ-201 Notes Note 2 (4'-0" deck span)
MAX_DECK_TYPES = 4                 # OBD-NDDC-A2 Sec 4.6

# Connections (KRS-CN)
EMBED_E1_ASD_KIPS = 4.20           # KRS-CN Sec 2.1
EMBED_E1_MAX_SPACING_FT = 8.0      # KRS-CN Sec 2.3
EMBED_E1_MIN_PER_PANEL = 2         # KRS-CN Sec 2.3
EMBED_E1_COST_USD = 185.0          # KRS-CN Sec 2.4
BASE_B1_ASD_KIP_PER_FT = 1.40      # KRS-CN Sec 3.1
TIEDOWN_T1_ASD_KIPS = 88.0         # KRS-CN Sec 4.2
TIEDOWN_T1_COST_USD = 2450.0       # KRS-CN Sec 4.3

# Chords & Collectors
CHORD_STEEL_RATE_USD_PER_LB = 2.85 # OBD-NDDC-A2 Sec 4.7; KRS-CH Notes Note 4
COST_CAP_USD = 310000.0            # OBD-NDDC-A2 Sec 4.7

# Acceptance Limits (EOR-NDDC-A2-S01 Rev 2 Sec 8; OBD-NDDC-A2 Sec 4.4)
MAX_DIAPHRAGM_DEFLECTION_IN = 0.55 # Sec 8.2; OBD-NDDC-A2 Sec 4.4
MAX_PIER_DRIFT_RATIO = 1.0 / 400.0 # Sec 8.3 (h / 400 = 0.84 in)
MAX_CONVERGENCE_REL_DIFF = 0.05    # Sec 9.7 (<= 5% between L2 and L3 on W in W01)

# Mesh Levels (EOR-NDDC-A2-S01 Rev 2 Sec 9.1)
MESH_LEVELS = {"L1": 10.0, "L2": 5.0, "L3": 2.5}

# Wind Scenarios (EOR-NDDC-A2-S01 Rev 2 Sec 4.5 & 6.6)
SCENARIOS = [
    ("W01",   0, 1,  0.0,  0.0),
    ("W02",  45, 1,  0.0,  0.0),
    ("W03",  90, 1,  0.0,  0.0),
    ("W04", 135, 1,  0.0,  0.0),
    ("W05", 180, 1,  0.0,  0.0),
    ("W06", 225, 1,  0.0,  0.0),
    ("W07", 270, 1,  0.0,  0.0),
    ("W08", 315, 1,  0.0,  0.0),
    ("W09",   0, 2, +0.15, BBOX_X_FT),
    ("W10",   0, 2, -0.15, BBOX_X_FT),
    ("W11",  90, 2, +0.15, BBOX_Y_FT),
    ("W12",  90, 2, -0.15, BBOX_Y_FT),
]

# Deck Zones from S-201 Rev C (x0, x1, y0, y1)
DECK_ZONES = {
    "Z11": (  0.0,  60.0,   0.0,  60.0),
    "Z12": (  0.0,  60.0,  60.0, 120.0),
    "Z13": (  0.0,  60.0, 120.0, 180.0),
    "Z21": ( 60.0, 120.0,   0.0,  60.0),
    "Z22": ( 60.0, 120.0,  60.0, 120.0),
    "Z23": ( 60.0, 120.0, 120.0, 180.0),
    "Z31": (120.0, 180.0,   0.0,  60.0),
    "Z32": (120.0, 180.0,  60.0, 120.0),
    "Z33": (120.0, 180.0, 120.0, 180.0),
    "Z41": (180.0, 240.0,   0.0,  60.0),
    "Z42": (180.0, 240.0,  60.0, 120.0),
    "Z43": (180.0, 240.0, 120.0, 140.0), # Bounded by generator yard notch y=140
}

# Chord and Collector Lines from S-201 Rev C: (x0, y0, x1, y1, axis)
CHORD_LINES = {
    "C-S":  (  0.0,   0.0, 240.0,   0.0, "X"),
    "C-N1": (  0.0, 180.0, 180.0, 180.0, "X"),
    "C-N2": (180.0, 140.0, 240.0, 140.0, "X"),
    "C-E":  (240.0,   0.0, 240.0, 140.0, "Y"),
    "C-E2": (180.0, 140.0, 180.0, 180.0, "Y"),
    "C-W":  (  0.0,   0.0,   0.0, 180.0, "Y"),
    "K-N2": (  0.0, 140.0, 180.0, 140.0, "X"),
    "K-E2": (180.0,   0.0, 180.0, 140.0, "Y"),
    "O-S":  (100.0, 100.0, 140.0, 100.0, "X"),
    "O-N":  (100.0, 130.0, 140.0, 130.0, "X"),
    "O-W":  (100.0, 100.0, 100.0, 130.0, "Y"),
    "O-E":  (140.0, 100.0, 140.0, 130.0, "Y"),
}

REPORT_STATIONS = [0.25, 0.50, 0.75] # EOR-NDDC-A2-S01 Rev 2 Sec 11.2.1
