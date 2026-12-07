"""
Build all 8 deliverables and package them into output/submission.zip.
"""
import os
import zipfile
import deliver
import params
import make_dxf
import make_calc
import make_register
import make_design_basis


def main():
    make_dxf.main()
    make_calc.main()
    make_register.main()
    make_design_basis.main()

    files = [
        "CT_SCHEDULE_CUP.dxf",
        "CT_SCHEDULE_ANNEX.dxf",
        "CT_SCHEDULE_LAB.dxf",
        "CT_CALC_CUP.xlsx",
        "CT_CALC_ANNEX.xlsx",
        "CT_CALC_LAB.xlsx",
        "constraint_register.csv",
        "design_basis.md",
    ]
    res_dir = "/tmp/project/results"
    os.makedirs(params.OUT_DIR, exist_ok=True)
    zip_path = os.path.join(params.OUT_DIR, "submission.zip")

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fn in files:
            fpath = os.path.join(res_dir, fn)
            assert os.path.exists(fpath), f"Missing {fpath}"
            zf.write(fpath, arcname=fn)

    print(f"\nCreated {zip_path} ({os.path.getsize(zip_path):,} bytes)")
    for fn in files:
        fpath = os.path.join(res_dir, fn)
        if fn.endswith((".xlsx", ".csv", ".dxf")):
            print("SUMMARY:", deliver.summary(fpath))


if __name__ == "__main__":
    main()
