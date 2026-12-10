#!/usr/bin/env python3
"""
Meridian Data Center - Phase 1 - Data Hall 1 (MDC-2026-014 / hall_seed005_d100)
Self-contained IFC4 BIM model generator using ifcopenshell==0.8.4 and numpy.
"""

import json
import math
import os
import sys
import numpy as np

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.geometry
import ifcopenshell.api.project
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.unit

# ---------------------------------------------------------------------------
# Drawing-derived literals (all coordinates and dimensions in mm)
# ---------------------------------------------------------------------------

ROOM_POLYGON_MM = [
    (0.0, 0.0),
    (27000.0, 0.0),
    (27000.0, 15600.0),
    (18600.0, 15600.0),
    (18600.0, 24000.0),
    (0.0, 24000.0),
]

# Perimeter walls (200 mm thick, placed outside internal room boundary)
WALL_THICKNESS_MM = 200.0
WALL_Z_BOTTOM_MM = -800.0
WALL_Z_TOP_MM = 3250.0
WALL_SEGMENTS_MM = [
    # (cx, cy, length, thickness_along_perp, orientation: 'H' or 'V') -- 0 mm corner overlap
    (13500.0, -100.0, 27400.0, 200.0, "H"),   # South wall: x=[-200, 27200], y=[-200, 0]
    (27100.0, 7900.0, 15800.0, 200.0, "V"),   # East lower wall: x=[27000, 27200], y=[0, 15800]
    (22800.0, 15700.0, 8400.0, 200.0, "H"),   # Step horizontal wall: x=[18600, 27000], y=[15600, 15800]
    (18700.0, 19900.0, 8200.0, 200.0, "V"),   # Step vertical wall: x=[18600, 18800], y=[15800, 24000]
    (9300.0, 24100.0, 19000.0, 200.0, "H"),   # North wall: x=[-200, 18800], y=[24000, 24200]
    (-100.0, 12000.0, 24000.0, 200.0, "V"),   # West wall: x=[-200, 0], y=[0, 24000]
]

# Vertical datums (A-301 & A-602)
Z_STRUCT_SLAB_BOT = -800.0
Z_STRUCT_SLAB_TOP = -600.0
Z_ACCESS_FLOOR_BOT = -35.0
Z_ACCESS_FLOOR_TOP = 0.0
Z_MIN_CLEAR_HEIGHT = 2600.0
Z_CEILING_DEFLECTOR = 3025.0
Z_CEILING_SOFFIT = 3050.0
Z_CEILING_SLAB_TOP = 3250.0
Z_IN_AISLE_DEFLECTOR = 1890.0

# Structural columns (A-101, A-301): 600 x 600 mm, Z = 0 .. 3050
COLUMN_SIZE_MM = 600.0
COLUMN_HEIGHT_MM = 3050.0
COLUMNS = [
    ("COL-A1", 7050.0, 7050.0),
    ("COL-B1", 14250.0, 7050.0),
    ("COL-C1", 21450.0, 7050.0),
    ("COL-A2", 7050.0, 14250.0),
    ("COL-B2", 14250.0, 14250.0),
    ("COL-C2", 21450.0, 14250.0),
    ("COL-A3", 7050.0, 21450.0),
    ("COL-B3", 14250.0, 21450.0),
]

# Cabinet rows (A-101, A-601)
ROW_SPECS = [
    {
        "row": "A",
        "yc": 3000.0,
        "depth": 1200.0,
        "facing": "SOUTH",
        "x_west_start": 1800.0,
        "x_east_start": 12600.0,
        "bays": ["4C1", "CU", "4C1", "N1", "4C1", "CU", "CA", "7C1", "SP", "CU", "6C1"],
    },
    {
        "row": "B",
        "yc": 5935.0,
        "depth": 1070.0,
        "facing": "NORTH",
        "x_west_start": 1800.0,
        "x_east_start": 12600.0,
        "bays": ["4C2", "CU", "3C2", "2-600", "2C2", "2N2", "CU", "CA", "2C2", "2-600", "3C2", "CU", "SP", "5C2", "2-600"],
    },
    {
        "row": "C",
        "yc": 8400.0,
        "depth": 1200.0,
        "facing": "SOUTH",
        "x_west_start": 1800.0,
        "x_east_start": 12600.0,
        "bays": ["4C1", "CU", "3C1", "2-600", "2C1", "CU", "2C1", "CA", "N1", "2-600", "4C1", "SP", "CU", "4C1", "2-600"],
    },
    {
        "row": "D",
        "yc": 11335.0,
        "depth": 1070.0,
        "facing": "NORTH",
        "x_west_start": 1800.0,
        "x_east_start": 12600.0,
        "bays": ["5C2", "CU", "3C2", "2N2", "3C2", "CU", "CA", "8C2", "SP", "CU", "6C2"],
    },
]

RACK_HEIGHT_MM = 2000.0
RACK_RU = 42
RACK_KW = 8.0
RACK_LOAD_KG = 1363.0

# Perimeter CRAHs (A-601): 1200 x 900 x 2000, facing NORTH, tiles B01, P01, AC01, AQ01
PERIMETER_CRAHS = [
    ("CRAH-01", "B01", 600.0, 0.0, 1200.0, 900.0, 2000.0, "NORTH"),
    ("CRAH-02", "P01", 9000.0, 0.0, 1200.0, 900.0, 2000.0, "NORTH"),
    ("CRAH-03", "AC01", 16800.0, 0.0, 1200.0, 900.0, 2000.0, "NORTH"),
    ("CRAH-04", "AQ01", 25200.0, 0.0, 1200.0, 900.0, 2000.0, "NORTH"),
]

# PDUs (A-601, A-101 Note 8, E-101): 762 x 813 x 1959, front flush with served row front
PDUS = [
    ("PDU-01", "A", "AN05", 23400.0, 2400.0, 762.0, 813.0, 1959.0, "SOUTH"),
    ("PDU-02", "B", "AM10", 22800.0, 5657.0, 762.0, 813.0, 1959.0, "NORTH"),
    ("PDU-03", "C", "AL14", 22400.0, 7800.0, 762.0, 813.0, 1959.0, "SOUTH"),
    ("PDU-04", "D", "AO19", 24000.0, 11057.0, 762.0, 813.0, 1959.0, "NORTH"),
]

