"""
Compute and save the finalized lateral design solution to /tmp/project/results/solution.json.
"""
import json
import os
import params as P
from model import run_analysis, compute_cost


def main():
    deck_zones = {
        "Z1": "P5", "Z2": "P4", "Z3": "P3", "Z4": "P4",
        "Z5": "P4", "Z6": "P3", "Z7": "P2", "Z8": "P4",
        "Z9": "P4", "Z10": "P3", "Z11": "P4", "Z12": "P4",
    }
    collector_lines = {
        lid: ("C2" if lid in ("CH-S", "CH-N") else "C1")
        for lid, *_ in P.COLLECTOR_SCHEDULE
    }
    wall_lines = {
        w: {
            "joint_connector": "JC0",
            "connectors_per_joint": 0,
            "base_anchor": "BA1" if w == "N" else "BA2",
            "wall_anchor": "WA1",
            "wall_anchor_spacing_ft": 6.0 if w in ("W", "E") else 8.0,
            "subdiaphragm_depth_ft": 30.0,
            "subdiaphragm_span_ft": 40.0 if w in ("S", "N") else 30.0,
        }
        for w in ["S", "N", "W", "E"]
    }

    res = run_analysis(deck_zones, collector_lines, wall_lines, deduct_wall_openings=False)
    cost = compute_cost(deck_zones, collector_lines, wall_lines, sfrs=P.SFRS_KEY)

    # Convert numpy floats to native Python floats recursively
    def to_py(obj):
        if isinstance(obj, dict):
            return {k: to_py(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [to_py(v) for v in obj]
        if hasattr(obj, "tolist"):
            return to_py(obj.tolist())
        if isinstance(obj, (int, float, str, bool)) or obj is None:
            return obj
        return float(obj)

    # Strip large displacement vectors 'u' before saving JSON
    for cid in res["cases"]:
        pass
    out = {
        "deck_zones": deck_zones,
        "collector_lines": collector_lines,
        "wall_lines": wall_lines,
        "cost": to_py(cost),
        "weights": to_py(res["weights"]),
        "cs": to_py(res["cs"]),
        "stage_a": to_py(res["stage_a"]),
        "wall_stiffness": to_py(res["wall_stiffness"]),
        "cases": to_py(res["cases"]),
    }
    os.makedirs("/tmp/project/results", exist_ok=True)
    with open("/tmp/project/results/solution.json", "w") as f:
        json.dump(out, f, indent=2)
    print("Saved /tmp/project/results/solution.json; total cost =", round(cost["total"], 2))


if __name__ == "__main__":
    main()
