"""All input parameters for Work Order 74213 EOR revision package, with sources."""
from datetime import date

# Project & Contract Identification
WORK_ORDER = "74213"  # project/correspondence/co_memo_change_numbers_and_issue.docx, Subj
BP2_SOLICITATION = "N40085-26-R-2041"  # project/contract/solicitation_schedule.csv, row 2
BP3_SOLICITATION = "N40085-26-R-3018"  # project/contract/solicitation_schedule.csv, row 3

# Schedule Dates
BP2_ADVERTISED_DATE = date(2026, 7, 6)  # project/contract/solicitation_schedule.csv, row 2; CO Memo para 1
BP2_BID_OPENING_DATE = date(2026, 9, 28)  # project/contract/solicitation_schedule.csv, row 2
BP2_PRIOR_CHANGES = 2  # co_memo_change_numbers_and_issue.docx, para 1

BP3_AD_SCHEDULED_CO_MEMO = date(2026, 11, 9)  # co_memo_change_numbers_and_issue.docx, para 3 (controls over solicitation_schedule.csv 2026-10-12)
BP3_BID_OPENING_DATE = date(2026, 11, 12)  # project/contract/solicitation_schedule.csv, row 3
BP3_PRIOR_CHANGES = 0  # co_memo_change_numbers_and_issue.docx, para 2

PRODUCTION_START_DATE = date(2026, 8, 31)  # production_rate_schedule.xlsx, PRODUCTION RATES row 17; CO Memo para 5

# Backcheck Windows (calendar days)
BACKCHECK_WINDOW_PRE_AD_DAYS = 30  # ER 415-1-11, para 6.g (started 30 calendar days prior to advertising) & 6.e.(2)
BACKCHECK_WINDOW_POST_AD_DAYS = 15  # ER 415-1-11, para 6.e.(4) (15 calendar days allowed for back checking of comments prior to bid opening)

# Production & Cost Rates (production_rate_schedule.xlsx, PRODUCTION RATES rows 5-16)
RATE_BUNDLE_SETUP_USD = 4800  # row 5: per delivered re-issue PDF bundle
RATE_SHEET_REISSUE_USD = 1150  # row 6: per sheet re-issued
RATE_MARKUP_IN2_USD = 26  # row 7: per square inch of incorporated markup extent
RATE_ADDED_SHEET_USD = 6400  # row 8: per sheet added to the set
RATE_REVISION_MARK_USD = 240  # row 9: per revised sheet carrying a revision mark
RATE_OVERFLOW_OPT1_USD = 520  # row 10: replace oldest, per revised sheet whose Revision (Issue) block is already full
RATE_OVERFLOW_OPT2_USD = 880  # row 11: spill, per revised sheet whose block is full AND has >= 3 drawing blocks
ADDED_SHEET_PLOT_MB = 5.5  # row 12: assumed plot size for an added sheet
RATE_NON_CONCURRENCE_USD = 2400  # row 13: per comment not incorporated
THROUGHPUT_SHEETS_PER_DAY = 4  # row 14: sheets completed per calendar day
DAYS_PER_BUNDLE = 3  # row 15: calendar days per delivered bundle
DAYS_PER_NON_CONCURRENCE = 1  # row 16: calendar days per comment not incorporated

# Solicitation Extension Cost Formula (CO Memo para 4)
DELAY_LINEAR_USD_PER_DAY = 2600  # co_memo_change_numbers_and_issue.docx, para 4
DELAY_QUAD_USD_PER_DAY2 = 140  # co_memo_change_numbers_and_issue.docx, para 4

# Bundling & Revision Block Constraints
MAX_BUNDLE_PDF_MB = 50.0  # FC 1-300-09N, para 12-3.5.1
MAX_BUNDLE_SHEETS = 50  # FC 1-300-09N, para 12-3.5.1
REVISION_BLOCK_CAPACITY_ROWS = 8  # A/E/C Graphics Standard R2.2, section 7.3
OVERFLOW_OPT2_MIN_DRAWING_BLOCKS = 3  # production_rate_schedule.xlsx, row 11

# Revision Graphics Layers (A/E/C CAD Standard R6.2 Appendix A, p. 50; precedence per FC 1-300-09N para 12-3.3.4)
REVISION_LAYERS_CONTRACT = ["G-ANNO-REVC", "G-ANNO-REVS"]

# Sheet Discipline Ordering (A/E/C CAD Standard R6.2 Table 2-3 & para 2.4.4.2)
DISCIPLINE_ORDER = [
    "G-", "GI", "GC", "GR",
    "H-", "V", "B-",
    "C-", "L-",
    "S-", "A-", "I-",
    "F-", "P-", "M-", "E-", "T-",
    "R-", "X", "O",
]

# Added Sheets Specifications (from review comments & A/E/C CAD Standard R6.2 Table 2-4)
ADDED_SHEETS_INFO = {
    "BP-2": {
        "M-503": {
            "sheet_name": "CHILLER PAD ANCHORAGE DETAILS",
            "discipline_designator": "M-",
            "sheet_type": "5",
            "navfac_dwg_no": "74213-M503",
            "source_comment": "EOR-2-023",
        },
        "S-202": {
            "sheet_name": "BRACED BAY FRAMING ELEVATIONS",
            "discipline_designator": "S-",
            "sheet_type": "2",
            "navfac_dwg_no": "74213-S202",
            "source_comment": "EOR-2-025",
        },
    },
    "BP-3": {
        "A-402": {
            "sheet_name": "TELECOM ENTRANCE ROOM ENLARGED PLAN",
            "discipline_designator": "A-",
            "sheet_type": "4",
            "navfac_dwg_no": "74213-A402",
            "source_comment": "EOR-3-024",
        },
        "M-502": {
            "sheet_name": "CONTAINMENT WALL DUCT PENETRATION DETAILS",
            "discipline_designator": "M-",
            "sheet_type": "5",
            "navfac_dwg_no": "74213-M502",
            "source_comment": "EOR-3-026",
        },
    },
}

# Expected Seal Discipline per Sheet Prefix (FC 1-300-09N para 2-5, 12-4.1; FAR 52.236-25)
EXPECTED_SEAL_BY_DISC = {
    "G": "ARCHITECTURAL",
    "GI": "ARCHITECTURAL",
    "C": "CIVIL",
    "S": "STRUCTURAL",
    "A": "ARCHITECTURAL",
    "M": "MECHANICAL",
    "E": "ELECTRICAL",
    "T": "TELECOMMUNICATIONS",
}
