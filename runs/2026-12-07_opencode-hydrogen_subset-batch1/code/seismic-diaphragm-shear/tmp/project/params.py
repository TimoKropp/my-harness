"""
Central parameter definitions for Building B lateral design (Continental Divide Data Center).
Every value cites its exact source document/clause/table.
"""

# --- Design Format & SFRS ---
DESIGN_FORMAT = "LRFD"  # SDC-02 Sec 9 permits LRFD or ASD; LRFD is 5-7% more economical
SFRS_KEY = "intermediate_precast"  # UFC 3-301-01 Table 3-1 Row A.6 (R=4, Cd=4, Omega0=2.5->2.0)
DIAPHRAGM_METHOD = "ASCE 7-22 Sections 12.10.1 and 12.10.2"  # SDC-02 Sec 5

# --- Seismic Ground Motion & Criteria ---
RISK_CATEGORY = "III"  # OBD-CDDC-B Sec 1.4, SDC-02 Sec 2 (911 emergency communications tenant)
IE = 1.25  # ASCE 7-22 Table 1.5-2 for Risk Category III (SDC-02 Sec 2)
SITE_CLASS = "D"  # GEO-2026-071 Sec 4 (Vs,100 = 905 ft/s) & SDC-02 Sec 3
SDS = 0.44  # USGS ASCE 7-22 Web Service (RC III, Site Class D)
SD1 = 0.24  # USGS ASCE 7-22 Web Service (RC III, Site Class D)
S1 = 0.13  # USGS ASCE 7-22 Web Service
SDC = "D"  # ASCE 7-22 Sec 11.6 (controlled by SD1 = 0.24 >= 0.20 for RC III)

R_SFRS = 4.0  # UFC 3-301-01 Table 3-1 Row A.6 (Intermediate precast shear walls)
CD_SFRS = 4.0  # UFC 3-301-01 Table 3-1 Row A.6
OMEGA0_TABLE = 2.5  # UFC 3-301-01 Table 3-1 Row A.6
OMEGA0_COLLECTOR = 2.0  # UFC 3-301-01 Table 3-1 fn b & SDC-02 Sec 4 (flexible diaphragm reduction: 2.5 - 0.5)

# --- Building Geometry ---
LX_FT = 240.0  # A-101 Rev 3 Note 1 (E-W dimension)
LY_FT = 180.0  # A-101 Rev 3 Note 1 (N-S dimension)
H_DECK_FT = 28.0  # A-101 Rev 3 Note 2, PC-301, DAP-2 Sec 3
H_TOT_FT = 31.0  # A-101 Rev 3 Note 2, PC-301, PCS-014
H_PARAPET_FT = 3.0  # PC-301 Note (31 - 28)

# Period & Cs (ASCE 7-22 Eq. 12.8-7, 12.8-2, 12.8-3, 12.8-5)
CT = 0.020  # ASCE 7-22 Table 12.8-2 "All other structural systems"
X_EXP = 0.75  # ASCE 7-22 Table 12.8-2
T_SEC = CT * (H_DECK_FT ** X_EXP)  # 0.2435 sec

# --- Material & Section Properties (DAP-2 Sec 3 & 4) ---
WALL_THICK_IN = 8.0  # A-101 Note 5, PCS-014
WALL_UNIT_WT_PSF = 100.0  # A-101 Note 5, PCS-014 (8" solid normal weight 150 pcf)
FC_PSI = 6000.0  # DAP-2 Sec 3
EC_KSI = 57000.0 * (FC_PSI ** 0.5) / 1000.0  # 4415.20 ksi (DAP-2 Sec 3)
GC_KSI = EC_KSI / 2.4  # 1839.67 ksi (DAP-2 Sec 3)
I_CRACKED_FACTOR = 0.50  # DAP-2 Sec 3 (ACI 318-19 Table 6.6.3.1.1(a))
AV_FACTOR = 5.0 / 6.0  # DAP-2 Sec 3

E_STEEL_KSI = 29000.0  # DAP-2 Sec 4
A_PRIME_KIP_IN = 1740.0  # DAP-2 Sec 4 (29,000 ksi * 0.72 in^2 / 12 in)

