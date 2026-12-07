"""
Project parameters for Papago Federal Center Condenser Water Heat Rejection Replacement.
Every input value from the governing project documents, standards, and vendor submittals is defined once here.
"""
import os

BASE_DIR = "/filesystem/final_batch4__mechanical_task3_ct_heat_lcc__blind"
OUT_DIR = os.path.join(BASE_DIR, "output")

# ---------------------------------------------------------------------------
# 1. Climatic & Property Basis (DC-02 Sec 5, UFC 3-410-01 Sec 2-4.2.4, GSA PBS-P100 Sec 5.1.3 & 5.3.1)
# ---------------------------------------------------------------------------
WEATHER_FILES = [
    os.path.join(BASE_DIR, "climate/LCD_72278023183_PHOENIX_AIRPORT_AZ_2022.csv"),
    os.path.join(BASE_DIR, "climate/LCD_72278023183_PHOENIX_AIRPORT_AZ_2023.csv"),
    os.path.join(BASE_DIR, "climate/LCD_72278023183_PHOENIX_AIRPORT_AZ_2024.csv"),
]  # DC-02 5.1: Phoenix Airport LCD 3 complete calendar years
VALID_REPORT_TYPES = ("FM-15", "FM-16")  # DC-02 5.1
TOWER_WB_EXCEEDANCE_PCT = 1.0  # UFC 3-410-01 2-4.2.1 & 2-4.2.4, DC-02 5.2
TOWER_WB_ADDER_F = 5.0  # UFC 3-410-01 2-4.2.4: add 5 deg F to 1.0% outdoor WB
REDUNDANCY_WB_EXCEEDANCE_PCT = 0.4  # GSA PBS-P100 5.1.3, DC-02 5.2 & 6.3, RFI-031 Resp 1
FREEZE_DB_PERCENTILE_PCT = 99.6  # DC-02 5.4, GSA PBS-P100 5.3.1
FREEZE_THRESHOLD_F = 32.0  # DC-02 5.4
BIN_WB_WIDTH_F = 2.0  # DC-02 5.3
BIN_DB_WIDTH_F = 5.0  # DC-02 5.3
ANNUAL_HOURS = 8760.0  # DC-02 5.3

WATER_DENSITY_LB_PER_GAL = 8.33  # DC-02 5.5
WATER_CP_BTU_LB_F = 1.0  # DC-02 5.5
BTUH_PER_TON = 12000.0  # Standard refrigeration ton
W_PER_BTUH = 0.2930710701722222  # International Steam Table BTU/h to W
W_PER_TON = BTUH_PER_TON * W_PER_BTUH  # 3516.852842066667 W/ton
KW_PER_HP = 0.7457  # DC-02 6.4 (shaft power * 0.7457 / eta)
INHG_TO_PA = 3386.38866667  # Standard conversion

