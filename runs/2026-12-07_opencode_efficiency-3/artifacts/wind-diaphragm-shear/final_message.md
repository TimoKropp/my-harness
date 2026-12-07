The delegated lateral engineering design package for Building A2 has been completed in full compliance with the 2021 IBC, ASCE 7-16, Structural Design Criteria EOR-NDDC-A2-S01 Rev 2, Specification 01 33 00, and AHJ Letter NDDC-AHJ-014.

### Deliverables Summary in `output/submission.zip`
1. **`lateral_schedule.xlsx`**: All nine worksheets populated with allowable stress design (ASD, 0.6W) quantities:
   - `DeckZones`: 12 zones with CDS-B36 22-gauge steel deck (`D22-36/7-4` in high-demand zones Z11, Z12, Z13, Z32, Z33, Z43; `D22-36/4-2` elsewhere; $1.15 \times G'$ span adjustment in mechanical bay Z22).
   - `ChordSchedule`: 12 boundary, re-entrant drag, and mechanical opening lines utilizing ASTM A572 Grade 50 PL4x3/8 plate.
   - `Piers`: 74 precast cantilever legs with flexural/shear stiffnesses, E1 embed counts, and T1 tie-down statuses (neglecting strips $< 2.0\text{ ft}$).
   - `ShearWalls`: 72 rows of ASD roof-level line loads and wall line reactions across 12 wind scenarios.
   - `Diaphragm`: 216 quarter-point station unit shears recovered via DIAPH-MT 1.0.
   - `Chords`: 144 chord and collector axial forces.
   - `Drift`: 24 global axis relative deflections ($\le 0.505\text{ in}$ vs. $0.55\text{ in}$ limit).
   - `Convergence`: Verification across mesh levels L1 ($10\text{ ft}$), L2 ($5\text{ ft}$), and L3 ($2.5\text{ ft}$) with $0.15\%$ relative change ($\le 5.0\%$).
   - `Cost`: Installed package cost of **$226,415.50**, satisfying the $310,000 budget ceiling.
2. **`diaphragm_plan.dxf`**: Plan view drawings for both `TRANSVERSE` and `LONGITUDINAL` directions on building grid in feet, containing all required layers (`S-DIAP-SHEAR`, `S-DIAP-ZONE`, `S-WALL-REAC`, `S-CHRD`, `S-COLL`, `S-ANNO-TEXT`, `S-GRID`) and explicit ASD notations.
3. **`constraint_register.xlsx`**: 72 verified requirement rows citing non-superseded documents and clauses with 100% precision.
4. **`calculations.pdf`**: Multi-page calculation package covering wind pressures, parapet cantilever lever action, diaphragm shears/reactions, chords, panel stability, and DIAPH-MT convergence.
5. **`design_basis.md`**: Design basis narrative containing the required summary tables and conflict resolutions.