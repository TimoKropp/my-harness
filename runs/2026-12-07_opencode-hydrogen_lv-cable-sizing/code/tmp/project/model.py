"""Engineering calculations for Project P-4210 LV wire sizing."""
import math
import params as P

SIZE_IDX = {s: i for i, s in enumerate(P.SIZES_ORDER)}


def size_index(size: str) -> int:
    return SIZE_IDX[size]


def is_large_size(size: str) -> bool:
    """True if phase conductor size is larger than #1 AWG (EDS-26 Rev 4 §3.4.2)."""
    return size_index(size) > size_index("1")


def cable_prop(size: str, material: str) -> dict:
    row = P.CABLE_DATA[size]
    (
        cmil, od_in, ins_mils, ref_trade_in,
        cu_r75, x_pvc, x_steel, cu_rw60, cu_rw75, cu_rw90, cu_fa60, cu_fa75, cu_fa90,
        al_r75, al_rw60, al_rw75, al_rw90, al_fa60, al_fa75, al_fa90,
    ) = row
    if material == "CU":
        return {
            "size": size, "material": material, "cmil": cmil, "od_in": od_in,
            "ins_mils": ins_mils, "ref_trade_in": ref_trade_in, "r75": cu_r75,
            "x_pvc": x_pvc, "x_steel": x_steel, "alpha": P.ALPHA_CU,
            "rw": {60: cu_rw60, 75: cu_rw75, 90: cu_rw90},
            "fa": {60: cu_fa60, 75: cu_fa75, 90: cu_fa90},
        }
    else:
        return {
            "size": size, "material": material, "cmil": cmil, "od_in": od_in,
            "ins_mils": ins_mils, "ref_trade_in": ref_trade_in, "r75": al_r75,
            "x_pvc": x_pvc, "x_steel": x_steel, "alpha": P.ALPHA_AL,
            "rw": {60: al_rw60, 75: al_rw75, 90: al_rw90},
            "fa": {60: al_fa60, 75: al_fa75, 90: al_fa90},
        }


def rac_ohm_per_m(size: str, material: str, temp_c: float) -> float:
    """AC resistance at temp_c in ohm/m (Cascadia §4.1)."""
    p = cable_prop(size, material)
    r75_m = p["r75"] / 304.8
    a = p["alpha"]
    return r75_m * (1.0 + a * (temp_c - 20.0)) / (1.0 + a * (75.0 - 20.0))


def circuit_length_ft(plan_ft: float, rise_ft: float) -> int:
    """EDS-26 Rev 4 §4.2.4: plan + vertical rise + 8 ft * 2 ends, rounded up."""
    return math.ceil(plan_ft + rise_ft + 2 * P.TERMINATION_ALLOWANCE_FT)


def circuit_ambient_c(circuit: str, install_raw: str) -> float:
    """M-501-C & EDS-26 Rev 4 §5.3.2, §5.4."""
    if "Duct bank" in install_raw:
        return P.EARTH_AMBIENT_C
    if "Cable tray" in install_raw:
        return float(P.ROOF_AMBIENT_C)
    if circuit in ("F-01", "F-03", "B-11", "B-12", "B-13", "B-14", "B-15"):
        return P.AMBIENT_MECH_FP_C
    return P.AMBIENT_PLENUM_C


def termination_temp_c(from_eq: str, to_eq: str, ocpd_a: int) -> int:
    """EDS-26 Rev 4 §5.5 & UFC 3-520-01 §3-6.3.1: lower of OCPD rule (<=100A->60C, >100A->75C) and lug ratings."""
    ocpd_limit = 60 if ocpd_a <= 100 else 75
    lug_from = P.EQUIPMENT[from_eq][2]
    lug_to = P.EQUIPMENT[to_eq][2]
    return min(ocpd_limit, lug_from, lug_to)


