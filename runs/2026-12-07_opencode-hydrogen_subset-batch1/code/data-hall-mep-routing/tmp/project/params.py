"""All architectural, structural, equipment, sprinkler, and MEP parameters
extracted from the 7-sheet drawing set (MDC-2026-014, Data Hall 1).
Every value cites its source sheet/schedule/note.
"""

# Room & Tile Grid (A-101 Plan & Notes 1, 3; A-602 General Construction Data)
HALL_LENGTH_X_MM = 27000.0        # A-101 overall W-E dimension
HALL_WIDTH_Y_MM = 21000.0         # A-101 overall S-N dimension
TILE_SIZE_MM = 600.0              # A-101 Note 3: 600 mm access floor tile grid

# Vertical Datums (A-301 Section 1, Details 2-4; A-602 General Construction Data & Detail 4)
FINISHED_FLOOR_Z_MM = 0.0         # A-602 General Construction Data: +/- 0
STRUCTURAL_SLAB_TOP_Z_MM = -900.0 # A-602: -900
ACCESS_FLOOR_THK_MM = 35.0        # A-602: 35 THK
PLENUM_CLEAR_BELOW_PANEL_MM = 20.0# A-301 Note 3 & Detail 2: 20 mm clear under panel (-55 max top)
UNDERFLOOR_MAX_Z_MM = -55.0       # A-602 Detail 4: -35 - 20 = -55
UNDERFLOOR_MIN_Z_MM = -900.0      # A-602 Detail 4: top of structural slab -900
MIN_CLEAR_HEIGHT_Z_MM = 2600.0    # A-602: +2600 ANSI/TIA-942
SOFFIT_Z_MM = 3600.0              # A-602: +3600 ceiling slab soffit
DEFLECTOR_OFFSET_MM = 25.4        # A-301 Detail 1: 25.4 mm below soffit
CEILING_DEFLECTOR_Z_MM = 3574.6   # A-301: 3600 - 25.4 = 3574.6 (A-602 Detail 4 rounds to 3575)
SPRINKLER_STANDOFF_MM = 460.0     # A-602 & F-101 Note 5: 460 mm clear below every deflector
OVERHEAD_MAX_Z_MM = 3114.6        # 3574.6 - 460.0 (using 3110 mm max for safe margin vs 3114.6 & 3115)

# Structural Columns (A-101 Plan & Structural Grid; A-301 Note 4; F-101 Detail 2)
COLUMN_WIDTH_MM = 600.0           # A-101 / F-101 Detail 2: 600 x 600 mm column on tile grid
COLUMN_DEPTH_MM = 600.0
COLUMN_HEIGHT_MM = 3600.0         # A-301 Note 4: 0 to +3600 soffit
COLUMN_CENTERS = [
    ("COL-A1", 8400.0, 8400.0),
    ("COL-B1", 16800.0, 8400.0),
    ("COL-C1", 25200.0, 8400.0),
    ("COL-A2", 8400.0, 16800.0),
    ("COL-B2", 16800.0, 16800.0),
    ("COL-C2", 25200.0, 16800.0),
]

# Cabinet Types (A-601 Cabinet Type Schedule; A-602 Detail 5)
CABINET_TYPES = {
    "C1": {"width": 600.0, "depth": 1200.0, "height": 2000.0, "ru": 42, "kw": 8.0, "load_kg": 1363.0},
    "N1": {"width": 800.0, "depth": 1200.0, "height": 2000.0, "ru": 42, "kw": 8.0, "load_kg": 1363.0},
}

# Cross Aisle (A-101 Note 5; A-601 Cabinet Schedule & Detail 5)
# East edge of cross aisle is common to every row at x = 11400 mm (tile T = col 20 -> 19*600 = 11400).
CA_EAST_X_MM = 11400.0

