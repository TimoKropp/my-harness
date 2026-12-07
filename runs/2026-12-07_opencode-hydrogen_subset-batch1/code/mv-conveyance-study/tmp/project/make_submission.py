"""Generate conveyance_study.xlsx (with live formulas), conveyance_study_report.pdf, and submission.zip."""
import os
import zipfile
import openpyxl
from openpyxl.utils import get_column_letter
import deliver
import params
import design
import estimating
import plots

WORK_DIR = "/filesystem/final_batch4__electrical_task12_conveyance_study__blind"
TEMPLATE_PATH = os.path.join(WORK_DIR, "templates", "conveyance_study_TEMPLATE.xlsx")
OUT_DIR = os.path.join(WORK_DIR, "output")
XLSX_PATH = os.path.join(OUT_DIR, "conveyance_study.xlsx")
PDF_PATH = os.path.join(OUT_DIR, "conveyance_study_report.pdf")
ZIP_PATH = os.path.join(OUT_DIR, "submission.zip")

def build_register():
    return [
        {"req_id": "R01", "document": "PCSFA-IEDS Rev 3", "clause": "2.1, 2.2, 2.3, 2.4", "requirement": "13.8 kV MV-105 Al XLPE 133% tape-shielded; ampacity >= phase pickup; LF 100% F1/F2, 75% others; short-circuit withstand >= bus fault for backup clearing time", "value": "Min 250 kcmil (16.6 kA @ 0.5 s)", "applies_to": "All"},
        {"req_id": "R02", "document": "PCSFA-IEDS Rev 3", "clause": "4.1; UFC 3-550-01 3-11.1.1", "requirement": "Overhead prohibited inside congested industrial area and W-3 crane operating area; permitted outside with underground risers", "value": "OH permitted only for C06", "applies_to": "C01-C04, C06, C07"},
        {"req_id": "R03", "document": "PCSFA-IEDS Rev 3", "clause": "4.2; UFC 3-550-01 3-11.2.1, 3-11.3.1", "requirement": "Primary underground circuits shall be concrete-encased ductbanks; UEDB and DBC not permitted", "value": "CEDB required; UEDB/DBC excluded", "applies_to": "C01-C04, C06, C07"},
        {"req_id": "R04", "document": "PCSFA-IEDS Rev 3", "clause": "4.3; UFC 3-550-01 3-11.4.1", "requirement": "Do not open-cut Perimeter Rd, Mission Dr, MB-1 Drive, Channel DC-1; HDD only for crossings (<= 50 ft beyond edge)", "value": "HDD full-run excluded; HDD crossings only", "applies_to": "C01-C04, C06, C07"},
        {"req_id": "R05", "document": "PCSFA-IEDS Rev 3", "clause": "4.4", "requirement": "Bus A (F1, F3) and Bus B (F2, F4) shall not share ductbanks/structures and >= 20 ft apart except within 50 ft of SS-1/MB-1", "value": ">= 20 ft separation", "applies_to": "C01, C02, C03, C06"},
        {"req_id": "R06", "document": "PCSFA-IEDS Rev 3", "clause": "4.5; UFGS 33 71 02 3.7.4", "requirement": "RR-SPUR-2 remains active; crossings <= 50 ft use jacked RGS (>= 50 in below top of rail)", "value": "Avoided or JB RGS", "applies_to": "C04, C07"},
        {"req_id": "R07", "document": "PCSFA-IEDS Rev 3", "clause": "4.6, 4.7", "requirement": "Ampacity at nearest boring thermal resistivity, 25 C earth, 40 C air/ACSR; HDD cover 48 in pavement / 120 in elsewhere (excluded if <= 25% of run)", "value": "25 C earth / 40 C air", "applies_to": "All"},
        {"req_id": "R08", "document": "PCSFA-IEDS Rev 3", "clause": "4.8; UFC 3-550-01 3-11.2.2; UFGS 33 71 02 3.7.9", "requirement": "EB-20 PVC >= 5 in, 3 in spacing/cover, >= 1/3 spare ducts (min 1), 4/0 Cu ground, cover >= 18 in (24 in paved)", "value": "30 in cover, 5 in EB-20", "applies_to": "C01-C04, C06, C07"},
        {"req_id": "R09", "document": "PCSFA-IEDS Rev 3", "clause": "4.9; UFC 3-550-01 3-10", "requirement": "Wood Class 3 poles 45 ft (50 ft road crossing); span limits; guy > 5 deg, dead-end > 60 deg & risers; >= 25 ft from bldgs", "value": "45/50 ft Class 3", "applies_to": "C06"},
        {"req_id": "R10", "document": "PCSFA-IEDS Rev 3", "clause": "4.10; UFC 3-550-01 3-11.5, 3-11.6", "requirement": "Precast 6x8x7 MH, H-20, not in pavement, >= 200 ft from FP-1; max 400 ft (600 ft w/ calc), <= 100 ft (200 ft w/ calc) to terminal/riser; 25 ft sweep bends", "value": "MHs & 25 ft sweeps", "applies_to": "C01-C04, C06, C07"},
        {"req_id": "R11", "document": "SUB-33 71 02-07; TD-15AL-133 Rev 3", "clause": "Letter item 1-2; 4.1-4.9", "requirement": "Max SWBP 600 lb/ft; max tension 0.006 lb/cmil on 2 conductors (<= 10,000 lb); avoid D/d in 2.8-3.2; <= 40% fill (30% HDPE); max reel 2,500 ft", "value": "SWBP <= 600 lb/ft", "applies_to": "All"},
        {"req_id": "R12", "document": "PCSFA-IEDS Rev 3", "clause": "4.12; 29 CFR 1926 Subpart P", "requirement": "Soil type from nearest boring log (granular/below GW = Type C); >= 5 ft excavation requires box or OSHA slope; dewater below GW", "value": "Type B (1:1) / Type C (1.5:1)", "applies_to": "C01-C04, C06, C07"},
        {"req_id": "R13", "document": "PCSFA-IEDS Rev 3", "clause": "4.13, 4.14", "requirement": "Existing utilities >= 5 ft horiz, >= 12 in vert; retained trees TPZ radius 1 ft/in DBH (no open-cut excavation)", "value": "12 in vert; 1 ft/in TPZ", "applies_to": "C01-C04, C06, C07"},
        {"req_id": "R14", "document": "PCSFA-IEDS Rev 3", "clause": "5.1-5.3; UFC 3-520-01 Table 3-1; UFGS 26 20 00 3.1.6.7", "requirement": "Interior MV in RMC/IMC or fully enclosed tray; tray needs 18 in headroom (RMC 6 in); >= 10 ft from SCIF IT-1; pull box <= 270 deg bends; seismic braces 40/80 ft", "value": "RMC-5 only admissible for C05", "applies_to": "C05"},
        {"req_id": "R15", "document": "RFP 01 11 00 Amd 0002", "clause": "2.1; 29 CFR 1.6(c)(2)(ii)(A)", "requirement": "CA20260022 Mod 5 (2026-08-06) issued >= 10 days before bid opening (2026-10-08) applies; PCEC labor DB & burden on base wages", "value": "CA20260022 Mod 5", "applies_to": "All"},
        {"req_id": "R16", "document": "RFP 01 11 00 Amd 0002", "clause": "3.1-3.6; UFS 3-701-01 4-1.1", "requirement": "Bottom-up estimate (ACF=1); EP 1110-1-8 fuel/FOG adj; PPI WPU102603 Aug/Jul 2026 + 9.5% tax; JOOH 9.5%, HOOH 4.5%, profit WG, bond, SPI esc, 5% cont, 5.7% SIOH", "value": "ACF = 1.0", "applies_to": "All"},
    ]