# ---------------------------------------------------------------------------
# 2. Plants, Chillers, Pumps, MCCs, Water Allocations, Roof & Structural Zones
# ---------------------------------------------------------------------------
PLANTS = {
    "CUP": {
        "building": "Courthouse Central Utility Plant",
        "n_chillers": 2,  # DC-02 Table 2, M-601
        "chiller_model": "ElectricEIRChiller York YT 1758kW/6.28COP/Vanes",  # M-601, VD-03
        "chiller_ref_cap_W": 1758300.0,  # Chillers.idf
        "chiller_ref_cop": 6.28,  # Chillers.idf
        "chiller_ref_lcwt_C": 6.67,  # Chillers.idf
        "chiller_ref_ecwt_C": 29.44,  # Chillers.idf
        "chiller_min_plr": 0.20,  # M-601, Chillers.idf
        "chiller_max_plr": 1.06,  # M-601, Chillers.idf
        "chiller_min_unloading": 0.20,  # Chillers.idf
        "chiller_capft": (7.079149E-01, -2.006276E-03, -2.596043E-03, 3.005922E-02, -1.056423E-03, 2.045705E-03, 4.44, 8.89, 15.56, 35.00),
        "chiller_eirft": (5.605391E-01, -1.377994E-02, 6.569542E-05, 1.321951E-02, 2.686074E-04, -5.011451E-04, 4.44, 8.89, 15.56, 35.00),
        "chiller_eirfplr": (1.861223E-01, 5.482049E-01, 2.647377E-01, 0.20, 1.06),
        "chiller_min_flow_gpm": 750.0,  # VD-03 Sec 1
        "chiller_rated_flow_gpm": 1500.0,  # VD-03 Sec 1, M-601
        "chiller_max_flow_gpm": 1800.0,  # VD-03 Sec 1
        "chiller_min_ecwt_F": 60.0,  # VD-03 Sec 1
        "chiller_max_ecwt_F": 95.0,  # VD-03 Sec 1
        "design_load_tons": 820.0,  # DC-02 Table 2, M-603
        "design_lcwt_F": 44.0,  # DC-02 Table 2, M-603
        "load_profile_db_F": [55.0, 70.0, 85.0, 95.0, 105.0, 112.0],  # M-603
        "load_profile_tons": [190.0, 300.0, 500.0, 650.0, 780.0, 830.0],  # M-603
        "pump_q_ref_gpm": 1500.0,  # DC-02 Table 3
        "pump_h_static_ft": 24.0,  # DC-02 Table 3
        "pump_h_pipe_ft": 26.0,  # DC-02 Table 3
        "pump_h_cond_ft": 21.0,  # DC-02 Table 3
        "pump_eta": 0.78,  # DC-02 Table 3
        "pump_motor_eta": 0.945,  # DC-02 Table 3
        "mcc_tag": "MCC-R1",  # DC-02 Table 2, E-601
        "mcc_spare_kW": 528.0,  # E-601, RFI-034 Resp 2 (unaffected)
        "annual_water_alloc_kgal": 10300.0,  # PW-LTR-014 Table 1, PW-LTR-019 Sec 2
        "peak_day_alloc_gal": 58000.0,  # PW-LTR-014 Table 1
        "blowdown_limit_gal_day": 14500.0,  # PW-LTR-014 Table 1
        "equip_zone": (8.0, 8.0, 82.0, 52.0),  # M-401 Rev C (74 x 44 ft)
        "oai_locations": [(108.0, 10.0), (108.0, 50.0)],  # M-401 Rev C
        "framing_zones": [
            {"name": "CUP-S1", "bounds": (0.0, 0.0, 46.0, 60.0), "max_psf": 126.0},
            {"name": "CUP-S2", "bounds": (46.0, 0.0, 110.0, 60.0), "max_psf": 120.0},
        ],  # S-401 Rev C
        "basic_design": {
            "cells": 3, "model": "CTX-0900-S", "gpm_total": 2100.0,
            "cws_min_F": 85.0, "cws_offset_F": 0.0, "coc": 3.0,
            "eliminator": "DE-2", "material": "SS-304", "motor_tier": "premium",
        },  # EC-01 Table 1
    },
    "ANNEX": {
        "building": "Data Annex Condenser Water Plant",
        "n_chillers": 2,
        "chiller_model": "ElectricEIRChiller Trane CVHE 1758kW/5.96COP/Vanes",
        "chiller_ref_cap_W": 1758300.0,
        "chiller_ref_cop": 5.96,
        "chiller_ref_lcwt_C": 6.67,
        "chiller_ref_ecwt_C": 29.44,
        "chiller_min_plr": 0.20,
        "chiller_max_plr": 1.03,
        "chiller_min_unloading": 0.20,
        "chiller_capft": (9.566057E-02, -2.457943E-02, -6.827143E-03, 7.119360E-02, -2.047680E-03, 5.248800E-03, 4.44, 8.89, 23.89, 35.00),
        "chiller_eirft": (1.243313E+00, -3.031784E-02, 3.452464E-03, -2.739941E-02, 9.141695E-04, -1.000080E-03, 4.44, 8.89, 23.89, 35.00),
        "chiller_eirfplr": (1.871377E-01, 5.849639E-01, 2.291447E-01, 0.20, 1.03),
        "chiller_min_flow_gpm": 750.0,
        "chiller_rated_flow_gpm": 1500.0,
        "chiller_max_flow_gpm": 1800.0,
        "chiller_min_ecwt_F": 75.0,  # VD-03 Sec 1
        "chiller_max_ecwt_F": 95.0,
        "design_load_tons": 880.0,
        "design_lcwt_F": 44.0,
        "load_profile_db_F": [55.0, 70.0, 85.0, 95.0, 105.0, 112.0],
        "load_profile_tons": [560.0, 610.0, 700.0, 780.0, 850.0, 890.0],
        "pump_q_ref_gpm": 1500.0,
        "pump_h_static_ft": 21.0,
        "pump_h_pipe_ft": 23.0,
        "pump_h_cond_ft": 21.0,
        "pump_eta": 0.77,
        "pump_motor_eta": 0.945,
        "mcc_tag": "MCC-R2",
        "mcc_spare_kW": 590.0,  # E-601, RFI-034 Resp 2
        "annual_water_alloc_kgal": 12600.0,  # PW-LTR-019 Sec 1 (amends PW-LTR-014 13,300 -> 12,600)
        "peak_day_alloc_gal": 62000.0,
        "blowdown_limit_gal_day": 15800.0,
        "equip_zone": (10.0, 210.0, 84.0, 254.0),  # M-401 Rev C (74 x 44 ft)
        "oai_locations": [(110.0, 212.0), (110.0, 252.0)],
        "framing_zones": [
            {"name": "ANNEX-S1", "bounds": (0.0, 200.0, 44.0, 262.0), "max_psf": 128.0},
            {"name": "ANNEX-S2", "bounds": (44.0, 200.0, 112.0, 262.0), "max_psf": 124.0},
        ],
        "basic_design": {
            "cells": 3, "model": "CTX-0900-S", "gpm_total": 2100.0,
            "cws_min_F": 85.0, "cws_offset_F": 0.0, "coc": 3.0,
            "eliminator": "DE-2", "material": "SS-304", "motor_tier": "premium",
        },
    },
    "LAB": {
        "building": "Laboratory Wing Condenser Water Plant",
        "n_chillers": 3,
        "chiller_model": "ElectricEIRChiller York YT 1495kW/7.51COP/VSD",
        "chiller_ref_cap_W": 1494500.0,
        "chiller_ref_cop": 7.51,
        "chiller_ref_lcwt_C": 7.22,
        "chiller_ref_ecwt_C": 23.89,
        "chiller_min_plr": 0.11,
        "chiller_max_plr": 1.05,
        "chiller_min_unloading": 0.11,
        "chiller_capft": (1.051921E+00, -1.632255E-01, 1.149042E-02, 5.463515E-02, -1.579985E-03, 1.628246E-03, 5.56, 8.89, 12.78, 35.00),
        "chiller_eirft": (7.106985E-01, -2.087623E-01, 9.421379E-03, 8.491925E-02, -1.260820E-03, 1.125512E-03, 5.56, 8.89, 12.78, 35.00),
        "chiller_eirfplr": (1.517470E-01, -1.577252E-01, 1.005197E+00, 0.11, 1.05),
        "chiller_min_flow_gpm": 532.0,
        "chiller_rated_flow_gpm": 1065.0,
        "chiller_max_flow_gpm": 1278.0,
        "chiller_min_ecwt_F": 55.0,
        "chiller_max_ecwt_F": 95.0,
        "design_load_tons": 1070.0,
        "design_lcwt_F": 45.0,
        "load_profile_db_F": [55.0, 70.0, 85.0, 95.0, 105.0, 112.0],
        "load_profile_tons": [520.0, 650.0, 830.0, 950.0, 1040.0, 1090.0],
        "pump_q_ref_gpm": 1065.0,
        "pump_h_static_ft": 27.0,
        "pump_h_pipe_ft": 29.0,
        "pump_h_cond_ft": 19.0,
        "pump_eta": 0.77,
        "pump_motor_eta": 0.945,
        "mcc_tag": "MCC-R3",
        "mcc_spare_kW": 660.0 - 3.0 * (7.5 * 0.7457 / (0.917 * 0.97)),  # E-601 (660 kW) minus EF-L7/L8/L9 (RFI-034 Resp 1)
        "annual_water_alloc_kgal": 17400.0,
        "peak_day_alloc_gal": 80000.0,
        "blowdown_limit_gal_day": 20800.0,
        "equip_zone": (12.0, 412.0, 86.0, 458.0),  # M-401 Rev C (74 x 46 ft)
        "oai_locations": [(112.0, 414.0), (112.0, 456.0)],
        "framing_zones": [
            {"name": "LAB-S1", "bounds": (0.0, 400.0, 74.0, 466.0), "max_psf": 126.0},
            {"name": "LAB-S2", "bounds": (74.0, 400.0, 118.0, 466.0), "max_psf": 118.0},
        ],
        "basic_design": {
            "cells": 3, "model": "CTX-0900-S", "gpm_total": 2100.0,
            "cws_min_F": 85.0, "cws_offset_F": 0.0, "coc": 3.0,
            "eliminator": "DE-2", "material": "SS-304", "motor_tier": "premium",
        },
    },
}

