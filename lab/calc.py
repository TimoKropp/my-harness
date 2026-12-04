"""calc: Python-Ausdruck mit pint; Variablen nur aus verified-Einträgen."""

from lab import units
from lab.safe_eval import ExprError, evaluate


class CalcError(ValueError):
  category = "calc_error"


def quantity_of(entry):
  return units.quantity(float(entry["value"]), entry.get("unit"))


def result_dict(q, unit=None):
  q = units.Q_(q, "") if not isinstance(q, units.ureg.Quantity) else q
  if unit:
    try:
      q = q.to(units.parse_unit(unit))
    except Exception as exc:
      raise CalcError(f"result cannot be expressed in {unit!r}: {exc}") from exc
  si = q.to_base_units()
  return {"value": float(q.magnitude), "unit": f"{q.units:~}" or "",
          "si_value": float(si.magnitude), "si_unit": f"{si.units:~}" or ""}


def calc(registry, expression, variables, result_unit="", quantity="", store_as=""):
  """Evaluates `expression` with `variables` {name: register id}."""
  entries = registry.require(list(variables.values()), "value")
  by_id = {e["id"]: e for e in entries}
  names = {name: quantity_of(by_id[rid]) for name, rid in variables.items()}
  try:
    q = evaluate(expression, names)
  except ExprError as exc:
    raise CalcError(str(exc)) from exc
  out = result_dict(q, result_unit or None)
  if quantity:
    problem = units.dimension_problem(quantity, out["unit"])
    if problem:
      raise CalcError(f"result does not fit quantity {quantity!r}: {problem}")
  out["inputs"] = {n: {"id": rid, "value": by_id[rid]["value"], "unit": by_id[rid]["unit"]}
                   for n, rid in variables.items()}
  if store_as:
    registry.add_derived({
        "type": "value", "id": store_as, "quantity": quantity or None,
        "value": out["value"], "unit": out["unit"],
        "derived": {"tool": "calc", "expression": expression, "from": list(variables.values())},
    })
    out["stored_as"] = store_as
  return out
