"""load_combos: Lastfälle × Kombinationsregeln → massgebende Kombination.

spec = {
  "cases": {"D": {"M": "<id>", "V": "<id>"}, "W": {...}},
  "combinations": [{"name": "1.2D+1.0W", "factors": {"D": "<id>", "W": "<id>"}}]
}
Jede Wirkung (Grösse) muss in jedem Lastfall einer Kombination vorkommen;
fehlende Werte werden nicht als null angenommen (Fehler statt Annahme).
"""

from lab import units
from lab.calc import CalcError, quantity_of
from lab.table_calc import IncompatibleAggregation


def load_combos(registry, spec):
  cases, combos = spec["cases"], spec["combinations"]
  ids = [i for c in cases.values() for i in c.values()]
  ids += [i for k in combos for i in k["factors"].values()]
  ents = {e["id"]: e for e in registry.require(sorted(set(ids)), "value")}
  effects = sorted({eff for c in cases.values() for eff in c})
  out = {eff: [] for eff in effects}
  for combo in combos:
    for eff in effects:
      total, terms = None, []
      for case, fid in combo["factors"].items():
        if case not in cases:
          raise CalcError(f"combination {combo['name']}: unknown load case {case!r}")
        if eff not in cases[case]:
          raise CalcError(f"combination {combo['name']}: load case {case!r} has no {eff!r} "
                          "(register it, also if it is zero)")
        f = quantity_of(ents[fid]).to("dimensionless").magnitude
        q = quantity_of(ents[cases[case][eff]])
        if total is not None and q.dimensionality != total.dimensionality:
          raise IncompatibleAggregation(
              f"{eff}: {case} is {q.units:~}, other cases {total.units:~}")
        term = f * q
        total = term if total is None else total + term.to(total.units)
        terms.append({"case": case, "factor": f, "value": q.magnitude, "unit": f"{q.units:~}"})
      out[eff].append({"combination": combo["name"], "value": float(total.magnitude),
                       "unit": f"{total.units:~}", "terms": terms})
  governing = {}
  for eff, rows in out.items():
    mx = max(rows, key=lambda r: r["value"])
    mn = min(rows, key=lambda r: r["value"])
    ab = max(rows, key=lambda r: abs(r["value"]))
    governing[eff] = {"max": mx, "min": mn, "governing_abs": ab["combination"],
                      "governing_abs_value": ab["value"], "unit": ab["unit"]}
  return {"governing": governing, "all": out}


__all__ = ["load_combos", "units"]
