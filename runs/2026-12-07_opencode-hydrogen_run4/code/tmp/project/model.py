"""DIAPH-MT 1.0 structural model and wind/pier calculations for Building A2."""
import json
import math
import numpy as np
import pandas as pd
import scipy.sparse as sp
import scipy.sparse.linalg as spla
import openpyxl

import params


def velocity_pressure_psf(z_ft):
    """ASCE 7-16 / EOR-NDDC-A2-S01 Rev 2 Sec 4.2 velocity pressure q(z) [psf] (strength level)."""
    z_eff = max(float(z_ft), 15.0)
    kz = 2.01 * (z_eff / 900.0) ** (2.0 / 9.5)
    return 0.00256 * kz * params.KZT * params.KD * params.KE * (params.V_MPH ** 2)


def load_catalogues():
    """Load CDS-B36 deck table and KRS-CH chord section table."""
    wb_d = openpyxl.load_workbook(params.CDS_XLSX, data_only=True)
    ws_d = wb_d["Table 3 Diaphragm"]
    decks = []
    headers = [c for c in next(ws_d.iter_rows(min_row=1, max_row=1, values_only=True))]
    for r in ws_d.iter_rows(min_row=2, values_only=True):
        if r[0]:
            d = dict(zip(headers, r))
            d["capacity_asd_plf"] = d["nominal_shear_strength_plf"] / params.OMEGA_D
            decks.append(d)

    wb_c = openpyxl.load_workbook(params.KRS_CH_XLSX, data_only=True)
    ws_c = wb_c["Table 1 Sections"]
    chords = []
    c_headers = [c for c in next(ws_c.iter_rows(min_row=1, max_row=1, values_only=True))]
    for r in ws_c.iter_rows(min_row=2, values_only=True):
        if r[0]:
            chords.append(dict(zip(c_headers, r)))
    return pd.DataFrame(decks), pd.DataFrame(chords)


