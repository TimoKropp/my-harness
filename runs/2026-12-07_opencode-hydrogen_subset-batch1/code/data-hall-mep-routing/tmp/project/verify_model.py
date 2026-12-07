import math
import time
from collections import defaultdict, deque
import numpy as np
import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.validate
import ifcopenshell.util.element
import ifcopenshell.util.placement
import ifcopenshell.util.unit

def get_world_bbox_mm(settings, elem):
    shape = ifcopenshell.geom.create_shape(settings, elem)
    verts = np.array(shape.geometry.verts, dtype=float).reshape(-1, 3)
    mat_raw = np.array(shape.transformation.matrix, dtype=float)
    if mat_raw.size == 16:
        M = mat_raw.reshape(4, 4).T
    elif mat_raw.size == 12:
        M = np.eye(4)
        M[:3, :] = mat_raw.reshape(4, 3).T
    else:
        M = np.eye(4)
    # Wait: check ifcopenshell matrix layout! Test on known element!
    # In ifcopenshell 0.8, shape.transformation.matrix.data is column-major 4x4 or row-major?
    # Let's use verts @ M[:3,:3].T + M[:3,3] vs standard ifcopenshell.util.shape.get_shape_vertices
    import ifcopenshell.util.shape
    wverts = ifcopenshell.util.shape.get_shape_vertices(shape, shape.geometry) * 1000.0
    # Wait: get_shape_vertices returns local; get_element_matrix transforms to world!
    import ifcopenshell.util.placement
    pm = ifcopenshell.util.placement.get_local_placement(elem.ObjectPlacement)
    # pm translation is in project units (mm) or SI (m)? Check!
    return wverts, pm