def design_current_a(cclass: str, ocpd_a: int, conn_a: float, to_eq: str) -> float:
    """EDS-26 Rev 4 §2.1, §2.1.1, §2.2."""
    if cclass == "Service entrance":
        return float(P.EQUIPMENT[to_eq][0])  # MSB-1 bus ampacity = 2000 A
    if cclass in (
        "Motor feeder",
        "Air-conditioning equipment feeder",
        "Adjustable-speed drive feeder",
        "Elevator feeder",
        "Fire pump feeder",
        "Transformer primary feeder",
        "Transformer secondary feeder",
    ):
        return 1.25 * conn_a  # EDS-26 §2.1.1: 125% of load/rated current, OCPD is NOT a floor
    if cclass == "Feeder":
        return max(1.25 * conn_a, float(ocpd_a))  # EDS-26 §2.1
    # Branch circuits (Lighting, Receptacle, Hard-wired appliance)
    return max(float(ocpd_a), 1.25 * conn_a if cclass != "Receptacle branch circuit" else float(ocpd_a))


def vd_load_a(cclass: str, ocpd_a: int, conn_a: float, se_mode: str = "ocpd") -> float:
    """UFC 3-501-01 §3-2.7.4.3 & EDS-26 Rev 4 §2.3."""
    if cclass == "Service entrance":
        return float(ocpd_a) if se_mode == "ocpd" else 2000.0
    if cclass == "Feeder":
        return float(ocpd_a)  # 100% of OCPD capacity
    if cclass == "Transformer primary feeder":
        return 1.06 * conn_a  # nominal output + 6% transformer loss (225 kVA -> 270.63*1.06=286.87 or 271*1.06=287.26)
    if cclass == "Transformer secondary feeder":
        return conn_a  # nominal transformer output rating (625 A)
    if cclass == "Receptacle branch circuit":
        return 0.80 * ocpd_a  # 80% of circuit capacity (16 A)
    # Motor feeder, AC equip, ASD, Elevator, Fire pump (running FLA), Lighting, Hard-wired appliance
    return conn_a


def is_branch_for_vd(cclass: str) -> bool:
    """True if circuit is evaluated under branch-circuit 3% limit (or FP special rule)."""
    return cclass in (
        "Lighting branch circuit",
        "Receptacle branch circuit",
        "Hard-wired appliance branch circuit",
        "Motor feeder",
        "Air-conditioning equipment feeder",
        "Adjustable-speed drive feeder",
        "Elevator feeder",
    )


def raceway_ampacity_per_set(size: str, material: str, ambient_c: float, ccc_in_raceway: int, term_c: int) -> float:
    """EDS-26 Rev 4 §5.2 & §5.5."""
    p = cable_prop(size, material)
    i90 = float(p["rw"][90])
    ka = math.sqrt((90.0 - ambient_c) / (90.0 - 30.0))
    kg = math.sqrt(3.0 / ccc_in_raceway) if ccc_in_raceway > 3 else 1.0
    i_corr = i90 * ka * kg
    i_term = float(p["rw"][term_c])
    return min(i_corr, i_term)


def tray_ampacity_per_set(size: str, material: str, ambient_c: float, total_ccc_in_tray: int, term_c: int) -> float:
    """EDS-26 Rev 4 §5.4 & §5.5."""
    p = cable_prop(size, material)
    de = p["od_in"] * 0.0254
    rth = 1.0 / (math.pi * de * P.FREE_AIR_H_W_M2_K)
    dts = P.SOLAR_ABSORPTIVITY * P.SOLAR_IRRADIANCE_W_M2 * de * rth
    kt = 1.0 + 0.06 * (total_ccc_in_tray - 3)
    rac = rac_ohm_per_m(size, material, P.TC_CONDUCTOR_C)
    num = P.TC_CONDUCTOR_C - ambient_c - dts
    if num <= 0:
        return 0.0
    i_tray = math.sqrt(num / (rac * rth * kt))
    i_term = float(p["fa"][term_c])  # EDS-26 §5.5: free-air table at term_c
    return min(i_tray, i_term)


