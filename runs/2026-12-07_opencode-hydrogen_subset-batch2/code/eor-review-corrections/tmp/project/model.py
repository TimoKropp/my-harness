"""Core engineering & optimization model for Work Order 74213 EOR revision."""
import csv
import glob
import itertools
import json
import math
import os
import re
import xml.etree.ElementTree as ET
from datetime import timedelta

import pymupdf

import params

PROJECT_ROOT = "/filesystem/dc_structural__eor_revision__blind/project"


def load_extracted_sheets():
    with open("/tmp/project/results/extracted_sheets.json") as f:
        return json.load(f)


def load_index_exports():
    idx = {}
    for pkg in ("BP-2", "BP-3"):
        idx[pkg] = {}
        path = os.path.join(PROJECT_ROOT, "index", f"sheet_index_export_{pkg}.csv")
        with open(path) as f:
            for row in csv.DictReader(f):
                row["PLOT_PDF_MB"] = float(row["PLOT_PDF_MB"])
                row["SORT_ORDER"] = int(row["SORT_ORDER"])
                idx[pkg][row["SHEET_NUMBER"]] = row
    return idx


def load_roster():
    roster = {}
    path = os.path.join(PROJECT_ROOT, "review", "reviewer_roster.csv")
    with open(path) as f:
        for row in csv.DictReader(f):
            roster[row["NAME"]] = row
    return roster


def load_checklists():
    closed_elevated = {}
    for pkg in ("BP-2", "BP-3"):
        path = os.path.join(PROJECT_ROOT, "review", f"review_checklist_{pkg}.csv")
        with open(path) as f:
            for row in csv.DictReader(f):
                if row["RESULT"] == "CLOSED":
                    m = re.search(r"(EOR-\d+-\d+)", row["CHECKLIST_ITEM"])
                    if m:
                        closed_elevated[m.group(1)] = row["NOTE"]
    return closed_elevated


def load_markup_extents():
    """Return dict markup_id -> {rect_in2, inner_in2, sheet_id, author, cdate, subject, content, color}."""
    extents = {}
    for pkg, folder in (("BP-2", "bp2_current"), ("BP-3", "bp3_current")):
        for p in sorted(glob.glob(os.path.join(PROJECT_ROOT, "drawings", folder, "*.pdf"))):
            fname = os.path.basename(p)
            sid = re.match(r"74213_BP-\d_(.+)\.pdf", fname).group(1)
            doc = pymupdf.open(p)
            for a in (doc[0].annots() or []):
                aid = a.info.get("id", "")
                if not aid.startswith("MK-"):
                    continue
                r = a.rect
                raw = doc.xref_object(a.xref)
                m = re.search(r"/RD\s*\[([^\]]+)\]", raw)
                rd = [float(x) for x in m.group(1).split()] if m else [0.0, 0.0, 0.0, 0.0]
                rect_in2 = (r.width / 72.0) * (r.height / 72.0)
                inner_in2 = ((r.width - rd[0] - rd[2]) / 72.0) * ((r.height - rd[1] - rd[3]) / 72.0)
                extents[aid] = {
                    "pkg": pkg,
                    "sheet_id": sid,
                    "rect_in2": rect_in2,
                    "inner_in2": inner_in2,
                    "author": a.info.get("title", ""),
                    "cdate": a.info.get("creationDate", ""),
                    "subject": a.info.get("subject", ""),
                    "content": a.info.get("content", ""),
                    "color": a.colors.get("stroke"),
                }
    return extents


def load_superseded_markups():
    sup = {}
    for p in sorted(glob.glob(os.path.join(PROJECT_ROOT, "drawings", "superseded", "*.pdf"))):
        doc = pymupdf.open(p)
        fname = os.path.basename(p)
        for a in (doc[0].annots() or []):
            aid = a.info.get("id", "")
            if aid.startswith("MK-"):
                sup[aid] = {"file": fname, "content": a.info.get("content", "")}
    return sup


