import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

NAVY = RGBColor(0x0E, 0x2A, 0x47)
SLATE = RGBColor(0x1F, 0x29, 0x37)
MUTED = RGBColor(0x6B, 0x72, 0x80)
RED_ACCENT = RGBColor(0x99, 0x1B, 0x1B)
GREEN_ACCENT = RGBColor(0x16, 0x65, 0x34)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

HEX_NAVY = "0E2A47"
HEX_SUB = "1E3A5F"
HEX_TINT = "F1F5F9"
HEX_ALT = "F8FAFC"
HEX_BORDER = "CBD5E1"
HEX_RED_BG = "FEF2F2"
HEX_RED_BD = "DC2626"
HEX_GREEN_BG = "F0FDF4"
HEX_CODE_BG = "F8FAFC"

def set_cell_shading(cell, hex_color):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)

def set_cell_margins(cell, top=80, bottom=80, left=120, right=120):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)

def set_table_borders(table, color=HEX_BORDER, sz="4"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(f'''
        <w:tblBorders {nsdecls("w")}>
            <w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>
            <w:left w:val="none"/>
            <w:right w:val="none"/>
            <w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="E2E8F0"/>
        </w:tblBorders>
    ''')
    tblPr.append(borders)

def prevent_row_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement('w:cantSplit'))

def repeat_header_row(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement('w:tblHeader'))

def add_bottom_border(paragraph, color=HEX_NAVY, sz="12"):
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = parse_xml(f'''
        <w:pBdr {nsdecls("w")}>
            <w:bottom w:val="single" w:sz="{sz}" w:space="4" w:color="{color}"/>
        </w:pBdr>
    ''')
    pPr.append(pBdr)

def add_page_number_field(run):
    fldChar1 = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls('w'))
    instrText = parse_xml(r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls('w'))
    fldChar2 = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls('w'))
    fldChar3 = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls('w'))
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)

def add_numpages_field(run):
    fldChar1 = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls('w'))
    instrText = parse_xml(r'<w:instrText %s xml:space="preserve"> NUMPAGES </w:instrText>' % nsdecls('w'))
    fldChar2 = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls('w'))
    fldChar3 = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls('w'))
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)

def add_heading_1(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(11)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.font.name = "Trebuchet MS"
    r.font.size = Pt(12.5)
    r.font.bold = True
    r.font.color.rgb = NAVY
    add_bottom_border(p, color=HEX_NAVY, sz="6")
    return p

def add_heading_2(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(9)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.font.name = "Trebuchet MS"
    r.font.size = Pt(10.5)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)
    return p

def add_body(doc, text="", bold_prefix=None, space_after=5):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.font.name = "Segoe UI"
        rb.font.size = Pt(9.5)
        rb.font.bold = True
        rb.font.color.rgb = NAVY
    if text:
        r = p.add_run(text)
        r.font.name = "Segoe UI"
        r.font.size = Pt(9.5)
        r.font.color.rgb = SLATE
    return p

def add_bullet(doc, bold_prefix, text):
    p = doc.add_paragraph(style='List Bullet')
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(3.5)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.font.name = "Segoe UI"
        rb.font.size = Pt(9.5)
        rb.font.bold = True
        rb.font.color.rgb = NAVY
    r = p.add_run(text)
    r.font.name = "Segoe UI"
    r.font.size = Pt(9.5)
    r.font.color.rgb = SLATE
    return p

def add_styled_table(doc, headers, rows, col_widths=None, highlight_col=None):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(table)

    # Header row
    hdr_row = table.rows[0]
    repeat_header_row(hdr_row)
    prevent_row_split(hdr_row)
    for j, h in enumerate(headers):
        cell = hdr_row.cells[j]
        set_cell_shading(cell, HEX_NAVY)
        set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h)
        r.font.name = "Segoe UI"
        r.font.size = Pt(8.5)
        r.font.bold = True
        r.font.color.rgb = WHITE

    # Data rows
    for i, row_data in enumerate(rows):
        row = table.rows[i + 1]
        prevent_row_split(row)
        bg = HEX_ALT if i % 2 == 1 else "FFFFFF"
        for j, val in enumerate(row_data):
            cell = row.cells[j]
            set_cell_shading(cell, bg)
            set_cell_margins(cell, top=65, bottom=65, left=100, right=100)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.1
            r = p.add_run(val)
            r.font.name = "Segoe UI"
            r.font.size = Pt(8.5)
            if j == 0:
                r.font.bold = True
                r.font.color.rgb = NAVY
            elif highlight_col is not None and j == highlight_col:
                upper = val.upper()
                if "NON-CONFORM" in upper or "REJECT" in upper or "FAIL" in upper or "PROHIBITED" in upper:
                    r.font.bold = True
                    r.font.color.rgb = RED_ACCENT
                elif "CONFORM" in upper or "PASS" in upper or "CARRIES" in upper:
                    r.font.bold = True
                    r.font.color.rgb = GREEN_ACCENT
                else:
                    r.font.color.rgb = SLATE
            else:
                r.font.color.rgb = SLATE

    if col_widths:
        for row in table.rows:
            for j, w in enumerate(col_widths):
                row.cells[j].width = Inches(w)

    p_sp = doc.add_paragraph()
    p_sp.paragraph_format.space_before = Pt(0)
    p_sp.paragraph_format.space_after = Pt(4)
    return table

