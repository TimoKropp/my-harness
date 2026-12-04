"""cable_check: Belastbarkeit, Ausnutzung, kumulierter Spannungsfall.

Pro Abgang:
  ampacity = Tabellenwert(Leiter) * Π Reduktionsfaktoren * Anzahl paralleler Sätze
  utilization = I / ampacity
  ΔU = k * I * R' * L / sets   mit k = 2 (einphasig, Hin- und Rückleiter)
                               bzw. √3 (dreiphasig, U = Aussenleiterspannung)
  ΔU% = ΔU / U, kumuliert entlang des Pfads vom Ursprung bis zum Abgang.
Alle Tabellenwerte über table_calc.lookup (registrierte Regeln), Ströme,
Längen, Spannungen und der Grenzwert aus dem Register. Fest sind nur k und
die Struktur der Formel.
"""

import math

from lab import graph, units
from lab.calc import CalcError, quantity_of
from lab.table_calc import lookup


async def _lookup_q(registry, spec, key):
  r = await lookup(registry, spec["table"], spec["key_column"], key, spec["target_column"])
  return units.quantity(float(r["value"]), r["unit"]), r


async def cable_check(registry, spec):
  circuits = spec["circuits"]
  ids = [c["id"] for c in circuits]
  edges = [(c["parent"], c["id"]) for c in circuits if c.get("parent")]
  order = graph.topo_order(ids, edges)
  by_id = {c["id"]: c for c in circuits}
  limit_e = registry.require([spec["vd_limit"]], "value")[0]
  limit = quantity_of(limit_e).to("dimensionless").magnitude
  results = {}
  for cid in order:
    c = by_id[cid]
    reg_ids = [c["current"], c["length"], c["voltage"]]
    cur, length, volt = (quantity_of(e) for e in registry.require(reg_ids, "value"))
    phases = int(c.get("phases", 3))
    if phases not in (1, 3):
      raise CalcError(f"circuit {cid}: phases must be 1 or 3")
    sets = int(c.get("sets", 1))
    base, base_r = await _lookup_q(registry, c["ampacity"], c["conductor"])
    factors, prod = [], 1.0
    for f in c.get("factors", []):
      fq, fr = await _lookup_q(registry, f, f["key"])
      fv = fq.to("dimensionless").magnitude
      prod *= fv
      factors.append({"table": f["table"], "value": fv, "rows_used": fr["rows_used"]})
    ampacity = (base * prod * sets).to("A")
    util = (cur / ampacity).to("dimensionless").magnitude
    r_per_len, r_r = await _lookup_q(registry, c["resistance"], c["conductor"])
    k = 2.0 if phases == 1 else math.sqrt(3)
    try:
      vd = (k * cur * r_per_len * length / sets).to("V")
      vd_pct = (vd / volt).to("dimensionless").magnitude
    except Exception as exc:
      raise CalcError(f"circuit {cid}: voltage drop units do not combine: {exc}") from exc
    parent = c.get("parent")
    cum = vd_pct + (results[parent]["vd_cumulative"] if parent else 0.0)
    results[cid] = {
        "id": cid, "parent": parent, "conductor": c["conductor"], "sets": sets,
        "ampacity_table_A": base.to("A").magnitude, "factors": factors,
        "ampacity_A": ampacity.magnitude, "current_A": cur.to("A").magnitude,
        "utilization": util, "vd_segment_V": vd.magnitude, "vd_segment": vd_pct,
        "vd_cumulative": cum, "vd_limit": limit,
        "pass_ampacity": util <= 1.0, "pass_vd": cum <= limit + 1e-12,
    }
    results[cid]["pass"] = results[cid]["pass_ampacity"] and results[cid]["pass_vd"]
  return {"circuits": [results[i] for i in order],
          "all_pass": all(r["pass"] for r in results.values()),
          "note": "vd_* as fractions of the circuit voltage (0.03 = 3 %)"}
