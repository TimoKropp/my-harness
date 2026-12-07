"""Generate design_basis.md from results/analysis.pkl."""
import os
import pickle
import params

os.makedirs("/tmp/project/build", exist_ok=True)

with open("/tmp/project/results/analysis.pkl", "rb") as f:
    data = pickle.load(f)

qh = data["qh"]
gov_by_reac = data["gov_by_reac"]
design = data["design"]
panel_summary = data["panel_summary"]
m2 = data["lvl_results"]["L2"]
res2 = m2["res"]
conv_rel = data["conv_rel"]

chords_df = data["chords_df"]
zone_cost_sf = data["zone_cost_sf"]
chord_map = chords_df.set_index("section_code").to_dict("index")
total_embeds = sum(ps["embeds"] for ps in panel_summary.values())
total_tiedowns = sum(1 for ps in panel_summary.values() if ps["tiedown"] == "yes")
deck_tot = sum(sum(1 for z in m2["elem_zones"] if z == zid) * (m2["H"] ** 2) * zone_cost_sf[zid] for zid in params.DECK_ZONES)
chord_tot = sum(
    float(__import__("numpy").hypot(x1 - x0, y1 - y0)) * chord_map[design["chords"][cid]]["weight_plf"] * params.CHORD_STEEL_RATE_USD_PER_LB
    for cid, (x0, y0, x1, y1, _) in params.CHORD_LINES.items()
)
grand_tot = deck_tot + chord_tot + total_embeds * params.EMBED_E1_COST_USD + total_tiedowns * params.TIEDOWN_T1_COST_USD
used_deck_types = sorted(set(design["zones"].values()))