# --- Dead Loads & Equipment ---
ROOF_DL_PSF = 20.0  # A-101 Rev 3 Note 3
ROOF_OPENINGS = [
    # (id, xmin, xmax, ymin, ymax) from A-101 Rev 3 & S-201 Rev 2
    ("RO-1", 96.0, 156.0, 108.0, 148.0),  # 60x40 mechanical well
    ("RO-2", 36.0, 116.0, 36.0, 56.0),    # 80x20 skylight band
]

# M-601 Rev 3 RTU Schedule: (tag, x_ft, y_ft, weight_kips, phase)
RTUS = [
    ("RTU-1", 108.0, 156.0, 9.5, 1),
    ("RTU-2", 132.0, 156.0, 9.5, 1),
    ("RTU-3", 156.0, 132.0, 7.0, 1),
    ("RTU-4", 84.0, 132.0, 7.0, 1),
    ("RTU-5", 192.0, 60.0, 6.0, 1),
    ("RTU-6", 48.0, 150.0, 6.0, 1),
    ("RTU-7F", 204.0, 132.0, 8.0, 2),
    ("RTU-8F", 216.0, 108.0, 8.0, 2),
]

# --- As-Built Wall Openings & Segments (ERL-2026-08, RFI-041, ScanB, PC-301, PCS-014) ---
# Erected openings: (id, wall, start_ft, width_ft, z_bot_ft, z_top_ft)
AS_BUILT_OPENINGS = [
    ("D-1", "S", 18.0, 14.0, 0.0, 16.0),
    ("D-2", "S", 48.0, 14.0, 0.0, 16.0),
    ("D-3", "S", 78.0, 15.5, 0.0, 16.0),   # RFI-041 / ERL-2026-08 / ScanB (detailed 14.0)
    ("D-4", "S", 109.5, 14.0, 0.0, 16.0),  # RFI-041 / ERL-2026-08 / ScanB (detailed 108.0)
    ("D-5", "S", 138.0, 14.0, 0.0, 16.0),
    ("P-1", "S", 196.0, 4.0, 0.0, 8.0),
    ("P-2", "N", 24.0, 4.0, 0.0, 8.0),
    ("L-1", "N", 60.0, 12.0, 14.0, 24.0),  # spandrel (does not reach foundation)
    ("L-2", "N", 154.0, 16.0, 14.0, 24.0), # RFI-041 / ERL-2026-08 / ScanB (detailed 156..168)
    ("P-3", "W", 12.0, 4.0, 0.0, 8.0),
    ("EY-1", "W", 66.0, 44.0, 0.0, 20.0),  # RFI-041 / ERL-2026-08 / ScanB (detailed 40.0)
    ("D-6", "E", 72.0, 14.0, 0.0, 16.0),
    ("L-3", "E", 108.0, 12.0, 14.0, 24.0), # spandrel (does not reach foundation)
    ("P-4", "E", 150.0, 4.0, 0.0, 8.0),
]