def load_asbuilt_panels_and_piers():
    """Parse IFC extract for panels and openings, compute vertical legs (piers) and stiffnesses."""
    panels = []
    openings_by_host = {}
    with open(params.IFC_EXTRACT) as f:
        for line in f:
            if not line.startswith("{"):
                continue
            obj = json.loads(line)
            if obj["type"] == "IfcWall":
                p = obj["psets"]["Pset_PrecastPanel"]
                panels.append({
                    "panel": p["PanelMark"],
                    "line": p["WallLine"],
                    "s0_ft": round(p["StartStationMm"] / 304.8, 6),
                    "s1_ft": round(p["EndStationMm"] / 304.8, 6),
                    "length_ft": round((p["EndStationMm"] - p["StartStationMm"]) / 304.8, 6),
                    "thickness_in": round(p["ThicknessMm"] / 25.4, 6),
                    "top_z_ft": round(p["TopElevationMm"] / 304.8, 6),
                })
            elif obj["type"] == "IfcOpeningElement":
                op = obj["psets"]["Pset_OpeningCommon"]
                openings_by_host.setdefault(obj["host"], []).append({
                    "name": obj["name"],
                    "s0_ft": round(op["StartStationMm"] / 304.8, 6),
                    "s1_ft": round(op["EndStationMm"] / 304.8, 6),
                    "z0_ft": round(op["SillElevationMm"] / 304.8, 6),
                    "z1_ft": round(op["HeadElevationMm"] / 304.8, 6),
                    "provenance": op["Provenance"],
                })

    # Order panels by wall line order S, E, N2, E2, N1, W and station
    line_order = {ln: i for i, ln in enumerate(["S", "E", "N2", "E2", "N1", "W"])}
    panels.sort(key=lambda r: (line_order[r["line"]], r["s0_ft"]))

    h_in = params.ROOF_DECK_EL_FT * 12.0
    piers = []
    pier_idx_by_panel = {}
    for p in panels:
        ops = sorted(openings_by_host.get(p["panel"], []), key=lambda o: o["s0_ft"])
        # Full-height strips between openings
        segs = []
        cur = p["s0_ft"]
        for o in ops:
            if o["s0_ft"] > cur + 1e-6:
                segs.append((cur, o["s0_ft"]))
            cur = max(cur, o["s1_ft"])
        if p["s1_ft"] > cur + 1e-6:
            segs.append((cur, p["s1_ft"]))

        valid_segs = [(a, b) for (a, b) in segs if (b - a) >= params.MIN_LEG_WIDTH_FT - 1e-9]
        p["openings"] = ops
        p["neglected_segs"] = [(a, b) for (a, b) in segs if (b - a) < params.MIN_LEG_WIDTH_FT - 1e-9]

        # Gross self-weight and resisting moment (Sec 5.8)
        gross_weight_kips = (
            p["length_ft"] * p["top_z_ft"] * (p["thickness_in"] / 12.0) * params.CONC_UNIT_WEIGHT_PCF / 1000.0
        )
        p["gross_weight_kips"] = gross_weight_kips
        p["M_res_kip_ft"] = params.ASD_DEAD_FACTOR * gross_weight_kips * (p["length_ft"] / 2.0)
        p["B1_cap_kips"] = params.BASE_B1_ASD_KIP_PER_FT * p["length_ft"]

        for leg_i, (a, b) in enumerate(valid_segs, start=1):
            w_ft = b - a
            L_in = w_ft * 12.0
            t_in = p["thickness_in"]
            I_in4 = t_in * (L_in ** 3) / 12.0
            A_in2 = t_in * L_in
            flex = (h_in ** 3) / (3.0 * params.EC_KSI * I_in4)
            shear = (1.2 * h_in) / (params.GC_KSI * A_in2)
            k_kip_per_in = 1.0 / (flex + shear)
            pier_id = f"{p['panel']}-L{leg_i}" if len(valid_segs) > 1 or len(ops) > 0 else f"{p['panel']}-L1"
            piers.append({
                "pier_id": pier_id,
                "panel": p["panel"],
                "line": p["line"],
                "s0_ft": round(a, 4),
                "s1_ft": round(b, 4),
                "mid_s_ft": 0.5 * (a + b),
                "width_ft": round(w_ft, 4),
                "thickness_in": round(t_in, 2),
                "top_z_ft": round(p["top_z_ft"], 2),
                "k_kip_per_in": k_kip_per_in,
            })
    return pd.DataFrame(panels), pd.DataFrame(piers)


