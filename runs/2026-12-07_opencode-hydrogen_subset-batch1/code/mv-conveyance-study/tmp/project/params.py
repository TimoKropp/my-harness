"""Project parameters for PCSFA 24-0117 13.8 kV Conveyance Study (FA4610-26-R-0031)."""
import datetime

# ==============================================================================
# 1. SCHEDULE & ESCALATION (RFP Sec 01 11 00 Amd 0002, para 1.1 & 3.6; UFS 3-701-01 Table 4-2)
# ==============================================================================
STUDY_DATE = datetime.date(2026, 9, 15)          # RFP 01 11 00 1.1
BID_OPENING_DATE = datetime.date(2026, 10, 8)    # RFP 01 11 00 1.1 (sealed bidding)
CONST_START_DATE = datetime.date(2027, 1, 4)     # RFP 01 11 00 1.1
CONST_DURATION_MONTHS = 15                       # RFP 01 11 00 1.1
MIDPOINT_DATE = datetime.date(2027, 8, 18)       # RFP 01 11 00 1.1

# UFS 3-701-01 2025 Data Tables, Table 4-2 (row 24-26)
SPI_TABLE_4_2 = [
    (datetime.date(2024, 10, 1), 1.0),
    (datetime.date(2025, 10, 1), 1.021),
    (datetime.date(2026, 10, 1), 1.042441),
    (datetime.date(2027, 10, 1), 1.064332261),
]

def interp_spi(d: datetime.date) -> float:
    for (d0, v0), (d1, v1) in zip(SPI_TABLE_4_2[:-1], SPI_TABLE_4_2[1:]):
        if d0 <= d <= d1:
            return v0 + (v1 - v0) * ((d - d0).days / (d1 - d0).days)
    raise ValueError(f"Date {d} out of SPI Table 4-2 range")

ESCALATION_FACTOR = interp_spi(MIDPOINT_DATE) / interp_spi(STUDY_DATE)  # RFP 3.6

# ==============================================================================
# 2. MARKUPS & ROLL-UP (RFP 01 11 00 3.6; UFC 3-740-05 11-2.2; Surety Letter)
# ==============================================================================
JOOH_PCT = 0.095        # RFP 3.6: 9.5% of direct cost
HOOH_PCT = 0.045        # RFP 3.6: 4.5% of (direct cost + JOOH)
CONTINGENCY_PCT = 0.050 # RFP 3.6: 5.0% of contract cost
SIOH_PCT = 0.057        # RFP 3.6 & UFC 3-740-05 13-3.2: 5.7% of (contract cost + contingency)
SALES_TAX_PCT = 0.095   # RFP 3.4: 9.5% sales tax on materials
AREA_COST_FACTOR = 1.0  # UFS 3-701-01 4-1.1 prohibits ACF on bottom-up estimates

# Profit weighted guidelines (RFP 3.6 & UFC 3-740-05 11-2.2)
# Programmed amount = $4,200,000; 15 months; 30% subcontracting
PROFIT_PROGRAMMED_AMT = 4_200_000.0
PROFIT_SUBCONTRACT_PCT = 0.30
# Size of job: $100k -> 0.12, $5,000k -> 0.05 (linear interpolation)
W_SIZE = 0.12 - (PROFIT_PROGRAMMED_AMT - 100_000.0) / (5_000_000.0 - 100_000.0) * (0.12 - 0.05)
# Period of performance: 1 month (30 days) -> 0.03, 24 months -> 0.12 (linear)
W_PERIOD = 0.03 + (CONST_DURATION_MONTHS - 1.0) / (24.0 - 1.0) * (0.12 - 0.03)
# Subcontracting: 80% -> 0.03, 0% -> 0.12 (linear)
W_SUB = 0.12 - (PROFIT_SUBCONTRACT_PCT / 0.80) * (0.12 - 0.03)
PROFIT_FACTORS = [
    ("Degree of Risk", 0.20, 0.08),
    ("Relative Difficulty of Work", 0.15, 0.09),
    ("Size of the Job", 0.15, W_SIZE),
    ("Period of Performance", 0.15, W_PERIOD),
    ("Contractor's Investment", 0.05, 0.06),
    ("Assistance by Government", 0.05, 0.07),
    ("Subcontracting", 0.25, W_SUB),
]
PROFIT_PCT = sum(r * w for _, r, w in PROFIT_FACTORS)