# ---------------------------------------------------------------------------
# 3. Cooling Tower Submittal Data (VD-01, VD-02, VD-04, VD-05)
# ---------------------------------------------------------------------------
TOWER_MODELS = {
    "CTX-0600-S": {"nom_gpm": 600.0, "min_gpm": 300.0, "max_gpm": 720.0, "motor_hp": 20, "bhp": 18.4, "cfm": 78000.0, "w": 10.0, "l": 20.0, "op_wt": 23400.0, "clr": 6.0, "sound": 94.0, "base_price": 118000.0, "prem_motor_adder": 1600.0},
    "CTX-0600-H": {"nom_gpm": 600.0, "min_gpm": 300.0, "max_gpm": 720.0, "motor_hp": 15, "bhp": 13.2, "cfm": 90000.0, "w": 10.0, "l": 26.0, "op_wt": 32300.0, "clr": 6.0, "sound": 91.0, "base_price": 146000.0, "prem_motor_adder": 1400.0},
    "CTX-0900-S": {"nom_gpm": 900.0, "min_gpm": 450.0, "max_gpm": 1080.0, "motor_hp": 30, "bhp": 27.6, "cfm": 117000.0, "w": 12.0, "l": 24.0, "op_wt": 33600.0, "clr": 6.0, "sound": 97.0, "base_price": 152000.0, "prem_motor_adder": 1900.0},
    "CTX-0900-H": {"nom_gpm": 900.0, "min_gpm": 450.0, "max_gpm": 1080.0, "motor_hp": 20, "bhp": 18.4, "cfm": 135000.0, "w": 12.0, "l": 32.0, "op_wt": 47600.0, "clr": 6.0, "sound": 93.0, "base_price": 189000.0, "prem_motor_adder": 1600.0},
    "CTX-1350-S": {"nom_gpm": 1350.0, "min_gpm": 675.0, "max_gpm": 1620.0, "motor_hp": 40, "bhp": 37.5, "cfm": 175500.0, "w": 14.0, "l": 28.0, "op_wt": 46900.0, "clr": 7.0, "sound": 100.0, "base_price": 204000.0, "prem_motor_adder": 2300.0},
    "CTX-1350-H": {"nom_gpm": 1350.0, "min_gpm": 675.0, "max_gpm": 1620.0, "motor_hp": 30, "bhp": 27.6, "cfm": 202500.0, "w": 14.0, "l": 38.0, "op_wt": 66000.0, "clr": 7.0, "sound": 96.0, "base_price": 251000.0, "prem_motor_adder": 1900.0},
    "CTX-1800-S": {"nom_gpm": 1800.0, "min_gpm": 900.0, "max_gpm": 2160.0, "motor_hp": 60, "bhp": 55.2, "cfm": 234000.0, "w": 16.0, "l": 32.0, "op_wt": 61400.0, "clr": 8.0, "sound": 103.0, "base_price": 262000.0, "prem_motor_adder": 2900.0},
    "CTX-1800-H": {"nom_gpm": 1800.0, "min_gpm": 900.0, "max_gpm": 2160.0, "motor_hp": 40, "bhp": 36.8, "cfm": 270000.0, "w": 16.0, "l": 44.0, "op_wt": 87300.0, "clr": 8.0, "sound": 99.0, "base_price": 322000.0, "prem_motor_adder": 2300.0},
}  # VD-01 Table 2, VD-02 FanData, VD-05 BudgetPricing & Options