def load_comments():
    comments = []
    for pkg, xml_fn in (("BP-2", "eor_markup_log_BP-2.xml"), ("BP-3", "eor_markup_log_BP-3.xml")):
        tree = ET.parse(os.path.join(PROJECT_ROOT, "review", xml_fn))
        for c in tree.getroot().findall("comment"):
            comments.append({
                "pkg": pkg,
                "comment_id": c.attrib["id"],
                "markup_ref": c.attrib["markup_ref"],
                "author": c.findtext("author", ""),
                "submitted": c.findtext("submitted", ""),
                "review_concern": c.findtext("review_concern", ""),
                "basis": c.findtext("basis_for_concern", ""),
                "significance": c.findtext("significance", ""),
                "probable_action": c.findtext("probable_action", ""),
            })
    return comments


def build_reverse_reference_graph(sheets_data, index_data):
    """Return rev_edges[(target_sheet, target_view)] = set of (src_sheet, src_view)."""
    rev_edges = {}
    for pkg in ("BP-2", "BP-3"):
        rev_edges[pkg] = {}
        for s in sheets_data[pkg]:
            sid = s["sheet_id"]
            for db in s["drawing_blocks"]:
                vid = db["view_id"]
                joined = "\n".join(tb["text"] for tb in db["inner_text_blocks"])
                lines = [ln.strip() for ln in joined.splitlines() if ln.strip()]
                for i, ln in enumerate(lines):
                    if ln in index_data[pkg] and i >= 1:
                        target_view = lines[i - 1]
                        rev_edges[pkg].setdefault((ln, target_view), set()).add((sid, vid))
    return rev_edges


def sweep_views(rev_edges_pkg, start_views):
    visited = set(start_views)
    stack = list(start_views)
    while stack:
        cur = stack.pop()
        for nxt in rev_edges_pkg.get(cur, ()):
            if nxt not in visited:
                visited.add(nxt)
                stack.append(nxt)
    return sorted({s for s, _ in visited})


def disc_of_sheet(sid):
    if sid.startswith("GI") or sid.startswith("G-"):
        return "G"
    return sid.split("-")[0]


def find_primary_view(sheets_pkg, sid, markup_ref):
    for s in sheets_pkg:
        if s["sheet_id"] == sid:
            for a in s["annots"]:
                if a["info"].get("id") == markup_ref:
                    return a.get("in_block") or ""
    return ""


def expected_field_for_sheet(sid):
    prefix = sid.split("-")[0]
    if prefix.startswith("GI"):
        prefix = "GI"
    return params.EXPECTED_SEAL_BY_DISC[prefix]


# Comments requiring cross-check of discipline vs author registration field
INTENDED_PRIMARIES = {
    "EOR-2-021": ("S-102", "1 ROOF FRAMING PLAN"),
    "EOR-3-012": ("T-501", "A CABLE TRAY SUPPORT DETAIL"),
}


