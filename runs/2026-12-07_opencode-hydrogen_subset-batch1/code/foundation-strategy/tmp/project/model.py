"""
Engineering calculation engine for Cattail Run Data Campus (AV-CR-2604).
Implements:
  - Stratigraphy interpolation & groundwater correction (UFC 3-220-20 Fig 5-6)
  - Bearing capacity: Meyerhof (1963), Brinch Hansen (1970), Vesic (1973/1975), Terzaghi (1943)
  - Layered elastic settlement (2V:1H, 0.25-ft uniform layers to max(4B, 40 ft), RFI-019)
  - Rammed Aggregate Pier two-layer settlement & top-of-pier stress (FHWA GEC 13 Eq. 5-11..5-14)
  - Pier grid packing (square & staggered triangular, >= 1.0 ft clear spacing)
  - Shear-wall stability: sliding (EM 1110-2-2502 passive wedge + 2/3 phi base friction),
    overturning (middle-third), uplift (0.6*(Wf + Ws + D) / |UPLIFT_W|)
  - Structural design (ACI 318-19 via UFC 3-301-01): two-way punching shear, one-way beam shear,
    flexure, min reinforcement ratio, bar size & spacing
  - Pay-quantity cost model per bid schedule & Kettleridge budget proposal
"""
import math
import params as P


# ==============================================================================
# 1. STRATIGRAPHY & GROUNDWATER PROFILE
# ==============================================================================
def bearing_stratum_at(pad, sta_ft, df_ft):
    zI, zII = P.stratum_depths_at_station(pad, sta_ft)
    if df_ft < zI - 1e-9:
        return "I"
    elif df_ft < zII - 1e-9:
        return "II"
    return "III"


def stratum_at_depth(pad, sta_ft, depth_ft):
    zI, zII = P.stratum_depths_at_station(pad, sta_ft)
    if depth_ft < zI:
        return "I"
    elif depth_ft < zII:
        return "II"
    return "III"


def effective_overburden_ksf(pad, sta_ft, df_ft):
    """Exact effective vertical overburden stress sigma'_zD at bearing depth df_ft."""
    zI, zII = P.stratum_depths_at_station(pad, sta_ft)
    dw = P.PAD_GW_DEPTH_FT[pad]
    # Break [0, df_ft] at zI, zII, and dw
    pts = sorted(set([0.0, df_ft] + [z for z in (zI, zII, dw) if 0.0 < z < df_ft]))
    sig_eff = 0.0
    for a, b in zip(pts[:-1], pts[1:]):
        mid = 0.5 * (a + b)
        st = stratum_at_depth(pad, sta_ft, mid)
        gam = P.STRATA_PROPS[st]["gamma_pcf"]
        if mid > dw:
            gam -= P.GAMMA_WATER_PCF
        sig_eff += (gam / 1000.0) * (b - a)
    return sig_eff


def gamma_avg_below_bearing_kcf(pad, sta_ft, df_ft, B_eff_ft):
    """Effective unit weight for N_gamma term per UFC 3-220-20 Fig. 5-6.
    Uses bearing stratum unit weight with groundwater correction over B_eff_ft below Df.
    """
    st = bearing_stratum_at(pad, sta_ft, df_ft)
    gam = P.STRATA_PROPS[st]["gamma_pcf"]
    dw = P.PAD_GW_DEPTH_FT[pad]
    if dw <= df_ft:
        gam_eff = gam - P.GAMMA_WATER_PCF
    elif dw < df_ft + B_eff_ft:
        gam_eff = gam - P.GAMMA_WATER_PCF * ((df_ft + B_eff_ft - dw) / B_eff_ft)
    else:
        gam_eff = gam
    return gam_eff / 1000.0