def build_findings():
    return [
        {"finding_id": "F01", "document": "E-001 One-Line Diagram Rev B", "location": "Feeder F1 relay 51P pickup", "defect": "E-001 shows F1 51P pickup = 560 A, whereas Protective Device Settings Schedule E-PDS-001 Rev D (2026-06-30) specifies F1 phase pickup = 640 A (increased for MB-1 Phase 2 load).", "correction": "Used 640 A per PCSFA-IEDS 1.3(4) (settings schedule governs over one-line diagram)."},
        {"finding_id": "F02", "document": "C-101 Site Utility Plan Rev 4", "location": "Water main W-12 depth callout", "defect": "C-101 labels W-12 top of pipe approx 72 in, whereas SUE-24-0117 test holes TH-1 and TH-2 measured 56 in (-16 in shallower).", "correction": "Used 56 in top depth (68.75 in bottom) per PCSFA-IEDS 1.3(5), routing MISSION-DR HDD bores at 84 in cover to maintain >= 12 in clearance below W-12."},
        {"finding_id": "F03", "document": "GEO-24-0117 Geotechnical Report", "location": "Section 8 Table 2 (B-7 and B-10)", "defect": "Table 2 classifies B-7 and B-10 as OSHA Type B soil, whereas boring logs B-07.csv and B-10.csv show granular soils (SP at 3-9 ft, SM at 2-12 ft) and groundwater (4.0 ft, 3.0 ft), which are Type C per 29 CFR 1926 Subpart P App A and IEDS 4.12.", "correction": "Classified excavations in B-7 (below 3 ft) and B-10 (below 2 ft or GW) as Type C (1.5H:1V slope) per PCSFA-IEDS 1.3(6)."},
        {"finding_id": "F04", "document": "C-101 Site Utility Plan Rev 4", "location": "TREES layer (TPZ radii & T-208)", "defect": "C-101 draws TPZ circles at 0.8 ft/in DBH (e.g., 16 ft for 20 in T-201) instead of 1.0 ft/in DBH per IEDS 4.14, and completely omits retained tree T-208 (x=170, y=395, 14 in DBH) listed in TS-24-0117.", "correction": "Applied 1.0 ft/in DBH TPZ radius to all retained trees in TS-24-0117 including T-208 per PCSFA-IEDS 1.3(7), routing C06 around T-208."},
        {"finding_id": "F05", "document": "TD-15AL-133 Cable Data Sheet Rev 3", "location": "Section 4.2 Max sidewall bearing pressure", "defect": "General data sheet states max SWBP = 1,000 lb/ft, whereas approved submittal SUB-33 71 02-07 (2026-08-14 letter item 1) limits copper-tape-shielded construction to 600 lb/ft.", "correction": "Used 600 lb/ft SWBP limit per PCSFA-IEDS 1.3(3)."},
        {"finding_id": "F06", "document": "Government_Estimate_Template_PCSFA_FY26.xlsx", "location": "Summary sheet Line 2 (Area Cost Factor)", "defect": "Template applies Area Cost Factor 1.16 (Los Angeles AFB Site #1) to bottom-up direct cost, conflicting with UFS 3-701-01 para 4-1.1 which prohibits ACF on detailed bottom-up estimates priced with local labor/quotes.", "correction": "Applied area_cost_factor_applied = 1.0 per RFP 3.1 and UFS 3-701-01 4-1.1."},
        {"finding_id": "F07", "document": "Attachment J-3 (CA20260022 Mod 2) vs CA20260022 Mod 5", "location": "Solicitation attachment & ELEC0011-004", "defect": "Attachment J-3 is Mod 2 (2026-01-30), superseded prior to 2026-10-08 sealed bid opening by Mod 5 (2026-08-06) under 29 CFR 1.6(c)(2)(ii)(A); additionally Mod 5 lists ELEC0011-004 at 06/30/2023 ($60.80 + $31.59) vs Mod 2 01/27/2026 ($65.00 + 3%+$35.62).", "correction": "Used effective Modification 5 (2026-08-06) per 29 CFR 1.6(c)(2)(ii)(A) and noted ELEC0011-004 discrepancy for Contracting Officer verification."},
    ]