# Bond schedule (Surety_Bond_Rate_Letter_2026.pdf): Class B, 12 months base + 1%/mo over 12 mo
BOND_TIERS = [
    (100_000.0, 25.0 / 1000.0),
    (300_000.0, 15.0 / 1000.0),
    (1_600_000.0, 10.0 / 1000.0),
    (500_000.0, 7.5 / 1000.0),
    (float("inf"), 6.5 / 1000.0),
]
BOND_DURATION_SURCHARGE = 1.0 + 0.01 * max(0, CONST_DURATION_MONTHS - 12)  # 1.03 for 15 mo

def compute_bond_premium(contract_amt_ex_bond: float) -> float:
    rem = contract_amt_ex_bond
    prem = 0.0
    for cap, rate in BOND_TIERS:
        take = min(rem, cap)
        prem += take * rate
        rem -= take
        if rem <= 0:
            break
    return prem * BOND_DURATION_SURCHARGE

# ==============================================================================
# 3. WAGE DETERMINATION & PAYROLL BURDEN (CA20260022 Mod 5, 29 CFR 1.6, Burden 2026)
# ==============================================================================
WAGE_DETERMINATION_USED = "CA20260022 Mod 5 (2026-08-06)"  # Effective under 29 CFR 1.6(c)(2)(ii)(A) (>10 days before 2026-10-08 bid opening)

# Payroll Burden 2026 (Payroll_Burden_and_Insurance_2026.xlsx)
FICA_PCT = 7.65
FUTA_PCT = 0.60
CA_SUI_PCT = 3.40
WC_RATES = {
    "7538": 8.74,  # Electric light or power line construction
    "5190": 4.12,  # Electrical wiring - within buildings
    "6218": 7.35,  # Excavation, grading and earthwork
}

# Crafts from Crews sheet + Mod 5 (note: Mod 5 ELEC0011-004 is $60.80 + $31.59; Mod 2 was $65.00 + 3%+$35.62 - tracked in Findings!)
# Using Mod 5 per 29 CFR 1.6(c)(2)(ii)(A) for sealed bidding
LABOR_CLASSES = {
    "LINEMAN": {
        "wd_group": "ELEC1245-001",
        "classification": "LINE CONSTRUCTION: (1) LINEMAN; CABLE SPLICER",
        "base_usd": 70.16,
        "fringe_usd": 24.71,
        "wc_code": "7538",
    },
    "EQSPEC": {
        "wd_group": "ELEC1245-001",
        "classification": "LINE CONSTRUCTION: (2) EQUIPMENT SPECIALIST",
        "base_usd": 53.30,
        "fringe_usd": 22.26,
        "wc_code": "7538",
    },
    "GROUNDMAN": {
        "wd_group": "ELEC1245-001",
        "classification": "LINE CONSTRUCTION: (3) GROUNDMAN",
        "base_usd": 40.76,
        "fringe_usd": 21.76,
        "wc_code": "7538",
    },
    "ELECTRICIAN": {
        "wd_group": "ELEC0011-004",
        "classification": "ELECTRICIAN: INSIDE ELECTRICAL WORK: JOURNEYMAN ELECTRICIAN",
        "base_usd": 60.80,   # Mod 5 (06/30/2023 date in Mod 5); Mod 2 had 65.00
        "fringe_usd": 31.59, # Mod 5; Mod 2 had 3%+35.62
        "wc_code": "5190",
    },
    "SPLICER_IN": {
        "wd_group": "ELEC0011-004",
        "classification": "ELECTRICIAN: INSIDE ELECTRICAL WORK: CABLE SPLICER (5% ADDITIONAL)",
        "base_usd": round(60.80 * 1.05, 4),  # 5% additional above Journeyman basic hourly rate
        "fringe_usd": 31.59,
        "wc_code": "5190",
    },
    "LAB1": {
        "wd_group": "LABO0300-003",
        "classification": "LABORER GROUP 1",
        "base_usd": 46.48,
        "fringe_usd": 25.95,
        "wc_code": "6218",
    },
    "LAB3": {
        "wd_group": "LABO0300-003",
        "classification": "LABORER GROUP 3",
        "base_usd": 47.58,
        "fringe_usd": 25.95,
        "wc_code": "6218",
    },
    "LAB4": {
        "wd_group": "LABO0300-003",
        "classification": "LABORER GROUP 4 (PREFABRICATED MANHOLE INSTALLER)",
        "base_usd": 49.13,
        "fringe_usd": 25.95,
        "wc_code": "6218",
    },
    "PUMPOP": {
        "wd_group": "ENGI0012-024",
        "classification": "OPERATOR: POWER EQUIPMENT, ALL OTHER WORK: GROUP 1 (PUMP OPERATOR)",
        "base_usd": 63.40,
        "fringe_usd": 33.20,
        "wc_code": "6218",
    },
}