# ==============================================================================
# 2. BEARING CAPACITY METHODS (UFC 3-220-20 & EM 1110-1-1905)
# ==============================================================================
def _bearing_meyerhof(phi_deg, c_ksf, sig_zD, gam_kcf, B_eff, L_eff, df_ft, B_full, H_kips=0.0, V_kips=1.0):
    phi = math.radians(phi_deg)
    kp = math.tan(math.pi / 4.0 + phi / 2.0) ** 2
    nq = kp * math.exp(math.pi * math.tan(phi))
    nc = (nq - 1.0) / math.tan(phi) if phi_deg > 0 else 5.14
    ng = (nq - 1.0) * math.tan(1.4 * phi) if phi_deg > 0 else 0.0

    # Depth factors (using actual B per UFC 3-220-20 Sec 5-3.3)
    k = df_ft / B_full
    if phi_deg > 10.0:
        dc = 1.0 + 0.2 * k * math.sqrt(kp)
        dq = 1.0 + 0.1 * k * math.sqrt(kp)
        dg = dq
    else:
        dc = 1.0 + 0.2 * k * math.sqrt(kp)
        dq = 1.0
        dg = 1.0

    if H_kips > 1e-6:
        # UFC 3-220-20 Table 5-6 Note A: do not combine shape and inclined load
        sc = sq = sg = 1.0
        theta = math.atan2(H_kips, V_kips)
        ic = (1.0 - 2.0 * theta / math.pi) ** 2
        iq = ic
        ig = (1.0 - theta / phi) ** 2 if theta < phi else 0.0
    else:
        ic = iq = ig = 1.0
        ratio = B_eff / L_eff
        if phi_deg > 10.0:
            sc = 1.0 + 0.2 * ratio * kp
            sq = 1.0 + 0.1 * ratio * kp
            sg = sq
        else:
            sc = 1.0 + 0.2 * ratio
            sq = sg = 1.0

    q_ult = c_ksf * nc * (sc * dc * ic) + sig_zD * nq * (sq * dq * iq) + 0.5 * gam_kcf * B_eff * ng * (sg * dg * ig)
    return q_ult


def _bearing_hansen(phi_deg, c_ksf, sig_zD, gam_kcf, B_eff, L_eff, df_ft, B_full, H_kips=0.0, V_kips=1.0, horiz_along_L=True):
    phi = math.radians(phi_deg)
    kp = math.tan(math.pi / 4.0 + phi / 2.0) ** 2
    nq = kp * math.exp(math.pi * math.tan(phi))
    nc = (nq - 1.0) / math.tan(phi) if phi_deg > 0 else 5.14
    ng = 1.5 * (nq - 1.0) * math.tan(phi) if phi_deg > 0 else 0.0

    k = df_ft / B_full if df_ft / B_full < 1.0 else math.atan(df_ft / B_full)
    dq = 1.0 + 2.0 * k * math.tan(phi) * (1.0 - math.sin(phi)) ** 2
    dc = 1.0 + k * (1.0 - math.sin(phi)) ** 2 * (nq / nc) if phi_deg > 0 else 1.0 + 0.4 * k
    dg = 1.0

    ratio = B_eff / L_eff
    if H_kips > 1e-6:
        A_eff = B_eff * L_eff
        denom = V_kips + A_eff * c_ksf / math.tan(phi) if phi_deg > 0 else V_kips
        iq = (1.0 - 0.5 * H_kips / denom) ** 5 if denom > 0 else 0.0
        iq = max(0.0, iq)
        ig = (1.0 - 0.7 * H_kips / denom) ** 5 if denom > 0 else 0.0
        ig = max(0.0, ig)
        ic = iq - (1.0 - iq) / (nq - 1.0) if nq > 1.0 else 0.5 - 0.5 * math.sqrt(max(0.0, 1.0 - H_kips / (A_eff * c_ksf)))
        ic = max(0.0, ic)
        if horiz_along_L:
            sq = 1.0 + math.sin(phi) * (L_eff / B_eff) * iq
            sg = max(0.6, 1.0 - 0.4 * (L_eff / B_eff) * 1.0)  # check transverse vs along L
            # Use standard min of both directions conservatively
            sq = min(1.0 + math.sin(phi) * ratio * iq, 1.0 + math.sin(phi) * (1.0 / ratio) * iq)
            sg = max(0.6, 1.0 - 0.4 * ratio)
        else:
            sq = 1.0 + math.sin(phi) * ratio * iq
            sg = max(0.6, 1.0 - 0.4 * ratio)
        sc = 1.0 + ratio * (nq / nc) * math.cos(phi) * ic
    else:
        ic = iq = ig = 1.0
        sc = 1.0 + ratio * (nq / nc) * math.cos(phi)
        sq = 1.0 + math.sin(phi) * ratio
        sg = 1.0 - 0.4 * ratio

    q_ult = c_ksf * nc * (sc * dc * ic) + sig_zD * nq * (sq * dq * iq) + 0.5 * gam_kcf * B_eff * ng * (sg * dg * ig)
    return q_ult


