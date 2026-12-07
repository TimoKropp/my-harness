"""Adversarial self-verification of output/submission.zip."""
import csv
import glob
import io
import json
import os
import re
import zipfile

import openpyxl
import deliver

ZIP_PATH = "/filesystem/dc_structural__eor_revision__blind/output/submission.zip"
STANDARDS_EXTRACT_DIR = "/tmp/doc_extract/dc_structural__eor_revision__blind/project/standards"
TEMPLATES_DIR = "/filesystem/dc_structural__eor_revision__blind/project/templates"


def words_2plus(text):
    return re.findall(r"[A-Za-z]{2,}", text.lower())


def check_licensing(texts_to_check):
    print("=== CHECKING LICENSING RULE (max verbatim run vs all standards) ===")
    std_words = {}
    std_ngrams = {}
    N = 12  # stricter than 16!
    for p in sorted(glob.glob(os.path.join(STANDARDS_EXTRACT_DIR, "*.txt"))):
        fn = os.path.basename(p)
        with open(p) as f:
            txt = f.read()
        w = words_2plus(txt)
        std_words[fn] = w
        ng = {}
        for i in range(len(w) - N + 1):
            t = tuple(w[i : i + N])
            ng.setdefault(t, []).append(i)
        std_ngrams[fn] = ng

    violations_16 = []
    warnings_12 = []
    for label, text in texts_to_check:
        w = words_2plus(text)
        for fn, ng in std_ngrams.items():
            sw = std_words[fn]
            for i in range(len(w) - N + 1):
                t = tuple(w[i : i + N])
                if t in ng:
                    for s_idx in ng[t]:
                        k = N
                        while i + k < len(w) and s_idx + k < len(sw) and w[i + k] == sw[s_idx + k]:
                            k += 1
                        phrase = " ".join(w[i : i + k])
                        if k >= 16:
                            violations_16.append((label, fn, k, phrase))
                        else:
                            warnings_12.append((label, fn, k, phrase))
    print(f"  16+ word violations: {len(violations_16)}")
    for v in violations_16[:10]:
        print("   VIOLATION:", v)
    print(f"  12-15 word warnings: {len(warnings_12)}")
    for w in warnings_12[:10]:
        print("   WARN:", w)
    assert len(violations_16) == 0, "Licensing check failed!"


def check_constraint_register(wb):
    print("=== CHECKING CONSTRAINT REGISTER ===")
    ws = wb["CONSTRAINT REGISTER"]
    rows = list(ws.iter_rows(values_only=True))
    headers = list(rows[0])
    assert headers == ["req_id", "document", "clause", "requirement", "value", "unit", "kind", "applies_to", "resolution"]
    data = rows[1:]
    print(f"  Row count: {len(data)} (limit 400)")
    assert 1 <= len(data) <= 400

    # Load all governing standard texts for clause existence checks
    doc_texts = {}
    mapping = {
        "FC 1-300-09N": "fc_1_300_09n_2024_change1.pdf.txt",
        "A/E/C CAD Standard": "aec_cad_standard_r6_2_sr_24_3.pdf.txt",
        "A/E/C Graphics Standard": "aec_graphics_standard_r2_2_sr_23_1.pdf.txt",
        "ER 1165-2-217": "er_1165_2_217_review_policy.pdf.txt",
        "ERDC/ITL SR-21-6": "erdc_itl_sr_21_6_record_package_guidance.pdf.txt",
        "ER 415-1-11": "er_415_1_11_bcoes_reviews.pdf.txt",
    }
    for k, fn in mapping.items():
        with open(os.path.join(STANDARDS_EXTRACT_DIR, fn)) as f:
            doc_texts[k] = f.read()

    forbidden = ["6.0", "TR-12-6", "UFC 1-300-09N", "GSA", "PBS", "1110-1-8159", "FP-2-"]
    for idx, r in enumerate(data, start=2):
        req_id, doc, clause = r[0], str(r[1]), str(r[2])
        for fb in forbidden:
            if fb in doc:
                raise AssertionError(f"Row {idx} ({req_id}) cites forbidden/excluded doc: {doc}")
        # Verify clause exists in cited standard
        for key, txt in doc_texts.items():
            if key in doc:
                # extract numbers/tokens like 12-3.3.4, 5.8.7, 6.e.(4), Table 2-3, Figure 18-1, Appendix A
                tokens = re.findall(r"(?:Table\s+\d+-\d+|Figure\s+\d+-\d+|Appendix\s+[A-Z]|Section\s+\d+|\d+-\d+(?:\.\d+)*|\d+\.\d+(?:\.\d+)*|\d+\.[a-z]\.\(\d+\)|\d+\.[a-z])", clause)
                for tok in tokens:
                    # Normalize spaces for PDF extract search
                    tok_norm = re.sub(r"\s+", " ", tok)
                    # Check without space issues
                    if tok_norm not in re.sub(r"\s+", " ", txt):
                        # try removing parentheses around (4) or checking substring
                        if tok.split(".")[0] not in txt:
                            print(f"  WARNING clause token {tok!r} not literally matched in {key} (row {req_id})")
    print("  Constraint register document & clause checks passed.")