def classify_comments(comments, sheets_data, roster, closed_elevated, extents, sup_markups):
    """Classify each comment as VOID or VALID (DIRECTIVE vs PREFERENTIAL)."""
    classified = []
    for c in comments:
        cid = c["comment_id"]
        mref = c["markup_ref"]
        pkg = c["pkg"]
        auth = c["author"]
        ext = extents.get(mref)

        if ext is not None:
            psheet = ext["sheet_id"]
            pview = find_primary_view(sheets_data[pkg], psheet, mref)
        else:
            psheet, pview = INTENDED_PRIMARIES[cid]

        # Determine validity & void grounds
        void_reason = ""
        closure_if_void = "VOID"
        if cid in closed_elevated:
            void_reason = (
                f"Comment {cid} was closed on 2026-03-27 during the 60% review as elevated for "
                "resolution and was not reopened for this final review."
            )
            closure_if_void = "CLOSED_ELEVATED"
        elif ext is None and mref in sup_markups:
            void_reason = (
                f"Markup {mref} was placed on superseded submittal print {sup_markups[mref]['file']} "
                "rather than the current issue sheet (ERDC/ITL SR-21-6, Markups, p. 5)."
            )
        elif auth not in roster:
            void_reason = (
                f"Author {auth} is absent from the authorized project reviewer roster and has no "
                "verified professional registration on record."
            )
        elif not roster[auth]["REGISTRATION_NO"].strip():
            void_reason = (
                f"Author {auth} is listed as {roster[auth]['ROLE']} with no professional engineering "
                "or architectural registration in the roster."
            )
        elif not ext["cdate"]:
            void_reason = (
                f"Markup {mref} on sheet {psheet} lacks a creation or modification timestamp in the "
                "annotation metadata, failing review traceability."
            )
        else:
            auth_field = roster[auth]["REGISTRATION_FIELD"].strip()
            sheet_field = expected_field_for_sheet(psheet)
            if auth_field != sheet_field:
                void_reason = (
                    f"Author {auth} is registered only in {auth_field}, outside the {sheet_field} "
                    f"discipline required to review sheet {psheet}."
                )

        if void_reason:
            c_out = dict(c)
            c_out.update({
                "validity": "VOID",
                "void_reason": void_reason,
                "closure_if_void": closure_if_void,
                "is_directive": False,
                "primary_sheet": psheet,
                "primary_view": pview,
                "area_in2": 0.0,
                "change_kind": "NONE",
            })
            classified.append(c_out)
            continue

        # Valid comment: directive vs preferential
        is_pref = (
            "Reviewer professional opinion" in c["basis"]
            or c["probable_action"].startswith("Consider ")
        )
        subj = ext["subject"].upper()
        if subj == "DELETION":
            ckind = "DELETION"
        elif subj == "CLARIFICATION":
            ckind = "CLARIFICATION"
        else:
            ckind = "ADDITION"

        c_out = dict(c)
        c_out.update({
            "validity": "VALID",
            "void_reason": "",
            "closure_if_void": "",
            "is_directive": not is_pref,
            "primary_sheet": psheet,
            "primary_view": pview,
            "area_in2": ext["inner_in2"],
            "rect_in2": ext["rect_in2"],
            "change_kind": ckind,
        })
        classified.append(c_out)
    return classified


def pack_bundles_optimal(pkg, reissued_existing, added_sheets, index_data):
    """Exact minimum-bundle packing without breaking up discipline sets."""
    by_disc = {}
    for sid in reissued_existing:
        d = disc_of_sheet(sid)
        by_disc.setdefault(d, []).append((sid, index_data[pkg][sid]["PLOT_PDF_MB"]))
    for sid in added_sheets:
        d = disc_of_sheet(sid)
        by_disc.setdefault(d, []).append((sid, params.ADDED_SHEET_PLOT_MB))

    # Order disciplines per Table 2-3
    disc_rank = {d.rstrip("-"): i for i, d in enumerate(params.DISCIPLINE_ORDER)}
    items = []
    for d in sorted(by_disc.keys(), key=lambda x: disc_rank.get(x, 99)):
        shs = sorted(by_disc[d], key=lambda t: t[0])
        mb = sum(t[1] for t in shs)
        items.append((d, mb, len(shs), shs))

    best = [None] * (len(items) + 1)

    def backtrack(idx, bins):
        if len(bins) >= len(best):
            return
        if idx == len(items):
            if len(bins) < len(best):
                best[:] = [[b[0], b[1], list(b[2])] for b in bins]
            return
        d, mb, cnt, _ = items[idx]
        for b in bins:
            if b[0] + mb <= params.MAX_BUNDLE_PDF_MB + 1e-9 and b[1] + cnt <= params.MAX_BUNDLE_SHEETS:
                b[0] += mb
                b[1] += cnt
                b[2].append(d)
                backtrack(idx + 1, bins)
                b[0] -= mb
                b[1] -= cnt
                b[2].pop()
        bins.append([mb, cnt, [d]])
        backtrack(idx + 1, bins)
        bins.pop()

    backtrack(0, [])
    # Reconstruct full ordered bundle sheets
    bundles = []
    for b_idx, (tot_mb, tot_cnt, disc_list) in enumerate(best, start=1):
        b_sheets = []
        for d in disc_list:
            for item_d, _, _, shs in items:
                if item_d == d:
                    b_sheets.extend(shs)
        bundles.append({
            "bundle_id": b_idx,
            "total_mb": round(tot_mb, 2),
            "n_sheets": tot_cnt,
            "disciplines": disc_list,
            "sheets": b_sheets,
        })
    return bundles


