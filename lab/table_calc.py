"""table_calc: lookup / compute / export auf registrierten Tabellen.

- lookup wendet die registrierte Nachschlage-Regel an, prüft nachgeschlagene,
  noch ungeprüfte Zellen mit UNIT_CHECKER nach und extrapoliert nie.
- compute bildet neue Spalten aus Ausdrücken (pint) und Aggregationen nur
  über Spalten mit kompatibler Dimension.
- export schreibt csv/xlsx mit Einheiten in der Kopfzeile.
"""

import csv
import io
import math
import re

from lab import units
from lab.calc import CalcError, quantity_of
from lab.registry import GateError, norm_text
from lab.safe_eval import ExprError, evaluate


class LookupOutOfRange(ValueError):
  category = "table_lookup_out_of_range"


class IncompatibleAggregation(ValueError):
  category = "incompatible_aggregation"


def ident(name):
  s = re.sub(r"\W", "_", str(name)).strip("_") or "col"
  return "c_" + s if s[0].isdigit() else s


def _num(v):
  if isinstance(v, bool):
    raise ValueError
  if isinstance(v, (int, float)):
    return float(v)
  return float(str(v).replace(",", "").strip())


def _is_num(v):
  try:
    _num(v)
    return True
  except (TypeError, ValueError):
    return False


def column_index(t, name):
  if name not in t["columns"]:
    raise GateError(f"table {t['id']} has no column {name!r} (columns: {t['columns']})", [t["id"]])
  return t["columns"].index(name)


async def lookup(registry, table_id, key_column, key, target_column, store_as="", quantity=""):
  """Looks up `target_column` at `key` in `key_column` with the table's rule.

  `key` is a register id of a verified value; a literal key is accepted only
  for the `exact` rule (selecting a listed row, e.g. a conductor size).
  """
  t = registry.require([table_id], "table")[0]
  method = (t.get("lookup_rule") or {}).get("method") or ("exact" if t.get("derived") else None)
  if method is None:
    raise GateError(f"table {table_id} has no lookup rule", [table_id])
  ki, ti = column_index(t, key_column), column_index(t, target_column)
  rows = t["rows"]
  key_unit = registry.cell_unit(t, rows[0], ki) if rows else ""
  # the key
  if isinstance(key, str) and key in registry.entries:
    e = registry.require([key], "value")[0]
    try:
      k = quantity_of(e).to(units.parse_unit(key_unit)).magnitude
    except Exception as exc:
      raise CalcError(f"key {key} ({e['value']} {e['unit']}) cannot be expressed in the key "
                      f"column unit {key_unit!r}: {exc}") from exc
    key_desc = {"register_id": key, "value": e["value"], "unit": e["unit"]}
  else:
    if method != "exact":
      registry.tracer.emit("gate_reject", "unverified_input", ids=[str(key)],
                           reason="literal key with a non-exact lookup rule")
      raise GateError(f"refused: key {key!r} is not a register id; the {method} rule needs a "
                      "verified register value as key", [str(key)])
    k = key
    key_desc = {"literal": key}
  numeric_keys = all(_is_num(r[ki]) for r in rows)
  used = []
  if method == "exact":
    for r, row in enumerate(rows):
      if (numeric_keys and _is_num(k) and math.isclose(_num(row[ki]), _num(k), rel_tol=1e-9)) or \
          norm_text(row[ki]) == norm_text(k):
        used = [r]
        break
    if not used:
      raise LookupOutOfRange(f"{key_column}={k!r} is not listed in {table_id} (exact rule)")
  else:
    if not numeric_keys:
      raise CalcError(f"{method} needs a numeric key column; {key_column} is not numeric")
    k = float(k)
    order = sorted(range(len(rows)), key=lambda r: _num(rows[r][ki]))
    keys = [_num(rows[r][ki]) for r in order]
    lo, hi = keys[0], keys[-1]
    if method == "next_higher":
      cand = [r for r, kv in zip(order, keys) if kv >= k or math.isclose(kv, k, rel_tol=1e-12)]
      if not cand:
        raise LookupOutOfRange(f"{key_column}={k} above the table range {lo}..{hi} (next_higher)")
      used = [cand[0]]
    elif method == "next_lower":
      cand = [r for r, kv in zip(order, keys) if kv <= k or math.isclose(kv, k, rel_tol=1e-12)]
      if not cand:
        raise LookupOutOfRange(f"{key_column}={k} below the table range {lo}..{hi} (next_lower)")
      used = [cand[-1]]
    else:  # linear_interpolation
      if k < lo and not math.isclose(k, lo, rel_tol=1e-12) or \
          k > hi and not math.isclose(k, hi, rel_tol=1e-12):
        raise LookupOutOfRange(f"{key_column}={k} outside the table range {lo}..{hi}; "
                               "no extrapolation")
      exact = [r for r, kv in zip(order, keys) if math.isclose(kv, k, rel_tol=1e-12)]
      if exact:
        used = [exact[0]]
      else:
        i = next(i for i, kv in enumerate(keys) if kv > k)
        used = [order[i - 1], order[i]]
  cells = [[r, c] for r in used for c in {ki, ti}]
  await registry.ensure_cells(table_id, cells)
  unit = registry.cell_unit(t, rows[used[0]], ti)
  if len(used) == 1:
    if not _is_num(rows[used[0]][ti]):
      value = rows[used[0]][ti]
      out = {"value": value, "unit": unit, "si_value": None}
    else:
      value = _num(rows[used[0]][ti])
      out = {"value": value, "unit": unit, "si_value": units.to_si(value, unit)}
  else:
    (r0, r1) = used
    x0, x1 = _num(rows[r0][ki]), _num(rows[r1][ki])
    u1 = registry.cell_unit(t, rows[r1], ti)
    y0 = _num(rows[r0][ti])
    y1 = units.quantity(_num(rows[r1][ti]), u1).to(units.parse_unit(unit)).magnitude
    value = y0 + (y1 - y0) * (k - x0) / (x1 - x0)
    out = {"value": value, "unit": unit, "si_value": units.to_si(value, unit)}
  out.update(rule=method, key=key_desc,
             rows_used=[{"row": r, **dict(zip(t["columns"], rows[r]))} for r in used])
  if store_as:
    if out["si_value"] is None:
      raise CalcError("only numeric lookup results can be stored")
    registry.add_derived({"type": "value", "id": store_as, "quantity": quantity or None,
                          "value": out["value"], "unit": unit,
                          "derived": {"tool": "table_calc.lookup", "from": [table_id] +
                                      ([key] if "register_id" in key_desc else []),
                                      "rule": method, "rows": used}})
    out["stored_as"] = store_as
  return out