def _bearing_vesic(phi_deg, c_ksf, sig_zD, gam_kcf, B_eff, L_eff, df_ft, B_full, H_kips=0.0, V_kips=1.0, horiz_along_L=True):
    phi = math.radians(phi_deg)
    kp = math.tan(math.pi / 4.0 + phi / 2.0) ** 2
    nq = kp * math.exp(math.pi * math.tan(phi))
    nc = (nq - 1.0) / math.tan(phi) if phi_deg > 0 else 5.14
    ng = 2.0 * (nq + 1.0) * math.tan(phi) if phi_deg > 0 else 0.0

    k = df_ft / B_full if df_ft / B_full <= 1.0 else math.atan(df_ft / B_full)
    dc = 1.0 + 0.4 * k
    dq = 1.0 + 2.0 * k * math.tan(phi) * (1.0 - math.sin(phi)) ** 2
    dg = 1.0

    ratio = B_eff / L_eff
    sc = 1.0 + ratio * (nq / nc)
    sq = 1.0 + ratio * math.tan(phi)
    sg = 1.0 - 0.4 * ratio

    if H_kips > 1e-6:
        A_eff = B_eff * L_eff
        RBW = L_eff / B_eff if horiz_along_L else B_eff / L_eff
        m = (2.0 + RBW) / (1.0 + RBW)
        denom = V_kips + A_eff * c_ksf / math.tan(phi) if phi_deg > 0 else V_kips
        iq = max(0.0, 1.0 - H_kips / denom) ** m
        ig = max(0.0, 1.0 - H_kips / denom) ** (m + 1.0)
        ic = iq - (1.0 - iq) / (nc * math.tan(phi)) if phi_deg > 0 else 1.0 - m * H_kips / (A_eff * c_ksf * nc)
        ic = max(0.0, ic)
        # Note EM 1110-1-1905 Table 4-6: do not combine shape & inclination
        sc = sq = sg = 1.0
    else:
        ic = iq = ig = 1.0

    q_ult = c_ksf * nc * (sc * dc * ic) + sig_zD * nq * (sq * dq * iq) + 0.5 * gam_kcf * B_eff * ng * (sg * dg * ig)
    return q_ult


def spread_bearing_capacity(pad, sta_ft, df_ft, B_ft, L_ft, B_eff=None, L_eff=None, H_kips=0.0, V_kips=1.0):
    """Return dict with Meyerhof, Hansen, Vesic q_allow_net (ksf), and conservative min."""
    if B_eff is None:
        B_eff = B_ft
    if L_eff is None:
        L_eff = L_ft
    if B_eff > L_eff:
        B_eff, L_eff = L_eff, B_eff

    st = bearing_stratum_at(pad, sta_ft, df_ft)
    props = P.STRATA_PROPS[st]
    phi = props["phi_deg"]
    c = props["c_ksf"]
    sig_zD = effective_overburden_ksf(pad, sta_ft, df_ft)
    gam_eff = gamma_avg_below_bearing_kcf(pad, sta_ft, df_ft, B_eff)
    fs = P.PAD_FS_BEARING[pad]

    qu_m = _bearing_meyerhof(phi, c, sig_zD, gam_eff, B_eff, L_eff, df_ft, B_ft, H_kips, V_kips)
    qu_h = _bearing_hansen(phi, c, sig_zD, gam_eff, B_eff, L_eff, df_ft, B_ft, H_kips, V_kips)
    qu_v = _bearing_vesic(phi, c, sig_zD, gam_eff, B_eff, L_eff, df_ft, B_ft, H_kips, V_kips)

    qa_m = qu_m / fs - sig_zD
    qa_h = qu_h / fs - sig_zD
    qa_v = qu_v / fs - sig_zD
    return {
        "stratum": st,
        "sig_zD": sig_zD,
        "meyerhof": qa_m,
        "hansen": qa_h,
        "vesic": qa_v,
        "q_allow_net_min": min(qa_m, qa_h, qa_v),
    }


# ==============================================================================
# 3. SETTLEMENT (RFI-019 & FHWA GEC 13 Eq. 5-11..5-14)
# ==============================================================================
def layered_elastic_settlement_in(pad, sta_ft, df_ft, B_ft, L_ft, q_net_ksf, z_start_ft=0.0):
    """2V:1H layered elastic compression in 0.25-ft uniform layers from z_start_ft to max(4B, 40 ft)."""
    z_max = max(P.SETTLEMENT_B_FACTOR * B_ft, P.SETTLEMENT_MIN_DEPTH_FT)
    if z_start_ft >= z_max - 1e-9:
        return 0.0
    dz = P.SETTLEMENT_DZ_FT
    n_steps = int(round((z_max - z_start_ft) / dz))
    if n_steps <= 0:
        return 0.0
    dz_actual = (z_max - z_start_ft) / n_steps
    es_map = P.ES_BY_PAD_KSF[pad]
    zI, zII = P.stratum_depths_at_station(pad, sta_ft)

    s_ft = 0.0
    for i in range(n_steps):
        z_mid = z_start_ft + (i + 0.5) * dz_actual
        depth = df_ft + z_mid
        if depth < zI:
            es = es_map["I"]
        elif depth < zII:
            es = es_map["II"]
        else:
            es = es_map["III"]
        dsig = q_net_ksf * (B_ft * L_ft) / ((B_ft + z_mid) * (L_ft + z_mid))
        s_ft += (dsig * dz_actual) / es
    return s_ft * 12.0


