"""Independent end-to-end audit of output/submission.zip."""
import csv
import json
import math
import os
import re
import sys
import tempfile
import zipfile
import ezdxf
import openpyxl
import deliver

sys.path.insert(0, "/tmp/project")
import params as P
import model as M

ZIP_PATH = "/filesystem/electrical__lv_cable_sizing__blind/output/submission.zip"


def main():
    assert os.path.exists(ZIP_PATH), f"Missing {ZIP_PATH}"
    size_mb = os.path.getsize(ZIP_PATH) / (1024 * 1024)
    assert size_mb < 25.0

    with zipfile.ZipFile(ZIP_PATH, "r") as zf:
        names = sorted(zf.namelist())
        expected = sorted([
            "wire_schedule.csv",
            "E-621_wire_schedule.dxf",
            "calc_book.xlsx",
            "design_basis.md",
            "constraint_register.xlsx",
        ])
        assert names == expected, f"Zip contents mismatch: {names} vs {expected}"
        with tempfile.TemporaryDirectory() as tmp:
            zf.extractall(tmp)
            for fn in expected:
                print(deliver.summary(os.path.join(tmp, fn)))

            # 1. Audit wire_schedule.csv
            with open(os.path.join(tmp, "wire_schedule.csv"), newline="") as f:
                reader = csv.DictReader(f)
                expected_cols = [
                    "circuit", "description", "from", "to", "install_class", "length_ft",
                    "sets", "size", "material", "egc_size", "raceway_trade_in", "duct_ids",
                    "design_current_a", "corrected_ampacity_a", "vd_load_a", "vd_pct",
                    "cumulative_vd_pct", "ambient_c", "ccc", "governing_constraint",
                    "ocpd_a", "system_voltage_v", "phases", "power_factor",
                    "r_ohm_per_kft", "x_ohm_per_kft", "drop_v",
                ]
                assert reader.fieldnames == expected_cols, f"CSV cols mismatch: {reader.fieldnames}"
                ws_rows = list(reader)
            assert len(ws_rows) == 32, f"Expected 32 rows, got {len(ws_rows)}"
            ws_map = {r["circuit"]: r for r in ws_rows}

            # Check every circuit against physical rules
            large_sizes = set()
            for r in ws_rows:
                c = r["circuit"]
                sets = int(r["sets"])
                sz = r["size"]
                mat = r["material"]
                egc = r["egc_size"]
                L = float(r["length_ft"])
                id_a = float(r["design_current_a"])
                i_amp = float(r["corrected_ampacity_a"])
                vd_pct = float(r["vd_pct"])
                cum_pct = float(r["cumulative_vd_pct"])
                frm, to = r["from"], r["to"]

                assert sz in P.CABLE_DATA and egc in P.CABLE_DATA
                assert mat in ("CU", "AL")
                if M.size_index(sz) < M.size_index("4"):
                    assert mat == "CU", f"{c}: {sz} cannot be AL"
                if sets > 1:
                    assert M.size_index(sz) >= M.size_index("1/0"), f"{c}: {sz} < 1/0 in parallel"
                assert 1 <= sets <= P.MAX_PARALLEL_SETS
                assert M.size_index(sz) <= M.size_index(P.EQUIPMENT[to][3]), f"{c}: {sz} > {to} max lug"
                assert M.size_index(sz) <= M.size_index(P.EQUIPMENT[frm][3]), f"{c}: {sz} > {frm} max lug"
                assert sets <= P.EQUIPMENT[to][4], f"{c}: sets {sets} > {to} terminals"
                if M.is_large_size(sz):
                    large_sizes.add(sz)
                assert i_amp * sets >= id_a - 1e-6, f"{c}: amp {i_amp*sets} < {id_a}"
                if "Raceway" in r["install_class"]:
                    assert r["raceway_trade_in"] != "" and r["duct_ids"] == ""
                    tr = float(r["raceway_trade_in"])
                    assert tr >= P.CABLE_DATA[sz][3] - 1e-9
                    ok, fill, jam = M.check_conduit_fill_and_jam(tr, int(r["phases"]), sz, egc)
                    assert ok, f"{c}: fill/jam failed ({fill}, {jam})"
                elif "Duct bank" in r["install_class"]:
                    assert r["raceway_trade_in"] == "" and r["duct_ids"] != ""
                    ducts = [d.strip() for d in r["duct_ids"].split(",")]
                    assert len(ducts) == sets
                else:
                    assert r["raceway_trade_in"] == "" and r["duct_ids"] == ""
                if c.startswith("F-") and c not in ("F-03", "F-04", "F-08", "F-09", "F-11", "F-12", "F-13"):
                    assert cum_pct <= 3.0 + 1e-6, f"{c}: feeder cum VD {cum_pct} > 3%"
                elif c == "SE-1":
                    assert cum_pct <= 3.0 + 1e-6
                elif c == "F-03":
                    assert cum_pct <= 5.0 + 1e-6
                else:
                    assert vd_pct <= 3.0 + 1e-6 and cum_pct <= 5.0 + 1e-6, f"{c}: vd={vd_pct}, cum={cum_pct}"

            assert len(large_sizes) <= 5, f"Too many large sizes: {large_sizes}"

            # 2. Audit E-621_wire_schedule.dxf
            doc = ezdxf.readfile(os.path.join(tmp, "E-621_wire_schedule.dxf"))
            texts = [e for e in doc.modelspace() if e.dxftype() in ("TEXT", "MTEXT")]
            by_y = {}
            for t in texts:
                y = round(t.dxf.insert[1], 1)
                by_y.setdefault(y, []).append((t.dxf.insert[0], t.dxf.text))
            all_text = " ".join(t.dxf.text for t in texts)
            assert "P-4210" in all_text and "E-621" in all_text
            matched_rows = 0
            for y, items in by_y.items():
                items.sort()
                if items and items[0][1] in ws_map:
                    c = items[0][1]
                    assert len(items) == 27, f"DXF row {c} has {len(items)} cols != 27"
                    assert items[7][1] == ws_map[c]["size"], f"DXF {c} size {items[7][1]} != {ws_map[c]['size']}"
                    matched_rows += 1
            assert matched_rows == 32, f"DXF matched {matched_rows} circuit rows != 32"

            # 3. Audit calc_book.xlsx
            wb = openpyxl.load_workbook(os.path.join(tmp, "calc_book.xlsx"), data_only=False)
            assert wb.sheetnames == ["front_sheet", "duct_assignment", "cost_ledger"]
            for sname in wb.sheetnames:
                ws = wb[sname]
                for row in ws.iter_rows(values_only=True):
                    for cell in row:
                        assert not (isinstance(cell, str) and cell.startswith("=")), f"Formula found in {sname}: {cell}"
            fs_hdr = [c.value for c in wb["front_sheet"][1]]
            assert fs_hdr == ["parameter", "value", "unit", "source_document", "clause"]
            fs_map = {r[0]: r[1] for r in wb["front_sheet"].iter_rows(min_row=2, values_only=True)}
            req_params = [
                "outdoor_design_dry_bulb_c", "roof_ambient_c", "earth_ambient_c",
                "soil_thermal_resistivity_k_m_w", "encasement_thermal_resistivity_k_m_w",
                "solar_irradiance_w_m2", "load_factor", "termination_allowance_ft", "vd_start_point",
                "vd_limit_feeder_pct", "vd_limit_branch_pct", "vd_limit_total_pct", "mutual_heating_rise_k",
                "tray_sum_od_in", "distinct_large_sizes", "ampacity_basis", "total_usd",
            ]
            for rp in req_params:
                assert rp in fs_map, f"Missing front_sheet param {rp}"

            da_hdr = [c.value for c in wb["duct_assignment"][1]]
            assert da_hdr == ["circuit", "set", "duct"]
            da_rows = list(wb["duct_assignment"].iter_rows(min_row=2, values_only=True))
            assert len(da_rows) == 11  # 6 + 2 + 3

            cl_hdr = [c.value for c in wb["cost_ledger"][1]]
            assert cl_hdr == ["line", "quantity", "unit", "material_usd", "labor_usd", "amount_usd"]
            cl_rows = list(wb["cost_ledger"].iter_rows(min_row=2, values_only=True))
            assert cl_rows[-1][0] == "Total"
            sum_m = round(sum(r[3] for r in cl_rows[:-1]), 2)
            sum_l = round(sum(r[4] for r in cl_rows[:-1]), 2)
            sum_a = round(sum(r[5] for r in cl_rows[:-1]), 2)
            assert sum_m == cl_rows[-1][3] and sum_l == cl_rows[-1][4] and sum_a == cl_rows[-1][5]
            assert sum_a == fs_map["total_usd"]

            # 4. Audit design_basis.md
            with open(os.path.join(tmp, "design_basis.md")) as f:
                md = f.read()
            m = re.search(r"```json\s*(\{.*?\})\s*```", md, re.DOTALL)
            assert m, "Missing opening json block in design_basis.md"
            bj = json.loads(m.group(1))
            for k in ("codes_of_record", "environment", "sources", "voltage_drop", "cost", "duct_assignment", "mutual_heating_rise_k"):
                assert k in bj, f"Missing key {k} in design_basis.md JSON"
            assert abs(bj["cost"]["total_usd"] - sum_a) < 1e-6
            assert abs(bj["cost"]["material_usd"] - sum_m) < 1e-6
            assert abs(bj["cost"]["labor_usd"] - sum_l) < 1e-6

            # 5. Audit constraint_register.xlsx
            cr = openpyxl.load_workbook(os.path.join(tmp, "constraint_register.xlsx"), data_only=True)
            cr_ws = cr.active
            cr_hdr = [c.value for c in cr_ws[1]]
            assert cr_hdr == ["req_id", "document", "clause", "requirement", "value", "unit", "kind", "applies_to", "resolution"]
            cr_rows = list(cr_ws.iter_rows(min_row=2, values_only=True))
            assert 40 <= len(cr_rows) <= 400
            for r in cr_rows:
                assert r[6] in ("HARD", "SOFT")
                # Check no superseded doc cited as governing
                if "REV_A_SUPERSEDED" in str(r[1]) or "rev2_SUPERSEDED" in str(r[1]) or "Meridian" in str(r[1]):
                    assert "Excluded" in str(r[4]) or "not" in str(r[3]).lower()

            print("\nALL AUDIT CHECKS PASSED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
