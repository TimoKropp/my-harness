import sys; sys.path.insert(0, '/tmp/project')
import numpy as np
from crop_png import read_png_rgba

def find_room(img, xr, yr, vmin, hmin):
    gray = img[:,:,:3].mean(axis=2)
    vc = (gray[yr[0]:yr[1], xr[0]:xr[1]] < 30).sum(axis=0)
    xw = np.where(vc > vmin)[0] + xr[0]
    hc = (gray[yr[0]:yr[1], xr[0]:xr[1]] < 30).sum(axis=1)
    yw = np.where(hc > hmin)[0] + yr[0]
    return int(xw[0]), int(xw[-1]), int(yw[0]), int(yw[-1])

# A-101 containment
img_a = read_png_rgba('input/A-101.png')
ax0, ax1, ay0, ay1 = find_room(img_a, (350, 900), (150, 500), 150, 200)
apx = (ax1 - ax0) / 27000.0
apy = (ay1 - ay0) / 21000.0
print('A-101 room:', ax0, ax1, ay0, ay1)
sub_a = img_a[ay0:ay1, ax0:ax1, :3]
pm = (sub_a[:,:,2].astype(int) - sub_a[:,:,1].astype(int) > 40) & (sub_a[:,:,0] > 90)
for name, ylo, yhi in [('CAC-BC', 6000, 8400), ('CAC-DE', 11400, 13800)]:
    py_hi = int(round((ay1 - ylo*apy) - ay0))
    py_lo = int(round((ay1 - yhi*apy) - ay0))
    pys, pxs = np.where(pm[py_lo:py_hi, :])
    u_x = np.unique(pxs)
    splits = np.where(np.diff(u_x) > 5)[0] + 1
    segs = [(round(g[0]/apx), round(g[-1]/apx)) for g in np.split(u_x, splits)]
    print(name, 'X segs (mm):', segs)

# F-101 sprinkler heads
img_f = read_png_rgba('input/F-101.png')
fx0, fx1, fy0, fy1 = find_room(img_f, (220, 1000), (170, 760), 400, 500)
fpx = (fx1 - fx0) / 27000.0
fpy = (fy1 - fy0) / 21000.0
print('F-101 room:', fx0, fx1, fy0, fy1)
sub_f = img_f[fy0+2:fy1-2, fx0+2:fx1-2, :3]
# Red heads: R > 130, R - G > 50, R - B > 50
rm = (sub_f[:,:,0].astype(int) - sub_f[:,:,1].astype(int) > 45) & (sub_f[:,:,0].astype(int) - sub_f[:,:,2].astype(int) > 45)
# Cluster connected components via BFS
h, w = rm.shape
vis = np.zeros_like(rm)
heads = []
ys, xs = np.where(rm)
pts_set = set(zip(ys.tolist(), xs.tolist()))
for y, x in list(pts_set):
    if vis[y, x]: continue
    stack = [(y, x)]
    comp = []
    vis[y, x] = True
    while stack:
        cy, cx = stack.pop()
        comp.append((cy, cx))
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                ny, nx = cy+dy, cx+dx
                if 0 <= ny < h and 0 <= nx < w and rm[ny, nx] and not vis[ny, nx]:
                    vis[ny, nx] = True
                    stack.append((ny, nx))
    if len(comp) >= 4:
        cy = np.mean([p[0] for p in comp]) + 2
        cx = np.mean([p[1] for p in comp]) + 2
        # Distinguish solid (in-aisle) vs open circle (ceiling) by fill ratio
        fill = len(comp)
        x_mm = round(cx / fpx)
        y_mm = round((fy1 - fy0 - cy) / fpy)
        heads.append((fill, x_mm, y_mm))

ceiling = [(x, y) for f, x, y in heads if f < 45]
aisle = [(x, y) for f, x, y in heads if f >= 45]
print(f'Ceiling heads ({len(ceiling)}):')
for x, y in sorted(ceiling, key=lambda p: (round(p[1]/300), p[0])):
    print(f'  ({x}, {y})')
print(f'In-aisle heads ({len(aisle)}):')
for x, y in sorted(aisle, key=lambda p: (round(p[1]/300), p[0])):
    print(f'  ({x}, {y})')

# E-101 and M-101 service entries
for name in ['E-101', 'M-101']:
    img = read_png_rgba(f'input/{name}.png')
    ex0, ex1, ey0, ey1 = find_room(img, (220, 1000), (170, 760), 400, 500)
    epx = (ex1 - ex0) / 27000.0
    epy = (ey1 - ey0) / 21000.0
    # yellow circle around x=ex0, y=ey0..ey1
    patch = img[ey0:ey1, ex0-30:ex0+30, :3]
    ym = (patch[:,:,0] > 200) & (patch[:,:,1] > 180) & (patch[:,:,2] < 190) & (patch[:,:,2] > 100)
    yy, yx = np.where(ym)
    if len(yy):
        cx = yx.mean() + ex0 - 30
        cy = yy.mean() + ey0
        print(name, 'entry mm:', round((cx - ex0)/epx), round((ey1 - cy)/epy))
