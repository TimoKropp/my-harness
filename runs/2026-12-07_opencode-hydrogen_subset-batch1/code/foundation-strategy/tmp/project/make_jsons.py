"""
Generate foundation_geometry.json and ground_improvement_plan.json from results/solution.json.
Conforms strictly to AV-CR-2604_BIM_parameter_standard.md.
"""
import json
import os
import params as P


def build_jsons(sol, out_dir):
    campus = sol["campus"]
    improved_set = set(campus["pads_improved"])

    fg = {
        "project": {
            "campus_total_cost_usd": round(campus["total_cost_usd"], 2),
            "frost_depth_in": P.FROST_DEPTH_IN,
            "afi_100yr_F_days": P.AFI_100YR_F_DAYS,
        },
        "pads": {},
    }

    gi_pads = {}
    modulus_tests = {}
    for pad in P.PADS:
        is_imp = pad in improved_set
        ps = sol["pads"][pad]["improved" if is_imp else "spread_only"]
        classes, max_wcm, _ = P.get_pad_concrete_requirements(pad)

        fnds_out = {}
        total_lf = 0.0
        max_depth_ft = 0
        for tag in P.FOUNDATION_TAGS:
            f = ps["foundations"][tag]
            entry = {
                "foundation_type": f["foundation_type"],
                "B_in": int(f["B_in"]),
                "L_in": int(f["L_in"]),
                "thickness_in": int(f["thickness_in"]),
                "bearing_stratum": f["bearing_stratum"],
                "reinforcement_ratio": round(float(f["reinforcement_ratio"]), 6),
                "bar_size": int(f["bar_size"]),
                "bar_spacing_in": int(f["bar_spacing_in"]),
                "q_net_ksf": round(float(f["q_net_ksf"]), 4),
                "q_allow_net_ksf": round(float(f["q_allow_net_ksf"]), 4),
                "settlement_in": round(float(f["settlement_in"]), 4),
                "pier_count": int(f["pier_count"]),
                "pier_diameter_in": int(f["pier_diameter_in"]),
                "pier_depth_ft": int(f["pier_depth_ft"]),
                "area_replacement_ratio": round(float(f["area_replacement_ratio"]), 4),
                "top_of_pier_stress_psf": round(float(f["top_of_pier_stress_psf"]), 1),
                "governing_constraint": f["governing_constraint"],
            }
            if tag == "W1":
                stab = f["stab"]
                entry["sliding_fs"] = round(float(stab["sliding_fs"]), 4)
                entry["eccentricity_in"] = round(float(stab["eccentricity_in"]), 4)
                entry["uplift_fs"] = round(float(stab["uplift_fs"]), 4)
            fnds_out[tag] = entry

            if f["pier_count"] > 0:
                total_lf += float(f["pier_count"] * f["pier_depth_ft"])
                max_depth_ft = max(max_depth_ft, int(f["pier_depth_ft"]))

        fg["pads"][pad] = {
            "bearing_depth_in": int(ps["bearing_depth_in"]),
            "fs_bearing": float(P.PAD_FS_BEARING[pad]),
            "occupancy_class": P.PAD_OCCUPANCY[pad],
            "improved": is_imp,
            "sulfate_pct": round(float(P.PAD_SULFATE_PCT[pad]), 4),
            "sulfate_exposure_class": P.PAD_SULFATE_CLASS[pad],
            "exposure_classes": classes,
            "fc_psi": int(ps["fc_psi"]),
            "max_wcm": float(max_wcm),
            "dewatering_days": int(ps["dewatering_days"]),
            "governing_constraint": ps["governing_constraint"],
            "foundations": fnds_out,
        }

        if is_imp:
            modulus_tests[pad] = 1
            gi_pads[pad] = {
                "stiffness_modulus_pci": float(P.RAP_STIFFNESS_MODULUS_PCI[pad]),
                "treatment_depth_ft": int(max_depth_ft),
                "total_pier_lf": round(total_lf, 1),
            }

    # Rig assignments: max 2 pads per rig
    imp_list = list(campus["pads_improved"])
    rig_assignments = {}
    for idx in range(0, len(imp_list), P.RAP_MAX_PADS_PER_RIG):
        rig_id = f"RIG-{idx // P.RAP_MAX_PADS_PER_RIG + 1}"
        rig_assignments[rig_id] = imp_list[idx : idx + P.RAP_MAX_PADS_PER_RIG]

    gi = {
        "stress_concentration_ratio_ns": float(P.RAP_STRESS_RATIO_NS),
        "pier_diameter_in": int(P.RAP_PIER_DIAMETER_IN),
        "rigs_mobilised": int(campus["rigs_mobilised"]),
        "mobilisation_cost_usd": round(float(campus["mobilisation_cost_usd"]), 2),
        "pads_improved": imp_list,
        "rig_assignments": rig_assignments,
        "modulus_tests": modulus_tests,
        "pads": gi_pads,
    }

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "foundation_geometry.json"), "w") as f:
        json.dump(fg, f, indent=2)
    with open(os.path.join(out_dir, "ground_improvement_plan.json"), "w") as f:
        json.dump(gi, f, indent=2)
    print("Wrote foundation_geometry.json and ground_improvement_plan.json")


if __name__ == "__main__":
    with open("/tmp/project/results/solution.json") as f:
        sol = json.load(f)
    build_jsons(sol, "/tmp/project/staging")
