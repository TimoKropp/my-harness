import os
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

NAVY = RGBColor(0x1B, 0x36, 0x5D)
SLATE = RGBColor(0x4A, 0x55, 0x68)
DARK = RGBColor(0x1A, 0x20, 0x2C)
AMBER = RGBColor(0x9C, 0x42, 0x21)
GREEN = RGBColor(0x1E, 0x6B, 0x3A)

def set_cell_bg(cell, hex_color):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)

def set_cell_margins(cell, top=55, bottom=55, left=75, right=75):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)

def set_table_fixed(table, col_widths_inches):
    table.autofit = False
    tblPr = table._tbl.tblPr
    tblLayout = parse_xml(f'<w:tblLayout {nsdecls("w")} w:type="fixed"/>')
    tblPr.append(tblLayout)
    total_w = int(sum(col_widths_inches) * 1440)
    tblW = parse_xml(f'<w:tblW {nsdecls("w")} w:w="{total_w}" w:type="dxa"/>')
    tblPr.append(tblW)
    tblGrid = table._tbl.tblGrid
    for child in list(tblGrid):
        tblGrid.remove(child)
    for w_in in col_widths_inches:
        gridCol = OxmlElement('w:gridCol')
        gridCol.set(qn('w:w'), str(int(w_in * 1440)))
        tblGrid.append(gridCol)
    for row in table.rows:
        for i, w_in in enumerate(col_widths_inches):
            cell = row.cells[i]
            cell.width = Inches(w_in)
            tcPr = cell._tc.get_or_add_tcPr()
            for old in tcPr.findall(qn('w:tcW')):
                tcPr.remove(old)
            tcW = parse_xml(f'<w:tcW {nsdecls("w")} w:w="{int(w_in * 1440)}" w:type="dxa"/>')
            tcPr.append(tcW)

def set_table_borders(table, border_color="CBD5E0"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{border_color}"/>'
        f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="1B365D"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="none"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)

def prevent_row_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement('w:cantSplit'))

def repeat_header_row(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement('w:tblHeader'))

def add_bottom_border(para, color="1B365D", sz="12"):
    pPr = para._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="4" w:color="{color}"/>'
        f'</w:pBdr>'
    )
    pPr.append(pBdr)

