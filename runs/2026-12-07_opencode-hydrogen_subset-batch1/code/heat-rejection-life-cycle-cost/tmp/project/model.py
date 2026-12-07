"""
Simulation, water chemistry, physical constraint, and LCC model for
Papago Federal Center Condenser Water Heat Rejection Replacement.
"""
import math
import numpy as np
from scipy.optimize import brentq
import params
import psychro


def f_to_c(t_f: float) -> float:
    return (t_f - 32.0) * 5.0 / 9.0


def c_to_f(t_c: float) -> float:
    return t_c * 9.0 / 5.0 + 32.0


def df_to_dc(dt_f: float) -> float:
    return dt_f * 5.0 / 9.0


def dc_to_df(dt_c: float) -> float:
    return dt_c * 9.0 / 5.0


def eval_biquadratic(c, x: float, y: float) -> float:
    c0, c1, c2, c3, c4, c5, xmin, xmax, ymin, ymax = c
    xc = min(max(x, xmin), xmax)
    yc = min(max(y, ymin), ymax)
    return c0 + xc * (c1 + xc * c2) + yc * (c3 + yc * c4) + xc * yc * c5


def eval_quadratic(c, x: float) -> float:
    c0, c1, c2, xmin, xmax = c
    xc = min(max(x, xmin), xmax)
    return c0 + xc * (c1 + xc * c2)


def plant_block_load_tons(plant_key: str, db_F: float) -> float:
    p = params.PLANTS[plant_key]
    return float(np.interp(db_F, p["load_profile_db_F"], p["load_profile_tons"]))


def chiller_avail_cap_tons(plant_key: str, lcwt_F: float, ecwt_F: float) -> float:
    p = params.PLANTS[plant_key]
    cap_ft = eval_biquadratic(p["chiller_capft"], f_to_c(lcwt_F), f_to_c(ecwt_F))
    cap_ft = max(0.0, cap_ft)
    return (p["chiller_ref_cap_W"] * cap_ft) / params.W_PER_TON


def chiller_operating_point(plant_key: str, lcwt_F: float, ecwt_F: float, load_tons: float, n_on: int):
    p = params.PLANTS[plant_key]
    lcwt_C = f_to_c(lcwt_F)
    ecwt_C = f_to_c(ecwt_F)
    cap_ft = max(0.0, eval_biquadratic(p["chiller_capft"], lcwt_C, ecwt_C))
    avail_cap_W = p["chiller_ref_cap_W"] * cap_ft

    q_evap_W = (load_tons / n_on) * params.W_PER_TON
    if avail_cap_W > 0.0:
        plr = min(max(0.0, q_evap_W / avail_cap_W), p["chiller_max_plr"])
    else:
        plr = 0.0

    q_evap_actual_W = avail_cap_W * plr
    if plr < p["chiller_min_plr"]:
        frac = min(1.0, plr / p["chiller_min_plr"])
    else:
        frac = 1.0

    plr_eval = max(plr, p["chiller_min_unloading"]) if avail_cap_W > 0.0 else 0.0
    false_load_W = max(0.0, avail_cap_W * plr_eval * frac - q_evap_actual_W)
    if false_load_W < 1e-4:
        false_load_W = 0.0

    eir_ft = max(0.0, eval_biquadratic(p["chiller_eirft"], lcwt_C, ecwt_C))
    eir_fplr = max(0.0, eval_quadratic(p["chiller_eirfplr"], plr_eval))

    power_W = (avail_cap_W / p["chiller_ref_cop"]) * eir_fplr * eir_ft * frac
    q_cond_W = power_W + q_evap_actual_W + false_load_W

    return {
        "avail_cap_tons_total": n_on * avail_cap_W / params.W_PER_TON,
        "plr": plr,
        "chiller_kW": n_on * power_W / 1000.0,
        "q_cond_W": n_on * q_cond_W,
        "q_cond_btuh": n_on * q_cond_W / params.W_PER_BTUH,
    }