def write_workbook(study):
    wb = openpyxl.load_workbook(TEMPLATE_PATH)

    def fill_sheet(name, rows):
        ws = wb[name]
        headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
        for r_idx, row_dict in enumerate(rows, start=2):
            for c_idx, h in enumerate(headers, start=1):
                ws.cell(r_idx, c_idx, row_dict.get(h, ""))

    # 1. Markups (write first so cell refs are fixed!)
    markups_rows = [
        {"parameter": "jooh_pct", "value": params.JOOH_PCT},
        {"parameter": "hooh_pct", "value": params.HOOH_PCT},
        {"parameter": "profit_pct", "value": round(params.PROFIT_PCT, 6)},
        {"parameter": "bond_rate_pct", "value": round(study["bond_rate_pct"], 6)},
        {"parameter": "escalation_factor", "value": round(params.ESCALATION_FACTOR, 6)},
        {"parameter": "contingency_pct", "value": params.CONTINGENCY_PCT},
        {"parameter": "sioh_pct", "value": params.SIOH_PCT},
        {"parameter": "area_cost_factor_applied", "value": params.AREA_COST_FACTOR},
        {"parameter": "wage_determination", "value": params.WAGE_DETERMINATION_USED},
    ]
    fill_sheet("Markups", markups_rows)
    ws_mk = wb["Markups"]
    for r in (2, 3, 4, 5, 7, 8):
        ws_mk.cell(r, 2).number_format = "0.000%"
    # Map parameter -> cell in Markups (e.g. Markups!$B$2)
    m_ref = {r["parameter"]: f"Markups!$B${i}" for i, r in enumerate(markups_rows, start=2)}

    # 2. LaborRates (with live formula for loaded_rate_usd!)
    lr_rows = []
    for cid, info in params.LABOR_CLASSES.items():
        lr_rows.append({
            "class": cid,
            "wd_group": info["wd_group"],
            "classification": info["classification"],
            "base_usd": info["base_usd"],
            "fringe_usd": info["fringe_usd"],
            "burden_pct": info["burden_pct"],
            "loaded_rate_usd": None,
        })
    fill_sheet("LaborRates", lr_rows)
    ws_lr = wb["LaborRates"]
    # cols: A=class, B=wd_group, C=classification, D=base_usd, E=fringe_usd, F=burden_pct, G=loaded_rate_usd
    for r in range(2, 2 + len(lr_rows)):
        ws_lr.cell(r, 7, f"=D{r}*(1+F{r}/100)+E{r}")

    # 3. EquipmentRates
    eq_rows = [{"equipment_id": eid, **v} for eid, v in params.EQUIPMENT_RATES.items()]
    fill_sheet("EquipmentRates", eq_rows)

    # 4. Takeoff
    fill_sheet("Takeoff", study["Takeoff"])

    # 5. Alternatives (with live formulas from direct_cost_usd [col K] through cost_per_lf_usd [col U]!)
    # Columns in Alternatives:
    # 1:A item_id, 2:B type, 3:C admissible, 4:D governing_clause, 5:E length_ft,
    # 6:F labor_mh, 7:G labor_usd, 8:H equipment_usd, 9:I material_usd, 10:J subcontract_usd,
    # 11:K direct_cost_usd, 12:L jooh_usd, 13:M hooh_usd, 14:N profit_usd, 15:O bond_usd,
    # 16:P escalation_usd, 17:Q contract_cost_usd, 18:R contingency_usd, 19:S sioh_usd,
    # 20:T total_project_cost_usd, 21:U cost_per_lf_usd, 22:V recommended
    fill_sheet("Alternatives", study["Alternatives"])
    ws_alt = wb["Alternatives"]
    tk_end = 1 + len(study["Takeoff"])
    for r in range(2, 2 + len(study["Alternatives"])):
        for col_idx, col_let in [(6, "F"), (7, "G"), (8, "H"), (9, "I"), (10, "J")]:
            ws_alt.cell(r, col_idx, f"=SUMIFS(Takeoff!${col_let}$2:${col_let}${tk_end},Takeoff!$A$2:$A${tk_end},A{r},Takeoff!$B$2:$B${tk_end},B{r})")
        ws_alt.cell(r, 11, f"=SUM(G{r}:J{r})")
        ws_alt.cell(r, 12, f"=K{r}*{m_ref['jooh_pct']}")
        ws_alt.cell(r, 13, f"=(K{r}+L{r})*{m_ref['hooh_pct']}")
        ws_alt.cell(r, 14, f"=(K{r}+L{r}+M{r})*{m_ref['profit_pct']}")
        ws_alt.cell(r, 15, f"=(K{r}+L{r}+M{r}+N{r})*{m_ref['bond_rate_pct']}")
        ws_alt.cell(r, 16, f"=(K{r}+L{r}+M{r}+N{r}+O{r})*({m_ref['escalation_factor']}-1)")
        ws_alt.cell(r, 17, f"=K{r}+L{r}+M{r}+N{r}+O{r}+P{r}")
        ws_alt.cell(r, 18, f"=Q{r}*{m_ref['contingency_pct']}")
        ws_alt.cell(r, 19, f"=(Q{r}+R{r})*{m_ref['sioh_pct']}")
        ws_alt.cell(r, 20, f"=Q{r}+R{r}+S{r}")
        ws_alt.cell(r, 21, f"=T{r}/E{r}")

    # 6. Items (with live SUMIFS referencing Alternatives), Segments, Structures, Pulls, Register, Findings
    fill_sheet("Items", study["Items"])
    ws_it = wb["Items"]
    alt_end = 1 + len(study["Alternatives"])
    for r in range(2, 2 + len(study["Items"])):
        ws_it.cell(r, 9, f'=SUMIFS(Alternatives!$T$2:$T${alt_end},Alternatives!$A$2:$A${alt_end},A{r},Alternatives!$V$2:$V${alt_end},"Y")')
        ws_it.cell(r, 10, f"=I{r}/H{r}")

    fill_sheet("Segments", study["Segments"])
    fill_sheet("Structures", study["Structures"])
    fill_sheet("Pulls", study["Pulls"])
    fill_sheet("Register", build_register())
    fill_sheet("Findings", build_findings())

    wb.save(XLSX_PATH)