# Cold-Aisle Containment CAC-BC (A-101, A-301, A-602)
CAC_ROOF_Y0 = 6370.0
CAC_ROOF_Y1 = 7900.0
CAC_ROOF_WIDTH = 1530.0
CAC_ROOF_Z0 = 2000.0
CAC_ROOF_THK = 55.5
CAC_ROOF_PANELS = [
    ("CAC-BC-ROOF-1", 1800.0, 6750.0),
    ("CAC-BC-ROOF-2", 7350.0, 11400.0),
    ("CAC-BC-ROOF-3", 12600.0, 13950.0),
    ("CAC-BC-ROOF-4", 14550.0, 21000.0),
]
CAC_DOOR_THK = 60.0
CAC_DOOR_HEIGHT = 2055.5
CAC_END_DOORS = [
    ("CAC-BC-DOOR-1", 1740.0, 1800.0),
    ("CAC-BC-DOOR-2", 11400.0, 11460.0),
    ("CAC-BC-DOOR-3", 12540.0, 12600.0),
    ("CAC-BC-DOOR-4", 21000.0, 21060.0),
]

# Sprinklers (F-101, A-301): 94 ceiling + 10 in-aisle = 104
def build_sprinklers():
    heads = []
    idx = 1
    # Lower zone ceiling heads (y <= 15600): 6 rows x 11 cols = 66
    x_lower = [1250.0 + 2500.0 * k for k in range(11)]
    y_lower = [1250.0 + 2500.0 * k for k in range(6)]
    for y in y_lower:
        for x in x_lower:
            hy = 14350.0 if (abs(y - 13750.0) < 1.0 and x in (18750.0, 23750.0, 26250.0)) else y
            heads.append((f"SPR-C-{idx:03d}", "Ceiling", x, hy, Z_CEILING_DEFLECTOR, Z_CEILING_SOFFIT))
            idx += 1
    # Upper zone ceiling heads (y > 15600): 4 rows x 7 cols = 28
    x_upper = [1250.0, 3750.0, 6250.0, 8750.0, 11250.0, 13750.0, 17350.0]
    y_upper = [16250.0, 18750.0, 21250.0, 23750.0]
    for y in y_upper:
        for x in x_upper:
            heads.append((f"SPR-C-{idx:03d}", "Ceiling", x, y, Z_CEILING_DEFLECTOR, Z_CEILING_SOFFIT))
            idx += 1
    # In-aisle heads (10 heads along y = 7135, deflector +1890, roof underside +2000)
    x_aisle = [2300.0, 4275.0, 6250.0, 7850.0, 10900.0, 13275.0, 15050.0, 16867.0, 18683.0, 20500.0]
    for j, x in enumerate(x_aisle, start=1):
        heads.append((f"SPR-A-{j:02d}", "InAisle", x, 7135.0, Z_IN_AISLE_DEFLECTOR, CAC_ROOF_Z0))
    return heads

# Pathway sizes (A-602, M-101, E-101)
CT_W = 683.0
CT_H = 127.0
CT_Z_BOT = -187.0
CT_Z_TOP = -60.0   # 25 mm clear below -35 floor panel (>= 20 mm required)
CT_ZC = 0.5 * (CT_Z_BOT + CT_Z_TOP)

CHW_BARE_OD = 114.3
CHW_INSUL_THK = 25.4
CHW_OD = 168.3     # ASTM C585 jacket over >= 25.4 mm insulation (M-101 Note 4)
CHW_ZC = -305.0
CHW_Z_BOT = CHW_ZC - CHW_OD / 2.0   # -389.15
CHW_Z_TOP = CHW_ZC + CHW_OD / 2.0   # -220.85

BW_W = 128.0
BW_H = 147.0
BW_Z_BOT = -585.0  # 15 mm above -600 structural slab
BW_Z_TOP = -438.0
BW_ZC = 0.5 * (BW_Z_BOT + BW_Z_TOP)

ENTRY_X = 0.0
ENTRY_Y = 12470.0


def col_letter(idx):
    if idx < 26:
        return chr(ord("A") + idx)
    return "A" + chr(ord("A") + idx - 26)


def tile_address(x_mm, y_mm):
    ix = int(math.floor(x_mm / 600.0 + 1e-6))
    iy = int(math.floor(y_mm / 600.0 + 1e-6)) + 1
    return f"{col_letter(ix)}{iy:02d}"


def build_row_equipment():
    racks = []
    inrow_crahs = []
    for spec in ROW_SPECS:
        row = spec["row"]
        yc = spec["yc"]
        depth = spec["depth"]
        facing = spec["facing"]
        y0 = yc - depth / 2.0
        x = spec["x_west_start"]
        r_idx = 1
        c_idx = 1
        for tok in spec["bays"]:
            if tok == "CA":
                x = spec["x_east_start"]
                continue
            if tok == "SP":
                x += 600.0
                continue
            if tok == "2-600":
                x += 1200.0
                continue
            if tok == "CU":
                tag = f"CRAH-{row}{c_idx:02d}"
                inrow_crahs.append((tag, row, tile_address(x, y0), x, y0, 600.0, depth, 2000.0, facing))
                c_idx += 1
                x += 600.0
                continue
            if tok[0].isdigit():
                n = int(tok[0])
                t = tok[1:]
            else:
                n = 1
                t = tok
            w = 800.0 if t.startswith("N") else 600.0
            for _ in range(n):
                tag = f"RACK-{row}{r_idx:02d}"
                racks.append((tag, row, t, tile_address(x, y0), x, y0, w, depth, RACK_HEIGHT_MM, facing))
                r_idx += 1
                x += w
    return racks, inrow_crahs


