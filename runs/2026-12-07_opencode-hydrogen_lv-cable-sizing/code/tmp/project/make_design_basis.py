"""Generate design_basis.md with opening JSON block and engineering narrative."""
import json
import os
import sys
import openpyxl
sys.path.insert(0, "/tmp/project")
import params as P

OUT_DIR = "/filesystem/electrical__lv_cable_sizing__blind/output"


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    with open("/tmp/project/results/final_data.json") as f:
        data = json.load(f)

    # Read exact ledger totals from calc_book.xlsx so there is 0.00 discrepancy
    wb = openpyxl.load_workbook(os.path.join(OUT_DIR, "calc_book.xlsx"), data_only=True)
    ws = wb["cost_ledger"]
    hdr = [c.value for c in ws[1]]
    rows = [dict(zip(hdr, r)) for r in ws.iter_rows(min_row=2, values_only=True)]
    tot_row = rows[-1]
    assert tot_row["line"] == "Total"
    mat_usd = float(tot_row["material_usd"])
    lab_usd = float(tot_row["labor_usd"])
    tot_usd = float(tot_row["amount_usd"])

    # Split into conductor, termination, raceway from ledger rows
    cond_usd = round(sum(float(r["amount_usd"]) for r in rows[:-1] if r["line"].startswith("Conductor") or r["line"].startswith("Campus quantity")), 2)
    term_usd = round(sum(float(r["amount_usd"]) for r in rows[:-1] if r["line"].startswith("Compression termination")), 2)
    rw_usd = round(sum(float(r["amount_usd"]) for r in rows[:-1] if r["line"].startswith("Rigid steel conduit")), 2)
    assert round(cond_usd + term_usd + rw_usd, 2) == tot_usd, (cond_usd, term_usd, rw_usd, tot_usd)

    duct_assign = {}
    for r in data["rows"]:
        if r["duct_ids"]:
            duct_assign[r["circuit"]] = [d.strip() for d in r["duct_ids"].split(",")]

    basis_json = {
        "codes_of_record": {
            "nfpa70_edition": P.CODES_OF_RECORD["nfpa70_edition"],
            "ibc_edition": P.CODES_OF_RECORD["ibc_edition"],
            "adopted_by": P.CODES_OF_RECORD["adopted_by"],
            "precedence": P.CODES_OF_RECORD["precedence"],
        },
        "environment": {
            "outdoor_design_dry_bulb_c": P.OUTDOOR_DESIGN_DRY_BULB_C,
            "roof_ambient_c": P.ROOF_AMBIENT_C,
            "earth_ambient_c": round(P.EARTH_AMBIENT_C, 2),
            "soil_thermal_resistivity_k_m_w": P.SOIL_THERMAL_RESISTIVITY_K_M_W,
            "solar_irradiance_w_m2": P.SOLAR_IRRADIANCE_W_M2,
        },
        "sources": {
            "outdoor_design_dry_bulb_c": "NOAA_daily_normals_1991-2020_USW00003145.csv (Yuma MCAS, AZ) DLY-TMAX-NORMAL max 106.8 F (41.56 C) rounded up per NSA-WR EDS-26 Rev 4 §5.4",
            "roof_ambient_c": "NSA-WR EDS-26 Rev 4 §5.4 (outdoor design dry-bulb + 4 K = 46 C); confirmed in M-501-C Note 2",
            "earth_ambient_c": "NOAA_daily_normals_1991-2020_USW00003145.csv annual mean DLY-TAVG-NORMAL 76.00 F (24.45 C) + 3 K per NSA-WR EDS-26 Rev 4 §5.3.2; GEO-4210-T §2.4 spring readings rejected",
            "soil_thermal_resistivity_k_m_w": "GEO-4210-T §2.2 fluidised thermal backfill (0.60 K.m/W) governs over §2.1 native soil dryout (0.95 K.m/W) because backfill surrounds both duct banks",
            "solar_irradiance_w_m2": "NSA-WR EDS-26 Rev 4 §5.4 (S = 1030 W/m2, alpha_s = 0.6, h = 14.0 W/m2.K)",
            "interior_ambients_c": "M-501-C Ambient Temperature Coordination Memo (45 C in Mech Rm 121 / FP Rm 105; 40 C in ceiling plenums and Bldg 4212 shop) & UFC 3-520-01 §3-6.3.2 (25 C floor)",
        },
        "voltage_drop": {
            "start_point": P.VD_START_POINT,
            "transformer_reset": P.VD_TRANSFORMER_RESET,
            "feeder_chain_pct": data["feeder_chains"],
            "branch_limit_pct": P.VD_LIMIT_BRANCH_PCT,
            "total_limit_pct": P.VD_LIMIT_TOTAL_PCT,
        },
        "cost": {
            "conductor_usd": cond_usd,
            "termination_usd": term_usd,
            "raceway_usd": rw_usd,
            "material_usd": mat_usd,
            "labor_usd": lab_usd,
            "total_usd": tot_usd,
        },
        "duct_assignment": duct_assign,
        "mutual_heating_rise_k": data["max_dt_m_db1"],
    }

    md_text = f"""```json
{json.dumps(basis_json, indent=2)}
```

# Engineering Design Basis — Building 4210 Low-Voltage Wire Schedule (Project P-4210)

## 1. Codes of Record, Adoption, and Order of Precedence
In accordance with Drawing G-001 (Code of Record and General Notes, fixed 14 July 2025) and NSA-WR EDS-26 Rev 4 §1.1:
- **Adopting Document**: **UFC 1-200-01** (*DoD Building Code*, 1 September 2022, Change 4 of 17 December 2024) adopts the **International Building Code (IBC), 2024 Edition** (§1-6.1), and directs all references to **NFPA 70 (*National Electrical Code*), 2023 Edition** to **UFC 3-501-01** (§1-6.2).
- **Department & Installation Criteria**: **UFC 3-501-01** (*Electrical Engineering*, 27 November 2024), **UFC 3-520-01** (*Interior Electrical Systems*, 16 January 2025), UFC 1-200-02 (ASHRAE 90.1), and **NSA-WR EDS-26 Rev 4** (12 June 2026).
- **Order of Precedence**: Where two governing documents set different limits for the same requirement, the **most restrictive requirement governs** (G-001 Order of Precedence; EDS-26 Rev 4 §1.1). Where EDS-26 Rev 4 is silent, the applicable UFC governs.
- **Superseded & Non-Basis Documents Excluded**:
  - *NSA-WR EDS-26 Rev 2* (3 March 2022) is superseded in its entirety by Rev 4 (12 June 2026) and was not used (e.g., Rev 2's 5 ft termination allowance, 20 °C earth ambient, 7-size standardization cap, 4-set cap, and 2%/3% connected-load VD rule are all superseded).
  - *E-601 Revision A* (8 February 2026) is superseded by Revision C (12 June 2026) after the 500-ton chiller and Building 4212 updates.
  - *Meridian Cable MC-BW-2025* is excluded per Specification 26 05 19 §1.3; **Cascadia Wire and Cable Engineering Data Section 4 (issue 2026-1)** is the sole basis of design.

## 2. Environmental & Thermal Parameters
- **Outdoor Design Dry-Bulb (`42 °C`) and Roof Ambient (`46 °C`)**: Derived from the 30-year NOAA daily normals for Yuma MCAS, AZ (`USW00003145`): maximum `DLY-TMAX-NORMAL` is `106.8 °F` (`41.56 °C`), rounded up to `42 °C` per EDS-26 Rev 4 §5.4. Roof cable tray `CT-R1` adds `4 K` for `46 °C`, with solar irradiance `S = 1030 W/m²`, absorptivity `α_s = 0.6`, and free-air film coefficient `h = 14.0 W/(m²·K)`.
- **Earth Ambient (`27.45 °C`)**: Annual mean of `DLY-TAVG-NORMAL` across all 366 calendar days (`76.0036 °F` = `24.45 °C`) plus `3 K` per EDS-26 Rev 4 §5.3.2. The April–June probe temperatures (`22.1–28.4 °C`) in GEO-4210-T §2.4 are explicitly rejected because they omit the summer peak.
- **Thermal Resistivities**: GEO-4210-T §2.2 specifies that both concrete-encased duct banks are surrounded for the full trench width by fluidised thermal backfill (`0.60 K·m/W`), which governs both earth-portion (`R_e`) and mutual-heating (`ΔT_m`) calculations; the native SP-SM dryout resistivity (`0.95 K·m/W`, §2.1) is rejected. Concrete encasement resistivity is `0.55 K·m/W` (§2.3), XHHW-2 insulation is `3.5 K·m/W`, and EPC-40 PVC duct wall is `6.0 K·m/W` with `0.40 K·m/W` internal air space (EDS-26 §5.3.1).
- **Interior Ambients**: Per M-501-C and UFC 3-520-01 §3-6.3.2 (25 °C floor): `45 °C` for Mechanical Room 121 / Fire Pump Room 105 circuits (`F-01`, `F-03`, `B-11`–`B-15`), and `40 °C` for all remaining interior circuits routed through ceiling cavities/plenums or unconditioned Building 4212 shop (`B-01`–`B-10`, `B-16`–`B-18`, `F-02`, `F-06`, `F-07`, `F-09`, `F-11`).

## 3. Ampacity & Termination Basis
Per EDS-26 Rev 4 §5.1, every ampacity is **calculated under engineering supervision** per **NFPA 70 Article 310** (not read from NEC tables):
- **Interior Raceways**: 90 °C column of Cascadia Tables 4.2/4.3 corrected by `k_a = sqrt((90 - T_a)/60)` and `k_g = 1.0` (`N <= 3` phase conductors per conduit, since all 208 V single-phase circuits are 2-wire line-to-line with no neutral), capped at the unadjusted termination-temperature column per EDS-26 §5.5 (lower of equipment lug rating and OCPD rule: `60 °C` for `OCPD <= 100 A`, `75 °C` for `OCPD > 100 A`). Notably, `F-07` (`K-13` to `LP-1`, 800 A OCPD) is capped at `60 °C` because `LP-1` has 60 °C listed lugs.
- **Load Basis**: Service entrance `SE-1` is sized to the `2000 A` main bus of `MSB-1` (UFC 3-501-01 §3-2.3.3, EDS-26 §2.2). Standard feeders (`F-01`, `F-02`, `F-05`, `F-10`) and branch circuits (`B-01`–`B-07`, `B-09`, `B-10`, `B-16`, `B-18`) are sized to `max(125% continuous load, OCPD)` (EDS-26 §2.1). Motor, AC, ASD, elevator, fire-pump, and transformer feeders (`F-03`, `F-04`, `F-06`–`F-09`, `F-11`–`F-13`, `B-08`, `B-11`–`B-15`, `B-17`) are sized to `125%` of FLA/RLA/max input/rated transformer current without OCPD as a floor (EDS-26 §2.1.1).

## 4. Voltage-Drop Budget Allocation & Transformer Reset
- **Starting Point**: Per UFC 3-501-01 §3-2.7.4.2 and WRPU's service availability letter (point of government ownership), all voltage-drop calculations start at **T-1 secondary lugs** at nominal `480 V` (no transformer tap credit).
- **No Transformer Reset (`transformer_reset = false`)**: Per UFC 3-501-01 §3-2.7, voltage drop restarts only when transforming from above `1000 V` to `1000 V` or below. Because `K-13` (480–208/120 V) and `DP-3` (480–208/120 V) operate at `<= 1000 V`, voltage drop **does not restart** at `K-13` or `DP-3`. Consequently, **all 18 branch circuits** (`B-01`–`B-10` under `LP-1`, `B-11`–`B-15` under `MCC-1`, `B-16`–`B-18` under `DP-3`) and all 6 motor/AC/ASD/elevator feeders treated as branch circuits for VD (`F-04`, `F-08`, `F-09`, `F-11`, `F-12`, `F-13`, per UFC 3-501-01 §3-2.7.4.3.2 b–e) inherit the cumulative voltage drop spent upstream of their panel.
- **Load Basis for VD**: Per EDS-26 §2.3 and UFC 3-501-01 §3-2.7.4.3.1, `SE-1` uses `1600 A` (rating of the service main OCPD). Feeders use 100% OCPD; `F-06` uses `1.06 × 271 = 287.26 A` (+6% loss); `F-07` uses `625 A`; motor/AC/ASD/elevator circuits use 100% FLA/RLA; receptacles use `80% × 20 A = 16 A`; lighting and hard-wired appliances use 100% connected load.
- **Budget Allocation**:
  - `SE-1` spends `1.0434%` to `MSB-1`.
  - `SE-1 + F-02 + F-06 + F-07` spends `2.7703% <= 3.0%` to `LP-1`, leaving `2.2297%` for `B-01`–`B-10`. Rather than paying ~$2,300–$4,300 to upgrade `F-07` to copper, branch circuits `B-01`–`B-08` are upsized individually by 1–2 AWG sizes (with proportional copper EGC upsizing per NFPA 70 250.122(B)), keeping all 10 circuits at `4.39%–4.86% <= 5.0%`.
  - `SE-1 + F-01` spends `2.5751% <= 3.0%` to `MCC-1`, allowing `B-11`–`B-15` to run at minimum ampacity sizes (`2.88%–3.78% <= 5.0%`).
  - `SE-1 + F-05` spends `2.5811% <= 3.0%` to `DP-3` (Building 4212, 716 ft). Using `3 × 600 kcmil AL` on `F-05` (`1.538%`) keeps `B-17` (`CMP-1`, whose lug is capped at `#6`) at `#6 CU` (`2.347%`, cumulative `4.928% <= 5.0%`) with zero termination size reductions.
  - `SE-1 + F-10` spends `2.7774% <= 3.0%` to `ATS-1`.
  - Fire pump `F-03` (`1 × #1 CU`) has `1.339% <= 5.0%` cumulative VD at `96 A` FLA and `3.005% <= 15.0%` cumulative VD at `543 A` locked-rotor current (EDS-26 §4.6.3 / NFPA 70 Art. 695).

## 5. Service-Entrance Sizing & Duct-Bank Assignment (`DB-1` and `DB-2`)
- **Available Ducts**: On Sheet `E-619`, `DB-1` has 12 5-in EPC-40 ducts (`D1`–`D12`), of which `D11` (owner spare) and `D12` (existing site lighting) are reserved, leaving **10 available ducts (`D1`–`D10`)** shared by `SE-1` and `F-10`. `DB-2` has 4 4-in EPC-40 ducts (`E1`–`E4`), of which `E4` (communications) is reserved, leaving **3 available ducts (`E1`–`E3`)** for `F-05`.
- **System-Level Trade-Off in `DB-1`**: For `SE-1` alone (`2000 A` bus), `5 × 600 kcmil CU` (`$37,888` pre-discount) is slightly cheaper on `SE-1` than `6 × 500 kcmil CU` (`$40,140`). However, `5 × 600 CU` carries `346.4 A/duct` (`1732/5`), generating higher mutual heating in `DB-1` and forcing `F-10` (`600 A`) to use `2 × 350 kcmil CU`. Splitting `SE-1` across **6 ducts (`D1, D2, D5, D6, D9, D10`) with `500 kcmil CU`** (`288.7 A/duct`) and placing `F-10` in the far east column **`D4, D8` with `2 × 500 kcmil AL`** leaves column 3 (`D3, D7`) as an empty thermal buffer. This keeps `SE-1` (`348.11 A/set × 6 = 2088.7 A >= 2000 A`) and `F-10` (`302.25 A/set × 2 = 604.5 A >= 600 A`) compliant at a maximum `ΔT_m = {data['max_dt_m_db1']:.2f} K`, saves **~$2,338 net** across `DB-1`, lowers `SE-1` VD to `1.0434%` for the entire facility, and standardizes on `500 kcmil`. Note that `6 × 600 kcmil AL` fails Neher-McGrath in `DB-1` (`1632 A < 2000 A`) due to aluminum's higher `R_ac(90)` heating (`ΔT_m ≈ 36 K`).

## 6. Material, Cable Tray, and Standardisation Decisions
- **Value-Engineering Aluminum**: Per UFC 3-520-01 §3-6.3.1 and EDS-26 §3.2 (all lugs listed AL/CU), aluminum 1350-H19 XHHW-2 is selected wherever `#4 AWG` or larger is cheaper and meets ampacity, VD, and lug limits: `B-15` (`#3 AL`), `F-01` (`2 × 500 AL`), `F-04`/`F-12` (`2 × 4/0 AL`), `F-05` (`3 × 600 AL`), `F-07` (`3 × 500 AL`), `F-08`/`F-13` (`1 × 4/0 AL`), `F-09` (`1 × 300 AL`), and `F-10` (`2 × 500 AL`). All EGCs and `#6 AWG` and smaller conductors are copper.
- **Roof Cable Tray `CT-R1`**: All four roof circuits (`F-04`, `F-08`, `F-12`, `F-13`) standardize on `4/0 AL` (`2 + 1 + 2 + 1 = 6` sets, `N = 18` phase conductors, `k_t = 1 + 0.06(18 - 3) = 1.90`), yielding `171.93 A/set` (`343.9 A >= 310 A` on chillers; `171.9 A >= 151.25 A` on RTUs) and total cable OD sum `{data['tray_sum_od_in']:.2f} in <= 16.20 in` (`90% × 18 in`).
- **Size Standardisation**: Exactly **5 distinct phase-conductor sizes larger than `#1 AWG`** are used across the entire project (`4/0, 300 kcmil, 400 kcmil, 500 kcmil, 600 kcmil`), satisfying EDS-26 Rev 4 §3.4.2 (`<= 5`).

## 7. Cost Ledger Summary
Total conductor length installed (phase + EGC) is **{data['tot_cond_feet']:,} ft**, exceeding the `38,000 ft` threshold for Cascadia's **6% campus quantity break** on installed conductor material and labor:
- **Conductors (net after -6% break)**: `${cond_usd:,.2f}`
- **Terminations**: `${term_usd:,.2f}`
- **Interior Rigid Steel Conduit**: `${rw_usd:,.2f}`
- **Total Material**: `${mat_usd:,.2f}`
- **Total Labor**: `${lab_usd:,.2f}`
- **Total Installed Cost**: **${tot_usd:,.2f}**
"""

    md_path = os.path.join(OUT_DIR, "design_basis.md")
    with open(md_path, "w") as f:
        f.write(md_text)
    print(f"Wrote {md_path} ({len(md_text)} chars)")


if __name__ == "__main__":
    main()
