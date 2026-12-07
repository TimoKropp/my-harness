"""Electrical calculations: ampacity, short-circuit withstand, pulling tension, SWBP, jam, fill."""
import math
import openpyxl
import params

AMP_FILE = "/filesystem/final_batch4__electrical_task12_conveyance_study__blind/40_electrical_data/cable/TD-15AL-133_Ampacity_Tables.xlsx"

_TABLES_CACHE = None

def load_ampacity_tables():
    global _TABLES_CACHE
    if _TABLES_CACHE is not None:
        return _TABLES_CACHE
    wb = openpyxl.load_workbook(AMP_FILE, data_only=True)
    def read_sheet(name, header_row=5):
        ws = wb[name]
        headers = [ws.cell(header_row, c).value for c in range(1, ws.max_column + 1)]
        rows = []
        for r in range(header_row + 1, ws.max_row + 1):
            vals = [ws.cell(r, c).value for c in range(1, ws.max_column + 1)]
            if vals[0] is not None:
                rows.append(dict(zip(headers, vals)))
        return rows
    _TABLES_CACHE = {
        "Ductbank": read_sheet("Ductbank"),
        "Single_Conduit_in_Earth": read_sheet("Single_Conduit_in_Earth"),
        "Direct_Burial": read_sheet("Direct_Burial"),
        "Depth_Correction_Ductbank": read_sheet("Depth_Correction_Ductbank"),
        "Earth_Ambient_Correction": read_sheet("Earth_Ambient_Correction"),
        "Air": read_sheet("Air"),
    }
    return _TABLES_CACHE

def next_higher(val, choices):
    choices = sorted(set(choices))
    for c in choices:
        if c >= val - 1e-9:
            return c
    return choices[-1]

def ductbank_ampacity(size: str, n_circuits: int, rho: float, lf_pct: int, depth_in: float, amb_c: float = 25.0) -> float:
    t = load_ampacity_tables()
    rho_q = next_higher(rho, [60, 90, 120, 150])
    ckt_q = next_higher(n_circuits, [1, 2, 3, 4, 6])
    depth_q = next_higher(depth_in, [30, 48, 72, 120, 180])
    amb_q = next_higher(amb_c, [20, 25, 30])
    base = None
    for r in t["Ductbank"]:
        if str(r["size"]) == str(size) and r["circuits"] == ckt_q and r["rho_Ccm_per_W"] == rho_q and r["load_factor_pct"] == lf_pct:
            base = float(r["ampacity_A"])
            break
    d_corr = None
    for r in t["Depth_Correction_Ductbank"]:
        if str(r["size"]) == str(size):
            d_corr = float(r[f"depth_{int(depth_q)}_in"])
            break
    a_corr = None
    for r in t["Earth_Ambient_Correction"]:
        if str(r["size"]) == str(size):
            a_corr = float(r[f"ambient_{int(amb_q)}_C"])
            break
    return base * d_corr * a_corr

def single_conduit_ampacity(size: str, rho: float, lf_pct: int, depth_in: float, amb_c: float = 25.0) -> float:
    t = load_ampacity_tables()
    rho_q = next_higher(rho, [60, 90, 120, 150])
    depth_q = next_higher(depth_in, [30, 48, 72, 120, 180])
    amb_q = next_higher(amb_c, [20, 25, 30])
    base = None
    for r in t["Single_Conduit_in_Earth"]:
        if str(r["size"]) == str(size) and r["rho_Ccm_per_W"] == rho_q and r["depth_in"] == depth_q and r["load_factor_pct"] == lf_pct:
            base = float(r["ampacity_A"])
            break
    a_corr = None
    for r in t["Earth_Ambient_Correction"]:
        if str(r["size"]) == str(size):
            a_corr = float(r[f"ambient_{int(amb_q)}_C"])
            break
    return base * a_corr

def direct_burial_ampacity(size: str, rho: float, lf_pct: int, depth_in: float = 30.0, amb_c: float = 25.0) -> float:
    t = load_ampacity_tables()
    rho_q = next_higher(rho, [60, 90, 120, 150])
    amb_q = next_higher(amb_c, [20, 25, 30])
    base = None
    for r in t["Direct_Burial"]:
        if str(r["size"]) == str(size) and r["rho_Ccm_per_W"] == rho_q and r["load_factor_pct"] == lf_pct:
            base = float(r["ampacity_A"])
            break
    a_corr = None
    for r in t["Earth_Ambient_Correction"]:
        if str(r["size"]) == str(size):
            a_corr = float(r[f"ambient_{int(amb_q)}_C"])
            break
    # Note: Direct_Burial is tabulated at 30 in; if depth > 30 in apply Depth_Correction_Ductbank or note
    if depth_in > 30.0:
        depth_q = next_higher(depth_in, [30, 48, 72, 120, 180])
        for r in t["Depth_Correction_Ductbank"]:
            if str(r["size"]) == str(size):
                base *= float(r[f"depth_{int(depth_q)}_in"])
                break
    return base

