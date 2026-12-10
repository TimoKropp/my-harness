Completed the 13.8 kV site distribution conveyance study and generated `/filesystem/final_batch4__electrical_task12_conveyance_study__blind/output/submission.zip` containing `conveyance_study.xlsx` (all 11 template sheets with live Excel formulas in `LaborRates` and `Alternatives`) and `conveyance_study_report.md`.

### Summary of Recommended Designs
- **C01 (SS1-F1 to MB1-ERA, 640 A):** `CEDB`, 2 sets of 500 kcmil Al MV-105 (331.55 A/set at ρ ≤ 150 °C·cm/W, 100% LF, 25 °C; 33.3 kA 0.5 s withstand), 860.4 ft with 2 manholes (`C01-MH1`, `C01-MH2`) and 50 ft HDD crossing under Mission Dr at 84 in cover below `W-12`.
- **C02 (SS1-F2 to MB1-ERB, 560 A):** `OH` (outside `AREA-CONGESTED`, 80.6% of route), 2 sets of 336.4 kcmil ACSR Linnet (428 A/set at 40 °C) with 2 sets of 350 kcmil Al MV-105 in underground CEDB risers (299.15 A/set at ρ ≤ 120 °C·cm/W), 1,337.2 ft, 7 poles (`C02-P1`..`C02-P7`), 1 manhole (`C02-MH1`).
- **C03 (SS1-F3 to CUP1-S, 400 A):** `CEDB`, 1 set of 350 kcmil Al MV-105 (410.12 A at ρ ≤ 90 °C·cm/W, 75% LF, 25 °C), 463.6 ft routed west of `P-1` and `G-4` with 1 manhole (`C03-MH1` ≥ 200 ft from `FP-1`).
- **C04 (CUP1-E to TX-LS2, 60 A):** `CEDB`, 1 set of 250 kcmil Al MV-105 (291.60 A governing on shared segment; 16.6 kA ≥ 14.2 kA 0.5 s withstand), 1,280.0 ft sharing 325 ft of ductbank/HDD (`Mission Dr`) and `SH-MH1` with `C07`, plus `C04-MH2`, `C04-MH3`, and a 100 ft HDD crossing under `DC-1`.
- **C05 (MSG-A to USS-A1 inside MB-1, 200 A):** `RMC` (only permitted interior conveyance meeting 600 V+ raceway and ceiling clearance rules), 2 sets of 250 kcmil Al MV-105 in 5 in RGS (160 A/set at 40 °C, 16.6 kA ≥ 15.8 kA), 400.0 ft through `ER-A`, `MR-2`, and `MR-1` with pull box `C05-PB1`.
- **C06 (SS1-F4 to TX-GH1, 40 A):** `OH`, 1 set of 1/0 ACSR Raven (196 A at 40 °C) with 250 kcmil Al MV-105 underground CEDB risers clearing `T-208` and `DC-1` buffer, 1,819.4 ft, 8 poles (`C06-P1`..`C06-P8`).
- **C07 (CUP1-N to TX-W3, 120 A):** `CEDB`, 1 set of 250 kcmil Al MV-105 (291.60 A governing), 680.0 ft routed south and east of `RR-SPUR-2` (≥ 12 ft clearance from bumper post) and sharing 325 ft + `SH-MH1` with `C04`.

### Key Document Findings Reported (`Findings` Sheet)
- **Area Cost Factor:** Government Estimate Template applies ACF `1.16` to bottom-up local pricing, prohibited by `UFS 3-701-01 4-1.1` (`area_cost_factor_applied = 1`).
- **Feeder F1 Pickup:** `E-001 Rev B` shows `560 A`, superseded by `E-PDS-001 Rev D` (`640 A`).
- **Water Main `W-12` Depth:** `C-101` shows `72 in`, superseded by `SUE-24-0117` (`56 in`).
- **Tree Survey `TS-24-0117`:** `C-101` omits retained tree `T-208` (`14 in` DBH) and draws TPZ radii at `0.8×` DBH instead of `1.0 ft/in` DBH (`IEDS 4.14`).
- **Geotech `GEO-24-0117` Table 2:** Lists `B-7` and `B-10` as OSHA Type `B`, whereas Appendix A logs (`SP`/`SM` granular, groundwater at `4.0 ft`/`3.0 ft`) govern as Type `C` (`IEDS 1.3(6), 4.12`).
- **Wage Determination & Cable Submittal:** Applied effective `CA20260022 Mod 5` (`29 CFR 1.6(c)(2)(ii)(A)`) while documenting the `ELEC0011-004` Mod 2 vs. Mod 5 discrepancy, and enforced `600 lb/ft` max SWBP from `SUB-33 71 02-07` over `1,000 lb/ft` in `TD-15AL-133`.

### Verification
- Verified `output/submission.zip` (`conveyance_study.xlsx` + `conveyance_study_report.md` at zip root), exact template headers across all 11 sheets, live formulas in `Alternatives` and `LaborRates`, single `recommended = 'Y'` per item, and full pulling/ampacity/clearance compliance across all 18 pulls.