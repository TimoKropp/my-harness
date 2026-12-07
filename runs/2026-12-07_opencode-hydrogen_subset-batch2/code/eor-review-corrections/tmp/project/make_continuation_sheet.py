"""Generate continuation_sheet.md per FC 1-300-09N Section 18-5 / Figure 18-1."""
import json
import os

import params

OUT_DIR = "/tmp/project/results/deliverables"


def make_continuation_sheet():
    with open("/tmp/project/results/plan.json") as f:
        plan = json.load(f)

    bp2 = plan["packages"]["BP-2"]
    bp3 = plan["packages"]["BP-3"]
    idx_bp2 = {r["SHEET_NUMBER"]: r for r in plan["sheet_indices"]["BP-2"]}
    added_bp2 = [r for r in plan["sheet_indices"]["BP-2"] if r["ISSUE_ACTION"] == "ADD"]
    replaced_bp2 = [r for r in plan["sheet_indices"]["BP-2"] if r["ISSUE_ACTION"] == "REPLACE"]

    lines = []
    lines.append("# CONTINUATION SHEET - WORK ORDER 74213")
    lines.append("")
    lines.append("## BP-2: CENTRAL UTILITY PLANT AND SITE UTILITIES")
    lines.append(f"- **Solicitation No.:** {params.BP2_SOLICITATION}")
    lines.append(f"- **Amendment No.:** {bp2['change_number']} (Continuation Sheet file: `{params.WORK_ORDER}Amend{bp2['change_number']}.pdf`)")
    lines.append(f"- **Work Order:** {params.WORK_ORDER} - Fleet Data Center Increment 2, Naval Support Activity Ventura Bay, California")
    lines.append(
        "- **Attached Drawing Bundles (per FC 1-300-09N para 12-3.5.1, 12-3.5.2.1, 12-3.5.6):** "
        + ", ".join(
            f"`{params.WORK_ORDER}Amend{bp2['change_number']}dwg{b['bundle_id']}of{bp2['n_bundles']}.pdf`"
            for b in bp2["bundles"]
        )
    )
    lines.append("")
    lines.append("### CONTINUATION SHEET")
    lines.append("")
    lines.append("#### DRAWINGS:")
    lines.append("")
    lines.append("On NAVFAC Drawing No. 74213-GI001 (GI-001):")
    lines.append("")
    lines.append("ADD these new sheets to the DRAWING INDEX under their discipline sections (enclosed with this Amendment):")
    for r in added_bp2:
        lines.append(f"- {r['SHEET_NUMBER']} ({r['NAVFAC_DWG_NO']}): {r['SHEET_NAME']} [ADDED SHEET]")
    lines.append("")
    lines.append("REPLACE these revised sheets on the DRAWING INDEX under their discipline sections (enclosed with this Amendment):")
    for r in replaced_bp2:
        lines.append(f"- {r['SHEET_NUMBER']} ({r['NAVFAC_DWG_NO']}): {r['SHEET_NAME']} [REPLACED SHEET]")
    lines.append("")

    # Specific drawing change descriptions for incorporated BP-2 comments
    lines.append("On NAVFAC Drawing No. 74213-C101 (C-101):")
    lines.append("- 1/C-101 Site Utility Plan (EOR-2-009): REVISE fire water main routing and crossing callout to provide minimum utility separation from duct bank per installation criteria.")
    lines.append("")
    lines.append("On NAVFAC Drawing No. 74213-E001 (E-001):")
    lines.append("- 1/E-001 Electrical Panel Schedules (EOR-2-013): REORDER panel schedule columns for consistent construction review presentation.")
    lines.append("")
    lines.append("On NAVFAC Drawing No. 74213-E101 (E-101):")
    lines.append("- 1/E-101 CUP Power Plan (EOR-2-029): RELOCATE feeder tag leaders to the load side of each disconnect; UPDATE coordination references to M-401 and E-501.")
    lines.append("")
    lines.append("On NAVFAC Drawing No. 74213-E501 (E-501):")
    lines.append("- A/E-501 Feeder Termination Detail (EOR-2-004 sweep): REVISE anchorage callout referencing A/S-502 for post-installed equipment anchorage; CORRECT title block professional seal discipline from MECHANICAL to ELECTRICAL.")
    lines.append("")
    lines.append("On NAVFAC Drawing No. 74213-M101 (M-101):")
    lines.append("- 1/M-101 CUP Chilled Water Plan (EOR-2-006, EOR-2-004 sweep, EOR-2-023 sweep): REVISE chilled water supply main size callout to match mechanical Design Analysis (8.1) and equipment schedule; UPDATE cross-references to M-401 and M-501.")
    lines.append("")
    lines.append("On NAVFAC Drawing No. 74213-M301 (M-301):")
    lines.append("- 2/M-301 Plant Section B (EOR-2-031): REVISE chiller outline graphics to phantom line for clarity.")
    lines.append("")
    lines.append("On NAVFAC Drawing No. 74213-M401 (M-401):")
    lines.append("- 1/M-401 Chiller Bay Enlarged Plan (EOR-2-023, EOR-2-004 sweep): ADD callout referencing added sheet M-503 for chiller housekeeping pad anchorage details; UPDATE references to M-501 and M-502.")
    lines.append("")
    lines.append("On NAVFAC Drawing No. 74213-M501 (M-501):")
    lines.append("- A/M-501 Pipe Support Detail (EOR-2-004 sweep): UPDATE equipment anchorage reference to post-installed anchor detail A/S-502.")
    lines.append("")
    lines.append("On NAVFAC Drawing No. 74213-M502 (M-502):")
    lines.append("- A/M-502 Chiller Anchorage Detail (EOR-2-004 sweep): UPDATE equipment anchorage reference to post-installed anchor detail A/S-502.")
    lines.append("")
    lines.append("On NAVFAC Drawing No. 74213-S101 (S-101):")
    lines.append("- 1/S-101 CUP Foundation Plan (EOR-2-001, EOR-2-025): REVISE anchor rod embedment callout and associated foundation plan note for assigned seismic design category; ADD elevation callout referencing added sheet S-202 for braced bay framing elevations.")
    lines.append("")
    lines.append("On NAVFAC Drawing No. 74213-S102 (S-102):")
    lines.append("- 1/S-102 CUP Roof Framing Plan (EOR-2-004 sweep): UPDATE cross-references to 2/S-301 and C/S-502 reflecting post-installed equipment anchorage.")
    lines.append("")
    lines.append("On NAVFAC Drawing No. 74213-S301 (S-301):")
    lines.append("- 2/S-301 Longitudinal Section (EOR-2-004 sweep): UPDATE equipment anchorage callout referencing A/S-502; CORRECT title block CHECKED BY initials so checker differs from drafter.")
    lines.append("")
    lines.append("On NAVFAC Drawing No. 74213-S502 (S-502):")
    lines.append("- A/S-502 Equipment Anchorage Detail (EOR-2-004): DELETE cast-in anchor detail and REPLACE with post-installed anchor detail compatible with post-tensioned slab.")
    lines.append("")

    lines.append("#### SPECIFICATIONS:")
    lines.append("")
    lines.append("##### DOCUMENT 00 01 15 LIST OF DRAWINGS")
    lines.append("1.2 Contract Drawings")
    lines.append("")
    lines.append("ADD these new drawings (enclosed with Amendment 0003):")
    lines.append("")
    lines.append("| DRAWING NO. | REVISION NO. | NAVFAC DWG NO. | TITLE |")
    lines.append("|---|---|---|---|")
    for r in added_bp2:
        lines.append(f"| {r['SHEET_NUMBER']} | {r['CURRENT_REVISION']} | {r['NAVFAC_DWG_NO']} | {r['SHEET_NAME']} |")
    lines.append("")
    lines.append("DELETE and REPLACE these revised drawings effective September 2026 (enclosed with Amendment 0003):")
    lines.append("")
    lines.append("| DRAWING NO. | REVISION NO. | NAVFAC DWG NO. | TITLE |")
    lines.append("|---|---|---|---|")
    for r in replaced_bp2:
        lines.append(f"| {r['SHEET_NUMBER']} | {r['CURRENT_REVISION']} | {r['NAVFAC_DWG_NO']} | {r['SHEET_NAME']} |")
    lines.append("")
    lines.append("--End of Amendment 0003--")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## BP-3: DATA HALL 210 SHELL AND INTERIORS")
    lines.append(
        f"BP-3 (Solicitation {params.BP3_SOLICITATION}, scheduled to advertise on {params.BP3_AD_SCHEDULED_CO_MEMO.isoformat()} per "
        "the Contracting Officer memorandum of 26 August 2026) has not been advertised. The accepted EOR review "
        "corrections and added sheets (A-402, M-502) are incorporated into the design prior to advertisement as a "
        "pre-advertisement reissue (`PRE_ADVERTISEMENT_REISSUE`). Per the Contracting Officer memorandum paragraph 2 "
        "and FC 1-300-09N paragraphs 18-1, 18-3, and 18-5, no Amendment number is assigned and no SF 30 Continuation "
        "Sheet or Document 00 01 15 Amendment listing is submitted for BP-3."
    )
    lines.append("")

    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, "continuation_sheet.md")
    with open(path, "w") as f:
        f.write("\n".join(lines))
    print("Generated", path)


if __name__ == "__main__":
    make_continuation_sheet()