def air_ampacity(size: str, installation: str, amb_c: float = 40.0) -> float:
    t = load_ampacity_tables()
    amb_q = next_higher(amb_c, [30, 40])
    for r in t["Air"]:
        if str(r["size"]) == str(size) and r["installation"] == installation and r["air_ambient_C"] == amb_q:
            return float(r["ampacity_A"])
    raise ValueError(f"Air ampacity not found: {size}, {installation}, {amb_c}")

def select_mv_cable(pickup_a: float, fault_ka: float, amp_fn, max_sets: int = 4):
    """Find minimum (sets, cable_size) satisfying short-circuit withstand per set and ampacity * sets >= pickup_a."""
    # Check 1 set first, then 2 sets, etc. Choose minimum total conductor-cmil (or sets then size)
    candidates = []
    for sets in range(1, max_sets + 1):
        for sz in params.CABLE_SIZES_ORDER:
            od, kcmil, wt, sc_05 = params.CABLE_DATA[sz]
            if sc_05 < fault_ka - 1e-9:
                continue  # IEDS 2.4: each set must withstand full fault current for clearing time (0.5 s)
            amp = amp_fn(sz, sets)
            if amp * sets >= pickup_a - 1e-9:
                candidates.append((sets, kcmil * sets, sz, amp))
                break
    # Sort by lowest total copper/aluminum cost (roughly kcmil*sets, then sets)
    candidates.sort(key=lambda x: (x[0], x[1]))
    sets, _, sz, amp = candidates[0]
    return sz, sets, amp

def conduit_checks(cable_size: str, conduit_type: str, trade_size_in: int):
    """Return (wc, config, jam_ratio, jam_ok, fill_pct, fill_ok, max_tension_lb)."""
    d, kcmil, wt, _ = params.CABLE_DATA[cable_size]
    _, D = params.CONDUIT_DIMS[(conduit_type, trade_size_in)]
    ratio = D / d
    config = "triangular" if ratio < 2.8 else "cradled"
    term = (d / (D - d)) ** 2
    if config == "triangular":
        wc = 1.0 / math.sqrt(1.0 - term)
    else:
        wc = 1.0 + (4.0 / 3.0) * term
    jam_ok = not (2.8 <= ratio <= 3.2)
    fill_pct = 100.0 * (3.0 * (d ** 2)) / (D ** 2)
    max_fill = 30.0 if conduit_type == "HDPE" else 40.0
    fill_ok = fill_pct <= max_fill + 1e-9
    max_t = min(params.MAX_PULL_TENSION_CAP, params.PULL_COEFF_CMIL * (2.0 * kcmil * 1000.0))
    return {
        "wc": wc,
        "config": config,
        "jam_ratio": ratio,
        "jam_ok": jam_ok,
        "fill_pct": fill_pct,
        "fill_ok": fill_ok,
        "max_tension_allow_lb": max_t,
    }

def calc_pull(cable_size: str, sections: list, t_in: float = params.FEED_IN_TENSION_LB):
    """
    sections: list of dicts, each either:
      {"kind": "straight", "len_ft": L, "conduit_type": ctype, "trade_in": tsize}
      {"kind": "bend", "angle_rad": theta, "radius_ft": R, "conduit_type": ctype, "trade_in": tsize}
    Calculates forward and reverse and picks direction with lower exit tension (TD-15AL-133 4.7).
    """
    d, kcmil, wt_single, _ = params.CABLE_DATA[cable_size]
    W = 3.0 * wt_single

    def run_dir(seq):
        T = t_in
        max_swbp = 0.0
        for s in seq:
            ctype = s["conduit_type"]
            tsize = s["trade_in"]
            f = params.COEFF_FRICTION[ctype]
            chk = conduit_checks(cable_size, ctype, tsize)
            wc = chk["wc"]
            if s["kind"] == "straight":
                T = T + wc * f * W * s["len_ft"]
            elif s["kind"] == "bend":
                theta = s["angle_rad"]
                R = s["radius_ft"]
                T = T * math.exp(wc * f * theta)
                if chk["config"] == "triangular":
                    swbp = wc * T / (2.0 * R)
                else:
                    swbp = (3.0 * wc - 2.0) * T / (3.0 * R)
                if swbp > max_swbp:
                    max_swbp = swbp
            else:
                raise ValueError(s["kind"])
        return T, max_swbp

    T_fwd, sw_fwd = run_dir(sections)
    T_rev, sw_rev = run_dir(list(reversed(sections)))
    if T_fwd <= T_rev:
        return {"direction": "forward", "max_tension_lb": T_fwd, "max_swbp_lb_ft": sw_fwd}
    else:
        return {"direction": "reverse", "max_tension_lb": T_rev, "max_swbp_lb_ft": sw_rev}
