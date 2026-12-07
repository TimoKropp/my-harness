"""Package the 5 deliverables into output/submission.zip and verify all requirements."""
import os
import zipfile
import openpyxl
import ezdxf
import fitz
import pandas as pd
import params

BUILD_DIR = "/tmp/project/build"
OUT_ZIP = f"{params.RAW_DIR}/output/submission.zip"
REQUIRED_FILES = [
    "lateral_schedule.xlsx",
    "diaphragm_plan.dxf",
    "constraint_register.xlsx",
    "calculations.pdf",
    "design_basis.md",
]

os.makedirs(os.path.dirname(OUT_ZIP), exist_ok=True)
with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for fname in REQUIRED_FILES:
        fpath = os.path.join(BUILD_DIR, fname)
        assert os.path.exists(fpath), f"Missing {fpath}"
        zf.write(fpath, arcname=fname)

print(f"Wrote {OUT_ZIP} ({os.path.getsize(OUT_ZIP):,} bytes)")
with zipfile.ZipFile(OUT_ZIP, "r") as zf:
    names = zf.namelist()
    print("Zip contents:", names)
    assert sorted(names) == sorted(REQUIRED_FILES), f"Unexpected zip contents: {names}"

# Deep verification checks
# 1. Check lateral_schedule.xlsx against template headings & no blanks/TBD/N/A
tpl_wb = openpyxl.load_workbook(f"{params.RAW_DIR}/templates/lateral_schedule_template.xlsx", data_only=True)
sub_wb = openpyxl.load_workbook(f"{BUILD_DIR}/lateral_schedule.xlsx", data_only=True)
assert sub_wb.sheetnames == tpl_wb.sheetnames, f"Sheet mismatch: {sub_wb.sheetnames}"
for sname in tpl_wb.sheetnames:
    tpl_h = list(next(tpl_wb[sname].iter_rows(min_row=1, max_row=1, values_only=True)))
    sub_h = list(next(sub_wb[sname].iter_rows(min_row=1, max_row=1, values_only=True)))
    assert tpl_h == sub_h, f"Header mismatch in {sname}: {sub_h} != {tpl_h}"
    rows = list(sub_wb[sname].iter_rows(min_row=2, values_only=True))
    assert len(rows) > 0, f"No data rows in {sname}"
    for r_i, row in enumerate(rows, 2):
        for c_i, val in enumerate(row):
            assert val is not None and str(val).strip() not in ("", "TBD", "N/A"), f"Blank/invalid in {sname} r{r_i}c{c_i}: {val}"

# 2. Check constraint_register.xlsx
reg_wb = openpyxl.load_workbook(f"{BUILD_DIR}/constraint_register.xlsx", data_only=True)
assert reg_wb.sheetnames == ["Register"]
reg_h = list(next(reg_wb["Register"].iter_rows(min_row=1, max_row=1, values_only=True)))
assert reg_h == ["document", "clause", "requirement", "value", "units", "items"]

# 3. Check diaphragm_plan.dxf
doc = ezdxf.readfile(f"{BUILD_DIR}/diaphragm_plan.dxf")
req_layers = {"S-DIAP-SHEAR", "S-DIAP-ZONE", "S-WALL-REAC", "S-CHRD", "S-COLL", "S-ANNO-TEXT", "S-GRID"}
existing_layers = {l.dxf.name for l in doc.layers}
assert req_layers.issubset(existing_layers), f"Missing DXF layers: {req_layers - existing_layers}"
texts = [e.dxf.text for e in doc.modelspace().query("TEXT")]
joined_txt = "\n".join(texts)
assert "TRANSVERSE" in joined_txt and "LONGITUDINAL" in joined_txt and "ASD" in joined_txt

# 4. Check calculations.pdf portrait 8.5x11
pdf = fitz.open(f"{BUILD_DIR}/calculations.pdf")
for i, page in enumerate(pdf):
    r = page.rect
    assert abs(r.width - 612) < 5 and abs(r.height - 792) < 5, f"Page {i+1} not 8.5x11 portrait: {r}"
pdf_text = "\n".join(p.get_text() for p in pdf)
assert "ASD" in pdf_text

# 5. Check design_basis.md required items
with open(f"{BUILD_DIR}/design_basis.md") as f:
    md_txt = f.read()
for item in ["Kzt", "Ke", "q_h_psf", "screen_wall_top_ft", "asbuilt_opening_panel",
             "asd_combination", "omega_d", "analysis_method", "mesh_level"]:
    assert f"| {item} |" in md_txt, f"Missing item {item} in design_basis.md"
for ln in ["S", "E", "N2", "E2", "N1", "W"]:
    assert f"| {ln} |" in md_txt, f"Missing wall line {ln} in design_basis.md"

print("ALL DELIVERABLE CHECKS PASSED!")