# As-built wall segments (piers & spandrels) and panel widths within each segment
# Panel widths verified from PCS-014 + PC-101 + RFI-041/ERL-2026-08:
# Note on S-09/S-10 between D-4 (123.5) and D-5 (138.0) = 14.5 ft:
# Detailed was S-09 (10) + S-10 (6) = 16 ft; as-built is 14.5 ft -> [10.0, 4.5] (1 joint).
# Note on N-P3 between L-1 (72) and L-2 (154) = 82 ft:
# Detailed was 72..156 (84 ft: 8x10 + 4); L-2 moved 2 ft west -> 82 ft = [10,10,10,10,10,10,10,10,2] (8 joints).
# Note on N-S2 (L-2, 154..170 = 16 ft): [4, 10, 2] (2 joints) or [10, 6] -> PCS-014 has N-18(4), N-19(10), N-20(2).
# Note on N-P4 (170..240 = 70 ft): detailed was 168..240 (72 ft: 7x10 + 2); 170..240 = 7x10 (6 joints).
# Note on W-P3 (110..180 = 70 ft): detailed was 106..180 (74 ft: 7x10 + 4); EY-1 widened to 110 -> 7x10 (6 joints).
AS_BUILT_SEGMENTS = {
    "S": [
        {"id": "S-P1", "start": 0.0, "length": 18.0, "kind": "pier", "panels": [10.0, 8.0], "solid_frac": 1.0},
        {"id": "S-P2", "start": 32.0, "length": 16.0, "kind": "pier", "panels": [10.0, 6.0], "solid_frac": 1.0},
        {"id": "S-P3", "start": 62.0, "length": 16.0, "kind": "pier", "panels": [10.0, 6.0], "solid_frac": 1.0},
        {"id": "S-P4", "start": 93.5, "length": 16.0, "kind": "pier", "panels": [10.0, 6.0], "solid_frac": 1.0},
        {"id": "S-P5", "start": 123.5, "length": 14.5, "kind": "pier", "panels": [10.0, 4.5], "solid_frac": 1.0},
        {"id": "S-P6", "start": 152.0, "length": 44.0, "kind": "pier", "panels": [10.0, 10.0, 10.0, 10.0, 4.0], "solid_frac": 1.0},
        {"id": "S-P7", "start": 200.0, "length": 40.0, "kind": "pier", "panels": [10.0, 10.0, 10.0, 10.0], "solid_frac": 1.0},
    ],
    "N": [
        {"id": "N-P1", "start": 0.0, "length": 24.0, "kind": "pier", "panels": [10.0, 10.0, 4.0], "solid_frac": 1.0},
        {"id": "N-P2", "start": 28.0, "length": 32.0, "kind": "pier", "panels": [10.0, 10.0, 10.0, 2.0], "solid_frac": 1.0},
        {"id": "N-S1", "start": 60.0, "length": 12.0, "kind": "spandrel", "panels": [10.0, 2.0], "solid_frac": 18.0 / 28.0},
        {"id": "N-P3", "start": 72.0, "length": 82.0, "kind": "pier", "panels": [10.0]*8 + [2.0], "solid_frac": 1.0},
        {"id": "N-S2", "start": 154.0, "length": 16.0, "kind": "spandrel", "panels": [4.0, 10.0, 2.0], "solid_frac": 18.0 / 28.0},
        {"id": "N-P4", "start": 170.0, "length": 70.0, "kind": "pier", "panels": [10.0]*7, "solid_frac": 1.0},
    ],
    "W": [
        {"id": "W-P1", "start": 0.0, "length": 12.0, "kind": "pier", "panels": [10.0, 2.0], "solid_frac": 1.0},
        {"id": "W-P2", "start": 16.0, "length": 50.0, "kind": "pier", "panels": [10.0]*5, "solid_frac": 1.0},
        {"id": "W-P3", "start": 110.0, "length": 70.0, "kind": "pier", "panels": [10.0]*7, "solid_frac": 1.0},
    ],
    "E": [
        {"id": "E-P1", "start": 0.0, "length": 72.0, "kind": "pier", "panels": [10.0]*7 + [2.0], "solid_frac": 1.0},
        {"id": "E-P2", "start": 86.0, "length": 22.0, "kind": "pier", "panels": [10.0, 10.0, 2.0], "solid_frac": 1.0},
        {"id": "E-S1", "start": 108.0, "length": 12.0, "kind": "spandrel", "panels": [10.0, 2.0], "solid_frac": 18.0 / 28.0},
        {"id": "E-P3", "start": 120.0, "length": 30.0, "kind": "pier", "panels": [10.0, 10.0, 10.0], "solid_frac": 1.0},
        {"id": "E-P4", "start": 154.0, "length": 26.0, "kind": "pier", "panels": [10.0, 10.0, 6.0], "solid_frac": 1.0},
    ],
}

# Total erected precast panels from PCS-014 (for base tie-downs and SFRS detailing premium)
TOTAL_ERECTED_PANELS = 81  # PCS-014 rows 5..85: 19 S + 28 N + 15 W + 19 E

