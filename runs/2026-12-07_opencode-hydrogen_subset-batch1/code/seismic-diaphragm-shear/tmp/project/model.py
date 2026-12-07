"""
DAP-2 Stage A (jointed precast wall segment) and Stage B (roof diaphragm FEA + flexible + rigid)
analysis engine for Building B.
"""
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve
import params as P


def compute_weights(deduct_wall_openings=False):
    """
    Compute effective seismic weights (kips).
    Returns dict with component weights and wall tributary height.
    """
    wall_trib_h = (P.H_TOT_FT ** 2) / (2.0 * P.H_DECK_FT)  # 17.160714 ft
    parapet_trib_h = P.H_PARAPET_FT * (P.H_DECK_FT + P.H_PARAPET_FT / 2.0) / P.H_DECK_FT  # 3.160714 ft

    gross_area = P.LX_FT * P.LY_FT
    op_area = sum((xmax - xmin) * (ymax - ymin) for _, xmin, xmax, ymin, ymax in P.ROOF_OPENINGS)
    net_roof_area = gross_area - op_area
    w_roof = net_roof_area * (P.ROOF_DL_PSF / 1000.0)

    w_rtu_base = sum(wt for _, _, _, wt, ph in P.RTUS if ph == 1)
    w_rtu_future = sum(wt for _, _, _, wt, _ in P.RTUS)

    lengths = {"S": P.LX_FT, "N": P.LX_FT, "W": P.LY_FT, "E": P.LY_FT}
    w_walls = {}
    for w, L in lengths.items():
        gross_w = L * wall_trib_h * (P.WALL_UNIT_WT_PSF / 1000.0)
        if deduct_wall_openings:
            ded = sum(
                (P.WALL_UNIT_WT_PSF / 1000.0) * b * (z2**2 - z1**2) / (2.0 * P.H_DECK_FT)
                for _, wl, _, b, z1, z2 in P.AS_BUILT_OPENINGS if wl == w
            )
            w_walls[w] = gross_w - ded
        else:
            w_walls[w] = gross_w

    W_base = w_roof + w_rtu_base + sum(w_walls.values())
    W_future = w_roof + w_rtu_future + sum(w_walls.values())

    return {
        "wall_trib_height_ft": wall_trib_h,
        "parapet_trib_height_ft": parapet_trib_h,
        "parapet_transfer_plf": parapet_trib_h * P.WALL_UNIT_WT_PSF,
        "net_roof_area_sf": net_roof_area,
        "w_roof_kips": w_roof,
        "w_rtu_base_kips": w_rtu_base,
        "w_rtu_future_kips": w_rtu_future,
        "w_walls_kips": w_walls,
        "W_base_kips": W_base,
        "W_future_kips": W_future,
    }


def compute_seismic_coeff():
    """ASCE 7-22 Section 12.8.1.1 seismic response coefficient Cs."""
    cs_eq2 = P.SDS / (P.R_SFRS / P.IE)
    cs_max = P.SD1 / (P.T_SEC * (P.R_SFRS / P.IE))
    cs_min = max(0.044 * P.SDS * P.IE, 0.01)
    cs = max(min(cs_eq2, cs_max), cs_min)
    # Diaphragm checks: ASCE 7-22 Eq. 12.10-1..3
    fpx_coeff_min = 0.2 * P.SDS * P.IE
    fpx_coeff_max = 0.4 * P.SDS * P.IE
    fpx_coeff = max(min(cs, fpx_coeff_max), fpx_coeff_min)
    return {
        "cs_eq2": cs_eq2,
        "cs_max": cs_max,
        "cs_min": cs_min,
        "cs": cs,
        "fpx_coeff_min": fpx_coeff_min,
        "fpx_coeff_max": fpx_coeff_max,
        "fpx_coeff": fpx_coeff,
    }


