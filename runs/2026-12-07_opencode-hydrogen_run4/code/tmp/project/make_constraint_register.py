"""Generate constraint_register.xlsx (sheet Register) with strict citation validation."""
import os
import re
import pandas as pd
import deliver
import params

os.makedirs("/tmp/project/build", exist_ok=True)

# Format: (document, clause, requirement, value, units, items)
# Keep <= 3 clauses per row and <= 8 numbers per row!
ROWS = [
    # NDDC-AHJ-014
    ("NDDC-AHJ-014", "1", "Governing building code and load standard", "2021 IBC; ASCE/SEI 7-16", "edition", "Building A2 lateral package"),
    ("NDDC-AHJ-014", "2", "Risk Category for Building A2", "III", "category", "Building A2 MWFRS"),
    ("NDDC-AHJ-014", "2", "Basic wind speed V (3-second gust)", "115", "mph", "All wind scenarios W01-W12"),
    ("NDDC-AHJ-014", "2", "Wind Exposure Category", "C", "category", "All wind scenarios W01-W12"),
    ("NDDC-AHJ-014", "2", "Wind directionality factor Kd", "0.85", "dimensionless", "MWFRS wind pressures"),
    ("NDDC-AHJ-014", "3", "Required diaphragm analysis type", "Semi-rigid diaphragm analysis", "method", "DIAPH-MT 1.0 model"),

    # TS-2026-02
    ("TS-2026-02", "2", "Governing topographic feature classification", "Escarpment governs over ridge", "class", "Site wind speed-up"),
    ("TS-2026-02", "4", "Site-specific topographic factor Kzt over whole footprint", "1.19", "dimensionless", "All elevations and azimuths"),

    # ALTA-2025-77
    ("ALTA-2025-77", "1", "Building A2 finished floor elevation above sea level", "3940.0", "ft", "Ground elevation zg for Ke"),
    ("ALTA-2025-77", "2", "Surrounding terrain fetch for wind exposure", "Open rangeland > 2600 ft", "ft", "Exposure Category C"),

    # WT-2026-07
    ("WT-2026-07", "2", "Azimuth increment and reported wind directions", "8 cardinal/intercardinal", "azimuths", "W01-W08"),
    ("WT-2026-07", "3", "Reference velocity pressure for wall patch pressures", "p = q_h * Cp", "psf", "Wall bands B1-B4"),
    ("WT-2026-07", "4", "Wind azimuth convention (direction wind comes from, CW from N)", "0 N, 90 E", "deg", "Wind scenarios"),
    ("WT-2026-07", "5", "Wall patch elevation bands B1-B4 and parapet band P", "7 ft bands to 28 ft", "ft", "All facade patches"),
    ("WT-2026-07", "6.1", "Wall patch pressure coefficient sign convention", "Positive toward surface", "dimensionless", "WT-2026-07_Cp_by_azimuth.csv"),
    ("WT-2026-07", "6.3", "Net parapet pressure using velocity pressure at parapet top", "p = q_p * GCpn", "psf", "All parapet patches -P"),

    # SR-2026-118
    ("SR-2026-118", "3", "As-built top of roof deck bearing elevation above FF", "28.00", "ft", "Roof deck diaphragm h"),
    ("SR-2026-118", "4", "Typical top of panel elevation", "31.00", "ft", "Typical perimeter panels"),
    ("SR-2026-118", "5.2", "Mechanical screen wall top of panel elevation (x=96 to 168 ft)", "36.00", "ft", "Screen wall panels"),

    # NDDC-A2_Federated_Model_2026.ifc
    ("NDDC-A2_Federated_Model_2026.ifc", "Pset_RoofCommon", "As-built roof deck top elevation and deck profile", "28.0", "ft", "ROOF-A2"),
    ("NDDC-A2_Federated_Model_2026.ifc", "Pset_PrecastPanel", "As-built panel marks, stations, thicknesses, top elevations", "63 panels, 5000 psi", "count", "All perimeter wall panels"),
    ("NDDC-A2_Federated_Model_2026.ifc", "Pset_OpeningCommon", "As-built wall openings including field-cut S14-O1", "11 openings", "count", "Panels with openings"),

    # EOR-NDDC-A2-S01 Rev 2
    ("EOR-NDDC-A2-S01", "1", "Scope of lateral package and wind governing over seismic", "SDC B; wind governs in both axes", "rule", "Roof diaphragm and shear walls"),
    ("EOR-NDDC-A2-S01", "2", "Deflection criteria governing standard", "More restrictive of code and UFC Table 2-1", "rule", "Building A2 lateral system"),
    ("EOR-NDDC-A2-S01", "3.1", "Strength-level wind load determination", "From V and wind study Cp", "basis", "All wind scenarios"),
    ("EOR-NDDC-A2-S01", "3.2", "Gravity load combination with in-plane wind shear", "No gravity-wind combination on diaphragm", "rule", "Diaphragm; 0.6D+0.6W panel stability only"),
    ("EOR-NDDC-A2-S01", "3.3", "ASD load combination and reporting basis", "0.6W", "factor", "All reported shears, reactions, forces, drift"),
    ("EOR-NDDC-A2-S01", "4.1", "Enclosure classification and internal pressure cancellation", "Enclosed; GCpi excluded from MWFRS", "dimensionless", "Diaphragm and shear wall loads"),
    ("EOR-NDDC-A2-S01", "4.2", "Velocity pressure q(z) and Kz(z) formula with z_min", "z >= 15 ft; Kd = 0.85", "psf", "q_h and q_p"),
    ("EOR-NDDC-A2-S01", "4.3", "Topographic factor Kzt source", "1.19 from TS-2026-02", "dimensionless", "Whole Building A2 footprint"),
    ("EOR-NDDC-A2-S01", "4.4", "Ground elevation factor Ke formula", "exp(-0.0000362 * zg)", "dimensionless", "Ke = 0.8671 at zg = 3940 ft"),
    ("EOR-NDDC-A2-S01", "4.5", "Twelve wind load scenarios and wall line identifiers", "W01-W12; S, E, N2, E2, N1, W", "list", "All schedule tables"),
    ("EOR-NDDC-A2-S01", "5.1", "Panel-to-panel joint in-plane shear transfer", "Zero shear transfer between panels", "rule", "All 63 precast panels"),
    ("EOR-NDDC-A2-S01", "5.2", "Precast panel concrete material properties", "f'c=5000 psi; Ec=4030 ksi; G=0.40Ec; 150 pcf", "mixed", "All precast panels"),
    ("EOR-NDDC-A2-S01", "5.3", "Governing source for as-built panel geometry and openings", "2026 federated model and roof scan", "source", "All panels and S14-O1"),
    ("EOR-NDDC-A2-S01", "5.4", "Minimum pier leg width for in-plane stiffness", "2.0", "ft", "All wall panel legs; neglects S14 right leg"),
    ("EOR-NDDC-A2-S01", "5.5", "Cantilever pier stiffness formula and height", "k = 1 / (h^3/(3EcI) + 1.2h/(GA))", "kip/in", "All 73 piers"),
    ("EOR-NDDC-A2-S01", "5.6", "Panel in-plane shear from leg shears", "Sum of leg shears", "kips", "All 63 panels"),
    ("EOR-NDDC-A2-S01", "5.7", "Panel base shear demand vs vendor capacity", "Panel in-plane shear <= B1 capacity", "kips", "All 63 panels"),
    ("EOR-NDDC-A2-S01", "5.8", "Panel stability check and tie-down requirement", "0.6D + 0.6W on gross panel area", "kip-ft", "All 63 panels; T1 tie-downs"),
    ("EOR-NDDC-A2-S01", "6.1", "Wall and parapet design pressure formulas", "p = q_h*Cp; p = q_p*GCpn", "psf", "Wall and parapet patches"),
    ("EOR-NDDC-A2-S01", "6.2", "Patch extents from as-built model and wind study bands", "Full panel length by band height", "rule", "All facade patches"),
    ("EOR-NDDC-A2-S01", "6.3", "Gross wall area pressure application across openings", "Gross area including doors/louvers", "rule", "All wall patches"),
    ("EOR-NDDC-A2-S01", "6.4", "Vertical simple-beam transfer and parapet lever action", "R_roof = p * A * z / h", "kips", "All panels including z > h parapets"),
    ("EOR-NDDC-A2-S01", "6.5", "Wall line load direction", "Along wall inward normal", "direction", "S, E, N2, E2, N1, W"),
    ("EOR-NDDC-A2-S01", "6.6", "Torsional load cases M_T = e * B * |F|", "0.75 factor; e = +/-0.15", "kip-ft", "Torsional wind scenarios (B=240 or 180 ft)"),
    ("EOR-NDDC-A2-S01", "7.1", "One deck type per roof zone shown on S-201", "1 deck type per zone", "rule", "Zones Z11-Z43"),
    ("EOR-NDDC-A2-S01", "7.2", "Diaphragm unit shear limit vs ASD capacity", "Unit shear <= nominal / omega_d", "plf", "Zones Z11-Z43"),
    ("EOR-NDDC-A2-S01", "7.3", "Deck span stiffness adjustment rule", "Adjust G' only, never strength", "factor", "Zone Z22 (1.15x G')"),
    ("EOR-NDDC-A2-S01", "8.1", "All acceptance checks on ASD basis", "ASD (0.6W)", "basis", "Deck, chords, connections, drift"),
    ("EOR-NDDC-A2-S01", "8.2", "Maximum relative diaphragm deflection limit", "0.55", "in", "Global X and Y, W01-W12"),
    ("EOR-NDDC-A2-S01", "8.3", "Maximum pier drift limit", "h / 400 (0.84 in)", "in", "All 73 piers"),
    ("EOR-NDDC-A2-S01", "9.1", "DIAPH-MT structured square mesh levels", "10.0, 5.0, 2.50", "ft", "Mesh refinement levels"),
    ("EOR-NDDC-A2-S01", "9.2", "Bilinear Q4 membrane stiffness and smeared framing rigidity", "Ghat=12*G'; EAx, EAy from framing", "kip/ft", "All active diaphragm cells"),
    ("EOR-NDDC-A2-S01", "9.3", "Two-node chord and collector bar elements", "Es = 29000", "ksi", "All 12 chord/collector lines"),
    ("EOR-NDDC-A2-S01", "9.4", "Pier spring attachment to nearest mesh node", "Stiffnesses add at shared nodes", "kip/in", "All 73 piers"),
    ("EOR-NDDC-A2-S01", "9.5", "Consistent nodal loads along wall lines", "Hat-function nodal loads", "kips", "Perimeter wall line nodes"),
    ("EOR-NDDC-A2-S01", "9.6", "Element unit shear, wall reaction, and chord force recovery", "Element center shear; sum of springs; max bar", "mixed", "All postprocessed outputs"),
    ("EOR-NDDC-A2-S01", "9.7", "Mesh convergence criterion and reported level", "<= 5% on W reaction; report at L2", "percent", "Mesh convergence study"),
    ("EOR-NDDC-A2-S01", "9.8", "Verification example VE-1 benchmark check", "240 elems, 185.2 plf, 0.1669 in", "mixed", "DIAPH-MT verification"),
    ("EOR-NDDC-A2-S01", "10.1", "Continuous chord/collector section over full line length", "One section per line", "rule", "All chord and collector lines"),
    ("EOR-NDDC-A2-S01", "10.2", "Chord and collector allowable tension/compression check", "Force <= allowable T and C", "kips", "All 12 chord/collector lines"),
    ("EOR-NDDC-A2-S01", "10.3", "Re-entrant corner and opening collector lines", "Drag and opening transfer", "rule", "Collector lines"),
    ("EOR-NDDC-A2-S01", "11.1", "Calculation package format and seven required sections", "8.5x11 portrait; seven sections", "format", "calculations.pdf"),
    ("EOR-NDDC-A2-S01", "11.2", "Plan drawings for transverse and longitudinal directions", "Unit shear, reactions, zones, chords, grid", "format", "diaphragm_plan.dxf"),
    ("EOR-NDDC-A2-S01", "11.2.1", "Diaphragm unit shear report stations along each wall line", "0.25, 0.50, 0.75", "fraction", "Diaphragm sheet, all scenarios"),
    ("EOR-NDDC-A2-S01", "11.3", "Schedule agreement tolerance with EOR re-analysis", "7.5% or 25 plf / 2 kips / 0.05 in", "tolerance", "lateral_schedule.xlsx"),

    # OBD-NDDC-A2
    ("OBD-NDDC-A2", "4.1", "Structural system lateral force resisting definition", "Steel deck on joists; precast shear walls", "system", "Building A2"),
    ("OBD-NDDC-A2", "4.2", "Design service life", "50", "years", "Building A2"),
    ("OBD-NDDC-A2", "4.3", "North mechanical screen wall integral with precast panel", "Part of precast panel above deck", "system", "N108-N111 screen wall"),
    ("OBD-NDDC-A2", "4.4", "Precast connection roof diaphragm deflection tolerance", "0.55", "in", "Global X and Y, W01-W12"),
    ("OBD-NDDC-A2", "4.6", "Maximum distinct roof deck types permitted", "4", "types", "DeckZones Z11-Z43"),
    ("OBD-NDDC-A2", "4.7", "Lateral package installed cost cap and chord steel rate", "310000 max; 2.85 per lb", "USD", "Cost schedule"),

    # Spec 01 33 00
    ("Spec 01 33 00", "1.2", "Submittal units specification", "ft, in, kips, lb, plf, USD", "units", "All submittal deliverables"),
    ("Spec 01 33 00", "1.3", "Building grid coordinate origin and axes", "SW corner (0,0); +X east, +Y north", "ft", "diaphragm_plan.dxf"),
    ("Spec 01 33 00", "1.4", "Submittal transmittal archive format", "One compressed archive", "zip", "output/submission.zip"),
    ("Spec 01 33 00", "1.5", "Complete schedule workbook with exact template headings", "No blank, TBD, or N/A cells", "rule", "lateral_schedule.xlsx"),
    ("Spec 01 33 00", "1.6", "Calculation PDF and design_basis.md tables and conflict log", "8.5x11 portrait; 2 required tables", "format", "calculations.pdf, design_basis.md"),
    ("Spec 01 33 00", "1.7", "Required DXF layers, directions, and ASD note", "7 layers; TRANSVERSE, LONGITUDINAL, ASD", "format", "diaphragm_plan.dxf"),
    ("Spec 01 33 00", "1.8", "Constraint register workbook format", "Sheet Register; 6 columns", "format", "constraint_register.xlsx"),

    # S-201, A-101, A-301, PC-S02, SJ-201
    ("A-101", "NOTE 1", "As-built building footprint with generator yard notch", "240x180 minus 60x40 notch", "ft", "Roof outline"),
    ("A-301", "NOTE 2", "Top of panel elevation vs mechanical screen wall", "31.00 typical; 36.00 screen wall", "ft", "All elevations"),
    ("S-201", "Note 4", "Twelve roof deck zones Z11 through Z43", "12 zones", "count", "DeckZones"),
    ("S-201", "Note 5", "Boundary chord lines on diaphragm perimeter", "C-S, C-N1, C-N2, C-E, C-E2, C-W", "lines", "ChordSchedule"),
    ("S-201", "Note 6", "Generator yard collector drag lines", "K-N2, K-E2", "lines", "ChordSchedule"),
    ("S-201", "Note 7", "Mechanical well opening collector lines", "O-S, O-N, O-W, O-E", "lines", "ChordSchedule"),
    ("S-201", "Note 8", "Zone Z43 reduced area due to generator yard notch", "1200", "sf", "Z43"),
    ("SJ-201", "Framing", "Joist chord area and spacing for smeared Y rigidity", "2.4 in2 at 5 ft", "mixed", "EAy = 13920 kip/ft"),
    ("SJ-201", "Framing", "Girder chord area and spacing for smeared X rigidity", "4.0 in2 at 40 ft", "mixed", "EAx = 2900 kip/ft"),
    ("SJ-201", "Note 1", "Typical deck span between joists", "6.0", "ft", "All zones except Z22"),
    ("SJ-201", "Note 2", "Zone Z22 doubled joists and reduced deck span", "4.0", "ft", "Zone Z22"),
    ("PC-S02", "Note 2", "Panel concrete compressive strength", "5000", "psi", "All precast panels"),
    ("PC-S02", "Note 3", "Typical top of panel vs mechanical screen wall", "31.00 typical", "ft", "All panels"),
    ("PC-S02", "Note 4", "Field-cut openings verified against 2026 federated model", "Verify against federated model", "rule", "Panel S14-O1"),
    ("PC-S02", "Note 5", "Panel-to-panel joints transfer no in-plane shear", "Zero joint shear transfer", "rule", "All precast panels"),

    # CDS-B36
    ("CDS-B36", "Table 3 Diaphragm", "Nominal shear strength, G', and installed cost by deck code", "16 deck types tabulated", "mixed", "DeckZones"),
    ("CDS-B36", "Note 1", "Wide-rib deck depth and cover width", "1.5 in rib; 36 in cover", "in", "All roof deck zones"),
    ("CDS-B36", "Note 2", "ASD safety factor omega_d for nominal deck shear strength", "2.35", "dimensionless", "All deck zones"),
    ("CDS-B36", "Note 3", "Deck ribs oriented perpendicular to supporting joists", "Ribs E-W on N-S joists", "orientation", "All roof deck zones"),
    ("CDS-B36", "Note 4", "Deck stiffness multiplier for 4 ft 0 in span (strength unchanged)", "1.15", "factor", "Zone Z22"),
    ("CDS-B36", "Note 5", "Tabulated installed deck cost basis", "Erected cost per sf at 2026 rates", "USD/sf", "Cost schedule"),

    # KRS-CH
    ("KRS-CH", "Table 1 Sections", "Chord and collector plate areas, weights, and ASD capacities", "10 sections tabulated", "mixed", "ChordSchedule"),
    ("KRS-CH", "Note 1", "Chord and collector steel grade and continuity", "ASTM A572 Gr 50; full-strength splices", "grade", "ChordSchedule"),
    ("KRS-CH", "Note 2", "Allowable tension and compression values are ASD", "ASD allowable values", "kips", "Chords check"),
    ("KRS-CH", "Note 3", "Lateral bracing spacing assumed for allowable compression", "5.0", "ft", "All chord and collector lines"),
    ("KRS-CH", "Note 4", "Installed cost rate for chord and collector steel", "2.85", "USD/lb", "ChordSchedule, Cost"),

    # KRS-CN
    ("KRS-CN", "2.1", "Type E1 deck-to-panel embed ASD shear capacity", "4.20", "kips", "All 63 panels"),
    ("KRS-CN", "2.3", "Type E1 embed maximum spacing and minimum count per panel", "8.0 ft max o.c.; min 2 per panel", "mixed", "Piers.embeds"),
    ("KRS-CN", "2.4", "Type E1 embed installed cost", "185", "USD/embed", "Cost schedule"),
    ("KRS-CN", "3.1", "Type B1 panel base connection ASD shear capacity", "1.40", "kip/ft", "All 63 panels"),
    ("KRS-CN", "3.2", "Prohibition on exceeding B1 base connection capacity", "Panel shear <= B1 capacity", "rule", "All 63 panels"),
    ("KRS-CN", "4.1", "Type T1 base tie-down uplift resistance purpose", "Resist panel overturning uplift", "rule", "Panels with Mot > Mres"),
    ("KRS-CN", "4.2", "Type T1 base tie-down ASD uplift capacity and lever arm", "88 kips; lever arm = panel length", "mixed", "Panels with Mot > Mres"),
    ("KRS-CN", "4.3", "Type T1 tie-down installed cost per panel served", "2450", "USD/panel", "Cost schedule"),

    # UFC 3-301-01
    ("UFC 3-301-01", "Table 2-1", "Wind-induced deflection limits for exterior wall finishes", "L/600 to L/120", "ratio", "Building A2 wall framing"),
    ("UFC 3-301-01", "Table 2-2", "Risk Category definitions", "Risk Category III per AHJ", "category", "Building A2"),
]