def evaluate_package(pkg, issue_state, classified_pkg, pref_decisions, overflow_option,
                     sheets_data, index_data, rev_edges_pkg):
    """Evaluate cost, schedule, and affected sheets for one package configuration."""
    sheet_meta = {s["sheet_id"]: s for s in sheets_data[pkg]}
    reissued_existing = {"GI-001"}
    added = set()
    inc_area = 0.0
    n_nc = 0

    for c in classified_pkg:
        if c["validity"] == "VOID":
            continue
        cid = c["comment_id"]
        concur = True if c["is_directive"] else (pref_decisions[cid] == "CONCUR")
        if not concur:
            n_nc += 1
            continue
        ps = c["primary_sheet"]
        pv_id = c["primary_view"].split()[0] if c["primary_view"] else "1"
        swept = sweep_views(rev_edges_pkg, [(ps, pv_id)])
        reissued_existing.update(swept)
        inc_area += c["area_in2"]
        for asid, ainfo in params.ADDED_SHEETS_INFO[pkg].items():
            if ainfo["source_comment"] == cid:
                added.add(asid)

    bundles = pack_bundles_optimal(pkg, reissued_existing, added, index_data)
    n_bundles = len(bundles)
    n_existing = len(reissued_existing)
    n_added = len(added)
    n_total = n_existing + n_added

    bundles_usd = n_bundles * params.RATE_BUNDLE_SETUP_USD
    sheets_usd = round(n_existing * params.RATE_SHEET_REISSUE_USD + inc_area * params.RATE_MARKUP_IN2_USD, 2)
    added_sheets_usd = n_added * params.RATE_ADDED_SHEET_USD

    if issue_state == "AMENDMENT":
        revision_marks_usd = n_total * params.RATE_REVISION_MARK_USD
        overflow_sheets = [
            s for s in sorted(reissued_existing)
            if len(sheet_meta[s]["rev_rows"]) >= params.REVISION_BLOCK_CAPACITY_ROWS
        ]
        if overflow_option == 1:
            overflow_usd = len(overflow_sheets) * params.RATE_OVERFLOW_OPT1_USD
        elif overflow_option == 2:
            overflow_usd = sum(
                params.RATE_OVERFLOW_OPT2_USD
                for s in overflow_sheets
                if sheet_meta[s]["n_drawing_blocks"] >= params.OVERFLOW_OPT2_MIN_DRAWING_BLOCKS
            )
        else:
            overflow_usd = 0
    else:
        revision_marks_usd = 0
        overflow_sheets = []
        overflow_usd = 0

    non_concurrence_usd = n_nc * params.RATE_NON_CONCURRENCE_USD
    prod_days = (
        math.ceil(n_total / params.THROUGHPUT_SHEETS_PER_DAY)
        + n_bundles * params.DAYS_PER_BUNDLE
        + n_nc * params.DAYS_PER_NON_CONCURRENCE
    )

    if pkg == "BP-2":
        backcheck_days = params.BACKCHECK_WINDOW_POST_AD_DAYS
        target_date = params.BP2_BID_OPENING_DATE
        prod_start = params.PRODUCTION_START_DATE
        change_number = f"{params.BP2_PRIOR_CHANGES + 1:04d}"
    else:
        if issue_state == "PRE_ADVERTISEMENT_REISSUE":
            backcheck_days = params.BACKCHECK_WINDOW_PRE_AD_DAYS
            target_date = params.BP3_AD_SCHEDULED_CO_MEMO
            prod_start = params.PRODUCTION_START_DATE
            change_number = ""
        else:
            backcheck_days = params.BACKCHECK_WINDOW_POST_AD_DAYS
            target_date = params.BP3_BID_OPENING_DATE
            prod_start = params.BP3_AD_SCHEDULED_CO_MEMO
            change_number = f"{params.BP3_PRIOR_CHANGES + 1:04d}"

    finish_date = prod_start + timedelta(days=prod_days)
    deadline_date = target_date - timedelta(days=backcheck_days)
    delay_days = max(0, (finish_date - deadline_date).days)
    delay_usd = (
        params.DELAY_LINEAR_USD_PER_DAY * delay_days
        + params.DELAY_QUAD_USD_PER_DAY2 * (delay_days ** 2)
    )
    total_usd = round(
        bundles_usd + sheets_usd + added_sheets_usd + revision_marks_usd
        + overflow_usd + non_concurrence_usd + delay_usd,
        2,
    )

    return {
        "pkg": pkg,
        "issue_state": issue_state,
        "change_number": change_number,
        "overflow_option": overflow_option,
        "backcheck_window_days": backcheck_days,
        "pref_decisions": pref_decisions,
        "n_bundles": n_bundles,
        "n_existing": n_existing,
        "n_added": n_added,
        "n_total_sheets": n_total,
        "n_nc": n_nc,
        "inc_area_in2": round(inc_area, 4),
        "production_days": prod_days,
        "production_start": str(prod_start),
        "finish_date": str(finish_date),
        "deadline_date": str(deadline_date),
        "target_date": str(target_date),
        "delay_days": delay_days,
        "reissued_existing": sorted(reissued_existing),
        "added_sheets": sorted(added),
        "overflow_sheets": overflow_sheets,
        "bundles": bundles,
        "ledger": {
            "bundles_usd": bundles_usd,
            "sheets_usd": sheets_usd,
            "added_sheets_usd": added_sheets_usd,
            "revision_marks_usd": revision_marks_usd,
            "overflow_option_usd": overflow_usd,
            "non_concurrence_usd": non_concurrence_usd,
            "delay_usd": delay_usd,
            "total_usd": total_usd,
        },
    }


