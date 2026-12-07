"""Estimating engine per RFP Sec 01 11 00 Part 2 & Part 3, Labor Unit Database, EP 1110-1-8, Quotes."""
import math
import openpyxl
import params

LU_FILE = "/filesystem/final_batch4__electrical_task12_conveyance_study__blind/50_cost/Labor_Unit_Database_PCEC_2026.xlsx"

_LU_CACHE = None

def load_labor_db():
    global _LU_CACHE
    if _LU_CACHE is not None:
        return _LU_CACHE
    wb = openpyxl.load_workbook(LU_FILE, data_only=True)
    ws_lu = wb["LaborUnits"]
    units = {}
    for r in range(6, ws_lu.max_row + 1):
        code = ws_lu.cell(r, 1).value
        if not code:
            continue
        desc = ws_lu.cell(r, 2).value
        unit = ws_lu.cell(r, 3).value
        mh = float(ws_lu.cell(r, 4).value)
        basis = str(ws_lu.cell(r, 5).value or "")
        crew = str(ws_lu.cell(r, 6).value)
        notes = str(ws_lu.cell(r, 7).value or "")
        # Apply P-405 efficiency conversion 67/80 (Notes 1)
        if "P-405" in basis or "P-405" in notes:
            mh = mh * (67.0 / 80.0)
        # Apply 0.85 multiplier for mechanical puller on PULL-MV and DBC-LAY (Notes 2)
        if code in ("PULL-MV", "DBC-LAY"):
            mh = mh * 0.85
        # Apply 0.85 multiplier for bucket truck on XARM, GUY, STRING (Notes 3)
        if code in ("XARM", "GUY", "STRING"):
            mh = mh * 0.85
        units[code] = {"desc": desc, "unit": unit, "mh_per_unit": mh, "crew": crew}

    ws_cr = wb["Crews"]
    crews = {}
    for r in range(5, ws_cr.max_row + 1):
        cid = ws_cr.cell(r, 1).value
        if not cid:
            continue
        csize = float(ws_cr.cell(r, 2).value)
        rtype = str(ws_cr.cell(r, 3).value)
        rcode = str(ws_cr.cell(r, 4).value)
        cnt = float(ws_cr.cell(r, 7).value)
        if cid not in crews:
            crews[cid] = {"size": csize, "labor": [], "equip": []}
        if rtype.startswith("Labor"):
            crews[cid]["labor"].append((rcode, cnt))
        else:
            crews[cid]["equip"].append((rcode, cnt))

    for cid, c in crews.items():
        avg_labor_rate = sum(params.LABOR_CLASSES[rc]["loaded_rate_usd"] * cnt for rc, cnt in c["labor"]) / c["size"]
        eq_rate_per_crew_hr = sum(params.EQUIPMENT_RATES[rc]["hourly_rate_usd"] * cnt for rc, cnt in c["equip"])
        c["avg_labor_rate"] = avg_labor_rate
        c["eq_rate_per_mh"] = eq_rate_per_crew_hr / c["size"]

    _LU_CACHE = (units, crews)
    return _LU_CACHE

# Pairing of labor codes and material codes per RFP 3.8
PAIRING_STATIC = {
    "CONC-PL": "CONC-3000",
    "REBAR": "REBAR-4",
    "GND-DB": "GND-4/0",
    "TAPE": "TAPE-DET",
    "PAVE-CUT": "ASPHALT",
    "MH-SET": "MH-PRECAST",
    "MH-BASE": "ROCK-BASE",
    "SAND-BED": "SAND",
    "TERM-MV": "TERM-KIT",
    "TERM-IN": "TERM-KIT",
    "SPLICE-MV": "SPLICE-KIT",
    "FIREPROOF": "FIRETAPE",
    "XARM": "XARM-ASSY",
    "GUY": "GUY-ASSY",
    "RISER": "RISER-ASSY",
    "RMC-5": "RGS-5",
    "EMT-4": "EMT-4IN",
    "ELBOW-5": "ELBOW-RGS5",
    "PBOX": "PBOX-36",
    "TRAY-COV": "TRAY-COV-24",
    "TRAY-BOND": "BOND-2",
    "FIRE-SLV": "FIRE-SLV-4",
    "FIRE-RMC": "FIRESTOP-RMC5",
    "SEISMIC": "SEISMIC-BR",
}