# ==============================================================================
# 4. RAMMED AGGREGATE PIER PACKING & DESIGN (FHWA GEC 13 + KETTLERIDGE)
# ==============================================================================
def max_piers_in_footprint(B_ft, L_ft):
    """Find maximum number of 2.5-ft piers with center-to-center >= 3.5 ft inside B_ft x L_ft.
    Checks square grid and staggered triangular grids (both orientations) + centered 5-pier pattern.
    """
    d = P.RAP_PIER_DIAMETER_FT  # 2.5
    s_min = P.RAP_MIN_CC_SPACING_FT  # 3.5
    if B_ft < d - 1e-9 or L_ft < d - 1e-9:
        return 0, "NONE"

    best_n = 0
    best_kind = "SQUARE"

    # 1) Square grid
    nx = int(math.floor((B_ft - d + 1e-9) / s_min)) + 1
    ny = int(math.floor((L_ft - d + 1e-9) / s_min)) + 1
    n_sq = nx * ny
    if n_sq > best_n:
        best_n = n_sq
        best_kind = "SQUARE"

    # 2) Staggered triangular grid (rows along X or along Y)
    for (W, H) in [(B_ft, L_ft), (L_ft, B_ft)]:
        # Row pitch dy = sqrt(s_min^2 - (dx/2)^2); try dx = s_min (dy = s_min * sqrt(3)/2 = 3.031 ft)
        # Also try slightly wider dx to reduce dy if helpful
        for dx in [s_min, 3.6, 3.8, 4.0, 4.2, 4.5]:
            if dx < s_min - 1e-9:
                continue
            half_dx = 0.5 * dx
            if half_dx >= s_min:
                dy = 0.0
            else:
                dy = math.sqrt(max(0.0, s_min ** 2 - half_dx ** 2))
            dy = max(dy, 1e-6)
            # Even rows: centers at d/2 + k*dx <= W - d/2 => n_even
            if W < d - 1e-9:
                continue
            n_even = int(math.floor((W - d + 1e-9) / dx)) + 1
            # Odd rows shifted by dx/2: centers at d/2 + dx/2 + k*dx <= W - d/2
            if W - d - half_dx >= -1e-9:
                n_odd = int(math.floor((W - d - half_dx + 1e-9) / dx)) + 1
            else:
                n_odd = 0
            n_rows = int(math.floor((H - d + 1e-9) / dy)) + 1
            if n_rows >= 1:
                n_e_rows = (n_rows + 1) // 2
                n_o_rows = n_rows // 2
                tot = n_e_rows * n_even + n_o_rows * n_odd
                if tot > best_n:
                    best_n = tot
                    best_kind = "STAGGERED"

    # 3) Check centered quincunx (5 piers) for ~8x8 footings
    if B_ft >= 7.49 and L_ft >= 7.49:
        # Corners at d/2 from edge, center at (B/2, L/2)
        dist_corner_center = math.hypot(B_ft / 2.0 - d / 2.0, L_ft / 2.0 - d / 2.0)
        if dist_corner_center >= s_min - 1e-9 and B_ft - d >= s_min - 1e-9 and L_ft - d >= s_min - 1e-9:
            if 5 > best_n:
                best_n = 5
                best_kind = "STAGGERED"

    return best_n, best_kind