# Cabinet Rows (A-601 Cabinet Schedule & Note 3)
# Tokens: (count, kind) where kind in {'C1', 'N1', 'CU', 'SP', 'OMIT600', 'CA'}
ROW_SPECS = [
    {
        "row": "A", "y0": 4 * 600.0, "facing": "SOUTH",
        "west_tokens": [(4, "C1"), (1, "CU"), (3, "C1"), (1, "N1"), (3, "C1"), (1, "CU")],
        "east_tokens": [(6, "C1"), (1, "SP"), (1, "CU"), (5, "C1")],
    },
    {
        "row": "B", "y0": 9 * 600.0, "facing": "NORTH",
        "west_tokens": [(4, "C1"), (1, "CU"), (5, "C1"), (2, "N1"), (1, "CU")],
        "east_tokens": [(7, "C1"), (1, "SP"), (1, "CU"), (5, "C1")],
    },
    {
        "row": "C", "y0": 13 * 600.0, "facing": "SOUTH",
        "west_tokens": [(3, "C1"), (1, "CU"), (6, "C1"), (2, "OMIT600"), (1, "CU")],
        "east_tokens": [(1, "N1"), (4, "C1"), (1, "CU"), (1, "SP"), (1, "C1"), (2, "OMIT600"), (3, "C1")],
    },
    {
        "row": "D", "y0": 18 * 600.0, "facing": "NORTH",
        "west_tokens": [(4, "C1"), (1, "CU"), (3, "C1"), (2, "N1"), (2, "C1"), (1, "CU")],
        "east_tokens": [(7, "C1"), (1, "SP"), (1, "CU"), (5, "C1")],
    },
    {
        "row": "E", "y0": 22 * 600.0, "facing": "SOUTH",
        "west_tokens": [(4, "C1"), (1, "CU"), (5, "C1"), (1, "N1"), (1, "C1"), (1, "CU")],
        "east_tokens": [(6, "C1"), (1, "SP"), (1, "CU"), (5, "C1")],
    },
    {
        "row": "F", "y0": 27 * 600.0, "facing": "NORTH",
        "west_tokens": [(4, "C1"), (1, "CU"), (5, "C1"), (2, "OMIT600"), (1, "CU")],
        "east_tokens": [(2, "N1"), (5, "C1"), (1, "SP"), (1, "OMIT600"), (1, "CU"), (4, "C1")],
    },
]
ROW_START_X_MM = 3 * 600.0        # First tile col D = 4 -> x0 = 1800 mm

# CRAH Schedules (A-601 CRAH Schedule)
INROW_CRAH_SPEC = {"width": 600.0, "depth": 1200.0, "height": 2000.0, "kw": 50.0, "airflow_m3h": 9000.0, "service": "CHILLED WATER, DN50"}
PERIM_CRAH_SPEC = {"width": 1200.0, "depth": 900.0, "height": 2000.0, "kw": 100.0, "airflow_m3h": 20000.0, "service": "CHILLED WATER, DN100", "facing": "NORTH"}
PERIM_CRAHS = [
    ("CRAH-01", "B01", 1 * 600.0, 0.0),
    ("CRAH-02", "P01", 15 * 600.0, 0.0),
    ("CRAH-03", "AC01", 28 * 600.0, 0.0),
    ("CRAH-04", "AQ01", 42 * 600.0, 0.0),
]

# PDUs (A-601 PDU Schedule; A-101 Note 8; E-101 Note 7)
PDU_SPEC = {"width": 762.0, "depth": 813.0, "height": 1959.0, "rating_kva": 225.0, "working_space": 900.0, "dedicated_above": 1800.0}
PDUS = [
    # (tag, row, tile, x0, y0, facing) - front flush with served row front face
    ("PDU-01", "A", "AJ05", 35 * 600.0, 2400.0, "SOUTH"),
    ("PDU-02", "B", "AK10", 36 * 600.0, 6600.0 - 813.0, "NORTH"),
    ("PDU-03", "C", "AJ14", 35 * 600.0, 7800.0, "SOUTH"),
    ("PDU-04", "D", "AK19", 36 * 600.0, 12000.0 - 813.0, "NORTH"),
    ("PDU-05", "E", "AJ23", 35 * 600.0, 13200.0, "SOUTH"),
    ("PDU-06", "F", "AK28", 36 * 600.0, 17400.0 - 813.0, "NORTH"),
]