MOTOR_DATA = {
    # hp: (poles, encl, prem_eff, econ_eff, cfr_min_eff)  -- VD-02 MotorData, 10 CFR 431.25(h) Table 5 (6-pole enclosed NEMA Design B)
    15: (6, "TEFC", 91.7, 89.5, 91.7),
    20: (6, "TEFC", 91.7, 89.5, 91.7),
    30: (6, "TEFC", 93.6, 91.0, 93.0),
    40: (6, "TEFC", 94.1, 92.4, 94.1),
    60: (6, "TEFC", 94.5, 93.0, 94.5),
}

MIN_AIR_FLOW_RATIO = 0.30  # VD-02 FanData & Drives
FREE_CONV_AIR_FLOW_RATIO = 0.125  # VD-02 FanData
VFD_EFFICIENCY = 0.97  # VD-02 Drives

DRIFT_ELIMINATORS = {
    "DE-1": {"rate_pct": 0.005, "adder": 0.0},  # VD-04 Sec 1, VD-05 Options (fails 23 65 00 2.3 limit 0.002%)
    "DE-2": {"rate_pct": 0.002, "adder": 2100.0},  # VD-04 Sec 1, VD-05 Options
    "DE-3": {"rate_pct": 0.0005, "adder": 5400.0},  # VD-04 Sec 1, VD-05 Options
}
MAX_DRIFT_RATE_PCT = 0.002  # Spec 23 65 00 2.3
MAX_SOUND_LW_DBA = 102.0  # Spec 23 65 00 2.6 (excludes CTX-1800-S at 103 dBA)