def pump_kw(plant_key: str, cw_flow_gpm: float, n_on: int) -> float:
    p = params.PLANTS[plant_key]
    q_pump = cw_flow_gpm / n_on
    h_ft = p["pump_h_static_ft"] + (p["pump_h_pipe_ft"] + p["pump_h_cond_ft"]) * (q_pump / p["pump_q_ref_gpm"]) ** 2
    shaft_hp = q_pump * h_ft / (3960.0 * p["pump_eta"])
    return n_on * shaft_hp * params.KW_PER_HP / p["pump_motor_eta"]


def yorkcalc_approach_C(wfr: float, afr: float, twb_C: float, tr_C: float) -> float:
    c = params.YORKCALC_COEFFS
    ff = wfr / afr
    t = twb_C
    r = tr_C
    return (
        c[0] + c[1] * t + c[2] * t * t
        + c[3] * r + c[4] * t * r + c[5] * t * t * r
        + c[6] * r * r + c[7] * t * r * r + c[8] * t * t * r * r
        + c[9] * ff + c[10] * t * ff + c[11] * t * t * ff
        + c[12] * r * ff + c[13] * t * r * ff + c[14] * t * t * r * ff
        + c[15] * r * r * ff + c[16] * t * r * r * ff + c[17] * t * t * r * r * ff
        + c[18] * ff * ff + c[19] * t * ff * ff + c[20] * t * t * ff * ff
        + c[21] * r * ff * ff + c[22] * t * r * ff * ff + c[23] * t * t * r * ff * ff
        + c[24] * r * r * ff * ff + c[25] * t * r * r * ff * ff + c[26] * t * t * r * r * ff * ff
    )


def tower_outlet_temp_C(wfr: float, afr: float, twb_C: float, water_in_C: float) -> float:
    """Matches EnergyPlus CoolingTower::calculateVariableTowerOutletTemp."""
    twb_cap = min(max(twb_C, params.YORKCALC_LIMITS["min_twb_C"]), params.YORKCALC_LIMITS["max_twb_C"])
    wfr_cap = min(max(wfr, params.YORKCALC_LIMITS["min_wfr"]), params.YORKCALC_LIMITS["max_wfr"])
    max_r = params.YORKCALC_LIMITS["max_range_C"]

    def res(tr_c):
        ta_c = yorkcalc_approach_C(wfr_cap, afr, twb_cap, tr_c)
        return (twb_cap + ta_c + tr_c) - water_in_C

    f_lo = res(0.001)
    f_hi = res(max_r)
    if f_lo * f_hi <= 0.0:
        tr_sol = brentq(res, 0.001, max_r, xtol=1e-6)
        return water_in_C - min(tr_sol, max_r)
    return water_in_C - max_r


def fan_high_speed_kw_per_cell(model_name: str, motor_tier: str) -> float:
    m = params.TOWER_MODELS[model_name]
    _, _, prem_eff, econ_eff, _ = params.MOTOR_DATA[m["motor_hp"]]
    eta_m = (prem_eff if motor_tier == "premium" else econ_eff) / 100.0
    return m["bhp"] * params.KW_PER_HP / (eta_m * params.VFD_EFFICIENCY)


def calc_evaporation_gpm(
    method: str,
    q_tower_W: float,
    cw_flow_gpm: float,
    range_F: float,
    wb_F: float,
    db_F: float,
    air_flow_ratio: float,
    cells_on: int,
    cell_design_cfm: float,
    pb_Pa: float,
) -> float:
    if method == "SATURATED-EXIT":
        if air_flow_ratio <= 0.0 or q_tower_W <= 0.0:
            return 0.0
        tdb_C = f_to_c(db_F)
        twb_C = f_to_c(wb_F)
        w_in = psychro.psy_w_fn_tdb_twb_pb(tdb_C, twb_C, pb_Pa)
        rho_air = psychro.psy_rho_air_fn_pb_tdb_w(pb_Pa, tdb_C, w_in)
        air_vol_m3_s = air_flow_ratio * cell_design_cfm * cells_on * 0.00047194745
        m_air_kg_s = air_vol_m3_s * rho_air
        if m_air_kg_s <= 0.0:
            return 0.0
        h_in = psychro.psy_h_fn_tdb_rh_pb(twb_C, 1.0, pb_Pa)
        h_out = h_in + q_tower_W / m_air_kg_s
        t_sat_out_C = psychro.psy_tsat_fn_h_pb(h_out, pb_Pa)
        w_out = psychro.psy_w_fn_tdb_h(t_sat_out_C, h_out)
        q_in = w_in / (1.0 + w_in)
        q_out = w_out / (1.0 + w_out)
        t_air_avg_C = max((tdb_C + t_sat_out_C) / 2.0, 4.0)
        rho_w = psychro.water_density_kg_m3(t_air_avg_C)
        evap_m3_s = max(0.0, m_air_kg_s * (q_out - q_in) / rho_w)
        return evap_m3_s * 15850.323141489
    elif method == "LOSS-FACTOR":
        return 0.001 * cw_flow_gpm * range_F
    else:
        raise ValueError(f"Unknown evap method: {method}")


