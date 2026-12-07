"""Site geometry, Voronoi boring assignment, OSHA soil type, groundwater, and crossing checks."""
import math
import params

def dist(p1, p2):
    return math.hypot(p2[0] - p1[0], p2[1] - p1[1])

def polyline_length(pts):
    return sum(dist(a, b) for a, b in zip(pts[:-1], pts[1:]))

def polyline_angles_rad(pts):
    """Return list of deflection angles (radians) at interior vertices."""
    angles = []
    for i in range(1, len(pts) - 1):
        v1 = (pts[i][0] - pts[i-1][0], pts[i][1] - pts[i-1][1])
        v2 = (pts[i+1][0] - pts[i][0], pts[i+1][1] - pts[i][1])
        n1 = math.hypot(*v1)
        n2 = math.hypot(*v2)
        if n1 < 1e-9 or n2 < 1e-9:
            continue
        dot = max(-1.0, min(1.0, (v1[0]*v2[0] + v1[1]*v2[1]) / (n1 * n2)))
        angles.append(math.acos(dot))
    return angles

def nearest_boring(pt):
    best = None
    best_d = float("inf")
    for b in params.BORINGS:
        d = dist(pt, (b[1], b[2]))
        if d < best_d:
            best_d = d
            best = b
    return best

def borings_along_polyline(pts, step=2.0):
    """Return ordered unique boring tuples visited along polyline (sampled every step ft)."""
    seen = []
    for a, b in zip(pts[:-1], pts[1:]):
        L = dist(a, b)
        n = max(1, int(math.ceil(L / step)))
        for i in range(n + 1):
            t = i / n
            p = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
            bo = nearest_boring(p)
            if bo[0] not in [x[0] for x in seen]:
                seen.append(bo)
    return seen

def max_rho_along_polyline(pts, depth_ft=3.0):
    """Worst (highest) thermal resistivity along polyline from nearest borings."""
    bos = borings_along_polyline(pts)
    idx = 3 if depth_ft <= 4.0 else 4
    return max(b[idx] for b in bos), bos

def osha_soil_type_for_boring(b, exc_depth_ft: float) -> str:
    """
    29 CFR 1926 Subpart P Appendix A & PCSFA-IEDS 4.12:
    - Granular soils (SP, SM) or soils below groundwater -> Type C
    - Cohesive soil with UCS >= 1.5 tsf -> Type A; 0.5 < UCS < 1.5 tsf -> Type B; <= 0.5 tsf -> Type C
    - Least stable layer within excavation depth governs.
    """
    gw = b[5]
    layers = b[6]
    if gw is not None and exc_depth_ft > gw:
        return "C"
    worst = "A"
    order = {"A": 0, "B": 1, "C": 2}
    for z0, z1, uscs, ucs in layers:
        if z1 <= 0 or z0 >= exc_depth_ft:
            continue
        if uscs in ("SP", "SM") or ucs is None:
            layer_type = "C"
        elif ucs >= 1.5:
            layer_type = "A"
        elif ucs > 0.5:
            layer_type = "B"
        else:
            layer_type = "C"
        if order[layer_type] > order[worst]:
            worst = layer_type
    return worst

def osha_slope_h_per_v(soil_type: str) -> float:
    return {"A": 0.75, "B": 1.0, "C": 1.5}[soil_type]

def segment_rect_intersection_length(a, b, rect):
    """Length of segment a->b inside axis-aligned rectangle (xmin, ymin, xmax, ymax)."""
    xmin, ymin, xmax, ymax = rect
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    t0, t1 = 0.0, 1.0
    for p, q in [(-dx, a[0] - xmin), (dx, xmax - a[0]), (-dy, a[1] - ymin), (dy, ymax - a[1])]:
        if abs(p) < 1e-12:
            if q < 0:
                return 0.0
        else:
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
            if t0 > t1:
                return 0.0
    return max(0.0, (t1 - t0) * math.hypot(dx, dy))

def polyline_rect_intersection_length(pts, rect):
    return sum(segment_rect_intersection_length(a, b, rect) for a, b in zip(pts[:-1], pts[1:]))

def min_dist_point_to_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx*dx + dy*dy
    if l2 < 1e-12:
        return dist(p, a)
    t = max(0.0, min(1.0, ((p[0]-a[0])*dx + (p[1]-a[1])*dy) / l2))
    proj = (a[0] + t*dx, a[1] + t*dy)
    return dist(p, proj)

def check_tree_conflicts(pts):
    """Return list of (tree_id, min_dist, tpz_radius) where polyline enters TPZ."""
    hits = []
    for tid, tx, ty, dbh in params.TREES_RETAINED:
        md = min(min_dist_point_to_segment((tx, ty), a, b) for a, b in zip(pts[:-1], pts[1:]))
        if md < dbh - 1e-6:
            hits.append((tid, round(md, 2), dbh))
    return hits

def check_pavement_crossings(pts):
    res = {}
    for name, (x0, y0, x1, y1, ok) in params.PAVEMENTS.items():
        L = polyline_rect_intersection_length(pts, (x0, y0, x1, y1))
        if L > 1e-6:
            res[name] = (round(L, 3), ok)
    return res

def check_rail_crossing(pts):
    y0, y1 = params.RAIL_CROSSING_Y
    return polyline_rect_intersection_length(pts, (0.0, y0, params.RAIL_X_MAX, y1))

def check_channel_crossing(pts):
    x0, y0, x1, y1 = params.CHANNEL_BUFFER
    return polyline_rect_intersection_length(pts, (x0, y0, x1, y1))