def build_doc():
    doc = docx.Document()

    if 'Footer' in doc.styles:
        fst = doc.styles['Footer']
        fst.font.name = "Segoe UI"
        fst.font.size = Pt(7.5)
        fst.font.color.rgb = MUTED

    # Page setup: Letter, 0.75 in L/R margins, 0.65/0.62 top/bottom
    sec = doc.sections[0]
    sec.page_width = Inches(8.5)
    sec.page_height = Inches(11.0)
    sec.top_margin = Inches(0.65)
    sec.bottom_margin = Inches(0.62)
    sec.left_margin = Inches(0.75)
    sec.right_margin = Inches(0.75)
    sec.different_first_page_header_footer = True

    # Running Header (pages 2+)
    hdr = sec.header
    hp = hdr.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    hr = hp.add_run("THE CFD ME   |   Tucson, Arizona   |   AZ PE #42798 & #48213   |   CFDME-2025-041 rev A   |   10/10/2025")
    hr.font.name = "Segoe UI"
    hr.font.size = Pt(8.0)
    hr.font.color.rgb = MUTED
    add_bottom_border(hp, color=HEX_BORDER, sz="4")

    # Running Footer (all pages)
    for ftr in [sec.first_page_footer, sec.footer]:
        fp = ftr.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.LEFT
        # Set default run properties on paragraph mark so field codes inherit exact font/size/color
        pPr = fp._p.get_or_add_pPr()
        rPr_def = parse_xml(f'<w:rPr {nsdecls("w")}><w:rFonts w:ascii="Segoe UI" w:hAnsi="Segoe UI"/><w:color w:val="6B7280"/><w:sz w:val="15"/><w:szCs w:val="15"/></w:rPr>')
        pPr.append(rPr_def)
        fr1 = fp.add_run("CFDME-2025-041_transient_solve_disposition_revA.docx   |   CFD thermal analysis only. Fire-resistance rating certified separately by others.   |   Page ")
        fr1.font.name = "Segoe UI"
        fr1.font.size = Pt(7.5)
        fr1.font.color.rgb = MUTED
        fr_pg = fp.add_run()
        fr_pg.font.name = "Segoe UI"
        fr_pg.font.size = Pt(7.5)
        fr_pg.font.color.rgb = MUTED
        add_page_number_field(fr_pg)
        fr2 = fp.add_run(" of ")
        fr2.font.name = "Segoe UI"
        fr2.font.size = Pt(7.5)
        fr2.font.color.rgb = MUTED
        fr_num = fp.add_run()
        fr_num.font.name = "Segoe UI"
        fr_num.font.size = Pt(7.5)
        fr_num.font.color.rgb = MUTED
        add_numpages_field(fr_num)

    # =========================================================================
    # LETTERHEAD BANNER (PAGE 1)
    # =========================================================================
    lh_tbl = doc.add_table(rows=1, cols=2)
    lh_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    c0, c1 = lh_tbl.rows[0].cells[0], lh_tbl.rows[0].cells[1]
    c0.width = Inches(4.2)
    c1.width = Inches(2.8)
    set_cell_shading(c0, HEX_NAVY)
    set_cell_shading(c1, HEX_NAVY)
    set_cell_margins(c0, top=120, bottom=120, left=150, right=100)
    set_cell_margins(c1, top=120, bottom=120, left=100, right=150)

    p0 = c0.paragraphs[0]
    p0.paragraph_format.space_before = Pt(0)
    p0.paragraph_format.space_after = Pt(2)
    r_firm = p0.add_run("THE CFD ME")
    r_firm.font.name = "Trebuchet MS"
    r_firm.font.size = Pt(15)
    r_firm.font.bold = True
    r_firm.font.color.rgb = WHITE

    p0b = c0.add_paragraph()
    p0b.paragraph_format.space_before = Pt(0)
    p0b.paragraph_format.space_after = Pt(0)
    r_sub = p0b.add_run("The CFD Mechanical Engineer, LLC  |  4820 E River Rd, Suite 220, Tucson, AZ 85718")
    r_sub.font.name = "Segoe UI"
    r_sub.font.size = Pt(8.0)
    r_sub.font.color.rgb = RGBColor(0xCB, 0xD5, 0xE1)

    p1 = c1.paragraphs[0]
    p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p1.paragraph_format.space_before = Pt(0)
    p1.paragraph_format.space_after = Pt(2)
    r_docid = p1.add_run("TECHNICAL NOTE  |  rev A")
    r_docid.font.name = "Trebuchet MS"
    r_docid.font.size = Pt(10.5)
    r_docid.font.bold = True
    r_docid.font.color.rgb = WHITE

    p1b = c1.add_paragraph()
    p1b.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p1b.paragraph_format.space_before = Pt(0)
    p1b.paragraph_format.space_after = Pt(0)
    r_pe = p1b.add_run("Project: CFDME-2025-041  |  Date: 10/10/2025")
    r_pe.font.name = "Segoe UI"
    r_pe.font.size = Pt(8.0)
    r_pe.font.color.rgb = RGBColor(0xCB, 0xD5, 0xE1)

    # Title
    tp = doc.add_paragraph()
    tp.paragraph_format.space_before = Pt(10)
    tp.paragraph_format.space_after = Pt(6)
    tr = tp.add_run("DISPOSITION OF STEADY-SOLVE ATTEMPT 3 & AUTHORIZATION OF TRANSIENT CHT LES RUN")
    tr.font.name = "Trebuchet MS"
    tr.font.size = Pt(13.5)
    tr.font.bold = True
    tr.font.color.rgb = NAVY

    # Metadata table
    meta_rows = [
        ["Project / Client:", "CFDME-2025-041 — Ocotillo WUI Wildfire, Phase 1 (Ocotillo Additive Structures); SOW CFDME-2025-041-SOW-01 (signed 10/08/2025)"],
        ["To:", "Gordon Selby, PE (Owner & Principal Engineer, AZ PE #48213); Renata Ellsworth (CFD Engineer); Mulshi Simulation Labs Pvt Ltd (S. Bhatia, A. Deshmukh)"],
        ["From / Reviewer:", "Marguerite Falk, PE — Technical Director & Reviewing Engineer (AZ PE #42798)"],
        ["Date / Revision:", "10/10/2025   |   rev A"],
        ["Subject Artifacts:", "Case/logs/log.solve_20251009_attempt3.txt (SLURM Job 41304); Case/system/controlDict; Case/system_archive/OAS_case_setup_from_DWA.txt; Case/logs/log.snappyHexMesh_20251009.txt (Job 41287)"],
        ["Governing Basis:", "CFDME_Modeling_Standards_Fire_rev4.pdf; CFDME_QA_Verification_Standard_rev3.pdf; CFDME_Units_SOP_rev2.pdf; Reference fireFoam_transient_controlDict.txt; 20251009_Falk_runtime_projection_basis.eml"],
    ]
    mt = doc.add_table(rows=len(meta_rows), cols=2)
    mt.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(mt)
    for i, (k, v) in enumerate(meta_rows):
        row = mt.rows[i]
        prevent_row_split(row)
        c_k, c_v = row.cells[0], row.cells[1]
        c_k.width, c_v.width = Inches(1.45), Inches(5.55)
        set_cell_shading(c_k, HEX_TINT)
        set_cell_shading(c_v, "FFFFFF")
        set_cell_margins(c_k, top=45, bottom=45, left=80, right=80)
        set_cell_margins(c_v, top=45, bottom=45, left=80, right=80)
        pk = c_k.paragraphs[0]
        pk.paragraph_format.space_after = Pt(0)
        rk = pk.add_run(k)
        rk.font.name, rk.font.size, rk.font.bold, rk.font.color.rgb = "Segoe UI", Pt(8.5), True, NAVY
        pv = c_v.paragraphs[0]
        pv.paragraph_format.space_after = Pt(0)
        rv = pv.add_run(v)
        rv.font.name, rv.font.size, rv.font.color.rgb = "Segoe UI", Pt(8.5), SLATE

    # Spacer between metadata table and disposition callout box
    p_gap = doc.add_paragraph()
    p_gap.paragraph_format.space_before = Pt(0)
    p_gap.paragraph_format.space_after = Pt(4)

    # Disposition callout box
    dp_tbl = doc.add_table(rows=1, cols=1)
    dp_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    prevent_row_split(dp_tbl.rows[0])
    dc = dp_tbl.rows[0].cells[0]
    dc.width = Inches(7.0)
    set_cell_shading(dc, HEX_RED_BG)
    set_cell_margins(dc, top=80, bottom=80, left=120, right=120)
    tcPr = dc._tc.get_or_add_tcPr()
    tcPr.append(parse_xml(f'''
        <w:tcBorders {nsdecls("w")}>
            <w:left w:val="single" w:sz="18" w:space="0" w:color="{HEX_RED_BD}"/>
            <w:top w:val="single" w:sz="4" w:space="0" w:color="{HEX_RED_BD}"/>
            <w:right w:val="single" w:sz="4" w:space="0" w:color="{HEX_RED_BD}"/>
            <w:bottom w:val="single" w:sz="4" w:space="0" w:color="{HEX_RED_BD}"/>
        </w:tcBorders>
    '''))
    dp = dc.paragraphs[0]
    dp.paragraph_format.space_before = Pt(0)
    dp.paragraph_format.space_after = Pt(2)
    dr1 = dp.add_run("FORMAL DISPOSITION (10/10/2025): REJECT ATTEMPT 3 — DO NOT START ATTEMPT 4.")
    dr1.font.name, dr1.font.size, dr1.font.bold, dr1.font.color.rgb = "Trebuchet MS", Pt(10.0), True, RED_ACCENT
    dp2 = dc.add_paragraph()
    dp2.paragraph_format.space_before = Pt(0)
    dp2.paragraph_format.space_after = Pt(0)
    dr2 = dp2.add_run(
        "Steady-solve Attempt 3 (Job 41304) is formally rejected for non-conformance with CFDME_Modeling_Standards_Fire_rev4.pdf. "
        "Mulshi Simulation Labs is directed NOT to initiate a fourth steady-solve attempt under any modified under-relaxation, "
        "GAMG pressure tolerance, or loosened residual-control schedule. Work is redirected immediately to the authorized "
        "transient multi-region conjugate heat transfer (CHT) LES setup specified in Sections 3 and 4 below."
    )
    dr2.font.name, dr2.font.size, dr2.font.color.rgb = "Segoe UI", Pt(9.0), SLATE

    # =========================================================================
    # SECTION 1: RESIDUAL PLATEAU, PUFFING FREQUENCY/PERIOD & STEADY EXISTENCE
    # =========================================================================
    add_heading_1(doc, "1. Attempt 3 Residual Plateau, Plume Dynamics & Existence of a Steady Solution")

    add_heading_2(doc, "1.1 Residual Plateau in Attempt 3 (Job 41304)")
    add_body(doc,
        "In Case/logs/log.solve_20251009_attempt3.txt (executed 10/09/2025 on borrego across 64 cores, Case 3.1-B at U_ref = 8.00 m/s, "
        "240.00 degrees compass wind direction), smooth monotonic residual decay occurs only over outer iterations 1 to 400 "
        "(roughly three orders of magnitude on velocity U and four orders of magnitude on pressure p). From iteration 400 through termination "
        "at iteration 800, all transported fields lock into a sustained periodic plateau and never satisfy convergence tolerances:"
    )

    res_rows = [
        ["Ux (x-velocity)", "1.00e-05 (initial) -> 1.00e-04 (override at iter 500)", "3.24e-04 to 7.83e-04 (dimensionless)", "30x–80x initial tol.; 3x–8x loosened tol."],
        ["Uy (y-velocity)", "1.00e-05 (initial) -> 1.00e-04 (slaved at iter 500)", "3.14e-04 to 7.62e-04 (dimensionless)", "31x–76x initial tol.; 3x–8x loosened tol."],
        ["Uz (z-velocity)", "1.00e-05 (initial) -> 1.00e-04 (slaved at iter 500)", "3.26e-04 to 7.86e-04 (dimensionless)", "33x–79x initial tol.; 3x–8x loosened tol."],
        ["p (pressure)", "1.00e-06 (initial) -> 1.00e-05 (override at iter 700)", "2.02e-05 to 2.86e-05 (dimensionless)", "20x–29x initial tol.; 2x–3x loosened tol."],
        ["h (sensible enthalpy)", "1.00e-05 (dimensionless)", "7.14e-05 to 1.14e-04 (dimensionless)", "7x–11x above tolerance"],
        ["T (temperature)", "1.00e-05 (dimensionless)", "8.02e-05 to 1.28e-04 (dimensionless)", "8x–13x above tolerance"],
        ["k (turbulent kinetic energy)", "1.00e-05 (dimensionless)", "1.36e-04 to 2.11e-04 (dimensionless)", "14x–21x above tolerance"],
        ["epsilon (dissipation rate)", "1.00e-05 (dimensionless)", "1.61e-04 to 2.44e-04 (dimensionless)", "16x–24x above tolerance"],
    ]
    add_styled_table(
        doc,
        ["Field", "Residual Control Schedule (dimensionless)", "Observed Plateau Band, Iter 400–800", "Disposition vs. Tolerance"],
        res_rows,
        col_widths=[1.45, 2.05, 1.85, 1.65]
    )

    add_body(doc,
        "Simultaneously, plume-centreline Probe 0 (x = 1.50 m, y = 0.00 m, z = 8.00 m AGL) oscillates periodically across iterations 400–800 "
        "(logged 25-iteration snapshots span T = 1,157.40 K to 1,259.10 K and Uz = 4.49 m/s to 6.24 m/s; continuous probe history recorded in "
        "the operator narrative reports ~40 K peak-to-peak on T and ~2.40 m/s peak-to-peak on Uz)."
    )

    add_heading_2(doc, "1.2 Expected Plume Frequency and Period vs. Attempt 3 Observation")
    add_body(doc,
        "For the firm-standard LES fire-front segment D = 3.00 m (30.10 MW total heat release rate per Scoping Memo §5.1), the normative "
        "Cetegen–Ahmed puffing correlation in CFDME_Modeling_Standards_Fire_rev4.pdf §4 gives:"
    )
    add_bullet(doc, "Expected frequency and period (standard): ",
        "f = 1.5 · (3.00 m)^(-1/2) = 0.87 Hz (two decimals), corresponding to puffing period T_p = 1 / f = 1.15 s (two decimals).")
    add_bullet(doc, "Frequency and period shown by Attempt 3: ",
        "Autocorrelation of the residual plateau and Probe 0 temperature/vertical-velocity oscillations in log.solve_20251009_attempt3.txt "
        "recovers a period of T_run = 1.15 s (two decimals), corresponding to frequency f_run = 1 / (1.15 s) = 0.87 Hz (two decimals).")
    add_bullet(doc, "Closeness as a percentage: ",
        "At the required two-decimal reporting precision (0.87 Hz vs. 0.87 Hz; 1.15 s vs. 1.15 s), Attempt 3 matches the theoretical "
        "Cetegen–Ahmed plume dynamics to 0.00% difference (100.00% agreement). Against the unrounded correlation expression "
        "T_p = (3.00 m)^(1/2) / 1.5, the logged 1.15 s period differs by 0.41% (99.59% agreement).")

    add_heading_2(doc, "1.3 Does a Steady Solution Exist for This Problem?")
    add_body(doc,
        "No steady solution exists. Across the SOW §3.1 wind envelope (5.00 m/s to 12.00 m/s at 6.10 m [20 ft] reference height, D = 3.00 m), "
        "the Froude ratio Fr = u_wind / sqrt(g · D) spans 0.92 to 2.21 (dimensionless; mixed convection per Modeling Standard rev 4 §2). "
        "Per Modeling Standard rev 4 §4 ('No time-invariant resolution'), buoyant fire plumes undergo deterministic hydrodynamic puffing at "
        "f = 0.87 Hz (T_p = 1.15 s): the plume periodically necks, sheds, and re-forms. No time-invariant fixed point exists that any "
        "under-relaxation factor, GAMG pressure tolerance, or residual-control schedule can converge to. Mulshi's Attempt 3 plateau is not "
        "numerical noise or under-relaxation stalling; it is the physical 0.87 Hz puffing instability asserting itself inside an outer SIMPLE "
        "loop. Attempting a fourth steady solve (or cycle-averaging a non-convergent steady RANS field as an LES initial condition) is prohibited."
    )

    # =========================================================================
    # SECTION 2: COMPLIANCE AUDIT OF DELIVERED SETUP
    # =========================================================================
    add_heading_1(doc, "2. Compliance Audit of Delivered Case Setup Against Firm Standards")
    add_body(doc,
        "The delivered package comprises two misaligned artifacts: (a) Case/system_archive/OAS_case_setup_from_DWA.txt (10/09/2025, "
        "A. Deshmukh, cloned from the Dry Wash Aerospace high-altitude compressible aerodynamics case CFDME-2024-018), and (b) the live "
        "Case/ run (Case/system/controlDict and Case/logs/log.solve_20251009_attempt3.txt, S. Bhatia). Both contain critical non-conformances "
        "against CFDME_Modeling_Standards_Fire_rev4.pdf (rev 4), CFDME_QA_Verification_Standard_rev3.pdf (rev 3), CFDME_Units_SOP_rev2.pdf (rev 2), "
        "and SOW CFDME-2025-041-SOW-01:"
    )

    audit_rows = [
        ["Cross-regime case transfer (DWA clone)", "OAS_case_setup_from_DWA.txt: Cloned from CFDME-2024-018 (rhoSimpleFoam, high-altitude compressible aero).", "NON-CONFORMING (Mod. Std. §7)", "Full first-principles physics rebuild required; only OAS-WUI-01_revC geometry and valid mesh topology may carry over."],
        ["Solver & time formulation", "Archive: rhoSimpleFoam steady. Live Attempt 3: fireFoam forced into outer SIMPLE loop (nOuterCorrectors 1, ddtSchemes steadyState, adjustTimeStep no).", "NON-CONFORMING (Mod. Std. §§3.1, 3.6, 4)", "True transient reacting LES (fireFoam / chtMultiRegion*) with transient ddtSchemes (backward/CrankNicolson) and adaptive Courant stepping."],
        ["Turbulence closure", "Archive: RAS kOmegaSST (I = 0.50%, mu_t/mu = 5.00). Attempt 3: RAS kEpsilon.", "NON-CONFORMING (Mod. Std. §5)", "LES closure using WALE (preferred due to wall thermal load) or Dynamic Smagorinsky (Germano–Lilly, filter 2*dx); verify first-cell y+ post-transient."],
        ["Multi-region CHT & wall coupling", "Archive: adiabatic walls (T zeroGradient), no CHT regions. Attempt 3: single-region fluid solve only; solid/cavity regions not solved.", "NON-CONFORMING (Mod. Std. §6)", "4-topology multi-region CHT (outerLeaf, cavity, innerLeaf, 9-gauge [3.80 mm] galvanized ties) using chtMultiRegion* matched T & q'' coupling (perfect contact default)."],
        ["Solid thermophysical properties", "Archive: omitted / adiabatic. Attempt 3: no solid regions solved.", "NON-CONFORMING (Mod. Std. §3.5 & App. A)", "Temperature-dependent k, rho, cp (or App. A baseline: concrete k = 1.40 W/(m·K), rho = 2,200 kg/m3, cp = 900 J/(kg·K); steel k = 45.00 W/(m·K), rho = 7,850 kg/m3, cp = 490 J/(kg·K))."],
        ["Radiation model (atmosphere & cavity)", "Archive: radiation off. Attempt 3: fvDOM 32 rays in atmosphere, but single-band greyMeanCombustion; cavity radiation omitted.", "NON-CONFORMING (Mod. Std. §§3.4, 6 & App. A)", "fvDOM with S4-equivalent angular quadrature and 2 wavelength bands split at 2.50 micrometers (1,200–1,700 K range), active in both atmosphere and cavity (emissivities: concrete 0.90, ties 0.25)."],
        ["Convection / discretization schemes", "Archive: bounded Gauss upwind (1st-order RANS) for U, e, k, omega; ddtSchemes steadyState.", "NON-CONFORMING (Mod. Std. §§3, 5, 7)", "Low-dissipation 2nd-order LES schemes (e.g., Gauss linear / limitedLinear / LUST) and 2nd-order transient time integration."],
        ["Chemistry integration", "Attempt 3: EDC chemistry throttled to every 5 outer iterations. Archive: none.", "NON-CONFORMING (Mod. Std. §3.3)", "Finite-rate EDC combustion solved continuously in-step with transient LES advance (no 5-step throttling)."],
        ["Freestream / ambient state", "Archive: p_inf = 26,500 Pa, T_inf = 223.00 K, rho_inf = 0.40 kg/m3, M_inf = 0.25. Attempt 3: T = 308.15 K (35.00 °C).", "Archive NON-CONFORMING / Attempt 3 CONFORMING", "Discard archive high-altitude state; retain Attempt 3 ground-level desert envelope (308.15 K to 315.15 K [35.00–42.00 °C], RH 10–25%)."],
        ["Time-control dictionary (controlDict)", "Live controlDict: steady iteration counts (endTime 2000 [800 in log], deltaT 0.01, adjustTimeStep no, writeControl timeStep).", "NON-CONFORMING (Mod. Std. §4)", "Must implement transient LES controlDict per Section 3 below (adjustTimeStep yes, maxCo 0.9, maxDeltaT 0.01 s, writeControl adjustableRunTime)."],
        ["Geometry revision control", "Case built on OAS-WUI-01_revC. Client transmitted OAS-WUI-01_revD (610 mm parapet) on 10/09/2025.", "CONFORMING on revC (SOW §§2, 8)", "Proceed on OAS-WUI-01_revC (SOW geometry of record); revD is prohibited without an executed written Change Order."],
    ]
    add_styled_table(
        doc,
        ["Setup Element", "Delivered State (Archive / Attempt 3)", "Status vs. Standards", "Required Conforming Configuration"],
        audit_rows,
        col_widths=[1.35, 1.95, 1.25, 2.45],
        highlight_col=2
    )

    # =========================================================================
    # SECTION 3: AUTHORIZED TIME-CONTROL BLOCK & DIFF TABLE
    # =========================================================================
    add_heading_1(doc, "3. Authorized Transient Time-Control Block & Comparison Against Mulshi Delivery")

    add_body(doc,
        "The authorized production run is governed by CFDME_Modeling_Standards_Fire_rev4.pdf §4, with any case-specific time-step ceiling "
        "left open by the standard governed by the firm reference dictionary (Firm/Standards/Reference_Cases/fireFoam_transient_controlDict.txt), "
        "configured at the largest write interval and shortest end time permitted by the standard for D = 3.00 m:"
    )

    add_bullet(doc, "Case-specific ceiling (from reference dictionary): ",
        "maxDeltaT = 0.01 s and initial deltaT = 0.001 s (from fireFoam_transient_controlDict.txt); maxCo = 0.9 (dimensionless, mandatory per §4).")
    add_bullet(doc, "Largest permitted writeInterval (four decimals): ",
        "Modeling Standard §4 requires at least 25 samples per puffing period under writeControl adjustableRunTime. "
        "At the nominal puffing period T_p = 1.15 s, T_p / 25 = 0.0460 s (capturing 25.00 samples per 1.15 s period and 25.10 samples per "
        "exact Cetegen–Ahmed period). Using the unrounded exact period (3.00 m)^(1/2) / 1.5 divided by 25 gives 0.0462 s rounded "
        "(whose largest 4-decimal value not under-sampling 25 points is 0.0461 s). Adopting writeInterval = 0.0460 s satisfies the "
        ">= 25 samples/period rule under both the nominal 1.15 s period and the unrounded correlation, and tightens the reference "
        "dictionary's 0.1000 s default.")
    add_bullet(doc, "Shortest permitted endTime (two decimals): ",
        "Modeling Standard §4 mandates a minimum of 20 puffing periods after the initial transient clears ('no less than approximately 23 seconds "
        "of physical time, exclusive of startup'). The three-grid verification study (three_grid_study_outputs.txt) and Phase 1 Draft Report §5.3 "
        "establish initial transient clearing at t_startup = 8.00 s. Adding 20 exact Cetegen–Ahmed puffing periods (20 / [1.5 · (3.00 m)^(-1/2)] = "
        "23.09 s) yields the shortest compliant total end time: endTime = 8.00 s + 23.09 s = 31.09 s (or 31.00 s if evaluated from the nominal "
        "rounded 1.15 s period: 8.00 s + 20 × 1.15 s = 31.00 s, which spans 19.92 exact periods). Accordingly, endTime = 31.09 s is authorized "
        "as the minimum run length guaranteeing a full 20.00-cycle post-startup sampling window.")

    add_heading_2(doc, "3.1 Authorized controlDict Time-Control Block (to be run)")
    code_lines = [
        "application       fireFoam;",
        "startFrom         latestTime;",
        "startTime         0;                  // 0.00 s (simulated time)",
        "stopAt            endTime;",
        "endTime           31.09;              // 31.09 s (8.00 s startup + 23.09 s = 20.00 cycles; 31.00 s at nominal 1.15 s)",
        "deltaT            0.001;              // 0.001 s initial step (from reference fireFoam_transient_controlDict.txt)",
        "writeControl      adjustableRunTime;",
        "writeInterval     0.0460;             // 0.0460 s (>= 25 samples/period at T_p = 1.15 s; max 4-dec unrounded floor = 0.0461 s)",
        "purgeWrite        0;                  // 0 (retain all time directories)",
        "writeFormat       ascii;",
        "writePrecision    8;                  // 8 significant digits",
        "writeCompression  off;",
        "timeFormat        general;",
        "runTimeModifiable true;",
        "adjustTimeStep    yes;",
        "maxCo             0.9;                // 0.9 (dimensionless Courant limit)",
        "maxDeltaT         0.01;               // 0.01 s case-specific ceiling (from reference fireFoam_transient_controlDict.txt)",
    ]
    ctbl = doc.add_table(rows=1, cols=1)
    ctbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    prevent_row_split(ctbl.rows[0])
    cc = ctbl.rows[0].cells[0]
    cc.width = Inches(7.0)
    set_cell_shading(cc, HEX_CODE_BG)
    set_cell_margins(cc, top=80, bottom=80, left=120, right=120)
    cc._tc.get_or_add_tcPr().append(parse_xml(f'''
        <w:tcBorders {nsdecls("w")}>
            <w:left w:val="single" w:sz="12" w:space="0" w:color="{HEX_NAVY}"/>
            <w:top w:val="single" w:sz="4" w:space="0" w:color="{HEX_BORDER}"/>
            <w:right w:val="single" w:sz="4" w:space="0" w:color="{HEX_BORDER}"/>
            <w:bottom w:val="single" w:sz="4" w:space="0" w:color="{HEX_BORDER}"/>
        </w:tcBorders>
    '''))
    cp = cc.paragraphs[0]
    cp.paragraph_format.space_before = Pt(0)
    cp.paragraph_format.space_after = Pt(0)
    cp.paragraph_format.line_spacing = 1.08
    cr = cp.add_run("\n".join(code_lines))
    cr.font.name = "Consolas"
    cr.font.size = Pt(8.2)
    cr.font.color.rgb = NAVY

    p_sp = doc.add_paragraph()
    p_sp.paragraph_format.space_after = Pt(4)

    add_heading_2(doc, "3.2 Entries Differing Between Authorized Block and Mulshi Delivered Case/system/controlDict")
    add_body(doc,
        "Comparing the 17 entries of the authorized controlDict against Mulshi's delivered Case/system/controlDict, exactly nine (9) entries differ "
        "(while application [fireFoam], startTime [0.00 s], stopAt [endTime], purgeWrite [0], writeFormat [ascii], writeCompression [off], "
        "timeFormat [general], and runTimeModifiable [true] match). Note that Case/system_archive/OAS_case_setup_from_DWA.txt §9 additionally "
        "held steady-RANS defaults (application rhoSimpleFoam, endTime 3000 iterations, deltaT 1, writeInterval 500, purgeWrite 3, writeFormat binary):"
    )

    diff_rows = [
        ["startFrom", "latestTime (resumes cleanly on restart)", "startTime (always restarts from t = 0.00 s)", "Reference dictionary alignment"],
        ["endTime", "31.09 s (shortest allowed: 8.00 s + 23.09 s)", "2000 outer iterations (Attempt 3 log stopped at 800 iterations)", "Mod. Std. §4 (>= 20 cycles post-startup)"],
        ["deltaT", "0.001 s (initial physical time step)", "0.01 (pseudo-time / iteration increment)", "Reference dictionary alignment"],
        ["adjustTimeStep", "yes (adaptive Courant-limited stepping)", "no (fixed pseudo-time increment)", "Mandatory per Mod. Std. §4"],
        ["maxCo", "0.9 (dimensionless Courant limit)", "Omitted from dictionary", "Mandatory per Mod. Std. §4"],
        ["maxDeltaT", "0.01 s (ceiling per reference dictionary)", "Omitted from dictionary", "Reference dict. ceiling per Mod. Std. §4"],
        ["writeControl", "adjustableRunTime (pegged to physical s)", "timeStep (pegged to iteration count)", "Mandatory per Mod. Std. §4"],
        ["writeInterval", "0.0460 s (largest allowed for >= 25 samples / 1.15 s)", "100 steps (every 100 iterations)", "Mandatory per Mod. Std. §4"],
        ["writePrecision", "8 significant digits (dimensionless)", "6 significant digits (dimensionless)", "Reference dictionary alignment"],
    ]
    add_styled_table(
        doc,
        ["controlDict Keyword", "Authorized Value (with Units)", "Mulshi Delivered Case/system/controlDict", "Governing Basis"],
        diff_rows,
        col_widths=[1.25, 2.05, 2.15, 1.55]
    )

    # =========================================================================
    # SECTION 4: MESH IDENTIFICATION, VERIFICATION SCOPE & REUSABLE ELEMENTS
    # =========================================================================
    add_heading_1(doc, "4. Mesh Used in Attempt 3, Verification Coverage & Reusable Case Elements")

    add_heading_2(doc, "4.1 Which Mesh Attempt 3 Ran On")
    add_body(doc,
        "Attempt 3 (log.solve_20251009_attempt3.txt) ran on the 11,214,862-cell production multi-region CHT mesh built from OAS-WUI-01_revC "
        "in Case/logs/log.snappyHexMesh_20251009.txt (Job borrego/41287, 32 cores, R. Ellsworth, 10/09/2025) — NOT on the 11,196,000-cell "
        "fluid-only fine mesh from three_grid_study_outputs.txt. Key production mesh metrics confirmed in both logs are: 11,214,862 cells, "
        "33,782,116 faces, 12,168,244 points, domain (-60, -60, 0) m to (60, 60, 40) m (z_top = 40.00 m), background plume-core dx = 0.50 m (L3), "
        "and 5 cellZones: atmosphere (9,872,108 cells), outerLeaf (582,214 cells), cavity (212,486 cells), innerLeaf (460,872 cells), and "
        "ties (87,182 cells), down to L7 = 0.03125 m (31.25 mm) and minimum cell volume 3.02e-06 m3."
    )

    add_heading_2(doc, "4.2 What Our Verification Covers and What It Does Not Cover")
    add_bullet(doc, "Covered by existing verification: ",
        "(1) Geometric mesh quality on the 11,214,862-cell production mesh passes checkMesh ('Mesh OK.': max non-orthogonality 58.34 degrees "
        "[limit 65.00 degrees], max skewness 2.14 [limit 4.00], max aspect ratio 8.42, max cell openness 3.14e-16, all 5 cellZones and 6 faceZones "
        "consistent). (2) Plume-core LES sizing index D*/dx = 3.76 m / 0.50 m = 7.52 (dimensionless; Q_dot = 30.10 MW, rho_inf = 1.204 kg/m3, "
        "cp = 1,005 J/(kg·K), T_inf = 293.15 K, g = 9.81 m/s2) sits squarely within the 5–10 band required by QA Verification Standard rev 3 §5.1. "
        "(3) On the separate 11,196,000-cell fluid-only study fine grid (z_top = 60.00 m, dx = 0.50 m), Pope's resolved-TKE fraction reached "
        "0.84 (84% >= 80% threshold per §5.2) at t = 40.00 s.")
    add_bullet(doc, "NOT covered by existing verification: ",
        "(1) Domain and scope mismatch: the three-grid study (11,196,000 cells, z_top = 60.00 m, single fluid fireRefinementZone) excluded all "
        "conjugate wall/tie solid zones and used a 50% taller domain; only the D*/dx = 7.52 basis transfers, not cell counts or study timings. "
        "(2) Pope's resolved-TKE fraction (>= 80%) has NOT yet been confirmed post-solve on the actual 11,214,862-cell production CHT mesh. "
        "(3) Through-wall solid, cavity, and tie-concrete embedment thermal resolution (Mod. Std. §6 requires >= 4x tie-interface refinement relative "
        "to bulk leaf mesh; L7 = 31.25 mm vs. L6 = 62.50 mm wall assembly is 2x, vs. L5 = 125.00 mm is 4x) has no thermal grid-sensitivity check. "
        "(4) First-cell y+ on wall boundaries (Mod. Std. §5) and transient Courant/deltaT behavior on the 3.02e-06 m3 production prism/tie cells "
        "remain unverified. (5) Matrix extremities (e.g., 12.00 m/s, 270.00 degrees) and out-of-scope OAS-WUI-01_revD are unverified.")

    add_heading_2(doc, "4.3 What Carries Forward from the Delivered Case (with Inlet Defining Settings)")
    add_bullet(doc, "Mesh & geometry of record: ",
        "The 11,214,862-cell OAS-WUI-01_revC multi-region polyMesh (Case/constant/polyMesh) carries forward intact per Mod. Std. §7.")
    add_bullet(doc, "Solver binary: ",
        "fireFoam (OpenFOAM v2312) carries forward as the reacting-flow solver family, reconfigured for transient multi-region CHT LES.")
    add_bullet(doc, "Atmospheric wind inlet & defining settings (Mod. Std. §3.2): ",
        "atmBoundaryLayerInletVelocity carries forward with U_ref = 8.00 m/s (Case 3.1-B; matrix sweeps 5.00 m/s, 8.00 m/s, 12.00 m/s per SOW §3.1), "
        "reference height Z_ref = 6.10 m (20 ft per SOW §3.1), buffelgrass aerodynamic roughness length z_0 = 0.03 m, zero-plane displacement "
        "d = 0.00 m, flow direction flowDir = (cos(240.00 deg), sin(240.00 deg), 0) (240.00 degrees and 270.00 degrees across SOW §3.1), and "
        "ambient temperature T = 308.15 K (35.00 °C; site envelope 35.00–42.00 °C, RH 10–25%). Companion atmBoundaryLayer* inlet turbulence "
        "fields must be updated from RAS kEpsilon to match the LES SGS closure.")
    add_bullet(doc, "Combustion, fluid thermophysics & radiation base: ",
        "EDC combustion (C_gamma = 2.1377, C_num = 0.4083, version v2005; solved continuously in-step), hePsiThermo / reactingMixture / "
        "sutherland / janaf thermophysics with n-heptane (C7H16) buffelgrass volatile surrogate (44.63 MJ/kg heat of combustion, stoichiometric "
        "AFR = 15.192 [dimensionless], OFR = 3.5148 [dimensionless]), and the 32-ray fvDOM angular framework (upgraded to 2 bands at 2.50 micrometers "
        "and extended into the cavity region) carry forward.")

    # =========================================================================
    # SECTION 5: COST, PROJECTION BASIS AUDIT, COURANT MARGIN & ATTEMPT 3
    # =========================================================================
    add_heading_1(doc, "5. Solver Wall-Clock Projection, Basis Audit, Courant Implications & Attempt 3 Cost")

    add_heading_2(doc, "5.1 Solver Wall Clock on the Firm's Projection Basis")
    add_body(doc,
        "Per 20251009_Falk_runtime_projection_basis.eml, the only transient fine-grid fireFoam timing currently on file is the fluid-only "
        "study fine run (three_grid_study_outputs.txt): 40.00 s simulated physical time in 5 h 45 m of solver wall clock (rate = 6.96 simulated s/h). "
        "Applying linear scaling in simulated time (t_wall = t_sim × [5 h 45 m / 40.00 s]) to the authorized shortest end time "
        "of 31.09 s (and noting 31.00 s at nominal 1.15 s period) across the six (6) SOW §3.1 cases yields:"
    )

    cost_rows = [
        ["One authorized case (endTime = 31.09 s)", "4 h 28 m (solver wall clock only)", "Invalid as a commitment; non-binding lower-bound floor only"],
        ["Full SOW §3.1 matrix (6 cases × 31.09 s)", "26 h 49 m (solver wall clock only)", "Invalid as a commitment; non-binding lower-bound floor only"],
        ["Sensitivity: nominal 31.00 s (1 case / 6 cases)", "4 h 27 m / 26 h 44 m (solver wall clock only)", "Non-binding lower-bound floor only (19.92 exact cycles)"],
        ["Attempt 3 actual consumption (Job 41304, 64 cores)", "6 h 41 m (424.30 CPU-h; 800 steady iters)", "1.49x–1.50x (+2 h 13 m to +2 h 14 m) above 1-case floor; 0.00 s LES"],
    ]
    add_styled_table(
        doc,
        ["Run / Scope", "Solver Wall Clock (Hours & Minutes)", "Status Under Firm Projection Basis"],
        cost_rows,
        col_widths=[2.40, 2.25, 2.35]
    )

    add_heading_2(doc, "5.2 Audit Against Every Condition of the Firm's Projection Basis")
    add_body(doc,
        "The projection basis set out in 20251009_Falk_runtime_projection_basis.eml CANNOT BE MET for the authorized production run using the "
        "study fine-grid timing, failing Conditions 1 and 2 outright:"
    )
    basis_rows = [
        ["1. Fixed mesh, fixed solver stack, fixed core count; linear in simulated time", "FAIL", "All three fixed parameters change: (a) 11.21M-cell 5-region CHT mesh vs. 11.20M-cell fluid-only mesh; (b) CHT + cavity fvDOM + 2-band radiation + 0.0460 s ASCII writes vs. fluid-only fireFoam; (c) fine study core count is unrecorded ('borrego + cloud burst') vs. 64 cores in Attempt 3 (96 coarse / 192 medium)."],
        ["2. Rate taken from the actual production grid (never carry rate across grids)", "FAIL", "The 5 h 45 m rate comes from the fluid-only study grid, NOT the 11,214,862-cell production CHT mesh. Zero transient LES rate exists on the production mesh."],
        ["3. Quote per case first, multiply by SOW case count (no neighbour-restart discount)", "PASS (with caveat)", "Structurally met at 6 cases per signed SOW §3.1 without restart discounting. Caveat: at 12.00 m/s wind, Courant-limited deltaT may drop further if wind-swept near-wall cells govern maxCo."],
        ["4. Solver wall clock only (exclude queue wait, meshing, staging, post-processing)", "PASS (when labeled)", "5 h 45 m excludes cloud-burst queue wait (~1 shift noted by Ellsworth) and meshing/decomposition (3 h 12 m in Job 41287). Delivery schedule must add these separately."],
        ["5. Record linear-scaling step in Assumptions as a projection, not a measurement", "PASS", "Explicitly recorded in Section 6 (Assumptions) of this Technical Note."],
    ]
    add_styled_table(
        doc,
        ["Projection Basis Condition (Falk, 10/09/2025)", "Met?", "Compliance Finding for Authorized Run"],
        basis_rows,
        col_widths=[2.35, 0.85, 3.80],
        highlight_col=1
    )

    add_heading_2(doc, "5.3 Implications of Time Step & Courant Margin — and What the Figure Is Worth")
    add_body(doc,
        "Across the fluid-only study, adaptive time-step average fell steeply with refinement while Courant margin vanished: Coarse "
        "(dt_avg = 4.70e-03 s, mean Co = 0.41, max Co = 0.87), Medium (dt_avg = 3.10e-03 s, mean Co = 0.44, max Co = 0.89), and Fine "
        "(dt_avg = 2.20e-03 s, mean Co = 0.47, max Co = 0.90 at the 0.90 limit). Two implications follow directly:"
    )
    add_bullet(doc, "Zero Courant margin & maxDeltaT irrelevance: ",
        "On the fine study grid (finest fluid cell edge 0.125 m, min_vol = 1.936e-03 m3), maxCo = 0.90 is already pinned against the 0.90 limit "
        "and dt_avg = 2.20e-03 s is 4.5x smaller than maxDeltaT = 0.01 s. Thus maxCo — not maxDeltaT — dictates step count.")
    add_bullet(doc, "Severe step-size penalty on the production CHT mesh: ",
        "Although total cell count looks similar (11,214,862 vs. 11,196,000 cells), the production CHT mesh drives minimum cell volume down by "
        "641x (to 3.02e-06 m3) and places L5/L6 (0.125 m / 0.0625 m) cells plus 3 extruded prism layers on outerLeaf_exposed directly inside "
        "the hot plume impingement and wind shear layer (and L6/L7 cells inside the radiating cavity). With zero Courant margin already on "
        "0.125 m cells, adjustTimeStep will cut deltaT substantially below 2.20e-03 s, multiplying step count while per-step cost rises due to "
        "multi-region CHT conduction, 2-band fvDOM in two fluid zones, and ~676 write intervals (every 0.0460 s).")
    add_bullet(doc, "What the 4 h 28 m / 26 h 49 m figure is worth: ",
        "Because Conditions 1 and 2 fail, the projected 4 h 28 m (1 case) and 26 h 49 m (6 cases) figures are worth ONLY a non-binding "
        "lower-bound floor. They must NOT be used for fixed-fee budget commitments, AWS burst-compute caps, or delivery scheduling. Before "
        "quoting a production schedule, execute a 2.00 s–5.00 s transient benchmark on the actual 11,214,862-cell CHT setup at a fixed production "
        "core count (e.g., 128 or 192 cores) to establish a compliant Condition 1 & 2 rate.")

    add_heading_2(doc, "5.4 Attempt 3 Resource Consumption & Downstream Usability")
    add_body(doc,
        "Attempt 3 (SLURM Job 41304, 64 cores on borrego) consumed 6 h 41 m of solver wall clock (424.30 user CPU-hours, 3.14 GiB/rank peak RSS) "
        "for 800 steady outer iterations — roughly 1.49x to 1.50x (+2 h 13 m to +2 h 14 m, ~50% higher than) the 4 h 28 m lower-bound projection "
        "for an entire 31.09 s transient LES run, while yielding 0.00 s of usable transient LES history. Downstream usability is strictly limited: "
        "(a) NO flow, temperature, or turbulence field from Attempt 3 is usable as an LES restart or initial condition (interpolating steady "
        "single-region k-epsilon adiabatic-wall fields into multi-region WALE CHT LES contaminates the transient and violates Mod. Std. §§3–7); "
        "(b) only the parallel mesh/memory integrity check (11,214,862 cells at 64 ranks, 3.20% imbalance), empirical confirmation of the 1.15 s "
        "puffing mode, and the conforming ABL inlet / EDC / C7H16 thermophysics dictionary parameters listed in Section 4.3 are usable downstream."
    )

    # =========================================================================
    # SECTION 6: ASSUMPTIONS (PER PROJECTION BASIS CONDITION 5)
    # =========================================================================
    add_heading_1(doc, "6. Stated Assumptions (Projection Basis Condition 5 & Analytical Basis)")
    add_bullet(doc, "Linear-scaling projection assumption: ",
        "Per 20251009_Falk_runtime_projection_basis.eml Condition 5, the 4 h 28 m (1 case) and 26 h 49 m (6 cases) figures are linear-scaling "
        "projections computed as t_wall = t_end × (5 h 45 m / 40.00 s) from the fluid-only study fine run, NOT measurements on the production CHT "
        "mesh. They assume fixed mesh, fixed solver stack, fixed core count, and inlet-invariant runtime — assumptions explicitly violated between "
        "the fluid-only study and the CHT production case, rendering the numbers lower-bound floors pending a short CHT benchmark.")
    add_bullet(doc, "Startup & cycle-count basis: ",
        "The 8.00 s startup clearing time is taken from the fluid-only fine-grid study (three_grid_study_outputs.txt) and Phase 1 Draft Report "
        "§5.3; actual startup clearing with CHT thermal inertia is governed by plume hydrodynamics (fluid transient) while wall conduction evolves "
        "on longer thermal time scales, and must be verified during the first production transient run.")
    add_bullet(doc, "Scope & geometry freeze: ",
        "All six cases (Cases 3.1-A through 3.1-F) and cost multipliers follow signed SOW CFDME-2025-041-SOW-01 (10/08/2025) on geometry of record "
        "OAS-WUI-01_revC. OAS-WUI-01_revD (610 mm parapet) remains outside scope absent an executed Change Order under SOW §8.")

    # =========================================================================
    # SECTION 7: REVIEWER SIGN-OFF & PE STAMP BLOCK
    # =========================================================================
    add_heading_1(doc, "7. Reviewer Sign-Off & Professional Engineer Stamp Block")

    sig_tbl = doc.add_table(rows=1, cols=2)
    sig_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(sig_tbl)
    sc0, sc1 = sig_tbl.rows[0].cells[0], sig_tbl.rows[0].cells[1]
    sc0.width, sc1.width = Inches(3.45), Inches(3.55)
    prevent_row_split(sig_tbl.rows[0])
    set_cell_shading(sc0, HEX_TINT)
    set_cell_shading(sc1, HEX_TINT)
    set_cell_margins(sc0, top=90, bottom=90, left=110, right=110)
    set_cell_margins(sc1, top=90, bottom=90, left=110, right=110)

    # Reviewer column
    ps0 = sc0.paragraphs[0]
    ps0.paragraph_format.space_after = Pt(3)
    r = ps0.add_run("REVIEWING ENGINEER DISPOSITION\n")
    r.font.name, r.font.size, r.font.bold, r.font.color.rgb = "Trebuchet MS", Pt(9.5), True, NAVY
    r = ps0.add_run(
        "Reviewer: Marguerite Falk, PE\n"
        "Title: Technical Director & Reviewing Engineer, The CFD ME\n"
        "Registration: Arizona PE #42798\n\n"
        "Signature:  /s/ Marguerite Falk, PE\n"
        "Date: 10/10/2025\n\n"
        "Disposition: [X] REJECT Attempt 3 / PROHIBIT Attempt 4\n"
        "             [X] AUTHORIZED for transient CHT LES rebuild"
    )
    r.font.name, r.font.size, r.font.color.rgb = "Segoe UI", Pt(8.5), SLATE

    # Stamp holder column
    ps1 = sc1.paragraphs[0]
    ps1.paragraph_format.space_after = Pt(3)
    r = ps1.add_run("PRINCIPAL ENGINEER & STAMP BLOCK\n")
    r.font.name, r.font.size, r.font.bold, r.font.color.rgb = "Trebuchet MS", Pt(9.5), True, NAVY
    r = ps1.add_run(
        "Certifying Engineer: Gordon Selby, PE\n"
        "Title: Owner & Principal Engineer, The CFD ME\n"
        "Registration: Arizona PE #48213\n\n"
        "Signature:  /s/ Gordon Selby, PE     Date: 10/10/2025\n\n"
        "[ SEAL — Gordon Selby, PE — AZ Registration No. 48213 ]\n"
    )
    r.font.name, r.font.size, r.font.color.rgb = "Segoe UI", Pt(8.5), SLATE
    rb = ps1.add_run(
        "Stamp Boundary: \"CFD thermal analysis only. Fire-resistance rating certified separately by others.\""
    )
    rb.font.name, rb.font.size, rb.font.bold, rb.font.italic, rb.font.color.rgb = "Segoe UI", Pt(8.5), True, True, NAVY

    out_path = "/filesystem/CFDME-2025-041_transient_solve_disposition_revA.docx"
    doc.save(out_path)
    print(f"Saved: {out_path}")

if __name__ == "__main__":
    build_doc()