def improved_pier_metrics(pad, sta_ft, df_ft, B_ft, L_ft, q_net_ksf, pier_count, pier_depth_ft):
    """Compute Ra, q_g (psf), s_uz, s_lz, total settlement, and composite/pier allowable bearing."""
    A_ft2 = B_ft * L_ft
    Ra = (pier_count * P.RAP_PIER_AREA_SF) / A_ft2
    ns = P.RAP_STRESS_RATIO_NS
    qg_psf = (q_net_ksf * 1000.0) * ns / (ns * Ra - Ra + 1.0)
    kg = P.RAP_STIFFNESS_MODULUS_PCI[pad]
    s_uz = (qg_psf / 144.0) / kg
    s_lz = layered_elastic_settlement_in(pad, sta_ft, df_ft, B_ft, L_ft, q_net_ksf, z_start_ft=float(pier_depth_ft))
    s_tot = s_uz + s_lz

    # Allowable net bearing pressure for improved footing:
    # Check 1: Top-of-pier stress cap (18,000 psf): q_allow_pier = 18.0 * (1 + (ns - 1)*Ra) / ns
    q_allow_pier_ksf = (P.RAP_MAX_TOP_STRESS_PSF / 1000.0) * (1.0 + (ns - 1.0) * Ra) / ns
    # Check 2: Composite shear strength bearing capacity (phi_pier = 45 deg, c_pier = 0)
    st = bearing_stratum_at(pad, sta_ft, df_ft)
    props = P.STRATA_PROPS[st]
    phi_comp_deg = math.degrees(math.atan(Ra * math.tan(math.radians(45.0)) + (1.0 - Ra) * math.tan(math.radians(props["phi_deg"]))))
    c_comp_ksf = (1.0 - Ra) * props["c_ksf"]
    sig_zD = effective_overburden_ksf(pad, sta_ft, df_ft)
    gam_eff = gamma_avg_below_bearing_kcf(pad, sta_ft, df_ft, B_ft)
    fs = P.PAD_FS_BEARING[pad]
    qu_m = _bearing_meyerhof(phi_comp_deg, c_comp_ksf, sig_zD, gam_eff, B_ft, L_ft, df_ft, B_ft)
    qu_h = _bearing_hansen(phi_comp_deg, c_comp_ksf, sig_zD, gam_eff, B_ft, L_ft, df_ft, B_ft)
    qu_v = _bearing_vesic(phi_comp_deg, c_comp_ksf, sig_zD, gam_eff, B_ft, L_ft, df_ft, B_ft)
    q_allow_comp_ksf = min(qu_m, qu_h, qu_v) / fs - sig_zD
    # Check 3: Stress at pier tip (depth = pier_depth_ft below soffit) vs unimproved bearing at pier tip
    # Using 2:1 stress spread at z = pier_depth_ft:
    q_tip_ksf = q_net_ksf * (B_ft * L_ft) / ((B_ft + pier_depth_ft) * (L_ft + pier_depth_ft))
    tip_bc = spread_bearing_capacity(pad, sta_ft, df_ft + pier_depth_ft, B_ft + pier_depth_ft, L_ft + pier_depth_ft)
    q_allow_tip_scaled = tip_bc["q_allow_net_min"] * ((B_ft + pier_depth_ft) * (L_ft + pier_depth_ft)) / (B_ft * L_ft)

    q_allow_net = min(q_allow_pier_ksf, q_allow_comp_ksf, q_allow_tip_scaled)
    return {
        "Ra": Ra,
        "qg_psf": qg_psf,
        "s_uz_in": s_uz,
        "s_lz_in": s_lz,
        "s_tot_in": s_tot,
        "q_allow_pier_ksf": q_allow_pier_ksf,
        "q_allow_comp_ksf": q_allow_comp_ksf,
        "q_allow_tip_scaled": q_allow_tip_scaled,
        "q_allow_net_ksf": q_allow_net,
    }