def price_takeoff_line(code: str, qty: float, mat_code: str = None, sub_usd: float = 0.0,
                       unit_override: str = None, mh_mult: float = 1.0, extra_eq_code: str = None):
    """Return dict for one Takeoff row: item_id, type, code, quantity, unit, labor_mh, labor_usd, equipment_usd, material_usd, subcontract_usd."""
    units, crews = load_labor_db()
    if code in ("SUB-HDD", "SUB-JB", "SUB-JS"):
        return {
            "code": code,
            "quantity": round(qty, 4),
            "unit": unit_override or "LS",
            "labor_mh": 0.0,
            "labor_usd": 0.0,
            "equipment_usd": 0.0,
            "material_usd": 0.0,
            "subcontract_usd": round(sub_usd, 2),
        }
    if code in units:
        u = units[code]
        cr = crews[u["crew"]]
        mh = qty * u["mh_per_unit"] * mh_mult
        lab_usd = mh * cr["avg_labor_rate"]
        eq_usd = mh * cr["eq_rate_per_mh"]
        if code == "TBOX":
            # Trench shield rental RQ-TBX per trench-foot: add rental rate per crew-hr
            eq_usd += (mh / cr["size"]) * params.EQUIPMENT_RATES["RQ-TBX"]["hourly_rate_usd"]
        mat_usd = 0.0
        mc = mat_code or PAIRING_STATIC.get(code)
        if mc:
            # Note: cable material is per conductor-foot = 3 * circuit-foot (RFP 3.7)
            mat_qty = qty
            if code in ("PULL-MV", "PULL-MV-L", "DBC-LAY", "PULL-IN"):
                mat_qty = 3.0 * qty
            mat_usd = mat_qty * params.material_unit_cost(mc)
        return {
            "code": code,
            "quantity": round(qty, 4),
            "unit": u["unit"],
            "labor_mh": round(mh, 4),
            "labor_usd": round(lab_usd, 2),
            "equipment_usd": round(eq_usd, 2),
            "material_usd": round(mat_usd, 2),
            "subcontract_usd": 0.0,
        }
    # Standalone material-only code (e.g., SPACER, RGS-5/6 for JB/JS, ACSR, etc.)
    if code in params.MATERIALS:
        u_str = params.MATERIALS[code][0]
        return {
            "code": code,
            "quantity": round(qty, 4),
            "unit": u_str,
            "labor_mh": 0.0,
            "labor_usd": 0.0,
            "equipment_usd": 0.0,
            "material_usd": round(qty * params.material_unit_cost(code), 2),
            "subcontract_usd": 0.0,
        }
    raise KeyError(f"Unknown takeoff code: {code}")

def hdd_quote_price(n_conduits: int, length_ft: float, depth_in: float) -> float:
    """ADD-26-311 HDD pricing."""
    rate_map = {2: 64.0, 4: 92.0, 6: 128.0}
    n_q = 2 if n_conduits <= 2 else (4 if n_conduits <= 4 else 6)
    footage = length_ft * rate_map[n_q]
    surcharge = 0.15 * footage if depth_in > 96.0 else 0.0
    return max(14000.0, footage + surcharge + 5400.0)

def jb_quote_price(n_conduits: int, length_ft: float) -> float:
    """PJB-8817 Part A: Jack and bore RGS conduit."""
    return 6800.0 + length_ft * (295.0 + max(0, n_conduits - 1) * 88.0)

def js_quote_price(n_conduits: int, length_ft: float) -> float:
    """PJB-8817 Part B: Jack and sleeve steel casing + carrier conduits."""
    return 9800.0 + length_ft * (540.0 + n_conduits * 36.0)