MATERIALS = {
    "G-235": {"frac_adder": 0.0, "life_yr": 15, "maint_per_cell_yr": 4100.0, "compliant": False},  # Prohibited by GSA PBS-P100 5.3.3.11
    "SS-304": {"frac_adder": 0.22, "life_yr": 25, "maint_per_cell_yr": 3200.0, "compliant": True},
    "SS-316": {"frac_adder": 0.31, "life_yr": 25, "maint_per_cell_yr": 3200.0, "compliant": True},
    "FRP-PV": {"frac_adder": 0.12, "life_yr": 20, "maint_per_cell_yr": 3600.0, "compliant": True},
}  # VD-01 Sec 5, VD-05 Options & ServiceLife, PBS-P100 5.3.3.11

RIGGING_USD_PER_LB = 0.85  # VD-05 Installation
CONNECTION_USD_PER_CELL = 14000.0  # VD-05 Installation
CONTROLS_USD_PER_PLANT = 60000.0  # VD-05 Installation

MIN_BASIN_CLEARANCE_FT = 4.0  # GSA PBS-P100 5.3.2.3
MIN_OAI_SEPARATION_FT = 25.0  # GSA PBS-P100 5.3.3.2 Table 5.2

# ---------------------------------------------------------------------------
# 4. YorkCalc Performance Model (EnergyPlus_datasets_PerfCurves.idf & CondenserLoopTowers.cc)
# ---------------------------------------------------------------------------
YORKCALC_COEFFS = (
    -0.359741205, -0.055053608, 0.0023850432,
    0.173926877, -0.0248473764, 0.00048430224,
    -0.005589849456, 0.0005770079712, -0.00001342427256,
    2.84765801111111, -0.121765149, 0.0014599242,
    1.680428651, -0.0166920786, -0.0007190532,
    -0.025485194448, 0.0000487491696, 0.00002719234152,
    -0.0653766255555556, -0.002278167, 0.0002500254,
    -0.0910565458, 0.00318176316, 0.000038621772,
    -0.0034285382352, 0.00000856589904, -0.000001516821552,
)
YORKCALC_LIMITS = {
    "min_twb_C": -34.4,
    "max_twb_C": 26.6667,  # PerfCurves.idf YorkCalc Default Tower Model (= 80.0 F)
    "min_range_C": 1.1111,
    "max_range_C": 22.2222,
    "min_app_C": 1.1111,
    "max_app_C": 40.0,
    "min_wfr": 0.75,
    "max_wfr": 1.25,
    "max_lg": 8.0,
}

# ---------------------------------------------------------------------------
# 5. Water Chemistry & Rates (WQP CSV 2022-07-26, WT-01, UFM 3-230-13, PW-LTR-014)
# ---------------------------------------------------------------------------
MAKEUP_CA_MG_L = 109.0  # WQP CSV 2022-07-26 dissolved Ca (WT-01 Sec 2)
MAKEUP_CA_HARDNESS_PPM = MAKEUP_CA_MG_L * 2.497  # 272.173 ppm as CaCO3 (WT-01 Sec 2)
MAKEUP_TDS_PPM = 1720.0  # WQP CSV 2022-07-26 ROE @180C USGSPCode 70300 (WT-01 Sec 2)
MAKEUP_SILICA_PPM = 16.0  # WQP CSV 2022-07-26 dissolved silica (WT-01 Sec 2)
MAKEUP_SULFATE_PPM = 205.0  # WQP CSV 2022-07-26 dissolved sulfate (WT-01 Sec 2)
CIRCULATING_M_ALK_PPM = 120.0  # WT-01 Sec 3: acid feed holds M-alkalinity at 120 ppm as CaCO3
SILICA_SOLUBILITY_LIMIT_PPM = 150.0  # UFM 3-230-13 5-3.2.5 Eq 5-8
PSI_MIN_WARRANTED = 5.60  # WT-01 Sec 4

