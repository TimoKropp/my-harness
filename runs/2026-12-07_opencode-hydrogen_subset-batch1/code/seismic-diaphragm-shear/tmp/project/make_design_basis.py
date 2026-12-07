"""
Generate output/design_basis.md from /tmp/project/results/solution.json.
"""
import json
import os
import params as P

OUT_DIR = "/filesystem/final_batch4__structural_task6_seismic_diaphragm_shear__blind/output"


def main():
    with open("/tmp/project/results/solution.json") as f:
        sol = json.load(f)

    w = sol["weights"]
    cs = sol["cs"]
    cases = sol["cases"]
    cost = sol["cost"]
    deck = sol["deck_zones"]
    wl = sol["wall_lines"]

    V_base = cs["cs"] * w["W_base_kips"]
    V_future = cs["cs"] * w["W_future_kips"]
    max_d_final = max(cases[c]["delta_design_in"] for c in cases if c not in ("S11", "S12"))
    max_d_all = max(cases[c]["delta_design_in"] for c in cases)
    max_d_case = max(cases, key=lambda c: cases[c]["delta_design_in"])
    max_w_drift = max(max(cases[c]["wall_drift_design_in"].values()) for c in cases)

    # Compute max tie-down per wall
    td_max = {}
    for wall in ["S", "N", "W", "E"]:
        mx = 0.0
        mx_seg = ""
        for seg in sol["stage_a"][wall]:
            f_seg = max(cases[c]["seg_forces_env"].get(seg["id"], 0.0) for c in cases)
            val = max(seg["panel_tiedowns"]) * f_seg
            if val > mx:
                mx = val
                mx_seg = seg["id"]
        td_max[wall] = (mx, mx_seg)

    fp_plf = 0.4 * P.SDS * 2.0 * P.IE * (w["wall_trib_height_ft"] * P.WALL_UNIT_WT_PSF)

    md = f"""# Building B - seismic diaphragm and shear wall design basis

Design format: **{P.DESIGN_FORMAT}**

All loads, load combinations, and member/connection resistances in this package follow **Load and Resistance Factor Design (LRFD)** per **SDC-02 Rev 2 Section 9**, **ASCE/SEI 7-22**, **2024 IBC** (Montana ARM 24.301.131), **ACI 318-19**, **AISI S310**, and **AISC 360-22**. LRFD is selected over ASD because it avoids the 5–7% penalty on mechanically fastened steel deck (`phi = 0.60` vs `0.7*Omega = 1.785`) and precast connectors (`phi = 0.75` vs `0.7*2.0 = 1.40`) while matching strength-level `F_px` and `DAP-2` demands directly.

## 1. Seismic basis

* **Occupancy & Risk Category:** Building B houses the primary data hall and the Lewis and Clark County consolidated 911 emergency communications tenant (`OBD-CDDC-B Rev 4 Sec 1.4`), assigning **Risk Category III** and seismic importance factor **`I_e = 1.25`** (`SDC-02 Rev 2 Sec 2`, `ASCE/SEI 7-22 Table 1.5-2`).
* **Site Class & Ground Motion:** Boring B-204 in `GEO-2026-071 Sec 4` measured `V_s,100 = 905 ft/s`, classifying the Building B parcel as **Site Class D** under `ASCE/SEI 7-22 Chapter 20`. From the USGS ASCE 7-22 Seismic Design Web Service for latitude 46.6832, longitude -111.9756, Risk Category III, Site Class D (`SDC-02 Rev 2 Sec 3`): **`S_DS = 0.44`**, **`S_D1 = 0.24`**, `S_S = 0.49`, `S_1 = 0.13`.
* **Seismic Design Category:** Per `ASCE/SEI 7-22 Sec 11.6`, `S_DS = 0.44` gives SDC C (Table 11.6-1), whereas `S_D1 = 0.24 >= 0.20` for Risk Category III gives **SDC D** (Table 11.6-2). The more severe governs: **SDC D**.
* **Effective Seismic Weight (`W`) & Base Shear (`V`):**
  * Net roof dead load (`20 psf` over `240x180 - 60x40 - 80x20 = 39,200 sq ft`): **`{w['w_roof_kips']:.2f} kips`** (`A-101 Rev 3 Note 3`, `DAP-2 Sec 5`).
  * Phase 1 RTUs (`M-601 Rev 3`, 6 units): **`{w['w_rtu_base_kips']:.2f} kips`** (Phase 2 future RTU-7F & RTU-8F add `16.00 kips` in cases `S07–S10`).
  * Perimeter 8 in solid normal-weight precast walls (`100 psf`, deck at `+28'-0"`, parapet `+31'-0"`): tributary wall height `h_trib = 31^2 / (2 * 28) = {w['wall_trib_height_ft']:.4f} ft` (`1,716.07 plf`), giving `411.86 kips` each for S & N and `308.89 kips` each for W & E (`SDC-02 Sec 6`, `FEMA P-2192-V1 Sec 7.6.1 Step 1`).
  * Total Base Effective Weight: **`W_base = {w['W_base_kips']:.2f} kips`** (`W_future = {w['W_future_kips']:.2f} kips`).
* **Period & Response Coefficient:** `T_a = C_t h_n^x = 0.020 * 28^0.75 = {P.T_SEC:.4f} s` (`ASCE/SEI 7-22 Eq. 12.8-7`). For `R = 4.0`, `C_s = S_DS / (R / I_e) = 0.44 / (4.0 / 1.25) = {cs['cs']:.4f}` (`Eq. 12.8-2`), bounded by `C_s,max = {cs['cs_max']:.4f}` (`Eq. 12.8-3`) and `C_s,min = {cs['cs_min']:.4f}` (`Eq. 12.8-5`). Base shear **`V_base = {V_base:.2f} kips`** (`V_future = {V_future:.2f} kips`), exceeding wind (`184 kips` N-S, `138 kips` E-W in `WM-2026-09`).

## 2. Seismic force-resisting system

* **Selected System:** **Intermediate precast shear walls** (`sfrs = "intermediate_precast"`), bearing wall system (`UFC 3-301-01 Table 3-1 Row A.6`, replacing `ASCE/SEI 7-22 Table 12.2-1`).
* **Coefficients:** **`R = 4`**, **`C_d = 4`**, tabulated **`Omega_0 = 2.5`**, reduced by `0.5` to **`Omega_0 = 2.0`** for collectors/drag struts under **`UFC 3-301-01 Table 3-1 Footnote b`** and **`SDC-02 Rev 2 Sec 4`** because the bare untopped steel deck on concrete shear walls is a flexible diaphragm (`ASCE/SEI 7-22 Sec 12.3.1.1`) and `Sec 12.10.4` is not used (`SDC-02 Sec 5`).
* **Permitting Clause & Height Limit:** `UFC 3-301-01 Table 3-1 Row A.6` permits Intermediate Precast Shear Walls in **SDC D** up to structural height `h_n = 40 ft`; Building B has `h_n = 28 ft <= 40 ft` (`31 ft` to top of parapet `<= 40 ft`).
* **Detailing & Cost Efficiency:** Panels are detailed as **isolated panel piers (`JC0`, `connectors_per_joint = 0`)** anchored individually to the foundation (`BA1` on N wall; `BA2` on S, W, E walls) and tied at the top by continuous chords/collectors. This avoids the `$4,120/panel` SFRS detailing premium of Special Precast Shear Walls (`$333,720` vs `$149,850` — saving `$183,870`) and eliminates `$45,430+` in vertical joint weld connectors (`JC1`/`JC2`) while reducing base tie-down uplift on the 28-panel North wall below `BA1` capacity (`32.31 kips <= 33.00 kips`, saving another `$10,920`).

## 3. As-built geometry & conflict resolution

Every conflict in the project record was resolved as follows:

1. **Risk Category (`OBD-CDDC-B Sec 1.4` & `SDC-02 Sec 2` vs `A-101` schematic / `GEO-2019-118`):** Adopted **Risk Category III (`I_e = 1.25`)** due to the 911 dispatch tenant; schematic `A-101` cover notes showing Risk Category II are superseded (`SDC-02 Sec 2`).
2. **Geotechnical Site Class & Spectral Parameters (`GEO-2026-071` & `SDC-02 Sec 3` vs `GEO-2019-118` & `SM-2019-04`):** Adopted **Site Class D** (`V_s,100 = 905 ft/s`) and **ASCE 7-22 USGS RC III Site Class D** values (`S_DS = 0.44, S_D1 = 0.24`, SDC D). `GEO-2019-118` covers adjacent Parcel 4B under ASCE 7-16 (`Site Class C`) and `SM-2019-04` covers Building A; both are superseded/inapplicable.
3. **As-Built Wall & Opening Geometry (`RFI-041`, `ERL-2026-08`, `CDDC-SV-2026-041`, `PCS-014 Rev B`, registered `ScanB_2026-08-07_interior.ply` vs `PC-101 Rev 2` / `A-101 Rev 3`):** Point cloud registration to `CP-1..CP-4` (residuals `<= 0.0044 ft`) confirms the exact erected geometry:
   * South wall `D-3` widened to **`15'-6"` (`78.0..93.5 ft`)**; `D-4` shifted `1.5 ft` east to **`109.5..123.5 ft`**, closing pier `S-P5` between `D-4` and `D-5` to **`14'-6"` (`14.5 ft`)**.
   * North wall louver `L-2` recast (`PCS-014 Rev B`) and erected at **`16'-0"` (`154.0..170.0 ft`)** (detailed `12'-0"` at `156..168`), shortening pier `N-P3` to `82.0 ft` and `N-P4` to `70.0 ft`.
   * West wall electrical yard opening `EY-1` widened on site (`FC-018`) to **`44'-0"` (`66.0..110.0 ft`)** (detailed `40'-0"`), shortening `W-P3` to `70.0 ft`.
   * Full-height openings `D-1..D-6`, `P-1..P-4`, `EY-1` interrupt wall segments; upper-wall louvers `L-1 (12 ft)`, `L-2 (16 ft)`, `L-3 (12 ft)` (`Z = 14..24 ft`) are modeled as spandrel segments with `EI` and `G A_v` factored by `18/28` (`DAP-2 Sec 3`).
4. **Diaphragm Idealization (`PR-07` & `SDC-02 Sec 10` vs `ASCE 7-22 Sec 12.3.1.1`):** Although a bare steel deck on concrete walls qualifies as flexible under `ASCE 7-22 Sec 12.3.1.1` (retaining `Omega_0` footnote b per `SDC-02 Sec 4`), `PR-07` mandates **envelope of flexible, rigid (`10^7`), and semi-rigid** for all design forces and **semi-rigid** for deflections (`DAP-2 Sec 6.2–6.3`).
5. **Diaphragm Method (`SDC-02 Sec 5`):** Traditional `ASCE 7-22 Sec 12.10.1 & 12.10.2` governs; `Sec 12.10.3` and `Sec 12.10.4` are excluded.
6. **Wind vs Seismic (`WM-2026-09`) & Superseded Archive (`T-2026-118`, `A-101 Rev 1`):** Seismic base shear (`{V_base:.1f} kips`) governs over wind (`184 / 138 kips`); `90_archive` files are excluded (`A-101 Rev 3` with 6 Phase 1 RTUs governs).
7. **Phase 1 vs Phase 2 RTUs (`OBD-CDDC-B Sec 2.2`, `M-601 Rev 3`, `SDC-02 Sec 8`):** Phase 2 RTU-7F and RTU-8F (`+16 kips`) are included in cases `S07–S10`, not in Phase 1 construction scope.

## 4. Analysis

The analysis implements `DAP-2 Rev 1` in Python (`model.py`), verified against `DAP-2 Appendix A (VP-1)` (`k_seg = 1279.40 kip/in`, `769.20 kip/in` unjointed, exact joint shears and base moments):
* **Stage A:** Each panel is a 28-ft vertical cantilever (`Ec = 4,415.2 ksi`, `Gc = 1,839.7 ksi`, `I = 0.50 Ig`, `Av = 5/6 Ag`, `EA = Ec Ag`; spandrels factored by `18/28`). With `JC0`, each panel acts as an isolated pier tied to common segment top displacement.
* **Stage B:** 392 active `10 ft x 10 ft` 2x2-Gauss Q4 membrane elements (`RO-1` and `RO-2` removed; `X > 180 ft` removed in erection cases `S11, S12`), `D = diag(1740, 1740, G') kip/in`, 2-node bar elements (`E = 29,000 ksi`), and parallel wall segment springs.
* **Loads & Torsion:** Mass-proportional `±5%` accidental torsion (`M_t = ±0.05 B_perp F_px`) amplified by `A_x` computed from the rigid model (`A_x = 1.000` for `S01–S10, S12`; `A_x = 1.253` for `S11`). All 12 cases (`S01–S12`), including `100%/30%` orthogonal combinations (`S05, S06, S09, S10`) and `0.5x` erection stage (`S11, S12` per `ERC-07 Sec 3–4`), are evaluated across flexible, rigid, and semi-rigid idealizations.
* **Deflections & Drift:** Maximum amplified top-of-wall deflection (`C_d delta / I_e` from semi-rigid model) is **`{max_d_final:.3f} in`** in final cases (`S10`) and **`{max_d_all:.3f} in`** overall (`{max_d_case}` erection), satisfying the **`4.000 in`** limit (`SDC-02 Sec 7`, `OBD-CDDC-B Sec 3.1`). Maximum wall story drift is **`{max_w_drift:.3f} in`** (`<< 0.015 * 28 * 12 = 5.040 in`, `ASCE 7-22 Table 12.12-1`).

## 5. Diaphragm and wall forces

* **Diaphragm Forces (`ASCE 7-22 Sec 12.10.1.1`):** `F_px / w_px = C_s = {cs['fpx_coeff']:.4f}` (between `0.2 S_DS I_e = 0.1100` and `0.4 S_DS I_e = 0.2200`).
  * Base X (E-W): `w_px = {cases['S01']['wpx']:.2f} kips`, `F_px = {cases['S01']['Fpx']:.2f} kips`, `w_px = {cases['S01']['Fpx']*1000/P.LY_FT:.1f} plf` (`180 ft` span).
  * Base Y (N-S): `w_px = {cases['S03']['wpx']:.2f} kips`, `F_px = {cases['S03']['Fpx']:.2f} kips`, `w_px = {cases['S03']['Fpx']*1000/P.LX_FT:.1f} plf` (`240 ft` span).
  * Future X/Y (`S07/S08`): `F_px = {cases['S07']['Fpx']:.2f} kips` (`X`) and `{cases['S08']['Fpx']:.2f} kips` (`Y`).
* **Deck Attachment Zones (1.5" Type B 20 ga bare deck, `BDS-2026 Table 4`, `phi = 0.60`):**
  * `Z1 = P5` (`928.9 / 1101 plf`, 84.4%)
  * `Z2, Z4, Z5, Z8, Z9, Z11, Z12 = P4` (`533.5–749.0 / 852 plf`, 62.6–87.9%)
  * `Z3, Z6, Z10 = P3` (`369.1–587.1 / 663 plf`, 55.7–88.5%)
  * `Z7 = P2` (`325.7 / 474 plf`, 68.7%)
* **Chords, Collectors & Drag Struts (`SDC-02 Sec 5`, `ASCE 7-22 Sec 12.10.2.1`):** Continuous `C2 (L6x4x1/2)` on `CH-S` & `CH-N` (`55.74 kips <= 104.30 kips` compression at `Lb=6 ft`, `153.90 kips` tension); `C1 (L4x4x3/8)` on `CH-W`, `CH-E`, all 8 `DR-*` drag struts, and all 8 `OP-*` opening chords (`<= 47.54 kips` chord / `<= 17.73 kips` FEA amplified drag `<= 59.10 kips` compression at `Lb=6 ft`, `92.66 kips` tension).
* **Governing Wall Line Forces (`F_x` envelope):** S = `{max(cases[c]['wall_forces_env']['S'] for c in cases):.1f} kips`, N = `{max(cases[c]['wall_forces_env']['N'] for c in cases):.1f} kips`, W = `{max(cases[c]['wall_forces_env']['W'] for c in cases):.1f} kips`, E = `{max(cases[c]['wall_forces_env']['E'] for c in cases):.1f} kips`.

## 6. Wall anchorage and the parapet cantilever

* **Parapet Lever Action (`SDC-02 Sec 6`, `FEMA P-2192-V1 Sec 7.6.1 Step 1`):** Panels span `28 ft` vertically and cantilever `3 ft` above the deck (`H_tot = 31 ft`). Total tributary height is `31^2 / (2*28) = {w['wall_trib_height_ft']:.4f} ft` (`1,716.07 plf`), comprising `1,400.00 plf` from below-deck wall and **`{w['parapet_transfer_plf']:.2f} plf`** parapet transfer from the 3 ft cantilever above the deck.
* **Out-of-Plane Wall Anchorage (`ASCE 7-22 Sec 12.11.2.1`, `UFC 3-301-01 Fig 3-1`):** Flexible diaphragm spans are `L_f = 240 ft` (S/N walls) and `180 ft` (W/E walls), both yielding **`k_a = min(1 + L_f/100, 2.0) = 2.0`**. Design anchorage force: `F_p = 0.4 * 0.44 * 2.0 * 1.25 * 1,716.07 = {fp_plf:.2f} plf`.
* **Selected Anchors (`RPC-CAT-2026 Sec 7`, `phi = 0.75`):** **`WA1`** (`phi T_n = 7.05 kips`) at **`8'-0" o.c.`** on S and N walls (demand `6.04 kips <= 7.05 kips`, 85.7%) and **`6'-0" o.c.`** on W and E walls matching the `6'-0"` open-web joist seat spacing (`S-201 Note 4`, demand `4.53 kips <= 7.05 kips`, 64.3%).
* **Subdiaphragms (`ASCE 7-22 Sec 12.11.2.2.1`):** Continuous ties on interior column/girder lines (`X = 40..200`, `Y = 30..150`) define subdiaphragms `40 ft x 30 ft` (`L/d = 1.33 <= 2.5`, `v_sub = 503.4 plf <= 663 plf`) on S/N walls and `30 ft x 30 ft` (`L/d = 1.00 <= 2.5`, `v_sub = 377.5 plf <= 852 plf`) on W/E walls, clearing `RO-1` and `RO-2`.

## 7. Governing constraint per wall line

| Wall Line | Governing Check | Demand | Capacity (`LRFD`) | Utilization |
|---|---|---|---|---|
| **South (S)** | Wall anchorage (`WA1 @ 8 ft`) | `6.04 kips/anchor` (`755.1 plf`) | `7.05 kips` (`phi=0.75`) | **85.7%** (Base tie-down `BA2` = {td_max['S'][0]:.2f}/66.0 kips = {100*td_max['S'][0]/66:.1f}% at `{td_max['S'][1]}`) |
| **North (N)** | Panel base tie-down (`BA1`) | `{td_max['N'][0]:.2f} kips` (`{td_max['N'][1]}`) | `33.00 kips` (`phi=0.75`) | **97.9%** (Wall anchorage `WA1 @ 8 ft` = 85.7%) |
| **West (W)** | Panel base tie-down (`BA2`) | `{td_max['W'][0]:.2f} kips` (`{td_max['W'][1]}`) | `66.00 kips` (`phi=0.75`) | **71.2%** (Wall anchorage `WA1 @ 6 ft` = 64.3%) |
| **East (E)** | Wall anchorage (`WA1 @ 6 ft`) | `4.53 kips/anchor` (`755.1 plf`) | `7.05 kips` (`phi=0.75`) | **64.3%** (Base tie-down `BA2` = {td_max['E'][0]:.2f}/66.0 kips = {100*td_max['E'][0]/66:.1f}% at `{td_max['E'][1]}`) |

## 8. Cost

Total installed lateral-scope cost on `PROC-114 Rev 2` unit rates and quantity basis is **`${cost['total']:,.2f}`**, which is **`${P.CAPITAL_CAP_USD - cost['total']:,.2f}` ({100*(P.CAPITAL_CAP_USD - cost['total'])/P.CAPITAL_CAP_USD:.1f}%) below the `$395,000.00` capital cap** (`OBD-CDDC-B Sec 5.6`, `SDC-02 Sec 11`):

* Deck attachment (`39,200 sq ft` net across `Z1–Z12`): **`${cost['deck']:,.2f}`**
* Chords, collectors & drag struts (`2,080 lin ft`): **`${cost['collectors']:,.2f}`**
* Panel-to-panel joint connectors (`JC0`, isolated piers): **`$0.00`**
* Panel base tie-downs (`28 x BA1` on N + `53 x BA2` on S/W/E = `81 panels`): **`${cost['base_anchors']:,.2f}`**
* Wall-to-diaphragm anchors (`60 x WA1` on S/N @ 8 ft + `60 x WA1` on W/E @ 6 ft): **`${cost['wall_anchors']:,.2f}`**
* SFRS detailing premium (`intermediate_precast`, `81 x $1,850`): **`${cost['sfrs_premium']:,.2f}`**

## 9. Alternatives rejected

1. **Ordinary precast shear walls (`ordinary_precast`, `R = 3`):** Prohibited (`NP`) in SDC D under `UFC 3-301-01 Table 3-1 Row A.7`.
2. **Special precast shear walls (`special_precast`, `R = 5`, `JC3`):** SFRS detailing premium alone is `$333,720` (`81 x $4,120`) plus `JC3` (`$1,240/ea`), driving total cost above the `$395,000` capital cap.
3. **Jointed wall panels (`JC1` or `JC2`) vs isolated piers (`JC0`):** Adding even 1 `JC1` per joint adds `$22,715+` in connectors and increases panel coupling/stiffness demand on `N-P1`, forcing `BA2` on all 28 North panels (`+$10,920`) for a `$33,635+` cost penalty with no strength benefit.
4. **Uniform `P4` or `P5` deck fastening:** Uniform `P4` fails shear in `Z1` (`859.7 > 852 plf`) and costs more than zoned `P2/P3/P4/P5`; uniform `P5` adds `$21,180` over the zoned solution.
5. **Alternative `ASCE 7-22 Sec 12.10.3 / 12.10.4` or Flexible-Only Analysis:** Excluded by `SDC-02 Sec 5` and Peer Review Comment `PR-07` (`SDC-02 Sec 10`).
"""

    os.makedirs(OUT_DIR, exist_ok=True)
    out_path = os.path.join(OUT_DIR, "design_basis.md")
    with open(out_path, "w") as f:
        f.write(md)
    print("Wrote", out_path)


if __name__ == "__main__":
    main()