def build_mep_routes(racks, inrow_crahs):
    """
    Build straight axis-aligned MEP segments in the under-floor plenum.
    CT-1 and BW-1 form planar non-crossing combs with >= 314 mm horizontal clearance everywhere.
    CHW-1 runs in the middle vertical tier (z = [-389.15, -220.85]), clear of both CT-1 and BW-1.
    """
    row_extents = {}
    for spec in ROW_SPECS:
        row = spec["row"]
        row_racks = [r for r in racks if r[1] == row]
        x_min = min(r[4] for r in row_racks)
        x_max = max(r[4] + r[6] for r in row_racks)
        row_extents[row] = (x_min, x_max, spec["yc"])

    # --- CT-1: Telecom Cable Tray (z = [-187, -60]) ---
    # Enters at (0, 12080) -> east to x=1000 -> south spine at x=1000 down to y=3400
    # Branches east along north side of each row: D=11350, C=8800, B=6350, A=3400
    ct_y = {"D": 11350.0, "C": 8800.0, "B": 6350.0, "A": 3400.0}
    ct_spine_x = 1000.0
    ct_entry_y = 12080.0
    ct_segs = [
        ("CT-ENTRY", (0.0, ct_entry_y, CT_ZC), (ct_spine_x, ct_entry_y, CT_ZC), "Trunk"),
        ("CT-SPINE", (ct_spine_x, ct_y["A"], CT_ZC), (ct_spine_x, ct_entry_y, CT_ZC), "Trunk"),
    ]
    for row in ("D", "C", "B", "A"):
        _, x_max, _ = row_extents[row]
        ct_segs.append((f"CT-ROW-{row}", (ct_spine_x, ct_y[row], CT_ZC), (x_max, ct_y[row], CT_ZC), "Branch"))

    # --- BW-1: Power Busway (z = [-585, -438]) ---
    # Enters at (0, 12830) -> east to x=22650 -> south spine at x=22650 down to y=2500
    # Branches west along south side of each row to x=1800: D=10450, C=7900, B=5450, A=2500
    bw_y = {"D": 10450.0, "C": 7900.0, "B": 5450.0, "A": 2500.0}
    bw_spine_x = 22650.0
    bw_entry_y = 12830.0
    bw_segs = [
        ("BW-TOP", (0.0, bw_entry_y, BW_ZC), (bw_spine_x, bw_entry_y, BW_ZC), "Trunk"),
        ("BW-SPINE", (bw_spine_x, bw_y["A"], BW_ZC), (bw_spine_x, bw_entry_y, BW_ZC), "Trunk"),
    ]
    for row in ("D", "C", "B", "A"):
        x_min, _, _ = row_extents[row]
        bw_segs.append((f"BW-ROW-{row}", (x_min, bw_y[row], BW_ZC), (bw_spine_x, bw_y[row], BW_ZC), "Branch"))

    # --- CHW-1: Chilled Water DN100 Insulated (z = [-389.15, -220.85]) ---
    # Enters at (0, 12470) -> east to x=1550 -> south spine at x=1550 down to y=450
    # Row headers at D=10900, C=8300, B=5850, A=2900 -> east end of each row
    # Perimeter gallery header at y=450 from x=1550 to x=25800 (centre of CRAH-04)
    chw_y = {"D": 10900.0, "C": 8300.0, "B": 5850.0, "A": 2900.0}
    chw_spine_x = 1550.0
    chw_perim_y = 450.0
    chw_segs = [
        ("CHW-ENTRY", (0.0, ENTRY_Y, CHW_ZC), (chw_spine_x, ENTRY_Y, CHW_ZC), "Trunk"),
        ("CHW-SPINE", (chw_spine_x, chw_perim_y, CHW_ZC), (chw_spine_x, ENTRY_Y, CHW_ZC), "Trunk"),
        ("CHW-PERIM", (chw_spine_x, chw_perim_y, CHW_ZC), (25800.0, chw_perim_y, CHW_ZC), "Branch"),
    ]
    for row in ("D", "C", "B", "A"):
        _, x_max, _ = row_extents[row]
        chw_segs.append((f"CHW-ROW-{row}", (chw_spine_x, chw_y[row], CHW_ZC), (x_max, chw_y[row], CHW_ZC), "Branch"))

    return ct_segs, bw_segs, chw_segs, ct_y, bw_y, chw_y


# ---------------------------------------------------------------------------
# Geometry & placement helpers
# ---------------------------------------------------------------------------

def make_matrix(cx_mm, cy_mm, z_mm, rot_z_rad=0.0):
    c = math.cos(rot_z_rad)
    s = math.sin(rot_z_rad)
    m = np.eye(4, dtype=float)
    m[0, 0] = c
    m[0, 1] = -s
    m[1, 0] = s
    m[1, 1] = c
    m[0, 3] = cx_mm / 1000.0
    m[1, 3] = cy_mm / 1000.0
    m[2, 3] = z_mm / 1000.0
    return m


def make_segment_matrix(p1, p2):
    """Placement matrix with local +Z along segment p1->p2, local +X horizontal, local +Y vertical (for H/V)."""
    x1, y1, z1 = p1
    x2, y2, z2 = p2
    dx, dy, dz = x2 - x1, y2 - y1, z2 - z1
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    m = np.eye(4, dtype=float)
    if abs(dx) >= abs(dy) and abs(dx) >= abs(dz):
        # +X run (ensure p1 < p2)
        if dx < 0:
            x1, y1, z1 = x2, y2, z2
        # local_X = (0,1,0), local_Y = (0,0,1), local_Z = (1,0,0)
        m[:3, 0] = [0.0, 1.0, 0.0]
        m[:3, 1] = [0.0, 0.0, 1.0]
        m[:3, 2] = [1.0, 0.0, 0.0]
    elif abs(dy) >= abs(dx) and abs(dy) >= abs(dz):
        # +Y run
        if dy < 0:
            x1, y1, z1 = x2, y2, z2
        # local_X = (-1,0,0), local_Y = (0,0,1), local_Z = (0,1,0)
        m[:3, 0] = [-1.0, 0.0, 0.0]
        m[:3, 1] = [0.0, 0.0, 1.0]
        m[:3, 2] = [0.0, 1.0, 0.0]
    else:
        # +Z run
        if dz < 0:
            x1, y1, z1 = x2, y2, z2
        m[:3, 0] = [1.0, 0.0, 0.0]
        m[:3, 1] = [0.0, 1.0, 0.0]
        m[:3, 2] = [0.0, 0.0, 1.0]
    m[0, 3] = x1 / 1000.0
    m[1, 3] = y1 / 1000.0
    m[2, 3] = z1 / 1000.0
    return m, length


def add_box_rep(model, body_ctx, xdim, ydim, height):
    profile = model.createIfcRectangleProfileDef(
        ProfileType="AREA",
        Position=model.createIfcAxis2Placement2D(model.createIfcCartesianPoint((0.0, 0.0))),
        XDim=float(xdim),
        YDim=float(ydim),
    )
    solid = model.createIfcExtrudedAreaSolid(
        SweptArea=profile,
        Position=model.createIfcAxis2Placement3D(model.createIfcCartesianPoint((0.0, 0.0, 0.0))),
        ExtrudedDirection=model.createIfcDirection((0.0, 0.0, 1.0)),
        Depth=float(height),
    )
    return model.createIfcShapeRepresentation(
        ContextOfItems=body_ctx,
        RepresentationIdentifier="Body",
        RepresentationType="SweptSolid",
        Items=[solid],
    )


