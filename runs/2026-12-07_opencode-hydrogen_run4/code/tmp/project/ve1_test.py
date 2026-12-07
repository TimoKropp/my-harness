import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

def build_q4_Ke(H, EAx, EAy, Ghat):
    # 4-node bilinear square element of side H
    # Nodes: 0:(0,0), 1:(H,0), 2:(H,H), 3:(0,H)
    gp = [-1.0 / np.sqrt(3.0), 1.0 / np.sqrt(3.0)]
    D = np.diag([EAx, EAy, Ghat])
    Ke = np.zeros((8, 8))
    J_inv = 2.0 / H
    detJ = (H / 2.0) ** 2
    for xi in gp:
        for eta in gp:
            dN_dxi = 0.25 * np.array([-(1 - eta), (1 - eta), (1 + eta), -(1 + eta)])
            dN_deta = 0.25 * np.array([-(1 - xi), -(1 + xi), (1 + xi), (1 - xi)])
            dN_dx = dN_dxi * J_inv
            dN_dy = dN_deta * J_inv
            B = np.zeros((3, 8))
            for i in range(4):
                B[0, 2 * i] = dN_dx[i]
                B[1, 2 * i + 1] = dN_dy[i]
                B[2, 2 * i] = dN_dy[i]
                B[2, 2 * i + 1] = dN_dx[i]
            Ke += B.T @ D @ B * detJ
    return Ke

def run_ve1():
    Lx, Ly, H = 100.0, 60.0, 5.0
    nx, ny = int(Lx / H), int(Ly / H)
    n_elem = nx * ny
    n_nodes = (nx + 1) * (ny + 1)
    print(f"elements / nodes = {n_elem} / {n_nodes}")

    def nid(ix, iy):
        return iy * (nx + 1) + ix

    coords = np.zeros((n_nodes, 2))
    for iy in range(ny + 1):
        for ix in range(nx + 1):
            coords[nid(ix, iy)] = [ix * H, iy * H]

    EAx, EAy, Ghat = 2900.0, 13920.0, 12.0 * 30.0
    Ke = build_q4_Ke(H, EAx, EAy, Ghat)

    rows, cols, vals = [], [], []
    elem_nodes = []
    for iy in range(ny):
        for ix in range(nx):
            n0, n1, n2, n3 = nid(ix, iy), nid(ix+1, iy), nid(ix+1, iy+1), nid(ix, iy+1)
            en = [n0, n1, n2, n3]
            elem_nodes.append(en)
            dofs = [2*n for n in en for _ in range(1)]
            dof_list = []
            for n in en:
                dof_list.extend([2*n, 2*n+1])
            for a in range(8):
                for b in range(8):
                    rows.append(dof_list[a])
                    cols.append(dof_list[b])
                    vals.append(Ke[a, b])

    # Chord bars A = 3.00 in2, Es = 29000 ksi
    EA_bar = 3.00 * 29000.0
    k_bar = EA_bar / H
    bars = []
    # y=0 and y=60 along X
    for iy in [0, ny]:
        for ix in range(nx):
            nA, nB = nid(ix, iy), nid(ix+1, iy)
            bars.append((nA, nB, 0)) # 0 = X dir
            dA, dB = 2*nA, 2*nB
            rows.extend([dA, dA, dB, dB])
            cols.extend([dA, dB, dA, dB])
            vals.extend([k_bar, -k_bar, -k_bar, k_bar])
    # x=0 and x=100 along Y
    for ix in [0, nx]:
        for iy in range(ny):
            nA, nB = nid(ix, iy), nid(ix, iy+1)
            bars.append((nA, nB, 1)) # 1 = Y dir
            dA, dB = 2*nA+1, 2*nB+1
            rows.extend([dA, dA, dB, dB])
            cols.extend([dA, dB, dA, dB])
            vals.extend([k_bar, -k_bar, -k_bar, k_bar])

    # Springs: k = 500 kip/in = 6000 kip/ft
    k_spr = 500.0 * 12.0
    # X springs on y=0 and y=60 at x = 12.5, 37.5, 62.5, 87.5
    for y_val in [0.0, 60.0]:
        iy = int(round(y_val / H))
        for x_val in [12.5, 37.5, 62.5, 87.5]:
            # nearest node
            ix = int(round(x_val / H))
            n = nid(ix, iy)
            rows.append(2*n); cols.append(2*n); vals.append(k_spr)

    # Y springs on x=0 and x=100 at y = 15, 45
    y_spr_nodes = {"x0": [], "x100": []}
    for x_val, key in [(0.0, "x0"), (100.0, "x100")]:
        ix = int(round(x_val / H))
        for y_val in [15.0, 45.0]:
            iy = int(round(y_val / H))
            n = nid(ix, iy)
            y_spr_nodes[key].append(n)
            rows.append(2*n+1); cols.append(2*n+1); vals.append(k_spr)

    K = sp.csc_matrix((vals, (rows, cols)), shape=(2*n_nodes, 2*n_nodes))

    # Loads: +0.50 kip/ft on y=0 (inward +Y), -0.30 kip/ft on y=60 (inward -Y)
    F = np.zeros(2*n_nodes)
    for ix in range(nx):
        nA, nB = nid(ix, 0), nid(ix+1, 0)
        F[2*nA+1] += 0.5 * 0.50 * H
        F[2*nB+1] += 0.5 * 0.50 * H
        nA, nB = nid(ix, ny), nid(ix+1, ny)
        F[2*nA+1] -= 0.5 * 0.30 * H
        F[2*nB+1] -= 0.5 * 0.30 * H

    u = spla.spsolve(K, F)
    print(f"applied resultant, Y = {F[1::2].sum():.2f} kips")
    R_x0 = sum(k_spr * u[2*n+1] for n in y_spr_nodes["x0"])
    R_x100 = sum(k_spr * u[2*n+1] for n in y_spr_nodes["x100"])
    print(f"reaction, x=0 line = {R_x0:.2f} kips")
    print(f"reaction, x=100 line = {R_x100:.2f} kips")

    # Unit shear at element centre (xi=0, eta=0)
    # B_center for gamma_xy = du/dy + dv/dx
    dN_dx_c = 0.25 * np.array([-1, 1, 1, -1]) * (2.0 / H)
    dN_dy_c = 0.25 * np.array([-1, -1, 1, 1]) * (2.0 / H)
    max_q = 0.0
    for en in elem_nodes:
        ue = u[[2*n for n in en]]
        ve = u[[2*n+1 for n in en]]
        gamma = np.dot(dN_dy_c, ue) + np.dot(dN_dx_c, ve)
        q_plf = abs(Ghat * gamma) * 1000.0
        if q_plf > max_q:
            max_q = q_plf
    print(f"largest unit shear = {max_q:.1f} plf")

    max_bar = 0.0
    for nA, nB, d in bars:
        f_bar = abs(k_bar * (u[2*nB + d] - u[2*nA + d]))
        if f_bar > max_bar:
            max_bar = f_bar
    print(f"largest chord bar force = {max_bar:.2f} kips")
    print(f"largest displacement, Y = {np.max(np.abs(u[1::2])) * 12.0:.4f} in")

run_ve1()