def calc_psi_at_cwr(coc: float, cwr_F: float) -> float:
    tds = params.MAKEUP_TDS_PPM * coc
    ca_hard = params.MAKEUP_CA_HARDNESS_PPM * coc
    ta = params.CIRCULATING_M_ALK_PPM
    A = (math.log10(tds) - 1.0) / 10.0
    B = float(np.interp(cwr_F, params.FACTOR_B_TEMP_F, params.FACTOR_B_VALS))
    C = math.log10(ca_hard) - 0.4
    D = math.log10(ta)
    pHs = 9.30 + A + B - (C + D)
    pHeq = 1.485 * math.log10(ta) + 4.54
    return 2.0 * pHs - pHeq


def max_allowable_coc(cwr_F: float) -> float:
    c_silica = params.SILICA_SOLUBILITY_LIMIT_PPM / params.MAKEUP_SILICA_PPM  # 9.375
    # Solve calc_psi_at_cwr(coc, cwr_F) = 5.60
    if calc_psi_at_cwr(1.0, cwr_F) < params.PSI_MIN_WARRANTED:
        return 1.0
    if calc_psi_at_cwr(c_silica, cwr_F) >= params.PSI_MIN_WARRANTED:
        return c_silica
    return float(brentq(lambda c: calc_psi_at_cwr(c, cwr_F) - params.PSI_MIN_WARRANTED, 1.0, c_silica, xtol=1e-6))


