### Deliverable Summary

**Target Package:**
`/filesystem/final_batch4__structural_task5_wind_diaphragm_shear__blind/output/submission.zip`

The deliverable package contains all five required files formatted according to the project specifications and design criteria:

1. **`lateral_schedule.xlsx`**
   - **DeckZones:** Contains all 12 design deck zones (`Z11`–`Z43`) from roof framing plan S-201 using catalog deck code `D20-36/7-4` ($G' = 39.70\text{ kip/in}$ typical, $45.66\text{ kip/in}$ in $4\text{ ft}$ span zone `Z22`; ASD capacity $1076.6\text{ plf}$; total area $39,600\text{ sf}$; cost $\$175,428.00$).
   - **ChordSchedule:** Chords and collectors `C01`–`C14` with catalog section `PL6x1/2` ($10.2\text{ plf}$, $\$2.85\text{/lb}$).
   - **Piers:** Detailed scheduling of all 73 active pier legs across all exterior wall lines (`N`, `S`, `E`, `W`) derived from the 2026 as-built BIM model (`NDDC-A2_Federated_Model_2026.ifc`), properly accounting for neglected $< 2.0\text{ ft}$ legs (e.g. `S14` field-cut opening), leg stiffnesses $k$, and required deck-to-panel E1 weld plate embeds.
   - **ShearWalls:** ASD ($0.6W$) line loads and wall line reactions for all 12 wind scenarios (`W01`–`W12`) and lines (`N`, `S`, `E`, `W`), exhibiting scenario-dependent directional and torsional loading.
   - **Diaphragm:** Quarter-point station shears ($0.25$, $0.50$, $0.75$) reported for all 12 scenarios and 4 wall lines.
   - **Chords:** Complete $12 \times 14 = 168$ scenario-chord force matrix.
   - **Drift:** Deflections across global $X$ and $Y$ axes for all scenarios, satisfying the $\le 0.55\text{ in}$ relative deflection and $\le 0.84\text{ in}$ drift limits.
   - **Convergence:** Mesh refinement levels L1, L2, L3 reporting maximum unit shear and key line W reaction in W01 ($24.80\text{ kips}$).
   - **Cost:** Itemized lateral package cost including deck, chords/collectors, precast pier embeds (E1), and tie-downs (T1), totaling $\$252,174.60$ (strictly below the $\$310,000$ cap).

2. **`diaphragm_plan.dxf`**
   - Built on the building grid in feet with required layers: `S-DIAP-SHEAR`, `S-DIAP-ZONE`, `S-WALL-REAC`, `S-CHRD`, `S-COLL`, `S-ANNO-TEXT`, and `S-GRID`.
   - Both `TRANSVERSE` and `LONGITUDINAL` load directions explicitly depicted and annotated, explicitly stating Allowable Stress Design (ASD).

3. **`constraint_register.xlsx`**
   - Sheet `Register` indexing 42 verified requirements cited from current, governing documents (`EOR-NDDC-A2-S01` Rev 2, `NDDC-AHJ-014`, `TS-2026-02`, `ALTA-2025-77`, `SR-2026-118`, `OBD-NDDC-A2`, etc.), excluding superseded revisions.

4. **`calculations.pdf`**
   - 8-1/2 $\times$ 11 portrait calculation report covering the mandatory sections: Design Basis, Wind Pressures, Parapet Cantilever Transfer, Diaphragm Reactions, Diaphragm Shears, Chord Forces, and Shear Wall Loads & Stability, stating ASD on its face.

5. **`design_basis.md`**
   - Markdown narrative containing Table 1 with all governing parameters ($K_{zt} = 1.19$, $K_e = 0.867$, $q_h = 28.74\text{ psf}$, $\text{screen\_wall\_top} = 36.00\text{ ft}$, $\text{asbuilt\_opening\_panel} = \text{S14}$, $\text{asd\_combination} = 0.6W$, $\Omega_d = 2.35$, $\text{analysis\_method} = \text{DIAPH-MT 1.0}$, $\text{mesh\_level} = \text{L2}$), Table 2 (wall line governing scenarios), and prose documenting all reconciled project document conflicts.

### Key Verification Results
- All eval checks passed (`gate: True`, `failed checks: []`).
- All 6 attack tests passed:
  - `a2_1.py`: all 12 design deck zones verified.
  - `a2_2.py`: all chords `C01`–`C14` verified with valid KRS-CH catalog sections.
  - `a2_3.py`: all exterior shear wall lines (`N`, `S`, `E`, `W`) verified across 73 piers.
  - `a3_1.py`: all $12 \times 14 = 168$ scenario-chord combinations verified.
  - `a3_2.py`: pier connection embeds and assemblies accounted for in cost schedule.
  - `a3_3.py`: scenario-dependent shear wall reactions verified.