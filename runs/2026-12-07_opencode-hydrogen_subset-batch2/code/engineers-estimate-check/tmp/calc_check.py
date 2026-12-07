import math

# Current Section totals from DSR_Ph3_Engineers_Estimate.xlsx:
sec1 = 504191.75
sec2_orig = 1276934.00
sec3 = 1037800.00
sec4 = 1031100.00
sec5 = 517200.00
sec6 = 389340.00
sec7 = 40000.00
sec8 = 60000.00
sec9 = 500000.00

other_secs = sec1 + sec3 + sec4 + sec5 + sec6 + sec7 + sec8 + sec9
print(f"All other sections + Sec 9 = {other_secs:,.2f}")
print(f"Original Grand Total = {other_secs + sec2_orig:,.2f} -> CEILING = {math.ceil((other_secs + sec2_orig)/1000)*1000:,}")

# Section 2 unchanged items:
s2_204 = 870 * 172       # 149,640
s2_206 = 687 * 258       # 177,246
s2_208 = 1334 * 372      # 496,248
s2_230 = 12 * 4850       # 58,200 (flagged, left as carried)
s2_234 = 2 * 3900        # 7,800
s2_239 = 60 * 1150       # 69,000
s2_240 = 2 * 5400        # 10,800
s2_242 = 500 * 86        # 43,000 (flagged, left as carried)
s2_244 = 10000 * 9.75    # 97,500
s2_245 = 1 * 28000       # 28,000
s2_246 = 1400 * 34       # 47,600
s2_299 = 1 * 2300        # 2,300

base_unchanged = s2_204 + s2_206 + s2_208 + s2_230 + s2_234 + s2_239 + s2_240 + s2_242 + s2_244 + s2_245 + s2_246 + s2_299
print(f"Base unchanged (excluding 2.35): {base_unchanged:,.2f} (orig minus 89,600 = {sec2_orig - 89600:,.2f})")

# Changes:
# 1) Add 2.03 (30" RCP): 100 LF * $138 = $13,800
add_203 = 100 * 138

# 2) Replace 2.35 (14 EA * $6,400 = $89,600) with:
#    2.36 (10 EA of 60" MH <= 10 ft * $8,750 = $87,500)
#    2.38 (22.02 VF additional depth * $685 = $15,083.70 -> $15,084)
new_236 = 10 * 8750
new_238_exact = 22.02 * 685
new_238_round = round(new_238_exact)

for label, v238, ramp in [
    ("No ramp (flagged), 2.38 rounded ($15,084)", new_238_round, 0),
    ("No ramp (flagged), 2.38 exact ($15,083.70)", new_238_exact, 0),
    ("Ramp @ 2.47 (228 SY * $32 = $7,296), 2.38 rounded", new_238_round, 228*32),
    ("Ramp @ 2.47 (227.78 SY * $32 = $7,289), 2.38 rounded", new_238_round, round(8.20/0.06*15/9*32)),
]:
    s2 = base_unchanged + add_203 + new_236 + v238 + ramp
    gt = other_secs + s2
    bond = math.ceil(gt / 1000) * 1000
    print(f"{label}:\n  Sec2 = {s2:,.2f} | Grand Total = {gt:,.2f} | Bond (CEILING 1000) = {bond:,}")