def simulate_operating_point(
    plant_key: str,
    model_name: str,
    n_cells_installed: int,
    gpm_total_design: float,
    cws_min_F: float,
    cws_offset_F: float,
    eliminator: str,
    motor_tier: str,
    coc: float,
    evap_method: str,
    wb_F: float,
    db_F: float,
    load_tons: float,
    pb_Pa: float,
    force_all_chillers: bool = False,
    cells_override: int = None,
    force_full_fan: bool = False,
):
    """
    Simulate one steady-state operating point (DesignPoint, Redundancy, or an OffDesign bin).
    """
    p = params.PLANTS[plant_key]
    m = params.TOWER_MODELS[model_name]
    lcwt_F = p["design_lcwt_F"]
    n_ch_total = p["n_chillers"]
    gpm_per_chiller = gpm_total_design / n_ch_total
    nom_gpm = m["nom_gpm"]
    eff_min_cell_gpm = max(m["min_gpm"], params.YORKCALC_LIMITS["min_wfr"] * nom_gpm)
    max_cell_gpm = min(m["max_gpm"], params.YORKCALC_LIMITS["max_wfr"] * nom_gpm)

    t_set_F = max(cws_min_F, wb_F + cws_offset_F, p["chiller_min_ecwt_F"])
    t_set_C = f_to_c(t_set_F)
    twb_C = f_to_c(wb_F)
    twb_cap_C = min(max(twb_C, params.YORKCALC_LIMITS["min_twb_C"]), params.YORKCALC_LIMITS["max_twb_C"])

    hs_fan_kw_per_cell = fan_high_speed_kw_per_cell(model_name, motor_tier)

    def solve_for_chiller_count(n_ch_on: int):
        cw_flow_gpm = gpm_per_chiller * n_ch_on
        if cells_override is not None:
            cells_on = cells_override
        else:
            # DC-02 6.6: all cells unless per-cell flow < eff_min_cell_gpm
            if cw_flow_gpm / n_cells_installed >= eff_min_cell_gpm - 1e-9:
                cells_on = n_cells_installed
            else:
                cells_on = max(1, int(math.floor(cw_flow_gpm / eff_min_cell_gpm + 1e-9)))
        cell_gpm = cw_flow_gpm / cells_on
        wfr = cell_gpm / nom_gpm
        wfr_cap = min(max(wfr, params.YORKCALC_LIMITS["min_wfr"]), params.YORKCALC_LIMITS["max_wfr"])

        # Solve full fan speed CWS
        def full_speed_res(cws_f_guess):
            ch = chiller_operating_point(plant_key, lcwt_F, cws_f_guess, load_tons, n_ch_on)
            rng_f = ch["q_cond_btuh"] / (500.0 * cw_flow_gpm)
            rng_c = min(max(df_to_dc(rng_f), params.YORKCALC_LIMITS["min_range_C"]), params.YORKCALC_LIMITS["max_range_C"])
            app_c = yorkcalc_approach_C(wfr_cap, 1.0, twb_cap_C, rng_c)
            cws_out_f = c_to_f(twb_cap_C + app_c)
            return cws_out_f - cws_f_guess

        # Fixed point / brentq for full fan speed CWS
        cws_full_F = float(brentq(full_speed_res, 35.0, 140.0, xtol=1e-6))

        if force_full_fan or cws_full_F > t_set_F:
            # Full speed, setpoint not met (or forced full speed)
            cws_F = cws_full_F
            ch = chiller_operating_point(plant_key, lcwt_F, cws_F, load_tons, n_ch_on)
            range_F = ch["q_cond_btuh"] / (500.0 * cw_flow_gpm)
            cwr_F = cws_F + range_F
            afr = 1.0
            fan_plr = 1.0
            fan_kw = cells_on * hs_fan_kw_per_cell
        else:
            # Setpoint IS met (held at t_set_F by fans or bypass)
            cws_F = t_set_F
            ch = chiller_operating_point(plant_key, lcwt_F, cws_F, load_tons, n_ch_on)
            range_F = ch["q_cond_btuh"] / (500.0 * cw_flow_gpm)
            cwr_F = cws_F + range_F
            cwr_C = f_to_c(cwr_F)
            range_C = df_to_dc(range_F)
            t_out_on_C = f_to_c(cws_full_F)
            # EnergyPlus free convection temp:
            t_out_off_C = cwr_C - params.FREE_CONV_AIR_FLOW_RATIO * (cwr_C - t_out_on_C)
            if t_out_off_C <= t_set_C:
                fan_plr = 0.0
                afr = params.FREE_CONV_AIR_FLOW_RATIO
                fan_kw = 0.0
            else:
                t_out_min_C = tower_outlet_temp_C(wfr_cap, params.MIN_AIR_FLOW_RATIO, twb_cap_C, cwr_C)
                if t_out_min_C <= t_set_C:
                    cyc = (t_out_off_C - t_set_C) / max(t_out_off_C - t_out_min_C, 1e-9)
                    cyc = min(max(cyc, 0.0), 1.0)
                    fan_plr = cyc
                    afr = cyc * params.MIN_AIR_FLOW_RATIO + (1.0 - cyc) * params.FREE_CONV_AIR_FLOW_RATIO
                    fan_kw = cells_on * hs_fan_kw_per_cell * (params.MIN_AIR_FLOW_RATIO ** 3) * cyc
                else:
                    # Modulate between 0.30 and 1.0
                    ta_target_C = t_set_C - twb_C
                    def mod_res(afr_g):
                        return yorkcalc_approach_C(wfr_cap, afr_g, twb_cap_C, range_C) - ta_target_C
                    f_min = mod_res(params.MIN_AIR_FLOW_RATIO)
                    f_max = mod_res(1.0)
                    if f_min * f_max <= 0.0:
                        afr = float(brentq(mod_res, params.MIN_AIR_FLOW_RATIO, 1.0, xtol=1e-6))
                    elif f_max > 0.0:
                        afr = 1.0
                    else:
                        afr = params.MIN_AIR_FLOW_RATIO
                    fan_plr = 1.0
                    fan_kw = cells_on * hs_fan_kw_per_cell * (afr ** 3)

        p_kw = pump_kw(plant_key, cw_flow_gpm, n_ch_on)
        total_kw = ch["chiller_kW"] + fan_kw + p_kw

        # Water balance
        evap_gpm = calc_evaporation_gpm(
            evap_method, ch["q_cond_W"], cw_flow_gpm, range_F,
            wb_F, db_F, afr, cells_on, m["cfm"], pb_Pa
        )
        drift_frac = params.DRIFT_ELIMINATORS[eliminator]["rate_pct"] / 100.0
        drift_gpm = (gpm_total_design / n_cells_installed) * cells_on * drift_frac * afr
        bd_gpm = max(0.0, evap_gpm / (coc - 1.0) - drift_gpm)
        makeup_gpm = evap_gpm + drift_gpm + bd_gpm

        # Also SATURATED-EXIT water balance (needed by EC-01 Sec 6 for LCC pricing)
        if evap_method == "SATURATED-EXIT":
            evap_sat_gpm, bd_sat_gpm, makeup_sat_gpm = evap_gpm, bd_gpm, makeup_gpm
        else:
            evap_sat_gpm = calc_evaporation_gpm(
                "SATURATED-EXIT", ch["q_cond_W"], cw_flow_gpm, range_F,
                wb_F, db_F, afr, cells_on, m["cfm"], pb_Pa
            )
            bd_sat_gpm = max(0.0, evap_sat_gpm / (coc - 1.0) - drift_gpm)
            makeup_sat_gpm = evap_sat_gpm + drift_gpm + bd_sat_gpm

        lg_ratio = wfr_cap / afr if afr > 0 else 999.0

        return {
            "ChillersOn": n_ch_on,
            "CellsOn": cells_on,
            "CWFlow_gpm": cw_flow_gpm,
            "CellGPM": cell_gpm,
            "WFR": wfr,
            "AirFlowRatio": afr,
            "FanPLR": fan_plr,
            "Range_F": range_F,
            "Approach_F": cws_F - wb_F,
            "CWS_F": cws_F,
            "CWR_F": cwr_F,
            "HeatRejection_BTUH": ch["q_cond_btuh"],
            "AvailCap_tons": ch["avail_cap_tons_total"],
            "ChillerPLR": ch["plr"],
            "ChillerkW": ch["chiller_kW"],
            "FankW": fan_kw,
            "PumpkW": p_kw,
            "TotalkW": total_kw,
            "Evap_gpm": evap_gpm,
            "Drift_gpm": drift_gpm,
            "Blowdown_gpm": bd_gpm,
            "Makeup_gpm": makeup_gpm,
            "Blowdown_sat_gpm": bd_sat_gpm,
            "Makeup_sat_gpm": makeup_sat_gpm,
            "LG_ratio": lg_ratio,
        }

    if force_all_chillers:
        return solve_for_chiller_count(n_ch_total)

    # DC-02 6.5: smallest number of chillers whose available capacity >= load_tons
    chosen = None
    for n_ch in range(1, n_ch_total + 1):
        res = solve_for_chiller_count(n_ch)
        chosen = res
        if res["AvailCap_tons"] >= load_tons - 1e-6:
            break
    return chosen