def neher_mcgrath_bank(db_spec: dict, assignments: list) -> list:
    """
    EDS-26 Rev 4 §5.3: compute Neher-McGrath ampacity per set and mutual heating rise dT_m.
    assignments: list of dicts {circuit, duct, size, material, op_current_per_set_a, term_c}
    Returns list of dicts with added ri, rd, re, rb, rca, dt_m, i_nm, i_term, corrected_ampacity_a.
    """
    in_to_m = 0.0254
    did = db_spec["did_in"] * in_to_m
    dod = db_spec["dod_in"] * in_to_m
    W = db_spec["width_in"] * in_to_m
    H = db_spec["depth_in"] * in_to_m
    L = db_spec["center_depth_in"] * in_to_m
    db_eq = math.sqrt((4.0 / math.pi) * W * H)

    rho_e = P.SOIL_THERMAL_RESISTIVITY_K_M_W
    rho_c = P.ENCASEMENT_THERMAL_RESISTIVITY_K_M_W
    rd = (P.RHO_PVC_K_M_W / (2.0 * math.pi)) * math.log(dod / did) + P.R_AIR_SPACE_K_M_W
    re = (rho_e / (2.0 * math.pi)) * math.log(4.0 * L / dod)
    rb = ((rho_c - rho_e) / (2.0 * math.pi)) * math.log(4.0 * L / db_eq)

    n = 3  # 3 current-carrying conductors per duct (EDS-26 §6.2)
    coords = []
    w_list = []
    for a in assignments:
        x_in, y_in, avail = db_spec["ducts"][a["duct"]]
        if not avail:
            raise ValueError(f"Duct {a['duct']} is reserved!")
        coords.append((x_in * in_to_m, y_in * in_to_m))
        rac_90 = rac_ohm_per_m(a["size"], a["material"], P.TC_CONDUCTOR_C)
        w_j = n * (a["op_current_per_set_a"] ** 2) * rac_90
        w_list.append(w_j)

    results = []
    for i, a in enumerate(assignments):
        xi, yi = coords[i]
        p = cable_prop(a["size"], a["material"])
        de = p["od_in"] * in_to_m
        dc = (p["od_in"] - 2.0 * p["ins_mils"] / 1000.0) * in_to_m
        ri = (P.RHO_INSULATION_K_M_W / (2.0 * math.pi)) * math.log(de / dc)
        rca = ri + rd + re + rb

        dt_m = 0.0
        for j, a_j in enumerate(assignments):
            if i == j:
                continue
            xj, yj = coords[j]
            d_ij = math.hypot(xi - xj, yi - yj)
            dp_ij = math.hypot(xi - xj, yi + yj)  # image reflected across grade y=0
            dt_m += P.LOAD_FACTOR * w_list[j] * (rho_e / (2.0 * math.pi)) * math.log(dp_ij / d_ij)

        rac_90 = rac_ohm_per_m(a["size"], a["material"], P.TC_CONDUCTOR_C)
        num = P.TC_CONDUCTOR_C - P.EARTH_AMBIENT_C - dt_m
        i_nm = math.sqrt(num / (n * rac_90 * rca)) if num > 0 else 0.0
        i_term = float(p["rw"][a["term_c"]])  # EDS-26 §5.5: raceway table at term_c
        out = dict(a)
        out.update({
            "ri": ri, "rd": rd, "re": re, "rb": rb, "rca": rca,
            "dt_m": dt_m, "i_nm": i_nm, "i_term": i_term,
            "corrected_ampacity_a": min(i_nm, i_term),
        })
        results.append(out)
    return results


def base_egc_size(ocpd_a: int) -> str:
    """NFPA 70 Table 250.122."""
    for rating, sz in P.EGC_TABLE_250_122:
        if ocpd_a <= rating:
            return sz
    raise ValueError(f"OCPD {ocpd_a} exceeds table")


