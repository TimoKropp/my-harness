"""
2D roof placement solver for M-401 Rev C equipment zones, S-401 Rev C framing zones,
VD-01 air inlet clearances, and GSA PBS-P100 Table 5.2 OAI separations.
"""
import math
import params


def find_valid_layout(plant_key: str, model_name: str, n_cells: int):
    """
    Find a valid placement of `n_cells` identical rectangular cells (width w, length l,
    either 0 deg or 90 deg orientation per cell, though uniform orientation is preferred)
    inside M-401 equip_zone such that:
    1) Every cell lies within a single S-401 framing zone whose max_psf >= op_wt / (w * l).
    2) Distance from every cell face to M-EQPM-ZONE boundary >= clr (VD-01 Sec 7).
    3) Distance (axis-aligned clearance) between any two cells >= clr (VD-01 Sec 7).
    4) Distance from every cell to every OAI point >= 25.0 ft (PBS-P100 Table 5.2).
    Returns a dict with cell rectangles [(x0, y0, x1, y1), ...], zone assignments,
    structural_margin, roof_area_margin, min_oai_dist, or None if infeasible.
    """
    p = params.PLANTS[plant_key]
    m = params.TOWER_MODELS[model_name]
    zx0, zy0, zx1, zy1 = p["equip_zone"]
    ez_area = (zx1 - zx0) * (zy1 - zy0)
    clr = m["clr"]
    cell_psf = m["op_wt"] / (m["w"] * m["l"])

    # Determine valid sub-rectangles within equip_zone & single framing zones with enough PSF
    valid_zones = []
    for fz in p["framing_zones"]:
        if fz["max_psf"] + 1e-9 < cell_psf:
            continue
        fx0, fy0, fx1, fy1 = fz["bounds"]
        # Intersect with equip_zone
        ix0 = max(zx0, fx0)
        iy0 = max(zy0, fy0)
        ix1 = min(zx1, fx1)
        iy1 = min(zy1, fy1)
        if ix1 > ix0 and iy1 > iy0:
            # Must also stay clr away from outer M-EQPM-ZONE edges
            ax0 = ix0 + clr if abs(ix0 - zx0) < 1e-9 else ix0
            ay0 = iy0 + clr if abs(iy0 - zy0) < 1e-9 else iy0
            ax1 = ix1 - clr if abs(ix1 - zx1) < 1e-9 else ix1
            ay1 = iy1 - clr if abs(iy1 - zy1) < 1e-9 else iy1
            if ax1 > ax0 and ay1 > ay0:
                valid_zones.append({
                    "name": fz["name"],
                    "max_psf": fz["max_psf"],
                    "avail": (ax0, ay0, ax1, ay1),
                })

    if not valid_zones:
        return None

    # Helper to generate grid placements inside one or two valid_zones
    # Try placing all cells in one zone first (cleaner piping), then split across two zones if needed
    orientations = [(m["w"], m["l"]), (m["l"], m["w"])]

    def pack_in_box(box, count, cw, cl):
        bx0, by0, bx1, by1 = box
        W = bx1 - bx0
        H = by1 - by0
        if W + 1e-9 < cw or H + 1e-9 < cl:
            return None
        max_cols = int(math.floor((W + clr + 1e-9) / (cw + clr)))
        max_rows = int(math.floor((H + clr + 1e-9) / (cl + clr)))
        if max_cols * max_rows < count:
            return None
        # Try configurations (cols, rows)
        for cols in range(1, max_cols + 1):
            rows = math.ceil(count / cols)
            if rows <= max_rows:
                rects = []
                for idx in range(count):
                    r = idx // cols
                    c = idx % cols
                    x0 = bx0 + c * (cw + clr)
                    y0 = by0 + r * (cl + clr)
                    rects.append((x0, y0, x0 + cw, y0 + cl))
                return rects
        return None

    def check_oai_and_gaps(rects):
        # Check pairwise clearance >= clr
        for i in range(len(rects)):
            ax0, ay0, ax1, ay1 = rects[i]
            # Check inside equip_zone with clr margin
            if ax0 < zx0 + clr - 1e-9 or ay0 < zy0 + clr - 1e-9 or ax1 > zx1 - clr + 1e-9 or ay1 > zy1 - clr + 1e-9:
                return False, 0.0
            for j in range(i + 1, len(rects)):
                bx0, by0, bx1, by1 = rects[j]
                dx = max(0.0, max(ax0 - bx1, bx0 - ax1))
                dy = max(0.0, max(ay0 - by1, by0 - ay1))
                if max(dx, dy) < clr - 1e-9:
                    return False, 0.0
        min_oai = 1e9
        for (ax0, ay0, ax1, ay1) in rects:
            for (ox, oy) in p["oai_locations"]:
                dx = max(0.0, max(ax0 - ox, ox - ax1))
                dy = max(0.0, max(ay0 - oy, oy - ay1))
                dist = math.hypot(dx, dy)
                min_oai = min(min_oai, dist)
        return min_oai >= params.MIN_OAI_SEPARATION_FT - 1e-9, min_oai

    def compute_occupied_area(rects):
        # Union area of cells expanded by clr/2 (wait: also check bounding box or per-cell + half-gap)
        # Let's use shapely union of (rect buffered by clr/2, or bounding rect with clr around group)
        from shapely.geometry import box as sbox
        from shapely.ops import unary_union
        # Each cell needs clr around its perimeter; adjacent cells separated by clr share the clr strip
        # Wait: exact interpretation of "area occupied by the cell supports and their required clearances":
        # A cell of w x l with clr on all 4 faces has (w + 2*clr)*(l + 2*clr) if isolated, or union of
        # boxes expanded by clr/2? Wait: if 2 cells are separated by clr, expanding each by clr/2 touches cleanly,
        # and at the boundary of the group adds clr/2 instead of clr! Expanding by clr and intersecting with equip_zone?
        # Even simpler: compute both (a) union of boxes expanded by clr/2 (Wait: that undercounts outer clr by clr/2)
        # vs (b) bounding box of group + clr on each side vs (c) union of boxes expanded by clr intersected with equip_zone.
        # Notice: if cells are in a contiguous block, bounding box expanded by clr = (span_x + 2*clr)*(span_y + 2*clr)!
        #Wait: what if 2 cells are in a row? (2*w + 3*clr)*(l + 2*clr). Let's check both (a) and (b)!
        g_union_clr = unary_union([sbox(x0 - clr, y0 - clr, x1 + clr, y1 + clr) for (x0, y0, x1, y1) in rects])
        ez_box = sbox(zx0, zy0, zx1, zy1)
        occ_area = g_union_clr.intersection(ez_box).area
        return occ_area

    best = None
    # Try single zone first
    for vz in valid_zones:
        for cw, cl in orientations:
            rects = pack_in_box(vz["avail"], n_cells, cw, cl)
            if rects is not None:
                ok, min_oai = check_oai_and_gaps(rects)
                if ok:
                    occ = compute_occupied_area(rects)
                    roof_margin = (ez_area - occ) / ez_area
                    struct_margin = (vz["max_psf"] - cell_psf) / vz["max_psf"]
                    cand = {
                        "rects": rects,
                        "zones": [vz["name"]] * n_cells,
                        "cell_psf": cell_psf,
                        "min_zone_psf": vz["max_psf"],
                        "struct_margin": struct_margin,
                        "occ_area": occ,
                        "ez_area": ez_area,
                        "roof_area_margin": roof_margin,
                        "min_oai_dist": min_oai,
                    }
                    if best is None or (struct_margin, roof_margin) > (best["struct_margin"], best["roof_area_margin"]):
                        best = cand

    if best is not None:
        return best

    # Try splitting across 2 valid zones if available
    if len(valid_zones) == 2:
        z1, z2 = valid_zones[0], valid_zones[1]
        for k1 in range(1, n_cells):
            k2 = n_cells - k1
            for cw1, cl1 in orientations:
                r1 = pack_in_box(z1["avail"], k1, cw1, cl1)
                if r1 is None:
                    continue
                max_x1 = max(r[2] for r in r1)
                for cw2, cl2 in orientations:
                    z2_box = z2["avail"]
                    # Shift z2 start x if needed to maintain clr from r1
                    z2_shifted = (max(z2_box[0], max_x1 + clr), z2_box[1], z2_box[2], z2_box[3])
                    for box2 in (z2_box, z2_shifted):
                        r2 = pack_in_box(box2, k2, cw2, cl2)
                        if r2 is None:
                            continue
                        rects = r1 + r2
                        ok, min_oai = check_oai_and_gaps(rects)
                        if ok:
                            occ = compute_occupied_area(rects)
                            roof_margin = (ez_area - occ) / ez_area
                            min_psf = min(z1["max_psf"], z2["max_psf"])
                            struct_margin = (min_psf - cell_psf) / min_psf
                            cand = {
                                "rects": rects,
                                "zones": [z1["name"]] * k1 + [z2["name"]] * k2,
                                "cell_psf": cell_psf,
                                "min_zone_psf": min_psf,
                                "struct_margin": struct_margin,
                                "occ_area": occ,
                                "ez_area": ez_area,
                                "roof_area_margin": roof_margin,
                                "min_oai_dist": min_oai,
                            }
                            if best is None or (struct_margin, roof_margin) > (best["struct_margin"], best["roof_area_margin"]):
                                best = cand

    return best


if __name__ == "__main__":
    for pk in ["CUP", "ANNEX", "LAB"]:
        n_ch = params.PLANTS[pk]["n_chillers"]
        print(f"=== {pk} ===")
        for mn in params.TOWER_MODELS:
            if params.TOWER_MODELS[mn]["sound"] > params.MAX_SOUND_LW_DBA:
                continue
            for mult in [1, 2, 3]:
                nc = n_ch * mult
                if nc < 2 or nc > 6:
                    continue
                lay = find_valid_layout(pk, mn, nc)
                if lay:
                    print(f"  {mn} x {nc}: OK | struct_margin={lay['struct_margin']:.4f} | roof_margin={lay['roof_area_margin']:.4f} | zones={set(lay['zones'])}")
                else:
                    print(f"  {mn} x {nc}: NO FIT")