# --- Vendor Catalogues & Cost Rates ---
# BDS-2026 Table 4 + PROC-114
DECK_PATTERNS = {
    "P1": {"Sn_plf": 555.0, "G_prime_kip_in": 18.0, "rate_psf": 0.86},
    "P2": {"Sn_plf": 790.0, "G_prime_kip_in": 26.5, "rate_psf": 1.14},
    "P3": {"Sn_plf": 1105.0, "G_prime_kip_in": 38.0, "rate_psf": 1.52},
    "P4": {"Sn_plf": 1420.0, "G_prime_kip_in": 49.0, "rate_psf": 1.93},
    "P5": {"Sn_plf": 1835.0, "G_prime_kip_in": 61.0, "rate_psf": 2.47},
}
PHI_DECK = 0.60  # BDS-2026 Table 4 (AISI S310 mechanically fastened LRFD)
OMEGA_DECK = 2.55  # BDS-2026 Table 4 (ASD)

# RPC Precast Connections Catalogue Rev 3 + PROC-114
PHI_CONN = 0.75  # RPC Catalogue Sec 2 & 7 (LRFD)
FS_CONN_ASD = 2.0  # RPC Catalogue Sec 2 & 7 (ASD)

JOINT_CONNECTORS = {
    "JC0": {"Vn_kip": 0.0, "k_kip_in": 0.0, "rate_each": 0.0, "qual": "isolated"},
    "JC1": {"Vn_kip": 24.0, "k_kip_in": 210.0, "rate_each": 385.0, "qual": "intermediate_precast"},
    "JC2": {"Vn_kip": 40.0, "k_kip_in": 320.0, "rate_each": 610.0, "rate_note": "RPC-40", "qual": "intermediate_precast"},
    "JC3": {"Vn_kip": 60.0, "k_kip_in": 410.0, "rate_each": 1240.0, "qual": "special_precast"},
}

BASE_ANCHORS = {
    "BA1": {"Tn_kip": 44.0, "rate_each": 520.0},
    "BA2": {"Tn_kip": 88.0, "rate_each": 910.0},
    "BA3": {"Tn_kip": 168.0, "rate_each": 1680.0},
}

WALL_ANCHORS = {
    "WA1": {"Tn_kip": 9.4, "rate_each": 96.0},
    "WA2": {"Tn_kip": 18.6, "rate_each": 172.0},
    "WA3": {"Tn_kip": 31.0, "rate_each": 305.0},
}
WALL_ANCHOR_SPACINGS_FT = [4.0, 6.0, 8.0, 10.0]  # RPC Catalogue Sec 7

# Collector / Chord / Drag Strut members (PROC-114 + AISC areas)
COLLECTOR_MEMBERS = {
    "C0": {"A_in2": 0.0, "Fy_ksi": 0.0, "rate_plf": 0.0},
    "C1": {"A_in2": 2.86, "Fy_ksi": 36.0, "rate_plf": 11.40},   # L4x4x3/8 (A36)
    "C2": {"A_in2": 4.75, "Fy_ksi": 36.0, "rate_plf": 18.90},   # L6x4x1/2 (A36)
    "C3": {"A_in2": 9.13, "Fy_ksi": 50.0, "rate_plf": 36.20},   # W8x31 (A992)
    "C4": {"A_in2": 15.60, "Fy_ksi": 50.0, "rate_plf": 62.50},  # W12x53 (A992)
}

SFRS_PREMIUM_RATE = {
    "ordinary_precast": 940.0,
    "intermediate_precast": 1850.0,
    "special_precast": 4120.0,
}

CAPITAL_CAP_USD = 395000.0  # PROC-114 cell / row 27, OBD-CDDC-B Sec 5.6

# --- Zone Definitions (S-201 Note 2) ---
ZONES = {
    "Z1": (0.0, 60.0, 0.0, 60.0),
    "Z2": (60.0, 120.0, 0.0, 60.0),
    "Z3": (120.0, 180.0, 0.0, 60.0),
    "Z4": (180.0, 240.0, 0.0, 60.0),
    "Z5": (0.0, 60.0, 60.0, 120.0),
    "Z6": (60.0, 120.0, 60.0, 120.0),
    "Z7": (120.0, 180.0, 60.0, 120.0),
    "Z8": (180.0, 240.0, 60.0, 120.0),
    "Z9": (0.0, 60.0, 120.0, 180.0),
    "Z10": (60.0, 120.0, 120.0, 180.0),
    "Z11": (120.0, 180.0, 120.0, 180.0),
    "Z12": (180.0, 240.0, 120.0, 180.0),
}