for k, v in LABOR_CLASSES.items():
    v["burden_pct"] = round(FICA_PCT + FUTA_PCT + CA_SUI_PCT + WC_RATES[v["wc_code"]], 4)
    v["loaded_rate_usd"] = round(v["base_usd"] * (1.0 + v["burden_pct"] / 100.0) + v["fringe_usd"], 4)

# ==============================================================================
# 4. EQUIPMENT RATES (EP 1110-1-8 Vol 7 Region VII + Fuel Invoice FSI-0826-2207 + RQ-26-0419)
# ==============================================================================
EP_GAS_BASE = 2.49       # EP 1110-1-8 Vol 7 App B p. B-1
EP_DOFF_BASE = 2.26      # EP 1110-1-8 Vol 7 App B p. B-1
INV_GAS_PRICE = 5.12     # Fuel_Supplier_Invoice_FSI-0826-2207.pdf
INV_DOFF_PRICE = 4.38    # Fuel_Supplier_Invoice_FSI-0826-2207.pdf

# Base EP 1110-1-8 Region VII Table 2-2 (average conditions): (desc, fuel_type, total, fuel, fog)
EP_OWNED_BASE = {
    "H25CA040": ("HYDRAULIC EXCAVATOR, CRAWLER, 40,600 LBS, 1.00 CY BUCKET, 22.50' MAX DIGGING DEPTH", "D-off", 50.00, 7.92, 1.33),
    "T30DW022": ("TRENCHER, CHAIN TYPE CUTTER, 48\" MAX DEPTH X 3.5\"-6\" WIDTH, WALK BEHIND, CRAWLER", "G", 9.16, 4.55, 0.61),
    "L50CA001": ("LOADER / BACKHOE, WHEEL, 1.00 CY FRONT END BUCKET, 24\" DIP, 14.5' DIGGING DEPTH, 4X2", "D-off", 24.35, 4.72, 2.35),
    "C10BO003": ("COMPACTOR, VIBROPLATE, 14.2\" X 22\" PLATE, 2,250 LBS IMPACT", "G", 1.95, 0.81, 0.09),
    "C80TE008": ("CRANES, HYDRAULIC, TRUCK MTD, ROUGH TERRAIN, 25 TON, 72' BOOM, 4X4", "D-off", 51.04, 9.11, 1.57),
    "P50WC002": ("PUMP, WATER, CENTRIFUGAL, TRASH, ENGINE DRIVE, 3\" DIA, 425 GPM @ 95' HEAD", "D-off", 2.23, 1.46, 0.27),
}

EQUIPMENT_RATES = {}
for eid, (desc, ftype, tot, fuel, fog) in EP_OWNED_BASE.items():
    ratio = (INV_GAS_PRICE / EP_GAS_BASE) if ftype == "G" else (INV_DOFF_PRICE / EP_DOFF_BASE)
    adj_rate = (tot - fuel - fog) + (fuel + fog) * ratio
    EQUIPMENT_RATES[eid] = {
        "description": desc,
        "source": f"EP 1110-1-8 Vol 7 Reg VII ({ftype} fuel/FOG adj x{ratio:.4f} per FSI-0826-2207)",
        "hourly_rate_usd": round(adj_rate, 2),
    }

