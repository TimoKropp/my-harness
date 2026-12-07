import os
import json
import ezdxf
import openpyxl
import pandas as pd
import numpy as np

RAW = "/filesystem/final_batch4__structural_task5_wind_diaphragm_shear__blind"

print("=== 1. A-101_Roof_Plan_RevC.dxf ===")
doc_a101 = ezdxf.readfile(f"{RAW}/project/10_drawings/architectural/A-101_Roof_Plan_RevC.dxf")
msp = doc_a101.modelspace()
for e in msp:
    if e.dxftype() in ("LWPOLYLINE", "LINE"):
        if e.dxftype() == "LWPOLYLINE":
            pts = list(e.get_points("xy"))
            print(f"  {e.dxf.layer} LWPOLYLINE closed={e.closed} pts={pts}")
        else:
            print(f"  {e.dxf.layer} LINE {tuple(e.dxf.start)[:2]} -> {tuple(e.dxf.end)[:2]}")

print("\n=== 2. S-201_Roof_Framing_Plan_RevC.dxf ===")
doc_s201 = ezdxf.readfile(f"{RAW}/project/10_drawings/structural/S-201_Roof_Framing_Plan_RevC.dxf")
msp = doc_s201.modelspace()
for layer in ["S-DECK-ZONE", "S-CHORD", "S-COLL", "S-JOIST", "S-GIRDER", "S-GRID"]:
    print(f"Layer {layer}:")
    for e in msp.query(f'*[layer=="{layer}"]'):
        if e.dxftype() == "LWPOLYLINE":
            pts = [(round(p[0], 3), round(p[1], 3)) for p in e.get_points("xy")]
            print(f"  LWPOLYLINE closed={e.closed} pts={pts}")
        elif e.dxftype() == "LINE":
            s = (round(e.dxf.start[0], 3), round(e.dxf.start[1], 3))
            t = (round(e.dxf.end[0], 3), round(e.dxf.end[1], 3))
            print(f"  LINE {s} -> {t}")
        elif e.dxftype() == "TEXT":
            print(f"  TEXT ({e.dxf.insert[0]:.1f},{e.dxf.insert[1]:.1f}): {e.dxf.text}")

print("\n=== 3. IFC vs PC-S01 comparison ===")
ifc_txt = "/tmp/doc_extract/final_batch4__structural_task5_wind_diaphragm_shear__blind/project/20_survey/NDDC-A2_Federated_Model_2026.ifc.txt"
walls = {}
openings = []
with open(ifc_txt) as f:
    for line in f:
        if line.startswith("{"):
            obj = json.loads(line)
            if obj["type"] == "IfcWall":
                p = obj["psets"]["Pset_PrecastPanel"]
                walls[p["PanelMark"]] = p
            elif obj["type"] == "IfcOpeningElement":
                openings.append((obj["name"], obj["host"], obj["psets"]["Pset_OpeningCommon"]))

print(f"IFC walls: {len(walls)}, IFC openings: {len(openings)}")
for name, host, op in openings:
    s0 = op["StartStationMm"] / 304.8
    s1 = op["EndStationMm"] / 304.8
    z0 = op["SillElevationMm"] / 304.8
    z1 = op["HeadElevationMm"] / 304.8
    print(f"  Opening {name} on {host}: s=[{s0:.2f}, {s1:.2f}] ft (w={s1-s0:.2f}), z=[{z0:.2f}, {z1:.2f}] ft (h={z1-z0:.2f}), {op['Provenance']}")

wb = openpyxl.load_workbook(f"{RAW}/project/10_drawings/precast/PC-S01_Precast_Panel_Schedule_2024.xlsx", data_only=True)
ws = wb["PanelSchedule"]
pc_rows = {}
for r in ws.iter_rows(min_row=2, values_only=True):
    if r[0]:
        pc_rows[r[0]] = r

print("Discrepancies between IFC and PC-S01 (2024):")
for mark, p in walls.items():
    r = pc_rows.get(mark)
    s0 = round(p["StartStationMm"] / 304.8, 3)
    s1 = round(p["EndStationMm"] / 304.8, 3)
    t_in = round(p["ThicknessMm"] / 25.4, 3)
    top_ft = round(p["TopElevationMm"] / 304.8, 3)
    if r is None:
        print(f"  {mark}: missing in PC-S01")
    else:
        if (s0, s1, t_in, top_ft) != (r[2], r[3], r[5], r[6]):
            print(f"  {mark}: IFC=({s0},{s1},t={t_in},top={top_ft}) vs PC-S01=({r[2]},{r[3]},t={r[5]},top={r[6]})")

print("\n=== 4. Roof_Line_Scan_2026-08-14.ply summary ===")
pts = []
with open(f"{RAW}/project/20_survey/Roof_Line_Scan_2026-08-14.ply") as f:
    in_data = False
    for line in f:
        if in_data:
            x, y, z = map(float, line.split())
            pts.append((x, y, z))
        elif line.strip() == "end_header":
            in_data = True
pts = np.array(pts)
print(f"PLY points: {len(pts)}, z min={pts[:,2].min():.3f}, max={pts[:,2].max():.3f}")
# Check north elevation (y near 180)
north_pts = pts[(pts[:,1] > 179.0) & (pts[:,0] <= 181.0)]
high_n = north_pts[north_pts[:,2] > 33.0]
low_n = north_pts[north_pts[:,2] <= 33.0]
print(f"North y>179: z>33 count={len(high_n)}, x range=[{high_n[:,0].min():.2f}, {high_n[:,0].max():.2f}], z mean={high_n[:,2].mean():.3f}")
print(f"North y>179: z<=33 count={len(low_n)}, x range=[{low_n[:,0].min():.2f}, {low_n[:,0].max():.2f}], z mean={low_n[:,2].mean():.3f}")
# Check other elevations
for name, mask in [
    ("South (y<1)", pts[:,1] < 1.0),
    ("West (x<1)", pts[:,0] < 1.0),
    ("East (x>239)", pts[:,0] > 239.0),
    ("N2 (139<y<141, x>180)", (pts[:,1]>139) & (pts[:,1]<141) & (pts[:,0]>180)),
    ("E2 (179<x<181, y>140)", (pts[:,0]>179) & (pts[:,0]<181) & (pts[:,1]>140)),
]:
    sub = pts[mask]
    print(f"  {name}: n={len(sub)}, z=[{sub[:,2].min():.3f}, {sub[:,2].max():.3f}], mean={sub[:,2].mean():.3f}")

print("\n=== 5. WT-2026-07_Cp_by_azimuth.csv summary ===")
cp_df = pd.read_csv(f"{RAW}/project/40_wind/WT-2026-07_Cp_by_azimuth.csv")
print("Azimuths:", sorted(cp_df["azimuth_deg"].unique()))
print("Unique patch_ids:", len(cp_df["patch_id"].unique()))
print("Bands:", sorted(set(pid.split("-")[1] for pid in cp_df["patch_id"].unique())))
