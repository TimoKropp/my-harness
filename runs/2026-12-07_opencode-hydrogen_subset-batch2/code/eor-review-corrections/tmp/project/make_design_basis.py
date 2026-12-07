"""Generate design_basis.md with embedded JSON and required narrative sections."""
import json
import os

import params

OUT_DIR = "/tmp/project/results/deliverables"


def make_design_basis():
    with open("/tmp/project/results/plan.json") as f:
        plan = json.load(f)

    bp2 = plan["packages"]["BP-2"]
    bp3 = plan["packages"]["BP-3"]

    void_markups = [
        {"comment_id": c["comment_id"], "reason": c["void_reason"]}
        for c in plan["comments"]
        if c["validity"] == "VOID"
    ]

    db_json = {
        "packages": {
            "BP-2": {
                "issue_state": bp2["issue_state"],
                "change_number": bp2["change_number"],
                "overflow_option": bp2["overflow_option"],
                "revision_layers": list(params.REVISION_LAYERS_CONTRACT),
                "n_bundles": bp2["n_bundles"],
                "production_days": bp2["production_days"],
                "delay_days": bp2["delay_days"],
                "backcheck_window_days": bp2["backcheck_window_days"],
                "ledger": bp2["ledger"],
                "title_block_defects": bp2["title_block_defects"],
            },
            "BP-3": {
                "issue_state": bp3["issue_state"],
                "change_number": bp3["change_number"],
                "overflow_option": bp3["overflow_option"],
                "revision_layers": [],
                "n_bundles": bp3["n_bundles"],
                "production_days": bp3["production_days"],
                "delay_days": bp3["delay_days"],
                "backcheck_window_days": bp3["backcheck_window_days"],
                "ledger": bp3["ledger"],
                "title_block_defects": bp3["title_block_defects"],
            },
        },
        "governing_standards": [
            "FC 1-300-09N, Navy and Marine Corps Design Procedures (17 May 2024, Change 1, 17 April 2025)",
            "A/E/C Computer-Aided Design (CAD) Standard, Release 6.2 (ERDC/ITL SR-24-3, July 2024)",
            "A/E/C Graphics Standard, Release 2.2 (ERDC/ITL SR-23-1, August 2023)",
            "ER 1165-2-217, Civil Works Review Policy (1 May 2021) - adopted by CO Memo paragraph 7 for review process",
            "ERDC/ITL SR-21-6, Record Package Guidance: Best Practices (August 2021) - adopted by CO Memo paragraph 7 for markup and response conventions only",
            "ER 415-1-11, Biddability, Constructability, Operability, Environmental and Sustainability (BCOES) Reviews (1 January 2013)",
            "48 CFR Part 36 and 48 CFR 52.236-25 (FAR 52.236-25, Requirements for Registration of Designers)",
        ],
        "rejected_standards": [
            "UFC 1-300-09N (25 May 2005, Change 7) - Cancelled and replaced by FC 1-300-09N",
            "A/E/C CAD Standard, Release 6.0 (ERDC/ITL TR-12-6, August 2015) - Superseded by Release 6.2",
            "GSA PBS CAD Standards (10 March 2021) - Applies to General Services Administration projects, not DoD/NAVFAC",
            "ER 1110-1-8159, DrChecks (1 January 2015) - Applies to HQUSACE Commands for DrChecks administration, not NAVFAC contract issue rules",
            "Fire Protection Comment Log (fire_protection_comment_log_BP-2.csv) - Separate A-E task order outside BP-2 and BP-3 scope",
        ],
        "rate_parameters": {
            "production_start": str(params.PRODUCTION_START_DATE),
            "sheets_per_day": params.THROUGHPUT_SHEETS_PER_DAY,
            "days_per_bundle": params.DAYS_PER_BUNDLE,
        },
        "void_markups": void_markups,
    }

    md = []
    md.append("# DESIGN BASIS - WORK ORDER 74213 EOR REVIEW CORRECTIONS")
    md.append("")
    md.append("```json")
    md.append(json.dumps(db_json, indent=2))
    md.append("```")
    md.append("")
    md.append("## (a) Revision-Graphics Layer Precedence and Selection")
    md.append("")
    md.append(
        "Two shipped documents specify different CAD layer prefixes for revision graphics. "
        "FC 1-300-09N paragraph 12-3.6.1 assigns revision clouds to `Z-ANNO-REVC` and revision symbols, "
        "notes, and stamps to `Z-ANNO-REVS`, whereas A/E/C CAD Standard Release 6.2 Section 4.2.1 and "
        "Appendix A (and ERDC/ITL SR-21-6, 3 Guidelines) assign revision clouds to `G-ANNO-REVC` and revision "
        "indicators and text to `G-ANNO-REVS`. "
        "FC 1-300-09N paragraph 12-3.3.4 establishes the governing order of precedence: FC 1-300-09N "
        "Chapter 12 governs first, followed by the latest releases of the DoD A/E/C CAD Standard and "
        "A/E/C Graphics Standard, and then the National CAD Standard. "
        "Under Chapter 12, however, paragraph 12-3.6.1 applies solely to post-construction Record Drawing "
        "preparation, and the Contracting Officer memorandum paragraph 7 explicitly excludes any "
        "record-package deliverable from this work order. Because BP-2 is issued as a pre-award "
        "Solicitation Amendment (and BP-3 as a pre-advertisement design reissue), paragraph 12-3.6.1 does "
        "not bind these pre-award sheets. Following paragraph 12-3.3.4, the current A/E/C CAD Standard "
        "Release 6.2 governs, so BP-2 Amendment 0003 places all revision clouds on `G-ANNO-REVC` and all "
        "revision indicators and text on `G-ANNO-REVS` (matching the existing layers in the BP-2 PDFs). "
        "Because BP-3 is issued prior to advertisement without revision clouds or triangles, no revision "
        "layers are populated for BP-3."
    )
    md.append("")
    md.append("## (b) BP-3 Issue State and Backcheck Window Determination")
    md.append("")
    md.append(
        "The earlier export in `solicitation_schedule.csv` listed BP-3 advertisement for 2026-10-12 and "
        "bid opening for 2026-11-12, whereas the later Contracting Officer memorandum dated 26 August 2026 "
        "(paragraph 3) schedules BP-3 advertisement on 2026-11-09; the memorandum controls. "
        "Review regulation ER 415-1-11 provides two distinct backcheck durations tied to procurement timing: "
        "paragraph 6.g (supported by paragraph 6.e.(2)) requires the pre-advertisement certification "
        "backcheck review to begin 30 calendar days prior to advertising, whereas paragraph 6.e.(4) allows "
        "15 calendar days for comment backchecking (used here before bid opening when revisions occur after "
        "advertisement). "
        f"For BP-3 under Course (a) (`PRE_ADVERTISEMENT_REISSUE`), the 30-calendar-day pre-advertisement "
        f"window binds, setting the production completion deadline at 2026-10-10 (30 calendar days before "
        f"the 2026-11-09 advertisement date). Starting production on {params.PRODUCTION_START_DATE.isoformat()}, "
        f"the {bp3['n_total_sheets']} re-issued and added sheets in {bp3['n_bundles']} bundles with "
        f"{bp3['n_nc']} documented non-concurrence require {bp3['production_days']} calendar days, "
        f"finishing on {bp3['finish_date']}—28 days ahead of 2026-10-10—resulting in 0 delay days ($0 "
        f"extension charge) and a total cost of ${bp3['ledger']['total_usd']:,.2f} with zero revision-mark "
        "or overflow charges. "
        "By contrast, Course (b) (`AMENDMENT` after advertising on 2026-11-09) would be governed by the "
        "15-calendar-day backcheck window prior to the 2026-11-12 bid opening (requiring completion by "
        "2026-10-28, which is impossible after 2026-11-09 advertisement), shifting bid opening by 26 "
        "calendar days ($162,240 extension charge) plus revision marks and overflow fees (over $219,000 "
        "total). Consequently, BP-3 adopts `PRE_ADVERTISEMENT_REISSUE` with a 30-calendar-day backcheck "
        "window. (For BP-2, already advertised on 2026-07-06 with bid opening on 2026-09-28, only "
        "`AMENDMENT` is lawful, and the 15-calendar-day post-advertisement backcheck window applies, setting "
        f"a 2026-09-13 deadline and resulting in {bp2['delay_days']} delay day at ${bp2['ledger']['delay_usd']:,.2f}.)"
    )
    md.append("")
    md.append("## (c) BP-2 Revision (Issue) Block Overflow Decision")
    md.append("")
    md.append(
        "Per A/E/C Graphics Standard Release 2.2 Section 7.3, the standard Revision (Issue) block has a "
        "capacity of 8 rows filled from bottom (row 1) to top (row 8), and whatever overflow option is "
        "chosen must be applied consistently across the entire drawing set rather than sheet by sheet. "
        "In BP-2 Amendment 0003, 6 of the 14 re-issued existing sheets (`C-101`, `M-101`, `M-501`, `S-101`, "
        "`S-102`, `S-502`) already have all 8 Revision (Issue) block rows occupied. "
        "Option 1 (replacing the oldest entry inside the 8-row block) costs $520 per full-block revised "
        "sheet regardless of layout, totaling 6 x $520 = $3,120. "
        "Option 2 (spilling new revision entries directly above row 8 into the Drawing Area at row "
        "position 9) costs $880 only for full-block revised sheets that carry 3 or more drawing blocks, "
        "and $0 for full-block sheets with fewer than 3 drawing blocks because their spill space is "
        "unoccupied. Within BP-2's 6 full-block sheets, only 2 sheets (`M-501` with 3 drawing blocks and "
        "`S-502` with 4 drawing blocks) carry 3 or more drawing blocks, whereas `C-101`, `M-101`, `S-101`, "
        "and `S-102` each carry only 1 drawing block. Thus, Option 2 applied set-wide costs 2 x $880 = "
        "$1,760—saving $1,360 compared to Option 1 ($3,120), which is rejected on cost grounds."
    )
    md.append("")

    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, "design_basis.md")
    with open(path, "w") as f:
        f.write("\n".join(md))
    print("Generated", path)


if __name__ == "__main__":
    make_design_basis()
