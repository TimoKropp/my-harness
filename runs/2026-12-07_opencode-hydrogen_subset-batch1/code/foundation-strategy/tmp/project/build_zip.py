"""
Build all 6 deliverables, package into output/submission.zip, and run full verification checks.
"""
import json
import math
import os
import re
import zipfile
import openpyxl
import params as P
import model as M
from make_jsons import build_jsons
from make_schedule import build_schedule
from make_feasibility import build_feasibility_md
from make_register import build_register
from make_design_basis import build_design_basis

STAGING = "/tmp/project/staging"
ZIP_OUT = "/filesystem/dc_structural__foundation_strategy__blind/output/submission.zip"

REQUIRED_FILES = [
    "foundation_geometry.json",
    "ground_improvement_plan.json",
    "foundation_schedule.xlsx",
    "foundation_feasibility_matrix.md",
    "constraint_register.xlsx",
    "design_basis.md",
]


def verify_all():
    with open(os.path.join(STAGING, "foundation_geometry.json")) as f:
        fg = json.load(f)
    with open(os.path.join(STAGING, "ground_improvement_plan.json")) as f:
        gi = json.load(f)
    with open(os.path.join(STAGING, "design_basis.md")) as f:
        db_text = f.read()

    # 1. Check design_basis.md fenced json
    m = re.match(r"^\s*```json\s*\n(.*?)\n```", db_text, re.DOTALL)
    assert m, "design_basis.md must open with fenced ```json block"
    db_json = json.loads(m.group(1))
    assert db_json["frost"]["frost_depth_in"] == 42
    assert db_json["frost"]["afi_100yr_F_days"] == 556
    assert db_json["frost"]["superseded_afi_100yr_F_days"] == 416
    assert db_json["campus"]["rigs_mobilised"] == gi["rigs_mobilised"]
    assert db_json["campus"]["mobilisation_cost_usd"] == gi["mobilisation_cost_usd"]
    assert abs(db_json["campus"]["total_cost_usd"] - fg["project"]["campus_total_cost_usd"]) < 1e-2

    # 2. Check no nulls in JSONs
    def check_no_nulls(obj, path="root"):
        assert obj is not None, f"Null at {path}"
        if isinstance(obj, dict):
            for k, v in obj.items():
                check_no_nulls(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                check_no_nulls(v, f"{path}[{i}]")
    check_no_nulls(fg, "fg")
    check_no_nulls(gi, "gi")

    # 3. Check foundation_schedule.xlsx matches foundation_geometry.json
    wb_s = openpyxl.load_workbook(os.path.join(STAGING, "foundation_schedule.xlsx"), data_only=True)
    ws_s = wb_s["FOUNDATION SCHEDULE"]
    assert ws_s.max_row == 37, f"Expected 37 rows (header + 36), got {ws_s.max_row}"
    seen = set()
    for r in range(2, 38):
        pad = ws_s.cell(r, 1).value
        tag = ws_s.cell(r, 2).value
        seen.add((pad, tag))
        fj = fg["pads"][pad]["foundations"][tag]
        assert ws_s.cell(r, 3).value == fj["foundation_type"]
        assert ws_s.cell(r, 4).value == fj["B_in"]
        assert ws_s.cell(r, 5).value == fj["L_in"]
        assert ws_s.cell(r, 6).value == fj["thickness_in"]
        assert ws_s.cell(r, 7).value == fg["pads"][pad]["bearing_depth_in"]
        assert ws_s.cell(r, 8).value == fj["bearing_stratum"]
        assert ws_s.cell(r, 9).value == fg["pads"][pad]["fc_psi"]
        assert abs(ws_s.cell(r, 10).value - fg["pads"][pad]["max_wcm"]) < 1e-6
        assert abs(ws_s.cell(r, 11).value - fj["reinforcement_ratio"]) < 1e-6
        assert ws_s.cell(r, 12).value == fj["bar_size"]
        assert ws_s.cell(r, 13).value == fj["bar_spacing_in"]
        assert ws_s.cell(r, 14).value == fj["pier_count"]
        assert ws_s.cell(r, 15).value == fj["pier_diameter_in"]
        assert ws_s.cell(r, 16).value == fj["pier_depth_ft"]
        assert abs(ws_s.cell(r, 17).value - fj["area_replacement_ratio"]) < 1e-6
        assert abs(ws_s.cell(r, 18).value - fj["settlement_in"]) < 1e-6
        assert ws_s.cell(r, 19).value == fj["governing_constraint"]
    assert len(seen) == 36

    # 4. Check constraint_register.xlsx documents all exist in data room
    all_proj_files = set()
    for root, _, files in os.walk(P.PROJECT_ROOT):
        for fn in files:
            all_proj_files.add(fn)
    wb_r = openpyxl.load_workbook(os.path.join(STAGING, "constraint_register.xlsx"), data_only=True)
    ws_r = wb_r["CONSTRAINT REGISTER"]
    assert ws_r.max_row <= 97, f"Too many rows: {ws_r.max_row}"
    for r in range(2, ws_r.max_row + 1):
        doc = ws_r.cell(r, 2).value
        res = ws_r.cell(r, 9).value
        assert doc in all_proj_files, f"Document '{doc}' not found in project/"
        if "CANCELLED" in doc or "SUPERSEDED" in doc or "Adjacent" in doc or "1951-1980" in doc or "GEC6" in doc:
            assert "SET ASIDE" in str(res).upper(), f"Cancelled/superseded doc {doc} missing SET ASIDE in resolution"

    # 5. Re-verify all physics independently from fg & gi
    for pad in P.PADS:
        pdata = fg["pads"][pad]
        df_in = pdata["bearing_depth_in"]
        df_ft = df_in / 12.0
        assert df_in >= 42 and df_in <= 180 and df_in % 3 == 0
        assert pdata["governing_constraint"] not in ("PUNCHING_SHEAR",), "Invalid pad-level governing constraint"
        fnds = pdata["foundations"]
        # Check pad-level governing constraint criterion (>= 80% or 3-in step violation)
        has_80 = any(
            (f["q_net_ksf"] / f["q_allow_net_ksf"] >= 0.80) or (f["settlement_in"] / 1.0 >= 0.80)
            for f in fnds.values()
        )
        assert has_80, f"{pad}: no constraint >= 80%"

        for k in range(5):
            t1, t2 = P.FOUNDATION_TAGS[k], P.FOUNDATION_TAGS[k + 1]
            dist_in = (P.FOUNDATION_STATIONS_FT[t2] - P.FOUNDATION_STATIONS_FT[t1]) * 12.0
            ang = abs(fnds[t1]["settlement_in"] - fnds[t2]["settlement_in"]) / dist_in
            assert ang <= 0.002 + 1e-9, f"{pad} {t1}-{t2} angular distortion {ang} > 0.002"

        for tag, f in fnds.items():
            assert f["B_in"] % 3 == 0 and f["L_in"] % 3 == 0 and f["thickness_in"] % 3 == 0
            assert f["B_in"] <= f["L_in"]
            assert f["thickness_in"] >= 12
            assert f["bar_size"] >= 4 and f["bar_spacing_in"] <= 12
            assert f["reinforcement_ratio"] >= 0.0018 - 1e-6
            assert f["q_net_ksf"] <= f["q_allow_net_ksf"] + 1e-6
            assert f["settlement_in"] <= 1.0 + 1e-6
            if f["foundation_type"] == "IMPROVED_SPREAD":
                assert 0.33 <= f["area_replacement_ratio"] <= 0.4627
                assert 8 <= f["pier_depth_ft"] <= 25
                assert f["top_of_pier_stress_psf"] <= 18000.0
            if tag == "W1":
                assert f["sliding_fs"] >= 2.0
                assert f["eccentricity_in"] <= f["L_in"] / 6.0
                assert f["uplift_fs"] >= 1.0

    # 6. Check archive
    os.makedirs(os.path.dirname(ZIP_OUT), exist_ok=True)
    with zipfile.ZipFile(ZIP_OUT, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fn in REQUIRED_FILES:
            zf.write(os.path.join(STAGING, fn), arcname=fn)
    size_mb = os.path.getsize(ZIP_OUT) / (1024 * 1024)
    assert size_mb < 25.0
    with zipfile.ZipFile(ZIP_OUT, "r") as zf:
        names = zf.namelist()
        assert sorted(names) == sorted(REQUIRED_FILES), f"Archive contents mismatch: {names}"
    print(f"ALL CHECKS PASSED! Wrote {ZIP_OUT} ({size_mb:.3f} MB, {len(names)} files).")


if __name__ == "__main__":
    with open("/tmp/project/results/solution.json") as f:
        sol = json.load(f)
    build_jsons(sol, STAGING)
    with open(os.path.join(STAGING, "foundation_geometry.json")) as f:
        fg = json.load(f)
    build_schedule(fg, STAGING)
    build_feasibility_md(sol, STAGING)
    build_register(STAGING)
    build_design_basis(sol, STAGING)
    verify_all()