def verify(ifc_path: str):
    t0 = time.time()
    model = ifcopenshell.open(ifc_path)
    print(f"Loaded {ifc_path} in {time.time()-t0:.2f}s")

    # 1. Express rules validation
    logger = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(model, logger, express_rules=True)
    print(f"Express validation statements: {len(logger.statements)}")
    for s in logger.statements[:10]:
        print("  VAL:", s)
    assert len(logger.statements) == 0, "Express validation failed!"

    # 2. Extract all elements and world bboxes in mm
    unit_scale = ifcopenshell.util.unit.calculate_unit_scale(model)
    print("Unit scale:", unit_scale)

    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)

    elements = []
    by_class = defaultdict(list)
    for prod in model.by_type("IfcProduct"):
        if not prod.Representation:
            continue
        shape = ifcopenshell.geom.create_shape(settings, prod)
        verts_m = np.array(shape.geometry.verts, dtype=float).reshape(-1, 3)
        verts_mm = verts_m * 1000.0
        bmin = verts_mm.min(axis=0)
        bmax = verts_mm.max(axis=0)
        psets = ifcopenshell.util.element.get_psets(prod)
        rec = {
            "entity": prod,
            "ifc_class": prod.is_a(),
            "name": prod.Name,
            "obj_type": getattr(prod, "ObjectType", None),
            "bmin": bmin,
            "bmax": bmax,
            "center": (bmin + bmax) / 2.0,
            "psets": psets,
        }
        elements.append(rec)
        by_class[prod.is_a()].append(rec)

    print("\nElement counts:")
    for k, v in sorted(by_class.items()):
        print(f"  {k}: {len(v)}")

    racks = by_class["IfcFurniture"]
    crahs = by_class["IfcUnitaryEquipment"]
    pdus = by_class["IfcElectricDistributionBoard"]
    cols = by_class["IfcColumn"]
    slabs = by_class["IfcSlab"]
    plates = by_class["IfcPlate"]
    doors = by_class["IfcDoor"]
    sprinklers = by_class["IfcFireSuppressionTerminal"]
    trays = by_class["IfcCableCarrierSegment"]
    busways = by_class["IfcCableSegment"]
    pipes = by_class["IfcPipeSegment"]

    assert len(racks) == 128
    assert len(crahs) == 22
    assert len(pdus) == 6
    assert len(cols) == 6
    assert len(slabs) == 1
    assert len(plates) == 4
    assert len(doors) == 8
    assert len(sprinklers) == 79

    # Verify row first/last tile addresses from actual geometry
    rows_by_letter = defaultdict(list)
    for r in racks:
        row_l = r["psets"]["Pset_DCM_Rack"]["Row"]
        rows_by_letter[row_l].append(r)
    print("\nRow extents from IFC geometry:")
    for rl in sorted(rows_by_letter):
        rs = sorted(rows_by_letter[rl], key=lambda x: x["bmin"][0])
        xmin = rs[0]["bmin"][0]
        xmax = rs[-1]["bmax"][0]
        ymin = min(x["bmin"][1] for x in rs)
        ymax = max(x["bmax"][1] for x in rs)
        print(f"  Row {rl}: n={len(rs)}, X=[{xmin:.0f}, {xmax:.0f}], Y=[{ymin:.0f}, {ymax:.0f}], "
              f"first_tile={rs[0]['psets']['Pset_DCM_Rack']['TileAddress']}, "
              f"last_tile={rs[-1]['psets']['Pset_DCM_Rack']['TileAddress']}")

    # 3. Clash check (overlap > 2.0 mm on all 3 axes)
    bg_elems = racks + crahs + pdus + cols + slabs + plates + doors + sprinklers
    mep_groups = {"CT-1": trays, "BW-1": busways, "CHW-1": pipes}
    all_mep = [(svc, seg) for svc, segs in mep_groups.items() for seg in segs]

    def aabb_overlap(a, b):
        ox = min(a["bmax"][0], b["bmax"][0]) - max(a["bmin"][0], b["bmin"][0])
        oy = min(a["bmax"][1], b["bmax"][1]) - max(a["bmin"][1], b["bmin"][1])
        oz = min(a["bmax"][2], b["bmax"][2]) - max(a["bmin"][2], b["bmin"][2])
        return min(ox, oy, oz), (ox, oy, oz)

    hard_clashes = []
    # MEP vs background
    for svc, seg in all_mep:
        for bg in bg_elems:
            depth, axes = aabb_overlap(seg, bg)
            if depth > 2.0:
                hard_clashes.append((svc, seg["name"], bg["ifc_class"], bg["name"], depth, axes))

    # MEP vs different MEP
    for i in range(len(all_mep)):
        s1, e1 = all_mep[i]
        for j in range(i + 1, len(all_mep)):
            s2, e2 = all_mep[j]
            if s1 == s2:
                continue
            depth, axes = aabb_overlap(e1, e2)
            if depth > 2.0:
                hard_clashes.append((s1, e1["name"], s2, e2["name"], depth, axes))

    # Background vs background (except racks touching containment roof at z=2000? Check!)
    bg_clashes = []
    for i in range(len(bg_elems)):
        for j in range(i + 1, len(bg_elems)):
            depth, axes = aabb_overlap(bg_elems[i], bg_elems[j])
            if depth > 2.0:
                bg_clashes.append((bg_elems[i]["name"], bg_elems[j]["name"], depth, axes))

    print(f"\nHard clashes (MEP vs BG or inter-service, >2 mm): {len(hard_clashes)}")
    for c in hard_clashes:
        print("  CLASH:", c)
    print(f"Background vs Background overlaps (>2 mm): {len(bg_clashes)}")
    for c in bg_clashes:
        print("  BG OVERLAP:", c)
    assert len(hard_clashes) == 0, "MEP clash detected!"
    assert len(bg_clashes) == 0, "Background clash detected!"

    # 4. Connectivity & Total Length per service
    def seg_endpoints(seg):
        ax = seg["psets"]["Pset_DCM_MEP"]["Axis"]
        c = seg["center"]
        bmin, bmax = seg["bmin"], seg["bmax"]
        if ax == "X":
            return (bmin[0], c[1], c[2]), (bmax[0], c[1], c[2])
        elif ax == "Y":
            return (c[0], bmin[1], c[2]), (c[0], bmax[1], c[2])
        else:
            return (c[0], c[1], bmin[2]), (c[0], c[1], bmax[2])

    total_length = 0.0
    for svc, segs in mep_groups.items():
        pts = [seg_endpoints(s) for s in segs]
        lengths = [s["psets"]["Pset_DCM_MEP"]["Length_mm"] for s in segs]
        svc_len = sum(lengths)
        total_length += svc_len
        # Graph via shared endpoints (within 5 mm)
        adj = defaultdict(list)
        for i in range(len(segs)):
            for j in range(i + 1, len(segs)):
                d = min(math.dist(p, q) for p in pts[i] for q in pts[j])
                if d <= 5.0:
                    adj[i].append(j)
                    adj[j].append(i)
        # BFS from segment touching entry (0, 9900) in XY
        entry_nodes = [i for i, (p0, p1) in enumerate(pts)
                       if min(math.hypot(p0[0], p0[1] - 9900.0), math.hypot(p1[0], p1[1] - 9900.0)) <= 50.0]
        vis = set(entry_nodes)
        q = deque(entry_nodes)
        while q:
            u = q.popleft()
            for v in adj[u]:
                if v not in vis:
                    vis.add(v)
                    q.append(v)
        print(f"\nService {svc}: segments={len(segs)}, total_len={svc_len/1000:.2f} m, "
              f"connected={len(vis)}/{len(segs)}, entry_nodes={len(entry_nodes)}")
        assert len(vis) == len(segs) and len(entry_nodes) >= 1, f"{svc} not fully connected!"

    print(f"\nTOTAL ROUTE LENGTH (all 3 services): {total_length/1000:.2f} m")

    # 5. Row coverage (>= 80% within 2500 mm across row)
    def dist_point_to_seg_2d(px, py, p0, p1):
        vx, vy = p1[0] - p0[0], p1[1] - p0[1]
        l2 = vx * vx + vy * vy
        if l2 == 0:
            return math.hypot(px - p0[0], py - p0[1])
        t = max(0.0, min(1.0, ((px - p0[0]) * vx + (py - p0[1]) * vy) / l2))
        return math.hypot(px - (p0[0] + t * vx), py - (p0[1] + t * vy))

    print("\nRow coverage check:")
    for rl in sorted(rows_by_letter):
        rs = rows_by_letter[rl]
        xmin = min(x["bmin"][0] for x in rs)
        xmax = max(x["bmax"][0] for x in rs)
        yc = sum(x["center"][1] for x in rs) / len(rs)
        xs_sample = np.linspace(xmin + 50, xmax - 50, 200)
        covs = {}
        for svc, segs in mep_groups.items():
            pts = [seg_endpoints(s) for s in segs]
            covered = sum(1 for xs in xs_sample if min(dist_point_to_seg_2d(xs, yc, p0, p1) for p0, p1 in pts) <= 2500.0)
            cov = 100.0 * covered / len(xs_sample)
            covs[svc] = cov
            assert cov >= 80.0, f"Row {rl} {svc} coverage {cov:.1f}% < 80%!"
        print(f"  Row {rl}: CT-1={covs['CT-1']:.1f}%, BW-1={covs['BW-1']:.1f}%, CHW-1={covs['CHW-1']:.1f}%")

    # 6. CRAH proximity (CHW within 2500 mm of every CRAH)
    chw_pts = [seg_endpoints(s) for s in pipes]
    max_crah_dist = 0.0
    for c in crahs:
        cx, cy = c["center"][0], c["center"][1]
        cz_top = c["bmax"][2]
        d3 = min(
            math.hypot(dist_point_to_seg_2d(cx, cy, p0, p1), max(0.0, p0[2] - cz_top))
            for p0, p1 in chw_pts
        )
        max_crah_dist = max(max_crah_dist, d3)
        assert d3 <= 2500.0, f"CRAH {c['name']} CHW distance {d3:.1f} > 2500!"
    print(f"\nMax 3D distance CHW to any CRAH top: {max_crah_dist:.1f} mm (limit 2500)")

    # 7. Code compliance checks
    # 7a. Clear height & under-floor bounds
    for svc, seg in all_mep:
        zmin, zmax = seg["bmin"][2], seg["bmax"][2]
        if zmin >= 0:
            assert zmin >= 2600.0, f"{seg['name']} violates 2600 clear height: {zmin}"
            assert zmax <= 3114.6, f"{seg['name']} violates 460 sprinkler standoff: {zmax}"
        else:
            assert zmin >= -900.0 and zmax <= -55.0, f"{seg['name']} violates under-floor bounds: [{zmin}, {zmax}]"

    # 7b. Tray-Busway 300 mm separation on at least one axis
    min_tb_sep = 1e9
    for ct in trays:
        for bw in busways:
            gx = max(ct["bmin"][0] - bw["bmax"][0], bw["bmin"][0] - ct["bmax"][0], 0.0)
            gy = max(ct["bmin"][1] - bw["bmax"][1], bw["bmin"][1] - ct["bmax"][1], 0.0)
            gz = max(ct["bmin"][2] - bw["bmax"][2], bw["bmin"][2] - ct["bmax"][2], 0.0)
            sep = max(gx, gy, gz)
            min_tb_sep = min(min_tb_sep, sep)
            assert sep >= 300.0, f"Tray-Busway separation {sep} < 300!"
    print(f"Min Tray-Busway max-axis separation: {min_tb_sep:.1f} mm (limit >= 300)")

    # 7c. No CHW above any PDU footprint
    for p in pdus:
        for pipe in pipes:
            ox = min(p["bmax"][0], pipe["bmax"][0]) - max(p["bmin"][0], pipe["bmin"][0])
            oy = min(p["bmax"][1], pipe["bmax"][1]) - max(p["bmin"][1], pipe["bmin"][1])
            assert ox <= 0 or oy <= 0 or pipe["bmax"][2] <= p["bmin"][2], f"CHW over PDU {p['name']}!"
    print("PDU 1800 mm dedicated space above footprint: PASS (0 CHW pipes above PDUs)")

    # 7d. Sprinkler clearance check
    min_ceil_clr = 1e9
    for sp in sprinklers:
        if sp["psets"]["Pset_DCM_Sprinkler"]["Zone"] == "CEILING":
            defl_z = sp["bmin"][2]
            for svc, seg in all_mep:
                if seg["bmin"][2] >= 0:
                    min_ceil_clr = min(min_ceil_clr, defl_z - seg["bmax"][2])
    print(f"Min vertical clearance below ceiling sprinkler deflectors: {min_ceil_clr:.1f} mm (limit >= 460)")
    assert min_ceil_clr >= 460.0

    # Check 2D profile points only
    for prof in model.by_type("IfcProfileDef"):
        if hasattr(prof, "Position") and prof.Position:
            assert len(prof.Position.Location.Coordinates) == 2, f"Non-2D profile point in {prof}"
    print("2D profile points check: PASS")

    # Check non-adjacent same-service clashes
    non_adj_clashes = []
    for svc, segs in mep_groups.items():
        pts = [seg_endpoints(s) for s in segs]
        for i in range(len(segs)):
            for j in range(i + 1, len(segs)):
                d_end = min(math.dist(p, q) for p in pts[i] for q in pts[j])
                if d_end <= 5.0:
                    continue
                depth, axes = aabb_overlap(segs[i], segs[j])
                if depth > 2.0:
                    non_adj_clashes.append((svc, segs[i]["name"], segs[j]["name"], depth, axes))
    assert len(non_adj_clashes) == 0, f"Non-adjacent same-service clashes: {non_adj_clashes}"
    print("Non-adjacent same-service clashes (>2 mm): 0")

    # Check 3D rack-centroid coverage (every row >= 80% within 2500 mm 3D)
    print("\n3D rack-centroid coverage check:")
    for rl in sorted(rows_by_letter):
        rs = rows_by_letter[rl]
        covs = {}
        for svc, segs in mep_groups.items():
            pts = [seg_endpoints(s) for s in segs]
            hit = 0
            for r in rs:
                cx, cy, cz = r["center"]
                d3 = min(math.hypot(dist_point_to_seg_2d(cx, cy, p0, p1), p0[2] - cz) for p0, p1 in pts)
                if d3 <= 2500.0:
                    hit += 1
            cov = 100.0 * hit / len(rs)
            covs[svc] = cov
            assert cov >= 80.0, f"Row {rl} {svc} 3D rack coverage {cov:.1f}% < 80%!"
        print(f"  Row {rl}: CT-1={covs['CT-1']:.1f}%, BW-1={covs['BW-1']:.1f}%, CHW-1={covs['CHW-1']:.1f}%")

    print("\nALL GATES AND COMPLIANCE CHECKS PASSED!")

if __name__ == "__main__":
    verify("output/model.ifc")