# -------------------------------------------------------------------- compute

def _aggregate(name):
  def agg(*cols):
    flat = []
    for c in cols:
      flat.extend(c if isinstance(c, list) else [c])
    qs = [v if isinstance(v, units.ureg.Quantity) else units.Q_(v, "") for v in flat]
    if not qs:
      raise IncompatibleAggregation(f"{name}() of nothing")
    dims = {str(q.dimensionality) for q in qs}
    if len(dims) > 1:
      raise IncompatibleAggregation(
          f"{name}() over incompatible dimensions: "
          + ", ".join(sorted({f'{q.units:~}' or 'dimensionless' for q in qs})))
    u = qs[0].units
    mags = [q.to(u).magnitude for q in qs]
    if name == "sum":
      r = sum(mags)
    elif name == "mean":
      r = sum(mags) / len(mags)
    elif name == "min":
      r = min(mags)
    elif name == "max":
      r = max(mags)
    else:
      return len(qs)
    return units.Q_(r, u)
  return agg


AGGREGATES = {n: _aggregate(n) for n in ("sum", "mean", "min", "max", "count")}


def _row_names(registry, t, row):
  names = {}
  for c, col in enumerate(t["columns"]):
    v = row[c]
    if _is_num(v):
      names[ident(col)] = units.quantity(_num(v), registry.cell_unit(t, row, c))
  return names