def compute_wind_line_loads(panels_df):
    """Compute ASD roof-level wall line loads [plf] for all 12 scenarios.
    Returns:
      line_loads_df: scenario, line, line_load_plf, total_R_roof_kips
      panel_roof_loads: dict (scenario, panel) -> R_roof_asd_kips (for information)
    """
    cp_df = pd.read_csv(params.CP_CSV)
    cp_map = {(r["patch_id"], int(r["azimuth_deg"])): float(r["cp"]) for _, r in cp_df.iterrows()}

    qh = velocity_pressure_psf(params.ROOF_DECK_EL_FT)
    h = params.ROOF_DECK_EL_FT

    bands = [
        ("B1", 0.0, 7.0),
        ("B2", 7.0, 14.0),
        ("B3", 14.0, 21.0),
        ("B4", 21.0, 28.0),
    ]

    # Precompute full-pressure (0.6W ASD) roof reactions per azimuth and wall line
    line_lengths = {ln: info["s1"] - info["s0"] for ln, info in params.WALL_LINES.items()}
    az_line_R = {}
    for az in sorted(cp_df["azimuth_deg"].unique()):
        az = int(az)
        by_line = {ln: 0.0 for ln in params.WALL_LINES}
        for _, p in panels_df.iterrows():
            L = p["length_ft"]
            mark = p["panel"]
            ln = p["line"]
            top_z = p["top_z_ft"]
            r_panel_strength_lb = 0.0
            for bname, z0, z1 in bands:
                cp = cp_map[(f"{mark}-{bname}", az)]
                zc = 0.5 * (z0 + z1)
                area = L * (z1 - z0)
                r_panel_strength_lb += (qh * cp) * area * (zc / h)
            # Parapet band P
            qp = velocity_pressure_psf(top_z)
            gcpn = cp_map[(f"{mark}-P", az)]
            zc_p = 0.5 * (h + top_z)
            area_p = L * (top_z - h)
            r_panel_strength_lb += (qp * gcpn) * area_p * (zc_p / h)
            # Convert to ASD kips (0.6W)
            by_line[ln] += (params.ASD_WIND_FACTOR * r_panel_strength_lb) / 1000.0
        az_line_R[az] = by_line

    rows = []
    for scen, az, case_num, e_frac, B_ft in params.SCENARIOS:
        factor = 1.0 if case_num == 1 else 0.75
        for ln in ["S", "E", "N2", "E2", "N1", "W"]:
            R_kips = factor * az_line_R[az][ln]
            w_plf = (R_kips * 1000.0) / line_lengths[ln]
            rows.append({
                "scenario": scen,
                "azimuth_deg": az,
                "case": case_num,
                "e_frac": e_frac,
                "B_ft": B_ft,
                "line": ln,
                "line_load_plf": w_plf,
                "R_roof_kips": R_kips,
            })
    return pd.DataFrame(rows), qh


def is_in_roof(xc, yc):
    """Check if cell centre (xc, yc) is inside Building A2 roof outline and outside opening."""
    if xc < 0.0 or xc > params.BBOX_X_FT or yc < 0.0 or yc > params.BBOX_Y_FT:
        return False
    if xc > params.NOTCH_X0_FT and yc > params.NOTCH_Y0_FT:
        return False
    if (params.OPEN_X0_FT < xc < params.OPEN_X1_FT) and (params.OPEN_Y0_FT < yc < params.OPEN_Y1_FT):
        return False
    return True


def zone_of_cell(xc, yc):
    """Return deck zone_id containing cell centre (xc, yc)."""
    for zid, (x0, x1, y0, y1) in params.DECK_ZONES.items():
        if x0 < xc < x1 and y0 < yc < y1:
            return zid
    raise ValueError(f"Cell centre ({xc}, {yc}) not in any deck zone")


def build_q4_Ke_split(H, EAx, EAy):
    """Return (Ke_frame, Ke_shear_unit) for a square Q4 element of side H.
    Total Ke = Ke_frame + Ghat * Ke_shear_unit.
    """
    gp = [-1.0 / np.sqrt(3.0), 1.0 / np.sqrt(3.0)]
    D_frame = np.diag([EAx, EAy, 0.0])
    D_shear = np.diag([0.0, 0.0, 1.0])
    Ke_f = np.zeros((8, 8))
    Ke_s = np.zeros((8, 8))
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
            Ke_f += B.T @ D_frame @ B * detJ
            Ke_s += B.T @ D_shear @ B * detJ
    return Ke_f, Ke_s


