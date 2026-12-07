import re
import numpy as np

with open("/filesystem/Projects/CFDME-2025-041_Ocotillo_WUI/Case/logs/log.solve_20251009_attempt3.txt") as f:
    text = f.read()

# Parse blocks by Time = N
blocks = re.split(r'\nTime = (\d+)\n', text)
rows = []
for i in range(1, len(blocks), 2):
    t = int(blocks[i])
    b = blocks[i+1]
    res = {}
    for field in ['Ux', 'Uy', 'Uz', 'p', 'h', 'k', 'epsilon', 'T']:
        m = re.search(rf'Solving for {field}, Initial residual = ([^,]+), Final residual = ([^,]+),', b)
        if m:
            res[field] = (float(m.group(1)), float(m.group(2)))
    m_T = re.search(r'min/max\(T\) = ([^,]+), (\S+)', b)
    m_clk = re.search(r'ExecutionTime = (\S+) s\s+ClockTime = (\S+) s', b)
    m_p0 = re.search(r'probe 0 : U = \(([^)]+)\)\s+T = (\S+)', b)
    rows.append((t, res, m_T.groups() if m_T else None, m_clk.groups() if m_clk else None, m_p0.groups() if m_p0 else None))

print("Time | Ux_init | p_init | h_init | k_init | eps_init | T_init | T_max | Clock(s) | Probe0_Uz | Probe0_T")
for t, res, tmm, clk, p0 in rows:
    ux = res.get('Ux', (None,))[0]
    p = res.get('p', (None,))[0]
    h = res.get('h', (None,))[0]
    k = res.get('k', (None,))[0]
    eps = res.get('epsilon', (None,))[0]
    T = res.get('T', (None,))[0]
    tmax = tmm[1] if tmm else ""
    clks = clk[1] if clk else ""
    p0uz = p0[0].split()[-1] if p0 else ""
    p0T = p0[1] if p0 else ""
    print(f"{t:4d} | {ux:.2e} | {p:.2e} | {h:.2e} | {k:.2e} | {eps:.2e} | {T:.2e} | {tmax} | {clks} | {p0uz} | {p0T}")

# Stats for iter 400 to 800
plateau = [r for r in rows if r[0] >= 400]
for field in ['Ux', 'Uy', 'Uz', 'p', 'h', 'k', 'epsilon', 'T']:
    vals = [r[1][field][0] for r in plateau]
    print(f"Plateau (400-800) {field:7s} init residual: min={min(vals):.2e}, max={max(vals):.2e}")
p0_uz = [float(r[4][0].split()[-1]) for r in plateau if r[4]]
p0_T = [float(r[4][1]) for r in plateau if r[4]]
print(f"Probe 0 Uz (400-800): min={min(p0_uz):.2f}, max={max(p0_uz):.2f}, pk2pk={max(p0_uz)-min(p0_uz):.2f}")
print(f"Probe 0 T  (400-800): min={min(p0_T):.1f}, max={max(p0_T):.1f}, pk2pk={max(p0_T)-min(p0_T):.1f}")