def write_report(study):
    fig1_path, fig2_path = plots.make_figures()
    blocks = []
    blocks.append("# 1. Executive Summary")
    blocks.append(
        f"This pre-35% conveyance study evaluates all seven 13.8 kV medium-voltage distribution circuits (C01 through C07) "
        f"for Project PCSFA 24-0117 (Solicitation FA4610-26-R-0031) at Pacific Crest Space Force Annex, Los Angeles County, CA. "
        f"All circuits are 13.8 kV, 3-phase 3-wire resistance-grounded using 15 kV 133% XLPE aluminum copper-tape-shielded MV-105 cable "
        f"(TD-15AL-133 Rev 3; minimum 250 kcmil to withstand 14.2-16.5 kA bus fault current for 0.5 s backup clearing time). "
        f"Cost estimates follow RFP Section 01 11 00 Amendment 0002 and UFC 3-740-05 using {params.WAGE_DETERMINATION_USED} "
        f"(effective per 29 CFR 1.6(c)(2)(ii)(A)), EP 1110-1-8 Region VII adjusted for jobsite fuel prices (FSI-0826-2207), "
        f"Supplier Quote Q-2608-114 indexed to BLS PPI WPU102603 (Aug 2026 = {params.PPI_LATEST_AUG2026}), 9.5% sales tax, "
        f"and Area Cost Factor = 1.0 (per UFS 3-701-01 para 4-1.1)."
    )

    sum_rows = [["Item", "Rec. Type", "Cable / ACSR", "Sets", "Design A", "Amp/Set A", "Length ft", "Total Project Cost $", "Cost/LF $"]]
    tot_cost = 0.0
    for it in study["Items"]:
        cond = f"{it['cable_size']} kcmil" if not it["overhead_conductor"] else f"{it['overhead_conductor']} ACSR / {it['cable_size']} riser"
        sum_rows.append([
            it["item_id"], it["recommended_type"], cond, it["sets"],
            f"{it['design_current_a']:.0f}", f"{it['ampacity_per_set_a']:.1f}",
            f"{it['route_length_ft']:.1f}", f"${it['total_project_cost_usd']:,.2f}", f"${it['cost_per_lf_usd']:,.2f}"
        ])
        tot_cost += it["total_project_cost_usd"]
    sum_rows.append(["TOTAL", "", "", "", "", "", "", f"${tot_cost:,.2f}", ""])
    blocks.append(("table", sum_rows, {"caption": "Table 1.1 - Recommended Conveyances Summary", "widths": [0.7, 0.9, 1.8, 0.6, 0.9, 0.9, 0.9, 1.5, 1.0]}))

    blocks.append(("image", fig1_path))
    blocks.append(("image", fig2_path))

    blocks.append("# 2. Estimating Basis: Labor, Equipment, and Markups")
    lr_tbl = [["Class", "WD Group", "Base $/hr", "Fringe $/hr", "Burden %", "Loaded $/hr"]]
    for cid, v in params.LABOR_CLASSES.items():
        lr_tbl.append([cid, v["wd_group"], f"${v['base_usd']:.2f}", f"${v['fringe_usd']:.2f}", f"{v['burden_pct']:.2f}%", f"${v['loaded_rate_usd']:.2f}"])
    blocks.append(("table", lr_tbl, {"caption": "Table 2.1 - Loaded Labor Rates (CA20260022 Mod 5 + 2026 Burden)", "widths": [1.2, 1.5, 1.0, 1.0, 1.0, 1.1]}))

    eq_tbl = [["Equip ID", "Description", "Source", "Hourly Rate $"]]
    for eid, v in params.EQUIPMENT_RATES.items():
        eq_tbl.append([eid, v["description"][:48], v["source"][:40], f"${v['hourly_rate_usd']:.2f}"])
    blocks.append(("table", eq_tbl, {"caption": "Table 2.2 - Construction Equipment Hourly Rates", "widths": [1.0, 2.8, 2.4, 1.0]}))

    mk_tbl = [
        ["Markup / Parameter", "Value", "Basis"],
        ["JOOH", f"{params.JOOH_PCT*100:.2f}%", "RFP 3.6 (on direct cost)"],
        ["HOOH", f"{params.HOOH_PCT*100:.2f}%", "RFP 3.6 (on direct + JOOH)"],
        ["Profit (Weighted Guidelines)", f"{params.PROFIT_PCT*100:.4f}%", "RFP 3.6; UFC 3-740-05 11-2.2"],
        ["Effective Bond Rate", f"{study['bond_rate_pct']*100:.4f}%", "Sierra Surety Class B (15 mo)"],
        ["SPI Escalation Factor", f"{params.ESCALATION_FACTOR:.6f}", "UFS 3-701-01 Table 4-2 (2026-09-15 to 2027-08-18)"],
        ["Design Contingency", f"{params.CONTINGENCY_PCT*100:.2f}%", "RFP 3.6 (on contract cost)"],
        ["SIOH", f"{params.SIOH_PCT*100:.2f}%", "RFP 3.6; UFC 3-740-05 13-3.2"],
        ["Area Cost Factor Applied", "1.0", "UFS 3-701-01 4-1.1 (bottom-up estimate)"],
    ]
    blocks.append(("table", mk_tbl, {"caption": "Table 2.3 - Estimate Roll-Up Parameters", "widths": [2.2, 1.2, 3.6]}))

    blocks.append("# 3. Item-by-Item Evaluation and Design")
    for it in study["Items"]:
        iid = it["item_id"]
        blocks.append(f"## 3.{int(iid[1:])} Item {iid} - Recommended: {it['recommended_type']}")
        blocks.append(
            f"Recommended conveyance: {it['recommended_type']}; cable {it['cable_size']} kcmil ({it['sets']} set(s)); "
            f"design current {it['design_current_a']:.0f} A; governing ampacity per set {it['ampacity_per_set_a']:.1f} A; "
            f"route length {it['route_length_ft']:.1f} ft; total project cost ${it['total_project_cost_usd']:,.2f} "
            f"(${it['cost_per_lf_usd']:,.2f}/LF)."
        )
        alt_tbl = [["Type", "Adm.", "Governing Clause", "Len ft", "Labor MH", "Direct $", "Total Project $", "Cost/LF $", "Rec"]]
        for a in study["Alternatives"]:
            if a["item_id"] == iid:
                alt_tbl.append([
                    a["type"], a["admissible"], a["governing_clause"], f"{a['length_ft']:.1f}",
                    f"{a['labor_mh']:.1f}", f"${a['direct_cost_usd']:,.2f}", f"${a['total_project_cost_usd']:,.2f}",
                    f"${a['cost_per_lf_usd']:,.2f}", a["recommended"]
                ])
        blocks.append(("table", alt_tbl, {"caption": f"Item {iid} Conveyance Alternatives Evaluated", "widths": [0.8, 0.5, 2.5, 0.8, 0.8, 1.1, 1.2, 0.9, 0.5]}))

    blocks.append("# 4. Cable Pulling Summary (Recommended Designs)")
    pull_tbl = [["Pull ID", "From", "To", "Length ft", "Max Tension lb", "Max SWBP lb/ft", "Jam Ratio", "Fill %"]]
    for p in study["Pulls"]:
        pull_tbl.append([
            p["pull_id"], p["from_id"], p["to_id"], f"{p['length_ft']:.1f}",
            f"{p['max_tension_lb']:.1f}", f"{p['max_sidewall_lb_per_ft']:.1f}",
            f"{p['jam_ratio']:.3f}", f"{p['fill_pct']:.1f}%"
        ])
    blocks.append(("table", pull_tbl, {"caption": "Table 4.1 - Cable Pulling Calculations (Limit: SWBP <= 600 lb/ft, Jam outside 2.8-3.2)", "widths": [0.9, 1.1, 1.1, 0.9, 1.1, 1.1, 0.9, 0.8]}))

    blocks.append("# 5. Findings in Government-Furnished Documents")
    f_tbl = [["ID", "Document", "Location", "Defect", "Correction Applied"]]
    for f in build_findings():
        f_tbl.append([f["finding_id"], f["document"], f["location"], f["defect"], f["correction"]])
    blocks.append(("table", f_tbl, {"caption": "Table 5.1 - Document Errors and Inconsistencies Identified", "widths": [0.5, 1.5, 1.2, 2.6, 2.2]}))

    deliver.pdf(PDF_PATH, "Pacific Crest Space Force Annex - 13.8 kV Conveyance Study (FA4610-26-R-0031)", blocks)

def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    study = design.build_study()
    write_workbook(study)
    write_report(study)
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(XLSX_PATH, arcname="conveyance_study.xlsx")
        zf.write(PDF_PATH, arcname="conveyance_study_report.pdf")
    print("Wrote:", ZIP_PATH)
    print(deliver.summary(XLSX_PATH))
    print(deliver.summary(PDF_PATH))

if __name__ == "__main__":
    main()
