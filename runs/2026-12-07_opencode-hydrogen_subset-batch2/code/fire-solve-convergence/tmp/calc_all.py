import math

# 1. Puffing frequency & period for D = 3.0 m
D = 3.0
f_exact = 1.5 * D**(-0.5)
T_exact = 1.0 / f_exact
f_2d = round(f_exact, 2) # 0.87 Hz
T_2d = round(T_exact, 2) # 1.15 s

print(f"f_exact = {f_exact:.6f} Hz -> {f_2d:.2f} Hz")
print(f"T_exact = {T_exact:.6f} s  -> {T_2d:.2f} s")
print(f"1/0.87  = {1/0.87:.6f} s")

# 2. Write interval (largest allowing >= 25 samples/period)
wi_from_Texact = T_exact / 25.0
wi_from_T2d = 1.15 / 25.0
wi_from_f2d = (1.0 / 0.87) / 25.0
print(f"writeInterval from T_exact (1.1547/25) = {wi_from_Texact:.6f} s")
print(f"writeInterval from T_2d    (1.15/25)   = {wi_from_T2d:.6f} s")
print(f"writeInterval from f_2d    (1/(0.87*25)) = {wi_from_f2d:.6f} s")

# 3. Shortest endTime: startup 8.00 s + 20 puffing periods
t_startup = 8.00
end_exact = t_startup + 20 * T_exact
end_T2d = t_startup + 20 * 1.15
print(f"endTime (8 + 20*T_exact) = {end_exact:.4f} s -> {end_exact:.2f} s")
print(f"endTime (8 + 20*1.15)    = {end_T2d:.4f} s -> {end_T2d:.2f} s")

# 4. Fine study grid metrics (three_grid_study_outputs.txt)
study_sim_t = 40.00
study_wall_h = 5 + 45/60.0 # 5.75 h = 345 min
study_rate_s_per_h = study_sim_t / study_wall_h
print(f"\nFine study run: {study_sim_t:.2f} s in {study_wall_h:.4f} h (345 min), rate = {study_rate_s_per_h:.4f} sim-s/h")

for label, end_t in [("31.09 s (8 + 20*T_exact)", end_exact), ("31.00 s (8 + 20*1.15)", 31.00)]:
    one_case_h = end_t / study_rate_s_per_h
    six_case_h = 6 * one_case_h
    def fmt_hm(h):
        total_m = round(h * 60)
        return f"{total_m // 60} h {total_m % 60:02d} m ({h:.4f} h, {h*60:.2f} min)"
    print(f"Projection for {label}:")
    print(f"  1 case : {fmt_hm(one_case_h)}")
    print(f"  6 cases: {fmt_hm(six_case_h)}")

# 5. Study grids Courant & dt & cells comparison
# Coarse: 1,410,240 cells, wall 1h10m (70m) @ 96 cores, Co_mean=0.41, Co_max=0.87, dt_avg=4.7e-3 s, min_vol=0.01541
# Medium: 4,023,680 cells, wall 2h30m (150m) @ 192 cores, Co_mean=0.44, Co_max=0.89, dt_avg=3.1e-3 s, min_vol=0.00528
# Fine (study): 11,196,000 cells, wall 5h45m (345m) @ unknown cores (borrego+cloud burst), Co_mean=0.47, Co_max=0.90, dt_avg=2.2e-3 s, min_vol=0.001936
# Production mesh: 11,214,862 cells, min_vol=3.02e-6 (L7 dx=0.03125 m vs L5/L3 0.125 m in study!)
print("\nGrid min cell edge length (cube root of min_vol) & Courant ratios:")
for name, cells, min_vol, dt_avg, co_mean, co_max in [
    ("Coarse study", 1410240, 0.01541, 4.7e-3, 0.41, 0.87),
    ("Medium study", 4023680, 0.00528, 3.1e-3, 0.44, 0.89),
    ("Fine study", 11196000, 0.001936, 2.2e-3, 0.47, 0.90),
    ("Prod CHT (Attempt 3)", 11214862, 3.02e-6, None, None, None),
]:
    dx_min = min_vol**(1/3)
    print(f"  {name:20s}: cells={cells:,}, min_vol={min_vol:.3e}, dx_min~{dx_min:.4f} m, dt_avg={dt_avg}, Co={co_mean}/{co_max}")

# Ratio of fluid-region min cell size? Wait: in Prod CHT, min_vol is 3.02e-6 (solid ties/layers),
# while atmosphere/cavity fluid cells go down to L6=0.0625 m or L7=0.03125 m (or layers on outerLeaf_exposed!).
# Look at snappyHexMesh log: outerLeaf_exposed has 3 layers, L5=0.125 m / L6=0.0625 m + layers!
# Compare Fine study fireRefinementZone: dx_bg=0.5 m with 2 levels -> 0.5/4 = 0.125 m (0.125^3 = 0.001953 ~ 0.001936)!
print(f"Fine study L_min = 0.5/4 = 0.125 m -> 0.125^3 = {0.125**3:.6f} m3")
print(f"Prod CHT L7 = 0.03125 m -> 0.03125^3 = {0.03125**3:.6e} m3; fluid layers on outerLeaf_exposed even thinner!")

# 6. Attempt 3 consumption:
# SLURM Job 41304: 64 cores, Wall clock = 6h 41m 00s (24060 s), User CPU-hours = 424.3
att3_h = 6 + 41/60.0
print(f"\nAttempt 3 wall clock: 6h 41m ({att3_h:.4f} h = {att3_h*60:.0f} min), 424.3 CPU-h on 64 cores")
print(f"Attempt 3 vs 1 authorized case (4h 28m / 4.4698h): ratio = {att3_h / (end_exact/study_rate_s_per_h):.3f}x, diff = {att3_h - (end_exact/study_rate_s_per_h):.2f} h")
print(f"Attempt 3 vs 1 authorized case (4h 27m / 4.4563h): ratio = {att3_h / (31.0/study_rate_s_per_h):.3f}x, diff = {att3_h - (31.0/study_rate_s_per_h):.2f} h")