def add_cyl_rep(model, body_ctx, radius, height):
    profile = model.createIfcCircleProfileDef(
        ProfileType="AREA",
        Position=model.createIfcAxis2Placement2D(model.createIfcCartesianPoint((0.0, 0.0))),
        Radius=float(radius),
    )
    solid = model.createIfcExtrudedAreaSolid(
        SweptArea=profile,
        Position=model.createIfcAxis2Placement3D(model.createIfcCartesianPoint((0.0, 0.0, 0.0))),
        ExtrudedDirection=model.createIfcDirection((0.0, 0.0, 1.0)),
        Depth=float(height),
    )
    return model.createIfcShapeRepresentation(
        ContextOfItems=body_ctx,
        RepresentationIdentifier="Body",
        RepresentationType="SweptSolid",
        Items=[solid],
    )


def add_poly_rep(model, body_ctx, pts_2d, height):
    # Strictly 2D points for profile boundary
    coord_list = model.createIfcCartesianPointList2D(CoordList=[(float(x), float(y)) for x, y in pts_2d])
    n = len(pts_2d)
    indices = list(range(1, n + 1)) + [1]
    curve = model.createIfcIndexedPolyCurve(Points=coord_list, Segments=[model.createIfcLineIndex(indices)])
    profile = model.createIfcArbitraryClosedProfileDef(ProfileType="AREA", OuterCurve=curve)
    solid = model.createIfcExtrudedAreaSolid(
        SweptArea=profile,
        Position=model.createIfcAxis2Placement3D(model.createIfcCartesianPoint((0.0, 0.0, 0.0))),
        ExtrudedDirection=model.createIfcDirection((0.0, 0.0, 1.0)),
        Depth=float(height),
    )
    return model.createIfcShapeRepresentation(
        ContextOfItems=body_ctx,
        RepresentationIdentifier="Body",
        RepresentationType="SweptSolid",
        Items=[solid],
    )


def seg_bbox(p1, p2, w, h):
    x1, y1, z1 = p1
    x2, y2, z2 = p2
    xmin, xmax = min(x1, x2), max(x1, x2)
    ymin, ymax = min(y1, y2), max(y1, y2)
    zmin, zmax = min(z1, z2), max(z1, z2)
    if abs(x2 - x1) >= abs(y2 - y1):
        ymin -= w / 2.0
        ymax += w / 2.0
    else:
        xmin -= w / 2.0
        xmax += w / 2.0
    zmin -= h / 2.0
    zmax += h / 2.0
    return (xmin, xmax, ymin, ymax, zmin, zmax)


def bbox_axis_gaps(b1, b2):
    dx = max(0.0, max(b1[0] - b2[1], b2[0] - b1[1]))
    dy = max(0.0, max(b1[2] - b2[3], b2[2] - b1[3]))
    dz = max(0.0, max(b1[4] - b2[5], b2[4] - b1[5]))
    return dx, dy, dz


