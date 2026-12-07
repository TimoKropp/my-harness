import params as P
from model import run_analysis, compute_cost

for pat in ["P2", "P3", "P4", "P5"]:
    deck = {z: pat for z in P.ZONES}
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
    res = run_analysis(deck, coll, walls)
    cost = compute_cost(deck, coll, walls)
    max_d_all = max(res["cases"][c]["delta_design_in"] for c in res["cases"])
    max_d_case = max(res["cases"], key=lambda c: res["cases"][c]["delta_design_in"])
    max_d_final = max(res["cases"][c]["delta_design_in"] for c in res["cases"] if c not in ("S11", "S12"))
    max_d_final_case = max([c for c in res["cases"] if c not in ("S11", "S12")], key=lambda c: res["cases"][c]["delta_design_in"])
    max_w_drift = max(max(res["cases"][c]["wall_drift_design_in"].values()) for c in res["cases"])
    max_z = max(max(res["cases"][c]["zone_shears_env"].values()) for c in res["cases"])
    print(
        f"Deck {pat}: cost=${cost['total']:,.0f}, "
        f"max_d_all={max_d_all:.3f} in ({max_d_case}), "
        f"max_d_final={max_d_final:.3f} in ({max_d_final_case}), "
        f"max_wall_drift={max_w_drift:.3f} in, "
        f"max_z={max_z:.1f} plf (cap={0.6*P.DECK_PATTERNS[pat]['Sn_plf']:.1f})"
    )

# Also inspect zone-by-zone shears and deflections for P4
deck = {z: "P4" for z in P.ZONES}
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
res = run_analysis(deck, coll, walls)
print("\n=== Uniform P4 + JC0 Details ===")
for cid in [x[0] for x in P.LOAD_CASES]:
    c = res["cases"][cid]
    print(f"  {cid}: d_des={c['delta_design_in']:.3f} in, wall_drift={ {k:round(v,3) for k,v in c['wall_drift_design_in'].items()} }, max_z={max(c['zone_shears_env'].values()):.1f}")

print("\nZone shears (max over all cases) for P4:")
for z in P.ZONES:
    mx = max(res["cases"][c]["zone_shears_env"][z] for c in res["cases"])
    print(f"  {z}: {mx:.1f} plf")

print("\nPanel tie-downs (JC0, P4):")
for w in ["S", "N", "W", "E"]:
    mx_td = 0.0
    for seg in res["stage_a"][w]:
        f_seg = max(res["cases"][cid]["seg_forces_env"].get(seg["id"], 0.0) for cid in res["cases"])
        td = max(seg["panel_tiedowns"]) * f_seg
        mx_td = max(mx_td, td)
        if td > 30.0:
            print(f"  {seg['id']}: F={f_seg:.2f}k, max_td={td:.2f}k")
    print(f"  Wall {w} max_td = {mx_td:.2f}k")