def stage_a_segment(panel_lengths_ft, n_conn, k_conn_kip_in, solid_frac=1.0):
    """
    DAP-2 Section 3 Stage A model of a wall segment.
    Returns dict with k_seg (kip/in), joint_shears_per_kip, panel_moments_per_kip (kip-in/kip),
    panel_axials_per_kip (kip/kip), panel_shears_per_kip (kip/kip), and panel_tiedown_per_kip (kip/kip).
    """
    n = len(panel_lengths_ft)
    h = P.H_DECK_FT * 12.0
    Ec = P.EC_KSI
    Gc = P.GC_KSI

    K = np.zeros((3 * n, 3 * n))
    panel_K_locals = []
    for i, L_ft in enumerate(panel_lengths_ft):
        L = L_ft * 12.0
        A = P.WALL_THICK_IN * L
        Av = P.AV_FACTOR * A
        Ig = P.WALL_THICK_IN * (L ** 3) / 12.0
        I_eff = P.I_CRACKED_FACTOR * Ig

        EI = Ec * I_eff * solid_frac
        GAv = Gc * Av * solid_frac
        EA = Ec * A  # gross area per DAP-2 Sec 3

        fuu = h**3 / (3.0 * EI) + h / GAv
        fut = h**2 / (2.0 * EI)
        ftt = h / EI
        K_bend = np.linalg.inv(np.array([[fuu, fut], [fut, ftt]]))
        kvv = EA / h

        Ki = np.zeros((3, 3))
        Ki[0, 0] = K_bend[0, 0]
        Ki[0, 2] = K_bend[0, 1]
        Ki[2, 0] = K_bend[1, 0]
        Ki[2, 2] = K_bend[1, 1]
        Ki[1, 1] = kvv
        panel_K_locals.append(Ki)

        s = slice(3 * i, 3 * i + 3)
        K[s, s] += Ki

    k_j = n_conn * k_conn_kip_in
    b_list = []
    if k_j > 0.0:
        for i in range(n - 1):
            Li = panel_lengths_ft[i] * 12.0
            Lj = panel_lengths_ft[i + 1] * 12.0
            b = np.zeros(3 * n)
            b[3 * i + 1] = 1.0
            b[3 * i + 2] = Li / 2.0
            b[3 * (i + 1) + 1] = -1.0
            b[3 * (i + 1) + 2] = Lj / 2.0
            b_list.append(b)
            K += k_j * np.outer(b, b)

    T = np.zeros((3 * n, 1 + 2 * n))
    for i in range(n):
        T[3 * i, 0] = 1.0
        T[3 * i + 1, 1 + 2 * i] = 1.0
        T[3 * i + 2, 1 + 2 * i + 1] = 1.0

    K_red = T.T @ K @ T
    rhs = np.zeros(1 + 2 * n)
    rhs[0] = 1.0
    q = np.linalg.solve(K_red, rhs)
    k_seg = 1.0 / q[0]
    d_full = T @ q

    joint_shears = [abs(k_j * (b @ d_full)) for b in b_list]
    panel_moments = []
    panel_axials = []
    panel_shears = []
    panel_tiedowns = []
    for i, L_ft in enumerate(panel_lengths_ft):
        L = L_ft * 12.0
        di = d_full[3 * i : 3 * i + 3]
        fi = panel_K_locals[i] @ di
        V_i, N_i, M_top_i = fi
        M_base = abs(V_i * h - M_top_i)
        # DAP-2 Sec 3: base couple on 0.8*L lever arm + coupling axial force
        td = M_base / (0.8 * L) + abs(N_i)
        panel_shears.append(abs(V_i))
        panel_axials.append(abs(N_i))
        panel_moments.append(M_base)
        panel_tiedowns.append(td)

    return {
        "k_seg": k_seg,
        "joint_shears": joint_shears,
        "panel_moments": panel_moments,
        "panel_axials": panel_axials,
        "panel_shears": panel_shears,
        "panel_tiedowns": panel_tiedowns,
    }


def q4_ke_and_B(G_prime, A_prime=P.A_PRIME_KIP_IN, dx_in=120.0, dy_in=120.0):
    """2x2 Gauss integrated Q4 plane stress membrane stiffness matrix (8x8) in kip/in."""
    D = np.diag([A_prime, A_prime, G_prime])
    Ke = np.zeros((8, 8))
    gp = [-1.0 / np.sqrt(3.0), 1.0 / np.sqrt(3.0)]
    a = dx_in / 2.0
    b = dy_in / 2.0
    for xi in gp:
        for eta in gp:
            # dN/dx, dN/dy for [-1,1]x[-1,1] mapped to dx_in x dy_in
            dN_dxi = 0.25 * np.array([-(1 - eta), (1 - eta), (1 + eta), -(1 + eta)])
            dN_deta = 0.25 * np.array([-(1 - xi), -(1 + xi), (1 + xi), (1 - xi)])
            dN_dx = dN_dxi / a
            dN_dy = dN_deta / b
            B = np.zeros((3, 8))
            for k in range(4):
                B[0, 2 * k] = dN_dx[k]
                B[1, 2 * k + 1] = dN_dy[k]
                B[2, 2 * k] = dN_dy[k]
                B[2, 2 * k + 1] = dN_dx[k]
            detJ = a * b
            Ke += (B.T @ D @ B) * detJ
    # Centroid B for shear flow q_xy = G_prime * B[2,:] @ d_e
    B_c = np.zeros((3, 8))
    dN_dx_c = 0.25 * np.array([-1, 1, 1, -1]) / a
    dN_dy_c = 0.25 * np.array([-1, -1, 1, 1]) / b
    for k in range(4):
        B_c[0, 2 * k] = dN_dx_c[k]
        B_c[1, 2 * k + 1] = dN_dy_c[k]
        B_c[2, 2 * k] = dN_dy_c[k]
        B_c[2, 2 * k + 1] = dN_dx_c[k]
    return Ke, B_c


def zone_for_centroid(xc, yc):
    for zid, (x0, x1, y0, y1) in P.ZONES.items():
        if x0 < xc < x1 and y0 < yc < y1:
            return zid
    raise ValueError(f"No zone for ({xc}, {yc})")


def in_roof_opening(xc, yc):
    for _, x0, x1, y0, y1 in P.ROOF_OPENINGS:
        if x0 < xc < x1 and y0 < yc < y1:
            return True
    return False


def build_mesh_elements(erection=False):
    """Build list of active 10x10 ft elements: (ix, iy, xc, yc, zid, node_ids[4])."""
    elems = []
    nx, ny = 24, 18
    def nid(ix, iy):
        return iy * (nx + 1) + ix

    for iy in range(ny):
        yc = (iy + 0.5) * 10.0
        for ix in range(nx):
            xc = (ix + 0.5) * 10.0
            if in_roof_opening(xc, yc):
                continue
            if erection and xc > P.ERECTION_X_CUTOFF_FT:
                continue
            zid = zone_for_centroid(xc, yc)
            nodes = [nid(ix, iy), nid(ix + 1, iy), nid(ix + 1, iy + 1), nid(ix, iy + 1)]
            elems.append((ix, iy, xc, yc, zid, nodes))
    return elems