def calc_investment_usd(model_name: str, n_cells: int, material: str, eliminator: str, motor_tier: str) -> dict:
    m = params.TOWER_MODELS[model_name]
    mat = params.MATERIALS[material]
    de = params.DRIFT_ELIMINATORS[eliminator]
    base = m["base_price"]
    mat_add = base * mat["frac_adder"]
    de_add = de["adder"]
    mot_add = m["prem_motor_adder"] if motor_tier == "premium" else 0.0
    equip_per_cell = base + mat_add + de_add + mot_add
    rigging_per_cell = m["op_wt"] * params.RIGGING_USD_PER_LB
    conn_per_cell = params.CONNECTION_USD_PER_CELL
    installed_per_cell = equip_per_cell + rigging_per_cell + conn_per_cell
    total_inv = n_cells * installed_per_cell + params.CONTROLS_USD_PER_PLANT
    return {
        "equip_per_cell": equip_per_cell,
        "installed_per_cell": installed_per_cell,
        "total_investment": total_inv,
    }


def water_upv_star() -> float:
    d = params.DOE_REAL_DISCOUNT_RATE
    i = params.IMPLIED_INFLATION_RATE
    e_nom = params.WATER_NOM_ESC
    e_real = (1.0 + e_nom) / (1.0 + i) - 1.0  # Fisher equation

    def upv_star(n):
        f = (1.0 + e_real) / (1.0 + d)
        return ((1.0 + e_real) / (d - e_real)) * (1.0 - f ** n)

    return upv_star(params.STUDY_PERIOD_YR) - upv_star(params.CONSTRUCTION_PERIOD_YR)


