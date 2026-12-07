import struct
import numpy as np
import pandas as pd
import ezdxf

P = "/filesystem/final_batch4__structural_task6_seismic_diaphragm_shear__blind/project"

# 1. Read PC-101 joints
doc101 = ezdxf.readfile(f"{P}/10_drawings/precast/PC-101_Panel_Erection_Plan_REV2.dxf")
msp101 = doc101.modelspace()
joints = {"S": [], "N": [], "W": [], "E": []}
for e in msp101:
    if e.dxftype() == "LINE" and e.dxf.layer == "JOINT":
        x1, y1 = e.dxf.start.x, e.dxf.start.y
        x2, y2 = e.dxf.end.x, e.dxf.end.y
        if abs(y1) < 1 and abs(y2) < 1:
            joints["S"].append(round((x1+x2)/2, 3))
        elif abs(y1 - 180) < 1 and abs(y2 - 180) < 1:
            joints["N"].append(round((x1+x2)/2, 3))
        elif abs(x1) < 1 and abs(x2) < 1:
            joints["W"].append(round((y1+y2)/2, 3))
        elif abs(x1 - 240) < 1 and abs(x2 - 240) < 1:
            joints["E"].append(round((y1+y2)/2, 3))
for w in joints:
    joints[w] = sorted(set(joints[w]))
    print(f"PC-101 {w} joints ({len(joints[w])}): {joints[w]}")

# 2. Read PC-301 openings
doc301 = ezdxf.readfile(f"{P}/10_drawings/precast/PC-301_Panel_Elevations_REV2.dxf")
msp301 = doc301.modelspace()
print("\nPC-301 LWPOLYLINEs:")
for e in msp301:
    if e.dxftype() == "LWPOLYLINE":
        pts = [(round(p[0],2), round(p[1],2)) for p in e.get_points("xy")]
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        print(f"  {e.dxf.layer}: x=[{min(xs)},{max(xs)}] y=[{min(ys)},{max(ys)}]")

# 3. Read binary PLY
with open(f"{P}/40_scan/ScanB_2026-08-07_interior.ply", "rb") as f:
    header_lines = []
    while True:
        line = f.readline().decode("ascii")
        header_lines.append(line.strip())
        if line.strip() == "end_header":
            break
    n_verts = int([l.split()[-1] for l in header_lines if l.startswith("element vertex")][0])
    data = np.fromfile(f, dtype=np.float32, count=n_verts * 4).reshape((n_verts, 4))

print(f"\nPLY loaded: {n_verts} points, intensity min={data[:,3].min():.1f} max={data[:,3].max():.1f}")
hi = data[data[:, 3] > 240]
print(f"High intensity (>240) points: {len(hi)}")

# Cluster high-intensity points into 4 spheres
from scipy.cluster.hierarchy import fclusterdata
labels = fclusterdata(hi[:, :3], t=2.0, criterion="distance")
centers_scan = []
for lbl in sorted(set(labels)):
    pts = hi[labels == lbl, :3]
    c = pts.mean(axis=0)
    print(f"  Cluster {lbl}: n={len(pts)}, center_scan=({c[0]:.3f}, {c[1]:.3f}, {c[2]:.3f})")
    centers_scan.append(c)
centers_scan = np.array(centers_scan)

cp = pd.read_csv(f"{P}/20_survey/CP_control_points.csv")
cp_xyz = cp[["x_ft", "y_ft", "z_ft"]].values
print("CP_control_points:")
print(cp[["target", "x_ft", "y_ft", "z_ft"]])

# Match clusters to CP_control_points via pairwise distance matrix
d_scan = np.linalg.norm(centers_scan[:, None, :] - centers_scan[None, :, :], axis=-1)
d_cp = np.linalg.norm(cp_xyz[:, None, :] - cp_xyz[None, :, :], axis=-1)
import itertools
best_perm = None
best_err = 1e9
for perm in itertools.permutations(range(4)):
    err = np.linalg.norm(d_scan[np.ix_(perm, perm)] - d_cp)
    if err < best_err:
        best_err = err
        best_perm = perm
print(f"Best perm={best_perm}, dist matrix err={best_err:.4f}")
src = centers_scan[list(best_perm)]
dst = cp_xyz

# Kabsch rigid alignment: dst = R @ src + t
src_c = src.mean(axis=0)
dst_c = dst.mean(axis=0)
H = (src - src_c).T @ (dst - dst_c)
U, S_val, Vt = np.linalg.svd(H)
R = Vt.T @ U.T
if np.linalg.det(R) < 0:
    Vt[-1, :] *= -1
    R = Vt.T @ U.T
t = dst_c - R @ src_c
pred = (R @ src.T).T + t
print("Registration residuals (ft):", np.linalg.norm(pred - dst, axis=1))

# Transform entire cloud
xyz_grid = (R @ data[:, :3].T).T + t
print(f"Grid X=[{xyz_grid[:,0].min():.2f}, {xyz_grid[:,0].max():.2f}], Y=[{xyz_grid[:,1].min():.2f}, {xyz_grid[:,1].max():.2f}], Z=[{xyz_grid[:,2].min():.2f}, {xyz_grid[:,2].max():.2f}]")

# Check points near each wall (say z between 2 and 14 ft, where openings are)
# Inside face of panels is at X=0, X=240, Y=0, Y=180
def scan_wall(name, mask, coord_idx, length):
    pts = xyz_grid[mask]
    # Check histogram along wall every 0.5 ft
    bins = np.arange(0, length + 0.5, 0.5)
    # Use z in [2, 7] (below louver/door top, wait doors are 16ft, louvers are at y_elev 14-24)
    for z_lo, z_hi, zlabel in [(2.0, 6.0, "Z=2-6ft"), (10.0, 14.0, "Z=10-14ft"), (17.0, 22.0, "Z=17-22ft"), (25.0, 27.5, "Z=25-27.5ft")]:
        p_z = pts[(pts[:, 2] >= z_lo) & (pts[:, 2] <= z_hi)]
        counts, _ = np.histogram(p_z[:, coord_idx], bins=bins)
        # Find intervals with count == 0 (openings!)
        empty = np.where(counts == 0)[0]
        intervals = []
        for idx in empty:
            a, b = bins[idx], bins[idx+1]
            if intervals and abs(intervals[-1][1] - a) < 0.01:
                intervals[-1][1] = b
            else:
                intervals.append([a, b])
        # filter intervals >= 1.5 ft
        big = [(round(a,1), round(b,1), round(b-a,1)) for a, b in intervals if b - a >= 1.5]
        print(f"  Wall {name} {zlabel} (n={len(p_z)}): gaps >=1.5ft: {big}")

print("\n=== SCAN WALL OPENING CHECK ===")
scan_wall("S (Y~0)", (xyz_grid[:,1] < 1.5), 0, 240)
scan_wall("N (Y~180)", (xyz_grid[:,1] > 178.5), 0, 240)
scan_wall("W (X~0)", (xyz_grid[:,0] < 1.5), 1, 180)
scan_wall("E (X~240)", (xyz_grid[:,0] > 238.5), 1, 180)