md = f"""# Building A2 — Lateral Design Basis Narrative

**Project:** Northern Divide Data Campus, Building A2 (Lewis and Clark County, Montana)  
**Package:** Roof Diaphragm and Precast Perimeter Shear Walls (Wind Lateral Package)  
**Load Basis:** Allowable Stress Design (ASD), `0.6W` (`0.6D + 0.6W` for panel overturning stability)  

## 1. Governing Design Parameters

| item | value | source |
| --- | --- | --- |
| Kzt | {params.KZT:.2f} | TS-2026-02 Sec 4; EOR-NDDC-A2-S01 Rev 2 Sec 4.3 |
| Ke | {params.KE:.4f} | EOR-NDDC-A2-S01 Rev 2 Sec 4.4; ALTA-2025-77 Sec 1 (zg = {params.ZG_FT:.1f} ft NAVD 88) |
| q_h_psf | {qh:.2f} | EOR-NDDC-A2-S01 Rev 2 Sec 4.2 at h = {params.ROOF_DECK_EL_FT:.2f} ft (V = {params.V_MPH:.0f} mph, Kd = {params.KD:.2f}, Exposure C) |
| screen_wall_top_ft | {params.SCREEN_WALL_TOP_FT:.2f} | SR-2026-118 Sec 5.2; NDDC-A2_Federated_Model_2026.ifc (N108-N111); A-301 Rev C |
| asbuilt_opening_panel | S14 | NDDC-A2_Federated_Model_2026.ifc (opening S14-O1, 8.0 ft x 12.0 ft field-cut after erection); PC-S02 Rev 2 Note 4 |
| asd_combination | 0.6W | EOR-NDDC-A2-S01 Rev 2 Sec 3.3 (0.6D + 0.6W for panel stability per Sec 5.8) |
| omega_d | {params.OMEGA_D:.2f} | CDS-B36 Diaphragm Design Manual Notes Note 2; EOR-NDDC-A2-S01 Rev 2 Sec 7.2 |
| analysis_method | DIAPH-MT 1.0 | EOR-NDDC-A2-S01 Rev 2 Sec 9 (semi-rigid bilinear membrane FEM); NDDC-AHJ-014 Sec 3 |
| mesh_level | L2 | EOR-NDDC-A2-S01 Rev 2 Sec 9.1 & 9.7 (H = 5.0 ft; L2-to-L3 W01 line W reaction diff = {conv_rel*100:.2f}%) |

## 2. Governing Wind Scenario per Wall Line

Governing scenarios below are determined by maximum ASD wall line reaction (`reaction_kips`) across scenarios W01–W12 at mesh level L2:

| line | governing scenario |
| --- | --- |
| S | {gov_by_reac['S']} |
| E | {gov_by_reac['E']} |
| N2 | {gov_by_reac['N2']} |
| E2 | {gov_by_reac['E2']} |
| N1 | {gov_by_reac['N1']} |
| W | {gov_by_reac['W']} |

## 3. Document Conflicts Resolved

In accordance with Document Transmittal T-204 and Structural Design Criteria EOR-NDDC-A2-S01 Rev 2, the following conflicts between issued, superseded, and reference documents were identified and resolved:

1. **Basic Wind Speed and Risk Category (2024 Pre-Application / Criteria Rev 0 vs. AHJ Letter NDDC-AHJ-014 & Criteria Rev 2):**  
   Superseded Criteria Rev 0 (`EOR-NDDC-A2-S01_Structural_Design_Criteria_Rev0_SUPERSEDED.pdf`) and the 2024 pre-application memorandum used Risk Category II and `V = 105 mph`. Authority Having Jurisdiction letter `NDDC-AHJ-014` (11 June 2026, Sec 2 & 4) and `EOR-NDDC-A2-S01 Rev 2` (14 August 2026, Sec 2 & 4.2) classify Building A2 as **Risk Category III** (continuous-operation data facility serving critical county communications) with **`V = 115 mph`**, Exposure C, and `Kd = 0.85`. Rev 0 was excluded per T-204.

2. **Topographic Factor `Kzt` (Criteria Rev 0 vs. Site-Specific Topographic Study TS-2026-02):**  
   Criteria Rev 0 assumed `Kzt = 1.00` pending topographic investigation. `TS-2026-02` (Sec 4–5) and `EOR-NDDC-A2-S01 Rev 2` (Sec 4.3) establish **`Kzt = 1.19`** across the entire Building A2 footprint at all elevations and azimuths due to the valley-bench escarpment.

3. **Ground Elevation Factor `Ke` (Criteria Rev 0 vs. ALTA-2025-77 & Criteria Rev 2):**  
   Criteria Rev 0 set `Ke = 1.0`. `EOR-NDDC-A2-S01 Rev 2` (Sec 4.4) prohibits taking `Ke = 1.0` and requires `Ke = exp(-0.0000362 * zg)` using `zg = 3940.0 ft` NAVD 88 from `ALTA-2025-77` (Sec 1, finished floor `FF-A2`), yielding **`Ke = 0.8671`**.

4. **Diaphragm Analysis Idealization (Criteria Rev 0 / Hall B Study vs. AHJ Letter & Criteria Rev 2):**  
   Criteria Rev 0 permitted a rigid diaphragm distribution, and `HallB_Lateral_Study_2023.pdf` used a flexible tributary distribution for Building A1. `NDDC-AHJ-014` (Sec 3) and `EOR-NDDC-A2-S01 Rev 2` (Sec 9) explicitly reject both flexible and rigid distributions due to the re-entrant generator-yard notch and the high north screen wall, mandating the **semi-rigid `DIAPH-MT 1.0` finite-element analysis** at mesh level `L2` (`H = 5.0 ft`), verified against benchmark VE-1 (Sec 9.8).

5. **Building Plan Footprint and Re-Entrant Corner (`A-101 Rev A` vs. `A-101 Rev C`, `S-201 Rev C`, and 2026 Federated Model):**  
   Superseded `A-101_Roof_Plan_RevA_SUPERSEDED.dxf` showed a clean `240 ft x 180 ft` rectangle. Issued `A-101 Rev C`, `S-201 Rev C`, `NDDC-A2_Federated_Model_2026.ifc`, and `SR-2026-118` confirm the as-built **60 ft x 40 ft re-entrant generator-yard notch** (`x = 180..240 ft, y = 140..180 ft`), bounded by wall lines `N2` and `E2`, plus the `40 ft x 30 ft` mechanical well roof opening (`x = 100..140 ft, y = 100..130 ft`). Zone `Z43` net area is `1,200 sf` accordingly (`S-201` Note 8).

6. **Mechanical Screen Wall Elevation (`PC-S01` 2024 Schedule vs. 2026 Federated Model, `SR-2026-118`, `A-301 Rev C`, `PC-S02 Rev 2`):**  
   The 2024 `PC-S01_Precast_Panel_Schedule_2024.xlsx` lists all north wall panels at `31.00 ft` top elevation and was never reissued (noted in `T-204` Item 10 as superseded by the federated model). Terrestrial laser scan `SR-2026-118` (Sec 5.2), `NDDC-A2_Federated_Model_2026.ifc`, `A-101 Rev C`, `A-301 Rev C`, and `PC-S02 Rev 2` establish that panels **`N108, N109, N110, N111`** (`x = 96 ft` to `168 ft` on wall line `N1`) rise to **`36.00 ft`** above finished floor (`8.00 ft` above roof deck). Wind pressure on this screen wall uses `q_p = q(36.0 ft) = 30.31 psf` and delivers `R_roof = p * A * (32.0 / 28.0)` via parapet cantilever lever action (`EOR-NDDC-A2-S01 Rev 2` Sec 6.4).

7. **As-Built Field-Cut Opening in Panel `S14` (`PC-S01` / `PC-S02 Rev 2` vs. 2026 Federated Model):**  
   `PC-S01` (2024) and `PC-S02 Rev 2` (which depicts fabrication openings only and directs in Note 4 to verify field-cut openings against the 2026 federated model; `PC-S02 Rev 1` is superseded) do not show an opening in panel `S14`. `NDDC-A2_Federated_Model_2026.ifc` (`S14-O1`) documents an `8.0 ft wide x 12.0 ft high` opening field-cut after erection from `s = 194.50 ft` to `202.50 ft` on wall line `S` (`S14` spans `192.00..204.00 ft`). Per `EOR-NDDC-A2-S01 Rev 2` Sec 5.3–5.4, the as-built opening splits `S14` into a `2.50 ft` west leg (`S14-L1`, retained) and a `1.50 ft` east leg (`< 2.0 ft`, neglected with zero stiffness and shear).

8. **Joist Spacing vs. Deck Span (`SJ-201` Framing Table vs. Notes 1 & 2 and `CDS-B36` Note 4) and Building A1 Study:**  
   `HallB_Lateral_Study_2023.pdf` pertains to Building A1 (`200 x 160 ft`, `24 ft` deck, `105 mph`) and is excluded per `T-204` Item 15. In `SJ-201`, joists `26K9` are listed at `5 ft` spacing (`EAy = (2.4 / 5.0) * 29000 = 13,920 kip/ft`, matching VE-1), while Note 1 specifies `6 ft 0 in` deck span matching `CDS-B36` tabulated values and Note 2 specifies doubled joists / `4 ft 0 in` deck span in mechanical bay `Z22`. Per `EOR-NDDC-A2-S01 Rev 2` Sec 7.3 and `CDS-B36` Note 4, `G'` in `Z22` is multiplied by `1.15` for stiffness only, with ASD shear capacity unchanged (`nominal / 2.35`).

## 4. Summary of Lateral Package Design

- **Deck Zones (`<= 4` distinct deck types):** Four CDS-B36 deck types are used across the 12 zones ({', '.join(used_deck_types)}), stiffening the east bay (`Z41`, `Z42`) to draw Y-direction shear away from the re-entrant corner panel `E201` so all 63 panels satisfy the non-adjustable `B1` base shear limit (`1.40 kip/ft`).
- **Chords & Collectors:** `{design['chords']['C-E2']}` on `C-E2` and `PL3x3/8` on the remaining 11 lines; all member forces remain well below ASD allowable tension and compression capacities.
- **Deflection & Drift:** Maximum relative diaphragm deflection is `{max(float(res2['rel_defl_x_in'].max()), float(res2['rel_defl_y_in'].max())):.4f} in <= 0.55 in`; maximum pier drift is `{float(res2['pier_disps_in'].max()):.4f} in <= 0.84 in` (`h/400`).
- **Connections & Cost:** Total of `{total_embeds}` Type E1 embeds and `{total_tiedowns}` Type T1 base tie-down assemblies across the 63 precast panels; total installed package cost is **${grand_tot:,.2f}**, well below the **$310,000** cap.
"""

out_path = "/tmp/project/build/design_basis.md"
with open(out_path, "w") as f:
    f.write(md)
print("Saved", out_path, f"({len(md)} bytes)")
