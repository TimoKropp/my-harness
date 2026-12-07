import numpy as np

def stage_a_segment(panel_lengths, h_ft=28.0, t_in=8.0, fc_psi=6000.0,
                    n_conn=3, k_conn_kip_in=320.0, solid_frac=1.0):
    """
    DAP-2 Section 3 Stage A model of a wall segment.
    panel_lengths: list of panel lengths in feet.
    Returns:
      k_seg (kip/in), joint_shears (per kip), panel_moments (kip-in/kip), panel_axials (kip/kip)
    """
    n = len(panel_lengths)
    h = h_ft * 12.0  # in
    Ec = 57000.0 * np.sqrt(fc_psi) / 1000.0  # ksi
    Gc = Ec / 2.4  # ksi

    # Each panel i has 3 DOFs at top: (u_i, v_i, theta_i)
    # Wait: chord ties all u_i to a common u!
    # Let's assemble full 3*n DOF stiffness matrix (or condense directly):
    # Actually, for each panel i:
    # Local 3x3 flexibility for (u_i, v_i, theta_i):
    # u_i, theta_i are coupled by fuu, fu_theta, f_theta_theta; v_i is uncoupled kvv = EA/h
    K = np.zeros((3 * n, 3 * n))
    panel_K_locals = []
    for i, L_ft in enumerate(panel_lengths):
        L = L_ft * 12.0  # in
        A = t_in * L  # in^2
        Av = (5.0 / 6.0) * A
        Ig = t_in * (L ** 3) / 12.0  # in^4
        I_eff = 0.50 * Ig

        EI = Ec * I_eff * solid_frac
        GAv = Gc * Av * solid_frac
        EA = Ec * A  # axial stiffness uses gross area (check solid_frac? Wait: test both if spandrel)

        fuu = h**3 / (3.0 * EI) + h / GAv
        fut = h**2 / (2.0 * EI)
        ftt = h / EI
        F_bend = np.array([[fuu, fut], [fut, ftt]])
        K_bend = np.linalg.inv(F_bend)
        kvv = EA / h

        # Order: 0=u, 1=v, 2=theta
        Ki = np.zeros((3, 3))
        Ki[0, 0] = K_bend[0, 0]
        Ki[0, 2] = K_bend[0, 1]
        Ki[2, 0] = K_bend[1, 0]
        Ki[2, 2] = K_bend[1, 1]
        Ki[1, 1] = kvv
        panel_K_locals.append(Ki)

        idx = slice(3 * i, 3 * i + 3)
        K[idx, idx] += Ki

    # Joint springs between panel i and panel i+1:
    # slip = (v_i + theta_i * L_i/2) - (v_{i+1} - theta_{i+1} * L_{i+1}/2)
    k_j = n_conn * k_conn_kip_in
    b_list = []
    for i in range(n - 1):
        Li = panel_lengths[i] * 12.0
        Lj = panel_lengths[i + 1] * 12.0
        b = np.zeros(3 * n)
        b[3 * i + 1] = 1.0
        b[3 * i + 2] = Li / 2.0
        b[3 * (i + 1) + 1] = -1.0
        b[3 * (i + 1) + 2] = Lj / 2.0
        b_list.append(b)
        K += k_j * np.outer(b, b)

    # Tie all u_i to common u: transformation T of shape (3n, 1 + 2n)
    # Free DOFs: [u_common, v_0, theta_0, v_1, theta_1, ...]
    T = np.zeros((3 * n, 1 + 2 * n))
    for i in range(n):
        T[3 * i, 0] = 1.0  # u_i = u_common
        T[3 * i + 1, 1 + 2 * i] = 1.0
        T[3 * i + 2, 1 + 2 * i + 1] = 1.0

    K_red = T.T @ K @ T
    # Apply unit force F = [1, 0, 0, ...]
    rhs = np.zeros(1 + 2 * n)
    rhs[0] = 1.0
    q = np.linalg.solve(K_red, rhs)
    u_common = q[0]
    k_seg = 1.0 / u_common

    d_full = T @ q
    joint_shears = [k_j * (b @ d_full) for b in b_list]

    panel_moments = []
    panel_axials = []
    panel_shears = []
    for i in range(n):
        di = d_full[3 * i : 3 * i + 3]
        fi = panel_K_locals[i] @ di  # [V_i, N_i, M_top_i] applied at top of panel by chord/joints
        # Wait: at base of panel:
        # Shear at base = V_i = fi[0]
        # Axial force at base = N_i = fi[1] (tension positive if v_i > 0? Let's check sign!)
        # Moment at base = V_i * h - M_top_i (Wait: M_top_i from fi[2] is moment applied AT top on panel, so M_base = V_i*h + M_top_i? Let's check!)
        V_i, N_i, M_top_i = fi
        # If u > 0 and theta > 0 (top tilts right, clockwise? Wait: fuu = h^3/3EI, fut = h^2/2EI > 0 means +theta is in same sense as +du/dz! So M_top*h opposes? No, M_base = V_i * h + M_top_i because if M_top = 0, V_i = 3EI/h^3 * u -> M_base = V_i * h! Wait: if V_i acts right at top, M_base = V_i*h + M_top_i!)
        M_base = V_i * h + M_top_i
        panel_shears.append(V_i)
        panel_axials.append(N_i)
        panel_moments.append(M_base)

    return k_seg, joint_shears, panel_moments, panel_axials, panel_shears

if __name__ == "__main__":
    k1, js1, pm1, pa1, ps1 = stage_a_segment([10.0, 10.0, 10.0, 10.0], n_conn=3, k_conn_kip_in=320.0)
    print("VP-1 jointed (3x320):")
    print(f"  k_seg = {k1:.4f} kip/in (expected 1279.4)")
    print(f"  joint shears = {[round(x, 4) for x in js1]} (expected 0.2630, 0.2527, 0.2630)")
    print(f"  base moments = {[round(x, 2) for x in pm1]} (expected 88.91)")
    print(f"  axials = {[round(x, 4) for x in pa1]} (expected 0.2630)")
    print(f"  shears = {[round(x, 4) for x in ps1]}")

    k0, js0, pm0, pa0, ps0 = stage_a_segment([10.0, 10.0, 10.0, 10.0], n_conn=0, k_conn_kip_in=320.0)
    print("\nVP-1 unjointed (0 connectors):")
    print(f"  k_seg = {k0:.4f} kip/in (expected 769.2)")
    print(f"  base moments = {[round(x, 2) for x in pm0]}")