# --- Candidate Collector / Chord / Drag Strut Lines (S-201 Schedule) ---
# (id, orientation 'X'|'Y', fixed_coord_ft, start_ft, end_ft, kind, mesh_coord_ft)
# Note: OP-1* and OP-2* snap to 10-ft mesh boundary around RO-1 (100..160, 110..150) and RO-2 (40..120, 40..60)
COLLECTOR_SCHEDULE = [
    ("CH-S", "X", 0.0, 0.0, 240.0, "CHORD", 0.0),
    ("CH-N", "X", 180.0, 0.0, 240.0, "CHORD", 180.0),
    ("CH-W", "Y", 0.0, 0.0, 180.0, "CHORD", 0.0),
    ("CH-E", "Y", 240.0, 0.0, 180.0, "CHORD", 240.0),
    ("DR-S1", "X", 0.0, 0.0, 120.0, "DRAG", 0.0),
    ("DR-S2", "X", 0.0, 120.0, 240.0, "DRAG", 0.0),
    ("DR-N1", "X", 180.0, 0.0, 120.0, "DRAG", 180.0),
    ("DR-N2", "X", 180.0, 120.0, 240.0, "DRAG", 180.0),
    ("DR-W1", "Y", 0.0, 0.0, 90.0, "DRAG", 0.0),
    ("DR-W2", "Y", 0.0, 90.0, 180.0, "DRAG", 0.0),
    ("DR-E1", "Y", 240.0, 0.0, 90.0, "DRAG", 240.0),
    ("DR-E2", "Y", 240.0, 90.0, 180.0, "DRAG", 240.0),
    ("OP-1S", "X", 108.0, 96.0, 156.0, "OPENING", 110.0),
    ("OP-1N", "X", 148.0, 96.0, 156.0, "OPENING", 150.0),
    ("OP-1W", "Y", 96.0, 108.0, 148.0, "OPENING", 100.0),
    ("OP-1E", "Y", 156.0, 108.0, 148.0, "OPENING", 160.0),
    ("OP-2S", "X", 36.0, 36.0, 116.0, "OPENING", 40.0),
    ("OP-2N", "X", 56.0, 36.0, 116.0, "OPENING", 60.0),
    ("OP-2W", "Y", 36.0, 36.0, 56.0, "OPENING", 40.0),
    ("OP-2E", "Y", 116.0, 36.0, 56.0, "OPENING", 120.0),
]

# --- Load Cases (SDC-02 Sec 8) ---
LOAD_CASES = [
    ("S01", "X", +1, "base", False, "final"),
    ("S02", "X", -1, "base", False, "final"),
    ("S03", "Y", +1, "base", False, "final"),
    ("S04", "Y", -1, "base", False, "final"),
    ("S05", "X", +1, "base", True, "final"),
    ("S06", "Y", -1, "base", True, "final"),
    ("S07", "X", +1, "future", False, "final"),
    ("S08", "Y", +1, "future", False, "final"),
    ("S09", "X", -1, "future", True, "final"),
    ("S10", "Y", -1, "future", True, "final"),
    ("S11", "X", +1, "erection", False, "erection"),
    ("S12", "Y", -1, "erection", False, "erection"),
]

# --- Criteria Limits ---
DIAPHRAGM_DEFLECTION_LIMIT_IN = 4.0  # SDC-02 Sec 7 (applied to Cd*delta/Ie at top of wall)
STORY_DRIFT_LIMIT_RATIO = 0.015  # ASCE 7-22 Table 12.12-1 RC III "All other structures" (SDC-02 Sec 7)
SUBDIAPHRAGM_ASPECT_LIMIT = 2.5  # ASCE 7-22 Sec 12.11.2.2.1
MIN_ORTHOGONAL_WALL_COEFF_NOTE = 0.0  # placeholder
ERECTION_FACTOR = 0.5  # ERC-07 Sec 3 (ASCE 37-14 < 1 year)
ERECTION_X_CUTOFF_FT = 180.0  # ERC-07 Sec 4
MIN_BRACE_CAPACITY_KIP = 12.0  # ERC-07 Sec 2
MAX_BRACE_SPACING_FT = 20.0  # ERC-07 Sec 2
