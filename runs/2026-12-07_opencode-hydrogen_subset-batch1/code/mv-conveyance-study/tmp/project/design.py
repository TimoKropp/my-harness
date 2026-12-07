"""Route designs, structures, pulls, and take-offs for all 7 items and all evaluated conveyance types."""
import math
import params
import site_geo
import electrical
import estimating

def build_study():
    ADMISSIBILITY = {
        "C01": {
            "CEDB":    ("Y", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.2.1"),
            "UEDB":    ("N", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.2.1"),
            "DBC":     ("N", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.3.1"),
            "HDD":     ("N", "PCSFA-IEDS 4.3; UFC 3-550-01 3-11.4.1"),
            "OH":      ("N", "PCSFA-IEDS 4.1, 4.6, 4.9; UFC 3-550-01 3-11.1.1; OH-ACSR-01 Table 2"),
        },
        "C02": {
            "CEDB":    ("Y", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.2.1"),
            "UEDB":    ("N", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.2.1"),
            "DBC":     ("N", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.3.1"),
            "HDD":     ("N", "PCSFA-IEDS 4.3; UFC 3-550-01 3-11.4.1"),
            "OH":      ("N", "PCSFA-IEDS 4.1, 4.6, 4.9; OH-ACSR-01 Table 2 (477 ACSR 532 A < 560 A)"),
        },
        "C03": {
            "CEDB":    ("Y", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.2.1"),
            "UEDB":    ("N", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.2.1"),
            "DBC":     ("N", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.3.1"),
            "HDD":     ("N", "PCSFA-IEDS 4.3; UFC 3-550-01 3-11.4.1"),
            "OH":      ("N", "PCSFA-IEDS 4.1; UFC 3-550-01 3-11.1.1"),
        },
        "C04": {
            "CEDB":    ("Y", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.2.1"),
            "UEDB":    ("N", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.2.1"),
            "DBC":     ("N", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.3.1"),
            "HDD":     ("N", "PCSFA-IEDS 4.3; UFC 3-550-01 3-11.4.1"),
            "OH":      ("N", "PCSFA-IEDS 4.1; RFP 01 11 00 1.4"),
        },
        "C06": {
            "CEDB":    ("Y", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.2.1"),
            "UEDB":    ("N", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.2.1"),
            "DBC":     ("N", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.3.1"),
            "HDD":     ("N", "PCSFA-IEDS 4.3; UFC 3-550-01 3-11.4.1"),
            "OH":      ("Y", "PCSFA-IEDS 4.1, 4.9; UFC 3-550-01 3-10"),
        },
        "C07": {
            "CEDB":    ("Y", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.2.1"),
            "UEDB":    ("N", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.2.1"),
            "DBC":     ("N", "PCSFA-IEDS 4.2; UFC 3-550-01 3-11.3.1"),
            "HDD":     ("N", "PCSFA-IEDS 4.3; UFC 3-550-01 3-11.4.1"),
            "OH":      ("N", "PCSFA-IEDS 4.1; UFC 3-550-01 3-11.1.1"),
        },
        "C05": {
            "RMC":     ("Y", "UFC 3-520-01 Table 3-1 Art 328/344; UFGS 26 20 00 3.1.6.7; PCSFA-IEDS 5.1"),
            "EMT":     ("N", "UFGS 26 20 00 3.1.6.7, 3.1.6.2(c); UFC 3-520-01 Table 3-1 Art 358"),
            "TRAY-EN": ("N", "PCSFA-IEDS 5.1; UFC 3-520-01 Table 3-1 Art 392 (18 in required > 14/16 in)"),
            "TRAY-LD": ("N", "UFC 3-520-01 Table 3-1 Art 328; PCSFA-IEDS 5.1"),
        },
    }

    rec_designs = {
        "C01": {
            "type": "CEDB", "cable_size": "500", "sets": 2, "oh_cond": "",
            "amp_per_set": electrical.ductbank_ampacity("500", 2, 104, 100, 30, 25),
            "segs": [
                {"method": "CE", "pts": [(280,640),(320,640),(360,680),(455,680)], "cover": 30, "rows": 1, "cols": 3, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                {"method": "CE", "pts": [(455,680),(750,680)], "cover": 30, "rows": 1, "cols": 3, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                {"method": "HDD", "pts": [(750,680),(800,680)], "cover": 84, "rows": 1, "cols": 4, "duct": 6, "spares": 2, "shared": "", "reinf": "N"},
                {"method": "CE", "pts": [(800,680),(910,680)], "cover": 30, "rows": 1, "cols": 3, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                {"method": "CE", "pts": [(910,680),(1030,730),(1100,730)], "cover": 30, "rows": 1, "cols": 3, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
            ],
            "mhs": [
                ("MH-C01-1", 455.0, 680.0),
                ("MH-C01-2", 910.0, 680.0),
            ],
        },
        "C02": {
            "type": "CEDB", "cable_size": "350", "sets": 2, "oh_cond": "",
            "amp_per_set": electrical.ductbank_ampacity("350", 2, 112, 100, 30, 25),
            "segs": [
                {"method": "CE", "pts": [(280,520),(285,415),(370,380)], "cover": 30, "rows": 1, "cols": 3, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                {"method": "CE", "pts": [(370,380),(450,300),(700,300)], "cover": 30, "rows": 1, "cols": 3, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                {"method": "CE", "pts": [(700,300),(750,300)], "cover": 30, "rows": 1, "cols": 3, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                {"method": "HDD", "pts": [(750,300),(800,300)], "cover": 84, "rows": 1, "cols": 4, "duct": 6, "spares": 2, "shared": "", "reinf": "N"},
                {"method": "CE", "pts": [(800,300),(1250,300)], "cover": 30, "rows": 1, "cols": 3, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                {"method": "CE", "pts": [(1250,300),(1330,300),(1330,420)], "cover": 30, "rows": 1, "cols": 3, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
            ],
            "mhs": [
                ("MH-C02-1", 370.0, 380.0),
                ("MH-C02-2", 700.0, 300.0),
                ("MH-C02-3", 1250.0, 300.0),
            ],
        },
        "C03": {
            "type": "CEDB", "cable_size": "350", "sets": 1, "oh_cond": "",
            "amp_per_set": electrical.ductbank_ampacity("350", 1, 88, 75, 30, 25),
            "segs": [
                {"method": "CE", "pts": [(240,700),(240,730),(210,760),(210,860)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                {"method": "CE", "pts": [(210,860),(210,951),(440,951)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                {"method": "CE", "pts": [(440,951),(440,960)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
            ],
            "mhs": [
                ("MH-C03-1", 210.0, 860.0),
                ("MH-C03-2", 440.0, 951.0),
            ],
        },
        "C04": {
            "type": "CEDB", "cable_size": "250", "sets": 1, "oh_cond": "",
            "amp_per_set": electrical.ductbank_ampacity("250", 2, 99, 75, 30, 25),
            "segs": [
                {"method": "CE", "pts": [(600,1020),(620,1020),(640,1000)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "Y"},
                {"method": "CE", "pts": [(640,1000),(750,1000)], "cover": 30, "rows": 1, "cols": 3, "duct": 5, "spares": 1, "shared": "C07", "reinf": "Y"},
                {"method": "HDD", "pts": [(750,1000),(800,1000)], "cover": 84, "rows": 1, "cols": 4, "duct": 5, "spares": 2, "shared": "C07", "reinf": "N"},
                {"method": "CE", "pts": [(800,1000),(860,1000)], "cover": 30, "rows": 1, "cols": 3, "duct": 5, "spares": 1, "shared": "C07", "reinf": "N"},
                {"method": "CE", "pts": [(860,1000),(1030,1000)], "cover": 30, "rows": 1, "cols": 3, "duct": 5, "spares": 1, "shared": "C07", "reinf": "N"},
                {"method": "CE", "pts": [(1030,1000),(1350,1030)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                {"method": "CE", "pts": [(1350,1030),(1565,1030)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                {"method": "HDD", "pts": [(1565,1030),(1675,1030)], "cover": 120, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                {"method": "CE", "pts": [(1675,1030),(1700,1030)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                {"method": "CE", "pts": [(1700,1030),(1760,1160)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
            ],
            "mhs": [
                ("MH-C047-1", 860.0, 1000.0),
                ("MH-C047-2", 1030.0, 1000.0),
                ("MH-C04-3", 1350.0, 1030.0),
                ("MH-C04-4", 1700.0, 1030.0),
            ],
        },
        "C07": {
            "type": "CEDB", "cable_size": "250", "sets": 1, "oh_cond": "",
            "amp_per_set": electrical.ductbank_ampacity("250", 2, 99, 75, 30, 25),
            "segs": [
                {"method": "CE", "pts": [(470,1060),(470,1070),(480,1085),(640,1085),(640,1000)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "Y"},
                {"method": "CE", "pts": [(640,1000),(750,1000)], "cover": 30, "rows": 1, "cols": 3, "duct": 5, "spares": 1, "shared": "C04", "reinf": "Y"},
                {"method": "HDD", "pts": [(750,1000),(800,1000)], "cover": 84, "rows": 1, "cols": 4, "duct": 5, "spares": 2, "shared": "C04", "reinf": "N"},
                {"method": "CE", "pts": [(800,1000),(860,1000)], "cover": 30, "rows": 1, "cols": 3, "duct": 5, "spares": 1, "shared": "C04", "reinf": "N"},
                {"method": "CE", "pts": [(860,1000),(1030,1000)], "cover": 30, "rows": 1, "cols": 3, "duct": 5, "spares": 1, "shared": "C04", "reinf": "N"},
                {"method": "CE", "pts": [(1030,1000),(1030,1180)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
            ],
            "mhs": [
                ("MH-C047-1", 860.0, 1000.0),
                ("MH-C047-2", 1030.0, 1000.0),
            ],
        },
        "C06": {
            "type": "OH", "cable_size": "250", "sets": 1, "oh_cond": "1/0",
            "amp_per_set": 196.0,
            "segs": [
                {"method": "CE", "pts": [(180,480),(195,460),(195,295)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                {"method": "OH", "pts": [(195,295),(1750,240),(1750,130)], "cover": None, "rows": None, "cols": None, "duct": None, "spares": None, "shared": "", "reinf": "N"},
                {"method": "CE", "pts": [(1750,130),(1800,130)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
            ],
            "mhs": [],
        },
        "C05": {
            "type": "RMC", "cable_size": "250", "sets": 2, "oh_cond": "",
            "amp_per_set": electrical.air_ampacity("250", "conduit in air", 40),
            "segs": [
                {"method": "RMC", "pts": [(1130,730),(1130,695),(1300,695)], "cover": None, "rows": None, "cols": None, "duct": 5, "spares": 0, "shared": "", "reinf": "N"},
                {"method": "RMC", "pts": [(1300,695),(1440,695),(1440,640)], "cover": None, "rows": None, "cols": None, "duct": 5, "spares": 0, "shared": "", "reinf": "N"},
            ],
            "mhs": [],
        },
    }

    def segment_pav_cut_len(s):
        if s["method"] not in ("CE", "UE", "DB"):
            return 0.0
        tot = 0.0
        for pname, (x0, y0, x1, y1, ok) in params.PAVEMENTS.items():
            if ok:
                tot += site_geo.polyline_rect_intersection_length(s["pts"], (x0, y0, x1, y1))
        return tot

    def calc_site_takeoff(iid, ctype, segs, mhs, cable_size, sets, oh_cond=""):
        lines = []
        total_len = sum(site_geo.polyline_length(s["pts"]) for s in segs)
        ug_len = 0.0
        db_len = 0.0
        for s in segs:
            m = s["method"]
            L = site_geo.polyline_length(s["pts"])
            k_share = 2.0 if s["shared"] else 1.0
            share = 1.0 / k_share
            if m in ("CE", "UE"):
                n_ducts = s["rows"] * s["cols"]
                od, _ = params.CONDUIT_DIMS[("EB20" if m == "CE" else "SCH40", s["duct"])]
                env_w_in = s["cols"] * od + (s["cols"] - 1) * 3.0 + (6.0 if m == "CE" else 0.0)
                env_h_in = s["rows"] * od + (s["rows"] - 1) * 3.0 + (6.0 if m == "CE" else 0.0)
                trench_w_ft = (env_w_in + 12.0) / 12.0
                depth_ft = (s["cover"] + env_h_in + 3.0) / 12.0
                _, bos = site_geo.max_rho_along_polyline(s["pts"])
                stypes = [site_geo.osha_soil_type_for_boring(b, depth_ft) for b in bos]
                worst_soil = "C" if "C" in stypes else ("B" if "B" in stypes else "A")
                slope = site_geo.osha_slope_h_per_v(worst_soil) if depth_ft >= 5.0 else 0.0
                avg_w_ft = trench_w_ft + (slope * depth_ft if depth_ft >= 5.0 else 0.0)
                ex_cy = L * avg_w_ft * depth_ft / 27.0
                env_cy = L * (env_w_in / 12.0) * (env_h_in / 12.0) / 27.0
                sand_cy = 0.0 if m == "CE" else L * (trench_w_ft * ((env_h_in + 9.0) / 12.0) - (env_w_in / 12.0) * (env_h_in / 12.0)) / 27.0
                bf_cy = max(0.0, ex_cy - env_cy - sand_cy)

                lines.append(estimating.price_takeoff_line("EX-MACH", ex_cy * share))
                lines.append(estimating.price_takeoff_line("BF-COMP", bf_cy * share))
                if sand_cy > 0:
                    lines.append(estimating.price_takeoff_line("SAND-BED", sand_cy * share))
                d_mat = ("EB20-" if m == "CE" else "SCH40-") + str(s["duct"])
                lines.append(estimating.price_takeoff_line("DUCT-CE" if m == "CE" else "DUCT-UE", n_ducts * L * share, mat_code=d_mat))
                lines.append(estimating.price_takeoff_line("SPACER", n_ducts * (math.floor(L / 5.0) + 1) * share))
                if m == "CE":
                    conc_cy = L * ((env_w_in * env_h_in - n_ducts * math.pi / 4.0 * od * od) / 144.0) / 27.0
                    lines.append(estimating.price_takeoff_line("CONC-PL", conc_cy * share))
                    if s["reinf"] == "Y":
                        nbars = 6 if env_w_in > 30.0 else 4
                        tie_len_ft = (2.0 * (env_w_in - 3.0) + 2.0 * (env_h_in - 3.0)) / 12.0
                        nties = math.floor(L / 3.0) + 1
                        rebar_lb = nbars * L * 0.668 + nties * tie_len_ft * 0.376
                        lines.append(estimating.price_takeoff_line("REBAR", rebar_lb * share))
                lines.append(estimating.price_takeoff_line("GND-DB", L * share))
                lines.append(estimating.price_takeoff_line("TAPE", L * share))
                pav_len = segment_pav_cut_len(s)
                if pav_len > 0:
                    top_w_ft = trench_w_ft + (2.0 * slope * depth_ft if depth_ft >= 5.0 else 0.0)
                    pav_sy = pav_len * (top_w_ft + 2.0) / 9.0
                    lines.append(estimating.price_takeoff_line("PAVE-CUT", pav_sy * share))
                if depth_ft >= 5.0:
                    lines.append(estimating.price_takeoff_line("TBOX", L * share))
                if any(b[5] is not None and depth_ft > b[5] for b in bos):
                    lines.append(estimating.price_takeoff_line("DEWATER", L * share))
                ug_len += L
            elif m == "DB":
                od_cbl = params.CABLE_DATA[cable_size][0]
                w_ft = 8.0 / 12.0
                h_in = 2.155 * od_cbl
                d_ft = (s["cover"] + h_in + 3.0) / 12.0
                sand_cy = L * w_ft * ((h_in + 6.0) / 12.0) / 27.0
                ex_cy = L * w_ft * d_ft / 27.0
                bf_cy = max(0.0, ex_cy - sand_cy)
                lines.append(estimating.price_takeoff_line("EX-TRCH", L))
                lines.append(estimating.price_takeoff_line("BF-COMP", bf_cy))
                lines.append(estimating.price_takeoff_line("SAND-BED", sand_cy))
                lines.append(estimating.price_takeoff_line("GND-DB", L))
                lines.append(estimating.price_takeoff_line("TAPE", L))
                pav_len = segment_pav_cut_len(s)
                if pav_len > 0:
                    pav_sy = pav_len * (w_ft + 2.0) / 9.0
                    lines.append(estimating.price_takeoff_line("PAVE-CUT", pav_sy))
                db_len += L
                ug_len += L
            elif m == "HDD":
                n_cond = s["rows"] * s["cols"]
                sub_p = estimating.hdd_quote_price(n_cond, L, s["cover"])
                lines.append(estimating.price_takeoff_line("SUB-HDD", 1.0 * share, sub_usd=sub_p * share, unit_override="EA"))
                ug_len += L
            elif m == "OH":
                max_span = params.ACSR_DATA[oh_cond][4]
                oh_len = L
                n_poles_45 = 0
                n_poles_50 = 0
                for a, b in zip(s["pts"][:-1], s["pts"][1:]):
                    sl = site_geo.dist(a, b)
                    if sl < 1e-6:
                        continue
                    n_spans = max(1, math.ceil(sl / min(max_span, 210.0)))
                    n_poles_45 += n_spans
                n_poles_45 += 1
                if site_geo.check_pavement_crossings(s["pts"]).get("MISSION-DR"):
                    n_poles_50 += 2
                    n_poles_45 = max(0, n_poles_45 - 2)
                n_tot_poles = n_poles_45 + n_poles_50
                n_angles_gt5 = sum(1 for ang in site_geo.polyline_angles_rad(s["pts"]) if math.degrees(ang) > 5.0)
                n_de_angles = sum(1 for ang in site_geo.polyline_angles_rad(s["pts"]) if math.degrees(ang) > 60.0)
                n_guys = 2 + 2 * n_de_angles + (n_angles_gt5 - n_de_angles)
                n_xarms = n_tot_poles + 2 + n_de_angles
                if n_poles_45 > 0:
                    lines.append(estimating.price_takeoff_line("POLE-SET", n_poles_45, mat_code="POLE-45"))
                if n_poles_50 > 0:
                    lines.append(estimating.price_takeoff_line("POLE-SET", n_poles_50, mat_code="POLE-50"))
                lines.append(estimating.price_takeoff_line("POLE-HOLE", n_tot_poles))
                lines.append(estimating.price_takeoff_line("XARM", n_xarms))
                lines.append(estimating.price_takeoff_line("GUY", n_guys))
                lines.append(estimating.price_takeoff_line("RISER", 2 * sets))
                str_mult = 1.414 if oh_cond in ("336.4", "477") else 1.0
                cond_ft = 3.0 * oh_len * 1.015
                lines.append(estimating.price_takeoff_line("STRING", cond_ft, mat_code=f"ACSR-{oh_cond}", mh_mult=str_mult))

        for mh_id, mx, my in mhs:
            k_mh = 2.0 if "C047" in mh_id else 1.0
            sh = 1.0 / k_mh
            b = site_geo.nearest_boring((mx, my))
            st = site_geo.osha_soil_type_for_boring(b, 8.0)
            slp = site_geo.osha_slope_h_per_v(st)
            w0, l0, h = 11.33, 13.33, 8.0
            w1, l1 = w0 + 2 * slp * h, l0 + 2 * slp * h
            ex_mh_cy = (h / 6.0) * (w0*l0 + w1*l1 + 4*((w0+w1)/2.0)*((l0+l1)/2.0)) / 27.0
            rock_cy = (w0 * l0 * 0.5) / 27.0
            mh_vol_cy = (7.33 * 9.33 * 7.0) / 27.0
            bf_mh_cy = max(0.0, ex_mh_cy - mh_vol_cy - rock_cy)
            lines.append(estimating.price_takeoff_line("EX-MACH", ex_mh_cy * sh))
            lines.append(estimating.price_takeoff_line("BF-COMP", bf_mh_cy * sh))
            lines.append(estimating.price_takeoff_line("MH-SET", 1.0 * sh))
            lines.append(estimating.price_takeoff_line("MH-BASE", rock_cy * sh))
            if b[5] is not None and 8.0 > b[5]:
                lines.append(estimating.price_takeoff_line("DEWATER", 25.0 * sh))

        if ug_len > 0:
            if ctype == "OH":
                ckt_ft = sets * (ug_len + 2 * 18.0 + 2 * 40.0)
            else:
                ckt_ft = sets * (ug_len + 6.0 * len(mhs) + 2 * 18.0)
            if db_len > 0:
                lines.append(estimating.price_takeoff_line("DBC-LAY", sets * db_len, mat_code=f"CBL-{cable_size}"))
            pull_len = ckt_ft - sets * db_len
            if pull_len > 0:
                pcode = "PULL-MV" if cable_size in ("1/0", "2/0", "4/0") else "PULL-MV-L"
                lines.append(estimating.price_takeoff_line(pcode, pull_len, mat_code=f"CBL-{cable_size}"))
            lines.append(estimating.price_takeoff_line("TERM-MV", 3 * sets * 2))
            if len(mhs) > 0:
                lines.append(estimating.price_takeoff_line("FIREPROOF", 12.0 * 3 * sets * len(mhs)))
            n_splices = max(0, math.floor(ug_len / params.REEL_MAX_FT))
            if n_splices > 0:
                lines.append(estimating.price_takeoff_line("SPLICE-MV", 3 * sets * n_splices))

        agg = {}
        for ln in lines:
            c = ln["code"]
            if c not in agg:
                agg[c] = dict(ln)
            else:
                for f in ("quantity", "labor_mh", "labor_usd", "equipment_usd", "material_usd", "subcontract_usd"):
                    agg[c][f] = round(agg[c][f] + ln[f], 4 if f in ("quantity", "labor_mh") else 2)
        return list(agg.values()), total_len

    items_rows = []
    segments_rows = []
    structures_rows = []
    pulls_rows = []
    alternatives_rows = []
    takeoff_rows = []

    for iid in ["C01", "C02", "C03", "C04", "C05", "C06", "C07"]:
        d = rec_designs[iid]
        for idx, s in enumerate(d["segs"], 1):
            m = s["method"]
            if m in ("CE", "HDD") and iid != "C05":
                od, _ = params.CONDUIT_DIMS[("EB20" if m == "CE" else "HDPE", s["duct"])]
                env_h = s["rows"] * od + (s["rows"] - 1) * 3.0 + (6.0 if m == "CE" else 0.0)
                depth_ft = (s["cover"] + env_h + 3.0) / 12.0
                _, bos = site_geo.max_rho_along_polyline(s["pts"])
                st = "C" if any(site_geo.osha_soil_type_for_boring(b, depth_ft) == "C" for b in bos) else "B"
                psys = "box" if depth_ft >= 5.0 and m == "CE" else "none"
                slp = "" if psys != "slope" else site_geo.osha_slope_h_per_v(st)
                dw = "Y" if (m == "CE" and any(b[5] is not None and depth_ft > b[5] for b in bos)) else "N"
            else:
                st = ""
                psys = "none" if m == "OH" else ""
                slp = ""
                dw = "N" if m == "OH" else ""
            route_str = "; ".join(f"{p[0]:.1f},{p[1]:.1f}" for p in s["pts"])
            segments_rows.append({
                "item_id": iid, "seg_no": idx, "method": m, "route": route_str,
                "cover_in": s["cover"] if s["cover"] is not None else "",
                "duct_rows": s["rows"] if s["rows"] is not None else "",
                "duct_cols": s["cols"] if s["cols"] is not None else "",
                "duct_size_in": s["duct"] if s["duct"] is not None else "",
                "spare_ducts": s["spares"] if s["spares"] is not None else "",
                "shared_with": s["shared"],
                "reinforced": s["reinf"],
                "soil_type": st,
                "protective_system": psys,
                "slope_h_per_v": slp,
                "dewatering": dw,
            })

        for mh_id, mx, my in d["mhs"]:
            b = site_geo.nearest_boring((mx, my))
            st = site_geo.osha_soil_type_for_boring(b, 8.0)
            slp = site_geo.osha_slope_h_per_v(st)
            structures_rows.append({
                "item_id": iid, "structure_id": mh_id, "kind": "MH",
                "x_ft": mx, "y_ft": my, "pole_height_ft": "", "guys": "", "dead_end": "",
                "protective_system": "slope", "slope_h_per_v": slp,
            })
        if iid == "C06":
            p_start = (195.0, 295.0)
            p_corner = (1750.0, 240.0)
            p_end = (1750.0, 130.0)
            n_sp = 8
            poles_c06 = [("RP-C06-1", "RISER_POLE", p_start[0], p_start[1], 45, 1, "Y")]
            for k in range(1, n_sp):
                t = k / n_sp
                px = round(p_start[0] + t * (p_corner[0] - p_start[0]), 1)
                py = round(p_start[1] + t * (p_corner[1] - p_start[1]), 1)
                poles_c06.append((f"P-C06-{k}", "POLE", px, py, 45, 0, "N"))
            for idx_p, (sid, knd, px, py, ht, gy, de) in enumerate(poles_c06):
                if sid == "P-C06-3":
                    t_new = (730.0 - p_start[0]) / (p_corner[0] - p_start[0])
                    poles_c06[idx_p] = (sid, knd, 730.0, round(p_start[1] + t_new * (p_corner[1] - p_start[1]), 1), 50, 0, "N")
                elif sid == "P-C06-4":
                    t_new = (820.0 - p_start[0]) / (p_corner[0] - p_start[0])
                    poles_c06[idx_p] = (sid, knd, 820.0, round(p_start[1] + t_new * (p_corner[1] - p_start[1]), 1), 50, 0, "N")
            poles_c06.append(("P-C06-8", "POLE", p_corner[0], p_corner[1], 45, 2, "Y"))
            poles_c06.append(("RP-C06-2", "RISER_POLE", p_end[0], p_end[1], 45, 1, "Y"))
            for sid, knd, px, py, ht, gy, de in poles_c06:
                structures_rows.append({
                    "item_id": "C06", "structure_id": sid, "kind": knd,
                    "x_ft": px, "y_ft": py, "pole_height_ft": ht, "guys": gy, "dead_end": de,
                    "protective_system": "", "slope_h_per_v": "",
                })
        if iid == "C05":
            structures_rows.append({
                "item_id": "C05", "structure_id": "PB-C05-1", "kind": "PULLBOX",
                "x_ft": 1300.0, "y_ft": 695.0, "pole_height_ft": "", "guys": "", "dead_end": "",
                "protective_system": "", "slope_h_per_v": "",
            })

        if iid not in ("C05", "C06"):
            nodes = ["START"] + [m[0] for m in d["mhs"]] + ["END"]
            node_pts = [d["segs"][0]["pts"][0]] + [(m[1], m[2]) for m in d["mhs"]] + [d["segs"][-1]["pts"][-1]]
            pull_segs = [[] for _ in range(len(nodes) - 1)]
            cur_p = 0
            for s in d["segs"]:
                pull_segs[cur_p].append(s)
                end_pt = s["pts"][-1]
                if cur_p + 1 < len(node_pts) - 1 and site_geo.dist(end_pt, node_pts[cur_p + 1]) < 1.0:
                    cur_p += 1
            for p_idx, p_list in enumerate(pull_segs):
                secs = []
                p_len = 0.0
                worst_jam = None
                worst_fill = 0.0
                for s in p_list:
                    ctype = "HDPE" if s["method"] == "HDD" else "EB20"
                    tsize = s["duct"]
                    sl = site_geo.polyline_length(s["pts"])
                    p_len += sl
                    for a, b in zip(s["pts"][:-1], s["pts"][1:]):
                        secs.append({"kind": "straight", "len_ft": site_geo.dist(a, b), "conduit_type": ctype, "trade_in": tsize})
                    for ang in site_geo.polyline_angles_rad(s["pts"]):
                        secs.append({"kind": "bend", "angle_rad": ang, "radius_ft": 25.0, "conduit_type": ctype, "trade_in": tsize})
                    chk = electrical.conduit_checks(d["cable_size"], ctype, tsize)
                    if worst_jam is None or abs(chk["jam_ratio"] - 3.0) < abs(worst_jam - 3.0):
                        worst_jam = chk["jam_ratio"]
                    if chk["fill_pct"] > worst_fill:
                        worst_fill = chk["fill_pct"]
                for s1, s2 in zip(p_list[:-1], p_list[1:]):
                    a, v, b = s1["pts"][-2], s1["pts"][-1], s2["pts"][1]
                    angs = site_geo.polyline_angles_rad([a, v, b])
                    if angs and angs[0] > 1e-4:
                        ctype = "HDPE" if s1["method"] == "HDD" else "EB20"
                        secs.append({"kind": "bend", "angle_rad": angs[0], "radius_ft": 25.0, "conduit_type": ctype, "trade_in": s1["duct"]})
                if iid in ("C04", "C07") and nodes[p_idx + 1] == "END":
                    secs.append({"kind": "bend", "angle_rad": math.pi / 2.0, "radius_ft": 3.0, "conduit_type": "RGS", "trade_in": 5})
                res = electrical.calc_pull(d["cable_size"], secs)
                pulls_rows.append({
                    "item_id": iid, "pull_id": f"{iid}-P{p_idx+1}",
                    "from_id": nodes[p_idx], "to_id": nodes[p_idx+1],
                    "length_ft": round(p_len, 2),
                    "max_tension_lb": round(res["max_tension_lb"], 1),
                    "max_sidewall_lb_per_ft": round(res["max_swbp_lb_ft"], 1),
                    "jam_ratio": round(worst_jam, 3),
                    "fill_pct": round(worst_fill, 2),
                })
        elif iid == "C06":
            for p_idx, (f_id, t_id, s) in enumerate([("START", "RP-C06-1", d["segs"][0]), ("RP-C06-2", "END", d["segs"][2])], 1):
                sub_pts = s["pts"]
                p_len = site_geo.polyline_length(sub_pts)
                secs = []
                for a, b in zip(sub_pts[:-1], sub_pts[1:]):
                    secs.append({"kind": "straight", "len_ft": site_geo.dist(a, b), "conduit_type": "EB20", "trade_in": 5})
                for ang in site_geo.polyline_angles_rad(sub_pts):
                    secs.append({"kind": "bend", "angle_rad": ang, "radius_ft": 25.0, "conduit_type": "EB20", "trade_in": 5})
                secs.append({"kind": "bend", "angle_rad": math.pi / 2.0, "radius_ft": 3.0, "conduit_type": "RGS", "trade_in": 5})
                if t_id == "END":
                    secs.append({"kind": "bend", "angle_rad": math.pi / 2.0, "radius_ft": 3.0, "conduit_type": "RGS", "trade_in": 5})
                res = electrical.calc_pull("250", secs)
                chk = electrical.conduit_checks("250", "EB20", 5)
                pulls_rows.append({
                    "item_id": "C06", "pull_id": f"C06-P{p_idx}",
                    "from_id": f_id, "to_id": t_id,
                    "length_ft": round(p_len, 2),
                    "max_tension_lb": round(res["max_tension_lb"], 1),
                    "max_sidewall_lb_per_ft": round(res["max_swbp_lb_ft"], 1),
                    "jam_ratio": round(chk["jam_ratio"], 3),
                    "fill_pct": round(chk["fill_pct"], 2),
                })
        elif iid == "C05":
            for p_idx, (f_id, t_id, s) in enumerate([("START", "PB-C05-1", d["segs"][0]), ("PB-C05-1", "END", d["segs"][1])], 1):
                sub_pts = s["pts"]
                p_len = site_geo.polyline_length(sub_pts)
                secs = [{"kind": "straight", "len_ft": p_len + 7.0, "conduit_type": "RGS", "trade_in": 5}]
                secs.append({"kind": "bend", "angle_rad": math.pi / 2.0, "radius_ft": 3.0, "conduit_type": "RGS", "trade_in": 5})
                for ang in site_geo.polyline_angles_rad(sub_pts):
                    secs.append({"kind": "bend", "angle_rad": ang, "radius_ft": 3.0, "conduit_type": "RGS", "trade_in": 5})
                res = electrical.calc_pull("250", secs)
                chk = electrical.conduit_checks("250", "RGS", 5)
                pulls_rows.append({
                    "item_id": "C05", "pull_id": f"C05-P{p_idx}",
                    "from_id": f_id, "to_id": t_id,
                    "length_ft": round(p_len, 2),
                    "max_tension_lb": round(res["max_tension_lb"], 1),
                    "max_sidewall_lb_per_ft": round(res["max_swbp_lb_ft"], 1),
                    "jam_ratio": round(chk["jam_ratio"], 3),
                    "fill_pct": round(chk["fill_pct"], 2),
                })

    for iid in ["C01", "C02", "C03", "C04", "C05", "C06", "C07"]:
        sp = params.ITEMS_SPEC[iid]
        d = rec_designs[iid]
        if sp["site"]:
            for tp in ["CEDB", "UEDB", "DBC", "HDD", "OH"]:
                adm, clause = ADMISSIBILITY[iid][tp]
                if tp == d["type"]:
                    t_lines, t_len = calc_site_takeoff(iid, tp, d["segs"], d["mhs"], d["cable_size"], d["sets"], d["oh_cond"])
                elif tp == "CEDB":
                    segs_cedb = [
                        {"method": "CE", "pts": [(180,480),(195,460),(195,295),(370,295)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                        {"method": "CE", "pts": [(370,295),(700,255),(750,255)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                        {"method": "HDD", "pts": [(750,255),(800,255)], "cover": 84, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                        {"method": "CE", "pts": [(800,255),(1150,255)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                        {"method": "CE", "pts": [(1150,255),(1520,255)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                        {"method": "HDD", "pts": [(1520,255),(1680,255)], "cover": 120, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                        {"method": "CE", "pts": [(1680,255),(1800,130)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                    ]
                    mhs_cedb = [("MH-1",370,295),("MH-2",700,255),("MH-3",1150,255),("MH-4",1520,255),("MH-5",1690,250)]
                    t_lines, t_len = calc_site_takeoff(iid, tp, segs_cedb, mhs_cedb, "250", 1)
                elif tp == "UEDB":
                    base_segs = d["segs"] if d["type"] == "CEDB" else [
                        {"method": "UE", "pts": [(180,480),(195,460),(195,295),(750,255)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                        {"method": "HDD", "pts": [(750,255),(800,255)], "cover": 84, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                        {"method": "UE", "pts": [(800,255),(1750,240),(1800,130)], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                    ]
                    ue_duct = 6 if d["cable_size"] == "500" else 5
                    segs_ue = [{**s, "method": "UE" if s["method"] == "CE" else s["method"], "duct": ue_duct if s["method"] == "CE" else s["duct"]} for s in base_segs]
                    t_lines, t_len = calc_site_takeoff(iid, tp, segs_ue, d["mhs"], d["cable_size"], d["sets"])
                elif tp == "DBC":
                    base_segs = d["segs"] if d["type"] == "CEDB" else [
                        {"method": "DB", "pts": [(180,480),(195,460),(195,295),(750,255)], "cover": 30, "rows": 1, "cols": 1, "duct": 5, "spares": 0, "shared": "", "reinf": "N"},
                        {"method": "HDD", "pts": [(750,255),(800,255)], "cover": 84, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                        {"method": "DB", "pts": [(800,255),(1750,240),(1800,130)], "cover": 30, "rows": 1, "cols": 1, "duct": 5, "spares": 0, "shared": "", "reinf": "N"},
                    ]
                    segs_db = [{**s, "method": "DB" if s["method"] == "CE" else s["method"], "shared": ""} for s in base_segs]
                    t_lines, t_len = calc_site_takeoff(iid, tp, segs_db, [], d["cable_size"], d["sets"])
                elif tp == "HDD":
                    pts_all = [params.TERMINALS[sp["from"]], params.TERMINALS[sp["to"]]]
                    n_c = 2 if d["sets"] == 1 else 4
                    segs_hdd = [{"method": "HDD", "pts": pts_all, "cover": 120, "rows": 1, "cols": n_c, "duct": 6 if d["cable_size"] in ("350","500") else 5, "spares": n_c - d["sets"], "shared": "", "reinf": "N"}]
                    t_lines, t_len = calc_site_takeoff(iid, tp, segs_hdd, [], d["cable_size"], d["sets"])
                elif tp == "OH":
                    p0, p1 = params.TERMINALS[sp["from"]], params.TERMINALS[sp["to"]]
                    L_tot = site_geo.dist(p0, p1)
                    L_riser = min(100.0, 0.15 * L_tot)
                    L_oh = max(100.0, L_tot - 2 * L_riser)
                    oh_c = "477" if sp["pickup_a"] >= 450 else ("336.4" if sp["pickup_a"] >= 270 else ("3/0" if sp["pickup_a"] >= 200 else "1/0"))
                    segs_oh = [
                        {"method": "CE", "pts": [p0, (p0[0]+L_riser, p0[1])], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                        {"method": "OH", "pts": [(p0[0]+L_riser, p0[1]), (p0[0]+L_riser+L_oh, p0[1])], "cover": None, "rows": None, "cols": None, "duct": None, "spares": None, "shared": "", "reinf": "N"},
                        {"method": "CE", "pts": [(p0[0]+L_riser+L_oh, p0[1]), p1], "cover": 30, "rows": 1, "cols": 2, "duct": 5, "spares": 1, "shared": "", "reinf": "N"},
                    ]
                    t_lines, t_len = calc_site_takeoff(iid, tp, segs_oh, [], d["cable_size"], d["sets"], oh_c)

                for ln in t_lines:
                    takeoff_rows.append({"item_id": iid, "type": tp, **ln})
                alternatives_rows.append({
                    "item_id": iid, "type": tp, "admissible": adm, "governing_clause": clause,
                    "length_ft": round(t_len, 2),
                    "labor_mh": round(sum(x["labor_mh"] for x in t_lines), 2),
                    "labor_usd": round(sum(x["labor_usd"] for x in t_lines), 2),
                    "equipment_usd": round(sum(x["equipment_usd"] for x in t_lines), 2),
                    "material_usd": round(sum(x["material_usd"] for x in t_lines), 2),
                    "subcontract_usd": round(sum(x["subcontract_usd"] for x in t_lines), 2),
                    "recommended": "Y" if tp == d["type"] else "N",
                })
        else:
            L_c05 = 400.0
            sets_c05 = 2
            for tp in ["RMC", "EMT", "TRAY-EN", "TRAY-LD"]:
                adm, clause = ADMISSIBILITY["C05"][tp]
                lines_c05 = []
                if tp in ("RMC", "EMT"):
                    code_c = "RMC-5" if tp == "RMC" else "EMT-4"
                    lines_c05.append(estimating.price_takeoff_line(code_c, sets_c05 * (L_c05 + 14.0)))
                    lines_c05.append(estimating.price_takeoff_line("ELBOW-5", sets_c05 * (2 + 2)))
                    lines_c05.append(estimating.price_takeoff_line("PBOX", 1))
                    lines_c05.append(estimating.price_takeoff_line("FIRE-RMC", sets_c05 * 2))
                    lines_c05.append(estimating.price_takeoff_line("SEISMIC", math.ceil(L_c05 / 40.0) + math.ceil(L_c05 / 80.0)))
                    lines_c05.append(estimating.price_takeoff_line("PULL-IN", sets_c05 * (L_c05 + 14.0 + 20.0), mat_code="CBL-250"))
                    lines_c05.append(estimating.price_takeoff_line("TERM-IN", 6 * sets_c05))
                else:
                    t_mat = "TRAY-24-SB" if tp == "TRAY-EN" else "TRAY-24-LD"
                    lines_c05.append(estimating.price_takeoff_line("TRAY-24", L_c05, mat_code=t_mat))
                    if tp == "TRAY-EN":
                        lines_c05.append(estimating.price_takeoff_line("TRAY-COV", L_c05))
                    lines_c05.append(estimating.price_takeoff_line("TRAY-BOND", L_c05))
                    lines_c05.append(estimating.price_takeoff_line("RMC-5", sets_c05 * 14.0))
                    lines_c05.append(estimating.price_takeoff_line("ELBOW-5", sets_c05 * 2))
                    lines_c05.append(estimating.price_takeoff_line("FIRE-SLV", 2 * sets_c05))
                    lines_c05.append(estimating.price_takeoff_line("SEISMIC", math.ceil(L_c05 / 40.0) + math.ceil(L_c05 / 80.0)))
                    lines_c05.append(estimating.price_takeoff_line("PULL-IN", sets_c05 * (L_c05 + 14.0 + 20.0), mat_code="CBL-250"))
                    lines_c05.append(estimating.price_takeoff_line("TERM-IN", 6 * sets_c05))
                for ln in lines_c05:
                    takeoff_rows.append({"item_id": "C05", "type": tp, **ln})
                alternatives_rows.append({
                    "item_id": "C05", "type": tp, "admissible": adm, "governing_clause": clause,
                    "length_ft": L_c05,
                    "labor_mh": round(sum(x["labor_mh"] for x in lines_c05), 2),
                    "labor_usd": round(sum(x["labor_usd"] for x in lines_c05), 2),
                    "equipment_usd": round(sum(x["equipment_usd"] for x in lines_c05), 2),
                    "material_usd": round(sum(x["material_usd"] for x in lines_c05), 2),
                    "subcontract_usd": 0.0,
                    "recommended": "Y" if tp == "RMC" else "N",
                })

    rec_base_sum = 0.0
    for a in alternatives_rows:
        if a["recommended"] == "Y":
            dc = a["labor_usd"] + a["equipment_usd"] + a["material_usd"] + a["subcontract_usd"]
            jooh = dc * params.JOOH_PCT
            hooh = (dc + jooh) * params.HOOH_PCT
            prof = (dc + jooh + hooh) * params.PROFIT_PCT
            rec_base_sum += dc + jooh + hooh + prof
    bond_total = params.compute_bond_premium(rec_base_sum)
    bond_rate_pct = bond_total / rec_base_sum

    for a in alternatives_rows:
        dc = a["labor_usd"] + a["equipment_usd"] + a["material_usd"] + a["subcontract_usd"]
        jooh = dc * params.JOOH_PCT
        hooh = (dc + jooh) * params.HOOH_PCT
        prof = (dc + jooh + hooh) * params.PROFIT_PCT
        bond = (dc + jooh + hooh + prof) * bond_rate_pct
        sub_b = dc + jooh + hooh + prof + bond
        esc = (params.ESCALATION_FACTOR - 1.0) * sub_b
        cc = sub_b + esc
        cont = cc * params.CONTINGENCY_PCT
        sioh = (cc + cont) * params.SIOH_PCT
        tpc = cc + cont + sioh
        a.update({
            "direct_cost_usd": round(dc, 2),
            "jooh_usd": round(jooh, 2),
            "hooh_usd": round(hooh, 2),
            "profit_usd": round(prof, 2),
            "bond_usd": round(bond, 2),
            "escalation_usd": round(esc, 2),
            "contract_cost_usd": round(cc, 2),
            "contingency_usd": round(cont, 2),
            "sioh_usd": round(sioh, 2),
            "total_project_cost_usd": round(tpc, 2),
            "cost_per_lf_usd": round(tpc / a["length_ft"], 2),
        })

    for iid in ["C01", "C02", "C03", "C04", "C05", "C06", "C07"]:
        sp = params.ITEMS_SPEC[iid]
        d = rec_designs[iid]
        alt = [a for a in alternatives_rows if a["item_id"] == iid and a["recommended"] == "Y"][0]
        items_rows.append({
            "item_id": iid,
            "recommended_type": d["type"],
            "cable_size": d["cable_size"],
            "sets": d["sets"],
            "overhead_conductor": d["oh_cond"],
            "design_current_a": sp["pickup_a"],
            "ampacity_per_set_a": round(d["amp_per_set"], 1),
            "route_length_ft": alt["length_ft"],
            "total_project_cost_usd": alt["total_project_cost_usd"],
            "cost_per_lf_usd": alt["cost_per_lf_usd"],
        })

    return {
        "Items": items_rows,
        "Segments": segments_rows,
        "Structures": structures_rows,
        "Pulls": pulls_rows,
        "Alternatives": alternatives_rows,
        "Takeoff": takeoff_rows,
        "bond_rate_pct": bond_rate_pct,
    }

if __name__ == "__main__":
    res = build_study()
    for r in res["Items"]:
        print(r)
    for p in res["Pulls"]:
        print(p)