# Cold-Aisle Containment (A-602 Schedule; A-301 Detail 3; A-101 Detail 2)
CAC_ROOF_WIDTH_MM = 1400.0        # 1200 aisle + 100 overhang each side
CAC_ROOF_THK_MM = 55.5
CAC_ROOF_UNDERSIDE_Z_MM = 2000.0
CAC_DOOR_THK_MM = 60.0
CAC_DOOR_WIDTH_MM = 1200.0        # clear cold aisle width
CAC_DOOR_HEIGHT_MM = 2055.5
CAC_AISLES = [
    {
        "tag": "CAC-BC", "rows": "ROWS B / C", "y_aisle_min": 6600.0, "y_aisle_max": 7800.0,
        "panels": [("CAC-BC-W", 1800.0, 10200.0), ("CAC-BC-E", 11400.0, 19800.0)],
        "doors": [("CAC-BC-D1", 1740.0, 1800.0), ("CAC-BC-D2", 10200.0, 10260.0),
                  ("CAC-BC-D3", 11340.0, 11400.0), ("CAC-BC-D4", 19800.0, 19860.0)],
    },
    {
        "tag": "CAC-DE", "rows": "ROWS D / E", "y_aisle_min": 12000.0, "y_aisle_max": 13200.0,
        "panels": [("CAC-DE-W", 1800.0, 10200.0), ("CAC-DE-E", 11400.0, 19800.0)],
        "doors": [("CAC-DE-D1", 1740.0, 1800.0), ("CAC-DE-D2", 10200.0, 10260.0),
                  ("CAC-DE-D3", 11340.0, 11400.0), ("CAC-DE-D4", 19800.0, 19860.0)],
    },
]

# Sprinklers (F-101 Plan & Coverage Check; A-301 Details 1, 3)
SPRINKLER_RADIUS_MM = 40.0
CEILING_HEAD_RELOCATIONS = {
    (16500.0, 16500.0): (16425.0, 16500.0),  # relocated clear of COL-B2 [16500..17100, 16500..17100]
    (25500.0, 16500.0): (25500.0, 16425.0),  # relocated clear of COL-C2 [24900..25500, 16500..17100]
}
IN_AISLE_DEFLECTOR_Z_MM = 1890.0  # A-301 Detail 3: 110 below 2000 roof underside
IN_AISLE_X_POSITIONS = [
    2300.0, 2300.0 + 7400.0 / 3.0, 2300.0 + 14800.0 / 3.0, 9700.0,
    11900.0, 11900.0 + 7400.0 / 3.0, 11900.0 + 14800.0 / 3.0, 19300.0,
]

# Service Entries & Pathway Sections (E-101, M-101, A-602)
SERVICE_ENTRY_XY_MM = (0.0, 9900.0)
CT_WIDTH_MM = 683.0               # A-602 & E-101 Note 5
CT_HEIGHT_MM = 127.0
BW_WIDTH_MM = 128.0               # A-602 & E-101 Note 4
BW_HEIGHT_MM = 147.0
CHW_BARE_OD_MM = 114.3            # A-602 & M-101 Note 4
CHW_INSUL_THK_MM = 25.4           # Task prompt & ASHRAE 90.1 (jacketed to ASTM C585 168.3 OD)
CHW_INSUL_OD_MM = 168.3           # M-101 Note 4: coordinate 168.3 mm OD for clash

# Coordinated Route Elevations (centreline Z in mm)
CT_Z_CENTER_MM = -136.5           # Under-floor: [-200.0, -73.0], 38 mm clear below -35 panel
CHW_Z_CENTER_MM = 2694.15         # Overhead Tier 1: [2610.0, 2778.3], >= 2600 headroom
BW_Z_CENTER_MM = 2953.5           # Overhead Tier 2: [2880.0, 3027.0], 547.6 mm below 3574.6 deflector
TRUNK_X_MM = 1000.0               # West service strip (0..1800)
HOT_AISLE_YS_MM = [4500.0, 9900.0, 15300.0]
HEADER_END_X_MM = 17500.0         # Covers >=85% of every row directly and reaches CRAH-F03 (17500)
PERIM_HEADER_Y_MM = 450.0         # Centerline of perimeter CRAHs
PERIM_HEADER_END_X_MM = 25800.0   # Centerline of CRAH-04
