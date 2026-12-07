import numpy as np
import pandas as pd
import ezdxf

P = "/filesystem/final_batch4__structural_task6_seismic_diaphragm_shear__blind/project"

# Load PLY and align
with open(f"{P}/40_scan/ScanB_2026-08-07_interior.ply", "rb") as f:
    while f.readline().decode("ascii").strip() != "end_header":
        pass
    data = np.fromfile(f, dtype=np.float32).reshape((-1, 4))

hi = data[data[:, 3] > 240]
from scipy.cluster.hierarchy import fclusterdata
labels = fclusterdata(hi[:, :3], t=2.0, criterion="distance")
centers_scan = np.array([hi[labels == l, :3].mean(axis=0) for l in sorted(set(labels))])
cp = pd.read_csv(f"{P}/20_survey/CP_control_points.csv")
cp_xyz = cp[["x_ft", "y_ft", "z_ft"]].values
import itertools
d_scan = np.linalg.norm(centers_scan[:, None, :] - centers_scan[None, :, :], axis=-1)
d_cp = np.linalg.norm(cp_xyz[:, None, :] - cp_xyz[None, :, :], axis=-1)
best_perm = min(itertools.permutations(range(4)), key=lambda p: np.linalg.norm(d_scan[np.ix_(p, p)] - d_cp))
src, dst = centers_scan[list(best_perm)], cp_xyz
src_c, dst_c = src.mean(0), dst.mean(0)
U, _, Vt = np.linalg.svd((src - src_c).T @ (dst - dst_c))
R = Vt.T @ U.T
if np.linalg.det(R) < 0:
    Vt[-1, :] *= -1
    R = Vt.T @ U.T
t = dst_c - R @ src_c
xyz = (R @ data[:, :3].T).T + t
inten = data[:, 3]

# Check exact edges of every opening in ScanB with 0.1 ft bins
def fine_gaps(name, mask, idx, lo, hi_c, z_lo, z_hi):
    pts = xyz[mask & (xyz[:, 2] >= z_lo) & (xyz[:, 2] <= z_hi)]
    bins = np.arange(lo, hi_c + 0.1, 0.1)
    c, _ = np.histogram(pts[:, idx], bins=bins)
    empty = np.where(c == 0)[0]
    ivs = []
    for k in empty:
        a, b = bins[k], bins[k+1]
        if ivs and abs(ivs[-1][1] - a) < 0.05:
            ivs[-1][1] = b
        else:
            ivs.append([a, b])
    big = [(round(a,2), round(b,2), round(b-a,2)) for a, b in ivs if b - a >= 1.0]
    print(f"{name} Z=[{z_lo},{z_hi}]: {big}")

fine_gaps("S", xyz[:,1]<1.5, 0, 0, 240, 2, 7)
fine_gaps("S", xyz[:,1]<1.5, 0, 0, 240, 17, 27)
fine_gaps("N", xyz[:,1]>178.5, 0, 0, 240, 2, 7)
fine_gaps("N", xyz[:,1]>178.5, 0, 0, 240, 15, 23)
fine_gaps("W", xyz[:,0]<1.5, 1, 0, 180, 2, 7)
fine_gaps("W", xyz[:,0]<1.5, 1, 0, 180, 17, 27)
fine_gaps("E", xyz[:,0]>238.5, 1, 0, 180, 2, 7)
fine_gaps("E", xyz[:,0]>238.5, 1, 0, 180, 15, 23)

# Also check if joints show up as intensity dips or geometric grooves or anything
s_pts = xyz[(xyz[:,1]<1.5) & (xyz[:,2]>2) & (xyz[:,2]<27)]
print("\nSouth wall Y stats near X=120..145:", s_pts[(s_pts[:,0]>120)&(s_pts[:,0]<145), 1].min(), s_pts[(s_pts[:,0]>120)&(s_pts[:,0]<145), 1].max())
# Check roof deck / RTUs / openings in Z>27
roof = xyz[xyz[:,2] > 27.5]
print(f"Roof points (Z>27.5): {len(roof)}, Z min={roof[:,2].min():.2f}, max={roof[:,2].max():.2f}")