# Rental equipment (Rental_Quote_RQ-26-0419.pdf)
RENTAL_EQ = {
    "RQ-BDT": ("Bucket / digger-derrick line truck, 47 ft, 4x4", 96.00),
    "RQ-PUL": ("Cable puller, hydraulic capstan/bullwheel, 10,000 lb with dynamometer", 58.50),
    "RQ-TBX": ("Trench shield (box), 8 ft x 20 ft, steel, with spreaders", 7.25),
    "RQ-LFT": ("Scissor lift, 26 ft, electric (indoor)", 11.80),
}
for eid, (desc, rate) in RENTAL_EQ.items():
    EQUIPMENT_RATES[eid] = {
        "description": desc,
        "source": "Rental Quote RQ-26-0419 (Westside Equipment Rentals)",
        "hourly_rate_usd": rate,
    }

# ==============================================================================
# 5. MATERIAL PRICES, WASTE, PPI INDEXING (Supplier Quote Q-2608-114 & BLS PPI)
# ==============================================================================
PPI_BASE_JUL2026 = 482.612   # Q-2608-114 Note 3: WPU102603 July 2026
PPI_LATEST_AUG2026 = 494.096 # BLS_PPI_WPU102603_2024-2026.json: WPU102603 Aug 2026 (latest before 2026-09-15)
PPI_ADJ_FACTOR = PPI_LATEST_AUG2026 / PPI_BASE_JUL2026

# (unit, base_price, waste_pct, indexed_bool)
MATERIALS = {
    "CBL-1/0": ("LF", 4.35, 0.03, True),
    "CBL-2/0": ("LF", 4.70, 0.03, True),
    "CBL-4/0": ("LF", 5.65, 0.03, True),
    "CBL-250": ("LF", 6.20, 0.03, True),
    "CBL-350": ("LF", 7.45, 0.03, True),
    "CBL-500": ("LF", 9.10, 0.03, True),
    "CBL-750": ("LF", 12.40, 0.03, True),
    "CBL-1000": ("LF", 15.30, 0.03, True),
    "ACSR-1/0": ("LF", 0.62, 0.02, True),
    "ACSR-3/0": ("LF", 0.91, 0.02, True),
    "ACSR-336.4": ("LF", 1.72, 0.02, True),
    "ACSR-477": ("LF", 2.36, 0.02, True),
    "EB20-5": ("LF", 4.15, 0.05, False),
    "EB20-6": ("LF", 5.60, 0.05, False),
    "SCH40-5": ("LF", 8.90, 0.05, False),
    "SCH40-6": ("LF", 11.75, 0.05, False),
    "RGS-4": ("LF", 38.50, 0.05, False),
    "RGS-5": ("LF", 61.00, 0.05, False),
    "RGS-6": ("LF", 79.50, 0.05, False),
    "EMT-4IN": ("LF", 14.80, 0.05, False),
    "SPACER": ("EA", 3.10, 0.00, False),
    "CONC-3000": ("CY", 212.00, 0.08, False),
    "REBAR-4": ("LB", 1.18, 0.05, False),
    "SAND": ("CY", 48.00, 0.10, False),
    "ROCK-BASE": ("CY", 62.00, 0.10, False),
    "GND-4/0": ("LF", 7.90, 0.03, True),
    "TAPE-DET": ("LF", 0.28, 0.05, False),
    "ASPHALT": ("SY", 38.00, 0.00, False),
    "MH-PRECAST": ("EA", 16850.00, 0.00, False),
    "TERM-KIT": ("EA", 265.00, 0.00, False),
    "SPLICE-KIT": ("EA", 410.00, 0.00, False),
    "FIRETAPE": ("LF", 3.40, 0.05, False),
    "POLE-45": ("EA", 1480.00, 0.00, False),
    "POLE-50": ("EA", 1760.00, 0.00, False),
    "XARM-ASSY": ("EA", 385.00, 0.00, False),
    "GUY-ASSY": ("EA", 420.00, 0.00, False),
    "RISER-ASSY": ("EA", 3950.00, 0.00, False),
    "ELBOW-RGS5": ("EA", 640.00, 0.00, False),
    "PBOX-36": ("EA", 1180.00, 0.00, False),
    "TRAY-24-SB": ("LF", 38.00, 0.05, False),
    "TRAY-24-LD": ("LF", 29.00, 0.05, False),
    "TRAY-COV-24": ("LF", 12.50, 0.05, False),
    "BOND-2": ("LF", 2.10, 0.03, True),
    "FIRE-SLV-4": ("EA", 310.00, 0.00, False),
    "FIRESTOP-RMC5": ("EA", 145.00, 0.00, False),
    "SEISMIC-BR": ("EA", 165.00, 0.00, False),
}