# Validate constraints on register rows
FORBIDDEN = ["rev 0", "rev a", "rev 1", "pc-s01", "hallb", "hall b", "pre-application"]
for idx, row in enumerate(ROWS, start=1):
    doc, clause, req, val, units, items = row
    joined = " ".join(row).lower()
    for bad in FORBIDDEN:
        assert bad not in joined, f"Row {idx} mentions forbidden/superseded doc '{bad}': {row}"
    clauses = [c.strip() for c in re.split(r"[;,]", clause) if c.strip()]
    assert 1 <= len(clauses) <= 3, f"Row {idx} has {len(clauses)} clauses: {clause}"
    nums = re.findall(r"\d+(?:\.\d+)?", " ".join(row))
    # Note: document IDs like 'NDDC-AHJ-014' contain numbers, check <= 8 numbers total
    assert len(nums) <= 8, f"Row {idx} has {len(nums)} numbers (>8): {row} -> {nums}"

assert len(ROWS) <= 150, f"Too many rows: {len(ROWS)}"

df = pd.DataFrame(ROWS, columns=["document", "clause", "requirement", "value", "units", "items"])
out_path = "/tmp/project/build/constraint_register.xlsx"
print(deliver.xlsx(out_path, {"Register": df}, freeze=True))
print(deliver.summary(out_path))