async def compute(registry, table_id, expressions=None, aggregates=None, variables=None,
                  store_as=""):
  """New columns per row and aggregates; result stored as a derived table."""
  t = registry.require([table_id], "table")[0]
  expressions, aggregates, variables = expressions or {}, aggregates or {}, variables or {}
  scal = {n: quantity_of(e) for n, e in zip(
      variables, registry.require(list(variables.values()), "value"))}
  # every cell that enters the computation must be verified
  numeric = [[r, c] for r, row in enumerate(t["rows"]) for c, v in enumerate(row) if _is_num(v)]
  await registry.ensure_cells(table_id, numeric)
  cols, rows = list(t["columns"]), [list(r) for r in t["rows"]]
  col_units = dict(t["units"])
  formulas = dict((t.get("derived") or {}).get("formulas", {}))
  for new, expr in expressions.items():
    vals = []
    for row in rows:
      ctx = {**scal, **_row_names(registry, {**t, "columns": cols, "units": col_units}, row)}
      try:
        q = evaluate(expr, ctx)
      except ExprError as exc:
        raise CalcError(f"column {new!r}: {exc}") from exc
      vals.append(q if isinstance(q, units.ureg.Quantity) else units.Q_(q, ""))
    dims = {str(q.dimensionality) for q in vals}
    cols.append(new)
    if len(dims) <= 1:
      u = vals[0].units if vals else units.ureg.dimensionless
      col_units[new] = f"{u:~}"
      for row, q in zip(rows, vals):
        row.append(float(q.to(u).magnitude))
    else:  # per-row units (e.g. quantities in LF, EA, CY)
      col_units[new] = f"@{new}_unit"
      cols.append(f"{new}_unit")
      col_units[f"{new}_unit"] = ""
      for row, q in zip(rows, vals):
        row += [float(q.magnitude), f"{q.units:~}"]
    formulas[new] = expr
  agg_out = {}
  view = {**t, "columns": cols, "units": col_units, "rows": rows}
  colvals = {}
  for c, col in enumerate(cols):
    if all(_is_num(r[c]) for r in rows):
      colvals[ident(col)] = [units.quantity(_num(r[c]), registry.cell_unit(view, r, c)) for r in rows]
  for name, expr in aggregates.items():
    try:
      q = evaluate(expr, {**scal, **colvals}, AGGREGATES)
    except ExprError as exc:
      if isinstance(exc.__cause__, IncompatibleAggregation):
        raise exc.__cause__ from None
      raise CalcError(f"aggregate {name!r}: {exc}") from exc
    q = q if isinstance(q, units.ureg.Quantity) else units.Q_(q, "")
    agg_out[name] = {"value": float(q.magnitude), "unit": f"{q.units:~}", "expression": expr}
  new_id = store_as or f"{table_id}__computed"
  registry.add_derived({
      "type": "table", "id": new_id, "title": t.get("title"), "columns": cols,
      "units": col_units, "rows": rows, "key_column": registry.key_column(t),
      "lookup_rule": {"method": "exact"},
      "derived": {"tool": "table_calc.compute", "from": [table_id] + list(variables.values()),
                  "formulas": formulas, "aggregates": agg_out}})
  for name, a in agg_out.items():
    registry.add_derived({"type": "value", "id": f"{new_id}.{name}", "value": a["value"],
                          "unit": a["unit"], "derived": {"tool": "table_calc.compute",
                                                         "from": [new_id],
                                                         "expression": a["expression"]}})
  return {"table_id": new_id, "columns": cols, "units": col_units, "rows": rows[:50],
          "n_rows": len(rows), "aggregates": {f"{new_id}.{n}": a for n, a in agg_out.items()},
          "identifiers": {col: ident(col) for col in cols}}


# --------------------------------------------------------------------- export

def header(t):
  out = []
  for c in t["columns"]:
    u = t["units"].get(c, "")
    out.append(c if not u or str(u).startswith("@") else f"{c} [{u}]")
  return out


def to_bytes(t, fmt="csv", formula_comments=True):
  if fmt == "csv":
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header(t))
    w.writerows(t["rows"])
    return buf.getvalue().encode()
  if fmt == "xlsx":
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    wb = Workbook()
    ws = wb.active
    ws.title = (t.get("title") or t["id"])[:31].replace("/", "-")
    ws.append(header(t))
    for row in t["rows"]:
      ws.append(row)
    formulas = (t.get("derived") or {}).get("formulas", {})
    if formula_comments:
      for c, col in enumerate(t["columns"]):
        if col in formulas:
          ws.cell(row=1, column=c + 1).comment = Comment(f"= {formulas[col]}", "lab-v1")
    aggs = (t.get("derived") or {}).get("aggregates", {})
    if aggs:
      ws.append([])
      for name, a in aggs.items():
        cell_row = [name, a["value"], a["unit"]]
        ws.append(cell_row)
        if formula_comments:
          ws.cell(row=ws.max_row, column=2).comment = Comment(f"= {a['expression']}", "lab-v1")
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
  raise CalcError(f"format must be csv or xlsx, not {fmt!r}")


async def export(registry, table_id, path, fmt, writer, formula_comments=True):
  t = registry.require([table_id], "table")[0]
  data = to_bytes(t, fmt, formula_comments)
  await writer(path, data)
  return {"path": path, "format": fmt, "bytes": len(data), "rows": len(t["rows"])}