# ==============================================================================
# 5. SHEAR WALL STABILITY (SLIDING, OVERTURNING, UPLIFT)
# ==============================================================================
def shear_wall_stability(pad, df_ft, B_ft, L_ft, thickness_ft, improved=False, Ra=0.0):
    """Compute sliding_fs, eccentricity_in, uplift_fs for W1."""
    sta_ft = P.FOUNDATION_STATIONS_FT["W1"]
    st = bearing_stratum_at(pad, sta_ft, df_ft)
    props = P.STRATA_PROPS[st]
    phi_deg = props["phi_deg"]
    gam_soil_pcf = props["gamma_pcf"]
    dw = P.PAD_GW_DEPTH_FT[pad]

    # Footing self-weight and soil directly above footing projection
    A_ft2 = B_ft * L_ft
    W_footing_k = (A_ft2 * thickness_ft * P.GAMMA_CONCRETE_PCF) / 1000.0
    # Wall stem footprint = 24 ft * 1 ft = 24 sf
    A_proj = max(0.0, A_ft2 - P.WALL_LENGTH_FT * (P.WALL_THICKNESS_IN / 12.0))
    soil_cover_ft = max(0.0, df_ft - thickness_ft)
    # Effective soil weight above footing (buoyant if below GW)
    # Assume moist unit weight if above GW; if df_ft > dw, subtract water weight below dw
    if df_ft <= dw:
        W_soil_k = (A_proj * soil_cover_ft * gam_soil_pcf) / 1000.0
        buoyant_footing_k = 0.0
    else:
        top_footing_z = df_ft - thickness_ft
        # Soil above footing
        sub_soil_h = max(0.0, top_footing_z - dw)
        dry_soil_h = max(0.0, soil_cover_ft - sub_soil_h)
        W_soil_k = (A_proj * (dry_soil_h * gam_soil_pcf + sub_soil_h * (gam_soil_pcf - P.GAMMA_WATER_PCF))) / 1000.0
        sub_ftg_h = min(thickness_ft, df_ft - dw)
        buoyant_footing_k = (A_ft2 * sub_ftg_h * P.GAMMA_WATER_PCF) / 1000.0

    # --- 1) SLIDING (0.6D + W) ---
    rx_06dw = P.REACTIONS[pad]["W1"]["0.6D_PLUS_W"]
    P_06d = rx_06dw["P"]
    Hx = rx_06dw["Hx"]
    My = rx_06dw["My"]
    # Normal force on base: 0.6*(W_footing + W_soil) + P_06d - buoyant uplift if below GW
    N_eff = max(0.0, P_06d + 0.6 * (W_footing_k + W_soil_k) - buoyant_footing_k)
    # Base friction angle = 2/3 * phi of bearing soil (or composite if improved? Load memo says:
    # "two thirds of the effective friction angle of the soil the footing bears on")
    delta_deg = (2.0 / 3.0) * phi_deg
    V_base_fric = N_eff * math.tan(math.radians(delta_deg))

    # Passive resistance on embedded vertical face per EM 1110-2-2502 Eq. 3-33 & 3-34
    # Horizontal top surface, delta_wall = 0 -> alpha = 45 - phi/2, Kp = tan^2(45 + phi/2)
    # Vertical face height = thickness_ft (from df_ft - thickness_ft to df_ft)
    # Using Stratum I properties around embedded face (or bearing stratum if in II)
    z1 = max(0.0, df_ft - thickness_ft)
    z2 = df_ft
    phi_face = math.radians(phi_deg)
    kp_face = math.tan(math.pi / 4.0 + phi_face / 2.0) ** 2
    c_face = props["c_ksf"]
    # Vertical effective stress at z1 and z2
    sig1 = effective_overburden_ksf(pad, sta_ft, z1)
    sig2 = effective_overburden_ksf(pad, sta_ft, z2)
    # Passive pressure p_p(z) = sig'(z)*Kp + 2*c*sqrt(Kp) (Rankine/EM 1110-2-2502 Eq 3-33 with wall friction=0)
    pp_avg_ksf = 0.5 * (sig1 + sig2) * kp_face + 2.0 * c_face * math.sqrt(kp_face)
    # Width of vertical face resisting sliding along X is B_ft (if L is along X)
    # Note: Even if L were along X, B_ft < L_ft so using B_ft is strictly conservative!
    Pp_total_k = pp_avg_ksf * thickness_ft * B_ft
    V_passive_allow = 0.5 * Pp_total_k
    sliding_fs = (V_base_fric + V_passive_allow) / Hx

    # --- 2) OVERTURNING / ECCENTRICITY (D + L + W) ---
    rx_dlw = P.REACTIONS[pad]["W1"]["SERVICE_D_PLUS_L_PLUS_W"]
    Q_dlw = rx_dlw["P"] + W_footing_k + W_soil_k - buoyant_footing_k
    M_base_dlw = rx_dlw["My"] + rx_dlw["Hx"] * thickness_ft
    eccentricity_ft = M_base_dlw / Q_dlw
    eccentricity_in = eccentricity_ft * 12.0

    # --- 3) UPLIFT (0.6D + W) ---
    rx_dead = P.REACTIONS[pad]["W1"]["DEAD_ONLY"]
    rx_up = P.REACTIONS[pad]["W1"]["UPLIFT_W"]
    D_k = rx_dead["P"]
    W_up_k = abs(rx_up["P"])
    R_uplift = 0.6 * (W_footing_k + W_soil_k + D_k) - buoyant_footing_k
    uplift_fs = R_uplift / W_up_k

    return {
        "sliding_fs": sliding_fs,
        "sliding_base_only_fs": V_base_fric / Hx,
        "eccentricity_in": eccentricity_in,
        "eccentricity_L_limit_in": (L_ft * 12.0) / 6.0,
        "eccentricity_B_limit_in": (B_ft * 12.0) / 6.0,
        "uplift_fs": uplift_fs,
        "W_footing_k": W_footing_k,
        "W_soil_k": W_soil_k,
    }