def material_unit_cost(code: str) -> float:
    """Effective unit cost including waste, PPI indexation if (I), and 9.5% sales tax (RFP 3.4)."""
    _, price, waste, idx = MATERIALS[code]
    adj = PPI_ADJ_FACTOR if idx else 1.0
    return price * (1.0 + waste) * adj * (1.0 + SALES_TAX_PCT)

# Conduit OD and ID (in) from Q-2608-114 Note 6
CONDUIT_DIMS = {
    ("EB20", 5): (5.563, 5.263),
    ("EB20", 6): (6.625, 6.265),
    ("SCH40", 5): (5.563, 5.047),
    ("SCH40", 6): (6.625, 6.065),
    ("HDPE", 5): (5.563, 4.551),
    ("HDPE", 6): (6.625, 5.420),
    ("RGS", 4): (4.500, 4.026),
    ("RGS", 5): (5.563, 5.047),
    ("RGS", 6): (6.625, 6.065),
    ("EMT", 4): (4.500, 4.334),
}

# ==============================================================================
# 6. CABLE DATA (TD-15AL-133 Rev 3, SUB-33 71 02-07, OH-ACSR-01)
# ==============================================================================
# (od_in, kcmil, weight_lb_per_ft, sc_0p5s_kA)
CABLE_DATA = {
    "1/0":  (1.18, 105.6,  0.62,  7.0),
    "2/0":  (1.23, 133.1,  0.69,  8.9),
    "4/0":  (1.33, 211.6,  0.86, 14.1),
    "250":  (1.39, 250.0,  0.95, 16.6),
    "350":  (1.50, 350.0,  1.17, 23.3),
    "500":  (1.64, 500.0,  1.48, 33.3),
    "750":  (1.86, 750.0,  2.02, 49.9),
    "1000": (2.04, 1000.0, 2.55, 66.5),
}
CABLE_SIZES_ORDER = ["1/0", "2/0", "4/0", "250", "350", "500", "750", "1000"]

MAX_SWBP_LB_PER_FT = 600.0   # SUB-33 71 02-07 p. 2 (supersedes 1000 lb/ft in TD-15AL-133)
MAX_PULL_TENSION_CAP = 10000.0
PULL_COEFF_CMIL = 0.006      # 0.006 lb/cmil on 2 conductors
REEL_MAX_FT = 2500.0         # TD-15AL-133 4.9
FEED_IN_TENSION_LB = 100.0   # TD-15AL-133 4.7

COEFF_FRICTION = {
    "EB20": 0.35,
    "SCH40": 0.35,
    "HDPE": 0.30,
    "RGS": 0.40,
    "EMT": 0.40,
    "TRAY": 0.15,
}

# ACSR data (OH-ACSR-01): (weight_lb_ft, rbs_lb, amp_25C, amp_40C, max_span_ft per IEDS 4.9)
ACSR_DATA = {
    "1/0":   (0.145,  4380.0, 242, 196, 300.0),
    "3/0":   (0.231,  6620.0, 323, 262, 280.0),
    "336.4": (0.463, 14100.0, 529, 428, 250.0),
    "477":   (0.656, 19500.0, 659, 532, 220.0),
}
ACSR_SIZES_ORDER = ["1/0", "3/0", "336.4", "477"]