def check_zip():
    assert os.path.exists(ZIP_PATH)
    zsize = os.path.getsize(ZIP_PATH)
    assert zsize <= 25 * 1024 * 1024
    with zipfile.ZipFile(ZIP_PATH) as zf:
        names = zf.namelist()
        expected = [
            "disposition_register.csv",
            "sheet_index.csv",
            "revision_log.csv",
            "issue_plan.csv",
            "continuation_sheet.md",
            "constraint_register.xlsx",
            "design_basis.md",
        ]
        assert sorted(names) == sorted(expected), f"Unexpected files: {names}"
        uncomp = sum(zf.getinfo(n).file_size for n in names)
        assert uncomp <= 100 * 1024 * 1024
        print(f"ZIP OK: {zsize} bytes compressed, {uncomp} bytes uncompressed, 7 exact files.")

        files = {n: zf.read(n) for n in names}

    # Check CSV schemas
    for fn in ["disposition_register.csv", "sheet_index.csv", "revision_log.csv", "issue_plan.csv"]:
        schema = json.load(open(os.path.join(TEMPLATES_DIR, fn.replace(".csv", ".schema.json"))))
        reader = csv.DictReader(io.StringIO(files[fn].decode("utf-8")))
        assert reader.fieldnames == schema["columns"], f"{fn} cols mismatch: {reader.fieldnames} vs {schema['columns']}"
        rows = list(reader)
        print(f"  {fn}: {len(rows)} rows, columns match schema.")

    # Check design_basis.md JSON
    db_md = files["design_basis.md"].decode("utf-8")
    fences = re.findall(r"```json\s*(.*?)\s*```", db_md, flags=re.S)
    assert len(fences) == 1, f"Expected 1 json block, got {len(fences)}"
    db_json = json.loads(fences[0])
    assert set(db_json.keys()) == {"packages", "governing_standards", "rejected_standards", "rate_parameters", "void_markups"}
    for pkg in ("BP-2", "BP-3"):
        p = db_json["packages"][pkg]
        assert set(p.keys()) == {
            "issue_state", "change_number", "overflow_option", "revision_layers",
            "n_bundles", "production_days", "delay_days", "backcheck_window_days",
            "ledger", "title_block_defects"
        }
        led = p["ledger"]
        recomp_total = sum(led[k] for k in led if k != "total_usd")
        assert abs(recomp_total - led["total_usd"]) < 0.01, f"{pkg} total mismatch"
    print("  design_basis.md JSON schema & ledger totals OK.")

    # Cross-check CSVs vs design_basis.md
    disp_rows = list(csv.DictReader(io.StringIO(files["disposition_register.csv"].decode("utf-8"))))
    assert len(disp_rows) == 34
    void_ids_csv = [r["COMMENT_ID"] for r in disp_rows if r["VALIDITY"] == "VOID"]
    void_ids_json = [v["comment_id"] for v in db_json["void_markups"]]
    assert void_ids_csv == void_ids_json, "Void markups mismatch between CSV and design_basis.md"
    for r in disp_rows:
        if r["VALIDITY"] == "VOID":
            assert len(words_2plus(r["VOID_REASON"])) >= 4 or len(r["VOID_REASON"].split()) >= 4
        if r["RESPONSE"] == "NON_CONCUR":
            assert len(r["RESOLUTION"].split()) >= 6

    idx_rows = list(csv.DictReader(io.StringIO(files["sheet_index.csv"].decode("utf-8"))))
    rev_rows = list(csv.DictReader(io.StringIO(files["revision_log.csv"].decode("utf-8"))))
    iss_rows = list(csv.DictReader(io.StringIO(files["issue_plan.csv"].decode("utf-8"))))

    for pkg in ("BP-2", "BP-3"):
        idx_yes = [r["SHEET_NUMBER"] for r in idx_rows if r["PACKAGE"] == pkg and r["IN_THIS_ISSUE"] == "YES"]
        rev_sh = [r["SHEET_NUMBER"] for r in rev_rows if r["PACKAGE"] == pkg]
        iss_sh = [r["SHEET_NUMBER"] for r in iss_rows if r["PACKAGE"] == pkg]
        assert sorted(idx_yes) == sorted(rev_sh) == sorted(iss_sh), f"{pkg} sheet set mismatch!"

        # Check bundle limits & no discipline split
        pkg_iss = [r for r in iss_rows if r["PACKAGE"] == pkg]
        by_b = {}
        disc_bundles = {}
        for r in pkg_iss:
            bid = int(r["BUNDLE_ID"])
            by_b.setdefault(bid, []).append(r)
            disc_bundles.setdefault(r["DISCIPLINE_DESIGNATOR"], set()).add(bid)
        assert len(by_b) == db_json["packages"][pkg]["n_bundles"]
        for bid, blist in by_b.items():
            tot_mb = sum(float(x["PLOT_PDF_MB"]) for x in blist)
            assert tot_mb <= 50.0 + 1e-9, f"{pkg} bundle {bid} > 50 MB: {tot_mb}"
            assert len(blist) <= 50
        for d, bids in disc_bundles.items():
            # Allow G- and GI if both existed, here only GI-001 is in issue
            assert len(bids) == 1, f"{pkg} discipline {d} split across bundles {bids}"
    print("  Cross-file consistency, bundle limits, and non-splitting checks PASSED.")

    # Check constraint register & licensing
    wb = openpyxl.load_workbook(io.BytesIO(files["constraint_register.xlsx"]))
    check_constraint_register(wb)

    texts = [
        ("design_basis.md", db_md),
        ("continuation_sheet.md", files["continuation_sheet.md"].decode("utf-8")),
    ]
    for r in disp_rows:
        texts.append((f"disp:{r['COMMENT_ID']}:VOID_REASON", r["VOID_REASON"]))
        texts.append((f"disp:{r['COMMENT_ID']}:RESOLUTION", r["RESOLUTION"]))
    ws = wb["CONSTRAINT REGISTER"]
    for i, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        texts.append((f"reg:{row[0]}:req", str(row[3])))
        texts.append((f"reg:{row[0]}:res", str(row[8])))
    check_licensing(texts)

    # deliver.summary on constraint_register.xlsx and CSVs
    print("=== DELIVER SUMMARIES ===")
    for fn in ["disposition_register.csv", "sheet_index.csv", "revision_log.csv", "issue_plan.csv", "constraint_register.xlsx"]:
        print(" ", deliver.summary(os.path.join("/tmp/project/results/deliverables", fn)))


if __name__ == "__main__":
    check_zip()
