"""Build all 7 deliverables and package into output/submission.zip."""
import os
import zipfile

import model
import make_csvs
import make_continuation_sheet
import make_constraint_register
import make_design_basis

DELIV_DIR = "/tmp/project/results/deliverables"
ZIP_PATH = "/filesystem/dc_structural__eor_revision__blind/output/submission.zip"

REQUIRED_FILES = [
    "disposition_register.csv",
    "sheet_index.csv",
    "revision_log.csv",
    "issue_plan.csv",
    "continuation_sheet.md",
    "constraint_register.xlsx",
    "design_basis.md",
]


def build():
    model.solve_all()
    make_csvs.make_all_csvs()
    make_continuation_sheet.make_continuation_sheet()
    make_constraint_register.make_constraint_register()
    make_design_basis.make_design_basis()

    os.makedirs(os.path.dirname(ZIP_PATH), exist_ok=True)
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fn in REQUIRED_FILES:
            fpath = os.path.join(DELIV_DIR, fn)
            assert os.path.exists(fpath), f"Missing {fpath}"
            zf.write(fpath, arcname=fn)

    print(f"Created {ZIP_PATH} ({os.path.getsize(ZIP_PATH)} bytes)")


if __name__ == "__main__":
    build()