# ==============================================================================
# 7. STUDY ITEMS & PROTECTIVE DEVICE SETTINGS (RFP 1.2, E-PDS-001 Rev D, IEDS 2.2-2.4)
# ==============================================================================
# Notice F1 pickup in Rev D is 640 A (E-001 Rev B erroneously showed 560 A)
ITEMS_SPEC = {
    "C01": {"from": "SS1-F1", "to": "MB1-ERA", "feeder": "F1",   "pickup_a": 640.0, "fault_ka": 16.5, "clear_s": 0.5, "lf_pct": 100, "bus": "A", "site": True},
    "C02": {"from": "SS1-F2", "to": "MB1-ERB", "feeder": "F2",   "pickup_a": 560.0, "fault_ka": 16.5, "clear_s": 0.5, "lf_pct": 100, "bus": "B", "site": True},
    "C03": {"from": "SS1-F3", "to": "CUP1-S",  "feeder": "F3",   "pickup_a": 400.0, "fault_ka": 16.5, "clear_s": 0.5, "lf_pct":  75, "bus": "A", "site": True},
    "C04": {"from": "CUP1-E", "to": "TX-LS2",  "feeder": "CF-2", "pickup_a":  60.0, "fault_ka": 14.2, "clear_s": 0.5, "lf_pct":  75, "bus": "C", "site": True},
    "C05": {"from": "MSG-A",  "to": "USS-A1",  "feeder": "A-3",  "pickup_a": 200.0, "fault_ka": 15.8, "clear_s": 0.5, "lf_pct": 100, "bus": "A", "site": False},
    "C06": {"from": "SS1-F4", "to": "TX-GH1",  "feeder": "F4",   "pickup_a":  40.0, "fault_ka": 16.5, "clear_s": 0.5, "lf_pct":  75, "bus": "B", "site": True},
    "C07": {"from": "CUP1-N", "to": "TX-W3",   "feeder": "CF-1", "pickup_a": 120.0, "fault_ka": 14.2, "clear_s": 0.5, "lf_pct":  75, "bus": "C", "site": True},
}

# ==============================================================================
# 8. SITE COORDINATES, BORINGS, TREES, UTILITIES, OBSTACLES
# ==============================================================================
TERMINALS = {
    "SS1-F1": (280.0, 640.0),
    "SS1-F2": (280.0, 520.0),
    "SS1-F3": (240.0, 700.0),
    "SS1-F4": (180.0, 480.0),
    "MB1-ERA": (1100.0, 730.0),   # MSG-A entry zone y=700..760 at x=1100
    "MB1-ERB": (1330.0, 420.0),   # MSG-B entry zone x=1300..1360 at y=420
    "CUP1-S": (470.0, 960.0),     # SWG-C1 south entry zone x=440..500 at y=960
    "CUP1-E": (600.0, 1020.0),    # SWG-C1 east entry zone y=1000..1040 at x=600
    "CUP1-N": (470.0, 1060.0),    # SWG-C1 north entry zone x=440..500 at y=1060
    "TX-W3":  (1030.0, 1180.0),
    "TX-GH1": (1800.0, 130.0),
    "TX-LS2": (1760.0, 1160.0),
    "MSG-A":  (1130.0, 730.0),    # Inside MB-1 (E-101)
    "USS-A1": (1440.0, 640.0),    # Inside MB-1 (E-101)
}

# Boring data: (id, x, y, rho_3ft, rho_5ft, gw_ft, layers=[(z0, z1, uscs, ucs)])
# Note: GEO-24-0117 Table 2 misclassified B-7 & B-10 as Type B; boring logs + Subpart P App A => Type C!
BORINGS = [
    ("B-1",  150.0,  760.0,  88,  91, None, [(0, 2, "CL(FILL)", 1.1), (2, 15, "CL", 1.3)]),
    ("B-2",  420.0,  620.0,  92,  97, None, [(0, 3, "CL", 1.2), (3, 15, "CL", 1.4)]),
    ("B-3",  620.0,  520.0, 131, 138, None, [(0, 6, "CL(FILL)", 0.9), (6, 15, "CL", 1.3)]),
    ("B-4",  900.0,  650.0, 104, 108, None, [(0, 4, "CL", 1.0), (4, 15, "CL", 1.2)]),
    ("B-5", 1000.0,  300.0,  97, 100, None, [(0, 3, "CL", 1.1), (3, 15, "CL", 1.3)]),
    ("B-6",  300.0, 1000.0,  85,  90, None, [(0, 5, "CL", 1.2), (5, 15, "CL", 1.4)]),
    ("B-7",  640.0, 1080.0,  69,  72,  4.0, [(0, 3, "CL", 0.9), (3, 9, "SP", None), (9, 15, "CL", 1.1)]),
    ("B-8", 1250.0, 1000.0,  99, 103, None, [(0, 4, "CL", 1.0), (4, 15, "CL", 1.2)]),
    ("B-9", 1500.0,  250.0, 112, 116, None, [(0, 3, "CL", 1.0), (3, 15, "CL", 1.2)]),
    ("B-10",1750.0,  700.0,  64,  67,  3.0, [(0, 2, "CL", 0.8), (2, 12, "SM", None), (12, 15, "CL", 1.0)]),
    ("B-11",1450.0, 1200.0,  90,  94, None, [(0, 4, "CL", 1.1), (4, 15, "CL", 1.3)]),
    ("B-12", 400.0,  200.0, 101, 105, None, [(0, 3, "CL", 1.0), (3, 15, "CL", 1.2)]),
]