# ==============================================================================
# 6. STRUCTURAL DESIGN (ACI 318-19 VIA UFC 3-301-01)
# ==============================================================================
def required_structural_design(tag, B_in, L_in, thickness_in, fc_psi, Pu_kips):
    """Check one-way shear, two-way punching shear, flexure, and select min compliant bar/spacing."""
    d_in = thickness_in - P.EFFECTIVE_DEPTH_DEDUCTION_IN
    if d_in <= 0:
        return {"ok": False, "reason": "d<=0"}

    qu_psi = (Pu_kips * 1000.0) / (B_in * L_in)
    # Size effect factor lambda_s per ACI 318-19 22.5.5.1.3 (conservative <= 1.0)
    lam_s = min(1.0, math.sqrt(2.0 / (1.0 + d_in / 10.0)))
    sqrt_fc = math.sqrt(fc_psi)

    # 1) Two-way punching shear (columns F1..F5)
    two_way_ok = True
    punch_ratio = 0.0
    if tag != "W1":
        c = float(P.COL_DIM_IN[tag])
        b0 = 4.0 * (c + d_in)
        crit_area = (c + d_in) ** 2
        if crit_area >= B_in * L_in:
            Vu2 = 0.0
        else:
            Vu2 = (Pu_kips * 1000.0) * (1.0 - crit_area / (B_in * L_in))
        # beta = 1.0 for square column, alpha_s = 40 -> min(4, 2+4/1=6, 2+40*d/b0)
        vc_coef = min(4.0, 2.0 + 40.0 * d_in / b0)
        phi_Vc2 = P.PHI_SHEAR * vc_coef * lam_s * sqrt_fc * b0 * d_in
        punch_ratio = Vu2 / phi_Vc2 if phi_Vc2 > 0 else 999.0
        two_way_ok = (Vu2 <= phi_Vc2 + 1e-6)

    # 2) One-way beam shear (both directions)
    if tag == "W1":
        cB, cL = float(P.WALL_THICKNESS_IN), float(P.WALL_LENGTH_IN)
    else:
        cB = cL = float(P.COL_DIM_IN[tag])

    # Direction B (cantilever = (B_in - cB)/2, strip width = L_in)
    cant_B = max(0.0, 0.5 * (B_in - cB) - d_in)
    Vu1_B = qu_psi * cant_B * L_in
    phi_Vc1_B = P.PHI_SHEAR * 2.0 * lam_s * sqrt_fc * L_in * d_in
    r1_B = Vu1_B / phi_Vc1_B if phi_Vc1_B > 0 else 999.0

    # Direction L (cantilever = (L_in - cL)/2, strip width = B_in)
    cant_L = max(0.0, 0.5 * (L_in - cL) - d_in)
    Vu1_L = qu_psi * cant_L * B_in
    phi_Vc1_L = P.PHI_SHEAR * 2.0 * lam_s * sqrt_fc * B_in * d_in
    r1_L = Vu1_L / phi_Vc1_L if phi_Vc1_L > 0 else 999.0

    one_way_ok = (r1_B <= 1.0 + 1e-6) and (r1_L <= 1.0 + 1e-6)
    shear_ok = two_way_ok and one_way_ok

    # 3) Flexure per 12-in strip
    cant_flex_B = max(0.0, 0.5 * (B_in - cB))
    cant_flex_L = max(0.0, 0.5 * (L_in - cL))
    cant_flex = max(cant_flex_B, cant_flex_L)
    # Mu per inch of width (lb-in / in)
    Mu_per_in = 0.5 * qu_psi * (cant_flex ** 2)
    # Mu = phi * As * fy * (d - As*fy / (1.7 * fc * 1)) -> solve quadratic for As_per_in
    if Mu_per_in > 0:
        # 0.9 * fy / (1.7 * fc) * As^2 - 0.9 * fy * d * As + Mu = 0
        # Let Ru = Mu / (phi * 1 * d^2)
        Ru = Mu_per_in / (P.PHI_FLEXURE * (d_in ** 2))
        disc = 1.0 - (2.0 * Ru) / (0.85 * fc_psi)
        if disc <= 0:
            return {"ok": False, "reason": "flexure_compression_limit"}
        rho_flex_d = (0.85 * fc_psi / P.FY_PSI) * (1.0 - math.sqrt(disc))
        As_flex_per_in = rho_flex_d * d_in
    else:
        As_flex_per_in = 0.0

    rho_flex_gross = As_flex_per_in / thickness_in
    rho_min = max(P.MIN_RHO_PROJECT, P.MIN_RHO_THICK_3FT if thickness_in > 36 else 0.0)
    rho_req = max(rho_min, rho_flex_gross)
    As_req_per_in = rho_req * thickness_in

    # Select (bar_size, bar_spacing_in) that meets As_req_per_in with minimal excess
    best_bar = None
    for bsize in sorted(P.BAR_AREAS_IN2.keys()):
        Ab = P.BAR_AREAS_IN2[bsize]
        for sp in range(3, P.MAX_BAR_SPACING_IN + 1):
            As_prov = Ab / sp
            if As_prov >= As_req_per_in - 1e-9:
                rho_prov = As_prov / thickness_in
                cand = (rho_prov, bsize, sp)
                if best_bar is None or cand[0] < best_bar[0] - 1e-9 or (
                    abs(cand[0] - best_bar[0]) < 1e-9 and sp > best_bar[2]
                ):
                    best_bar = cand

    if best_bar is None:
        return {"ok": False, "reason": "no_bar_fits"}

    rho_prov, bar_size, bar_spacing = best_bar
    return {
        "ok": shear_ok,
        "shear_ok": shear_ok,
        "two_way_ok": two_way_ok,
        "one_way_ok": one_way_ok,
        "punch_ratio": punch_ratio,
        "one_way_ratio": max(r1_B, r1_L),
        "d_in": d_in,
        "rho_flex_gross": rho_flex_gross,
        "rho_req": rho_req,
        "rho_prov": rho_prov,
        "bar_size": bar_size,
        "bar_spacing_in": bar_spacing,
    }


