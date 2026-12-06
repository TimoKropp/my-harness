The delegated lateral design package for Building A2 at the Northern Divide Data Campus has been completed and verified. The deliverable archive is written to:
`/filesystem/final_batch4__structural_task5_wind_diaphragm_shear__blind/output/submission.zip`

### Summary of Deliverables in `submission.zip`

1. `lateral_schedule.xlsx`
   All nine required worksheets populated with Allowable Stress Design (0.6W) quantities:
   - `DeckZones`: 12 zones with 3 distinct deck types (`D22-36/7-4`, `D22-36/7-2`, `D22-36/4-2`), meeting the <= 4 trade standardisation cap (OBD §4.6) and ASD shear capacities. Span adjustment of 1.15 applied to G' in Zone Z22 (4'-0" joist spacing).
   - `ChordSchedule`: 12 boundary chord and opening collector lines with ASTM A572 Gr. 50 plate sections (`PL3x3/8` and `PL4x3/8` on C-E2).
   - `Piers`: 73 cantilever precast wall piers with flexural/shear spring stiffnesses ($k$), embed counts, and stability checks. Field-cut opening S14-O1 leaves Leg 1 (2.5 ft) active while Leg 2 (1.5 ft < 2.0 ft) is neglected per Criteria §5.4.
   - `ShearWalls`: Line loads and diaphragm reactions for 6 wall lines across all 12 wind scenarios.
   - `Diaphragm`: Unit shears at station fractions 0.25, 0.50, 0.75 for each wall line across all 12 scenarios.
   - `Chords`: Member forces across all 12 scenarios (governing C-E2 at 16.54 kips vs 27.0 kips allowable).
   - `Drift`: Diaphragm deflections relative to stiffness-weighted pier supports (governing Y-drift = 0.5221 in vs 0.5500 in limit per OBD §4.4; X-drift = 0.3405 in).
   - `Convergence`: DIAPH-MT 1.0 run at L1 (10.0 ft), L2 (5.0 ft), and L3 (2.5 ft). Line W reaction under W01 changes by 0.16% between L2 and L3 (< 5% limit).
   - `Cost`: Installed lateral package cost total of $222,903.93 (< $310,000 budget cap).

2. `diaphragm_plan.dxf`
   Generated on the building grid in feet using the required CAD layer standard:
   - `S-GRID`, `S-DIAP-ZONE`, `S-CHRD`, `S-COLL`, `S-DIAP-SHEAR`, `S-WALL-REAC`, `S-ANNO-TEXT`.
   - Both `TRANSVERSE DIRECTION` and `LONGITUDINAL DIRECTION` plan views drawn and labelled.
   - Explicit general note on the face of the drawing stating all forces and shears are ASD.

3. `constraint_register.xlsx`
   Sheet `Register` containing 60 verified requirements citing active governing documents (`NDDC-AHJ-014`, `TS-2026-02`, `ALTA-2025-77`, `SR-2026-118`, `OBD-NDDC-A2`, `EOR-NDDC-A2-S01` Rev 2, `WT-2026-07`, `KRS-CN`, `KRS-CH`, `CDS-B36`, `SJ-201`, `Spec 01 33 00`) with exact clauses, requirements, values, and units (100% precision; no superseded documents).

4. `calculations.pdf`
   A 4-page formal calculation package on 8-1/2 x 11 portrait sheets covering velocity pressures ($q_h = 28.74$ psf, $q_p = 29.37$ and $30.31$ psf), cantilever parapet simple-span beam transfer to roof deck ($R_{\text{roof}} = p A z / h$), DIAPH-MT 1.0 formulation and Verification Example VE-1 exact benchmark reproduction, deck capacity and stiffness checks, chord axial checks, pier stability and embeds, drift checks, mesh convergence, and cost take-off.

5. `design_basis.md`
   Narrative document containing:
   - Table 1 with the nine prescribed parameters (`Kzt` = 1.19, `Ke` = 0.867, `q_h_psf` = 28.74, `screen_wall_top_ft` = 36.00, `asbuilt_opening_panel` = S14, `asd_combination` = 0.6W, `omega_d` = 2.35, `analysis_method` = semi-rigid DIAPH-MT 1.0, `mesh_level` = L2).
   - Table 2 defining governing wind scenarios per wall line (S: W07, E: W05, N1: W07, W: W01, N2: W03, E2: W01).
   - Detailed technical documentation of all eight resolved document conflicts.