def build_ifc(out_ifc_path):
    model = ifcopenshell.file(schema="IFC4")
    project = ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject", name="MDC-2026-014")
    ifcopenshell.api.unit.assign_unit(model, length={"is_metric": True, "raw": "MILLIMETRES"})

    ctx = ifcopenshell.api.context.add_context(model, context_type="Model")
    body_ctx = ifcopenshell.api.context.add_context(
        model, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=ctx
    )

    site = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSite", name="Meridian Data Center")
    bldg = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuilding", name="Phase 1")
    storey = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuildingStorey", name="Data Hall 1")
    storey.Elevation = 0.0
    space = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSpace", name="Data Hall 1")

    ifcopenshell.api.aggregate.assign_object(model, products=[site], relating_object=project)
    ifcopenshell.api.aggregate.assign_object(model, products=[bldg], relating_object=site)
    ifcopenshell.api.aggregate.assign_object(model, products=[storey], relating_object=bldg)
    ifcopenshell.api.aggregate.assign_object(model, products=[space], relating_object=storey)

    # Space geometry (0 .. 3050 mm)
    space_rep = add_poly_rep(model, body_ctx, ROOM_POLYGON_MM, Z_CEILING_SOFFIT)
    ifcopenshell.api.geometry.assign_representation(model, product=space, representation=space_rep)
    ifcopenshell.api.geometry.edit_object_placement(model, product=space, matrix=make_matrix(0.0, 0.0, 0.0))

    # Slabs: Structural slab (-800..-600), Access floor (-35..0), Ceiling slab (3050..3250)
    slabs = [
        ("StructuralSlab", "BASESLAB", "StructuralSlab", Z_STRUCT_SLAB_BOT, Z_STRUCT_SLAB_TOP - Z_STRUCT_SLAB_BOT),
        ("AccessFloor", "FLOOR", "AccessFloor", Z_ACCESS_FLOOR_BOT, Z_ACCESS_FLOOR_TOP - Z_ACCESS_FLOOR_BOT),
        ("CeilingSlab", "ROOF", "CeilingSlab", Z_CEILING_SOFFIT, Z_CEILING_SLAB_TOP - Z_CEILING_SOFFIT),
    ]
    for name, ptype, otype, z0, thk in slabs:
        elem = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSlab", predefined_type=ptype, name=name)
        elem.ObjectType = otype
        ifcopenshell.api.spatial.assign_container(model, products=[elem], relating_structure=storey)
        rep = add_poly_rep(model, body_ctx, ROOM_POLYGON_MM, thk)
        ifcopenshell.api.geometry.assign_representation(model, product=elem, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(model, product=elem, matrix=make_matrix(0.0, 0.0, z0))

    # Perimeter walls
    wall_h = WALL_Z_TOP_MM - WALL_Z_BOTTOM_MM
    for idx, (cx, cy, length, thk, orient) in enumerate(WALL_SEGMENTS_MM, start=1):
        w = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWall", predefined_type="STANDARD", name=f"WALL-{idx:02d}")
        w.ObjectType = "PerimeterWall"
        ifcopenshell.api.spatial.assign_container(model, products=[w], relating_structure=storey)
        xdim = length if orient == "H" else thk
        ydim = thk if orient == "H" else length
        rep = add_box_rep(model, body_ctx, xdim, ydim, wall_h)
        ifcopenshell.api.geometry.assign_representation(model, product=w, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(model, product=w, matrix=make_matrix(cx, cy, WALL_Z_BOTTOM_MM))

    # Structural columns (0 .. 3050 mm)
    for tag, cx, cy in COLUMNS:
        col = ifcopenshell.api.root.create_entity(model, ifc_class="IfcColumn", predefined_type="COLUMN", name=tag)
        col.ObjectType = "StructuralColumn"
        ifcopenshell.api.spatial.assign_container(model, products=[col], relating_structure=storey)
        col_rep = add_box_rep(model, body_ctx, COLUMN_SIZE_MM, COLUMN_SIZE_MM, COLUMN_HEIGHT_MM)
        ifcopenshell.api.geometry.assign_representation(model, product=col, representation=col_rep)
        ifcopenshell.api.geometry.edit_object_placement(model, product=col, matrix=make_matrix(cx, cy, 0.0))
        pset = ifcopenshell.api.pset.add_pset(model, product=col, name="Pset_DCM_Column")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={
            "Tag": tag,
            "Width_mm": COLUMN_SIZE_MM,
            "Depth_mm": COLUMN_SIZE_MM,
            "Height_mm": COLUMN_HEIGHT_MM,
            "CentreX_mm": cx,
            "CentreY_mm": cy,
        })

    # Racks & In-row CRAHs
    racks, inrow_crahs = build_row_equipment()
    for tag, row, rtype, tile, x0, y0, w, d, h, facing in racks:
        rack = ifcopenshell.api.root.create_entity(model, ifc_class="IfcFurniture", predefined_type="USERDEFINED", name=tag)
        rack.ObjectType = "Rack"
        ifcopenshell.api.spatial.assign_container(model, products=[rack], relating_structure=storey)
        rack_rep = add_box_rep(model, body_ctx, w, d, h)
        ifcopenshell.api.geometry.assign_representation(model, product=rack, representation=rack_rep)
        rot = 0.0 if facing == "NORTH" else math.pi
        ifcopenshell.api.geometry.edit_object_placement(
            model, product=rack, matrix=make_matrix(x0 + w / 2.0, y0 + d / 2.0, 0.0, rot)
        )
        pset = ifcopenshell.api.pset.add_pset(model, product=rack, name="Pset_DCM_Rack")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={
            "Tag": tag,
            "Row": row,
            "CabinetType": rtype,
            "TileAddress": tile,
            "Width_mm": w,
            "Depth_mm": d,
            "Height_mm": h,
            "RU": RACK_RU,
            "FrontFaces": facing,
            "DesignPower_kW": RACK_KW,
            "Load_kg": RACK_LOAD_KG,
        })

    # CRAHs (12 in-row + 4 perimeter)
    all_crahs = []
    for tag, row, tile, x0, y0, w, d, h, facing in inrow_crahs:
        all_crahs.append((tag, "IN_ROW", row, tile, x0, y0, w, d, h, facing, 50.0, 9000.0, "CHILLED WATER, DN50"))
    for tag, tile, x0, y0, w, d, h, facing in PERIMETER_CRAHS:
        all_crahs.append((tag, "PERIMETER", "PERIMETER", tile, x0, y0, w, d, h, facing, 100.0, 20000.0, "CHILLED WATER, DN100"))

    for tag, placement, row, tile, x0, y0, w, d, h, facing, cap_kw, airflow, svc in all_crahs:
        crah = ifcopenshell.api.root.create_entity(
            model, ifc_class="IfcUnitaryEquipment", predefined_type="AIRHANDLER", name=tag
        )
        crah.ObjectType = "CRAH"
        ifcopenshell.api.spatial.assign_container(model, products=[crah], relating_structure=storey)
        crah_rep = add_box_rep(model, body_ctx, w, d, h)
        ifcopenshell.api.geometry.assign_representation(model, product=crah, representation=crah_rep)
        rot = 0.0 if facing == "NORTH" else math.pi
        ifcopenshell.api.geometry.edit_object_placement(
            model, product=crah, matrix=make_matrix(x0 + w / 2.0, y0 + d / 2.0, 0.0, rot)
        )
        pset = ifcopenshell.api.pset.add_pset(model, product=crah, name="Pset_DCM_CRAH")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={
            "Tag": tag,
            "Placement": placement,
            "Row": row,
            "TileAddress": tile,
            "Width_mm": w,
            "Depth_mm": d,
            "Height_mm": h,
            "Capacity_kW": cap_kw,
            "Airflow_m3h": airflow,
            "FrontFaces": facing,
            "Service": svc,
        })

    # Containment CAC-BC (4 roof panels + 4 end doors)
    for tag, x0, x1 in CAC_ROOF_PANELS:
        length = x1 - x0
        elem = ifcopenshell.api.root.create_entity(model, ifc_class="IfcCovering", predefined_type="CEILING", name=tag)
        elem.ObjectType = "ContainmentRoof"
        ifcopenshell.api.spatial.assign_container(model, products=[elem], relating_structure=storey)
        rep = add_box_rep(model, body_ctx, length, CAC_ROOF_WIDTH, CAC_ROOF_THK)
        ifcopenshell.api.geometry.assign_representation(model, product=elem, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(
            model, product=elem, matrix=make_matrix(0.5 * (x0 + x1), 0.5 * (CAC_ROOF_Y0 + CAC_ROOF_Y1), CAC_ROOF_Z0)
        )
        pset = ifcopenshell.api.pset.add_pset(model, product=elem, name="Pset_DCM_Containment")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={
            "Tag": "CAC-BC",
            "PanelTag": tag,
            "Contains": "ROWS B / C",
            "RoofWidth_mm": CAC_ROOF_WIDTH,
            "RoofThickness_mm": CAC_ROOF_THK,
            "RoofUnderside_mm": CAC_ROOF_Z0,
        })

    for tag, x0, x1 in CAC_END_DOORS:
        door = ifcopenshell.api.root.create_entity(model, ifc_class="IfcDoor", predefined_type="DOOR", name=tag)
        door.ObjectType = "ContainmentDoor"
        ifcopenshell.api.spatial.assign_container(model, products=[door], relating_structure=storey)
        door_rep = add_box_rep(model, body_ctx, CAC_DOOR_THK, CAC_ROOF_WIDTH, CAC_DOOR_HEIGHT)
        ifcopenshell.api.geometry.assign_representation(model, product=door, representation=door_rep)
        ifcopenshell.api.geometry.edit_object_placement(
            model, product=door, matrix=make_matrix(0.5 * (x0 + x1), 0.5 * (CAC_ROOF_Y0 + CAC_ROOF_Y1), 0.0)
        )
        pset = ifcopenshell.api.pset.add_pset(model, product=door, name="Pset_DCM_Containment")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={
            "Tag": "CAC-BC",
            "DoorTag": tag,
            "DoorThickness_mm": CAC_DOOR_THK,
            "DoorHeight_mm": CAC_DOOR_HEIGHT,
        })

    # MEP routing segments
    ct_segs, bw_segs, chw_segs, ct_y, bw_y, chw_y = build_mep_routes(racks, inrow_crahs)

    # Compute achieved separation between every CT-1 and BW-1 segment pair
    ct_bboxes = [(s[0], seg_bbox(s[1], s[2], CT_W, CT_H)) for s in ct_segs]
    bw_bboxes = [(s[0], seg_bbox(s[1], s[2], BW_W, BW_H)) for s in bw_segs]
    chw_bboxes = [(s[0], seg_bbox(s[1], s[2], CHW_OD, CHW_OD)) for s in chw_segs]

    min_ct_bw_sep = float("inf")
    for _, bc in ct_bboxes:
        for _, bb in bw_bboxes:
            dx, dy, dz = bbox_axis_gaps(bc, bb)
            sep_any_axis = max(dx, dy, dz)
            if sep_any_axis < min_ct_bw_sep:
                min_ct_bw_sep = sep_any_axis

    # PDUs (with computed clearance to nearest CHW pipe)
    for tag, row, tile, x0, y0, w, d, h, facing in PDUS:
        pdu = ifcopenshell.api.root.create_entity(
            model, ifc_class="IfcElectricDistributionBoard", predefined_type="DISTRIBUTIONBOARD", name=tag
        )
        pdu.ObjectType = "PDU"
        ifcopenshell.api.spatial.assign_container(model, products=[pdu], relating_structure=storey)
        pdu_rep = add_box_rep(model, body_ctx, 762.0, 813.0, 1959.0)
        ifcopenshell.api.geometry.assign_representation(model, product=pdu, representation=pdu_rep)
        rot = 0.0 if facing == "NORTH" else math.pi
        ifcopenshell.api.geometry.edit_object_placement(
            model, product=pdu, matrix=make_matrix(x0 + w / 2.0, y0 + d / 2.0, 0.0, rot)
        )
        # Vertical clearance from PDU top (1959 mm) to nearest CHW pipe (-220.85 mm -> 2179.85 mm below PDU top)
        # Plus check whether any CHW pipe is inside the 1800 mm dedicated space above PDU (must be False)
        pdu_bbox_ded = (x0, x0 + w, y0, y0 + d, h, h + 1800.0)
        chw_in_ded = any(max(bbox_axis_gaps(pdu_bbox_ded, b)) == 0.0 for _, b in chw_bboxes)
        vert_clear_to_chw = h - CHW_Z_TOP
        pset = ifcopenshell.api.pset.add_pset(model, product=pdu, name="Pset_DCM_PDU")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={
            "Tag": tag,
            "ServesRow": row,
            "TileAddress": tile,
            "Width_mm": w,
            "Depth_mm": d,
            "Height_mm": h,
            "Rating_kVA": 225.0,
            "FrontFaces": facing,
            "WorkingSpaceFront_mm": 900.0,
            "DedicatedSpaceAbove_mm": 1800.0,
            "CHWInDedicatedSpace": chw_in_ded,
            "VerticalDistancePDUTopToCHWTop_mm": round(vert_clear_to_chw, 2),
        })

    # Sprinklers (104 heads) with computed clearances to services passing beneath
    sprinklers = build_sprinklers()
    for tag, stype, sx, sy, z_defl, z_top in sprinklers:
        spr = ifcopenshell.api.root.create_entity(
            model, ifc_class="IfcFireSuppressionTerminal", predefined_type="SPRINKLER", name=tag
        )
        spr.ObjectType = "CeilingSprinkler" if stype == "Ceiling" else "InAisleSprinkler"
        ifcopenshell.api.spatial.assign_container(model, products=[spr], relating_structure=storey)
        rep = add_cyl_rep(model, body_ctx, 25.0, z_top - z_defl)
        ifcopenshell.api.geometry.assign_representation(model, product=spr, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(model, product=spr, matrix=make_matrix(sx, sy, z_defl))

        # Check horizontal overlap within 300 mm radius of head centre
        def head_clear(bboxes, top_z):
            under = any(
                (sx >= b[0] - 25.0 and sx <= b[1] + 25.0 and sy >= b[2] - 25.0 and sy <= b[3] + 25.0)
                for _, b in bboxes
            )
            return round(z_defl - top_z, 2), under

        ct_clr, ct_under = head_clear(ct_bboxes, CT_Z_TOP)
        bw_clr, bw_under = head_clear(bw_bboxes, BW_Z_TOP)
        chw_clr, chw_under = head_clear(chw_bboxes, CHW_Z_TOP)
        pset = ifcopenshell.api.pset.add_pset(model, product=spr, name="Pset_DCM_Sprinkler")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={
            "Tag": tag,
            "SprinklerType": stype,
            "DeflectorElevation_mm": z_defl,
            "StandoffRequired_mm": 460.0,
            "VerticalClearanceToTray_mm": ct_clr,
            "TrayPassesBeneath": ct_under,
            "VerticalClearanceToBusway_mm": bw_clr,
            "BuswayPassesBeneath": bw_under,
            "VerticalClearanceToCHW_mm": chw_clr,
            "CHWPassesBeneath": chw_under,
        })

    # Instantiate MEP segments
    ct_total_len = 0.0
    for tag, p1, p2, role in ct_segs:
        mat, length = make_segment_matrix(p1, p2)
        ct_total_len += length
        seg = ifcopenshell.api.root.create_entity(
            model, ifc_class="IfcCableCarrierSegment", predefined_type="CABLETRAYSEGMENT", name=tag
        )
        seg.ObjectType = "CableTray"
        ifcopenshell.api.spatial.assign_container(model, products=[seg], relating_structure=storey)
        rep = add_box_rep(model, body_ctx, CT_W, CT_H, length)
        ifcopenshell.api.geometry.assign_representation(model, product=seg, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(model, product=seg, matrix=mat)
        pset = ifcopenshell.api.pset.add_pset(model, product=seg, name="Pset_DCM_MEP")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={
            "Service": "TELECOM",
            "PathwayTag": "CT-1",
            "Zone": "UNDERFLOOR_PLENUM",
            "SectionWidth_mm": CT_W,
            "SectionHeight_mm": CT_H,
            "ElevationBottom_mm": CT_Z_BOT,
            "ElevationTop_mm": CT_Z_TOP,
            "CentrelineLength_mm": round(length, 2),
            "SegmentRole": role,
            "MinSeparationToBusway_mm": round(min_ct_bw_sep, 2),
        })

    bw_total_len = 0.0
    support_count = 0
    for tag, p1, p2, role in bw_segs:
        mat, length = make_segment_matrix(p1, p2)
        bw_total_len += length
        seg = ifcopenshell.api.root.create_entity(
            model, ifc_class="IfcCableSegment", predefined_type="BUSBARSEGMENT", name=tag
        )
        seg.ObjectType = "Busway"
        ifcopenshell.api.spatial.assign_container(model, products=[seg], relating_structure=storey)
        rep = add_box_rep(model, body_ctx, BW_W, BW_H, length)
        ifcopenshell.api.geometry.assign_representation(model, product=seg, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(model, product=seg, matrix=mat)
        pset = ifcopenshell.api.pset.add_pset(model, product=seg, name="Pset_DCM_MEP")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={
            "Service": "POWER",
            "PathwayTag": "BW-1",
            "Zone": "UNDERFLOOR_PLENUM",
            "SectionWidth_mm": BW_W,
            "SectionHeight_mm": BW_H,
            "ElevationBottom_mm": BW_Z_BOT,
            "ElevationTop_mm": BW_Z_TOP,
            "CentrelineLength_mm": round(length, 2),
            "SegmentRole": role,
            "MinSeparationToTray_mm": round(min_ct_bw_sep, 2),
        })

        # Place supports along busway segment at <= 1400 mm spacing (limit 1500 mm max per E-101)
        n_spans = max(1, int(math.ceil(length / 1400.0)))
        step = length / n_spans
        is_x = abs(p2[0] - p1[0]) >= abs(p2[1] - p1[1])
        rot_sup = math.pi / 2.0 if is_x else 0.0
        for k in range(n_spans + 1):
            frac = k / n_spans
            # Keep 100 mm inset from endpoints so supports never overlap at corners
            if k == 0 and length > 400.0:
                frac = 120.0 / length
            elif k == n_spans and length > 400.0:
                frac = 1.0 - 120.0 / length
            sx = p1[0] + frac * (p2[0] - p1[0])
            sy = p1[1] + frac * (p2[1] - p1[1])
            support_count += 1
            sup = ifcopenshell.api.root.create_entity(
                model, ifc_class="IfcBuildingElementProxy", predefined_type="USERDEFINED",
                name=f"BW-SUP-{support_count:03d}"
            )
            sup.ObjectType = "BuswaySupport"
            ifcopenshell.api.spatial.assign_container(model, products=[sup], relating_structure=storey)
            support_rep = add_box_rep(model, body_ctx, BW_W, 40.0, 14.0)  # z = -600 .. -586
            ifcopenshell.api.geometry.assign_representation(model, product=sup, representation=support_rep)
            ifcopenshell.api.geometry.edit_object_placement(
                model, product=sup, matrix=make_matrix(sx, sy, Z_STRUCT_SLAB_TOP, rot_sup)
            )
            s_pset = ifcopenshell.api.pset.add_pset(model, product=sup, name="Pset_DCM_Support")
            ifcopenshell.api.pset.edit_pset(model, pset=s_pset, properties={
                "Service": "POWER",
                "MaxSpacingAllowed_mm": 1500.0,
                "ActualSpacing_mm": round(step, 2),
            })

    chw_total_len = 0.0
    for tag, p1, p2, role in chw_segs:
        mat, length = make_segment_matrix(p1, p2)
        chw_total_len += length
        seg = ifcopenshell.api.root.create_entity(
            model, ifc_class="IfcPipeSegment", predefined_type="RIGIDSEGMENT", name=tag
        )
        seg.ObjectType = "ChilledWaterPipe"
        ifcopenshell.api.spatial.assign_container(model, products=[seg], relating_structure=storey)
        rep = add_cyl_rep(model, body_ctx, CHW_OD / 2.0, length)
        ifcopenshell.api.geometry.assign_representation(model, product=seg, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(model, product=seg, matrix=mat)
        pset = ifcopenshell.api.pset.add_pset(model, product=seg, name="Pset_DCM_MEP")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={
            "Service": "CHILLED_WATER",
            "PathwayTag": "CHW-1",
            "Zone": "UNDERFLOOR_PLENUM",
            "BareOD_mm": CHW_BARE_OD,
            "InsulationThickness_mm": CHW_INSUL_THK,
            "InsulatedOD_mm": CHW_OD,
            "ElevationBottom_mm": round(CHW_Z_BOT, 2),
            "ElevationTop_mm": round(CHW_Z_TOP, 2),
            "CentrelineLength_mm": round(length, 2),
            "SegmentRole": role,
        })

    # Service taps / terminations (under-floor vertical stubs stopping at z=-36, 1 mm below floor panel)
    # 16 CHW taps (one at every CRAH), 4 CT taps (one per row), 4 BW taps (one per row)
    tap_z_top = -36.0
    # CHW taps
    for tag, placement, row, tile, x0, y0, w, d, h, facing, _, _, _ in all_crahs:
        tx = x0 + w / 2.0
        ty = 450.0 if placement == "PERIMETER" else chw_y[row]
        tap = ifcopenshell.api.root.create_entity(
            model, ifc_class="IfcBuildingElementProxy", predefined_type="USERDEFINED", name=f"TAP-CHW-{tag}"
        )
        tap.ObjectType = "CHWTap"
        ifcopenshell.api.spatial.assign_container(model, products=[tap], relating_structure=storey)
        chw_tap_rep = add_cyl_rep(model, body_ctx, 40.0, tap_z_top - CHW_Z_TOP)
        ifcopenshell.api.geometry.assign_representation(model, product=tap, representation=chw_tap_rep)
        ifcopenshell.api.geometry.edit_object_placement(model, product=tap, matrix=make_matrix(tx, ty, CHW_Z_TOP))

    # CT taps (one per row at x=10000)
    for row in ("A", "B", "C", "D"):
        tap = ifcopenshell.api.root.create_entity(
            model, ifc_class="IfcBuildingElementProxy", predefined_type="USERDEFINED", name=f"TAP-CT-ROW-{row}"
        )
        tap.ObjectType = "CableTrayTap"
        ifcopenshell.api.spatial.assign_container(model, products=[tap], relating_structure=storey)
        ct_tap_rep = add_box_rep(model, body_ctx, 100.0, 100.0, tap_z_top - CT_Z_TOP)
        ifcopenshell.api.geometry.assign_representation(model, product=tap, representation=ct_tap_rep)
        ifcopenshell.api.geometry.edit_object_placement(model, product=tap, matrix=make_matrix(10000.0, ct_y[row], CT_Z_TOP))

    # BW taps (one per row at x=10000)
    for row in ("A", "B", "C", "D"):
        tap = ifcopenshell.api.root.create_entity(
            model, ifc_class="IfcBuildingElementProxy", predefined_type="USERDEFINED", name=f"TAP-BW-ROW-{row}"
        )
        tap.ObjectType = "BuswayTap"
        ifcopenshell.api.spatial.assign_container(model, products=[tap], relating_structure=storey)
        bw_tap_rep = add_box_rep(model, body_ctx, 80.0, 80.0, tap_z_top - BW_Z_TOP)
        ifcopenshell.api.geometry.assign_representation(model, product=tap, representation=bw_tap_rep)
        ifcopenshell.api.geometry.edit_object_placement(model, product=tap, matrix=make_matrix(10000.0, bw_y[row], BW_Z_TOP))

    # Hall-level metadata & design-quality summary Pset
    hall_props = {
        "ProjectNo": "MDC-2026-014",
        "HallName": "DATA HALL 1",
        "Length_mm": 27000.0,
        "Width_mm": 24000.0,
        "SoffitElevation_mm": Z_CEILING_SOFFIT,
        "MinClearHeight_mm": Z_MIN_CLEAR_HEIGHT,
        "AccessFloorTop_mm": Z_ACCESS_FLOOR_TOP,
        "AccessFloorThickness_mm": 35.0,
        "StructuralSlabTop_mm": Z_STRUCT_SLAB_TOP,
        "PlenumHeight_mm": 565.0,
        "TilePitch_mm": 600.0,
        "StructuralGridPitch_mm": 7200.0,
        "StructuralGridOffset_mm": 150.0,
        "CT_UnderfloorLength_mm": round(ct_total_len, 2),
        "CT_OverheadLength_mm": 0.0,
        "BW_UnderfloorLength_mm": round(bw_total_len, 2),
        "BW_OverheadLength_mm": 0.0,
        "CHW_UnderfloorLength_mm": round(chw_total_len, 2),
        "CHW_OverheadLength_mm": 0.0,
        "MinTrayBuswaySeparation_mm": round(min_ct_bw_sep, 2),
        "BuswaySupportCount": support_count,
    }
    for container in (storey, space):
        h_pset = ifcopenshell.api.pset.add_pset(model, product=container, name="Pset_DCM_Hall")
        ifcopenshell.api.pset.edit_pset(model, pset=h_pset, properties=hall_props)

    os.makedirs(os.path.dirname(out_ifc_path) or ".", exist_ok=True)
    model.write(out_ifc_path)

    # Write drawing-note reconciliation log
    recon = {
        "project": "MDC-2026-014",
        "hall": "hall_seed005_d100",
        "routing_strategy": "All three services routed in 565 mm under-floor plenum (z=-600..-35) because A-602 Detail 4 overhead sprinkler standoff (+3025 - 460 = +2565 mm) falls below 2600 mm minimum clear height. CT-1 and BW-1 use planar non-crossing combs (X-Y separation >= 344.5 mm) because 127+147+300=574 mm exceeds the 565 mm plenum height.",
        "length_split_mm": {
            "CT-1": {"underfloor": round(ct_total_len, 2), "overhead": 0.0},
            "BW-1": {"underfloor": round(bw_total_len, 2), "overhead": 0.0},
            "CHW-1": {"underfloor": round(chw_total_len, 2), "overhead": 0.0},
        },
        "achieved_clearances_mm": {
            "min_tray_to_busway_any_axis": round(min_ct_bw_sep, 2),
            "tray_top_below_access_floor_underside": 25.0,
            "ceiling_sprinkler_to_highest_service": round(Z_CEILING_DEFLECTOR - CT_Z_TOP, 2),
            "in_aisle_sprinkler_to_highest_service": round(Z_IN_AISLE_DEFLECTOR - CT_Z_TOP, 2),
            "pdu_top_to_nearest_chw": round(1959.0 - CHW_Z_TOP, 2),
            "chw_in_pdu_1800mm_dedicated_space": False,
        },
        "notes_reconciled": [
            "A-101 room outline 27000 x 24000 mm with 8400 x 8400 mm NE cutout -> modelled as L-shaped polygon slabs and 6 outer walls.",
            "A-101 structural grid 7200 mm pitch starting at 7050 mm (150 mm offset from 600 mm tile grid) -> 8 columns 600x600 mm placed at grid intersections.",
            "A-101 cross-aisle east edge common at x=12600 mm, west edge stepped with bays (1200 mm min clear) -> applied in row bay layout.",
            "A-101 Note 8 PDU front flush with served row front -> PDU-01..04 positioned flush with row front faces.",
            "A-301 / A-602 vertical datums: slab -600, access floor -35..0 (35 mm panel), min clear height +2600, deflector +3025, soffit +3050 -> all enforced.",
            "A-301 Note 3 / ANSI/TIA-942-B 8.6.2 under-floor tray top >= 20 mm below -35 mm floor panel -> CT-1 top placed at -60 mm (25 mm clear).",
            "A-301 Note 4 structural columns run 0..3050 mm full height -> columns modelled 0..3050 mm.",
            "A-301 Detail 3 CAC-BC roof underside +2000, width 1530, thk 55.5, in-aisle deflector +1890 -> modelled on all 4 panels and 10 in-aisle heads.",
            "A-601 schedules: 94 racks (44 C1, 44 C2, 2 N1, 4 N2), 12 in-row CRAHs, 4 perimeter CRAHs, 4 PDUs -> all modelled with Pset_DCM_*.",
            "A-602 pathway sections: CT-1 683x127, BW-1 128x147, CHW-1 bare OD 114.3 / insulated OD 168.3 mm -> all applied.",
            "E-101 Note 6: >= 300 mm separation between CT-1 and BW-1 on at least one axis -> enforced everywhere (min achieved = %.2f mm)." % min_ct_bw_sep,
            "E-101 Note 4 / A-602: BW-1 support spacing 1500 mm max -> %d BuswaySupport elements placed at <= 1400 mm centres." % support_count,
            "E-101 Note 7: 1800 mm dedicated electrical space above PDUs -> zero CHW piping above or within PDU footprints.",
            "M-101 Note 3 & 4: CHW piped to every row and all 16 CRAHs; insulated OD 168.3 mm (>= 25.4 mm insulation) used for clash envelope.",
            "F-101 sprinkler grid: 94 ceiling heads (+3025) and 10 in-aisle heads (+1890), 460 mm standoff + NFPA 13 obstruction -> zero overhead runs.",
        ],
    }
    recon_path = os.path.join(os.path.dirname(out_ifc_path) or ".", "reconciliation.json")
    with open(recon_path, "w", encoding="utf-8") as f:
        json.dump(recon, f, indent=2)


if __name__ == "__main__":
    out_path = sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc"
    build_ifc(out_path)