# UFM 3-230-13 Table A-2 Factor B for Temperature (deg F)
FACTOR_B_TEMP_F = [32, 34, 36, 38, 40, 42, 44, 46, 48, 50, 52, 54, 56, 58, 60, 62, 64, 66, 68, 70, 72, 74, 76, 78, 80, 82, 84, 86, 88, 90, 92, 94, 96, 98, 100, 102, 104, 106, 108, 110, 112, 114, 116, 118, 120, 122, 124, 126, 128, 130, 132, 134, 136, 138, 140, 142, 144, 146, 148, 150, 152, 154, 156, 158, 160, 162, 164, 166, 168, 170, 172, 174, 176]
FACTOR_B_VALS   = [2.60, 2.57, 2.54, 2.51, 2.48, 2.45, 2.43, 2.40, 2.37, 2.34, 2.31, 2.28, 2.25, 2.22, 2.20, 2.17, 2.14, 2.11, 2.09, 2.06, 2.04, 2.03, 2.00, 1.97, 1.95, 1.92, 1.90, 1.88, 1.86, 1.84, 1.82, 1.80, 1.78, 1.76, 1.74, 1.72, 1.71, 1.69, 1.67, 1.65, 1.64, 1.62, 1.60, 1.58, 1.57, 1.55, 1.53, 1.51, 1.50, 1.48, 1.46, 1.44, 1.43, 1.41, 1.40, 1.38, 1.37, 1.35, 1.34, 1.32, 1.31, 1.29, 1.28, 1.27, 1.26, 1.24, 1.23, 1.22, 1.21, 1.19, 1.18, 1.17, 1.16]

WATER_RATE_USD_PER_KGAL = 1.94  # PW-LTR-014 Sec 5
SEWER_RATE_USD_PER_KGAL = 3.20  # PW-LTR-014 Sec 5
WATER_NOM_ESC = 0.035  # PW-LTR-014 Sec 5
TREATMENT_USD_PER_KGAL_MAKEUP = 0.42  # WT-01 Sec 6

# ---------------------------------------------------------------------------
# 6. Economics & Electricity Rates (EC-01, UT-01, NISTIR 85-3273-40)
# ---------------------------------------------------------------------------
ELEC_ENERGY_USD_PER_KWH = 0.0712  # UT-01 Table 1
ELEC_DEMAND_USD_PER_KW_MO = 17.80  # UT-01 Table 1 (12 months/yr due to 100% ratchet)

DOE_REAL_DISCOUNT_RATE = 0.03  # NISTIR85-3273-40 DiscountRateMemo
DOE_NOM_DISCOUNT_RATE = 0.045  # NISTIR85-3273-40 DiscountRateMemo
IMPLIED_INFLATION_RATE = 0.015  # NISTIR85-3273-40 DiscountRateMemo
CONSTRUCTION_PERIOD_YR = 1  # EC-01 Sec 3
SERVICE_PERIOD_YR = 25  # EC-01 Sec 7, max service life among admissible options (SS-304/316)
STUDY_PERIOD_YR = CONSTRUCTION_PERIOD_YR + SERVICE_PERIOD_YR  # 26 yr

# From NISTIR85-3273-40 UPV - DOE (new Ba), West / Mountain / Commercial / Electricity:
UPV_STAR_ELEC_26 = 16.306097042183776
UPV_STAR_ELEC_1 = 0.970873786407767
UPV_STAR_ELEC = UPV_STAR_ELEC_26 - UPV_STAR_ELEC_1  # 10 CFR 436.17(b), EC-01 Sec 3 & 4

# From NISTIR85-3273-40 Indices - Non-Energy (new A), Table 2 DOE 3%:
UPV_NONFUEL_26 = 17.876842418716517
UPV_NONFUEL_1 = 0.970873786407767
UPV_NONFUEL = UPV_NONFUEL_26 - UPV_NONFUEL_1  # 10 CFR 436.16(c), EC-01 Sec 3