def scaled_egc_size(ocpd_a: int, selected_size: str, amp_min_size: str) -> str:
    """EDS-26 Rev 4 §5.7 & NFPA 70 250.122(B)."""
    b_egc = base_egc_size(ocpd_a)
    if size_index(selected_size) <= size_index(amp_min_size):
        return b_egc
    cmil_sel = P.CABLE_DATA[selected_size][0]
    cmil_amp = P.CABLE_DATA[amp_min_size][0]
    cmil_base = P.CABLE_DATA[b_egc][0]
    req_cmil = cmil_base * (cmil_sel / cmil_amp)
    for sz in P.SIZES_ORDER:
        if P.CABLE_DATA[sz][0] >= req_cmil - 1e-6:
            return sz
    return P.SIZES_ORDER[-1]


def check_conduit_fill_and_jam(trade_in: float, phases: int, phase_size: str, egc_size: str) -> tuple:
    """Return (ok, fill_frac, jam_ratio)."""
    id_in, area_conduit = P.RSC_DIMS[trade_in]
    od_ph = P.CABLE_DATA[phase_size][1]
    od_egc = P.CABLE_DATA[egc_size][1]
    n_ph = 3 if phases == 3 else 2
    area_cables = n_ph * (math.pi * (od_ph / 2.0) ** 2) + 1.0 * (math.pi * (od_egc / 2.0) ** 2)
    fill_frac = area_cables / area_conduit
    jam_ratio = id_in / od_ph
    fill_ok = fill_frac <= P.MAX_CONDUIT_FILL + 1e-9
    jam_ok = True
    if phases == 3:
        jam_ok = not (P.JAM_RATIO_MIN <= jam_ratio <= P.JAM_RATIO_MAX)
    return (fill_ok and jam_ok), fill_frac, jam_ratio


def select_raceway_trade_in(phases: int, phase_size: str, egc_size: str) -> tuple:
    """EDS-26 Rev 4 §6.1: start at reference trade size, increase only if fill or jam fails."""
    ref_trade = P.CABLE_DATA[phase_size][3]
    for tr in P.RSC_TRADES:
        if tr < ref_trade - 1e-9:
            continue
        ok, fill_frac, jam_ratio = check_conduit_fill_and_jam(tr, phases, phase_size, egc_size)
        if ok:
            return tr, fill_frac, jam_ratio
    raise ValueError(f"No conduit fits {phases}ph {phase_size} + EGC {egc_size}")


def check_duct_fill_and_jam(did_in: float, phases: int, phase_size: str, egc_size: str) -> tuple:
    area_duct = math.pi * (did_in / 2.0) ** 2
    od_ph = P.CABLE_DATA[phase_size][1]
    od_egc = P.CABLE_DATA[egc_size][1]
    n_ph = 3 if phases == 3 else 2
    area_cables = n_ph * (math.pi * (od_ph / 2.0) ** 2) + 1.0 * (math.pi * (od_egc / 2.0) ** 2)
    fill_frac = area_cables / area_duct
    jam_ratio = did_in / od_ph
    fill_ok = fill_frac <= P.MAX_CONDUIT_FILL + 1e-9
    jam_ok = not (P.JAM_RATIO_MIN <= jam_ratio <= P.JAM_RATIO_MAX) if phases == 3 else True
    return (fill_ok and jam_ok), fill_frac, jam_ratio


def voltage_drop(
    v_sys: float, phases: int, i_vd: float, length_ft: float, sets: int,
    size: str, material: str, pf: float, install_raw: str
) -> tuple:
    """EDS-26 Rev 4 §5.6: returns (drop_v, vd_pct, r_ohm_per_kft, x_ohm_per_kft)."""
    p = cable_prop(size, material)
    r = p["r75"]
    x = p["x_steel"] if "Raceway" in install_raw else p["x_pvc"]
    k = math.sqrt(3.0) if phases == 3 else 2.0
    sin_phi = math.sqrt(max(0.0, 1.0 - pf * pf))
    drop_v = k * i_vd * (length_ft / 1000.0) * (r * pf + x * sin_phi) / sets
    vd_pct = 100.0 * drop_v / v_sys
    return drop_v, vd_pct, r, x