def calc_lcc(
    plant_key: str,
    model_name: str,
    n_cells: int,
    material: str,
    eliminator: str,
    motor_tier: str,
    annual_energy_kWh: float,
    peak_demand_kW: float,
    annual_makeup_sat_kgal: float,
    annual_bd_sat_kgal: float,
) -> dict:
    inv = calc_investment_usd(model_name, n_cells, material, eliminator, motor_tier)
    investment = inv["total_investment"]
    installed_cells = n_cells * inv["installed_per_cell"]

    # Annual costs (constant base-date dollars as of 1 Oct 2025)
    annual_energy_cost = (
        annual_energy_kWh * params.ELEC_ENERGY_USD_PER_KWH
        + 12.0 * peak_demand_kW * params.ELEC_DEMAND_USD_PER_KW_MO
    )
    annual_water_cost = (
        annual_makeup_sat_kgal * params.WATER_RATE_USD_PER_KGAL
        + annual_bd_sat_kgal * params.SEWER_RATE_USD_PER_KGAL
    )
    annual_om_cost = (
        annual_makeup_sat_kgal * params.TREATMENT_USD_PER_KGAL_MAKEUP
        + n_cells * params.MATERIALS[material]["maint_per_cell_yr"]
    )

    upv_elec = params.UPV_STAR_ELEC
    upv_water = water_upv_star()
    upv_nf = params.UPV_NONFUEL

    pv_energy = annual_energy_cost * upv_elec
    pv_water = annual_water_cost * upv_water
    pv_om = annual_om_cost * upv_nf

    # Replacement & Salvage (EC-01 Sec 7)
    d = params.DOE_REAL_DISCOUNT_RATE
    life = params.MATERIALS[material]["life_yr"]
    pv_rep = 0.0
    pv_salv = 0.0
    # Placed in service at t = CONSTRUCTION_PERIOD_YR (year 1)
    t_install = params.CONSTRUCTION_PERIOD_YR
    while t_install + life < params.STUDY_PERIOD_YR:
        t_rep = t_install + life
        spv_rep = 1.0 / ((1.0 + d) ** t_rep)
        pv_rep += installed_cells * spv_rep
        t_install = t_rep
    # Unexpired life at end of study period (t = STUDY_PERIOD_YR = 26)
    age_at_end = params.STUDY_PERIOD_YR - t_install
    if 0 < age_at_end < life:
        unexpired_frac = (life - age_at_end) / life
        spv_end = 1.0 / ((1.0 + d) ** params.STUDY_PERIOD_YR)
        pv_salv = installed_cells * unexpired_frac * spv_end

    lcc = investment + pv_energy + pv_water + pv_om + pv_rep - pv_salv
    return {
        "DiscountRate": d,
        "StudyPeriod_yr": params.STUDY_PERIOD_YR,
        "ConstructionPeriod_yr": params.CONSTRUCTION_PERIOD_YR,
        "UPVStarElectricity": upv_elec,
        "UPVStarWater": upv_water,
        "UPVNonFuel": upv_nf,
        "Investment_USD": investment,
        "AnnualEnergyCost_USD": annual_energy_cost,
        "AnnualWaterCost_USD": annual_water_cost,
        "AnnualOMCost_USD": annual_om_cost,
        "PVEnergy_USD": pv_energy,
        "PVWater_USD": pv_water,
        "PVOM_USD": pv_om,
        "PVReplacement_USD": pv_rep,
        "PVSalvage_USD": pv_salv,
        "LCC_USD": lcc,
    }
