"""
Generate output/design_record.json from /tmp/project/results/solution.json.
"""
import json
import os
import params as P

OUT_DIR = "/filesystem/final_batch4__structural_task6_seismic_diaphragm_shear__blind/output"


def main():
    with open("/tmp/project/results/solution.json") as f:
        sol = json.load(f)

    w = sol["weights"]
    cs = sol["cs"]
    cases = sol["cases"]

    wpx_X = cases["S01"]["wpx"]
    wpx_Y = cases["S03"]["wpx"]
    fpx_X = cases["S01"]["Fpx"]
    fpx_Y = cases["S03"]["Fpx"]

    as_built_piers = {}
    for wall in ["S", "N", "W", "E"]:
        as_built_piers[wall] = [
            {
                "id": seg["id"],
                "start": seg["start"],
                "length": seg["length"],
                "kind": seg["kind"],
            }
            for seg in P.AS_BUILT_SEGMENTS[wall]
        ]

    # Wall anchor force per foot (ASCE 7-22 Eq. 12.11-1)
    ka_val = min(1.0 + max(P.LX_FT, P.LY_FT) / 100.0, 2.0)  # both 240 and 180 >= 100 -> ka = 2.0
    fp_plf = 0.4 * P.SDS * ka_val * P.IE * (w["wall_trib_height_ft"] * P.WALL_UNIT_WT_PSF)

    record = {
        "sfrs": P.SFRS_KEY,
        "design_format": P.DESIGN_FORMAT,
        "diaphragm_method": P.DIAPHRAGM_METHOD,
        "seismic_basis": {
            "sds": P.SDS,
            "sd1": P.SD1,
            "site_class": P.SITE_CLASS,
            "risk_category": P.RISK_CATEGORY,
            "sdc": P.SDC,
            "ie": P.IE,
            "R": P.R_SFRS,
            "cd": P.CD_SFRS,
            "omega0_collector": P.OMEGA0_COLLECTOR,
            "T_sec": round(P.T_SEC, 4),
            "cs": round(cs["cs"], 4),
            "W_kips": round(w["W_base_kips"], 2),
            "V_kips": round(cs["cs"] * w["W_base_kips"], 2),
            "wall_trib_height_ft": round(w["wall_trib_height_ft"], 4),
        },
        "as_built_piers": as_built_piers,
        "deck_zones": sol["deck_zones"],
        "collector_lines": sol["collector_lines"],
        "wall_lines": sol["wall_lines"],
        "erection_bracing": {
            "brace_capacity_kip": P.MIN_BRACE_CAPACITY_KIP,
            "brace_spacing_ft": P.MAX_BRACE_SPACING_FT,
        },
        "conflicts_resolved": {
            "risk_category": {
                "resolved_value": "Risk Category III (Ie = 1.25)",
                "basis": "OBD-CDDC-B Sec 1.4 & SDC-02 Rev 2 Sec 2 supersede schematic A-101 Risk Cat II because Building B houses the Lewis and Clark County 911 emergency communications tenant."
            },
            "geotechnical_site_class_and_ground_motion": {
                "resolved_value": "ASCE/SEI 7-22 Site Class D, SDS = 0.44, SD1 = 0.24, SDC D",
                "basis": "GEO-2026-071 Sec 4 (Vs,100 = 905 ft/s) and SDC-02 Rev 2 Sec 3 with USGS ASCE 7-22 RC III Site Class D output supersede GEO-2019-118 (Parcel 4B, ASCE 7-16, Site Class C) and Building A summary SM-2019-04."
            },
            "as_built_wall_openings_and_piers": {
                "resolved_value": "D-3 = 15.5 ft (78.0..93.5), D-4 at 109.5..123.5 (S-P5 = 14.5 ft), L-2 = 16.0 ft (154.0..170.0), EY-1 = 44.0 ft (66.0..110.0)",
                "basis": "RFI-041, ERL-2026-08, PCS-014 Rev B, CDDC-SV-2026-041 and registered point cloud ScanB_2026-08-07_interior.ply supersede PC-101 Rev 2 and A-101 Rev 3 detailed dimensions per A-101 Note 6."
            },
            "diaphragm_idealization": {
                "resolved_value": "Envelope of flexible, rigid (10^7), and semi-rigid models for forces; semi-rigid for deflections",
                "basis": "Peer Review Comment PR-07, SDC-02 Rev 2 Sec 10, and DAP-2 Rev 1 Sec 6.2-6.3 prohibit flexible-only idealization despite ASCE 7-22 Sec 12.3.1.1 eligibility due to large roof openings (RO-1, RO-2) and asymmetric wall openings."
            },
            "diaphragm_design_method_and_omega0_reduction": {
                "resolved_value": "ASCE 7-22 Sec 12.10.1 & 12.10.2 traditional method; Omega0 reduced from 2.5 to 2.0",
                "basis": "SDC-02 Rev 2 Sec 5 excludes Sec 12.10.3 & 12.10.4; therefore UFC 3-301-01 Table 3-1 fn b & SDC-02 Rev 2 Sec 4 permit 0.5 reduction of Omega0 for bare steel deck flexible diaphragm (ASCE 7-22 Sec 12.3.1.1)."
            },
            "wind_vs_seismic_and_rtu_phases": {
                "resolved_value": "Seismic governs lateral system (V = 312.2 kips > wind 184/138 kips); Phase 2 RTU-7F & RTU-8F included as load cases S07-S10 only",
                "basis": "WM-2026-09 (wind for cladding and erection check only); OBD-CDDC-B Sec 2.2, M-601 Rev 3, and SDC-02 Rev 2 Sec 8 (45 kips Phase 1; +16 kips Phase 2 load cases)."
            },
            "a101_revision_and_superseded_archive": {
                "resolved_value": "A-101 Rev 3 (6 RTUs) governs; 90_archive documents excluded",
                "basis": "T-2026-118 Transmittal and A-101 Rev 1 Note 8 mark 90_archive files (A-101 Rev 1, SM-2019-04, WM-2026-09 lateral) as superseded/record only."
            }
        },
        "reported": {
            "wpx_kips": {
                "X": round(wpx_X, 2),
                "Y": round(wpx_Y, 2),
            },
            "fpx_kips": {
                "X": round(fpx_X, 2),
                "Y": round(fpx_Y, 2),
            },
            "wpx_plf": {
                "X": round(fpx_X * 1000.0 / P.LY_FT, 2),
                "Y": round(fpx_Y * 1000.0 / P.LX_FT, 2),
            },
            "ka": {
                "X": 2.0,
                "Y": 2.0,
            },
            "wall_force_kips": {
                cid: {wall: round(cases[cid]["wall_forces_env"][wall], 2) for wall in ["S", "N", "W", "E"]}
                for cid, *_ in P.LOAD_CASES
            },
            "diaphragm_unit_shear_plf": {
                cid: {"max": round(max(cases[cid]["zone_shears_env"].values()), 2)}
                for cid, *_ in P.LOAD_CASES
            },
            "parapet_transfer_plf": {
                "_what": "the portion of the wall weight delivered to the roof by the wall above the top of deck, per foot of wall line",
                "S": round(w["parapet_transfer_plf"], 2),
                "N": round(w["parapet_transfer_plf"], 2),
                "W": round(w["parapet_transfer_plf"], 2),
                "E": round(w["parapet_transfer_plf"], 2),
            },
            "wall_anchor_force_plf": {
                "S": round(fp_plf, 2),
                "N": round(fp_plf, 2),
                "W": round(fp_plf, 2),
                "E": round(fp_plf, 2),
            },
            "ax": {
                cid: round(cases[cid]["ax"], 4)
                for cid, *_ in P.LOAD_CASES
            },
            "governing_family": {
                "S": "wall_anchorage",
                "N": "base_tiedown",
                "W": "base_tiedown",
                "E": "wall_anchorage",
            },
            "installed_cost_usd": round(sol["cost"]["total"], 2),
            "idealization": "envelope",
        },
    }

    os.makedirs(OUT_DIR, exist_ok=True)
    out_path = os.path.join(OUT_DIR, "design_record.json")
    with open(out_path, "w") as f:
        json.dump(record, f, indent=2)
    print("Wrote", out_path)


if __name__ == "__main__":
    main()