class DiaphMTModel:
    """Preassembled DIAPH-MT 1.0 mesh for Building A2 at a given mesh size H."""

    def __init__(self, H, piers_df):
        self.H = float(H)
        nx = int(round(params.BBOX_X_FT / H))
        ny = int(round(params.BBOX_Y_FT / H))
        self.nx = nx
        self.ny = ny

        # Identify active cells and nodes
        active_cells = []
        node_map = {}
        node_coords = []
        for iy in range(ny):
            for ix in range(nx):
                xc = (ix + 0.5) * H
                yc = (iy + 0.5) * H
                if is_in_roof(xc, yc):
                    zid = zone_of_cell(xc, yc)
                    corners = [(ix, iy), (ix + 1, iy), (ix + 1, iy + 1), (ix, iy + 1)]
                    c_ids = []
                    for c in corners:
                        if c not in node_map:
                            node_map[c] = len(node_coords)
                            node_coords.append((c[0] * H, c[1] * H))
                        c_ids.append(node_map[c])
                    active_cells.append((xc, yc, zid, c_ids))

        self.n_elems = len(active_cells)
        self.n_nodes = len(node_coords)
        self.n_dofs = 2 * self.n_nodes
        self.node_map = node_map
        self.coords = np.array(node_coords, dtype=float)
        self.elem_centres = np.array([(c[0], c[1]) for c in active_cells], dtype=float)
        self.elem_zones = [c[2] for c in active_cells]
        self.elem_nodes = np.array([c[3] for c in active_cells], dtype=int)

        # Nodal tributary areas and diaphragm area centroid
        self.trib_area = np.zeros(self.n_nodes)
        cell_area = H * H
        for c_ids in self.elem_nodes:
            self.trib_area[c_ids] += 0.25 * cell_area
        total_area = self.trib_area.sum()
        self.xc = np.sum(self.trib_area * self.coords[:, 0]) / total_area
        self.yc = np.sum(self.trib_area * self.coords[:, 1]) / total_area

        # Build K_frame and per-zone unit K_shear matrices
        Ke_f, Ke_s = build_q4_Ke_split(H, params.EAX_KIP_PER_FT, params.EAY_KIP_PER_FT)
        f_rows, f_cols, f_vals = [], [], []
        z_triplets = {zid: ([], [], []) for zid in params.DECK_ZONES}

        for e_idx, (c_ids, zid) in enumerate(zip(self.elem_nodes, self.elem_zones)):
            dofs = []
            for n in c_ids:
                dofs.extend([2 * n, 2 * n + 1])
            zr, zc, zv = z_triplets[zid]
            for a in range(8):
                da = dofs[a]
                for b in range(8):
                    db = dofs[b]
                    if Ke_f[a, b] != 0.0:
                        f_rows.append(da); f_cols.append(db); f_vals.append(Ke_f[a, b])
                    if Ke_s[a, b] != 0.0:
                        zr.append(da); zc.append(db); zv.append(Ke_s[a, b])

        self.K_frame = sp.csc_matrix((f_vals, (f_rows, f_cols)), shape=(self.n_dofs, self.n_dofs))
        self.K_zone_unit = {
            zid: sp.csc_matrix((v, (r, c)), shape=(self.n_dofs, self.n_dofs))
            for zid, (r, c, v) in z_triplets.items()
        }

        # Build per-chord-line unit K_bar matrices (for unit EA = 1 kip -> K = EA * K_unit)
        self.chord_bars = {}
        self.K_chord_unit = {}
        for cid, (x0, y0, x1, y1, axis) in params.CHORD_LINES.items():
            bars = []
            r, c, v = [], [], []
            if axis == "X":
                iy = int(round(y0 / H))
                ix0, ix1 = int(round(x0 / H)), int(round(x1 / H))
                for ix in range(ix0, ix1):
                    nA = node_map[(ix, iy)]
                    nB = node_map[(ix + 1, iy)]
                    bars.append((nA, nB, 0))
                    dA, dB = 2 * nA, 2 * nB
                    val = 1.0 / H
                    r.extend([dA, dA, dB, dB])
                    c.extend([dA, dB, dA, dB])
                    v.extend([val, -val, -val, val])
            else:
                ix = int(round(x0 / H))
                iy0, iy1 = int(round(y0 / H)), int(round(y1 / H))
                for iy in range(iy0, iy1):
                    nA = node_map[(ix, iy)]
                    nB = node_map[(ix, iy + 1)]
                    bars.append((nA, nB, 1))
                    dA, dB = 2 * nA + 1, 2 * nB + 1
                    val = 1.0 / H
                    r.extend([dA, dA, dB, dB])
                    c.extend([dA, dB, dA, dB])
                    v.extend([val, -val, -val, val])
            self.chord_bars[cid] = bars
            self.K_chord_unit[cid] = sp.csc_matrix((v, (r, c)), shape=(self.n_dofs, self.n_dofs))

        # Attach pier springs (Sec 9.4)
        s_rows, s_cols, s_vals = [], [], []
        self.pier_attachments = []  # list of (pier_row_dict, node_id, dof_dir_0or1, k_kip_per_ft)
        self.line_piers = {ln: [] for ln in params.WALL_LINES}
        for _, pr in piers_df.iterrows():
            ln = pr["line"]
            info = params.WALL_LINES[ln]
            mid_s = pr["mid_s_ft"]
            # Grid coordinate along wall line
            idx_along = int(round(mid_s / H))
            idx_fixed = int(round(info["coord"] / H))
            if info["dir"] == "X":
                nid = node_map[(idx_along, idx_fixed)]
                dof_dir = 0
            else:
                nid = node_map[(idx_fixed, idx_along)]
                dof_dir = 1
            k_ft = pr["k_kip_per_in"] * 12.0
            dof = 2 * nid + dof_dir
            s_rows.append(dof); s_cols.append(dof); s_vals.append(k_ft)
            rec = (pr.to_dict(), nid, dof_dir, k_ft)
            self.pier_attachments.append(rec)
            self.line_piers[ln].append(rec)
        self.K_springs = sp.csc_matrix((s_vals, (s_rows, s_cols)), shape=(self.n_dofs, self.n_dofs))

        # Precompute edge elements for each wall line (Sec 9.6)
        # Element has an edge on wall line if its centre is H/2 away from wall line and within [s0, s1]
        self.line_edge_elems = {}
        for ln, info in params.WALL_LINES.items():
            idxs = []
            for e_idx, (xc, yc) in enumerate(self.elem_centres):
                if info["dir"] == "X":
                    if abs(abs(yc - info["coord"]) - 0.5 * H) < 1e-6 and info["s0"] < xc < info["s1"]:
                        idxs.append(e_idx)
                else:
                    if abs(abs(xc - info["coord"]) - 0.5 * H) < 1e-6 and info["s0"] < yc < info["s1"]:
                        idxs.append(e_idx)
            self.line_edge_elems[ln] = np.array(idxs, dtype=int)

        # Precompute report station element index (Sec 9.6 & 11.2.1)
        self.report_elem_idx = {}
        for ln, info in params.WALL_LINES.items():
            L_line = info["s1"] - info["s0"]
            e_pool = self.line_edge_elems[ln]
            for frac in params.REPORT_STATIONS:
                s_target = info["s0"] + frac * L_line
                if info["dir"] == "X":
                    dists = np.abs(self.elem_centres[e_pool, 0] - s_target)
                else:
                    dists = np.abs(self.elem_centres[e_pool, 1] - s_target)
                # Note: if equidistant (e.g. exact boundary), argmin picks first (lower s)
                best_local = int(np.argmin(dists))
                self.report_elem_idx[(ln, frac)] = int(e_pool[best_local])

        # Precompute gradient operators at element centres for unit shear recovery
        self.dN_dx_c = 0.25 * np.array([-1.0, 1.0, 1.0, -1.0]) * (2.0 / H)
        self.dN_dy_c = 0.25 * np.array([-1.0, -1.0, 1.0, 1.0]) * (2.0 / H)

    def build_load_matrix(self, line_loads_df):
        """Build RHS matrix F of shape (n_dofs, 12) for all 12 wind scenarios."""
        H = self.H
        F = np.zeros((self.n_dofs, len(params.SCENARIOS)))
        ll_map = {(r["scenario"], r["line"]): r["line_load_plf"] for _, r in line_loads_df.iterrows()}

        for s_idx, (scen, az, case_num, e_frac, B_ft) in enumerate(params.SCENARIOS):
            f_vec = np.zeros(self.n_dofs)
            Fx_tot = 0.0
            Fy_tot = 0.0
            for ln, info in params.WALL_LINES.items():
                w_kip_ft = ll_map[(scen, ln)] / 1000.0
                nx_in, ny_in = info["normal"]
                i0 = int(round(info["s0"] / H))
                i1 = int(round(info["s1"] / H))
                if info["dir"] == "X":
                    iy = int(round(info["coord"] / H))
                    for ix in range(i0, i1):
                        nA = self.node_map[(ix, iy)]
                        nB = self.node_map[(ix + 1, iy)]
                        f_vec[2 * nA + 1] += 0.5 * w_kip_ft * H * ny_in
                        f_vec[2 * nB + 1] += 0.5 * w_kip_ft * H * ny_in
                else:
                    ix = int(round(info["coord"] / H))
                    for iy in range(i0, i1):
                        nA = self.node_map[(ix, iy)]
                        nB = self.node_map[(ix, iy + 1)]
                        f_vec[2 * nA] += 0.5 * w_kip_ft * H * nx_in
                        f_vec[2 * nB] += 0.5 * w_kip_ft * H * nx_in
                L_line = info["s1"] - info["s0"]
                Fx_tot += w_kip_ft * L_line * nx_in
                Fy_tot += w_kip_ft * L_line * ny_in

            if case_num == 2:
                # Torsional moment M_T = e * B * |F_dir|
                F_dir = abs(Fy_tot) if az in (0, 180) else abs(Fx_tot)
                M_T = e_frac * B_ft * F_dir
                dx = self.coords[:, 0] - self.xc
                dy = self.coords[:, 1] - self.yc
                denom = np.sum(self.trib_area * (dx * dx + dy * dy))
                alpha = M_T / denom
                f_vec[0::2] += alpha * self.trib_area * (-dy)
                f_vec[1::2] += alpha * self.trib_area * (dx)

            F[:, s_idx] = f_vec
        return F

    def assemble_K(self, zone_G_prime_used, chord_areas_in2):
        """Assemble global stiffness matrix K [kip/ft]."""
        K = self.K_frame + self.K_springs
        for zid, gp in zone_G_prime_used.items():
            Ghat = 12.0 * gp
            K = K + Ghat * self.K_zone_unit[zid]
        for cid, area in chord_areas_in2.items():
            EA = area * params.ES_KSI
            K = K + EA * self.K_chord_unit[cid]
        return K.tocsc()

    def solve_all(self, zone_G_prime_used, chord_areas_in2, F):
        """Solve all 12 load cases at once and return displacement matrix U (n_dofs, 12) in ft."""
        K = self.assemble_K(zone_G_prime_used, chord_areas_in2)
        lu = spla.splu(K)
        return lu.solve(F)

    def postprocess(self, U, zone_G_prime_used, chord_areas_in2):
        """Vectorized postprocessing of all 12 scenarios."""
        n_scen = U.shape[1]
        # 1. Element shear strains -> unit shears [plf]
        # U_elem_x: (n_elems, 4, n_scen)
        Ux = U[2 * self.elem_nodes, :]       # (n_elems, 4, n_scen)
        Uy = U[2 * self.elem_nodes + 1, :]   # (n_elems, 4, n_scen)
        gamma = np.einsum("j,ejs->es", self.dN_dy_c, Ux) + np.einsum("j,ejs->es", self.dN_dx_c, Uy)
        Ghat_elem = np.array([12.0 * zone_G_prime_used[z] for z in self.elem_zones])[:, None]
        unit_shear_plf = np.abs(Ghat_elem * gamma) * 1000.0  # (n_elems, n_scen)

        # Max unit shear per zone across all scenarios
        zone_max_shear = {}
        for zid in params.DECK_ZONES:
            mask = np.array([z == zid for z in self.elem_zones])
            zone_max_shear[zid] = float(unit_shear_plf[mask, :].max())

        # 2. Chord forces [kips] per chord line and scenario
        chord_max_force = {}
        for cid, bars in self.chord_bars.items():
            k_bar = (chord_areas_in2[cid] * params.ES_KSI) / self.H
            nA = np.array([b[0] for b in bars])
            nB = np.array([b[1] for b in bars])
            d = bars[0][2]
            du = U[2 * nB + d, :] - U[2 * nA + d, :]  # (n_bars, n_scen)
            f_bars = np.abs(k_bar * du)
            chord_max_force[cid] = f_bars.max(axis=0)  # (n_scen,)

        # 3. Wall line reactions [kips], pier shears [kips], and deflections [in]
        line_reactions = {}
        for ln, recs in self.line_piers.items():
            tot = np.zeros(n_scen)
            for pr, nid, dof_dir, k_ft in recs:
                tot += k_ft * U[2 * nid + dof_dir, :]
            line_reactions[ln] = np.abs(tot)

        # Pier-level & Panel-level forces (for B1, E1, T1, drift)
        pier_forces = np.zeros((len(self.pier_attachments), n_scen))
        pier_disps_in = np.zeros((len(self.pier_attachments), n_scen))
        for i, (pr, nid, dof_dir, k_ft) in enumerate(self.pier_attachments):
            u_ft = U[2 * nid + dof_dir, :]
            pier_forces[i, :] = np.abs(k_ft * u_ft)
            pier_disps_in[i, :] = np.abs(u_ft) * 12.0

        # Relative diaphragm deflection (Sec 8.2)
        # "stiffness-weighted mean displacement of the piers that resist that axis"
        x_piers = [(nid, dof_dir, k_ft) for (_, nid, dof_dir, k_ft) in self.pier_attachments if dof_dir == 0]
        y_piers = [(nid, dof_dir, k_ft) for (_, nid, dof_dir, k_ft) in self.pier_attachments if dof_dir == 1]

        kx_sum = sum(k for _, _, k in x_piers)
        ux_mean = sum(k * U[2 * nid, :] for nid, _, k in x_piers) / kx_sum  # (n_scen,)
        ky_sum = sum(k for _, _, k in y_piers)
        uy_mean = sum(k * U[2 * nid + 1, :] for nid, _, k in y_piers) / ky_sum

        rel_defl_x_in = np.max(np.abs(U[0::2, :] - ux_mean[None, :]), axis=0) * 12.0
        rel_defl_y_in = np.max(np.abs(U[1::2, :] - uy_mean[None, :]), axis=0) * 12.0

        return {
            "unit_shear_plf": unit_shear_plf,
            "zone_max_shear": zone_max_shear,
            "chord_max_force": chord_max_force,
            "line_reactions": line_reactions,
            "pier_forces": pier_forces,
            "pier_disps_in": pier_disps_in,
            "rel_defl_x_in": rel_defl_x_in,
            "rel_defl_y_in": rel_defl_y_in,
        }


if __name__ == "__main__":
    decks_df, chords_df = load_catalogues()
    panels_df, piers_df = load_asbuilt_panels_and_piers()
    ll_df, qh = compute_wind_line_loads(panels_df)
    print(f"q_h = {qh:.4f} psf, q(31) = {velocity_pressure_psf(31.0):.4f} psf, q(36) = {velocity_pressure_psf(36.0):.4f} psf")
    print(f"Ke = {params.KE:.6f}")
    print(f"Panels: {len(panels_df)}, Piers: {len(piers_df)}")
    print("Neglected legs:")
    for _, p in panels_df.iterrows():
        if p["neglected_segs"]:
            print(f"  {p['panel']}: {p['neglected_segs']}")
    print("\nWind line loads (plf, ASD):")
    piv = ll_df.pivot(index="scenario", columns="line", values="line_load_plf")[["S", "E", "N2", "E2", "N1", "W"]]
    print(piv.round(2))