# Retained trees from TS-24-0117 (TPZ radius = 1 ft per inch DBH per IEDS 4.14; C-101 erroneously used 0.8 ft/in and omitted T-208)
TREES_RETAINED = [
    ("T-201",  520.0,  655.0, 20.0),
    ("T-202",  245.0,  820.0, 16.0),
    ("T-203",  900.0, 1030.0, 18.0),
    ("T-204",  650.0, 1118.0, 12.0),
    ("T-206",  600.0,  520.0, 16.0),
    ("T-207", 1070.0,  700.0, 12.0),
    ("T-208",  170.0,  395.0, 14.0),  # Omitted on C-101!
    ("T-209", 1300.0,  900.0, 22.0),
]

# SUE utilities (top depth in inches, OD in inches)
# Note: W-12 is 56 in per SUE-24-0117 (C-101 erroneously noted 72 in)
UTILITIES_SUE = {
    "W-12":  {"axis": "x", "coord": 775.0,  "span": (90.0, 1300.0),  "od_in": 12.75, "top_in": 56.0},
    "SS-8":  {"axis": "y", "coord": 330.0,  "span": (0.0, 1900.0),   "od_in":  8.63, "top_in": 84.0},
    "G-4":   {"axis": "y", "coord": 920.0,  "span": (300.0, 1150.0), "od_in":  4.50, "top_in": 36.0},
    "SD-30": {"axis": "x", "coord": 1060.0, "span": (250.0, 1300.0), "od_in": 30.00, "top_in": 60.0},
    "T-2":   {"axis": "y", "coord": 430.0,  "span": (300.0, 1100.0), "od_in": 18.00, "top_in": 30.0},
}

# Pavements (xmin, ymin, xmax, ymax, sawcut_ok)
PAVEMENTS = {
    "PERIMETER-RD": (0.0,   60.0, 1900.0,   90.0, False),
    "MISSION-DR":   (760.0, 90.0,  790.0, 1300.0, False),
    "MB1-DRIVE":    (790.0,822.0, 1100.0,  846.0, False),
    "P-1":          (300.0,760.0,  640.0,  900.0, True),
    "CUP-YARD":     (600.0,930.0,  700.0, 1060.0, True),
}

# Rail spur RR-SPUR-2: y=1097.65..1102.35, x=0..1000; crossing zone = within 12 ft of outer rails => y=1085.65..1114.35
RAIL_Y_CENTER = 1100.0
RAIL_HALF_GAUGE = 2.354
RAIL_CROSSING_Y = (1100.0 - 2.35 - 12.0, 1100.0 + 2.35 + 12.0)  # (1085.65, 1114.35)
RAIL_X_MAX = 1000.0
RAIL_TOP_ABOVE_GRADE_IN = 8.0

# Drainage channel DC-1: x=1600..1640, y=300..1300; buffer 25 ft => x=1575..1665, y=275..1300
CHANNEL_BOX = (1600.0, 300.0, 1640.0, 1300.0)
CHANNEL_BUFFER = (1575.0, 275.0, 1665.0, 1300.0)

# Fueling point FP-1 (640, 950): manholes must be >= 200 ft away (UFC 3-550-01 3-11.5.5)
FP1_XY = (640.0, 950.0)
FP1_MH_KEEPOUT_FT = 200.0
