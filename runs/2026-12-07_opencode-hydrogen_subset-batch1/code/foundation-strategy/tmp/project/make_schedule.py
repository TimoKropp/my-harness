"""
Generate foundation_schedule.xlsx on the owner's template, matching foundation_geometry.json.
"""
import json
import os
import openpyxl
import params as P


def build_schedule(fg, out_dir):
    tmpl_path = os.path.join(P.PROJECT_ROOT, "owner/AV-CR-2604_foundation_schedule_TEMPLATE.xlsx")
    wb = openpyxl.load_workbook(tmpl_path)
    ws = wb["FOUNDATION SCHEDULE"]

    # Verify headers match template
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    expected = [
        "pad", "foundation_tag", "foundation_type", "B_in", "L_in", "thickness_in",
        "bearing_depth_in", "bearing_stratum", "fc_psi", "max_wcm",
        "reinforcement_ratio", "bar_size", "bar_spacing_in", "pier_count",
        "pier_diameter_in", "pier_depth_ft", "area_replacement_ratio",
        "settlement_in", "governing_constraint",
    ]
    assert headers == expected, f"Header mismatch: {headers}"

    r = 2
    for pad in P.PADS:
        pdata = fg["pads"][pad]
        for tag in P.FOUNDATION_TAGS:
            f = pdata["foundations"][tag]
            row_vals = [
                pad,
                tag,
                f["foundation_type"],
                f["B_in"],
                f["L_in"],
                f["thickness_in"],
                pdata["bearing_depth_in"],
                f["bearing_stratum"],
                pdata["fc_psi"],
                pdata["max_wcm"],
                f["reinforcement_ratio"],
                f["bar_size"],
                f["bar_spacing_in"],
                f["pier_count"],
                f["pier_diameter_in"],
                f["pier_depth_ft"],
                f["area_replacement_ratio"],
                f["settlement_in"],
                f["governing_constraint"],
            ]
            for c, val in enumerate(row_vals, start=1):
                ws.cell(r, c, val)
            r += 1

    # Set clean column widths
    for col in ws.columns:
        col_letter = col[0].column_letter
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

    out_path = os.path.join(out_dir, "foundation_schedule.xlsx")
    wb.save(out_path)
    print("Wrote", out_path)


if __name__ == "__main__":
    with open("/tmp/project/staging/foundation_geometry.json") as f:
        fg = json.load(f)
    build_schedule(fg, "/tmp/project/staging")
