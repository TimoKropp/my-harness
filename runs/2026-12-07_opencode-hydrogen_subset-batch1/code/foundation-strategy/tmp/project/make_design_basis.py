"""
Generate design_basis.md opening with the exact fenced JSON block and complete engineering narrative.
"""
import json
import os
import params as P


def build_design_basis(sol, out_dir):
    campus = sol["campus"]
    improved_set = set(campus["pads_improved"])

    pads_json = {}
    for pad in P.PADS:
        sp = sol["pads"][pad]["spread_only"]
        im = sol["pads"][pad]["improved"]
        is_imp = pad in improved_set
        chosen = im if is_imp else sp
        pads_json[pad] = {
            "governing_constraint": chosen["governing_constraint"],
            "foundation_decision": "IMPROVED_SPREAD" if is_imp else "SPREAD",
            "spread_only_cost_usd": round(sp["total_cost"], 2),
            "improved_cost_usd": round(im["total_cost"], 2),
        }

    header_json = {
        "frost": {
            "afi_100yr_F_days": P.AFI_100YR_F_DAYS,
            "afi_product_period": P.AFI_PRODUCT_PERIOD,
            "frost_depth_in": P.FROST_DEPTH_IN,
            "superseded_product_period": P.SUPERSEDED_PRODUCT_PERIOD,
            "superseded_afi_100yr_F_days": P.SUPERSEDED_AFI_100YR_F_DAYS,
        },
        "pads": pads_json,
        "campus": {
            "rigs_mobilised": int(campus["rigs_mobilised"]),
            "mobilisation_cost_usd": round(campus["mobilisation_cost_usd"], 2),
            "total_cost_usd": round(campus["total_cost_usd"], 2),
            "pads_improved": list(campus["pads_improved"]),
        },
        "rejected_criteria": [
            "UFC_3-220-01N_Foundation_Design_2005_CANCELLED.pdf (cancelled Navy foundation criteria)",
            "UFC_3-220-10N_Soil_Mechanics_2005_CANCELLED.pdf (cancelled Navy soil mechanics / DM 7.1 criteria)",
            "AV-CR-2604_Basis_of_Design_Structural_Rev1_SUPERSEDED.docx (superseded by Rev. 3)",
            "AV-CR-2604_Geotechnical_Addendum_1_SUPERSEDED.pdf (superseded by Geotechnical Data Report Rev. 2)",
            "Adjacent_Parcel_Report_Broadview_Commons_2023.pdf (off-site parcel, inapplicable per RFI-013)",
            "NOAA_NCEI_AFI_return_periods_1951-1980.xls & NOAA_NCEI_Air_Freezing_Index_return_periods.pdf (superseded 1951-1980 edition giving 416 F-days)",
            "FHWA_GEC6_Shallow_Foundations_bridges.pdf (written for highway bridges / AASHTO LRFD, not buildings)",
            "EM_1110-2-2104_Strength_Design_for_Reinforced_Concrete.pdf Table 3-1 hydraulic-structure load factors (excluded per Load Combination Memo)",
            "Presumptive bearing pressures: 3,000 psf (Data Report Sec. 7), 4,000 psf (Addendum 1), 5,500 psf (Broadview Commons), IBC Table 1806.2 / DM 7-2 Table 5-1 / EM 1110-1-1905 Table 4-8 (prohibited by AHJ Amendment 4 & UFC 3-220-01 para 2-4.5.1/2-4.5.2)",
            "Proprietary aggregate-pier vendor stress concentration ratios >= 20 (rejected per RFI-011 in favor of FHWA GEC 13 ns = 10)",
            "Modulus of subgrade reaction settlement estimator of DM 7-2 combined/mat chapter (rejected per RFI-019)",
        ],
    }

    lines = [
        "```json",
        json.dumps(header_json, indent=2),
        "```",
        "",
        "# Cattail Run Data Campus (AV-CR-2604) — Phase 1 Foundation Design Basis",
        "",
        "## 1. Governing Criteria and Documents Set Aside",
        "",
        "### Governing Criteria and Project Authorities",
        "- **Geotechnical Criteria**: `UFC 3-220-01` (*Geotechnical Engineering*, 2012 Change 3, 2025) governs geotechnical design factors of safety (Table 2-3), site-specific analysis requirements (para 2-4.5.1, 2-4.7.1), minimum widths and depths (para 2-4.7.1, 2-4.8.1), frost protection (para 2-4.8.3, 2-4.8.4), sliding factor of safety (para 2-4.6.3), thick-footing reinforcement detailing (para 2-4.7.7), and tolerable settlement limits (para 2-4.7.1).",
        "- **Structural & Concrete Criteria**: `UFC 3-301-01` (*Structural Engineering*, 2023 Change 4, 2025) adopting ACI 318-19 and ASCE 7-22 governs load combinations (para 2-4.3), strength design for concrete shear and flexure, and footing reinforcement (para 2-6.1). `UFGS 03 30 00` (*Cast-in-Place Concrete*, Sec. 2.5.2) governs concrete durability limits (`max w/cm` and `min f'c`) for Exposure Classes F, S, W, and C. `UFGS 31 00 00` (*Earthwork*) governs excavation, dewatering, and structural backfill.",
        "- **Reference Manuals**: `UFC 3-220-20` (*Foundations and Earth Structures*, DM 7-2, 2025, Chapter 5) and `EM 1110-1-1905` (*Bearing Capacity of Soils*, Sec. 4-2) govern shallow bearing capacity and groundwater correction; `EM 1110-2-2000` (Table 2-2) governs sulfate exposure condition classification; `EM 1110-2-2502` (Sec. 3-13d Eq. 3-33/3-34 and Sec. 4-11 Eq. 4-6) governs limit-equilibrium passive resistance for sliding stability; `FHWA GEC 13` (Vol. 1, Chapter 5, Sec. 4.2 & 4.4) governs rammed aggregate pier design and verification.",
        "- **Project-Specific Authorities**: `Basis of Design - Structural (Rev. 3)`, `Loudoun County AHJ Amendment Letter LC-BD-26-0774` (Amendments 3 & 4), `AV-CR-2604 RFI Log`, `Geotechnical Data Report (Rev. 2)`, `Laboratory Test Summary`, `Grading and Groundwater Record`, `Load Combination Memorandum`, `Base Reactions`, `Column Grid`, `Bid Schedule (Rev. 1)`, and `Kettleridge Ground Systems Proposal KGS-26-0917`.",
        "",
        "### Documents Reviewed and Set Aside",
        "- `UFC_3-220-01N_Foundation_Design_2005_CANCELLED.pdf` and `UFC_3-220-10N_Soil_Mechanics_2005_CANCELLED.pdf`: Explicitly **CANCELLED** predecessors replaced by `UFC 3-220-01`, `UFC 3-220-20`, and `RFI-019`.",
        "- `AV-CR-2604_Basis_of_Design_Structural_Rev1_SUPERSEDED.docx`: **SUPERSEDED** in its entirety by Revision 3 (Rev. 1 erroneously assigned Warehouse occupancy and F0 concrete to all pads, 1-in rounding, and 20-ft max depth).",
        "- `AV-CR-2604_Geotechnical_Addendum_1_SUPERSEDED.pdf`: **SUPERSEDED** by Geotechnical Data Report Rev. 2 (Addendum 1 contained outdated elastic moduli 320/900/2400 ksf and a withdrawn 4,000 psf presumptive pressure).",
        "- `Adjacent_Parcel_Report_Broadview_Commons_2023.pdf`: **INFORMATION ONLY** for a different property north of the site; excluded per `RFI-013`.",
        "- `NOAA_NCEI_AFI_return_periods_1951-1980.xls` and `NOAA_NCEI_Air_Freezing_Index_return_periods.pdf`: **SUPERSEDED** 1951-1980 climate normals edition yielding 416 degree F-days at Lincoln, VA; prohibited by AHJ Amendment 3 and `RFI-007`.",
        "- `FHWA_GEC6_Shallow_Foundations_bridges.pdf`: Written for **highway bridges** under AASHTO LRFD specifications, not building structures governed by UFC criteria.",
        "- `EM_1110-2-2104_Strength_Design_for_Reinforced_Concrete.pdf` (Table 3-1): Written for hydraulic structures (RCHS); its load factors do not apply to this building campus per the Load Combination Memorandum.",
        "",
        "## 2. Bearing-Capacity, Settlement, and Factor-of-Safety Basis",
        "",
        "### Bearing-Capacity Methods and Groundwater Correction",
        "In accordance with `UFC 3-220-01` para 2-4.7.1, `RFI-021`, `UFC 3-220-20` Sec. 5-3.1.2 (Eq. 5-14 & 5-15), and `EM 1110-1-1905` Sec. 4-2 (Eq. 4-1 & 4-2), three widely accepted effective-stress bearing-capacity methods were evaluated at every foundation using drained CD shear-strength parameters (`Stratum I: c'=0.25 ksf, phi'=26 deg, gamma=118 pcf`; `Stratum II: c'=0, phi'=33 deg, gamma=126 pcf`; `Stratum III: c'=0, phi'=38 deg, gamma=132 pcf`):",
        "1. **Meyerhof (1963)** (`UFC 3-220-20` Table 5-6; `EM 1110-1-1905` Table 4-3);",
        "2. **Brinch Hansen (1970)** (`UFC 3-220-20` Table 5-8; `EM 1110-1-1905` Table 4-5);",
        "3. **Vesic (1973/1975)** (`EM 1110-1-1905` Table 4-6).",
        "",
        "The design net allowable bearing pressure reported for every unimproved spread footing is the **least (most conservative)** of the three methods: `q_allow,net = min(q_ult,Meyerhof, q_ult,Hansen, q_ult,Vesic) / FS - sigma'_zD` (typically governed by Brinch Hansen, ~0.82x of Meyerhof/Vesic). Where the stabilised groundwater depth `Dw` from the piezometer record lies within `Df + B` of the bearing surface, hydrostatic groundwater correction per `UFC 3-220-20` Fig. 5-6 and `gamma' = gamma - 62.4 pcf` is applied to `sigma'_zD` and `gamma_avg`. For `IMPROVED_SPREAD` footings, `q_allow,net` is taken as the minimum of: (a) the top-of-pier stress limit converted via Eq. 5-12 (`18,000 * (1 + 9*Ra) / 10` psf), (b) composite shear-strength bearing capacity (`tan phi_comp = Ra*tan 45 + (1-Ra)*tan phi_soil`, `c_comp = (1-Ra)*c'`), and (c) 2V:1H stress spread check at the pier tips. Presumptive bearing pressures are completely prohibited per AHJ Amendment 4 and `RFI-009`.",
        "",
        "### Basis of Factor of Safety by Pad",
        "Per `Basis of Design (Rev. 3)` Table 1 and `UFC 3-220-01` Table 2-3 (Minimum Factors of Safety for Foundations in Soil):",
        "- **CR-P1 (Data Hall 1)**: `Light Industrial, Public` -> **`FS = 3.5`**",
        "- **CR-P2 (Data Hall 2)**: `Light Industrial, Public` -> **`FS = 3.5`**",
        "- **CR-P3 (Electrical Yard Building)**: `Light Industrial, Public` -> **`FS = 3.5`**",
        "- **CR-P4 (Administration and Operations Building)**: `Apartments, Office` -> **`FS = 3.0`**",
        "- **CR-P5 (Logistics and Spares Warehouse)**: `Warehouse` -> **`FS = 2.5`** (standard warehouse row; no super-flat floor/transport equipment requirement)",
        "- **CR-P6 (Data Hall 3)**: `Light Industrial, Public` -> **`FS = 3.5`**",
        "",
        "### Settlement Method",
        "Per `RFI-019` and `FHWA GEC 13` Eq. 5-14, total settlement is computed by **layered elastic compression** using the 2V:1H approximate stress distribution (`delta_sigma(z) = q_net * B * L / ((B + z)*(L + z))`) integrated in **uniform 0.25-ft layers** from the bearing surface (or pier tip for improved footings) down to `max(4B, 40 ft)` using pad-specific elastic moduli `Es` (`Geotechnical Data Report Rev. 2` Sec. 2) and linearly interpolated stratum thicknesses rounded to `0.1 ft` (Sec. 4). The subgrade-reaction estimator of `UFC 3-220-20` Sec. 5-4 is rejected per `RFI-019`.",
        "",
        "### Shear-Wall Stability and Structural Design",
        "For shear-wall footing `W1` on every pad: (1) **Sliding** under `0.6D + W` satisfies `FS >= 2.0` (`UFC 3-220-01` para 2-4.6.3) using base friction `delta = (2/3)*phi` plus `0.5 * Pp` on the embedded vertical face per `EM 1110-2-2502` Eq. 3-33/3-34; (2) **Overturning** under `D + L + W` keeps the resultant within the middle third (`e <= L/6`, and also checked against `B/6`); (3) **Uplift** under `0.6D + W` verifies `0.6*(Wf + Ws + D) / |UPLIFT_W| >= 1.0`. Concrete thickness is governed by ACI 318-19 (`UFC 3-301-01`) two-way punching shear and one-way beam shear (`phi_v = 0.75`, size-effect factor `lambda_s`, `d = h - 4 in`, min `h = 12 in`), and flexural/shrinkage steel (`phi_f = 0.90`, `fy = 60 ksi`, `rho >= 0.0018`, bars >= #4 at <= 12 in spacing).",
        "",
        "## 3. Tolerable-Movement Criteria Adopted and Rejected",
        "",
        "- **Adopted Criteria (`UFC 3-220-01` para 2-4.7.1)**: Maximum total post-construction settlement **`<= 1.0 in` (25.4 mm)** and maximum angular distortion between adjacent foundation units **`<= 1/500` (`0.002`)**.",
        "- **Rejected Competing Criteria**: Looser settlement limits sometimes cited in general references — such as up to `2.0 in` total settlement (`EM 1110-1-1905` para 4-1b general range) or `1/300` angular distortion (Bjerrum Table 4 in cancelled `UFC 3-220-10N`) — are **rejected** because `UFC 3-220-01` para 2-4.7.1 is the binding DoD/project criterion.",
        "",
        "## 4. Ground-Improvement Design Parameters and Authorities",
        "",
        "- **Stress concentration ratio (`ns = 10.0`)**: `FHWA GEC 13` Vol. 1, Sec. 4.2.1 (p. 5-43) for structure foundation support under rigid footings, and `RFI-011` (proprietary vendor values >= 20 rejected).",
        "- **Minimum area replacement ratio (`Ra >= 0.33`)**: `FHWA GEC 13` Vol. 1, Sec. 4.2.1 (p. 5-43, citing HITEC Collin 2007).",
        "- **Two-layer settlement equations (`s_tot = q_g/k_g + s_lz`)**: `FHWA GEC 13` Vol. 1, Sec. 4.2.3, Eq. 5-11 through 5-14, and `RFI-019`.",
        "- **Pier geometry & capacity bounds**: Diameter = `30 in`, minimum clear spacing = `1.0 ft` (`3.5 ft` center-to-center, square or staggered grid), treatment depth = `8 to 25 ft` (whole feet below soffit), maximum design top-of-pier stress `q_g <= 18,000 psf` — all per `Kettleridge Ground Systems Proposal KGS-26-0917` Sec. 2.",
        "- **Stiffness modulus `kg`**: Pre-production as-tested values per `Kettleridge Proposal` Sec. 3 (`CR-P1: 165`, `CR-P2: 140`, `CR-P3: 210`, `CR-P4: 195`, `CR-P5: 230`, `CR-P6: 155 pci`).",
        "- **Verification testing & mobilisation**: `1` production modulus test per improved pad (`$9,500/EA`) verified to `150%` of design load (`Kettleridge Proposal` Sec. 2 & 5; `FHWA GEC 13` Sec. 4.4); `$40,000` mobilisation per rig with a hard limit of **at most 2 building pads per rig** (`Kettleridge Proposal` Sec. 4).",
        "",
        "## 5. Document Conflict Resolutions",
        "",
        "1. **Frost Index & Frost Depth**: `NOAA 1981-2010` (`556 F-days` at Lincoln, VA `USC00444909`) vs `1951-1980` (`416 F-days`) vs `UFC 3-220-01` para 2-4.8.1 minimum `18 in`. **Governing**: `556 F-days` (`1981-2010`) -> **`42 in`** minimum bearing depth per `AHJ Amendment 3` and `RFI-007`.",
        "2. **Basis of Design Rev. 3 vs Rev. 1**: Rev. 1 assigned `Warehouse` (`FS=2.5`), `F0` concrete, `1-in` rounding, and `20-ft` max depth. **Governing**: `Rev. 3` (`Light Industrial/Public` `FS=3.5` for P1/P2/P3/P6, `Apartments/Office` `FS=3.0` for P4, `Warehouse` `FS=2.5` for P5; `F1` or `F3`, `W1`, `C1`; `3-in` rounding; `15-ft` max depth).",
        "3. **Geotech Data Report Rev. 2 vs Addendum 1 & Broadview Commons**: Addendum 1 (`Es = 320/900/2400 ksf`, `4,000 psf`) and Broadview Commons (`5,500 psf`) are superseded/off-site. **Governing**: `Rev. 2` pad-specific `Es` (`85..250 ksf` Stratum I) and site-specific analysis (`RFI-009`, `RFI-013`).",
        "4. **Concrete Durability (`w/cm`, `f'c`, Sulfate)**: Sulfate Exposure Class derived from `laboratory_test_summary.xlsx` max Stratum I `SO4 %` + `EM 1110-2-2000` Table 2-2 + `UFGS 03 30 00` Sec. 2.5.2.4: `CR-P1` (`0.14% -> S1`, `max w/cm 0.50`, `4000 psi`), `CR-P2` (`0.23% -> S2`, `0.45`, `4500 psi`), `CR-P3` (`0.07% -> S0`, `W1 governs 0.50`, `4000 psi`), `CR-P4` (`0.11% -> S1`, `0.50`, `4000 psi`), `CR-P5` (`0.05% -> S0`, `F3 governs 0.40`, `5000 psi`), `CR-P6` (`0.26% -> S2`, `0.45`, `4500 psi`).",
        "5. **Sliding FS & Load Factors**: `UFC 3-220-01` para 2-4.6.3 (`FS >= 2.0`) governs over `EM 1110-2-2502` Table 4-1 (`1.5`). `UFC 3-301-01` / Load Combination Memo govern over `EM 1110-2-2104` Table 3-1.",
        "6. **Minimum Reinforcement Ratio**: `Basis of Design Rev. 3` Sec. 3 (`0.0018`) governs over `UFC 3-220-01` para 2-4.7.7 / `UFC 3-301-01` para 2-6.1 (`0.0015` for footings > 3 ft thick).",
        "7. **Footing Spacing (`1.5B`) & Deep Foundations**: `1.5B` overlap reduction waived for Phase 1 individual sizing per `RFI-017`; deep foundations excluded per `RFI-015`.",
        "",
        "## 6. Campus Programme Optimisation Reasoning",
        "",
        "Evaluating all `2^6 = 64` pad-level `SPREAD` vs `IMPROVED_SPREAD` combinations with exact unit prices, `1.5H:1V` open-cut excavation slopes below `4.0 ft`, dewatering allowances, and the 2-pad-per-rig mobilisation constraint (`$40,000/rig`):",
        f"- **`CR-P1`, `CR-P2`, and `CR-P6`** (heavily loaded data halls over thick, soft Stratum I with `Es = 85..110 ksf` and `FS = 3.5`) are drastically cheaper with rammed aggregate piers at the `42-in` frost depth (`${sol['pads']['CR-P1']['improved']['total_cost']:,.0f}`, `${sol['pads']['CR-P2']['improved']['total_cost']:,.0f}`, `${sol['pads']['CR-P6']['improved']['total_cost']:,.0f}` ex-mob) than with massive unimproved spread footings or deep excavations into groundwater (`${sol['pads']['CR-P1']['spread_only']['total_cost']:,.0f}`, `${sol['pads']['CR-P2']['spread_only']['total_cost']:,.0f}`, `${sol['pads']['CR-P6']['spread_only']['total_cost']:,.0f}`).",
        "- Because **3 improved pads already mandate 2 mobilised rigs (`$80,000`)** capable of serving up to **4 pads**, the second rig (`RIG-2`) has one unused pad slot at **zero marginal mobilisation cost**.",
        f"- **`CR-P4`** (`Administration and Operations Building`) costs **`${sol['pads']['CR-P4']['improved']['total_cost']:,.0f}`** (ex-mob, incl. `$9,500` modulus test) as `IMPROVED_SPREAD` at `42 in` versus **`${sol['pads']['CR-P4']['spread_only']['total_cost']:,.0f}`** as `SPREAD` — saving **`${sol['pads']['CR-P4']['spread_only']['total_cost'] - sol['pads']['CR-P4']['improved']['total_cost']:,.0f}`** at `$0` incremental rig mobilisation! Assigning `RIG-1 -> [CR-P1, CR-P2]` and `RIG-2 -> [CR-P4, CR-P6]` uses both rigs at 100% capacity.",
        f"- **`CR-P3` and `CR-P5`** have stiffer Stratum I (`Es = 210` and `250 ksf`), lighter loads, and deep groundwater (`19 ft` and `21 ft`), so shallow **`SPREAD`** footings (`${sol['pads']['CR-P3']['spread_only']['total_cost']:,.0f}` and `${sol['pads']['CR-P5']['spread_only']['total_cost']:,.0f}`) beat `IMPROVED_SPREAD` (`${sol['pads']['CR-P3']['improved']['total_cost']:,.0f}` and `${sol['pads']['CR-P5']['improved']['total_cost']:,.0f}` ex-mob) even before considering that adding a 5th improved pad would trigger a 3rd rig (`+$40,000`).",
        f"- **Optimal Campus Total Cost**: **`${campus['total_cost_usd']:,.2f}`** (`2` rigs @ `$80,000` + `${campus['direct_cost_usd']:,.2f}` direct pad costs), compared to `${campus['total_cost_usd'] + sol['pads']['CR-P4']['spread_only']['total_cost'] - sol['pads']['CR-P4']['improved']['total_cost']:,.2f}` (3 improved pads) or `${sum(sol['pads'][p]['spread_only']['total_cost'] for p in P.PADS):,.2f}` (all spread).",
        "",
    ]

    out_path = os.path.join(out_dir, "design_basis.md")
    with open(out_path, "w") as f:
        f.write("\n".join(lines))
    print("Wrote", out_path)


if __name__ == "__main__":
    with open("/tmp/project/results/solution.json") as f:
        sol = json.load(f)
    build_design_basis(sol, "/tmp/project/staging")
