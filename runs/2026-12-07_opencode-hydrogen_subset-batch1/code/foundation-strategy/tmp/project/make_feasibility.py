"""
Generate foundation_feasibility_matrix.md from results/solution.json.
"""
import json
import os
import params as P


def build_feasibility_md(sol, out_dir):
    campus = sol["campus"]
    improved_set = set(campus["pads_improved"])
    lines = [
        "# Cattail Run Data Campus — Phase 1 Foundation Feasibility and Optimisation Matrix",
        "",
        "Project: `AV-CR-2604` | Loudoun County, Virginia | Permit `BP-26-11884`",
        "",
        "## Campus Summary",
        "",
        f"- **Selected Improved Pads (`IMPROVED_SPREAD`)**: {', '.join(campus['pads_improved'])} (4 pads)",
        f"- **Selected Spread-Only Pads (`SPREAD`)**: {', '.join(p for p in P.PADS if p not in improved_set)} (2 pads)",
        f"- **Rigs Mobilised**: {campus['rigs_mobilised']} (2 pads/rig limit per Kettleridge proposal KGS-26-0917)",
        f"- **Mobilisation Cost**: ${campus['mobilisation_cost_usd']:,.2f}",
        f"- **Direct Pad Construction Cost**: ${campus['direct_cost_usd']:,.2f}",
        f"- **Campus Total Cost**: ${campus['total_cost_usd']:,.2f}",
        "",
        "| Pad | Building | Occupancy | FS_bc | f'c (psi) | Spread-Only Cost (USD) | Improved Cost (USD, ex-mob) | Decision | Bearing Depth (in) | Governing Constraint |",
        "|---|---|---|---|---:|---:|---:|---|---:|---|",
    ]

    for pad in P.PADS:
        sp = sol["pads"][pad]["spread_only"]
        im = sol["pads"][pad]["improved"]
        is_imp = pad in improved_set
        chosen = im if is_imp else sp
        dec_str = "IMPROVED_SPREAD" if is_imp else "SPREAD"
        lines.append(
            f"| {pad} | {P.PAD_BUILDINGS[pad]} | {P.PAD_OCCUPANCY[pad]} | {P.PAD_FS_BEARING[pad]:.1f} | "
            f"{chosen['fc_psi']} | ${sp['total_cost']:,.2f} | ${im['total_cost']:,.2f} | "
            f"{dec_str} | {chosen['bearing_depth_in']} | {chosen['governing_constraint']} |"
        )
    lines.append("")

    for pad in P.PADS:
        sp = sol["pads"][pad]["spread_only"]
        im = sol["pads"][pad]["improved"]
        is_imp = pad in improved_set
        chosen = im if is_imp else sp
        dec_str = "IMPROVED_SPREAD" if is_imp else "SPREAD"
        classes, max_wcm, _ = P.get_pad_concrete_requirements(pad)

        lines.extend([
            f"## {pad} — {P.PAD_BUILDINGS[pad]}",
            "",
            f"- **Decision**: `{dec_str}` | **Governing Constraint**: `{chosen['governing_constraint']}`",
            f"- **Spread-Only Alternative Cost**: ${sp['total_cost']:,.2f} (at bearing depth {sp['bearing_depth_in']} in, f'c = {sp['fc_psi']} psi, dewatering {sp['dewatering_days']} days)",
            f"- **Improved Alternative Cost (direct, ex-mob)**: ${im['total_cost']:,.2f} (at bearing depth {im['bearing_depth_in']} in, f'c = {im['fc_psi']} psi, incl. $9,500 modulus test)",
            f"- **Concrete Durability**: Exposure classes `{', '.join(classes)}` (max SO4 = {P.PAD_SULFATE_PCT[pad]:.3f}%), f'c = {chosen['fc_psi']} psi, max w/cm = {max_wcm:.2f}",
            f"- **Max Adjacent Angular Distortion**: {chosen['max_angular_distortion']:.5f} (limit 0.00200 = 1/500)",
            "",
            "| Tag | Type | Size B x L x h (in) | Stratum | Service P (kips) | Factored Pu (kips) | q_net (ksf) | q_allow_net (ksf) | Settlement (in) | Piers (N x d_ft) | Ra | q_g (psf) | Rebar | Governing |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---|---|",
        ])

        for tag in P.FOUNDATION_TAGS:
            f = chosen["foundations"][tag]
            P_serv = P.REACTIONS[pad][tag]["SERVICE_D_PLUS_L"]["P"]
            Pu = P.REACTIONS[pad][tag]["STRENGTH_1.2D_1.6L"]["P"]
            pier_str = f"{f['pier_count']} x {f['pier_depth_ft']} ft" if f["pier_count"] > 0 else "0"
            lines.append(
                f"| {tag} | {f['foundation_type']} | {f['B_in']}x{f['L_in']}x{f['thickness_in']} | {f['bearing_stratum']} | "
                f"{P_serv:.1f} | {Pu:.1f} | {f['q_net_ksf']:.2f} | {f['q_allow_net_ksf']:.2f} | "
                f"{f['settlement_in']:.3f} | {pier_str} | {f['area_replacement_ratio']:.3f} | "
                f"{f['top_of_pier_stress_psf']:.0f} | #{f['bar_size']}@{f['bar_spacing_in']} ({f['reinforcement_ratio']:.5f}) | {f['governing_constraint']} |"
            )

        w1 = chosen["foundations"]["W1"]
        st = w1["stab"]
        lines.extend([
            "",
            f"**{pad} Shear-Wall (`W1`) Stability Checks**: "
            f"Sliding FS = **{st['sliding_fs']:.2f}** (min 2.00; base-friction only = {st['sliding_base_only_fs']:.2f}); "
            f"Overturning eccentricity = **{st['eccentricity_in']:.2f} in** (limit L/6 = {st['eccentricity_L_limit_in']:.1f} in, B/6 = {st['eccentricity_B_limit_in']:.2f} in); "
            f"Uplift FS = **{st['uplift_fs']:.2f}** (min 1.00 under 0.6D+W).",
            "",
        ])

    out_path = os.path.join(out_dir, "foundation_feasibility_matrix.md")
    with open(out_path, "w") as f:
        f.write("\n".join(lines))
    print("Wrote", out_path)


if __name__ == "__main__":
    with open("/tmp/project/results/solution.json") as f:
        sol = json.load(f)
    build_feasibility_md(sol, "/tmp/project/staging")
