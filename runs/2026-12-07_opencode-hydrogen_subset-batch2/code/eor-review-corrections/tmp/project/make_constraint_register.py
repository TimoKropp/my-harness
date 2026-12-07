"""Generate constraint_register.xlsx covering all governing requirements."""
import os
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill

OUT_DIR = "/tmp/project/results/deliverables"

HEADERS = [
    "req_id", "document", "clause", "requirement", "value",
    "unit", "kind", "applies_to", "resolution",
]

# Every row below cites only governing documents & verified clauses in our own words.
ROWS = [
    # 1. Governing Standards & Precedence
    ("RQ-001", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "12-3.3.4",
     "CAD standards precedence places FC 1-300-09N Chapter 12 first, then current A/E/C CAD and Graphics Standards, then NCS",
     "1", "tier", "hard", "BP-2; BP-3; revision layers",
     "Applied Chapter 12 rules first, then A/E/C CAD R6.2 and Graphics R2.2; rejected superseded R6.0, cancelled UFC 1-300-09N, and GSA PBS."),
    ("RQ-002", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "1-1",
     "FC 1-300-09N cancels and replaces prior NAVFAC design procedures edition",
     "2024", "edition", "hard", "BP-2; BP-3",
     "Applied FC 1-300-09N Change 1; excluded cancelled 2005 UFC 1-300-09N."),
    ("RQ-003", "CO Memorandum (26 August 2026)", "Paragraph 7",
     "Adopts ER 1165-2-217 and ERDC/ITL SR-21-6 for review, comment, and markup conventions, excluding Civil Works scoping and record-package deliverables",
     "2", "documents", "hard", "BP-2; BP-3; all comments",
     "Applied ER 1165-2-217 and SR-21-6 review/markup rules; excluded record-package deliverable rules."),

    # 2. Reviewer Qualification & Markup Validity
    ("RQ-004", "48 CFR 52.236-25 (FAR 52.236-25)", "52.236-25",
     "Design preparation, review, and approval require architects or engineers registered in the specific professional discipline involved",
     "1", "registration", "hard", "All comments; title block seals",
     "Voided comments from unregistered, off-roster, or out-of-discipline authors; flagged seal discipline mismatches."),
    ("RQ-005", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "2-5",
     "Each drawing must be signed, sealed, and dated only by a licensed professional registered in the discipline of the work depicted",
     "1", "discipline", "hard", "BP-2; BP-3 re-issued sheets",
     "Verified title block seals against sheet disciplines; reported E-501 (BP-2) and M-101 (BP-3) mismatches."),
    ("RQ-006", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "3-1.5",
     "Final approval requires Designer of Record registration in the discipline of the approved documents",
     "1", "discipline", "soft", "BP-2; BP-3 title blocks",
     "Checked reviewer and seal discipline alignment across all re-issued sheets."),
    ("RQ-007", "ER 1165-2-217 (1 May 2021)", "5.5.2",
     "Review team must include qualified experts in the technical disciplines matching the work reviewed",
     "1", "discipline", "hard", "EOR-2-015; EOR-2-017; EOR-2-027; EOR-3-016; EOR-3-018; EOR-3-022",
     "Voided off-roster, unregistered, and out-of-discipline comments."),
    ("RQ-008", "ER 1165-2-217 (1 May 2021)", "5.5.3",
     "Reviewers must be qualified, vetted technical specialists in their respective engineering disciplines",
     "1", "qualification", "hard", "EOR-2-017; EOR-2-027; EOR-3-022",
     "Voided K. Aoyama (unregistered Construction Rep) and off-roster authors G. Halvorsen and C. Ballantyne."),
    ("RQ-009", "ER 1165-2-217 (1 May 2021)", "5.8.1",
     "Formal review comments require direct, traceable reviewer entry and scheduling metadata",
     "1", "timestamp", "hard", "EOR-2-019; EOR-3-020",
     "Voided MK-2-019 and MK-3-020 due to null creation and modification timestamps."),
    ("RQ-010", "ER 1165-2-217 (1 May 2021)", "5.8.2",
     "Review documentation must maintain traceable concern, response, and backcheck closure prior to review closeout",
     "1", "record", "soft", "All review comments",
     "Recorded complete disposition, resolution, and closure for all 34 comments."),
    ("RQ-011", "ERDC/ITL SR-21-6 (August 2021)", "2 (Markups, p. 5)",
     "Markups must be placed on current working drawing files rather than superseded prints",
     "1", "current issue", "hard", "EOR-2-021; EOR-3-012",
     "Voided EOR-2-021 (marked on 90% superseded S-102) and EOR-3-012 (marked on 60% superseded T-501)."),
    ("RQ-012", "ER 1165-2-217 (1 May 2021)", "5.9.1.2",
     "Unresolved comments elevated for resolution are closed in the review record with elevated notation",
     "1", "closure", "hard", "EOR-2-033; EOR-3-036",
     "Recorded EOR-2-033 and EOR-3-036 as VOID/NOT_APPLICABLE with closure CLOSED_ELEVATED per 60% checklist."),
    ("RQ-013", "Review Checklists (BP-2 and BP-3, 2026-03-27)", "Row 8",
     "EOR-2-033 and EOR-3-036 were closed in the 60% review as elevated and not reopened",
     "2", "comments", "hard", "EOR-2-033; EOR-3-036",
     "Excluded both from active changes and non-concurrence charges; closed as CLOSED_ELEVATED."),
    ("RQ-014", "Reviewer Roster (reviewer_roster.csv)", "Rows 2-11",
     "Defines authorized reviewers, professional registration numbers, and registered engineering/architectural fields",
     "10", "reviewers", "hard", "All 34 comments",
     "Used roster to verify authorization, registration status, and discipline match."),
    ("RQ-015", "Fire Protection Log README (other_discipline/README.txt)", "Lines 1-4",
     "Fire protection review log belongs to a separate A-E task order outside BP-2 and BP-3 scope",
     "4", "excluded comments", "hard", "FP-2-004; FP-2-007; FP-2-011; FP-2-015",
     "Excluded fire protection comments from disposition_register.csv and cost calculations."),

    # 3. Comment Classification, Response, and Sweep
    ("RQ-016", "ER 1165-2-217 (1 May 2021)", "5.8.3",
     "Quality review comments comprise four elements: concern, basis, significance, and probable action",
     "4", "parts", "soft", "All 34 comments",
     "Evaluated all four parts of each comment to separate criteria-based directives from preferences."),
    ("RQ-017", "ER 1165-2-217 (1 May 2021)", "5.8.5",
     "Preferential comments expressing personal drafting preferences are non-directive unless adding safety, functional, or economic value",
     "1", "non-directive rule", "hard", "EOR-2-011; EOR-2-013; EOR-2-029; EOR-2-031; EOR-3-028; EOR-3-030; EOR-3-032; EOR-3-034",
     "Evaluated cost trade-off on all 8 preferential comments; issued NON_CONCUR on EOR-2-011 and EOR-3-030, CONCUR on the other 6."),
    ("RQ-018", "ER 1165-2-217 (1 May 2021)", "5.8.7",
     "Every comment response must use three parts: concur/non-concur, technical action or justification, and all changed/impacted locations",
     "3", "parts", "hard", "All valid comments",
     "Populated RESOLUTION with 3-part response and SHEETS_CHANGED / SHEETS_IMPACTED."),
    ("RQ-019", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "3-1.4",
     "Designer of Record must incorporate valid review comments or provide acceptable technical justification for non-incorporation",
     "1", "response rule", "hard", "All valid comments",
     "Incorporated all 14 valid directive comments and 6 cost-effective preferential comments; documented technical/cost non-concurrences for 2."),
    ("RQ-020", "ERDC/ITL SR-21-6 (August 2021)", "2 (Markups, p. 5)",
     "Markup color coding assigns Red to deletions, Green to additions, and Blue to clarifications",
     "3", "colors", "soft", "All sheet markups",
     "Matched annotation stroke colors to CHANGE_KIND (DELETION, ADDITION, CLARIFICATION)."),
    ("RQ-021", "ERDC/ITL SR-21-6 (August 2021)", "2 (Markups, p. 6)",
     "Revisions must update all associated views, details, sections, callouts, and the sheet index",
     "1", "sweep rule", "hard", "BP-2; BP-3 callout graphs",
     "Executed transitive cross-discipline view sweep and included GI-001 Drawing Index in re-issued sets."),
    ("RQ-022", "Drawings README (drawings/README.txt)", "Paragraph 3",
     "Callout bubbles belong to individual drawing blocks, so view changes propagate only to blocks referencing the changed view",
     "1", "block-level graph", "hard", "BP-2; BP-3 callout graphs",
     "Built block-level directed callout graph per package rather than whole-sheet propagation."),

    # 4. Issue State, Change Numbering, and Continuation Sheet
    ("RQ-023", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "18-1",
     "Design changes after advertisement and prior to contract award are issued as Solicitation Amendments",
     "1", "issue state", "hard", "BP-2; BP-3",
     "BP-2 already advertised (2026-07-06) so must be AMENDMENT; BP-3 pending advertisement can be PRE_ADVERTISEMENT_REISSUE."),
    ("RQ-024", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "18-3",
     "Amendment numbers are assigned sequentially with a three-zero-padded four-digit prefix such as 0001",
     "4", "digits", "hard", "BP-2 change_number",
     "Assigned Amendment 0003 for BP-2 (following 2 prior changes); blank for BP-3 pre-advertisement reissue."),
    ("RQ-025", "CO Memorandum (26 August 2026)", "Paragraphs 1-2",
     "BP-2 has two prior amendments so takes the next number; BP-3 takes none if incorporated before advertisement",
     "0003", "change number", "hard", "BP-2; BP-3",
     "Set BP-2 change_number=0003 and BP-3 change_number=''."),
    ("RQ-026", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "18-5",
     "Amendments require an SF 30 Continuation Sheet explaining changes and attaching combined drawing PDFs",
     "1", "document", "hard", "BP-2 continuation_sheet.md",
     "Prepared Continuation Sheet for BP-2 Amendment 0003 and pre-advertisement statement for BP-3."),
    ("RQ-027", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "18-5.1",
     "Drawing additions and replacements must be listed in Document 00 01 15 List of Drawings and updated on the Drawing Index sheet",
     "1", "index update", "hard", "GI-001; continuation_sheet.md",
     "Included GI-001 in re-issued sets for both packages and listed Document 00 01 15 in BP-2 Continuation Sheet."),
    ("RQ-028", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "Figure 18-1",
     "Establishes standard text structure for Continuation Sheet drawing index updates, sheet changes, and Document 00 01 15 tables",
     "1", "format", "soft", "continuation_sheet.md",
     "Formatted BP-2 Continuation Sheet per Figure 18-1."),

    # 5. Revision Graphics, Layers, and Revision Block Overflow
    ("RQ-029", "A/E/C CAD Standard Release 6.2 (ERDC/ITL SR-24-3, July 2024)", "4.2.1",
     "General annotation layers applicable across all disciplines use the G- discipline designator",
     "G-", "prefix", "hard", "BP-2 revision_layers",
     "Used G-ANNO-REVC and G-ANNO-REVS per A/E/C CAD Standard R6.2."),
    ("RQ-030", "A/E/C CAD Standard Release 6.2 (ERDC/ITL SR-24-3, July 2024)", "Appendix A",
     "Assigns revision clouds to layer G-ANNO-REVC and revision indicators and text to layer G-ANNO-REVS",
     "2", "layers", "hard", "BP-2 revision_layers",
     "Selected G-ANNO-REVC and G-ANNO-REVS over Z-ANNO-REVC/Z-ANNO-REVS."),
    ("RQ-031", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "12-3.6.1",
     "Z-ANNO-REVC and Z-ANNO-REVS apply only to post-construction Record Drawing preparation, not pre-award contract amendments",
     "0", "applicability", "hard", "BP-2; BP-3 revision layers",
     "Rejected Z-ANNO-REVC/Z-ANNO-REVS because work order excludes record deliverables and sheets are pre-award."),
    ("RQ-032", "ERDC/ITL SR-21-6 (August 2021)", "3 (Guidelines, p. 12)",
     "Confirms placement of revision clouds on G-ANNO-REVC and revision symbols on G-ANNO-REVS per A/E/C CAD Standard",
     "2", "layers", "soft", "BP-2 revision_layers",
     "Consistent with A/E/C CAD Standard R6.2 Appendix A."),
    ("RQ-033", "A/E/C Graphics Standard Release 2.2 (ERDC/ITL SR-23-1, August 2023)", "7.1",
     "Revisions during the advertisement period are designated as Amendments; post-award revisions are Modifications",
     "1", "designation", "soft", "BP-2; BP-3",
     "Designated BP-2 revisions as Amendment 0003."),
    ("RQ-034", "A/E/C Graphics Standard Release 2.2 (ERDC/ITL SR-23-1, August 2023)", "7.2",
     "Amendment revisions are flagged by a 0.35 mm revision cloud and equilateral triangle containing a sequential numeric character",
     "0.35", "mm", "soft", "BP-2 re-issued sheets",
     "Assigned sequential numeric mark 3 for BP-2 Amendment 0003."),
    ("RQ-035", "A/E/C Graphics Standard Release 2.2 (ERDC/ITL SR-23-1, August 2023)", "7.3",
     "Revision (Issue) block holds 8 rows filled bottom-to-top (row 1 lowest, row 8 top), MMM YYYY dates, and set-wide overflow Option 1 or Option 2",
     "8", "rows", "hard", "BP-2 revision_log.csv",
     "Selected Option 2 (spill above row 8 to row 9) set-wide for BP-2, saving $1,360 over Option 1."),

    # 6. Sheet Identification, Added-Sheet Designators, and Index Ordering
    ("RQ-036", "A/E/C CAD Standard Release 6.2 (ERDC/ITL SR-24-3, July 2024)", "Table 2-3",
     "Establishes discipline designator codes and drawing index discipline ordering (G, GI, C, S, A, M, E, T)",
     "1", "order", "hard", "sheet_index.csv",
     "Ordered both package sheet indices per Table 2-3 (S before A, M, E, T)."),
    ("RQ-037", "A/E/C CAD Standard Release 6.2 (ERDC/ITL SR-24-3, July 2024)", "Table 2-4",
     "Defines sheet type designators coupling view type to sheet number: 0 General, 1 Plans, 2 Elevations, 3 Sections, 4 Large Scale Views, 5 Details",
     "6", "types", "hard", "M-503; S-202; A-402; M-502",
     "Assigned S-202 (elevations), M-503 (details), A-402 (large-scale view), M-502 (details)."),
    ("RQ-038", "A/E/C CAD Standard Release 6.2 (ERDC/ITL SR-24-3, July 2024)", "2.4.4.1",
     "Sheets appended after existing sequential sheets take the next sequence number; supplemental letters apply only when inserted between existing numbers",
     "4", "added sheets", "hard", "M-503; S-202; A-402; M-502",
     "Numbered added sheets sequentially at end of each type series."),
    ("RQ-039", "A/E/C CAD Standard Release 6.2 (ERDC/ITL SR-24-3, July 2024)", "2.4.4.2",
     "Sheet sequence in drawing set follows Table 2-3 discipline order with general sheets preceding other sheets in each discipline",
     "1", "sequence", "hard", "sheet_index.csv",
     "Sorted sheet_index.csv by Table 2-3 discipline order, sheet type 0-5, and numeric sequence."),
    ("RQ-040", "A/E/C Graphics Standard Release 2.2 (ERDC/ITL SR-23-1, August 2023)", "2.1.11",
     "Sheet Identification block omits Sheet X of Y numbering because the Drawing Index establishes sheet order",
     "1", "index role", "soft", "GI-001; sheet_index.csv",
     "Re-issued GI-001 Drawing Index whenever sheets are added or replaced."),

    # 7. Title Blocks & Signatures
    ("RQ-041", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "12-4.1",
     "Title block CHECKED BY initials must differ from both DESIGNED BY and DRAWN BY initials, and SEAL must match the sheet discipline",
     "3", "checks", "hard", "BP-2; BP-3 re-issued sheets",
     "Identified E-501 (SEAL_DISCIPLINE_MISMATCH) & S-301 (CHK_EQUALS_DRW) in BP-2, and A-501 (CHK_EQUALS_DES) & M-101 (SEAL_DISCIPLINE_MISMATCH) in BP-3."),
    ("RQ-042", "A/E/C Graphics Standard Release 2.2 (ERDC/ITL SR-23-1, August 2023)", "2.1.9",
     "Management block requires distinct DESIGNED BY, DRAWN BY, and CHECKED BY personnel and MONTH YEAR issue date",
     "3", "roles", "soft", "BP-2; BP-3 title blocks",
     "Audited all re-issued sheet title blocks for checker independence."),

    # 8. Packaging, Schedule, Backcheck Window, and Cost Rates
    ("RQ-043", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "12-3.5.1",
     "Delivered drawing PDF files may not exceed 50 MB or 50 sheets per file",
     "50", "MB", "hard", "issue_plan.csv",
     "Packed BP-2 into 3 bundles (35.2, 38.3, 46.0 MB) and BP-3 into 2 bundles (47.4, 43.8 MB)."),
    ("RQ-044", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "12-3.5.2.1",
     "Multi-file drawing PDFs must keep complete discipline sets together without splitting discipline sheets across files",
     "1", "no split", "hard", "issue_plan.csv",
     "Kept every discipline intact inside a single bundle in both packages."),
    ("RQ-045", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "12-3.5.5",
     "Final design PDF files follow Figure 12-5 naming convention with work order, document type, and multi-file xofx suffix",
     "1", "format", "soft", "BP-3 issue_plan.csv",
     "Named BP-3 bundles 74213dwg1of2.pdf and 74213dwg2of2.pdf."),
    ("RQ-046", "FC 1-300-09N (17 May 2024, Change 1, 17 April 2025)", "12-3.5.6",
     "Amendment drawing PDF attachments append AmendXXXX and document type to the work order number",
     "1", "format", "soft", "BP-2 issue_plan.csv",
     "Named BP-2 bundles 74213Amend0003dwg1of3.pdf through 3of3.pdf."),
    ("RQ-047", "ER 415-1-11 (1 January 2013)", "6.g",
     "Pre-advertisement backcheck review for certification starts 30 calendar days prior to advertising, with all comments resolved before bid opening",
     "30", "calendar days", "hard", "BP-3 PRE_ADVERTISEMENT_REISSUE",
     "Applied 30-day pre-advertisement window to BP-3 (deadline 2026-10-10 vs ad 2026-11-09); finishes 2026-09-12 with 0 delay."),
    ("RQ-048", "ER 415-1-11 (1 January 2013)", "6.e.(4)",
     "Allows 15 calendar days for reviewer backchecking of comment dispositions prior to bid opening",
     "15", "calendar days", "hard", "BP-2 AMENDMENT",
     "Applied 15-day backcheck window before BP-2 bid opening (deadline 2026-09-13 vs 2026-09-28); 14 prod days gives 1 delay day."),
    ("RQ-049", "ER 415-1-11 (1 January 2013)", "6.e.(2)",
     "Final pre-advertisement review of completed solicitation documents occurs at least 30 calendar days prior to advertisement",
     "30", "calendar days", "soft", "BP-3 schedule",
     "Confirmed BP-3 pre-advertisement completion well ahead of 30-day window."),
    ("RQ-050", "CO Memorandum (26 August 2026)", "Paragraph 3",
     "Sets BP-3 scheduled advertisement date to 2026-11-09, superseding earlier 2026-10-12 schedule export",
     "2026-11-09", "date", "hard", "BP-3 schedule",
     "Used 2026-11-09 as controlling advertisement date for BP-3."),
    ("RQ-051", "Solicitation Schedule (solicitation_schedule.csv)", "Rows 2-3",
     "Sets BP-2 advertised 2026-07-06 and bid opening 2026-09-28; BP-3 bid opening 2026-11-12",
     "2026-09-28", "date", "hard", "BP-2; BP-3 schedule",
     "Used 2026-09-28 for BP-2 bid opening and 2026-11-12 to evaluate BP-3 post-ad alternative."),
    ("RQ-052", "CO Memorandum (26 August 2026)", "Paragraph 4",
     "Solicitation extension cost equals $2,600*D + $140*D^2 USD when production shifts controlling deadline by D calendar days",
     "2600", "USD/day", "hard", "BP-2; BP-3 delay_usd",
     "Computed BP-2 D=1 ($2,740) and BP-3 D=0 ($0)."),
    ("RQ-053", "Production Rate Schedule (production_rate_schedule.xlsx)", "PRODUCTION RATES rows 5-17; NOTES rows 1-5",
     "Establishes production start 2026-08-31, 4 sheets/day, 3 days/bundle, 1 day/non-concurrence, and all unit costs",
     "2026-08-31", "date", "hard", "BP-2; BP-3 ledgers & schedules",
     "Applied exact published rates to optimize dispositions, bundling, and overflow option."),
]


def make_constraint_register():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "CONSTRAINT REGISTER"

    header_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(bold=True, color="FFFFFF")
    ws.append(HEADERS)
    for col_idx in range(1, len(HEADERS) + 1):
        c = ws.cell(row=1, column=col_idx)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(vertical="center", wrap_text=True)

    for row in ROWS:
        ws.append(list(row))

    widths = [10, 44, 22, 60, 14, 15, 8, 32, 55]
    for idx, w in enumerate(widths, start=1):
        col_letter = openpyxl.utils.get_column_letter(idx)
        ws.column_dimensions[col_letter].width = w
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    ws.freeze_panes = "A2"

    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, "constraint_register.xlsx")
    wb.save(path)
    print(f"Generated {path} with {len(ROWS)} rows")


if __name__ == "__main__":
    make_constraint_register()
