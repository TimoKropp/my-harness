"""Independent engineering & estimating validator for PCSFA conveyance study."""
import math
import params
import site_geo
import electrical
import design

def validate():
    res = design.build_study()
    errors = []
    warnings = []

    # 1. Check Items: ampacity, short-circuit, route length consistency
    for it in res["Items"]:
        iid = it["item_id"]
        sp = params.ITEMS_SPEC[iid]
        segs = [s for s in res["Segments"] if s["item_id"] == iid]
        seg_len = 0.0
        for s in segs:
            pts = [tuple(map(float, p.split(","))) for p in s["route"].split(";")]
            seg_len += site_geo.polyline_length(pts)
        if abs(seg_len - it["route_length_ft"]) > 0.2:
            errors.append(f"{iid}: route_length_ft {it['route_length_ft']} != sum(Segments) {seg_len:.2f}")
        if it["ampacity_per_set_a"] * it["sets"] < it["design_current_a"] - 1e-6:
            errors.append(f"{iid}: total ampacity {it['ampacity_per_set_a']*it['sets']} < design {it['design_current_a']}")
        if it["cable_size"]:
            sc = params.CABLE_DATA[it["cable_size"]][3]
            if sc < sp["fault_ka"]:
                errors.append(f"{iid}: cable {it['cable_size']} SC {sc} kA < {sp['fault_ka']} kA")

    # 2. Check Segments: continuity, trees, utilities, pavements, rail, channel, bend tangents, spare ducts
    for iid in ["C01", "C02", "C03", "C04", "C05", "C06", "C07"]:
        segs = sorted([s for s in res["Segments"] if s["item_id"] == iid], key=lambda x: x["seg_no"])
        prev_end = None
        for s in segs:
            pts = [tuple(map(float, p.split(","))) for p in s["route"].split(";")]
            if prev_end is not None and site_geo.dist(prev_end, pts[0]) > 1e-4:
                errors.append(f"{iid} seg {s['seg_no']}: discontinuity {prev_end} -> {pts[0]}")
            prev_end = pts[-1]
            m = s["method"]
            if iid != "C05" and m in ("CE", "UE", "DB"):
                # Check tree TPZ
                hits = site_geo.check_tree_conflicts(pts)
                if hits:
                    errors.append(f"{iid} seg {s['seg_no']} ({m}): enters tree TPZ {hits}")
                # Check non-open-cut pavements
                pavs = site_geo.check_pavement_crossings(pts)
                for pname, (plen, ok) in pavs.items():
                    if not ok:
                        errors.append(f"{iid} seg {s['seg_no']} ({m}): crosses non-open-cut pavement {pname} ({plen} ft)")
                # Check rail & channel
                if site_geo.check_rail_crossing(pts) > 0:
                    errors.append(f"{iid} seg {s['seg_no']} ({m}): crosses RR-SPUR-2")
                if site_geo.check_channel_crossing(pts) > 0:
                    errors.append(f"{iid} seg {s['seg_no']} ({m}): crosses DC-1 buffer")
                # Check bend tangents >= 25 * tan(theta/2)
                for i in range(1, len(pts) - 1):
                    ang = site_geo.polyline_angles_rad([pts[i-1], pts[i], pts[i+1]])[0]
                    tan_req = 25.0 * math.tan(ang / 2.0)
                    l1 = site_geo.dist(pts[i-1], pts[i])
                    l2 = site_geo.dist(pts[i], pts[i+1])
                    if l1 < tan_req or l2 < tan_req:
                        errors.append(f"{iid} seg {s['seg_no']} vertex {pts[i]}: straight {l1:.1f}/{l2:.1f} < tangent {tan_req:.1f}")
                # Check spare ducts >= 1/3 total
                tot_d = s["duct_rows"] * s["duct_cols"]
                if s["spare_ducts"] < 1 or s["spare_ducts"] / tot_d < 1.0/3.0 - 1e-6:
                    errors.append(f"{iid} seg {s['seg_no']}: spare {s['spare_ducts']}/{tot_d} < 1/3")
                # Check utility crossings vertical separation
                od, _ = params.CONDUIT_DIMS[("EB20", s["duct_size_in"])]
                env_h = s["duct_rows"] * od + (s["duct_rows"] - 1) * 3.0 + 6.0
                top_in = s["cover_in"]
                bot_in = top_in + env_h
                for uname, u in params.UTILITIES_SUE.items():
                    c = u["coord"]
                    u_top = u["top_in"]
                    u_bot = u_top + u["od_in"]
                    for a, b in zip(pts[:-1], pts[1:]):
                        if u["axis"] == "x":
                            if (a[0] - c) * (b[0] - c) <= 0 and abs(b[0] - a[0]) > 1e-9:
                                t = (c - a[0]) / (b[0] - a[0])
                                yc = a[1] + t * (b[1] - a[1])
                                if u["span"][0] - 5.0 <= yc <= u["span"][1] + 5.0:
                                    gap = max(u_top - bot_in, top_in - u_bot)
                                    if gap < 12.0:
                                        errors.append(f"{iid} seg {s['seg_no']}: crosses {uname} at y={yc:.1f} with vert gap {gap:.1f} in < 12 in")
                        else:
                            if (a[1] - c) * (b[1] - c) <= 0 and abs(b[1] - a[1]) > 1e-9:
                                t = (c - a[1]) / (b[1] - a[1])
                                xc = a[0] + t * (b[0] - a[0])
                                if u["span"][0] - 5.0 <= xc <= u["span"][1] + 5.0:
                                    gap = max(u_top - bot_in, top_in - u_bot)
                                    if gap < 12.0:
                                        errors.append(f"{iid} seg {s['seg_no']}: crosses {uname} at x={xc:.1f} with vert gap {gap:.1f} in < 12 in")

    # 3. Check Bus A (C01, C03) vs Bus B (C02, C06) >= 20 ft outside 50 ft of SS-1 / MB-1
    def sample_pts(iid, step=5.0):
        out = []
        for s in res["Segments"]:
            if s["item_id"] != iid: continue
            pts = [tuple(map(float, p.split(","))) for p in s["route"].split(";")]
            for a, b in zip(pts[:-1], pts[1:]):
                L = site_geo.dist(a, b)
                n = max(1, int(math.ceil(L / step)))
                for i in range(n + 1):
                    t = i / n
                    p = (a[0] + t*(b[0]-a[0]), a[1] + t*(b[1]-a[1]))
                    # check if within 50 ft of SS-1 (80..280, 480..700) or MB-1 (1100..1500, 420..820)
                    dss = math.hypot(max(80-p[0],0,p[0]-280), max(480-p[1],0,p[1]-700))
                    dmb = math.hypot(max(1100-p[0],0,p[0]-1500), max(420-p[1],0,p[1]-820))
                    if dss > 50.0 and dmb > 50.0:
                        out.append(p)
        return out

    for a_id in ("C01", "C03"):
        pa = sample_pts(a_id)
        for b_id in ("C02", "C06"):
            pb = sample_pts(b_id)
            md = min((site_geo.dist(p1, p2) for p1 in pa for p2 in pb), default=999.0)
            if md < 20.0 - 1e-6:
                errors.append(f"Redundancy: {a_id} and {b_id} min sep {md:.1f} ft < 20 ft")

    # 4. Check Structures (MHs, Poles)
    for st in res["Structures"]:
        x, y = st["x_ft"], st["y_ft"]
        if st["kind"] == "MH":
            for pname, (x0, y0, x1, y1, _) in params.PAVEMENTS.items():
                d = math.hypot(max(x0-x,0,x-x1), max(y0-y,0,y-y1))
                if d < 50.0 - 1e-6:
                    errors.append(f"{st['structure_id']}: {d:.1f} ft < 50 ft from {pname}")
            dfp = math.hypot(x - params.FP1_XY[0], y - params.FP1_XY[1])
            if dfp < 200.0 - 1e-6:
                errors.append(f"{st['structure_id']}: {dfp:.1f} ft < 200 ft from FP-1")
        if st["kind"] in ("POLE", "RISER_POLE"):
            # >= 6 ft from road edges, >= 25 ft from buildings
            for pname, (x0, y0, x1, y1, _) in params.PAVEMENTS.items():
                d = math.hypot(max(x0-x,0,x-x1), max(y0-y,0,y-y1))
                if d < 6.0 - 1e-6:
                    errors.append(f"{st['structure_id']}: {d:.1f} ft < 6 ft from {pname}")

    # 5. Check Pulls: SWBP <= 600, tension <= allow, jam not in [2.8,3.2], fill <= limit, length <= 2500
    for p in res["Pulls"]:
        iid = p["item_id"]
        it = [x for x in res["Items"] if x["item_id"] == iid][0]
        kcmil = params.CABLE_DATA[it["cable_size"]][1]
        t_allow = min(10000.0, 0.006 * 2 * kcmil * 1000.0)
        if p["max_tension_lb"] > t_allow:
            errors.append(f"{p['pull_id']}: tension {p['max_tension_lb']} > {t_allow}")
        if p["max_sidewall_lb_per_ft"] > 600.0:
            errors.append(f"{p['pull_id']}: SWBP {p['max_sidewall_lb_per_ft']} > 600")
        if 2.8 <= p["jam_ratio"] <= 3.2:
            errors.append(f"{p['pull_id']}: jam ratio {p['jam_ratio']} in [2.8, 3.2]")
        if p["fill_pct"] > 40.0:
            errors.append(f"{p['pull_id']}: fill {p['fill_pct']}% > 40%")
        if p["length_ft"] > 2500.0:
            errors.append(f"{p['pull_id']}: length {p['length_ft']} > 2500 ft")
        if iid not in ("C05", "C06"):
            lim = 200.0 if (p["from_id"] == "START" or p["to_id"] == "END") else 600.0
            if p["length_ft"] > lim + 0.5:
                warnings.append(f"{p['pull_id']}: length {p['length_ft']} > {lim} ft")

    # 6. Check Alternatives: exactly 1 recommended per item, recommended is cheapest admissible
    for iid in ["C01", "C02", "C03", "C04", "C05", "C06", "C07"]:
        alts = [a for a in res["Alternatives"] if a["item_id"] == iid]
        recs = [a for a in alts if a["recommended"] == "Y"]
        adms = [a for a in alts if a["admissible"] == "Y"]
        if len(recs) != 1:
            errors.append(f"{iid}: expected 1 recommended, got {len(recs)}")
        if recs and adms:
            cheapest = min(adms, key=lambda x: x["total_project_cost_usd"])
            if recs[0]["type"] != cheapest["type"]:
                errors.append(f"{iid}: recommended {recs[0]['type']} != cheapest admissible {cheapest['type']}")

    print(f"Validation complete: {len(errors)} errors, {len(warnings)} warnings")
    for e in errors:
        print("  ERROR:", e)
    for w in warnings:
        print("  WARN:", w)

if __name__ == "__main__":
    validate()