def detect_title_block_defects(pkg, reissued_existing, sheets_data):
    defects = []
    reissued_set = set(reissued_existing)
    for s in sheets_data[pkg]:
        sid = s["sheet_id"]
        if sid not in reissued_set:
            continue
        des, drw, chk = s["designed_by"], s["drawn_by"], s["checked_by"]
        seal = s["seal"]
        exp_seal = expected_field_for_sheet(sid)
        if chk == des:
            defects.append({"sheet": sid, "defect": "CHK_EQUALS_DES"})
        if chk == drw:
            defects.append({"sheet": sid, "defect": "CHK_EQUALS_DRW"})
        if seal != exp_seal:
            defects.append({"sheet": sid, "defect": "SEAL_DISCIPLINE_MISMATCH"})
    return defects


def solve_all():
    sheets_data = load_extracted_sheets()
    index_data = load_index_exports()
    roster = load_roster()
    closed_elevated = load_checklists()
    extents = load_markup_extents()
    sup_markups = load_superseded_markups()
    comments = load_comments()
    rev_edges = build_reverse_reference_graph(sheets_data, index_data)
    classified = classify_comments(comments, sheets_data, roster, closed_elevated, extents, sup_markups)

    results = {}
    for pkg, issue_state, ov_opts in (
        ("BP-2", "AMENDMENT", [1, 2]),
        ("BP-3", "PRE_ADVERTISEMENT_REISSUE", ["NONE"]),
    ):
        pkg_comments = [c for c in classified if c["pkg"] == pkg]
        pref_cids = [c["comment_id"] for c in pkg_comments if c["validity"] == "VALID" and not c["is_directive"]]
        best = None
        all_evals = []
        for ov in ov_opts:
            for combo in itertools.product(("CONCUR", "NON_CONCUR"), repeat=len(pref_cids)):
                pdec = dict(zip(pref_cids, combo))
                ev = evaluate_package(pkg, issue_state, pkg_comments, pdec, ov, sheets_data, index_data, rev_edges[pkg])
                all_evals.append(ev)
                if best is None or ev["ledger"]["total_usd"] < best["ledger"]["total_usd"]:
                    best = ev

        # Also store comparison with alternative option
        alt = None
        if pkg == "BP-2":
            alt = evaluate_package(
                pkg, "AMENDMENT", pkg_comments, best["pref_decisions"], 1, sheets_data, index_data, rev_edges[pkg]
            )
        else:
            alt = evaluate_package(
                pkg, "AMENDMENT", pkg_comments, best["pref_decisions"], 1, sheets_data, index_data, rev_edges[pkg]
            )

        best["title_block_defects"] = detect_title_block_defects(pkg, best["reissued_existing"], sheets_data)
        best["alternative_comparison"] = {
            "issue_state": alt["issue_state"],
            "overflow_option": alt["overflow_option"],
            "total_usd": alt["ledger"]["total_usd"],
            "overflow_option_usd": alt["ledger"]["overflow_option_usd"],
            "delay_days": alt["delay_days"],
            "delay_usd": alt["ledger"]["delay_usd"],
        }
        results[pkg] = best

    # Also build full per-comment disposition details
    final_comments = []
    for c in classified:
        pkg = c["pkg"]
        best = results[pkg]
        c_out = dict(c)
        if c["validity"] == "VOID":
            c_out["response"] = "NOT_APPLICABLE"
            c_out["closure"] = c["closure_if_void"]
            c_out["sheets_changed"] = []
            c_out["sheets_impacted"] = []
            c_out["resolution"] = (
                f"NOT APPLICABLE ({c['closure_if_void']}): {c['void_reason']} "
                "No design change or sheet re-issue is triggered by this comment."
            )
        else:
            cid = c["comment_id"]
            concur = True if c["is_directive"] else (best["pref_decisions"][cid] == "CONCUR")
            if concur:
                c_out["response"] = "CONCUR"
                c_out["closure"] = "INCORPORATED"
                ps = c["primary_sheet"]
                pv_id = c["primary_view"].split()[0] if c["primary_view"] else "1"
                swept = sweep_views(rev_edges[pkg], [(ps, pv_id)])
                added_for_c = [
                    asid for asid, ainfo in params.ADDED_SHEETS_INFO[pkg].items()
                    if ainfo["source_comment"] == cid
                ]
                changed = sorted({ps} | set(added_for_c))
                impacted = sorted(set(swept) - set(changed))
                if added_for_c and "GI-001" not in changed:
                    impacted = sorted(set(impacted) | {"GI-001"})
                c_out["sheets_changed"] = changed
                c_out["sheets_impacted"] = impacted
                loc_str = f"Changed sheet(s): {', '.join(changed)}"
                if impacted:
                    loc_str += f"; impacted referencing sheet(s): {', '.join(impacted)}"
                else:
                    loc_str += "; no referencing sheets impacted"
                action_text = re.sub(r"^Consider\s+", "", c["probable_action"]).rstrip(".")
                action_text = action_text[0].upper() + action_text[1:] + "."
                c_out["resolution"] = (
                    f"CONCUR. {action_text} Incorporated on {ps} ({c['primary_view']}). {loc_str}."
                )
            else:
                c_out["response"] = "NON_CONCUR"
                c_out["closure"] = "NON_CONCUR_DOCUMENTED"
                c_out["change_kind"] = "NONE"
                c_out["sheets_changed"] = []
                c_out["sheets_impacted"] = []
                ps = c["primary_sheet"]
                pv_id = c["primary_view"].split()[0] if c["primary_view"] else "1"
                would_sweep = sweep_views(rev_edges[pkg], [(ps, pv_id)])
                c_out["resolution"] = (
                    f"NON-CONCUR. Comment reflects reviewer drafting preference rather than mandatory code "
                    f"or project criteria (ER 1165-2-217 para 5.8.5). Existing presentation on {ps} "
                    f"({c['primary_view']}) is code-compliant and clear; incorporating would force re-issue "
                    f"of {', '.join(would_sweep)} at higher net cost and schedule impact than documented non-concurrence. "
                    "Locations changed: none; locations impacted: none."
                )
        final_comments.append(c_out)

    # Sort Sheet Index per A/E/C CAD Standard R6.2 Table 2-3 & para 2.4.4.2
    disc_rank = {d: i for i, d in enumerate(params.DISCIPLINE_ORDER)}
    sheet_indices = {}
    for pkg in ("BP-2", "BP-3"):
        best = results[pkg]
        re_set = set(best["reissued_existing"])
        add_set = set(best["added_sheets"])
        rows = []
        for sid, info in index_data[pkg].items():
            in_issue = "YES" if sid in re_set else "NO"
            action = "REPLACE" if sid in re_set else "UNCHANGED"
            cur_rev = info["CURRENT_REVISION"]
            if best["issue_state"] == "AMENDMENT" and in_issue == "YES":
                cur_rev = str(int(params.BP2_PRIOR_CHANGES + 1))
            rows.append({
                "PACKAGE": pkg,
                "SHEET_NUMBER": sid,
                "SHEET_NAME": info["SHEET_NAME"],
                "DISCIPLINE_DESIGNATOR": info["DISCIPLINE_DESIGNATOR"],
                "SHEET_TYPE_DESIGNATOR": int(info["SHEET_TYPE_DESIGNATOR"]),
                "CURRENT_REVISION": cur_rev,
                "ISSUE_ACTION": action,
                "IN_THIS_ISSUE": in_issue,
                "NAVFAC_DWG_NO": info["NAVFAC_DWG_NO"],
                "PLOT_PDF_MB": info["PLOT_PDF_MB"],
            })
        for sid in sorted(add_set):
            ainfo = params.ADDED_SHEETS_INFO[pkg][sid]
            cur_rev = str(int(params.BP2_PRIOR_CHANGES + 1)) if best["issue_state"] == "AMENDMENT" else ""
            rows.append({
                "PACKAGE": pkg,
                "SHEET_NUMBER": sid,
                "SHEET_NAME": ainfo["sheet_name"],
                "DISCIPLINE_DESIGNATOR": ainfo["discipline_designator"],
                "SHEET_TYPE_DESIGNATOR": int(ainfo["sheet_type"]),
                "CURRENT_REVISION": cur_rev,
                "ISSUE_ACTION": "ADD",
                "IN_THIS_ISSUE": "YES",
                "NAVFAC_DWG_NO": ainfo["navfac_dwg_no"],
                "PLOT_PDF_MB": params.ADDED_SHEET_PLOT_MB,
            })

        def sort_key(r):
            d_idx = disc_rank.get(r["DISCIPLINE_DESIGNATOR"], 999)
            # Sheet sequence numeric part
            m = re.search(r"(\d+)", r["SHEET_NUMBER"])
            seq = int(m.group(1)) if m else 0
            return (d_idx, r["SHEET_TYPE_DESIGNATOR"], seq, r["SHEET_NUMBER"])

        rows.sort(key=sort_key)
        for idx_i, r in enumerate(rows, start=1):
            r["INDEX_ORDER"] = idx_i
        sheet_indices[pkg] = rows

    plan = {
        "packages": results,
        "comments": final_comments,
        "sheet_indices": sheet_indices,
    }
    os.makedirs("/tmp/project/results", exist_ok=True)
    with open("/tmp/project/results/plan.json", "w") as f:
        json.dump(plan, f, indent=2)
    return plan


if __name__ == "__main__":
    plan = solve_all()
    for pkg in ("BP-2", "BP-3"):
        p = plan["packages"][pkg]
        print(f"=== {pkg}: {p['issue_state']} | chg={p['change_number']!r} | ov={p['overflow_option']} ===")
        print(f"  sheets: {p['n_existing']} + {p['n_added']} = {p['n_total_sheets']} | bundles={p['n_bundles']} | nc={p['n_nc']}")
        print(f"  days={p['production_days']} | start={p['production_start']} fin={p['finish_date']} deadline={p['deadline_date']} delay={p['delay_days']}")
        print(f"  ledger: {p['ledger']}")
        print(f"  defects: {p['title_block_defects']}")
        print(f"  bundles: {[(b['bundle_id'], b['total_mb'], b['n_sheets'], b['disciplines']) for b in p['bundles']]}")
