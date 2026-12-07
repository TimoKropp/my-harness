"""
Exact EnergyPlus psychrometric routines (from vendor_data/EnergyPlus_src_Psychrometrics.hh & .cc)
and water density formula (from DC-02 paragraph 7).
"""
import math

KELVIN = 273.15
TRIPLE_POINT_K = 273.16


def _f6(x, a0, a1, a2, a3, a4, a5):
    return a0 + x * (a1 + x * (a2 + x * (a3 + x * (a4 + x * a5))))


def _f7(x, a0, a1, a2, a3, a4, a5, a6):
    return a0 + x * (a1 + x * (a2 + x * (a3 + x * (a4 + x * (a5 + x * a6)))))


def psy_psat_fn_temp(T_C: float) -> float:
    Tkel = T_C + KELVIN
    if Tkel < 173.15:
        return 0.001405102123874164
    elif Tkel < TRIPLE_POINT_K:
        c1, c2, c3, c4, c5, c6, c7 = (
            -5674.5359, 6.3925247, -0.9677843e-2, 0.62215701e-6,
            0.20747825e-8, -0.9484024e-12, 4.1635019
        )
        return math.exp(c1 / Tkel + c2 + Tkel * (c3 + Tkel * (c4 + Tkel * (c5 + c6 * Tkel))) + c7 * math.log(Tkel))
    elif Tkel <= 473.15:
        c8, c9, c10, c11, c12, c13 = (
            -5800.2206, 1.3914993, -0.048640239, 0.41764768e-4,
            -0.14452093e-7, 6.5459673
        )
        return math.exp(c8 / Tkel + c9 + Tkel * (c10 + Tkel * (c11 + Tkel * c12)) + c13 * math.log(Tkel))
    else:
        return 1555073.745636215


def psy_w_fn_tdb_rh_pb(Tdb_C: float, RH: float, Pb_Pa: float) -> float:
    p_dew = RH * psy_psat_fn_temp(Tdb_C)
    W = p_dew * 0.62198 / max(Pb_Pa - p_dew, 1000.0)
    return max(W, 1.0e-5)


def psy_w_fn_tdb_twb_pb(Tdb_C: float, Twb_in_C: float, Pb_Pa: float) -> float:
    Twb = min(Twb_in_C, Tdb_C)
    pwet = psy_psat_fn_temp(Twb)
    wet = 0.62198 * pwet / (Pb_Pa - pwet)
    W = ((2501.0 - 2.381 * Twb) * wet - (Tdb_C - Twb)) / (2501.0 + 1.805 * Tdb_C - 4.186 * Twb)
    if W < 0.0:
        return psy_w_fn_tdb_rh_pb(Tdb_C, 0.0001, Pb_Pa)
    return W


def psy_h_fn_tdb_w(Tdb_C: float, W: float) -> float:
    return 1.00484e3 * Tdb_C + max(W, 1.0e-5) * (2.50094e6 + 1.85895e3 * Tdb_C)


def psy_h_fn_tdb_rh_pb(Tdb_C: float, RH: float, Pb_Pa: float) -> float:
    W = max(psy_w_fn_tdb_rh_pb(Tdb_C, RH, Pb_Pa), 1.0e-5)
    return psy_h_fn_tdb_w(Tdb_C, W)


def psy_rho_air_fn_pb_tdb_w(Pb_Pa: float, Tdb_C: float, W: float) -> float:
    return Pb_Pa / (287.0 * (Tdb_C + KELVIN) * (1.0 + 1.6077687 * max(W, 1.0e-5)))


def psy_w_fn_tdb_h(Tdb_C: float, H_J_kg: float) -> float:
    W = (H_J_kg - 1.00484e3 * Tdb_C) / (2.50094e6 + 1.85895e3 * Tdb_C)
    return max(W, 1.0e-5)


def psy_tsat_fn_h_pb(H_J_kg: float, Pb_Pa: float) -> float:
    HH = H_J_kg + 1.78637e4
    Hloc = max(0.00001, H_J_kg) if H_J_kg >= 0.0 else min(-0.00001, H_J_kg)
    case_range = [-4.24e4, -2.2138e4, -6.7012e2, 2.7297e4, 7.5222e4, 1.8379e5, 4.7577e5, 1.5445e6, 3.8353e6, 4.5866e7]
    beg, end = 0, 9
    while beg + 1 < end:
        mid = (beg + end) >> 1
        if HH > case_range[mid]:
            beg = mid
        else:
            end = mid
    case_idx = beg + 1
    if case_idx == 1:
        HH = max(HH, -4.24e4)
        T = _f6(HH, -19.44, 8.53675e-4, -5.12637e-9, -9.85546e-14, -1.00102e-18, -4.2705e-24)
    elif case_idx == 2:
        T = _f6(HH, -1.94224e1, 8.5892e-4, -4.50709e-9, -6.19492e-14, 8.71734e-20, 8.73051e-24)
    elif case_idx == 3:
        T = _f6(HH, -1.94224e1, 8.59061e-4, -4.4875e-9, -5.76696e-14, 7.72217e-19, 3.97894e-24)
    elif case_idx == 4:
        T = _f6(HH, -2.01147e1, 9.04936e-4, -6.83305e-9, 2.3261e-14, 7.27237e-20, -6.31939e-25)
    elif case_idx == 5:
        T = _f6(HH, -1.82124e1, 8.31683e-4, -6.16461e-9, 3.06411e-14, -8.60964e-20, 1.03003e-25)
    elif case_idx == 6:
        T = _f6(HH, -1.29419, 3.88538e-4, -1.30237e-9, 2.78254e-15, -3.27225e-21, 1.60969e-27)
    elif case_idx == 7:
        T = _f6(HH, 2.39214e1, 1.27519e-4, -1.52089e-10, 1.1043e-16, -4.33919e-23, 7.05296e-30)
    elif case_idx == 8:
        T = _f6(HH, 4.88446e1, 3.85534e-5, -1.78805e-11, 4.87224e-18, -7.15283e-25, 4.36246e-32)
    else:
        HH = min(HH, 4.5866e7)
        T = _f7(HH, 7.60565e11, 5.80534e4, -7.36433e-3, 5.11531e-10, -1.93619e-17, 3.70511e-25, -2.77313e-33)

    if abs(Pb_Pa - 1.0133e5) / 1.0133e5 > 0.01:
        T1 = T
        H1 = psy_h_fn_tdb_w(T1, psy_w_fn_tdb_twb_pb(T1, T1, Pb_Pa))
        Y1 = H1 - Hloc
        if abs(Y1 / Hloc) <= 0.1e-4:
            T = T1
        else:
            T2 = T1 * 0.9
            for _ in range(31):
                H2 = psy_h_fn_tdb_w(T2, psy_w_fn_tdb_twb_pb(T2, T2, Pb_Pa))
                Y2 = H2 - Hloc
                if abs(Y2 / Hloc) <= 0.1e-4 or Y2 == Y1:
                    T = T2
                    break
                TN = T2 - Y2 / (Y2 - Y1) * (T2 - T1)
                T1, T2, Y1 = T2, TN, Y2
    return T


def water_density_kg_m3(T_C: float) -> float:
    """DC-02 paragraph 7 water density equation."""
    T = max(T_C, 4.0)
    return 1000.0 * (1.0 - (T + 288.9414) / (508929.2 * (T + 68.12963)) * (T - 3.9863) ** 2)