def min_compliant_thickness(tag, B_in, L_in, fc_psi, Pu_kips):
    """Find smallest 3-in thickness >= 12 in that satisfies shear and flexure."""
    h = P.MIN_FOOTING_THICKNESS_IN
    while h <= 120:
        res = required_structural_design(tag, B_in, L_in, h, fc_psi, Pu_kips)
        if res.get("ok"):
            return h, res
        h += P.DIM_INCREMENT_IN
    return None, None


# ==============================================================================
# 7. COST MODEL
# ==============================================================================
def footing_excavation_cy(B_ft, L_ft, df_ft, slope_mode="above_4ft"):
    """Neat excavation prism volume in CY with 1 ft working room each side.
    Open-cut side slope 1.5H:1V required below 4.0 ft below finished grade.
    """
    B0 = B_ft + 2.0 * P.EXCAVATION_WORKING_ROOM_FT
    L0 = L_ft + 2.0 * P.EXCAVATION_WORKING_ROOM_FT
    if df_ft <= P.OPEN_CUT_SLOPE_THRESHOLD_FT + 1e-9:
        v_cf = B0 * L0 * df_ft
    else:
        s = P.OPEN_CUT_SLOPE_H_PER_V
        if slope_mode == "above_4ft":
            # Bottom 4 ft vertical (B0 x L0), upper (df - 4) sloped at 1.5H:1V
            h_sl = df_ft - P.OPEN_CUT_SLOPE_THRESHOLD_FT
            Bt = B0 + 2.0 * s * h_sl
            Lt = L0 + 2.0 * s * h_sl
            Bm = 0.5 * (B0 + Bt)
            Lm = 0.5 * (L0 + Lt)
            v_cf = B0 * L0 * P.OPEN_CUT_SLOPE_THRESHOLD_FT + (h_sl / 6.0) * (B0 * L0 + 4.0 * Bm * Lm + Bt * Lt)
        elif slope_mode == "full_depth":
            Bt = B0 + 2.0 * s * df_ft
            Lt = L0 + 2.0 * s * df_ft
            Bm = 0.5 * (B0 + Bt)
            Lm = 0.5 * (L0 + Lt)
            v_cf = (df_ft / 6.0) * (B0 * L0 + 4.0 * Bm * Lm + Bt * Lt)
        else:
            raise ValueError(slope_mode)
    return v_cf / 27.0


def footing_cost_usd(B_in, L_in, h_in, df_in, fc_psi, rho, pier_count=0, pier_depth_ft=0, slope_mode="above_4ft"):
    B_ft = B_in / 12.0
    L_ft = L_in / 12.0
    h_ft = h_in / 12.0
    df_ft = df_in / 12.0

    v_conc_cy = (B_ft * L_ft * h_ft) / 27.0
    v_exc_cy = footing_excavation_cy(B_ft, L_ft, df_ft, slope_mode=slope_mode)
    v_backfill_cy = max(0.0, v_exc_cy - v_conc_cy)
    w_steel_lb = 2.0 * rho * (B_ft * L_ft * h_ft) * P.GAMMA_STEEL_PCF

    c_conc = v_conc_cy * P.CONCRETE_PRICE_PER_CY[fc_psi]
    c_steel = w_steel_lb * P.REBAR_PRICE_PER_LB
    c_exc = v_exc_cy * P.EXCAVATION_PRICE_PER_CY
    c_back = v_backfill_cy * P.BACKFILL_PRICE_PER_CY

    c_pier = 0.0
    c_plat = 0.0
    if pier_count > 0:
        c_pier = pier_count * pier_depth_ft * P.RAP_PRICE_PER_LF_USD
        c_plat = ((B_ft * L_ft) / 9.0) * P.RAP_PLATFORM_PRICE_PER_SY_USD

    return {
        "total": c_conc + c_steel + c_exc + c_back + c_pier + c_plat,
        "concrete": c_conc,
        "rebar": c_steel,
        "excavation": c_exc,
        "backfill": c_back,
        "pier": c_pier,
        "platform": c_plat,
    }


def pad_dewatering_days(pad, df_in):
    df_ft = df_in / 12.0
    dw_ft = P.PAD_GW_DEPTH_FT[pad]
    if df_ft <= dw_ft + 1e-9:
        return 0
    return int(math.ceil(P.DEWATERING_DAYS_PER_FT * (df_ft - dw_ft)))