def distribute_rtu_to_nodes(x_ft, y_ft, elems, erection=False):
    """Return list of (node_id, weight_fraction) for an RTU at (x_ft, y_ft)."""
    nx = 24
    def nid(ix, iy):
        return iy * (nx + 1) + ix

    active_set = {(e[0], e[1]) for e in elems}
    ix = min(max(int(x_ft // 10), 0), 23)
    iy = min(max(int(y_ft // 10), 0), 17)
    # If RTU sits on edge of an opening (e.g. RTU-3 at (156, 132) is on RO-1 edge X=156 -> ix=15 is RO-1),
    # move to adjacent active element at X=160..170 or project onto active nodes
    if (ix, iy) not in active_set:
        # Check neighboring elements or snap to active node
        candidates = [(e[0], e[1], (e[2]-x_ft)**2 + (e[3]-y_ft)**2) for e in elems]
        best_ix, best_iy, _ = min(candidates, key=lambda c: c[2])
        x_clamped = min(max(x_ft, best_ix * 10.0), (best_ix + 1) * 10.0)
        y_clamped = min(max(y_ft, best_iy * 10.0), (best_iy + 1) * 10.0)
        ix, iy = best_ix, best_iy
        u = (x_clamped - ix * 10.0) / 10.0
        v = (y_clamped - iy * 10.0) / 10.0
    else:
        u = (x_ft - ix * 10.0) / 10.0
        v = (y_ft - iy * 10.0) / 10.0

    weights = [
        (nid(ix, iy), (1 - u) * (1 - v)),
        (nid(ix + 1, iy), u * (1 - v)),
        (nid(ix + 1, iy + 1), u * v),
        (nid(ix, iy + 1), (1 - u) * v),
    ]
    return weights


def run_analysis(deck_zones, collector_lines, wall_lines, deduct_wall_openings=False):
    """
    Run full DAP-2 analysis (Stage A + Stage B semi-rigid, rigid, flexible) across all 12 load cases.
    """
    w_info = compute_weights(deduct_wall_openings=deduct_wall_openings)
    cs_info = compute_seismic_coeff()
    fpx_coeff = cs_info["fpx_coeff"]

    # 1. Stage A: compute segment stiffnesses and unit recovery factors
    stage_a_res = {}
    wall_stiffness_total = {}
    for w in ["S", "N", "W", "E"]:
        wl = wall_lines[w]
        jc = P.JOINT_CONNECTORS[wl["joint_connector"]]
        n_conn = wl["connectors_per_joint"]
        segs = []
        k_tot = 0.0
        for seg in P.AS_BUILT_SEGMENTS[w]:
            res = stage_a_segment(
                seg["panels"],
                n_conn=n_conn if wl["joint_connector"] != "JC0" else 0,
                k_conn_kip_in=jc["k_kip_in"],
                solid_frac=seg["solid_frac"],
            )
            segs.append({**seg, **res})
            k_tot += res["k_seg"]
        stage_a_res[w] = segs
        wall_stiffness_total[w] = k_tot

    # Mesh setup: 25 x 19 nodes = 475 nodes, 950 DOFs
    nx, ny = 24, 18
    n_nodes = (nx + 1) * (ny + 1)
    n_dof = 2 * n_nodes
    node_xy = np.array([( (n % (nx + 1)) * 10.0, (n // (nx + 1)) * 10.0 ) for n in range(n_nodes)])

    def nid(ix, iy):
        return iy * (nx + 1) + ix

    # Wall spring node distribution per segment
    def get_segment_node_weights(w, start, length, erection=False):
        end = start + length
        if erection:
            if w == "E":
                return []
            if w in ("S", "N"):
                if start >= P.ERECTION_X_CUTOFF_FT:
                    return []
                # If straddles 180, only nodes on X <= 180 are connected to fastened deck
                end = min(end, P.ERECTION_X_CUTOFF_FT)
        max_k = 24 if w in ("S", "N") else 18
        nw = np.zeros(max_k + 1)
        for k in range(max_k):
            a, b = k * 10.0, (k + 1) * 10.0
            ov = max(0.0, min(end, b) - max(start, a))
            if ov > 0.0:
                nw[k] += 0.5 * ov
                nw[k + 1] += 0.5 * ov
        total_ov = nw.sum()
        if total_ov <= 0.0:
            return []
        res = []
        for k in range(max_k + 1):
            if nw[k] > 0.0:
                if w == "S":
                    n_idx, dof_off = nid(k, 0), 0
                elif w == "N":
                    n_idx, dof_off = nid(k, 18), 0
                elif w == "W":
                    n_idx, dof_off = nid(0, k), 1
                else:
                    n_idx, dof_off = nid(24, k), 1
                # Fraction of full segment length carried by this node
                res.append((2 * n_idx + dof_off, nw[k] / length))
        return res

    # Build K for a given stage ('final' or 'erection') and stiffness multiplier ('semi_rigid' or 'rigid')
    def build_model_matrices(stage, rigid=False):
        erection = (stage == "erection")
        elems = build_mesh_elements(erection=erection)
        mult = 1.0e7 if rigid else 1.0

        rows, cols, vals = [], [], []
        def add_mat(dofs, mat):
            for i_l, gi in enumerate(dofs):
                for j_l, gj in enumerate(dofs):
                    v = mat[i_l, j_l]
                    if v != 0.0:
                        rows.append(gi)
                        cols.append(gj)
                        vals.append(v)

        # Q4 membrane elements
        ke_cache = {}
        B_c_ref = None
        for ix, iy, xc, yc, zid, nodes in elems:
            pat = deck_zones[zid]
            Gp = P.DECK_PATTERNS[pat]["G_prime_kip_in"] * mult
            Ap = P.A_PRIME_KIP_IN * mult
            key = (Ap, Gp)
            if key not in ke_cache:
                ke_cache[key] = q4_ke_and_B(Gp, Ap)
            Ke, B_c = ke_cache[key]
            B_c_ref = B_c
            dofs = []
            for n_i in nodes:
                dofs.extend([2 * n_i, 2 * n_i + 1])
            add_mat(dofs, Ke)

        # Bar elements for collector_lines
        bar_segments = []  # (line_id, orient, n1, n2, EA_L, L_in)
        for lid, orient, fixed_c, s_ft, e_ft, kind, mesh_c in P.COLLECTOR_SCHEDULE:
            mem = collector_lines[lid]
            if mem == "C0":
                continue
            EA = P.E_STEEL_KSI * P.COLLECTOR_MEMBERS[mem]["A_in2"] * mult
            # Determine grid segments on mesh
            if orient == "X":
                iy = int(round(mesh_c / 10.0))
                ix0 = int(round(s_ft / 10.0))
                ix1 = int(round(e_ft / 10.0))
                if erection and ix0 * 10.0 >= P.ERECTION_X_CUTOFF_FT:
                    continue
                if erection:
                    ix1 = min(ix1, int(round(P.ERECTION_X_CUTOFF_FT / 10.0)))
                for ix in range(ix0, ix1):
                    # Check if bar sits on active node (either edge of an active element)
                    n1, n2 = nid(ix, iy), nid(ix + 1, iy)
                    L_in = 120.0
                    k_bar = EA / L_in
                    add_mat([2 * n1, 2 * n2], np.array([[k_bar, -k_bar], [-k_bar, k_bar]]))
                    bar_segments.append((lid, orient, 2 * n1, 2 * n2, k_bar / mult))
            else:
                ix = int(round(mesh_c / 10.0))
                if erection and ix * 10.0 > P.ERECTION_X_CUTOFF_FT:
                    continue
                iy0 = int(round(s_ft / 10.0))
                iy1 = int(round(e_ft / 10.0))
                for iy in range(iy0, iy1):
                    n1, n2 = nid(ix, iy), nid(ix, iy + 1)
                    L_in = 120.0
                    k_bar = EA / L_in
                    add_mat([2 * n1 + 1, 2 * n2 + 1], np.array([[k_bar, -k_bar], [-k_bar, k_bar]]))
                    bar_segments.append((lid, orient, 2 * n1 + 1, 2 * n2 + 1, k_bar / mult))

        # Wall springs (never multiplied by 1e7!)
        seg_springs = []  # (wall, seg_dict, list of (dof, k_node))
        for w in ["S", "N", "W", "E"]:
            for seg in stage_a_res[w]:
                nw = get_segment_node_weights(w, seg["start"], seg["length"], erection=erection)
                if not nw:
                    continue
                k_nodes = []
                for dof, frac in nw:
                    k_n = seg["k_seg"] * frac
                    rows.append(dof)
                    cols.append(dof)
                    vals.append(k_n)
                    k_nodes.append((dof, k_n))
                seg_springs.append((w, seg, k_nodes))

        # Identify active DOFs (any DOF touched by an element, bar, or spring)
        K_coo = sparse.coo_matrix((vals, (rows, cols)), shape=(n_dof, n_dof)).tocsc()
        diag = K_coo.diagonal()
        active_dofs = np.where(diag > 0.0)[0]
        K_act = K_coo[active_dofs, :][:, active_dofs]
        return elems, K_act, active_dofs, bar_segments, seg_springs, B_c_ref

    # Mass distribution for a given (direction, mass_case, stage)
    def build_nodal_masses(direction, mass_case, stage):
        erection = (stage == "erection")
        elems = build_mesh_elements(erection=erection)
        m_node = np.zeros(n_nodes)

        # 1. Roof net DL
        w_elem = 100.0 * (P.ROOF_DL_PSF / 1000.0)  # 2.0 kips per 10x10 elem
        for _, _, _, _, _, nodes in elems:
            for n_i in nodes:
                m_node[n_i] += 0.25 * w_elem

        # 2. RTUs
        include_future = (mass_case == "future")
        for tag, x_ft, y_ft, wt, ph in P.RTUS:
            if ph == 2 and not include_future:
                continue
            if erection and x_ft > P.ERECTION_X_CUTOFF_FT:
                continue
            for n_i, frac in distribute_rtu_to_nodes(x_ft, y_ft, elems, erection=erection):
                m_node[n_i] += wt * frac

        # 3. Perpendicular walls
        if direction == "X":
            # W wall (always present), E wall (only in final, not in erection)
            w_W = w_info["w_walls_kips"]["W"]
            for iy in range(18):
                # uniform over 18 intervals
                w_int = w_W / 18.0
                m_node[nid(0, iy)] += 0.5 * w_int
                m_node[nid(0, iy + 1)] += 0.5 * w_int
            if not erection:
                w_E = w_info["w_walls_kips"]["E"]
                for iy in range(18):
                    w_int = w_E / 18.0
                    m_node[nid(24, iy)] += 0.5 * w_int
                    m_node[nid(24, iy + 1)] += 0.5 * w_int
        else:
            # Y loading: S and N walls (only up to X=180 in erection!)
            max_ix = 18 if erection else 24
            frac_len = max_ix / 24.0
            for w_name, iy_row in [("S", 0), ("N", 18)]:
                w_tot = w_info["w_walls_kips"][w_name] * frac_len
                w_int = w_tot / max_ix
                for ix in range(max_ix):
                    m_node[nid(ix, iy_row)] += 0.5 * w_int
                    m_node[nid(ix + 1, iy_row)] += 0.5 * w_int

        return m_node

    def build_load_vector(direction, ecc_sign, mass_case, stage, ax_amp=1.0):
        erection = (stage == "erection")
        scale = P.ERECTION_FACTOR if erection else 1.0
        m_node = build_nodal_masses(direction, mass_case, stage)
        wpx = m_node.sum()
        Fpx = fpx_coeff * scale * wpx

        F = np.zeros(n_dof)
        if direction == "X":
            F[0::2] = fpx_coeff * scale * m_node
            B_perp = P.LY_FT
        else:
            F[1::2] = fpx_coeff * scale * m_node
            B_perp = P.ERECTION_X_CUTOFF_FT if erection else P.LX_FT

        if ecc_sign != 0:
            x_cm = np.sum(m_node * node_xy[:, 0]) / wpx
            y_cm = np.sum(m_node * node_xy[:, 1]) / wpx
            rx = node_xy[:, 0] - x_cm
            ry = node_xy[:, 1] - y_cm
            I_m = np.sum(m_node * (rx**2 + ry**2))
            M_t = ecc_sign * ax_amp * 0.05 * B_perp * Fpx  # kip-ft
            alpha = M_t / I_m
            F[0::2] += -alpha * m_node * ry
            F[1::2] += +alpha * m_node * rx

        return F, wpx, Fpx

    # Flexible 1D simple beam analysis for a base direction (not 100/30, no erection Y)
    def solve_flexible(direction, mass_case, stage):
        erection = (stage == "erection")
        if erection and direction == "Y":
            # No East wall support in erection stage; flexible simple beam cannot span to missing wall
            return None
        scale = P.ERECTION_FACTOR if erection else 1.0
        m_node = build_nodal_masses(direction, mass_case, stage)
        wpx = m_node.sum()
        Fpx = fpx_coeff * scale * wpx

        if direction == "X":
            # Span along Y from 0 to 180 (18 strips of 10 ft)
            # Lump nodal loads by iy row (0..18)
            p_row = np.array([m_node[iy * 25 : (iy + 1) * 25].sum() * fpx_coeff * scale for iy in range(19)])
            y_coords = np.arange(19) * 10.0
            R_N = np.sum(p_row * y_coords) / 180.0
            R_S = p_row.sum() - R_N
            # Add parallel wall self-inertia
            F_self_S = fpx_coeff * scale * w_info["w_walls_kips"]["S"] * (18.0/24.0 if erection else 1.0)
            F_self_N = fpx_coeff * scale * w_info["w_walls_kips"]["N"] * (18.0/24.0 if erection else 1.0)
            wall_forces = {"S": R_S + F_self_S, "N": R_N + F_self_N, "W": 0.0, "E": 0.0}

            # Strip shears and moments at midpoints of 18 strips (iy = 0..17)
            zone_shears = {z: 0.0 for z in P.ZONES}
            max_chord_S, max_chord_N = 0.0, 0.0
            V_cum = R_S
            M_cum = 0.0
            active_Lx = 180.0 if erection else 240.0
            for iy in range(18):
                V_cum -= p_row[iy]  # shear just past node iy (inside strip iy)
                # Better: shear at strip iy midpoint = R_S - sum_{j<=iy} p_row[j] + 0.5*p_row[iy]?
                # Actually nodal loads are at y=0, 10, ..., 180, so shear is constant between nodes!
                yc = (iy + 0.5) * 10.0
                # Net depth along X at yc
                depth_net = active_Lx
                for _, x0, x1, y0, y1 in P.ROOF_OPENINGS:
                    if y0 < yc < y1 and x0 < active_Lx:
                        depth_net -= (min(x1, active_Lx) - x0)
                v_plf = abs(V_cum) * 1000.0 / depth_net
                for zid, (zx0, zx1, zy0, zy1) in P.ZONES.items():
                    if zy0 < yc < zy1 and (not erection or zx0 < 180.0):
                        zone_shears[zid] = max(zone_shears[zid], v_plf)
                # Moment at node iy+1
                M_cum += V_cum * 10.0
                # Depth at node iy+1
                y_node = (iy + 1) * 10.0
                depth_node = active_Lx
                for _, x0, x1, y0, y1 in P.ROOF_OPENINGS:
                    if y0 < y_node < y1 and x0 < active_Lx:
                        depth_node -= (min(x1, active_Lx) - x0)
                if iy < 17:
                    c_force = abs(M_cum) / depth_node
                    max_chord_W = max_chord_S = max(max_chord_S, c_force)
            return {
                "wall_forces": wall_forces,
                "zone_shears": zone_shears,
                "chord_max_X": max_chord_S,  # on CH-W, CH-E
                "chord_max_Y": 0.0,
            }
        else:
            # Y loading: Span along X from 0 to 240 (24 strips)
            p_col = np.array([m_node[ix::25].sum() * fpx_coeff * scale for ix in range(25)])
            x_coords = np.arange(25) * 10.0
            R_E = np.sum(p_col * x_coords) / 240.0
            R_W = p_col.sum() - R_E
            F_self_W = fpx_coeff * scale * w_info["w_walls_kips"]["W"]
            F_self_E = fpx_coeff * scale * w_info["w_walls_kips"]["E"]
            wall_forces = {"S": 0.0, "N": 0.0, "W": R_W + F_self_W, "E": R_E + F_self_E}

            zone_shears = {z: 0.0 for z in P.ZONES}
            max_chord = 0.0
            V_cum = R_W
            M_cum = 0.0
            for ix in range(24):
                V_cum -= p_col[ix]
                xc = (ix + 0.5) * 10.0
                depth_net = 180.0
                for _, x0, x1, y0, y1 in P.ROOF_OPENINGS:
                    if x0 < xc < x1:
                        depth_net -= (y1 - y0)
                v_plf = abs(V_cum) * 1000.0 / depth_net
                for zid, (zx0, zx1, zy0, zy1) in P.ZONES.items():
                    if zx0 < xc < zx1:
                        zone_shears[zid] = max(zone_shears[zid], v_plf)
                M_cum += V_cum * 10.0
                x_node = (ix + 1) * 10.0
                depth_node = 180.0
                for _, x0, x1, y0, y1 in P.ROOF_OPENINGS:
                    if x0 < x_node < x1:
                        depth_node -= (y1 - y0)
                if ix < 23:
                    max_chord = max(max_chord, abs(M_cum) / depth_node)
            return {
                "wall_forces": wall_forces,
                "zone_shears": zone_shears,
                "chord_max_X": 0.0,
                "chord_max_Y": max_chord,  # on CH-S, CH-N
            }

    # Pre-build rigid and semi-rigid matrices for final and erection
    models = {}
    for stage in ["final", "erection"]:
        for kind in ["semi_rigid", "rigid"]:
            elems, K_act, active_dofs, bar_segs, seg_springs, B_c = build_model_matrices(stage, rigid=(kind == "rigid"))
            # Factorize once? K_act is <= 950x950, splu or spsolve is < 2ms
            from scipy.sparse.linalg import splu
            lu = splu(K_act)
            models[(stage, kind)] = (elems, lu, active_dofs, bar_segs, seg_springs, B_c)

    def eval_fea_state(stage, kind, direction, ecc_sign, mass_case, ax_amp=1.0):
        elems, lu, active_dofs, bar_segs, seg_springs, B_c = models[(stage, kind)]
        erection = (stage == "erection")
        scale = P.ERECTION_FACTOR if erection else 1.0
        F, wpx, Fpx = build_load_vector(direction, ecc_sign, mass_case, stage, ax_amp=ax_amp)
        u_act = lu.solve(F[active_dofs])
        u = np.zeros(n_dof)
        u[active_dofs] = u_act

        # Zone shears per DAP-2 Sec 6.1: largest section mean in each zone
        # Group element |q_xy| by zone and by (ix) and (iy)
        zone_rows = {z: {} for z in P.ZONES}
        zone_cols = {z: {} for z in P.ZONES}
        for ix, iy, xc, yc, zid, nodes in elems:
            Gp = P.DECK_PATTERNS[deck_zones[zid]]["G_prime_kip_in"] * (1.0e7 if kind == "rigid" else 1.0)
            dofs = []
            for n_i in nodes:
                dofs.extend([2 * n_i, 2 * n_i + 1])
            q_xy = abs(Gp * (B_c[2, :] @ u[dofs])) * 12000.0  # Gp in kip/in, B_c in 1/in -> kip/in * 12000 = plf
            # Check: (kip/in) * (1000 lb/kip) * (12 in/ft) = 12000 lb/ft = plf!
            zone_rows[zid].setdefault(iy, []).append(q_xy)
            zone_cols[zid].setdefault(ix, []).append(q_xy)

        zone_shears = {}
        for zid in P.ZONES:
            means = [np.mean(v) for v in zone_rows[zid].values()] + [np.mean(v) for v in zone_cols[zid].values()]
            zone_shears[zid] = max(means) if means else 0.0

        # Wall segment forces + self-inertia
        wall_forces = {"S": 0.0, "N": 0.0, "W": 0.0, "E": 0.0}
        seg_forces = {}
        for w, seg, k_nodes in seg_springs:
            f_diaph = sum(k_n * u[dof] for dof, k_n in k_nodes)
            # Parallel wall self-inertia
            if (direction == "X" and w in ("S", "N")) or (direction == "Y" and w in ("W", "E")):
                # Proportional to segment length / 240 or 180
                L_wall = P.LX_FT if w in ("S", "N") else P.LY_FT
                f_self = fpx_coeff * scale * w_info["w_walls_kips"][w] * (seg["length"] / L_wall)
            else:
                f_self = 0.0
            f_tot = f_diaph + f_self
            seg_forces[seg["id"]] = f_tot
            wall_forces[w] += f_tot

        # Bar axial forces
        bar_forces = {}
        for lid, orient, d1, d2, k_bar in bar_segs:
            # Note: in rigid model, bars have EA * 1e7, so force = k_bar * 1e7 * (u[d2]-u[d1])
            mult = 1.0e7 if kind == "rigid" else 1.0
            ax = abs(k_bar * mult * (u[d2] - u[d1]))
            bar_forces[lid] = max(bar_forces.get(lid, 0.0), ax)

        # Max displacement of resisting walls (for Ax in rigid, and drift/deflection in semi-rigid)
        wall_disp = {"S": 0.0, "N": 0.0, "W": 0.0, "E": 0.0}
        for w, seg, k_nodes in seg_springs:
            d_max = max(abs(u[dof]) for dof, _ in k_nodes)
            wall_disp[w] = max(wall_disp[w], d_max)

        # Max total deflection on active diaphragm nodes
        active_nodes = np.unique([n_i for e in elems for n_i in e[5]])
        if direction == "X":
            delta_diaph_max = np.max(np.abs(u[2 * active_nodes]))
        else:
            delta_diaph_max = np.max(np.abs(u[2 * active_nodes + 1]))

        return {
            "wpx": wpx,
            "Fpx": Fpx,
            "zone_shears": zone_shears,
            "wall_forces": wall_forces,
            "seg_forces": seg_forces,
            "bar_forces": bar_forces,
            "wall_disp": wall_disp,
            "delta_diaph_max": delta_diaph_max,
            "u": u,
        }

    # Compute base cases and 100/30 cases
    def compute_Ax(stage, direction, ecc_sign, mass_case):
        res = eval_fea_state(stage, "rigid", direction, ecc_sign, mass_case, ax_amp=1.0)
        if direction == "X":
            d1, d2 = res["wall_disp"]["S"], res["wall_disp"]["N"]
        else:
            if stage == "erection":
                return 1.0
            d1, d2 = res["wall_disp"]["W"], res["wall_disp"]["E"]
        d_max = max(d1, d2)
        d_avg = 0.5 * (d1 + d2)
        if d_avg <= 1e-12:
            return 1.0
        ratio = d_max / d_avg
        if ratio <= 1.2:
            return 1.0
        return min(3.0, (ratio / 1.2) ** 2)

    case_results = {}
    for cid, direction, ecc_sign, mass_case, ortho, stage in P.LOAD_CASES:
        ax = compute_Ax(stage, direction, ecc_sign, mass_case)
        comp_dir = "Y" if direction == "X" else "X"
        ax_comp = compute_Ax(stage, comp_dir, ecc_sign, mass_case) if ortho else 1.0

        stage_res = {}
        for kind in ["semi_rigid", "rigid"]:
            r_main = eval_fea_state(stage, kind, direction, ecc_sign, mass_case, ax_amp=ax)
            if ortho:
                r_comp = eval_fea_state(stage, kind, comp_dir, ecc_sign, mass_case, ax_amp=ax_comp)
                # 100/30 combination within same stage (DAP-2 Sec 6.4)
                wf = {w: abs(r_main["wall_forces"][w]) + 0.3 * abs(r_comp["wall_forces"][w]) for w in ["S", "N", "W", "E"]}
                zs = {z: r_main["zone_shears"][z] + 0.3 * r_comp["zone_shears"][z] for z in P.ZONES}
                sf = {s: abs(r_main["seg_forces"][s]) + 0.3 * abs(r_comp["seg_forces"][s]) for s in r_main["seg_forces"]}
                bf = {l: r_main["bar_forces"].get(l, 0.0) + 0.3 * r_comp["bar_forces"].get(l, 0.0) for l in collector_lines}
                d_max = r_main["delta_diaph_max"] + 0.3 * r_comp["delta_diaph_max"]
                w_disp = {w: r_main["wall_disp"][w] + 0.3 * r_comp["wall_disp"][w] for w in ["S", "N", "W", "E"]}
            else:
                wf = {w: abs(r_main["wall_forces"][w]) for w in ["S", "N", "W", "E"]}
                zs = r_main["zone_shears"]
                sf = {s: abs(r_main["seg_forces"][s]) for s in r_main["seg_forces"]}
                bf = {l: r_main["bar_forces"].get(l, 0.0) for l in collector_lines}
                d_max = r_main["delta_diaph_max"]
                w_disp = r_main["wall_disp"]
            stage_res[kind] = {
                "wall_forces": wf,
                "zone_shears": zs,
                "seg_forces": sf,
                "bar_forces": bf,
                "delta_diaph_max": d_max,
                "wall_disp": w_disp,
                "wpx": r_main["wpx"],
                "Fpx": r_main["Fpx"],
            }

        # Flexible
        f_main = solve_flexible(direction, mass_case, stage)
        if ortho and f_main is not None:
            f_comp = solve_flexible(comp_dir, mass_case, stage)
            if f_comp is not None:
                f_wf = {w: abs(f_main["wall_forces"][w]) + 0.3 * abs(f_comp["wall_forces"][w]) for w in ["S", "N", "W", "E"]}
                f_zs = {z: f_main["zone_shears"][z] + 0.3 * f_comp["zone_shears"][z] for z in P.ZONES}
                f_cX = f_main["chord_max_X"] + 0.3 * f_comp["chord_max_X"]
                f_cY = f_main["chord_max_Y"] + 0.3 * f_comp["chord_max_Y"]
                f_res = {"wall_forces": f_wf, "zone_shears": f_zs, "chord_max_X": f_cX, "chord_max_Y": f_cY}
            else:
                f_res = f_main
        else:
            f_res = f_main

        # Envelope (DAP-2 Sec 6.3)
        wf_env = {
            w: max(
                stage_res["semi_rigid"]["wall_forces"][w],
                stage_res["rigid"]["wall_forces"][w],
                f_res["wall_forces"][w] if f_res else 0.0,
            )
            for w in ["S", "N", "W", "E"]
        }
        zs_env = {
            z: max(
                stage_res["semi_rigid"]["zone_shears"][z],
                stage_res["rigid"]["zone_shears"][z],
                f_res["zone_shears"][z] if f_res else 0.0,
            )
            for z in P.ZONES
        }
        sf_env = {
            s: max(stage_res["semi_rigid"]["seg_forces"][s], stage_res["rigid"]["seg_forces"][s])
            for s in stage_res["semi_rigid"]["seg_forces"]
        }
        bf_env = {}
        for lid, orient, *_ in P.COLLECTOR_SCHEDULE:
            val = max(stage_res["semi_rigid"]["bar_forces"][lid], stage_res["rigid"]["bar_forces"][lid])
            if f_res and lid in ("CH-S", "CH-N"):
                val = max(val, f_res["chord_max_Y"])
            elif f_res and lid in ("CH-W", "CH-E"):
                val = max(val, f_res["chord_max_X"])
            bf_env[lid] = val

        # Deflections from semi-rigid (DAP-2 Sec 6.2), amplified by Cd / Ie (ASCE 7-22 Eq. 12.8-15 / SDC-02 Sec 7)
        sr_disp = stage_res["semi_rigid"]["delta_diaph_max"]
        amp = P.CD_SFRS / P.IE
        case_results[cid] = {
            "ax": ax,
            "wpx": stage_res["semi_rigid"]["wpx"],
            "Fpx": stage_res["semi_rigid"]["Fpx"],
            "wall_forces_env": wf_env,
            "zone_shears_env": zs_env,
            "seg_forces_env": sf_env,
            "bar_forces_env": bf_env,
            "semi_rigid": stage_res["semi_rigid"],
            "rigid": stage_res["rigid"],
            "flexible": f_res,
            "delta_elastic_in": sr_disp,
            "delta_design_in": amp * sr_disp,
            "wall_drift_design_in": {w: amp * stage_res["semi_rigid"]["wall_disp"][w] for w in ["S", "N", "W", "E"]},
        }

    return {
        "weights": w_info,
        "cs": cs_info,
        "stage_a": stage_a_res,
        "wall_stiffness": wall_stiffness_total,
        "cases": case_results,
    }


def compute_cost(deck_zones, collector_lines, wall_lines, sfrs=P.SFRS_KEY):
    """Compute installed cost in USD per PROC-114 quantity basis."""
    # 1. Deck attachment on net roof area of each zone
    deck_cost = 0.0
    for zid, (x0, x1, y0, y1) in P.ZONES.items():
        area = (x1 - x0) * (y1 - y0)
        for _, ox0, ox1, oy0, oy1 in P.ROOF_OPENINGS:
            ix = max(0.0, min(x1, ox1) - max(x0, ox0))
            iy = max(0.0, min(y1, oy1) - max(y0, oy0))
            area -= ix * iy
        deck_cost += area * P.DECK_PATTERNS[deck_zones[zid]]["rate_psf"]

    # 2. Chords, collectors, drag struts on full length
    coll_cost = 0.0
    for lid, orient, fixed_c, s_ft, e_ft, kind, mesh_c in P.COLLECTOR_SCHEDULE:
        mem = collector_lines[lid]
        coll_cost += (e_ft - s_ft) * P.COLLECTOR_MEMBERS[mem]["rate_plf"]

    # 3. Joint connectors: number of vertical joints inside wall segments * connectors per joint
    jc_cost = 0.0
    for w in ["S", "N", "W", "E"]:
        wl = wall_lines[w]
        jc = wl["joint_connector"]
        n_c = wl["connectors_per_joint"] if jc != "JC0" else 0
        n_joints = sum(len(seg["panels"]) - 1 for seg in P.AS_BUILT_SEGMENTS[w])
        jc_cost += n_joints * n_c * P.JOINT_CONNECTORS[jc]["rate_each"]

    # 4. Base tie-downs: 1 assembly per erected panel (81 panels total, or per wall panel count in PCS-014)
    # PCS-014 panel counts: S=19, N=28, W=15, E=19
    panel_counts = {"S": 19, "N": 28, "W": 15, "E": 19}
    ba_cost = sum(panel_counts[w] * P.BASE_ANCHORS[wall_lines[w]["base_anchor"]]["rate_each"] for w in ["S", "N", "W", "E"])

    # 5. Wall anchors: wall length / spacing
    wall_len = {"S": 240.0, "N": 240.0, "W": 180.0, "E": 180.0}
    wa_cost = sum(
        (wall_len[w] / wall_lines[w]["wall_anchor_spacing_ft"]) * P.WALL_ANCHORS[wall_lines[w]["wall_anchor"]]["rate_each"]
        for w in ["S", "N", "W", "E"]
    )

    # 6. SFRS detailing premium: every erected panel (81)
    sfrs_cost = P.TOTAL_ERECTED_PANELS * P.SFRS_PREMIUM_RATE[sfrs]

    total = deck_cost + coll_cost + jc_cost + ba_cost + wa_cost + sfrs_cost
    return {
        "deck": deck_cost,
        "collectors": coll_cost,
        "joint_connectors": jc_cost,
        "base_anchors": ba_cost,
        "wall_anchors": wa_cost,
        "sfrs_premium": sfrs_cost,
        "total": total,
    }


if __name__ == "__main__":
    # Quick trial baseline design
    deck = {z: "P2" for z in P.ZONES}
    coll = {lid: "C1" for lid, *_ in P.COLLECTOR_SCHEDULE}
    walls = {
        w: {
            "joint_connector": "JC1",
            "connectors_per_joint": 2,
            "base_anchor": "BA1",
            "wall_anchor": "WA1",
            "wall_anchor_spacing_ft": 8.0,
            "subdiaphragm_depth_ft": 30.0,
            "subdiaphragm_span_ft": 40.0 if w in ("S", "N") else 30.0,
        }
        for w in ["S", "N", "W", "E"]
    }
    res = run_analysis(deck, coll, walls, deduct_wall_openings=False)
    cost = compute_cost(deck, coll, walls)
    print("Trial cost:", cost)
    print("W_base:", res["weights"]["W_base_kips"], "W_future:", res["weights"]["W_future_kips"], "Cs:", res["cs"]["cs"])
    for cid in ["S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09", "S10", "S11", "S12"]:
        c = res["cases"][cid]
        print(f"{cid}: Ax={c['ax']:.3f}, d_des={c['delta_design_in']:.3f} in, walls={ {k: round(v,1) for k,v in c['wall_forces_env'].items()} }, max_z={max(c['zone_shears_env'].values()):.1f} plf")