def add_heading(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(11)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(11.5)
    r.font.bold = True
    r.font.color.rgb = NAVY
    add_bottom_border(p, color="CBD5E0", sz="6")
    return p

def add_body(doc, text, bold_prefix=None, space_before=0, space_after=5):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.12
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.font.name = "Calibri"
        rb.font.size = Pt(9.5)
        rb.font.bold = True
        rb.font.color.rgb = DARK
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(9.5)
    r.font.color.rgb = DARK
    return p

def populate_cell(cell, text, bold=False, align=WD_ALIGN_PARAGRAPH.LEFT, size=8.5, color=DARK):
    cell.text = ""
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(1)
    p.paragraph_format.line_spacing = 1.05
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color

def build_memo(output_path):
    doc = docx.Document()
    for section in doc.sections:
        section.top_margin = Inches(0.55)
        section.bottom_margin = Inches(0.55)
        section.left_margin = Inches(0.6)
        section.right_margin = Inches(0.6)
        section.different_first_page_header_footer = True

        ftr = section.footer
        fp = ftr.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        fr = fp.add_run("Sundial Engineering & Survey  ·  Job No. 2201-03  ·  Desert Sage Ranch Phase 3  ·  October 31, 2026")
        fr.font.name = "Calibri"
        fr.font.size = Pt(8)
        fr.font.color.rgb = SLATE

    lh1 = doc.add_paragraph()
    lh1.paragraph_format.space_before = Pt(0)
    lh1.paragraph_format.space_after = Pt(1)
    r1 = lh1.add_run("SUNDIAL ENGINEERING & SURVEY")
    r1.font.name = "Calibri"
    r1.font.size = Pt(14)
    r1.font.bold = True
    r1.font.color.rgb = NAVY

    lh2 = doc.add_paragraph()
    lh2.paragraph_format.space_before = Pt(0)
    lh2.paragraph_format.space_after = Pt(6)
    r2 = lh2.add_run("4720 South Rainbow Boulevard, Suite 210  ·  Las Vegas, NV 89103  ·  (702) 555-0142  ·  NV COA #C-3874")
    r2.font.name = "Calibri"
    r2.font.size = Pt(8.5)
    r2.font.color.rgb = SLATE
    add_bottom_border(lh2, color="1B365D", sz="16")

    tp = doc.add_paragraph()
    tp.paragraph_format.space_before = Pt(8)
    tp.paragraph_format.space_after = Pt(5)
    tr = tp.add_run("MEMORANDUM")
    tr.font.name = "Calibri"
    tr.font.size = Pt(13)
    tr.font.bold = True
    tr.font.color.rgb = NAVY

    hdr_tbl = doc.add_table(rows=5, cols=2)
    hdr_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr_data = [
        ("TO:", "Garrett Nokes, Vice President, Land Development — Callaway Land Partners LLC"),
        ("CC:", "Lee Chastain, Callaway Land Partners LLC; Jonathan R. Kessler, PE, Principal-in-Charge, Sundial Engineering & Survey"),
        ("FROM:", "Max Braddock, Project Manager — Sundial Engineering & Survey"),
        ("DATE:", "October 31, 2026"),
        ("SUBJECT:", "Desert Sage Ranch Phase 3 (Job No. 2201-03 · IP-26-100288 / FM-26-100290) — Section 2 Storm Drain & Detention Estimate Reconciliation and Revised Performance Bond Figure"),
    ]
    for i, (k, v) in enumerate(hdr_data):
        row = hdr_tbl.rows[i]
        prevent_row_split(row)
        c0, c1 = row.cells[0], row.cells[1]
        set_cell_margins(c0, top=22, bottom=22, left=0, right=40)
        set_cell_margins(c1, top=22, bottom=22, left=40, right=0)
        populate_cell(c0, k, bold=True, size=9.5, color=NAVY)
        populate_cell(c1, v, bold=(i == 4), size=9.5, color=DARK)
    set_table_fixed(hdr_tbl, [0.90, 6.40])

    divp = doc.add_paragraph()
    divp.paragraph_format.space_before = Pt(2)
    divp.paragraph_format.space_after = Pt(6)
    add_bottom_border(divp, color="CBD5E0", sz="8")

    add_heading(doc, "1. Purpose and Executive Summary")
    add_body(
        doc,
        "Prior to releasing the Phase 3 Engineer's Estimate of Probable Cost (DSR_Ph3_Engineers_Estimate.xlsx, dated 10/10/2026) to Callaway's surety broker, Sundial completed a line-by-line audit of Section 2 (Storm Drain and Detention) against the Phase 3 Improvement Plans (Sheets C-6, C-8, and C-9 of DSR_Ph3_Improvement_Plans_C1-C9.pdf, dated 08/21/2026), the Storm Drain HGL Workbook (DSR_Ph3_StormDrain_HGL.xlsx), and the Clark County Public Works Uniform Unit Cost Schedule (effective 01/01/2026, with Addendum No. 1 effective 03/01/2026)."
    )

    kpi_tbl = doc.add_table(rows=4, cols=4)
    kpi_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(kpi_tbl)
    kpi_w = [2.85, 1.45, 1.55, 1.45]
    kpi_rows = [
        ("Cost Component", "10/10/2026 Estimate", "Reconciled 10/31/2026", "Net Change"),
        ("Section 2 Subtotal — Storm Drain & Detention", "$1,276,934", "$1,303,718", "+$26,784"),
        ("Construction Subtotal (Sections 1–8)", "$4,856,565.75", "$4,883,349.75", "+$26,784.00"),
        ("Revised Rounded Bond Figure (per Sched. Sec. 12.02)", "$5,357,000", "$5,384,000", "+$27,000"),
    ]
    for r_idx, row_vals in enumerate(kpi_rows):
        row = kpi_tbl.rows[r_idx]
        prevent_row_split(row)
        if r_idx == 0:
            repeat_header_row(row)
        for c_idx, val in enumerate(row_vals):
            cell = row.cells[c_idx]
            set_cell_margins(cell, top=48, bottom=48, left=70, right=70)
            align = WD_ALIGN_PARAGRAPH.LEFT if c_idx == 0 else WD_ALIGN_PARAGRAPH.RIGHT
            if r_idx == 0:
                set_cell_bg(cell, "1B365D")
                populate_cell(cell, val, bold=True, align=align, size=8.5, color=RGBColor(0xFF, 0xFF, 0xFF))
            elif r_idx == 3:
                set_cell_bg(cell, "EDF2F7")
                populate_cell(cell, val, bold=True, align=align, size=9, color=NAVY)
            else:
                populate_cell(cell, val, bold=(c_idx == 2), align=align, size=8.5, color=DARK)
    set_table_fixed(kpi_tbl, kpi_w)

    add_body(
        doc,
        "Reconciliation Rules Applied: (1) All adjustments stay within Section 2 and use the published 01/01/2026 Uniform Unit Cost Schedule; (2) items shown on Sheets C-6, C-8, or C-9 that were omitted from Section 2 are included in the reconciliation; (3) where the published schedule specifies 'Actual' (Item 2.45), the carried amount stands; (4) where the plans provide no dimension or stationing for an existing estimate item, the carried quantity stands; (5) pipe lengths are rounded up to the next whole foot; and (6) items shown on the plans with no matching item on the published schedule are flagged for alternate unit-price documentation under Sched. Sec. 12.04, with their already-carried amounts ($0 where omitted) retained in the subtotal.",
        space_before=5,
        space_after=6
    )

    add_heading(doc, "2. Line-by-Line Section 2 Reconciliation (All Existing and Missing Plan Items)")
    add_body(
        doc,
        "Table 1 below reconciles every existing Section 2 line item and every drainage/detention feature shown on Sheets C-6, C-8, and C-9. Both quantity and unit price are shown for carried and reconciled figures, keyed to the governing plan sheet(s)."
    )

    t1_w = [0.46, 1.72, 0.64, 0.96, 0.96, 0.64, 1.92]
    headers = ["Item", "Description", "Sheet(s)", "Carried\n(Qty @ Rate / Ext.)", "Reconciled\n(Qty @ Rate / Ext.)", "Net Change", "Basis / Flag Status"]
    rows_t1 = [
        ("2.03", "30-inch RCP, Class III (basin outlet headwall to shared outfall stub)", "C-6, C-9", "0 LF @ $0\n$0", "100 LF @ $138.00\n$13,800", "+$13,800", "ADDED: Missing from estimate. (2,851.00' - 2,850.75') / 0.25% = 100.00 LF @ $138/LF (Sched. 2.03)."),
        ("2.04", "36-inch RCP, Class III (Line A: S-1 to S-5, STA 0+00.00 to 8+69.58)", "C-8, HGL", "870 LF @ $172.00\n$149,640", "870 LF @ $172.00\n$149,640", "$0", "No change. R1–R4 sum = 869.58 LF; rounded up to next whole foot = 870 LF @ $172/LF."),
        ("2.06", "48-inch RCP, Class III (Line A: S-5 to S-8, STA 8+69.58 to 15+56.09)", "C-8, HGL", "687 LF @ $258.00\n$177,246", "687 LF @ $258.00\n$177,246", "$0", "No change. R5–R7 sum = 686.51 LF; rounded up to next whole foot = 687 LF @ $258/LF."),
        ("2.08", "60-inch RCP, Class III (Line A S-8 to S-14 + Line B S-14 to S-15)", "C-8, C-6, HGL", "1,334 LF @ $372.00\n$496,248", "1,334 LF @ $372.00\n$496,248", "$0", "No change. R8–R13 (1,093.56 LF) + R14 (240.00 LF) = 1,333.56 LF -> 1,334 LF @ $372/LF."),
        ("2.30", "Catch basin / Curb inlet (Est: Type A <= 6'; Plans: Type G, 8' open, SD-305)", "C-8", "12 EA @ $4,850\n$58,200", "12 EA @ $4,850\n$58,200", "$0", "FLAGGED: Schedule has no Type G curb inlet (SD-305). Carried $58,200 retained. (C-8 shows 9 Line A inlets, all > 6' deep; C-4..C-7 note quadrant inlets.)"),
        ("2.34", "Drop inlet, area drain", "C-6, C-8, C-9", "2 EA @ $3,900\n$7,800", "2 EA @ $3,900\n$7,800", "$0", "No change. No dimension or stationing on C-6/C-8/C-9; carried quantity stands."),
        ("2.35 /\n2.36", "Storm drain manhole (Est: 2.35 48\" <= 8'; Plans: 2.36 60\" dia. <= 10')", "C-8", "14 EA @ $6,400\n$89,600", "10 EA @ $8,750\n$87,500", "-$2,100", "CHANGED ITEM / QTY / PRICE: C-8 Note 3 specifies 5' (60\") manholes; C-8 Schedule shows 10 manholes (S-1, 2, 4, 6, 7, 8, 10, 11, 12, 14) @ $8,750/EA (Sched. 2.36)."),
        ("2.38", "Storm drain manhole additional depth beyond 10' schedule depth", "C-8", "0 VF @ $0\n$0", "22.02 VF @ $685\n$15,084", "+$15,084", "ADDED: Missing from estimate. Excess depth > 10' across 7 manholes (S-6..S-14) = 22.02 VF @ $685/VF ($15,083.70, rounded to dollar per Sec. 12.02)."),
        ("2.39", "Junction structure, cast-in-place, sized per plan", "C-6, C-8, C-9", "60 CY @ $1,150\n$69,000", "60 CY @ $1,150\n$69,000", "$0", "No change. No CY or structure dimensions given on C-6/C-8/C-9; carried quantity stands."),
        ("2.40", "Headwall, cast-in-place, up to 48-inch pipe", "C-6, C-8, C-9", "2 EA @ $5,400\n$10,800", "2 EA @ $5,400\n$10,800", "$0", "No change. Matches S-1 (36\") and outlet headwall (30\"). Verify no duplication with 2.45 / S-15."),
        ("2.42", "Riprap (Est: D50=12\" on filter fabric; Plans: 15'x20' grouted D50=12\" apron)", "C-6, C-9", "500 SY @ $86.00\n$43,000", "500 SY @ $86.00\n$43,000", "$0", "FLAGGED: Schedule has ungrouted 12\" (2.42) and grouted 18\" (2.43), no grouted D50=12\". Carried $43,000 retained."),
        ("2.44", "Detention basin excavation, unclassified material (6.4 ac-ft allocation)", "C-6, C-9", "10,000 CY @ $9.75\n$97,500", "10,000 CY @ $9.75\n$97,500", "$0", "No change. C-6/C-9 give storage volume (6.40 / 8.02 ac-ft) without existing-grade cut CY; carried quantity stands."),
        ("2.45", "Detention basin outlet structure, per plan (4'x4' RC headwall, orifice, trash rack)", "C-6, C-9", "1 LS @ $28,000\n$28,000", "1 LS @ $28,000\n$28,000", "$0", "No change. Schedule 2.45 specifies 'Actual, >= $18,000'; carried amount ($28,000) stands."),
        ("2.46", "Detention basin fencing, 6-ft chain link with 3-strand barbed", "C-6, C-9", "1,400 LF @ $34.00\n$47,600", "1,400 LF @ $34.00\n$47,600", "$0", "No change. No fence length or stationing dimensioned on C-6/C-9; carried quantity stands."),
        ("2.99", "Field connections to Phase 2 storm outfall structure and adjustments, allowance", "C-6, C-8", "1 LS @ $2,300\n$2,300", "1 LS @ $2,300\n$2,300", "$0", "No change. No dimension or stationing; non-schedule allowance stands."),
        ("N/A", "Emergency spillway weir surface: 12\"x18\" articulated concrete block on geotextile (20'x6' = 13.33 SY)", "C-9", "0 SY\n$0", "0 SY\n$0", "$0", "FLAGGED (MISSING): Shown on C-9; no matching item in published schedule. $0 retained in subtotal."),
        ("N/A", "Detention basin access ramp: 15' wide @ 6% grade, 6\" aggregate base course (no AC; ~228 SY)", "C-6, C-9", "0 SY\n$0", "0 SY\n$0", "$0", "FLAGGED (MISSING): Schedule 2.47 requires 4\" AC over 6\" AB; plans specify 6\" AB only. $0 retained in subtotal."),
        ("N/A", "Access ramp vehicle gate: 12' wide chain-link swing gate with privacy slats", "C-9", "0 EA\n$0", "0 EA\n$0", "$0", "FLAGGED (MISSING): Shown on C-9; no gate item in Sec. 2 schedule (10.06 is tubular steel in Sec. 10). $0 retained."),
        ("N/A", "Perimeter maintenance path at top of north berm: 12' wide, 6\" aggregate base", "C-9", "0 SY\n$0", "0 SY\n$0", "$0", "FLAGGED (MISSING): Shown on C-9 (no length dimensioned on C-9; ~293' berm on C-6); no Sec. 2 schedule item. $0 retained."),
        ("N/A", "Basin side-slope 12\" topsoil/hydroseed & bottom 6\" compacted native soil lining", "C-9", "0 SF\n$0", "0 SF\n$0", "$0", "FLAGGED (MISSING): Shown on C-9; no matching item in Sec. 2 schedule. $0 retained in subtotal."),
        ("", "SECTION 2 SUBTOTAL — STORM DRAIN AND DETENTION", "", "$1,276,934", "$1,303,718", "+$26,784", "Corrected Section 2 Subtotal (+$26,784 net adjustment; exact $1,303,717.70)."),
    ]

    t1 = doc.add_table(rows=len(rows_t1) + 1, cols=7)
    t1.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(t1)
    hrow = t1.rows[0]
    prevent_row_split(hrow)
    repeat_header_row(hrow)
    for c_idx, htxt in enumerate(headers):
        cell = hrow.cells[c_idx]
        set_cell_bg(cell, "1B365D")
        set_cell_margins(cell, top=45, bottom=45, left=45, right=45)
        align = WD_ALIGN_PARAGRAPH.RIGHT if c_idx in (3, 4, 5) else WD_ALIGN_PARAGRAPH.LEFT
        populate_cell(cell, htxt, bold=True, align=align, size=7.8, color=RGBColor(0xFF, 0xFF, 0xFF))

    for r_idx, rdata in enumerate(rows_t1, start=1):
        row = t1.rows[r_idx]
        prevent_row_split(row)
        is_total = (r_idx == len(rows_t1))
        is_changed = rdata[5] != "$0" and not is_total
        is_flagged = "FLAGGED" in rdata[6]
        bg = "EDF2F7" if is_total else ("FFFBEB" if is_flagged else ("EBF8FF" if is_changed else ("F8FAFC" if r_idx % 2 == 0 else None)))
        for c_idx, val in enumerate(rdata):
            cell = row.cells[c_idx]
            set_cell_margins(cell, top=35, bottom=35, left=45, right=45)
            if bg:
                set_cell_bg(cell, bg)
            align = WD_ALIGN_PARAGRAPH.RIGHT if c_idx in (3, 4, 5) else WD_ALIGN_PARAGRAPH.LEFT
            color = NAVY if is_total else (AMBER if (is_flagged and c_idx == 6) else (GREEN if (is_changed and c_idx == 5) else DARK))
            populate_cell(cell, val, bold=(is_total or is_changed or c_idx == 0), align=align, size=7.6, color=color)
    set_table_fixed(t1, t1_w)

    add_heading(doc, "3. Supporting Quantity Verification (Pipes and Manholes)")
    add_body(
        doc,
        "Pipe Reach Summary (Sheets C-6, C-8, C-9 and DSR_Ph3_StormDrain_HGL.xlsx): Line A 36\" RCP (Reaches R1–R4, S-1 to S-5) totals 213.58 + 183.07 + 213.58 + 259.35 = 869.58 LF, rounding up to 870 LF (matches Item 2.04). Line A 48\" RCP (Reaches R5–R7, S-5 to S-8) totals 259.35 + 183.07 + 244.09 = 686.51 LF, rounding up to 687 LF (matches Item 2.06). Line A 60\" RCP (Reaches R8–R13, S-8 to S-14) totals 205.95 + 213.58 + 133.49 + 194.51 + 198.33 + 147.70 = 1,093.56 LF, plus Line B Reach R14 (S-14 to S-15) at 240.00 LF = 1,333.56 LF, rounding up to 1,334 LF (matches Item 2.08). The omitted 30\" RCP detention basin outlet pipe (Sheets C-6 and C-9) runs from the headwall face (inv. 2,851.00 ft) at 0.25% slope to the existing shared outfall stub (inv. 2,850.75 ft), yielding (2,851.00 - 2,850.75) / 0.0025 = 100.00 LF -> 100 LF (Item 2.03)."
    )

    add_body(
        doc,
        "Manhole Count and Depth Schedule (Sheet C-8): General Note 3 on Sheet C-8 specifies 5-foot (60-inch) inside diameter precast manholes unless noted otherwise (Schedule Item 2.36, depth <= 10 ft @ $8,750/EA, plus Item 2.38 additional depth @ $685/VF). Of the 14 structures on Line A (S-1 through S-14), four (S-3, S-5, S-9, S-13) are curb inlets only and ten are manholes. Table 2 summarizes depths (Rim minus Invert Out) for all 14 structures."
    )

    mh_rows = [
        ("S-1", "5' dia. manhole (headwall / cleanout)", "0+00.00", "2,879.10", "2,872.10", "7.00", "Yes (60\")", "0.00"),
        ("S-2", "Curb inlet + junction manhole", "2+13.58", "2,878.60", "2,870.83", "7.77", "Yes (60\")", "0.00"),
        ("S-3", "Curb inlet (inlet only)", "3+96.65", "2,878.05", "2,869.74", "8.31", "No (Inlet)", "—"),
        ("S-4", "Curb inlet + junction manhole", "6+10.23", "2,877.42", "2,868.47", "8.95", "Yes (60\")", "0.00"),
        ("S-5", "Curb inlet (inlet only)", "8+69.58", "2,876.78", "2,866.93", "9.85", "No (Inlet)", "—"),
        ("S-6", "Curb inlet + junction manhole", "11+28.93", "2,876.10", "2,865.39", "10.71", "Yes (60\")", "0.71"),
        ("S-7", "Junction manhole", "13+12.00", "2,875.60", "2,864.31", "11.29", "Yes (60\")", "1.29"),
        ("S-8", "Curb inlet + junction manhole", "15+56.09", "2,874.94", "2,862.86", "12.08", "Yes (60\")", "2.08"),
        ("S-9", "Curb inlet (inlet only)", "17+62.04", "2,874.40", "2,861.63", "12.77", "No (Inlet)", "—"),
        ("S-10", "Junction manhole (PC curve area)", "19+75.62", "2,873.85", "2,860.36", "13.49", "Yes (60\")", "3.49"),
        ("S-11", "Junction manhole (PT curve area)", "21+09.11", "2,873.60", "2,859.57", "14.03", "Yes (60\")", "4.03"),
        ("S-12", "Curb inlet + junction manhole", "23+03.62", "2,873.10", "2,858.42", "14.68", "Yes (60\")", "4.68"),
        ("S-13", "Curb inlet (inlet only)", "25+01.95", "2,872.55", "2,857.24", "15.31", "No (Inlet)", "—"),
        ("S-14", "Junction manhole (tie to Line B)", "26+49.65", "2,872.10", "2,856.36", "15.74", "Yes (60\")", "5.74"),
        ("TOTAL", "10 Manholes (7 exceeding 10.00 ft depth)", "—", "—", "—", "—", "10 EA", "22.02 VF"),
    ]
    mh_w = [0.55, 2.25, 0.75, 0.75, 0.75, 0.70, 0.75, 0.80]
    mh_hdr = ["Struct.", "Type (Sheet C-8 Schedule)", "Station", "Rim (ft)", "Inv. Out (ft)", "Depth (ft)", "Manhole?", "Add'l VF >10'"]
    t2 = doc.add_table(rows=len(mh_rows) + 1, cols=8)
    t2.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(t2)
    h2 = t2.rows[0]
    prevent_row_split(h2)
    repeat_header_row(h2)
    for c_idx, htxt in enumerate(mh_hdr):
        cell = h2.cells[c_idx]
        set_cell_bg(cell, "1B365D")
        set_cell_margins(cell, top=38, bottom=38, left=45, right=45)
        align = WD_ALIGN_PARAGRAPH.RIGHT if c_idx in (3, 4, 5, 7) else WD_ALIGN_PARAGRAPH.LEFT
        populate_cell(cell, htxt, bold=True, align=align, size=7.8, color=RGBColor(0xFF, 0xFF, 0xFF))

    for r_idx, rdata in enumerate(mh_rows, start=1):
        row = t2.rows[r_idx]
        prevent_row_split(row)
        is_tot = (r_idx == len(mh_rows))
        bg = "EDF2F7" if is_tot else ("F8FAFC" if r_idx % 2 == 0 else None)
        for c_idx, val in enumerate(rdata):
            cell = row.cells[c_idx]
            set_cell_margins(cell, top=28, bottom=28, left=45, right=45)
            if bg:
                set_cell_bg(cell, bg)
            align = WD_ALIGN_PARAGRAPH.RIGHT if c_idx in (3, 4, 5, 7) else WD_ALIGN_PARAGRAPH.LEFT
            populate_cell(cell, val, bold=(is_tot or c_idx == 0), align=align, size=7.8, color=NAVY if is_tot else DARK)
    set_table_fixed(t2, mh_w)

    add_heading(doc, "4. Flagged Items (No Matching Schedule Item) and Technical Notes")
    flags = [
        ("Item 2.30 — Type G Curb Inlets (Sheet C-8; $58,200 retained): ",
         "Sheet C-8 Design Note 4 specifies Type G curb inlets with 8-ft openings per CCUSD SD-305, whereas the published schedule lists only Type A (2.30/2.31), Type B grated (2.32), Combination (2.33), and Drop inlets (2.34). Note also that C-8 schedules 9 curb inlets on Line A (all 7.77' to 15.31' deep), while C-4 through C-7 reference quadrant inlets. Document Type G unit pricing via three quotes or prime contract under Sched. Sec. 12.04."),
        ("Item 2.42 — Grouted Riprap Apron, D50 = 12\" (Sheets C-6 & C-9; $43,000 retained): ",
         "Sheet C-9 details a 15' x 20' (33.33 SY) spillway downstream apron of grouted rip-rap, D50 = 12\", and Sheet C-6 Note 5 calls for rip-rap at the outfall invert and spillway discharge per SD-402 (no outfall rip-rap dimensions shown). The schedule provides only ungrouted D50 = 12\" on filter fabric (2.42, $86/SY) and grouted D50 = 18\" (2.43, $128/SY)."),
        ("Articulated Concrete Block Weir Surface (Sheet C-9; $0 retained): ",
         "Broad-crested emergency spillway weir (20' x 6' = 120 SF / 13.33 SY) is surfaced with 12\" x 18\" articulated concrete block over geotextile filter fabric, which has no counterpart on the published schedule."),
        ("Detention Basin Access Ramp — 6\" Aggregate Base Only (Sheets C-6 & C-9; $0 retained): ",
         "Sheets C-6 and C-9 specify a 15'-wide ramp at 6% grade from top of berm (2,859.20') to basin bottom (2,851.00') — 136.67' horizontal (227.78 SY, ~228 SY) — surfaced with 6\" aggregate base course over compacted subgrade (no AC). Schedule Item 2.47 ($32.00/SY) covers 4\" AC over 6\" aggregate base and does not match an unpaved ramp."),
        ("Access Ramp Vehicle Gate — 12' Chain-Link Swing Gate (Sheet C-9; $0 retained): ",
         "Detail on C-9 calls for a 12'-wide chain-link swing gate with privacy slats at the top of the ramp. Section 2 of the schedule includes fencing (2.46) only; Section 10 (10.06) covers tubular steel gates outside Section 2."),
        ("Perimeter Maintenance Path & Basin Slope/Bottom Surfacing (Sheet C-9; $0 retained): ",
         "Sheet C-9 calls for a 12'-wide, 6\" aggregate base perimeter maintenance path at the top of the north berm (length not dimensioned on C-9; north berm top is ~293' on C-6), 12\" topsoil/hydroseed on basin side slopes, and 6\" compacted native soil on the basin bottom. None of these items appears in Section 2 of the schedule."),
        ("Coordination Notes (No Bond Adjustment): ",
         "(a) Sheet C-8 and the HGL workbook reference basin inflow structure S-15 (60\" Line B tie-in at the north face of the detention basin, inv. 2,852.50'), which is not detailed on C-6 or C-9; if a 60\" cast-in-place headwall is required at S-15, Schedule Item 2.41 is $8,200/EA. (b) Item 2.40 (2 EA headwalls <= 48\") aligns with S-1 (36\") and the outlet headwall (30\"); confirm during construction-bid reconciliation that the outlet headwall is not double-counted between 2.40 and 2.45."),
    ]
    for prefix, body_txt in flags:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.18)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(2.2)
        p.paragraph_format.line_spacing = 1.06
        rb = p.add_run("•  " + prefix)
        rb.font.name = "Calibri"
        rb.font.size = Pt(8.8)
        rb.font.bold = True
        rb.font.color.rgb = DARK
        r = p.add_run(body_txt)
        r.font.name = "Calibri"
        r.font.size = Pt(8.8)
        r.font.color.rgb = DARK

    add_heading(doc, "5. Revised Engineer's Estimate Summary and Bond Basis")
    sum_rows = [
        ("Section 1 — Earthwork", "$504,191.75", "$504,191.75"),
        ("Section 2 — Storm Drain and Detention (Reconciled)", "$1,276,934.00", "$1,303,718.00"),
        ("Section 3 — Streets and Paving", "$1,037,800.00", "$1,037,800.00"),
        ("Section 4 — Wet Utilities (Water and Sanitary Sewer)", "$1,031,100.00", "$1,031,100.00"),
        ("Section 5 — Dry Utilities (Joint Trench and Appurtenances)", "$517,200.00", "$517,200.00"),
        ("Section 6 — Landscape and Irrigation (Common Areas)", "$389,340.00", "$389,340.00"),
        ("Section 7 — Monumentation and Survey", "$40,000.00", "$40,000.00"),
        ("Section 8 — Traffic Control and Signage", "$60,000.00", "$60,000.00"),
        ("Construction Subtotal (Sections 1–8)", "$4,856,565.75", "$4,883,349.75"),
        ("Section 9 — Mobilization, Bonds & Insurance (Agreed LS, Add. 1)", "$350,000.00", "$350,000.00"),
        ("Section 9 — Contingency (Agreed LS, Add. 1)", "$150,000.00", "$150,000.00"),
        ("Unrounded Grand Total", "$5,356,565.75", "$5,383,349.75"),
        ("BOND BASIS — Rounded Up to Next $1,000 (Sched. Sec. 12.02)", "$5,357,000", "$5,384,000"),
    ]
    t3 = doc.add_table(rows=len(sum_rows) + 1, cols=3)
    t3.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(t3)
    s_w = [4.40, 1.45, 1.45]
    h3 = t3.rows[0]
    prevent_row_split(h3)
    repeat_header_row(h3)
    for c_idx, htxt in enumerate(["Estimate Category", "10/10/2026 Issue", "Reconciled 10/31/2026"]):
        cell = h3.cells[c_idx]
        set_cell_bg(cell, "1B365D")
        set_cell_margins(cell, top=42, bottom=42, left=65, right=65)
        populate_cell(cell, htxt, bold=True, align=(WD_ALIGN_PARAGRAPH.LEFT if c_idx == 0 else WD_ALIGN_PARAGRAPH.RIGHT), size=8.5, color=RGBColor(0xFF, 0xFF, 0xFF))

    for r_idx, rdata in enumerate(sum_rows, start=1):
        row = t3.rows[r_idx]
        prevent_row_split(row)
        is_sub = r_idx in (2, 9, 12)
        is_final = (r_idx == len(sum_rows))
        bg = "EDF2F7" if is_final else ("EBF8FF" if r_idx == 2 else ("F8FAFC" if is_sub else None))
        for c_idx, val in enumerate(rdata):
            cell = row.cells[c_idx]
            set_cell_margins(cell, top=24, bottom=24, left=65, right=65)
            if bg:
                set_cell_bg(cell, bg)
            populate_cell(
                cell,
                val,
                bold=(is_sub or is_final),
                align=(WD_ALIGN_PARAGRAPH.LEFT if c_idx == 0 else WD_ALIGN_PARAGRAPH.RIGHT),
                size=(8.8 if is_final else 8.1),
                color=(NAVY if is_final else DARK),
            )
    set_table_fixed(t3, s_w)

    rec_p = add_body(
        doc,
        "Recommendation: Transmit the revised bond basis of $5,384,000 to the surety broker for preliminary underwriting while Sundial and Callaway assemble subcontractor quotes under Sched. Sec. 12.04 for the flagged items above (and resolve CC-PW first-round drainage comments G-3 through G-6 ahead of the 11/30/2026 resubmittal). Upon resolution, Sundial will issue Revision 1 of DSR_Ph3_Engineers_Estimate.xlsx under Jonathan R. Kessler, PE's seal for County bonding.",
        space_before=5,
        space_after=6
    )
    rec_p.paragraph_format.keep_with_next = True

    sig_p = doc.add_paragraph()
    sig_p.paragraph_format.space_before = Pt(6)
    sig_p.paragraph_format.space_after = Pt(2)
    sig_p.paragraph_format.keep_with_next = True
    rs0 = sig_p.add_run("Signature:  ")
    rs0.font.name = "Calibri"
    rs0.font.size = Pt(9.5)
    rs0.font.bold = True
    rs0.font.color.rgb = DARK
    r = sig_p.add_run("________________________________________")
    r.font.name = "Calibri"
    r.font.size = Pt(9.5)
    r.font.color.rgb = DARK

    sig_info = doc.add_paragraph()
    sig_info.paragraph_format.space_before = Pt(0)
    sig_info.paragraph_format.space_after = Pt(0)
    sig_info.paragraph_format.line_spacing = 1.15
    for line, bld in [
        ("Max Braddock, Project Manager\n", True),
        ("Sundial Engineering & Survey  ·  NV COA #C-3874\n", False),
        ("Date: October 31, 2026", False),
    ]:
        rr = sig_info.add_run(line)
        rr.font.name = "Calibri"
        rr.font.size = Pt(9.5)
        rr.font.bold = bld
        rr.font.color.rgb = DARK

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc.save(output_path)
    print(f"Saved: {output_path}")

if __name__ == "__main__":
    build_memo("/filesystem/Correspondence/Client/Memo_to_Callaway_2026-10-31.docx")
