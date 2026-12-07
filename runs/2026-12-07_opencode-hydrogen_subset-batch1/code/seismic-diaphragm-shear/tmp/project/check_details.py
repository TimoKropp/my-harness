import params as P
from model import run_analysis, compute_cost

# 1. Check flexible collector / drag strut diagrams along walls
def check_flex_collectors(res):
    print("=== Flexible Drag Strut / Collector Check ===")
    # Max wall force per wall in X and Y from flexible
    for cid in ["S01", "S03", "S05", "S06", "S07", "S08", "S09", "S10"]:
        fl = res["cases"][cid]["flexible"]
        if not fl:
            continue
        wf = fl["wall_forces"]
        print(f"  {cid} flex wall forces: S={wf['S']:.1f}, N={wf['N']:.1f}, W={wf['W']:.1f}, E={wf['E']:.1f}")

    # Compute 1D collector axial diagram along a wall assuming uniform incoming diaphragm unit shear v_in = F_wall / L_wall
    # resisted uniformly by solid wall length (sum of pier/spandrel lengths)
    for w, L_wall in [("S", 240.0), ("N", 240.0), ("W", 180.0), ("E", 180.0)]:
        max_F = max(res["cases"][cid]["wall_forces_env"][w] for cid in res["cases"])
        v_in = max_F / L_wall
        segs = P.AS_BUILT_SEGMENTS[w]
        L_solid = sum(s["length"] for s in segs)
        v_res = max_F / L_solid
        # Integrate (v_in - v_res) from 0 to L_wall
        pts = sorted(set([0.0, L_wall] + [s["start"] for s in segs] + [s["start"] + s["length"] for s in segs]))
        N_cur = 0.0
        N_max = 0.0
        for a, b in zip(pts[:-1], pts[1:]):
            mid = 0.5 * (a + b)
            in_solid = any(s["start"] <= mid <= s["start"] + s["length"] for s in segs)
            net_q = v_in - (v_res if in_solid else 0.0)
            N_cur += net_q * (b - a)
            N_max = max(N_max, abs(N_cur))
        print(f"  Wall {w}: F_env={max_F:.1f} kips, L_solid={L_solid:.1f} ft, max_drag_unamp={N_max:.2f} kips, 2.0*max_drag={2*N_max:.2f} kips")


# 2. Optimize deck zones via greedy / coordinate descent
def optimize_deck():
    coll = {lid: "C1" for lid, *_ in P.COLLECTOR_SCHEDULE}
    walls = {
        w: {
            "joint_connector": "JC0",
            "connectors_per_joint": 0,
            "base_anchor": "BA2" if w != "N" else "BA1",
            "wall_anchor": "WA1",
            "wall_anchor_spacing_ft": 8.0,
            "subdiaphragm_depth_ft": 30.0,
            "subdiaphragm_span_ft": 40.0 if w in ("S", "N") else 30.0,
        }
        for w in ["S", "N", "W", "E"]
    }
    pats = ["P1", "P2", "P3", "P4", "P5"]
    # Start from P5 everywhere and downgrade greedily while feasible
    deck = {z: "P5" for z in P.ZONES}

    def is_feasible(d):
        r = run_analysis(d, coll, walls)
        # Check deflection <= 4.00 (use 3.98 margin? Let's check exact 3.95 first)
        max_def = max(r["cases"][c]["delta_design_in"] for c in r["cases"])
        if max_def > 3.98:
            return False, r
        # Check zone shears <= phi * Sn
        for z in P.ZONES:
            cap = P.PHI_DECK * P.DECK_PATTERNS[d[z]]["Sn_plf"]
            mx = max(r["cases"][c]["zone_shears_env"][z] for c in r["cases"])
            if mx > cap:
                return False, r
        # Check N wall BA1 <= 33.0
        for seg in r["stage_a"]["N"]:
            f_seg = max(r["cases"][c]["seg_forces_env"].get(seg["id"], 0.0) for c in r["cases"])
            if max(seg["panel_tiedowns"]) * f_seg > 33.0:
                return False, r
        return True, r

    # Zone net areas
    z_area = {}
    for zid, (x0, x1, y0, y1) in P.ZONES.items():
        area = (x1 - x0) * (y1 - y0)
        for _, ox0, ox1, oy0, oy1 in P.ROOF_OPENINGS:
            area -= max(0.0, min(x1, ox1) - max(x0, ox0)) * max(0.0, min(y1, oy1) - max(y0, oy0))
        z_area[zid] = area

    while True:
        best_save = 0.0
        best_z = None
        best_p = None
        for z in P.ZONES:
            cur_idx = pats.index(deck[z])
            if cur_idx == 0:
                continue
            cand_p = pats[cur_idx - 1]
            save = z_area[z] * (P.DECK_PATTERNS[deck[z]]["rate_psf"] - P.DECK_PATTERNS[cand_p]["rate_psf"])
            if save <= best_save:
                continue
            trial = dict(deck)
            trial[z] = cand_p
            ok, _ = is_feasible(trial)
            if ok:
                best_save = save
                best_z = z
                best_p = cand_p
        if best_z is None:
            break
        deck[best_z] = best_p
        print(f"Downgraded {best_z} -> {best_p} (saved ${best_save:.0f})")

    ok, res = is_feasible(deck)
    cost = compute_cost(deck, coll, walls)
    print("\n=== Optimized Deck + JC0 ===")
    print("Zones:", deck)
    print("Cost:", cost)
    print("Max deflection (in):", {c: round(res["cases"][c]["delta_design_in"], 3) for c in res["cases"]})
    print("Zone shear utilization:")
    for z in P.ZONES:
        mx = max(res["cases"][c]["zone_shears_env"][z] for c in res["cases"])
        cap = P.PHI_DECK * P.DECK_PATTERNS[deck[z]]["Sn_plf"]
        print(f"  {z} ({deck[z]}): {mx:.1f} / {cap:.1f} plf ({100*mx/cap:.1f}%)")
    check_flex_collectors(res)
    print("\nMax bar forces (env across S01..S12):")
    for lid, *_ in P.COLLECTOR_SCHEDULE:
        mx = max(res["cases"][c]["bar_forces_env"][lid] for c in res["cases"])
        print(f"  {lid}: unamp={mx:.2f} k, 2x={2*mx:.2f} k")

if __name__ == "__main__":
    optimize_deck()
